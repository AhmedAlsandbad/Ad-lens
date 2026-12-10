"""Ad search, save and analyse."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from ..db import get_session
from ..services.analysis import AdNotFound, AIError, analyse
from ..services.apify import DEPTH_CHOICES, ScraperError
from ..services.search import run_search
from ..services.swipe import AlreadySaved, hydrate, save_ad

router = APIRouter(prefix="/api/ads", tags=["ads"])


@router.get("/search")
def search_ads(
    q: str = Query("", description="Keyword. Arabic and English both work."),
    country: str = Query("EG", min_length=2, max_length=3),
    format: str = Query("all", pattern="^(all|video|image)$"),
    sort: str = Query("relevance", pattern="^(relevance|longevity|recent)$"),
    # The public Ad Library UI defaults to Active. Matching that default is what
    # makes our counts agree with what the user sees in their own browser.
    status: str = Query("active", pattern="^(active|all|inactive)$"),
    limit: int = Query(50, ge=1, le=1000, description=f"Scrape depth. Offered: {DEPTH_CHOICES}"),
    refresh: bool = Query(False, description="Ignore the cached scrape and pay for a new one."),
    session: Session = Depends(get_session),
) -> dict:
    """Search the public Ad Library. Costs money — only ever on an explicit click.

    Repeat searches within 45 minutes reuse the cached scrape unless refresh=true.
    """
    try:
        return run_search(
            session,
            q=q,
            country=country,
            media=format,
            sort=sort,
            status=status,
            limit=limit,
            refresh=refresh,
        )
    except ScraperError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{ad_id}/save")
def save_to_swipe(
    ad_id: str,
    tags: str = Query("", description="Comma-separated tags."),
    session: Session = Depends(get_session),
) -> dict:
    """Add an ad to the swipe file, carrying over any analysis already paid for."""
    try:
        saved = save_ad(session, ad_id, tags=tags)
    except AlreadySaved as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return hydrate(session, saved)


@router.get("/{ad_id}/analyze")
def analyze_ad(
    ad_id: str,
    refresh: bool = Query(False, description="Ignore the cached analysis and pay for a new one."),
    session: Session = Depends(get_session),
) -> dict:
    """Structured critique of one ad. Cached, so repeats are free."""
    try:
        return analyse(session, ad_id, refresh=refresh)
    except AdNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
