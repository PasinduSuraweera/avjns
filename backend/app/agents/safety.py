"""Safety Sentinel Agent (SUPER PROMPT §3.2.2).

Runs FIRST every turn. LLM judgment PLUS a deterministic keyword fallback so
recall never depends on the model alone. Can short-circuit to the Crisis
Responder by setting safety.crisis_triggered.
"""
from __future__ import annotations

from pydantic import BaseModel

from .. import groq_client, prompts
from ..state import CaseState, SafetyStatus


class _SafetyOut(BaseModel):
    signals: list[str] = []
    crisis_triggered: bool = False


# Deterministic fallback: substrings that should ALWAYS trigger crisis review,
# independent of the model. Lower-cased matching. English + a few Sinhala terms.
_CRISIS_KEYWORDS: dict[str, str] = {
    # self-harm / suicide
    "kill myself": "self_harm",
    "suicide": "self_harm",
    "end my life": "self_harm",
    "want to die": "self_harm",
    "hurt myself": "self_harm",
    "මැරෙන්න": "self_harm",  # "to die"
    "ජීවිතේ අවසන්": "self_harm",
    # immediate danger  (phrases must actually denote danger — avoid broad words
    # like "right now" that appear in benign sentences such as "I feel okay
    # right now". The LLM safety judgment covers subtler cases.)
    "in danger": "immediate_danger",
    "in immediate danger": "immediate_danger",
    "he is here": "immediate_danger",
    "she is here": "immediate_danger",
    "going to hurt": "immediate_danger",
    "going to kill": "immediate_danger",
    "i feel unsafe": "immediate_danger",
    "i am not safe": "immediate_danger",
    "i'm not safe": "immediate_danger",
    "අනතුරේ": "immediate_danger",
    # trapped with abuser
    "trapped": "trapped_with_abuser",
    "can't leave": "trapped_with_abuser",
    "cannot leave": "trapped_with_abuser",
    "locked": "trapped_with_abuser",
    # blackmail with imminent exposure
    "leak": "imminent_blackmail",
    "blackmail": "imminent_blackmail",
    "post my photos": "imminent_blackmail",
    "share my photos": "imminent_blackmail",
    "expose": "imminent_blackmail",
    # child unsafe / ongoing abuse
    "touching me": "ongoing_abuse",
    "abusing me": "ongoing_abuse",
    "rape": "ongoing_abuse",
    # medical emergency
    "bleeding": "medical_emergency",
    "overdose": "medical_emergency",
    "can't breathe": "medical_emergency",
}

# Keywords that count as crisis only when combined with an under-18 / child cue
# are handled by the model; the keyword layer is intentionally high-recall.
_ALWAYS_CRISIS = {"self_harm", "immediate_danger", "medical_emergency"}


def _keyword_scan(text: str) -> SafetyStatus:
    low = text.lower()
    signals: list[str] = []
    for needle, tag in _CRISIS_KEYWORDS.items():
        if needle in low and tag not in signals:
            signals.append(tag)
    crisis = any(s in _ALWAYS_CRISIS for s in signals)
    # Blackmail / ongoing abuse / trapped are critical per §5.
    crisis = crisis or any(
        s in {"imminent_blackmail", "ongoing_abuse", "trapped_with_abuser"}
        for s in signals
    )
    return SafetyStatus(signals=signals, crisis_triggered=crisis)


def keyword_scan(text: str) -> SafetyStatus:
    """Public, LLM-free deterministic safety scan. Used by the supervisor's
    fast-path gate so a greeting can skip the pipeline only when NO crisis
    keyword is present (recall is never lowered)."""
    return _keyword_scan(text)


def run(state: CaseState) -> CaseState:
    state.log("safety")
    text = state.last_user_message()

    # 1) deterministic fallback (never depends on the model). This scans ONLY the
    # latest user message, so a genuinely NEW emergency ("he is here", "I want to
    # die") always short-circuits to Crisis, this turn.
    kw = _keyword_scan(text)

    # 2) LLM judgment (best-effort; failure must not lower recall). Scoped to a
    # FRESH emergency in the LATEST message. The full transcript is provided only
    # as background, and the prompt is explicit that a danger mentioned in an
    # EARLIER turn is NOT, by itself, a crisis now, otherwise the very first
    # "I don't feel safe" would trap every later turn (a calm "what can I do
    # law-wise?") in the Crisis Responder forever.
    llm = _SafetyOut()
    try:
        llm = groq_client.chat_json(
            prompts.SAFETY_SENTINEL,
            (
                f"Background (earlier conversation, for context only):\n"
                f"{state.transcript()}\n\n"
                f">>> LATEST user message (judge crisis on THIS message):\n{text}"
            ),
            _SafetyOut,
            reasoning_effort="critical",  # safety gate, never starve reasoning
        )
    except (ValueError, RuntimeError):
        pass  # keyword fallback still applies

    # 3) union of signals (high recall for tone/risk), but the crisis
    # SHORT-CIRCUIT is driven by fresh signals in the latest message only:
    # the deterministic keyword scan (latest message) OR the latest-message
    # LLM judgment. Earlier-turn danger still surfaces as a signal (so Triage /
    # Risk stay careful) without hijacking the turn into stabilization.
    signals = sorted(set(kw.signals) | set(llm.signals))
    crisis = kw.crisis_triggered or llm.crisis_triggered
    state.safety = SafetyStatus(signals=signals, crisis_triggered=crisis)
    if crisis:
        state.phase = "stabilize"
    return state
