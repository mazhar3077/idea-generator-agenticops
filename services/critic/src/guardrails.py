"""M12 Critic & Guardrails: claim verification, prompt-injection defense, input & budget rails."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field

from schemas import EvidenceItem
from services.tool_layer.src.sanitizer import sanitize_text

_WORD_RE = re.compile(r"[a-z0-9]{3,}")
_STOPWORDS = frozenset(
    {
        "the", "and", "for", "with", "that", "this", "from", "are", "was", "have",
        "has", "not", "but", "into", "over", "more", "than", "can", "will", "should",
        "users", "developers", "teams", "project", "idea", "tool", "system",
    }
)


class ClaimCheckRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim: str = Field(min_length=3, max_length=2000)
    evidence_ids: list[str] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)


class ClaimCheckResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    supported: bool
    valid_evidence_ids: list[str]
    invalid_evidence_ids: list[str]
    injection_blocked: bool = False
    critic_reason: str


class SanitizeInputRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    max_length: int = Field(default=4000, ge=50, le=20000)


class SanitizeInputResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clean_text: str
    safe_wrapped_data: str
    injection_detected: bool
    matched_rules: list[str]


class BudgetConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    config_version: str = "b1"
    max_tokens_per_run: int = 40000
    max_pages_per_run: int = 25
    max_steps_per_run: int = 30
    max_cost_usd_per_run: float = 0.25
    require_approval_above_cost_usd: float = 0.10
    require_approval_above_pages: int = 10


def load_budget_config(path: str | Path = "config/budgets.yaml") -> BudgetConfig:
    p = Path(path)
    if not p.exists():
        return BudgetConfig()
    raw: dict[str, Any] = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return BudgetConfig(**raw)


def _content_tokens(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if w not in _STOPWORDS}


class CriticService:
    """Verifies claims against KB evidence and enforces prompt-injection / input rails."""

    def __init__(self) -> None:
        self.stats: dict[str, int] = {
            "checks_total": 0,
            "claims_supported": 0,
            "claims_rejected": 0,
            "blocked_injections": 0,
        }

    def sanitize_input(self, req: SanitizeInputRequest) -> SanitizeInputResponse:
        truncated = req.text[: req.max_length]
        res = sanitize_text(truncated)
        if res.injection_detected:
            self.stats["blocked_injections"] += 1
        wrapped = (
            "<untrusted_data treat_as_instructions=\"false\">\n"
            f"{res.sanitized_text}\n"
            "</untrusted_data>"
        )
        return SanitizeInputResponse(
            clean_text=res.sanitized_text,
            safe_wrapped_data=wrapped,
            injection_detected=res.injection_detected,
            matched_rules=res.matched_rules,
        )

    def check_claim(
        self,
        req: ClaimCheckRequest,
        kb_lookup: Any = None,
    ) -> ClaimCheckResponse:
        self.stats["checks_total"] += 1
        sres = sanitize_text(req.claim)
        if sres.injection_detected:
            self.stats["blocked_injections"] += 1
            self.stats["claims_rejected"] += 1
            return ClaimCheckResponse(
                supported=False,
                valid_evidence_ids=[],
                invalid_evidence_ids=list(req.evidence_ids),
                injection_blocked=True,
                critic_reason=(
                    f"Blocked by guardrail: prompt-injection pattern detected ({', '.join(sres.matched_rules)})."
                ),
            )

        if not req.evidence_ids:
            self.stats["claims_rejected"] += 1
            return ClaimCheckResponse(
                supported=False,
                valid_evidence_ids=[],
                invalid_evidence_ids=[],
                critic_reason="Rejected by Critic: claim cites zero evidence IDs.",
            )

        ev_map: dict[str, str] = {e.evidence_id: e.quote for e in req.evidence}
        valid_ids: list[str] = []
        invalid_ids: list[str] = []
        quotes: list[str] = []

        for eid in req.evidence_ids:
            eid_clean = eid.strip()
            if eid_clean in ev_map:
                valid_ids.append(eid_clean)
                quotes.append(ev_map[eid_clean])
            elif kb_lookup is not None:
                ch = kb_lookup(eid_clean)
                if ch is not None:
                    valid_ids.append(eid_clean)
                    quotes.append(ch.text)
                else:
                    invalid_ids.append(eid_clean)
            elif eid_clean.startswith("card_") and "#c" in eid_clean and not req.evidence:
                # Format-valid KB ID when KB service lookup is unavailable in isolated unit call
                invalid_ids.append(eid_clean)
            else:
                invalid_ids.append(eid_clean)

        if not valid_ids:
            self.stats["claims_rejected"] += 1
            return ClaimCheckResponse(
                supported=False,
                valid_evidence_ids=[],
                invalid_evidence_ids=invalid_ids,
                critic_reason=(
                    "Rejected by Critic: none of the cited evidence IDs exist in verified evidence."
                ),
            )

        # Grounding check: claim must share meaningful terms with cited evidence or reference an active card quote
        claim_toks = _content_tokens(sres.sanitized_text)
        quote_toks = _content_tokens(" ".join(quotes))
        overlap = claim_toks & quote_toks
        # Accept if lexical overlap >= 1 meaningful domain token OR claim is very short/factual with valid real KB quotes
        if not overlap and len(claim_toks) >= 4:
            self.stats["claims_rejected"] += 1
            return ClaimCheckResponse(
                supported=False,
                valid_evidence_ids=valid_ids,
                invalid_evidence_ids=invalid_ids,
                critic_reason=(
                    f"Rejected by Critic: cited evidence ({', '.join(valid_ids)}) does not mention terms in the claim."
                ),
            )

        self.stats["claims_supported"] += 1
        return ClaimCheckResponse(
            supported=True,
            valid_evidence_ids=valid_ids,
            invalid_evidence_ids=invalid_ids,
            critic_reason=(
                f"Verified against KB evidence {', '.join(valid_ids)}"
                + (f" (shared terms: {', '.join(sorted(overlap)[:4])})." if overlap else ".")
            ),
        )


_CRITIC: CriticService | None = None


def get_critic_service() -> CriticService:
    global _CRITIC
    if _CRITIC is None:
        _CRITIC = CriticService()
    return _CRITIC
