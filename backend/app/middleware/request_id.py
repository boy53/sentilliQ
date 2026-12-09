"""Pure ASGI middleware assigning correlation request IDs and logging access."""

import time
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import get_logger
from app.utils.context import reset_request_id, sanitize_request_id, set_request_id

logger = get_logger("app.access")


class RequestIDMiddleware:
    """Attach a sanitized X-Request-ID to every HTTP request, log context, and response."""

    def __init__(self, app: ASGIApp, header_name: str = "X-Request-ID") -> None:
        self.app = app
        self.header_name = header_name
        self._header_name_lower = header_name.lower().encode("latin-1")

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming_value: str | None = None
        for key, value in scope.get("headers", []):
            if key.lower() == self._header_name_lower:
                incoming_value = value.decode("latin-1", errors="ignore")
                break

        request_id = sanitize_request_id(incoming_value)
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["request_id"] = request_id

        token = set_request_id(request_id)
        started_at = time.perf_counter()
        status_code = 500
        completed_cleanly = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message.get("status", 500))
                raw_headers: list[tuple[bytes, bytes]] = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.lower() != self._header_name_lower
                ]
                security_headers = (
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"strict-transport-security", b"max-age=31536000; includeSubDomains"),
                )
                present = {name.lower() for name, _ in raw_headers}
                raw_headers.extend(
                    (key, value) for key, value in security_headers if key not in present
                )
                raw_headers.append((self._header_name_lower, request_id.encode("latin-1")))
                message["headers"] = raw_headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
            completed_cleanly = True
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000.0, 2)
            client: Any = scope.get("client")
            client_ip = client[0] if isinstance(client, tuple | list) and client else None
            log_extra = {
                "http_method": scope.get("method", "UNKNOWN"),
                "http_path": scope.get("path", "/"),
                "status_code": status_code if completed_cleanly else 500,
                "duration_ms": duration_ms,
                "client_ip": client_ip,
            }
            logger.info("HTTP request completed", extra=log_extra)
            reset_request_id(token)
