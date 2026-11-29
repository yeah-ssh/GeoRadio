// The real map: MapLibre GL + OpenFreeMap vector tiles (free, no key), TomTom live traffic overlay
// (proxied by our backend), a heading puck that follows you, and the route coloured by traffic.
/* global maplibregl */

const STYLE = {
  light: "https://tiles.openfreemap.org/styles/liberty",
  dark: "https://tiles.openfreemap.org/styles/dark",
};
const JAM_COLOR = (kmh) => (kmh < 10 ? "#e5383b" : kmh < 22 ? "#f77f00" : "#fcbf49");

function hav(a, b) {
  const r = Math.PI / 180;
  const h = Math.sin((b[0] - a[0]) * r / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin((b[1] - a[1]) * r / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
}

export function cumulative(pts) {
  const c = [0];
  for (let i = 1; i < pts.length; i++) c.push(c[i - 1] + hav(pts[i - 1], pts[i]));
  return c;
}

export function pointAt(pts, cum, m) {
  if (m <= 0) return pts[0];
  for (let i = 1; i < pts.length; i++) {
    if (cum[i] >= m) {
      const f = (m - cum[i - 1]) / Math.max(1e-6, cum[i] - cum[i - 1]);
      return [pts[i - 1][0] + (pts[i][0] - pts[i - 1][0]) * f, pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * f];
    }
  }
  return pts[pts.length - 1];
}

export function bearing(a, b) {
  const r = Math.PI / 180;
  const y = Math.sin((b[1] - a[1]) * r) * Math.cos(b[0] * r);
  const x = Math.cos(a[0] * r) * Math.sin(b[0] * r) - Math.sin(a[0] * r) * Math.cos(b[0] * r) * Math.cos((b[1] - a[1]) * r);
  return (Math.atan2(y, x) / r + 360) % 360;
}

function slice(pts, cum, a, b) {
  const out = [pointAt(pts, cum, a)];
  for (let i = 0; i < pts.length; i++) if (cum[i] > a && cum[i] < b) out.push(pts[i]);
  out.push(pointAt(pts, cum, b));
  return out.map((p) => [p[1], p[0]]);
}

const line = (coords, props = {}) => ({ type: "Feature", properties: props, geometry: { type: "LineString", coordinates: coords } });
const fc = (features) => ({ type: "FeatureCollection", features });

export class GeoMap {
  constructor(el, { onUserPan, trafficTiles }) {
    this.dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    this.map = new maplibregl.Map({
      container: el, style: this.dark ? STYLE.dark : STYLE.light,
      center: [77.5946, 12.9716], zoom: 12, attributionControl: { compact: true }, pitchWithRotate: true,
    });
    this.follow = true;
    this.navigating = false;
    this.pos = null;
    this.heading = 0;
    this.trafficOn = trafficTiles;
    this.markers = [];
    this.ready = new Promise((res) => this.map.on("load", res));
    this.map.on("dragstart", () => { this.follow = false; onUserPan && onUserPan(); });
    this.map.on("load", () => this._layers());

    const el2 = document.createElement("div");
    el2.className = "puck";
    el2.innerHTML = '<div class="puck-halo"></div><div class="puck-cone"></div><div class="puck-dot"></div>';
    this.puckEl = el2;
    this.puck = new maplibregl.Marker({ element: el2, rotationAlignment: "map", pitchAlignment: "map" });
    this.destMarker = null;
  }

  _layers() {
    const m = this.map;
    const firstSymbol = (m.getStyle().layers.find((l) => l.type === "symbol") || {}).id;
    m.addSource("traffic", { type: "raster", tiles: ["/api/traffic-tile/{z}/{x}/{y}.png"], tileSize: 256, minzoom: 6, maxzoom: 20 });
    m.addLayer({ id: "traffic", type: "raster", source: "traffic", paint: { "raster-opacity": 0.85 },
                 layout: { visibility: this.trafficOn ? "visible" : "none" } }, firstSymbol);
    m.addSource("alt", { type: "geojson", data: fc([]) });
    m.addSource("route", { type: "geojson", data: fc([]) });
    m.addSource("jams", { type: "geojson", data: fc([]) });
    m.addLayer({ id: "alt", type: "line", source: "alt", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": "#7d8597", "line-width": 6, "line-opacity": 0.8, "line-dasharray": [1.2, 1.2] } });
    m.addLayer({ id: "route-casing", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": "#0b3d91", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 6, 17, 16] } });
    m.addLayer({ id: "route", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": "#2f7bff", "line-width": ["interpolate", ["linear"], ["zoom"], 10, 4, 17, 11] } });
    m.addLayer({ id: "jams", type: "line", source: "jams", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": ["get", "color"], "line-width": ["interpolate", ["linear"], ["zoom"], 10, 4, 17, 11] } });
  }

  setTraffic(on) {
    this.trafficOn = on;
    this.ready.then(() => this.map.setLayoutProperty("traffic", "visibility", on ? "visible" : "none"));
  }

  async setRoute(main, alt, dest) {
    await this.ready;
    const m = this.map;
    if (!main) {
      m.getSource("route").setData(fc([])); m.getSource("jams").setData(fc([])); m.getSource("alt").setData(fc([]));
      if (this.destMarker) { this.destMarker.remove(); this.destMarker = null; }
      this.navigating = false;
      return;
    }
    const pts = main.points, cum = cumulative(pts);
    m.getSource("route").setData(fc([line(pts.map((p) => [p[1], p[0]]))]));
    m.getSource("jams").setData(fc(main.jams.map(([a, b, kmh]) => line(slice(pts, cum, a, b), { color: JAM_COLOR(kmh) }))));
    m.getSource("alt").setData(fc(alt ? [line(alt.points.map((p) => [p[1], p[0]]))] : []));
    if (dest) {
      if (!this.destMarker) {
        const d = document.createElement("div"); d.className = "dest-pin";
        this.destMarker = new maplibregl.Marker({ element: d, anchor: "bottom" });
      }
      this.destMarker.setLngLat([dest.lng, dest.lat]).addTo(m);
    }
    this.navigating = true;
  }

  overview(main) {
    if (!main) return;
    const b = new maplibregl.LngLatBounds();
    main.points.forEach((p) => b.extend([p[1], p[0]]));
    this.follow = false;
    this.map.fitBounds(b, { padding: { top: 140, bottom: 260, left: 50, right: 50 }, pitch: 0, bearing: 0, duration: 900 });
  }

  setPosition(lat, lng, heading, speedKmh) {
    const first = !this.pos;
    this.pos = [lat, lng];
    if (heading != null && !Number.isNaN(heading) && (speedKmh == null || speedKmh > 3)) this.heading = heading;
    this.puck.setLngLat([lng, lat]).setRotation(this.heading);
    if (first) this.puck.addTo(this.map);
    if (first) this.map.jumpTo({ center: [lng, lat], zoom: 16 });
    else if (this.follow) this._camera();
  }

  _camera() {
    const nav = this.navigating;
    this.map.easeTo({
      center: [this.pos[1], this.pos[0]], bearing: nav ? this.heading : this.map.getBearing(),
      pitch: nav ? 55 : 0, zoom: nav ? 17 : Math.max(this.map.getZoom(), 15),
      padding: nav ? { top: 220, bottom: 40, left: 0, right: 0 } : { top: 0, bottom: 0, left: 0, right: 0 },
      duration: 900, easing: (t) => t,
    });
  }

  recenter() {
    this.follow = true;
    if (this.pos) this._camera();
  }

  addPoi(p) {
    const el = document.createElement("div");
    el.className = `poi poi-${p.category === "company" ? "company" : "food"}`;
    el.innerHTML = `<span class="poi-ico">${p.category === "company" ? "🏢" : p.category === "fuel" ? "⛽" : p.category === "atm" ? "🏧" : "🍽"}</span><span class="poi-name"></span>`;
    el.querySelector(".poi-name").textContent = p.name;
    const mk = new maplibregl.Marker({ element: el, anchor: "bottom" }).setLngLat([p.lng, p.lat]).addTo(this.map);
    this.markers.push(mk);
    while (this.markers.length > 6) this.markers.shift().remove();
  }

  clearPois() { this.markers.forEach((m) => m.remove()); this.markers = []; }
}
