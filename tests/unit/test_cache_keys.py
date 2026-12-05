"""Unit tests for M2 versioned cache keys and TTL cache."""

from __future__ import annotations

from services.profile_cache.src.cache import VersionedCache, build_verdict_cache_key


def test_cache_key_changes_when_any_version_changes() -> None:
    base = build_verdict_cache_key("idea_1", 1, 1, "r1", "w1", "kb@v1")
    assert base != build_verdict_cache_key("idea_1", 2, 1, "r1", "w1", "kb@v1")
    assert base != build_verdict_cache_key("idea_1", 1, 2, "r1", "w1", "kb@v1")
    assert base != build_verdict_cache_key("idea_1", 1, 1, "r2", "w1", "kb@v1")
    assert base != build_verdict_cache_key("idea_1", 1, 1, "r1", "w2", "kb@v1")
    assert base != build_verdict_cache_key("idea_1", 1, 1, "r1", "w1", "kb@v2")


def test_cache_hits_and_misses_tracked() -> None:
    cache = VersionedCache(redis_url="memory://")
    assert cache.backend == "memory"
    assert cache.get_json("missing") is None
    cache.set_json("k1", {"verdict": "GO"})
    assert cache.get_json("k1") == {"verdict": "GO"}
    stats = cache.stats()
    assert stats["hits"] == 1
    assert stats["misses"] == 1
    assert stats["hit_rate"] == 0.5
