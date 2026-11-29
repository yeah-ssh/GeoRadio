"""Destination search: TomTom fuzzy search (biased to where you are), then Nominatim/gazetteer."""
from __future__ import annotations

import json
import logging
import re
from typing import Optional

import httpx

from . import config
from .geo import LatLng, haversine
from .geocode import Geocoder

log = logging.getLogger("georadio.search")
_landmarks: list[dict] | None = None


def _local_landmarks(q: str, near: Optional[LatLng]) -> list[dict]:
    """Tech parks / big offices from our OSM snapshot: TomTom often returns hotels named after them instead."""
    global _landmarks
    if _landmarks is None:
        f = config.DATA / "offices.json"
        _landmarks = [o for o in json.loads(f.read_text())["offices"] if o["kind"] == "tech_park"] if f.exists() else []
    qt = _tokens(q)
    out = []
    for o in _landmarks:
        if qt and qt <= _tokens(o["name"]):
            p = (o["lat"], o["lng"])
            out.append({"name": o["name"], "area": "", "address": o["name"], "lat": p[0], "lng": p[1],
                        "distance_m": round(haversine(near, p)) if near else None, "_penalty": -2})
    return out


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", s.lower()))


def _score(q: str, name: str, dist_m: float) -> float:
    qt, nt = _tokens(q), _tokens(name)
    if not qt:
        return 0
    overlap = len(qt & nt) / len(qt)
    extra = len(nt - qt)
    return overlap * 10 - extra * 0.8 - dist_m / 20000


async def find_destination(client: httpx.AsyncClient, geocoder: Geocoder, q: str, near: Optional[LatLng],
                           limit: int = 3) -> list[dict]:
    q = q.strip(" .?!")
    out: list[dict] = _local_landmarks(q, near)
    for g in geocoder.gazetteer:  # "Koramangala" means the area, not a bar called Koramangala Social
        if _tokens(g["name"]) == _tokens(q):
            p = (g["lat"], g["lng"])
            out.append({"name": g["name"], "area": "", "address": g["name"], "lat": p[0], "lng": p[1],
                        "distance_m": round(haversine(near, p)) if near else None, "_penalty": -4})
    if config.TOMTOM_API_KEY:
        params = {"key": config.TOMTOM_API_KEY, "limit": 8, "countrySet": "IN", "typeahead": "false"}
        if near:
            params.update({"lat": near[0], "lon": near[1]})
        try:
            r = await client.get(f"https://api.tomtom.com/search/2/search/{q}.json", params=params, timeout=8)
            r.raise_for_status()
            for x in r.json().get("results", []):
                name = (x.get("poi") or {}).get("name") or x["address"].get("streetName") or x["address"].get("freeformAddress")
                addr = x["address"].get("freeformAddress", "")
                area = x["address"].get("municipalitySubdivision") or x["address"].get("municipality") or ""
                p = (x["position"]["lat"], x["position"]["lon"])
                cats = " ".join((x.get("poi") or {}).get("categories", []))
                # "Manyata Tech Park" should be the tech park, not "OYO Rooms Manyata Tech Park"
                parking = "parking" in cats or name.lower().endswith("parking")
                lodging = parking or any(k in cats for k in ("hotel", "motel", "hostel", "guest house")) and \
                    not any(k in q.lower() for k in ("hotel", "stay", "rooms", "oyo", "lodge"))
                out.append({"name": name, "area": area, "address": addr, "lat": p[0], "lng": p[1],
                            "distance_m": round(haversine(near, p)) if near else None, "_penalty": 6 if lodging else 0})
        except Exception as e:
            log.warning("tomtom search failed: %s", e)
    if not out and near:
        g = await geocoder.search(q, near)
        if g:
            out.append({**g, "area": "", "address": g["name"], "distance_m": round(haversine(near, (g["lat"], g["lng"])))})
    out.sort(key=lambda d: d.pop("_penalty", 0) - _score(q, f'{d["name"]} {d.get("area", "")}', d.get("distance_m") or 0))
    seen, uniq = set(), []
    for d in out:  # drop near-duplicates (same place, different entrances)
        k = (d["name"], round(d["lat"], 2), round(d["lng"], 2))
        if k not in seen:
            seen.add(k)
            uniq.append(d)
    return uniq[:limit]
