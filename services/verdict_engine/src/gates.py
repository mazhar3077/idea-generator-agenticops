"""Hard gates for M11 Deterministic Verdict Engine."""

from __future__ import annotations

from schemas import (
    DimensionName,
    DimensionScore,
    GateResult,
    StudentProfile,
    VerdictInput,
    VerdictType,
)
from services.verdict_engine.src.config import VerdictConfig


def compute_available_hours(profile: StudentProfile, team_coordination_factor: float) -> float:
    """Compute available build hours for solo student (1.0x) or multi-person team."""
    if profile.team_size <= 1:
        team_multiplier = 1.0
    else:
        team_multiplier = 1.0 + team_coordination_factor * (profile.team_size - 1)
    return round(profile.hours_per_week * profile.weeks_available * team_multiplier, 1)


def evaluate_hard_gates(
    payload: VerdictInput,
    scores_map: dict[DimensionName, DimensionScore],
    config: VerdictConfig,
) -> tuple[list[GateResult], VerdictType | None, str, list[str]]:
    """Evaluate all four hard gates in assignment precedence order."""
    results: list[GateResult] = []
    missing_evidence: list[str] = []

    # 1. Evidence gate: >= 3 independent sources on >= 2 platforms
    if (
        payload.unique_sources >= config.min_evidence_sources
        and payload.unique_platforms >= config.min_evidence_platforms
    ):
        results.append(
            GateResult(
                gate="evidence",
                status="pass",
                reason=(
                    f"{payload.unique_sources} independent sources across "
                    f"{payload.unique_platforms} platforms."
                ),
                details={
                    "unique_sources": payload.unique_sources,
                    "unique_platforms": payload.unique_platforms,
                },
            )
        )
    else:
        if payload.unique_sources < config.min_evidence_sources:
            missing_evidence.append(
                f"Need at least {config.min_evidence_sources} independent sources "
                f"(found {payload.unique_sources})."
            )
        if payload.unique_platforms < config.min_evidence_platforms:
            missing_evidence.append(
                f"Need at least {config.min_evidence_platforms} platforms "
                f"(found {payload.unique_platforms})."
            )
        results.append(
            GateResult(
                gate="evidence",
                status="fail",
                reason=" ".join(missing_evidence),
                details={
                    "unique_sources": payload.unique_sources,
                    "unique_platforms": payload.unique_platforms,
                },
            )
        )

    # 2. Feasibility gate: estimated_effort_hours <= available_hours
    available_hours = compute_available_hours(payload.profile, config.team_coordination_factor)
    hours_gap = round(payload.estimated_effort_hours - available_hours, 1)
    if hours_gap <= 0.0:
        results.append(
            GateResult(
                gate="feasibility",
                status="pass",
                reason=(
                    f"Estimated effort {payload.estimated_effort_hours:.1f}h fits within "
                    f"{available_hours:.1f}h capacity."
                ),
                details={
                    "estimated_effort_hours": payload.estimated_effort_hours,
                    "available_hours": available_hours,
                    "hours_gap": 0.0,
                },
            )
        )
    else:
        results.append(
            GateResult(
                gate="feasibility",
                status="fail",
                reason=(
                    f"Estimated effort ({payload.estimated_effort_hours:.1f}h) exceeds "
                    f"available capacity ({available_hours:.1f}h) by {hours_gap:.1f}h."
                ),
                details={
                    "estimated_effort_hours": payload.estimated_effort_hours,
                    "available_hours": available_hours,
                    "hours_gap": hours_gap,
                },
            )
        )

    # 3. Risk gate: no legal or safety blocker
    if not payload.risk_blocker:
        results.append(
            GateResult(
                gate="risk",
                status="pass",
                reason="No legal or safety blocker identified.",
            )
        )
    else:
        results.append(
            GateResult(
                gate="risk",
                status="fail",
                reason=f"Legal or safety blocker: {payload.risk_blocker}",
                details={"blocker": payload.risk_blocker},
            )
        )

    # 4. Duplicate gate: no same-user clone unless Differentiation >= 3.0
    diff_score = scores_map["differentiation"].score
    if not payload.duplicate_product or diff_score >= config.duplicate_diff_override:
        reason = "No identical same-user product conflict."
        if payload.duplicate_product:
            reason = (
                f"Existing product '{payload.duplicate_product}' found, "
                f"but differentiation score {diff_score:.1f} "
                f">= {config.duplicate_diff_override:.1f}."
            )
        results.append(GateResult(gate="duplicate", status="pass", reason=reason))
    else:
        results.append(
            GateResult(
                gate="duplicate",
                status="fail",
                reason=(
                    f"Duplicate of existing product '{payload.duplicate_product}' "
                    f"with differentiation {diff_score:.1f} < {config.duplicate_diff_override:.1f}."
                ),
                details={
                    "duplicate_product": payload.duplicate_product,
                    "differentiation": diff_score,
                },
            )
        )

    # Precedence: first failing gate decides verdict
    for gate_res in results:
        if gate_res.status == "fail":
            verdict: VerdictType = (
                "INSUFFICIENT_EVIDENCE" if gate_res.gate == "evidence" else "NO-GO"
            )
            return results, verdict, gate_res.reason, missing_evidence

    return results, None, "", missing_evidence
