"""Behaviour test: M4 Scout gracefully handles empty API results and HTTP errors."""

from __future__ import annotations

import pytest

from services.scouts.src.collectors import ScoutCollectRequest, ScoutService
from services.tool_layer.src.service import FetchRequest, FetchResponse


class _EmptyOrErrorM5:
    async def fetch(self, req: FetchRequest) -> FetchResponse:
        if "hn.algolia.com" in req.url:
            return FetchResponse(url=req.url, domain="hn.algolia.com", status_code=200, json_data={"hits": []})
        return FetchResponse(url=req.url, domain="api.github.com", status_code=503, error="HTTP 503")


@pytest.mark.asyncio
async def test_scouts_handle_empty_and_503_sources_cleanly() -> None:
    svc = ScoutService(m5_client=_EmptyOrErrorM5())  # type: ignore[arg-type]
    res = await svc.collect(
        ScoutCollectRequest(query="obscure_nothing", sources=["hackernews", "github"], limit_per_source=10)
    )
    assert res.cards == []
    assert res.counts_by_source == {"hackernews": 0, "github": 0}
    assert any("github" in w for w in res.warnings)
