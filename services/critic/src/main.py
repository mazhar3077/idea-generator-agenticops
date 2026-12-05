"""M12 Critic and Guardrails FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI

from services.critic.src.guardrails import (
    ClaimCheckRequest,
    ClaimCheckResponse,
    SanitizeInputRequest,
    SanitizeInputResponse,
    get_critic_service,
)
from services.knowledge_base.src.store import get_kb_service

app = FastAPI(title="Critic & Guardrails (M12)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "critic"}


@app.get("/ready")
def ready() -> dict[str, object]:
    return {"status": "ready", "stats": get_critic_service().stats}


@app.post("/check", response_model=ClaimCheckResponse)
def check_claim(req: ClaimCheckRequest) -> ClaimCheckResponse:
    kb = None if req.evidence else get_kb_service()
    return get_critic_service().check_claim(
        req, kb_lookup=kb.get_evidence if kb is not None else None
    )


@app.post("/sanitize", response_model=SanitizeInputResponse)
def sanitize(req: SanitizeInputRequest) -> SanitizeInputResponse:
    return get_critic_service().sanitize_input(req)


@app.get("/stats")
def stats() -> dict[str, int]:
    return dict(get_critic_service().stats)
