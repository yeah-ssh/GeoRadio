"""Jam Sense: one state machine that knows whether you're stuck, from three independent signals.

    cruising --(crawling + route says jam / TomTom flow is red / long crawl)--> stuck
    stuck    --(moving freely for a while, or the jam section ends)--------->   clearing
    clearing --(stays clear)-----------------------------------------------> cruising
    clearing --(crawling again)--------------------------------------------> stuck (same jam)

The session reacts to the transitions: `stuck` opens a conversation within seconds (with or without
a destination), `clearing` wraps up whatever long segment was playing. Speed is a sliding median,
so one bad GPS fix can't flip the state, and a parked phone never counts as a traffic jam.
"""
from __future__ import annotations

import statistics
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from .traffic import TrafficEvent


@dataclass
class JamPace:
    open_after_s: float = 12.0     # crawling this long while a jam is confirmed (route or flow)
    stuck_kmh: float = 8.0
    stuck_after_s: float = 40.0    # crawling this long with no traffic data at all
    clear_kmh: float = 20.0
    clear_after_s: float = 15.0
    settle_s: float = 30.0         # clearing -> cruising
    flow_ratio: float = 0.45
    window_s: float = 12.0         # speed is the median over this window (one bad fix can't flip the state)


@dataclass
class JamTracker:
    pace: JamPace = field(default_factory=JamPace)
    state: str = "cruising"
    since: float = 0.0
    entered_at: float = 0.0        # when the current jam started (survives a brief clearing)
    clear_s: float = 0.0           # predicted seconds to get through it
    source: str = ""               # route | flow | gps
    _samples: deque = field(default_factory=lambda: deque(maxlen=400))
    _slow_since: Optional[float] = None
    _fast_since: Optional[float] = None
    flow: Optional[dict] = None
    flow_at: float = 0.0

    def feed(self, now: float, kmh: float) -> None:
        self._samples.append((now, max(0.0, kmh)))

    def speed(self, now: float, window_s: Optional[float] = None) -> Optional[float]:
        xs = [v for t, v in self._samples if now - t <= (window_s or self.pace.window_s)]
        return statistics.median(xs) if xs else None

    def set_flow(self, now: float, flow: Optional[dict]) -> None:
        self.flow, self.flow_at = flow, now

    def flow_red(self, now: float) -> bool:
        f = self.flow
        return bool(f and now - self.flow_at < 150 and f.get("confidence", 1) >= 0.6
                    and (f.get("closed") or f["ratio"] < self.pace.flow_ratio))

    @property
    def stuck(self) -> bool:
        return self.state == "stuck"

    def minutes(self) -> int:
        return max(1, round(self.clear_s / 60)) if self.clear_s else 0

    def update(self, now: float, route_ev: Optional[TrafficEvent], moved: bool) -> Optional[str]:
        """Advance the state machine. Returns the transition that happened, if any:
        'stuck' (a new jam), 'restuck' (the same jam again after a brief clearing), 'clearing', 'clear'."""
        v = self.speed(now)
        if v is None:
            return None
        p = self.pace
        self._slow_since = (self._slow_since or now) if v < p.stuck_kmh else None
        self._fast_since = (self._fast_since or now) if v >= p.clear_kmh else None
        slow_for = now - self._slow_since if self._slow_since else 0.0
        fast_for = now - self._fast_since if self._fast_since else 0.0
        route_in = bool(route_ev and route_ev.inside)
        red = self.flow_red(now)

        if self.state in ("cruising", "clearing"):
            source = ("route" if route_in and slow_for >= p.open_after_s and (moved or route_in) else
                      "flow" if red and slow_for >= p.open_after_s and moved else
                      "gps" if slow_for >= p.stuck_after_s and moved else "")
            if source:
                again = self.state == "clearing"
                self.state, self.since, self.source = "stuck", now, source
                if not again:
                    self.entered_at = now
                self.clear_s = self._predict(route_ev)
                return "restuck" if again else "stuck"
            if self.state == "clearing" and now - self.since >= p.settle_s and not self._slow_since:
                self.state, self.since = "cruising", now
                return "clear"
            return None

        # stuck
        self.clear_s = self._predict(route_ev) or self.clear_s
        route_ending = route_in and route_ev.remaining_jam_m < 120 and v >= p.stuck_kmh
        route_gone = self.source == "route" and not route_in and v >= p.stuck_kmh
        if fast_for >= p.clear_after_s or route_ending or route_gone:
            self.state, self.since = "clearing", now
            return "clearing"
        return None

    def _predict(self, ev: Optional[TrafficEvent]) -> float:
        if ev is not None and ev.inside:
            return ev.clear_s
        f = self.flow
        if f and f.get("length_m"):
            return min(1800.0, f["length_m"] / max(f["current_kmh"] / 3.6, 0.8))
        return 300.0  # no data: "a few minutes"
