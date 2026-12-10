"""Password hashing (Argon2id) and JSON Web Tokens.

Hashing uses passlib with the ``argon2`` scheme; tokens are issued and
verified with PyJWT. The password *policy* lives in
:mod:`backend.domain.passwords` because it is a business rule.

JWT helpers never see a settings object: the caller passes the secret and the
algorithm, so composition decides where they come from.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast
from uuid import uuid4

import jwt
from passlib.context import CryptContext

TokenKind = Literal["access", "refresh"]

#: Argon2id is passlib's default variant for the "argon2" scheme.
_PASSWORD_CONTEXT = CryptContext(schemes=["argon2"], deprecated="auto")


class TokenError(ValueError):
    """Base class for token problems raised by :func:`decode_token`."""


class TokenInvalidError(TokenError):
    """The token is malformed, wrongly signed, or of the wrong kind."""


class TokenExpiredError(TokenError):
    """The token's ``exp`` claim is in the past."""


def hash_password(password: str) -> str:
    """Hash a password with a fresh salt (Argon2id)."""
    return cast(str, _PASSWORD_CONTEXT.hash(password))


def verify_password(password: str, password_hash: str) -> bool:
    """Constant-time check of a password against its hash."""
    return cast(bool, _PASSWORD_CONTEXT.verify(password, password_hash))


def issue_token(
    *,
    subject: str,
    token_type: TokenKind,
    ttl_seconds: int,
    secret: str,
    algorithm: str = "HS256",
    extra_claims: Mapping[str, Any] | None = None,
    jti: str | None = None,
) -> str:
    """Sign a JWT. ``extra_claims`` may add context but never override the core claims.

    ``jti`` lets the caller choose the token id, which a refresh token needs so
    the account can store and later revoke exactly that id. A random id is
    generated when it is omitted.
    """
    now = datetime.now(UTC)
    payload: dict[str, Any] = dict(extra_claims or {})
    payload.update(
        {
            "sub": subject,
            "type": token_type,
            "jti": jti if jti is not None else uuid4().hex,
            "iat": now,
            "exp": now + timedelta(seconds=ttl_seconds),
        }
    )
    return jwt.encode(payload, secret, algorithm=algorithm)


def decode_token(token: str, *, secret: str, algorithm: str = "HS256") -> dict[str, Any]:
    """Verify a JWT's signature and expiry, returning its claims.

    :raises TokenInvalidError: malformed, wrongly signed, or wrong algorithm.
    :raises TokenExpiredError: the expiry claim has passed.
    """
    try:
        return cast(dict[str, Any], jwt.decode(token, secret, algorithms=[algorithm]))
    except jwt.ExpiredSignatureError as exc:
        raise TokenExpiredError("Token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise TokenInvalidError("Token is invalid.") from exc
