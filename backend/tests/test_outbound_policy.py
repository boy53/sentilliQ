"""Defensive transport and untrusted input handling regression tests."""

import xml.etree.ElementTree as ET

import httpx
import pytest
from app.services.outbound_http import PublicHTTPTransport, parse_external_xml, read_external_json


def _answers(*addresses: str):
    return lambda *_: [(None, None, None, "", (address, 443)) for address in addresses]


def test_pins_public_address_but_retains_original_http_and_tls_name() -> None:
    def inspect_request(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "1.1.1.1"
        assert request.headers["host"] == "public.example"
        assert request.extensions["sni_hostname"] == "public.example"
        assert request.headers["accept-encoding"] == "identity"
        return httpx.Response(200, text="page")

    transport = PublicHTTPTransport(
        timeout_seconds=5,
        resolver=_answers("1.1.1.1"),
        transport=httpx.MockTransport(inspect_request),
    )
    with httpx.Client(transport=transport) as client:
        response = client.get("https://public.example/article")
    assert response.text == "page"
    assert response.url.host == "public.example"


@pytest.mark.parametrize("address", ["127.0.0.1", "100.64.0.1", "2001:db8::1", "224.0.0.1"])
def test_mixed_public_and_non_public_resolution_refuses_connection(address: str) -> None:
    def unexpected(_: httpx.Request) -> httpx.Response:
        pytest.fail("The transport attempted a connection after a rejected resolution.")

    with (
        httpx.Client(
            transport=PublicHTTPTransport(
                timeout_seconds=5,
                resolver=_answers("1.1.1.1", address),
                transport=httpx.MockTransport(unexpected),
            )
        ) as client,
        pytest.raises(httpx.ConnectError),
    ):
        client.get("https://public.example/")


def test_caps_provider_content_and_sanitizes_json_and_xml() -> None:
    transport = PublicHTTPTransport(
        timeout_seconds=5,
        max_body_bytes=4,
        resolver=_answers("1.1.1.1"),
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, stream=httpx.ByteStream(b"12345"))
        ),
    )
    with httpx.Client(transport=transport) as client, pytest.raises(httpx.ReadError):
        client.get("https://public.example/")
    assert read_external_json(httpx.Response(200, json={"title": "bad\0value"})) == {
        "title": "bad value"
    }
    assert parse_external_xml(b"<rss/>").tag == "rss"
    with pytest.raises(ET.ParseError):
        parse_external_xml("<?xml version='1.0'?><!DOCTYPE rss><rss/>".encode("utf-16"))
