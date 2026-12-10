"""Analysis orchestration: resolve the ad, check the cache, call the model once."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..config import settings
from ..models import AdAnalysisCache, SavedAd
from .ai import AIError, analyze_ad
from .media import collect_creative_blocks
from .search import get_scraped


class AdNotFound(LookupError):
    """The ad has never been seen by this instance, so there is nothing to analyse."""


# --- Per-ad serialisation --------------------------------------------------
#
# Two requests for the same un-analysed ad (a double click, two tabs, Search
# and Swipe at once) would both miss the cache, both pay for a model call,
# and the second insert would then hit the unique ad_id constraint and 500.
# One lock per ad id makes the second request wait and then read the first
# one's result. Locks are reference-counted so the dict does not grow with
# every ad ever analysed.

_ad_locks: dict[str, tuple[threading.Lock, int]] = {}
_ad_locks_guard = threading.Lock()


@contextmanager
def _ad_lock(ad_id: str) -> Iterator[None]:
    with _ad_locks_guard:
        lock, users = _ad_locks.get(ad_id, (None, 0))
        if lock is None:
            lock = threading.Lock()
        _ad_locks[ad_id] = (lock, users + 1)
    try:
        with lock:
            yield
    finally:
        with _ad_locks_guard:
            _, users = _ad_locks[ad_id]
            if users <= 1:
                del _ad_locks[ad_id]
            else:
                _ad_locks[ad_id] = (lock, users - 1)


def _cache_row(session: Session, ad_id: str) -> AdAnalysisCache | None:
    return session.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == ad_id)).first()


def cached_analysis(session: Session, ad_id: str) -> dict | None:
    row = _cache_row(session, ad_id)
    return row.analysis if row else None


def _store(session: Session, ad_id: str, analysis: dict) -> None:
    """Upsert the analysis. Tolerates a concurrent insert of the same ad id.

    The per-ad lock covers requests in this process; another worker process
    can still race us to the insert. On a unique-constraint clash, roll back
    and write again, which then takes the update path.
    """
    try:
        _write(session, ad_id, analysis)
    except IntegrityError:
        session.rollback()
        _write(session, ad_id, analysis)


def _write(session: Session, ad_id: str, analysis: dict) -> None:
    row = session.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == ad_id)).first()
    if row:
        row.analysis = analysis
        row.model = settings.ai_model
        row.created_at = datetime.utcnow()
        session.add(row)
    else:
        session.add(AdAnalysisCache(ad_id=ad_id, analysis=analysis, model=settings.ai_model))

    # Keep a saved copy of this ad in step with the latest analysis.
    saved = session.exec(select(SavedAd).where(SavedAd.meta_ad_id == ad_id)).first()
    if saved:
        saved.ai_analysis = analysis
        session.add(saved)

    session.commit()


def analyse(session: Session, ad_id: str, refresh: bool = False) -> dict:
    """Return the analysis for an ad, calling the model at most once per ad.

    The cache is checked before every AI call — analysing the same ad twice
    costs money and produces the same answer.
    """
    if not refresh:
        cached = cached_analysis(session, ad_id)
        if cached:
            return {"analysis": cached, "cached": True, "ad_id": ad_id}

    requested_at = datetime.utcnow()
    with _ad_lock(ad_id):
        # Re-check under the lock: a request for the same ad may have finished
        # while this one waited. For a refresh, only an analysis written after
        # this request arrived counts — that is the fresh one the user asked for.
        row = _cache_row(session, ad_id)
        if row is not None:
            session.refresh(row)
            if row.analysis and (not refresh or row.created_at >= requested_at):
                return {"analysis": row.analysis, "cached": True, "ad_id": ad_id}

        ad = get_scraped(session, ad_id)
        if ad is None:
            raise AdNotFound(
                "This ad is not in the local store. Run the search again — results are only "
                "resolvable by id once they have been seen."
            )

        # Download the creatives ourselves: Claude's fetcher is blocked by
        # Facebook's robots.txt, so a URL reference would fail every time.
        blocks = collect_creative_blocks(ad)
        analysis = analyze_ad(ad, blocks)
        _store(session, ad_id, analysis)

    return {"analysis": analysis, "cached": False, "ad_id": ad_id, "ad": ad}


__all__ = ["AIError", "AdNotFound", "analyse", "cached_analysis"]
