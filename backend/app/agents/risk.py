"""Risk Assessor Agent (SUPER PROMPT §3.2.5, §5).

Assigns Low/Medium/High/Critical with explicit reasons. Re-runs every turn.
Applies deterministic escalation rules on top of the LLM judgment so escalation
on sexual abuse / blackmail / violence / authority-imbalance / self-harm never
depends on the model alone.
"""
from __future__ import annotations

from .. import groq_client, prompts
from ..state import CaseState, RiskAssessment

_LEVEL_ORDER = {"low": 0, "medium": 1, "high": 2, "critical": 3}


def _max_level(a: str, b: str) -> str:
    return a if _LEVEL_ORDER[a] >= _LEVEL_ORDER[b] else b


def run(state: CaseState) -> CaseState:
    state.log("risk")
    text = state.transcript()

    try:
        risk = groq_client.chat_json(
            prompts.RISK, text, RiskAssessment, reasoning_effort="standard"
        )
    except (ValueError, RuntimeError):
        risk = RiskAssessment(level="medium", reasons=["assessment fallback"])

    # Deterministic escalation from safety signals (§5).
    signals = set(state.safety.signals)
    if state.safety.crisis_triggered:
        risk.level = "critical"
        if "crisis safety signal detected" not in risk.reasons:
            risk.reasons.append("crisis safety signal detected")

    crit_signals = {
        "self_harm", "immediate_danger", "medical_emergency",
        "ongoing_abuse", "imminent_blackmail", "trapped_with_abuser",
    }
    if signals & crit_signals:
        risk.level = _max_level(risk.level, "critical")

    # Offender authority over victim escalates (§5).
    rel = (state.classification.offender_relationship or "").lower()
    authority_terms = ["uncle", "father", "teacher", "boss", "employer",
                       "guardian", "parent", "stepfather", "principal", "coach"]
    if any(t in rel for t in authority_terms):
        risk.level = _max_level(risk.level, "high")
        note = "offender has authority over the victim"
        if note not in risk.reasons:
            risk.reasons.append(note)

    state.risk = risk
    return state
