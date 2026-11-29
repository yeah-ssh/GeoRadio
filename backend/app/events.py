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
        upcoming, past = [], []
        for e in self.items:
            if now.weekday() not in e.get("days", range(7)):
                continue
            d = haversine(p, (e["lat"], e["lng"]))
            if d > radius_m:
                continue
            hh, mm = map(int, e["time"].split(":"))
            (upcoming if (hh, mm) >= (now.hour, now.minute) else past).append({**e, "distance_m": d})
        key = lambda e: e["distance_m"]
        # demo mode may fall back to earlier-today events so the feature always shows
        return sorted(upcoming, key=key) + (sorted(past, key=key) if config.DEMO_MODE and not upcoming else [])


DAYPART = {"hi": ["सुबह", "दोपहर", "शाम", "रात"], "kn": ["ಬೆಳಿಗ್ಗೆ", "ಮಧ್ಯಾಹ್ನ", "ಸಂಜೆ", "ರಾತ್ರಿ"],
           "ta": ["காலை", "மதியம்", "மாலை", "இரவு"]}


def spoken_time(hhmm: str, lang: str = "en") -> str:
    hh, mm = map(int, hhmm.split(":"))
    h12 = hh % 12 or 12
    clock = f"{h12}:{mm:02d}" if mm else f"{h12}"
    if lang in DAYPART:
        part = DAYPART[lang][0 if hh < 12 else 1 if hh < 16 else 2 if hh < 20 else 3]
        return f"{part} {clock}"
    return f"{clock} {'AM' if hh < 12 else 'PM'}"
