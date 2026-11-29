"""Pure ASGI middleware enforcing maximum HTTP request body sizes."""

import json

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.exceptions import PayloadTooLargeError, build_error_payload
from app.schemas.errors import ErrorCode
from app.utils.context import generate_request_id, get_request_id


class UploadSizeLimitMiddleware:
    """Reject oversized request payloads early using Content-Length and streamed byte checks."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_body_bytes: int,
        request_id_header: str = "X-Request-ID",
    ) -> None:
        self.app = app
        self.max_body_bytes = max_body_bytes
        self.request_id_header = request_id_header
        self._request_id_header_bytes = request_id_header.lower().encode("latin-1")

    def _resolve_request_id(self, scope: Scope) -> str:
        state = scope.get("state")
        if isinstance(state, dict):
            state_id = state.get("request_id")
            if isinstance(state_id, str) and state_id:
                return state_id
        return get_request_id() or generate_request_id()

    async def _send_error_response(
        self,
        send: Send,
        *,
        scope: Scope,
        status_code: int,
        error_code: ErrorCode,
        message: str,
        details: dict[str, str | int | float | bool | None] | None = None,
    ) -> None:
        request_id = self._resolve_request_id(scope)
        payload = build_error_payload(
            code=error_code,
            message=message,
            retryable=False,
            details=details,
            request_id=request_id,
        )
        body = json.dumps(payload).encode("utf-8")
        headers = [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode("ascii")),
            (self._request_id_header_bytes, request_id.encode("latin-1")),
        ]
        await send({"type": "http.response.start", "status": status_code, "headers": headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_length_raw: str | None = None
        for key, value in scope.get("headers", []):
            if key.lower() == b"content-length":
                content_length_raw = value.decode("latin-1", errors="ignore").strip()
                break

        if content_length_raw is not None:
            try:
                content_length = int(content_length_raw)
            except ValueError:
                await self._send_error_response(
                    send,
                    scope=scope,
                    status_code=400,
                    error_code=ErrorCode.VALIDATION_ERROR,
                    message="Invalid Content-Length header.",
                )
                return

            if content_length < 0:
                await self._send_error_response(
                    send,
                    scope=scope,
                    status_code=400,
                    error_code=ErrorCode.VALIDATION_ERROR,
                    message="Content-Length header must be non-negative.",
                )
                return

            if content_length > self.max_body_bytes:
                await self._send_error_response(
                    send,
                    scope=scope,
                    status_code=413,
                    error_code=ErrorCode.PAYLOAD_TOO_LARGE,
                    message=(
                        f"Request body exceeds maximum allowed size of {self.max_body_bytes} bytes."
                    ),
                    details={
                        "max_bytes": self.max_body_bytes,
                        "received_bytes": content_length,
                    },
                )
                return

        bytes_received = 0
        response_started = False

        async def limited_receive() -> Message:
            nonlocal bytes_received
            message = await receive()
            if message["type"] == "http.request":
                chunk = message.get("body", b"")
                bytes_received += len(chunk)
                if bytes_received > self.max_body_bytes:
                    raise PayloadTooLargeError(
                        max_bytes=self.max_body_bytes,
                        received_bytes=bytes_received,
                    )
            return message

        async def tracked_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except PayloadTooLargeError as exc:
            if response_started:
                raise
            await self._send_error_response(
                send,
                scope=scope,
                status_code=exc.status_code,
                error_code=exc.error_code,
                message=exc.message,
                details=exc.details,
            )
