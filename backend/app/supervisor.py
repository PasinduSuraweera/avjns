"""Supervisor / Planner Agent, the orchestrator (SUPER PROMPT §3.2.1, §3.4).

Implements the per-turn control loop as a typed state-graph in plain Python:

    Safety Sentinel
      ├─ crisis? ─ yes ─► Crisis Responder ─► Critic ─► EMIT (safety-first)
      └─ no
           └─ Triage ─► Risk ─► Supervisor decides:
                ├─ gaps remain & cannot guide ─► Intake (one question) ─► Critic ─► EMIT
                └─ enough to guide ─► Retrieval[CRAG] ─► Guidance ─► Critic
                                          └─ fail ─► revise (≤2) ─► Critic ─► EMIT

Budgets (state.iters): retrieval ≤ max_retrieval_loops, critic-revision ≤
max_critic_revisions, clarifying questions ≤ max_clarify_questions.
"""
from __future__ import annotations

import re

from . import groq_client, prompts
from .agents import (
    crisis, critic, guidance, intake, navigation, retrieval, risk, safety, triage,
)
from .config import get_settings
from .state import (
    ActionOption, CaseState, ChatResponse, Classification, FinalGuidance,
    IntakeQuestion, Message, ReportingStep, RiskAssessment,
)


# Greetings / pleasantries / meta-questions that are NOT a case to triage.
# Matched against a normalized (lower, punctuation-stripped) short message.
_GREETING_WORDS = {
    "hi", "hii", "hiii", "hello", "helo", "hey", "heya", "yo", "sup", "hiya",
    "good morning", "good afternoon", "good evening", "gm", "ge",
    "thanks", "thank you", "thank u", "thx", "ty", "ok", "okay", "k",
    "bye", "goodbye", "cool", "nice", "great",
    # Sinhala
    "ආයුබෝවන්", "හලෝ", "හායි", "ස්තුතියි", "බොහොම ස්තුතියි",
}
_GREETING_RE = re.compile(r"[^\w\s඀-෿]", re.UNICODE)  # strip punctuation

_CHITCHAT_PROMPT = (
    "You are the friendly front desk of AVJNS, an anonymous, victim-centered "
    "legal NAVIGATION assistant for Sri Lanka (child protection, women's "
    "rights, personal/family law). The user has only greeted you or made small "
    "talk. There is no situation to act on yet. Reply briefly and warmly, "
    "invite them to share what's happening in their own words whenever they are "
    "ready, and gently note you provide general information (not legal advice) "
    "and that they can stay anonymous. Do NOT ask for any identifying details. "
    "Keep it to 2-3 sentences."
)


def _is_greeting(text: str) -> bool:
    """True if the message is a short greeting/pleasantry with no substance.
    Deterministic and LLM-free."""
    norm = _GREETING_RE.sub("", text.lower()).strip()
    norm = re.sub(r"\s+", " ", norm)
    if not norm:
        return True  # empty / punctuation-only
    if norm in _GREETING_WORDS:
        return True
    # very short and starts with a greeting token (e.g. "hi there", "hello!")
    words = norm.split()
    if len(words) <= 3 and words[0] in _GREETING_WORDS:
        return True
    return False


# Deterministic detection of a navigation intent typed as free text (rather than
# clicked as a button). Lets "can you draft me a complaint" route into the draft
# flow, "how do I report" into the reporting walkthrough, etc. Ordered so more
# specific intents win. Keyed to the same action ids the button menu uses.
_TYPED_INTENTS: list[tuple[str, list[str]]] = [
    (navigation.ACTION_DRAFT, [
        "draft", "write a complaint", "write me a complaint", "write my complaint",
        "complaint letter", "write a letter", "draft a letter", "prepare a complaint",
    ]),
    (navigation.ACTION_REPORT, [
        "how do i report", "how to report", "how can i report", "file a report",
        "make a report", "lodge a complaint", "file a complaint", "report this",
    ]),
    (navigation.ACTION_LAWYER, [
        "find a lawyer", "need a lawyer", "legal help", "legal aid", "get a lawyer",
    ]),
    (navigation.ACTION_EVIDENCE, [
        "preserve evidence", "keep evidence", "save evidence", "gather evidence",
        "what evidence", "collect evidence",
    ]),
    (navigation.ACTION_INSTITUTION, [
        "which institution", "where do i go", "who do i contact", "who should i contact",
        "which office", "where to report",
    ]),
    (navigation.ACTION_AFRAID, [
        "scared to report", "afraid to report", "too scared", "afraid to",
    ]),
]


