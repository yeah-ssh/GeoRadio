"""Wikipedia around you (free, keyless): the notable places nearby and their summaries.

Feeds the "story of where we are" and the local quiz questions on real drives. Cached; any
failure returns nothing, and Geo falls back to its offline stories.
"""
from __future__ import annotations

import logging
import re
from typing import Optional

import httpx

from . import config
from .geo import LatLng

log = logging.getLogger("georadio.wiki")
API = "https://en.wikipedia.org/w/api.php"
SUMMARY = "https://en.wikipedia.org/api/rest_v1/page/summary/"
SKIP = re.compile(r"^(list of|.*\bstation\b|.*\bbus\b|.*\bschool\b|.*\bconstituency\b|.*\bward\b|.*\bpost office\b)", re.I)


class Wiki:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._near: dict = {}
        self._sum: dict = {}

    async def nearby(self, p: LatLng, radius_m: int = 2500, limit: int = 12) -> list[dict]:
        key = (round(p[0], 3), round(p[1], 3))
        if key in self._near:
            return self._near[key]
        out: list[dict] = []
        try:
            r = await self.client.get(API, params={"action": "query", "list": "geosearch", "gscoord": f"{p[0]}|{p[1]}",
                                                   "gsradius": min(radius_m, 10000), "gslimit": limit, "format": "json"},
                                      headers={"User-Agent": config.USER_AGENT}, timeout=6)
            r.raise_for_status()
            out = [{"title": g["title"], "distance_m": g.get("dist", 0), "lat": g["lat"], "lng": g["lon"]}
                   for g in r.json().get("query", {}).get("geosearch", []) if not SKIP.match(g["title"])]
        except Exception as e:
            log.warning("wiki geosearch failed: %s", e)
        self._near[key] = out
        return out

    async def local(self, p: LatLng, cities: list[str], skip: set | None = None, want: int = 1) -> list[dict]:
        """Nearby articles that are really about this city. Wikipedia's coordinates are sometimes wrong
        (a Shimoga village pinned in central Bengaluru), so an article must mention the city to count."""
        names = [c.lower() for c in cities if c]
        out = []
        for place in await self.nearby(p):
            if skip and place["title"] in skip:
                continue
            summ = await self.summary(place["title"])
            if not summ:
                continue
            text = f"{summ['title']} {summ['description']} {summ['extract']}".lower()
            if names and not any(n in text for n in names):
                continue
            out.append({**summ, "distance_m": place["distance_m"]})
            if len(out) >= want:
                break
        return out

    async def summary(self, title: str) -> Optional[dict]:
        if title in self._sum:
            return self._sum[title]
        out = None
        try:
            r = await self.client.get(SUMMARY + title.replace(" ", "_"), headers={"User-Agent": config.USER_AGENT},
                                      timeout=6)
            if r.status_code == 200:
                j = r.json()
                if j.get("type") != "disambiguation" and j.get("extract"):
                    out = {"title": j.get("title", title), "description": j.get("description") or "",
                           "extract": j["extract"]}
        except Exception as e:
            log.warning("wiki summary failed: %s", e)
        self._sum[title] = out
        return out
