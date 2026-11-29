"""WebSocket gateway + durable event history."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EventRow
from app.db.session import get_db
from app.events.bus import EventBus

router = APIRouter(tags=["realtime"])

connections: set[WebSocket] = set()


@router.websocket("/api/v1/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket.accept()
    connections.add(websocket)
    try:
        while True:
            # We don't require client messages; keep the socket open. A ping/pong
            # heartbeat can be layered on. Receiving keeps us aware of disconnects.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        pass
    finally:
        connections.discard(websocket)


@router.get("/api/v1/events")
async def list_events(
    event_type: str | None = Query(default=None, alias="type"),
    trip_id: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Append-only event audit history (objective 8), newest first."""
    stmt = select(EventRow).order_by(EventRow.ts.desc()).limit(limit)
    if event_type:
        stmt = stmt.where(EventRow.type == event_type)
    if trip_id:
        stmt = stmt.where(EventRow.trip_id == trip_id)
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": r.id,
            "type": r.type,
            "ts": r.ts.isoformat() if r.ts else None,
            "trip_id": r.trip_id,
            "payload": r.payload or {},
        }
        for r in rows
    ]


async def _fanout(bus: EventBus) -> None:
    """Background task: forward every bus event to all connected sockets."""
    queue = bus.subscribe()
    try:
        while True:
            event = await queue.get()
            data = event.model_dump(mode="json")
            dead: list[WebSocket] = []
            for ws in list(connections):
                try:
                    await ws.send_json(data)
                except Exception:  # noqa: BLE001
                    dead.append(ws)
            for ws in dead:
                connections.discard(ws)
    except asyncio.CancelledError:
        bus.unsubscribe(queue)
        raise
