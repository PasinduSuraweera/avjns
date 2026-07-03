"""Navigation Agent — post-output agency (the 'navigation' in AVJNS).

After guidance is delivered, the system does not just stop. It offers concrete
next steps (an action menu), and when the user picks one it routes into a
focused sub-flow: a stepped reporting walkthrough, evidence help, institution
matching, or support for the fear of reporting. Grounded in the same KB.
"""
from __future__ import annotations

from pydantic import BaseModel

from .. import groq_client, prompts
from ..agents.guidance import _chunks_for_prompt
from ..state import ActionOption, CaseState, ComplaintDraft, ReportingStep

REPORTING_TOTAL_STEPS = 4

# Stable action ids the supervisor routes on.
ACTION_REPORT = "report_how"
ACTION_EVIDENCE = "evidence_help"
ACTION_INSTITUTION = "which_institution"
ACTION_AFRAID = "afraid_to_report"
ACTION_LAWYER = "find_lawyer"
ACTION_DRAFT = "draft_complaint"       # autonomously draft a complaint letter
ACTION_DRAFT_DETAILS = "draft_with_details"  # re-draft offering personal details

# Family-law / process-oriented next steps (no crime to "report").
ACTION_PROCESS = "explain_process"      # how the court/legal process generally works
ACTION_DOCUMENTS = "documents_needed"   # documents / records that may be needed
ACTION_RIGHTS = "know_my_rights"        # what rights/entitlements may apply


def build_action_menu(state: CaseState) -> list[ActionOption]:
    """Next-step menu, genuinely tailored to the case's CATEGORY and RISK, so the
    options fit the situation instead of always offering crime-reporting steps.

    - family_law (a process question, no crime to report): explain the process,
      documents that may be needed, rights/entitlements, draft a letter/request,
      find legal help. It does NOT offer "preserve evidence" or "I'm scared to
      report", which only make sense for an offence.
    - child_protection / womens_rights (an offence / safety matter): report,
      preserve evidence, which institution, draft a complaint, find legal help,
      and (when there is real risk) "I'm scared to report".
    - unknown: a minimal, neutral set that fits any follow-up.
    """
    si = state.language == "si"

    def lbl(en: str, sin: str) -> str:
        return sin if si else en

    def opt(action_id: str, en: str, sin: str) -> ActionOption:
        return ActionOption(id=action_id, label=lbl(en, sin))

    cat = state.classification.primary_category
    risky = state.risk.level in ("high", "critical", "medium")

    if cat == "family_law":
        menu = [
            opt(ACTION_PROCESS, "How does the process work?",
                "ක්‍රියාවලිය ක්‍රියාත්මක වන්නේ කෙසේද?"),
            opt(ACTION_DOCUMENTS, "Documents I may need",
                "මට අවශ්‍ය විය හැකි ලේඛන"),
            opt(ACTION_RIGHTS, "What rights may apply?",
                "අදාළ විය හැකි අයිතිවාසිකම් මොනවාද?"),
            opt(ACTION_DRAFT, "Help me write a request letter",
                "ඉල්ලීම් ලිපියක් ලියන්න උදව් කරන්න"),
            opt(ACTION_LAWYER, "Find legal help", "නීති සහාය සොයන්න"),
        ]
        return menu

    if cat in ("child_protection", "womens_rights"):
        menu = [
            opt(ACTION_REPORT, "How do I report?", "මම වාර්තා කරන්නේ කෙසේද?"),
            opt(ACTION_EVIDENCE, "Preserve evidence safely",
                "සාක්ෂි ආරක්ෂිතව තබා ගන්නේ කෙසේද"),
            opt(ACTION_INSTITUTION, "Which institution fits me?",
                "මට ගැලපෙන ආයතනය කුමක්ද?"),
            opt(ACTION_DRAFT, "Help me write a complaint",
                "පැමිණිල්ලක් ලියන්න උදව් කරන්න"),
        ]
        # "I'm scared to report" only makes sense when there is real risk.
        if risky:
            menu.append(opt(ACTION_AFRAID, "I'm scared to report — options?",
                            "වාර්තා කිරීමට බයයි — විකල්ප?"))
        menu.append(opt(ACTION_LAWYER, "Find legal help", "නීති සහාය සොයන්න"))
        return menu

    # Unknown / not-yet-classified: neutral, safe-for-anything options.
    return [
        opt(ACTION_RIGHTS, "What are my options?", "මගේ විකල්ප මොනවාද?"),
        opt(ACTION_INSTITUTION, "Who can help me?", "මට උදව් කළ හැක්කේ කාටද?"),
        opt(ACTION_LAWYER, "Find legal help", "නීති සහාය සොයන්න"),
    ]


