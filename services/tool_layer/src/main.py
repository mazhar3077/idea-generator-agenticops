"""M5 Tool Layer FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from services.tool_layer.src.service import FetchRequest, FetchResponse, get_tool_layer

app = FastAPI(title="Tool Layer (M5)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "tool-layer"}


@app.get("/ready")
def ready() -> dict[str, object]:
    svc = get_tool_layer()
    return {"status": "ready", "allowlist_size": len(svc.allowlist)}


@app.post("/fetch", response_model=FetchResponse)
async def fetch_external(req: FetchRequest) -> FetchResponse:
    res = await get_tool_layer().fetch(req)
    if res.status_code == 403 and res.error:
        raise HTTPException(status_code=403, detail=res.error)
    return res


@app.get("/stats")
def stats() -> dict[str, int]:
    return dict(get_tool_layer().stats)
