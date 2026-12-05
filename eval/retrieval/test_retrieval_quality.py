"""Pytest retrieval quality gate for CI (M6 KB-5)."""

from __future__ import annotations

import json
from pathlib import Path

from eval.retrieval.evaluate import evaluate_retrieval


def test_retrieval_queries_and_quality_gate() -> None:
    qfile = Path("eval/retrieval/queries.jsonl")
    assert qfile.exists(), "eval/retrieval/queries.jsonl must exist"
    rows = [json.loads(line) for line in qfile.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) >= 20, f"Expected >= 20 hand-written queries, got {len(rows)}"

    snap = Path("data/snapshots/kb_cards.jsonl")
    if not snap.exists():
        # Skip live Qdrant check only if snapshot has not been generated in a bare unit runner
        return

    res_file = Path("eval/results/retrieval_eval.json")
    if res_file.exists():
        report = json.loads(res_file.read_text(encoding="utf-8"))
    else:
        report = evaluate_retrieval(queries_path=qfile, out_path=res_file)

    hybrid = report["modes"]["hybrid_rerank"]
    assert hybrid["recall_at_5"] >= 0.65, f"Recall@5 too low: {hybrid}"
    assert hybrid["mrr"] >= 0.55, f"MRR too low: {hybrid}"
