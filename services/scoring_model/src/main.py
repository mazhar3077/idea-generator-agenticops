"""M10 Scoring Model FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI

from services.scoring_model.src.service import ScoreOutput, ScoreRequest, get_scoring_model_service

app = FastAPI(title="Scoring Model Service (M10)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "scoring-model"}


@app.get("/ready")
def ready() -> dict[str, object]:
    svc = get_scoring_model_service()
    return {
        "status": "ready",
        "weights_available": svc.weights_available(),
        "fallback_enabled": True,
        "stats": svc.stats,
    }


@app.post("/score", response_model=ScoreOutput)
async def score(req: ScoreRequest) -> ScoreOutput:
    return await get_scoring_model_service().score(req)
