"""M8 Ideation FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI

from schemas import ChallengeObjection
from services.ideation.src.agents import (
    IdeateRequest,
    IdeateResponse,
    SkepticChallengeRequest,
    get_ideation_service,
)

app = FastAPI(title="Idea Generator Agents (M8)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "ideation"}


@app.get("/ready")
def ready() -> dict[str, str]:
    _ = get_ideation_service()
    return {"status": "ready"}


@app.post("/ideate", response_model=IdeateResponse)
def ideate(req: IdeateRequest) -> IdeateResponse:
    return get_ideation_service().ideate(req)


@app.post("/skeptic/challenge", response_model=list[ChallengeObjection])
def skeptic_challenge(req: SkepticChallengeRequest) -> list[ChallengeObjection]:
    return get_ideation_service().skeptic_challenge(req)
