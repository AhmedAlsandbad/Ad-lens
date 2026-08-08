"""Database engine and session handling.

The JSON serializer is pinned to ensure_ascii=False so Arabic survives the
round-trip into SQLite as real characters rather than \\uXXXX escapes.
"""

from __future__ import annotations

import json
from collections.abc import Iterator

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from .config import settings


def _json_dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False)


def _make_engine(url: str | None = None):
    url = url or settings.database_url
    kwargs: dict = {
        "echo": False,
        "json_serializer": _json_dumps,
        "connect_args": {"check_same_thread": False},
    }
    if url.endswith(":memory:"):
        kwargs["poolclass"] = StaticPool
    return create_engine(url, **kwargs)


engine = _make_engine()


def init_db() -> None:
    # Import for side effects: model classes must be registered on SQLModel.metadata
    # before create_all runs.
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session() -> Iterator[Session]:
    with Session(engine) as session:
        yield session
