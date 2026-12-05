"""Weighted scoring, confidence, floor, and threshold rules for M11."""

from __future__ import annotations

from schemas import (
    DIMENSION_NAMES,
    FIRST_FIVE_DIMENSIONS,
    DimensionName,
    DimensionScore,
    VerdictType,
)
from services.verdict_engine.src.config import VerdictConfig


def compute_weighted_score(
    scores_map: dict[DimensionName, DimensionScore],
    weights: dict[DimensionName, float],
) -> float:
    """Weighted sum on 0-100 scale: sum(weight_i * score_i) / 5."""
    weighted_sum = sum(weights[dim] * scores_map[dim].score for dim in DIMENSION_NAMES)
    return round(weighted_sum / 5.0, 2)


def compute_overall_confidence(
    scores_map: dict[DimensionName, DimensionScore],
    unique_sources: int,
) -> float:
    """0.7 * mean(dimension confidence) + 0.3 * min(1, sources / 5)."""
    mean_conf = sum(scores_map[dim].confidence for dim in DIMENSION_NAMES) / len(DIMENSION_NAMES)
    source_term = min(1.0, unique_sources / 5.0)
    return round(0.7 * mean_conf + 0.3 * source_term, 4)


def find_weakest_dimension(
    scores_map: dict[DimensionName, DimensionScore],
    floor: float,
) -> DimensionName:
    """Identify weakest dimension, prioritizing floor breaches on the first 5 dimensions."""
    breaches = [dim for dim in FIRST_FIVE_DIMENSIONS if scores_map[dim].score < floor]
    candidates = breaches if breaches else list(DIMENSION_NAMES)
    return min(candidates, key=lambda d: scores_map[d].score)


def decide_verdict_from_metrics(
    weighted_score: float,
    confidence: float,
    scores_map: dict[DimensionName, DimensionScore],
    config: VerdictConfig,
) -> tuple[VerdictType, DimensionName, str, list[str]]:
    """Apply confidence gate, T_go/T_no thresholds, and first-five-dimension floor."""
    weakest = find_weakest_dimension(scores_map, config.floor)
    if confidence < config.confidence_threshold:
        msg = (
            f"Overall confidence {confidence:.2f} is below threshold "
            f"{config.confidence_threshold:.2f}; abstaining instead of guessing."
        )
        return "INSUFFICIENT_EVIDENCE", weakest, msg, [msg]

    breached = [dim for dim in FIRST_FIVE_DIMENSIONS if scores_map[dim].score < config.floor]

    if weighted_score < config.t_no:
        return (
            "NO-GO",
            weakest,
            f"Weighted score {weighted_score:.1f} is below T_no ({config.t_no:.1f}).",
            [],
        )

    if weighted_score >= config.t_go and not breached:
        return (
            "GO",
            weakest,
            (
                f"Weighted score {weighted_score:.1f} >= T_go ({config.t_go:.1f}) "
                f"with no floor breaches on core dimensions."
            ),
            [],
        )

    if breached:
        reason = (
            f"Core dimension '{weakest}' scored {scores_map[weakest].score:.1f} "
            f"below floor {config.floor:.1f}; pivot recommended."
        )
    else:
        reason = (
            f"Weighted score {weighted_score:.1f} is between T_no ({config.t_no:.1f}) "
            f"and T_go ({config.t_go:.1f}); weakest dimension is '{weakest}'."
        )
    return "PIVOT", weakest, reason, []
