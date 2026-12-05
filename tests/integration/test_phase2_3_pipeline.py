"""Integration test: end-to-end Discover/Validate/Challenge/WhatIf/Trace/Metrics across live M6-M13."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from schemas import IdeaCard
from scripts.agenticops.replay_trace import replay_run_trace


def _seed_cards() -> list[IdeaCard]:
    samples = [
        ("hn_1", "hackernews", "Ask HN: Why is pytest flaky test triage so manual?", "Developers lose hours re-running flaky tests across GitHub Actions PRs."),
        ("gh_1", "github", "org/ci-log-cluster", "CLI that clusters flaky CI failures and highlights root causes in PR diffs."),
        ("yc_1", "yc", "FlakeShield", "Automated CI test stability analyzer for engineering teams."),
        ("hn_2", "hackernews", "Show HN: Local-first syllabus planner for CS students", "Students struggle organizing course PDFs into weekly study sprints."),
        ("gh_2", "github", "edu/syllabus-parser", "Open-source parser turning course syllabus PDFs into calendar milestones."),
        ("yc_2", "yc", "StudySprint", "AI-assisted weekly assignment planning for university students."),
        ("hn_3", "hackernews", "Manual SaaS invoice reconciliation pain for indie hackers", "Solo founders waste weekends matching Stripe payouts to local invoices."),
        ("gh_3", "github", "indie/invoice-cli", "Command-line ledger and VAT invoice generator with SQLite export."),
        ("yc_3", "yc", "LedgerLite", "Simple bookkeeping and recurring billing automation for micro-SaaS."),
    ]
    return [
        IdeaCard(
            id=f"card_{cid}",
            name=name,
            summary=desc,
            problem=desc,
            source=src,
            url=f"https://example.org/{cid}",
            published_at="2026-09-15T00:00:00Z",
            fetched_at="2026-11-01T00:00:00Z",
            text=f"{name}. {desc}",
            niche_tags=["devtools" if "1" in cid else ("edtech" if "2" in cid else "fintech")],
        )
        for cid, src, name, desc in samples
    ]


def test_live_pipeline_trace_replay_challenge_and_metrics(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "phase2_3.db"
    traces_dir = tmp_path / "traces"
    qdrant_dir = tmp_path / "qdrant"
    snap_file = tmp_path / "kb_cards.jsonl"

    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("REDIS_URL", "memory://")
    monkeypatch.setenv("USE_DEV_FIXTURES", "0")
    monkeypatch.setenv("VERDICT_ENGINE_URL", "local")
    monkeypatch.setenv("TRACES_DIR", str(traces_dir))
    monkeypatch.setenv("QDRANT_PATH", str(qdrant_dir))
    monkeypatch.setenv("KB_SNAPSHOT_PATH", str(snap_file))
    monkeypatch.setenv("JWT_SECRET", "phase23-integration-secret-key-9999")

    import services.knowledge_base.src.store as kb_mod
    import services.orchestrator.src.engine as orch_mod
    import services.profile_cache.src.models as models_mod

    models_mod._ENGINE = None
    models_mod._SESSION_FACTORY = None
    models_mod._CURRENT_URL = None
    if kb_mod._KB_SERVICE is not None:
        kb_mod._KB_SERVICE.close()
    kb_mod._KB_SERVICE = kb_mod.KnowledgeBaseService(
        qdrant_path=str(qdrant_dir), snapshot_path=str(snap_file)
    )
    kb_mod._KB_SERVICE.upsert_cards(_seed_cards(), persist=True)
    orch_mod._ORCH = None

    from services.gateway.src.main import app

    try:
        with TestClient(app) as client:
            reg = client.post(
                "/auth/register",
                json={"email": "p2@nu.edu.pk", "password": "strongpassword1", "full_name": "P2 User"},
            ).json()
            headers = {"Authorization": f"Bearer {reg['access_token']}"}
            client.put(
                "/profile",
                headers=headers,
                json={
                    "skills": ["python", "docker", "cli"],
                    "hours_per_week": 15,
                    "weeks_available": 10,
                    "team_size": 2,
                    "compute": "laptop",
                    "goal": "portfolio",
                    "interests": ["devtools"],
                    "preferred_niche": "devtools",
                },
            )

            # 1. Live Discover across M7 + M8 (with Critic debate) + M9 (4 scorers) + M11
            disc = client.post("/discover", headers=headers, json={"niche": "devtools", "max_ideas": 2})
            assert disc.status_code == 200
            disc_json = disc.json()
            assert disc_json["status"] == "completed"
            assert len(disc_json["result"]["ideas"]) >= 1
            assert len(disc_json["result"]["dropped"]) >= 1
            assert any(
                ev["evidence_id"].startswith("card_")
                for ev in disc_json["result"]["ideas"][0]["evidence"]
            )

            # 2. Live Validate using real hybrid KB + M9 + M11 + M12 + M13
            val = client.post(
                "/validate",
                headers=headers,
                json={
                    "title": "Pytest Flaky CI Root-Cause CLI",
                    "description": "Local-first CLI clustering flaky pytest failures from GitHub Actions logs.",
                    "target_user": "Small DevOps teams",
                    "estimated_effort_hours": 60,
                },
            )
            assert val.status_code == 200
            v_run = val.json()
            assert v_run["status"] == "completed"
            run_id = v_run["run_id"]
            idea_id = v_run["idea_id"]

            # 3. Real JSONL Trace + Deterministic Trace Replay
            trace_resp = client.get(f"/runs/{run_id}/trace", headers=headers)
            assert trace_resp.status_code == 200
            assert len(trace_resp.json()) >= 4

            replay = replay_run_trace(run_id, traces_dir=traces_dir)
            assert replay["deterministic_match"] is True
            assert replay["replay_llm_cost_usd"] == 0.0
            assert replay["steps_replayed"] >= 4

            # 4. Live Critic Challenge against real KB evidence ID vs fabricated ID
            bad_chal = client.post(
                f"/ideas/{idea_id}/challenge",
                headers=headers,
                json={
                    "dimension": "competition",
                    "claim": "Existing flaky trackers fail locally.",
                    "evidence_ids": ["nonexistent_card#c0"],
                },
            ).json()
            assert bad_chal["discarded_count"] == 1

            good_chal = client.post(
                f"/ideas/{idea_id}/challenge",
                headers=headers,
                json={
                    "dimension": "competition",
                    "claim": "FlakeShield already analyzes CI test stability for teams.",
                    "evidence_ids": ["card_yc_1#c0"],
                },
            ).json()
            assert good_chal["accepted_count"] == 1

            # 5. Live Metrics (JSON & Prometheus)
            m_json = client.get("/metrics?format=json").json()
            assert m_json["total_runs"] >= 2
            assert "latency_ms_per_agent" in m_json
            m_prom = client.get("/metrics?format=prometheus")
            assert m_prom.status_code == 200
            assert "idea_validator_runs_total" in m_prom.text
    finally:
        if kb_mod._KB_SERVICE is not None:
            kb_mod._KB_SERVICE.close()
            kb_mod._KB_SERVICE = None
