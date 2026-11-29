"""In-memory per-visit SSE event bus with bounded Last-Event-ID replay buffer."""

from __future__ import annotations

import asyncio
import threading
from collections import deque
from collections.abc import AsyncIterator
from dataclasses import dataclass

from app.contracts.ui_views import SSEEventPayload

DEFAULT_MAX_REPLAY = 100
DEFAULT_QUEUE_MAXSIZE = 256


@dataclass(slots=True)
class _Subscriber:
    """Active per-visit subscriber queue paired with its owning asyncio event loop."""

    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[tuple[str, SSEEventPayload] | None]


class InMemoryEventBus:
    """Thread-safe in-memory pub/sub EventBusProtocol implementation for SSE streams.

    Features:
    - Per-visit subscriber ``asyncio.Queue`` fan-out.
    - Bounded per-visit replay buffer (last 100 events by default) supporting
      ``Last-Event-ID`` catch-up after basement offline drops or browser reconnects.
    - Both ``async def publish(...)`` and synchronous ``publish_sync(...)`` helpers
      so sync pipeline workers and async FastAPI handlers work seamlessly together.
    """

    def __init__(
        self,
        *,
        max_replay: int = DEFAULT_MAX_REPLAY,
        queue_maxsize: int = DEFAULT_QUEUE_MAXSIZE,
    ) -> None:
        if max_replay < 1:
            raise ValueError("max_replay must be >= 1")
        if queue_maxsize < 1:
            raise ValueError("queue_maxsize must be >= 1")
        self._max_replay = max_replay
        self._queue_maxsize = queue_maxsize
        self._lock = threading.RLock()
        self._seq_by_visit: dict[str, int] = {}
        self._replay_by_visit: dict[str, deque[tuple[str, SSEEventPayload]]] = {}
        self._subscribers: dict[str, list[_Subscriber]] = {}

    @staticmethod
    def _enqueue_nowait(
        queue: asyncio.Queue[tuple[str, SSEEventPayload] | None],
        item: tuple[str, SSEEventPayload] | None,
    ) -> None:
        """Push an event or close sentinel without blocking, evicting oldest if full."""
        if queue.full():
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            queue.put_nowait(item)
        except asyncio.QueueFull:
            pass

    def _record_and_fanout(self, event: SSEEventPayload) -> str:
        """Assign monotonic event ID, append to bounded replay buffer, and notify subscribers."""
        visit_id = event.visit_id
        with self._lock:
            seq = self._seq_by_visit.get(visit_id, 0) + 1
            self._seq_by_visit[visit_id] = seq
            event_id = str(seq)
            buf = self._replay_by_visit.get(visit_id)
            if buf is None:
                buf = deque(maxlen=self._max_replay)
                self._replay_by_visit[visit_id] = buf
            entry = (event_id, event)
            buf.append(entry)
            subscribers = list(self._subscribers.get(visit_id, ()))

        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        for sub in subscribers:
            if sub.loop.is_closed():
                continue
            if running_loop is sub.loop:
                self._enqueue_nowait(sub.queue, entry)
            else:
                try:
                    sub.loop.call_soon_threadsafe(self._enqueue_nowait, sub.queue, entry)
                except RuntimeError:
                    # Event loop closed concurrently during shutdown.
                    continue

        return event_id

    async def publish(self, event: SSEEventPayload) -> None:
        """Publish an SSEEventPayload to all subscribers of ``event.visit_id``."""
        self._record_and_fanout(event)

    def publish_sync(self, event: SSEEventPayload) -> str:
        """Synchronously publish an SSEEventPayload from sync or worker-thread callers.

        Returns the assigned monotonic string event ID.
        """
        return self._record_and_fanout(event)

    def get_replay_events(
        self,
        visit_id: str,
        *,
        last_event_id: str | None = None,
    ) -> list[tuple[str, SSEEventPayload]]:
        """Return buffered ``(event_id, event)`` pairs newer than ``last_event_id``.

        If ``last_event_id`` is ``None`` or empty, returns an empty list (live tail only).
        Passing ``last_event_id="0"`` replays all currently buffered events for the visit.
        """
        if last_event_id is None or not str(last_event_id).strip():
            return []
        cursor = str(last_event_id).strip()
        with self._lock:
            buffered = list(self._replay_by_visit.get(visit_id, ()))
        if not buffered:
            return []

        for idx, (eid, _) in enumerate(buffered):
            if eid == cursor:
                return buffered[idx + 1 :]

        try:
            cursor_seq = int(cursor)
        except ValueError:
            return []

        result: list[tuple[str, SSEEventPayload]] = []
        for eid, ev in buffered:
            try:
                if int(eid) > cursor_seq:
                    result.append((eid, ev))
            except ValueError:
                continue
        return result

    def get_history(self, visit_id: str) -> list[SSEEventPayload]:
        """Return all buffered SSEEventPayloads for a visit (oldest to newest)."""
        with self._lock:
            return [ev for _, ev in self._replay_by_visit.get(visit_id, ())]

    def subscriber_count(self, visit_id: str) -> int:
        """Return the number of active subscribers for ``visit_id``."""
        with self._lock:
            return len(self._subscribers.get(visit_id, ()))

    def clear(self, visit_id: str | None = None) -> None:
        """Clear replay buffers and close active subscriber queues (for one or all visits)."""
        subs_to_close: list[_Subscriber] = []
        with self._lock:
            if visit_id is None:
                self._replay_by_visit.clear()
                self._seq_by_visit.clear()
                for subs in self._subscribers.values():
                    subs_to_close.extend(subs)
                self._subscribers.clear()
            else:
                self._replay_by_visit.pop(visit_id, None)
                self._seq_by_visit.pop(visit_id, None)
                subs_to_close.extend(self._subscribers.pop(visit_id, ()))

        try:
            running_loop = asyncio.get_running_loop()
        except RuntimeError:
            running_loop = None

        for sub in subs_to_close:
            if sub.loop.is_closed():
                continue
            if running_loop is sub.loop:
                self._enqueue_nowait(sub.queue, None)
            else:
                try:
                    sub.loop.call_soon_threadsafe(self._enqueue_nowait, sub.queue, None)
                except RuntimeError:
                    continue

    async def subscribe_with_ids(
        self,
        visit_id: str,
        *,
        last_event_id: str | None = None,
    ) -> AsyncIterator[tuple[str, SSEEventPayload]]:
        """Yield ``(event_id, SSEEventPayload)`` pairs with optional ``Last-Event-ID`` catch-up."""
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue[tuple[str, SSEEventPayload] | None] = asyncio.Queue(
            maxsize=self._queue_maxsize
        )
        sub = _Subscriber(loop=loop, queue=queue)

        # Register subscriber atomically before capturing replay snapshot so no event is missed.
        with self._lock:
            self._subscribers.setdefault(visit_id, []).append(sub)
            replay = self.get_replay_events(visit_id, last_event_id=last_event_id)

        last_yielded_seq = -1
        try:
            for eid, ev in replay:
                try:
                    last_yielded_seq = max(last_yielded_seq, int(eid))
                except ValueError:
                    pass
                yield eid, ev

            while True:
                item = await queue.get()
                if item is None:
                    break
                eid, ev = item
                try:
                    seq = int(eid)
                    if seq <= last_yielded_seq:
                        continue
                    last_yielded_seq = seq
                except ValueError:
                    pass
                yield eid, ev
        finally:
            with self._lock:
                subs = self._subscribers.get(visit_id)
                if subs is not None:
                    try:
                        subs.remove(sub)
                    except ValueError:
                        pass
                    if not subs:
                        self._subscribers.pop(visit_id, None)

    async def subscribe(
        self,
        visit_id: str,
        *,
        last_event_id: str | None = None,
    ) -> AsyncIterator[SSEEventPayload]:
        """Yield live ``SSEEventPayload`` events for ``visit_id`` (with optional catch-up)."""
        async for _, event in self.subscribe_with_ids(
            visit_id, last_event_id=last_event_id
        ):
            yield event
