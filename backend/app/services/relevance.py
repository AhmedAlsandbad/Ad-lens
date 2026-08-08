"""Relevance scoring.

Rank, never drop. A search for "perfume" in Egypt returns ads written
entirely in Arabic (عطور) that contain no Latin characters at all. Filtering
results by "does the body contain the query" deletes precisely the most
relevant local ads.

So every ad the scraper returns is kept. Scoring only decides the order:
advertiser name beats landing URL beats body, and a long body scores lower
per hit than a short one — a keyword in a 900-word wall of text says much
less than the same keyword in a six-word headline.
"""

from __future__ import annotations

import re
import unicodedata

W_PAGE_NAME = 5.0
W_LINK = 3.0
W_TITLE = 2.5
W_BODY = 2.0
W_PHRASE_BONUS = 3.0

# Arabic letters that vary by orthography rather than by meaning.
_ARABIC_NORMALISE = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ى": "ي",
        "ئ": "ي",
        "ؤ": "و",
        "ة": "ه",
        "ـ": "",  # tatweel
    }
)

_DIACRITICS = re.compile(r"[ً-ٰٟۖ-ۭ]")
_TOKEN = re.compile(r"[\w؀-ۿ]+", re.UNICODE)


def normalise(text: str | None) -> str:
    """Case-fold Latin, unify Arabic orthography, strip diacritics."""
    if not text:
        return ""
    folded = unicodedata.normalize("NFKC", text).casefold()
    folded = _DIACRITICS.sub("", folded)
    return folded.translate(_ARABIC_NORMALISE)


def tokenise(text: str | None) -> list[str]:
    return _TOKEN.findall(normalise(text))


def _field_score(
    tokens: list[str], field: str | None, weight: float, damping: float = 1.0
) -> float:
    if not field or not tokens:
        return 0.0
    haystack = normalise(field)
    if not haystack:
        return 0.0
    hits = sum(1 for token in tokens if token in haystack)
    return (hits / len(tokens)) * weight * damping


def _length_damping(body: str | None) -> float:
    """A hit in a short line counts for more than a hit in an essay."""
    length = len(body or "")
    if length <= 200:
        return 1.0
    return 200.0 / length if length < 2000 else 0.1


def score_ad(ad: dict, query: str) -> float:
    """Score one normalised ad dict against the query. Higher is better."""
    tokens = tokenise(query)
    if not tokens:
        return 0.0

    body = ad.get("body") or ""
    score = 0.0
    score += _field_score(tokens, ad.get("page_name"), W_PAGE_NAME)
    score += _field_score(tokens, ad.get("link_url"), W_LINK)
    score += _field_score(tokens, ad.get("title"), W_TITLE)
    score += _field_score(tokens, body, W_BODY, _length_damping(body))

    # Whole-phrase match anywhere is a strong signal on its own.
    phrase = normalise(query).strip()
    if phrase:
        blob = normalise(" ".join(str(ad.get(f) or "") for f in ("page_name", "title", "link_url")))
        if phrase in blob:
            score += W_PHRASE_BONUS
        elif phrase in normalise(body):
            score += W_PHRASE_BONUS / 2

    return round(score, 4)


def sort_ads(ads: list[dict], sort: str) -> list[dict]:
    """Order results. Nothing is ever removed here."""

    def longevity_key(ad: dict) -> tuple:
        return (ad.get("days_running") if ad.get("days_running") is not None else -1,)

    if sort == "longevity":
        return sorted(ads, key=lambda a: (-longevity_key(a)[0], -(a.get("relevance_score") or 0)))
    if sort == "recent":
        return sorted(ads, key=lambda a: (longevity_key(a)[0], -(a.get("relevance_score") or 0)))
    # relevance: score first, then let the longer-running ad win ties
    return sorted(
        ads,
        key=lambda a: (-(a.get("relevance_score") or 0), -longevity_key(a)[0]),
    )
