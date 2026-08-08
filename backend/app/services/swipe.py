"""Swipe-file storage: saving, tagging and hydrating saved ads."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, select

from ..models import SavedAd
from .analysis import cached_analysis
from .search import get_scraped


class AlreadySaved(ValueError):
    """This ad is already in the swipe file."""


def clean_tags(raw: object) -> list[str]:
    """Accept a list or a comma-separated string. De-duplicate, keep order."""
    if isinstance(raw, str):
        candidates = raw.split(",")
    elif isinstance(raw, (list, tuple)):
        candidates = [str(item) for item in raw]
    else:
        candidates = []

    tags: list[str] = []
    for candidate in candidates:
        tag = candidate.strip().lower()
        if tag and tag not in tags:
            tags.append(tag)
    return tags


def save_ad(session: Session, ad_id: str, tags: list[str] | None = None) -> SavedAd:
    """Move an ad from the live results into the swipe file.

    Only possible because every search result was persisted: the scraper has
    no fetch-by-id endpoint, so an unsaved-and-unstored ad is unreachable.
    """
    existing = session.exec(select(SavedAd).where(SavedAd.meta_ad_id == ad_id)).first()
    if existing:
        raise AlreadySaved(f"{ad_id} is already saved")

    ad = get_scraped(session, ad_id)
    if ad is None:
        raise LookupError(
            "This ad is not in the local store. Run the search again before saving it."
        )

    start = None
    if ad.get("start_date"):
        try:
            start = datetime.fromisoformat(ad["start_date"])
        except ValueError:
            start = None

    saved = SavedAd(
        meta_ad_id=ad["id"],
        page_name=ad.get("page_name"),
        ad_creative_body=ad.get("body"),
        # The Ad Library permalink, not a signed CDN URL — this one does not expire.
        ad_snapshot_url=ad.get("snapshot_url"),
        video_url=ad.get("video_url"),
        start_date=start,
        days_running=ad.get("days_running"),
        countries=",".join(ad.get("countries") or []) or None,
        tags=clean_tags(tags),
        # Carry over any analysis already paid for, so saving never loses it.
        ai_analysis=cached_analysis(session, ad_id),
    )
    session.add(saved)
    session.commit()
    session.refresh(saved)
    return saved


def hydrate(session: Session, saved: SavedAd) -> dict:
    """Saved record plus the live creative, where the scrape is still around.

    Signed CDN URLs expire, so an older saved ad may render without images.
    That is expected and is surfaced in the UI rather than hidden.
    """
    ad = get_scraped(session, saved.meta_ad_id)
    return {
        "id": saved.id,
        "meta_ad_id": saved.meta_ad_id,
        "page_name": saved.page_name,
        "body": saved.ad_creative_body,
        "snapshot_url": saved.ad_snapshot_url,
        "video_url": saved.video_url,
        "start_date": saved.start_date.isoformat() if saved.start_date else None,
        "days_running": saved.days_running,
        "countries": [c for c in (saved.countries or "").split(",") if c],
        "tags": saved.tags or [],
        "notes": saved.notes or "",
        "ai_analysis": saved.ai_analysis,
        "created_at": saved.created_at.isoformat(),
        "creative": {
            "image_urls": ad.get("image_urls") if ad else [],
            "video_url": (ad.get("video_url") if ad else None) or saved.video_url,
            "video_preview_image": ad.get("video_preview_image") if ad else None,
            "display_format": ad.get("display_format") if ad else None,
            "cta_text": ad.get("cta_text") if ad else None,
            "link_url": ad.get("link_url") if ad else None,
            "page_likes": ad.get("page_likes") if ad else None,
            "page_profile_picture": ad.get("page_profile_picture") if ad else None,
            "platforms": ad.get("platforms") if ad else [],
        },
    }


def list_saved(session: Session, tag: str | None = None, sort: str = "saved") -> list[dict]:
    rows = session.exec(select(SavedAd)).all()

    if tag:
        needle = tag.strip().lower()
        rows = [row for row in rows if needle in (row.tags or [])]

    if sort == "longevity":
        rows.sort(key=lambda r: r.days_running if r.days_running is not None else -1, reverse=True)
    elif sort == "recent":
        rows.sort(key=lambda r: r.start_date or datetime.min, reverse=True)
    else:  # saved: newest addition first
        rows.sort(key=lambda r: r.created_at, reverse=True)

    return [hydrate(session, row) for row in rows]


def all_tags(session: Session) -> list[dict]:
    counts: dict[str, int] = {}
    for row in session.exec(select(SavedAd)).all():
        for tag in row.tags or []:
            counts[tag] = counts.get(tag, 0) + 1
    return [
        {"tag": tag, "count": count}
        for tag, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
