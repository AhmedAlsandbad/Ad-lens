"""The shared model-call path, with a fake client standing in for the API."""

from __future__ import annotations

import pytest

from app.services import ai
from app.services.ai import AIError, call_model


class FakeBlock:
    def __init__(self, text: str, kind: str = "text"):
        self.type = kind
        self.text = text


class FakeResponse:
    def __init__(self, stop_reason: str = "end_turn", content=None):
        self.stop_reason = stop_reason
        self.content = content if content is not None else []


class FakeMessages:
    def __init__(self, response: FakeResponse):
        self._response = response
        self.kwargs: dict = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self._response


class FakeClient:
    def __init__(self, response: FakeResponse):
        self.messages = FakeMessages(response)


@pytest.fixture
def fake(monkeypatch):
    def install(response: FakeResponse) -> FakeClient:
        client = FakeClient(response)
        monkeypatch.setattr(ai, "_client", lambda: client)
        return client

    return install


SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}, "required": ["a"]}


def test_structured_json_is_parsed(fake):
    fake(FakeResponse(content=[FakeBlock('{"a": "عطور"}')]))
    assert call_model(system="s", content="c", schema=SCHEMA) == {"a": "عطور"}


def test_thinking_blocks_are_skipped_when_reading_the_answer(fake):
    """Thinking is on by default, so a thinking block arrives before the text."""
    fake(
        FakeResponse(
            content=[FakeBlock("", kind="thinking"), FakeBlock('{"a": "ok"}')],
        )
    )
    assert call_model(system="s", content="c", schema=SCHEMA) == {"a": "ok"}


def test_truncation_is_reported_as_truncation_not_as_bad_json(fake):
    """max_tokens covers thinking + output, so a long answer can be cut off.

    Without the explicit check this surfaces as "malformed JSON", which blames
    the model for a budget we chose.
    """
    fake(FakeResponse(stop_reason="max_tokens", content=[FakeBlock('{"a": "unfinis')]))

    with pytest.raises(AIError) as exc:
        call_model(system="s", content="c", schema=SCHEMA)

    assert "ran out of room" in str(exc.value)
    assert "malformed" not in str(exc.value)


def test_refusal_is_surfaced_before_the_content_is_read(fake):
    fake(FakeResponse(stop_reason="refusal", content=[]))
    with pytest.raises(AIError, match="declined"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_empty_and_malformed_answers_raise(fake):
    fake(FakeResponse(content=[FakeBlock("   ")]))
    with pytest.raises(AIError, match="empty"):
        call_model(system="s", content="c", schema=SCHEMA)

    fake(FakeResponse(content=[FakeBlock("not json at all")]))
    with pytest.raises(AIError, match="malformed"):
        call_model(system="s", content="c", schema=SCHEMA)


def test_request_shape_matches_what_the_current_models_accept(fake):
    client = fake(FakeResponse(content=[FakeBlock('{"a": "ok"}')]))
    call_model(system="s", content="c", schema=SCHEMA)
    sent = client.messages.kwargs

    # Sampling parameters are rejected outright on the current models.
    assert "temperature" not in sent
    assert "top_p" not in sent
    assert "top_k" not in sent

    # Structured output, not a prefilled assistant turn (prefill is rejected).
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert all(message["role"] == "user" for message in sent["messages"])

    # Budget has to cover thinking as well as the answer.
    assert sent["max_tokens"] >= 16000


def test_image_blocks_are_sent_ahead_of_the_prompt(fake):
    client = fake(FakeResponse(content=[FakeBlock('{"a": "ok"}')]))
    image = {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": "x"}}

    call_model(system="s", content=[image, {"type": "text", "text": "prompt"}], schema=SCHEMA)

    blocks = client.messages.kwargs["messages"][0]["content"]
    assert blocks[0]["type"] == "image"
    assert blocks[-1]["text"] == "prompt"
