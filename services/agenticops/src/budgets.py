"""M13 Budget enforcement logic reading config/budgets.yaml."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

from services.critic.src.guardrails import BudgetConfig, load_budget_config

BudgetAction = Literal["ALLOW", "REQUIRE_APPROVAL", "STOP_CAP_EXCEEDED"]


class BudgetCheckResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: BudgetAction
    reason: str
    estimated_cost_usd: float
    estimated_pages: int


def evaluate_budget(
    tokens_used: int,
    pages_used: int,
    steps_used: int,
    cost_used_usd: float,
    planned_pages: int = 0,
    planned_cost_usd: float = 0.0,
    approved: bool = False,
    cfg: BudgetConfig | None = None,
) -> BudgetCheckResult:
    b = cfg or load_budget_config()
    projected_cost = round(cost_used_usd + planned_cost_usd, 6)
    projected_pages = pages_used + planned_pages

    if tokens_used >= b.max_tokens_per_run:
        return BudgetCheckResult(
            action="STOP_CAP_EXCEEDED",
            reason=f"Token budget reached ({tokens_used}/{b.max_tokens_per_run}).",
            estimated_cost_usd=projected_cost,
            estimated_pages=projected_pages,
        )
    if steps_used >= b.max_steps_per_run:
        return BudgetCheckResult(
            action="STOP_CAP_EXCEEDED",
            reason=f"Step budget reached ({steps_used}/{b.max_steps_per_run}).",
            estimated_cost_usd=projected_cost,
            estimated_pages=projected_pages,
        )
    if projected_cost > b.max_cost_usd_per_run:
        return BudgetCheckResult(
            action="STOP_CAP_EXCEEDED",
            reason=f"Projected cost ${projected_cost:.4f} exceeds max run cap ${b.max_cost_usd_per_run:.4f}.",
            estimated_cost_usd=projected_cost,
            estimated_pages=projected_pages,
        )
    if projected_pages > b.max_pages_per_run:
        return BudgetCheckResult(
            action="STOP_CAP_EXCEEDED",
            reason=f"Projected pages {projected_pages} exceeds max cap {b.max_pages_per_run}.",
            estimated_cost_usd=projected_cost,
            estimated_pages=projected_pages,
        )

    if not approved and (
        projected_cost > b.require_approval_above_cost_usd
        or projected_pages > b.require_approval_above_pages
    ):
        return BudgetCheckResult(
            action="REQUIRE_APPROVAL",
            reason=(
                f"Projected spend (${projected_cost:.2f}, {projected_pages} pages) exceeds auto-budget "
                f"threshold (${b.require_approval_above_cost_usd:.2f} / {b.require_approval_above_pages} pages)."
            ),
            estimated_cost_usd=projected_cost,
            estimated_pages=projected_pages,
        )

    return BudgetCheckResult(
        action="ALLOW",
        reason="Within configured run budgets.",
        estimated_cost_usd=projected_cost,
        estimated_pages=projected_pages,
    )
