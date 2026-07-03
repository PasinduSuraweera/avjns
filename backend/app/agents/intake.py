"""Intake / Question-Planner Agent (SUPER PROMPT §3.2.4).

Decides the SINGLE next question to ask (or none), returning a structured
IntakeQuestion with tap-able options + a free-text fallback. One question per
turn, minimal, anonymity-preserving. This is the interactive/agentic intake.
"""
from __future__ import annotations

from pydantic import BaseModel

from .. import groq_client, prompts
from ..state import CaseState, GapKey, IntakeQuestion


class _IntakeOut(BaseModel):
    question: str | None = None
    options: list[str] = []
    allow_free_text: bool = True
    gap_key: GapKey = "other"
    rationale: str = ""


def run(state: CaseState) -> IntakeQuestion | None:
    """Return the next structured question to ask, or None if enough to guide."""
    state.log("intake")
    known = {
        "victim_age_band": state.classification.victim_age_band,
        "offender_relationship": state.classification.offender_relationship,
        "ongoing_or_past": state.facts.ongoing_or_past,
        "has_evidence": state.facts.has_evidence,
        "safety_now": state.facts.safety_now,
    }
    user = (
        f"Conversation so far:\n{state.transcript()}\n\n"
        f"Detected category: {state.classification.primary_category} "
        f"(confidence {state.classification.confidence})\n"
        f"Current risk: {state.risk.level}\n"
        f"Known facts (do NOT re-ask these): {known}\n\n"
        "Decide the single next question with options, or null if you can guide "
        "safely now."
    )
    try:
        out = groq_client.chat_json(
            prompts.with_language(prompts.INTAKE, state.language),
            user,
            _IntakeOut,
            reasoning_effort="minimal",  # simple next-question pick
        )
    except (ValueError, RuntimeError):
        return None
    if not out.question:
        return None
    return IntakeQuestion(
        question=out.question,
        options=[o for o in out.options if o.strip()][:4],
        allow_free_text=out.allow_free_text,
        gap_key=out.gap_key,
    )
