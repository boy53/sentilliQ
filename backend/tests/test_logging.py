"""Unit tests for structured JSON logging and request ID context propagation."""

import json
import logging

import httpx
import pytest
from app.core.logging import JsonFormatter, RequestIDFilter, configure_logging
from app.utils.context import reset_request_id, set_request_id


def test_json_formatter_includes_request_id_metadata_and_extra_fields() -> None:
    """JsonFormatter emits single-line JSON with request_id, service, and custom extras."""
    formatter = JsonFormatter(service="test-api", environment="test")
    record_filter = RequestIDFilter()
    token = set_request_id("req-log-123")
    try:
        record = logging.LogRecord(
            name="app.test",
            level=logging.INFO,
            pathname=__file__,
            lineno=10,
            msg="Processed %s",
            args=("item",),
            exc_info=None,
        )
        record.http_status = 200
        assert record_filter.filter(record) is True
        rendered = formatter.format(record)
    finally:
        reset_request_id(token)

    payload = json.loads(rendered)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["message"] == "Processed item"
    assert payload["request_id"] == "req-log-123"
    assert payload["service"] == "test-api"
    assert payload["environment"] == "test"
    assert payload["http_status"] == 200
    assert "timestamp" in payload


def test_json_formatter_includes_exception_traceback() -> None:
    """Exceptions logged through JsonFormatter include a formatted exception string."""
    formatter = JsonFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        exc_info = sys.exc_info()

    record = logging.LogRecord(
        name="app.err",
        level=logging.ERROR,
        pathname=__file__,
        lineno=42,
        msg="Failure",
        args=(),
        exc_info=exc_info,
    )
    payload = json.loads(formatter.format(record))
    assert "ValueError: boom" in payload["exception"]


def test_configure_logging_replaces_handlers_without_duplication() -> None:
    """Repeated configure_logging calls keep exactly one root handler."""
    configure_logging(level="DEBUG", log_format="json", service="svc", environment="test")
    configure_logging(level="INFO", log_format="text", service="svc", environment="test")

    root_logger = logging.getLogger()
    assert len(root_logger.handlers) == 1
    assert root_logger.level == logging.INFO


def test_outbound_query_parameters_are_excluded_from_logs(
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging(level="DEBUG", log_format="json")
    transport = httpx.MockTransport(lambda _: httpx.Response(200))
    with httpx.Client(transport=transport) as client:
        response = client.get("https://provider.example/search", params={"q": "confidential-claim"})
    assert response.status_code == 200
    logging.getLogger("app.provider").warning("Provider failed with a sanitized status")
    output = capsys.readouterr().out
    assert "confidential-claim" not in output
    assert "Provider failed with a sanitized status" in output
