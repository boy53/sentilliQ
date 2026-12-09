"""Shared SSRF-hardened outbound HTTP validation, DNS-pinned transport, and payload guards."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx
from httpcore._backends.sync import SyncBackend

from app.core.exceptions import (
    AppError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
)
from app.utils.uploads import reject_null_bytes
from shared.contracts.enums import ErrorCode

ALLOWED_URL_SCHEMES: frozenset[str] = frozenset({"http", "https"})
DEFAULT_ALLOWED_PORTS: frozenset[int] = frozenset({80, 443})
MAX_URL_LENGTH: int = 2048
_XML_UNSAFE_DECL_RE = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)
_XML_UNSAFE_TEXT_RE = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.IGNORECASE)

ResolverFn = Callable[..., list[tuple[Any, ...]]]


def is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True for any non-public IP (loopback, RFC1918, CGNAT, link-local, etc.)."""
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return (
        not ip_obj.is_global
        or ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def _is_forbidden_hostname(hostname: str) -> bool:
    return (
        hostname in {"localhost", "localhost.localdomain"}
        or hostname.endswith(".local")
        or hostname.endswith(".internal")
        or hostname.endswith(".localhost")
    )


def validate_public_url(
    raw_url: str,
    *,
    allow_private_targets: bool = False,
    allowed_ports: frozenset[int] = DEFAULT_ALLOWED_PORTS,
    resolver: ResolverFn | None = None,
    skip_dns: bool = False,
) -> tuple[str, tuple[str, ...]]:
    """Validate an HTTP(S) URL and return (normalized_url, resolved_ips)."""
    reject_null_bytes(raw_url, field_name="url")
    cleaned = raw_url.strip()
    if not cleaned:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must not be empty.",
        )
    if len(cleaned) > MAX_URL_LENGTH:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"URL exceeds maximum length of {MAX_URL_LENGTH} characters.",
        )
    if any(ch.isspace() for ch in cleaned):
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must not contain whitespace.",
        )

    parsed = urlsplit(cleaned)
    scheme = parsed.scheme.lower()
    if scheme not in ALLOWED_URL_SCHEMES:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Only http:// and https:// URLs are supported.",
        )
    if parsed.username is not None or parsed.password is not None:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="Embedded URL credentials are not permitted.",
        )

    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message="URL must include a valid hostname.",
        )

    port = parsed.port or (443 if scheme == "https" else 80)
    if not allow_private_targets and port not in allowed_ports:
        raise AppError(
            error_code=ErrorCode.VALIDATION_ERROR,
            status_code=422,
            message=f"URL destination port {port} is not permitted.",
        )

    resolved_ips: list[str] = []
    if not allow_private_targets:
        if _is_forbidden_hostname(hostname):
            raise AppError(
                error_code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                message="Private, loopback, or local network URLs are not permitted.",
            )
        try:
            literal_ip = ipaddress.ip_address(hostname)
        except ValueError:
            if not skip_dns:
                lookup = resolver or socket.getaddrinfo
                try:
                    addr_info = lookup(hostname, port)
                except OSError as exc:
                    raise AppError(
                        error_code=ErrorCode.VALIDATION_ERROR,
                        status_code=422,
                        message=f"Could not resolve hostname '{hostname}'.",
                    ) from exc
                seen: list[str] = []
                for entry in addr_info:
                    if len(entry) >= 5 and isinstance(entry[4], tuple) and entry[4]:
                        ip_text = str(entry[4][0]).split("%", 1)[0]
                        if ip_text not in seen:
                            seen.append(ip_text)
                if not seen:
                    raise AppError(
                        error_code=ErrorCode.VALIDATION_ERROR,
                        status_code=422,
                        message=f"Could not resolve hostname '{hostname}'.",
                    ) from None
                for ip_text in seen:
                    try:
                        ip_obj = ipaddress.ip_address(ip_text)
                    except ValueError as exc:
                        raise AppError(
                            error_code=ErrorCode.VALIDATION_ERROR,
                            status_code=422,
                            message=f"Could not resolve hostname '{hostname}'.",
                        ) from exc
                    if is_forbidden_ip(ip_obj):
                        raise AppError(
                            error_code=ErrorCode.VALIDATION_ERROR,
                            status_code=422,
                            message="Private, loopback, or local network URLs are not permitted.",
                        ) from None
                resolved_ips = seen
        else:
            if is_forbidden_ip(literal_ip):
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message="Private, loopback, or local network URLs are not permitted.",
                )
            resolved_ips = [str(literal_ip)]

    return parsed._replace(fragment="").geturl(), tuple(resolved_ips)


