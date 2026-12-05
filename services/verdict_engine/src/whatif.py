"""What-would-make-this-GO solver for M11 Verdict Engine."""

from __future__ import annotations

from schemas import (
    DIMENSION_NAMES,
    FIRST_FIVE_DIMENSIONS,
    DimensionName,
    DimensionScore,
    GateResult,
    VerdictInput,
    VerdictType,
    WhatIfSuggestion,
)
from services.verdict_engine.src.config import VerdictConfig
from services.verdict_engine.src.gates import compute_available_hours, evaluate_hard_gates
from services.verdict_engine.src.scoring import (
    compute_overall_confidence,
    compute_weighted_score,
    decide_verdict_from_metrics,
)
from services.verdict_engine.src.sensitivity import run_sensitivity_analysis

_ACTION_HINTS: dict[DimensionName, str] = {
    "demand_pain": "Gather 2+ additional independent user pain reports and validate urgency",
    "competition": "Narrow target segment to an underserved niche with fewer direct incumbents",
    "differentiation": "Add a clear workflow gap feature that existing products lack",
    "feasibility": "Trim MVP scope to reduce effort within available student hours",
    "risk": "Remove high-risk third-party dependencies and add explicit privacy safeguards",
    "learning": "Incorporate target stack skill practice aligned with student profile",
}


def compute_what_would_make_go(
    payload: VerdictInput,
    scores_map: dict[DimensionName, DimensionScore],
    weights: dict[DimensionName, float],
    gate_results: list[GateResult],
    current_verdict: VerdictType,
    current_stability: str,
    config: VerdictConfig,
) -> list[WhatIfSuggestion]:
    """Find smallest meaningful changes that move the idea to GO (and stable GO if borderline)."""
    if current_verdict == "GO" and current_stability == "STABLE":
        return []

    suggestions: list[WhatIfSuggestion] = []
    failed_gates = {g.gate for g in gate_results if g.status == "fail"}

    # Handle hard-gate blockers first
    if "evidence" in failed_gates:
        suggestions.append(
            WhatIfSuggestion(
                change_id="fix_evidence_gate",
                change=(
                    f"Collect at least {config.min_evidence_sources} independent sources "
                    f"across {config.min_evidence_platforms}+ platforms"
                ),
                new_score=compute_weighted_score(scores_map, weights),
                new_verdict="PIVOT",
                new_stability="BORDERLINE",
            )
        )
        return suggestions

    if "risk" in failed_gates:
        suggestions.append(
            WhatIfSuggestion(
                change_id="fix_risk_gate",
                dimension="risk",
                change="Resolve or remove the legal/safety blocker from product scope",
                delta_score=max(0.0, 3.0 - scores_map["risk"].score),
                new_score=compute_weighted_score(scores_map, weights),
                new_verdict="PIVOT",
                new_stability="BORDERLINE",
            )
        )
        return suggestions

    # Build candidate single-dimension improvements (steps of 0.5 up to 5.0)
    base_avail = compute_available_hours(payload.profile, config.team_coordination_factor)
    candidates: list[tuple[float, WhatIfSuggestion]] = []

    for dim in DIMENSION_NAMES:
        orig_score = scores_map[dim].score
        for step_tenths in range(5, 51, 5):
            delta = step_tenths / 10.0
            new_dim_score = min(5.0, round(orig_score + delta, 2))
            if new_dim_score <= orig_score:
                continue
            cloned_map = dict(scores_map)
            cloned_map[dim] = scores_map[dim].model_copy(update={"score": new_dim_score})

            cloned_payload = payload
            est_effort = payload.estimated_effort_hours
            if "feasibility" in failed_gates and dim == "feasibility":
                est_effort = base_avail
                cloned_payload = payload.model_copy(update={"estimated_effort_hours": est_effort})
            if "duplicate" in failed_gates and dim == "differentiation":
                if new_dim_score < config.duplicate_diff_override:
                    continue

            _, g_verdict, _, _ = evaluate_hard_gates(cloned_payload, cloned_map, config)
            if g_verdict is not None:
                continue

            # Ensure all first 5 dims pass floor
            if any(cloned_map[d].score < config.floor for d in FIRST_FIVE_DIMENSIONS):
                continue

            new_w_score = compute_weighted_score(cloned_map, weights)
            conf = compute_overall_confidence(cloned_map, cloned_payload.unique_sources)
            new_v, _, _, _ = decide_verdict_from_metrics(new_w_score, conf, cloned_map, config)
            if new_v != "GO":
                continue

            new_stab, _ = run_sensitivity_analysis(
                cloned_payload, cloned_map, weights, new_v, config
            )
            cost = delta + (0.0 if new_stab == "STABLE" else 0.25)
            hint = _ACTION_HINTS[dim]
            if dim == "feasibility" and payload.estimated_effort_hours > base_avail:
                hint = (
                    f"Scope down effort from {payload.estimated_effort_hours:.0f}h "
                    f"to <= {base_avail:.0f}h"
                )
            candidates.append(
                (
                    cost,
                    WhatIfSuggestion(
                        change_id=f"raise_{dim}_{new_dim_score:.1f}",
                        dimension=dim,
                        change=(
                            f"{hint} (raise {dim} from {orig_score:.1f} to {new_dim_score:.1f})"
                        ),
                        delta_score=round(new_dim_score - orig_score, 2),
                        estimated_effort_hours=est_effort if dim == "feasibility" else None,
                        new_score=new_w_score,
                        new_verdict=new_v,
                        new_stability=new_stab,
                    ),
                )
            )
            if new_stab == "STABLE":
                break

    candidates.sort(
        key=lambda item: (
            item[0],
            scores_map[item[1].dimension].score if item[1].dimension else 5.0,
            -item[1].new_score,
        )
    )
    seen_dims: set[DimensionName | None] = set()
    for _, sug in candidates:
        if sug.dimension not in seen_dims:
            suggestions.append(sug)
            seen_dims.add(sug.dimension)
        if len(suggestions) >= 5:
            break

    return suggestions
