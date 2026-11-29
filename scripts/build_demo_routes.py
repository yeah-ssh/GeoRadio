"""Fetch real road geometry for the demo ride from the free public OSRM server.

Main route: BTM Layout -> HSR Layout via Central Silk Board junction (Outer Ring Road).
Alt route:  same start/end, forced via a waypoint so it avoids Silk Board (Hosur Rd service road).
Traffic (jams) is layered on top by backend/app/traffic.py DemoProvider; OSRM has no traffic.

Usage: python scripts/build_demo_routes.py   (writes data/demo/routes.json)
"""
import json
import urllib.request
from pathlib import Path

START = (12.9185, 77.6040)   # Outer Ring Road near BTM Layout
END = (12.9119, 77.6527)     # HSR Layout Sector 2
ALT_VIA = (12.9060, 77.6200)  # forces the route south of Silk Board

OUT = Path(__file__).resolve().parents[1] / "data" / "demo" / "routes.json"


def maneuver(kind: str, mod: str) -> str:
    """OSRM maneuver -> TomTom-style maneuver code (what the app's turn cues understand)."""
    if kind == "depart":
        return "DEPART"
    if kind == "arrive":
        return "ARRIVE"
    if kind in ("roundabout", "rotary", "roundabout turn"):
        return "ROUNDABOUT_CROSS"
    return {"left": "TURN_LEFT", "right": "TURN_RIGHT", "slight left": "KEEP_LEFT", "slight right": "KEEP_RIGHT",
            "sharp left": "SHARP_LEFT", "sharp right": "SHARP_RIGHT", "uturn": "MAKE_UTURN",
            "straight": "STRAIGHT"}.get(mod, "STRAIGHT")


def osrm(points):
    coords = ";".join(f"{lng},{lat}" for lat, lng in points)
    url = (f"https://router.project-osrm.org/route/v1/driving/{coords}"
           "?steps=true&geometries=geojson&overview=full")
    req = urllib.request.Request(url, headers={"User-Agent": "GeoRadio-hackathon/0.1"})
    r = json.load(urllib.request.urlopen(req, timeout=20))["routes"][0]
    steps = [{"name": s["name"], "distance": round(s["distance"], 1),
              "maneuver": maneuver(s["maneuver"].get("type", ""), s["maneuver"].get("modifier", ""))}
             for leg in r["legs"] for s in leg["steps"]]
    return {
        "coords": [[round(c[1], 6), round(c[0], 6)] for c in r["geometry"]["coordinates"]],
        "steps": steps,
        "distance": round(r["distance"], 1),
    }


if __name__ == "__main__":
    data = {
        "source": "OSRM public demo server, OpenStreetMap data (c) OpenStreetMap contributors",
        "start": START, "end": END,
        "main": osrm([START, END]),
        "alt": osrm([START, ALT_VIA, END]),
    }
    OUT.write_text(json.dumps(data))
    print("wrote", OUT, len(data["main"]["coords"]), len(data["alt"]["coords"]))
