// Trips: every drive Geo was part of. A list, a detail view (path with the jam in red, what Geo
// suggested with a Navigate button, your notes, the conversation) and a shareable commute card.
import { icon } from "./icons.js";

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const DAY = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const clock = (d) => d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
function when(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const days = Math.round((new Date(now.toDateString()) - new Date(d.toDateString())) / 864e5);
  const day = days === 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? DAY[d.getDay()] : d.toLocaleDateString([], { day: "numeric", month: "short" });
  return { day, time: clock(d) };
}
const route = (t) => [t.origin_name, t.dest_name].filter(Boolean).join(" → ") || "Free drive";
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

export class Trips {
  constructor({ user, map, mode, onNavigate, onOpen, onClose }) {
    Object.assign(this, { user, map, mode, onNavigate, onOpen, onClose });
    this.box = document.getElementById("trips");
    this.body = document.getElementById("trBody");
    this.title = document.getElementById("trTitle");
    this.sub = document.getElementById("trSub");
    this.back = document.getElementById("trBack");
    document.getElementById("trClose").onclick = () => this.close();
    this.back.onclick = () => this.list();
    this.current = null;
  }

  get isOpen() { return !this.box.hidden; }

  async api(path, opts) {
    const sep = path.includes("?") ? "&" : "?";
    const r = await fetch(`/api/trips${path}${sep}user=${encodeURIComponent(this.user)}`, opts);
    if (!r.ok) throw new Error(r.status);
    return r.json();
  }

  open(id) {
    this.box.hidden = false;
    this.onOpen && this.onOpen();
    return id ? this.detail(id) : this.list();
  }

  close() {
    this.box.hidden = true;
    this.map.clearTrip();
    this.current = null;
    this.onClose && this.onClose();
  }

  refresh() { if (this.isOpen && !this.current) this.list(); }

  async list() {
    this.current = null;
    this.box.classList.remove("detail");
    this.map.clearTrip();
    this.back.hidden = true;
    this.title.textContent = "Your trips";
    this.sub.textContent = "";
    this.body.innerHTML = "";
    this.body.appendChild(el("p", "muted", "Loading…"));
    let trips = [];
    try { trips = (await this.api(`?mode=${this.mode()}`)).trips; } catch {
      this.body.innerHTML = ""; this.body.appendChild(el("p", "muted", "Couldn't load your trips. Check your connection.")); return;
    }
    this.body.innerHTML = "";
    if (!trips.length) {
      this.body.appendChild(el("p", "muted", "No trips yet. Every drive with Geo shows up here: the route, the jams, what Geo suggested and your notes."));
      return;
    }
    const jamTotal = trips.reduce((n, t) => n + (t.jam_minutes || 0), 0);
    this.sub.textContent = `${plural(trips.length, "trip")}, ${Math.round(jamTotal)} min in traffic`;
    const ul = el("ul", "tr-list");
    trips.forEach((t) => {
      const w = when(t.started);
      const b = el("button", "tr-item");
      b.dataset.id = t.id;
      const d = el("div", "tr-when"); d.append(el("b", "", w.day), el("span", "", w.time));
      const mid = el("div", "tr-mid");
      mid.append(el("div", "tr-route", route(t)));
      mid.append(el("div", "tr-meta", [`${Math.round(t.minutes)} min`, t.km ? `${t.km.toFixed(1)} km` : "",
        t.jam_minutes >= 1 ? `${Math.round(t.jam_minutes)} min stuck${t.worst_jam ? " at " + t.worst_jam : ""}` : "no jams"].filter(Boolean).join(", ")));
      const bar = el("div", "tr-bar"); const fill = el("span");
      fill.style.width = `${Math.min(100, (100 * (t.jam_minutes || 0)) / Math.max(1, t.minutes))}%`;
      bar.appendChild(fill); mid.appendChild(bar);
      b.append(d, mid);
      b.onclick = () => this.detail(t.id);
      const li = el("li"); li.appendChild(b); ul.appendChild(li);
    });
    this.body.appendChild(ul);
  }

