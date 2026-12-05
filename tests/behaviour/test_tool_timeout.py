"""Behaviour test: M5 Tool Layer timeout handling with retries and graceful error response."""

from __future__ import annotations

import httpx
import pytest

from services.tool_layer.src.service import FetchRequest, ToolLayerService


@pytest.mark.asyncio
async def test_tool_layer_handles_timeout_gracefully(monkeypatch) -> None:
    monkeypatch.setenv("REDIS_URL", "memory://")
    calls = 0

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        calls += 1
        raise httpx.ReadTimeout("Simulated upstream socket timeout", request=request)

    svc = ToolLayerService(allowlist=["hn.algolia.com"])
    res = await svc.fetch(
        FetchRequest(
            url="https://hn.algolia.com/api/v1/search?query=devtools",
            max_retries=1,
            timeout_sec=1.0,
            use_cache=False,
        ),
        transport=httpx.MockTransport(timeout_handler),
    )
    assert res.status_code == 504
    assert "ReadTimeout" in (res.error or "")
    assert calls == 2  # initial attempt + 1 retry
    assert svc.stats["errors"] >= 1
