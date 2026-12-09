"""Unit tests for in-memory and Redis rate-limit backends."""

from __future__ import annotations

from app.middleware.rate_limit import (
    InMemoryRateLimitBackend,
    RedisRateLimitBackend,
    build_rate_limit_backend,
)


class _StubRedisClient:
    def __init__(self, allowed: bool, retry_after: int = 0) -> None:
        self.allowed = allowed
        self.retry_after = retry_after
        self.calls: list[tuple] = []

    def eval(self, script: str, numkeys: int, *args):  # noqa: ANN002, ANN201
        self.calls.append((script, numkeys, args))
        return (1 if self.allowed else 0), str(self.retry_after)


def test_in_memory_backend_enforces_window_and_retry_after() -> None:
    now = [1000.0]
    backend = InMemoryRateLimitBackend(
        max_requests=3,
        window_seconds=60,
        clock=lambda: now[0],
    )
    for _ in range(3):
        allowed, retry = backend.check_and_record("203.0.113.9")
        assert allowed is True
        assert retry == 0
    allowed, retry = backend.check_and_record("203.0.113.9")
    assert allowed is False
    assert retry >= 1

    other_allowed, _ = backend.check_and_record("198.51.100.4")
    assert other_allowed is True

    now[0] += 61
    recovered, _ = backend.check_and_record("203.0.113.9")
    assert recovered is True


def test_redis_backend_maps_script_results() -> None:
    allow_client = _StubRedisClient(allowed=True)
    backend = RedisRateLimitBackend(
        client=allow_client,
        max_requests=30,
        window_seconds=60,
        clock=lambda: 1_700_000_000.0,
    )
    allowed, retry = backend.check_and_record("203.0.113.9")
    assert allowed is True
    assert retry == 0
    assert len(allow_client.calls) == 1
    script, numkeys, args = allow_client.calls[0]
    assert numkeys == 1
    assert args[0] == "sentilliq:ratelimit:60:203.0.113.9"
    assert args[3] == 30
    assert "ZREMRANGEBYSCORE" in script

    deny_client = _StubRedisClient(allowed=False, retry_after=42)
    deny_backend = RedisRateLimitBackend(
        client=deny_client,
        max_requests=30,
        window_seconds=60,
    )
    denied, retry = deny_backend.check_and_record("203.0.113.9")
    assert denied is False
    assert retry == 42


def test_build_backend_defaults_to_memory() -> None:
    backend = build_rate_limit_backend(
        backend="memory",
        max_requests=30,
        window_seconds=60,
    )
    assert isinstance(backend, InMemoryRateLimitBackend)


def test_build_backend_falls_back_to_memory_when_redis_unreachable() -> None:
    backend = build_rate_limit_backend(
        backend="redis",
        max_requests=30,
        window_seconds=60,
        redis_url="redis://127.0.0.1:1/0",
    )
    assert isinstance(backend, InMemoryRateLimitBackend)
