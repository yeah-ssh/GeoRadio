"""Is the road under you red right now? TomTom Traffic Flow, with or without a route.

Routes only tell us about traffic on the way to a destination. Jam Sense also needs to know when
you're crawling with no destination set, so we ask TomTom's flow-segment endpoint about the road
at your position: current vs free-flow speed. Called only while you're slow, cached on a ~150 m
grid and rate limited, so a whole commute costs a handful of the 2,500 free daily requests.
"""
from __future__ import annotations

import logging
import time
from typing import Optional

import httpx

from . import config
from .geo import LatLng, cumulative

log = logging.getLogger("georadio.flow")
URL = "https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"


class Flow:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._cache: dict[tuple, tuple[float, Optional[dict]]] = {}
        self._fails = 0
        self._down_until = 0.0

    @staticmethod
    def _cell(p: LatLng) -> tuple[int, int]:
        return round(p[0] * 700), round(p[1] * 700)  # ~150 m cells

    async def at(self, p: LatLng) -> Optional[dict]:
        """{current_kmh, free_kmh, ratio, confidence, closed, length_m, road_class} or None."""
        if not config.TOMTOM_API_KEY or time.time() < self._down_until:
            return None
        key = self._cell(p)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 90:
            return hit[1]
        out = None
        try:
            r = await self.client.get(URL, params={"key": config.TOMTOM_API_KEY, "point": f"{p[0]},{p[1]}",
                                                   "unit": "KMPH"}, timeout=6)
            r.raise_for_status()
            out = self.parse(r.json())
            self._fails = 0
        except Exception as e:
            self._fails += 1
            if self._fails >= 3:  # out of quota or down: stop asking for a while, GPS alone still works
                self._down_until = time.time() + 600
            log.warning("flow failed: %s", e)
        self._cache[key] = (time.time(), out)
        if len(self._cache) > 2000:
            self._cache.clear()
        return out

    @staticmethod
    def parse(j: dict) -> Optional[dict]:
        d = j.get("flowSegmentData") or {}
        cur, free = d.get("currentSpeed"), d.get("freeFlowSpeed")
        if not cur or not free:
            return None
        pts = [(c["latitude"], c["longitude"]) for c in (d.get("coordinates") or {}).get("coordinate", [])]
        return {"current_kmh": float(cur), "free_kmh": float(free), "ratio": float(cur) / max(float(free), 1.0),
                "confidence": float(d.get("confidence", 1)), "closed": bool(d.get("roadClosure")),
                "length_m": cumulative(pts)[-1] if len(pts) > 1 else 0.0, "road_class": d.get("frc")}
