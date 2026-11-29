"""Snapshot named company offices in Bengaluru from OpenStreetMap into data/offices.json.

Used by "Hey Geo, what companies are around here?". Offices with a `wikidata` tag are the
well-known ones (Infosys, Flipkart, ...) and get priority. Usage: python scripts/build_offices.py
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BBOX = (12.80, 77.40, 13.20, 77.85)  # greater Bengaluru
MIRRORS = ["https://maps.mail.ru/osm/tools/overpass/api/interpreter", "https://overpass-api.de/api/interpreter"]
OUT = Path(__file__).resolve().parents[1] / "data" / "offices.json"
s, w, n, e = BBOX
q = f"""[out:json][timeout:120];
(
  nwr["office"~"^(company|it|telecommunication|research|financial|consulting|engineering)$"]["name"]({s},{w},{n},{e});
  nwr["building"="office"]["name"]["wikidata"]({s},{w},{n},{e});
  nwr["landuse"="commercial"]["name"~"Tech Park|Techpark|IT Park|SEZ|Business Park",i]({s},{w},{n},{e});
);
out center tags;"""
for url in MIRRORS:
    try:
        req = urllib.request.Request(url, data=urllib.parse.urlencode({"data": q}).encode(),
                                     headers={"User-Agent": "GeoRadio-hackathon/0.1"})
        data = json.load(urllib.request.urlopen(req, timeout=180))
        break
    except Exception as ex:
        print("mirror failed", url, ex)
else:
    sys.exit("all mirrors failed")
out = []
for el in data["elements"]:
    t = el.get("tags", {})
    lat = el.get("lat") or el.get("center", {}).get("lat")
    lng = el.get("lon") or el.get("center", {}).get("lon")
    if not lat or not t.get("name"):
        continue
    out.append({"name": t.get("name:en") or t["name"], "lat": round(lat, 6), "lng": round(lng, 6),
                "kind": t.get("office") or ("tech_park" if t.get("landuse") else "office"),
                "wikidata": t.get("wikidata") or t.get("brand:wikidata"), "operator": t.get("operator")})
OUT.write_text(json.dumps({"source": "OpenStreetMap contributors (ODbL)", "bbox": BBOX, "offices": out}, ensure_ascii=False))
print("wrote", len(out), "offices,", sum(1 for o in out if o["wikidata"]), "with wikidata")
