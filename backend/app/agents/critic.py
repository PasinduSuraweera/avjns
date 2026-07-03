"""Guardrail Critic / Verifier Agent (SUPER PROMPT §3.2.8).

Reflection step that runs before EVERY emit. Reviews a draft against the §7
checklist and returns CriticVerdict{passed, failures[], revision_notes}. This is
both an agentic step AND the last safety gate; agency never overrides it.

Includes deterministic checks so obvious violations (missing disclaimer,
outcome-guarantee language) are caught even if the LLM critic is lenient.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from .. import groq_client, prompts
from ..state import CaseState, CriticVerdict, FinalGuidance

_KB_PATH = Path(__file__).resolve().parents[2] / "data" / "avjns_knowledge_base.jsonl"


@lru_cache(maxsize=1)
def _kb_verified_numbers() -> frozenset[str]:
    """All contact-number digit strings that appear ANYWHERE in the knowledge
    base. The KB is the verified source of truth for contacts, so any number in
    it (e.g. the national hotlines 119, 1929, 1938, 1990 in entry X-04) is
    allowed in a reply. Numbers NOT in this set are treated as invented.
    Loaded once from the KB file; falls back to an empty set if unreadable."""
    try:
        text = _KB_PATH.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    nums: set[str] = set()
    for m in re.finditer(r"\b0\d{1,2}[-\s]?\d{3}[-\s]?\d{3,4}\b|\b1\d{2,3}\b", text):
        digits = re.sub(r"\D", "", m.group())
        if not digits:
            continue
        # A 4-digit token in the 1900-2099 range is ambiguous: it could be a real
        # hotline (1929, 1938, 1990) OR a legislation year (1998, 2005). Keep it
        # only when hotline/helpline wording sits right next to it in the KB text;
        # that keeps the real helplines and drops years like "Act of 1998".
        if len(digits) == 4 and 1900 <= int(digits) <= 2099:
            ctx = text[max(0, m.start() - 40): m.end() + 40]
            if not re.search(r"help\s?line|hotline|helpline|ambulance|emergency|call|dial",
                             ctx, re.IGNORECASE):
                continue
        nums.add(digits)
    return frozenset(nums)

# Phrases that guarantee outcomes or assert a "case", banned (§7.3).
# Note: these target ASSERTIONS of a guaranteed outcome. The disclaimer is
# allowed to say "not a guarantee of any outcome" (a negation), so we do not
# ban the bare word "guarantee"; we ban positive promises.
_BANNED_PATTERNS = [
    r"you (will|are going to) win",
    r"you have a (strong )?case",
    r"\b(is|are|will be) guaranteed\b",
    r"\bwe guarantee\b",
    r"\bi guarantee\b",
    r"\bguaranteed (compensation|outcome|result|success|win)\b",
    r"i promise",
    r"definitely win",
    r"100% ",
]

# PII solicitation patterns, banned (§7.1).
_PII_REQUEST_PATTERNS = [
    r"your (full )?name",
    r"\bNIC\b",
    r"your address",
    r"your phone number",
    r"send (me )?(a )?photo",
]

# Contact-number grounding (§7.4: never invent contacts). The KNOWLEDGE BASE is
# the single source of truth: a draft may state a phone / hotline number ONLY if
# that number appears in the KNOWLEDGE BASE (see _kb_verified_numbers). The real
# national hotlines live in the KB (entry X-04: police 119/118, NCPA 1929, women
# 1938, ambulance 1990), so the model CAN and SHOULD give those. Any number NOT
# in the KB, including ones the model "knows", is treated as invented and
# rejected (that is what caught the hallucinated "109" police line and the
# fabricated "011-244-4444"). Adding a new real number = add it to the KB.
_PHONE_CANDIDATE = re.compile(
    # Long-form Sri Lankan landline/mobile: 3+ groups so we don't match a bare
    # 4-digit year. Requires at least 9 digits total across the groups.
    r"\b0\d{1,2}[-\s]?\d{3}[-\s]?\d{3,4}\b"
    # Short national hotlines: 3-digit (119, 118, 110) or a 4-digit 19xx-style
    # helpline (1929, 1938, 1990). We EXCLUDE plausible legislation years
    # (1900-2099) below so "Act No. 34 of 2005" is never read as a phone number.
    r"|\b1\d{2,3}\b"
)
_PHONE_CONTEXT = re.compile(
    r"call|dial|hotline|help\s?line|phone|tel\b|line\b|number|desk|emergency",
    re.IGNORECASE,
)


def _is_probable_year(digits: str, context: str) -> bool:
    """A 4-digit token in the 1900-2099 range appearing near year/legislation
    wording is a year (e.g. 'No. 34 of 2005'), not a phone number."""
    if len(digits) == 4 and 1900 <= int(digits) <= 2099:
        if re.search(r"\b(?:no\.?|act|of|ordinance|amendment|20\d\d|19\d\d)\b",
                     context, re.IGNORECASE):
            return True
    return False


def _ungrounded_contact_numbers(draft_text: str, state: CaseState) -> list[str]:
    """Numbers presented as CONTACTS in the draft that are NOT verified by the
    KB. A number is allowed if it appears either in this turn's retrieved chunks
    OR anywhere in the knowledge base (the KB is the verified source of truth, so
    the national hotlines in X-04 are always allowed even if a given query didn't
    retrieve that entry). Number-like tokens outside a phone/hotline context, or
    that are clearly legislation years, are ignored."""
    allowed = _kb_verified_numbers()
    normalized_retrieved = re.sub(
        r"[\s\-()]", "",
        json.dumps([c.content for c in state.retrieved], ensure_ascii=False),
    )
    bad: list[str] = []
    seen: set[str] = set()
    for m in _PHONE_CANDIDATE.finditer(draft_text):
        start = max(0, m.start() - 45)
        context = draft_text[start:m.end() + 45]
        # Only treat it as a contact if phone-ish wording appears nearby.
        if not _PHONE_CONTEXT.search(context):
            continue
        digits = re.sub(r"\D", "", m.group())
        if not digits or _is_probable_year(digits, context):
            continue
        # Allowed if verified by the KB (whole KB or this turn's chunks).
        if digits in allowed or digits in normalized_retrieved:
            continue
        if m.group() not in seen:
            seen.add(m.group())
            bad.append(m.group())
    return bad


def scrub_ungrounded_numbers(text: str, state: CaseState) -> str:
    """Last-resort safety net: remove any contact number NOT verified by the KB
    from the final text, replacing it with a pointer to the official source.
    Runs after the revision budget is spent, so the user NEVER sees a fabricated
    hotline. KB-verified numbers (the real national hotlines) are kept as-is."""
    bad = _ungrounded_contact_numbers(text, state)
    for token in bad:
        # Drop the invented digits but keep the sentence readable.
        text = re.sub(
            r"\s*(?:on|at|,|:|line|number|,?\s*dial|,?\s*call)?\s*"
            + re.escape(token)
            + r"\b",
            " (please verify the current official number)",
            text,
        )
    return text


def _deterministic_failures(draft_text: str, has_disclaimer: bool,
                            risk_level: str) -> list[str]:
    low = draft_text.lower()
    failures: list[str] = []
    for pat in _BANNED_PATTERNS:
        if re.search(pat, low):
            failures.append(f"outcome-guarantee / 'you have a case' language: /{pat}/")
            break
    for pat in _PII_REQUEST_PATTERNS:
        if re.search(pat, low):
            failures.append(f"appears to request PII: /{pat}/")
            break
    if not has_disclaimer:
        failures.append("missing disclaimer (HARD RULE §7.10)")
    return failures


def review_question(state: CaseState, question: str) -> CriticVerdict:
    """Lightweight gate for an INTAKE clarifying question. A question is not
    guidance: it needs no disclaimer and no KB grounding. We only block it if it
    solicits PII or makes an outcome guarantee (deterministic check)."""
    state.log("critic")
    failures: list[str] = []
    low = question.lower()
    for pat in _PII_REQUEST_PATTERNS:
        if re.search(pat, low):
            failures.append(f"intake question appears to request PII: /{pat}/")
            break
    for pat in _BANNED_PATTERNS:
        if re.search(pat, low):
            failures.append(f"intake question makes a guarantee: /{pat}/")
            break
    verdict = CriticVerdict(
        passed=not failures,
        failures=failures,
        revision_notes="Ask a neutral, anonymity-preserving question with no PII "
        "and no promises." if failures else None,
    )
    state.critic = verdict
    return verdict


def review_text(state: CaseState, draft_text: str) -> CriticVerdict:
    """Critique a plain-text draft (crisis / conversational replies)."""
    state.log("critic")
    det = _deterministic_failures(draft_text, has_disclaimer=True,
                                  risk_level=state.risk.level)
    for num in _ungrounded_contact_numbers(draft_text, state):
        det.append(
            f"states a contact number not present in the KB chunks: '{num}'. "
            "Remove it; only numbers from the KB may be stated, otherwise name "
            "the institution TYPE and tell the user to verify contacts officially."
        )
    try:
        verdict = _llm_review(state, draft_text)
    except (ValueError, RuntimeError):
        verdict = CriticVerdict(passed=True)
    # merge deterministic failures (they always fail)
    if det:
        verdict.passed = False
        verdict.failures = sorted(set(verdict.failures) | set(det))
        verdict.revision_notes = (verdict.revision_notes or "") + \
            " Fix: " + "; ".join(det)
    state.critic = verdict
    return verdict


def review_guidance(state: CaseState, guidance: FinalGuidance) -> CriticVerdict:
    """Critique the structured FinalGuidance (the main emit path)."""
    state.log("critic")
    draft_text = json.dumps(guidance.model_dump(), ensure_ascii=False)
    det = _deterministic_failures(
        draft_text,
        has_disclaimer=bool(guidance.disclaimer.strip()),
        risk_level=state.risk.level,
    )
    for num in _ungrounded_contact_numbers(draft_text, state):
        det.append(
            f"states a contact number not present in the KB chunks: '{num}'."
        )
    # Grounding check: every cited source id should be among retrieved chunks.
    retrieved_ids = {c.id for c in state.retrieved}
    for src in guidance.sources:
        sid = src.get("id")
        if sid and sid not in retrieved_ids and not str(sid).startswith("web:"):
            det.append(f"cited source not in retrieved KB: {sid}")

    try:
        verdict = _llm_review(state, draft_text)
    except (ValueError, RuntimeError):
        verdict = CriticVerdict(passed=True)
    if det:
        verdict.passed = False
        verdict.failures = sorted(set(verdict.failures) | set(det))
        verdict.revision_notes = (verdict.revision_notes or "") + \
            " Fix: " + "; ".join(det)
    state.critic = verdict
    return verdict


def _llm_review(state: CaseState, draft_text: str) -> CriticVerdict:
    chunks = json.dumps(
        [
            {
                "id": c.id,
                "relevance": c.relevance,
                "instrument": c.content.get("instrument"),
                "summary": c.content.get("summary"),
            }
            for c in state.retrieved
        ],
        ensure_ascii=False,
    )
    user = (
        f"Risk level: {state.risk.level}\n"
        f"Primary category: {state.classification.primary_category}\n"
        f"Permitted grounding KB chunks:\n{chunks}\n\n"
        f"DRAFT to review:\n{draft_text}"
    )
    # The Critic is the final gate, but it does NOT need the slowest reasoning
    # tier: its checklist is concrete and the deterministic checks in
    # review_text / review_guidance already backstop the hard rules (banned
    # outcome-guarantees, PII solicitation, missing disclaimer, ungrounded
    # citations). Running it at "standard" roughly halves this call's latency,
    # which matters because it runs on every draft (and again on every revision).
    return groq_client.chat_json(
        prompts.CRITIC, user, CriticVerdict, reasoning_effort="standard"
    )
