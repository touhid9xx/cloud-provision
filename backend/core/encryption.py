"""Fernet encryption for PII columns at rest (email, phone, address, dob).

The key is injected once at startup by the composition root through
:func:`configure_encryption`. Until then any use fails fast, so a process can
never silently store PII as plain text.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String, TypeDecorator
from sqlalchemy.engine import Dialect


class EncryptionNotConfiguredError(RuntimeError):
    """Raised when an encrypted column is used before configure_encryption()."""


class DecryptionError(ValueError):
    """Raised when a stored value cannot be decrypted with the configured key."""


_fernet: Fernet | None = None


def configure_encryption(key: str) -> None:
    """Install the process-wide Fernet key. Raises ValueError for an unusable key."""
    global _fernet
    _fernet = Fernet(key.encode("ascii"))


def reset_encryption() -> None:
    """Forget the key. Only tests use this, to keep themselves order-independent."""
    global _fernet
    _fernet = None


def _require_fernet() -> Fernet:
    if _fernet is None:
        raise EncryptionNotConfiguredError(
            "Encryption is not configured; call configure_encryption() at startup"
        )
    return _fernet


def encrypt(value: str) -> str:
    return _require_fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt(token: str) -> str:
    try:
        return _require_fernet().decrypt(token.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise DecryptionError("Value was not encrypted with the configured key") from exc


class EncryptedString(TypeDecorator[str]):
    """String column whose value is Fernet-encrypted in the database and plain in memory."""

    impl = String
    cache_ok = True

    def __init__(self, length: int = 512) -> None:
        super().__init__(length)

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        return encrypt(value)

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None:
            return None
        return decrypt(value)
