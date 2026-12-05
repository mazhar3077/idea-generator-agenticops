"""Sensitivity analysis (14 runs) for M11 Verdict Engine."""

from __future__ import annotations

from schemas import (
    DIMENSION_NAMES,
    DimensionName,
    DimensionScore,
    SensitivityFlip,
    SensitivitySummary,
    StabilityType,
    VerdictInput,
    VerdictType,
)
from services.verdict_engine.src.config import VerdictConfig
from services.verdict_engine.src.gates import evaluate_hard_gates
from services.verdict_engine.src.scoring import (
    compute_overall_confidence,
    compute_weighted_score,
    decide_verdict_from_metrics,
)


def perturb_weights(
    base_weights: dict[DimensionName, float],
    target_dim: DimensionName,
    pct_delta: float,
) -> dict[DimensionName, float]:
    """Adjust target_dim weight by +/- pct_delta and redistribute difference proportionally."""
    old_w = base_weights[target_dim]
    new_w = max(0.0, old_w * (1.0 + pct_delta))
    diff = old_w - new_w
    other_sum = sum(base_weights[d] for d in DIMENSION_NAMES if d != target_dim)

    perturbed: dict[DimensionName, float] = {}
    for dim in DIMENSION_NAMES:
        if dim == target_dim:
            perturbed[dim] = new_w
        elif other_sum > 0.0:
            perturbed[dim] = max(0.0, base_weights[dim] + diff * (base_weights[dim] / other_sum))
        else:
            perturbed[dim] = base_weights[dim]

    # Exact renormalization to prevent floating drift
    total = sum(perturbed.values())
    if total > 0.0:
        perturbed = {d: perturbed[d] * 100.0 / total for d in DIMENSION_NAMES}
    return perturbed


def _single_run_verdict(
    payload: VerdictInput,
    scores_map: dict[DimensionName, DimensionScore],
    weights: dict[DimensionName, float],
    config: VerdictConfig,
) -> tuple[VerdictType, float]:
    _, gate_verdict, _, _ = evaluate_hard_gates(payload, scores_map, config)
    w_score = compute_weighted_score(scores_map, weights)
    if gate_verdict is not None:
        return gate_verdict, w_score
    conf = compute_overall_confidence(scores_map, payload.unique_sources)
    verdict, _, _, _ = decide_verdict_from_metrics(w_score, conf, scores_map, config)
    return verdict, w_score


def run_sensitivity_analysis(
    payload: VerdictInput,
    scores_map: dict[DimensionName, DimensionScore],
    base_weights: dict[DimensionName, float],
    base_verdict: VerdictType,
    config: VerdictConfig,
) -> tuple[StabilityType, SensitivitySummary]:
    """Run 12 weight perturbations (+/-20%) and 2 score perturbations (+/-1 on least confident)."""
    flips: list[SensitivityFlip] = []
    runs = 0

    # 12 weight perturbations
    for dim in DIMENSION_NAMES:
        for sign, label in ((1.0, "+20%"), (-1.0, "-20%")):
            runs += 1
            p_weights = perturb_weights(base_weights, dim, sign * config.weight_perturbation_pct)
            new_v, new_s = _single_run_verdict(payload, scores_map, p_weights, config)
            if new_v != base_verdict:
                flips.append(
                    SensitivityFlip(
                        perturbation=f"{dim} weight {label}",
                        new_score=new_s,
                        new_verdict=new_v,
                    )
                )

    # 2 score perturbations on the least confident dimension
    least_conf_dim = min(DIMENSION_NAMES, key=lambda d: scores_map[d].confidence)
    for delta, label in (
        (config.score_perturbation_points, "+1.0"),
        (-config.score_perturbation_points, "-1.0"),
    ):
        runs += 1
        cloned_map = dict(scores_map)
        orig = scores_map[least_conf_dim]
        clamped_score = round(min(5.0, max(0.0, orig.score + delta)), 2)
        cloned_map[least_conf_dim] = orig.model_copy(update={"score": clamped_score})
        new_v, new_s = _single_run_verdict(payload, cloned_map, base_weights, config)
        if new_v != base_verdict:
            flips.append(
                SensitivityFlip(
                    perturbation=f"{least_conf_dim} score {label}",
                    new_score=new_s,
                    new_verdict=new_v,
                )
            )

    stability: StabilityType = "BORDERLINE" if flips else "STABLE"
    return stability, SensitivitySummary(runs=runs, flipped=len(flips), flips=flips)
