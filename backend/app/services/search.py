"""Search orchestration: scrape, persist, normalise, rank."""

from __future__ import annotations

import logging
import threading
import time
from collections import OrderedDict
from datetime import datetime

from sqlmodel import Session, col, select

from ..config import settings
from ..models import ScrapedAd
from .apify import ScraperError, clamp_depth, estimated_cost, fetch_ads, load_sample_items
from .normalize import extract_total, normalize_ad
from .relevance import score_ad, sort_ads
from .spend import ensure_budget, record

# SQLite caps bound parameters per statement (999 on older builds).
_IN_CHUNK = 500

log = logging.getLogger("adlens.search")

OFFLINE_NOTE = (
    "No APIFY_TOKEN set, so these are bundled sample ads with synthetic creatives, "
    "not live Ad Library data. Add a token to .env to run a real search."
)


# --- Scrape cache ---------------------------------------------------------
#
# Every live search is a paid Apify run that takes 30 seconds to minutes. The
# same search repeated a few minutes later (re-sorting, coming back from the
# swipe file, a second tab) would pay again for the same rows. Cache the raw
# dataset items per scrape-affecting parameters; sorting, scoring and
# persisting all happen locally after the fetch, so they still run on a hit.

SEARCH_CACHE_TTL_SECONDS = 45 * 60
SEARCH_CACHE_MAX_ENTRIES = 64

_CacheKey = tuple[str, str, str, str, int]
_search_cache: OrderedDict[_CacheKey, tuple[float, list[dict]]] = OrderedDict()
_search_cache_lock = threading.Lock()


def _cache_key(q: str, country: str, status: str, media: str, depth: int) -> _CacheKey:
    """Only the parameters that change what the actor scrapes. Not sort."""
    query = " ".join((q or "").split())
    return (query, (country or "EG").upper(), status, media, depth)


def _cache_get(key: _CacheKey) -> list[dict] | None:
    with _search_cache_lock:
        entry = _search_cache.get(key)
        if entry is None:
            return None
        stored_at, items = entry
        if time.monotonic() - stored_at > SEARCH_CACHE_TTL_SECONDS:
            del _search_cache[key]
            return None
        _search_cache.move_to_end(key)
        return list(items)


def _cache_put(key: _CacheKey, items: list[dict]) -> None:
    with _search_cache_lock:
        _search_cache[key] = (time.monotonic(), list(items))
        _search_cache.move_to_end(key)
        while len(_search_cache) > SEARCH_CACHE_MAX_ENTRIES:
            _search_cache.popitem(last=False)


def clear_search_cache() -> None:
    """Drop every cached scrape. Used by tests; safe to call any time."""
    with _search_cache_lock:
        _search_cache.clear()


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
    refresh: bool = False,
) -> dict:
    depth = clamp_depth(limit)
    source = "apify"
    note: str | None = None
    cached = False

    if settings.has_scraper:
        key = _cache_key(q, country, status, media, depth)
        hit = None if refresh else _cache_get(key)
        if hit is not None:
            raw_items = hit
            cached = True
        else:
            # Only a real scrape is checked and logged; a cache hit costs nothing.
            ensure_budget("apify", estimated_cost(depth))
            raw_items = fetch_ads(q, country=country, status=status, media_type=media, limit=depth)
            record(
                "apify",
                provider="apify",
                model=settings.apify_actor,
                units=len(raw_items),
                est_cost_usd=estimated_cost(depth),
                ref=f"q={q!r} country={country} status={status} media={media} depth={depth}",
            )
            # An empty result is more often a transient scraper hiccup than a
            # real answer; don't pin it for 45 minutes.
            if raw_items:
                _cache_put(key, raw_items)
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

    # scrapeAdDetails=false: creative URLs come only from the listing snapshot.
    # Count ads that arrived without any, so a change on Meta's or the actor's
    # side shows up in the response and the log rather than as quietly
    # text-only analyses.
    without_creatives = sum(
        1 for ad in ordered if not ad.get("image_urls") and not ad.get("video_preview_image")
    )
    if source == "apify" and without_creatives:
        log.warning(
            "%d of %d scraped ads carry no image or video URL (scrapeAdDetails=false); "
            "their analyses will be text-only.",
            without_creatives,
            len(ordered),
        )

    return {
        "ads": ordered,
        "source": source,
        "note": note,
        "scraped": scraped,
        "limit": depth,
        "total_available": total_available,
        "total_capped": total_capped,
        "ads_without_creatives": without_creatives,
        # A cache hit cost nothing; the figure reports what this request spent.
        "estimated_cost_usd": estimated_cost(depth) if source == "apify" and not cached else 0.0,
        "cached": cached,
        "query": q,
        "country": country.upper(),
        "status": status,
        "media": media,
        "sort": sort,
    }


__all__ = [
    "ScraperError",
    "clear_search_cache",
    "get_scraped",
    "persist_scraped",
    "run_search",
]
