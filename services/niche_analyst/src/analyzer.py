"""M7 Niche clustering, monthly time series, trend direction, and market gap detection."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer

from schemas import IdeaCard
from services.knowledge_base.src.store import KnowledgeBaseService

TrendDirection = Literal["rising", "flat", "saturated"]

_GAP_KEYWORDS = (
    "pain",
    "broken",
    "slow",
    "hard to",
    "manual",
    "missing",
    "expensive",
    "lock-in",
    "frustrating",
    "struggle",
    "flaky",
    "need a",
    "wish there was",
    "alternative",
    "tedious",
)


class MonthlyPoint(BaseModel):
    model_config = ConfigDict(extra="forbid")

    month: str
    count: int


class NicheCluster(BaseModel):
    model_config = ConfigDict(extra="forbid")

    niche_id: str
    name: str
    top_terms: list[str]
    card_count: int
    sources: dict[str, int]
    trend: TrendDirection
    slope: float
    monthly_series: list[MonthlyPoint]
    evidence_ids: list[str]
    sample_card_ids: list[str]


class MarketGap(BaseModel):
    model_config = ConfigDict(extra="forbid")

    gap_id: str
    niche: str
    title: str
    description: str
    complaint_count: int
    evidence_ids: list[str]
    sample_urls: list[str]


class NicheAnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    total_cards_analyzed: int
    niches: list[NicheCluster]
    gaps: list[MarketGap]


def _classify_trend(series: list[MonthlyPoint], total_cards: int) -> tuple[TrendDirection, float]:
    if len(series) < 2:
        return ("saturated" if total_cards >= 120 else "flat"), 0.0
    recent = series[-min(12, len(series)) :]
    y = np.array([p.count for p in recent], dtype=float)
    x = np.arange(len(y), dtype=float)
    slope = float(np.polyfit(x, y, 1)[0])
    mean_y = max(1.0, float(np.mean(y)))
    rel_slope = slope / mean_y
    if rel_slope >= 0.08 or slope >= 0.6:
        return "rising", round(slope, 4)
    if total_cards >= 120 and rel_slope <= 0.02:
        return "saturated", round(slope, 4)
    return "flat", round(slope, 4)


def analyze_cards(
    cards: list[IdeaCard],
    n_clusters: int = 8,
    niche_filter: str | None = None,
) -> NicheAnalysisReport:
    """Cluster IdeaCards into named niches, compute monthly trends, and extract market gaps."""
    filtered = cards
    if niche_filter:
        nf = niche_filter.lower().strip()
        subset = [
            c
            for c in cards
            if nf in [t.lower() for t in c.niche_tags] or nf in f"{c.name} {c.summary} {c.text}".lower()
        ]
        if subset:
            filtered = subset

    if not filtered:
        return NicheAnalysisReport(total_cards_analyzed=0, niches=[], gaps=[])

    docs = [f"{c.name} {c.summary} {c.problem} {' '.join(c.niche_tags)}" for c in filtered]
    k = min(max(1, n_clusters), max(1, len(filtered) // 3 or 1), len(filtered))

    labels: list[int]
    top_terms_per_cluster: dict[int, list[str]] = {}
    if len(filtered) >= 6 and k >= 2:
        vec = TfidfVectorizer(max_features=800, stop_words="english", ngram_range=(1, 2))
        mat = vec.fit_transform(docs)
        vocab = vec.get_feature_names_out()
        km = KMeans(n_clusters=k, random_state=42, n_init=10)
        labels = [int(lbl) for lbl in km.fit_predict(mat)]
        order = km.cluster_centers_.argsort()[:, ::-1]
        for cid in range(k):
            top_terms_per_cluster[cid] = [str(vocab[idx]) for idx in order[cid, :5]]
    else:
        labels = [0 for _ in filtered]
        words = Counter(w.lower() for d in docs for w in d.split() if len(w) > 3)
        top_terms_per_cluster[0] = [w for w, _ in words.most_common(5)]

    by_cluster: dict[int, list[IdeaCard]] = defaultdict(list)
    for card, lbl in zip(filtered, labels, strict=True):
        by_cluster[lbl].append(card)

    niches: list[NicheCluster] = []
    gaps: list[MarketGap] = []

    for cid, group in sorted(by_cluster.items(), key=lambda kv: len(kv[1]), reverse=True):
        tag_counts: Counter[str] = Counter(
            t for c in group for t in c.niche_tags if t not in ("general", "story", "ask-hn", "show-hn")
        )
        terms = top_terms_per_cluster.get(cid, ["software"])
        primary_tag = tag_counts.most_common(1)[0][0] if tag_counts else terms[0]
        niche_name = f"{primary_tag}: {', '.join(terms[:2])}"

        monthly_counts: Counter[str] = Counter()
        src_counts: Counter[str] = Counter()
        complaint_cards: list[IdeaCard] = []
        for c in group:
            src_counts[c.source] += 1
            ym = (c.published_at or "")[:7]
            if len(ym) == 7 and ym[4] == "-":
                monthly_counts[ym] += 1
            blob = f"{c.name} {c.summary} {c.problem} {c.text}".lower()
            if c.stage == "idea" or any(kw in blob for kw in _GAP_KEYWORDS):
                complaint_cards.append(c)

        series = [MonthlyPoint(month=m, count=cnt) for m, cnt in sorted(monthly_counts.items())]
        trend, slope = _classify_trend(series, len(group))
        ev_ids = [f"{c.id}#c0" for c in group[:6]]

        niches.append(
            NicheCluster(
                niche_id=f"niche_{cid}",
                name=niche_name,
                top_terms=terms,
                card_count=len(group),
                sources=dict(src_counts),
                trend=trend,
                slope=slope,
                monthly_series=series,
                evidence_ids=ev_ids,
                sample_card_ids=[c.id for c in group[:5]],
            )
        )

        # Build concrete evidence-backed market gap for this niche
        gap_cards = (complaint_cards or group)[:4]
        if gap_cards:
            snippets = [f"{gc.name}: {gc.summary[:100]}" for gc in gap_cards[:2]]
            gaps.append(
                MarketGap(
                    gap_id=f"gap_{cid}",
                    niche=niche_name,
                    title=f"Unaddressed {primary_tag} workflow pain ({terms[0]})",
                    description=(
                        f"{len(complaint_cards)}/{len(group)} cards express workflow/pain signals "
                        f"(trend={trend}, slope={slope}). Examples: {'; '.join(snippets)}"
                    ),
                    complaint_count=len(complaint_cards),
                    evidence_ids=[f"{gc.id}#c0" for gc in gap_cards],
                    sample_urls=[gc.url for gc in gap_cards],
                )
            )

    return NicheAnalysisReport(total_cards_analyzed=len(filtered), niches=niches, gaps=gaps)


class AnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    niche: str | None = None
    n_clusters: int = Field(default=8, ge=2, le=20)
    cards: list[IdeaCard] | None = None


class NicheAnalystService:
    """Computes niche clusters, trends, and gaps from M6 KB cards."""

    def __init__(self, kb: KnowledgeBaseService | None = None) -> None:
        self._kb = kb
        self._last_report: NicheAnalysisReport | None = None

    def analyze(self, req: AnalyzeRequest) -> NicheAnalysisReport:
        if req.cards is not None:
            cards = req.cards
        else:
            if self._kb is None:
                from services.knowledge_base.src.store import get_kb_service

                self._kb = get_kb_service()
            cards = list(self._kb.cards.values())
        report = analyze_cards(cards, n_clusters=req.n_clusters, niche_filter=req.niche)
        self._last_report = report
        return report

    def get_latest(self) -> NicheAnalysisReport:
        if self._last_report is None:
            return self.analyze(AnalyzeRequest())
        return self._last_report


_ANALYST: NicheAnalystService | None = None


def get_niche_analyst(kb: KnowledgeBaseService | None = None) -> NicheAnalystService:
    global _ANALYST
    if _ANALYST is None:
        _ANALYST = NicheAnalystService(kb=kb)
    return _ANALYST
