"""Date parsing for scraper items.

Each item carries the start date twice: ``start_date`` as a Unix epoch
integer and ``start_date_formatted`` as a string. The obvious line

    parse(raw.get("start_date") or raw.get("start_date_formatted"))

is wrong. The epoch int is truthy, so it short-circuits into a string-only
parser, that parser fails, and every ad comes back with days_running: null —
which quietly destroys the one signal this whole tool ranks on.

So: try every candidate, and take the first that actually *parses*, not the
first that is merely truthy.
"""

from __future__ import annotations

from datetime import UTC, datetime

# Epoch values outside this window are treated as junk rather than dates.
_MIN_EPOCH = 946_684_800  # 2000-01-01
_MAX_EPOCH = 4_102_444_800  # 2100-01-01

_STRING_FORMATS = (
    "%Y-%m-%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%Y/%m/%d",
    "%b %d, %Y",
    "%B %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%d-%m-%Y",
)


def _from_epoch(value: float) -> datetime | None:
    # Milliseconds are common enough to be worth detecting.
    if abs(value) > 1e11:
        value = value / 1000.0
    if not (_MIN_EPOCH <= value <= _MAX_EPOCH):
        return None
    try:
        return datetime.fromtimestamp(value, tz=UTC).replace(tzinfo=None)
    except (OverflowError, OSError, ValueError):
        return None


def coerce_date(value: object) -> datetime | None:
    """Turn one candidate into a naive UTC datetime, or None if it isn't a date."""
    # bool subclasses int; True would otherwise become 1970-01-01.
    if value is None or isinstance(value, bool):
        return None

    if isinstance(value, datetime):
        return value.astimezone(UTC).replace(tzinfo=None) if value.tzinfo else value

    if isinstance(value, (int, float)):
        return _from_epoch(float(value))

    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None

        # Numeric strings are epochs wearing a disguise.
        try:
            return _from_epoch(float(text))
        except ValueError:
            pass

        iso = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(iso)
            return parsed.astimezone(UTC).replace(tzinfo=None) if parsed.tzinfo else parsed
        except ValueError:
            pass

        for fmt in _STRING_FORMATS:
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue

    return None


def parse_first_date(*candidates: object) -> datetime | None:
    """First candidate that parses wins — truthiness is not the test."""
    for candidate in candidates:
        parsed = coerce_date(candidate)
        if parsed is not None:
            return parsed
    return None


def days_between(start: datetime | None, end: datetime | None = None) -> int | None:
    """Whole days from start to end (default: now). Never negative."""
    if start is None:
        return None
    end = end or datetime.utcnow()
    return max(0, (end - start).days)
