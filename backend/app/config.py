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


def _budget(name: str) -> float | None:
    raw = _env(name)
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        return None
    return value if value >= 0 else None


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

    # -- AI provider ------------------------------------------------------
    # Anthropic has no free tier. Gemini and Ollama both do, so the model
    # calls are provider-agnostic and the choice is one line of .env.

    @property
    def ai_provider(self) -> str:
        provider = _env("AI_PROVIDER", "anthropic").lower()
        return provider if provider in {"anthropic", "gemini", "ollama"} else "anthropic"

    @property
    def gemini_api_key(self) -> str:
        return _env("GEMINI_API_KEY")

    @property
    def gemini_model(self) -> str:
        return _env("GEMINI_MODEL", "gemini-2.0-flash")

    @property
    def ollama_host(self) -> str:
        return _env("OLLAMA_HOST", "http://localhost:11434").rstrip("/")

    @property
    def ollama_model(self) -> str:
        return _env("OLLAMA_MODEL", "qwen2.5:7b")

    @property
    def ai_model(self) -> str:
        """The model name for whichever provider is selected."""
        return {
            "anthropic": self.anthropic_model,
            "gemini": self.gemini_model,
            "ollama": self.ollama_model,
        }[self.ai_provider]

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

    # Spending caps. Empty (or unparsable) = unlimited. Enforced in services/spend.py.
    @property
    def apify_daily_budget_usd(self) -> float | None:
        return _budget("APIFY_DAILY_BUDGET_USD")

    @property
    def apify_monthly_budget_usd(self) -> float | None:
        return _budget("APIFY_MONTHLY_BUDGET_USD")

    @property
    def llm_daily_budget_usd(self) -> float | None:
        return _budget("LLM_DAILY_BUDGET_USD")

    @property
    def llm_monthly_budget_usd(self) -> float | None:
        return _budget("LLM_MONTHLY_BUDGET_USD")

    @property
    def has_scraper(self) -> bool:
        return bool(self.apify_token)

    @property
    def has_ai(self) -> bool:
        """Whether the selected provider is usable.

        Ollama runs locally and needs no key at all, so it counts as
        configured — reachability is discovered on the first call.
        """
        if self.ai_provider == "ollama":
            return True
        if self.ai_provider == "gemini":
            return bool(self.gemini_api_key)
        return bool(self.anthropic_api_key)

    @property
    def missing_key_message(self) -> str:
        if self.ai_provider == "gemini":
            return (
                "GEMINI_API_KEY is not set. Get a free one at aistudio.google.com "
                "and add it to .env."
            )
        return (
            "ANTHROPIC_API_KEY is not set. Add it to .env, or switch to a free "
            "provider with AI_PROVIDER=gemini or AI_PROVIDER=ollama."
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
