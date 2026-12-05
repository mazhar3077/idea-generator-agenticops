"""M13 Evaluation Harness foundation: evaluates M11 verdicts + M9 citation/budget invariants."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from schemas import DimensionScore, StudentProfile, VerdictInput
from services.agenticops.src.registry import load_registry_snapshot
from services.verdict_engine.src.config import load_verdict_config
from services.verdict_engine.src.engine import evaluate_verdict


def run_baseline_sanity_eval(out_path: str = "eval/results/ops_sanity_eval.json") -> dict[str, Any]:
    """Run deterministic baseline evaluation across core verdict archetypes."""
    cfg = load_verdict_config()
    reg = load_registry_snapshot()
    prof = StudentProfile(
        user_id="eval_user",
        skills=["python", "docker"],
        hours_per_week=15,
        weeks_available=10,
        team_size=2,
        compute="laptop",
        goal="startup",
    )

    cases = [
        ("clear_go", [4.5, 4.0, 4.2, 4.5, 4.2, 4.0], 5, 2, 70.0, None, None, "GO"),
        ("no_go_effort", [4.5, 4.0, 4.2, 4.5, 4.2, 4.0], 5, 2, 400.0, None, None, "NO-GO"),
        ("insufficient_src", [4.0, 4.0, 4.0, 4.0, 4.0, 4.0], 2, 1, 50.0, None, None, "INSUFFICIENT_EVIDENCE"),
        ("pivot_floor", [4.5, 4.5, 1.2, 4.5, 4.5, 4.0], 5, 2, 50.0, None, None, "PIVOT"),
    ]
    dims = ("demand_pain", "competition", "differentiation", "feasibility", "risk", "learning")

    passed = 0
    results: list[dict[str, Any]] = []
    for name, vals, n_src, n_plat, eff, r_blk, dup, expected in cases:
        scores = [
            DimensionScore(
                dimension=d,
                score=s,
                confidence=0.85,
                evidence_ids=[f"card_eval_{i}#c0"],
                reason="eval fixture",
                rubric_version=f"{d}@v{reg.rubrics.get(d, 1)}",
                model="eval-harness",
            )
            for i, (d, s) in enumerate(zip(dims, vals, strict=True))
        ]
        res = evaluate_verdict(
            VerdictInput(
                idea_id=name,
                version=1,
                run_id=f"eval_{name}",
                profile=prof,
                scores=scores,
                unique_sources=n_src,
                unique_platforms=n_plat,
                estimated_effort_hours=eff,
                risk_blocker=r_blk,
                duplicate_product=dup,
                rubrics_bundle_version=reg.rubrics_bundle_version,
            ),
            cfg,
        )
        ok = res.verdict == expected
        if ok:
            passed += 1
        results.append({"case": name, "expected": expected, "actual": res.verdict, "score": res.score, "match": ok})

    report = {
        "registry_bundle": reg.rubrics_bundle_version,
        "cases_total": len(cases),
        "cases_passed": passed,
        "agreement": round(passed / len(cases), 4),
        "results": results,
    }
    out_f = Path(out_path)
    out_f.parent.mkdir(parents=True, exist_ok=True)
    out_f.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run M13 evaluation harness check.")
    parser.add_argument("--out", default="eval/results/ops_sanity_eval.json")
    args = parser.parse_args()
    rep = run_baseline_sanity_eval(args.out)
    print(json.dumps(rep, indent=2))
    if rep["agreement"] < 1.0:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
