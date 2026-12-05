"""Retrieval Quality Evaluation Harness (M6 KB-5): Recall@5, MRR, and NDCG@5."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

from services.knowledge_base.src.store import KBSearchRequest, KnowledgeBaseService


def _ndcg_at_k(ranked_card_ids: list[str], relevant: set[str], k: int = 5) -> float:
    dcg = 0.0
    seen: set[str] = set()
    for i, cid in enumerate(ranked_card_ids[:k]):
        if cid in relevant and cid not in seen:
            seen.add(cid)
            dcg += 1.0 / math.log2(i + 2)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(i + 2) for i in range(ideal_hits))
    return round(dcg / idcg, 4) if idcg > 0 else 0.0


def evaluate_retrieval(
    queries_path: str | Path = "eval/retrieval/queries.jsonl",
    out_path: str | Path | None = "eval/results/retrieval_eval.json",
    kb: KnowledgeBaseService | None = None,
) -> dict[str, Any]:
    qfile = Path(queries_path)
    if not qfile.exists():
        raise FileNotFoundError(f"Retrieval queries file missing: {qfile}")

    queries = [
        json.loads(line)
        for line in qfile.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    own_kb = kb is None
    svc = kb or KnowledgeBaseService()
    modes = ("vector_only", "bm25_only", "hybrid_rrf", "hybrid_rerank")
    summary: dict[str, dict[str, float]] = {}

    try:
        for mode in modes:
            recalls: list[float] = []
            mrrs: list[float] = []
            ndcgs: list[float] = []

            for q in queries:
                relevant = set(q["relevant_card_ids"])
                res = svc.search(
                    KBSearchRequest(
                        query=q["query"],
                        top_k=5,
                        mode=mode,  # type: ignore[arg-type]
                        sources=q.get("sources"),
                        niche=q.get("niche"),
                    )
                )
                ranked_cids = [item.card_id for item in res.results]
                unique_ranked: list[str] = []
                for cid in ranked_cids:
                    if cid not in unique_ranked:
                        unique_ranked.append(cid)

                hits = len(set(unique_ranked[:5]) & relevant)
                recalls.append(1.0 if hits > 0 else 0.0)

                rr = 0.0
                for rank_1, cid in enumerate(unique_ranked[:5], start=1):
                    if cid in relevant:
                        rr = 1.0 / rank_1
                        break
                mrrs.append(rr)
                ndcgs.append(_ndcg_at_k(unique_ranked, relevant, k=5))

            n = max(1, len(queries))
            summary[mode] = {
                "recall_at_5": round(sum(recalls) / n, 4),
                "mrr": round(sum(mrrs) / n, 4),
                "ndcg_at_5": round(sum(ndcgs) / n, 4),
            }
        total_cards = svc.stats().total_cards
    finally:
        if own_kb:
            svc.close()

    report = {
        "queries_evaluated": len(queries),
        "kb_cards_indexed": total_cards,
        "modes": summary,
    }
    if out_path is not None:
        out_f = Path(out_path)
        out_f.parent.mkdir(parents=True, exist_ok=True)
        out_f.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate M6 hybrid retrieval quality.")
    parser.add_argument("--queries", default="eval/retrieval/queries.jsonl")
    parser.add_argument("--out", default="eval/results/retrieval_eval.json")
    args = parser.parse_args()
    rep = evaluate_retrieval(args.queries, args.out)
    print(json.dumps(rep, indent=2))


if __name__ == "__main__":
    main()
