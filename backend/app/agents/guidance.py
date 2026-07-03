"""Guidance / Responder Agent (SUPER PROMPT §3.2.7).

Drafts the conversational reply and, when ready, the structured FinalGuidance,
grounded ONLY in graded KB chunks. Soft-confirmation precedes full guidance.
Supports a revision pass driven by the Critic's revision_notes.
"""
from __future__ import annotations

import json

from .. import groq_client, prompts
from ..state import CaseState, FinalGuidance, GradedChunk


def _chunks_for_prompt(chunks: list[GradedChunk]) -> str:
    """Serialize the grounding chunks the model is allowed to use."""
    usable = [c for c in chunks if c.relevance in ("relevant", "partial")]
    if not usable:
        return "(no sufficiently relevant KB chunks were retrieved)"
    blocks = []
    for c in usable:
        content = c.content
        blocks.append(
            json.dumps(
                {
                    "id": c.id,
                    "relevance": c.relevance,
                    "instrument": content.get("instrument"),
                    "topic": content.get("topic"),
                    "summary": content.get("summary"),
                    "key_points": content.get("key_points"),
                    "institutions": content.get("institutions"),
                    "reporting_notes": content.get("reporting_notes"),
                    "requires_lawyer": content.get("requires_lawyer"),
                    "verify_note": content.get("verify_note"),
                    "sources": content.get("sources"),
                },
                ensure_ascii=False,
            )
        )
    return "\n".join(blocks)


def draft_reply(state: CaseState, revision_notes: str | None = None) -> str:
    """The single rich, markdown reply that is the user's complete guidance.

    Grounded ONLY in graded KB chunks; cites laws inline as
    "<instrument>, <what it is>". When `revision_notes` is set, this is a
    Critic-driven revision pass.
    """
    state.log("guidance:reply" if not revision_notes else "guidance:revise")
    sys_body = prompts.safety_preamble(state.language) + "\n\n" + prompts.GUIDANCE_REPLY
    if revision_notes:
        sys_body += prompts.GUIDANCE_REVISE_SUFFIX.format(revision_notes=revision_notes)
    sys = prompts.with_language(sys_body, state.language)
    prior = ""
    if revision_notes and state.draft_reply:
        prior = f"\n\nYOUR PREVIOUS (rejected) REPLY:\n{state.draft_reply}"

    # Is this a follow-up (the user has already received an assistant reply)?
    assistant_turns = sum(1 for m in state.messages if m.role == "assistant")
    followup_note = ""
    if assistant_turns > 0:
        followup_note = (
            "\n\nThis is a FOLLOW-UP turn. The user has already received earlier "
            "guidance in this conversation. ANSWER THEIR LATEST MESSAGE "
            "DIRECTLY and ONLY. Do NOT repeat or re-summarise the guidance you "
            "already gave. If their latest message is a new question, answer "
            "that question; if it adds detail, respond to what is new. Be brief."
        )

    user = (
        f"Conversation so far:\n{state.transcript()}\n\n"
        f">>> THE USER'S LATEST MESSAGE (answer THIS):\n{state.last_user_message()}\n\n"
        f"Classification: {state.classification.model_dump()}\n"
        f"Risk: {state.risk.model_dump()}\n"
        f"Coverage: {state.coverage}\n"
        f"KB chunks (grounding, use ONLY these for legal statements):\n"
        f"{_chunks_for_prompt(state.retrieved)}"
        f"{followup_note}"
        f"{prior}"
    )
    try:
        # The rich reply is the user's full guidance, give it ample headroom so
        # reasoning tokens never truncate the answer mid-sentence.
        reply = groq_client.chat(
            sys, user, temperature=0.4, max_tokens=4000, reasoning_effort="standard"
        )
    except (ValueError, RuntimeError):
        reply = (
            "Thank you for sharing this. I want to make sure I understand before "
            "I share any information. Could you tell me a little more about what "
            "is happening, in your own words?"
        )
    state.draft_reply = reply
    return reply


def draft_structured(state: CaseState, revision_notes: str | None = None) -> FinalGuidance:
    """Produce / revise the structured FinalGuidance, grounded in KB chunks."""
    state.log("guidance:structured" if not revision_notes else "guidance:revise")
    sys_body = (
        prompts.safety_preamble(state.language)
        + "\n\n"
        + prompts.GUIDANCE_STRUCTURED
    )
    if revision_notes:
        sys_body += prompts.GUIDANCE_REVISE_SUFFIX.format(revision_notes=revision_notes)
    sys = prompts.with_language(sys_body, state.language)

    prior = ""
    if revision_notes and state.draft_guidance is not None:
        prior = (
            "\n\nYOUR PREVIOUS (rejected) DRAFT:\n"
            + json.dumps(state.draft_guidance.model_dump(), ensure_ascii=False)
        )

    user = (
        f"Conversation:\n{state.transcript()}\n\n"
        f"Classification: {state.classification.model_dump()}\n"
        f"Risk: {state.risk.model_dump()}\n"
        f"Coverage: {state.coverage}\n"
        f"KB chunks (the ONLY permitted grounding for legal statements):\n"
        f"{_chunks_for_prompt(state.retrieved)}"
        f"{prior}"
    )
    guidance = groq_client.chat_json(
        sys, user, FinalGuidance, max_tokens=2200, reasoning_effort="standard"
    )

    # Backstop: ensure a disclaimer is always present (HARD RULE §7.10).
    if not guidance.disclaimer.strip():
        guidance.disclaimer = (
            "This is general legal information for navigation only, not legal "
            "advice, and not a guarantee of any outcome. Please verify contacts "
            "from official sources and consult a lawyer for your specific case."
        )
    state.draft_guidance = guidance
    return guidance
