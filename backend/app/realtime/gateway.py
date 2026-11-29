"""WebSocket gateway: stream bus events to dashboard clients."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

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
