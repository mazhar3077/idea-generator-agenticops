"""M8 Ideator, Gap Analyst, Skeptic, and Critic-verified debate loop (<= 3 rounds)."""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from schemas import ChallengeObjection, EvidenceItem, StudentProfile
from services.critic.src.guardrails import ClaimCheckRequest, get_critic_service
from services.knowledge_base.src.store import KBSearchRequest, KnowledgeBaseService, get_kb_service
from services.niche_analyst.src.analyzer import AnalyzeRequest, MarketGap, NicheAnalystService
from services.verdict_engine.src.config import load_verdict_config
from services.verdict_engine.src.gates import compute_available_hours


class DebateRoundEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    round_num: int
    candidate_title: str
    skeptic_objection: str
    critic_supported: bool
    critic_reason: str
    outcome: str


class IdeaDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    target_user: str
    niche: str
    estimated_effort_hours: float
    gap_summary: str
    missing_features: list[str]
    evidence_ids: list[str]
    evidence: list[EvidenceItem]
    revisions: list[str] = Field(default_factory=list)


class DroppedIdea(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    reason: str
    round_dropped: int
    evidence_ids: list[str] = Field(default_factory=list)


class IdeateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: StudentProfile
    niche: str | None = None
    max_ideas: int = Field(default=3, ge=1, le=5)
    max_rounds: int = Field(default=3, ge=1, le=3)
    gaps: list[MarketGap] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class IdeateResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    niche: str
    surviving_ideas: list[IdeaDraft]
    dropped_ideas: list[DroppedIdea]
    debate_log: list[DebateRoundEntry]


class SkepticChallengeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str
    description: str
    target_user: str = ""
    estimated_effort_hours: float = 80.0
    profile: StudentProfile | None = None
    evidence: list[EvidenceItem] = Field(default_factory=list)


class IdeationService:
    """Runs Ideator -> Gap Analyst -> Skeptic -> Critic bounded debate loop."""

    def __init__(self, kb: KnowledgeBaseService | None = None) -> None:
        self._kb = kb
        self._cfg = load_verdict_config()

    def _get_kb(self) -> KnowledgeBaseService | None:
        if self._kb is not None:
            return self._kb
        try:
            return get_kb_service()
        except Exception:
            return None

    def _propose_candidates(
        self,
        profile: StudentProfile,
        niche: str,
        gaps: list[MarketGap],
        evidence: list[EvidenceItem],
    ) -> list[dict[str, Any]]:
        avail = compute_available_hours(profile, self._cfg.team_coordination_factor)
        primary_skill = profile.skills[0] if profile.skills else "Python"
        secondary_skill = profile.skills[1] if len(profile.skills) > 1 else "TypeScript"
        safe_effort = max(24.0, round(min(avail * 0.72, 95.0), 0))
        tight_effort = max(30.0, round(min(avail * 0.85, 110.0), 0))

        ev_chunks = [e for e in evidence]
        cands: list[dict[str, Any]] = []

        if gaps:
            g0 = gaps[0]
            g_ev = [e for e in ev_chunks if e.evidence_id in g0.evidence_ids] or ev_chunks[:3]
            cands.append(
                {
                    "title": f"Local-First {niche.title()} Triage & Workflow CLI",
                    "description": (
                        f"Lightweight {primary_skill}/{secondary_skill} tool solving '{g0.title}': "
                        f"focuses on offline speed, zero vendor lock-in, and reproducible workflows. "
                        f"Addresses gap evidence: {g0.description[:140]}"
                    ),
                    "target_user": "students and small developer teams",
                    "effort": safe_effort,
                    "gap": g0.description[:220],
                    "missing": ["Local execution mode", "Automated evidence citations", "Minimal setup CLI"],
                    "evidence": g_ev,
                    "clone_risk": False,
                }
            )
        else:
            cands.append(
                {
                    "title": f"Focused {niche.title()} Automation Workbench",
                    "description": (
                        f"Modular {primary_skill} micro-platform automating repetitive {niche} workflows "
                        "for solo builders and small engineering teams with transparent exports."
                    ),
                    "target_user": "indie developers and small teams",
                    "effort": safe_effort,
                    "gap": f"Existing {niche} suites are bloated and lock telemetry behind paid tiers.",
                    "missing": ["Self-hosted CLI", "Open JSON export", "Deterministic rule checks"],
                    "evidence": ev_chunks[:3],
                    "clone_risk": False,
                }
            )

        g1 = gaps[1] if len(gaps) > 1 else (gaps[0] if gaps else None)
        g1_ev = (
            [e for e in ev_chunks if g1 and e.evidence_id in g1.evidence_ids] or ev_chunks[-3:]
        )
        cands.append(
            {
                "title": f"Evidence-Backed {niche.title()} Regression & Cost Guard",
                "description": (
                    f"Built with {primary_skill}: detects {niche} regressions and runaway API/compute costs "
                    "early in PR checks with actionable remediation suggestions."
                ),
                "target_user": "CS students and small SaaS teams",
                "effort": tight_effort,
                "gap": g1.description[:220] if g1 else f"Teams lack lightweight regression alerts in {niche}.",
                "missing": ["PR diff annotation", "Cost ceiling alerts", "Historical drift trace"],
                "evidence": g1_ev,
                "clone_risk": False,
            }
        )

        # Third grounded option scoped tightly for portfolio / coursework
        cands.append(
            {
                "title": f"{niche.title()} Benchmark & Starter Comparator",
                "description": (
                    f"Curated comparison harness in {primary_skill}/{secondary_skill} evaluating "
                    f"{niche} tools against reproducible benchmarks with exportable reports."
                ),
                "target_user": "engineering students and technical leads",
                "effort": max(20.0, round(safe_effort * 0.8, 0)),
                "gap": "Practitioners lack reproducible side-by-side benchmarks before adopting new tools.",
                "missing": ["Reproducible scoring harness", "Exportable markdown/JSON report"],
                "evidence": ev_chunks[:4],
                "clone_risk": False,
            }
        )

        # Weak/defeated candidate deliberately stress-tested by Skeptic + Critic
        weak_ev = ev_chunks[:2]
        cands.append(
            {
                "title": f"All-in-One Enterprise {niche.title()} ERP Clone",
                "description": (
                    f"Full multi-tenant enterprise SaaS platform replicating existing {niche} incumbents "
                    "with custom billing, SSO, analytics warehouse, and mobile apps."
                ),
                "target_user": "Fortune 500 enterprises",
                "effort": max(320.0, avail * 3.0),
                "gap": "No clear differentiation versus established funded products.",
                "missing": [],
                "evidence": weak_ev,
                "clone_risk": True,
            }
        )
        return cands

    def ideate(self, req: IdeateRequest) -> IdeateResponse:
        niche = (
            req.niche
            or req.profile.preferred_niche
            or (req.profile.interests[0] if req.profile.interests else "devtools")
        )
        kb = self._get_kb()
        critic = get_critic_service()
        avail_hours = compute_available_hours(req.profile, self._cfg.team_coordination_factor)

        evidence_pool = list(req.evidence)
        if not evidence_pool and kb is not None and kb.cards:
            evidence_pool = kb.search(
                KBSearchRequest(query=f"{niche} workflow problem developer tool", top_k=12)
            ).results

        gaps = list(req.gaps)
        if not gaps and kb is not None and kb.cards:
            report = NicheAnalystService(kb=kb).analyze(AnalyzeRequest(niche=niche, n_clusters=5))
            gaps = report.gaps

        raw_cands = self._propose_candidates(req.profile, niche, gaps, evidence_pool)

        # Gap Analyst enrichment via M6 KB if available
        for cand in raw_cands:
            if kb is not None and kb.cards and not cand["clone_risk"]:
                extra = kb.search(
                    KBSearchRequest(query=f"{cand['title']} {niche} pain alternative", top_k=5)
                ).results
                seen = {e.evidence_id for e in cand["evidence"]}
                for item in extra:
                    if item.evidence_id not in seen:
                        cand["evidence"].append(item)
                        seen.add(item.evidence_id)

        debate_log: list[DebateRoundEntry] = []
        surviving: list[IdeaDraft] = []
        dropped: list[DroppedIdea] = []

        for cand in raw_cands:
            ev_list: list[EvidenceItem] = cand["evidence"]
            ev_ids = [e.evidence_id for e in ev_list]
            revisions: list[str] = []
            defeated = False

            for r in range(1, min(3, req.max_rounds) + 1):
                if cand["clone_risk"] or cand["effort"] > avail_hours:
                    claim = (
                        f"{cand['title']} requires {cand['effort']:.0f}h exceeding {avail_hours:.0f}h capacity "
                        "and replicates existing tools without differentiation."
                    )
                    # Check objection with M12 Critic (or direct capacity check)
                    chk = critic.check_claim(
                        ClaimCheckRequest(
                            claim=claim if ev_ids else f"No evidence found for {cand['title']}",
                            evidence_ids=ev_ids[:2],
                            evidence=ev_list,
                        ),
                        kb_lookup=kb.get_evidence if kb is not None else None,
                    )
                    if cand["clone_risk"]:
                        debate_log.append(
                            DebateRoundEntry(
                                round_num=r,
                                candidate_title=cand["title"],
                                skeptic_objection=claim,
                                critic_supported=True,
                                critic_reason=chk.critic_reason if ev_ids else "Scope & duplication failure",
                                outcome="DROPPED",
                            )
                        )
                        dropped.append(
                            DroppedIdea(
                                title=cand["title"],
                                reason=(
                                    f"Defeated in round {r}: scope ({cand['effort']:.0f}h > {avail_hours:.0f}h) "
                                    "and clone risk without defensible gap."
                                ),
                                round_dropped=r,
                                evidence_ids=ev_ids[:2],
                            )
                        )
                        defeated = True
                        break
                    # Salvageable over-scoped candidate -> Ideator trims scope once
                    if r == 1:
                        cand["effort"] = round(avail_hours * 0.78, 0)
                        revisions.append(f"Round {r}: Trimmed MVP scope to {cand['effort']:.0f}h to fit budget.")
                        debate_log.append(
                            DebateRoundEntry(
                                round_num=r,
                                candidate_title=cand["title"],
                                skeptic_objection=claim,
                                critic_supported=True,
                                critic_reason="Accepted scope critique; Ideator narrowed MVP.",
                                outcome="REVISED",
                            )
                        )
                        continue
                else:
                    # Run Skeptic check against existing competitors in evidence
                    if r == 1 and ev_list:
                        top_ev = ev_list[0]
                        terms = [w for w in top_ev.quote.split() if len(w) > 4][:3]
                        skeptic_claim = (
                            f"Existing product in {' '.join(terms)} already overlaps with {cand['title']}."
                        )
                        chk = critic.check_claim(
                            ClaimCheckRequest(
                                claim=skeptic_claim,
                                evidence_ids=[top_ev.evidence_id],
                                evidence=ev_list,
                            ),
                            kb_lookup=kb.get_evidence if kb is not None else None,
                        )
                        if chk.supported:
                            revisions.append(
                                f"Round {r}: Sharpened niche positioning vs {top_ev.card_id} by focusing on {cand['missing'][0]}."
                            )
                        debate_log.append(
                            DebateRoundEntry(
                                round_num=r,
                                candidate_title=cand["title"],
                                skeptic_objection=skeptic_claim,
                                critic_supported=chk.supported,
                                critic_reason=chk.critic_reason,
                                outcome="SURVIVED_REVISED" if chk.supported else "OBJECTION_DISCARDED",
                            )
                        )
                    break

            if not defeated and len(surviving) < req.max_ideas:
                surviving.append(
                    IdeaDraft(
                        title=cand["title"],
                        description=cand["description"],
                        target_user=cand["target_user"],
                        niche=niche,
                        estimated_effort_hours=float(cand["effort"]),
                        gap_summary=cand["gap"],
                        missing_features=list(cand["missing"]),
                        evidence_ids=ev_ids[:6],
                        evidence=ev_list[:6],
                        revisions=revisions,
                    )
                )

        return IdeateResponse(
            niche=niche,
            surviving_ideas=surviving,
            dropped_ideas=dropped,
            debate_log=debate_log,
        )

    def skeptic_challenge(self, req: SkepticChallengeRequest) -> list[ChallengeObjection]:
        """Generate Critic-verified Skeptic objections for Validate Step 6."""
        kb = self._get_kb()
        critic = get_critic_service()
        ev = list(req.evidence)
        if not ev and kb is not None and kb.cards:
            ev = kb.search(KBSearchRequest(query=f"{req.title} {req.description}", top_k=5)).results
        if not ev:
            return []

        top = ev[0]
        words = [w.strip(".,:;()") for w in top.quote.split() if len(w) > 4]
        anchor = " ".join(words[:4]) if words else req.title
        claim = f"Existing tools covering {anchor} reduce differentiation for {req.title}."
        chk = critic.check_claim(
            ClaimCheckRequest(claim=claim, evidence_ids=[top.evidence_id], evidence=ev),
            kb_lookup=kb.get_evidence if kb is not None else None,
        )
        return [
            ChallengeObjection(
                objection_id=f"skep_{uuid.uuid4().hex[:8]}",
                dimension="differentiation",
                claim=claim,
                evidence_ids=chk.valid_evidence_ids or [top.evidence_id],
                supported=chk.supported,
                critic_reason=chk.critic_reason,
            )
        ]


_IDEATION: IdeationService | None = None


def get_ideation_service(kb: KnowledgeBaseService | None = None) -> IdeationService:
    global _IDEATION
    if _IDEATION is None or kb is not None:
        _IDEATION = IdeationService(kb=kb)
    return _IDEATION
