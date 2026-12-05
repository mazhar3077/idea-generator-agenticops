"""M6 Knowledge Base: Qdrant vector search + BM25 -> RRF -> Cross-Encoder reranker."""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchAny,
    PointStruct,
    VectorParams,
)
from rank_bm25 import BM25Okapi

from schemas import EvidenceItem, IdeaCard, utc_now_iso
from services.knowledge_base.src.chunker import EvidenceChunk, chunk_card
from services.knowledge_base.src.models import embed_texts, rerank_pairs

COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "idea_evidence_v1")
VECTOR_DIM = 384
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall((text or "").lower())


def _point_uuid(evidence_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, evidence_id))


def rrf_fuse(
    ranked_lists: list[list[str]],
    k: int = 60,
    top_n: int = 25,
) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion over multiple ordered evidence_id lists."""
    scores: dict[str, float] = {}
    for lst in ranked_lists:
        for rank_0, eid in enumerate(lst):
            scores[eid] = scores.get(eid, 0.0) + 1.0 / (k + rank_0 + 1)
    ordered = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    return ordered[:top_n]


class KBSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=6, ge=1, le=30)
    sources: list[str] | None = None
    niche: str | None = None
    date_from: str | None = None
    date_to: str | None = None
    mode: Literal["hybrid_rerank", "hybrid_rrf", "vector_only", "bm25_only"] = "hybrid_rerank"
    dense_candidates: int = Field(default=50, ge=5, le=200)
    bm25_candidates: int = Field(default=50, ge=5, le=200)
    rrf_candidates: int = Field(default=25, ge=5, le=100)


class KBSearchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    results: list[EvidenceItem]
    total_candidates: int
    mode: str
    kb_collection_version: str


class KBStatsResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_cards: int
    total_chunks: int
    counts_by_source: dict[str, int]
    counts_by_niche: dict[str, int]
    oldest_published_at: str | None = None
    newest_published_at: str | None = None
    freshness_days_median: float | None = None
    kb_collection_version: str


class KnowledgeBaseService:
    """Hybrid RAG Knowledge Base backed by Qdrant + BM25 + RRF + Cross-Encoder."""

    def __init__(
        self,
        qdrant_path: str | None = None,
        qdrant_url: str | None = None,
        snapshot_path: str | None = None,
        in_memory: bool = False,
    ) -> None:
        self.collection_name = COLLECTION_NAME
        self.kb_collection_version = os.getenv("KB_COLLECTION_VERSION", "kb@v1")
        self.snapshot_path = Path(
            str(snapshot_path or os.getenv("KB_SNAPSHOT_PATH") or "data/snapshots/kb_cards.jsonl")
        )

        if in_memory:
            self.client = QdrantClient(":memory:")
        else:
            url = qdrant_url if qdrant_url is not None else os.getenv("QDRANT_URL", "")
            if url:
                self.client = QdrantClient(url=url)
            else:
                path = Path(str(qdrant_path or os.getenv("QDRANT_PATH") or "data/qdrant"))
                path.mkdir(parents=True, exist_ok=True)
                try:
                    self.client = QdrantClient(path=str(path))
                except RuntimeError:
                    # Fallback to in-memory Qdrant loaded from snapshot if local file lock is held
                    self.client = QdrantClient(":memory:")

        self._ensure_collection()
        self.cards: dict[str, IdeaCard] = {}
        self.chunks: dict[str, EvidenceChunk] = {}
        self._chunk_ids: list[str] = []
        self._bm25: BM25Okapi | None = None

        if not in_memory and self.snapshot_path.exists():
            self._load_snapshot_into_memory()

    def _ensure_collection(self) -> None:
        existing = {c.name for c in self.client.get_collections().collections}
        if self.collection_name not in existing:
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(size=VECTOR_DIM, distance=Distance.COSINE),
            )

    def _rebuild_bm25(self) -> None:
        self._chunk_ids = list(self.chunks.keys())
        if not self._chunk_ids:
            self._bm25 = None
            return
        corpus = [_tokenize(self.chunks[eid].text) for eid in self._chunk_ids]
        self._bm25 = BM25Okapi(corpus)

    def _load_snapshot_into_memory(self) -> None:
        loaded: list[IdeaCard] = []
        with self.snapshot_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    loaded.append(IdeaCard(**json.loads(line)))
                except Exception:
                    continue
        if not loaded:
            return
        for card in loaded:
            self.cards[card.id] = card
            for ch in chunk_card(card):
                self.chunks[ch.evidence_id] = ch
        self._rebuild_bm25()

        # Sync Qdrant if collection point count differs significantly
        info = self.client.get_collection(self.collection_name)
        if (info.points_count or 0) < len(self.chunks):
            self._index_chunks_qdrant(list(self.chunks.values()))

    def _persist_snapshot(self) -> None:
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        with self.snapshot_path.open("w", encoding="utf-8") as f:
            for card in self.cards.values():
                f.write(json.dumps(card.model_dump(), ensure_ascii=False) + "\n")

    def _index_chunks_qdrant(self, chunk_list: list[EvidenceChunk]) -> None:
        batch_size = 128
        for i in range(0, len(chunk_list), batch_size):
            batch = chunk_list[i : i + batch_size]
            vectors = embed_texts([c.text for c in batch])
            points = [
                PointStruct(
                    id=_point_uuid(c.evidence_id),
                    vector=vec,
                    payload={
                        "evidence_id": c.evidence_id,
                        "card_id": c.card_id,
                        "source": c.source,
                        "niche_tags": c.niche_tags,
                        "published_at": c.published_at,
                    },
                )
                for c, vec in zip(batch, vectors, strict=True)
            ]
            self.client.upsert(collection_name=self.collection_name, points=points)

    def upsert_cards(self, cards: list[IdeaCard], persist: bool = True) -> dict[str, int]:
        """Deduplicate, chunk, embed, and index IdeaCards into Qdrant + BM25."""
        added = 0
        updated = 0
        skipped = 0
        new_chunks: list[EvidenceChunk] = []

        for card in cards:
            existing = self.cards.get(card.id)
            if existing is not None:
                if existing.text == card.text and existing.summary == card.summary and existing.niche_tags == card.niche_tags:
                    skipped += 1
                    continue
                updated += 1
            else:
                added += 1
            self.cards[card.id] = card
            for ch in chunk_card(card):
                self.chunks[ch.evidence_id] = ch
                new_chunks.append(ch)

        if new_chunks:
            self._index_chunks_qdrant(new_chunks)
            self._rebuild_bm25()
        if persist and (added > 0 or updated > 0):
            self._persist_snapshot()

        return {"added": added, "updated": updated, "skipped": skipped}

    @staticmethod
    def _matches_filters(
        chunk: EvidenceChunk,
        sources: list[str] | None,
        niche: str | None,
        date_from: str | None,
        date_to: str | None,
    ) -> bool:
        if sources:
            allowed = {s.lower() for s in sources}
            if chunk.source.lower() not in allowed:
                return False
        if niche:
            n_low = niche.lower().strip()
            tags_low = {t.lower() for t in chunk.niche_tags}
            if n_low not in tags_low and n_low not in chunk.text.lower():
                return False
        pub_day = (chunk.published_at or "")[:10]
        if date_from and pub_day and pub_day < date_from[:10]:
            return False
        if date_to and pub_day and pub_day > date_to[:10]:
            return False
        return True

    def _qdrant_filter(self, sources: list[str] | None, niche: str | None) -> Filter | None:
        must: list[Any] = []
        if sources:
            must.append(FieldCondition(key="source", match=MatchAny(any=[s.lower() for s in sources])))
        if niche:
            must.append(FieldCondition(key="niche_tags", match=MatchAny(any=[niche.lower()])))
        return Filter(must=must) if must else None

    def search(self, req: KBSearchRequest) -> KBSearchResponse:
        if not self.chunks:
            return KBSearchResponse(
                results=[],
                total_candidates=0,
                mode=req.mode,
                kb_collection_version=self.kb_collection_version,
            )

        # 1. Dense Qdrant search
        dense_ids: list[str] = []
        if req.mode != "bm25_only":
            q_vec = embed_texts([req.query])[0]
            # Use post-filtering guarantees alongside Qdrant payload filter when date/niche text match applies
            q_filter = FieldCondition(key="source", match=MatchAny(any=[s.lower() for s in req.sources])) if req.sources else None
            q_res = self.client.query_points(
                collection_name=self.collection_name,
                query=q_vec,
                query_filter=Filter(must=[q_filter]) if q_filter else None,
                limit=req.dense_candidates * (3 if (req.niche or req.date_from or req.date_to) else 1),
            )
            for pt in q_res.points:
                eid = str((pt.payload or {}).get("evidence_id") or "")
                ch = self.chunks.get(eid)
                if ch and self._matches_filters(ch, req.sources, req.niche, req.date_from, req.date_to):
                    dense_ids.append(eid)
                    if len(dense_ids) >= req.dense_candidates:
                        break

        # 2. Sparse BM25 search
        bm25_ids: list[str] = []
        if req.mode != "vector_only" and self._bm25 is not None:
            q_toks = _tokenize(req.query)
            raw_scores = self._bm25.get_scores(q_toks)
            scored = sorted(
                (
                    (self._chunk_ids[idx], float(sc))
                    for idx, sc in enumerate(raw_scores)
                    if sc > 0
                    and self._matches_filters(
                        self.chunks[self._chunk_ids[idx]],
                        req.sources,
                        req.niche,
                        req.date_from,
                        req.date_to,
                    )
                ),
                key=lambda x: x[1],
                reverse=True,
            )
            bm25_ids = [eid for eid, _ in scored[: req.bm25_candidates]]

        # 3. Select / Fuse candidates
        if req.mode == "vector_only":
            ranked = [(eid, float(len(dense_ids) - i)) for i, eid in enumerate(dense_ids[: req.top_k])]
        elif req.mode == "bm25_only":
            ranked = [(eid, float(len(bm25_ids) - i)) for i, eid in enumerate(bm25_ids[: req.top_k])]
        else:
            fused = rrf_fuse([dense_ids, bm25_ids], k=60, top_n=req.rrf_candidates)
            if req.mode == "hybrid_rrf":
                ranked = fused[: req.top_k]
            else:
                # 4. Genuine Cross-Encoder reranking
                cand_ids = [eid for eid, _ in fused]
                cand_texts = [self.chunks[eid].text for eid in cand_ids]
                ce_scores = rerank_pairs(req.query, cand_texts) if cand_ids else []
                ranked = sorted(
                    zip(cand_ids, ce_scores, strict=True),
                    key=lambda x: x[1],
                    reverse=True,
                )[: req.top_k]

        now = utc_now_iso()
        items: list[EvidenceItem] = []
        for eid, sc in ranked:
            ch = self.chunks[eid]
            items.append(
                EvidenceItem(
                    evidence_id=ch.evidence_id,
                    card_id=ch.card_id,
                    quote=ch.text[:360],
                    source=ch.source,
                    url=ch.url,
                    retrieved_at=now,
                    score=round(float(sc), 4),
                )
            )

        return KBSearchResponse(
            results=items,
            total_candidates=len(set(dense_ids) | set(bm25_ids)),
            mode=req.mode,
            kb_collection_version=self.kb_collection_version,
        )

    def get_card(self, card_id: str) -> IdeaCard | None:
        return self.cards.get(card_id)

    def get_evidence(self, evidence_id: str) -> EvidenceChunk | None:
        return self.chunks.get(evidence_id)

    def stats(self) -> KBStatsResponse:
        by_src: dict[str, int] = {}
        by_niche: dict[str, int] = {}
        pub_dates: list[datetime] = []
        now = datetime.now(UTC)

        for card in self.cards.values():
            by_src[card.source] = by_src.get(card.source, 0) + 1
            for tag in card.niche_tags:
                by_niche[tag] = by_niche.get(tag, 0) + 1
            try:
                dt = datetime.fromisoformat(card.published_at.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=UTC)
                pub_dates.append(dt)
            except Exception:
                pass

        pub_dates.sort()
        median_age = None
        if pub_dates:
            mid = pub_dates[len(pub_dates) // 2]
            median_age = round(max(0.0, (now - mid).total_seconds() / 86400.0), 1)

        return KBStatsResponse(
            total_cards=len(self.cards),
            total_chunks=len(self.chunks),
            counts_by_source=dict(sorted(by_src.items())),
            counts_by_niche=dict(sorted(by_niche.items(), key=lambda x: x[1], reverse=True)[:25]),
            oldest_published_at=pub_dates[0].isoformat() if pub_dates else None,
            newest_published_at=pub_dates[-1].isoformat() if pub_dates else None,
            freshness_days_median=median_age,
            kb_collection_version=self.kb_collection_version,
        )

    def close(self) -> None:
        self.client.close()


_KB_SERVICE: KnowledgeBaseService | None = None


def get_kb_service() -> KnowledgeBaseService:
    global _KB_SERVICE
    if _KB_SERVICE is None:
        _KB_SERVICE = KnowledgeBaseService()
    return _KB_SERVICE
