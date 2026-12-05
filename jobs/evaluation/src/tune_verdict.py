"""M11 Verdict Threshold Tuning (Guide Section 10): before/after confusion matrix & false-GO tracking."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import yaml

from jobs.evaluation.src.run_eval import evaluate_prepared_cases, score_labelled_cases_with_pipeline
from services.knowledge_base.src.store import KnowledgeBaseService
from services.verdict_engine.src.config import VerdictConfig, load_verdict_config


def _cross_val_score(prepared: list[dict[str, Any]], cfg: VerdictConfig, folds: int = 5) -> tuple[float, int]:
    """Compute held-out K-fold agreement and total false-GOs to prevent threshold overfitting."""
    correct = 0
    total = 0
    false_gos = 0
    for fold in range(folds):
        val_subset = [item for idx, item in enumerate(prepared) if idx % folds == fold]
        if not val_subset:
            continue
        res = evaluate_prepared_cases(val_subset, cfg)
        correct += int(res["matched"])
        total += int(res["total_cases"])
        false_gos += int(res["false_go_count"])
    return round(correct / max(1, total), 4), false_gos


def tune_verdict_thresholds(
    labelled_path: str | Path = "eval/verdicts/labelled_ideas.jsonl",
    config_path: str | Path = "config/verdict_config.yaml",
    configmap_path: str | Path = "k8s/configmaps/verdict-config.yaml",
    out_path: str | Path = "eval/results/verdict_tuning.json",
    apply_best: bool = False,
    kb: KnowledgeBaseService | None = None,
) -> dict[str, Any]:
    """Evaluate baseline thresholds vs grid-searched candidates with false-GO safety priority."""
    base_cfg = load_verdict_config(config_path)
    prepared = score_labelled_cases_with_pipeline(labelled_path, kb=kb)
    before = evaluate_prepared_cases(prepared, base_cfg)

    best_cfg = base_cfg
    best_eval = before
    best_key = (-before["false_go_count"], before["agreement"], 0.0)

    candidates_evaluated = 0
    for t_go in (64.0, 66.0, 68.0, 70.0, 72.0, 74.0):
        for t_no in (45.0, 48.0, 50.0, 52.0, 55.0):
            if t_no >= t_go - 5.0:
                continue
            for floor_v in (1.5, 2.0, 2.5):
                cand = replace(
                    base_cfg, t_go=t_go, t_no=t_no, floor=floor_v
                )
                candidates_evaluated += 1
                cv_acc, cv_fgo = _cross_val_score(prepared, cand, folds=5)
                # Prefer candidates with lowest false-GO, highest CV accuracy, and smallest drift from (70, 50, 1.5)
                dist_penalty = -(abs(t_go - 70.0) * 0.001 + abs(t_no - 50.0) * 0.001 + abs(floor_v - 1.5) * 0.002)
                key = (-cv_fgo, cv_acc, dist_penalty)
                if key > best_key:
                    best_key = key
                    best_cfg = cand
                    best_eval = evaluate_prepared_cases(prepared, cand)

    changed = (
        best_cfg.t_go != base_cfg.t_go
        or best_cfg.t_no != base_cfg.t_no
        or best_cfg.floor != base_cfg.floor
    )

    if apply_best and changed:
        raw_cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8")) or {}
        raw_cfg["config_version"] = "w2"
        raw_cfg["thresholds"]["T_go"] = best_cfg.t_go
        raw_cfg["thresholds"]["T_no"] = best_cfg.t_no
        raw_cfg["thresholds"]["floor"] = best_cfg.floor
        Path(config_path).write_text(yaml.safe_dump(raw_cfg, sort_keys=False), encoding="utf-8")

        cm_path = Path(configmap_path)
        if cm_path.exists():
            cm_data = yaml.safe_load(cm_path.read_text(encoding="utf-8")) or {}
            cm_data.setdefault("data", {})["verdict_config.yaml"] = yaml.safe_dump(raw_cfg, sort_keys=False)
            cm_path.write_text(yaml.safe_dump(cm_data, sort_keys=False), encoding="utf-8")

    report = {
        "candidates_evaluated": candidates_evaluated,
        "changed_from_baseline": changed,
        "applied_to_config": bool(apply_best and changed),
        "before": {
            "config_version": base_cfg.config_version,
            "T_go": base_cfg.t_go,
            "T_no": base_cfg.t_no,
            "floor": base_cfg.floor,
            "agreement": before["agreement"],
            "false_go_count": before["false_go_count"],
            "false_go_rate_on_nogo": before["false_go_rate_on_nogo"],
            "confusion_matrix": before["confusion_matrix"],
        },
        "after": {
            "config_version": "w2" if (apply_best and changed) else base_cfg.config_version,
            "T_go": best_cfg.t_go,
            "T_no": best_cfg.t_no,
            "floor": best_cfg.floor,
            "agreement": best_eval["agreement"],
            "false_go_count": best_eval["false_go_count"],
            "false_go_rate_on_nogo": best_eval["false_go_rate_on_nogo"],
            "confusion_matrix": best_eval["confusion_matrix"],
        },
    }
    out_f = Path(out_path)
    out_f.parent.mkdir(parents=True, exist_ok=True)
    out_f.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Tune M11 verdict thresholds with before/after matrices.")
    parser.add_argument("--labelled", default="eval/verdicts/labelled_ideas.jsonl")
    parser.add_argument("--out", default="eval/results/verdict_tuning.json")
    parser.add_argument("--apply", action="store_true", help="Write tuned values back to config & ConfigMap")
    args = parser.parse_args()
    res = tune_verdict_thresholds(labelled_path=args.labelled, out_path=args.out, apply_best=args.apply)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
