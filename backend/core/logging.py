"""Structured JSON logging with redaction of secrets and PII.

Every log line is one JSON object containing at least ``timestamp``, ``level``,
``service`` and ``event`` (the event name), plus whatever context is bound
(``request_id``, ``event_id``, ``tenant_id``, ``latency_ms``, ...).

Values stored under the keys listed in :data:`REDACT_FIELDS` are replaced
before anything is rendered, at any nesting depth, so secrets and PII never
reach a log line. Records that originate in the standard library (uvicorn,
SQLAlchemy, ...) run through the same processors, so the whole process emits
one consistent shape.
"""

from __future__ import annotations

import logging
import re
import sys
from collections.abc import Mapping
from typing import TextIO

import structlog
from structlog.typing import EventDict, Processor, WrappedLogger

#: Field names whose values must never be written to a log line.
REDACT_FIELDS: frozenset[str] = frozenset(
    {
        "email",
        "phone",
        "address",
        "dob",
        "password",
        "token",
        "authorization",
        "raw_payload",
        "aws_access_key_id",
        "aws_secret_access_key",
        "session_token",
        "terraform_tfvars",
    }
)
REDACTED = "[REDACTED]"

#: Word fragments that mark any field name as sensitive, so names built from
#: the ones above (``opencode_api_token``, ``secret_access_key``, ...) are
#: masked as well.
REDACT_MARKERS: frozenset[str] = frozenset(
    {"secret", "passwd", "api_key", "access_key", "credentials", "private_key"}
)

_HANDLER_NAME = "accelerator.json"

# Attributes every logging.LogRecord carries. Foreign (stdlib) records are
# stripped of them so only meaningful fields remain.
_LOG_RECORD_ATTRIBUTES: frozenset[str] = frozenset(
    vars(logging.LogRecord("", 0, "", 0, "", (), None))
) | {"message"}

_NORMALISE = re.compile(r"[^a-z0-9]+")


def _contains_word(normalised: str, word: str) -> bool:
    return f"_{word}_" in f"_{normalised}_"


def _is_sensitive(key: object) -> bool:
    """True when the field name is, or contains as a whole word, a redacted name."""
    if not isinstance(key, str):
        return False
    normalised = "_".join(part for part in _NORMALISE.split(key.lower()) if part)
    return normalised in REDACT_FIELDS or any(
        _contains_word(normalised, name) for name in REDACT_FIELDS | REDACT_MARKERS
    )


def _redact_value(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            key: REDACTED if _is_sensitive(key) else _redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list | tuple):
        return [_redact_value(item) for item in value]
    return value


def redact_sensitive_fields(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """structlog processor: mask every value stored under a redacted field name."""
    for key in list(event_dict):
        event_dict[key] = REDACTED if _is_sensitive(key) else _redact_value(event_dict[key])
    return event_dict


def _merge_stdlib_extras(
    logger: WrappedLogger, method_name: str, event_dict: EventDict
) -> EventDict:
    """Copy fields attached with ``extra=`` on a stdlib log record into the event dict."""
    record = event_dict.get("_record")
    if isinstance(record, logging.LogRecord):
        for key, value in record.__dict__.items():
            if key not in _LOG_RECORD_ATTRIBUTES and key not in event_dict:
                event_dict[key] = value
    return event_dict


def _add_service_field(service: str) -> Processor:
    def add_service(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
        event_dict.setdefault("service", service)
        return event_dict

    return add_service


def configure_logging(
    level: str = "INFO",
    *,
    service: str = "observability-accelerator",
    stream: TextIO | None = None,
) -> None:
    """Route all logging, structlog and stdlib alike, to one JSON formatter on stdout.

    Handlers installed by earlier calls are replaced; handlers installed by
    anything else (pytest's caplog, for example) are left alone. ``stream``
    defaults to the current ``sys.stdout`` and exists so tests can capture the
    rendered lines without depending on pytest's stream swapping.
    """
    shared_processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        _add_service_field(service),
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        redact_sensitive_fields,
    ]

    structlog.configure(
        processors=[*shared_processors, structlog.stdlib.ProcessorFormatter.wrap_for_formatter],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=False,
    )

    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.set_name(_HANDLER_NAME)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            foreign_pre_chain=[_merge_stdlib_extras, *shared_processors],
            processors=[
                structlog.stdlib.ProcessorFormatter.remove_processors_meta,
                structlog.processors.JSONRenderer(),
            ],
        )
    )

    root = logging.getLogger()
    for existing in list(root.handlers):
        if existing.get_name() == _HANDLER_NAME:
            root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(level)

    # uvicorn installs its own handlers before the application is imported;
    # hand its records to the root handler instead so they are JSON too.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        library_logger = logging.getLogger(name)
        library_logger.handlers.clear()
        library_logger.propagate = True
