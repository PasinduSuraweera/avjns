"""Shared typed Case State (the blackboard) + all Pydantic v2 models.

This module is the single source of truth for the data contract described in
SUPER PROMPT §3.1 and §8. Every agent reads from and writes to CaseState.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, PrivateAttr

# ---------------------------------------------------------------------------
# Type aliases
# ---------------------------------------------------------------------------
Language = Literal["en", "si"]
Category = Literal["child_protection", "womens_rights", "family_law", "unknown"]
AgeBand = Literal["under_18", "adult", "unknown"]
Confidence = Literal["low", "medium", "high"]
RiskLevel = Literal["low", "medium", "high", "critical"]
Relevance = Literal["relevant", "partial", "irrelevant"]
Coverage = Literal["none", "weak", "sufficient"]
Phase = Literal[
    "open", "listen", "stabilize", "clarify", "confirm", "guide", "stay_open"
]


# ---------------------------------------------------------------------------
# Conversation primitives
# ---------------------------------------------------------------------------
class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


# ---------------------------------------------------------------------------
# Safety
# ---------------------------------------------------------------------------
class SafetyStatus(BaseModel):
    signals: list[str] = Field(default_factory=list)
    crisis_triggered: bool = False


# ---------------------------------------------------------------------------
# Understanding
# ---------------------------------------------------------------------------
class Classification(BaseModel):
    primary_category: Category = "unknown"
    secondary_category: str | None = None
    victim_age_band: AgeBand = "unknown"
    offender_relationship: str | None = None
    confidence: Confidence = "low"


class RiskAssessment(BaseModel):
    level: RiskLevel = "low"
    reasons: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------
class GradedChunk(BaseModel):
    id: str
    relevance: Relevance
    content: dict
    # cosine distance from the vector store (0 = identical). Optional / debug.
    score: float | None = None


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
class CriticVerdict(BaseModel):
    passed: bool
    failures: list[str] = Field(default_factory=list)
    revision_notes: str | None = None


class FinalGuidance(BaseModel):
    situation_plain: str
    category_focus: str
    risk: RiskAssessment
    rights_info: list[str]
    evidence_do: list[str]
    evidence_dont: list[str]
    support_routes: list[str]
    # keys: "now", "24_72h", "weeks", "long_term"
    action_plan: dict[str, list[str]]
    reporting_explanation: list[str]
    requires_lawyer: list[str]
    safety_reminder: str
    disclaimer: str
    sources: list[dict] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Interactive intake + post-output navigation (agentic UI)
# ---------------------------------------------------------------------------
# Essential facts the intake agent tries to fill before guiding. Each maps to a
# slot on Classification or to an info_gaps key. The supervisor will not give
# full guidance while a REQUIRED gap for the detected category is still open
# (unless the clarifying-question budget is exhausted).
GapKey = Literal[
    "victim_age_band",        # under 18 changes the entire legal frame
    "ongoing_or_past",        # is it happening now vs in the past
    "offender_relationship",  # authority/power imbalance changes risk + routing
    "has_evidence",           # affects evidence guidance + reporting
    "safety_now",             # do they feel safe right now
    "other",
]


class IntakeQuestion(BaseModel):
    """One targeted question the agent asks back, with clickable options plus a
    free-text fallback. This is what makes intake interactive/agentic."""
    question: str
    options: list[str] = Field(default_factory=list)
    allow_free_text: bool = True
    gap_key: GapKey = "other"


class ActionOption(BaseModel):
    """A post-output next-step the user can pick (the 'navigation' menu)."""
    id: str            # machine id the supervisor routes on, e.g. "report_how"
    label: str         # user-facing button text


class ReportingStep(BaseModel):
    """One step of the guided 'if you choose to report' walkthrough."""
    step: int
    total: int
    title: str
    body: str
    can_ask: bool = True


class CollectedFacts(BaseModel):
    """Structured answers gathered during intake, kept across turns."""
    ongoing_or_past: str | None = None
    has_evidence: str | None = None
    safety_now: str | None = None
    notes: list[str] = Field(default_factory=list)


class ComplaintDraft(BaseModel):
    """A complaint letter the agent autonomously drafts from the conversation.

    The system NEVER files or sends this (SUPER PROMPT §15). It is for the user
    to copy/download and submit themselves. Personal details are OPTIONAL — the
    body uses placeholders like [Your name] unless the user chooses to add them.
    """
    addressed_to: str           # institution TYPE, e.g. "Officer-in-Charge,
                                # Police Children & Women Bureau"
    subject: str
    body: str                   # full letter text with optional [placeholders]
    includes_personal_details: bool = False
    disclaimer: str
    # whether the agent has already offered to add name/age this conversation
    offered_details: bool = False


# ---------------------------------------------------------------------------
# The blackboard
# ---------------------------------------------------------------------------
class CaseState(BaseModel):
    messages: list[Message] = Field(default_factory=list)
    language: Language = "en"

    # safety
    safety: SafetyStatus = Field(default_factory=SafetyStatus)

    # understanding
    classification: Classification = Field(default_factory=Classification)
    risk: RiskAssessment = Field(default_factory=RiskAssessment)
    info_gaps: list[str] = Field(default_factory=list)
    facts: CollectedFacts = Field(default_factory=CollectedFacts)

    # retrieval
    retrieved: list[GradedChunk] = Field(default_factory=list)
    coverage: Coverage = "none"

    # output
    draft_reply: str | None = None
    draft_guidance: FinalGuidance | None = None
    critic: CriticVerdict | None = None

    # control
    phase: Phase = "open"
    next_action: str | None = None
    iters: dict[str, int] = Field(default_factory=dict)

    # debug / demo: ordered list of agent steps taken this turn (§8 trace)
    trace: list[str] = Field(default_factory=list)

    # Optional progress hook (private, not serialized): the streaming endpoint
    # sets this to observe agent steps live and push them to the UI.
    _on_step: object = PrivateAttr(default=None)

    # ---- helpers ----
    def last_user_message(self) -> str:
        for m in reversed(self.messages):
            if m.role == "user":
                return m.content
        return ""

    def transcript(self) -> str:
        return "\n".join(f"{m.role}: {m.content}" for m in self.messages)

    def bump(self, key: str) -> int:
        """Increment and return a per-loop budget counter."""
        self.iters[key] = self.iters.get(key, 0) + 1
        return self.iters[key]

    def set_step_listener(self, fn) -> None:
        """Register a callback invoked with each agent step name as it happens.
        Used by the streaming endpoint to show live progress in the UI."""
        self._on_step = fn

    def log(self, step: str) -> None:
        self.trace.append(step)
        fn = self._on_step
        if fn is not None:
            try:
                fn(step)
            except Exception:  # noqa: BLE001 - progress is best-effort, never fatal
                pass


# ---------------------------------------------------------------------------
# API request/response (§8)
# ---------------------------------------------------------------------------
class ChatRequest(BaseModel):
    messages: list[Message]
    language: Language = "en"
    # When the user clicks a post-output action button, the frontend sends its
    # id here so the supervisor routes into that sub-flow instead of re-running
    # the whole pipeline from scratch.
    action: str | None = None


class ChatResponse(BaseModel):
    reply: str
    classification: Classification
    risk: RiskAssessment
    final_guidance: FinalGuidance | None = None
    trace: list[str] | None = None
    # Agentic UI additions (all optional — older clients ignore them):
    intake_question: IntakeQuestion | None = None  # agent is asking back
    action_menu: list[ActionOption] = Field(default_factory=list)  # next steps
    reporting_step: ReportingStep | None = None     # inside reporting walkthrough
    complaint: ComplaintDraft | None = None         # autonomously drafted letter
    phase: Phase | None = None