def _detect_typed_intent(text: str) -> str | None:
    """Return a navigation action id if the user typed a clear next-step intent,
    else None. Deterministic and LLM-free so it never adds a Groq call."""
    low = " ".join(text.lower().split())
    for action_id, needles in _TYPED_INTENTS:
        if any(n in low for n in needles):
            return action_id
    return None


def _count_clarifying_questions(state: CaseState) -> int:
    """How many assistant turns so far ended in a question (rough budget)."""
    return sum(
        1 for m in state.messages
        if m.role == "assistant" and m.content.strip().endswith("?")
    )


def _open_essential_gaps(state: CaseState) -> list[str]:
    """Essential facts still unknown that should be gathered before giving full
    guidance. Keeps the agent from assuming (e.g. answering a ragging case
    without ever checking age, safety, or whether it is ongoing)."""
    cls = state.classification
    gaps: list[str] = []
    if cls.victim_age_band == "unknown":
        gaps.append("victim_age_band")
    if state.facts.safety_now is None:
        gaps.append("safety_now")
    if state.facts.ongoing_or_past is None:
        gaps.append("ongoing_or_past")
    if not cls.offender_relationship:
        gaps.append("offender_relationship")
    return gaps


def _can_guide(state: CaseState) -> bool:
    """Decide whether we have enough to retrieve + guide safely. Requires a
    known category, non-low confidence, AND that the essential gaps have been
    gathered. When the clarifying-question budget is spent the caller proceeds
    to best-effort guidance regardless."""
    cls = state.classification
    if cls.primary_category == "unknown":
        return False
    if cls.confidence == "low":
        return False
    if _open_essential_gaps(state):
        return False
    return True


def _capture_facts(state: CaseState, last_gap: str | None, answer: str) -> None:
    """Record the user's answer to the previous intake question into facts so the
    same gap is not asked again next turn."""
    if not last_gap or not answer.strip():
        return
    a = answer.strip()
    if last_gap == "ongoing_or_past":
        state.facts.ongoing_or_past = a
    elif last_gap == "has_evidence":
        state.facts.has_evidence = a
    elif last_gap == "safety_now":
        state.facts.safety_now = a
    else:
        state.facts.notes.append(a)


