"""Turn a raw scraper item into the flat ad shape the API and UI speak.

The actor's payload nests most of the interesting fields under ``snapshot``
and occasionally under ``snapshot.cards[0]`` instead. Every accessor here is
defensive: a missing field yields None rather than an exception, because one
oddly-shaped item must never take down a 500-ad search.

CDN URLs are copied byte-for-byte. They carry signature parameters
(_nc_gid, _nc_oc, _nc_ss …); strip or reorder any of them and Facebook
answers 403. Never "clean up" these strings.
"""

from __future__ import annotations

from typing import Any

from .dates import days_between, parse_first_date

AD_LIBRARY_PERMALINK = "https://www.facebook.com/ads/library/?id={ad_id}"

# The actor reports this instead of a real count when the result set is very
# broad. It is a sentinel, not a number — never render it as one.
TOTAL_SENTINEL = 50001


def _first(*values: Any) -> Any:
    for value in values:
        if value not in (None, "", [], {}):
            return value
    return None


def _dig(obj: Any, *keys: str) -> Any:
    for key in keys:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _text(value: Any) -> str | None:
    """Bodies arrive as a plain string or as {"text": "..."}."""
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        return _text(_first(value.get("text"), value.get("markup")))
    return None


def _first_card(snapshot: Any) -> dict:
    cards = _dig(snapshot, "cards") if isinstance(snapshot, dict) else None
    if isinstance(cards, list) and cards and isinstance(cards[0], dict):
        return cards[0]
    return {}


def _collect_images(snapshot: dict, card: dict) -> list[str]:
    urls: list[str] = []

    def push(value: Any) -> None:
        if isinstance(value, str) and value.startswith(("http", "data:")) and value not in urls:
            urls.append(value)

    for image in snapshot.get("images") or []:
        if isinstance(image, dict):
            push(_first(image.get("original_image_url"), image.get("resized_image_url")))
        else:
            push(image)

    for entry in snapshot.get("cards") or []:
        if isinstance(entry, dict):
            push(_first(entry.get("original_image_url"), entry.get("resized_image_url")))

    push(_first(card.get("original_image_url"), card.get("resized_image_url")))
    push(snapshot.get("image_url"))

    # A video's poster frame is the only still the Ad Library exposes, so it
    # counts as a creative for analysis purposes.
    for video in snapshot.get("videos") or []:
        if isinstance(video, dict):
            push(video.get("video_preview_image_url"))
    push(_dig(card, "video_preview_image_url"))

    return urls


def _collect_video(snapshot: dict, card: dict) -> tuple[str | None, str | None]:
    for source in (*(snapshot.get("videos") or []), card):
        if not isinstance(source, dict):
            continue
        url = _first(
            source.get("video_hd_url"), source.get("video_sd_url"), source.get("video_url")
        )
        if url:
            return url, source.get("video_preview_image_url")
    url = _first(snapshot.get("video_hd_url"), snapshot.get("video_sd_url"))
    return url, snapshot.get("video_preview_image_url")


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value if v]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def extract_total(items: list[dict]) -> tuple[int | None, bool]:
    """The scraper reports the Ad Library's true match count on each item.

    Returns (total, is_capped). is_capped means the sentinel came back and the
    real figure is only known to be "very large" — render it as 50,000+.
    """
    for item in items:
        if not isinstance(item, dict):
            continue
        total = item.get("total") or item.get("totalCount")
        if isinstance(total, bool) or total is None:
            continue
        try:
            total = int(total)
        except (TypeError, ValueError):
            continue
        if total <= 0:
            continue
        return (TOTAL_SENTINEL, True) if total >= TOTAL_SENTINEL else (total, False)
    return None, False


def normalize_ad(raw: dict, fallback_country: str | None = None) -> dict | None:
    """Flatten one scraper item. Returns None only if it has no usable id."""
    if not isinstance(raw, dict):
        return None

    snapshot = raw.get("snapshot") if isinstance(raw.get("snapshot"), dict) else {}
    card = _first_card(snapshot)

    ad_id = _first(
        raw.get("ad_archive_id"),
        raw.get("adArchiveID"),
        raw.get("adArchiveId"),
        raw.get("ad_id"),
        raw.get("id"),
    )
    if ad_id is None:
        return None
    ad_id = str(ad_id)

    start = parse_first_date(
        raw.get("start_date"),
        raw.get("start_date_formatted"),
        raw.get("startDate"),
        raw.get("ad_delivery_start_time"),
        _dig(snapshot, "start_date"),
    )
    end = parse_first_date(
        raw.get("end_date"),
        raw.get("end_date_formatted"),
        raw.get("endDate"),
        raw.get("ad_delivery_stop_time"),
    )

    is_active = raw.get("is_active")
    if is_active is None:
        is_active = str(raw.get("active_status") or "").lower() in {"active", "true"} or None

    # A finished ad ran until it stopped; a live one is still running today.
    days_running = days_between(start, end if (is_active is False and end) else None)

    images = _collect_images(snapshot, card)
    video_url, video_poster = _collect_video(snapshot, card)

    countries = _as_list(
        _first(raw.get("reached_countries"), raw.get("targeted_countries"), raw.get("countries"))
    ) or ([fallback_country] if fallback_country else [])

    return {
        "id": ad_id,
        "page_name": _first(
            raw.get("page_name"),
            snapshot.get("page_name"),
            raw.get("pageName"),
            "Unknown advertiser",
        ),
        "page_id": _first(raw.get("page_id"), snapshot.get("page_id")),
        "page_likes": _first(
            snapshot.get("page_like_count"), raw.get("page_like_count"), raw.get("likes")
        ),
        "page_profile_picture": _first(
            snapshot.get("page_profile_picture_url"), raw.get("page_profile_picture_url")
        ),
        "body": _text(
            _first(
                _dig(snapshot, "body"),
                raw.get("ad_creative_body"),
                card.get("body"),
                raw.get("body"),
            )
        ),
        "title": _text(_first(snapshot.get("title"), card.get("title"), raw.get("title"))),
        "caption": _text(_first(snapshot.get("caption"), card.get("caption"))),
        "link_url": _first(
            snapshot.get("link_url"), card.get("link_url"), raw.get("link_url"), raw.get("url")
        ),
        "cta_text": _first(snapshot.get("cta_text"), card.get("cta_text")),
        "cta_type": _first(snapshot.get("cta_type"), card.get("cta_type")),
        "image_urls": images,
        "video_url": video_url,
        "video_preview_image": video_poster or (images[0] if images else None),
        "start_date": start.isoformat() if start else None,
        "end_date": end.isoformat() if end else None,
        "days_running": days_running,
        "is_active": is_active,
        "countries": countries,
        "platforms": _as_list(
            _first(
                raw.get("publisher_platform"), raw.get("publisherPlatform"), raw.get("platforms")
            )
        ),
        "display_format": _first(snapshot.get("display_format"), raw.get("display_format")),
        "snapshot_url": AD_LIBRARY_PERMALINK.format(ad_id=ad_id),
        "relevance_score": 0.0,
    }
