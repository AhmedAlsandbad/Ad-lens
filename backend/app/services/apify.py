"""Apify scraper client for the public Meta Ad Library.

Why a scraper and not the official API: Graph API ``ads_archive`` only
returns non-political ads that reached the EU. For Egypt, Saudi Arabia and
the UAE it returns nothing at all for ordinary commercial ads. That is
documented Meta behaviour, not a bug to work around, so this tool reads the
public Ad Library website through an actor instead.

The actor takes *search URLs*, never ad ids — which is why callers must
persist everything a search returns (see ScrapedAd).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from urllib.parse import quote

import httpx

from ..config import settings

RUN_URL = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
AD_LIBRARY_SEARCH = "https://www.facebook.com/ads/library/"

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "data" / "sample_ads.json"

VALID_STATUS = {"active", "all", "inactive"}
VALID_MEDIA = {"all", "video", "image"}
DEPTH_CHOICES = (50, 100, 250, 500, 1000)

# Roughly $0.75 per 1,000 ads.
COST_PER_AD_USD = 0.00075


class ScraperError(RuntimeError):
    """The scrape could not be completed."""


def clamp_depth(limit: int | None) -> int:
    """Snap the requested depth to an offered tier. Each unit costs money."""
    if not limit or limit < 1:
        return DEPTH_CHOICES[0]
    if limit >= DEPTH_CHOICES[-1]:
        return DEPTH_CHOICES[-1]
    for choice in DEPTH_CHOICES:
        if limit <= choice:
            return choice
    return DEPTH_CHOICES[-1]


def estimated_cost(limit: int) -> float:
    return round(limit * COST_PER_AD_USD, 4)


def build_search_url(
    query: str,
    country: str = "EG",
    status: str = "active",
    media_type: str = "all",
) -> str:
    """Compose the Ad Library search URL the actor will open.

    Filters belong here, in the URL — not in Python after the fact. Filtering
    locally means paying to download ads you then throw away: ask for 100
    video ads, filter afterwards, and you may be left with 17.
    """
    status = status if status in VALID_STATUS else "active"
    media_type = media_type if media_type in VALID_MEDIA else "all"
    country = (country or "EG").upper()

    params = (
        f"active_status={status}"
        "&ad_type=all"
        f"&country={quote(country)}"
        f"&q={quote(query or '')}"
        "&search_type=keyword_unordered"
        f"&media_type={media_type}"
    )
    return f"{AD_LIBRARY_SEARCH}?{params}"


def _actor_path() -> str:
    return settings.apify_actor.replace("/", "~")


def _read_timeout_for(limit: int) -> float:
    """About 15 seconds per 50 ads, scaling linearly — plus headroom."""
    return max(120.0, (limit / 50.0) * 20.0 + 90.0)


def load_sample_items() -> list[dict]:
    """The bundled offline snapshot, so the app runs with no token at all."""
    if not SAMPLE_PATH.exists():
        return []
    with SAMPLE_PATH.open(encoding="utf-8") as fh:
        data = json.load(fh)
    return data if isinstance(data, list) else data.get("items", [])


def fetch_ads(
    query: str,
    country: str = "EG",
    status: str = "active",
    media_type: str = "all",
    limit: int = 50,
) -> list[dict]:
    """Run the actor synchronously and return its raw dataset items.

    Retries dropped connections but never timeouts: a connection error means
    the request never arrived, so retrying is free. A timeout may mean the
    scrape ran and only the reply was lost — retrying that risks paying twice
    for one answer.
    """
    if not settings.apify_token:
        raise ScraperError("APIFY_TOKEN is not set")

    url = RUN_URL.format(actor=_actor_path())
    payload = {
        "urls": [{"url": build_search_url(query, country, status, media_type)}],
        "count": limit,
        "limitPerSource": limit,
        "scrapeAdDetails": False,
    }
    timeout = httpx.Timeout(connect=20.0, read=_read_timeout_for(limit), write=30.0, pool=30.0)

    last_error: Exception | None = None
    for attempt in range(3):
        try:
            response = httpx.post(
                url,
                params={"token": settings.apify_token},
                json=payload,
                timeout=timeout,
            )
            response.raise_for_status()
            items = response.json()
            if isinstance(items, dict):
                items = items.get("items", [])
            return [i for i in items if isinstance(i, dict)]
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError) as exc:
            # Never arrived. Safe to send again.
            last_error = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
        except httpx.TimeoutException as exc:
            # May have run to completion with only the response lost. Do not
            # re-send; a retry here can be charged twice for one scrape.
            raise ScraperError(
                "The scrape timed out. It may still have run — check your Apify "
                "console before retrying so you are not charged twice."
            ) from exc
        except httpx.HTTPStatusError as exc:
            detail = exc.response.text[:300]
            raise ScraperError(f"Apify returned {exc.response.status_code}: {detail}") from exc
        except json.JSONDecodeError as exc:
            raise ScraperError("Apify returned a response that was not JSON") from exc

    raise ScraperError(f"Could not reach Apify after 3 attempts: {last_error}")
