"""Personalisation: per-user topic affinities + facts, in SQLite.

Signals: explicit like/dislike (+/-2), "skip" on a segment (-1), listened to the end (+0.5),
reroute/POI yes/no (+/-0.5 on that topic).
"""
from __future__ import annotations

import random
import sqlite3
import threading
from pathlib import Path

from . import config

FILLER_TOPICS = ["local", "tech", "cricket", "business", "movies", "food_spots", "events"]
BASE = {"local": 1.5, "food_spots": 1.0, "events": 0.8, "tech": 0.8, "cricket": 0.8,
        "business": 0.5, "movies": 0.6}


class Prefs:
    def __init__(self, path: Path | None = None):
        self.path = path or config.DB_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.path, check_same_thread=False, timeout=2)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS affinity(user TEXT, topic TEXT, score REAL, PRIMARY KEY(user, topic));
            CREATE TABLE IF NOT EXISTS facts(user TEXT, k TEXT, v TEXT, PRIMARY KEY(user, k));
            CREATE TABLE IF NOT EXISTS signals(user TEXT, ts DATETIME DEFAULT CURRENT_TIMESTAMP,
                                               topic TEXT, kind TEXT, delta REAL);
        """)

    def bump(self, user: str, topic: str, delta: float, kind: str = "implicit") -> None:
        if not topic:
            return
        with self._lock:
            self.db.execute("INSERT INTO affinity VALUES(?,?,?) ON CONFLICT(user,topic) "
                            "DO UPDATE SET score = max(-5, min(5, score + excluded.score))", (user, topic, delta))
            self.db.execute("INSERT INTO signals(user, topic, kind, delta) VALUES(?,?,?,?)", (user, topic, kind, delta))
            self.db.commit()

    def scores(self, user: str) -> dict[str, float]:
        with self._lock:
            rows = self.db.execute("SELECT topic, score FROM affinity WHERE user=?", (user,)).fetchall()
        return dict(rows)

    def weights(self, user: str) -> dict[str, float]:
        s = self.scores(user)
        out = {}
        for t in FILLER_TOPICS:
            sc = s.get(t, 0.0)
            if sc <= -2:
                continue  # user has clearly said no
            out[t] = max(0.05, BASE[t] * (1.6 ** sc))
        return out

    def pick_topic(self, user: str, exclude: set[str] | None = None, rng: random.Random | None = None) -> str | None:
        w = {k: v for k, v in self.weights(user).items() if k not in (exclude or set())}
        if not w:
            return None
        rng = rng or random
        return rng.choices(list(w), weights=list(w.values()))[0]

    def set_fact(self, user: str, k: str, v: str) -> None:
        with self._lock:
            self.db.execute("INSERT OR REPLACE INTO facts VALUES(?,?,?)", (user, k, v))
            self.db.commit()

    def facts(self, user: str) -> dict[str, str]:
        with self._lock:
            return dict(self.db.execute("SELECT k, v FROM facts WHERE user=?", (user,)).fetchall())

    def summary(self, user: str) -> tuple[list[str], list[str]]:
        s = self.scores(user)
        likes = [t for t, v in sorted(s.items(), key=lambda kv: -kv[1]) if v >= 1][:3]
        dislikes = [t for t, v in sorted(s.items(), key=lambda kv: kv[1]) if v <= -1][:2]
        return likes, dislikes
