"""Road Watch: speed limits, enforcement cameras and hazards drivers report by voice.

  * Speed limits: TomTom's per-section limits on a route; otherwise the OSM snapshot
    (data/roadwatch.json, built by scripts/build_roadwatch.py), matched to the road you're on.
  * Cameras: OSM-mapped speed / red-light cameras. Geo warns once, about 400 m ahead.
  * Hazards: "Hey Geo, pothole" / "paani bhara hai" / "accident ahead" drops a report where you are.
    The next driver hears a heads-up before it and, after passing it, one question: "Still there?"
    Their haan/illa/nahi keeps the report alive or retires it, so the map cleans itself.
Safety only by design: no police-checkpoint reports.
"""
from __future__ import annotations

import json
import math
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Optional

from . import config
from .geo import LatLng, bearing, haversine, project

# kind -> seconds a fresh report stays on the map unless drivers confirm it
TTL = {"pothole": 30 * 86400, "waterlogging": 6 * 3600, "accident": 45 * 60, "breakdown": 30 * 60,
       "roadwork": 7 * 86400, "debris": 2 * 3600}
HAZARDS = tuple(TTL)


def _ang(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


class RoadWatch:
    def __init__(self, path: Path | None = None, data: Path | None = None):
        self.path = path or config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT, lat REAL, lng REAL,
                heading REAL, ts REAL, user TEXT, yes INTEGER DEFAULT 0, no INTEGER DEFAULT 0, expires REAL);
            CREATE INDEX IF NOT EXISTS reports_exp ON reports(expires);
        """)
        f = data or (config.DATA / "roadwatch.json")
        snap = json.loads(f.read_text()) if f.exists() else {}
        self.cameras: list[dict] = snap.get("cameras", [])
        self.limits: list[dict] = snap.get("limits", [])
        self._grid: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
        for wi, way in enumerate(self.limits):
            pts = way["pts"]
            for si in range(len(pts) - 1):
                for c in {self._cell(pts[si]), self._cell(pts[si + 1])}:
                    self._grid[c].append((wi, si))

    @staticmethod
    def _cell(p) -> tuple[int, int]:
        return int(math.floor(p[0] * 250)), int(math.floor(p[1] * 250))  # ~450 m cells

    # ------------------------------------------------------------ speed limits off-route
    def limit_at(self, p: LatLng, heading: Optional[float] = None, within_m: float = 25) -> Optional[int]:
        """Posted limit of the OSM road you're on (aligned with your heading), if it's mapped."""
        cx, cy = self._cell(p)
        best, best_d = None, within_m
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for wi, si in self._grid.get((cx + dx, cy + dy), ()):
                    a, b = self.limits[wi]["pts"][si], self.limits[wi]["pts"][si + 1]
                    _, d, _ = project(p, [tuple(a), tuple(b)], [0.0, haversine(a, b)])
                    if d >= best_d:
                        continue
                    if heading is not None and haversine(a, b) > 8:
                        seg = bearing(a, b)
                        if min(_ang(seg, heading), _ang(seg + 180, heading)) > 35:
                            continue  # a crossing road, not the one we're on
                    best, best_d = self.limits[wi]["kmh"], d
        return best

    # ------------------------------------------------------------ what's ahead
    @staticmethod
    def ahead_of(item: dict, pos: LatLng, heading: Optional[float], route=None, pos_m: float = 0.0,
                 horizon_m: float = 600) -> Optional[float]:
        """Metres until we reach `item`, or None if it's not ahead of us."""
        q = (item["lat"], item["lng"])
        if route is not None:
            off, d, _ = project(q, route.points, route.cum)
            if d < 40:
                ahead = off - pos_m
                return ahead if 0 < ahead <= horizon_m else None
        dist = haversine(pos, q)
        if dist > horizon_m or heading is None or dist < 15:
            return None
        return dist if _ang(bearing(pos, q), heading) < 30 else None

    def cameras_near(self, p: LatLng, radius_m: float = 3000) -> list[dict]:
        return [c for c in self.cameras if haversine(p, (c["lat"], c["lng"])) < radius_m]

    # ------------------------------------------------------------ hazard reports
    def report(self, user: str, kind: str, p: LatLng, heading: Optional[float]) -> dict:
        kind = kind if kind in TTL else "debris"
        now = time.time()
        with self._lock:
            # the same hazard reported twice nearby just confirms it
            for r in self._active(now):
                if r["kind"] == kind and haversine(p, (r["lat"], r["lng"])) < 80:
                    self.db.execute("UPDATE reports SET yes=yes+1, expires=max(expires, ?) WHERE id=?",
                                    (now + TTL[kind], r["id"]))
                    self.db.commit()
                    return {**dict(r), "yes": r["yes"] + 1, "merged": True}
            cur = self.db.execute("INSERT INTO reports(kind, lat, lng, heading, ts, user, expires) VALUES(?,?,?,?,?,?,?)",
                                  (kind, p[0], p[1], heading, now, user, now + TTL[kind]))
            self.db.commit()
            rid = cur.lastrowid
        return {"id": rid, "kind": kind, "lat": p[0], "lng": p[1], "heading": heading, "ts": now, "user": user,
                "yes": 0, "no": 0, "expires": now + TTL[kind]}

    def _active(self, now: float) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM reports WHERE expires > ?", (now,)).fetchall()

    def reports_near(self, p: LatLng, radius_m: float = 3000) -> list[dict]:
        with self._lock:
            rows = self._active(time.time())
        return [dict(r) for r in rows if haversine(p, (r["lat"], r["lng"])) < radius_m]

    def confirm(self, report_id: int, still_there: bool) -> Optional[dict]:
        """A passing driver's answer. Two more 'gone' than 'still there' retires the report."""
        now = time.time()
        with self._lock:
            r = self.db.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
            if not r:
                return None
            if still_there:
                self.db.execute("UPDATE reports SET yes=yes+1, expires=min(?, expires + ?) WHERE id=?",
                                (now + TTL.get(r["kind"], 3600) * 2, TTL.get(r["kind"], 3600) / 2, report_id))
            else:
                no = r["no"] + 1
                gone = no >= 2 and no > r["yes"] or r["yes"] == 0
                self.db.execute("UPDATE reports SET no=?, expires=? WHERE id=?",
                                (no, now if gone else r["expires"], report_id))
            self.db.commit()
            r = self.db.execute("SELECT * FROM reports WHERE id=?", (report_id,)).fetchone()
        return dict(r)
