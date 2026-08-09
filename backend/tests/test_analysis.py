import base64

from app.models import AdAnalysisCache
from app.services import analysis as analysis_service
from app.services.ai import AIError, arabic_ratio, build_analysis_prompt, is_arabic
from app.services.media import MAX_IMAGE_BYTES, fetch_image_block

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


def test_data_uri_becomes_a_base64_block():
    uri = f"data:image/png;base64,{base64.b64encode(PNG_1PX).decode()}"
    block = fetch_image_block(uri)
    assert block["type"] == "image"
    assert block["source"]["type"] == "base64"
    assert block["source"]["media_type"] == "image/png"
    assert base64.b64decode(block["source"]["data"]) == PNG_1PX


def test_unsupported_media_type_is_skipped():
    """SVG and friends are not image types the model accepts."""
    assert fetch_image_block("data:image/svg+xml;base64,PHN2Zy8+") is None


def test_oversized_image_is_skipped():
    oversized = base64.b64encode(b"\x00" * (MAX_IMAGE_BYTES + 1)).decode()
    assert fetch_image_block(f"data:image/png;base64,{oversized}") is None


def test_junk_urls_are_skipped_not_raised():
    assert fetch_image_block("") is None
    assert fetch_image_block("ftp://example.com/x.png") is None
    assert fetch_image_block("data:image/png;base64,!!!not-base64!!!") is None


def test_arabic_detection():
    assert is_arabic("عطر فرنسي أصلي بسعر المصنع")
    assert not is_arabic("Original French perfume at factory price")
    # Bilingual copy that is mostly Arabic still counts as Arabic.
    assert arabic_ratio("عطور فرنسية أصلية Shop now") > 0.35


def test_prompt_states_days_running_and_creative_count():
    ad = {
        "page_name": "بيوتي بلانيت",
        "body": "عطر فرنسي أصلي",
        "days_running": 184,
        "is_active": True,
        "countries": ["EG"],
    }
    prompt = build_analysis_prompt(ad, images_attached=2)
    assert "184" in prompt
    assert "2 creative image(s) are attached" in prompt
    assert "write every field of your analysis in Arabic" in prompt


def test_prompt_admits_when_no_creative_reached_the_model():
    prompt = build_analysis_prompt({"body": "hello", "days_running": 5}, images_attached=0)
    assert "No creative could be fetched" in prompt


def test_analysis_requires_a_previously_seen_ad(client):
    r = client.get("/api/ads/does-not-exist/analyze")
    assert r.status_code == 404
    assert "search again" in r.json()["detail"]


def test_analysis_without_a_key_fails_loudly_rather_than_silently(client):
    client.get("/api/ads/search", params={"q": "perfume"})
    r = client.get("/api/ads/90000000001/analyze")
    assert r.status_code == 502
    assert "ANTHROPIC_API_KEY" in r.json()["detail"]


def test_cache_is_checked_before_any_model_call(client, session, monkeypatch):
    """The cache is what stops the same ad being paid for twice."""
    client.get("/api/ads/search", params={"q": "perfume"})
    session.add(
        AdAnalysisCache(
            ad_id="90000000001",
            analysis={"hook_type": "offer", "hook_line": "عطر فرنسي أصلي"},
            model="claude-opus-5",
        )
    )
    session.commit()

    def explode(*args, **kwargs):
        raise AssertionError("the model must not be called when a cached analysis exists")

    monkeypatch.setattr(analysis_service, "analyze_ad", explode)

    r = client.get("/api/ads/90000000001/analyze")
    assert r.status_code == 200
    assert r.json()["cached"] is True
    assert r.json()["analysis"]["hook_line"] == "عطر فرنسي أصلي"


def test_refresh_bypasses_the_cache(client, session, monkeypatch):
    client.get("/api/ads/search", params={"q": "perfume"})
    session.add(AdAnalysisCache(ad_id="90000000001", analysis={"hook_type": "old"}, model="m"))
    session.commit()

    calls = []

    def fake_analyze(ad, blocks):
        calls.append(ad["id"])
        return {"hook_type": "fresh", "images_analysed": len(blocks)}

    monkeypatch.setattr(analysis_service, "analyze_ad", fake_analyze)
    monkeypatch.setattr(analysis_service, "collect_creative_blocks", lambda ad: [])

    r = client.get("/api/ads/90000000001/analyze", params={"refresh": "true"})
    assert r.status_code == 200
    assert calls == ["90000000001"]
    assert r.json()["analysis"]["hook_type"] == "fresh"
    assert r.json()["cached"] is False


def test_fresh_analysis_is_written_to_the_cache(client, session, monkeypatch):
    client.get("/api/ads/search", params={"q": "perfume"})
    monkeypatch.setattr(analysis_service, "collect_creative_blocks", lambda ad: [])
    monkeypatch.setattr(
        analysis_service, "analyze_ad", lambda ad, blocks: {"hook_type": "question"}
    )

    client.get("/api/ads/90000000001/analyze")
    assert analysis_service.cached_analysis(session, "90000000001") == {"hook_type": "question"}


def test_ai_error_surfaces_as_502(client, monkeypatch):
    client.get("/api/ads/search", params={"q": "perfume"})
    monkeypatch.setattr(analysis_service, "collect_creative_blocks", lambda ad: [])

    def boom(ad, blocks):
        raise AIError("model exploded")

    monkeypatch.setattr(analysis_service, "analyze_ad", boom)

    r = client.get("/api/ads/90000000001/analyze")
    assert r.status_code == 502
    assert r.json()["detail"] == "model exploded"


def _image_client(handler):
    import httpx

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_remote_image_is_fetched_and_encoded():
    import httpx

    client = _image_client(
        lambda request: httpx.Response(200, content=PNG_1PX, headers={"content-type": "image/png"})
    )
    block = fetch_image_block("https://cdn.example/a.png", client=client)
    assert base64.b64decode(block["source"]["data"]) == PNG_1PX


def test_declared_oversize_is_rejected_before_the_body_is_read():
    """An oversized creative must not be pulled into memory just to be dropped."""
    import httpx

    served = {"bytes": 0}

    def handler(request):
        served["bytes"] += 1
        return httpx.Response(
            200,
            content=b"\x00" * 32,
            headers={"content-type": "image/png", "content-length": str(MAX_IMAGE_BYTES + 1)},
        )

    assert fetch_image_block("https://cdn.example/big.png", client=_image_client(handler)) is None


def test_undeclared_oversize_is_cut_off_mid_stream():
    import httpx

    oversized = b"\x00" * (MAX_IMAGE_BYTES + 1024)
    client = _image_client(
        lambda request: httpx.Response(
            200, content=oversized, headers={"content-type": "image/png"}
        )
    )
    assert fetch_image_block("https://cdn.example/big.png", client=client) is None


def test_non_image_responses_are_skipped():
    import httpx

    html = _image_client(
        lambda request: httpx.Response(
            200, content=b"<html>", headers={"content-type": "text/html"}
        )
    )
    assert fetch_image_block("https://cdn.example/oops", client=html) is None

    missing = _image_client(lambda request: httpx.Response(404))
    assert fetch_image_block("https://cdn.example/gone.png", client=missing) is None
