"""FastAPI entrypoint for M3 Orchestrator."""

from __future__ import annotations

from fastapi import FastAPI

from schemas import DiscoverRequest, RunStatus, StudentProfile, ValidateRequest
from services.orchestrator.src.engine import get_orchestrator

app = FastAPI(title="M3 Orchestrator", version="1.0.0")


class OrchestrateDiscoverPayload(DiscoverRequest):
    profile: StudentProfile


class OrchestrateValidatePayload(ValidateRequest):
    profile: StudentProfile


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "orchestrator"}


@app.get("/ready")
def ready() -> dict[str, str]:
    _ = get_orchestrator()
    return {"status": "ready"}


@app.post("/orchestrate/discover", response_model=RunStatus)
async def orchestrate_discover(payload: OrchestrateDiscoverPayload) -> RunStatus:
    orch = get_orchestrator()
    req = DiscoverRequest(
        niche=payload.niche,
        goal_override=payload.goal_override,
        max_ideas=payload.max_ideas,
    )
    return await orch.start_discover(payload.profile, req)


@app.post("/orchestrate/validate", response_model=RunStatus)
async def orchestrate_validate(payload: OrchestrateValidatePayload) -> RunStatus:
    orch = get_orchestrator()
    req = ValidateRequest(
        idea_id=payload.idea_id,
        title=payload.title,
        description=payload.description,
        target_user=payload.target_user,
        estimated_effort_hours=payload.estimated_effort_hours,
        clarifications=payload.clarifications,
    )
    return await orch.start_validate(payload.profile, req)