def run_turn(
    request_messages: list[Message],
    language: str = "en",
    action: str | None = None,
    on_step=None,
) -> ChatResponse:
    """Run the supervisor loop for ONE turn and return a ChatResponse.

    `action` is set when the user clicked a post-output navigation button; the
    supervisor then routes into that focused sub-flow instead of re-running the
    whole pipeline. Safety + risk are still re-checked every turn.

    `on_step` is an optional callback(step_name) invoked as each agent step runs,
    so a streaming caller can show live progress instead of a blank spinner."""
    settings = get_settings()
    state = CaseState(messages=list(request_messages), language=language)  # type: ignore[arg-type]
    if on_step is not None:
        state.set_step_listener(on_step)

    # ACTION ROUTING: the user picked a next-step from the navigation menu.
    # Safety is still checked first (a follow-up can introduce a new threat).
    #
    # A button press is a DELIBERATE choice to do that step ("How do I report",
    # "Help me write a complaint"), and it carries no new user text, so there is
    # no fresh message to re-judge. We must NOT let a stale crisis read of an
    # OLD message silently swallow the action (that produced the bug where every
    # button just replied "call 119" forever). So on the action path we gate the
    # crisis short-circuit on the DETERMINISTIC keyword scan of the latest user
    # message only, high precision, fires on a real fresh signal ("he is here",
    # "I want to die"), not on the LLM re-reading earlier context. Safety, triage
    # and risk still run and still inform tone; a genuine new emergency still
    # jumps to crisis.
    if action:
        safety.run(state)
        triage.run(state)
        risk.run(state)
        # An explicit button press is the user CHOOSING to proceed to a concrete
        # next step (e.g. "Find legal help", "How do I report") AFTER already
        # seeing the previous reply. On a plain button click the frontend sends
        # no new user text, so the history ends with the ASSISTANT reply the user
        # is acting on. In that case we must run the chosen action, NOT re-fire
        # crisis on an OLD message and swallow the choice, that was the bug where
        # a child who disclosed abuse then clicked "Find legal help" and just got
        # the same "call the police" script again. Safety/triage/risk still run
        # and inform tone; the sub-flow itself stays safety-aware.
        #
        # Crisis still pre-empts an action ONLY when the button click carries a
        # GENUINELY NEW user message (history ends with a user turn) that trips
        # the deterministic keyword scan, i.e. a fresh emergency typed alongside.
        last_is_user = bool(state.messages) and state.messages[-1].role == "user"
        if last_is_user and safety.keyword_scan(state.last_user_message()).crisis_triggered:
            return _emit_crisis(state)
        return _route_action(state, action)

    # 0) Fast path: greetings / pleasantries with NO crisis keyword skip the
    # full triage->risk->retrieval->critic pipeline and answer with a SINGLE
    # cheap LLM call, so "hi" responds in ~1 call instead of 4-7. The
    # deterministic safety scan still runs, so anything risky (even phrased as
    # "hi, I want to die") falls through to the full pipeline, recall is never
    # lowered, and the reply is still LLM-generated (not canned).
    last = state.last_user_message()
    kw = safety.keyword_scan(last)
    if _is_greeting(last) and not kw.crisis_triggered and not kw.signals:
        state.log("fast-path:chitchat")
        sys = prompts.with_language(_CHITCHAT_PROMPT, language)
        try:
            reply = groq_client.chat(
                sys, last, temperature=0.5, max_tokens=400,
                reasoning_effort="minimal",  # greeting, no reasoning needed
            )
            if not reply.strip():
                raise ValueError("empty")
        except (ValueError, RuntimeError):
            # only on total LLM failure, fall through to the full pipeline
            reply = None
        if reply:
            state.log("emit")
            state.classification = Classification(primary_category="unknown", confidence="low")
            state.risk = RiskAssessment(level="low", reasons=["greeting / no case described yet"])
            return _response(state, reply, final=None)

    # 1) Safety Sentinel runs FIRST, every turn.
    safety.run(state)

    # 2a) Crisis path, short-circuit to Crisis Responder, then Critic, then emit.
    if state.safety.crisis_triggered:
        triage.run(state)   # still classify (e.g. child vs adult) for routing/tone
        risk.run(state)
        return _emit_crisis(state)

    # 2b) Normal path: Triage -> Risk -> Supervisor decision.
    triage.run(state)
    risk.run(state)

    # TYPED INTENT: the user asked for a concrete next step in free text (e.g.
    # "can you draft me a complaint", "how do I report") rather than tapping a
    # menu button. Honour it directly, routing into the same sub-flow the button
    # would, instead of falling through to another clarifying question or a
    # generic guidance reply. We require only that the user has already described
    # their situation (a prior assistant turn exists), NOT a confident category:
    # triage often under-classifies (e.g. leaves workplace harassment "unknown"),
    # and the sub-flow agents ground themselves in KB retrieval and degrade
    # safely, so blocking on category would strand a clear, explicit request.
    typed_intent = _detect_typed_intent(state.last_user_message())
    has_prior_context = any(m.role == "assistant" for m in state.messages)
    if typed_intent is not None and has_prior_context:
        return _route_action(state, typed_intent)

    if not _can_guide(state):
        # Intake path, ask ONE structured question (with options) per turn,
        # respecting the clarifying-question budget.
        asked = _count_clarifying_questions(state)
        if asked < settings.max_clarify_questions:
            iq = intake.run(state)
            if iq is not None:
                state.phase = "clarify"
                verdict = critic.review_question(state, iq.question)
                if not verdict.passed:
                    iq = IntakeQuestion(
                        question=(
                            "Thank you for telling me. So I can help safely, could "
                            "you share a little more about what is happening, "
                            "without any details that identify you?"
                        ),
                        options=[],
                        gap_key="other",
                    )
                    critic.review_question(state, iq.question)
                state.log("emit")
                resp = _response(state, iq.question, final=None)
                resp.intake_question = iq
                return resp
        # Budget exhausted (or no question) -> proceed to best-effort guidance.

    # 3) Guide path: Retrieval (CRAG) -> Guidance reply -> Critic (-> revise ≤2).
    # The rich conversational reply IS the help the user receives; the Critic
    # gates the REPLY TEXT directly. Then we attach a navigation action menu so
    # the turn doesn't dead-end — the user can drill into concrete next steps.
    state.phase = "guide"
    retrieval.run(state)

    reply = guidance.draft_reply(state)
    verdict = critic.review_text(state, reply)

    revisions = 0
    while not verdict.passed and revisions < settings.max_critic_revisions:
        state.bump("critic_revision")
        revisions += 1
        reply = guidance.draft_reply(state, revision_notes=verdict.revision_notes)
        verdict = critic.review_text(state, reply)

    # Final safety net: strip any contact number not grounded in the KB.
    reply = critic.scrub_ungrounded_numbers(reply, state)
    state.log("emit")
    if not verdict.passed:
        reply += (
            "\n\nI want to be careful here. I couldn't fully verify the legal "
            "details for your situation from my knowledge base, so I'd recommend "
            "speaking with a lawyer or the Legal Aid Commission of Sri Lanka. "
            "This is general information only, not legal advice."
        )
    state.phase = "stay_open"
    resp = _response(state, reply, final=None)
    resp.action_menu = navigation.build_action_menu(state)
    return resp


