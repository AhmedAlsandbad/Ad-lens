"""Brand DNA: read the brand's own materials, derive its voice."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from fastapi import APIRouter, Body, Depends, File, HTTPException, UploadFile
from sqlmodel import Session, select

from ..db import get_session
from ..models import BrandDNA
from ..services.ai import AIError, build_brand_voice
from ..services.brand_scrape import read_document, read_instagram, read_page

router = APIRouter(prefix="/api/brand", tags=["brand"])

MAX_UPLOAD_BYTES = 8 * 1024 * 1024


def _current(session: Session) -> BrandDNA | None:
    return session.exec(select(BrandDNA).order_by(BrandDNA.id.desc())).first()


def _serialise(brand: BrandDNA | None) -> dict:
    if brand is None:
        return {"brand": None}
    return {
        "brand": {
            "id": brand.id,
            "brand_name": brand.brand_name,
            "website_url": brand.website_url,
            "instagram_url": brand.instagram_url,
            "tiktok_url": brand.tiktok_url,
            "document_text": brand.document_text,
            "extracted_voice": brand.extracted_voice,
            "extracted_colors": brand.extracted_colors,
            "extracted_aesthetic": brand.extracted_aesthetic,
            "target_audience": brand.target_audience,
            "key_messages": brand.key_messages,
            "created_at": brand.created_at.isoformat(),
            "updated_at": brand.updated_at.isoformat(),
        }
    }


@router.get("/")
def get_brand(session: Session = Depends(get_session)) -> dict:
    return _serialise(_current(session))


@router.post("/extract/website")
def extract_website(payload: dict = Body(...)) -> dict:
    """Read a brand's site. A blocked site returns blocked: true, not an error."""
    return read_page(payload.get("url") or "", source="website")


@router.post("/extract/instagram")
def extract_instagram(payload: dict = Body(...)) -> dict:
    return read_instagram(payload.get("url") or "")


@router.post("/extract/document")
async def extract_document(file: UploadFile = File(...)) -> dict:
    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="That file is larger than 8 MB.")
    return read_document(file.filename or "", raw)


def _read_remote_sources(website_url: str, instagram_url: str) -> list[dict]:
    """Read the website and Instagram at the same time, results in that order.

    Each read is network-bound and can take tens of seconds (timeouts, a
    honoured Retry-After); in sequence the waits added up. Both readers never
    raise, so one failing cannot affect the other.
    """
    jobs = []
    if website_url:
        jobs.append(lambda: read_page(website_url, source="website"))
    if instagram_url:
        jobs.append(lambda: read_instagram(instagram_url))
    if len(jobs) < 2:
        return [job() for job in jobs]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(job) for job in jobs]
        return [future.result() for future in futures]


@router.post("/build")
def build(payload: dict = Body(...), session: Session = Depends(get_session)) -> dict:
    """Derive the voice profile and save it.

    Sources are read independently; one that refuses is recorded as a gap and
    the profile is built from the rest. It fails only when nothing is readable.
    """
    brand_name = (payload.get("brand_name") or "").strip()
    website_url = (payload.get("website_url") or "").strip()
    instagram_url = (payload.get("instagram_url") or "").strip()
    tiktok_url = (payload.get("tiktok_url") or "").strip()
    document_text = (payload.get("document_text") or "").strip()

    sources: list[dict] = _read_remote_sources(website_url, instagram_url)
    if document_text:
        sources.append(
            {
                "source": "pasted copy",
                "text": document_text[:20_000],
                "ok": True,
                "blocked": False,
                "note": "",
                "colors": [],
                "url": None,
                "title": None,
            }
        )

    if not sources:
        raise HTTPException(
            status_code=400,
            detail="Give at least one source: a website, an Instagram profile, or some copy.",
        )

    try:
        profile = build_brand_voice(brand_name, sources)
    except AIError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    colors: list[str] = []
    for source in sources:
        for colour in source.get("colors") or []:
            if colour not in colors:
                colors.append(colour)

    brand = _current(session) or BrandDNA()
    brand.brand_name = brand_name or brand.brand_name
    brand.website_url = website_url or None
    brand.instagram_url = instagram_url or None
    brand.tiktok_url = tiktok_url or None
    brand.document_text = document_text or None
    brand.extracted_voice = profile
    brand.extracted_colors = colors
    brand.extracted_aesthetic = profile.get("aesthetic")
    brand.target_audience = profile.get("target_audience")
    brand.key_messages = profile.get("key_messages")
    brand.updated_at = datetime.utcnow()
    session.add(brand)
    session.commit()
    session.refresh(brand)

    result = _serialise(brand)
    result["sources"] = [
        {
            "source": s.get("source"),
            "ok": bool(s.get("text", "").strip()),
            "blocked": s.get("blocked", False),
            "note": s.get("note", ""),
            "chars": len(s.get("text") or ""),
        }
        for s in sources
    ]
    return result


@router.put("/")
def update_brand(payload: dict = Body(...), session: Session = Depends(get_session)) -> dict:
    """Hand-edit the saved profile — the model's read is a draft, not gospel."""
    brand = _current(session) or BrandDNA()

    for field in ("brand_name", "website_url", "instagram_url", "tiktok_url", "document_text"):
        if field in payload:
            setattr(brand, field, payload[field] or None)
    if "extracted_voice" in payload:
        brand.extracted_voice = payload["extracted_voice"]
    if "extracted_colors" in payload:
        brand.extracted_colors = payload["extracted_colors"]
    for field in ("extracted_aesthetic", "target_audience", "key_messages"):
        if field in payload:
            setattr(brand, field, payload[field] or None)

    brand.updated_at = datetime.utcnow()
    session.add(brand)
    session.commit()
    session.refresh(brand)
    return _serialise(brand)
