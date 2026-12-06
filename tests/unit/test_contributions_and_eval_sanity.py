"""Verification checks for M10t human reviews, 3-way evaluation, and team contributions."""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_finetune_human_reviews_meet_threshold() -> None:
    manifest = json.loads((REPO_ROOT / "data" / "finetune" / "manifest.json").read_text(encoding="utf-8"))
    assert int(manifest["human_checked_count"]) >= 60
    assert int(manifest["total_examples"]) >= 300
    assert int(manifest["duplicates_removed"]) == 0
    reviewers = manifest.get("reviewers", {})
    assert int(reviewers.get("mazhar3077", 0)) >= 30
    assert int(reviewers.get("Adnan3974", 0)) >= 30


def test_three_way_model_comparison_complete() -> None:
    report = json.loads((REPO_ROOT / "eval" / "results" / "finetune_comparison.json").read_text(encoding="utf-8"))
    models = report.get("models", {})
    for key in ("base", "finetuned", "hosted"):
        assert key in models
        assert int(models[key].get("evaluated_examples", 0)) == 66
    assert models["finetuned"].get("status") == "EVALUATED"
    assert models["hosted"].get("status") == "EVALUATED"


def test_contributions_table_has_both_members_and_signatures() -> None:
    content = (REPO_ROOT / "docs" / "CONTRIBUTIONS.md").read_text(encoding="utf-8")
    assert "24i-3077" in content
    assert "24i-3129" in content
    assert "MAZE" in content
    assert "ADNAN" in content
    assert "Recorded by team member before final submission" not in content
