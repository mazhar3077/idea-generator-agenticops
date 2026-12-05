"""Version-aware cache manager (Redis with deterministic in-memory TTL fallback)."""

from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any

import redis


def build_verdict_cache_key(
    idea_id: str,
    idea_version: int,
    profile_version: int,
    rubric_version: str,
    engine_config_version: str,
    kb_collection_version: str,
) -> str:
    """Build versioned cache key so config/profile/rubric changes never return stale verdicts."""
    return (
        f"verdict:{idea_id}:iv{idea_version}:pv{profile_version}"
        f":rv{rubric_version}:ev{engine_config_version}:kb{kb_collection_version}"
    )


def build_retrieval_cache_key(query_and_filters: dict[str, Any], kb_collection_version: str) -> str:
    digest = hashlib.sha256(json.dumps(query_and_filters, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    return f"retrieval:{digest}:kb{kb_collection_version}"


class VersionedCache:
    """Redis cache wrapper with graceful in-memory TTL fallback for local development."""

    def __init__(self, redis_url: str | None = None, ttl_seconds: int = 1800) -> None:
        self.redis_url = redis_url or os.getenv("REDIS_URL", "")
        self.ttl_seconds = ttl_seconds
        self._memory: dict[str, tuple[float, str]] = {}
        self.hits = 0
        self.misses = 0
        self._client: redis.Redis | None = None
        if self.redis_url and not self.redis_url.startswith("memory://"):
            try:
                client = redis.Redis.from_url(self.redis_url, decode_responses=True, socket_timeout=0.5)
                client.ping()
                self._client = client
            except Exception:
                self._client = None

    @property
    def backend(self) -> str:
        return "redis" if self._client is not None else "memory"

    def get_json(self, key: str) -> Any | None:
        raw: str | None = None
        if self._client is not None:
            try:
                raw = self._client.get(key)  # type: ignore[assignment]
            except Exception:
                raw = None
        else:
            entry = self._memory.get(key)
            if entry is not None:
                exp, val = entry
                if exp > time.time():
                    raw = val
                else:
                    self._memory.pop(key, None)
        if raw is None:
            self.misses += 1
            return None
        self.hits += 1
        return json.loads(raw)

    def set_json(self, key: str, value: Any, ttl_seconds: int | None = None) -> None:
        ttl = ttl_seconds or self.ttl_seconds
        encoded = json.dumps(value)
        if self._client is not None:
            try:
                self._client.setex(key, ttl, encoded)
                return
            except Exception:
                pass
        self._memory[key] = (time.time() + ttl, encoded)

    def stats(self) -> dict[str, Any]:
        total = self.hits + self.misses
        return {
            "backend": self.backend,
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": round(self.hits / total, 4) if total else 0.0,
        }


_CACHE_INSTANCE: VersionedCache | None = None


def get_cache() -> VersionedCache:
    global _CACHE_INSTANCE
    if _CACHE_INSTANCE is None:
        _CACHE_INSTANCE = VersionedCache()
    return _CACHE_INSTANCE
