"""Generate hooks and scripts in the saved brand voice."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlmodel import Session, select

from ..db import get_session
from ..models import BrandDNA, GeneratedScript
from ..services.ai import AIError, generate_hooks, generate_script
from ..services.analysis import cached_analysis
from ..services.search import get_scraped

router = APIRouter(prefix="/api/generate", tags=["generate"])

VALID_PLATFORMS = {"instagram", "tiktok", "both"}
VALID_DURATIONS = {15, 20, 30, 45, 60}


def _brand(session: Session) -> dict | None:
    brand = session.exec(select(BrandDNA).order_by(BrandDNA.id.desc())).first()
    if brand is None:
        return None
    return {
        "brand_name": brand.brand_name,
        "extracted_voice": brand.extracted_voice,
        "target_audience": brand.target_audience,
        "key_messages": brand.key_messages,
    }


def _seed(session: Session, ad_id: str | None) -> tuple[dict | None, dict | None]:
    if not ad_id:
        return None, None
    return get_scraped(session, ad_id), cached_analysis(session, ad_id)


def _platform(payload: dict) -> str:
    platform = (payload.get("platform") or "both").lower()
    if platform not in VALID_PLATFORMS:
        raise HTTPException(status_code=400, detail="platform must be instagram, tiktok or both")
    # The toggle changes the writing style only. Nothing is ever read from TikTok.
    return platform


@router.post("/hooks")
def hooks(payload: dict = Body(...), session: Session = Depends(get_session)) -> dict:
    brand = _brand(session)
    source_ad, source_analysis = _seed(session, payload.get("source_ad_id"))
    count = max(3, min(int(payload.get("count") or 6), 10))

    try:
        result = generate_hooks(
            brand,
            platform=_platform(payload),
            topic=(payload.get("topic") or "").strip(),
            count=count,
            source_ad=source_ad,
            source_analysis=source_analysis,
        )
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    result["brand_voice_used"] = bool(brand and brand.get("extracted_voice"))
    result["source_ad_id"] = payload.get("source_ad_id")
    return result


@router.post("/script")
def script(payload: dict = Body(...), session: Session = Depends(get_session)) -> dict:
    brand = _brand(session)
    source_ad, source_analysis = _seed(session, payload.get("source_ad_id"))
    platform = _platform(payload)

    duration = int(payload.get("duration") or 30)
    if duration not in VALID_DURATIONS:
        duration = 30

    try:
        result = generate_script(
            brand,
            platform=platform,
            hook=(payload.get("hook") or "").strip(),
            topic=(payload.get("topic") or "").strip(),
            duration=duration,
            source_ad=source_ad,
            source_analysis=source_analysis,
        )
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    record = GeneratedScript(
        title=result.get("title") or "Untitled script",
        platform=platform,
        hook=result.get("hook"),
        script=result,
        source_ad_id=payload.get("source_ad_id"),
    )
    session.add(record)
    session.commit()
    session.refresh(record)

    return {
        "id": record.id,
        "title": record.title,
        "platform": platform,
        "script": result,
        "brand_voice_used": bool(brand and brand.get("extracted_voice")),
        "created_at": record.created_at.isoformat(),
    }


@router.get("/scripts")
def list_scripts(session: Session = Depends(get_session)) -> dict:
    rows = session.exec(select(GeneratedScript).order_by(GeneratedScript.id.desc())).all()
    return {
        "scripts": [
            {
                "id": row.id,
                "title": row.title,
                "platform": row.platform,
                "hook": row.hook,
                "source_ad_id": row.source_ad_id,
                "created_at": row.created_at.isoformat(),
            }
            for row in rows
        ]
    }


@router.get("/scripts/{script_id}")
def get_script(script_id: int, session: Session = Depends(get_session)) -> dict:
    row = session.get(GeneratedScript, script_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No script with that id")
    return {
        "id": row.id,
        "title": row.title,
        "platform": row.platform,
        "hook": row.hook,
        "script": row.script,
        "source_ad_id": row.source_ad_id,
        "created_at": row.created_at.isoformat(),
    }
