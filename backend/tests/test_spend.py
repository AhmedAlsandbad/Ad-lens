"""Spending caps: refuse before paying, log what was paid, ignore cache hits."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlmodel import select

from app import pricing
from app.models import SpendLog
from app.services import ai, spend
from app.services import search as search_service
from app.services.apify import estimated_cost, load_sample_items


@pytest.fixture
def live_search(monkeypatch):
    """A token is 'set' and the paid scraper is replaced by a counter."""
    monkeypatch.setenv("APIFY_TOKEN", "test-token")
    calls = []

    def fake_fetch(*args, **kwargs):
        calls.append(kwargs.get("limit"))
        return load_sample_items()

    monkeypatch.setattr(search_service, "fetch_ads", fake_fetch)
    return calls


def _rows(session, kind):
    session.expire_all()
    return session.exec(select(SpendLog).where(SpendLog.kind == kind)).all()


def test_a_live_scrape_is_logged_and_a_cache_hit_is_not(client, session, live_search):
    client.get("/api/ads/search", params={"q": "perfume"})
    client.get("/api/ads/search", params={"q": "perfume", "sort": "longevity"})  # cache hit

    rows = _rows(session, "apify")
    assert len(live_search) == 1
    assert len(rows) == 1
    assert rows[0].est_cost_usd == estimated_cost(50)
    assert "perfume" in rows[0].ref


def test_offline_sample_costs_nothing(client, session):
    client.get("/api/ads/search", params={"q": "perfume"})
    assert _rows(session, "apify") == []


def test_daily_apify_budget_blocks_the_scrape_before_it_runs(
    client, session, live_search, monkeypatch
):
    monkeypatch.setenv("APIFY_DAILY_BUDGET_USD", "0.05")
    first = client.get("/api/ads/search", params={"q": "perfume"})  # ~$0.04, fits
    assert first.status_code == 200

    blocked = client.get("/api/ads/search", params={"q": "shoes"})
    assert blocked.status_code == 402
    detail = blocked.json()["detail"]
    assert detail.startswith("Daily Apify budget reached: $0.04 of $0.05")
    assert "APIFY_DAILY_BUDGET_USD" in detail and "tomorrow" in detail
    assert len(live_search) == 1  # the second scrape never ran

    # The cached search is still free and still allowed.
    assert client.get("/api/ads/search", params={"q": "perfume"}).status_code == 200


def test_monthly_cap_counts_the_whole_month(client, session, live_search, monkeypatch):
    monkeypatch.setenv("APIFY_MONTHLY_BUDGET_USD", "1.00")
    start = spend.period_starts()["month"]
    spend.record("apify", est_cost_usd=0.99, ts=start + timedelta(minutes=1))

    r = client.get("/api/ads/search", params={"q": "perfume"})
    assert r.status_code == 402
    assert "Monthly Apify budget" in r.json()["detail"] and "next month" in r.json()["detail"]


def test_month_rollover(engine):
    now = datetime(2026, 3, 1, 0, 30)
    spend.record("llm", est_cost_usd=5.0, ts=datetime(2026, 2, 28, 23, 59))
    spend.record("llm", est_cost_usd=0.25, ts=datetime(2026, 3, 1, 0, 10))

    from sqlmodel import Session

    with Session(engine) as s:
        t = spend.totals(s, now=now)
    assert t["llm"]["day"]["spent_usd"] == 0.25
    assert t["llm"]["month"]["spent_usd"] == 0.25  # February's $5 is gone

    with Session(engine) as s:
        feb = spend.totals(s, now=datetime(2026, 2, 28, 23, 59, 30))
    assert feb["llm"]["month"]["spent_usd"] == 5.0
    assert feb["llm"]["day"]["spent_usd"] == 5.0


def test_empty_budget_means_unlimited(engine, monkeypatch):
    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", "")
    spend.record("llm", est_cost_usd=1000.0)
    spend.ensure_budget("llm", 1000.0)  # does not raise


class _Usage:
    input_tokens = 1_000_000
    output_tokens = 100_000


class _Response:
    stop_reason = "end_turn"
    usage = _Usage()

    class _Block:
        type = "text"
        text = '{"hook_type": "offer"}'

    content = [_Block()]


class _FakeAnthropic:
    def __init__(self):
        self.calls = 0
        self.messages = self

    def create(self, **kwargs):
        self.calls += 1
        return _Response()


def test_llm_calls_are_priced_from_usage_and_capped(engine, monkeypatch):
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-opus-5")
    fake = _FakeAnthropic()
    monkeypatch.setattr(ai, "_client", lambda: fake)

    ai.call_model(system="s", content="hello", schema={})
    from sqlmodel import Session

    with Session(engine) as s:
        row = s.exec(select(SpendLog).where(SpendLog.kind == "llm")).one()
    expected = pricing.cost_usd("anthropic", "claude-opus-5", 1_000_000, 100_000)
    assert row.est_cost_usd == pytest.approx(expected)
    assert row.units == 1_100_000

    monkeypatch.setenv("LLM_DAILY_BUDGET_USD", str(expected))  # exactly used up
    with pytest.raises(spend.BudgetExceeded, match="Daily AI budget reached"):
        ai.call_model(system="s", content="hello again", schema={})
    assert fake.calls == 1


def test_free_providers_log_tokens_at_zero_cost():
    assert pricing.cost_usd("ollama", "qwen2.5:7b", 10_000, 10_000) == 0.0
    assert pricing.cost_usd("gemini", "gemini-2.0-flash", 10_000, 10_000) == 0.0


def test_price_overrides_and_unknown_models(monkeypatch):
    monkeypatch.setenv("LLM_PRICES_JSON", '{"claude-opus-5": [1, 2]}')
    assert pricing.price_for("anthropic", "claude-opus-5") == (1.0, 2.0)
    monkeypatch.delenv("LLM_PRICES_JSON")
    assert pricing.price_for("anthropic", "claude-opus-5-20261101") == pricing.price_for(
        "anthropic", "claude-opus-5"
    )
    assert pricing.price_for("anthropic", "mystery") == pricing.UNKNOWN_MODEL_PRICE


def test_spend_endpoint(client, monkeypatch):
    monkeypatch.setenv("APIFY_DAILY_BUDGET_USD", "2")
    spend.record("apify", est_cost_usd=0.5)
    spend.record("llm", est_cost_usd=0.25)

    body = client.get("/api/spend").json()
    assert body["apify"]["day"] == {"spent_usd": 0.5, "budget_usd": 2.0}
    assert body["apify"]["month"]["budget_usd"] is None
    assert body["llm"]["month"]["spent_usd"] == 0.25
