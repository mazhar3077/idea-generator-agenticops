"""M13 Metrics aggregation from traces JSONL, M2 DB, M5/M12 guards, and M2/M5 caches."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from services.agenticops.src.tracing import list_trace_files, read_trace_records
from services.critic.src.guardrails import get_critic_service
from services.profile_cache.src.cache import get_cache
from services.profile_cache.src.repositories import RunRepository
from services.tool_layer.src.service import get_tool_layer
from services.validators.src.service import get_validators_service


def collect_agenticops_metrics(db: Session) -> dict[str, Any]:
    cache_stats = get_cache().stats()
    tool_stats = get_tool_layer().stats
    critic_stats = get_critic_service().stats
    val_stats = get_validators_service().stats
    approvals = RunRepository(db).count_approvals()

    rows = db.execute(
        text("SELECT COUNT(*), COALESCE(AVG(cost_usd), 0), COALESCE(AVG(latency_ms), 0) FROM traces_index")
    ).fetchone()
    total_runs = int(rows[0]) if rows else 0
    avg_cost = round(float(rows[1]), 6) if rows else 0.0
    avg_latency_ms = round(float(rows[2]), 2) if rows else 0.0

    # Aggregate per-agent latency, fallbacks, and injection blocks from JSONL traces
    lat_by_agent: dict[str, list[int]] = defaultdict(list)
    total_steps = 0
    fallback_steps = 0
    for tf in list_trace_files():
        for rec in read_trace_records(tf.stem):
            total_steps += 1
            lat_by_agent[rec.agent].append(rec.latency_ms)
            if "+fallback" in rec.model or rec.retries > 0:
                fallback_steps += 1

    latency_per_agent = {
        agent: round(sum(vals) / len(vals), 2)
        for agent, vals in sorted(lat_by_agent.items())
    }
    fallback_rate = round(
        (fallback_steps + val_stats.get("fallbacks_total", 0)) / max(1, total_steps or 1),
        4,
    )
    blocked_injections = int(
        tool_stats.get("blocked_injections", 0) + critic_stats.get("blocked_injections", 0)
    )

    return {
        "total_runs": total_runs,
        "total_trace_steps": total_steps,
        "avg_cost_usd_per_run": avg_cost,
        "avg_latency_ms_per_run": avg_latency_ms,
        "latency_ms_per_agent": latency_per_agent,
        "cache": cache_stats,
        "tool_layer": tool_stats,
        "approvals_recorded": approvals,
        "fallback_rate": fallback_rate,
        "blocked_injections": blocked_injections,
    }


def format_prometheus_metrics(data: dict[str, Any]) -> str:
    cache = data.get("cache", {})
    lines = [
        f"idea_validator_runs_total {data['total_runs']}",
        f"idea_validator_trace_steps_total {data['total_trace_steps']}",
        f"idea_validator_avg_cost_usd {data['avg_cost_usd_per_run']}",
        f"idea_validator_avg_latency_ms {data['avg_latency_ms_per_run']}",
        f"idea_validator_cache_hit_rate {cache.get('hit_rate', 0.0)}",
        f"idea_validator_approvals_total {data['approvals_recorded']}",
        f"idea_validator_fallback_rate {data['fallback_rate']}",
        f"idea_validator_blocked_injections_total {data['blocked_injections']}",
    ]
    for agent, lat in data.get("latency_ms_per_agent", {}).items():
        safe_agent = agent.replace("-", "_").replace(" ", "_")
        lines.append(f'idea_validator_agent_latency_ms{{agent="{safe_agent}"}} {lat}')
    return "\n".join(lines) + "\n"
