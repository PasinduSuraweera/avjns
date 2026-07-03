"""Triage / Classifier Agent (SUPER PROMPT §3.2.3, §5).

Infers primary/secondary category, victim age band, offender relationship, and
confidence. Re-runs as the story evolves. Applies the hard priority rules, most
importantly the under-18 override, which is enforced deterministically here so it
cannot be lost to model variance.
"""
from __future__ import annotations

import re

from pydantic import BaseModel

from .. import groq_client, prompts
from ..state import CaseState, Classification

# Deterministic under-18 cues. The under-18 override ALWAYS wins (§5), so we
# enforce it in code rather than trusting the model alone.
_UNDER_18_PATTERNS = [
    r"\bi['’]?m (\d{1,2})\b",
    r"\bi am (\d{1,2})\b",
    r"\bage[d]? (\d{1,2})\b",
    r"\b(\d{1,2}) years? old\b",
]
_CHILD_WORDS = ["my child", "my son", "my daughter", "a child", "minor", "student",
                "schoolgirl", "schoolboy", "පාසල්", "දරුවා", "දරුවෙක්"]

# Words that already reveal the victim's gender, so we don't ask redundantly.
# (We never need name/NIC; age band + gender are routing context, not PII.)
_GENDER_WORDS = ["woman", "women", "girl", "wife", "mother", "she", "her",
                 "man", "men", "boy", "husband", "father", "he", "him",
                 "ගැහැණු", "කාන්තා", "පිරිමි", "බිරිඳ", "සැමියා"]


def _gender_known(text: str) -> bool:
    low = text.lower()
    return any(re.search(rf"\b{re.escape(w)}\b", low) for w in _GENDER_WORDS)


class _Facts(BaseModel):
    ongoing_or_past: str | None = None   # "ongoing" | "recent" | "past" | null
    safety_now: str | None = None        # "safe" | "unsafe" | "unsure" | null
    has_evidence: str | None = None      # "yes" | "no" | "some" | null


_FACTS_SYS = (
    "From the conversation, extract ONLY what the user has actually stated or "
    "clearly implied. Do not guess. Return ONLY JSON: "
    '{"ongoing_or_past": "ongoing"|"recent"|"past"|null, '
    '"safety_now": "safe"|"unsafe"|"unsure"|null, '
    '"has_evidence": "yes"|"no"|"some"|null}. '
    "Use null when the user has not indicated it."
)


def _extract_facts(state: CaseState, transcript: str) -> None:
    try:
        f = groq_client.chat_json(
            _FACTS_SYS, transcript, _Facts, reasoning_effort="minimal"
        )
    except (ValueError, RuntimeError):
        return
    # Only fill (never clear) so earlier answers persist.
    if f.ongoing_or_past and state.facts.ongoing_or_past is None:
        state.facts.ongoing_or_past = f.ongoing_or_past
    if f.safety_now and state.facts.safety_now is None:
        state.facts.safety_now = f.safety_now
    if f.has_evidence and state.facts.has_evidence is None:
        state.facts.has_evidence = f.has_evidence


def _detect_under_18(text: str) -> bool:
    low = text.lower()
    for pat in _UNDER_18_PATTERNS:
        for m in re.finditer(pat, low):
            try:
                age = int(m.group(1))
                if age < 18:
                    return True
            except (ValueError, IndexError):
                continue
    return any(w in low for w in _CHILD_WORDS)


def run(state: CaseState) -> CaseState:
    state.log("triage")
    text = state.transcript()

    try:
        cls = groq_client.chat_json(
            prompts.TRIAGE, text, Classification, reasoning_effort="standard"
        )
    except (ValueError, RuntimeError):
        cls = Classification()  # unknown / low

    # Deterministic under-18 override (§5: child protection always wins).
    if _detect_under_18(state.last_user_message()) or _detect_under_18(text):
        if cls.primary_category != "child_protection":
            # demote whatever was primary to secondary if meaningful
            if cls.primary_category not in ("child_protection", "unknown"):
                cls.secondary_category = cls.secondary_category or cls.primary_category
            cls.primary_category = "child_protection"
        cls.victim_age_band = "under_18"
        if cls.confidence == "low":
            cls.confidence = "medium"

    state.classification = cls

    # Re-derive the collected facts from the whole transcript every turn. This
    # is stateless and robust: as the user answers intake questions in plain
    # language, their answers populate facts so the same gap is not re-asked.
    _extract_facts(state, text)

    # Record demographic gaps that change routing/guidance but are NOT PII, so
    # the Intake agent can gently ask before guiding. Age band drives the
    # under-18 / child-protection split; gender drives women's-rights routing.
    full_text = text
    gaps: list[str] = []
    if cls.victim_age_band == "unknown":
        gaps.append(
            "victim's age band (under 18 vs adult), needed for correct "
            "child-protection vs adult routing"
        )
    if not _gender_known(full_text):
        gaps.append(
            "victim's gender, relevant for women's-rights / gender-based "
            "protections, if the user is comfortable sharing"
        )
    # Keep any pre-existing gaps, add the new ones without duplicates.
    for g in gaps:
        if g not in state.info_gaps:
            state.info_gaps.append(g)
    return state
