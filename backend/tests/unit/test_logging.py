"""The JSON logging pipeline and its redaction."""

from __future__ import annotations

import io
import json
import logging

import structlog

from backend.core.logging import REDACT_FIELDS, REDACTED


def _records(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line.strip()]


def _logger() -> structlog.stdlib.BoundLogger:
    return structlog.stdlib.get_logger()


def test_log_lines_are_json_with_the_required_fields(json_logs: io.StringIO) -> None:
    structlog.contextvars.bind_contextvars(request_id="req-1")

    _logger().info("event_ingested", event_id="evt-1", tenant_id="tenant-1", latency_ms=12)

    structlog.contextvars.unbind_contextvars("request_id")
    record = _records(json_logs)[0]
    assert record["event"] == "event_ingested"
    assert record["level"] == "info"
    assert record["service"] == "accelerator-test"
    assert record["request_id"] == "req-1"
    assert record["event_id"] == "evt-1"
    assert record["tenant_id"] == "tenant-1"
    assert record["latency_ms"] == 12
    assert str(record["timestamp"]).endswith("Z")


def test_every_redacted_field_is_masked(json_logs: io.StringIO) -> None:
    _logger().info(
        "user_login",
        **{field: f"value-of-{field}" for field in REDACT_FIELDS},
    )

    record = _records(json_logs)[0]
    for field in REDACT_FIELDS:
        assert record[field] == REDACTED
    assert "value-of-password" not in json_logs.getvalue()


def test_field_names_are_matched_word_by_word(json_logs: io.StringIO) -> None:
    _logger().info(
        "outbound_call",
        **{"Authorization": "Bearer top-secret", "X-Api-Token": "abc", "max_tokens": 4000},
    )

    record = _records(json_logs)[0]
    assert record["Authorization"] == REDACTED
    assert record["X-Api-Token"] == REDACTED
    assert record["max_tokens"] == 4000
    assert "top-secret" not in json_logs.getvalue()
    assert "abc" not in json_logs.getvalue()


def test_redaction_reaches_nested_structures(json_logs: io.StringIO) -> None:
    _logger().info(
        "provider_call",
        headers={"Authorization": "Bearer top-secret", "X-Trace": "keep-me"},
        items=[{"password": "hunter2"}, {"note": "plain"}],
    )

    record = _records(json_logs)[0]
    assert record["headers"] == {"Authorization": REDACTED, "X-Trace": "keep-me"}
    assert record["items"] == [{"password": REDACTED}, {"note": "plain"}]
    assert "hunter2" not in json_logs.getvalue()
    assert "top-secret" not in json_logs.getvalue()


def test_stdlib_records_use_the_same_pipeline(json_logs: io.StringIO) -> None:
    logging.getLogger("uvicorn.error").info("Started server %s", "worker", extra={"token": "abc"})

    record = _records(json_logs)[0]
    assert record["event"] == "Started server worker"
    assert record["level"] == "info"
    assert record["token"] == REDACTED
    assert "service" in record
    assert "args" not in record
    assert "pathname" not in record


def test_exceptions_are_rendered_into_the_log_line(json_logs: io.StringIO) -> None:
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        _logger().exception("step_failed", step="plan")

    record = _records(json_logs)[0]
    assert record["level"] == "error"
    assert "RuntimeError: boom" in str(record["exception"])


def test_unbound_keys_are_left_alone(json_logs: io.StringIO) -> None:
    _logger().info("triage_decided", decision="auto_close", policy_version="v1")

    record = _records(json_logs)[0]
    assert record["decision"] == "auto_close"
    assert record["policy_version"] == "v1"
