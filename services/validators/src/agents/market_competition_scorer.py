"""Parallel Scorer Agent 2 (M9): Market Competition & Differentiation."""

from __future__ import annotations

from typing import Any

from schemas import DimensionScore
from services.validators.src.agents.base import (
    RawScorerFn,
    build_abstained_score,
    call_model_with_retry_and_fallback,
)
from services.validators.src.features import load_rubric


async def score_market_competition(
    title: str,
    description: str,
    features: dict[str, Any],
    raw_scorer_fn: RawScorerFn | None = None,
) -> tuple[list[DimensionScore], bool, int]:
    comp_rub = load_rubric("competition")
    diff_rub = load_rubric("differentiation")
    comp_ver = f"competition@v{comp_rub.get('version', 1)}"
    diff_ver = f"differentiation@v{diff_rub.get('version', 1)}"

    ev_ids: list[str] = list(features.get("valid_evidence_ids") or [])
    if not ev_ids:
        return (
            [
                build_abstained_score(
                    "competition",
                    comp_ver,
                    "m9-market-scorer",
                    "Abstained: zero valid KB evidence IDs available for competition.",
                ),
                build_abstained_score(
                    "differentiation",
                    diff_ver,
                    "m9-market-scorer",
                    "Abstained: zero valid KB evidence IDs available for differentiation.",
                ),
            ],
            False,
            0,
        )

    direct = int(features.get("direct_competitors", 0))
    funded = int(features.get("funded_competitors", 0))
    oss = int(features.get("open_source_clones", 0))
    gaps = int(features.get("gap_count", 0))
    dup = features.get("duplicate_product")
    desc_low = f"{title} {description}".lower()

    # Higher competition score = fewer/weaker competitors
    comp_raw = 4.4 - 0.35 * min(5, direct) - 0.3 * min(3, funded) - 0.15 * min(3, oss)
    if any(w in desc_low for w in ("niche", "local-first", "cli", "offline", "student")):
        comp_raw += 0.3
    comp_score = round(min(5.0, max(1.0, comp_raw)), 2)

    # Differentiation score: solves clear unaddressed gap unless exact duplicate
    if dup is not None:
        diff_score = 1.5
    else:
        diff_raw = 2.6 + 0.35 * min(3, gaps) + (0.45 if len(description) >= 65 else 0.0)
        if any(w in desc_low for w in ("evidence-backed", "zero lock-in", "offline", "triage", "deterministic")):
            diff_raw += 0.35
        diff_score = round(min(5.0, max(1.5, diff_raw)), 2)

    det_comp = DimensionScore(
        dimension="competition",
        score=comp_score,
        confidence=0.76 if len(ev_ids) >= 3 else 0.48,
        evidence_ids=ev_ids[:3],
        features={
            "direct_competitors": direct,
            "funded_competitors": funded,
            "open_source_clones": oss,
        },
        reason=f"Observed {direct} overlapping KB entries ({funded} funded, {oss} OSS); cited {', '.join(ev_ids[:2])}.",
        rubric_version=comp_ver,
        model="m9-rubric-scorer",
    )
    det_diff = DimensionScore(
        dimension="differentiation",
        score=diff_score,
        confidence=0.78 if len(ev_ids) >= 3 else 0.48,
        evidence_ids=ev_ids[-3:],
        features={"gap_count": gaps, "duplicate_product": dup},
        reason=(
            f"Duplicate flag ({dup}) lowers uniqueness."
            if dup
            else f"Addresses {gaps} workflow gap signal(s) cited in {', '.join(ev_ids[-2:])}."
        ),
        rubric_version=diff_ver,
        model="m9-rubric-scorer",
    )

    sc_comp, fb1, r1 = await call_model_with_retry_and_fallback(
        "competition",
        {"title": title, "description": description, "features": det_comp.features, "evidence_ids": ev_ids[:4]},
        det_comp,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    sc_diff, fb2, r2 = await call_model_with_retry_and_fallback(
        "differentiation",
        {"title": title, "description": description, "features": det_diff.features, "evidence_ids": ev_ids[:4]},
        det_diff,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    return [sc_comp, sc_diff], (fb1 or fb2), (r1 + r2)
