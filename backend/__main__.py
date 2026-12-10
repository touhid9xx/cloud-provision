"""Development entrypoint: ``python -m backend``.

Runs the API with uvicorn. On Windows the default event loop is the Proactor
loop, which psycopg's async driver refuses; the selector loop is selected
before the server starts. On every other platform this is a no-op. Production
runs under Linux, where none of this applies.
"""

from __future__ import annotations

import asyncio
import sys

import uvicorn

from backend.core.config import Settings


def main() -> None:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    settings = Settings()
    uvicorn.run(
        "backend.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        log_level=settings.APP_LOG_LEVEL.lower(),
    )


if __name__ == "__main__":
    main()
