"""FastAPI application entrypoint."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .config import settings
from .db import init_db
from .routers import ads, brand, generate, swipe


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Ad Lens",
    version=__version__,
    summary="Find competitor ads that have been running long enough to be profitable.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(ads.router)
app.include_router(swipe.router)
app.include_router(brand.router)
app.include_router(generate.router)


@app.get("/health")
def health() -> dict:
    """Liveness plus an honest report of which integrations are wired up."""
    return {
        "status": "ok",
        "version": __version__,
        "scraper_configured": settings.has_scraper,
        "ai_configured": settings.has_ai,
        "model": settings.ai_model,
        "ai_provider": settings.ai_provider,
    }
