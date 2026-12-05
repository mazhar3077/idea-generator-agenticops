"""FastAPI service for M2 (Profile, Session, and Cache)."""

from __future__ import annotations

from collections.abc import Generator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from schemas import (
    CompareResponse,
    IdeaRecord,
    IdeaVersionRecord,
    RunStatus,
    StudentProfile,
    VerdictResult,
)
from services.profile_cache.src.cache import VersionedCache, get_cache
from services.profile_cache.src.models import get_engine, get_session, init_db
from services.profile_cache.src.repositories import (
    IdeaRepository,
    RunRepository,
    UserProfileRepository,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="M2 Profile, Session & Cache", version="1.0.0", lifespan=lifespan)


def db_dep() -> Generator[Session, None, None]:
    session = get_session()
    try:
        yield session
    finally:
        session.close()


class SaveIdeaPayload(BaseModel):
    user_id: str
    title: str
    description: str
    source: str = "own"
    verdict: VerdictResult
    target_user: str = ""
    estimated_effort_hours: float = 60.0


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "profile-cache"}


@app.get("/ready")
def ready(db: Session = Depends(db_dep)) -> dict[str, Any]:
    db.execute(text("SELECT 1"))
    cache = get_cache()
    return {"status": "ready", "cache_backend": cache.backend}


@app.get("/internal/profiles/{user_id}", response_model=StudentProfile)
def get_profile(user_id: str, db: Session = Depends(db_dep)) -> StudentProfile:
    repo = UserProfileRepository(db)
    prof = repo.get_profile(user_id)
    if prof is None:
        raise HTTPException(status_code=404, detail="Profile not found")
    return prof


@app.put("/internal/profiles/{user_id}", response_model=StudentProfile)
def put_profile(
    user_id: str,
    profile: StudentProfile,
    db: Session = Depends(db_dep),
) -> StudentProfile:
    if profile.user_id != user_id:
        raise HTTPException(status_code=400, detail="Mismatched user_id")
    repo = UserProfileRepository(db)
    return repo.upsert_profile(profile)


@app.post("/internal/ideas", response_model=IdeaVersionRecord)
def save_idea(payload: SaveIdeaPayload, db: Session = Depends(db_dep)) -> IdeaVersionRecord:
    repo = IdeaRepository(db)
    return repo.save_idea_version_and_verdict(
        user_id=payload.user_id,
        title=payload.title,
        description=payload.description,
        source=payload.source,
        verdict=payload.verdict,
        target_user=payload.target_user,
        estimated_effort_hours=payload.estimated_effort_hours,
    )


@app.get("/internal/ideas/{user_id}", response_model=list[IdeaRecord])
def list_ideas(user_id: str, db: Session = Depends(db_dep)) -> list[IdeaRecord]:
    return IdeaRepository(db).list_ideas(user_id)


@app.get("/internal/ideas/{idea_id}/versions", response_model=list[IdeaVersionRecord])
def idea_versions(idea_id: str, db: Session = Depends(db_dep)) -> list[IdeaVersionRecord]:
    return IdeaRepository(db).get_idea_versions(idea_id)


@app.get("/internal/compare", response_model=CompareResponse)
def compare(left_id: str, right_id: str, db: Session = Depends(db_dep)) -> CompareResponse:
    idea_repo = IdeaRepository(db)
    run_repo = RunRepository(db)
    left = idea_repo.get_idea_record(left_id)
    right = idea_repo.get_idea_record(right_id)
    if left is None or right is None:
        raise HTTPException(status_code=404, detail="Idea not found")
    deltas, score_delta = run_repo.compute_dimension_deltas(left, right)
    return CompareResponse(left=left, right=right, dimension_deltas=deltas, score_delta=score_delta)


@app.post("/internal/runs", response_model=RunStatus)
def save_run(run: RunStatus, db: Session = Depends(db_dep)) -> RunStatus:
    return RunRepository(db).save_run(run)


@app.get("/internal/runs/{run_id}", response_model=RunStatus)
def get_run(run_id: str, db: Session = Depends(db_dep)) -> RunStatus:
    run = RunRepository(db).get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.get("/internal/cache/stats")
def cache_stats(cache: VersionedCache = Depends(get_cache)) -> dict[str, Any]:
    _ = get_engine()
    return cache.stats()
