from app.models import AdAnalysisCache
from app.services.swipe import clean_tags

AD_ID = "90000000001"


def seed(client):
    """Every save depends on the ad having been persisted at search time."""
    client.get("/api/ads/search", params={"q": "", "status": "all"})


def test_clean_tags_normalises_and_dedupes():
    assert clean_tags(" Perfume , perfume ,HOOK,,") == ["perfume", "hook"]
    assert clean_tags(["Beauty", "beauty", " EG "]) == ["beauty", "eg"]
    assert clean_tags(None) == []


def test_save_a_live_result(client):
    seed(client)
    r = client.post(f"/api/ads/{AD_ID}/save", params={"tags": "perfume,hook"})
    assert r.status_code == 200

    body = r.json()
    assert body["meta_ad_id"] == AD_ID
    assert body["tags"] == ["perfume", "hook"]
    assert body["days_running"] is not None
    # The permalink is stored, not a signed CDN URL — permalinks don't expire.
    assert body["snapshot_url"].startswith("https://www.facebook.com/ads/library/")


def test_saving_an_unknown_ad_is_a_404(client):
    r = client.post("/api/ads/does-not-exist/save")
    assert r.status_code == 404


def test_saving_twice_is_a_conflict_not_a_duplicate(client):
    seed(client)
    assert client.post(f"/api/ads/{AD_ID}/save").status_code == 200
    assert client.post(f"/api/ads/{AD_ID}/save").status_code == 409
    assert client.get("/api/swipe/").json()["count"] == 1


def test_saving_carries_over_a_cached_analysis(client, session):
    seed(client)
    session.add(AdAnalysisCache(ad_id=AD_ID, analysis={"hook_type": "offer"}, model="m"))
    session.commit()

    saved = client.post(f"/api/ads/{AD_ID}/save").json()
    assert saved["ai_analysis"] == {"hook_type": "offer"}


def test_saved_ad_keeps_its_creative_while_the_scrape_is_around(client):
    seed(client)
    saved = client.post(f"/api/ads/{AD_ID}/save").json()
    assert saved["creative"]["image_urls"]


def test_tags_notes_filter_and_delete(client):
    seed(client)
    first = client.post(f"/api/ads/{AD_ID}/save", params={"tags": "perfume"}).json()
    second = client.post("/api/ads/90000000011/save", params={"tags": "skincare"}).json()

    r = client.patch(f"/api/swipe/{first['id']}/tags", json={"tags": ["perfume", "arabic"]})
    assert r.json()["tags"] == ["perfume", "arabic"]

    r = client.patch(f"/api/swipe/{first['id']}/notes", json={"notes": "الهوك قوي جدًا"})
    assert r.json()["notes"] == "الهوك قوي جدًا"

    tags = client.get("/api/swipe/tags").json()["tags"]
    assert {"tag": "perfume", "count": 1} in tags
    assert {"tag": "skincare", "count": 1} in tags

    filtered = client.get("/api/swipe/", params={"tag": "arabic"}).json()
    assert filtered["count"] == 1
    assert filtered["ads"][0]["id"] == first["id"]

    assert client.delete(f"/api/swipe/{second['id']}").status_code == 200
    assert client.get("/api/swipe/").json()["count"] == 1
    assert client.delete(f"/api/swipe/{second['id']}").status_code == 404


def test_swipe_sorts_by_longevity(client):
    seed(client)
    # Fixture ids step by ten. Using ids that do not exist makes every save a
    # silent 404 and leaves a one-item list that sorts correctly by accident.
    for ad_id in ("90000000001", "90000000071", "90000000031"):
        assert client.post(f"/api/ads/{ad_id}/save").status_code == 200

    days = [
        ad["days_running"]
        for ad in client.get("/api/swipe/", params={"sort": "longevity"}).json()["ads"]
    ]
    assert len(days) == 3
    assert len(set(days)) > 1  # otherwise the ordering assertion proves nothing
    assert days == sorted(days, reverse=True)


def test_arabic_notes_survive_the_round_trip(client):
    seed(client)
    saved = client.post(f"/api/ads/{AD_ID}/save").json()
    client.patch(f"/api/swipe/{saved['id']}/notes", json={"notes": "خلطة عناوين ممتازة"})

    r = client.get("/api/swipe/")
    assert "\\u062e" not in r.text
    assert r.json()["ads"][0]["notes"] == "خلطة عناوين ممتازة"
