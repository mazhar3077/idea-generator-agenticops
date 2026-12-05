"""M4 Scout Agents FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI

from services.scouts.src.collectors import (
    ScoutCollectRequest,
    ScoutCollectResponse,
    get_scout_service,
)

app = FastAPI(title="Scout Agents (M4)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "scouts"}


@app.get("/ready")
def ready() -> dict[str, str]:
    return {"status": "ready", "tool_layer_mode": get_scout_service().m5.tool_layer_url}


@app.post("/scout/collect", response_model=ScoutCollectResponse)
async def collect(req: ScoutCollectRequest) -> ScoutCollectResponse:
    return await get_scout_service().collect(req)
