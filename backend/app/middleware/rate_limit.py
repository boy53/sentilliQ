"""Pure ASGI per-IP rate limiting middleware for analysis endpoints."""

from __future__ import annotations

import json
import math
import time
from collections import OrderedDict, deque
from collections.abc import Callable
from threading import Lock

from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.exceptions import build_error_payload
from app.schemas.errors import ErrorCode
from app.utils.context import generate_request_id, get_request_id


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
    ) -> None:
        self.app = app
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.protected_prefix = protected_prefix.rstrip("/")
        self.protected_paths = frozenset(protected_paths)
        self.request_id_header = request_id_header
        self._request_id_header_bytes = request_id_header.lower().encode("latin-1")
        self._clock = clock or time.monotonic
        self._lock = Lock()
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()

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

    def _check_and_record(self, client_ip: str) -> tuple[bool, int]:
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
            allowed, retry_after = self._check_and_record(client_ip)
            if not allowed:
                await self._send_rate_limit_response(send, scope=scope, retry_after=retry_after)
                return

        await self.app(scope, receive, send)
