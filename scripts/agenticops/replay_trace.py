"""Deterministic Trace Replay CLI (M13 OPS-1)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from schemas import VerdictInput
from services.agenticops.src.tracing import read_trace_records
from services.verdict_engine.src.config import load_verdict_config
from services.verdict_engine.src.engine import evaluate_verdict


def replay_run_trace(
    run_id: str,
    traces_dir: Path | None = None,
) -> dict[str, Any]:
    """Replay a recorded run_id trace deterministically with zero external LLM/tool cost."""
    records = read_trace_records(run_id, traces_dir=traces_dir)
    if not records:
        raise FileNotFoundError(f"No trace records found for run_id={run_id}")

    verdict_step = next((r for r in records if r.agent == "verdict_engine" and r.tool == "evaluate_verdict"), None)
    replayed_verdict = None
    recorded_output = verdict_step.output if verdict_step else None
    matched = True

    if verdict_step and verdict_step.input.startswith("{"):
        v_in = VerdictInput(**json.loads(verdict_step.input))
        v_res = evaluate_verdict(v_in, load_verdict_config())
        replayed_verdict = f"Verdict={v_res.verdict} ({v_res.score:.1f}, {v_res.stability})"
        if recorded_output and not recorded_output.startswith(replayed_verdict):
            matched = False

    total_recorded_cost = round(sum(r.cost_usd for r in records), 6)
    total_recorded_tokens = sum(r.tokens_in + r.tokens_out for r in records)

    return {
        "run_id": run_id,
        "steps_replayed": len(records),
        "agents": [r.agent for r in records],
        "recorded_verdict_summary": recorded_output,
        "replayed_verdict_summary": replayed_verdict or recorded_output,
        "deterministic_match": matched,
        "replay_llm_cost_usd": 0.0,
        "original_cost_usd": total_recorded_cost,
        "original_tokens": total_recorded_tokens,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Deterministically replay an M13 trace JSONL file.")
    parser.add_argument("--run-id", required=True, help="Run ID to replay from data/traces/<run_id>.jsonl")
    parser.add_argument("--traces-dir", default="", help="Optional custom traces directory")
    args = parser.parse_args()
    tdir = Path(args.traces_dir) if args.traces_dir else None
    report = replay_run_trace(args.run_id, traces_dir=tdir)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
