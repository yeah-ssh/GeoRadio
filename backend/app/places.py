"""POI search: TomTom Search (free key) or OpenStreetMap Overpass (keyless).

Results are ranked "ahead on my route" first, the way a rider thinks.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Optional

import httpx

from . import config
from .geo import LatLng, bearing, haversine, point_at, project, side_of

log = logging.getLogger("georadio.places")

OVERPASS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter"]

_DOSA = re.compile(r"dosa|darshini|udupi|sagar|bhavan|tiffin|idli|vada", re.I)
_TEA = re.compile(r"chai|tea|chaay", re.I)


def _matches(cat: str, tags: dict) -> bool:
    """Python mirror of OSM_FILTERS, for the local POI cache."""
    a, name = tags.get("amenity", ""), (tags.get("name", "") + " " + tags.get("brand", ""))
    return {
        "fuel": a == "fuel",
        "ev": a == "charging_station",
        "atm": a == "atm" or (a == "bank" and tags.get("atm") == "yes"),
        "hospital": a in ("hospital", "clinic"),
        "dosa": a in ("restaurant", "fast_food", "cafe") and (bool(_DOSA.search(name)) or
                bool(re.search(r"south_indian|dosa", tags.get("cuisine", ""), re.I))),
        "tea": (a == "cafe" and bool(_TEA.search(name))) or tags.get("shop") == "tea",
        "coffee": a == "cafe",
        "toilet": a == "toilets",
        "food": a in ("restaurant", "fast_food"),
    }.get(cat, False)

OSM_FILTERS = {
    "fuel": ['["amenity"="fuel"]'],
    "ev": ['["amenity"="charging_station"]'],
    "atm": ['["amenity"="atm"]', '["amenity"="bank"]["atm"="yes"]'],
    "hospital": ['["amenity"="hospital"]', '["amenity"="clinic"]'],
    "dosa": ['["amenity"~"restaurant|fast_food"]["cuisine"~"south_indian|indian|regional|dosa",i]',
             '["amenity"~"restaurant|fast_food|cafe"]["name"~"dosa|darshini|udupi|sagar|bhavan|tiffin|idli",i]'],
    "tea": ['["amenity"="cafe"]["name"~"chai|tea|chaay",i]', '["shop"="tea"]'],
    "coffee": ['["amenity"="cafe"]'],
    "toilet": ['["amenity"="toilets"]'],
    "food": ['["amenity"~"restaurant|fast_food"]'],
}
TOMTOM_QUERY = {"fuel": "petrol station", "ev": "ev charging station", "atm": "atm", "hospital": "hospital",
                "dosa": "south indian restaurant", "tea": "tea", "coffee": "cafe", "toilet": "toilet",
                "food": "restaurant"}


@dataclass
class Place:
    name: str
    lat: float
    lng: float
    category: str
    ahead_m: Optional[float] = None  # distance along route, if on/near route ahead
    away_m: float = 0.0
    side: str = "left"

    def to_client(self) -> dict:
        return {"name": self.name, "lat": self.lat, "lng": self.lng, "category": self.category}


class Places:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._cache: dict = {}
        f = config.DATA / "demo" / "pois.json"
        self.local = json.loads(f.read_text()) if f.exists() else {"bbox": (0, 0, 0, 0), "pois": []}

    def _local(self, cat: str, p: LatLng, radius: int) -> Optional[list[dict]]:
        s, w, n, e = self.local["bbox"]
        if not (s < p[0] < n and w < p[1] < e):
            return None  # outside the cached area -> go live
        out = []
        for x in self.local["pois"]:
            if _matches(cat, x["tags"]) and haversine(p, (x["lat"], x["lng"])) <= radius:
                t = x["tags"]
                out.append({"name": t.get("name:en") or t.get("name") or t.get("brand"), "lat": x["lat"], "lng": x["lng"]})
        return out

    async def _overpass(self, cat: str, p: LatLng, radius: int) -> list[dict]:
        parts = "".join(f"nwr{f}(around:{radius},{p[0]},{p[1]});" for f in OSM_FILTERS[cat])
        q = f"[out:json][timeout:8];({parts});out center 40;"
        for url in OVERPASS:
            try:
                r = await self.client.post(url, data={"data": q}, headers={"User-Agent": config.USER_AGENT}, timeout=7)
                r.raise_for_status()
                out = []
                for e in r.json().get("elements", []):
                    tags = e.get("tags", {})
                    name = tags.get("name:en") or tags.get("name") or tags.get("brand")
                    lat = e.get("lat") or e.get("center", {}).get("lat")
                    lng = e.get("lon") or e.get("center", {}).get("lon")
                    if name and lat:
                        out.append({"name": name, "lat": lat, "lng": lng})
                return out
            except Exception as e:
                log.warning("overpass %s failed: %s", url, e)
        return []

    async def _tomtom(self, cat: str, p: LatLng, radius: int) -> list[dict]:
        url = f"https://api.tomtom.com/search/2/categorySearch/{TOMTOM_QUERY[cat]}.json"
        r = await self.client.get(url, params={"key": config.TOMTOM_API_KEY, "lat": p[0], "lon": p[1],
                                               "radius": radius, "limit": 20, "countrySet": "IN"}, timeout=8)
        r.raise_for_status()
        return [{"name": x["poi"]["name"], "lat": x["position"]["lat"], "lng": x["position"]["lon"]}
                for x in r.json().get("results", []) if x.get("poi", {}).get("name")]

    async def search(self, cat: str, pos: LatLng, route=None, pos_m: float = 0.0,
                     radius: int = 2500) -> list[Place]:
        cat = cat if cat in OSM_FILTERS else "food"
        key = (cat, round(pos[0], 2), round(pos[1], 2))
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 1800:
            raw = hit[1]
        else:
            raw = self._local(cat, pos, radius) or []
            if not raw and config.TOMTOM_API_KEY:
                try:
                    raw = await self._tomtom(cat, pos, radius)
                except Exception as e:
                    log.warning("tomtom search failed: %s", e)
            if not raw:
                raw = await self._overpass(cat, pos, radius)
            self._cache[key] = (time.time(), raw)
        places = []
        heading = route.bearing_at(pos_m) if route else 0.0
        for x in raw:
            pl = Place(x["name"], x["lat"], x["lng"], cat, away_m=haversine(pos, (x["lat"], x["lng"])))
            if route is not None:
                off, d, _ = project((pl.lat, pl.lng), route.points, route.cum)
                if d < 150 and off > pos_m + 30:
                    pl.ahead_m = off - pos_m
                    pl.side = side_of(route.bearing_at(off), bearing(point_at(off, route.points, route.cum), (pl.lat, pl.lng)))
            else:
                pl.side = side_of(heading, bearing(pos, (pl.lat, pl.lng)))
            places.append(pl)
        places.sort(key=lambda p: (p.ahead_m is None, p.ahead_m if p.ahead_m is not None else p.away_m))
        return places

