"""Build data/roadwatch.json: Bengaluru speed cameras and posted speed limits from OpenStreetMap.

    python3 scripts/build_roadwatch.py            # needs internet (Overpass API), ~1 minute

On a route Geo takes speed limits from TomTom (sectionType=speedLimit). This snapshot covers the
rest: limits when you drive without a destination, and the enforcement cameras mapped in OSM
(highway=speed_camera, enforcement=*). Data (c) OpenStreetMap contributors, ODbL.
"""
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BBOX = "12.80,77.45,13.15,77.80"  # Bengaluru
OUT = Path(__file__).resolve().parents[1] / "data" / "roadwatch.json"
OVERPASS = "https://overpass-api.de/api/interpreter"

Q = f"""[out:json][timeout:120];
(
  node["highway"="speed_camera"]({BBOX});
  node["enforcement"]({BBOX});
  relation["type"="enforcement"]({BBOX});
)->.cams;
.cams out body;
.cams >;
out skel;
way["highway"]["maxspeed"]({BBOX});
out tags geom;
"""


def fetch() -> dict:
    data = urllib.parse.urlencode({"data": Q}).encode()
    req = urllib.request.Request(OVERPASS, data=data, headers={"User-Agent": "GeoRadio-hackathon/0.2"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


def kmh(v: str):
    m = re.match(r"\s*(\d{2,3})\s*(km/h|kmh|kph)?\s*$", v or "")
    if m:
        return int(m.group(1))
    m = re.match(r"\s*(\d{2,3})\s*mph\s*$", v or "")
    return round(int(m.group(1)) * 1.609) if m else None


def main() -> None:
    j = fetch()
    nodes = {e["id"]: e for e in j["elements"] if e["type"] == "node"}
    cams, seen = [], set()

    def add(n, kind, limit=None):
        key = (round(n["lat"], 4), round(n["lon"], 4))
        if key in seen:
            return
        seen.add(key)
        cams.append({"id": f"osm{n['id']}", "lat": round(n["lat"], 6), "lng": round(n["lon"], 6), "kind": kind,
                     "limit": limit, "source": "OpenStreetMap"})

    for e in j["elements"]:
        tags = e.get("tags") or {}
        if e["type"] == "node" and (tags.get("highway") == "speed_camera" or "enforcement" in tags):
            kind = "red_light" if tags.get("enforcement") in ("traffic_signals", "red_light") else "speed"
            add(e, kind, kmh(tags.get("maxspeed", "")))
        elif e["type"] == "relation":
            kind = "red_light" if tags.get("enforcement") in ("traffic_signals", "red_light") else "speed"
            for m in e.get("members", []):
                if m.get("role") == "device" and m.get("ref") in nodes:
                    add(nodes[m["ref"]], kind, kmh(tags.get("maxspeed", "")))
    limits = []
    for e in j["elements"]:
        if e["type"] != "way" or not e.get("geometry"):
            continue
        v = kmh(e["tags"].get("maxspeed", ""))
        if not v or v < 10 or v > 120:
            continue
        pts = [[round(g["lat"], 5), round(g["lon"], 5)] for g in e["geometry"]]
        limits.append({"kmh": v, "name": e["tags"].get("name"), "pts": pts})
    OUT.write_text(json.dumps({"source": "OpenStreetMap contributors (ODbL), via Overpass", "bbox": BBOX,
                               "cameras": cams, "limits": limits}, separators=(",", ":"), ensure_ascii=False))
    print(f"{len(cams)} cameras, {len(limits)} roads with a speed limit -> {OUT}")


if __name__ == "__main__":
    sys.exit(main())