_SUBFLOW_FOCUS = {
    ACTION_EVIDENCE: "How to preserve evidence (messages, records, injuries) "
                     "safely, without increasing danger.",
    ACTION_INSTITUTION: "Which type of institution fits this person's situation "
                        "and what each one does.",
    ACTION_AFRAID: "Reassurance and options for someone who is afraid to report "
                   "— including that reporting is their choice, support people, "
                   "and that they can seek advice without committing to report.",
    ACTION_LAWYER: "How to find free or low-cost legal help (Legal Aid "
                   "Commission, Bar Association legal aid, relevant NGOs).",
    # Family-law / process-oriented follow-ups.
    ACTION_PROCESS: "How the relevant legal or court process GENERALLY works for "
                    "this person's matter, step by step, in plain language, with "
                    "no guarantees and noting that personal law may vary.",
    ACTION_DOCUMENTS: "What documents or records the person may generally need to "
                      "prepare for this matter (e.g. certificates, prior orders, "
                      "correspondence), described generally, not as legal advice.",
    ACTION_RIGHTS: "What rights or entitlements may generally apply to this "
                   "person's situation, using 'may' language, grounded only in "
                   "the KB, and noting personal-law variability where relevant.",
}


def run_subflow(state: CaseState, action_id: str) -> str:
    """Answer a focused follow-up the user chose (not the reporting walkthrough)."""
    state.log(f"navigation:{action_id}")
    focus = _SUBFLOW_FOCUS.get(action_id, "a focused follow-up question")
    sys = prompts.with_language(
        prompts.safety_preamble(state.language) + "\n\n" + prompts.ACTION_SUBFLOW,
        state.language,
    )
    user = (
        f"Chosen follow-up topic: {focus}\n\n"
        f"Conversation:\n{state.transcript()}\n\n"
        f"Category: {state.classification.primary_category} | Risk: {state.risk.level}\n"
        f"KB chunks (the ONLY permitted grounding for legal/institutional claims):\n"
        f"{_chunks_for_prompt(state.retrieved)}"
    )
    try:
        reply = groq_client.chat(sys, user, temperature=0.4,
                                 reasoning_effort="standard")
        if not reply.strip():
            raise ValueError("empty")
    except (ValueError, RuntimeError):
        reply = (
            "I can help with that. Because I couldn't fully verify the details "
            "from my knowledge base just now, the Legal Aid Commission of Sri "
            "Lanka is a good place to get specific help. This is general "
            "information, not legal advice."
        )
    return reply


class _Step(BaseModel):
    title: str
    body: str


def run_reporting_step(state: CaseState, step: int) -> ReportingStep:
    """Produce one step of the guided reporting walkthrough."""
    state.log(f"navigation:report#{step}")
    total = REPORTING_TOTAL_STEPS
    sys = prompts.with_language(
        prompts.safety_preamble(state.language)
        + "\n\n"
        + prompts.REPORTING_WALKTHROUGH.format(step=step, total=total),
        state.language,
    )
    user = (
        f"Conversation:\n{state.transcript()}\n\n"
        f"Category: {state.classification.primary_category} | Risk: {state.risk.level}\n"
        f"KB chunks (ground institution references in these only):\n"
        f"{_chunks_for_prompt(state.retrieved)}"
    )
    try:
        out = groq_client.chat_json(sys, user, _Step, reasoning_effort="standard")
        title, body = out.title, out.body
    except (ValueError, RuntimeError):
        title = f"Step {step}"
        body = (
            "Reporting usually starts with making a statement; you can bring a "
            "trusted support person, and no outcome is guaranteed. Please verify "
            "current contacts from official sources."
        )
    return ReportingStep(step=step, total=total, title=title, body=body)


