"""In-process async event bus + durable event audit.

Single-node works out of the box. For multi-worker deployments, publish/forward
through Redis pub/sub (settings.redis_url) — the interface below stays the same.
Every event is also appended to `events` (append-only) best-effort; in-memory
fan-out still works if the DB is unavailable.
"""

from __future__ import annotations

import asyncio
import logging

from app.db.models import EventRow
from app.db.session import SessionLocal
from app.events.schemas import Event

log = logging.getLogger("resqwave.events")


class EventBus:
    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[Event]] = []

    def subscribe(self) -> asyncio.Queue[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[Event]) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def _persist(self, event: Event) -> bool:
        """Append event to DB; best-effort (never break live fan-out)."""
        try:
            async with SessionLocal() as session:
                session.add(
                    EventRow(
                        id=str(event.id),
                        type=event.type.value,
                        ts=event.ts,
                        trip_id=event.trip_id,
                        payload=event.model_dump(mode="json").get("payload", {}),
                    )
                )
                await session.commit()
            return True
        except Exception as exc:  # noqa: BLE001 - in-memory still works
            log.warning("event persistence skipped: %s", exc)
            return False

    async def publish(self, event: Event) -> None:
        await self._persist(event)
        for queue in list(self._subscribers):
            await queue.put(event)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)


bus = EventBus()