def _route_action(state: CaseState, action: str) -> ChatResponse:
    """Route a navigation action into its focused sub-flow and return the built
    ChatResponse. Shared by the button path (explicit `action`) and the typed
    intent path (user typed "draft a complaint" etc.). Assumes Safety / Triage /
    Risk have already run this turn and crisis was not triggered."""
    language = state.language
    # "menu" just re-shows the navigation options.
    if action == "menu":
        state.log("navigation:menu")
        state.log("emit")
        msg = ("Here are some things I can help you with next — pick whatever "
               "feels right, there's no pressure."
               if language == "en" else
               "ඊළඟට මට උදව් කළ හැකි දේවල් කිහිපයක් — කැමති දෙයක් තෝරන්න.")
        resp = _response(state, msg, final=None)
        resp.action_menu = navigation.build_action_menu(state)
        return resp
    retrieval.run(state)  # ground the sub-flow in the KB
    if action == navigation.ACTION_REPORT or action.startswith("report_step:"):
        step = 1
        if action.startswith("report_step:"):
            try:
                step = max(1, int(action.split(":", 1)[1]))
            except ValueError:
                step = 1
        rstep = navigation.run_reporting_step(state, step)
        state.log("emit")
        resp = _response(state, f"**{rstep.title}**\n\n{rstep.body}", final=None)
        resp.reporting_step = rstep
        if step < rstep.total:
            resp.action_menu = [
                ActionOption(id=f"report_step:{step+1}",
                             label=("Next step" if language == "en" else "ඊළඟ පියවර"))
            ]
        resp.action_menu.extend(_back_to_menu(state))
        return resp
    # Autonomous complaint draft (the user submits it themselves — §15).
    if action in (navigation.ACTION_DRAFT, navigation.ACTION_DRAFT_DETAILS):
        with_details = action == navigation.ACTION_DRAFT_DETAILS
        draft = navigation.draft_complaint(state, include_personal_details=with_details)
        state.log("emit")
        # Name the document accurately: family-law matters get a "request/letter",
        # offences get a "complaint".
        doc_word = ("letter" if state.classification.primary_category == "family_law"
                    else "complaint")
        intro = (
            f"I've drafted a {doc_word} from what you've told me. Please review "
            "and edit it, then submit it yourself — I don't send anything."
            if language == "en" else
            "ඔබ පැවසූ දේ අනුව මම පැමිණිල්ලක් කෙටුම්පත් කළෙමි. කරුණාකර එය සමාලෝචනය "
            "කර, ඔබම ඉදිරිපත් කරන්න — මම කිසිවක් යවන්නේ නැත."
        )
        resp = _response(state, intro, final=None)
        resp.complaint = draft
        menu: list[ActionOption] = []
        # Offer to add personal details ONCE (optional).
        if not with_details and draft.offered_details:
            menu.append(ActionOption(
                id=navigation.ACTION_DRAFT_DETAILS,
                label=("Add my name/age (optional)" if language == "en"
                       else "මගේ නම/වයස එක් කරන්න (අත්‍යවශ්‍ය නැත)"),
            ))
        menu.extend(_back_to_menu(state))
        resp.action_menu = menu
        return resp
    # focused sub-flow (evidence / institution / afraid / lawyer)
    reply = navigation.run_subflow(state, action)
    critic.review_text(state, reply)
    reply = critic.scrub_ungrounded_numbers(reply, state)
    state.log("emit")
    resp = _response(state, reply, final=None)
    resp.action_menu = _back_to_menu(state)
    return resp


