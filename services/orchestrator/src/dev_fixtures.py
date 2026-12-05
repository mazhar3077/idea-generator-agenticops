"""Phase 1 development seed evidence fixtures (replaced by M6/M6i live KB in Phase 3)."""

from __future__ import annotations

from schemas import EvidenceItem

DEV_SEED_CARDS: list[dict[str, object]] = [
    {
        "card_id": "card_dev_hn01",
        "source": "hackernews",
        "niche": "devtools",
        "url": "https://news.ycombinator.com/item?id=41000001",
        "title": "Ask HN: Why is CI test flakiness triage still manual?",
        "quote": "We waste 4 hours/week triaging flaky pytest and Playwright CI failures across PRs.",
    },
    {
        "card_id": "card_dev_gh02",
        "source": "github",
        "niche": "devtools",
        "url": "https://github.com/issues/example-ci-flaky",
        "title": "Flaky test clustering and root-cause grouping tool",
        "quote": "Developers want lightweight GitHub PR comments grouping repeated CI failure traces.",
    },
    {
        "card_id": "card_dev_rd03",
        "source": "reddit",
        "niche": "devtools",
        "url": "https://www.reddit.com/r/devops/comments/example_flaky",
        "title": "Small teams cannot afford enterprise test observability suites",
        "quote": "Existing SaaS CI analytics cost $500+/mo; solo and 5-person teams need an OSS self-hosted CLI.",
    },
    {
        "card_id": "card_dev_hn04",
        "source": "hackernews",
        "niche": "education",
        "url": "https://news.ycombinator.com/item?id=41000004",
        "title": "CS students struggle connecting course projects to real user pain",
        "quote": "Capstone teams spend weeks building generic clones without checking competition or effort.",
    },
    {
        "card_id": "card_dev_gh05",
        "source": "github",
        "niche": "education",
        "url": "https://github.com/topics/study-planner",
        "title": "Adaptive spaced-repetition and exam schedule optimizer",
        "quote": "Students ask for syllabus PDF parsing into realistic weekly study blocks.",
    },
    {
        "card_id": "card_dev_rd06",
        "source": "reddit",
        "niche": "education",
        "url": "https://www.reddit.com/r/csMajors/comments/example_capstone",
        "title": "Portfolio projects that actually stand out to recruiters",
        "quote": "Recruiters prefer deployed end-to-end systems with tests, CI, and observable metrics over CRUD apps.",
    },
]


def retrieve_dev_evidence(query_text: str, niche: str | None = None) -> list[EvidenceItem]:
    """Deterministic keyword-matched fixture retrieval for Phase 1 end-to-end validation."""
    q_tokens = {tok.strip(".,!?()[]{}").lower() for tok in query_text.split() if len(tok) > 2}
    scored: list[tuple[int, dict[str, object]]] = []
    for card in DEV_SEED_CARDS:
        haystack = f"{card['title']} {card['quote']} {card['niche']}".lower()
        overlap = sum(1 for tok in q_tokens if tok in haystack)
        if niche and niche.lower() in str(card["niche"]).lower():
            overlap += 2
        scored.append((overlap, card))

    scored.sort(key=lambda item: item[0], reverse=True)
    # Return top-4 cards when there is signal, or empty if completely thin/unrelated trigger
    if "thin_evidence" in query_text.lower() or "no_evidence_test" in query_text.lower():
        return []

    return [
        EvidenceItem(
            evidence_id=f"{card['card_id']}#c0",
            card_id=str(card["card_id"]),
            quote=str(card["quote"]),
            source=str(card["source"]),
            url=str(card["url"]),
        )
        for _, card in scored[:4]
    ]