  async detail(id) {
    let t;
    try { t = await this.api(`/${id}`); } catch { this.list(); return; }
    this.current = t;
    this.box.classList.add("detail");
    this.back.hidden = false;
    const w = when(t.started);
    this.title.textContent = route(t);
    this.sub.textContent = `${w.day}, ${w.time}`;
    this.body.innerHTML = "";
    const rc = t.recap || {};
    const ev = (k) => t.events.filter((e) => e.kind === k);

    const stats = el("div", "tr-stats");
    const stat = (v, l, bad) => { const s = el("div", bad ? "bad" : ""); s.append(el("b", "", v), el("span", "", l)); stats.appendChild(s); };
    stat(String(Math.round(t.minutes)), "min");
    stat(t.km ? t.km.toFixed(1) : "-", "km");
    stat(String(Math.round(t.jam_minutes || 0)), "min stuck", (t.jam_minutes || 0) >= 5);
    if (rc.usual_minutes) {
      const d = Math.round(t.minutes - rc.usual_minutes);
      stat(d > 0 ? `+${d}` : String(d), "vs usual", d >= 3);
    }
    this.body.appendChild(stats);
    if (t.recap_text) this.body.appendChild(el("p", "tr-recap", t.recap_text));

    const recs = ev("recommend");
    const pins = recs.filter((r) => r.lat != null).map((r) => ({ name: r.name, lat: r.lat, lng: r.lng, kind: r.type === "company" ? "company" : "food" }));
    if (recs.length) {
      this.body.appendChild(el("h3", "tr-h", "What Geo suggested"));
      const ul = el("ul", "tr-recs");
      const seen = new Set();
      recs.forEach((r) => {
        if (seen.has(r.name)) return; seen.add(r.name);
        const li = el("li");
        li.innerHTML = icon(r.type === "company" ? "building-2" : r.type === "place" ? "map-pin" : "utensils", 18);
        const txt = el("div", "tr-rec-txt"); txt.append(el("b", "", r.name), el("small", "", r.category || r.type || ""));
        li.appendChild(txt);
        if (r.lat != null) {
          const go = el("button", "chip", "Navigate");
          go.onclick = () => { this.close(); this.onNavigate({ name: r.name, lat: r.lat, lng: r.lng, area: "" }); };
          li.appendChild(go);
        }
        ul.appendChild(li);
      });
      this.body.appendChild(ul);
    }
    const notes = ev("note");
    if (notes.length) {
      this.body.appendChild(el("h3", "tr-h", "Your notes"));
      const ul = el("ul", "tr-notes");
      notes.forEach((n) => ul.appendChild(el("li", "", n.text)));
      this.body.appendChild(ul);
    }
    const extras = [];
    const quiz = ev("quiz").pop();
    if (quiz) extras.push(`Quiz: ${quiz.score} of ${quiz.total}`);
    const reports = ev("report").length;
    if (reports) extras.push(`${plural(reports, "hazard")} reported`);
    const alerts = ev("alert").length;
    if (alerts) extras.push(`${plural(alerts, "safety alert")}`);
    const rer = ev("reroute_yes").length;
    if (rer) extras.push("Took Geo's reroute");
    if (extras.length) this.body.appendChild(el("p", "tr-extras", extras.join(" · ")));

    const talk = t.events.filter((e) => e.kind === "you" || e.kind === "geo");
    if (talk.length) {
      const det = el("details", "tr-talk");
      det.appendChild(el("summary", "", `Conversation (${talk.length})`));
      const ol = el("ol", "history");
      talk.forEach((m) => ol.appendChild(el("li", m.kind, m.text)));
      det.appendChild(ol);
      this.body.appendChild(det);
    }
    const acts = el("div", "pc-actions");
    const share = el("button", "chip lead"); share.innerHTML = icon("share", 18) + "<span>Share card</span>";
    share.onclick = () => this.share(t);
    const del = el("button", "chip", "Delete trip");
    del.onclick = async () => {
      if (!confirm("Delete this trip?")) return;
      try { await this.api(`/${t.id}`, { method: "DELETE" }); } catch {}
      this.list();
    };
    acts.append(share, del);
    this.body.appendChild(acts);
    // fit the path into the map that's still visible between this panel and Geo's sheet
    const wide = window.innerWidth >= 760;
    const sheet = parseFloat(document.documentElement.style.getPropertyValue("--sheet-vis")) || 0;
    this.map.showTrip(t.path || [], pins, wide
      ? { top: 60, bottom: 60, left: 480, right: 540 }
      : { top: Math.round(this.box.getBoundingClientRect().bottom) + 24, bottom: Math.round(sheet) + 24, left: 30, right: 30 });
  }

