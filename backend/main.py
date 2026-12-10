"""Uvicorn entrypoint.

Development::

    uvicorn backend.main:app --reload --port 8000

or, equivalently, as a script::

    python backend/main.py
"""

from __future__ import annotations

from backend.composition.app_factory import create_app
from backend.core.config import Settings

app = create_app(Settings())


def main() -> None:
    """Run a development server with the settings from the environment and .env."""
    import uvicorn

    settings: Settings = app.state.settings
    uvicorn.run(
        "backend.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=True,
        log_config=None,
    )


if __name__ == "__main__":
    main()
