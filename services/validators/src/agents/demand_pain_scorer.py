"""Parallel Scorer Agent 1 (M9): Demand and Pain."""

from __future__ import annotations

from typing import Any

from schemas import DimensionScore
from services.validators.src.agents.base import (
    RawScorerFn,
    build_abstained_score,
    call_model_with_retry_and_fallback,
)
from services.validators.src.features import load_rubric


async def score_demand_pain(
    title: str,
    description: str,
    features: dict[str, Any],
    raw_scorer_fn: RawScorerFn | None = None,
) -> tuple[list[DimensionScore], bool, int]:
    rubric = load_rubric("demand_pain")
    rubric_ver = f"demand_pain@v{rubric.get('version', 1)}"
    ev_ids: list[str] = list(features.get("valid_evidence_ids") or [])
    n_src = int(features.get("n_sources", 0))
    n_plat = int(features.get("n_platforms", 0))
    complaints = int(features.get("complaint_count", 0))
    trend_dir = str(features.get("trend_direction", "flat"))

    if not ev_ids:
        return (
            [
                build_abstained_score(
                    "demand_pain",
                    rubric_ver,
                    "m9-demand-scorer",
                    "Abstained: zero valid KB evidence IDs available for demand_pain.",
                )
            ],
            False,
            0,
        )

    score = 1.5 + 0.45 * min(5, n_src) + 0.35 * min(2, n_plat) + 0.2 * min(3, complaints)
    if trend_dir == "rising":
        score += 0.35
    score = round(min(5.0, max(0.5, score)), 2)
    conf = round(min(0.92, 0.45 + 0.08 * min(4, n_src) + 0.06 * min(2, n_plat)), 2)

    det = DimensionScore(
        dimension="demand_pain",
        score=score,
        confidence=conf,
        evidence_ids=ev_ids[:3],
        features={
            "n_sources": n_src,
            "n_platforms": n_plat,
            "complaint_count": complaints,
            "trend_direction": trend_dir,
        },
        reason=(
            f"Found {n_src} sources across {n_plat} platform(s) with {complaints} complaint signal(s) "
            f"(trend={trend_dir}); cited {', '.join(ev_ids[:3])}."
        ),
        rubric_version=rubric_ver,
        model="m9-rubric-scorer",
    )
    sc, fb, retries = await call_model_with_retry_and_fallback(
        "demand_pain",
        {"title": title, "description": description, "features": det.features, "evidence_ids": ev_ids[:4]},
        det,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    return [sc], fb, retries
