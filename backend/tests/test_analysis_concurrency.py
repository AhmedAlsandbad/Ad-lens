"""Concurrency: parallel creative downloads, and one model call per ad."""

from __future__ import annotations

import threading
import time

import pytest
from sqlmodel import Session, SQLModel, select

from app.db import _make_engine
from app.models import AdAnalysisCache
from app.services import analysis as analysis_service
from app.services import media as media_service
from app.services.search import run_search

# --- collect_creative_blocks ----------------------------------------------


@pytest.fixture
def slow_fetch(monkeypatch):
    """Fake fetch: each URL sleeps its own delay; 'bad' URLs fail."""
    state = {"active": 0, "peak": 0, "fetched": []}
    lock = threading.Lock()

    def fake(url, client=None):
        with lock:
            state["active"] += 1
            state["peak"] = max(state["peak"], state["active"])
            state["fetched"].append(url)
        try:
            delay = float(url.rsplit("delay=", 1)[1]) if "delay=" in url else 0.0
            time.sleep(delay)
            if "bad" in url:
                return None
            return {"type": "image", "url": url}
        finally:
            with lock:
                state["active"] -= 1

    monkeypatch.setattr(media_service, "fetch_image_block", fake)
    return state


def test_creatives_are_fetched_concurrently_and_in_order(slow_fetch):
    # Later URLs finish first; the result must still follow URL order.
    urls = [f"https://cdn.test/{i}.png?delay={0.4 - i * 0.1:.1f}" for i in range(4)]
    ad = {"video_preview_image": urls[0], "image_urls": urls[1:]}

    started = time.perf_counter()
    blocks = media_service.collect_creative_blocks(ad)
    elapsed = time.perf_counter() - started

    assert [b["url"] for b in blocks] == urls
    assert slow_fetch["peak"] > 1
    # Sequential would take 0.4 + 0.3 + 0.2 + 0.1 = 1.0s.
    assert elapsed < 0.8


def test_failures_are_skipped_and_backfilled_in_order(slow_fetch):
    urls = [
        "https://cdn.test/a.png?delay=0.05",
        "https://cdn.test/bad1.png",
        "https://cdn.test/b.png?delay=0.02",
        "https://cdn.test/bad2.png",
        "https://cdn.test/c.png",
        "https://cdn.test/d.png",
        "https://cdn.test/e.png",
    ]
    blocks = media_service.collect_creative_blocks({"image_urls": urls}, limit=4)

    assert [b["url"] for b in blocks] == [urls[0], urls[2], urls[4], urls[5]]
    # Only as many extra downloads as there were failures: e.png is never fetched.
    assert urls[6] not in slow_fetch["fetched"]


def test_limit_is_respected_and_nothing_extra_is_downloaded(slow_fetch):
    urls = [f"https://cdn.test/{i}.png" for i in range(8)]
    blocks = media_service.collect_creative_blocks({"image_urls": urls}, limit=2)

    assert [b["url"] for b in blocks] == urls[:2]
    assert sorted(slow_fetch["fetched"]) == sorted(urls[:2])


def test_a_crashing_fetch_does_not_sink_the_others(monkeypatch):
    def flaky(url, client=None):
        if "boom" in url:
            raise RuntimeError("bug")
        return {"url": url}

    monkeypatch.setattr(media_service, "fetch_image_block", flaky)
    blocks = media_service.collect_creative_blocks(
        {"image_urls": ["https://x/1", "https://x/boom", "https://x/2"]}
    )
    assert [b["url"] for b in blocks] == ["https://x/1", "https://x/2"]


def test_no_creatives_means_no_blocks(slow_fetch):
    assert media_service.collect_creative_blocks({}) == []
    assert media_service.collect_creative_blocks({"image_urls": ["https://x/1"]}, limit=0) == []


# --- analyse() under concurrent requests -----------------------------------


@pytest.fixture
def file_engine(tmp_path):
    """A real file database: one connection per thread, like production."""
    eng = _make_engine(f"sqlite:///{tmp_path / 'race.db'}")
    SQLModel.metadata.create_all(eng)
    with Session(eng) as s:
        run_search(s, q="perfume")  # offline sample; makes ads resolvable by id
    yield eng
    eng.dispose()


@pytest.fixture
def slow_model(monkeypatch):
    calls: list[str] = []
    lock = threading.Lock()

    def fake_analyze(ad, blocks):
        with lock:
            calls.append(ad["id"])
            n = len(calls)
        time.sleep(0.3)
        return {"hook_type": f"call-{n}"}

    monkeypatch.setattr(analysis_service, "analyze_ad", fake_analyze)
    monkeypatch.setattr(analysis_service, "collect_creative_blocks", lambda ad: [])
    return calls


def _race(engine, ad_id: str, refresh: bool = False, n: int = 2):
    barrier = threading.Barrier(n)
    results: list = [None] * n
    errors: list[BaseException] = []

    def worker(i):
        try:
            with Session(engine) as s:
                barrier.wait()
                results[i] = analysis_service.analyse(s, ad_id, refresh=refresh)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
    return results, errors


def test_concurrent_requests_pay_for_one_model_call(file_engine, slow_model):
    results, errors = _race(file_engine, "90000000001")

    assert errors == []
    assert slow_model == ["90000000001"]
    assert sorted(r["cached"] for r in results) == [False, True]
    assert results[0]["analysis"] == results[1]["analysis"] == {"hook_type": "call-1"}
    with Session(file_engine) as s:
        rows = s.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == "90000000001"))
        assert len(rows.all()) == 1
    assert analysis_service._ad_locks == {}


def test_concurrent_refreshes_share_one_fresh_call(file_engine, slow_model):
    with Session(file_engine) as s:
        s.add(AdAnalysisCache(ad_id="90000000001", analysis={"hook_type": "old"}, model="m"))
        s.commit()

    results, errors = _race(file_engine, "90000000001", refresh=True)

    assert errors == []
    assert len(slow_model) == 1
    assert all(r["analysis"] == {"hook_type": "call-1"} for r in results)


def test_store_survives_a_concurrent_insert(file_engine):
    """Another process can insert between our read and our write."""
    with Session(file_engine) as other:
        other.add(AdAnalysisCache(ad_id="90000000001", analysis={"v": "theirs"}, model="m"))
        other.commit()

    with Session(file_engine) as s:
        real_exec = s.exec
        missed = {"done": False}

        class _Empty:
            def first(self):
                return None

        def exec_missing_once(stmt, *args, **kwargs):
            # The first cache-row read "misses", as if the other insert had
            # not landed yet; the write then collides with the unique ad_id.
            if not missed["done"]:
                missed["done"] = True
                return _Empty()
            return real_exec(stmt, *args, **kwargs)

        s.exec = exec_missing_once
        analysis_service._store(s, "90000000001", {"v": "ours"})

    with Session(file_engine) as s:
        rows = s.exec(select(AdAnalysisCache).where(AdAnalysisCache.ad_id == "90000000001")).all()
        assert [r.analysis for r in rows] == [{"v": "ours"}]
