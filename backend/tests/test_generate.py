from app.routers import generate as generate_router
from app.services.ai import PLATFORM_GUIDANCE, _brand_block

BRAND = {
    "brand_name": "Nour Parfums",
    "extracted_voice": {
        "tone": "Warm and confident, never shouty.",
        "cta_style": "Soft imperative — Shop the collection.",
        "recurring_phrases": ["bottled in Cairo", "شحن مجاني لكل محافظات مصر"],
        "formality": 4,
    },
    "target_audience": "Women 25-45 in Cairo and Alexandria",
}


def test_brand_block_carries_the_voice_into_the_prompt():
    block = _brand_block(BRAND)
    assert "Warm and confident" in block
    assert "Soft imperative" in block
    # Reusable phrases go through verbatim, Arabic included.
    assert "شحن مجاني لكل محافظات مصر" in block


def test_brand_block_is_honest_when_no_voice_was_captured():
    block = _brand_block(None)
    assert "No brand voice profile has been captured" in block


def test_platform_toggle_only_changes_style():
    assert "TikTok" in PLATFORM_GUIDANCE["tiktok"]
    assert "Instagram" in PLATFORM_GUIDANCE["instagram"]
    assert set(PLATFORM_GUIDANCE) == {"instagram", "tiktok", "both"}


def test_hooks_report_whether_a_brand_voice_was_actually_used(client, monkeypatch):
    monkeypatch.setattr(
        generate_router,
        "generate_hooks",
        lambda brand, **kwargs: {
            "hooks": [{"line": "x", "angle": "y", "why": "z"}],
            "language": "en",
        },
    )

    assert client.post("/api/generate/hooks", json={}).json()["brand_voice_used"] is False

    client.put(
        "/api/brand/", json={"brand_name": "Nour", "extracted_voice": BRAND["extracted_voice"]}
    )
    assert client.post("/api/generate/hooks", json={}).json()["brand_voice_used"] is True


def test_hooks_pass_the_saved_voice_and_seed_ad_to_the_model(client, monkeypatch):
    client.get("/api/ads/search", params={"q": "perfume"})
    client.put(
        "/api/brand/", json={"brand_name": "Nour", "extracted_voice": BRAND["extracted_voice"]}
    )

    captured = {}

    def fake(brand, **kwargs):
        captured["brand"] = brand
        captured.update(kwargs)
        return {"hooks": [], "language": "ar"}

    monkeypatch.setattr(generate_router, "generate_hooks", fake)
    client.post(
        "/api/generate/hooks",
        json={"platform": "tiktok", "topic": "عطور", "source_ad_id": "90000000001", "count": 4},
    )

    assert captured["brand"]["extracted_voice"]["tone"].startswith("Warm")
    assert captured["platform"] == "tiktok"
    assert captured["topic"] == "عطور"
    assert captured["source_ad"]["page_name"] == "بيوتي بلانيت"


def test_invalid_platform_is_rejected(client):
    r = client.post("/api/generate/hooks", json={"platform": "youtube"})
    assert r.status_code == 400


def test_script_is_saved_and_can_be_listed_and_fetched(client, monkeypatch):
    monkeypatch.setattr(
        generate_router,
        "generate_script",
        lambda brand, **kwargs: {
            "title": "عطر التوقيع",
            "hook": "عطر فرنسي أصلي بسعر المصنع",
            "duration_seconds": 30,
            "scenes": [
                {
                    "timecode": "0:00–0:03",
                    "visual": "لقطة قريبة للزجاجة",
                    "voiceover": "عطر فرنسي أصلي",
                    "on_screen_text": "",
                }
            ],
            "cta": "اطلبي دلوقتي",
            "caption": "شحن مجاني",
            "hashtags": ["عطور"],
            "language": "ar",
        },
    )

    created = client.post("/api/generate/script", json={"platform": "both", "duration": 30})
    assert created.status_code == 200
    script_id = created.json()["id"]
    assert created.json()["script"]["title"] == "عطر التوقيع"

    listed = client.get("/api/generate/scripts").json()["scripts"]
    assert [s["id"] for s in listed] == [script_id]
    assert listed[0]["title"] == "عطر التوقيع"

    fetched = client.get(f"/api/generate/scripts/{script_id}")
    assert fetched.status_code == 200
    assert fetched.json()["script"]["scenes"][0]["voiceover"] == "عطر فرنسي أصلي"
    # Arabic survives the JSON round-trip out of SQLite.
    assert "\\u0639" not in fetched.text

    assert client.get("/api/generate/scripts/9999").status_code == 404


def test_generation_without_a_key_is_a_502_not_a_crash(client):
    r = client.post("/api/generate/hooks", json={})
    assert r.status_code == 502
    assert "ANTHROPIC_API_KEY" in r.json()["detail"]
