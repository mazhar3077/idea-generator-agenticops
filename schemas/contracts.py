"""Canonical JSON contracts shared across M1-M13."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

GoalType = Literal["startup", "portfolio", "course_project"]
ComputeTier = Literal["laptop", "free_gpu", "paid"]
DimensionName = Literal[
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
]
VerdictType = Literal["GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"]
StabilityType = Literal["STABLE", "BORDERLINE"]
GateStatus = Literal["pass", "fail"]
GateName = Literal["evidence", "feasibility", "risk", "duplicate"]
TraceKind = Literal["tool_call", "llm_call", "decision"]

DIMENSION_NAMES: tuple[DimensionName, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
    "learning",
)
FIRST_FIVE_DIMENSIONS: tuple[DimensionName, ...] = (
    "demand_pain",
    "competition",
    "differentiation",
    "feasibility",
    "risk",
)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


class IdeaCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    summary: str
    problem: str = ""
    customer: str = ""
    niche_tags: list[str] = Field(default_factory=list)
    stage: str = "unknown"
    funding_usd: int | None = None
    source: str
    url: str
    published_at: str
    fetched_at: str
    text: str


class StudentProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: str
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, le=168)
    weeks_available: int = Field(ge=1, le=260)
    team_size: int = Field(ge=1, le=20)
    compute: ComputeTier = "laptop"
    goal: GoalType = "portfolio"
    interests: list[str] = Field(default_factory=list)
    preferred_niche: str | None = None
    profile_version: int = Field(default=1, ge=1)


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    card_id: str
    quote: str
    source: str
    url: str
    retrieved_at: str = Field(default_factory=utc_now_iso)
    score: float | None = None


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: DimensionName
    score: float = Field(ge=0.0, le=5.0)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    features: dict[str, Any] = Field(default_factory=dict)
    reason: str
    rubric_version: str
    model: str
    abstained: bool = False


class GateResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gate: GateName
    status: GateStatus
    reason: str
    details: dict[str, Any] = Field(default_factory=dict)


class WhatIfSuggestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str
    dimension: DimensionName | None = None
    change: str
    delta_score: float = 0.0
    estimated_effort_hours: float | None = None
    new_score: float
    new_verdict: VerdictType
    new_stability: StabilityType


class SensitivityFlip(BaseModel):
    model_config = ConfigDict(extra="forbid")

    perturbation: str
    new_score: float
    new_verdict: VerdictType


class SensitivitySummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    runs: int
    flipped: int
    flips: list[SensitivityFlip] = Field(default_factory=list)


class VersionInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    engine: str
    rubrics: str
    profile_weights: str
    kb_collection: str = "kb@v1"


class ChallengeObjection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objection_id: str
    dimension: DimensionName
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    supported: bool = False
    critic_reason: str = ""


class ChallengeResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    accepted_count: int
    discarded_count: int
    objections: list[ChallengeObjection] = Field(default_factory=list)
    updated_verdict: VerdictResult


class VerdictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    version: int = Field(default=1, ge=1)
    run_id: str
    profile: StudentProfile
    scores: list[DimensionScore]
    unique_sources: int = Field(ge=0)
    unique_platforms: int = Field(ge=0)
    estimated_effort_hours: float = Field(ge=0.0)
    risk_blocker: str | None = None
    duplicate_product: str | None = None
    kb_collection_version: str = "kb@v1"
    rubrics_bundle_version: str = "r1"

    @field_validator("scores")
    @classmethod
    def check_all_six_dimensions(cls, value: list[DimensionScore]) -> list[DimensionScore]:
        dims = {s.dimension for s in value}
        if len(value) != 6 or dims != set(DIMENSION_NAMES):
            raise ValueError("scores must contain exactly one entry for each of the 6 dimensions")
        return value


class VerdictResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    version: int
    run_id: str
    verdict: VerdictType
    stability: StabilityType
    score: float
    confidence: float
    gates: dict[GateName, GateStatus]
    gate_details: list[GateResult] = Field(default_factory=list)
    weights: dict[DimensionName, float]
    thresholds: dict[str, float]
    scores: list[DimensionScore]
    weakest_dimension: DimensionName
    what_would_make_go: list[WhatIfSuggestion] = Field(default_factory=list)
    sensitivity: SensitivitySummary
    versions: VersionInfo
    missing_evidence: list[str] = Field(default_factory=list)
    summary_reason: str = ""


class TraceRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    step_id: int
    parent_step: int | None = None
    agent: str
    kind: TraceKind
    tool: str = ""
    input: str = ""
    output: str = ""
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: int = 0
    retries: int = 0
    model: str = "deterministic"
    cache_hit: bool = False
    error: str | None = None
    ts: str = Field(default_factory=utc_now_iso)


# --- Public API DTOs (M1 / M2 / M3) ---


class UserRegister(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)


class UserLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    access_token: str
    token_type: str = "bearer"
    user_id: str
    email: EmailStr


class ClarifyingQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: str
    field: str
    prompt: str
    options: list[str] = Field(default_factory=list)


class DiscoverRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    niche: str | None = None
    goal_override: GoalType | None = None
    max_ideas: int = Field(default=3, ge=1, le=5)


class ValidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str | None = None
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    target_user: str = Field(default="", max_length=500)
    estimated_effort_hours: float | None = Field(default=None, ge=1.0, le=5000.0)
    clarifications: dict[str, str] = Field(default_factory=dict)


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approved: bool
    reason: str = ""


class WhatIfApplyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str | None = None
    dimension: DimensionName | None = None
    delta_score: float | None = Field(default=None, ge=-5.0, le=5.0)
    revised_description: str | None = None
    revised_effort_hours: float | None = Field(default=None, ge=1.0, le=5000.0)


class IdeaChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: DimensionName
    claim: str = Field(min_length=5, max_length=1000)
    evidence_ids: list[str] = Field(default_factory=list)


class IdeaVersionRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    version: int
    title: str
    description: str
    created_at: str
    verdict: VerdictResult | None = None


class IdeaRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idea_id: str
    user_id: str
    title: str
    source: Literal["own", "generated"]
    latest_version: int
    created_at: str
    verdict: VerdictResult | None = None


class RunStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: str
    user_id: str
    workflow: Literal["discover", "validate", "whatif", "challenge"]
    status: Literal[
        "queued",
        "running",
        "awaiting_clarification",
        "awaiting_approval",
        "completed",
        "failed",
        "cancelled",
    ]
    current_step: str = ""
    idea_id: str | None = None
    questions: list[ClarifyingQuestion] = Field(default_factory=list)
    pending_approval: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)
    traces: list[TraceRecord] = Field(default_factory=list)
    total_cost_usd: float = 0.0
    total_tokens: int = 0
    error: str | None = None
    created_at: str = Field(default_factory=utc_now_iso)
    updated_at: str = Field(default_factory=utc_now_iso)


class CompareResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    left: IdeaRecord
    right: IdeaRecord
    dimension_deltas: dict[DimensionName, float]
    score_delta: float
