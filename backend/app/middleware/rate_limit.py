"""Pure ASGI per-IP rate limiting middleware for analysis endpoints.

Supports two interchangeable backends:

- ``memory`` (default): process-local sliding windows. Correct for a single
  worker process; windows reset when the process restarts.
- ``redis``: shared sliding windows via a Redis sorted set, safe for multiple
  replicas. Requires the optional ``redis`` extra and ``RATE_LIMIT_BACKEND=redis``.
"""

from __future__ import annotations

import json
import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from threading import Lock
from typing import Protocol

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.exceptions import build_error_payload
from app.schemas.errors import ErrorCode
from app.utils.context import generate_request_id, get_request_id

# Atomic sliding window: drop expired hits, count, record when under limit.
_REDIS_SLIDING_WINDOW_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])
local max_requests = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, 0, now - window_ms)
local count = redis.call('ZCARD', key)
if count >= max_requests then
  local oldest = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry_ms = window_ms
  if oldest[2] then
    retry_ms = math.max(1, (tonumber(oldest[2]) + window_ms) - now)
  end
  return {0, tostring(math.ceil(retry_ms / 1000))}
end
redis.call('ZADD', key, now, tostring(now) .. ':' .. tostring(math.random(1000000)))
redis.call('PEXPIRE', key, window_ms)
return {1, '0'}
"""


class RateLimitBackend(Protocol):
    """Shared contract for sliding-window request accounting."""

    def check_and_record(self, client_ip: str) -> tuple[bool, int]:
        """Return ``(allowed, retry_after_seconds)`` for one hit from ``client_ip``."""
        ...


class InMemoryRateLimitBackend:
    """Process-local sliding window (single worker / development)."""

    def __init__(
        self,
        *,
        max_requests: int,
        window_seconds: int,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock or time.monotonic
        self._lock = Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

    def check_and_record(self, client_ip: str) -> tuple[bool, int]:
        with self._lock:
            now = self._clock()
            cutoff = now - self.window_seconds
            while self._buckets:
                oldest = next(iter(self._buckets.values()))
                if oldest[-1] > cutoff:
                    break
                self._buckets.popitem(last=False)

            bucket = self._buckets.setdefault(client_ip, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, int(math.ceil((bucket[0] + self.window_seconds) - now)))
                return False, retry_after
            bucket.append(now)
            self._buckets.move_to_end(client_ip)
            return True, 0


class RedisRateLimitBackend:
    """Shared sliding window across replicas via a Redis sorted set.

    ``client`` is any object exposing ``eval(script, numkeys, *keys_and_args)``
    compatible with redis-py (injectable for tests).
    """

    def __init__(
        self,
        *,
        client: object,
        max_requests: int,
        window_seconds: int,
        key_prefix: str = "sentilliq:ratelimit",
        clock: Callable[[], float] | None = None,
    ) -> None:
        self._client = client
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.key_prefix = key_prefix
        self._clock = clock or time.time

    def check_and_record(self, client_ip: str) -> tuple[bool, int]:
        key = f"{self.key_prefix}:{self.window_seconds}:{client_ip}"
        now_ms = int(self._clock() * 1000)
        allowed_ms, retry_ms = self._client.eval(  # type: ignore[attr-defined]
            _REDIS_SLIDING_WINDOW_SCRIPT,
            1,
            key,
            now_ms,
            self.window_seconds * 1000,
            self.max_requests,
        )
        allowed = int(allowed_ms) == 1
        return allowed, int(retry_ms)


def build_rate_limit_backend(
    *,
    backend: str,
    max_requests: int,
    window_seconds: int,
    redis_url: str | None = None,
    logger: object | None = None,
) -> RateLimitBackend:
    """Resolve the configured backend, falling back to memory when Redis is unusable."""
    if backend == "redis":
        try:
            import redis
        except ImportError:
            if logger is not None:
                logger.warning(
                    "RATE_LIMIT_BACKEND=redis but the redis package is not installed; "
                    "falling back to the in-memory rate limiter."
                )
        else:
            try:
                client = redis.Redis.from_url(
                    redis_url or "redis://localhost:6379/0",
                    socket_connect_timeout=2,
                    socket_timeout=2,
                )
                client.ping()
            except Exception as exc:  # noqa: BLE001 - any connectivity issue must not block startup
                if logger is not None:
                    logger.warning(
                        "Redis rate-limit backend unreachable; falling back to in-memory.",
                        extra={"error_type": type(exc).__name__},
                    )
            else:
                return RedisRateLimitBackend(
                    client=client,
                    max_requests=max_requests,
                    window_seconds=window_seconds,
                )
    return InMemoryRateLimitBackend(
        max_requests=max_requests,
        window_seconds=window_seconds,
    )


class AnalyzeRateLimitMiddleware:
    """Enforce a sliding-window per-IP request limit on POST analysis endpoints."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_requests: int = 30,
        window_seconds: int = 60,
        protected_prefix: str = "/api/v1/analyze",
        protected_paths: tuple[str, ...] = (),
        request_id_header: str = "X-Request-ID",
        clock: Callable[[], float] | None = None,
        backend: RateLimitBackend | None = None,
    ) -> None:
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.protected_prefix = protected_prefix.rstrip("/")
        self.protected_paths = frozenset(protected_paths)
        self.request_id_header = request_id_header
        self._request_id_header_bytes = request_id_header.lower().encode("latin-1")
        self._backend: RateLimitBackend = backend or InMemoryRateLimitBackend(
            max_requests=max_requests,
            window_seconds=window_seconds,
            clock=clock,
        )

    def _resolve_request_id(self, scope: Scope) -> str:
        state = scope.get("state")
        if isinstance(state, dict):
            state_id = state.get("request_id")
            if isinstance(state_id, str) and state_id:
                return state_id
        return get_request_id() or generate_request_id()

    def _resolve_client_ip(self, scope: Scope) -> str:
        # The ASGI server normalizes proxy headers for explicitly trusted peers.
        client = scope.get("client")
        if isinstance(client, tuple | list) and client and isinstance(client[0], str) and client[0]:
            return client[0]
        return "unknown"

    async def _send_rate_limit_response(
        self,
        send: Send,
        *,
        scope: Scope,
        retry_after: int,
    ) -> None:
        request_id = self._resolve_request_id(scope)
        payload = build_error_payload(
            code=ErrorCode.RATE_LIMIT_EXCEEDED,
            message=(
                f"Rate limit exceeded: maximum {self.max_requests} analyses per "
                f"{self.window_seconds} seconds."
            ),
            retryable=True,
            details={
                "limit": self.max_requests,
                "window_seconds": self.window_seconds,
                "retry_after_seconds": retry_after,
            },
            request_id=request_id,
        )
        body = json.dumps(payload).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"retry-after", str(retry_after).encode("ascii")),
            (self._request_id_header_bytes, request_id.encode("latin-1")),
        ]
        await send({"type": "http.response.start", "status": 429, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "")).upper()
        path = str(scope.get("path", ""))
        if method == "POST" and (
            path in self.protected_paths
            or path == self.protected_prefix
            or path.startswith(f"{self.protected_prefix}/")
        ):
            client_ip = self._resolve_client_ip(scope)
            allowed, retry_after = self._backend.check_and_record(client_ip)
            if not allowed:
                await self._send_rate_limit_response(send, scope=scope, retry_after=retry_after)
                return

        await self.app(scope, receive, send)
