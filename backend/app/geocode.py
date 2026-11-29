"""Locality names (reverse geocode) and destination lookup.

Nominatim (OpenStreetMap, free, 1 req/s policy, cached) with an offline gazetteer of
Bengaluru localities as a fallback so the demo works without network.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Optional

import httpx

from . import config
from .geo import LatLng, haversine

log = logging.getLogger("georadio.geocode")
NOMINATIM = "https://nominatim.openstreetmap.org"


class Geocoder:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._rev: dict = {}
        self._lock = asyncio.Lock()
        self._last = 0.0
        self.gazetteer = json.loads((config.DATA / "localities.json").read_text())

    async def _get(self, path: str, params: dict) -> Optional[object]:
        async with self._lock:  # respect Nominatim's 1 request/second policy
            wait = 1.1 - (time.time() - self._last)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last = time.time()
            try:
                r = await self.client.get(f"{NOMINATIM}/{path}", params={**params, "format": "jsonv2"},
                                          headers={"User-Agent": config.USER_AGENT, "Accept-Language": "en"},
                                          timeout=6)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                log.warning("nominatim %s failed: %s", path, e)
                return None

    def nearest_locality(self, p: LatLng, within_m: float = 1e9) -> Optional[str]:
        best = min(self.gazetteer, key=lambda g: haversine(p, (g["lat"], g["lng"])))
        return best["name"] if haversine(p, (best["lat"], best["lng"])) <= within_m else None

    async def reverse(self, p: LatLng) -> dict:
        key = (round(p[0], 3), round(p[1], 3))
        if key in self._rev:
            return self._rev[key]
        out = {"locality": self.nearest_locality(p), "road": None, "city": "Bengaluru"}
        j = await self._get("reverse", {"lat": p[0], "lon": p[1], "zoom": 17, "addressdetails": 1})
        if isinstance(j, dict) and "address" in j:
            a = j["address"]
            # well-known names ("BTM Layout") beat OSM ward names ("... Kuvempu Ward") on air
            out["locality"] = (self.nearest_locality(p, within_m=1800) or a.get("neighbourhood")
                               or a.get("suburb") or a.get("quarter") or out["locality"])
            out["road"] = a.get("road")
            out["city"] = a.get("city") or a.get("town") or a.get("state_district") or out["city"]
        self._rev[key] = out
        return out

    async def search(self, q: str, near: LatLng) -> Optional[dict]:
        for g in self.gazetteer:  # instant + offline for well-known localities
            if g["name"].lower() in q.lower() or q.lower() in g["name"].lower():
                return {"name": g["name"], "lat": g["lat"], "lng": g["lng"]}
        d = 0.35
        j = await self._get("search", {"q": q, "limit": 1, "countrycodes": "in", "bounded": 1,
                                       "viewbox": f"{near[1]-d},{near[0]+d},{near[1]+d},{near[0]-d}"})
        if isinstance(j, list) and j:
            name = j[0].get("name") or j[0]["display_name"].split(",")[0]
            return {"name": name, "lat": float(j[0]["lat"]), "lng": float(j[0]["lon"])}
        return None
