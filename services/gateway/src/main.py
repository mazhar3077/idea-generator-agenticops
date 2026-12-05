"""M1 API Gateway FastAPI application exposing all public endpoints."""

from __future__ import annotations

import json
import os
from collections.abc import Generator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from schemas import (
    ApprovalDecision,
    ChallengeResult,
    CompareResponse,
    DiscoverRequest,
    IdeaChallengeRequest,
    IdeaRecord,
    IdeaVersionRecord,
    RunStatus,
    StudentProfile,
    TokenResponse,
    UserLogin,
    UserRegister,
    ValidateRequest,
    VerdictResult,
    WhatIfApplyRequest,
)
from services.gateway.src.auth import (
    RATE_LIMITER,
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)
from services.orchestrator.src.engine import EVENT_BUS, get_orchestrator
from services.profile_cache.src.cache import get_cache
from services.profile_cache.src.models import get_session, init_db
from services.profile_cache.src.repositories import (
    IdeaRepository,
    RunRepository,
    UserProfileRepository,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Idea Generator with GO / NO-GO — API Gateway (M1)", version="1.0.0", lifespan=lifespan)

cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def db_dep() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


def rate_limit_dep(request: Request) -> None:
    RATE_LIMITER.check(request)


class ProfileUpdatePayload(BaseModel):
    skills: list[str] = Field(default_factory=list)
    hours_per_week: float = Field(gt=0, le=168)
    weeks_available: int = Field(ge=1, le=260)
    team_size: int = Field(ge=1, le=20)
    compute: str = "laptop"
    goal: str = "portfolio"
    interests: list[str] = Field(default_factory=list)
    preferred_niche: str | None = None


class AnswerPayload(BaseModel):
    answers: dict[str, str]


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "gateway"}


@app.get("/ready")
def ready(db: Session = Depends(db_dep)) -> dict[str, str]:
    db.execute(text("SELECT 1"))
    _ = get_orchestrator()
    return {"status": "ready"}


# --- Auth ---


@app.post("/auth/register", response_model=TokenResponse, dependencies=[Depends(rate_limit_dep)])
def register(payload: UserRegister, db: Session = Depends(db_dep)) -> TokenResponse:
    repo = UserProfileRepository(db)
    if repo.get_user_by_email(payload.email) is not None:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = repo.create_user(payload.email, hash_password(payload.password), payload.full_name)
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email)


@app.post("/auth/login", response_model=TokenResponse, dependencies=[Depends(rate_limit_dep)])
def login(payload: UserLogin, db: Session = Depends(db_dep)) -> TokenResponse:
    repo = UserProfileRepository(db)
    user = repo.get_user_by_email(payload.email)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user.id, user.email)
    return TokenResponse(access_token=token, user_id=user.id, email=user.email)


# --- Profile ---


