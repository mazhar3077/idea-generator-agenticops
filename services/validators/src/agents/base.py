"""Base validation scorer helpers: strict JSON schema validation, 1 retry, fallback, abstention."""

from __future__ import annotations

import json
import os
from collections.abc import Awaitable, Callable
from typing import Any

import httpx

from schemas import DimensionName, DimensionScore
from services.validators.src.features import load_rubric

RawScorerFn = Callable[[DimensionName, dict[str, Any]], Awaitable[str]]


def build_abstained_score(dimension: DimensionName, rubric_ver: str, model_name: str, reason: str) -> DimensionScore:
    return DimensionScore(
        dimension=dimension,
        score=0.0,
        confidence=0.0,
        evidence_ids=[],
        features={},
        reason=reason,
        rubric_version=rubric_ver,
        model=model_name,
        abstained=True,
    )


async def call_model_with_retry_and_fallback(
    dimension: DimensionName,
    prompt_payload: dict[str, Any],
    deterministic_score: DimensionScore,
    valid_evidence_ids: set[str],
    raw_scorer_fn: RawScorerFn | None = None,
) -> tuple[DimensionScore, bool, int]:
    """Call M10 scoring endpoint (or custom callable), validate JSON with 1 retry, else fallback.

    Returns (DimensionScore, fallback_used, retries_count).
    """
    model_url = os.getenv("SCORING_MODEL_URL", "").strip()
    if raw_scorer_fn is None and (not model_url or model_url == "local"):
        return deterministic_score, False, 0

    rubric = load_rubric(dimension)
    rubric_ver = f"{dimension}@v{rubric.get('version', 1)}"
    retries = 0

    for attempt in range(2):
        try:
            if raw_scorer_fn is not None:
                raw_text = await raw_scorer_fn(dimension, prompt_payload)
            else:
                async with httpx.AsyncClient(timeout=12.0) as client:
                    resp = await client.post(
                        f"{model_url}/score",
                        json={"dimension": dimension, "payload": prompt_payload, "rubric": rubric},
                    )
                    resp.raise_for_status()
                    raw_text = resp.text

            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Scorer output JSON must be an object")

            # Ensure model did not fabricate evidence IDs
            cited = [str(e) for e in (parsed.get("evidence_ids") or []) if str(e) in valid_evidence_ids]
            if parsed.get("evidence_ids") and not cited and dimension in (
                "demand_pain",
                "competition",
                "differentiation",
            ):
                return (
                    build_abstained_score(
                        dimension,
                        rubric_ver,
                        str(parsed.get("model") or "m10-scorer"),
                        "Abstained: model cited zero valid KB evidence IDs.",
                    ),
                    False,
                    retries,
                )

            score_obj = DimensionScore(
                dimension=dimension,
                score=float(parsed["score"]),
                confidence=float(parsed["confidence"]),
                evidence_ids=cited or deterministic_score.evidence_ids,
                features=deterministic_score.features,
                reason=str(parsed.get("reason") or deterministic_score.reason),
                rubric_version=rubric_ver,
                model=str(parsed.get("model") or "m10-scorer"),
                abstained=bool(parsed.get("abstained", False)),
            )
            return score_obj, False, retries
        except Exception:
            if attempt == 0:
                retries += 1
                continue

    # Logged deterministic fallback after 1 failed retry
    fb = deterministic_score.model_copy(
        update={
            "model": f"{deterministic_score.model}+fallback",
            "reason": f"[Fallback after invalid JSON/error] {deterministic_score.reason}",
        }
    )
    return fb, True, retries
