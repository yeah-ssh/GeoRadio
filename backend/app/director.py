"""Radio Director: owns the spoken timeline for one ride.

Priorities (lower = more urgent):
  P0 safety / traffic alert / turn cue / reroute prompt   -> interrupts any speech
  P1 answer to the rider's question                       -> interrupts filler speech
  P2 hyperlocal spot (POI, event)                         -> waits for a gap
  P3 programme segment (news brief)                       -> waits for a gap
Music (P4) is the client's continuous bed; it is ducked whenever an item plays.
"""
from __future__ import annotations

import heapq
import itertools
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Optional

P0, P1, P2, P3 = 0, 1, 2, 3
_ids = itertools.count(1)


@dataclass
class Item:
    priority: int
    kind: str
    text: str
    lang: str
    expect_reply: bool = False
    pending: Optional[dict] = None   # question this item asks, e.g. {"type": "reroute", ...}
    topic: Optional[str] = None
    meta: dict = field(default_factory=dict)
    id: int = field(default_factory=lambda: next(_ids))
    created: float = field(default_factory=time.time)
    ttl_s: float = 90.0

    @property
    def expired(self) -> bool:
        return time.time() - self.created > self.ttl_s


class Director:
    def __init__(self, play: Callable[[Item, bool], Awaitable[None]], stop: Callable[[int], Awaitable[None]]):
        self._play = play
        self._stop = stop
        self._q: list[tuple[int, int, Item]] = []
        self._seq = itertools.count()
        self.current: Optional[Item] = None
        self.started_at = 0.0
        self.last_end = 0.0
        self.history: list[Item] = []

    @property
    def talking(self) -> bool:
        if self.current and time.time() - self.started_at > self._max_len(self.current):
            self.current = None  # client never acked; don't wedge the radio
        return self.current is not None

    @staticmethod
    def _max_len(item: Item) -> float:
        return 8 + len(item.text) / 8.0

    def enqueue(self, item: Item) -> Item:
        heapq.heappush(self._q, (item.priority, next(self._seq), item))
        return item

    def queued(self, kind: str | None = None) -> int:
        return sum(1 for _, _, i in self._q if kind is None or i.kind == kind)

    def drop(self, pred: Callable[[Item], bool]) -> None:
        self._q = [e for e in self._q if not pred(e[2])]
        heapq.heapify(self._q)

    async def pump(self) -> Optional[Item]:
        """Start the next item if appropriate. Returns the item started (if any)."""
        while self._q and self._q[0][2].expired:
            heapq.heappop(self._q)
        if not self._q:
            return None
        nxt = self._q[0][2]
        if self.talking:
            cur = self.current
            preempt = nxt.priority == P0 and cur.priority > P0 or nxt.priority == P1 and cur.priority >= P2
            if not preempt:
                return None
            await self._stop(cur.id)
            self.current = None
        heapq.heappop(self._q)
        self.current, self.started_at = nxt, time.time()
        self.history.append(nxt)
        await self._play(nxt, True)
        return nxt

    def done(self, item_id: int) -> Optional[Item]:
        if self.current and self.current.id == item_id:
            item, self.current = self.current, None
            self.last_end = time.time()
            return item
        return None

    async def interrupt(self) -> Optional[Item]:
        if self.current:
            item = self.current
            await self._stop(item.id)
            self.current = None
            self.last_end = time.time()
            return item
        return None

    def idle_for(self) -> float:
        return 0.0 if self.talking else time.time() - self.last_end
