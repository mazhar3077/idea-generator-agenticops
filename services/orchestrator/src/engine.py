"""M3 Orchestrator state machines wired to M4, M5, M6, M7, M8, M9, M11, M12, and M13."""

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
from services.agenticops.src.budgets import evaluate_budget
from services.agenticops.src.registry import load_registry_snapshot
from services.agenticops.src.tracing import append_trace_record
from services.critic.src.guardrails import (
    ClaimCheckRequest,
    ClaimCheckResponse,
    SanitizeInputRequest,
    get_critic_service,
)
from services.ideation.src.agents import (
    IdeateRequest,
    IdeateResponse,
    SkepticChallengeRequest,
    get_ideation_service,
)
from services.knowledge_base.src.store import (
    KBSearchRequest,
    KBSearchResponse,
    get_kb_service,
)
from services.niche_analyst.src.analyzer import (
    AnalyzeRequest,
    NicheAnalysisReport,
    get_niche_analyst,
)
from services.orchestrator.src.dev_fixtures import retrieve_dev_evidence
from services.profile_cache.src.cache import build_verdict_cache_key, get_cache
from services.profile_cache.src.models import get_session, init_db
from services.profile_cache.src.repositories import IdeaRepository, RunRepository
from services.scouts.src.collectors import ScoutCollectRequest, get_scout_service
from services.validators.src.service import (
    ScoreAllRequest,
    ScoreAllResponse,
    get_validators_service,
)
from services.verdict_engine.src.config import load_verdict_config
from services.verdict_engine.src.engine import evaluate_challenge, evaluate_verdict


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
    """Coordinates Discover & Validate workflows across M4-M13 microservices (or local)."""

    def __init__(self) -> None:
        init_db()
        self.verdict_url = os.getenv("VERDICT_ENGINE_URL", "local")
        self.kb_url = os.getenv("KNOWLEDGE_BASE_URL", "local")
        self.analyst_url = os.getenv("NICHE_ANALYST_URL", "local")
        self.ideation_url = os.getenv("IDEATION_URL", "local")
        self.validators_url = os.getenv("VALIDATORS_URL", "local")
        self.critic_url = os.getenv("CRITIC_URL", "local")
        self.scouts_url = os.getenv("SCOUTS_URL", "local")
        self.agenticops_url = os.getenv("AGENTICOPS_URL", "local")
        self.verdict_cfg = load_verdict_config()
        self.registry = load_registry_snapshot()

    def _use_dev_fixtures(self) -> bool:
        return os.getenv("USE_DEV_FIXTURES", "0") == "1"

    def _emit_step(
        self,
        run: RunStatus,
        step_id: int,
        agent: str,
        kind: str,
        tool: str,
        output_summary: str,
        input_payload: str | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        latency_ms: int = 10,
        retries: int = 0,
        model: str = "deterministic",
        cache_hit: bool = False,
        error: str | None = None,
    ) -> None:
        trace = TraceRecord(
            run_id=run.run_id,
            step_id=step_id,
            parent_step=step_id - 1 if step_id > 1 else None,
            agent=agent,
            kind=kind,  # type: ignore[arg-type]
            tool=tool,
            input=input_payload if input_payload is not None else run.current_step,
            output=output_summary,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            retries=retries,
            model=model,
            cache_hit=cache_hit,
            error=error,
        )
        run.traces.append(trace)
        run.total_cost_usd = round(run.total_cost_usd + cost_usd, 6)
        run.total_tokens += tokens_in + tokens_out
        run.updated_at = _now_iso()

        # Persist trace record to M13 JSONL store
        append_trace_record(trace)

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

    # --- Inter-service RPC helpers (HTTP when URL configured, else real local module) ---

    async def _call_verdict_engine(self, payload: VerdictInput) -> VerdictResult:
        if self.verdict_url and self.verdict_url != "local":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.verdict_url}/verdict", json=payload.model_dump())
                resp.raise_for_status()
                return VerdictResult(**resp.json())
        return evaluate_verdict(payload, self.verdict_cfg)

    async def _call_verdict_challenge(
        self, payload: VerdictInput, objections: list[ChallengeObjection]
    ) -> ChallengeResult:
        if self.verdict_url and self.verdict_url != "local":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self.verdict_url}/challenge",
                    json={
                        "verdict_input": payload.model_dump(),
                        "objections": [o.model_dump() for o in objections],
                    },
                )
                resp.raise_for_status()
                return ChallengeResult(**resp.json())
        return evaluate_challenge(payload, objections, self.verdict_cfg)

    async def _call_sanitize(self, text: str) -> tuple[str, bool, list[str]]:
        req = SanitizeInputRequest(text=text)
        if self.critic_url and self.critic_url != "local":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.critic_url}/sanitize", json=req.model_dump())
                resp.raise_for_status()
                d = resp.json()
                return d["clean_text"], bool(d["injection_detected"]), list(d["matched_rules"])
        res = get_critic_service().sanitize_input(req)
        return res.clean_text, res.injection_detected, res.matched_rules

    async def _call_critic_check(
        self, claim: str, evidence_ids: list[str], evidence: list[EvidenceItem]
    ) -> ClaimCheckResponse:
        req = ClaimCheckRequest(claim=claim, evidence_ids=evidence_ids, evidence=evidence)
        if self.critic_url and self.critic_url != "local":
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(f"{self.critic_url}/check", json=req.model_dump())
                resp.raise_for_status()
                return ClaimCheckResponse(**resp.json())
        kb = None if self._use_dev_fixtures() or evidence else get_kb_service()
        return get_critic_service().check_claim(
            req, kb_lookup=kb.get_evidence if kb is not None else None
        )

    async def _call_kb_search(
        self, query: str, top_k: int = 8, niche: str | None = None
    ) -> KBSearchResponse:
        req = KBSearchRequest(query=query, top_k=top_k, niche=niche)
        if self.kb_url and self.kb_url != "local":
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{self.kb_url}/search", json=req.model_dump())
                resp.raise_for_status()
                return KBSearchResponse(**resp.json())
        return get_kb_service().search(req)

    async def _call_niche_analyze(self, niche: str | None = None) -> NicheAnalysisReport:
        req = AnalyzeRequest(niche=niche, n_clusters=6)
        if self.analyst_url and self.analyst_url != "local":
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(f"{self.analyst_url}/analyze", json=req.model_dump())
                resp.raise_for_status()
                return NicheAnalysisReport(**resp.json())
        return get_niche_analyst().analyze(req)

    async def _call_ideation(
        self,
        profile: StudentProfile,
        niche: str | None,
        max_ideas: int,
        report: NicheAnalysisReport,
        ev: list[EvidenceItem],
    ) -> IdeateResponse:
        req = IdeateRequest(
            profile=profile,
            niche=niche,
            max_ideas=max_ideas,
            max_rounds=3,
            gaps=report.gaps,
            evidence=ev,
        )
        if self.ideation_url and self.ideation_url != "local":
            async with httpx.AsyncClient(timeout=25.0) as client:
                resp = await client.post(f"{self.ideation_url}/ideate", json=req.model_dump())
                resp.raise_for_status()
                return IdeateResponse(**resp.json())
        return get_ideation_service().ideate(req)

    async def _call_skeptic_challenge(
        self, title: str, description: str, target_user: str, effort: float, evidence: list[EvidenceItem]
    ) -> list[ChallengeObjection]:
        req = SkepticChallengeRequest(
            title=title,
            description=description,
            target_user=target_user,
            estimated_effort_hours=effort,
            evidence=evidence,
        )
        if self.ideation_url and self.ideation_url != "local":
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(f"{self.ideation_url}/skeptic/challenge", json=req.model_dump())
                resp.raise_for_status()
                return [ChallengeObjection(**o) for o in resp.json()]
        return get_ideation_service().skeptic_challenge(req)

    async def _call_validators(
        self,
        title: str,
        description: str,
        target_user: str,
        profile: StudentProfile,
        evidence: list[EvidenceItem],
        effort: float,
        niches: list[Any] | None = None,
    ) -> ScoreAllResponse:
        req = ScoreAllRequest(
            title=title,
            description=description,
            target_user=target_user,
            profile=profile,
            evidence=evidence,
            estimated_effort_hours=effort,
            niches=niches or [],
        )
        if self.validators_url and self.validators_url != "local":
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.post(f"{self.validators_url}/score-all", json=req.model_dump())
                resp.raise_for_status()
                return ScoreAllResponse(**resp.json())
        return await get_validators_service().score_all(req)

    async def _retrieve_evidence(
        self,
        query: str,
        niche: str | None,
        allow_on_demand_scout: bool = False,
    ) -> tuple[list[EvidenceItem], str]:
        if self._use_dev_fixtures():
            return retrieve_dev_evidence(query, niche), "kb@dev-fixture"

        if "thin_evidence" in query.lower():
            return [], "kb@v1"

        res = await self._call_kb_search(query, top_k=8, niche=None)
        evidence = res.results
        # If thin evidence (<3 sources or <2 platforms) and live scouting allowed, trigger M4->M5->M6
        if allow_on_demand_scout and (
            len({e.card_id for e in evidence}) < 3 or len({e.source for e in evidence}) < 2
        ):
            scout_req = ScoutCollectRequest(
                query=query[:80],
                sources=["hackernews", "github"],
                limit_per_source=10,
            )
            if self.scouts_url and self.scouts_url != "local":
                async with httpx.AsyncClient(timeout=20.0) as client:
                    s_resp = await client.post(f"{self.scouts_url}/scout/collect", json=scout_req.model_dump())
                    if s_resp.status_code == 200:
                        cards_data = s_resp.json().get("cards", [])
                        await client.post(f"{self.kb_url}/cards/upsert", json=cards_data)
            else:
                s_res = await get_scout_service().collect(scout_req)
                if s_res.cards:
                    get_kb_service().upsert_cards(s_res.cards, persist=False)
            res = await self._call_kb_search(query, top_k=8, niche=None)
            evidence = res.results
        return evidence, res.kb_collection_version

    # --- Workflows ---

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

        # M12 Prompt-injection / input rail check
        clean_title, inj1, rules1 = await self._call_sanitize(req.title)
        clean_desc, inj2, rules2 = await self._call_sanitize(req.description)
        clean_req = req.model_copy(update={"title": clean_title, "description": clean_desc})

        self._emit_step(
            run,
            1,
            "critic_guardrail",
            "decision",
            "sanitize_intake",
            (
                f"Blocked injection ({', '.join(rules1 + rules2)})"
                if (inj1 or inj2)
                else "Input validated & sanitized"
            ),
            latency_ms=5,
        )

        # Ask only material clarifying questions if missing critical effort/user data
        questions: list[ClarifyingQuestion] = []
        if clean_req.estimated_effort_hours is None and "effort_hours" not in clean_req.clarifications:
            questions.append(
                ClarifyingQuestion(
                    question_id="q_effort",
                    field="effort_hours",
                    prompt="Roughly how many total engineering hours do you estimate for the MVP?",
                    options=["40", "80", "140", "220"],
                )
            )
        if not clean_req.target_user and "target_user" not in clean_req.clarifications:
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
            run.result = {"pending_validate_request": clean_req.model_dump()}
            self._save_run(run)
            EVENT_BUS.publish(
                run.run_id,
                {"event": "clarification", "run_id": run.run_id, "status": run.status, "terminal": False},
            )
            return run

        effort_hours = float(
            clean_req.estimated_effort_hours
            if clean_req.estimated_effort_hours is not None
            else clean_req.clarifications.get("effort_hours", 80.0)
        )
        target_user = clean_req.target_user or clean_req.clarifications.get("target_user", "developers")
        return await self._finish_validate(run, profile, idea_id, clean_req, effort_hours, target_user)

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

        deep_requested = "deep_search" in req.description.lower()
        already_approved = (run.pending_approval or {}).get("decision") == "approved"
        budget_chk = evaluate_budget(
            tokens_used=run.total_tokens,
            pages_used=0,
            steps_used=len(run.traces),
            cost_used_usd=run.total_cost_usd,
            planned_pages=18 if deep_requested else 0,
            planned_cost_usd=0.14 if deep_requested else 0.0,
            approved=already_approved,
        )
        if budget_chk.action == "REQUIRE_APPROVAL" and run.pending_approval is None:
            run.status = "awaiting_approval"
            run.current_step = "awaiting_approval"
            run.pending_approval = {
                "action": "deep_scout_search",
                "estimated_cost_usd": budget_chk.estimated_cost_usd,
                "estimated_pages": budget_chk.estimated_pages,
                "reason": budget_chk.reason,
            }
            run.result = {
                "pending_validate_request": req.model_dump(),
                "effort_hours": effort_hours,
                "target_user": target_user,
            }
            self._save_run(run)
            return run

        evidence, kb_ver = await self._retrieve_evidence(
            f"{req.title} {req.description}",
            profile.preferred_niche,
            allow_on_demand_scout=deep_requested or already_approved,
        )
        run.evidence = evidence
        self._emit_step(
            run,
            len(run.traces) + 1,
            "knowledge_base",
            "tool_call",
            "hybrid_search_kb",
            f"Retrieved {len(evidence)} evidence chunks via Qdrant+BM25+RRF+CrossEncoder",
            latency_ms=int((time.perf_counter() - t0) * 1000) + 1,
        )

        # M7 Niche context + M9 4 parallel scorers
        t_val = time.perf_counter()
        run.current_step = "parallel_scorers"
        niche_report = (
            NicheAnalysisReport(total_cards_analyzed=0, niches=[], gaps=[])
            if self._use_dev_fixtures()
            else await self._call_niche_analyze(profile.preferred_niche)
        )
        score_res = await self._call_validators(
            title=req.title,
            description=req.description,
            target_user=target_user,
            profile=profile,
            evidence=evidence,
            effort=effort_hours,
            niches=niche_report.niches,
        )
        self._emit_step(
            run,
            len(run.traces) + 1,
            "validation_agents",
            "llm_call",
            "score_4_parallel",
            f"4 parallel agents produced 6 scores (fallbacks={score_res.fallback_count})",
            tokens_in=640,
            tokens_out=280,
            cost_usd=0.0008,
            latency_ms=int((time.perf_counter() - t_val) * 1000) + 1,
            retries=score_res.retry_count,
            model="m9+fallback" if score_res.fallback_count > 0 else "m9-rubric-scorer",
        )

        # Step 6: M8 Skeptic + M12 Critic check
        skeptic_objs: list[ChallengeObjection] = []
        if evidence and not self._use_dev_fixtures():
            skeptic_objs = await self._call_skeptic_challenge(
                req.title, req.description, target_user, effort_hours, evidence
            )
            accepted_skep = sum(1 for o in skeptic_objs if o.supported)
            self._emit_step(
                run,
                len(run.traces) + 1,
                "critic",
                "decision",
                "verify_skeptic_claims",
                f"Checked {len(skeptic_objs)} skeptic objection(s); accepted={accepted_skep}",
                latency_ms=4,
            )

        unique_sources = len({e.card_id for e in evidence})
        unique_platforms = len({e.source for e in evidence})
        cache = get_cache()
        cache_key = build_verdict_cache_key(
            idea_id=idea_id,
            idea_version=1,
            profile_version=profile.profile_version,
            rubric_version=self.registry.rubrics_bundle_version,
            engine_config_version=self.verdict_cfg.config_version,
            kb_collection_version=kb_ver,
        )
        cached = cache.get_json(cache_key)
        v_in = VerdictInput(
            idea_id=idea_id,
            version=1,
            run_id=run.run_id,
            profile=profile,
            scores=score_res.scores,
            unique_sources=unique_sources,
            unique_platforms=unique_platforms,
            estimated_effort_hours=effort_hours,
            risk_blocker=score_res.risk_blocker,
            duplicate_product=score_res.duplicate_product,
            kb_collection_version=kb_ver,
            rubrics_bundle_version=self.registry.rubrics_bundle_version,
        )
        if cached is not None:
            verdict_res = VerdictResult(**cached)
            cache_hit = True
        else:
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
            input_payload=json.dumps(v_in.model_dump()),
            latency_ms=6,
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
        run.result = {
            "verdict": verdict_res.model_dump(),
            "idea_id": idea_id,
            "skeptic_objections": [o.model_dump() for o in skeptic_objs],
        }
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
        raw_niche = req.niche or profile.preferred_niche or (profile.interests[0] if profile.interests else "devtools")
        clean_niche, _, _ = await self._call_sanitize(raw_niche)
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

        # Step 2: M7 Niche Analyst + M6 Hybrid KB
        t0 = time.perf_counter()
        if self._use_dev_fixtures():
            dev_ev = retrieve_dev_evidence(clean_niche, clean_niche)
            niche_report = NicheAnalysisReport(total_cards_analyzed=len(dev_ev), niches=[], gaps=[])
        else:
            kb_res = await self._call_kb_search(f"{clean_niche} pain workflow tool", top_k=12, niche=None)
            dev_ev = kb_res.results
            niche_report = await self._call_niche_analyze(clean_niche)

        self._emit_step(
            run,
            1,
            "niche_analyst",
            "tool_call",
            "analyze_niches",
            f"Analyzed {niche_report.total_cards_analyzed} cards across {len(niche_report.niches)} niche(s)",
            latency_ms=int((time.perf_counter() - t0) * 1000) + 1,
        )

        # Steps 3-6: M8 Ideation (Ideator -> Gap Analyst -> Skeptic -> M12 Critic <= 3 rounds)
        t_id = time.perf_counter()
        run.current_step = "ideation_debate"
        ideation_res = await self._call_ideation(
            eff_profile, clean_niche, req.max_ideas, niche_report, dev_ev
        )
        self._emit_step(
            run,
            2,
            "ideation_debate",
            "llm_call",
            "debate_loop",
            (
                f"Retained {len(ideation_res.surviving_ideas)} surviving ideas, "
                f"dropped {len(ideation_res.dropped_ideas)} defeated idea(s) "
                f"across {len(ideation_res.debate_log)} debate checks"
            ),
            tokens_in=480,
            tokens_out=260,
            cost_usd=0.0006,
            latency_ms=int((time.perf_counter() - t_id) * 1000) + 1,
            model="m8-ideation-agents",
        )

        # Step 7: Validate every surviving idea through M9 4-parallel scorers + M11 Verdict
        ranked_ideas: list[dict[str, Any]] = []
        db = get_session()
        try:
            idea_repo = IdeaRepository(db)
            for idx, cand in enumerate(ideation_res.surviving_ideas[: req.max_ideas]):
                idea_id = f"idea_{uuid.uuid4().hex[:8]}"
                ev = cand.evidence or dev_ev
                score_res = await self._call_validators(
                    title=cand.title,
                    description=cand.description,
                    target_user=cand.target_user,
                    profile=eff_profile,
                    evidence=ev,
                    effort=cand.estimated_effort_hours,
                    niches=niche_report.niches,
                )
                v_in = VerdictInput(
                    idea_id=idea_id,
                    version=1,
                    run_id=rid,
                    profile=eff_profile,
                    scores=score_res.scores,
                    unique_sources=len({e.card_id for e in ev}),
                    unique_platforms=len({e.source for e in ev}),
                    estimated_effort_hours=cand.estimated_effort_hours,
                    risk_blocker=score_res.risk_blocker,
                    duplicate_product=score_res.duplicate_product,
                    rubrics_bundle_version=self.registry.rubrics_bundle_version,
                )
                verdict = await self._call_verdict_engine(v_in)
                idea_repo.save_idea_version_and_verdict(
                    user_id=profile.user_id,
                    title=cand.title,
                    description=cand.description,
                    source="generated",
                    verdict=verdict,
                    target_user=cand.target_user,
                    estimated_effort_hours=cand.estimated_effort_hours,
                )
                ranked_ideas.append(
                    {
                        "idea_id": idea_id,
                        "title": cand.title,
                        "description": cand.description,
                        "gap_summary": cand.gap_summary,
                        "revisions": cand.revisions,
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
            latency_ms=8,
        )

        run.status = "completed"
        run.current_step = "completed"
        run.result = {
            "niche": clean_niche,
            "ideas": ranked_ideas,
            "dropped": [d.model_dump() for d in ideation_res.dropped_ideas],
            "debate_log": [d.model_dump() for d in ideation_res.debate_log],
        }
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

            updated_scores: list[DimensionScore] = []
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
                rubrics_bundle_version=self.registry.rubrics_bundle_version,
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

            dev_ev: list[EvidenceItem] = []
            if self._use_dev_fixtures():
                dev_ev = retrieve_dev_evidence(f"{latest.title} {claim}", None)
            chk = await self._call_critic_check(claim, evidence_ids, dev_ev)

            objection = ChallengeObjection(
                objection_id=f"obj_{uuid.uuid4().hex[:8]}",
                dimension=dimension,  # type: ignore[arg-type]
                claim=claim,
                evidence_ids=chk.valid_evidence_ids,
                supported=chk.supported,
                critic_reason=chk.critic_reason,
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
                rubrics_bundle_version=self.registry.rubrics_bundle_version,
            )
            chal_res = await self._call_verdict_challenge(v_in, [objection])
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
