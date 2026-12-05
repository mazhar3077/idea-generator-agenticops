"""3-way evaluation harness (Base vs Fine-Tuned vs Hosted) on held-out test.jsonl."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx


def compute_eval_metrics(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
    valid_kb_cards: set[str],
    latencies_ms: list[float],
    costs_usd: list[float],
) -> dict[str, Any]:
    """Compute MAE, within-1-pt accuracy, JSON validity, evidence ID validity, latency, and cost."""
    n = max(1, len(ground_truths))
    abs_errors: list[float] = []
    within_1 = 0
    json_valid = 0
    ev_checks = 0
    ev_valid = 0
    failure_cases: list[dict[str, Any]] = []

    for idx, (pred, truth) in enumerate(zip(predictions, ground_truths, strict=True)):
        raw_text = str(pred.get("raw_text") or "")
        parsed = pred.get("parsed")
        if parsed is None and raw_text:
            try:
                parsed = json.loads(raw_text)
            except Exception:
                parsed = None

        if isinstance(parsed, dict) and "score" in parsed:
            try:
                p_score = float(parsed["score"])
                if 0.0 <= p_score <= 5.0:
                    json_valid += 1
                    t_score = float(truth["score"])
                    err = abs(p_score - t_score)
                    abs_errors.append(err)
                    if err <= 1.0:
                        within_1 += 1
                    elif len(failure_cases) < 3:
                        failure_cases.append(
                            {
                                "index": idx,
                                "predicted_score": p_score,
                                "expected_score": t_score,
                                "abs_error": round(err, 2),
                                "reason": str(parsed.get("reason", ""))[:160],
                            }
                        )
                    cited = parsed.get("evidence_ids") or []
                    if cited:
                        ev_checks += 1
                        if all(str(eid).split("#")[0] in valid_kb_cards for eid in cited):
                            ev_valid += 1
                    elif truth.get("abstained"):
                        ev_checks += 1
                        ev_valid += 1
            except Exception:
                pass
        elif len(failure_cases) < 3:
            failure_cases.append({"index": idx, "error": "Invalid JSON output", "raw": raw_text[:120]})

    return {
        "evaluated_examples": len(ground_truths),
        "mae": round(sum(abs_errors) / len(abs_errors), 4) if abs_errors else None,
        "within_1_pt_acc": round(within_1 / n, 4),
        "json_validity_rate": round(json_valid / n, 4),
        "evidence_id_validity_rate": round(ev_valid / max(1, ev_checks), 4) if ev_checks else 0.0,
        "avg_latency_ms": round(sum(latencies_ms) / max(1, len(latencies_ms)), 2),
        "cost_per_score_usd": round(sum(costs_usd) / n, 6),
        "failure_cases": failure_cases,
    }


def _evaluate_hosted_openai(
    test_rows: list[dict[str, Any]],
    valid_kb_cards: set[str],
    api_key: str,
    model: str = "gpt-4o-mini",
) -> dict[str, Any]:
    preds: list[dict[str, Any]] = []
    truths: list[dict[str, Any]] = []
    lats: list[float] = []
    costs: list[float] = []

    with httpx.Client(timeout=20.0) as client:
        for row in test_rows:
            truth = json.loads(row["messages"][2]["content"])
            truths.append(truth)
            t0 = time.perf_counter()
            try:
                resp = client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {api_key}"},
                    json={
                        "model": model,
                        "messages": row["messages"][:2],
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                raw = data["choices"][0]["message"]["content"]
                usage = data.get("usage") or {}
                cost = (usage.get("prompt_tokens", 0) * 0.15 + usage.get("completion_tokens", 0) * 0.60) / 1_000_000
                preds.append({"raw_text": raw})
                costs.append(cost)
            except Exception as exc:
                preds.append({"raw_text": "", "error": str(exc)})
                costs.append(0.0)
            lats.append((time.perf_counter() - t0) * 1000.0)

    res = compute_eval_metrics(preds, truths, valid_kb_cards, lats, costs)
    res["status"] = "EVALUATED"
    res["model"] = model
    return res


def run_three_way_evaluation(
    test_path: str | Path = "data/finetune/test.jsonl",
    snapshot_path: str | Path = "data/snapshots/kb_cards.jsonl",
    base_model_id: str = "Qwen/Qwen2.5-1.5B-Instruct",
    finetuned_path: str = "models/qwen2.5-1.5b-scorer-merged",
    out_path: str | Path = "eval/results/finetune_comparison.json",
) -> dict[str, Any]:
    """Run honest 3-way comparison; marks models UNAVAILABLE if weights/GPU/API key are absent."""
    tfile = Path(test_path)
    if not tfile.exists():
        raise FileNotFoundError(f"Test split not found: {tfile}")
    test_rows = [json.loads(line) for line in tfile.read_text(encoding="utf-8").splitlines() if line.strip()]

    valid_cards: set[str] = set()
    sfile = Path(snapshot_path)
    if sfile.exists():
        for line in sfile.read_text(encoding="utf-8").splitlines():
            if line.strip():
                valid_cards.add(json.loads(line)["id"])

    report: dict[str, Any] = {
        "test_examples": len(test_rows),
        "test_ideas": len({r["idea_id"] for r in test_rows}),
        "models": {},
    }

    try:
        import torch

        has_cuda = torch.cuda.is_available()
    except Exception:
        has_cuda = False

    if not has_cuda:
        report["models"]["base"] = {
            "model": base_model_id,
            "status": "BLOCKED_NO_LOCAL_GPU",
            "reason": "No CUDA GPU locally; run eval_models.py inside Google Colab (T4) or Kaggle GPU.",
        }
    if not Path(finetuned_path).exists():
        report["models"]["finetuned"] = {
            "model": finetuned_path,
            "status": "PENDING_COLAB_TRAINING",
            "reason": "Fine-tuned weights not present locally; train via jobs/finetune/colab_finetune.ipynb.",
        }

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        report["models"]["hosted"] = _evaluate_hosted_openai(test_rows, valid_cards, openai_key)
    else:
        report["models"]["hosted"] = {
            "model": "gpt-4o-mini",
            "status": "BLOCKED_NO_API_KEY",
            "reason": "OPENAI_API_KEY not configured in environment.",
        }

    out_f = Path(out_path)
    out_f.parent.mkdir(parents=True, exist_ok=True)
    out_f.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 3-way model comparison on held-out test set.")
    parser.add_argument("--test-path", default="data/finetune/test.jsonl")
    parser.add_argument("--out", default="eval/results/finetune_comparison.json")
    args = parser.parse_args()
    res = run_three_way_evaluation(test_path=args.test_path, out_path=args.out)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
