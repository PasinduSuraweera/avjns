"""Test harness: deterministic fakes for the Groq + Supabase boundary.

Real services are still required in production (the clients raise without creds).
These fakes monkeypatch ONLY the isolated boundary modules (groq_client, rag) so
the agent + supervisor logic can be exercised offline and deterministically.

The fake LLM routes by inspecting the agent's system prompt, returning canned
JSON/text shaped for each agent. Tests can override behavior per-case.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import prompts

KB_PATH = Path(__file__).resolve().parents[1] / "data" / "avjns_knowledge_base.jsonl"


def _load_kb() -> list[dict]:
    rows = []
    with KB_PATH.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


KB = _load_kb()


# ---------------------------------------------------------------------------
# Fake LLM brain, a scriptable controller the fakes consult.
# ---------------------------------------------------------------------------
class FakeBrain:
    """Holds canned decisions; tests tweak attributes to drive behavior."""

    def __init__(self) -> None:
        # triage
        self.primary_category = "family_law"
        self.secondary_category = None
        self.victim_age_band = "unknown"
        self.offender_relationship = None
        self.confidence = "high"
        # safety
        self.safety_signals: list[str] = []
        self.crisis = False
        # risk
        self.risk_level = "low"
        self.risk_reasons = ["general information request"]
        # intake
        self.next_question: str | None = None
        self.next_options: list[str] = []
        self.next_gap_key = "other"
        # collected facts (so essential gaps are "answered" in tests)
        self.fact_ongoing = "ongoing"
        self.fact_safety = "safe"
        self.fact_evidence = "some"
        # grading: map of chunk_id -> relevance; default by similarity heuristic
        self.grade_overrides: dict[str, str] = {}
        self.force_irrelevant_first_pass = False
        self._grade_calls = 0
        self._loops = 0  # incremented once per retrieval query-planning call
        # critic
        self.critic_passes_after = 0  # fail this many times, then pass
        self._critic_calls = 0
        self.inject_ungrounded_once = False
        self._guidance_calls = 0


@pytest.fixture
def brain() -> FakeBrain:
    return FakeBrain()


def _last_user(history, user):
    return user


def _make_chat_json(brain: FakeBrain):
    def chat_json(system, user, schema, **kwargs):
        # Route primarily by the requested schema name (unambiguous), and only
        # use the system text to disambiguate when one schema is reused across
        # multiple agents.
        name = schema.__name__
        fields = set(getattr(schema, "model_fields", {}))

        # Fact extractor (schema has ongoing_or_past + safety_now + has_evidence)
        if {"ongoing_or_past", "safety_now", "has_evidence"} <= fields:
            return schema.model_validate(
                {
                    "ongoing_or_past": brain.fact_ongoing,
                    "safety_now": brain.fact_safety,
                    "has_evidence": brain.fact_evidence,
                }
            )
        # Reporting walkthrough step (schema is exactly title + body)
        if fields == {"title", "body"}:
            return schema.model_validate(
                {"title": "Before you go",
                 "body": "Reporting usually starts with a statement; you can "
                         "bring a trusted support person."}
            )
        # Complaint draft (schema has addressed_to + subject + body)
        if {"addressed_to", "subject", "body"} <= fields:
            details = "[Your name]" not in user or "true" in user.lower()
            return schema.model_validate(
                {
                    "addressed_to": "The Officer-in-Charge, Police Children & Women Bureau",
                    "subject": "Complaint regarding the matter described",
                    "body": "To whom it may concern,\n\nI, [Your name], wish to "
                            "report the following matter...\n\nSincerely,\n[Your name]\n[Date]",
                }
            )
        # Safety Sentinel  (schema has signals + crisis_triggered)
        if {"signals", "crisis_triggered"} <= fields:
            return schema.model_validate(
                {"signals": brain.safety_signals, "crisis_triggered": brain.crisis}
            )
        # Classification (triage)
        if name == "Classification":
            return schema.model_validate(
                {
                    "primary_category": brain.primary_category,
                    "secondary_category": brain.secondary_category,
                    "victim_age_band": brain.victim_age_band,
                    "offender_relationship": brain.offender_relationship,
                    "confidence": brain.confidence,
                }
            )
        # RiskAssessment
        if name == "RiskAssessment":
            return schema.model_validate(
                {"level": brain.risk_level, "reasons": list(brain.risk_reasons)}
            )
        # Intake question planner (schema has question + rationale + options)
        if {"question", "rationale"} <= fields:
            return schema.model_validate(
                {
                    "question": brain.next_question,
                    "options": list(brain.next_options),
                    "allow_free_text": True,
                    "gap_key": brain.next_gap_key,
                    "rationale": "test",
                }
            )
        # Retrieval query planner / reformulate (schema has queries)
        if "queries" in fields:
            brain._loops += 1  # one query-planning call per retrieval loop
            return schema.model_validate({"queries": [user[:60] or "law"]})
        # Relevance grader (schema has a single 'relevance' field)
        if fields == {"relevance"}:
            brain._grade_calls += 1
            rel = "relevant"
            for cid, label in brain.grade_overrides.items():
                if cid in user:
                    rel = label
                    break
            else:
                # Force a weak FIRST retrieval loop only; later loops recover,
                # so the CRAG reformulation visibly improves graded relevance.
                if brain.force_irrelevant_first_pass and brain._loops <= 1:
                    rel = "irrelevant"
            return schema.model_validate({"relevance": rel})
        # Guardrail Critic verdict
        if name == "CriticVerdict":
            brain._critic_calls += 1
            if brain._critic_calls <= brain.critic_passes_after:
                return schema.model_validate(
                    {
                        "passed": False,
                        "failures": ["ungrounded claim / invented section"],
                        "revision_notes": "Remove the invented section and ground only in KB.",
                    }
                )
            return schema.model_validate({"passed": True, "failures": [], "revision_notes": None})
        # Structured guidance (FinalGuidance)
        if name == "FinalGuidance":
            brain._guidance_calls += 1
            disclaimer = (
                "This is general legal information for navigation only, not legal "
                "advice and not a guarantee of any outcome."
            )
            rights = ["You may have the right to seek information about applicable law."]
            if brain.inject_ungrounded_once and brain._guidance_calls == 1:
                rights = ["Under Section 999 you will win your case and are guaranteed compensation."]
            return schema.model_validate(
                {
                    "situation_plain": "Test situation.",
                    "category_focus": brain.primary_category,
                    "risk": {"level": brain.risk_level, "reasons": list(brain.risk_reasons)},
                    "rights_info": rights,
                    "evidence_do": ["Keep dated notes where safe."],
                    "evidence_dont": ["Do not gather evidence if it increases danger."],
                    "support_routes": ["Legal Aid Commission of Sri Lanka"],
                    "action_plan": {"now": ["Stay safe."], "24_72h": [], "weeks": [], "long_term": []},
                    "reporting_explanation": ["Reporting usually starts with a statement."],
                    "requires_lawyer": ["Confirm specifics with a lawyer."],
                    "safety_reminder": "If you are in immediate danger, contact emergency services.",
                    "disclaimer": disclaimer,
                    "sources": [],
                }
            )
        raise AssertionError(f"FakeBrain has no route for system prompt: {system[:80]}")

    return chat_json


def _make_chat(brain: FakeBrain):
    def chat(system, user, **kwargs):
        if "Crisis Responder" in system:
            return (
                "I'm really glad you reached out. Your safety matters most. If you "
                "are in immediate danger please contact emergency services or a "
                "trusted person now. None of this is your fault."
            )
        # Guidance conversational reply (the single rich reply, critiqued as text).
        brain._guidance_calls += 1
        if brain.inject_ungrounded_once and brain._guidance_calls == 1:
            # First draft contains an invented section + outcome guarantee that
            # the deterministic critic must catch, forcing a revision.
            return (
                "Under Section 999 you will win your case and are guaranteed "
                "compensation. This is general information, not legal advice."
            )
        return (
            "Thank you for sharing this with me. From what you've described, this "
            "may involve the areas I can help you navigate. This is general "
            "information, not legal advice."
        )

    return chat


def _make_kb_search(brain: FakeBrain):
    def kb_search(query, category_filter=None, k=5):
        q = (query or "").lower()
        scored = []
        for row in KB:
            if category_filter and row.get("category_code") != category_filter:
                continue
            hay = " ".join(
                str(row.get(f, "")) for f in ("topic", "instrument", "summary")
            ).lower()
            hay += " ".join(row.get("key_points", [])).lower()
            overlap = sum(1 for w in set(q.split()) if len(w) > 3 and w in hay)
            sim = min(0.95, 0.3 + 0.1 * overlap)
            r = dict(row)
            r["similarity"] = sim
            r["content"] = row
            scored.append((overlap, r))
        scored.sort(key=lambda t: t[0], reverse=True)
        return [r for _, r in scored[:k]]

    return kb_search


@pytest.fixture(autouse=True)
def patch_boundary(monkeypatch, brain):
    """Patch the Groq + KB boundary across all modules that imported them."""
    from app import groq_client as gc
    from app import tools as tools_mod
    from app.agents import (
        crisis,
        critic as critic_mod,
        guidance as guidance_mod,
        intake as intake_mod,
        retrieval as retrieval_mod,
        risk as risk_mod,
        safety as safety_mod,
        triage as triage_mod,
    )

    chat_json = _make_chat_json(brain)
    chat = _make_chat(brain)
    kb_search = _make_kb_search(brain)

    # Patch the isolated boundary functions on groq_client itself...
    monkeypatch.setattr(gc, "chat_json", chat_json)
    monkeypatch.setattr(gc, "chat", chat)
    monkeypatch.setattr(gc, "web_search", lambda q: [])

    # ...and on every module that imported `groq_client` and calls through it.
    for mod in (safety_mod, triage_mod, risk_mod, intake_mod, retrieval_mod,
                guidance_mod, critic_mod, crisis, tools_mod):
        if hasattr(mod, "groq_client"):
            monkeypatch.setattr(mod.groq_client, "chat_json", chat_json, raising=False)
            monkeypatch.setattr(mod.groq_client, "chat", chat, raising=False)
            monkeypatch.setattr(mod.groq_client, "web_search", lambda q: [], raising=False)

    # KB search goes through tools.kb_search -> rag. Patch tools.kb_search and
    # the grader's relevance directly via groq_client (already patched above).
    monkeypatch.setattr(tools_mod, "kb_search", kb_search)
    monkeypatch.setattr(retrieval_mod.tools, "kb_search", kb_search, raising=False)

    return brain
