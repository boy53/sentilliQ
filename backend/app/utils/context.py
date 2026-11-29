"""Request correlation context helpers using contextvars."""

import re
from contextvars import ContextVar, Token
from uuid import uuid4

_request_id_ctx: ContextVar[str | None] = ContextVar("request_id", default=None)
REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")


def generate_request_id() -> str:
    """Return a newly generated UUID4 correlation identifier."""
    return str(uuid4())


def sanitize_request_id(value: str | None) -> str:
    """Validate an incoming request ID or return a newly generated UUID4."""
    if value is None:
        return generate_request_id()
    candidate = value.strip()
    if REQUEST_ID_PATTERN.fullmatch(candidate):
        return candidate
    return generate_request_id()


def get_request_id() -> str | None:
    """Return the active request ID bound to the current execution context."""
    return _request_id_ctx.get()


def set_request_id(request_id: str) -> Token[str | None]:
    """Bind a request ID to the current execution context."""
    return _request_id_ctx.set(request_id)


def reset_request_id(token: Token[str | None]) -> None:
    """Restore the previous request ID context state."""
    _request_id_ctx.reset(token)
