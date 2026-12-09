"""Search orchestration: scrape, persist, normalise, rank."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, col, select

from ..config import settings
from ..models import ScrapedAd
from .apify import ScraperError, clamp_depth, estimated_cost, fetch_ads, load_sample_items
from .normalize import extract_total, normalize_ad
from .relevance import score_ad, sort_ads

# SQLite caps bound parameters per statement (999 on older builds).
_IN_CHUNK = 500

OFFLINE_NOTE = (
    "No APIFY_TOKEN set, so these are bundled sample ads with synthetic creatives, "
    "not live Ad Library data. Add a token to .env to run a real search."
)


def persist_scraped(session: Session, raw_items: list[dict], normalised: list[dict]) -> int:
    """Upsert every ad a search returned, keyed by ad id.

    This is what makes Save and Analyse possible at all. The actor accepts
    search URLs only — there is no endpoint that fetches one ad by id — so an
    ad that isn't stored the moment it is seen can never be looked up again,
    and every click on a live result would 404.
    """
    stored = 0
    now = datetime.utcnow()
    by_id = {ad["id"]: raw for ad, raw in zip(normalised, raw_items, strict=True)}

    # One IN query per chunk for the ids already stored, instead of a
    # session.get round trip per ad (1000 queries for a 1000-ad search).
    existing_by_id: dict[str, ScrapedAd] = {}
    ids = list(by_id)
    for start in range(0, len(ids), _IN_CHUNK):
        chunk = ids[start : start + _IN_CHUNK]
        for row in session.exec(select(ScrapedAd).where(col(ScrapedAd.ad_id).in_(chunk))):
            existing_by_id[row.ad_id] = row

    for ad_id, raw in by_id.items():
        existing = existing_by_id.get(ad_id)
        if existing:
            existing.payload = raw
            existing.seen_at = now
            session.add(existing)
        else:
            session.add(ScrapedAd(ad_id=ad_id, payload=raw, seen_at=now))
        stored += 1

    session.commit()
    return stored


def get_scraped(session: Session, ad_id: str) -> dict | None:
    """Resolve a previously seen ad by id, normalised."""
    row = session.get(ScrapedAd, ad_id)
    if row is None:
        # Cheap fallback: some ids arrive with whitespace or as ints.
        row = session.exec(select(ScrapedAd).where(ScrapedAd.ad_id == str(ad_id).strip())).first()
    if row is None:
        return None
    return normalize_ad(row.payload)


def _matches_offline_filters(ad: dict, status: str, media: str, country: str) -> bool:
    """Filters the live path pushes into the search URL, applied to the fixture."""
    if status == "active" and ad.get("is_active") is False:
        return False
    if status == "inactive" and ad.get("is_active") is not False:
        return False
    if media == "video" and not ad.get("video_url") and ad.get("display_format") != "VIDEO":
        return False
    if media == "image" and (ad.get("video_url") or ad.get("display_format") == "VIDEO"):
        return False
    if country and country.upper() != "ALL":
        countries = [c.upper() for c in ad.get("countries") or []]
        if countries and country.upper() not in countries:
            return False
    return True


def run_search(
    session: Session,
    q: str,
    country: str = "EG",
    media: str = "all",
    sort: str = "relevance",
    status: str = "active",
    limit: int = 50,
) -> dict:
    depth = clamp_depth(limit)
    source = "apify"
    note: str | None = None

    if settings.has_scraper:
        raw_items = fetch_ads(q, country=country, status=status, media_type=media, limit=depth)
    else:
        source = "offline-sample"
        note = OFFLINE_NOTE
        raw_items = load_sample_items()

    normalised: list[dict] = []
    kept_raw: list[dict] = []
    seen_ids: set[str] = set()
    for raw in raw_items:
        ad = normalize_ad(raw, fallback_country=country)
        if ad is None:
            continue
        # Scrapers repeat items across pages. A duplicate would render as two
        # identical cards sharing one React key, and inflate the result count.
        if ad["id"] in seen_ids:
            continue
        seen_ids.add(ad["id"])
        normalised.append(ad)
        kept_raw.append(raw)

    scraped = persist_scraped(session, kept_raw, normalised)

    if source == "offline-sample":
        normalised = [a for a in normalised if _matches_offline_filters(a, status, media, country)]
        normalised = normalised[:depth]

    for ad in normalised:
        ad["relevance_score"] = score_ad(ad, q)

    # Rank, never drop: an Arabic ad that contains none of the query's Latin
    # characters is often the most relevant result on the page.
    ordered = sort_ads(normalised, sort)

    total_available, total_capped = extract_total(kept_raw)

    return {
        "ads": ordered,
        "source": source,
        "note": note,
        "scraped": scraped,
        "limit": depth,
        "total_available": total_available,
        "total_capped": total_capped,
        "estimated_cost_usd": estimated_cost(depth) if source == "apify" else 0.0,
        "query": q,
        "country": country.upper(),
        "status": status,
        "media": media,
        "sort": sort,
    }


__all__ = [
    "ScraperError",
    "get_scraped",
    "persist_scraped",
    "run_search",
]
