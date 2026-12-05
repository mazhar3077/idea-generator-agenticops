"""M10 Scoring Model service: GGUF CPU inference (llama-cpp-python) with 1 retry + logged fallback."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from schemas import DimensionName


class ScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: DimensionName
    payload: dict[str, Any] = Field(default_factory=dict)
    rubric: dict[str, Any] = Field(default_factory=dict)


class ScoreOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    score: float = Field(ge=0.0, le=5.0)
    confidence: float = Field(ge=0.0, le=1.0)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str
    abstained: bool = False
    model: str
    fallback_used: bool = False
    latency_ms: int = 0


LocalInferFn = Callable[[str], str]
HostedInferFn = Callable[[ScoreRequest], Awaitable[str]]


class ScoringModelService:
    """Serves Qwen2.5-1.5B GGUF scoring model on CPU with schema validation, 1 retry, and fallback."""

    def __init__(
        self,
        gguf_path: str | None = None,
        local_infer_fn: LocalInferFn | None = None,
        hosted_infer_fn: HostedInferFn | None = None,
    ) -> None:
        self.gguf_path = gguf_path or os.getenv("SCORING_GGUF_PATH", "models/qwen2.5-1.5b-scorer-q4_k_m.gguf")
        self._local_infer_fn = local_infer_fn
        self._hosted_infer_fn = hosted_infer_fn
        self._llama: Any = None
        self.stats: dict[str, int] = {
            "requests_total": 0,
            "local_gguf_hits": 0,
            "retries_total": 0,
            "hosted_fallbacks": 0,
            "deterministic_fallbacks": 0,
        }

    def weights_available(self) -> bool:
        return self._local_infer_fn is not None or Path(self.gguf_path).exists()

    def _get_llama(self) -> Any:
        if self._llama is not None:
            return self._llama
        if not Path(self.gguf_path).exists():
            return None
        try:
            from llama_cpp import Llama

            self._llama = Llama(model_path=self.gguf_path, n_ctx=2048, n_threads=4, verbose=False)
            return self._llama
        except Exception:
            return None

    def _build_prompt(self, req: ScoreRequest) -> str:
        return (
            f"Score dimension '{req.dimension}' strictly on 0-5 using rubric {json.dumps(req.rubric)}.\n"
            f"Input: {json.dumps(req.payload)}\n"
            "Return ONLY valid JSON: {\"score\": float, \"confidence\": float, \"evidence_ids\": [...], \"reason\": str, \"abstained\": bool}"
        )

    def _run_local_model(self, prompt: str) -> str:
        if self._local_infer_fn is not None:
            return self._local_infer_fn(prompt)
        llm = self._get_llama()
        if llm is None:
            raise RuntimeError(f"GGUF weights unavailable at {self.gguf_path}")
        out = llm.create_chat_completion(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0,
            max_tokens=200,
        )
        return str(out["choices"][0]["message"]["content"])

    async def _run_hosted_fallback(self, req: ScoreRequest) -> str | None:
        if self._hosted_infer_fn is not None:
            return await self._hosted_infer_fn(req)
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            return None
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": os.getenv("HOSTED_SCORER_MODEL", "gpt-4o-mini"),
                    "messages": [{"role": "user", "content": self._build_prompt(req)}],
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                },
            )
            resp.raise_for_status()
            return str(resp.json()["choices"][0]["message"]["content"])

    @staticmethod
    def _validate_json_output(raw: str) -> dict[str, Any]:
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            raise ValueError("Expected JSON object")
        sc = float(obj["score"])
        conf = float(obj["confidence"])
        if not (0.0 <= sc <= 5.0 and 0.0 <= conf <= 1.0):
            raise ValueError("Score or confidence out of bounds")
        return {
            "score": sc,
            "confidence": conf,
            "evidence_ids": [str(e) for e in (obj.get("evidence_ids") or [])],
            "reason": str(obj.get("reason") or "Model rubric evaluation"),
            "abstained": bool(obj.get("abstained", False)),
        }

    def _deterministic_fallback(self, req: ScoreRequest, latency_ms: int) -> ScoreOutput:
        self.stats["deterministic_fallbacks"] += 1
        ev_ids = [str(e) for e in (req.payload.get("evidence_ids") or [])]
        if req.dimension in ("demand_pain", "competition", "differentiation") and not ev_ids:
            return ScoreOutput(
                score=0.0,
                confidence=0.0,
                evidence_ids=[],
                reason="Abstained in fallback: no valid KB evidence IDs provided.",
                abstained=True,
                model="m10-deterministic-fallback",
                fallback_used=True,
                latency_ms=latency_ms,
            )
        feats = req.payload.get("features") or {}
        if req.dimension == "feasibility":
            ratio = float(feats.get("effort_ratio", 0.8))
            sc = 4.5 if ratio <= 0.65 else (3.8 if ratio <= 0.95 else 1.2)
        elif req.dimension == "risk":
            sc = 0.5 if feats.get("legal_blocker") else 4.0
        elif req.dimension == "demand_pain":
            sc = min(5.0, round(2.0 + 0.5 * int(feats.get("n_sources", len(ev_ids))), 2))
        else:
            sc = 3.5
        return ScoreOutput(
            score=sc,
            confidence=0.72 if ev_ids else 0.55,
            evidence_ids=ev_ids[:3],
            reason=f"Fallback rubric score for {req.dimension} (local GGUF weights unavailable).",
            abstained=False,
            model="m10-deterministic-fallback",
            fallback_used=True,
            latency_ms=latency_ms,
        )

    async def score(self, req: ScoreRequest) -> ScoreOutput:
        t0 = time.perf_counter()
        self.stats["requests_total"] += 1
        prompt = self._build_prompt(req)

        # Try local GGUF model (up to 1 retry on malformed JSON)
        if self.weights_available():
            for attempt in range(2):
                try:
                    raw = self._run_local_model(prompt)
                    parsed = self._validate_json_output(raw)
                    self.stats["local_gguf_hits"] += 1
                    return ScoreOutput(
                        **parsed,
                        model="qwen2.5-1.5b-scorer-gguf",
                        fallback_used=False,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                except Exception:
                    if attempt == 0:
                        self.stats["retries_total"] += 1
                        continue

        # Fallback 1: Hosted LLM API if key configured
        try:
            hosted_raw = await self._run_hosted_fallback(req)
            if hosted_raw is not None:
                parsed = self._validate_json_output(hosted_raw)
                self.stats["hosted_fallbacks"] += 1
                return ScoreOutput(
                    **parsed,
                    model="hosted-fallback",
                    fallback_used=True,
                    latency_ms=int((time.perf_counter() - t0) * 1000),
                )
        except Exception:
            pass

        # Fallback 2: Safe deterministic rubric fallback so M1-M13 stays operational
        return self._deterministic_fallback(req, int((time.perf_counter() - t0) * 1000))


_SCORING_MODEL: ScoringModelService | None = None


def get_scoring_model_service() -> ScoringModelService:
    global _SCORING_MODEL
    if _SCORING_MODEL is None:
        _SCORING_MODEL = ScoringModelService()
    return _SCORING_MODEL
