"""M9 Validation Agents FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI

from services.validators.src.service import (
    ScoreAllRequest,
    ScoreAllResponse,
    get_validators_service,
)

app = FastAPI(title="Validation Agents (M9)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "validators"}


@app.get("/ready")
def ready() -> dict[str, object]:
    return {"status": "ready", "stats": get_validators_service().stats}


@app.post("/score-all", response_model=ScoreAllResponse)
async def score_all(req: ScoreAllRequest) -> ScoreAllResponse:
    return await get_validators_service().score_all(req)
