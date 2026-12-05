"""Contract tests for shared Pydantic schemas and M2/M3/M11 HTTP endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from schemas import (
    DimensionScore,
    EvidenceItem,
    IdeaCard,
    StudentProfile,
    TraceRecord,
)
from services.verdict_engine.src.main import app as verdict_app


def test_shared_schemas_validate_guide_examples() -> None:
    card = IdeaCard(
        id="card_8f21",
        name="ExampleApp",
        summary="One line on what it does",
        problem="Export is slow",
        customer="Developers",
        niche_tags=["devtools"],
        stage="seed",
        funding_usd=1500000,
        source="hackernews",
        url="https://news.ycombinator.com/item?id=1",
        published_at="2026-03-02",
        fetched_at="2026-11-10",
        text="Cleaned text used for embeddings",
    )
    assert card.id == "card_8f21"

    profile = StudentProfile(
        user_id="u_12",
        skills=["python", "react"],
        hours_per_week=10,
        weeks_available=12,
        team_size=2,
        compute="laptop",
        goal="portfolio",
        interests=["education"],
    )
    assert profile.team_size == 2

    ev = EvidenceItem(
        evidence_id="card_8f21#c2",
        card_id="card_8f21",
        quote="Export is slow",
        source="hackernews",
        url="https://news.ycombinator.com/item?id=1",
    )
    assert ev.evidence_id == "card_8f21#c2"

    score = DimensionScore(
        dimension="demand_pain",
        score=3.5,
        confidence=0.7,
        evidence_ids=["card_8f21#c2"],
        features={"n_sources": 4, "trend_growth": 0.31},
        reason="Short explanation citing card_8f21#c2",
        rubric_version="demand_pain@v1",
        model="phase1-scorer",
    )
    assert score.score == 3.5

    trace = TraceRecord(
        run_id="run_90",
        step_id=12,
        parent_step=9,
        agent="competition_scorer",
        kind="tool_call",
        tool="search_kb",
        tokens_in=812,
        tokens_out=140,
        cost_usd=0.0004,
        latency_ms=930,
        model="phase1-scorer",
    )
    assert trace.run_id == "run_90"


def test_verdict_engine_http_contract() -> None:
    with TestClient(verdict_app) as client:
        assert client.get("/health").json()["status"] == "ok"
        assert client.get("/ready").json()["status"] == "ready"
        scores = [
            {
                "dimension": d,
                "score": 4.0,
                "confidence": 0.85,
                "evidence_ids": ["card_1#c0"],
                "features": {},
                "reason": f"Supported {d}",
                "rubric_version": f"{d}@v1",
                "model": "test",
            }
            for d in (
                "demand_pain",
                "competition",
                "differentiation",
                "feasibility",
                "risk",
                "learning",
            )
        ]
        resp = client.post(
            "/verdict",
            json={
                "idea_id": "idea_contract",
                "version": 1,
                "run_id": "run_contract",
                "profile": {
                    "user_id": "u_1",
                    "skills": ["python"],
                    "hours_per_week": 10,
                    "weeks_available": 12,
                    "team_size": 1,
                    "compute": "laptop",
                    "goal": "portfolio",
                    "interests": ["devtools"],
                },
                "scores": scores,
                "unique_sources": 4,
                "unique_platforms": 2,
                "estimated_effort_hours": 60,
            },
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["verdict"] == "GO"
        assert body["score"] == 80.0
