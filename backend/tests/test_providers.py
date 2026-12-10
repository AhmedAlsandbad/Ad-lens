"""The free providers: Gemini's free tier and a local Ollama.

Anthropic has no free tier, so these are what make the AI screens usable
without paying. Every request shape here is exercised against a fake
transport — the suite still never reaches the network.
"""

from __future__ import annotations

import httpx
import pytest

from app.config import settings
from app.services import ai
from app.services.ai import AIError, _gemini_schema, call_model

SCHEMA = {
    "type": "object",
    "properties": {
        "hook_line": {"type": "string"},
        "hook_score": {"type": "integer", "enum": [1, 2, 3]},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["hook_line", "hook_score", "tags"],
    "additionalProperties": False,
}

IMAGE_BLOCK = {
    "type": "image",
    "source": {"type": "base64", "media_type": "image/png", "data": "QUJD"},
}


class _FakeHTTP:
    """Stands in for the shared httpx.Client; only .post is used."""

    def __init__(self, post):
        self.post = post


@pytest.fixture
def capture(monkeypatch):
    """Swap the shared HTTP client for a fake, returning the request it was handed."""
    seen: dict = {}

    def install(status: int = 200, body: dict | None = None, fail_first: bool = False):
        calls = {"n": 0}

        def fake_post(url, **kwargs):
            calls["n"] += 1
            seen["url"] = url
            seen["json"] = kwargs.get("json")
            seen["params"] = kwargs.get("params")
            seen["calls"] = calls["n"]
            if fail_first and calls["n"] == 1:
                return httpx.Response(400, json={"error": "no images on this model"})
            return httpx.Response(status, json=body or {})

        monkeypatch.setattr(ai, "_http", lambda: _FakeHTTP(fake_post))
        return seen

    return install


# -- schema dialect --------------------------------------------------------


def test_gemini_schema_drops_what_gemini_rejects():
    converted = _gemini_schema(SCHEMA)

    # additionalProperties is rejected outright.
    assert "additionalProperties" not in converted
    # enum is only meaningful on strings; on an integer it invalidates the schema.
    assert "enum" not in converted["properties"]["hook_score"]
    assert converted["properties"]["hook_score"]["type"] == "integer"
    # Everything else survives untouched.
    assert converted["properties"]["tags"] == {"type": "array", "items": {"type": "string"}}
    assert converted["required"] == ["hook_line", "hook_score", "tags"]


def test_gemini_schema_recurses_into_nested_objects():
    nested = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "scenes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {"visual": {"type": "string"}},
                },
            }
        },
    }
    converted = _gemini_schema(nested)
    assert "additionalProperties" not in converted["properties"]["scenes"]["items"]


# -- Gemini ----------------------------------------------------------------


def _gemini_ok(text: str) -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]}


def test_gemini_call_sends_system_schema_and_images(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "free-tier-key")
    seen = capture(body=_gemini_ok('{"hook_line": "عطور", "hook_score": 3, "tags": []}'))

    result = call_model(
        system="you analyse ads",
        content=[IMAGE_BLOCK, {"type": "text", "text": "prompt"}],
        schema=SCHEMA,
    )

    assert result["hook_line"] == "عطور"
    assert seen["params"] == {"key": "free-tier-key"}
    assert "gemini-2.0-flash:generateContent" in seen["url"]

    body = seen["json"]
    assert body["systemInstruction"]["parts"][0]["text"] == "you analyse ads"
    assert body["generationConfig"]["responseMimeType"] == "application/json"
    assert "additionalProperties" not in body["generationConfig"]["responseSchema"]

    parts = body["contents"][0]["parts"]
    assert parts[0]["inline_data"] == {"mime_type": "image/png", "data": "QUJD"}
    assert parts[1]["text"] == "prompt"


def test_gemini_truncation_is_named_as_truncation(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    capture(
        body={"candidates": [{"content": {"parts": [{"text": "{"}]}, "finishReason": "MAX_TOKENS"}]}
    )

    with pytest.raises(AIError, match="ran out of room"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_gemini_rate_limit_says_so(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    capture(status=429, body={"error": "quota"})

    with pytest.raises(AIError, match="rate-limited"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_gemini_blocked_prompt_is_not_a_crash(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    capture(body={"promptFeedback": {"blockReason": "SAFETY"}})

    with pytest.raises(AIError, match="declined"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_gemini_without_a_key_names_the_free_source(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "")

    with pytest.raises(AIError, match="aistudio.google.com"):
        call_model(system="s", content="c", schema=SCHEMA)


# -- Ollama ----------------------------------------------------------------


def test_ollama_needs_no_key_and_sends_images_separately(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    seen = capture(body={"message": {"content": '{"hook_line": "x", "hook_score": 1, "tags": []}'}})

    assert settings.has_ai is True  # local, so nothing to configure
    result = call_model(
        system="s", content=[IMAGE_BLOCK, {"type": "text", "text": "prompt"}], schema=SCHEMA
    )

    assert result["hook_score"] == 1
    body = seen["json"]
    assert body["messages"][0] == {"role": "system", "content": "s"}
    # Ollama takes one text body plus a parallel list of base64 images.
    assert body["messages"][1]["content"] == "prompt"
    assert body["messages"][1]["images"] == ["QUJD"]
    assert body["format"] == SCHEMA  # Ollama accepts JSON Schema as-is


def test_ollama_retries_without_images_for_a_text_only_model(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    seen = capture(
        body={"message": {"content": '{"hook_line": "x", "hook_score": 1, "tags": []}'}},
        fail_first=True,
    )

    # Losing the creative beats losing the analysis.
    result = call_model(
        system="s", content=[IMAGE_BLOCK, {"type": "text", "text": "p"}], schema=SCHEMA
    )
    assert result["hook_line"] == "x"
    assert seen["calls"] == 2
    assert "images" not in seen["json"]["messages"][1]


def test_ollama_missing_model_tells_you_how_to_pull_it(monkeypatch, capture):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")
    capture(status=404, body={"error": "model not found"})

    with pytest.raises(AIError, match="ollama pull qwen2.5:7b"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_ollama_not_running_says_how_to_start_it(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")

    def refuse(url, **kwargs):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(ai, "_http", lambda: _FakeHTTP(refuse))

    with pytest.raises(AIError, match="ollama serve"):
        call_model(system="s", content="c", schema=SCHEMA)


# -- dispatch --------------------------------------------------------------


def test_provider_choice_is_reported_by_health(client, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_MODEL", "qwen2.5:7b")

    body = client.get("/health").json()
    assert body["ai_provider"] == "ollama"
    assert body["ai_configured"] is True
    assert body["model"] == "qwen2.5:7b"


def test_unknown_provider_falls_back_to_anthropic(monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "some-new-thing")
    assert settings.ai_provider == "anthropic"
