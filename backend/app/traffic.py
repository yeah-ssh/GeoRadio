"""Routing + jam detection.

Providers all return TomTom-shaped route JSON, so one parser (`parse_tomtom`) serves:
  * TomTomProvider - live traffic (free key: 2,500 requests/day, no card)
  * OsrmProvider   - free public OSRM, no traffic (fallback when no TomTom key)
  * DemoProvider   - real OSRM road geometry from data/demo/routes.json with a scripted
                     Silk Board jam layered on top, so the demo is deterministic.
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Optional

import httpx

from . import config
from .geo import LatLng, bearing, cumulative, haversine, point_at, project

log = logging.getLogger("georadio.traffic")


@dataclass
class Section:
    start_m: float
    end_m: float
    delay_s: float
    speed_kmh: float
    category: str  # JAM | ROAD_WORK | ROAD_CLOSURE | OTHER

    @property
    def length_m(self) -> float:
        return self.end_m - self.start_m

    @property
    def traverse_s(self) -> float:
        return self.length_m / max(self.speed_kmh / 3.6, 0.3)


@dataclass
class Instruction:
    offset_m: float
    maneuver: str      # TomTom codes: TURN_LEFT, KEEP_RIGHT, ROUNDABOUT_..., ARRIVE, ...
    street: Optional[str]
    message: str = ""


@dataclass
class Route:
    points: list[LatLng]
    cum: list[float]
    length_m: float
    travel_s: float
    no_traffic_s: float
    sections: list[Section]
    streets: list[tuple[float, str]]  # (offset_m where this street starts, name)
    label: str = "main"
    instructions: list[Instruction] = field(default_factory=list)
    limits: list[tuple[float, float, int]] = field(default_factory=list)  # (start_m, end_m, km/h)

    def limit_at(self, pos_m: float) -> Optional[int]:
        for a, b, v in self.limits:
            if a <= pos_m < b:
                return v
        return None

    @property
    def free_mps(self) -> float:
        jam_len = sum(s.length_m for s in self.sections)
        jam_time = sum(s.traverse_s for s in self.sections)
        free_len = max(self.length_m - jam_len, 1.0)
        free_time = max(self.travel_s - jam_time, 1.0)
        return free_len / free_time

    def remaining_s(self, pos_m: float) -> float:
        """Travel time from pos_m to the end, honouring jam sections."""
        t, cursor = 0.0, pos_m
        for s in sorted(self.sections, key=lambda s: s.start_m):
            if s.end_m <= cursor:
                continue
            if s.start_m > cursor:
                t += (s.start_m - cursor) / self.free_mps
                cursor = s.start_m
            part = s.end_m - cursor
            t += part / max(s.speed_kmh / 3.6, 0.3)
            cursor = s.end_m
        t += max(self.length_m - cursor, 0) / self.free_mps
        return t

    def street_at(self, pos_m: float) -> Optional[str]:
        name = None
        for off, n in self.streets:
            if off <= pos_m + 1:
                name = n or name
            else:
                break
        return name

    def bearing_at(self, pos_m: float) -> float:
        a = point_at(max(pos_m - 15, 0), self.points, self.cum)
        b = point_at(min(pos_m + 15, self.length_m), self.points, self.cum)
        return bearing(a, b)

    def next_instruction(self, pos_m: float) -> Optional[Instruction]:
        for ins in self.instructions:
            if ins.offset_m > pos_m + 5 and ins.maneuver != "DEPART":
                return ins
        return None

    def to_client(self) -> dict:
        return {
            "label": self.label,
            "points": [[round(p[0], 6), round(p[1], 6)] for p in self.points],
            "length_m": round(self.length_m),
            "travel_s": round(self.travel_s),
            "jams": [[round(s.start_m), round(s.end_m), s.speed_kmh] for s in self.sections],
        }


@dataclass
class TrafficEvent:
    key: str
    starts_in_m: float
    length_m: float
    clear_s: float
    delay_s: float
    category: str
    inside: bool
    remaining_jam_m: float
    start_m: float = 0.0
    alt_saves_s: float = 0.0
    alt_via: Optional[str] = None
    place: Optional[str] = None
    meta: dict = field(default_factory=dict)


def parse_tomtom(r: dict, label: str = "main") -> Route:
    points: list[LatLng] = []
    for leg in r.get("legs", []):
        for p in leg.get("points", []):
            points.append((p["latitude"], p["longitude"]))
    cum = cumulative(points)
    summ = r.get("summary", {})
    sections, limits = [], []
    for s in r.get("sections", []):
        if s.get("sectionType") == "SPEED_LIMIT" and s.get("maxSpeedLimitInKmh"):
            a, b = s.get("startPointIndex", 0), s.get("endPointIndex", 0)
            if 0 <= a < b < len(cum):
                limits.append((cum[a], cum[b], int(s["maxSpeedLimitInKmh"])))
            continue
        if s.get("sectionType") != "TRAFFIC":
            continue
        a, b = s.get("startPointIndex", 0), s.get("endPointIndex", 0)
        if b >= len(cum) or b <= a:
            continue
        cat = s.get("simpleCategory", "OTHER")
        delay = float(s.get("delayInSeconds", 0))
        speed = s.get("effectiveSpeedInKmh")
        if not speed:
            length = cum[b] - cum[a]
            speed = max(3.6 * length / max(delay + length / 8.0, 1), 2.0)
        sections.append(Section(cum[a], cum[b], delay, float(speed), cat))
    streets, instructions = [], []
    for ins in (r.get("guidance") or {}).get("instructions", []):
        name = ins.get("street") or (ins.get("roadNumbers") or [None])[0]
        off = float(ins.get("routeOffsetInMeters", 0))
        if name and (not streets or streets[-1][1] != name):
            streets.append((off, name))
        if ins.get("maneuver"):
            instructions.append(Instruction(off, ins["maneuver"], name or None,
                                            re.sub(r"<[^>]+>", "", ins.get("message", ""))))
    length = float(summ.get("lengthInMeters", cum[-1] if cum else 0))
    return Route(points, cum, length,
                 float(summ.get("travelTimeInSeconds", 0)),
                 float(summ.get("noTrafficTravelTimeInSeconds", summ.get("travelTimeInSeconds", 0))),
                 _merge(sections), streets, label, instructions, sorted(limits))


def _merge(sections: list[Section], gap_m: float = 150) -> list[Section]:
    out: list[Section] = []
    for s in sorted(sections, key=lambda s: s.start_m):
        if out and s.start_m - out[-1].end_m < gap_m:
            p = out[-1]
            total_t = p.traverse_s + s.traverse_s
            new = Section(p.start_m, s.end_m, p.delay_s + s.delay_s, 0, p.category if p.category == "JAM" else s.category)
            new.speed_kmh = 3.6 * new.length_m / max(total_t, 1)
            out[-1] = new
        else:
            out.append(s)
    return out


def alt_name(main: Route, alt: Route) -> Optional[str]:
    """The street that best describes the alternative: the longest stretch not on the main route."""
    main_names = {n for _, n in main.streets}
    best, best_score = None, 0.0
    for i, (off, name) in enumerate(alt.streets):
        nxt = alt.streets[i + 1][0] if i + 1 < len(alt.streets) else alt.length_m
        if name in main_names:
            continue
        # "Hosur Road" is a better spoken landmark than "3rd Main Road"
        score = (nxt - off) * (0.3 if name[:1].isdigit() else 1.0)
        if score > best_score:
            best, best_score = name, score
    return best


def detect(main: Route, alt: Optional[Route], pos_m: float, horizon_m: float = 1500) -> Optional[TrafficEvent]:
    """First slow/jammed section ahead of (or around) the rider within the horizon."""
    for s in main.sections:
        if s.end_m <= pos_m:
            continue
        starts_in = max(0.0, s.start_m - pos_m)
        if starts_in > horizon_m:
            return None
        inside = s.start_m <= pos_m
        remaining = s.end_m - max(pos_m, s.start_m)
        ev = TrafficEvent(
            key=f"{main.label}:{round(s.start_m / 100)}",
            starts_in_m=starts_in, length_m=remaining if inside else s.length_m,
            clear_s=remaining / max(s.speed_kmh / 3.6, 0.3), delay_s=s.delay_s,
            category=s.category, inside=inside, remaining_jam_m=remaining, start_m=s.start_m,
        )
        if alt is not None:
            ev.alt_saves_s = main.remaining_s(pos_m) - alt.remaining_s(project(point_at(pos_m, main.points, main.cum), alt.points, alt.cum)[0])
            ev.alt_via = alt_name(main, alt)
        ev.place = main.street_at(s.start_m)
        return ev
    return None


def same_path(a: Route, b: Route, from_m: float = 0.0, check_m: float = 2500, tol_m: float = 45) -> bool:
    """Does route b follow route a for the next ~2.5 km? (used to keep the rider on the route they chose)."""
    n, hits = 12, 0
    span = min(check_m, b.length_m)
    for i in range(n):
        p = point_at(span * i / (n - 1), b.points, b.cum)
        off, d, _ = project(p, a.points, a.cum)
        hits += d <= tol_m and off >= from_m - 200
    return hits >= n - 1


# ---------------------------------------------------------------- providers

class DemoProvider:
    """Real road geometry + a scripted rush-hour jam at Central Silk Board."""
    SILK_BOARD = (12.9177, 77.6233)

    def __init__(self):
        self.data = json.loads((config.DATA / "demo" / "routes.json").read_text())

    @staticmethod
    def _as_tomtom(r: dict, free_kmh: float, jams: list[tuple[float, float, float]], limit_kmh: int = 0) -> dict:
        pts = [tuple(p) for p in r["coords"]]
        cum = cumulative(pts)
        idx = lambda m: min(range(len(cum)), key=lambda i: abs(cum[i] - m))
        sections, travel = [], 0.0
        jam_len = 0.0
        for a, b, kmh in jams:
            ia, ib = idx(a), idx(b)
            length = cum[ib] - cum[ia]
            jam_len += length
            t = length / (kmh / 3.6)
            travel += t
            sections.append({"sectionType": "TRAFFIC", "startPointIndex": ia, "endPointIndex": ib,
                             "simpleCategory": "JAM" if kmh < 8 else "OTHER",
                             "effectiveSpeedInKmh": kmh,
                             "delayInSeconds": round(t - length / (free_kmh / 3.6))})
        if limit_kmh:
            sections.append({"sectionType": "SPEED_LIMIT", "startPointIndex": 0, "endPointIndex": len(pts) - 1,
                             "maxSpeedLimitInKmh": limit_kmh})
        free_t = (cum[-1] - jam_len) / (free_kmh / 3.6)
        travel += free_t
        instructions, off = [], 0.0
        for st in r["steps"]:
            instructions.append({"routeOffsetInMeters": round(off), "street": st["name"],
                                 "maneuver": st.get("maneuver", "STRAIGHT")})
            off += st["distance"]
        return {
            "summary": {"lengthInMeters": round(cum[-1]), "travelTimeInSeconds": round(travel),
                        "noTrafficTravelTimeInSeconds": round(cum[-1] / (free_kmh / 3.6)),
                        "trafficDelayInSeconds": sum(s.get("delayInSeconds", 0) for s in sections)},
            "legs": [{"points": [{"latitude": p[0], "longitude": p[1]} for p in pts]}],
            "sections": sections,
            "guidance": {"instructions": instructions},
        }

    def build(self) -> tuple[Route, Route]:
        main_pts = [tuple(p) for p in self.data["main"]["coords"]]
        sb, _, _ = project(self.SILK_BOARD, main_pts, cumulative(main_pts))
        # 600 m crawl at ~3 km/h ending just past the junction -> "about 12 minutes to clear"
        main = parse_tomtom(self._as_tomtom(self.data["main"], 22, [(sb - 500, sb + 100, 3.0)], 40), "main")
        alt_len = self.data["alt"]["distance"]
        alt = parse_tomtom(self._as_tomtom(self.data["alt"], 30, [(alt_len * 0.45, alt_len * 0.45 + 400, 6.0)], 40), "alt")
        return main, alt

    async def routes(self, origin: LatLng, dest: LatLng, rerouted: bool = False) -> tuple[Route, Optional[Route]]:
        main, alt = self.build()
        if rerouted:
            alt.label = "main"
            return alt, None
        return main, alt


class TomTomProvider:
    URL = "https://api.tomtom.com/routing/1/calculateRoute/{o}:{d}/json"

    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._cache: dict = {}

    async def all_routes(self, origin: LatLng, dest: LatLng) -> list[Route]:
        """Fastest route first, then up to 2 alternatives (all with live traffic)."""
        key = (round(origin[0], 4), round(origin[1], 4), round(dest[0], 4), round(dest[1], 4), int(time.time() // 30))
        if key in self._cache:
            return self._cache[key]
        params = {"key": config.TOMTOM_API_KEY, "traffic": "true", "sectionType": ["traffic", "speedLimit"],
                  "maxAlternatives": "2", "travelMode": config.TOMTOM_TRAVEL_MODE,
                  "instructionsType": "tagged", "language": "en-GB", "routeType": "fastest",
                  "computeTravelTimeFor": "all"}
        url = self.URL.format(o=f"{origin[0]},{origin[1]}", d=f"{dest[0]},{dest[1]}")
        r = await self.client.get(url, params=params, timeout=10)
        r.raise_for_status()
        routes = [parse_tomtom(x, "main" if i == 0 else "alt") for i, x in enumerate(r.json().get("routes", []))]
        self._cache = {key: routes}
        return routes

    async def routes(self, origin: LatLng, dest: LatLng, rerouted: bool = False):
        rs = await self.all_routes(origin, dest)
        main = rs[0]
        alts = sorted(rs[1:], key=lambda a: a.travel_s)
        return main, (alts[0] if alts and alts[0].travel_s < main.travel_s else None)


def _osrm_maneuver(m: dict) -> str:
    kind, mod = m.get("type", ""), m.get("modifier", "")
    if kind in ("depart", "arrive"):
        return kind.upper()
    if "roundabout" in kind or kind == "rotary":
        return "ROUNDABOUT_CROSS"
    return {"left": "TURN_LEFT", "right": "TURN_RIGHT", "slight left": "KEEP_LEFT", "slight right": "KEEP_RIGHT",
            "sharp left": "SHARP_LEFT", "sharp right": "SHARP_RIGHT", "uturn": "MAKE_UTURN"}.get(mod, "STRAIGHT")


class OsrmProvider:
    """Free, keyless, but no live traffic: gives ETA + geometry only."""
    URL = "https://router.project-osrm.org/route/v1/driving/{o};{d}"

    def __init__(self, client: httpx.AsyncClient):
        self.client = client

    async def routes(self, origin: LatLng, dest: LatLng, rerouted: bool = False):
        url = self.URL.format(o=f"{origin[1]},{origin[0]}", d=f"{dest[1]},{dest[0]}")
        r = await self.client.get(url, params={"steps": "true", "geometries": "geojson", "overview": "full"},
                                  headers={"User-Agent": config.USER_AGENT}, timeout=10)
        r.raise_for_status()
        rr = r.json()["routes"][0]
        fake = {"coords": [[c[1], c[0]] for c in rr["geometry"]["coordinates"]],
                "steps": [{"name": s["name"], "distance": s["distance"],
                           "maneuver": _osrm_maneuver(s["maneuver"])} for l in rr["legs"] for s in l["steps"]]}
        tt = DemoProvider._as_tomtom(fake, max(3.6 * rr["distance"] / max(rr["duration"], 1), 5), [])
        return parse_tomtom(tt, "main"), None


_demo_provider: Optional[DemoProvider] = None


def make_provider(client: httpx.AsyncClient, mode: str = "drive"):
    global _demo_provider
    if mode == "demo":
        _demo_provider = _demo_provider or DemoProvider()
        return _demo_provider
    if config.TOMTOM_API_KEY:
        return TomTomProvider(client)
    log.warning("No TOMTOM_API_KEY: live mode runs without traffic (OSRM routing only)")
    return OsrmProvider(client)
