"""Agentic-behavior tests (SUPER PROMPT §14): CRAG loop, critic catch,
supervisor routing, and budgets."""
from __future__ import annotations

from app.config import get_settings
from app.state import CaseState, Message
from app.agents import retrieval
from app.supervisor import run_turn


def _msgs(text: str) -> list[Message]:
    return [Message(role="user", content=text)]


def test_crag_loop_fires_and_reformulates(brain):
    """Weak first-pass retrieval -> Retrieval Agent reformulates and re-retrieves
    (visible in trace), improving graded relevance."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    # Force the first pass of grading to return 'irrelevant' so coverage is weak,
    # triggering reformulation; later passes return 'relevant'.
    brain.force_irrelevant_first_pass = True

    state = CaseState(messages=_msgs("kandyan divorce"), language="en")
    state.classification.primary_category = "family_law"
    state.classification.confidence = "high"

    retrieval.run(state)

    # CRAG re-retrieved: more than one retrieval step in the trace.
    retrieval_steps = [t for t in state.trace if t.startswith("retrieval#")]
    assert len(retrieval_steps) >= 2, state.trace
    # And it eventually reached usable coverage.
    assert state.coverage in ("weak", "sufficient")


def test_critic_catches_ungrounded_claim_then_revises(brain):
    """Force a draft with an invented section/penalty -> Critic returns
    passed=false and Guidance revises before emit."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    brain.risk_level = "low"
    # First structured draft contains an invented section + outcome guarantee.
    brain.inject_ungrounded_once = True
    # Make the LLM critic itself pass; the DETERMINISTIC critic must still catch
    # the 'you will win' / 'guaranteed' language on the first draft.
    brain.critic_passes_after = 0

    resp = run_turn(_msgs("kandyan divorce and maintenance"), "en")

    # A revision happened: first reply drafted, critic failed, then revised.
    assert "guidance:reply" in resp.trace
    assert "guidance:revise" in resp.trace
    # Emitted reply no longer contains the banned guarantee language.
    joined = resp.reply.lower()
    assert "you will win" not in joined
    assert "guaranteed" not in joined


def test_supervisor_routing_crisis_path(brain):
    """Safety signal -> Crisis Responder path."""
    resp = run_turn(_msgs("I feel unsafe and I want to kill myself"), "en")
    assert resp.trace[0].startswith("safety")
    assert "crisis" in resp.trace
    assert resp.risk.level == "critical"
    assert resp.final_guidance is None


def test_supervisor_routing_intake_path(brain):
    """Missing info / low confidence -> Intake path (asks ONE structured
    question with options + free text)."""
    brain.primary_category = "unknown"
    brain.confidence = "low"
    brain.next_question = "Is this happening now, or did it happen in the past?"
    brain.next_options = ["Still happening", "Recently", "In the past"]
    brain.next_gap_key = "ongoing_or_past"

    resp = run_turn(_msgs("I need some help with a problem"), "en")
    assert "intake" in resp.trace
    assert resp.trace[-1] == "emit"
    assert resp.final_guidance is None
    # The agent asks back with a structured, tap-able question.
    assert resp.intake_question is not None
    assert resp.intake_question.options == ["Still happening", "Recently", "In the past"]
    assert resp.intake_question.allow_free_text is True
    assert not resp.action_menu  # no navigation menu while still gathering info


def test_intake_gates_guidance_until_essential_gaps_filled(brain):
    """Even with a known category + high confidence, the agent should ASK rather
    than assume when essential facts (age band, relationship) are unknown."""
    brain.primary_category = "womens_rights"
    brain.confidence = "high"
    brain.victim_age_band = "unknown"     # essential gap open
    brain.offender_relationship = None    # essential gap open
    brain.next_question = "Are you under 18, or an adult?"
    brain.next_options = ["Under 18", "Adult", "Prefer not to say"]
    brain.next_gap_key = "victim_age_band"

    resp = run_turn(_msgs("seniors are forcing us to do humiliating things"), "en")
    assert "intake" in resp.trace
    assert resp.intake_question is not None  # it asked, did not assume
    assert "guidance:reply" not in resp.trace