class _Draft(BaseModel):
    addressed_to: str
    subject: str
    body: str


_COMPLAINT_DISCLAIMER_EN = (
    "This is a draft prepared from what you told me — not legal advice and not a "
    "filed complaint. Please review it, edit anything that's not accurate, and "
    "submit it yourself to the relevant office. You can stay anonymous; only add "
    "personal details if you choose to."
)
_COMPLAINT_DISCLAIMER_SI = (
    "මෙය ඔබ පැවසූ දේ අනුව සකස් කළ කෙටුම්පතකි — නීති උපදෙසක් හෝ ගොනු කළ පැමිණිල්ලක් "
    "නොවේ. කරුණාකර එය සමාලෝචනය කර, අවශ්‍ය නම් සංස්කරණය කර, අදාළ කාර්යාලයට ඔබම ඉදිරිපත් "
    "කරන්න. ඔබට නිර්නාමිකව සිටිය හැක; පෞද්ගලික විස්තර එක් කරන්නේ ඔබ කැමති නම් පමණි."
)


def draft_complaint(state: CaseState, include_personal_details: bool = False) -> ComplaintDraft:
    """Autonomously draft a complaint letter from the conversation context. The
    system NEVER files or sends it — the user copies/downloads and submits it
    themselves (SUPER PROMPT §15)."""
    state.log("navigation:draft_complaint")
    sys = prompts.with_language(
        prompts.safety_preamble(state.language) + "\n\n" + prompts.COMPLAINT_DRAFT,
        state.language,
    )
    # The right DOCUMENT depends on the matter. A family-law process question is
    # not a crime to report, so drafting a "complaint to an enforcement office"
    # would be wrong; draft the appropriate request/application letter instead.
    if state.classification.primary_category == "family_law":
        letter_kind = (
            "a polite REQUEST / APPLICATION letter appropriate to a family-law "
            "matter (e.g. a request for maintenance, or an application relating "
            "to divorce/separation), addressed to the appropriate court or office "
            "TYPE grounded in the KB (e.g. the relevant Magistrate's / District "
            "Court, or a Quazi court for Muslim law). This is NOT a criminal "
            "complaint; do not frame it as reporting an offence."
        )
    else:
        letter_kind = (
            "a COMPLAINT letter reporting the described conduct, addressed to the "
            "appropriate enforcement/protection institution TYPE grounded in the "
            "KB (e.g. the Police Children & Women Bureau, or the NCPA)."
        )
    user = (
        f"Document to draft: {letter_kind}\n"
        f"include_personal_details: {str(include_personal_details).lower()}\n"
        f"Category: {state.classification.primary_category} | "
        f"Risk: {state.risk.level} | "
        f"Offender relationship: {state.classification.offender_relationship}\n"
        f"Conversation:\n{state.transcript()}\n\n"
        f"KB chunks (ground any law/institution reference in these only):\n"
        f"{_chunks_for_prompt(state.retrieved)}"
    )
    disclaimer = (_COMPLAINT_DISCLAIMER_SI if state.language == "si"
                  else _COMPLAINT_DISCLAIMER_EN)
    try:
        out = groq_client.chat_json(sys, user, _Draft, max_tokens=1800,
                                    reasoning_effort="standard")
        return ComplaintDraft(
            addressed_to=out.addressed_to,
            subject=out.subject,
            body=out.body,
            includes_personal_details=include_personal_details,
            disclaimer=disclaimer,
            offered_details=not include_personal_details,
        )
    except (ValueError, RuntimeError):
        return ComplaintDraft(
            addressed_to="The Officer-in-Charge (relevant office — verify)",
            subject="Complaint",
            body=(
                "To whom it may concern,\n\nI, [Your name], wish to report the "
                "following matter. [Describe what happened.]\n\nI request that "
                "appropriate action be taken.\n\nSincerely,\n[Your name]\n[Date]"
            ),
            includes_personal_details=include_personal_details,
            disclaimer=disclaimer,
            offered_details=not include_personal_details,
        )
