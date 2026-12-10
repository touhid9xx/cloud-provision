"""Declarative base shared by every mapped table."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for the ORM models; importing a model registers its table."""
