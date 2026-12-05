"""CLI entrypoint for scheduled K8s CronJobs (M4)."""

from __future__ import annotations

import argparse
import asyncio
import json

from services.scouts.src.collectors import ScoutCollectRequest, get_scout_service


async def _run(source: str, query: str, limit: int, out_path: str | None) -> None:
    res = await get_scout_service().collect(
        ScoutCollectRequest(query=query, sources=[source], limit_per_source=limit)
    )
    payload = [c.model_dump() for c in res.cards]
    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            for row in payload:
                f.write(json.dumps(row) + "\n")
    print(json.dumps({"counts": res.counts_by_source, "warnings": res.warnings}))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run M4 Scout collector via M5 Tool Layer.")
    parser.add_argument("--source", required=True, choices=["hackernews", "github", "yc", "reddit"])
    parser.add_argument("--query", default="developer tools")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    asyncio.run(_run(args.source, args.query, args.limit, args.out or None))


if __name__ == "__main__":
    main()
