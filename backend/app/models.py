"""The tables.

AdAnalysisCache and ScrapedAd are load-bearing, not conveniences:

* ScrapedAd is the only way a live ad can be resolved by id at all. The
  scraper takes search URLs, never ad ids, so unless every returned ad is
  persisted at search time, Save and Analyse have nothing to look up.
* AdAnalysisCache stops the same ad being sent to the model twice. Every AI
  call checks it first.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Column, Text
from sqlmodel import Field, SQLModel


def utcnow() -> datetime:
    return datetime.utcnow()


class BrandDNA(SQLModel, table=True):
    __tablename__ = "brand_dna"

    id: int | None = Field(default=None, primary_key=True)
    brand_name: str = Field(default="")
    website_url: str | None = None
    instagram_url: str | None = None
    tiktok_url: str | None = None
    document_text: str | None = Field(default=None, sa_column=Column(Text))
    extracted_voice: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    extracted_colors: list[str] | None = Field(default=None, sa_column=Column(JSON))
    extracted_aesthetic: str | None = Field(default=None, sa_column=Column(Text))
    target_audience: str | None = Field(default=None, sa_column=Column(Text))
    key_messages: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)


class SavedAd(SQLModel, table=True):
    __tablename__ = "saved_ad"

    id: int | None = Field(default=None, primary_key=True)
    meta_ad_id: str = Field(unique=True, index=True)
    page_name: str | None = None
    ad_creative_body: str | None = Field(default=None, sa_column=Column(Text))
    ad_snapshot_url: str | None = Field(default=None, sa_column=Column(Text))
    video_url: str | None = Field(default=None, sa_column=Column(Text))
    start_date: datetime | None = None
    days_running: int | None = None
    countries: str | None = None
    ai_analysis: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    tags: list[str] | None = Field(default=None, sa_column=Column(JSON))
    notes: str | None = Field(default=None, sa_column=Column(Text))
    created_at: datetime = Field(default_factory=utcnow)


class AdAnalysisCache(SQLModel, table=True):
    __tablename__ = "ad_analysis_cache"

    id: int | None = Field(default=None, primary_key=True)
    ad_id: str = Field(unique=True, index=True)
    analysis: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    model: str = Field(default="")
    created_at: datetime = Field(default_factory=utcnow)


class ScrapedAd(SQLModel, table=True):
    """Every ad a search returns, kept verbatim so it can be resolved by id later.

    payload holds the raw scraper item — including the signed CDN URLs, which
    must be stored byte-for-byte or they 403.
    """

    __tablename__ = "scraped_ad"

    ad_id: str = Field(primary_key=True)
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    seen_at: datetime = Field(default_factory=utcnow)


class GeneratedScript(SQLModel, table=True):
    __tablename__ = "generated_script"

    id: int | None = Field(default=None, primary_key=True)
    title: str = Field(default="")
    platform: str = Field(default="both")
    hook: str | None = Field(default=None, sa_column=Column(Text))
    script: dict[str, Any] | None = Field(default=None, sa_column=Column(JSON))
    source_ad_id: str | None = None
    created_at: datetime = Field(default_factory=utcnow)


class SpendLog(SQLModel, table=True):
    """One paid (or free-but-metered) action: a scrape or a model call.

    est_cost_usd is our estimate, not the provider's invoice. Cache hits are
    never logged, because they cost nothing.
    """

    __tablename__ = "spend_log"

    id: int | None = Field(default=None, primary_key=True)
    ts: datetime = Field(default_factory=utcnow, index=True)
    kind: str = Field(index=True)  # "apify" | "llm"
    provider: str = Field(default="")
    model: str = Field(default="")
    units: int = Field(default=0)  # ads scraped, or input+output tokens
    est_cost_usd: float = Field(default=0.0)
    ref: str | None = Field(default=None, sa_column=Column(Text))
