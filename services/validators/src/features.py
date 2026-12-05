"""Deterministic quantitative features computed from KB evidence, Niche Analyst, and StudentProfile."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from schemas import DimensionName, EvidenceItem, StudentProfile
from services.niche_analyst.src.analyzer import NicheCluster
from services.verdict_engine.src.gates import compute_available_hours

_COMPLAINT_WORDS = (
    "pain", "broken", "slow", "manual", "missing", "hard", "flaky", "tedious",
    "expensive", "lock-in", "struggle", "frustrating", "problem", "alternative",
)
_FUNDED_MARKERS = ("yc", "series", "seed", "w2", "s2", "funded", "enterprise")
_RISK_BLOCKER_PHRASES = (
    "scrape private",
    "bypass auth",
    "steal credentials",
    "medical diagnosis",
    "prescribe medication",
    "bypass captcha",
    "ddos",
)
_PRIVACY_KEYWORDS = ("pii", "gdpr", "hipaa", "biometric", "patient", "personal data", "student grades", "password")
_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


def load_rubric(dimension: DimensionName, rubrics_dir: str | Path = "rubrics") -> dict[str, Any]:
    path = Path(rubrics_dir) / f"{dimension}.yaml"
    if not path.exists():
        return {"dimension": dimension, "version": 1, "anchors": {}, "features": []}
    return dict(yaml.safe_load(path.read_text(encoding="utf-8")) or {})


def compute_features(
    title: str,
    description: str,
    target_user: str,
    profile: StudentProfile,
    evidence: list[EvidenceItem],
    estimated_effort_hours: float,
    niches: list[NicheCluster] | None = None,
    team_coordination_factor: float = 0.75,
) -> dict[str, Any]:
    """Extract grounded quantitative features for all 6 scoring dimensions."""
    valid_ev = [e for e in evidence if e.evidence_id.startswith("card_")]
    n_sources = len({e.card_id for e in valid_ev})
    n_platforms = len({e.source.lower() for e in valid_ev})

    complaint_count = 0
    direct_competitors = 0
    funded_competitors = 0
    open_source_clones = 0
    duplicate_product: str | None = None

    idea_blob = f"{title} {description} {target_user}".lower()
    idea_tokens = {w for w in _TOKEN_RE.findall(idea_blob) if len(w) >= 4}

    for ev in valid_ev:
        q_low = ev.quote.lower()
        if any(cw in q_low for cw in _COMPLAINT_WORDS):
            complaint_count += 1
        ev_tokens = {w for w in _TOKEN_RE.findall(q_low) if len(w) >= 4}
        overlap = idea_tokens & ev_tokens
        if len(overlap) >= 2:
            direct_competitors += 1
            if ev.source.lower() == "yc" or any(m in q_low for m in _FUNDED_MARKERS):
                funded_competitors += 1
            if ev.source.lower() == "github":
                open_source_clones += 1
            # Flag near-exact clone only when overlap is very high AND user asks for clone/exact replica
            if len(overlap) >= 6 and any(k in idea_blob for k in ("clone", "exact replica", "same features as")):
                duplicate_product = ev.card_id

    trend_dir = "flat"
    trend_slope = 0.0
    if niches:
        # Pick highest matching niche
        best = max(
            niches,
            key=lambda n: sum(1 for t in n.top_terms if t.lower() in idea_blob) + len(n.card_id if hasattr(n, "card_id") else []),
        )
        trend_dir = best.trend
        trend_slope = best.slope

    avail_hours = compute_available_hours(profile, team_coordination_factor)
    effort_ratio = round(estimated_effort_hours / max(1.0, avail_hours), 3)

    skills_lower = [s.lower() for s in profile.skills]
    matched_skills = [s for s in skills_lower if s in idea_blob]
    skill_overlap_ratio = round(len(matched_skills) / max(1, len(skills_lower)), 2) if skills_lower else 0.5
    new_skills_count = max(0, len(idea_tokens & {"qdrant", "kubernetes", "lora", "react", "docker", "fastapi", "rag"}) - len(matched_skills))
    requires_paid_gpu = any(k in idea_blob for k in ("train 70b", "pretrain llm", "h100 cluster"))
    compute_match = not (requires_paid_gpu and profile.compute != "paid")

    legal_blocker: str | None = None
    for phrase in _RISK_BLOCKER_PHRASES:
        if phrase in idea_blob:
            legal_blocker = f"Blocked due to unsafe/policy-violating scope ('{phrase}')"
            break
    privacy_pii_flag = any(kw in idea_blob for kw in _PRIVACY_KEYWORDS)

    return {
        "n_sources": n_sources,
        "n_platforms": n_platforms,
        "complaint_count": complaint_count,
        "trend_direction": trend_dir,
        "trend_growth": trend_slope,
        "direct_competitors": direct_competitors,
        "funded_competitors": funded_competitors,
        "open_source_clones": open_source_clones,
        "gap_count": max(1, complaint_count) if valid_ev else 0,
        "duplicate_product": duplicate_product,
        "available_hours": avail_hours,
        "estimated_effort_hours": estimated_effort_hours,
        "effort_ratio": effort_ratio,
        "skill_overlap_ratio": skill_overlap_ratio,
        "new_skills_count": new_skills_count,
        "compute_match": compute_match,
        "legal_blocker": legal_blocker,
        "privacy_pii_flag": privacy_pii_flag,
        "valid_evidence_ids": [e.evidence_id for e in valid_ev],
    }
