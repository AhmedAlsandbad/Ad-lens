"""Spend so far against the configured caps."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlmodel import Session

from ..db import get_session
from ..services.spend import totals

router = APIRouter(prefix="/api/spend", tags=["spend"])


@router.get("")
def get_spend(session: Session = Depends(get_session)) -> dict:
    """Estimated spend today and this month (UTC), by kind, with the caps."""
    return totals(session)
