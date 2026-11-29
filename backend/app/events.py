"""Nearby events / matches from a curated seed file (data/events.json)."""
from __future__ import annotations

import json
from datetime import datetime

from . import config
from .geo import LatLng, haversine


class Events:
    def __init__(self):
        self.items = json.loads((config.DATA / "events.json").read_text())["events"]

    def nearby(self, p: LatLng, now: datetime | None = None, radius_m: float = 9000) -> list[dict]:
        now = now or datetime.now()
        out = []
        for e in self.items:
            if now.weekday() not in e.get("days", range(7)):
                continue
            hh, mm = map(int, e["time"].split(":"))
            if (hh, mm) < (now.hour, now.minute) and not config.DEMO_MODE:
                continue
            d = haversine(p, (e["lat"], e["lng"]))
            if d <= radius_m:
                out.append({**e, "distance_m": d})
        return sorted(out, key=lambda e: e["distance_m"])


def spoken_time(hhmm: str) -> str:
    hh, mm = map(int, hhmm.split(":"))
    suffix = "AM" if hh < 12 else "PM"
    h12 = hh % 12 or 12
    return f"{h12}:{mm:02d} {suffix}" if mm else f"{h12} {suffix}"
