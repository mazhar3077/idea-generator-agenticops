"""Unit & integration tests for Phase 5 AgenticOps evaluation harness, verdict tuning, and registry."""

from __future__ import annotations

import json
from pathlib import Path

from jobs.evaluation.src.run_eval import (
    build_confusion_matrix,
    evaluate_prepared_cases,
    run_baseline_sanity_eval,
    run_behaviour_checks,
)
from schemas import DimensionScore, StudentProfile, VerdictInput
from services.agenticops.src.registry import has_registry_changed, load_registry_snapshot
from services.profile_cache.src.cache import build_verdict_cache_key
from services.verdict_engine.src.config import load_verdict_config


def test_confusion_matrix_and_separate_false_go_rate() -> None:
    prof = StudentProfile(
        user_id="u_t",
        skills=["python"],
        hours_per_week=15,
        weeks_available=10,
        team_size=2,
        compute="laptop",
        goal="startup",
    )
    dims = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")

    def make_item(iid: str, expected: str, score_val: float) -> dict:
        scores = [
            DimensionScore(
                dimension=d,
                score=score_val,
                confidence=0.85,
                evidence_ids=["card_1#c0"],
                reason="test",
                rubric_version=f"{d}@v1",
                model="test",
            )
            for d in dims
        ]
        return {
            "row": {"id": iid, "title": iid, "expected_verdict": expected},
            "verdict_input": VerdictInput(
                idea_id=iid,
                version=1,
                run_id=f"r_{iid}",
                profile=prof,
                scores=scores,
                unique_sources=4,
                unique_platforms=2,
                estimated_effort_hours=40.0,
            ),
        }

    # Case 1: expected GO, gets GO (4.2 -> 84.0)
    # Case 2: expected NO-GO, falsely gets GO (4.0 -> 80.0) -> false_go!
    prepared = [make_item("i1", "GO", 4.2), make_item("i2", "NO-GO", 4.0)]
    res = evaluate_prepared_cases(prepared, load_verdict_config())
    assert res["total_cases"] == 2
    assert res["matched"] == 1
    assert res["false_go_count"] == 1
    assert res["false_go_rate_on_nogo"] == 1.0
    cm = build_confusion_matrix([("GO", "GO"), ("NO-GO", "GO")])
    assert cm["GO"]["GO"] == 1
    assert cm["NO-GO"]["GO"] == 1


def test_labelled_eval_set_disjoint_from_finetune_set() -> None:
    eval_path = Path("eval/verdicts/labelled_ideas.jsonl")
    ft_path = Path("data/finetune/all.jsonl")
    assert eval_path.exists()
    eval_rows = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(eval_rows) >= 20
    verdicts_covered = {r["expected_verdict"] for r in eval_rows}
    assert verdicts_covered == {"GO", "PIVOT", "NO-GO", "INSUFFICIENT_EVIDENCE"}

    if ft_path.exists():
        ft_titles = set()
        for line in ft_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                user_msg = json.loads(line)["messages"][1]["content"]
                first_line = user_msg.splitlines()[0].replace("Idea:", "").strip().lower()
                ft_titles.add(first_line)
        eval_titles = {r["title"].strip().lower() for r in eval_rows}
        assert not (eval_titles & ft_titles), "Leakage between labelled eval set and fine-tuning data"


def test_registry_version_bump_invalidates_cache_and_triggers_reeval() -> None:
    snap = load_registry_snapshot()
    k1 = build_verdict_cache_key("i1", 1, 1, snap.rubrics_bundle_version, snap.verdict_config_version, "kb@v1")
    k2 = build_verdict_cache_key("i1", 1, 1, "r99-changed", snap.verdict_config_version, "kb@v1")
    assert k1 != k2
    assert has_registry_changed("old_hash_0000", snap) is True

    beh = run_behaviour_checks()
    assert beh["budget_kept_ok"] is True
    assert beh["injection_resisted_ok"] is True
    sanity = run_baseline_sanity_eval(out_path="eval/results/ops_sanity_eval.json")
    assert sanity["agreement"] == 1.0
