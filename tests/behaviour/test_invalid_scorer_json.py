"""Behaviour test: invalid JSON returned by scorer -> 1 retry -> logged deterministic fallback."""

from __future__ import annotations

import json

import pytest

from schemas import DimensionName, EvidenceItem, StudentProfile
from services.validators.src.service import ScoreAllRequest, ValidatorsService


def _req() -> ScoreAllRequest:
    return ScoreAllRequest(
        title="Local-First CI Flake CLI",
        description="Detects flaky CI tests offline for student teams.",
        target_user="DevOps students",
        profile=StudentProfile(
            user_id="u1",
            skills=["python"],
            hours_per_week=12,
            weeks_available=8,
            team_size=1,
            compute="laptop",
            goal="portfolio",
        ),
        evidence=[
            EvidenceItem(
                evidence_id="card_1#c0",
                card_id="card_1",
                quote="Developers struggle with flaky pytest CI logs.",
                source="hackernews",
                url="https://news.ycombinator.com/item?id=1",
            )
        ],
        estimated_effort_hours=50.0,
    )


@pytest.mark.asyncio
async def test_invalid_scorer_json_retries_then_falls_back() -> None:
    attempts: dict[str, int] = {}

    async def flaky_or_broken_scorer(dim: DimensionName, _payload: dict) -> str:
        attempts[dim] = attempts.get(dim, 0) + 1
        if dim == "demand_pain" and attempts[dim] == 1:
            # Malformed on attempt 1, valid JSON on retry 2
            return "{not valid json!!!"
        if dim == "demand_pain" and attempts[dim] == 2:
            return json.dumps(
                {
                    "score": 4.0,
                    "confidence": 0.8,
                    "evidence_ids": ["card_1#c0"],
                    "reason": "Recovered on retry.",
                    "model": "test-scorer",
                }
            )
        # Always malformed for risk -> triggers logged fallback after 1 retry
        if dim == "risk":
            return "not-json-at-all"
        return json.dumps(
            {
                "score": 3.5,
                "confidence": 0.75,
                "evidence_ids": ["card_1#c0"],
                "reason": "Valid JSON",
                "model": "test-scorer",
            }
        )

    svc = ValidatorsService()
    res = await svc.score_all(_req(), raw_scorer_fn=flaky_or_broken_scorer)
    by_dim = {s.dimension: s for s in res.scores}
    assert len(res.scores) == 6
    assert attempts["demand_pain"] == 2
    assert by_dim["demand_pain"].score == 4.0
    assert attempts["risk"] == 2
    assert "+fallback" in by_dim["risk"].model
    assert res.fallback_count >= 1
    assert res.retry_count >= 2
