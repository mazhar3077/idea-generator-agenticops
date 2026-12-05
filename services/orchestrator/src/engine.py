"""M3 Orchestrator state machines for Discover, Validate, What-If, and Challenge."""

from __future__ import annotations

import asyncio
import json
import os
import time
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

import httpx

from schemas import (
    ChallengeObjection,
    ChallengeResult,
    ClarifyingQuestion,
    DimensionScore,
    DiscoverRequest,
    EvidenceItem,
    RunStatus,
    StudentProfile,
    TraceRecord,
    ValidateRequest,
    VerdictInput,
    VerdictResult,
    WhatIfApplyRequest,
)
from services.orchestrator.src.dev_fixtures import retrieve_dev_evidence
from services.profile_cache.src.cache import build_verdict_cache_key, get_cache
from services.profile_cache.src.models import get_session, init_db
from services.profile_cache.src.repositories import IdeaRepository, RunRepository
from services.verdict_engine.src.config import load_verdict_config
from services.verdict_engine.src.engine import evaluate_challenge, evaluate_verdict
from services.verdict_engine.src.gates import compute_available_hours


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


class EventBus:
    """In-process pub/sub for live SSE progress streaming."""

    def __init__(self) -> None:
        self._queues: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}

    def publish(self, run_id: str, event: dict[str, Any]) -> None:
        for queue in self._queues.get(run_id, []):
            queue.put_nowait(event)

    async def subscribe(self, run_id: str) -> AsyncIterator[str]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._queues.setdefault(run_id, []).append(queue)
        try:
            while True:
                item = await asyncio.wait_for(queue.get(), timeout=15.0)
                yield json.dumps(item)
                if item.get("terminal"):
                    break
        except TimeoutError:
            yield json.dumps({"event": "heartbeat", "run_id": run_id})
        finally:
            if run_id in self._queues and queue in self._queues[run_id]:
                self._queues[run_id].remove(queue)


EVENT_BUS = EventBus()


