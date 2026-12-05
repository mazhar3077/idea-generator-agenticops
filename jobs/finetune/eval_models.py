"""3-way evaluation harness (Base vs Fine-Tuned vs Hosted) with per-dimension metrics on test.jsonl."""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any

import httpx


def _extract_json_dict(raw_text: str) -> dict[str, Any] | None:
    raw = raw_text.strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except Exception:
        start = raw.find("{")
        end = raw.rfind("}")
        if start >= 0 and end > start:
            try:
                obj = json.loads(raw[start : end + 1])
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None
    return None


def compute_eval_metrics(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
    valid_kb_cards: set[str],
    latencies_ms: list[float],
    costs_usd: list[float],
    dimensions: list[str] | None = None,
) -> dict[str, Any]:
    """Compute MAE, within-1-pt accuracy, JSON validity, evidence ID validity, latency, cost, and per-dim metrics."""
    n = max(1, len(ground_truths))
    abs_errors: list[float] = []
    within_1 = 0
    json_valid = 0
    ev_checks = 0
    ev_valid = 0
    failure_cases: list[dict[str, Any]] = []
    dim_stats: dict[str, dict[str, Any]] = {}

    for idx, (pred, truth) in enumerate(zip(predictions, ground_truths, strict=True)):
        dim_name = (dimensions[idx] if dimensions and idx < len(dimensions) else "unknown")
        ds = dim_stats.setdefault(dim_name, {"count": 0, "errors": [], "within_1": 0, "json_valid": 0})
        ds["count"] += 1

        raw_text = str(pred.get("raw_text") or "")
        parsed = pred.get("parsed") if isinstance(pred.get("parsed"), dict) else _extract_json_dict(raw_text)

        if isinstance(parsed, dict) and "score" in parsed:
            try:
                p_score = float(parsed["score"])
                if 0.0 <= p_score <= 5.0:
                    json_valid += 1
                    ds["json_valid"] += 1
                    t_score = float(truth["score"])
                    err = abs(p_score - t_score)
                    abs_errors.append(err)
                    ds["errors"].append(err)
                    if err <= 1.0:
                        within_1 += 1
                        ds["within_1"] += 1
                    elif len(failure_cases) < 5:
                        failure_cases.append(
                            {
                                "index": idx,
                                "dimension": dim_name,
                                "predicted_score": p_score,
                                "expected_score": t_score,
                                "abs_error": round(err, 2),
                                "reason": str(parsed.get("reason", ""))[:180],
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
        elif len(failure_cases) < 5:
            failure_cases.append({"index": idx, "dimension": dim_name, "error": "Invalid JSON output", "raw": raw_text[:140]})

    per_dim_report: dict[str, dict[str, Any]] = {}
    for dname, ds in sorted(dim_stats.items()):
        cnt = max(1, ds["count"])
        errs = ds["errors"]
        per_dim_report[dname] = {
            "count": ds["count"],
            "mae": round(sum(errs) / len(errs), 4) if errs else None,
            "within_1_pt_acc": round(ds["within_1"] / cnt, 4),
            "json_validity_rate": round(ds["json_valid"] / cnt, 4),
        }

    return {
        "evaluated_examples": len(ground_truths),
        "mae": round(sum(abs_errors) / len(abs_errors), 4) if abs_errors else None,
        "within_1_pt_acc": round(within_1 / n, 4),
        "json_validity_rate": round(json_valid / n, 4),
        "evidence_id_validity_rate": round(ev_valid / max(1, ev_checks), 4) if ev_checks else 0.0,
        "avg_latency_ms": round(sum(latencies_ms) / max(1, len(latencies_ms)), 2),
        "cost_per_score_usd": round(sum(costs_usd) / n, 6),
        "per_dimension": per_dim_report,
        "failure_cases": failure_cases,
    }


def _evaluate_hf_gpu(
    model_path_or_id: str,
    test_rows: list[dict[str, Any]],
    valid_kb_cards: set[str],
    load_in_4bit: bool = True,
) -> dict[str, Any]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tok = AutoTokenizer.from_pretrained(model_path_or_id, trust_remote_code=True)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    kwargs: dict[str, Any] = {"device_map": "auto", "trust_remote_code": True}
    if load_in_4bit and Path(model_path_or_id).exists() is False:
        kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_use_double_quant=True,
            bnb_4bit_compute_dtype=torch.float16,
        )
    else:
        kwargs["torch_dtype"] = torch.float16

    mdl = AutoModelForCausalLM.from_pretrained(model_path_or_id, **kwargs)
    mdl.eval()

    preds: list[dict[str, Any]] = []
    truths: list[dict[str, Any]] = []
    dims: list[str] = []
    lats: list[float] = []

    for row in test_rows:
        truths.append(json.loads(row["messages"][2]["content"]))
        dims.append(str(row.get("dimension", "unknown")))
        prompt = tok.apply_chat_template(row["messages"][:2], tokenize=False, add_generation_prompt=True)
        inputs = tok(prompt, return_tensors="pt").to(mdl.device)
        t0 = time.perf_counter()
        with torch.no_grad():
            out = mdl.generate(**inputs, max_new_tokens=200, do_sample=False, pad_token_id=tok.eos_token_id)
        lats.append((time.perf_counter() - t0) * 1000.0)
        gen = tok.decode(out[0][inputs["input_ids"].shape[1] :], skip_special_tokens=True)
        preds.append({"raw_text": gen})

    del mdl
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    res = compute_eval_metrics(preds, truths, valid_kb_cards, lats, [0.0] * len(test_rows), dimensions=dims)
    res["status"] = "EVALUATED"
    res["model"] = model_path_or_id
    return res


def _evaluate_hosted_openai(
    test_rows: list[dict[str, Any]],
    valid_kb_cards: set[str],
    api_key: str,
    model: str = "gpt-4o-mini",
) -> dict[str, Any]:
    preds: list[dict[str, Any]] = []
    truths: list[dict[str, Any]] = []
    dims: list[str] = []
    lats: list[float] = []
    costs: list[float] = []

    with httpx.Client(timeout=20.0) as client:
        for row in test_rows:
            truths.append(json.loads(row["messages"][2]["content"]))
            dims.append(str(row.get("dimension", "unknown")))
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

    res = compute_eval_metrics(preds, truths, valid_kb_cards, lats, costs, dimensions=dims)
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

    human_checked_in_test = sum(1 for r in test_rows if r.get("human_checked") is True and r.get("reviewer"))
    report: dict[str, Any] = {
        "test_examples": len(test_rows),
        "test_ideas": len({r["idea_id"] for r in test_rows}),
        "human_checked_in_test": human_checked_in_test,
        "models": {},
    }

    try:
        import torch

        has_cuda = torch.cuda.is_available()
    except Exception:
        has_cuda = False

    if has_cuda:
        report["models"]["base"] = _evaluate_hf_gpu(base_model_id, test_rows, valid_cards, load_in_4bit=True)
    else:
        report["models"]["base"] = {
            "model": base_model_id,
            "status": "BLOCKED_NO_LOCAL_GPU",
            "reason": "No CUDA GPU locally; run eval_models.py inside Google Colab (T4) or Kaggle GPU.",
        }

    if has_cuda and Path(finetuned_path).exists():
        report["models"]["finetuned"] = _evaluate_hf_gpu(finetuned_path, test_rows, valid_cards, load_in_4bit=False)
    else:
        report["models"]["finetuned"] = {
            "model": finetuned_path,
            "status": "PENDING_COLAB_TRAINING" if not Path(finetuned_path).exists() else "BLOCKED_NO_LOCAL_GPU",
            "reason": "Fine-tuned weights or CUDA GPU unavailable locally; train via jobs/finetune/colab_finetune.ipynb.",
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
    parser.add_argument("--base-model", default="Qwen/Qwen2.5-1.5B-Instruct")
    parser.add_argument("--finetuned-path", default="models/qwen2.5-1.5b-scorer-merged")
    parser.add_argument("--out", default="eval/results/finetune_comparison.json")
    args = parser.parse_args()
    res = run_three_way_evaluation(
        test_path=args.test_path,
        base_model_id=args.base_model,
        finetuned_path=args.finetuned_path,
        out_path=args.out,
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
