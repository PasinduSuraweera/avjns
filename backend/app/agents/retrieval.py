"""Retrieval Agent, Corrective / Agentic RAG (SUPER PROMPT §3.2.6).

The strong RAG story:
  query planning -> retrieve -> grade -> decide -> (reformulate -> re-retrieve)*
  -> fallback (mark coverage weak/none; optionally web_search flagged 'verify').

Budget: re-retrieval loops <= settings.max_retrieval_loops (default 3).
Writes state.retrieved (graded) and state.coverage.
"""
from __future__ import annotations

from pydantic import BaseModel

from .. import groq_client, prompts, tools
from ..config import get_settings
from ..state import CaseState, Coverage, GradedChunk


class _Queries(BaseModel):
    queries: list[str] = []


def _plan_queries(state: CaseState, reformulate: bool) -> list[str]:
    sys = (
        prompts.RETRIEVAL_QUERY_REFORMULATE if reformulate
        else prompts.RETRIEVAL_QUERY_PLANNER
    )
    cls = state.classification
    user = (
        f"Issue (latest message): {state.last_user_message()}\n"
        f"Primary category: {cls.primary_category}\n"
        f"Secondary category: {cls.secondary_category}\n"
        f"Offender relationship: {cls.offender_relationship}\n"
        f"Conversation:\n{state.transcript()}"
    )
    try:
        out = groq_client.chat_json(sys, user, _Queries, reasoning_effort="minimal")
        qs = [q.strip() for q in out.queries if q.strip()]
    except (ValueError, RuntimeError):
        qs = []
    if not qs:
        qs = [state.last_user_message() or cls.primary_category]
    return qs[:3]


def _coverage_from(chunks: list[GradedChunk]) -> Coverage:
    if any(c.relevance == "relevant" for c in chunks):
        return "sufficient"
    if any(c.relevance == "partial" for c in chunks):
        return "weak"
    return "none"


def _retrieve_and_grade(
    queries: list[str], category_filter: int | None, k: int
) -> list[GradedChunk]:
    seen: dict[str, GradedChunk] = {}
    for q in queries:
        rows = tools.kb_search(q, category_filter=category_filter, k=k)
        for row in rows:
            rid = row.get("id", "unknown")
            relevance = tools.grade_relevance(q, row)
            chunk = tools.to_graded_chunk(row, relevance)
            # keep the best grade seen for a given chunk
            prev = seen.get(rid)
            if prev is None or _better(relevance, prev.relevance):
                seen[rid] = chunk
    return list(seen.values())


_REL_RANK = {"relevant": 2, "partial": 1, "irrelevant": 0}


def _better(a: str, b: str) -> bool:
    return _REL_RANK[a] > _REL_RANK[b]


def run(state: CaseState) -> CaseState:
    settings = get_settings()
    k = settings.retrieval_k
    max_loops = settings.max_retrieval_loops
    cat_code = tools.CATEGORY_CODE.get(state.classification.primary_category)

    chunks: list[GradedChunk] = []
    coverage: Coverage = "none"

    for loop in range(max_loops):
        n = state.bump("retrieval")
        state.log(f"retrieval#{n}")
        reformulate = loop > 0

        # On later loops broaden: drop the category filter / try secondary.
        if loop == 0:
            filt = cat_code
        elif loop == 1:
            sec = state.classification.secondary_category
            filt = tools.CATEGORY_CODE.get(sec) if sec else None
        else:
            filt = None  # widest search

        # First pass: retrieve directly on the user's own words, no query-planner
        # LLM call (the embedding model handles semantic matching well, and this
        # saves a Groq round-trip on the common path). Only spend an LLM call to
        # reformulate when the first pass came back weak/none.
        if reformulate:
            queries = _plan_queries(state, reformulate=True)
        else:
            queries = [state.last_user_message() or state.classification.primary_category]
        found = _retrieve_and_grade(queries, category_filter=filt, k=k)

        # merge with anything kept from earlier loops (keep best grades)
        merged: dict[str, GradedChunk] = {c.id: c for c in chunks}
        for c in found:
            prev = merged.get(c.id)
            if prev is None or _better(c.relevance, prev.relevance):
                merged[c.id] = c
        chunks = list(merged.values())
        coverage = _coverage_from(chunks)

        if coverage == "sufficient":
            break  # CRAG decided we have enough; stop early (budget respected)

    # Fallback: still weak/none after the loop -> flag + optional web verify.
    if coverage != "sufficient":
        state.log("retrieval:fallback")
        # OPTIONAL: web_search ONLY to check newer law / verify a live contact.
        # Results are flagged 'verify' and never used to generate legal claims.
        try:
            web = tools.web_search(
                f"Sri Lanka official source verify {state.classification.primary_category} "
                f"{state.last_user_message()}"
            )
            for w in web[:2]:
                chunks.append(
                    GradedChunk(
                        id=f"web:{w.get('title','result')}",
                        relevance="partial",
                        content={
                            "topic": w.get("title"),
                            "summary": w.get("snippet"),
                            "instrument": "WEB, VERIFY FROM OFFICIAL SOURCE",
                            "sources": [{"title": w.get("title"), "url": w.get("url")}],
                            "verify_note": "Unverified web result. Verify from an official source.",
                        },
                    )
                )
        except Exception:  # noqa: BLE001 - best-effort
            pass

    # Sort: relevant first, then partial, then irrelevant.
    chunks.sort(key=lambda c: _REL_RANK[c.relevance], reverse=True)
    state.retrieved = chunks
    state.coverage = coverage
    return state
