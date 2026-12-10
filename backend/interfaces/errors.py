"""Uniform error envelope and the mapping from domain exceptions to HTTP.

Every error response has the same shape::

    {"error": {"code": "<stable machine code>", "message": "<safe text>",
               "request_id": "<id>", "details": {...}}}

``details`` is present only when the error carries structured context (for
example the estimate and the cap of a request rejected for cost). Stack
traces and internal messages never leave the process: an unexpected exception
is logged with full context and answered with a generic message.
"""

from __future__ import annotations

from typing import cast

import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from starlette.types import ExceptionHandler

from backend.domain.exceptions import (
    AdvisoryUnavailableError,
    ComplianceError,
    CostCapExceededError,
    DomainError,
    EmailTakenError,
    EnrichmentError,
    EscalationError,
    EventStreamError,
    ForbiddenError,
    InactiveUserError,
    InvalidCredentialsError,
    PolicyViolationError,
    ProvisioningError,
    ResourceNotFoundError,
    TerraformExecutionError,
    TokenError,
    TokenExpiredError,
    TokenInvalidError,
    TokenRevokedError,
    TriageError,
    UnsupportedResourceTypeError,
    ValidationError,
)
from backend.interfaces.middleware.request_id import get_request_id

logger = structlog.stdlib.get_logger()

# Domain exception class -> (HTTP status, API error code). HTTP knowledge stays
# here; the domain exceptions themselves carry none.
_DOMAIN_ERRORS: dict[type[DomainError], tuple[int, str]] = {
    ValidationError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "validation_error"),
    PolicyViolationError: (status.HTTP_400_BAD_REQUEST, "policy_violation"),
    ResourceNotFoundError: (status.HTTP_404_NOT_FOUND, "resource_not_found"),
    EmailTakenError: (status.HTTP_409_CONFLICT, "email_taken"),
    InvalidCredentialsError: (status.HTTP_401_UNAUTHORIZED, "invalid_credentials"),
    TokenInvalidError: (status.HTTP_401_UNAUTHORIZED, "invalid_token"),
    TokenExpiredError: (status.HTTP_401_UNAUTHORIZED, "token_expired"),
    TokenRevokedError: (status.HTTP_401_UNAUTHORIZED, "token_revoked"),
    TokenError: (status.HTTP_401_UNAUTHORIZED, "invalid_token"),
    ForbiddenError: (status.HTTP_403_FORBIDDEN, "forbidden"),
    InactiveUserError: (status.HTTP_403_FORBIDDEN, "inactive_user"),
    AdvisoryUnavailableError: (status.HTTP_503_SERVICE_UNAVAILABLE, "advisory_unavailable"),
    EnrichmentError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "enrichment_error"),
    TriageError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "triage_error"),
    EscalationError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "escalation_error"),
    ComplianceError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "compliance_error"),
    EventStreamError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "event_stream_error"),
    ProvisioningError: (status.HTTP_400_BAD_REQUEST, "provisioning_error"),
    CostCapExceededError: (status.HTTP_422_UNPROCESSABLE_CONTENT, "cost_cap_exceeded"),
    TerraformExecutionError: (status.HTTP_500_INTERNAL_SERVER_ERROR, "terraform_execution_error"),
    UnsupportedResourceTypeError: (
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        "unsupported_resource_type",
    ),
}
_DEFAULT_DOMAIN_ERROR: tuple[int, str] = (
    status.HTTP_500_INTERNAL_SERVER_ERROR,
    "domain_error",
)

_STATUS_CODES: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "bad_request",
    status.HTTP_401_UNAUTHORIZED: "unauthorized",
    status.HTTP_403_FORBIDDEN: "forbidden",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_405_METHOD_NOT_ALLOWED: "method_not_allowed",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "unprocessable_entity",
    status.HTTP_429_TOO_MANY_REQUESTS: "rate_limited",
}


class ErrorBody(BaseModel):
    code: str
    message: str
    request_id: str
    details: dict[str, object] | None = None


class ErrorEnvelope(BaseModel):
    error: ErrorBody


def _lookup_domain_error(cls: type[DomainError]) -> tuple[int, str]:
    for klass in cls.__mro__:
        if klass in _DOMAIN_ERRORS:
            return _DOMAIN_ERRORS[klass]
    return _DEFAULT_DOMAIN_ERROR


def _envelope(
    status_code: int,
    request: Request,
    *,
    code: str,
    message: str,
    details: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            request_id=getattr(request.state, "request_id", get_request_id() or ""),
            details=details,
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(exclude_none=True),
        headers=headers,
    )


def domain_error_handler(request: Request, exc: DomainError) -> JSONResponse:
    status_code, code = _lookup_domain_error(type(exc))
    logger.info("request_rejected", code=code, status=status_code, path=request.url.path)
    return _envelope(
        status_code,
        request,
        code=code,
        message=str(exc),
        details=exc.details or None,
    )


def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return _envelope(
        exc.status_code,
        request,
        code=_STATUS_CODES.get(exc.status_code, "http_error"),
        message=message,
        headers=dict(exc.headers) if exc.headers else None,
    )


def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Deliberately omits the rejected input: it may contain a password or other PII.
    errors = [
        {
            "loc": [str(part) for part in error.get("loc", ())],
            "msg": str(error.get("msg", "")),
            "type": str(error.get("type", "")),
        }
        for error in exc.errors()
    ]
    return _envelope(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        request,
        code="invalid_request",
        message="Request validation failed.",
        details={"errors": errors},
    )


def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("unhandled_exception", path=request.url.path)
    return internal_error_response(request)


def internal_error_response(request: Request) -> JSONResponse:
    """The one answer to an unexpected failure, shared with the catch-all middleware."""
    return _envelope(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        request,
        code="internal_error",
        message="Internal server error.",
    )


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, cast(ExceptionHandler, domain_error_handler))
    app.add_exception_handler(
        StarletteHTTPException, cast(ExceptionHandler, http_exception_handler)
    )
    app.add_exception_handler(
        RequestValidationError, cast(ExceptionHandler, validation_error_handler)
    )
    app.add_exception_handler(Exception, unhandled_exception_handler)