def resolve_and_validate_connect_ip(
    host: str,
    port: int,
    *,
    allow_private_targets: bool = False,
    allowed_ports: frozenset[int] = DEFAULT_ALLOWED_PORTS,
    resolver: ResolverFn | None = None,
) -> str:
    """Resolve and validate target host at TCP connect time to defeat DNS rebinding."""
    if allow_private_targets:
        return host
    if port not in allowed_ports:
        raise OSError(f"Blocked outbound port {port}.")
    cleaned_host = host.strip().lower().rstrip(".")
    if not cleaned_host or _is_forbidden_hostname(cleaned_host):
        raise OSError(f"Blocked outbound local/internal hostname '{host}'.")

    try:
        literal_ip = ipaddress.ip_address(cleaned_host)
    except ValueError:
        lookup = resolver or socket.getaddrinfo
        addr_info = lookup(cleaned_host, port)
        candidates: list[str] = []
        for entry in addr_info:
            if len(entry) >= 5 and isinstance(entry[4], tuple) and entry[4]:
                ip_text = str(entry[4][0]).split("%", 1)[0]
                if ip_text not in candidates:
                    candidates.append(ip_text)
        if not candidates:
            raise OSError(f"No DNS records returned for '{host}'.") from None
        for ip_text in candidates:
            ip_obj = ipaddress.ip_address(ip_text)
            if is_forbidden_ip(ip_obj):
                raise OSError(f"Blocked non-public IP '{ip_text}' resolved for '{host}'.") from None
        return candidates[0]

    if is_forbidden_ip(literal_ip):
        raise OSError(f"Blocked non-public IP literal '{host}'.")
    return str(literal_ip)


class PinnedSyncBackend(SyncBackend):
    """httpcore network backend that pins TCP connections to SSRF-validated global IPs."""

    def __init__(
        self,
        *,
        allow_private_targets: bool = False,
        allowed_ports: frozenset[int] = DEFAULT_ALLOWED_PORTS,
        resolver: ResolverFn | None = None,
    ) -> None:
        self._allow_private_targets = allow_private_targets
        self._allowed_ports = allowed_ports
        self._resolver = resolver

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Any = None,
    ) -> httpcore.NetworkStream:
        target_host = resolve_and_validate_connect_ip(
            host,
            port,
            allow_private_targets=self._allow_private_targets,
            allowed_ports=self._allowed_ports,
            resolver=self._resolver,
        )
        return super().connect_tcp(
            target_host,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )


def create_safe_http_client(
    *,
    timeout_seconds: float,
    connect_timeout_seconds: float | None = None,
    headers: dict[str, str] | None = None,
    allow_private_targets: bool = False,
    allowed_ports: frozenset[int] = DEFAULT_ALLOWED_PORTS,
    resolver: ResolverFn | None = None,
) -> httpx.Client:
    """Create an httpx.Client with trust_env=False, follow_redirects=False, and pinned DNS."""
    ssl_context = httpx.create_ssl_context(verify=True, trust_env=False)
    transport = httpx.HTTPTransport(verify=True, trust_env=False)
    transport._pool = httpcore.ConnectionPool(  # type: ignore[attr-defined]
        ssl_context=ssl_context,
        max_connections=10,
        max_keepalive_connections=5,
        network_backend=PinnedSyncBackend(
            allow_private_targets=allow_private_targets,
            allowed_ports=allowed_ports,
            resolver=resolver,
        ),
    )
    connect_timeout = (
        min(connect_timeout_seconds, timeout_seconds)
        if connect_timeout_seconds is not None
        else min(4.0, timeout_seconds)
    )
    return httpx.Client(
        timeout=httpx.Timeout(timeout_seconds, connect=connect_timeout),
        follow_redirects=False,
        trust_env=False,
        headers=headers,
        transport=transport,
    )


