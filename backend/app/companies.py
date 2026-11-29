"""Companies around you: who they are (Wikipedia) and what's new (Google News).

Sources: an OpenStreetMap snapshot of Bengaluru offices (data/offices.json, rebuilt by
scripts/build_offices.py) + TomTom POI search for anywhere else. Well-known companies
(with a Wikidata link) and ones ahead on your route come first; branch chains are pushed down.
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import Counter
from typing import Optional

import httpx

from . import config
from .geo import LatLng, bearing, haversine, point_at, project, side_of
from .news import News

log = logging.getLogger("georadio.companies")
SUFFIX = re.compile(r"\s*(\((india|bangalore|bengaluru)\)|\b(pvt|private|ltd|limited|llp|inc|corp|corporation|"
                    r"co|india|technologies|technology|solutions|services|software|systems)\b\.?)", re.I)
COMPANYISH = ("company", "corporation", "multinational", "conglomerate", "firm", "startup", "provider",
              "manufacturer", "retailer", "bank", "consultancy", "consulting", "outsourcing", "software",
              "technology", "e-commerce", "platform", "developer", "maker", "brand", "subsidiary", "agency")


def spoken_name(name: str) -> str:
    """'Thoughtworks Technologies (India) Pvt. Ltd.' -> 'Thoughtworks Technologies'."""
    n = re.sub(r"\s*\((india|bangalore|bengaluru)\)", "", name, flags=re.I)
    n = re.sub(r"[,\s]+(pvt\.?|private)?\s*(ltd\.?|limited|llp|inc\.?)\s*$", "", n, flags=re.I)
    return n.strip(" ,.") or name


def core_name(name: str) -> str:
    """Distinctive part used to search Wikipedia/news: 'Thoughtworks'."""
    return SUFFIX.sub("", name).strip(" ,.-") or name
CHAIN_HINTS = ("finance", "bank", "insurance", "atm", "branch", "chit", "gold loan")


class Companies:
    def __init__(self, client: httpx.AsyncClient, news: News):
        self.client = client
        self.news = news
        f = config.DATA / "offices.json"
        self.offices = json.loads(f.read_text())["offices"] if f.exists() else []
        counts = Counter(o["name"] for o in self.offices)
        for o in self.offices:
            o["chain"] = counts[o["name"]] > 3 or any(h in o["name"].lower() for h in CHAIN_HINTS)
        self._tt_cache: dict = {}
        self._profiles: dict = {}

    async def _tomtom(self, p: LatLng, radius: int) -> list[dict]:
        if not config.TOMTOM_API_KEY:
            return []
        key = (round(p[0], 2), round(p[1], 2))
        if key in self._tt_cache:
            return self._tt_cache[key]
        try:
            r = await self.client.get("https://api.tomtom.com/search/2/categorySearch/company.json",
                                      params={"key": config.TOMTOM_API_KEY, "lat": p[0], "lon": p[1],
                                              "radius": radius, "limit": 30}, timeout=8)
            r.raise_for_status()
            res = [{"name": x["poi"]["name"], "lat": x["position"]["lat"], "lng": x["position"]["lon"],
                    "kind": ", ".join(c for c in x["poi"].get("categories", []) if c != "company") or "company",
                    "wikidata": None, "chain": False} for x in r.json().get("results", [])]
        except Exception as e:
            log.warning("tomtom company search failed: %s", e)
            res = []
        self._tt_cache[key] = res
        return res

    async def nearby(self, p: LatLng, route=None, pos_m: float = 0.0, radius: int = 2500,
                     exclude: set[str] | None = None, limit: int = 5) -> list[dict]:
        exclude = exclude or set()
        cands = [o for o in self.offices if haversine(p, (o["lat"], o["lng"])) <= radius]
        if len([c for c in cands if not c["chain"]]) < 3:
            cands += await self._tomtom(p, radius)
        out, seen = [], {core_name(n).lower() for n in exclude}  # one company, many map entries
        heading = route.bearing_at(pos_m) if route else None
        for c in cands:
            key = core_name(c["name"]).lower()
            if key in seen:
                continue
            seen.add(key)
            d = haversine(p, (c["lat"], c["lng"]))
            item = {"name": spoken_name(c["name"]), "lat": c["lat"], "lng": c["lng"], "kind": c.get("kind"),
                    "distance_m": round(d), "well_known": bool(c.get("wikidata")), "ahead_m": None, "side": None}
            if route is not None:
                off, dist_from_route, _ = project((c["lat"], c["lng"]), route.points, route.cum)
                if dist_from_route < 400 and off > pos_m:
                    item["ahead_m"] = round(off - pos_m)
                    item["side"] = side_of(route.bearing_at(off), bearing(point_at(off, route.points, route.cum),
                                                                         (c["lat"], c["lng"])))
            elif heading is not None:
                item["side"] = side_of(heading, bearing(p, (c["lat"], c["lng"])))
            score = (0 if item["well_known"] else 1) * 3 + (1 if c.get("chain") else 0) * 5 \
                + (0 if item["ahead_m"] is not None else 1) + d / 3000
            out.append((score, item))
        return [i for _, i in sorted(out, key=lambda t: t[0])[:limit]]

    async def _wikipedia(self, name: str) -> Optional[dict]:
        core = core_name(name)
        try:
            r = await self.client.get("https://en.wikipedia.org/w/api.php", params={
                "action": "query", "list": "search", "srsearch": f"{core} company", "srlimit": 3, "format": "json"},
                headers={"User-Agent": config.USER_AGENT}, timeout=6)
            hits = r.json().get("query", {}).get("search", [])
            first = core.lower().split()[0] if core else ""
            for h in hits:
                title = h["title"]
                # the page must be ABOUT this company: its title starts with the distinctive name ...
                if not first or not title.lower().startswith(first):
                    continue
                r = await self.client.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{title.replace(' ', '_')}",
                                          headers={"User-Agent": config.USER_AGENT}, timeout=6)
                j = r.json()
                desc = f"{j.get('description') or ''} {(j.get('extract') or '')[:300]}".lower()
                # ... and it describes a company (not a car, a film or a person)
                if j.get("type") == "standard" and any(k in desc for k in COMPANYISH):
                    return {"title": j.get("title"), "description": j.get("description"), "summary": j.get("extract")}
            return None
        except Exception as e:
            log.warning("wikipedia failed for %s: %s", name, e)
            return None

    async def profile(self, name: str, lang: str = "en") -> dict:
        key = (name, lang)
        hit = self._profiles.get(key)
        if hit and time.time() - hit[0] < 3600:
            return hit[1]
        wiki = await self._wikipedia(name)
        core = core_name(name)
        heads = await self.news.headlines("en" if lang == "en" else lang, None, "Bengaluru", topic=f'"{core}"', n=6)
        heads = [h for h in heads if core.lower().split()[0] in h.title.lower()][:3]
        prof = {"name": name, "about": wiki,
                "news": [{"title": h.title, "source": h.source} for h in heads]}
        self._profiles[key] = (time.time(), prof)
        return prof
