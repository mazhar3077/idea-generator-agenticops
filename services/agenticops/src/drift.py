"""M13 Post-ingestion drift reports (freshness, niche coverage, verdict distribution)."""

from __future__ import annotations

import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from schemas import IdeaCard, utc_now_iso
from services.profile_cache.src.models import get_session, init_db


class DriftReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    generated_at: str
    total_cards: int
    sources: dict[str, int]
    freshness: dict[str, Any]
    niche_coverage: dict[str, int]
    verdict_distribution: dict[str, int]
    alerts: list[str]


def compute_drift_report(
    snapshot_path: str | Path = "data/snapshots/kb_cards.jsonl",
    out_path: str | Path | None = "eval/results/drift_report.json",
    baseline_verdicts: dict[str, int] | None = None,
) -> DriftReport:
    snap = Path(snapshot_path)
    cards: list[IdeaCard] = []
    if snap.exists():
        for line in snap.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    cards.append(IdeaCard(**json.loads(line)))
                except Exception:
                    continue

    now = datetime.now(UTC)
    ages_days: list[float] = []
    src_counts: Counter[str] = Counter()
    niche_counts: Counter[str] = Counter()
    recent_180 = 0
    pub_dates: list[datetime] = []

    for c in cards:
        src_counts[c.source] += 1
        for tag in c.niche_tags:
            niche_counts[tag] += 1
        try:
            dt = datetime.fromisoformat(c.published_at.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
            pub_dates.append(dt)
            age = max(0.0, (now - dt).total_seconds() / 86400.0)
            ages_days.append(age)
            if age <= 180.0:
                recent_180 += 1
        except Exception:
            pass

    ages_days.sort()
    pub_dates.sort()
    median_age = round(ages_days[len(ages_days) // 2], 1) if ages_days else None
    pct_recent = round(100.0 * recent_180 / max(1, len(cards)), 1) if cards else 0.0

    # Query DB verdicts distribution safely
    verdict_dist: Counter[str] = Counter()
    try:
        init_db()
        db = get_session()
        try:
            rows = db.execute(text("SELECT verdict, COUNT(*) FROM verdicts GROUP BY verdict")).fetchall()
            for v, cnt in rows:
                verdict_dist[str(v)] = int(cnt)
        finally:
            db.close()
    except Exception:
        pass

    alerts: list[str] = []
    if len(cards) < 1500:
        alerts.append(f"KB size ({len(cards)}) is below 1,500 target cards.")
    if len(src_counts) < 3:
        alerts.append(f"KB covers only {len(src_counts)} source(s); minimum 3 required.")
    if pct_recent < 10.0 and cards:
        alerts.append(f"Low recent freshness: only {pct_recent}% published within 180 days.")

    if baseline_verdicts and sum(verdict_dist.values()) > 0:
        cur_tot = sum(verdict_dist.values())
        base_tot = max(1, sum(baseline_verdicts.values()))
        cur_go = verdict_dist.get("GO", 0) / cur_tot
        base_go = baseline_verdicts.get("GO", 0) / base_tot
        if abs(cur_go - base_go) > 0.25:
            alerts.append(
                f"Verdict GO rate shifted from {base_go:.2%} to {cur_go:.2%} (>25pp threshold)."
            )

    rep = DriftReport(
        generated_at=utc_now_iso(),
        total_cards=len(cards),
        sources=dict(sorted(src_counts.items())),
        freshness={
            "median_age_days": median_age,
            "pct_within_180_days": pct_recent,
            "oldest_published_at": pub_dates[0].isoformat() if pub_dates else None,
            "newest_published_at": pub_dates[-1].isoformat() if pub_dates else None,
        },
        niche_coverage=dict(niche_counts.most_common(15)),
        verdict_distribution=dict(sorted(verdict_dist.items())),
        alerts=alerts,
    )
    if out_path is not None:
        out_f = Path(out_path)
        out_f.parent.mkdir(parents=True, exist_ok=True)
        out_f.write_text(json.dumps(rep.model_dump(), indent=2), encoding="utf-8")
    return rep