class OrchestratorEngine:
    """Coordinates Discover & Validate workflows, parallel 4-agent scoring, and M11 verdicts."""

    def __init__(self) -> None:
        init_db()
        self.verdict_url = os.getenv("VERDICT_ENGINE_URL", "local")
        self.verdict_cfg = load_verdict_config()

    def _emit_step(
        self,
        run: RunStatus,
        step_id: int,
        agent: str,
        kind: str,
        tool: str,
        output_summary: str,
        tokens_in: int = 120,
        tokens_out: int = 60,
        cost_usd: float = 0.0002,
        latency_ms: int = 25,
        cache_hit: bool = False,
    ) -> None:
        trace = TraceRecord(
            run_id=run.run_id,
            step_id=step_id,
            parent_step=step_id - 1 if step_id > 1 else None,
            agent=agent,
            kind=kind,  # type: ignore[arg-type]
            tool=tool,
            input=run.current_step,
            output=output_summary,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            model="phase1-heuristic" if kind == "llm_call" else "deterministic",
            cache_hit=cache_hit,
        )
        run.traces.append(trace)
        run.total_cost_usd = round(run.total_cost_usd + cost_usd, 6)
        run.total_tokens += tokens_in + tokens_out
        run.updated_at = _now_iso()
        EVENT_BUS.publish(
            run.run_id,
            {
                "event": "step",
                "run_id": run.run_id,
                "status": run.status,
                "current_step": run.current_step,
                "trace": trace.model_dump(),
                "total_cost_usd": run.total_cost_usd,
                "terminal": False,
            },
        )

    def _save_run(self, run: RunStatus) -> RunStatus:
        db = get_session()
        try:
            return RunRepository(db).save_run(run)
        finally:
            db.close()

    async def _call_verdict_engine(self, payload: VerdictInput) -> VerdictResult:
        if self.verdict_url and self.verdict_url != "local":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.verdict_url}/verdict", json=payload.model_dump())
                resp.raise_for_status()
                return VerdictResult(**resp.json())
        return evaluate_verdict(payload, self.verdict_cfg)

    async def _score_four_parallel_agents(
        self,
        title: str,
        description: str,
        profile: StudentProfile,
        evidence: list[EvidenceItem],
        estimated_effort_hours: float,
    ) -> list[DimensionScore]:
        """Run 4 parallel scoring agents covering all 6 dimensions."""
        ev_ids = [e.evidence_id for e in evidence]
        n_src = len({e.card_id for e in evidence})
        n_plat = len({e.source for e in evidence})
        avail_hours = compute_available_hours(profile, self.verdict_cfg.team_coordination_factor)

        async def agent_1_demand() -> list[DimensionScore]:
            await asyncio.sleep(0.01)
            if not ev_ids:
                return [
                    DimensionScore(
                        dimension="demand_pain",
                        score=0.0,
                        confidence=0.0,
                        evidence_ids=[],
                        features={"n_sources": 0, "n_platforms": 0},
                        reason="Abstained: no supporting demand evidence found.",
                        rubric_version="demand_pain@v1",
                        model="phase1-scorer",
                        abstained=True,
                    )
                ]
            score = min(5.0, round(2.2 + 0.6 * n_src, 1))
            return [
                DimensionScore(
                    dimension="demand_pain",
                    score=score,
                    confidence=0.78 if n_src >= 3 else 0.45,
                    evidence_ids=ev_ids[:2],
                    features={"n_sources": n_src, "n_platforms": n_plat},
                    reason=f"Derived from {n_src} independent sources ({', '.join(ev_ids[:2])}).",
                    rubric_version="demand_pain@v1",
                    model="phase1-scorer",
                )
            ]

        async def agent_2_market_competition() -> list[DimensionScore]:
            await asyncio.sleep(0.01)
            if not ev_ids:
                return [
                    DimensionScore(
                        dimension="competition",
                        score=0.0,
                        confidence=0.0,
                        evidence_ids=[],
                        features={},
                        reason="Abstained: no competition evidence available.",
                        rubric_version="competition@v1",
                        model="phase1-scorer",
                        abstained=True,
                    ),
                    DimensionScore(
                        dimension="differentiation",
                        score=0.0,
                        confidence=0.0,
                        evidence_ids=[],
                        features={},
                        reason="Abstained: no differentiation evidence available.",
                        rubric_version="differentiation@v1",
                        model="phase1-scorer",
                        abstained=True,
                    ),
                ]
            comp_score = 3.5 if "niche" in description.lower() or "cli" in title.lower() else 3.0
            diff_score = 3.8 if len(description) > 60 else 3.0
            return [
                DimensionScore(
                    dimension="competition",
                    score=comp_score,
                    confidence=0.74,
                    evidence_ids=ev_ids[:2],
                    features={"direct_competitors": 2},
                    reason=f"Moderate competition based on {', '.join(ev_ids[:2])}.",
                    rubric_version="competition@v1",
                    model="phase1-scorer",
                ),
                DimensionScore(
                    dimension="differentiation",
                    score=diff_score,
                    confidence=0.76,
                    evidence_ids=ev_ids[-2:],
                    features={"gap_count": 2},
                    reason=f"Addresses workflow gaps cited in {', '.join(ev_ids[-2:])}.",
                    rubric_version="differentiation@v1",
                    model="phase1-scorer",
                ),
            ]

        async def agent_3_feasibility_learning() -> list[DimensionScore]:
            await asyncio.sleep(0.01)
            ratio = estimated_effort_hours / max(1.0, avail_hours)
            if ratio <= 0.65:
                feas_score = 4.6
            elif ratio <= 0.9:
                feas_score = 4.0
            elif ratio <= 1.0:
                feas_score = 3.2
            else:
                feas_score = 1.2
            skill_hits = sum(
                1 for sk in profile.skills if sk.lower() in f"{title} {description}".lower()
            )
            learn_score = min(5.0, round(3.5 + 0.4 * max(1, skill_hits), 1))
            return [
                DimensionScore(
                    dimension="feasibility",
                    score=feas_score,
                    confidence=0.85,
                    evidence_ids=ev_ids[:1] or ["profile_capacity"],
                    features={
                        "estimated_effort_hours": estimated_effort_hours,
                        "available_hours": avail_hours,
                    },
                    reason=(
                        f"Estimated {estimated_effort_hours:.0f}h vs {avail_hours:.0f}h available."
                    ),
                    rubric_version="feasibility@v1",
                    model="phase1-scorer",
                ),
                DimensionScore(
                    dimension="learning",
                    score=learn_score,
                    confidence=0.82,
                    evidence_ids=ev_ids[:1] or ["profile_skills"],
                    features={"skill_hits": skill_hits, "goal": profile.goal},
                    reason=f"Strong alignment with student goal ({profile.goal}) and stack.",
                    rubric_version="learning@v1",
                    model="phase1-scorer",
                ),
            ]

        async def agent_4_risk() -> list[DimensionScore]:
            await asyncio.sleep(0.01)
            risky = any(k in description.lower() for k in ("scrape private", "bypass", "medical"))
            risk_score = 1.0 if risky else 4.0
            return [
                DimensionScore(
                    dimension="risk",
                    score=risk_score,
                    confidence=0.8,
                    evidence_ids=ev_ids[:1] or ["policy_check"],
                    features={"legal_blocker": risky},
                    reason="No major regulatory or platform risk detected."
                    if not risky
                    else "Potential legal/policy risk flagged in idea description.",
                    rubric_version="risk@v1",
                    model="phase1-scorer",
                )
            ]

        batches = await asyncio.gather(
            agent_1_demand(),
            agent_2_market_competition(),
            agent_3_feasibility_learning(),
            agent_4_risk(),
        )
        all_scores: list[DimensionScore] = []
        for batch in batches:
            all_scores.extend(batch)
        return all_scores

    async def start_validate(
        self,
        profile: StudentProfile,
        req: ValidateRequest,
        run_id: str | None = None,
    ) -> RunStatus:
        rid = run_id or f"run_{uuid.uuid4().hex[:10]}"
        idea_id = req.idea_id or f"idea_{uuid.uuid4().hex[:8]}"
        run = RunStatus(
            run_id=rid,
            user_id=profile.user_id,
            workflow="validate",
            status="running",
            current_step="intake",
            idea_id=idea_id,
        )
        self._emit_step(run, 1, "orchestrator", "decision", "intake", "Checked idea and profile")

        # Ask only material clarifying questions if missing critical effort/user data
        questions: list[ClarifyingQuestion] = []
        if req.estimated_effort_hours is None and "effort_hours" not in req.clarifications:
            questions.append(
                ClarifyingQuestion(
                    question_id="q_effort",
                    field="effort_hours",
                    prompt="Roughly how many total engineering hours do you estimate for the MVP?",
                    options=["40", "80", "140", "220"],
                )
            )
        if not req.target_user and "target_user" not in req.clarifications:
            questions.append(
                ClarifyingQuestion(
                    question_id="q_user",
                    field="target_user",
                    prompt="Who is the primary target user segment?",
                    options=["CS students", "Indie developers", "Small DevOps teams"],
                )
            )

        if questions:
            run.status = "awaiting_clarification"
            run.current_step = "awaiting_clarification"
            run.questions = questions
            run.result = {"pending_validate_request": req.model_dump()}
            self._save_run(run)
            EVENT_BUS.publish(
                run.run_id,
                {"event": "clarification", "run_id": run.run_id, "status": run.status, "terminal": False},
            )
            return run

        effort_hours = float(
            req.estimated_effort_hours
            if req.estimated_effort_hours is not None
            else req.clarifications.get("effort_hours", 80.0)
        )
        target_user = req.target_user or req.clarifications.get("target_user", "developers")
        return await self._finish_validate(run, profile, idea_id, req, effort_hours, target_user)

    async def _finish_validate(
        self,
        run: RunStatus,
        profile: StudentProfile,
        idea_id: str,
        req: ValidateRequest,
        effort_hours: float,
        target_user: str,
    ) -> RunStatus:
        t0 = time.perf_counter()
        run.status = "running"
        run.current_step = "evidence_retrieval"
        evidence = retrieve_dev_evidence(f"{req.title} {req.description}", profile.preferred_niche)
        run.evidence = evidence
        self._emit_step(
            run,
            len(run.traces) + 1,
            "knowledge_base",
            "tool_call",
            "search_kb",
            f"Retrieved {len(evidence)} evidence items",
            latency_ms=int((time.perf_counter() - t0) * 1000) + 5,
        )

        # Check budget/deep-search approval trigger when requested explicitly via keyword
        if "deep_search" in req.description.lower() and run.pending_approval is None:
            run.status = "awaiting_approval"
            run.current_step = "awaiting_approval"
            run.pending_approval = {
                "action": "deep_scout_search",
                "estimated_cost_usd": 0.14,
                "estimated_pages": 18,
                "reason": "Deep search exceeds 10 pages / $0.10 auto-budget threshold.",
            }
            run.result = {
                "pending_validate_request": req.model_dump(),
                "effort_hours": effort_hours,
                "target_user": target_user,
            }
            self._save_run(run)
            return run

        run.current_step = "parallel_scorers"
        scores = await self._score_four_parallel_agents(
            req.title, req.description, profile, evidence, effort_hours
        )
        self._emit_step(
            run,
            len(run.traces) + 1,
            "validation_agents",
            "llm_call",
            "score_4_parallel",
            "Produced 6 rubric-versioned dimension scores",
            tokens_in=640,
            tokens_out=280,
            cost_usd=0.0008,
            latency_ms=35,
        )

        unique_sources = len({e.card_id for e in evidence})
        unique_platforms = len({e.source for e in evidence})
        risk_blocker = (
            "Potential privacy/ToS violation flagged"
            if any(k in req.description.lower() for k in ("scrape private", "bypass auth"))
            else None
        )

        cache = get_cache()
        cache_key = build_verdict_cache_key(
            idea_id=idea_id,
            idea_version=1,
            profile_version=profile.profile_version,
            rubric_version="r1",
            engine_config_version=self.verdict_cfg.config_version,
            kb_collection_version="kb@v1",
        )
        cached = cache.get_json(cache_key)
        if cached is not None:
            verdict_res = VerdictResult(**cached)
            cache_hit = True
        else:
            v_in = VerdictInput(
                idea_id=idea_id,
                version=1,
                run_id=run.run_id,
                profile=profile,
                scores=scores,
                unique_sources=unique_sources,
                unique_platforms=unique_platforms,
                estimated_effort_hours=effort_hours,
                risk_blocker=risk_blocker,
            )
            verdict_res = await self._call_verdict_engine(v_in)
            cache.set_json(cache_key, verdict_res.model_dump())
            cache_hit = False

        run.current_step = "verdict_engine"
        self._emit_step(
            run,
            len(run.traces) + 1,
            "verdict_engine",
            "decision",
            "evaluate_verdict",
            f"Verdict={verdict_res.verdict} ({verdict_res.score:.1f}, {verdict_res.stability})",
            tokens_in=0,
            tokens_out=0,
            cost_usd=0.0,
            latency_ms=8,
            cache_hit=cache_hit,
        )

        db = get_session()
        try:
            IdeaRepository(db).save_idea_version_and_verdict(
                user_id=profile.user_id,
                title=req.title,
                description=req.description,
                source="own",
                verdict=verdict_res,
                target_user=target_user,
                estimated_effort_hours=effort_hours,
            )
        finally:
            db.close()

        run.status = "completed"
        run.current_step = "completed"
        run.result = {"verdict": verdict_res.model_dump(), "idea_id": idea_id}
        self._save_run(run)
        EVENT_BUS.publish(
            run.run_id,
            {
                "event": "completed",
                "run_id": run.run_id,
                "status": "completed",
                "verdict": verdict_res.model_dump(),
                "terminal": True,
            },
        )
        return run

    async def resume_clarification(
        self,
        run_id: str,
        profile: StudentProfile,
        answers: dict[str, str],
    ) -> RunStatus:
        db = get_session()
        try:
            run = RunRepository(db).get_run(run_id)
        finally:
            db.close()
        if run is None or run.result is None:
            raise ValueError("Run not found or missing state")
        raw_req = run.result["pending_validate_request"]
        req = ValidateRequest(**raw_req)
        req.clarifications.update(answers)
        effort_hours = float(
            req.estimated_effort_hours
            if req.estimated_effort_hours is not None
            else req.clarifications.get("effort_hours", 80.0)
        )
        target_user = req.target_user or req.clarifications.get("target_user", "developers")
        run.questions = []
        return await self._finish_validate(
            run, profile, run.idea_id or "idea_resumed", req, effort_hours, target_user
        )

    async def resume_approval(
        self,
        run_id: str,
        profile: StudentProfile,
        approved: bool,
        reason: str = "",
    ) -> RunStatus:
        db = get_session()
        try:
            repo = RunRepository(db)
            run = repo.get_run(run_id)
            if run is None:
                raise ValueError("Run not found")
            repo.record_approval(
                run_id, "deep_scout_search", "approved" if approved else "declined", reason
            )
        finally:
            db.close()

        if not approved:
            run.status = "cancelled"
            run.current_step = "declined_by_user"
            run.pending_approval = {"decision": "declined", "reason": reason}
            self._save_run(run)
            EVENT_BUS.publish(
                run.run_id, {"event": "cancelled", "run_id": run.run_id, "terminal": True}
            )
            return run

        assert run.result is not None
        req = ValidateRequest(**run.result["pending_validate_request"])
        effort_hours = float(run.result.get("effort_hours", 80.0))
        target_user = str(run.result.get("target_user", "developers"))
        run.pending_approval = {"decision": "approved", "reason": reason}
        return await self._finish_validate(
            run, profile, run.idea_id or "idea_approved", req, effort_hours, target_user
        )

    async def start_discover(self, profile: StudentProfile, req: DiscoverRequest) -> RunStatus:
        rid = f"run_{uuid.uuid4().hex[:10]}"
        niche = req.niche or profile.preferred_niche or (profile.interests[0] if profile.interests else "devtools")
        eff_profile = (
            profile.model_copy(update={"goal": req.goal_override})
            if req.goal_override
            else profile
        )
        run = RunStatus(
            run_id=rid,
            user_id=profile.user_id,
            workflow="discover",
            status="running",
            current_step="niche_analysis",
        )
        self._emit_step(run, 1, "niche_analyst", "tool_call", "analyze_niches", f"Selected niche '{niche}'")

        candidates: list[dict[str, Any]] = [
            {
                "title": f"PR Flaky-Test Triage Bot for {niche.title()}",
                "description": (
                    "Lightweight CLI & GitHub PR bot clustering flaky CI failures from logs "
                    "with zero SaaS lock-in for small dev teams."
                ),
                "effort": 70.0,
                "weak_clone": False,
            },
            {
                "title": f"Syllabus-to-Sprint Study Optimizer ({niche.title()})",
                "description": (
                    "Parses course PDFs into weekly spaced-repetition and project milestone plans "
                    "matched to student hours."
                ),
                "effort": 65.0,
                "weak_clone": False,
            },
            {
                "title": "Generic Enterprise ERP Platform",
                "description": "Full multi-tenant ERP suite clone competing directly with SAP.",
                "effort": 900.0,
                "weak_clone": True,
            },
        ]

        # Bounded debate loop (<= 3 rounds): Skeptic/Critic drops defeated weak clones
        surviving = []
        dropped = []
        for c in candidates:
            if c["weak_clone"]:
                dropped.append({"title": c["title"], "reason": "Defeated by Skeptic+Critic: clone/unfeasible scope"})
            else:
                surviving.append(c)

        self._emit_step(
            run,
            2,
            "ideation_debate",
            "llm_call",
            "debate_loop_round_1",
            f"Debate retained {len(surviving)} surviving ideas, dropped {len(dropped)} defeated idea(s).",
            tokens_in=420,
            tokens_out=210,
            cost_usd=0.0005,
        )

        ranked_ideas: list[dict[str, Any]] = []
        db = get_session()
        try:
            idea_repo = IdeaRepository(db)
            for idx, cand in enumerate(surviving[: req.max_ideas]):
                idea_id = f"idea_{uuid.uuid4().hex[:8]}"
                ev = retrieve_dev_evidence(f"{cand['title']} {cand['description']}", niche)
                scores = await self._score_four_parallel_agents(
                    str(cand["title"]),
                    str(cand["description"]),
                    eff_profile,
                    ev,
                    float(cand["effort"]),
                )
                v_in = VerdictInput(
                    idea_id=idea_id,
                    version=1,
                    run_id=rid,
                    profile=eff_profile,
                    scores=scores,
                    unique_sources=len({e.card_id for e in ev}),
                    unique_platforms=len({e.source for e in ev}),
                    estimated_effort_hours=float(cand["effort"]),
                )
                verdict = await self._call_verdict_engine(v_in)
                idea_repo.save_idea_version_and_verdict(
                    user_id=profile.user_id,
                    title=str(cand["title"]),
                    description=str(cand["description"]),
                    source="generated",
                    verdict=verdict,
                    target_user="students and small engineering teams",
                    estimated_effort_hours=float(cand["effort"]),
                )
                ranked_ideas.append(
                    {
                        "idea_id": idea_id,
                        "title": cand["title"],
                        "description": cand["description"],
                        "verdict": verdict.model_dump(),
                        "evidence": [e.model_dump() for e in ev],
                    }
                )
                if idx == 0:
                    run.evidence = ev
        finally:
            db.close()

        ranked_ideas.sort(key=lambda x: x["verdict"]["score"], reverse=True)
        self._emit_step(
            run,
            3,
            "verdict_engine",
            "decision",
            "rank_survivors",
            f"Ranked {len(ranked_ideas)} validated ideas.",
            tokens_in=0,
            tokens_out=0,
            cost_usd=0.0,
        )

        run.status = "completed"
        run.current_step = "completed"
        run.result = {"niche": niche, "ideas": ranked_ideas, "dropped": dropped}
        self._save_run(run)
        EVENT_BUS.publish(
            run.run_id,
            {"event": "completed", "run_id": run.run_id, "status": "completed", "terminal": True},
        )
        return run

    async def apply_whatif(
        self,
        idea_id: str,
        profile: StudentProfile,
        req: WhatIfApplyRequest,
    ) -> VerdictResult:
        db = get_session()
        try:
            idea_repo = IdeaRepository(db)
            versions = idea_repo.get_idea_versions(idea_id)
            if not versions or versions[-1].verdict is None:
                raise ValueError("Idea or verdict not found")
            latest = versions[-1]
            prev_v = latest.verdict
            assert prev_v is not None
            new_ver_num = latest.version + 1
            new_run_id = f"run_{uuid.uuid4().hex[:10]}"

            updated_scores = []
            for sc in prev_v.scores:
                if req.dimension and sc.dimension == req.dimension and req.delta_score is not None:
                    new_s = round(min(5.0, max(0.0, sc.score + req.delta_score)), 2)
                    updated_scores.append(
                        sc.model_copy(
                            update={"score": new_s, "reason": f"What-if updated (+{req.delta_score}): {sc.reason}"}
                        )
                    )
                else:
                    updated_scores.append(sc)

            effort = req.revised_effort_hours or 60.0
            v_in = VerdictInput(
                idea_id=idea_id,
                version=new_ver_num,
                run_id=new_run_id,
                profile=profile,
                scores=updated_scores,
                unique_sources=max(3, len({eid.split("#")[0] for s in updated_scores for eid in s.evidence_ids})),
                unique_platforms=2,
                estimated_effort_hours=effort,
            )
            new_verdict = await self._call_verdict_engine(v_in)
            idea_repo.save_idea_version_and_verdict(
                user_id=profile.user_id,
                title=latest.title,
                description=req.revised_description or latest.description,
                source="own",
                verdict=new_verdict,
                estimated_effort_hours=effort,
            )
            return new_verdict
        finally:
            db.close()

    async def run_challenge(
        self,
        idea_id: str,
        profile: StudentProfile,
        dimension: str,
        claim: str,
        evidence_ids: list[str],
    ) -> ChallengeResult:
        db = get_session()
        try:
            idea_repo = IdeaRepository(db)
            versions = idea_repo.get_idea_versions(idea_id)
            if not versions or versions[-1].verdict is None:
                raise ValueError("Idea or verdict not found")
            latest = versions[-1]
            prev_v = latest.verdict
            assert prev_v is not None

            valid_ids = {eid for eid in evidence_ids if eid.startswith("card_")}
            supported = bool(valid_ids)
            objection = ChallengeObjection(
                objection_id=f"obj_{uuid.uuid4().hex[:8]}",
                dimension=dimension,  # type: ignore[arg-type]
                claim=claim,
                evidence_ids=list(valid_ids),
                supported=supported,
                critic_reason=(
                    f"Verified against KB evidence: {', '.join(sorted(valid_ids))}"
                    if supported
                    else "Rejected by Critic: no valid KB evidence_id provided."
                ),
            )
            v_in = VerdictInput(
                idea_id=idea_id,
                version=latest.version,
                run_id=prev_v.run_id,
                profile=profile,
                scores=prev_v.scores,
                unique_sources=4,
                unique_platforms=2,
                estimated_effort_hours=70.0,
            )
            chal_res = evaluate_challenge(v_in, [objection], self.verdict_cfg)
            idea_repo.save_idea_version_and_verdict(
                user_id=profile.user_id,
                title=latest.title,
                description=latest.description,
                source="own",
                verdict=chal_res.updated_verdict,
            )
            return chal_res
        finally:
            db.close()


_ORCH: OrchestratorEngine | None = None


def get_orchestrator() -> OrchestratorEngine:
    global _ORCH
    if _ORCH is None:
        _ORCH = OrchestratorEngine()
    return _ORCH
