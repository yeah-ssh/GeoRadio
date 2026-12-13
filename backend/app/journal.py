"""Trip Journal: every drive, remembered.

What gets saved, in the same SQLite file as the preferences:
  trips        one row per drive: where from/to, minutes, km, time stuck, the recap
  trip_events  what happened on the way: what you said, what Geo said, every recommendation (and
               whether you took it), reroute offers, jams, alerts, hazard reports, notes, quiz scores
  trip_path    the road you actually drove, sampled every ~40 m

This is what lets Geo say "nine minutes faster than your usual Tuesday", answer "where was that
cafe you suggested yesterday?", and show the Trips screen. Deleting is one call ("forget my trips").
"""
from __future__ import annotations

import json
import sqlite3
import statistics
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from . import config
from .geo import haversine

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips(
    id INTEGER PRIMARY KEY AUTOINCREMENT, user TEXT, mode TEXT, started REAL, ended REAL,
    origin_name TEXT, origin_lat REAL, origin_lng REAL,
    dest_name TEXT, dest_lat REAL, dest_lng REAL, arrived INTEGER DEFAULT 0,
    km REAL DEFAULT 0, minutes REAL DEFAULT 0, jam_minutes REAL DEFAULT 0, worst_jam TEXT,
    recap_text TEXT, recap_json TEXT, seeded INTEGER DEFAULT 0);
