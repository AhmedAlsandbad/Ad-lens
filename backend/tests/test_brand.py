"""Brand DNA, especially the parts that have to survive a hostile source."""

from __future__ import annotations

import httpx
import pytest

from app.routers import brand as brand_router
from app.services import brand_scrape
from app.services.brand_scrape import extract_colors, extract_text, read_document, read_page

HTML = """
<html><head><title>Nour Parfums</title>
<style>:root{--brand:#0A7C4A;--accent:#E4B363;--bg:#ffffff}</style></head>
<body>
<h1>عطور فرنسية أصلية</h1>
<p>Your signature scent, bottled in Cairo.</p>
<p>شحن مجاني لكل محافظات مصر.</p>
<a href="/shop">Shop the collection</a>
<script>console.log('should not be read')</script>
</body></html>
"""


def mock_transport(handler):
    """Serve robots.txt permissively, hand everything else to `handler`."""

    def route(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        return handler(request)

    return httpx.MockTransport(route)


@pytest.fixture
def patched_client(monkeypatch):
    def install(handler):
        transport = mock_transport(handler)
        original = httpx.Client

        def factory(*args, **kwargs):
            kwargs["transport"] = transport
            return original(*args, **kwargs)

        monkeypatch.setattr(brand_scrape.httpx, "Client", factory)

    return install


def test_html_becomes_readable_text_without_scripts():
    text, title = extract_text(HTML)
    assert title == "Nour Parfums"
    assert "عطور فرنسية أصلية" in text
    assert "Your signature scent" in text
    assert "should not be read" not in text


def test_colors_come_from_the_page_not_from_the_model():
    colors = extract_colors(HTML)
    assert "#0a7c4a" in colors
    assert "#e4b363" in colors
    # Plain white says nothing about a brand.
    assert "#ffffff" not in colors


def test_a_readable_site_is_read(patched_client):
    patched_client(lambda request: httpx.Response(200, text=HTML))
    result = read_page("nourparfums.com")
    assert result["ok"] is True
    assert result["blocked"] is False
    assert result["colors"]
    assert result["url"].startswith("https://")


def test_429_degrades_instead_of_sleeping_a_minute(patched_client, monkeypatch):
    """The documented Cloudflare case: 429 with Retry-After: 60."""
    slept = []
    monkeypatch.setattr(brand_scrape.time, "sleep", lambda s: slept.append(s))
    patched_client(lambda request: httpx.Response(429, headers={"Retry-After": "60"}))

    result = read_page("blocked.example")

    assert result["blocked"] is True
    assert result["status"] == 429
    assert slept == []  # never sleep 60 seconds inside a request
    assert "429" in result["note"]


def test_short_retry_after_is_honoured_once(patched_client, monkeypatch):
    slept = []
    monkeypatch.setattr(brand_scrape.time, "sleep", lambda s: slept.append(s))
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "2"})
        return httpx.Response(200, text=HTML)

    patched_client(handler)
    result = read_page("slow.example")

    assert slept == [2]
    assert result["ok"] is True


def test_bot_protection_is_reported_not_evaded(patched_client):
    patched_client(lambda request: httpx.Response(403))
    result = read_page("protected.example")
    assert result["blocked"] is True
    assert "No attempt was made to work around it" in result["note"]


