"""Spend logging and budget caps for the paid actions: Apify scrapes and LLM calls.

Budgets come from .env (APIFY_/LLM_ DAILY_/MONTHLY_BUDGET_USD; empty means
unlimited). Days and months are UTC. A paid action is refused *before* it
runs if its estimated cost would take today's or this month's total past a
cap. Recording is best-effort: a logging failure never throws away a result
that was already paid for.
"""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session, select

from .. import db as db_module
from ..config import settings
from ..models import SpendLog

log = logging.getLogger("adlens.spend")

KINDS = ("apify", "llm")

_ENV_NAMES = {
    ("apify", "day"): "APIFY_DAILY_BUDGET_USD",
    ("apify", "month"): "APIFY_MONTHLY_BUDGET_USD",
    ("llm", "day"): "LLM_DAILY_BUDGET_USD",
    ("llm", "month"): "LLM_MONTHLY_BUDGET_USD",
}
_LABELS = {"apify": "Apify", "llm": "AI"}


class BudgetExceeded(RuntimeError):
    """A paid action would cross a configured spending cap. Maps to HTTP 402."""


def _now() -> datetime:
    return datetime.utcnow()


def period_starts(now: datetime | None = None) -> dict[str, datetime]:
    now = now or _now()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return {"day": day, "month": day.replace(day=1)}


def budgets(kind: str) -> dict[str, float | None]:
    if kind == "apify":
        return {"day": settings.apify_daily_budget_usd, "month": settings.apify_monthly_budget_usd}
    return {"day": settings.llm_daily_budget_usd, "month": settings.llm_monthly_budget_usd}


def _spent_since(session: Session, kind: str, since: datetime, until: datetime) -> float:
    total = session.exec(
        select(func.coalesce(func.sum(SpendLog.est_cost_usd), 0.0)).where(
            SpendLog.kind == kind, SpendLog.ts >= since, SpendLog.ts <= until
        )
    ).one()
    return float(total or 0.0)


def totals(session: Session, now: datetime | None = None) -> dict:
    """Spend today and this month, by kind, with the caps beside it."""
    now = now or _now()
    starts = period_starts(now)
    out: dict = {"currency": "USD", "day_start": starts["day"].isoformat() + "Z"}
    for kind in KINDS:
        caps = budgets(kind)
        out[kind] = {
            period: {
                "spent_usd": round(_spent_since(session, kind, starts[period], now), 4),
                "budget_usd": caps[period],
            }
            for period in ("day", "month")
        }
    return out


def ensure_budget(kind: str, estimate_usd: float, now: datetime | None = None) -> None:
    """Raise BudgetExceeded if spending `estimate_usd` now would cross a cap."""
    caps = budgets(kind)
    if all(cap is None for cap in caps.values()):
        return  # unlimited: no query at all
    now = now or _now()
    starts = period_starts(now)
    try:
        with Session(db_module.engine) as session:
            for period in ("day", "month"):
                cap = caps[period]
                if cap is None:
                    continue
                spent = _spent_since(session, kind, starts[period], now)
                if spent + estimate_usd > cap + 1e-9:
                    raise BudgetExceeded(_message(kind, period, spent, cap))
    except SQLAlchemyError:
        # No ledger to read (e.g. tables not created yet): fail closed only
        # when a cap is set, since that is what the user asked for.
        raise BudgetExceeded(
            f"{_LABELS[kind]} budget is set but spending could not be read, so the "
            "action was not run."
        ) from None


def _message(kind: str, period: str, spent: float, cap: float) -> str:
    label = "Daily" if period == "day" else "Monthly"
    wait = "wait until tomorrow (UTC)" if period == "day" else "wait until next month (UTC)"
    return (
        f"{label} {_LABELS[kind]} budget reached: ${spent:.2f} of ${cap:.2f} — "
        f"raise {_ENV_NAMES[(kind, period)]} or {wait}."
    )


def record(
    kind: str,
    *,
    provider: str = "",
    model: str = "",
    units: int = 0,
    est_cost_usd: float = 0.0,
    ref: str | None = None,
    ts: datetime | None = None,
) -> None:
    """Write one ledger row in its own session. Never raises."""
    try:
        with Session(db_module.engine) as session:
            session.add(
                SpendLog(
                    ts=ts or _now(),
                    kind=kind,
                    provider=provider,
                    model=model,
                    units=units,
                    est_cost_usd=round(est_cost_usd, 6),
                    ref=(ref or None) and ref[:500],
                )
            )
            session.commit()
    except SQLAlchemyError as exc:
        log.warning("Could not record %s spend of $%.4f: %s", kind, est_cost_usd, exc)


__all__ = [
    "BudgetExceeded",
    "budgets",
    "ensure_budget",
    "period_starts",
    "record",
    "totals",
]
