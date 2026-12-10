"""Fernet encryption and the encrypted column type."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from cryptography.fernet import Fernet
from sqlalchemy.dialects import sqlite

from backend.core.encryption import (
    DecryptionError,
    EncryptedString,
    EncryptionNotConfiguredError,
    configure_encryption,
    decrypt,
    encrypt,
    reset_encryption,
)


@pytest.fixture
def encryption_key() -> Iterator[str]:
    key = Fernet.generate_key().decode("ascii")
    configure_encryption(key)
    try:
        yield key
    finally:
        reset_encryption()


def test_encrypt_decrypt_round_trip(encryption_key: str) -> None:
    assert decrypt(encrypt("alice@example.com")) == "alice@example.com"


def test_ciphertext_is_not_the_plaintext_and_is_randomised(encryption_key: str) -> None:
    first, second = encrypt("alice@example.com"), encrypt("alice@example.com")

    assert "alice@example.com" not in first
    assert first != second


def test_use_before_configuration_fails_fast() -> None:
    reset_encryption()

    with pytest.raises(EncryptionNotConfiguredError):
        encrypt("alice@example.com")


def test_a_value_from_another_key_is_rejected(encryption_key: str) -> None:
    token = encrypt("alice@example.com")
    configure_encryption(Fernet.generate_key().decode("ascii"))

    with pytest.raises(DecryptionError):
        decrypt(token)


def test_an_unusable_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="Fernet key"):
        configure_encryption("not-a-fernet-key")


def test_encrypted_column_type_round_trips_through_the_dialect(encryption_key: str) -> None:
    column = EncryptedString()
    dialect = sqlite.dialect()

    stored = column.process_bind_param("alice@example.com", dialect)

    assert stored is not None
    assert stored != "alice@example.com"
    assert column.process_result_value(stored, dialect) == "alice@example.com"


def test_encrypted_column_type_passes_null_through(encryption_key: str) -> None:
    column = EncryptedString()
    dialect = sqlite.dialect()

    assert column.process_bind_param(None, dialect) is None
    assert column.process_result_value(None, dialect) is None