  // a 1080x1350 commute card: route sketch with the jam in red, the numbers, Geo's line
  card(t) {
    const c = document.createElement("canvas");
    c.width = 1080; c.height = 1350;
    const g = c.getContext("2d");
    g.fillStyle = "#0A6B4B"; g.fillRect(0, 0, 1080, 1350);
    g.strokeStyle = "rgba(255,255,255,0.92)"; g.lineWidth = 10; g.strokeRect(40, 40, 1000, 1270);
    const font = (w, s) => `${w} ${s}px Mukta, system-ui, sans-serif`;
    g.fillStyle = "#fff";
    g.font = font(800, 64); g.fillText("Geo", 100, 150);
    g.font = font(500, 36); g.fillStyle = "#CFE7DC";
    const w = when(t.started);
    g.fillText(`${w.day}, ${w.time}`, 100, 205);
    g.fillStyle = "#fff"; g.font = font(700, 46);
    const r = route(t);
    g.fillText(r.length > 38 ? r.slice(0, 37) + "…" : r, 100, 280);
    // route sketch
    const p = (t.path || []).filter((x) => x[0] != null);
    if (p.length > 1) {
      const lats = p.map((x) => x[0]), lngs = p.map((x) => x[1]);
      const [a, b, cc, d] = [Math.min(...lats), Math.max(...lats), Math.min(...lngs), Math.max(...lngs)];
      const sc = Math.min(800 / Math.max(1e-6, d - cc), 460 / Math.max(1e-6, b - a));
      const ox = 140 + (800 - (d - cc) * sc) / 2, oy = 340 + (460 - (b - a) * sc) / 2;
      const xy = (q) => [ox + (q[1] - cc) * sc, oy + (b - q[0]) * sc];
      g.lineCap = "round"; g.lineJoin = "round"; g.lineWidth = 16;
      for (let i = 1; i < p.length; i++) {
        g.strokeStyle = p[i][3] ? "#FF5A4E" : "#F3F5F7";
        g.beginPath(); g.moveTo(...xy(p[i - 1])); g.lineTo(...xy(p[i])); g.stroke();
      }
      g.fillStyle = "#F5C518";
      [p[0], p[p.length - 1]].forEach((q) => { g.beginPath(); g.arc(...xy(q), 18, 0, 7); g.fill(); });
    }
    const big = (v, l, x) => {
      g.fillStyle = "#fff"; g.font = font(800, 120); g.fillText(v, x, 1000);
      g.font = font(500, 36); g.fillStyle = "#CFE7DC"; g.fillText(l, x, 1050);
    };
    big(String(Math.round(t.minutes)), "minutes", 100);
    big(String(Math.round(t.jam_minutes || 0)), t.worst_jam ? `stuck at ${t.worst_jam}` : "minutes stuck", 420);
    const quiz = (t.events || []).filter((e) => e.kind === "quiz").pop();
    if (quiz) big(`${quiz.score}/${quiz.total}`, "jam quiz", 820);
    g.fillStyle = "#fff"; g.font = font(600, 40);
    const line = (t.jam_minutes || 0) >= 2 ? "Stuck in traffic. Geo kept me company." : "A smooth one, with Geo along for the ride.";
    g.fillText(line, 100, 1180);
    g.font = font(500, 30); g.fillStyle = "#CFE7DC"; g.fillText("Geo: a co-passenger for Indian roads", 100, 1250);
    return c;
  }

  async share(t) {
    const c = this.card(t);
    const blob = await new Promise((res) => c.toBlob(res, "image/png"));
    const file = new File([blob], "geo-trip.png", { type: "image/png" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      try { await navigator.share({ files: [file], title: "My drive with Geo" }); return; } catch (e) { if (e.name === "AbortError") return; }
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "geo-trip.png"; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
}
