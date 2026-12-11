"""Creative availability under scrapeAdDetails=false, and the text-only disclosure.

What this can and cannot prove: the actor is called with scrapeAdDetails=false,
so image and video URLs come only from the search listing's snapshot. The
bundled sample (a captured listing) carries a creative on every ad, which is
what normalisation relies on. Whether live listings keep doing so cannot be
checked offline, so the app reports it at runtime instead: the search
response counts ads_without_creatives (and logs a warning on live scrapes),
and every analysis says whether it was text-only and why.
"""

from __future__ import annotations

from app.services import ai
from app.services import analysis as analysis_service
from app.services.apify import load_sample_items
from app.services.normalize import normalize_ad


def test_sample_listing_items_carry_creatives_without_ad_details():
    ads = [a for a in (normalize_ad(raw) for raw in load_sample_items()) if a]
    assert ads
    assert all(a["image_urls"] or a["video_preview_image"] for a in ads)


def test_search_reports_ads_without_creatives(client):
    body = client.get("/api/ads/search", params={"q": ""}).json()
    assert body["ads_without_creatives"] == 0


def test_listing_without_snapshot_media_has_no_creatives():
    ad = normalize_ad({"ad_archive_id": "1", "snapshot": {"body": {"text": "hello"}}})
    assert ad is not None
    assert ai.count_creatives(ad) == 0


def test_text_only_status():
    assert ai.text_only_status(available=0, analysed=0) == {
        "text_only": True,
        "text_only_reason": "no_creative_urls",
    }
    assert ai.text_only_status(available=3, analysed=0)["text_only_reason"] == "fetch_failed"
    assert ai.text_only_status(available=3, analysed=1) == {
        "text_only": False,
        "text_only_reason": None,
    }


def test_poster_frame_is_not_counted_twice():
    ad = {"image_urls": ["https://x/a.jpg"], "video_preview_image": "https://x/a.jpg"}
    assert ai.count_creatives(ad) == 1


def test_analysis_flags_text_only_when_no_creative_was_fetched(client, monkeypatch):
    client.get("/api/ads/search", params={"q": "perfume"})
    monkeypatch.setattr(analysis_service, "collect_creative_blocks", lambda ad: [])
    monkeypatch.setattr(ai, "call_model", lambda **kwargs: {"hook_type": "offer"})
    monkeypatch.setattr(analysis_service, "analyze_ad", ai.analyze_ad)

    body = client.get("/api/ads/90000000001/analyze").json()["analysis"]
    assert body["text_only"] is True
    assert body["text_only_reason"] == "fetch_failed"  # the sample ad has creative URLs
    assert body["images_analysed"] == 0
