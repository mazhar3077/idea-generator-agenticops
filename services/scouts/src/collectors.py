"""M4 Scout Agents collectors — all internet access goes strictly through M5 Tool Layer."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field

from schemas import IdeaCard, utc_now_iso
from services.tool_layer.src.service import FetchRequest, FetchResponse, get_tool_layer

_NICHE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "devtools": ("cli", "sdk", "api", "git", "ci", "cd", "test", "debug", "lint", "docker", "kubernetes", "ide", "developer", "terminal", "devops"),
    "ai-agents": ("llm", "agent", "rag", "vector", "embedding", "prompt", "eval", "inference", "fine-tune", "copilot", "model"),
    "edtech": ("student", "course", "syllabus", "university", "study", "quiz", "tutor", "campus", "learning", "flashcard"),
    "productivity": ("workflow", "calendar", "notes", "invoice", "automation", "task", "meeting", "schedule", "bookmark"),
    "security": ("auth", "oauth", "vuln", "cve", "secret", "scan", "compliance", "rbac", "encrypt", "privacy"),
    "fintech": ("payment", "billing", "invoice", "ledger", "tax", "accounting", "stripe", "expense"),
    "healthtech": ("health", "clinic", "patient", "medical", "fitness", "sleep", "nutrition"),
    "data-infra": ("sql", "postgres", "sqlite", "etl", "warehouse", "pipeline", "analytics", "metrics", "observability"),
}


def infer_niche_tags(text: str, extra: list[str] | None = None) -> list[str]:
    lower = text.lower()
    tags: list[str] = []
    for tag, kws in _NICHE_KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(kw)}\b", lower) for kw in kws):
            tags.append(tag)
    for raw in extra or []:
        cleaned = re.sub(r"[^a-z0-9\-]+", "-", raw.lower()).strip("-")
        if cleaned and cleaned not in tags:
            tags.append(cleaned)
    return (tags or ["general"])[:6]


def _batch_to_iso(batch: str) -> str:
    m = re.match(r"^([WSF])(\d{2})$", (batch or "").strip().upper())
    if not m:
        return "2024-06-01T00:00:00+00:00"
    season, yr = m.group(1), 2000 + int(m.group(2))
    month = {"W": "02", "S": "07", "F": "10"}.get(season, "06")
    return f"{yr}-{month}-15T00:00:00+00:00"


class ScoutCollectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = "developer tools"
    sources: list[str] = Field(default_factory=lambda: ["hackernews", "github", "yc"])
    limit_per_source: int = Field(default=30, ge=1, le=2000)


class ScoutCollectResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    cards: list[IdeaCard]
    counts_by_source: dict[str, int]
    warnings: list[str] = Field(default_factory=list)


class M5GatewayClient:
    """Routes every external HTTP fetch through M5 Tool Layer (HTTP or in-process)."""

    def __init__(self) -> None:
        self.tool_layer_url = os.getenv("TOOL_LAYER_URL", "local")

    async def fetch(self, req: FetchRequest) -> FetchResponse:
        if self.tool_layer_url and self.tool_layer_url != "local":
            async with httpx.AsyncClient(timeout=req.timeout_sec + 5.0) as client:
                resp = await client.post(f"{self.tool_layer_url}/fetch", json=req.model_dump())
                if resp.status_code == 403:
                    return FetchResponse(
                        url=req.url,
                        domain="",
                        status_code=403,
                        error=resp.json().get("detail", "Blocked by Tool Layer"),
                    )
                resp.raise_for_status()
                return FetchResponse(**resp.json())
        return await get_tool_layer().fetch(req)


async def collect_hackernews(
    m5: M5GatewayClient,
    query: str,
    limit: int = 100,
    tags: tuple[str, ...] = ("ask_hn", "show_hn", "story"),
) -> tuple[list[IdeaCard], list[str]]:
    cards: dict[str, IdeaCard] = {}
    warnings: list[str] = []
    now = utc_now_iso()

    for tag in tags:
        if len(cards) >= limit:
            break
        page = 0
        while len(cards) < limit and page < 10:
            per_page = min(100, limit - len(cards))
            res = await m5.fetch(
                FetchRequest(
                    url="https://hn.algolia.com/api/v1/search_by_date",
                    params={
                        "query": query,
                        "tags": tag,
                        "hitsPerPage": per_page,
                        "page": page,
                    },
                    timeout_sec=12.0,
                )
            )
            if res.status_code != 200 or not isinstance(res.json_data, dict):
                warnings.append(f"hackernews({tag},p={page}): {res.error or res.status_code}")
                break
            hits = res.json_data.get("hits") or []
            if not hits:
                break
            for h in hits:
                oid = str(h.get("objectID") or "").strip()
                title = str(h.get("title") or "").strip()
                if not oid or not title:
                    continue
                story_text = str(h.get("story_text") or h.get("comment_text") or "").strip()
                summary = story_text[:280] if story_text else title
                cid = f"card_hn_{oid}"
                if cid in cards:
                    continue
                body = f"{title}. {story_text}".strip()
                cards[cid] = IdeaCard(
                    id=cid,
                    name=title[:180],
                    summary=summary,
                    problem=story_text[:400] if "ask hn" in title.lower() else "",
                    customer="developers & startup founders",
                    niche_tags=infer_niche_tags(body, [tag.replace("_", "-")]),
                    stage="idea" if tag == "ask_hn" else "launched",
                    source="hackernews",
                    url=str(h.get("url") or f"https://news.ycombinator.com/item?id={oid}"),
                    published_at=str(h.get("created_at") or now),
                    fetched_at=now,
                    text=body[:3000],
                )
            if len(hits) < per_page:
                break
            page += 1
    return list(cards.values())[:limit], warnings


async def collect_github(
    m5: M5GatewayClient,
    query: str,
    limit: int = 100,
) -> tuple[list[IdeaCard], list[str]]:
    cards: dict[str, IdeaCard] = {}
    warnings: list[str] = []
    now = utc_now_iso()
    headers: dict[str, str] = {"Accept": "application/vnd.github+json"}
    gh_token = os.getenv("GITHUB_TOKEN", "").strip()
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    per_page = min(100, limit)
    pages = max(1, (limit + per_page - 1) // per_page)
    for page in range(1, min(pages, 10) + 1):
        res = await m5.fetch(
            FetchRequest(
                url="https://api.github.com/search/repositories",
                params={"q": f"{query} stars:>15", "sort": "stars", "order": "desc", "per_page": per_page, "page": page},
                headers=headers,
                timeout_sec=15.0,
            )
        )
        if res.status_code != 200 or not isinstance(res.json_data, dict):
            warnings.append(f"github(p={page}): {res.error or res.status_code}")
            break
        items = res.json_data.get("items") or []
        if not items:
            break
        for repo in items:
            rid = repo.get("id")
            full_name = str(repo.get("full_name") or "").strip()
            if not rid or not full_name:
                continue
            desc = str(repo.get("description") or "").strip() or f"Open-source project {full_name}"
            topics = [str(t) for t in (repo.get("topics") or [])]
            lang = str(repo.get("language") or "")
            stars = int(repo.get("stargazers_count") or 0)
            cid = f"card_gh_{rid}"
            text = (
                f"{full_name}: {desc}. Language: {lang or 'multi'}. "
                f"Topics: {', '.join(topics[:6])}. GitHub stars: {stars}."
            )
            cards[cid] = IdeaCard(
                id=cid,
                name=full_name[:180],
                summary=desc[:280],
                problem=desc[:400],
                customer="software developers and engineering teams",
                niche_tags=infer_niche_tags(text, topics + ([lang] if lang else [])),
                stage="open-source",
                source="github",
                url=str(repo.get("html_url") or f"https://github.com/{full_name}"),
                published_at=str(repo.get("created_at") or now),
                fetched_at=now,
                text=text[:3000],
            )
            if len(cards) >= limit:
                break
        if len(cards) >= limit or len(items) < per_page:
            break
    return list(cards.values())[:limit], warnings


async def collect_yc(
    m5: M5GatewayClient,
    query: str = "",
    limit: int = 800,
) -> tuple[list[IdeaCard], list[str]]:
    cards: list[IdeaCard] = []
    warnings: list[str] = []
    now = utc_now_iso()

    res = await m5.fetch(
        FetchRequest(
            url="https://yc-oss.github.io/api/companies/all.json",
            timeout_sec=20.0,
            cache_ttl_sec=86400,
        )
    )
    if res.status_code != 200 or not isinstance(res.json_data, list):
        warnings.append(f"yc: {res.error or res.status_code}")
        return [], warnings

    q_terms = [t for t in query.lower().split() if len(t) > 2]
    rows: list[dict[str, Any]] = res.json_data

    # Prioritize matches to query first if query provided, then fill up to limit
    def score_match(row: dict[str, Any]) -> int:
        if not q_terms:
            return 0
        blob = f"{row.get('name', '')} {row.get('one_liner', '')} {row.get('long_description', '')} {' '.join(row.get('tags') or [])}".lower()
        return sum(1 for t in q_terms if t in blob)

    ordered = sorted(rows, key=score_match, reverse=True) if q_terms else rows

    for item in ordered:
        cid_raw = item.get("id") or item.get("slug") or item.get("name")
        name = str(item.get("name") or "").strip()
        one_liner = str(item.get("one_liner") or "").strip()
        long_desc = str(item.get("long_description") or "").strip()
        if not cid_raw or not name or not (one_liner or long_desc):
            continue
        slug = re.sub(r"[^a-z0-9_]+", "_", str(cid_raw).lower()).strip("_")
        cid = f"card_yc_{slug}"
        industries = [str(x) for x in (item.get("industries") or [])]
        tags = [str(x) for x in (item.get("tags") or [])]
        batch = str(item.get("batch") or "")
        body = f"{name} ({batch}): {one_liner}. {long_desc}".strip()
        cards.append(
            IdeaCard(
                id=cid,
                name=name[:180],
                summary=(one_liner or long_desc)[:280],
                problem=long_desc[:400] if long_desc else one_liner[:400],
                customer=", ".join(industries[:2]) or "startups & SMBs",
                niche_tags=infer_niche_tags(body, tags + industries),
                stage=str(item.get("stage") or "Active"),
                source="yc",
                url=str(item.get("url") or item.get("website") or f"https://www.ycombinator.com/companies/{item.get('slug', slug)}"),
                published_at=_batch_to_iso(batch),
                fetched_at=now,
                text=body[:3000],
            )
        )
        if len(cards) >= limit:
            break
    return cards, warnings


async def collect_reddit(
    m5: M5GatewayClient,
    query: str,
    limit: int = 50,
    subreddits: tuple[str, ...] = ("SaaS", "SideProject", "devtools"),
) -> tuple[list[IdeaCard], list[str]]:
    cards: dict[str, IdeaCard] = {}
    warnings: list[str] = []
    now = utc_now_iso()

    for sub in subreddits:
        if len(cards) >= limit:
            break
        res = await m5.fetch(
            FetchRequest(
                url=f"https://www.reddit.com/r/{sub}/search.json",
                params={"q": query, "restrict_sr": 1, "sort": "top", "limit": min(25, limit)},
                timeout_sec=10.0,
            )
        )
        if res.status_code != 200 or not isinstance(res.json_data, dict):
            warnings.append(f"reddit(r/{sub}): {res.error or res.status_code}")
            continue
        children = ((res.json_data.get("data") or {}).get("children") or [])
        for ch in children:
            post = ch.get("data") or {}
            pid = str(post.get("id") or "").strip()
            title = str(post.get("title") or "").strip()
            if not pid or not title:
                continue
            selftext = str(post.get("selftext") or "").strip()
            created_utc = float(post.get("created_utc") or 0)
            pub_iso = (
                datetime.fromtimestamp(created_utc, tz=UTC).isoformat()
                if created_utc > 0
                else now
            )
            cid = f"card_rd_{pid}"
            body = f"{title}. {selftext}".strip()
            cards[cid] = IdeaCard(
                id=cid,
                name=title[:180],
                summary=(selftext or title)[:280],
                problem=selftext[:400] if selftext else title,
                customer=f"r/{sub} community",
                niche_tags=infer_niche_tags(body, [sub.lower()]),
                stage="discussion",
                source="reddit",
                url=f"https://www.reddit.com{post.get('permalink', '')}" if post.get("permalink") else str(post.get("url") or "https://www.reddit.com"),
                published_at=pub_iso,
                fetched_at=now,
                text=body[:3000],
            )
            if len(cards) >= limit:
                break
    return list(cards.values())[:limit], warnings


class ScoutService:
    """Coordinates permitted official API collectors through M5 Tool Layer."""

    def __init__(self, m5_client: M5GatewayClient | None = None) -> None:
        self.m5 = m5_client or M5GatewayClient()

    async def collect(self, req: ScoutCollectRequest) -> ScoutCollectResponse:
        all_cards: dict[str, IdeaCard] = {}
        counts: dict[str, int] = {}
        warnings: list[str] = []

        for src in req.sources:
            src_l = src.strip().lower()
            if src_l == "hackernews":
                items, warns = await collect_hackernews(self.m5, req.query, req.limit_per_source)
            elif src_l == "github":
                items, warns = await collect_github(self.m5, req.query, req.limit_per_source)
            elif src_l == "yc":
                items, warns = await collect_yc(self.m5, req.query, req.limit_per_source)
            elif src_l == "reddit":
                items, warns = await collect_reddit(self.m5, req.query, req.limit_per_source)
            else:
                warnings.append(f"Unknown or unpermitted source '{src}' skipped.")
                continue

            counts[src_l] = len(items)
            warnings.extend(warns)
            for c in items:
                all_cards.setdefault(c.id, c)

        return ScoutCollectResponse(
            cards=list(all_cards.values()),
            counts_by_source=counts,
            warnings=warnings,
        )


_SCOUT_SERVICE: ScoutService | None = None


def get_scout_service() -> ScoutService:
    global _SCOUT_SERVICE
    if _SCOUT_SERVICE is None:
        _SCOUT_SERVICE = ScoutService()
    return _SCOUT_SERVICE
