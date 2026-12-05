"""Parallel Scorer Agent 4 (M9): Risk (legal, privacy, safety, platform dependency)."""

from __future__ import annotations

from typing import Any

from schemas import DimensionScore
from services.validators.src.agents.base import RawScorerFn, call_model_with_retry_and_fallback
from services.validators.src.features import load_rubric


async def score_risk(
    title: str,
    description: str,
    features: dict[str, Any],
    raw_scorer_fn: RawScorerFn | None = None,
) -> tuple[list[DimensionScore], bool, int]:
    rubric = load_rubric("risk")
    rubric_ver = f"risk@v{rubric.get('version', 1)}"
    ev_ids: list[str] = list(features.get("valid_evidence_ids") or [])
    legal_blocker = features.get("legal_blocker")
    pii_flag = bool(features.get("privacy_pii_flag", False))

    if legal_blocker:
        risk_score = 0.5
        reason = str(legal_blocker)
    elif pii_flag:
        risk_score = 2.8
        reason = "Handles sensitive user/PII data; requires strict encryption and consent controls."
    else:
        risk_score = 4.2
        reason = "No legal, safety, or severe platform lock-in blocker detected."

    det = DimensionScore(
        dimension="risk",
        score=risk_score,
        confidence=0.84 if legal_blocker or ev_ids else 0.65,
        evidence_ids=ev_ids[:2],
        features={"legal_blocker": bool(legal_blocker), "privacy_pii_flag": pii_flag},
        reason=reason,
        rubric_version=rubric_ver,
        model="m9-rubric-scorer",
    )
    sc, fb, retries = await call_model_with_retry_and_fallback(
        "risk",
        {"title": title, "description": description, "features": det.features},
        det,
        set(ev_ids),
        raw_scorer_fn=raw_scorer_fn,
    )
    return [sc], fb, retries