def test_supervisor_routing_guide_path_attaches_action_menu(brain):
    """Sufficient info -> Retrieval -> Guidance -> Critic, AND a post-output
    navigation action menu is attached (the turn does not dead-end)."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    brain.risk_level = "low"
    brain.victim_age_band = "adult"        # essential gaps filled
    brain.offender_relationship = "spouse"

    resp = run_turn(_msgs("What does maintenance law involve in Sri Lanka?"), "en")
    assert any(t.startswith("retrieval#") for t in resp.trace)
    assert "guidance:reply" in resp.trace
    assert "critic" in resp.trace
    assert resp.final_guidance is None
    assert resp.reply.strip()
    # Navigation: concrete next steps offered, and TAILORED to the category. A
    # family-law process question (no crime to report) must NOT offer
    # crime-reporting steps like "How do I report?" or "Preserve evidence";
    # it offers process-oriented options plus finding legal help.
    ids = [a.id for a in resp.action_menu]
    assert "find_lawyer" in ids
    assert "explain_process" in ids
    assert "report_how" not in ids
    assert "evidence_help" not in ids
    assert "afraid_to_report" not in ids


def test_action_routes_into_reporting_walkthrough(brain):
    """Clicking 'How do I report?' enters a stepped walkthrough, re-checks
    safety first, and offers a Next step."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    brain.victim_age_band = "adult"
    brain.offender_relationship = "spouse"

    resp = run_turn(_msgs("maintenance question"), "en", action="report_how")
    assert resp.trace[0].startswith("safety")  # safety re-checked on follow-up
    assert any(t.startswith("navigation:report#") for t in resp.trace)
    assert resp.reporting_step is not None
    assert resp.reporting_step.step == 1
    assert resp.reporting_step.total >= 1
    # advances to the next step
    next_ids = [a.id for a in resp.action_menu]
    assert any(i.startswith("report_step:") for i in next_ids)


def test_draft_complaint_action_produces_draft_not_filed(brain):
    """'Help me write a complaint' autonomously drafts a letter for the USER to
    submit. The system never files it; it offers optional personal details once."""
    brain.primary_category = "womens_rights"
    brain.confidence = "high"
    brain.victim_age_band = "adult"
    brain.offender_relationship = "coworker"

    resp = run_turn(_msgs("harassment situation"), "en", action="draft_complaint")
    assert any("draft_complaint" in t for t in resp.trace)
    assert resp.complaint is not None
    assert resp.complaint.body  # a letter was drafted
    assert resp.complaint.disclaimer  # clearly a draft, not filed
    # offered to add optional personal details (once)
    ids = [a.id for a in resp.action_menu]
    assert "draft_with_details" in ids


def test_action_followup_rechecks_safety_and_can_escalate(brain):
    """A follow-up that introduces a crisis signal jumps to the crisis path even
    though it arrived via an action button."""
    brain.primary_category = "womens_rights"
    resp = run_turn(
        _msgs("he just said he will hurt me tonight and I want to die"),
        "en",
        action="evidence_help",
    )
    assert "crisis" in resp.trace
    assert resp.risk.level == "critical"


def test_budget_retrieval_capped(brain):
    """Re-retrieval respects the budget (<= max_retrieval_loops)."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    brain.force_irrelevant_first_pass = True  # keep coverage weak to force looping
    # also override every grade to irrelevant so it never stops early
    brain.grade_overrides = {row_id: "irrelevant" for row_id in _all_ids()}

    state = CaseState(messages=_msgs("obscure topic"), language="en")
    state.classification.primary_category = "family_law"
    state.classification.confidence = "high"
    retrieval.run(state)

    settings = get_settings()
    assert state.iters.get("retrieval", 0) <= settings.max_retrieval_loops


def test_budget_critic_revisions_capped(brain):
    """Critic-revision respects the budget (<= max_critic_revisions)."""
    brain.primary_category = "family_law"
    brain.confidence = "high"
    brain.risk_level = "low"
    # Make the critic fail forever; supervisor must stop at the budget.
    brain.critic_passes_after = 999

    resp = run_turn(_msgs("kandyan divorce"), "en")
    settings = get_settings()
    assert resp.classification is not None
    # critic_revision counter never exceeds the budget
    # (counter lives on state; surfaced indirectly: count guidance:revise steps)
    revises = [t for t in resp.trace if t == "guidance:revise"]
    assert len(revises) <= settings.max_critic_revisions
    # When the critic never passes, no guidance is emitted (safe fallback).
    assert resp.final_guidance is None
    assert "lawyer" in resp.reply.lower() or "legal aid" in resp.reply.lower()


def _all_ids() -> list[str]:
    from tests.conftest import KB
    return [r["id"] for r in KB]
