"""Unit tests for M4 Scout collectors routed strictly through M5 Tool Layer."""

from __future__ import annotations

import pytest

from services.scouts.src.collectors import ScoutCollectRequest, ScoutService
from services.tool_layer.src.service import FetchRequest, FetchResponse


class _MockM5:
    def __init__(self) -> None:
        self.called_urls: list[str] = []

    async def fetch(self, req: FetchRequest) -> FetchResponse:
        self.called_urls.append(req.url)
        if "hn.algolia.com" in req.url:
            return FetchResponse(
                url=req.url,
                domain="hn.algolia.com",
                status_code=200,
                json_data={
                    "hits": [
                        {
                            "objectID": "991",
                            "title": "Ask HN: Better CLI for flaky pytest detection?",
                            "story_text": "Manual log parsing takes hours every week.",
                            "created_at": "2026-10-01T10:00:00Z",
                        }
                    ]
                },
            )
        if "api.github.com" in req.url:
            return FetchResponse(
                url=req.url,
                domain="api.github.com",
                status_code=200,
                json_data={
                    "items": [
                        {
                            "id": 555,
                            "full_name": "acme/pytest-flaky-watcher",
                            "description": "Detects flaky tests in CI workflows",
                            "topics": ["testing", "cli"],
                            "language": "Python",
                            "stargazers_count": 420,
                            "html_url": "https://github.com/acme/pytest-flaky-watcher",
                            "created_at": "2026-09-12T00:00:00Z",
                        }
                    ]
                },
            )
        if "yc-oss.github.io" in req.url:
            return FetchResponse(
                url=req.url,
                domain="yc-oss.github.io",
                status_code=200,
                json_data=[
                    {
                        "id": 42,
                        "name": "TraceFlow",
                        "one_liner": "Fast CI root-cause analyzer for engineering teams",
                        "long_description": "Automated flaky test clustering and PR feedback.",
                        "batch": "W25",
                        "industries": ["Developer Tools"],
                        "tags": ["devtools", "ci"],
                        "stage": "Active",
                        "url": "https://www.ycombinator.com/companies/traceflow",
                    }
                ],
            )
        return FetchResponse(url=req.url, domain="", status_code=404, error="Not found")


@pytest.mark.asyncio
async def test_scouts_collect_three_sources_via_m5() -> None:
    m5 = _MockM5()
    svc = ScoutService(m5_client=m5)  # type: ignore[arg-type]
    res = await svc.collect(
        ScoutCollectRequest(query="flaky ci", sources=["hackernews", "github", "yc"], limit_per_source=5)
    )
    assert res.counts_by_source == {"hackernews": 1, "github": 1, "yc": 1}
    assert len(res.cards) == 3
    assert all(url.startswith("https://") for url in m5.called_urls)
    assert {c.source for c in res.cards} == {"hackernews", "github", "yc"}
