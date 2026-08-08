"""Analysis orchestration: resolve the ad, check the cache, call the model once."""

from __future__ import annotations

from datetime import datetime

from sqlmodel import Session, select

from ..config import settings
from ..models import AdAnalysisCache, SavedAd
from .ai import AIError, analyze_ad
from .media import collect_creative_blocks
from .search import get_scraped


class AdNotFound(LookupError):
    """The ad has never been seen by this instance, so there is nothing to analyse."""


def cached_analysis(session: Session, ad_id: str) -> dict | None:
    row = session.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == ad_id)).first()
    return row.analysis if row else None


def _store(session: Session, ad_id: str, analysis: dict) -> None:
    row = session.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == ad_id)).first()
    if row:
        row.analysis = analysis
        row.model = settings.anthropic_model
        row.created_at = datetime.utcnow()
        session.add(row)
    else:
        session.add(AdAnalysisCache(ad_id=ad_id, analysis=analysis, model=settings.anthropic_model))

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
