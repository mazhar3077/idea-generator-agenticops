"""Phase 1 End-to-End Integration Test across Gateway (M1), Data/Cache (M2), Orchestrator (M3), and Verdict Engine (M11)."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient


def test_full_phase1_user_journey(tmp_path: Path, monkeypatch) -> None:
    db_file = tmp_path / "phase1_e2e.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("REDIS_URL", "memory://")
    monkeypatch.setenv("VERDICT_ENGINE_URL", "local")
    monkeypatch.setenv("USE_DEV_FIXTURES", "1")
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "traces"))
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-for-phase1-only-1234")

    # Reset cached DB engine/orchestrator singletons for isolated test DB
    import services.orchestrator.src.engine as orch_mod
    import services.profile_cache.src.models as models_mod

    models_mod._ENGINE = None
    models_mod._SESSION_FACTORY = None
    models_mod._CURRENT_URL = None
    orch_mod._ORCH = None

    from services.gateway.src.main import app

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200

        # 1. Register & Login
        reg = client.post(
            "/auth/register",
            json={"email": "student@nu.edu.pk", "password": "strongpassword1", "full_name": "Student One"},
        )
        assert reg.status_code == 200
        token = reg.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        login = client.post(
            "/auth/login",
            json={"email": "student@nu.edu.pk", "password": "strongpassword1"},
        )
        assert login.status_code == 200

        # 2. Profile read & update
        prof_get = client.get("/profile", headers=headers)
        assert prof_get.status_code == 200
        prof_put = client.put(
            "/profile",
            headers=headers,
            json={
                "skills": ["python", "react", "docker"],
                "hours_per_week": 15,
                "weeks_available": 12,
                "team_size": 2,
                "compute": "laptop",
                "goal": "portfolio",
                "interests": ["devtools"],
                "preferred_niche": "devtools",
            },
        )
        assert prof_put.status_code == 200
        assert prof_put.json()["profile_version"] == 2

        # 3. Validate workflow with clarifying question flow
        val_start = client.post(
            "/validate",
            headers=headers,
            json={
                "title": "Flaky Test Triage CLI",
                "description": "Self-hosted CLI and PR bot clustering flaky CI failures for small teams.",
            },
        )
        assert val_start.status_code == 200
        run_data = val_start.json()
        assert run_data["status"] == "awaiting_clarification"
        assert len(run_data["questions"]) >= 1

        answered = client.post(
            f"/runs/{run_data['run_id']}/answer",
            headers=headers,
            json={"answers": {"effort_hours": "60", "target_user": "Small DevOps teams"}},
        )
        assert answered.status_code == 200
        done_run = answered.json()
        assert done_run["status"] == "completed"
        verdict_v1 = done_run["result"]["verdict"]
        idea_id = done_run["idea_id"]
        assert verdict_v1["verdict"] in ("GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE")
        assert len(verdict_v1["scores"]) == 6

        # 4. Budget Approval checkpoint
        deep_run = client.post(
            "/validate",
            headers=headers,
            json={
                "title": "Deep Search DevOps Tool",
                "description": "Perform deep_search across repositories for CI log pain points.",
                "target_user": "DevOps",
                "estimated_effort_hours": 50,
            },
        ).json()
        assert deep_run["status"] == "awaiting_approval"
        approved = client.post(
            f"/runs/{deep_run['run_id']}/approve",
            headers=headers,
            json={"approved": True, "reason": "Confirmed budget"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "completed"

        # 5. Insufficient evidence test
        thin = client.post(
            "/validate",
            headers=headers,
            json={
                "title": "Mystery Niche App",
                "description": "Idea with thin_evidence so system must abstain instead of guessing.",
                "target_user": "Niche users",
                "estimated_effort_hours": 40,
            },
        ).json()
        assert thin["result"]["verdict"]["verdict"] == "INSUFFICIENT_EVIDENCE"

        # 6. Challenge & What-If (creates version 2)
        chal = client.post(
            f"/ideas/{idea_id}/challenge",
            headers=headers,
            json={
                "dimension": "competition",
                "claim": "Existing CLI PR bots already address flaky test triage.",
                "evidence_ids": ["card_dev_hn01#c0"],
            },
        )
        assert chal.status_code == 200
        assert chal.json()["accepted_count"] == 1

        whatif = client.post(
            f"/ideas/{idea_id}/whatif",
            headers=headers,
            json={"dimension": "competition", "delta_score": 1.0, "revised_effort_hours": 55},
        )
        assert whatif.status_code == 200
        assert whatif.json()["version"] == 2

        versions = client.get(f"/ideas/{idea_id}/versions", headers=headers)
        assert versions.status_code == 200
        assert len(versions.json()) == 2

        # 7. Discover workflow
        disc = client.post("/discover", headers=headers, json={"niche": "devtools", "max_ideas": 2})
        assert disc.status_code == 200
        disc_json = disc.json()
        assert disc_json["status"] == "completed"
        assert len(disc_json["result"]["ideas"]) == 2
        assert len(disc_json["result"]["dropped"]) == 1

        # 8. List ideas, Compare, Runs, Metrics
        ideas_list = client.get("/ideas", headers=headers).json()
        assert len(ideas_list) >= 3
        comp = client.get(
            f"/compare?left={ideas_list[0]['idea_id']}&right={ideas_list[1]['idea_id']}",
            headers=headers,
        )
        assert comp.status_code == 200
        assert len(comp.json()["dimension_deltas"]) == 6

        runs_list = client.get("/runs", headers=headers)
        assert runs_list.status_code == 200
        assert len(runs_list.json()) >= 4

        metrics_json = client.get("/metrics").json()
        assert metrics_json["total_runs"] >= 4
        assert os.path.exists(db_file)
