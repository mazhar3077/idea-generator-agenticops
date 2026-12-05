"""FastAPI entrypoint for M11 Verdict Engine."""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel

from schemas import ChallengeObjection, ChallengeResult, VerdictInput, VerdictResult
from services.verdict_engine.src.config import VerdictConfig, load_verdict_config
from services.verdict_engine.src.engine import evaluate_challenge, evaluate_verdict

app = FastAPI(title="M11 Deterministic Verdict Engine", version="1.0.0")
_CONFIG: VerdictConfig | None = None


def get_config() -> VerdictConfig:
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = load_verdict_config()
    return _CONFIG


class ChallengePayload(BaseModel):
    verdict_input: VerdictInput
    objections: list[ChallengeObjection]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "verdict-engine"}


@app.get("/ready")
def ready() -> dict[str, str]:
    cfg = get_config()
    return {"status": "ready", "engine_version": cfg.engine_version}


@app.post("/verdict", response_model=VerdictResult)
def post_verdict(payload: VerdictInput) -> VerdictResult:
    return evaluate_verdict(payload, get_config())


@app.post("/whatif", response_model=VerdictResult)
def post_whatif(payload: VerdictInput) -> VerdictResult:
    return evaluate_verdict(payload, get_config())


@app.post("/challenge", response_model=ChallengeResult)
def post_challenge(payload: ChallengePayload) -> ChallengeResult:
    return evaluate_challenge(payload.verdict_input, payload.objections, get_config())
