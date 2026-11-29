"""Snapshot real OpenStreetMap POIs around the demo area into data/demo/pois.json.

Public Overpass servers are often slow (10-30 s), which is too slow for a voice answer,
so GeoRadio searches this local cache first and only calls Overpass live outside it.
Usage: python scripts/build_demo_pois.py [south west north east]
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BBOX = tuple(map(float, sys.argv[1:5])) if len(sys.argv) >= 5 else (12.895, 77.585, 12.945, 77.670)
MIRRORS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter"]
OUT = Path(__file__).resolve().parents[1] / "data" / "demo" / "pois.json"

s, w, n, e = BBOX
q = f"""[out:json][timeout:60];
(
  nwr["amenity"~"^(fuel|charging_station|atm|bank|hospital|clinic|restaurant|fast_food|cafe|toilets)$"]({s},{w},{n},{e});
  nwr["shop"="tea"]({s},{w},{n},{e});
);
out center tags;"""

for url in MIRRORS:
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "GeoRadio-hackathon/0.1"})
        data = json.load(urllib.request.urlopen(req, timeout=90))
        break
    except Exception as ex:
        print("mirror failed", url, ex)
else:
    sys.exit("all Overpass mirrors failed")

keep = ("name", "name:en", "brand", "amenity", "cuisine", "shop", "atm")
out = []
for el in data["elements"]:
    tags = el.get("tags", {})
    lat = el.get("lat") or el.get("center", {}).get("lat")
    lng = el.get("lon") or el.get("center", {}).get("lon")
    if lat and (tags.get("name") or tags.get("brand")):
        out.append({"lat": round(lat, 6), "lng": round(lng, 6), "tags": {k: tags[k] for k in keep if k in tags}})
OUT.write_text(json.dumps({"source": "OpenStreetMap contributors (ODbL) via Overpass", "bbox": BBOX, "pois": out},
                          ensure_ascii=False))
print("wrote", len(out), "POIs to", OUT)
