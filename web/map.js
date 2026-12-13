// The real map: MapLibre GL + OpenFreeMap vector tiles (free, no key), TomTom live traffic overlay
// (proxied by our backend), a heading puck that glides between GPS fixes, and the route coloured by
// traffic. Alternative routes are drawn grey and can be tapped to switch.
/* global maplibregl */

const STYLE = {
  light: "https://tiles.openfreemap.org/styles/liberty",
  dark: "https://tiles.openfreemap.org/styles/dark",
};
const ROUTE = "#2F6BFF", CASING = "#163C9E";
const JAM_COLOR = (kmh) => (kmh < 10 ? "#D62828" : kmh < 22 ? "#F07B12" : "#F5C518");

function hav(a, b) {
  const r = Math.PI / 180;
  const h = Math.sin((b[0] - a[0]) * r / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin((b[1] - a[1]) * r / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(h));
}
export const distance = hav;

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

// metres along the route of the point nearest to pos (coarse, good enough for the banner countdown)
export function project(pts, cum, pos) {
  if (!pos) return 0;
  let best = 0, bd = Infinity;
  for (let i = 0; i < pts.length; i++) {
    const d = (pts[i][0] - pos[0]) ** 2 + (pts[i][1] - pos[1]) ** 2;
    if (d < bd) { bd = d; best = i; }
  }
  return cum[best];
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
const lerp = (a, b, f) => a + (b - a) * f;
const angLerp = (a, b, f) => a + ((((b - a) % 360) + 540) % 360 - 180) * f;
const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function isNight(d = new Date()) {
  const h = d.getHours();
  return h >= 19 || h < 6;
}

export class GeoMap {
  constructor(el, { onUserPan, onPickRoute, onLongPress, trafficTiles }) {
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    this.dark = prefersDark || isNight();
    this.map = new maplibregl.Map({
      container: el, style: this.dark ? STYLE.dark : STYLE.light,
      center: [77.5946, 12.9716], zoom: 12, attributionControl: { compact: true }, pitchWithRotate: true,
      fadeDuration: 0,
    });
    this.follow = true;
    this.navigating = false;
    this.pos = null;      // last GPS fix [lat, lng]
    this.shown = null;    // where the puck is drawn right now (glides towards pos)
    this.heading = 0;
    this.shownHeading = 0;
    this.trafficOn = trafficTiles;
    this.markers = [];
    this.rwMarkers = new Map();   // Road Watch: cameras + hazard reports, by id
    this.tripMarkers = [];
    this.onPickRoute = onPickRoute || (() => {});
    this.ready = new Promise((res) => this.map.on("load", res));
    this.loadFailed = false;
    this.map.on("error", (e) => { if (!this.map.loaded() && /style|tiles/i.test(String(e.error && e.error.message))) this.loadFailed = true; });
    const userMove = () => { this.follow = false; onUserPan && onUserPan(); };
    this.map.on("dragstart", userMove);
    this.map.on("pitchstart", (e) => { if (e.originalEvent) userMove(); });
    this.map.on("load", () => this._layers());
    this._longPress(onLongPress);

    const el2 = document.createElement("div");
    el2.className = "puck";
    el2.innerHTML = '<div class="puck-halo"></div><div class="puck-cone"></div><div class="puck-dot"></div>';
    this.puckEl = el2;
    this.puck = new maplibregl.Marker({ element: el2, rotationAlignment: "map", pitchAlignment: "map" });
    this.destMarker = null;
    this._raf = this._raf.bind(this);
    this._lastFrame = performance.now();
    requestAnimationFrame(this._raf);
  }

  _longPress(cb) {
    if (!cb) return;
    let t = null, start = null;
    const cancel = () => { clearTimeout(t); t = null; };
    this.map.on("touchstart", (e) => {
      if (e.originalEvent.touches.length !== 1) return cancel();
      start = e.point; cancel();
      t = setTimeout(() => { t = null; cb(e.lngLat); }, 600);
    });
    this.map.on("touchmove", (e) => { if (start && Math.hypot(e.point.x - start.x, e.point.y - start.y) > 12) cancel(); });
    this.map.on("touchend", cancel);
    this.map.on("contextmenu", (e) => cb(e.lngLat)); // right-click on desktop
  }

  _layers() {
    const m = this.map;
    const firstSymbol = (m.getStyle().layers.find((l) => l.type === "symbol") || {}).id;
    m.addSource("traffic", { type: "raster", tiles: ["/api/traffic-tile/{z}/{x}/{y}.png"], tileSize: 256, minzoom: 6, maxzoom: 20 });
    m.addLayer({ id: "traffic", type: "raster", source: "traffic", paint: { "raster-opacity": this.dark ? 0.7 : 0.85 },
                 layout: { visibility: this.trafficOn ? "visible" : "none" } }, firstSymbol);
    m.addSource("alts", { type: "geojson", data: fc([]) });
    m.addSource("route", { type: "geojson", data: fc([]) });
    m.addSource("jams", { type: "geojson", data: fc([]) });
    m.addSource("trip", { type: "geojson", data: fc([]) });
    const w = (a, b) => ["interpolate", ["linear"], ["zoom"], 10, a, 17, b];
    m.addLayer({ id: "alts-casing", type: "line", source: "alts", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": this.dark ? "#1b2230" : "#ffffff", "line-width": w(7, 15), "line-opacity": 0.9 } });
    m.addLayer({ id: "alts", type: "line", source: "alts", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": this.dark ? "#7e8a9e" : "#8d96a8", "line-width": w(4.5, 10) } });
    m.addLayer({ id: "route-casing", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": CASING, "line-width": w(7, 17) } });
    m.addLayer({ id: "route", type: "line", source: "route", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": ROUTE, "line-width": w(4.5, 12) } });
    m.addLayer({ id: "jams", type: "line", source: "jams", layout: { "line-cap": "round", "line-join": "round" },
                 paint: { "line-color": ["get", "color"], "line-width": w(4.5, 12) } });
    // a fat invisible line makes the grey alternatives easy to tap with a thumb
    m.addLayer({ id: "alts-hit", type: "line", source: "alts", paint: { "line-color": "#000", "line-opacity": 0, "line-width": 28 } });
    m.on("click", "alts-hit", (e) => { const f = e.features && e.features[0]; if (f) this.onPickRoute(f.properties.idx); });
    m.on("mouseenter", "alts-hit", () => { m.getCanvas().style.cursor = "pointer"; });
    m.on("mouseleave", "alts-hit", () => { m.getCanvas().style.cursor = ""; });
  }

  // a past trip from the journal: grey where it flowed, red where we were stuck
  async showTrip(path, pins = [], padding = null) {
    await this.ready;
    const m = this.map;
    if (!m.getLayer("trip")) {
      m.addLayer({ id: "trip", type: "line", source: "trip", layout: { "line-cap": "round", "line-join": "round" },
                   paint: { "line-color": ["get", "color"], "line-width": 6, "line-opacity": 0.9 } });
    }
    this.clearTrip();
    const feats = [];
    for (let i = 1; i < path.length; i++) {
      const a = path[i - 1], b = path[i];
      feats.push(line([[a[1], a[0]], [b[1], b[0]]], { color: b[3] ? "#D62828" : ROUTE }));
    }
    m.getSource("trip").setData(fc(feats));
    pins.forEach((p) => {
      const el = document.createElement("div");
      el.className = `poi poi-${p.kind || "food"}`;
      el.innerHTML = `<span class="poi-dot"></span><span class="poi-name"></span>`;
      el.querySelector(".poi-name").textContent = p.name;
      this.tripMarkers.push(new maplibregl.Marker({ element: el, anchor: "bottom" }).setLngLat([p.lng, p.lat]).addTo(m));
    });
    if (path.length > 1) {
      const bb = new maplibregl.LngLatBounds();
      path.forEach((p) => bb.extend([p[1], p[0]]));
      this.follow = false;
      const H = m.getContainer().clientHeight, W = m.getContainer().clientWidth;
      const pad = { ...(padding || { top: 120, bottom: Math.round(H * 0.55), left: 40, right: 70 }) };
      // never ask for more padding than the map has (MapLibre would silently not move at all)
      const room = H - pad.top - pad.bottom;
      if (room < 160) { const cut = (160 - room) / 2; pad.top = Math.max(10, pad.top - cut); pad.bottom = Math.max(10, pad.bottom - cut); }
      if (H - pad.top - pad.bottom < 100) { pad.top = Math.round(H * 0.25); pad.bottom = Math.round(H * 0.25); }
      if (W - pad.left - pad.right < 100) { pad.left = 20; pad.right = 20; }
      m.setPadding({ top: 0, bottom: 0, left: 0, right: 0 });  // the follow camera's padding would add on top
      m.fitBounds(bb, { padding: pad,
                        pitch: 0, bearing: 0, duration: reduced ? 0 : 700, maxZoom: 15 });
    }
  }

  clearTrip() {
    if (this.map.getSource("trip")) this.map.getSource("trip").setData(fc([]));
    this.tripMarkers.forEach((x) => x.remove()); this.tripMarkers = [];
  }

  // speed cameras and hazards other drivers reported (only what's near us)
  setRoadwatch(cameras = [], hazards = []) {
    const want = new Map();
    cameras.forEach((c) => want.set("c" + c.id, { ...c, kind: c.kind === "red_light" ? "redlight" : "camera" }));
    hazards.forEach((h) => want.set("h" + h.id, { ...h, hazard: true }));
    for (const [id, mk] of this.rwMarkers) if (!want.has(id)) { mk.remove(); this.rwMarkers.delete(id); }
    for (const [id, x] of want) {
      if (this.rwMarkers.has(id)) continue;
      const el = document.createElement("div");
      el.className = x.hazard ? `rw rw-hazard rw-${x.kind}` : `rw rw-${x.kind}`;
      el.title = x.hazard ? `Reported: ${x.kind}` : x.limit ? `Speed camera, limit ${x.limit}` : "Camera";
      el.textContent = x.hazard ? "!" : x.limit ? String(x.limit) : "";
      this.rwMarkers.set(id, new maplibregl.Marker({ element: el }).setLngLat([x.lng, x.lat]).addTo(this.map));
    }
  }

  setTraffic(on) {
    this.trafficOn = on;
    this.ready.then(() => this.map.setLayoutProperty("traffic", "visibility", on ? "visible" : "none"));
  }

  async setRoute(main, alts, dest) {
    await this.ready;
    const m = this.map;
    if (!main) {
      ["route", "jams", "alts"].forEach((s) => m.getSource(s).setData(fc([])));
      if (this.destMarker) { this.destMarker.remove(); this.destMarker = null; }
      this.setNavigating(false);
      return;
    }
    const pts = main.points, cum = cumulative(pts);
    m.getSource("route").setData(fc([line(pts.map((p) => [p[1], p[0]]))]));
    m.getSource("jams").setData(fc(main.jams.map(([a, b, kmh]) => line(slice(pts, cum, a, b), { color: JAM_COLOR(kmh) }))));
    m.getSource("alts").setData(fc((alts || []).map((a, idx) => line(a.points.map((p) => [p[1], p[0]]), { idx }))));
    if (dest) {
      if (!this.destMarker) {
        const d = document.createElement("div"); d.className = "dest-pin";
        this.destMarker = new maplibregl.Marker({ element: d, anchor: "bottom" });
      }
      this.destMarker.setLngLat([dest.lng, dest.lat]).addTo(m);
    }
  }

  setNavigating(on) {
    if (this.navigating === on) return;
    this.navigating = on;
    if (on) this.follow = true;
  }

  overview(routes, padding) {
    const b = new maplibregl.LngLatBounds();
    (Array.isArray(routes) ? routes : [routes]).filter(Boolean).forEach((r) => r.points.forEach((p) => b.extend([p[1], p[0]])));
    if (this.pos) b.extend([this.pos[1], this.pos[0]]);
    if (b.isEmpty()) return;
    this.follow = false;
    this.map.setPadding({ top: 0, bottom: 0, left: 0, right: 0 });
    this.map.fitBounds(b, { padding: padding || { top: 150, bottom: 320, left: 40, right: 40 }, pitch: 0, bearing: 0,
                            duration: reduced ? 0 : 900, maxZoom: 16 });
  }

  // GPS fix: the puck glides there over the next ~second instead of jumping
  setPosition(lat, lng, heading, speedKmh, accuracy) {
    const first = !this.pos;
    this.pos = [lat, lng];
    this.accuracy = accuracy;
    if (heading != null && !Number.isNaN(heading) && (speedKmh == null || speedKmh > 3)) this.heading = heading;
    if (first) {
      this.shown = [lat, lng];
      this.shownHeading = this.heading;
      this.puck.setLngLat([lng, lat]).setRotation(this.heading).addTo(this.map);
      this.map.jumpTo({ center: [lng, lat], zoom: 16 });
    }
    this.puckEl.classList.toggle("weak", (accuracy || 0) > 60);
  }

  _raf(now) {
    requestAnimationFrame(this._raf);
    const dt = Math.min(0.25, (now - this._lastFrame) / 1000);
    this._lastFrame = now;
    if (!this.shown || !this.pos) return;
    // time constant ~0.35 s: smooth but never far behind the real fix
    const f = reduced ? 1 : 1 - Math.exp(-dt / 0.35);
    const far = hav(this.shown, this.pos) > 400; // teleport (demo restart, GPS jump)
    this.shown = far ? this.pos.slice() : [lerp(this.shown[0], this.pos[0], f), lerp(this.shown[1], this.pos[1], f)];
    this.shownHeading = far ? this.heading : angLerp(this.shownHeading, this.heading, f);
    this.puck.setLngLat([this.shown[1], this.shown[0]]).setRotation(this.shownHeading);
    if (this.follow && !this.map.isMoving()) this._camera(f);
  }

  _camera(f) {
    const m = this.map, nav = this.navigating;
    const z = nav ? 17 : Math.max(m.getZoom(), 15), p = nav ? 55 : 0;
    const pad = m.getPadding();
    // keep the puck above Geo's sheet: ~70% down the visible map while driving, centred otherwise
    const H = m.getContainer().clientHeight;
    const bottom = Math.min(H * 0.6, this.bottomInset ? this.bottomInset() : 0);
    const wantTop = nav ? Math.round((H - bottom) * 0.4) : 0;
    m.jumpTo({
      center: [this.shown[1], this.shown[0]],
      bearing: nav ? angLerp(m.getBearing(), this.shownHeading, f) : m.getBearing(),
      zoom: lerp(m.getZoom(), z, f * 0.5), pitch: lerp(m.getPitch(), p, f * 0.5),
      padding: { top: lerp(pad.top || 0, wantTop, f * 0.5), bottom: lerp(pad.bottom || 0, bottom, f * 0.5), left: 0, right: 0 },
    });
  }

  recenter() {
    this.follow = true;
  }

  flyTo(lat, lng) {
    this.follow = false;
    this.map.flyTo({ center: [lng, lat], zoom: 16, duration: reduced ? 0 : 800 });
  }

  addPoi(p) {
    const el = document.createElement("div");
    const kind = p.category === "company" ? "company" : p.category === "fuel" ? "fuel" : "food";
    el.className = `poi poi-${kind}`;
    el.innerHTML = `<span class="poi-dot"></span><span class="poi-name"></span>`;
    el.querySelector(".poi-name").textContent = p.name;
    const mk = new maplibregl.Marker({ element: el, anchor: "bottom" }).setLngLat([p.lng, p.lat]).addTo(this.map);
    this.markers.push(mk);
    while (this.markers.length > 6) this.markers.shift().remove();
  }

  clearPois() { this.markers.forEach((m) => m.remove()); this.markers = []; }
}
