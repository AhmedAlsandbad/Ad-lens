"""Query counts and client reuse: work that must not scale with row count."""

from __future__ import annotations

from contextlib import contextmanager

import pytest
from sqlalchemy import event

from app.models import SavedAd, ScrapedAd
from app.services import ai
from app.services.search import persist_scraped
from app.services.swipe import all_tags, list_saved


@contextmanager
def count_queries(engine):
    statements: list[str] = []

    def before(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", before)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", before)


def _raw(i: int) -> dict:
    return {"ad_archive_id": str(i), "page_name": f"Page {i}"}


def _norm(i: int) -> dict:
    return {"id": str(i)}


# --- persist_scraped -------------------------------------------------------


def test_persisting_1000_ads_takes_a_handful_of_queries(engine, session):
    raws = [_raw(i) for i in range(1000)]
    norms = [_norm(i) for i in range(1000)]

    with count_queries(engine) as first:
        assert persist_scraped(session, raws, norms) == 1000
    assert len(first) <= 10, len(first)

    # Second pass: every row exists, so it is all updates.
    raws[0] = {**raws[0], "page_name": "renamed"}
    with count_queries(engine) as second:
        assert persist_scraped(session, raws, norms) == 1000
    assert len(second) <= 10, len(second)

    session.expire_all()
    assert session.get(ScrapedAd, "0").payload["page_name"] == "renamed"
    assert len(session.exec(ScrapedAd.__table__.select()).all()) == 1000


def test_persist_mixes_new_and_existing_ids(session):
    persist_scraped(session, [_raw(1)], [_norm(1)])
    persist_scraped(session, [_raw(1), _raw(2)], [_norm(1), _norm(2)])
    assert session.get(ScrapedAd, "1") is not None
    assert session.get(ScrapedAd, "2") is not None


# --- swipe file -------------------------------------------------------------


@pytest.fixture
def swipe_rows(session):
    from datetime import datetime, timedelta

    base = datetime(2026, 1, 1)
    persist_scraped(session, [_raw(i) for i in range(40)], [_norm(i) for i in range(40)])
    for i in range(40):
        session.add(
            SavedAd(
                meta_ad_id=str(i),
                page_name=f"Page {i}",
                days_running=None if i % 10 == 0 else i,
                start_date=None if i % 7 == 0 else base + timedelta(days=i),
                created_at=base + timedelta(hours=i),
                tags=["even"] if i % 2 == 0 else ["odd", "50%_off"],
            )
        )
    session.commit()


def test_listing_the_swipe_file_does_not_query_per_row(engine, session, swipe_rows):
    with count_queries(engine) as statements:
        ads = list_saved(session)
    assert len(ads) == 40
    assert len(statements) <= 3, statements
    assert ads[0]["creative"] is not None


def _old_order(rows, sort):
    from datetime import datetime

    rows = sorted(rows, key=lambda r: r.id)
    if sort == "longevity":
        rows.sort(key=lambda r: r.days_running if r.days_running is not None else -1, reverse=True)
    elif sort == "recent":
        rows.sort(key=lambda r: r.start_date or datetime.min, reverse=True)
    else:
        rows.sort(key=lambda r: r.created_at, reverse=True)
    return [r.meta_ad_id for r in rows]


@pytest.mark.parametrize("sort", ["saved", "longevity", "recent"])
def test_sql_order_matches_the_old_python_sort(session, swipe_rows, sort):
    rows = session.exec(SavedAd.__table__.select()).all()
    assert [a["meta_ad_id"] for a in list_saved(session, sort=sort)] == _old_order(rows, sort)


def test_limit_offset_and_tag_filter(session, swipe_rows):
    everything = [a["meta_ad_id"] for a in list_saved(session)]
    page = [a["meta_ad_id"] for a in list_saved(session, limit=5, offset=10)]
    assert page == everything[10:15]

    odd = [a["meta_ad_id"] for a in list_saved(session, tag="odd")]
    assert len(odd) == 20 and all(int(i) % 2 for i in odd)
    assert [a["meta_ad_id"] for a in list_saved(session, tag="odd", limit=3, offset=2)] == odd[2:5]
    # LIKE wildcards in a tag are matched literally.
    assert len(list_saved(session, tag="50%_off")) == 20
    assert list_saved(session, tag="ev") == []  # substring of "even" is not a tag match


def test_summary_mode_skips_the_scrape_lookup(engine, session, swipe_rows):
    with count_queries(engine) as statements:
        ads = list_saved(session, summary=True)
    assert len(statements) == 1
    assert set(ads[0]) == {"id", "meta_ad_id", "page_name", "days_running"}


def test_swipe_endpoint_paging_and_summary(client, session, swipe_rows):
    body = client.get("/api/swipe/", params={"limit": 5, "offset": 5}).json()
    assert body["count"] == 5 and body["total"] == 40

    summary = client.get("/api/swipe/", params={"fields": "summary", "tag": "even"}).json()
    assert summary["count"] == summary["total"] == 20
    assert "creative" not in summary["ads"][0]

    # Default is unchanged: every ad, fully hydrated.
    full = client.get("/api/swipe/").json()
    assert full["count"] == 40 and "creative" in full["ads"][0]


def test_tags_come_from_one_query(engine, session, swipe_rows):
    with count_queries(engine) as statements:
        tags = all_tags(session)
    assert len(statements) == 1
    assert {"tag": "even", "count": 20} in tags


# --- LLM client reuse ---------------------------------------------------------


def test_anthropic_client_is_reused_per_key(monkeypatch):
    monkeypatch.setattr(ai, "_anthropic_clients", {})
    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-one")
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    if not ai.settings.has_ai:
        pytest.skip("provider selection does not use the Anthropic key here")

    first = ai._client()
    assert ai._client() is first

    monkeypatch.setenv("ANTHROPIC_API_KEY", "key-two")
    second = ai._client()
    assert second is not first
    assert ai._client() is second


def test_blanked_key_still_fails_loudly(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("AI_PROVIDER", "anthropic")
    with pytest.raises(ai.AIError):
        ai._client()


def test_http_client_is_shared(monkeypatch):
    monkeypatch.setattr(ai, "_http_client", None)
    first = ai._http()
    assert ai._http() is first
    first.close()
    assert ai._http() is not first  # a closed client is replaced, not reused
