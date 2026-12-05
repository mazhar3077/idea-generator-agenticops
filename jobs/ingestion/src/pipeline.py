"""M6i Repeatable Ingestion Pipeline: M4 -> M5 -> Validate -> Normalize -> Dedupe -> M6."""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path
from typing import Any

from schemas import IdeaCard, utc_now_iso
from services.knowledge_base.src.store import KnowledgeBaseService
from services.scouts.src.collectors import ScoutCollectRequest, ScoutService


def normalize_and_dedupe_cards(
    raw_cards: list[IdeaCard],
) -> tuple[list[IdeaCard], int]:
    """Validate, normalize text/titles, and deduplicate by URL & normalized (source, name)."""
    seen_ids: set[str] = set()
    seen_urls: set[str] = set()
    seen_keys: set[tuple[str, str]] = set()
    clean: list[IdeaCard] = []
    dropped = 0

    for card in raw_cards:
        name = re.sub(r"\s+", " ", card.name).strip()
        summary = re.sub(r"\s+", " ", card.summary).strip()
        if len(name) < 3 or len(summary) < 8:
            dropped += 1
            continue
        norm_url = card.url.strip().rstrip("/").lower()
        name_key = (card.source.lower(), re.sub(r"[^a-z0-9]+", "", name.lower())[:60])
        if card.id in seen_ids or (norm_url and norm_url in seen_urls) or name_key in seen_keys:
            continue
        seen_ids.add(card.id)
        if norm_url:
            seen_urls.add(norm_url)
        seen_keys.add(name_key)

        clean.append(
            card.model_copy(
                update={
                    "name": name,
                    "summary": summary,
                    "source": card.source.lower(),
                }
            )
        )
    return clean, dropped


DEFAULT_QUERIES: tuple[str, ...] = (
    "developer tools cli",
    "automation workflow api",
    "testing ci observability",
    "ai agent evaluation rag",
    "student learning study",
    "security compliance auth",
    "saas billing invoice",
)


async def run_ingestion_pipeline(
    queries: list[str] | None = None,
    sources: list[str] | None = None,
    hn_per_query: int = 180,
    gh_per_query: int = 60,
    yc_limit: int = 750,
    stats_out_path: str = "eval/results/ingestion_stats.json",
    kb_service: KnowledgeBaseService | None = None,
) -> dict[str, Any]:
    """Run end-to-end ingestion from M4->M5 scouts into M6 KB and persist stats."""
    q_list = queries or list(DEFAULT_QUERIES)
    src_list = [s.lower() for s in (sources or ["yc", "hackernews", "github"])]
    scout = ScoutService()
    collected: list[IdeaCard] = []
    warnings: list[str] = []

    if "yc" in src_list:
        res = await scout.collect(
            ScoutCollectRequest(query="developer tools saas ai", sources=["yc"], limit_per_source=yc_limit)
        )
        collected.extend(res.cards)
        warnings.extend(res.warnings)

    for q in q_list:
        if "hackernews" in src_list:
            res_hn = await scout.collect(
                ScoutCollectRequest(query=q, sources=["hackernews"], limit_per_source=hn_per_query)
            )
            collected.extend(res_hn.cards)
            warnings.extend(res_hn.warnings)
        if "github" in src_list:
            res_gh = await scout.collect(
                ScoutCollectRequest(query=q, sources=["github"], limit_per_source=gh_per_query)
            )
            collected.extend(res_gh.cards)
            warnings.extend(res_gh.warnings)
        if "reddit" in src_list:
            res_rd = await scout.collect(
                ScoutCollectRequest(query=q, sources=["reddit"], limit_per_source=25)
            )
            collected.extend(res_rd.cards)
            warnings.extend(res_rd.warnings)

    deduped, dropped = normalize_and_dedupe_cards(collected)
    own_kb = kb_service is None
    kb = kb_service or KnowledgeBaseService()
    try:
        upsert_stats = kb.upsert_cards(deduped, persist=True)
        kb_stats = kb.stats()
    finally:
        if own_kb:
            kb.close()

    report: dict[str, Any] = {
        "ran_at": utc_now_iso(),
        "raw_collected": len(collected),
        "deduped_valid": len(deduped),
        "dropped": dropped,
        "added": upsert_stats["added"],
        "updated": upsert_stats["updated"],
        "skipped": upsert_stats["skipped"],
        "total_kb_cards": kb_stats.total_cards,
        "total_kb_chunks": kb_stats.total_chunks,
        "counts_by_source": kb_stats.counts_by_source,
        "warnings": warnings[:25],
    }
    out_file = Path(stats_out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run M6i KB Ingestion Pipeline.")
    parser.add_argument("--sources", default="yc,hackernews,github")
    parser.add_argument("--yc-limit", type=int, default=750)
    parser.add_argument("--hn-per-query", type=int, default=180)
    parser.add_argument("--gh-per-query", type=int, default=60)
    parser.add_argument("--stats-out", default="eval/results/ingestion_stats.json")
    args = parser.parse_args()

    res = asyncio.run(
        run_ingestion_pipeline(
            sources=[s.strip() for s in args.sources.split(",") if s.strip()],
            hn_per_query=args.hn_per_query,
            gh_per_query=args.gh_per_query,
            yc_limit=args.yc_limit,
            stats_out_path=args.stats_out,
        )
    )
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
