"""Connection-time policy for requests to untrusted public information sources."""

from __future__ import annotations

import ipaddress
import socket
import time
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterator

import httpx

_PORTS = {"http": 80, "https": 443}
_MAX_BODY = 10 * 1024 * 1024
AddressResolver = Callable[..., list[tuple[object, ...]]]


def public_addresses(host: str, port: int, resolver: AddressResolver | None = None) -> list[str]:
    """Resolve once and reject the entire result if any address is outside public unicast."""
    try:
        addresses = [ipaddress.ip_address(host)]
    except ValueError:
        lookup = resolver or socket.getaddrinfo
        addresses = [
            ipaddress.ip_address(str(record[4][0]))
            for record in lookup(host, port)
            if len(record) >= 5 and isinstance(record[4], tuple) and record[4]
        ]
    if not addresses or any(
        not addr.is_global
        or addr.is_multicast
        or addr.is_reserved
        or (
            isinstance(addr, ipaddress.IPv6Address)
            and (addr.scope_id or addr.ipv4_mapped or addr.sixtofour or addr.teredo)
        )
        for addr in addresses
    ):
        raise ValueError("Target must resolve exclusively to public unicast addresses.")
    return list(dict.fromkeys(str(addr) for addr in sorted(addresses, key=lambda ip: ip.version)))


class _BoundedResponseStream(httpx.SyncByteStream):
    def __init__(self, stream: httpx.SyncByteStream, maximum: int, deadline: float) -> None:
        self._stream = stream
        self._maximum = maximum
        self._deadline = deadline

    def __iter__(self) -> Iterator[bytes]:
        size = 0
        for chunk in self._stream:
            if time.monotonic() > self._deadline:
                raise httpx.ReadTimeout("Outbound request exceeded its time budget.")
            size += len(chunk)
            if size > self._maximum:
                raise httpx.ReadError("Outbound response exceeded its size limit.")
            yield chunk

    def close(self) -> None:
        self._stream.close()


class PublicHTTPTransport(httpx.BaseTransport):
    """Connect to a validated numeric address and verify TLS for the original hostname."""

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_body_bytes: int = _MAX_BODY,
        resolver: AddressResolver | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._timeout = timeout_seconds
        self._max_body_bytes = max_body_bytes
        self._resolver = resolver
        # Pools key connections by destination IP after rewriting. Disable reuse.
        self._transport = transport or httpx.HTTPTransport(
            trust_env=False,
            limits=httpx.Limits(max_keepalive_connections=0),
        )

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        url = request.url
        port = _PORTS.get(url.scheme)
        if (
            port is None
            or url.port not in (None, port)
            or url.username
            or url.password
            or not url.host
        ):
            raise httpx.UnsupportedProtocol(
                "Outbound URL must use an HTTP(S) default port without credentials.",
                request=request,
            )
        deadline = time.monotonic() + self._timeout
        host = url.raw_host.decode("ascii")
        try:
            addresses = public_addresses(host, port, self._resolver)
        except (OSError, ValueError) as exc:
            raise httpx.ConnectError("Outbound address resolution or policy check failed.") from exc

        headers = httpx.Headers(request.headers)
        headers["Host"] = url.netloc.decode("ascii")
        headers["Accept-Encoding"] = "identity"
        for index, address in enumerate(addresses[:2]):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise httpx.ConnectTimeout("Outbound connection exceeded its time budget.")
            timeouts = request.extensions.get("timeout", {})
            extensions = {
                **request.extensions,
                "sni_hostname": host,
                "timeout": {
                    operation: min(remaining, timeouts.get(operation) or remaining)
                    for operation in ("connect", "read", "write", "pool")
                },
            }
            pinned = httpx.Request(
                request.method,
                url.copy_with(host=address),
                headers=headers,
                stream=request.stream,
                extensions=extensions,
            )
            try:
                response = self._transport.handle_request(pinned)
                break
            except (httpx.ConnectError, httpx.ConnectTimeout):
                if index == min(len(addresses), 2) - 1:
                    raise

        encoding = response.headers.get("content-encoding", "identity").lower().strip()
        if encoding not in {"", "identity"}:
            response.close()
            raise httpx.ReadError("Outbound response used an unsupported transfer encoding.")
        assert isinstance(response.stream, httpx.SyncByteStream)
        response.stream = _BoundedResponseStream(response.stream, self._max_body_bytes, deadline)
        return response

    def close(self) -> None:
        self._transport.close()


class _ExternalXMLTree(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ET.ParseError("External XML feeds cannot declare a document type.")


def parse_external_xml(payload: bytes) -> ET.Element:
    return ET.fromstring(payload, parser=ET.XMLParser(target=_ExternalXMLTree()))


def clean_external_text(value: str) -> str:
    """Normalize characters that PostgreSQL UTF-8 text and JSON cannot store."""
    return value.encode("utf-8", errors="replace").decode("utf-8").replace("\x00", " ")


def read_external_json(response: httpx.Response) -> object:
    def clean(value: object) -> object:
        if isinstance(value, str):
            return clean_external_text(value)
        if isinstance(value, list):
            return [clean(item) for item in value]
        if isinstance(value, dict):
            return {clean_external_text(key): clean(item) for key, item in value.items()}
        return value

    return clean(response.json())