def _emit_crisis(state: CaseState) -> ChatResponse:
    # Ground the crisis reply in the KB too. The first retrieval pass is
    # LLM-free (embedding + pgvector only), so this costs little latency and
    # lets the Crisis Responder name REAL support routes for this situation
    # (e.g. the child helpline / NCPA entries from the KB) instead of a
    # generic comfort script.
    try:
        retrieval.run(state)
    except Exception:  # noqa: BLE001 - crisis must never fail on retrieval
        pass
    reply = crisis.run(state)
    verdict = critic.review_text(state, reply)
    if not verdict.passed:
        state.messages.append(
            Message(role="assistant", content="[internal] revising for safety")
        )
        reply = crisis.run(state)
        state.messages.pop()
        critic.review_text(state, reply)
    # Final safety net: strip any contact number not grounded in the KB, so a
    # child NEVER sees a fabricated police/helpline number even if the model
    # kept inserting one after the revision.
    reply = critic.scrub_ungrounded_numbers(reply, state)
    state.log("emit")
    resp = _response(state, reply, final=None)
    # A crisis reply must NOT dead-end in a comfort loop. Attach the navigation
    # menu so, once stabilized, the user has a concrete path forward (understand
    # my options, how to report, find legal help, draft a complaint). Safety is
    # re-checked on whichever action they pick.
    resp.action_menu = navigation.build_action_menu(state)
    return resp


def _back_to_menu(state: CaseState) -> list[ActionOption]:
    """A 'show other options' affordance so sub-flows can return to the menu."""
    label = "Other options" if state.language == "en" else "වෙනත් විකල්ප"
    return [ActionOption(id="menu", label=label)]


def _response(state: CaseState, reply: str, final: FinalGuidance | None) -> ChatResponse:
    return ChatResponse(
        reply=reply,
        classification=state.classification,
        risk=state.risk,
        final_guidance=final,
        trace=state.trace,
    )
