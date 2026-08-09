"""Fetch ad creatives and turn them into base64 image blocks.

Claude cannot fetch a Facebook CDN image by URL. Passing
``{"type": "image", "source": {"type": "url", ...}}`` for an fbcdn.net link
fails with:

    400 invalid_request_error: This URL is disallowed by the website's
    robots.txt file

Claude's URL fetcher honours robots.txt and Facebook's CDN disallows it. Our
own backend has no such restriction, so we download the bytes here and send
them as base64.

Every creative is optional. An image that 404s, expires, exceeds the size cap
or turns out not to be an image is skipped — one dead URL must never fail the
whole analysis. The caller counts what actually came back, so the "text-only"
disclosure in the UI is always true.
"""

from __future__ import annotations

import base64
import binascii
from urllib.parse import unquote

import httpx

# Anthropic accepts these; anything else (SVG, HTML error pages, PDFs) is skipped.
SUPPORTED_MEDIA_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}

MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_IMAGES_PER_AD = 4

_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; AdLens/0.1; +local research tool)",
    "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
}


def _block(media_type: str, raw: bytes) -> dict:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": media_type,
            "data": base64.standard_b64encode(raw).decode("ascii"),
        },
    }


def _from_data_uri(url: str) -> dict | None:
    """Handle inline data: URIs (the offline sample uses these)."""
    try:
        header, _, payload = url[len("data:") :].partition(",")
    except ValueError:
        return None
    if not payload:
        return None

    media_type = header.split(";")[0].strip().lower() or "image/png"
    if media_type not in SUPPORTED_MEDIA_TYPES:
        return None

    try:
        raw = (
            base64.b64decode(payload, validate=True)
            if "base64" in header
            else unquote(payload).encode("utf-8")
        )
    except (binascii.Error, ValueError):
        return None

    if not raw or len(raw) > MAX_IMAGE_BYTES:
        return None
    return _block(media_type, raw)


def fetch_image_block(url: str, client: httpx.Client | None = None) -> dict | None:
    """Download one creative and return an Anthropic image block, or None.

    Returns None rather than raising for every failure mode: an unreachable
    host, an expired signature, a non-image response, or an oversized file.
    """
    if not url or not isinstance(url, str):
        return None

    if url.startswith("data:"):
        return _from_data_uri(url)

    if not url.startswith(("http://", "https://")):
        return None

    owns_client = client is None
    client = client or httpx.Client(timeout=httpx.Timeout(10.0, read=25.0), follow_redirects=True)
    try:
        # Streamed rather than fetched whole: the size cap has to be enforced
        # while the bytes arrive, or an oversized file is fully downloaded into
        # memory just to be thrown away.
        # The URL is used byte-for-byte. Facebook signs these; touching a
        # single parameter turns the request into a 403.
        with client.stream("GET", url, headers=_HEADERS) as response:
            if response.status_code != 200:
                return None

            media_type = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
            if media_type == "image/jpg":
                media_type = "image/jpeg"
            if media_type not in SUPPORTED_MEDIA_TYPES:
                return None

            declared = response.headers.get("content-length")
            if declared and declared.isdigit() and int(declared) > MAX_IMAGE_BYTES:
                return None

            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes():
                total += len(chunk)
                if total > MAX_IMAGE_BYTES:
                    return None  # stops reading; the response closes on exit
                chunks.append(chunk)

        raw = b"".join(chunks)
        if not raw:
            return None
        return _block(media_type, raw)
    except (httpx.HTTPError, ValueError):
        return None
    finally:
        if owns_client:
            client.close()


def collect_creative_blocks(ad: dict, limit: int = MAX_IMAGES_PER_AD) -> list[dict]:
    """Fetch up to `limit` creatives for an ad.

    For a video ad the poster frame is the only still the Ad Library exposes,
    so it is treated as a creative like any other.
    """
    urls: list[str] = []
    for candidate in [ad.get("video_preview_image"), *(ad.get("image_urls") or [])]:
        if candidate and candidate not in urls:
            urls.append(candidate)

    blocks: list[dict] = []
    with httpx.Client(timeout=httpx.Timeout(10.0, read=25.0), follow_redirects=True) as client:
        for url in urls:
            if len(blocks) >= limit:
                break
            block = fetch_image_block(url, client=client)
            if block:
                blocks.append(block)
    return blocks
