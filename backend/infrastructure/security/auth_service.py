"""The security adapters: Argon2id hashing and JWTs behind the application ports.

The cryptography itself lives in :mod:`backend.core.security` and the error
vocabulary in :mod:`backend.domain.exceptions`. This module joins the two,
because only an adapter may speak both - the application layer sees the ports
and the domain errors, never the primitives.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID

from backend.application.ports import TokenClaims, TokenKind
from backend.core import security
from backend.domain.exceptions import TokenExpiredError, TokenInvalidError
from backend.domain.user import ROLES, Role

#: The claim in which ``core.security`` stores the token kind.
_TYPE_CLAIM = "type"

_DUMMY_HASH: str | None = None


def _dummy_hash() -> str:
    """A real Argon2id hash, computed once and reused for timing equalisation."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = security.hash_password("timing-equaliser-not-a-real-password")
    return _DUMMY_HASH


class Argon2PasswordHasher:
    """``PasswordHasherPort`` over passlib's Argon2id context."""

    def hash(self, password: str) -> str:
        return security.hash_password(password)

    def verify(self, password: str, hashed: str) -> bool:
        return security.verify_password(password, hashed)

    def dummy_hash(self) -> str:
        return _dummy_hash()


class JwtTokenService:
    """``TokenServicePort`` over PyJWT.

    The TTLs are constructor arguments because configuration is read in
    composition; nothing here opens a settings object.
    """

    def __init__(
        self,
        secret: str,
        *,
        algorithm: str = "HS256",
        access_ttl: timedelta = timedelta(minutes=15),
        refresh_ttl: timedelta = timedelta(days=7),
    ) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self._access_ttl = access_ttl
        self._refresh_ttl = refresh_ttl

    @property
    def access_ttl(self) -> timedelta:
        return self._access_ttl

    @property
    def refresh_ttl(self) -> timedelta:
        return self._refresh_ttl

    def issue_access(self, user_id: UUID, role: Role) -> str:
        # Bandit B106 treats any kwarg whose name contains "token" as a
        # password; the targeted suppression on the call marks token_type as
        # the false positive it is - the value names a token kind.
        return security.issue_token(  # nosec B106
            subject=str(user_id),
            token_type="access",
            ttl_seconds=int(self._access_ttl.total_seconds()),
            secret=self._secret,
            algorithm=self._algorithm,
            extra_claims={"role": role},
        )

    def issue_refresh(self, user_id: UUID, jti: UUID) -> str:
        # The id is chosen here, not by the primitive, so the account row can
        # store exactly the token it is willing to accept again. Same B106
        # false positive as above, marked on the call itself.
        return security.issue_token(  # nosec B106
            subject=str(user_id),
            token_type="refresh",
            ttl_seconds=int(self._refresh_ttl.total_seconds()),
            secret=self._secret,
            algorithm=self._algorithm,
            jti=str(jti),
        )

    def decode(self, token: str) -> TokenClaims:
        """Verify ``token`` and translate primitive failures into domain errors.

        The application and the HTTP layer only ever see domain exceptions, so
        one error mapping covers every token problem.
        """
        try:
            payload = security.decode_token(token, secret=self._secret, algorithm=self._algorithm)
            return _claims_from(payload)
        except security.TokenExpiredError as exc:
            raise TokenExpiredError("This token has expired.") from exc
        except ValueError as exc:
            raise TokenInvalidError("This token is not valid.") from exc


def _claims_from(payload: dict[str, Any]) -> TokenClaims:
    """Read the claims the application cares about, refusing anything malformed."""
    kind = payload.get(_TYPE_CLAIM)
    if kind not in ("access", "refresh"):
        raise TokenInvalidError("This token is not valid.")

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise TokenInvalidError("This token is not valid.")

    try:
        user_id = UUID(subject)
        raw_jti = payload.get("jti")
        jti = UUID(str(raw_jti)) if raw_jti else None
        expires_at = datetime.fromtimestamp(float(payload["exp"]), tz=UTC)
    except (KeyError, TypeError, ValueError) as exc:
        raise TokenInvalidError("This token is not valid.") from exc

    raw_role = payload.get("role")
    role = cast(Role, raw_role) if raw_role in ROLES else None
    return TokenClaims(
        user_id=user_id,
        kind=cast(TokenKind, kind),
        role=role,
        jti=jti,
        expires_at=expires_at,
    )
