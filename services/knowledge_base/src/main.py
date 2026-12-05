"""M6 Knowledge Base FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI, HTTPException

from schemas import IdeaCard
from services.knowledge_base.src.store import (
    KBSearchRequest,
    KBSearchResponse,
    KBStatsResponse,
    get_kb_service,
)

app = FastAPI(title="Knowledge Base RAG (M6)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "knowledge-base"}


@app.get("/ready")
def ready() -> dict[str, object]:
    st = get_kb_service().stats()
    return {"status": "ready", "total_cards": st.total_cards, "total_chunks": st.total_chunks}


@app.post("/search", response_model=KBSearchResponse)
def search(req: KBSearchRequest) -> KBSearchResponse:
    return get_kb_service().search(req)


@app.post("/cards/upsert")
def upsert_cards(cards: list[IdeaCard]) -> dict[str, int]:
    return get_kb_service().upsert_cards(cards)


@app.get("/cards/{card_id}", response_model=IdeaCard)
def get_card(card_id: str) -> IdeaCard:
    card = get_kb_service().get_card(card_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Card not found")
    return card


@app.get("/evidence/{evidence_id}")
def get_evidence(evidence_id: str) -> dict[str, object]:
    ch = get_kb_service().get_evidence(evidence_id)
    if ch is None:
        raise HTTPException(status_code=404, detail="Evidence chunk not found")
    return {
        "evidence_id": ch.evidence_id,
        "card_id": ch.card_id,
        "text": ch.text,
        "source": ch.source,
        "url": ch.url,
        "published_at": ch.published_at,
        "niche_tags": ch.niche_tags,
    }


@app.get("/stats", response_model=KBStatsResponse)
def stats() -> KBStatsResponse:
    return get_kb_service().stats()
