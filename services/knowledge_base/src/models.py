"""Embedding and genuine Cross-Encoder reranker models for M6 Knowledge Base."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Any

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

EMBED_MODEL_NAME = os.getenv("KB_EMBED_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
RERANK_MODEL_NAME = os.getenv("KB_RERANK_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")


@lru_cache(maxsize=1)
def get_embedder() -> Any:
    from sentence_transformers import SentenceTransformer

    try:
        return SentenceTransformer(EMBED_MODEL_NAME, local_files_only=True)
    except Exception:
        return SentenceTransformer(EMBED_MODEL_NAME)


@lru_cache(maxsize=1)
def get_reranker() -> Any:
    from sentence_transformers import CrossEncoder

    try:
        return CrossEncoder(RERANK_MODEL_NAME, local_files_only=True)
    except Exception:
        return CrossEncoder(RERANK_MODEL_NAME)


def embed_texts(texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    model = get_embedder()
    vecs = model.encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False)
    return [v.tolist() for v in vecs]


def rerank_pairs(query: str, docs: list[str]) -> list[float]:
    if not docs:
        return []
    model = get_reranker()
    scores = model.predict([(query, d) for d in docs], show_progress_bar=False)
    return [float(s) for s in scores]
