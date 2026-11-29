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


def osrm(points):
    coords = ";".join(f"{lng},{lat}" for lat, lng in points)
    url = (f"https://router.project-osrm.org/route/v1/driving/{coords}"
           "?steps=true&geometries=geojson&overview=full")
    req = urllib.request.Request(url, headers={"User-Agent": "GeoRadio-hackathon/0.1"})
    r = json.load(urllib.request.urlopen(req, timeout=20))["routes"][0]
    steps = [{"name": s["name"], "distance": round(s["distance"], 1)}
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
