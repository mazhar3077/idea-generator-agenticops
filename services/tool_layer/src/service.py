"""M5 Tool Layer service: single controlled internet exit, robots, rate limits, cache, sanitization."""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import json
import os
import socket
import time
from typing import Any
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from pydantic import BaseModel, ConfigDict, Field

from services.profile_cache.src.cache import get_cache
from services.tool_layer.src.sanitizer import sanitize_html, sanitize_text

DEFAULT_ALLOWLIST: tuple[str, ...] = (
    "hacker-news.firebaseio.com",
    "hn.algolia.com",
    "api.github.com",
    "www.reddit.com",
    "old.reddit.com",
    "api.reddit.com",
    "yc-oss.github.io",
)

_USER_AGENT = "IdeaValidatorBot/1.0 (+https://github.com/mazhar3077/idea-generator-agenticops)"


class FetchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    params: dict[str, Any] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    timeout_sec: float = Field(default=10.0, gt=0.5, le=60.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    respect_robots: bool = True
    use_cache: bool = True
    cache_ttl_sec: int = Field(default=3600, ge=60, le=86400)


class FetchResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    domain: str
    status_code: int
    content_type: str = ""
    sanitized_text: str = ""
    json_data: Any = None
    cache_hit: bool = False
    injection_detected: bool = False
    matched_injection_rules: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    error: str | None = None


def _sanitize_recursive(obj: Any) -> tuple[Any, bool, list[str]]:
    detected = False
    rules: list[str] = []
    if isinstance(obj, str):
        res = sanitize_text(obj)
        return res.sanitized_text, res.injection_detected, res.matched_rules
    if isinstance(obj, list):
        out = []
        for item in obj:
            val, d, r = _sanitize_recursive(item)
            out.append(val)
            if d:
                detected = True
                rules.extend(r)
        return out, detected, sorted(set(rules))
    if isinstance(obj, dict):
        out_d: dict[str, Any] = {}
        for k, v in obj.items():
            val, d, r = _sanitize_recursive(v)
            out_d[str(k)] = val
            if d:
                detected = True
                rules.extend(r)
        return out_d, detected, sorted(set(rules))
    return obj, False, []


class ToolLayerService:
    """Controlled HTTP egress proxy with domain allow-list, robots.txt, rate limit, cache, sanitizer."""

    def __init__(self, allowlist: list[str] | None = None) -> None:
        env_allow = os.getenv("TOOL_ALLOWLIST", "")
        if allowlist is not None:
            self.allowlist = {d.strip().lower() for d in allowlist if d.strip()}
        elif env_allow.strip():
            self.allowlist = {d.strip().lower() for d in env_allow.split(",") if d.strip()}
        else:
            self.allowlist = set(DEFAULT_ALLOWLIST)

        self._last_request_at: dict[str, float] = {}
        self._domain_min_interval: dict[str, float] = {
            "api.github.com": 1.2,
            "www.reddit.com": 1.5,
            "hn.algolia.com": 0.25,
            "hacker-news.firebaseio.com": 0.1,
            "yc-oss.github.io": 0.2,
        }
        self._robots_cache: dict[str, tuple[float, RobotFileParser | None]] = {}
        self.stats: dict[str, int] = {
            "requests_total": 0,
            "cache_hits": 0,
            "blocked_domains": 0,
            "robots_blocked": 0,
            "blocked_injections": 0,
            "errors": 0,
        }

    def _validate_url(self, url: str) -> tuple[str, str]:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise PermissionError(f"Unsupported or invalid URL scheme/host: {url}")
        host = parsed.hostname.lower()
        # SSRF guard: block literal private/loopback/link-local IPs
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                raise PermissionError(f"Private/loopback IP blocked by Tool Layer: {host}")
        except ValueError:
            pass
        if host in ("localhost", "localhost.localdomain"):
            raise PermissionError(f"Loopback host blocked by Tool Layer: {host}")
        if host not in self.allowlist:
            self.stats["blocked_domains"] += 1
            raise PermissionError(f"Domain '{host}' is not in Tool Layer allow-list")
        origin = f"{parsed.scheme}://{parsed.netloc}"
        return host, origin

    async def _check_robots(self, client: httpx.AsyncClient, origin: str, url: str) -> bool:
        now = time.time()
        cached = self._robots_cache.get(origin)
        if cached and now - cached[0] < 3600:
            parser = cached[1]
            return True if parser is None else parser.can_fetch(_USER_AGENT, url)

        robots_url = f"{origin}/robots.txt"
        try:
            resp = await client.get(robots_url, headers={"User-Agent": _USER_AGENT}, timeout=4.0)
            if resp.status_code == 200:
                rp = RobotFileParser()
                rp.set_url(robots_url)
                rp.parse(resp.text.splitlines())
                self._robots_cache[origin] = (now, rp)
                return rp.can_fetch(_USER_AGENT, url)
            # 404/410 on JSON APIs means no robots restrictions published
            self._robots_cache[origin] = (now, None)
            return True
        except Exception:
            self._robots_cache[origin] = (now, None)
            return True

    async def _throttle(self, host: str) -> None:
        min_gap = self._domain_min_interval.get(host, 0.2)
        last = self._last_request_at.get(host, 0.0)
        elapsed = time.monotonic() - last
        if elapsed < min_gap:
            await asyncio.sleep(min_gap - elapsed)
        self._last_request_at[host] = time.monotonic()

    @staticmethod
    def _cache_key(req: FetchRequest) -> str:
        raw = json.dumps({"url": req.url, "params": req.params}, sort_keys=True)
        return f"m5:fetch:{hashlib.sha256(raw.encode()).hexdigest()[:24]}"

    async def fetch(
        self,
        req: FetchRequest,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> FetchResponse:
        t0 = time.perf_counter()
        self.stats["requests_total"] += 1

        try:
            host, origin = self._validate_url(req.url)
        except PermissionError as exc:
            self.stats["errors"] += 1
            return FetchResponse(
                url=req.url,
                domain=urlparse(req.url).hostname or "",
                status_code=403,
                error=str(exc),
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )

        # Optional DNS private-IP check when actually going over network (skip if mock transport)
        if transport is None:
            try:
                resolved = socket.gethostbyname(host)
                ip_obj = ipaddress.ip_address(resolved)
                if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                    self.stats["blocked_domains"] += 1
                    return FetchResponse(
                        url=req.url,
                        domain=host,
                        status_code=403,
                        error=f"Resolved private IP {resolved} blocked",
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
            except OSError:
                pass

        cache = get_cache()
        ckey = self._cache_key(req)
        if req.use_cache:
            cached_val = cache.get_json(ckey)
            if cached_val is not None:
                self.stats["cache_hits"] += 1
                cached_val["cache_hit"] = True
                cached_val["latency_ms"] = int((time.perf_counter() - t0) * 1000)
                return FetchResponse(**cached_val)

        headers = {"User-Agent": _USER_AGENT, **req.headers}
        client_kwargs: dict[str, Any] = {"timeout": req.timeout_sec, "follow_redirects": False}
        if transport is not None:
            client_kwargs["transport"] = transport

        async with httpx.AsyncClient(**client_kwargs) as client:
            if req.respect_robots:
                allowed = await self._check_robots(client, origin, req.url)
                if not allowed:
                    self.stats["robots_blocked"] += 1
                    return FetchResponse(
                        url=req.url,
                        domain=host,
                        status_code=403,
                        error=f"Blocked by robots.txt on {origin}",
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )

            last_err: str | None = None
            for attempt in range(req.max_retries + 1):
                await self._throttle(host)
                try:
                    resp = await client.get(req.url, params=req.params, headers=headers)
                    if resp.status_code in (429, 500, 502, 503, 504) and attempt < req.max_retries:
                        await asyncio.sleep(0.4 * (2**attempt))
                        continue

                    ctype = resp.headers.get("content-type", "")
                    if resp.status_code >= 400:
                        self.stats["errors"] += 1
                        return FetchResponse(
                            url=str(resp.url),
                            domain=host,
                            status_code=resp.status_code,
                            content_type=ctype,
                            error=f"HTTP {resp.status_code}",
                            latency_ms=int((time.perf_counter() - t0) * 1000),
                        )

                    json_data = None
                    sanitized_text = ""
                    injection_detected = False
                    matched_rules: list[str] = []

                    if "application/json" in ctype or resp.text.lstrip().startswith(("{", "[")):
                        try:
                            raw_json = resp.json()
                            json_data, injection_detected, matched_rules = _sanitize_recursive(raw_json)
                            sanitized_text = json.dumps(json_data)[:2000]
                        except Exception:
                            sres = sanitize_text(resp.text)
                            sanitized_text = sres.sanitized_text
                            injection_detected = sres.injection_detected
                            matched_rules = sres.matched_rules
                    elif "text/html" in ctype or "<html" in resp.text[:500].lower():
                        sres = sanitize_html(resp.text)
                        sanitized_text = sres.sanitized_text
                        injection_detected = sres.injection_detected
                        matched_rules = sres.matched_rules
                    else:
                        sres = sanitize_text(resp.text)
                        sanitized_text = sres.sanitized_text
                        injection_detected = sres.injection_detected
                        matched_rules = sres.matched_rules

                    if injection_detected:
                        self.stats["blocked_injections"] += 1

                    out = FetchResponse(
                        url=str(resp.url),
                        domain=host,
                        status_code=resp.status_code,
                        content_type=ctype,
                        sanitized_text=sanitized_text,
                        json_data=json_data,
                        cache_hit=False,
                        injection_detected=injection_detected,
                        matched_injection_rules=matched_rules,
                        latency_ms=int((time.perf_counter() - t0) * 1000),
                    )
                    if req.use_cache:
                        cache.set_json(ckey, out.model_dump(), ttl_seconds=req.cache_ttl_sec)
                    return out
                except (httpx.TimeoutException, httpx.TransportError) as exc:
                    last_err = f"{type(exc).__name__}: {exc}"
                    if attempt < req.max_retries:
                        await asyncio.sleep(0.4 * (2**attempt))
                        continue
            self.stats["errors"] += 1
            return FetchResponse(
                url=req.url,
                domain=host,
                status_code=504,
                error=last_err or "Request timeout",
                latency_ms=int((time.perf_counter() - t0) * 1000),
            )


_TOOL_LAYER: ToolLayerService | None = None


def get_tool_layer() -> ToolLayerService:
    global _TOOL_LAYER
    if _TOOL_LAYER is None:
        _TOOL_LAYER = ToolLayerService()
    return _TOOL_LAYER
