"""In-process async event bus.

Single-node works out of the box. For multi-worker deployments, publish/forward
through Redis pub/sub (settings.redis_url) — the interface below stays the same.
"""

from __future__ import annotations

import asyncio

from app.events.schemas import Event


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

    async def publish(self, event: Event) -> None:
        for queue in list(self._subscribers):
            await queue.put(event)

    @property
    def subscriber_count(self) -> int:
        return len(self._subscribers)


bus = EventBus()