def stream_get_safe(
    client: httpx.Client,
    url: str,
    *,
    max_bytes: int,
    max_redirects: int = 5,
    allow_private_targets: bool = False,
    allowed_ports: frozenset[int] = DEFAULT_ALLOWED_PORTS,
    allowed_mimes: frozenset[str] | None = None,
    resolver: ResolverFn | None = None,
    url_allowed: Callable[[str], bool] | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[str, str, bytes]:
    """Stream-fetch URL with per-hop SSRF validation, MIME checks, and byte limits."""
    current_url, _ = validate_public_url(
        url,
        allow_private_targets=allow_private_targets,
        allowed_ports=allowed_ports,
        resolver=resolver,
    )
    for _ in range(max_redirects + 1):
        if url_allowed is not None and not url_allowed(current_url):
            raise AppError(
                error_code=ErrorCode.VALIDATION_ERROR,
                status_code=422,
                message="Target URL is outside the configured publisher.",
            )
        with client.stream(
            "GET",
            current_url,
            headers=headers,
            follow_redirects=False,
        ) as resp:
            if resp.is_redirect and "location" in resp.headers:
                next_raw = urljoin(current_url, resp.headers["location"])
                if url_allowed is not None and not url_allowed(next_raw):
                    raise AppError(
                        error_code=ErrorCode.VALIDATION_ERROR,
                        status_code=422,
                        message="Target URL redirected outside the configured publisher.",
                    )
                current_url, _ = validate_public_url(
                    next_raw,
                    allow_private_targets=allow_private_targets,
                    allowed_ports=allowed_ports,
                    resolver=resolver,
                )
                continue

            if resp.status_code >= 400:
                raise AppError(
                    error_code=ErrorCode.VALIDATION_ERROR,
                    status_code=422,
                    message=f"Target URL returned HTTP {resp.status_code}.",
                )

            raw_ct = resp.headers.get("content-type", "")
            media_type = raw_ct.split(";", 1)[0].strip().lower()
            if allowed_mimes is not None and media_type not in allowed_mimes:
                raise UnsupportedMediaTypeError(
                    message=(
                        f"URL returned non-HTML content type '{media_type or 'unknown'}'; "
                        "expected 'text/html'."
                    ),
                    details={"content_type": media_type or "unknown"},
                )

            declared_len = resp.headers.get("content-length")
            if declared_len and declared_len.isdigit() and int(declared_len) > max_bytes:
                raise PayloadTooLargeError(
                    max_bytes=max_bytes,
                    received_bytes=int(declared_len),
                    message=f"Target resource exceeds maximum allowed size of {max_bytes} bytes.",
                )

            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > max_bytes:
                    raise PayloadTooLargeError(
                        max_bytes=max_bytes,
                        received_bytes=total,
                        message=(
                            f"Target resource exceeds maximum allowed size of {max_bytes} bytes."
                        ),
                    )
                chunks.append(chunk)

            encoding = resp.encoding or "utf-8"
            return str(resp.url or current_url), f"{media_type};{encoding}", b"".join(chunks)

    raise AppError(
        error_code=ErrorCode.VALIDATION_ERROR,
        status_code=422,
        message="Target URL exceeded maximum redirect hops.",
    )


def is_safe_xml_payload(payload: bytes | str) -> bool:
    """Return True when an XML/RSS payload contains no NUL bytes or DTD/ENTITY declarations."""
    if isinstance(payload, bytes):
        if b"\x00" in payload:
            return False
        return _XML_UNSAFE_DECL_RE.search(payload) is None
    if "\x00" in payload:
        return False
    return _XML_UNSAFE_TEXT_RE.search(payload) is None


def strip_nul_bytes(text: str) -> str:
    """Remove NUL characters so external scraped content cannot trigger PostgreSQL DataError."""
    return text.replace("\x00", "") if "\x00" in text else text
