"""Unit tests for M6i Ingestion normalization, deduplication, and idempotent repeatability."""

from __future__ import annotations

from jobs.ingestion.src.pipeline import normalize_and_dedupe_cards
from schemas import IdeaCard
from services.knowledge_base.src.store import KBSearchRequest, KnowledgeBaseService


def _make_card(cid: str, name: str, source: str, url: str, summary: str = "Developer tool solving CI pain") -> IdeaCard:
    return IdeaCard(
        id=cid,
        name=name,
        summary=summary,
        source=source,
        url=url,
        published_at="2026-10-01T00:00:00Z",
        fetched_at="2026-12-01T00:00:00Z",
        text=f"{name}: {summary} for student and engineering teams.",
        niche_tags=["devtools"],
    )


def test_dedupe_and_repeatable_kb_upsert() -> None:
    raw = [
        _make_card("card_1", "CI Flake Guard", "hackernews", "https://news.ycombinator.com/item?id=1"),
        _make_card("card_1_dup", "CI  Flake  Guard", "hackernews", "https://news.ycombinator.com/item?id=1/"),
        _make_card("card_bad", "ab", "github", "https://github.com/a/b", summary="short"),
        _make_card("card_2", "Repo Audit CLI", "github", "https://github.com/org/repo-audit"),
    ]
    clean, dropped = normalize_and_dedupe_cards(raw)
    assert len(clean) == 2
    assert dropped == 1

    kb = KnowledgeBaseService(in_memory=True)
    try:
        st1 = kb.upsert_cards(clean, persist=False)
        assert st1 == {"added": 2, "updated": 0, "skipped": 0}
        st2 = kb.upsert_cards(clean, persist=False)
        assert st2 == {"added": 0, "updated": 0, "skipped": 2}
    finally:
        kb.close()


def test_hybrid_search_rerank_and_filters() -> None:
    cards = [
        _make_card(
            "card_a",
            "Pytest Flaky Tracker",
            "hackernews",
            "https://news.ycombinator.com/item?id=10",
            summary="Finds flaky pytest failures in GitHub Actions pull requests.",
        ),
        _make_card(
            "card_b",
            "Campus Study Planner",
            "yc",
            "https://yc.com/companies/study",
            summary="Course syllabus scheduler and flashcard optimizer for students.",
        ).model_copy(update={"niche_tags": ["edtech"], "published_at": "2023-02-15T00:00:00Z"}),
        _make_card(
            "card_c",
            "Docker Slimmer CLI",
            "github",
            "https://github.com/org/docker-slimmer",
            summary="Reduces container image bloat in CI pipelines.",
        ),
    ]
    kb = KnowledgeBaseService(in_memory=True)
    try:
        kb.upsert_cards(cards, persist=False)
        res = kb.search(KBSearchRequest(query="flaky pytest CI", top_k=2, mode="hybrid_rerank"))
        assert len(res.results) == 2
        assert res.results[0].card_id == "card_a"
        assert res.results[0].evidence_id == "card_a#c0"

        # Source & date filter
        ed = kb.search(
            KBSearchRequest(query="study", top_k=3, sources=["yc"], date_to="2024-01-01", mode="hybrid_rerank")
        )
        assert len(ed.results) == 1
        assert ed.results[0].card_id == "card_b"
    finally:
        kb.close()
