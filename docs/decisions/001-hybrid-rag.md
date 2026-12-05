# ADR-001: Hybrid Search with Cross-Encoder Reranking for Knowledge Base (M6)

- **Title:** Use hybrid search with cross-encoder reranking for the knowledge base
- **Status:** Accepted
- **Context:** Dense vector search alone or BM25 keyword search alone misses either semantic paraphrases or exact tool and product names across our 1,735-card (4,769-chunk) knowledge base.
- **Options:**
  1. Dense vector search only (Qdrant)
  2. Keyword BM25 search only (`rank-bm25`)
  3. Hybrid search (Qdrant dense vectors + BM25) combined via Reciprocal Rank Fusion (RRF) and cross-encoder reranking (`ms-marco-MiniLM-L-6-v2`)
- **Decision:** Hybrid search with RRF and cross-encoder reranking (`services/knowledge_base/src/store.py`).
- **Why:** Evaluated against 22 hand-written retrieval queries (`eval/retrieval/queries.jsonl`), hybrid retrieval achieved `Recall@5 = 1.0`, `MRR = 0.9545`, and `NDCG@5 = 0.8164` (`eval/results/retrieval_eval.json`).
- **Cost:** Requires running `knowledge-base` and `qdrant` services with embedding and reranker dependencies and adds reranking latency per query.
- **AI use:** Drafted with AI assistance; retrieval metrics, model identifiers, and card counts were verified by running `eval/retrieval/test_retrieval_quality.py`.
