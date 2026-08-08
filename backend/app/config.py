"""Runtime configuration, read from the repo-root .env.

Every credential is optional. With no keys the app still runs: search falls
back to a bundled offline snapshot and the AI endpoints return a clear
"not configured" error instead of crashing. That is what makes the test
suite free to run (see tests/conftest.py).
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = Path(__file__).resolve().parents[1]

load_dotenv(REPO_ROOT / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


class Settings:
    """Read straight from the environment on every access.

    Deliberately not cached per-field: tests blank the credentials in
    conftest.py and expect the code to take its offline path immediately.
    """

    @property
    def anthropic_api_key(self) -> str:
        return _env("ANTHROPIC_API_KEY")

    @property
    def anthropic_model(self) -> str:
        return _env("ANTHROPIC_MODEL", "claude-opus-5")

    @property
    def apify_token(self) -> str:
        return _env("APIFY_TOKEN")

    @property
    def apify_actor(self) -> str:
        return _env("APIFY_ACTOR", "curious_coder/facebook-ads-library-scraper")

    @property
    def database_url(self) -> str:
        url = _env("DATABASE_URL", "sqlite:///./app.db")
        # Keep the SQLite file next to the backend, not wherever uvicorn was started.
        if url.startswith("sqlite:///./"):
            return f"sqlite:///{BACKEND_ROOT / url.removeprefix('sqlite:///./')}"
        return url

    @property
    def frontend_origins(self) -> list[str]:
        raw = _env("FRONTEND_ORIGIN")
        origins = [o.strip() for o in raw.split(",") if o.strip()]
        return origins or [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]

    @property
    def has_scraper(self) -> bool:
        return bool(self.apify_token)

    @property
    def has_ai(self) -> bool:
        return bool(self.anthropic_api_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
