"""Contract tests verifying /health, /ready, and API contracts for M4–M13 microservices."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_microservice_health_and_ready_contracts(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{(tmp_path / 'contract.db').as_posix()}")
    monkeypatch.setenv("REDIS_URL", "memory://")
    monkeypatch.setenv("QDRANT_PATH", str(tmp_path / "qdrant"))
    monkeypatch.setenv("KB_SNAPSHOT_PATH", str(tmp_path / "snap.jsonl"))
    monkeypatch.setenv("TRACES_DIR", str(tmp_path / "traces"))

    import services.knowledge_base.src.store as kb_mod
    import services.profile_cache.src.models as models_mod

    models_mod._ENGINE = None
    models_mod._SESSION_FACTORY = None
    models_mod._CURRENT_URL = None
    if kb_mod._KB_SERVICE is not None:
        kb_mod._KB_SERVICE.close()
    kb_mod._KB_SERVICE = kb_mod.KnowledgeBaseService(in_memory=True)

    from services.agenticops.src.main import app as ops_app
    from services.critic.src.main import app as critic_app
    from services.ideation.src.main import app as ideation_app
    from services.knowledge_base.src.main import app as kb_app
    from services.niche_analyst.src.main import app as analyst_app
    from services.scouts.src.main import app as scouts_app
    from services.tool_layer.src.main import app as tool_app
    from services.validators.src.main import app as validators_app

    try:
        for svc_name, app_obj in (
            ("tool-layer", tool_app),
            ("scouts", scouts_app),
            ("knowledge-base", kb_app),
            ("niche-analyst", analyst_app),
            ("ideation", ideation_app),
            ("validators", validators_app),
            ("critic", critic_app),
            ("agenticops", ops_app),
        ):
            with TestClient(app_obj) as client:
                h = client.get("/health")
                assert h.status_code == 200
                assert h.json()["service"] == svc_name
                r = client.get("/ready")
                assert r.status_code == 200
                assert r.json()["status"] == "ready"
    finally:
        if kb_mod._KB_SERVICE is not None:
            kb_mod._KB_SERVICE.close()
            kb_mod._KB_SERVICE = None
