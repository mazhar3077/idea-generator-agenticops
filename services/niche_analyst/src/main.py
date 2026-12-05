"""M7 Niche & Trend Analyst FastAPI service."""

from __future__ import annotations

from fastapi import FastAPI, Query

from services.niche_analyst.src.analyzer import (
    AnalyzeRequest,
    MarketGap,
    NicheAnalysisReport,
    NicheCluster,
    get_niche_analyst,
)

app = FastAPI(title="Niche & Trend Analyst (M7)", version="1.0.0")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "niche-analyst"}


@app.get("/ready")
def ready() -> dict[str, str]:
    _ = get_niche_analyst()
    return {"status": "ready"}


@app.post("/analyze", response_model=NicheAnalysisReport)
def analyze(req: AnalyzeRequest) -> NicheAnalysisReport:
    return get_niche_analyst().analyze(req)


@app.get("/niches", response_model=list[NicheCluster])
def list_niches(niche: str | None = Query(default=None)) -> list[NicheCluster]:
    report = get_niche_analyst().analyze(AnalyzeRequest(niche=niche))
    return report.niches


@app.get("/gaps", response_model=list[MarketGap])
def list_gaps(niche: str | None = Query(default=None)) -> list[MarketGap]:
    report = get_niche_analyst().analyze(AnalyzeRequest(niche=niche))
    return report.gaps
