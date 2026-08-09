from urllib.parse import parse_qs, urlparse

from app.models import ScrapedAd
from app.services.apify import build_search_url, clamp_depth
from app.services.normalize import TOTAL_SENTINEL, extract_total


def test_filters_are_pushed_into_the_search_url():
    """media_type and active_status belong in the URL.

    Filtering after the scrape means paying to download ads that are then
    thrown away.
    """
    url = build_search_url("perfume", country="EG", status="active", media_type="video")
    params = parse_qs(urlparse(url).query)

    assert params["country"] == ["EG"]
    assert params["active_status"] == ["active"]
    assert params["media_type"] == ["video"]
    assert params["search_type"] == ["keyword_unordered"]
    assert params["q"] == ["perfume"]


def test_arabic_query_is_url_encoded():
    url = build_search_url("عطور", country="EG")
    assert "%D8" in url
    assert parse_qs(urlparse(url).query)["q"] == ["عطور"]


def test_depth_is_clamped_to_offered_tiers():
    assert clamp_depth(None) == 50
    assert clamp_depth(1) == 50
    assert clamp_depth(60) == 100
    assert clamp_depth(9999) == 1000


def test_total_sentinel_is_flagged_not_reported_as_a_count():
    assert extract_total([{"total": 2539}]) == (2539, False)
    total, capped = extract_total([{"total": TOTAL_SENTINEL}])
    assert capped is True and total == TOTAL_SENTINEL
    assert extract_total([{"no_total": 1}]) == (None, False)


def test_search_returns_offline_sample_without_a_token(client):
    r = client.get("/api/ads/search", params={"q": "perfume", "country": "EG"})
    assert r.status_code == 200
    body = r.json()

    assert body["source"] == "offline-sample"
    assert "APIFY_TOKEN" in body["note"]
    assert len(body["ads"]) > 0
    assert body["estimated_cost_usd"] == 0.0


def test_search_persists_every_ad_so_it_can_be_resolved_by_id(client, session):
    """Without this, Save and Analyse 404 on every live result."""
    r = client.get("/api/ads/search", params={"q": "perfume", "country": "EG"})
    ads = r.json()["ads"]

    assert r.json()["scraped"] >= len(ads)
    for ad in ads[:5]:
        assert session.get(ScrapedAd, ad["id"]) is not None


def test_search_defaults_to_active_like_the_ad_library_ui(client):
    r = client.get("/api/ads/search", params={"q": "perfume"})
    assert r.json()["status"] == "active"
    assert all(ad["is_active"] is not False for ad in r.json()["ads"])


def test_status_all_includes_finished_ads(client):
    active = client.get("/api/ads/search", params={"q": "", "status": "active"}).json()
    everything = client.get("/api/ads/search", params={"q": "", "status": "all"}).json()
    assert len(everything["ads"]) > len(active["ads"])


def test_arabic_ads_survive_an_english_query(client):
    r = client.get("/api/ads/search", params={"q": "perfume", "country": "EG"})
    names = [ad["page_name"] for ad in r.json()["ads"]]
    assert any(any("؀" <= ch <= "ۿ" for ch in name) for name in names)


def test_arabic_is_not_escaped_in_the_response(client):
    r = client.get("/api/ads/search", params={"q": "عطور", "country": "EG"})
    assert "\\u0639" not in r.text  # ensure_ascii=False all the way out


def test_longevity_sort_puts_the_longest_runner_first(client):
    r = client.get("/api/ads/search", params={"q": "", "sort": "longevity", "status": "all"})
    days = [ad["days_running"] for ad in r.json()["ads"] if ad["days_running"] is not None]
    assert days == sorted(days, reverse=True)


def test_video_filter_returns_only_video_ads(client):
    r = client.get("/api/ads/search", params={"q": "", "format": "video", "status": "all"})
    ads = r.json()["ads"]
    assert ads
    assert all(ad["display_format"] == "VIDEO" or ad["video_url"] for ad in ads)


def test_country_filter_is_applied(client):
    r = client.get("/api/ads/search", params={"q": "", "country": "SA", "status": "all"})
    assert all("SA" in ad["countries"] for ad in r.json()["ads"])


def test_search_reports_the_true_total(client):
    r = client.get("/api/ads/search", params={"q": "perfume"})
    assert r.json()["total_available"] == 2539
    assert r.json()["total_capped"] is False


def test_duplicate_ads_from_the_scraper_are_collapsed(client, monkeypatch):
    """Scrapers repeat items across pages.

    A duplicate would render as two identical cards sharing one React key and
    inflate the count the UI reports.
    """
    from app.services import search as search_service

    items = search_service.load_sample_items()
    monkeypatch.setattr(search_service, "load_sample_items", lambda: items + items[:3])

    ads = client.get("/api/ads/search", params={"q": "", "status": "all"}).json()["ads"]
    ids = [ad["id"] for ad in ads]
    assert len(ids) == len(set(ids))
