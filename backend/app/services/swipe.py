"""Swipe-file storage: saving, tagging and hydrating saved ads."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import String, cast, func
from sqlmodel import Session, col, select

from ..db import _json_dumps
from ..models import SavedAd, ScrapedAd
from .analysis import cached_analysis
from .normalize import normalize_ad
from .search import get_scraped

# SQLite caps bound parameters per statement (999 on older builds).
_IN_CHUNK = 500

_MISSING = object()

SUMMARY_FIELDS = ("id", "meta_ad_id", "page_name", "days_running")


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


def hydrate(session: Session, saved: SavedAd, ad: dict | None | object = _MISSING) -> dict:
    """Saved record plus the live creative, where the scrape is still around.

    Signed CDN URLs expire, so an older saved ad may render without images.
    That is expected and is surfaced in the UI rather than hidden.

    Pass `ad` (the normalised scrape, or None) when it was already fetched in
    bulk; otherwise it is looked up here.
    """
    if ad is _MISSING:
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


def _scraped_by_id(session: Session, ad_ids: list[str]) -> dict[str, dict]:
    """Normalised scrapes for many ids in one query per chunk, not one per ad."""
    found: dict[str, dict] = {}
    unique = list(dict.fromkeys(ad_ids))
    for start in range(0, len(unique), _IN_CHUNK):
        chunk = unique[start : start + _IN_CHUNK]
        for row in session.exec(select(ScrapedAd).where(col(ScrapedAd.ad_id).in_(chunk))):
            ad = normalize_ad(row.payload)
            if ad is not None:
                found[row.ad_id] = ad
    return found


def _order_by(sort: str) -> list:
    """SQL ordering matching the old Python sort: missing values last, ties by id."""
    if sort == "longevity":
        return [col(SavedAd.days_running).is_(None), col(SavedAd.days_running).desc(), SavedAd.id]
    if sort == "recent":
        return [col(SavedAd.start_date).is_(None), col(SavedAd.start_date).desc(), SavedAd.id]
    return [col(SavedAd.created_at).desc(), SavedAd.id]  # saved: newest addition first


def _tag_filter(statement, tag: str):
    """Coarse SQL prefilter on the JSON text; the exact match is checked in Python.

    Portable across SQLite and Postgres, unlike JSON-array operators. The
    needle is encoded with the same serializer that wrote the column.
    """
    return statement.where(cast(SavedAd.tags, String).contains(_json_dumps(tag), autoescape=True))


def list_saved(
    session: Session,
    tag: str | None = None,
    sort: str = "saved",
    limit: int | None = None,
    offset: int = 0,
    summary: bool = False,
) -> list[dict]:
    """Saved ads, sorted in SQL, hydrated with one bulk scrape lookup.

    summary=True returns only SUMMARY_FIELDS and skips the scrape lookup
    entirely — enough for a picker, at a fraction of the payload.
    """
    needle = tag.strip().lower() if tag else ""
    columns = [SavedAd.id, SavedAd.meta_ad_id, SavedAd.page_name, SavedAd.days_running]
    statement = (select(*columns, SavedAd.tags) if summary else select(SavedAd)).order_by(
        *_order_by(sort)
    )

    if needle:
        statement = _tag_filter(statement, needle)
    else:
        # Without a tag every row survives, so pagination can go to the database.
        if offset:
            statement = statement.offset(offset)
        if limit is not None:
            statement = statement.limit(limit)

    rows = list(session.exec(statement).all())

    if needle:
        rows = [row for row in rows if needle in (row.tags or [])]
        end = None if limit is None else offset + limit
        rows = rows[offset:end]

    if summary:
        return [
            dict(zip(SUMMARY_FIELDS, tuple(row)[: len(SUMMARY_FIELDS)], strict=True))
            for row in rows
        ]

    scraped = _scraped_by_id(session, [row.meta_ad_id for row in rows])
    return [hydrate(session, row, ad=scraped.get(row.meta_ad_id)) for row in rows]


def count_saved(session: Session, tag: str | None = None) -> int:
    """How many saved ads match, ignoring pagination."""
    needle = tag.strip().lower() if tag else ""
    if not needle:
        return session.exec(select(func.count()).select_from(SavedAd)).one()
    rows = session.exec(_tag_filter(select(SavedAd.tags), needle)).all()
    return sum(1 for tags in rows if needle in (tags or []))


def all_tags(session: Session) -> list[dict]:
    """Tag counts from one query that reads only the tags column."""
    counts: dict[str, int] = {}
    for tags in session.exec(select(SavedAd.tags)).all():
        for tag in tags or []:
            counts[tag] = counts.get(tag, 0) + 1
    return [
        {"tag": tag, "count": count}
        for tag, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
