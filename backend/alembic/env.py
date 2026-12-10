"""Alembic environment: the database comes from Settings, never from this file.

Adapted from alembic's ``async`` template. The engine is built from
``Settings().database_url`` so migrations target exactly the database the
application uses, and the target metadata is the ORM models' so that
``alembic revision --autogenerate`` can compare them.
"""

from __future__ import annotations

import asyncio
import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

# The repository root, so `backend.*` resolves however alembic was started.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.core.config import Settings
from backend.infrastructure.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = Settings()

# Used by offline mode (`alembic upgrade head --sql`), which never connects.
config.set_main_option(
    "sqlalchemy.url",
    settings.database_url.render_as_string(hide_password=False).replace("%", "%%"),
)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode: emit SQL instead of executing it."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Run migrations against the real database over an async engine."""
    engine = create_async_engine(
        settings.database_url,
        poolclass=pool.NullPool,
    )
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode."""
    if sys.platform == "win32":
        # psycopg's async driver refuses Windows' default Proactor loop, which
        # is why `python -m backend` picks the selector loop too (see
        # backend/__main__.py). A no-op on every other platform.
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
