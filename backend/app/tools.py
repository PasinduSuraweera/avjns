"""Agent-callable tools (SUPER PROMPT §3.3).

ONLY: kb_search, grade_relevance, web_search.
Deliberately ABSENT: any tool that files, sends, contacts, stores, deletes, or
decides on the user's behalf. The system reasons, routes, retrieves, asks, and
self-checks, it never acts.
"""
from __future__ import annotations

from . import groq_client, rag
from .state import GradedChunk, Relevance

# Map the 1-based category labels used by Classification to KB category_code.
CATEGORY_CODE = {
    "child_protection": 1,
    "womens_rights": 2,
    "family_law": 3,
    "unknown": None,
}


def kb_search(
    query: str, category_filter: int | None = None, k: int = 5
) -> list[dict]:
    """Supabase pgvector retrieval. Returns raw KB rows with `similarity`."""
    return rag.match_kb_entries(query, k=k, filter_category=category_filter)


# Similarity thresholds for grading a retrieved chunk from its pgvector cosine
# score. Tuned for all-MiniLM-L6-v2. These decide relevant / partial / irrelevant
# without any LLM call.
_SIM_RELEVANT = 0.55
_SIM_PARTIAL = 0.38


def grade_relevance(query: str, chunk: dict) -> Relevance:
    """Grade a retrieved chunk's relevance from its cosine SIMILARITY score.

    This is deterministic and LLM-FREE by design. The previous implementation
    made one Groq call per chunk, per query, per CRAG loop, which, with k=5 and
    multiple queries/loops, meant dozens of LLM calls in a single guidance turn.
    That was the dominant cause of both latency (~90s) and fast API-quota burn.
    The pgvector cosine score already ranks relevance well for this KB, so we
    grade from it directly. The guidance model still only cites chunks that are
    passed to it, so grounding is unchanged.
    """
    sim = chunk.get("similarity")
    if isinstance(sim, (int, float)):
        if sim >= _SIM_RELEVANT:
            return "relevant"
        if sim >= _SIM_PARTIAL:
            return "partial"
    return "irrelevant"


def web_search(query: str) -> list[dict]:
    """Groq browser/web-search tool. Retrieval Agent only; results flagged
    'verify' by the caller. Never used to generate legal conclusions (§3.3)."""
    return groq_client.web_search(query)


def to_graded_chunk(row: dict, relevance: Relevance) -> GradedChunk:
    """Build a GradedChunk from a raw KB row + its relevance label."""
    content = row.get("content")
    if not isinstance(content, dict):
        # row came straight from RPC columns; reconstruct a content dict.
        content = {
            "id": row.get("id"),
            "category": row.get("category"),
            "topic": row.get("topic"),
            "instrument": row.get("instrument"),
            "summary": row.get("summary"),
            "sources": row.get("sources", []),
        }
    return GradedChunk(
        id=row.get("id", content.get("id", "unknown")),
        relevance=relevance,
        content=content,
        score=row.get("similarity"),
    )
