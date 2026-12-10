"""The scrape cache: repeat searches must not pay Apify twice."""

from __future__ import annotations

import pytest

from app.services import search as search_service
from app.services.apify import load_sample_items


@pytest.fixture
def fetch_calls(monkeypatch):
    """Pretend a token is set and count every call to the paid scraper."""
    monkeypatch.setenv("APIFY_TOKEN", "test-token")
    calls: list[tuple] = []

    def fake_fetch(query, country="EG", status="active", media_type="all", limit=50):
        calls.append((query, country, status, media_type, limit))
        return load_sample_items()

    monkeypatch.setattr(search_service, "fetch_ads", fake_fetch)
    return calls


def _search(client, **params):
    r = client.get("/api/ads/search", params={"q": "perfume", "country": "EG", **params})
    assert r.status_code == 200, r.text
    return r.json()


def test_same_search_twice_scrapes_once(client, fetch_calls):
    first = _search(client)
    second = _search(client)

    assert len(fetch_calls) == 1
    assert first["cached"] is False and second["cached"] is True
    assert [a["id"] for a in first["ads"]] == [a["id"] for a in second["ads"]]
    assert first["estimated_cost_usd"] > 0
    assert second["estimated_cost_usd"] == 0.0


def test_refresh_bypasses_the_cache(client, fetch_calls):
    _search(client)
    again = _search(client, refresh="true")

    assert len(fetch_calls) == 2
    assert again["cached"] is False


def test_changing_only_sort_reuses_the_scrape(client, fetch_calls):
    relevance = _search(client, sort="relevance")
    longevity = _search(client, sort="longevity")

    assert len(fetch_calls) == 1
    assert longevity["sort"] == "longevity"
    # Sorting still runs locally on the cached rows.
    assert sorted(a["id"] for a in relevance["ads"]) == sorted(a["id"] for a in longevity["ads"])


def test_different_query_scrapes_again(client, fetch_calls):
    _search(client, q="perfume")
    _search(client, q="shoes")

    assert len(fetch_calls) == 2


@pytest.mark.parametrize(
    "change",
    [{"country": "SA"}, {"status": "all"}, {"format": "video"}, {"limit": 200}],
)
def test_every_scrape_parameter_is_part_of_the_key(client, fetch_calls, change):
    _search(client)
    _search(client, **change)

    assert len(fetch_calls) == 2


def test_cosmetic_query_differences_share_an_entry(client, fetch_calls):
    _search(client, q="perfume", country="eg")
    _search(client, q="  perfume ", country="EG")

    assert len(fetch_calls) == 1


def test_cache_hit_still_persists_ads(client, session, fetch_calls):
    """Save and Analyse look ads up in ScrapedAd; a hit must keep them resolvable."""
    from app.models import ScrapedAd

    _search(client)
    for row in session.exec(search_service.select(ScrapedAd)).all():
        session.delete(row)
    session.commit()

    body = _search(client)
    assert body["cached"] is True
    assert session.get(ScrapedAd, body["ads"][0]["id"]) is not None


def test_entries_expire(client, fetch_calls, monkeypatch):
    _search(client)
    monkeypatch.setattr(search_service, "SEARCH_CACHE_TTL_SECONDS", -1)
    _search(client)

    assert len(fetch_calls) == 2


def test_cache_is_bounded(monkeypatch):
    monkeypatch.setattr(search_service, "SEARCH_CACHE_MAX_ENTRIES", 3)
    for i in range(5):
        search_service._cache_put((f"q{i}", "EG", "active", "all", 50), [{"i": i}])

    assert len(search_service._search_cache) == 3
    assert search_service._cache_get(("q0", "EG", "active", "all", 50)) is None
    assert search_service._cache_get(("q4", "EG", "active", "all", 50)) == [{"i": 4}]


def test_empty_scrape_is_not_cached(client, monkeypatch):
    monkeypatch.setenv("APIFY_TOKEN", "test-token")
    calls = []

    def empty(*args, **kwargs):
        calls.append(1)
        return []

    monkeypatch.setattr(search_service, "fetch_ads", empty)
    _search(client)
    _search(client)
    assert len(calls) == 2
