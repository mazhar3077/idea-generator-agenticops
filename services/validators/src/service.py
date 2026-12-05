"""M9 Validators coordinator running all 4 scoring agents concurrently via asyncio.gather."""

from __future__ import annotations

import asyncio
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from schemas import DimensionScore, EvidenceItem, StudentProfile
from services.niche_analyst.src.analyzer import NicheCluster
from services.validators.src.agents.base import RawScorerFn
from services.validators.src.agents.demand_pain_scorer import score_demand_pain
from services.validators.src.agents.feasibility_learning_scorer import score_feasibility_learning
from services.validators.src.agents.market_competition_scorer import score_market_competition
from services.validators.src.agents.risk_scorer import score_risk
from services.validators.src.features import compute_features
from services.verdict_engine.src.config import load_verdict_config


class ScoreAllRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    target_user: str = ""
    profile: StudentProfile
    evidence: list[EvidenceItem] = Field(default_factory=list)
    estimated_effort_hours: float = 80.0
    niches: list[NicheCluster] = Field(default_factory=list)


class ScoreAllResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scores: list[DimensionScore]
    computed_features: dict[str, Any]
    risk_blocker: str | None = None
    duplicate_product: str | None = None
    fallback_count: int = 0
    retry_count: int = 0


class ValidatorsService:
    """Runs 4 parallel scoring agents covering all 6 required dimensions."""

    def __init__(self) -> None:
        self._cfg = load_verdict_config()
        self.stats: dict[str, int] = {"calls_total": 0, "fallbacks_total": 0, "retries_total": 0}

    async def score_all(
        self,
        req: ScoreAllRequest,
        raw_scorer_fn: RawScorerFn | None = None,
    ) -> ScoreAllResponse:
        self.stats["calls_total"] += 1
        feats = compute_features(
            title=req.title,
            description=req.description,
            target_user=req.target_user,
            profile=req.profile,
            evidence=req.evidence,
            estimated_effort_hours=req.estimated_effort_hours,
            niches=req.niches,
            team_coordination_factor=self._cfg.team_coordination_factor,
        )

        res1, res2, res3, res4 = await asyncio.gather(
            score_demand_pain(req.title, req.description, feats, raw_scorer_fn=raw_scorer_fn),
            score_market_competition(req.title, req.description, feats, raw_scorer_fn=raw_scorer_fn),
            score_feasibility_learning(req.title, req.description, req.profile, feats, raw_scorer_fn=raw_scorer_fn),
            score_risk(req.title, req.description, feats, raw_scorer_fn=raw_scorer_fn),
        )

        scores: list[DimensionScore] = []
        fallback_count = 0
        retry_count = 0
        for dim_scores, fb_used, retries in (res1, res2, res3, res4):
            scores.extend(dim_scores)
            if fb_used:
                fallback_count += 1
            retry_count += retries

        self.stats["fallbacks_total"] += fallback_count
        self.stats["retries_total"] += retry_count

        return ScoreAllResponse(
            scores=scores,
            computed_features=feats,
            risk_blocker=feats.get("legal_blocker"),
            duplicate_product=feats.get("duplicate_product"),
            fallback_count=fallback_count,
            retry_count=retry_count,
        )


_VALIDATORS: ValidatorsService | None = None


def get_validators_service() -> ValidatorsService:
    global _VALIDATORS
    if _VALIDATORS is None:
        _VALIDATORS = ValidatorsService()
    return _VALIDATORS
