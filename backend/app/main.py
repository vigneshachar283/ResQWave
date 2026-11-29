"""FastAPI application entry point."""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.db.session import init_db
from app.events.bus import bus
from app.hospitals.router import router as hospitals_router
from app.ingest.router import router as ingest_router
from app.realtime.gateway import _fanout, router as realtime_router
from app.signals.router import router as signals_router
from app.trips.router import router as trips_router

log = logging.getLogger("resqwave")
logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Best-effort DB init so the app can still boot for scaffolding/demo.
    try:
        await init_db()
        log.info("database initialized")
    except Exception as exc:  # noqa: BLE001
        log.warning("database init skipped: %s", exc)

    fanout = asyncio.create_task(_fanout(bus))
    try:
        yield
    finally:
        fanout.cancel()
        try:
            await fanout
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="ResQWave API",
    version="0.1.0",
    description="Small-scale ambulance dispatch demo: real-time tracking, optimized routing with haversine fallback + optional OSRM, hospital recommendation, simulated traffic green-wave, ETA, mid-journey reassessment, persisted events, and a live dashboard.",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_tags=[
        {"name": "system", "description": "health + root"},
        {"name": "ingest", "description": "ambulance GPS + hospital availability + signal ingest"},
        {"name": "hospitals", "description": "hospital recommendation + availability"},
        {"name": "trips", "description": "dispatch + route + ETA + reassess + recalculate"},
        {"name": "signals", "description": "traffic signals + simulated green-wave"},
        {"name": "realtime", "description": "WebSocket + persisted event history"},
    ],
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ingest_router)
app.include_router(hospitals_router)
app.include_router(trips_router)
app.include_router(signals_router)
app.include_router(realtime_router)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@app.get("/", tags=["system"])
async def root() -> dict[str, str]:
    return {"app": settings.app_name, "docs": "/docs", "ws": "/api/v1/ws"}
