"""Domain exceptions.

Pure Python with no HTTP knowledge: the mapping to status codes and API error
codes lives in ``backend/interfaces/errors.py``. ``details`` carries
structured, API-safe context, for example the estimate and the cap of a
provisioning request that was rejected for cost.
"""

from __future__ import annotations

from collections.abc import Mapping


class DomainError(Exception):
    """Base class for every rule the domain enforces."""

    def __init__(self, message: str, *, details: Mapping[str, object] | None = None) -> None:
        super().__init__(message)
        self.details: dict[str, object] = dict(details or {})


class ValidationError(DomainError):
    """Input breaks a domain invariant that syntax checks cannot catch."""


class InvalidCredentialsError(DomainError):
    """No account matches the submitted email/password pair."""


class EmailTakenError(DomainError):
    """A registration asks for an address an account already owns."""


class TokenError(DomainError):
    """Base class for every problem with an issued token."""


class TokenInvalidError(TokenError):
    """The token is malformed, wrongly signed, or of the wrong type."""


class TokenExpiredError(TokenError):
    """The token's lifetime has passed."""


class TokenRevokedError(TokenError):
    """The token was consumed (rotation) or explicitly revoked (logout)."""


class ForbiddenError(DomainError):
    """Authenticated, but the account may not perform this action."""


class InactiveUserError(DomainError):
    """The account exists but has been disabled."""


class PolicyViolationError(DomainError):
    """The request conflicts with a configured policy (allowlist, approval flow)."""


class ResourceNotFoundError(DomainError):
    """The addressed aggregate does not exist (or is not visible to the tenant)."""


class AdvisoryUnavailableError(DomainError):
    """The advisory LLM could not produce a suggestion (disabled or upstream failure)."""


class EnrichmentError(DomainError):
    """An enrichment step failed for a reason the pipeline treats as terminal."""


class TriageError(DomainError):
    """A triage decision could not be produced or applied."""


class EscalationError(DomainError):
    """An escalation could not be triggered or resolved."""


class ComplianceError(DomainError):
    """A compliance rule was violated (audit, retention, legal hold)."""


class EventStreamError(DomainError):
    """The event backbone (outbox relay, Kafka) could not deliver an event."""


class ProvisioningError(DomainError):
    """A provisioning request is invalid or asks for an illegal state change."""


class CostCapExceededError(DomainError):
    """A plan's estimated monthly cost is above PROVISIONING_MONTHLY_COST_CAP."""

    def __init__(
        self,
        message: str,
        *,
        estimated_monthly_cost_dollars: float,
        monthly_cost_cap_dollars: float,
        resource_type: str,
    ) -> None:
        super().__init__(
            message,
            details={
                "estimated_monthly_cost_dollars": estimated_monthly_cost_dollars,
                "monthly_cost_cap_dollars": monthly_cost_cap_dollars,
                "resource_type": resource_type,
            },
        )


class TerraformExecutionError(DomainError):
    """A terraform plan or apply failed. Never retried automatically."""


class UnsupportedResourceTypeError(DomainError):
    """A resource type outside the approved, allowlisted modules."""

    def __init__(self, resource_type: str) -> None:
        super().__init__(
            f"{resource_type!r} is not an approved resource type",
            details={"resource_type": resource_type},
        )