def test_robots_disallow_is_respected(monkeypatch):
    def route(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /")
        raise AssertionError("must not fetch a page robots.txt disallows")

    transport = httpx.MockTransport(route)
    original = httpx.Client
    monkeypatch.setattr(
        brand_scrape.httpx,
        "Client",
        lambda *a, **kw: original(*a, **{**kw, "transport": transport}),
    )

    result = read_page("norobots.example")
    assert result["blocked"] is True
    assert "robots.txt" in result["note"]


def test_document_reader_handles_text_and_rejects_unknown_types():
    good = read_document("voice.txt", "نبرة العلامة: ودودة ومباشرة".encode())
    assert good["ok"] is True
    assert "نبرة" in good["text"]

    bad = read_document("logo.zip", b"PK\x03\x04")
    assert bad["blocked"] is True
    assert "Unsupported file type" in bad["note"]


def test_build_still_works_when_the_website_is_blocked(client, monkeypatch):
    """A blocked source is a gap in the evidence, not a fatal error."""
    monkeypatch.setattr(
        brand_router,
        "read_page",
        lambda url, source="website": {
            "source": "website",
            "text": "",
            "blocked": True,
            "note": "Rate-limited (429).",
            "colors": [],
            "url": url,
        },
    )

    captured = {}

    def fake_voice(brand_name, sources):
        captured["sources"] = sources
        return {"tone": "warm", "summary": "…", "aesthetic": "clean"}

    monkeypatch.setattr(brand_router, "build_brand_voice", fake_voice)

    r = client.post(
        "/api/brand/build",
        json={
            "brand_name": "Nour Parfums",
            "website_url": "https://blocked.example",
            "document_text": "عطور فرنسية أصلية بسعر المصنع",
        },
    )

    assert r.status_code == 200
    body = r.json()
    assert body["brand"]["extracted_voice"]["tone"] == "warm"

    website = next(s for s in body["sources"] if s["source"] == "website")
    assert website["blocked"] is True and website["ok"] is False
    pasted = next(s for s in body["sources"] if s["source"] == "pasted copy")
    assert pasted["ok"] is True

    # The model was still told the website refused, rather than silently dropped.
    assert any(s["source"] == "website" for s in captured["sources"])


def test_build_fails_only_when_nothing_is_readable(client):
    r = client.post("/api/brand/build", json={"brand_name": "Nobody"})
    assert r.status_code == 400
    assert "at least one source" in r.json()["detail"]


def test_brand_can_be_hand_edited_and_read_back(client):
    assert client.get("/api/brand/").json()["brand"] is None

    r = client.put(
        "/api/brand/",
        json={
            "brand_name": "بيوتي بلانيت",
            "extracted_voice": {"tone": "ودودة ومباشرة", "formality": 3},
            "extracted_colors": ["#0a7c4a"],
        },
    )
    assert r.status_code == 200
    assert r.json()["brand"]["brand_name"] == "بيوتي بلانيت"

    saved = client.get("/api/brand/").json()["brand"]
    assert saved["extracted_voice"]["tone"] == "ودودة ومباشرة"
    assert saved["extracted_colors"] == ["#0a7c4a"]


def test_anchor_links_are_not_reported_as_brand_colours():
    """`#facade` is six hex characters, and nobody chose it as a colour."""
    html = """
    <html><head><style>.btn{background:#0a7c4a}</style></head>
    <body><a href="#facade">Jump</a><a href="#dad">Also</a>
    <p style="color:#e4b363">Copy</p></body></html>
    """
    colors = extract_colors(html)
    assert colors == ["#0a7c4a", "#e4b363"]


def test_website_and_instagram_are_read_concurrently_in_order(client, monkeypatch):
    import threading
    import time

    state = {"active": 0, "peak": 0}
    lock = threading.Lock()

    def slow(source, delay):
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
        time.sleep(delay)
        with lock:
            state["active"] -= 1
        return {
            "source": source,
            "text": f"{source} copy",
            "blocked": False,
            "note": "",
            "colors": [],
            "url": "https://x",
        }

    # Website is slower, so it finishes last; it must still come first.
    monkeypatch.setattr(brand_router, "read_page", lambda url, source="website": slow(source, 0.4))
    monkeypatch.setattr(brand_router, "read_instagram", lambda url: slow("instagram", 0.2))
    captured = {}

    def fake_voice(brand_name, sources):
        captured["order"] = [s["source"] for s in sources]
        return {"tone": "warm"}

    monkeypatch.setattr(brand_router, "build_brand_voice", fake_voice)

    started = time.perf_counter()
    r = client.post(
        "/api/brand/build",
        json={
            "brand_name": "Nour",
            "website_url": "https://nour.example",
            "instagram_url": "https://instagram.com/nour",
            "document_text": "copy",
        },
    )
    elapsed = time.perf_counter() - started

    assert r.status_code == 200, r.text
    assert captured["order"] == ["website", "instagram", "pasted copy"]
    assert state["peak"] == 2
    assert elapsed < 0.55  # sequential would be 0.6s+


def test_page_html_is_parsed_once(patched_client, monkeypatch):
    patched_client(lambda request: httpx.Response(200, text=HTML))
    parses = []
    real = brand_scrape.BeautifulSoup

    def counting(*args, **kwargs):
        parses.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(brand_scrape, "BeautifulSoup", counting)
    result = read_page("https://nour.example")

    assert len(parses) == 1
    # Colours still found even though extract_text strips <style> from the shared soup.
    assert "#0a7c4a" in result["colors"]
    assert "Your signature scent" in result["text"]


def test_extractors_accept_a_parsed_soup():
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(HTML, "html.parser")
    assert extract_colors(soup) == extract_colors(HTML)
    assert extract_text(soup) == extract_text(HTML)
