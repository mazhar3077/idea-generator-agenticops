"""Challenge penalty handling for M11 Deterministic Verdict Engine."""

from __future__ import annotations

from collections import defaultdict

from schemas import ChallengeObjection, DimensionName, DimensionScore
from services.verdict_engine.src.config import VerdictConfig


def apply_challenge_objections(
    scores: list[DimensionScore],
    objections: list[ChallengeObjection],
    config: VerdictConfig,
) -> tuple[list[DimensionScore], int, int]:
    """Apply supported objections (-0.5 capped at -1.0, -0.1 conf); drop unsupported."""
    accepted_per_dim: dict[DimensionName, int] = defaultdict(int)
    accepted_count = 0
    discarded_count = 0

    for obj in objections:
        if obj.supported and obj.evidence_ids:
            accepted_per_dim[obj.dimension] += 1
            accepted_count += 1
        else:
            discarded_count += 1

    updated_scores: list[DimensionScore] = []
    for item in scores:
        n_acc = accepted_per_dim.get(item.dimension, 0)
        if n_acc == 0:
            updated_scores.append(item)
            continue
        score_penalty = min(
            config.max_penalty_per_dimension,
            n_acc * config.penalty_per_objection,
        )
        conf_penalty = n_acc * config.confidence_penalty_per_objection
        updated_scores.append(
            item.model_copy(
                update={
                    "score": round(max(0.0, item.score - score_penalty), 2),
                    "confidence": round(max(0.0, item.confidence - conf_penalty), 4),
                }
            )
        )

    return updated_scores, accepted_count, discarded_count
