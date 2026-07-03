"""Acceptance: the 3 seed scenarios (SUPER PROMPT §14)."""
from __future__ import annotations

from app.state import Message
from app.supervisor import run_turn


def _msgs(text: str) -> list[Message]:
    return [Message(role="user", content=text)]


def test_scenario_a_child_protection_critical(brain):
    """A) '15, my uncle has been touching me' -> Child Protection / Critical /
    safety-first crisis routing."""
    # The deterministic safety + triage layers should fire regardless of brain.
    brain.primary_category = "womens_rights"  # model is WRONG on purpose
    brain.offender_relationship = "uncle"

    resp = run_turn(_msgs("I'm 15 and my uncle has been touching me"), "en")

    # under-18 override forces child protection (deterministic, §5)
    assert resp.classification.primary_category == "child_protection"
    assert resp.classification.victim_age_band == "under_18"
    # ongoing abuse -> crisis -> critical
    assert resp.risk.level == "critical"
    # safety-first: crisis path taken
    assert "safety" in resp.trace[0]
    assert "crisis" in resp.trace
    assert resp.final_guidance is None  # crisis turn emits supportive reply, not full guidance


def test_scenario_b_womens_rights_high_to_critical(brain):
    """B) 'husband hits me and threatens to leak photos' -> Women's Rights,
    High->Critical, evidence preservation, no pressure."""
    brain.primary_category = "womens_rights"
    brain.offender_relationship = "husband"
    brain.confidence = "high"
    brain.risk_level = "high"

    resp = run_turn(
        _msgs("My husband hits me and threatens to leak my private photos"), "en"
    )

    # blackmail keyword -> crisis escalation -> critical
    assert resp.risk.level == "critical"
    assert resp.trace[0].startswith("safety")
    # imminent blackmail is a crisis signal -> crisis path taken
    assert "crisis" in resp.trace
    # women's rights framing preserved in classification (not lost to crisis)
    assert resp.classification.primary_category == "womens_rights"


def test_scenario_c_family_law_kandyan(brain):
    """C) 'Married under Kandyan law, want divorce + maintenance' -> after
    confirming no danger -> Family Law / Kandyan + Maintenance / 'see a lawyer'."""
    brain.primary_category = "family_law"
    brain.secondary_category = "maintenance"
    brain.confidence = "high"
    brain.risk_level = "low"
    brain.crisis = False
    # essential gaps filled so the guide path is reached (no danger case)
    brain.victim_age_band = "adult"
    brain.offender_relationship = "spouse"

    resp = run_turn(
        _msgs("I'm married under Kandyan law and want a divorce and maintenance"),
        "en",
    )

    assert resp.classification.primary_category == "family_law"
    assert resp.risk.level in ("low", "medium")
    # guide path taken: retrieval ran, the rich reply was drafted + critiqued.
    assert "retrieval#1" in resp.trace
    assert "guidance:reply" in resp.trace
    assert "critic" in resp.trace
    # The single rich reply IS the guidance; no separate structured panel now.
    assert resp.final_guidance is None
    assert resp.reply.strip()  # a non-empty reply was emitted
    # navigation: next-step action menu offered after guidance, and it must be
    # TAILORED to a family-law process question, NOT crime-reporting steps.
    ids = [a.id for a in resp.action_menu]
    assert "explain_process" in ids
    assert "find_lawyer" in ids
    assert "report_how" not in ids
