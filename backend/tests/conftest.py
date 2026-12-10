"""Test setup.

The credentials are blanked here on purpose. Without this every test run
would hit the paid scraper and the paid model API — a suite that costs money
and takes a minute is a suite nobody runs. With them blank the code takes
its offline path, which is also the path worth testing.
"""

from __future__ import annotations

import os

os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["APIFY_TOKEN"] = ""
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

from app import db as db_module  # noqa: E402
from app.db import _make_engine, get_session  # noqa: E402
from app.main import app  # noqa: E402
from app.services.search import clear_search_cache  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_search_cache():
    """The scrape cache is module-level; never let one test's hit leak into another."""
    clear_search_cache()
    yield
    clear_search_cache()


@pytest.fixture
def engine():
    eng = _make_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(eng)
    previous = db_module.engine
    db_module.engine = eng
    yield eng
    db_module.engine = previous
    SQLModel.metadata.drop_all(eng)


@pytest.fixture
def session(engine):
    with Session(engine) as s:
        yield s


@pytest.fixture
def client(engine):
    def override():
        with Session(engine) as s:
            yield s

    app.dependency_overrides[get_session] = override
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
