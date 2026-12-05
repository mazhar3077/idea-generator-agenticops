"""Unit & contract tests for M10t fine-tuning pipeline and M10 Scoring Model service."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from jobs.finetune.build_dataset import build_finetune_dataset
from jobs.finetune.eval_models import compute_eval_metrics
from jobs.finetune.review_cli import import_human_review_csv
from jobs.finetune.validate_dataset import validate_finetune_dataset
from schemas import StudentProfile, VerdictInput
from services.scoring_model.src.main import app as scoring_app
from services.scoring_model.src.service import ScoreRequest, ScoringModelService
from services.validators.src.service import ScoreAllRequest, ValidatorsService
from services.verdict_engine.src.engine import evaluate_verdict


def test_dataset_builder_idea_split_validation_and_review_import(tmp_path: Path) -> None:
    snap = Path("data/snapshots/kb_cards.jsonl")
    if not snap.exists():
        return
    out_dir = tmp_path / "ft"
    manifest = build_finetune_dataset(snapshot_path=snap, out_dir=out_dir, num_ideas=60)
    assert manifest["total_examples"] == 360
    assert manifest["human_checked_count"] == 0

    val_res = validate_finetune_dataset(data_dir=out_dir, snapshot_path=snap)
    assert val_res["valid"] is True
    assert len(val_res["dimensions_covered"]) == 6
    assert val_res["score_levels_covered"] == [0, 1, 2, 3, 4, 5]

    # Simulate human CSV review import on 2 rows in temp dir
    csv_path = out_dir / "human_review_sheet.csv"
    rows = list(csv.DictReader(csv_path.open("r", encoding="utf-8")))
    rows[0]["human_checked"] = "TRUE"
    rows[0]["reviewer_github"] = "mazhar3077"
    rows[0]["human_score"] = "4.0"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    imp = import_human_review_csv(csv_path=csv_path, data_dir=out_dir)
    assert imp["imported_human_checked"] == 1
    assert imp["reviewers"] == ["mazhar3077"]


def test_eval_metrics_calculation() -> None:
    preds = [
        {"raw_text": json.dumps({"score": 4.0, "confidence": 0.8, "evidence_ids": ["card_1#c0"], "reason": "ok"})},
        {"raw_text": "INVALID JSON"},
        {"raw_text": json.dumps({"score": 1.0, "confidence": 0.7, "evidence_ids": ["fake#c0"], "reason": "bad"})},
    ]
    truths = [
        {"score": 4.5, "abstained": False},
        {"score": 3.0, "abstained": False},
        {"score": 4.0, "abstained": False},
    ]
    res = compute_eval_metrics(
        preds,
        truths,
        {"card_1"},
        [12.0, 15.0, 10.0],
        [0.0, 0.0, 0.0],
        dimensions=["demand_pain", "risk", "competition"],
    )
    assert res["evaluated_examples"] == 3
    assert res["json_validity_rate"] == round(2 / 3, 4)
    assert res["within_1_pt_acc"] == round(1 / 3, 4)
    assert res["evidence_id_validity_rate"] == 0.5
    assert res["mae"] == 1.75
    assert "demand_pain" in res["per_dimension"]
    assert len(res["failure_cases"]) >= 1


@pytest.mark.asyncio
async def test_scoring_model_retry_hosted_and_deterministic_fallback() -> None:
    # 1. Local model fails attempt 1, succeeds attempt 2
    calls = 0

    def flaky_local(_prompt: str) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return "{malformed"
        return json.dumps({"score": 4.2, "confidence": 0.85, "evidence_ids": ["card_1#c0"], "reason": "good"})

    svc_local = ScoringModelService(local_infer_fn=flaky_local)
    out1 = await svc_local.score(ScoreRequest(dimension="demand_pain", payload={"evidence_ids": ["card_1#c0"]}))
    assert out1.score == 4.2
    assert out1.fallback_used is False
    assert svc_local.stats["retries_total"] == 1

    # 2. Missing weights -> hosted fallback if provided
    async def hosted(_req: ScoreRequest) -> str:
        return json.dumps({"score": 3.7, "confidence": 0.8, "evidence_ids": ["card_1#c0"], "reason": "hosted"})

    svc_hosted = ScoringModelService(gguf_path="/nonexistent/model.gguf", hosted_infer_fn=hosted)
    out2 = await svc_hosted.score(ScoreRequest(dimension="competition", payload={"evidence_ids": ["card_1#c0"]}))
    assert out2.score == 3.7
    assert out2.fallback_used is True
    assert out2.model == "hosted-fallback"

    # 3. Missing weights & no hosted key -> deterministic fallback + abstention when zero evidence
    svc_det = ScoringModelService(gguf_path="/nonexistent/model.gguf")
    out3 = await svc_det.score(ScoreRequest(dimension="demand_pain", payload={"evidence_ids": []}))
    assert out3.abstained is True
    assert out3.fallback_used is True


def test_scoring_model_fastapi_contract() -> None:
    with TestClient(scoring_app) as client:
        assert client.get("/health").json()["service"] == "scoring-model"
        r = client.get("/ready")
        assert r.status_code == 200
        assert r.json()["fallback_enabled"] is True
        s = client.post(
            "/score",
            json={"dimension": "feasibility", "payload": {"features": {"effort_ratio": 0.5}}, "rubric": {}},
        )
        assert s.status_code == 200
        assert 0.0 <= s.json()["score"] <= 5.0


@pytest.mark.asyncio
async def test_m9_validators_via_m10_cannot_bypass_m11_hard_gates() -> None:
    """Verify M9 -> M10 scoring flows into M11 Verdict Engine and hard gates remain deterministic."""
    m10 = ScoringModelService(gguf_path="/nonexistent/model.gguf")

    async def call_m10(dim, payload):
        out = await m10.score(ScoreRequest(dimension=dim, payload=payload, rubric={}))
        return out.model_dump_json()

    prof = StudentProfile(
        user_id="u_m10",
        skills=["python"],
        hours_per_week=10,
        weeks_available=2,  # 20h total capacity
        team_size=1,
        compute="laptop",
        goal="portfolio",
    )
    vals = ValidatorsService()
    res = await vals.score_all(
        ScoreAllRequest(
            title="Huge SaaS Platform",
            description="Requires 200 hours of engineering work.",
            target_user="Startups",
            profile=prof,
            evidence=[],
            estimated_effort_hours=200.0,
        ),
        raw_scorer_fn=call_m10,
    )
    assert len(res.scores) == 6
    # Even when routed through M10, M11 hard gates deterministically enforce insufficient evidence / feasibility
    verdict = evaluate_verdict(
        VerdictInput(
            idea_id="idea_m10_gate",
            version=1,
            run_id="run_m10_gate",
            profile=prof,
            scores=res.scores,
            unique_sources=1,
            unique_platforms=1,
            estimated_effort_hours=200.0,
        )
    )
    assert verdict.verdict == "INSUFFICIENT_EVIDENCE"
    assert verdict.gates["evidence"] == "fail"
    assert verdict.gates["feasibility"] == "fail"
