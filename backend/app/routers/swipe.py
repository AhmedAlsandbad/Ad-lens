"""The swipe file: saved ads, their tags and notes."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from sqlmodel import Session

from ..db import get_session
from ..models import SavedAd
from ..services.swipe import all_tags, clean_tags, count_saved, hydrate, list_saved

router = APIRouter(prefix="/api/swipe", tags=["swipe"])


def _get(session: Session, saved_id: int) -> SavedAd:
    saved = session.get(SavedAd, saved_id)
    if saved is None:
        raise HTTPException(status_code=404, detail="No saved ad with that id")
    return saved


@router.get("/")
def list_swipe(
    tag: str | None = Query(None),
    sort: str = Query("saved", pattern="^(saved|longevity|recent)$"),
    limit: int | None = Query(None, ge=1, le=1000, description="Page size. Omit for all."),
    offset: int = Query(0, ge=0),
    fields: str = Query(
        "full",
        pattern="^(full|summary)$",
        description="summary: id, meta_ad_id, page_name, days_running only.",
    ),
    session: Session = Depends(get_session),
) -> dict:
    ads = list_saved(
        session, tag=tag, sort=sort, limit=limit, offset=offset, summary=fields == "summary"
    )
    paged = limit is not None or offset > 0
    total = count_saved(session, tag=tag) if paged else len(ads)
    return {
        "ads": ads,
        "count": len(ads),
        "total": total,
        "limit": limit,
        "offset": offset,
        "tag": tag,
        "sort": sort,
        "fields": fields,
    }


@router.get("/tags")
def list_tags(session: Session = Depends(get_session)) -> dict:
    return {"tags": all_tags(session)}


@router.patch("/{saved_id}/tags")
def set_tags(
    saved_id: int,
    payload: dict = Body(...),
    session: Session = Depends(get_session),
) -> dict:
    saved = _get(session, saved_id)
    saved.tags = clean_tags(payload.get("tags"))
    session.add(saved)
    session.commit()
    session.refresh(saved)
    return hydrate(session, saved)


@router.patch("/{saved_id}/notes")
def set_notes(
    saved_id: int,
    payload: dict = Body(...),
    session: Session = Depends(get_session),
) -> dict:
    saved = _get(session, saved_id)
    notes = payload.get("notes")
    saved.notes = str(notes).strip() if notes is not None else None
    session.add(saved)
    session.commit()
    session.refresh(saved)
    return hydrate(session, saved)


@router.delete("/{saved_id}")
def delete_saved(saved_id: int, session: Session = Depends(get_session)) -> dict:
    saved = _get(session, saved_id)
    session.delete(saved)
    session.commit()
    return {"deleted": saved_id}
