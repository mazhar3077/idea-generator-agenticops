"""M13 AgenticOps FastAPI service."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from schemas import TraceRecord
from services.agenticops.src.drift import DriftReport, compute_drift_report
from services.agenticops.src.metrics import collect_agenticops_metrics, format_prometheus_metrics
from services.agenticops.src.registry import RegistrySnapshot, load_registry_snapshot
from services.agenticops.src.tracing import append_trace_record, read_trace_records
from services.profile_cache.src.models import get_session, init_db

init_db()
app = FastAPI(title="AgenticOps (M13)", version="1.0.0")


def db_dep() -> Generator[Session, None, None]:
    db = get_session()
    try:
        yield db
    finally:
        db.close()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "agenticops"}


@app.get("/ready")
def ready() -> dict[str, object]:
    snap = load_registry_snapshot()
    return {"status": "ready", "registry_bundle": snap.rubrics_bundle_version}


@app.post("/trace")
def record_trace(record: TraceRecord) -> dict[str, Any]:
    path = append_trace_record(record)
    return {"recorded": True, "path": str(path), "step_id": record.step_id}


@app.get("/runs/{run_id}/trace", response_model=list[TraceRecord])
def get_run_trace(run_id: str) -> list[TraceRecord]:
    recs = read_trace_records(run_id)
    if not recs:
        raise HTTPException(status_code=404, detail="Trace not found for run_id")
    return recs


@app.get("/registry", response_model=RegistrySnapshot)
def get_registry() -> RegistrySnapshot:
    return load_registry_snapshot()


@app.get("/drift", response_model=DriftReport)
def get_drift() -> DriftReport:
    return compute_drift_report(out_path=None)


@app.get("/metrics")
def get_metrics(
    format: str = Query("json", pattern="^(json|prometheus)$"),
    db: Session = Depends(db_dep),
) -> Any:
    data = collect_agenticops_metrics(db)
    if format == "prometheus":
        return PlainTextResponse(format_prometheus_metrics(data), media_type="text/plain")
    return data