CREATE INDEX IF NOT EXISTS trips_user ON trips(user, started);
CREATE TABLE IF NOT EXISTS trip_events(trip_id INTEGER, ts REAL, kind TEXT, lat REAL, lng REAL, payload TEXT);
CREATE INDEX IF NOT EXISTS trip_events_trip ON trip_events(trip_id);
CREATE TABLE IF NOT EXISTS trip_path(trip_id INTEGER, seq INTEGER, lat REAL, lng REAL, speed REAL, jam INTEGER);
CREATE INDEX IF NOT EXISTS trip_path_trip ON trip_path(trip_id);
"""

RECOMMEND = "recommend"


class Journal:
    def __init__(self, path: Path | None = None):
        self.db_file = path or config.DB_PATH
        self.db_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.db_file, check_same_thread=False, isolation_level=None, timeout=2)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # ------------------------------------------------------------ writing
    def start(self, user: str, mode: str, origin: Optional[dict], dest: Optional[dict] = None,
              started: Optional[float] = None) -> int:
        o, d = origin or {}, dest or {}
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO trips(user, mode, started, origin_name, origin_lat, origin_lng, dest_name, dest_lat, dest_lng)"
                " VALUES(?,?,?,?,?,?,?,?,?)",
                (user, mode, started or time.time(), o.get("name"), o.get("lat"), o.get("lng"),
                 d.get("name"), d.get("lat"), d.get("lng")))
            self.db.commit()
            return int(cur.lastrowid)

    def set_dest(self, trip_id: int, dest: dict) -> None:
        with self._lock:
            self.db.execute("UPDATE trips SET dest_name=?, dest_lat=?, dest_lng=? WHERE id=?",
                            (dest.get("name"), dest.get("lat"), dest.get("lng"), trip_id))
            self.db.commit()

    def event(self, trip_id: int, kind: str, pos=None, ts: Optional[float] = None, **payload) -> None:
        lat, lng = (pos[0], pos[1]) if pos else (None, None)
        with self._lock:
            self.db.execute("INSERT INTO trip_events VALUES(?,?,?,?,?,?)",
                            (trip_id, ts or time.time(), kind, lat, lng, json.dumps(payload, ensure_ascii=False)))
            self.db.commit()

    def path(self, trip_id: int, seq: int, pos, speed: float, jam: bool) -> None:
        with self._lock:
            self.db.execute("INSERT INTO trip_path VALUES(?,?,?,?,?,?)",
                            (trip_id, seq, round(pos[0], 6), round(pos[1], 6), round(speed, 1), int(jam)))

    def finish(self, trip_id: int, *, ended: float, km: float, minutes: float, jam_minutes: float,
               worst_jam: Optional[str], arrived: bool, recap_text: str, recap: dict) -> None:
        with self._lock:
            self.db.execute("UPDATE trips SET ended=?, km=?, minutes=?, jam_minutes=?, worst_jam=?, arrived=?,"
                            " recap_text=?, recap_json=? WHERE id=?",
                            (ended, round(km, 2), round(minutes, 1), round(jam_minutes, 1), worst_jam, int(arrived),
                             recap_text, json.dumps(recap, ensure_ascii=False), trip_id))
            self.db.commit()

    def discard(self, trip_id: int) -> None:
        with self._lock:
            for t in ("trip_events", "trip_path"):
                self.db.execute(f"DELETE FROM {t} WHERE trip_id=?", (trip_id,))
            self.db.execute("DELETE FROM trips WHERE id=?", (trip_id,))
            self.db.commit()

    def delete(self, user: str, trip_id: Optional[int] = None) -> int:
        with self._lock:
            q = "SELECT id FROM trips WHERE user=?" + (" AND id=?" if trip_id else "")
            ids = [r[0] for r in self.db.execute(q, (user, trip_id) if trip_id else (user,)).fetchall()]
            for i in ids:
                for t in ("trip_events", "trip_path"):
                    self.db.execute(f"DELETE FROM {t} WHERE trip_id=?", (i,))
                self.db.execute("DELETE FROM trips WHERE id=?", (i,))
            self.db.commit()
            return len(ids)

    # ------------------------------------------------------------ reading
    def events(self, trip_id: int, kind: Optional[str] = None) -> list[dict]:
        with self._lock:
            q = "SELECT ts, kind, lat, lng, payload FROM trip_events WHERE trip_id=?" + (" AND kind=?" if kind else "")
            rows = self.db.execute(q + " ORDER BY ts, rowid", (trip_id, kind) if kind else (trip_id,)).fetchall()
        return [{"ts": r["ts"], "kind": r["kind"], "lat": r["lat"], "lng": r["lng"], **json.loads(r["payload"] or "{}")}
                for r in rows]

    def _row(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        d["recap"] = json.loads(d.pop("recap_json") or "{}")
        return d

    def trips(self, user: str, mode: Optional[str] = None, limit: int = 30, finished: bool = True) -> list[dict]:
        q = "SELECT * FROM trips WHERE user=?" + (" AND mode=?" if mode else "") + (" AND ended IS NOT NULL" if finished else "")
        args = (user, mode) if mode else (user,)
        with self._lock:
            rows = self.db.execute(q + " ORDER BY started DESC LIMIT ?", (*args, limit)).fetchall()
        return [self._row(r) for r in rows]

    def trip(self, user: str, trip_id: int) -> Optional[dict]:
        with self._lock:
            r = self.db.execute("SELECT * FROM trips WHERE id=? AND user=?", (trip_id, user)).fetchone()
            if not r:
                return None
            path = self.db.execute("SELECT lat, lng, speed, jam FROM trip_path WHERE trip_id=? ORDER BY seq",
                                   (trip_id,)).fetchall()
        d = self._row(r)
        d["path"] = [[p["lat"], p["lng"], p["speed"], p["jam"]] for p in path]
        d["events"] = self.events(trip_id)
        return d

    def usual(self, user: str, mode: str, dest: Optional[dict], when: Optional[datetime] = None,
              exclude: Optional[int] = None) -> Optional[dict]:
        """Typical door-to-door minutes for this destination around this time of day (needs 2+ past trips)."""
        if not dest or dest.get("lat") is None:
            return None
        when = when or datetime.now()
        with self._lock:
            rows = self.db.execute("SELECT id, started, minutes, jam_minutes, dest_lat, dest_lng FROM trips WHERE user=? "
                                   "AND mode=? AND ended IS NOT NULL AND arrived=1 AND minutes > 0",
                                   (user, mode)).fetchall()
        same = [r for r in rows if r["id"] != exclude
                and haversine((r["dest_lat"], r["dest_lng"]), (dest["lat"], dest["lng"])) < 600]
        near_hour = [r for r in same if abs(datetime.fromtimestamp(r["started"]).hour - when.hour) <= 2]
        pick = near_hour if len(near_hour) >= 2 else same
        if len(pick) < 2:
            return None
        return {"minutes": statistics.median(r["minutes"] for r in pick),
                "jam_minutes": statistics.median(r["jam_minutes"] for r in pick), "n": len(pick)}

    def recommendations(self, user: str, days: float = 14, query: str = "") -> list[dict]:
        """What Geo suggested recently (newest first), optionally filtered by words in the name/type."""
        since = time.time() - days * 86400
        with self._lock:
            rows = self.db.execute(
                "SELECT e.ts, e.payload, t.id AS trip_id, t.dest_name FROM trip_events e JOIN trips t ON t.id = e.trip_id "
                "WHERE t.user=? AND e.kind=? AND e.ts>=? ORDER BY e.ts DESC", (user, RECOMMEND, since)).fetchall()
        out, seen = [], set()
        words = {w for w in query.lower().split() if len(w) > 2}
        for r in rows:
            p = json.loads(r["payload"] or "{}")
            if p.get("name") in seen:
                continue
            hay = f"{p.get('name', '')} {p.get('type', '')} {p.get('category', '')}".lower()
            if words and not any(w in hay or w.rstrip("s") in hay for w in words):
                continue
            seen.add(p.get("name"))
            out.append({**p, "ts": r["ts"], "trip_id": r["trip_id"], "on_way_to": r["dest_name"],
                        "when": _ago(r["ts"])})
        return out

    def search(self, user: str, query: str, days: float = 30, limit: int = 12) -> list[dict]:
        """Anything said or suggested on past drives that mentions the query words."""
        since = time.time() - days * 86400
        words = [w for w in query.lower().split() if len(w) > 2]
        with self._lock:
            rows = self.db.execute(
                "SELECT e.ts, e.kind, e.payload, t.dest_name FROM trip_events e JOIN trips t ON t.id = e.trip_id "
                "WHERE t.user=? AND e.ts>=? ORDER BY e.ts DESC LIMIT 2000", (user, since)).fetchall()
        out = []
        for r in rows:
            text = r["payload"] or ""
            if words and not any(w in text.lower() for w in words):
                continue
            out.append({"when": _ago(r["ts"]), "kind": r["kind"], "on_way_to": r["dest_name"],
                        **json.loads(text or "{}")})
            if len(out) >= limit:
                break
        return out

    # ------------------------------------------------------------ demo history
    def seed_demo(self, user: str, route_points: list, origin: dict, dest: dict, minutes: list[float]) -> None:
        """The demo's driver has done this commute before, so 'usual' and the Trips screen have history."""
        with self._lock:
            n = self.db.execute("SELECT count(*) FROM trips WHERE user=? AND mode='demo' AND seeded=1", (user,)).fetchone()[0]
        if n:
            return
        now = datetime.now()
        day = now - timedelta(days=1)
        made = 0
        while made < len(minutes):
            if day.weekday() < 5:
                start = day.replace(hour=now.hour, minute=max(0, now.minute - 5), second=0, microsecond=0)
                mins = minutes[made]
                tid = self.start(user, "demo", origin, dest, started=start.timestamp())
                step = max(1, len(route_points) // 120)
                for i, p in enumerate(route_points[::step]):
                    self.path(tid, i, p, 20.0, False)
                jam = round(mins * 0.3)
                self.finish(tid, ended=start.timestamp() + mins * 60, km=0, minutes=mins, jam_minutes=jam,
                            worst_jam="Silk Board", arrived=True,
                            recap_text=f"{round(mins)} minutes, about {jam} of them around Silk Board.",
                            recap={"minutes": round(mins), "jam_minutes": jam, "worst_jam": "Silk Board"})
                with self._lock:
                    self.db.execute("UPDATE trips SET seeded=1, km=? WHERE id=?",
                                    (round(_length(route_points) / 1000, 1), tid))
                    self.db.commit()
                made += 1
            day -= timedelta(days=1)


def _length(points) -> float:
    return sum(haversine(points[i - 1], points[i]) for i in range(1, len(points)))


def _ago(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    days = (datetime.now().date() - d.date()).days
    if days == 0:
        return "today " + ("morning" if d.hour < 12 else "afternoon" if d.hour < 17 else "evening")
    if days == 1:
        return "yesterday " + ("morning" if d.hour < 12 else "afternoon" if d.hour < 17 else "evening")
    if days < 7:
        return d.strftime("on %A")
    return f"{days} days ago"
