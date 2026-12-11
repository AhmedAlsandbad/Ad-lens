"""LLM prices, in one place, for spend estimates and budget checks.

USD per million tokens, (input, output). These are DEFAULTS to verify
against each provider's current price page; they only drive local estimates
and caps, never billing. Override any of them without a code change:

    LLM_PRICES_JSON={"claude-opus-5": [5, 25], "my-model": [1.5, 6]}

A model missing from the table is priced at UNKNOWN_MODEL_PRICE, which is
deliberately on the expensive side: overestimating makes a cap trip early,
underestimating makes it useless.
"""

from __future__ import annotations

import json
import os

# Anthropic (paid).
# Base input/output list prices, USD per million tokens, from
# https://platform.claude.com/docs/en/about-claude/pricing (checked 2026-12-11).
# Matching is longest-prefix first, so "claude-opus-5-5" is not priced as "claude-opus-5".
_ANTHROPIC: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),  # prompts up to 100K tokens
    "claude-opus-5": (5.0, 25.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-haiku-5": (1.0, 5.0),  # not re-verified; override with LLM_PRICES_JSON if needed
}

UNKNOWN_MODEL_PRICE: tuple[float, float] = (5.0, 25.0)

# Gemini's free tier and a local Ollama cost nothing; tokens are still logged.
FREE_PROVIDERS = {"gemini", "ollama"}

# Rough token cost of one attached image, for the pre-call estimate only.
IMAGE_TOKENS_ESTIMATE = 1600


def _overrides() -> dict[str, tuple[float, float]]:
    raw = (os.environ.get("LLM_PRICES_JSON") or "").strip()
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        return {str(k): (float(v[0]), float(v[1])) for k, v in data.items()}
    except (ValueError, TypeError, IndexError, KeyError):
        return {}


def price_for(provider: str, model: str) -> tuple[float, float]:
    """(input, output) USD per million tokens for this provider and model."""
    overrides = _overrides()
    if model in overrides:
        return overrides[model]
    if provider in FREE_PROVIDERS:
        return (0.0, 0.0)
    if model in _ANTHROPIC:
        return _ANTHROPIC[model]
    # Dated or suffixed ids ("claude-opus-5-20261101") match their family.
    for name in sorted(_ANTHROPIC, key=len, reverse=True):
        if model.startswith(name):
            return _ANTHROPIC[name]
    return UNKNOWN_MODEL_PRICE


def cost_usd(provider: str, model: str, input_tokens: int, output_tokens: int) -> float:
    price_in, price_out = price_for(provider, model)
    return round((input_tokens * price_in + output_tokens * price_out) / 1_000_000, 6)
