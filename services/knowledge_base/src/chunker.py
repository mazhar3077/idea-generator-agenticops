"""Chunking utilities for M6 Knowledge Base preserving card_id#chunk citations."""

from __future__ import annotations

from dataclasses import dataclass

from schemas import IdeaCard


@dataclass
class EvidenceChunk:
    evidence_id: str
    card_id: str
    chunk_idx: int
    text: str
    source: str
    url: str
    published_at: str
    fetched_at: str
    niche_tags: list[str]
    name: str


def chunk_card(card: IdeaCard, max_words: int = 110, overlap_words: int = 20) -> list[EvidenceChunk]:
    """Split an IdeaCard into overlapping retrieval chunks preserving provenance IDs."""
    full_text = f"{card.name}. {card.summary}. {card.problem} {card.text}".strip()
    words = full_text.split()
    if not words:
        words = [card.name or card.id]

    chunks: list[EvidenceChunk] = []
    step = max(1, max_words - overlap_words)
    idx = 0
    for start in range(0, len(words), step):
        piece = " ".join(words[start : start + max_words]).strip()
        if not piece:
            continue
        chunks.append(
            EvidenceChunk(
                evidence_id=f"{card.id}#c{idx}",
                card_id=card.id,
                chunk_idx=idx,
                text=piece,
                source=card.source,
                url=card.url,
                published_at=card.published_at,
                fetched_at=card.fetched_at,
                niche_tags=list(card.niche_tags),
                name=card.name,
            )
        )
        idx += 1
        if start + max_words >= len(words):
            break
    return chunks