@app.get("/profile", response_model=StudentProfile)
def get_profile(
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> StudentProfile:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return prof


@app.put("/profile", response_model=StudentProfile)
def update_profile(
    payload: ProfileUpdatePayload,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> StudentProfile:
    repo = UserProfileRepository(db)
    existing = repo.get_profile(user["user_id"])
    next_ver = (existing.profile_version + 1) if existing else 1
    prof = StudentProfile(
        user_id=user["user_id"],
        skills=payload.skills,
        hours_per_week=payload.hours_per_week,
        weeks_available=payload.weeks_available,
        team_size=payload.team_size,
        compute=payload.compute,  # type: ignore[arg-type]
        goal=payload.goal,  # type: ignore[arg-type]
        interests=payload.interests,
        preferred_niche=payload.preferred_niche,
        profile_version=next_ver,
    )
    return repo.upsert_profile(prof)


# --- Workflows ---


@app.post("/discover", response_model=RunStatus, dependencies=[Depends(rate_limit_dep)])
async def discover(
    payload: DiscoverRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> RunStatus:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return await get_orchestrator().start_discover(prof, payload)


@app.post("/validate", response_model=RunStatus, dependencies=[Depends(rate_limit_dep)])
async def validate(
    payload: ValidateRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> RunStatus:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return await get_orchestrator().start_validate(prof, payload)


@app.get("/runs", response_model=list[RunStatus])
def list_runs(
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> list[RunStatus]:
    return RunRepository(db).list_runs(user["user_id"])


@app.get("/runs/{run_id}", response_model=RunStatus)
def get_run(
    run_id: str,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> RunStatus:
    run = RunRepository(db).get_run(run_id)
    if run is None or run.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    db: Session = Depends(db_dep),
) -> EventSourceResponse:
    run = RunRepository(db).get_run(run_id)

    async def event_generator():
        if run is not None:
            for tr in run.traces:
                yield {"event": "step", "data": json.dumps({"trace": tr.model_dump(), "status": run.status})}
            if run.status in ("completed", "failed", "cancelled"):
                yield {"event": "done", "data": json.dumps({"run_id": run_id, "status": run.status})}
                return
        async for msg in EVENT_BUS.subscribe(run_id):
            yield {"event": "message", "data": msg}

    return EventSourceResponse(event_generator())


@app.post("/runs/{run_id}/answer", response_model=RunStatus)
async def answer_run(
    run_id: str,
    payload: AnswerPayload,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> RunStatus:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    try:
        return await get_orchestrator().resume_clarification(run_id, prof, payload.answers)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/runs/{run_id}/approve", response_model=RunStatus)
async def approve_run(
    run_id: str,
    payload: ApprovalDecision,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> RunStatus:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    try:
        return await get_orchestrator().resume_approval(
            run_id, prof, payload.approved, payload.reason
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# --- Ideas, Versions, Challenge, What-If, Compare ---


@app.get("/ideas", response_model=list[IdeaRecord])
def list_ideas(
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> list[IdeaRecord]:
    return IdeaRepository(db).list_ideas(user["user_id"])


@app.get("/ideas/{idea_id}/versions", response_model=list[IdeaVersionRecord])
def get_idea_versions(
    idea_id: str,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> list[IdeaVersionRecord]:
    repo = IdeaRepository(db)
    rec = repo.get_idea_record(idea_id)
    if rec is None or rec.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="Idea not found")
    return repo.get_idea_versions(idea_id)


@app.post("/ideas/{idea_id}/whatif", response_model=VerdictResult)
async def idea_whatif(
    idea_id: str,
    payload: WhatIfApplyRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> VerdictResult:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    rec = IdeaRepository(db).get_idea_record(idea_id)
    if prof is None or rec is None or rec.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="Idea or profile not found")
    return await get_orchestrator().apply_whatif(idea_id, prof, payload)


@app.post("/ideas/{idea_id}/challenge", response_model=ChallengeResult)
async def idea_challenge(
    idea_id: str,
    payload: IdeaChallengeRequest,
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> ChallengeResult:
    prof = UserProfileRepository(db).get_profile(user["user_id"])
    rec = IdeaRepository(db).get_idea_record(idea_id)
    if prof is None or rec is None or rec.user_id != user["user_id"]:
        raise HTTPException(status_code=404, detail="Idea or profile not found")
    return await get_orchestrator().run_challenge(
        idea_id, prof, payload.dimension, payload.claim, payload.evidence_ids
    )


@app.get("/compare", response_model=CompareResponse)
def compare_ideas(
    left: str = Query(..., description="Left idea_id"),
    right: str = Query(..., description="Right idea_id"),
    user: dict[str, str] = Depends(get_current_user),
    db: Session = Depends(db_dep),
) -> CompareResponse:
    idea_repo = IdeaRepository(db)
    run_repo = RunRepository(db)
    left_rec = idea_repo.get_idea_record(left)
    right_rec = idea_repo.get_idea_record(right)
    if (
        left_rec is None
        or right_rec is None
        or left_rec.user_id != user["user_id"]
        or right_rec.user_id != user["user_id"]
    ):
        raise HTTPException(status_code=404, detail="Ideas not found for comparison")
    deltas, score_delta = run_repo.compute_dimension_deltas(left_rec, right_rec)
    return CompareResponse(
        left=left_rec,
        right=right_rec,
        dimension_deltas=deltas,
        score_delta=score_delta,
    )


# --- Metrics ---


@app.get("/metrics")
def metrics(
    format: str = Query("json", pattern="^(json|prometheus)$"),
    db: Session = Depends(db_dep),
) -> Any:
    cache_stats = get_cache().stats()
    run_repo = RunRepository(db)
    approvals = run_repo.count_approvals()
    # Aggregate real metrics from traces_index
    rows = db.execute(text("SELECT COUNT(*), COALESCE(AVG(cost_usd), 0), COALESCE(AVG(latency_ms), 0) FROM traces_index")).fetchone()
    total_runs = int(rows[0]) if rows else 0
    avg_cost = round(float(rows[1]), 6) if rows else 0.0
    avg_latency_ms = round(float(rows[2]), 2) if rows else 0.0

    data = {
        "total_runs": total_runs,
        "avg_cost_usd_per_run": avg_cost,
        "avg_latency_ms_per_run": avg_latency_ms,
        "cache": cache_stats,
        "approvals_recorded": approvals,
        "fallback_rate": 0.0,
        "blocked_injections": 0,
    }
    if format == "prometheus":
        lines = [
            f"idea_validator_runs_total {total_runs}",
            f"idea_validator_avg_cost_usd {avg_cost}",
            f"idea_validator_avg_latency_ms {avg_latency_ms}",
            f"idea_validator_cache_hit_rate {cache_stats['hit_rate']}",
            f"idea_validator_approvals_total {approvals}",
        ]
        return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain")
    return data
