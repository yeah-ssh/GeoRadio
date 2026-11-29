// Geo web client: real map + live GPS + "Hey Geo" + Geo's voice. Two tabs:
//   Drive: your real location (watchPosition), real destinations, TomTom live traffic.
//   Demo:  the same app on a simulated GPS drive through Silk Board's rush-hour jam.
import { GeoMap, cumulative, pointAt, bearing } from "./map.js";
import { Mic } from "./mic.js";
import { Speaker } from "./speaker.js";
import { WakeListener } from "./voice.js";

const $ = (id) => document.getElementById(id);
const S = {
  mode: "drive", lang: localStorage.getItem("geo.lang") || "en", features: {}, ws: null, started: false,
  pos: null, fix: null, lastSent: 0, readySent: false, route: null, cum: null, navOn: false,
  speaking: false, capturing: false, lastHeadingPos: null, heading: null, watchId: null, wakeLock: null,
  sim: { on: false, paused: false, x: 6, m: 0, timer: null },
};
const user = localStorage.getItem("geo.user") || (crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2));
localStorage.setItem("geo.user", user);
$("lang").value = S.lang;

const map = new GeoMap($("map"), {
  trafficTiles: true,
  onUserPan: () => { $("btnCenter").hidden = false; },
});
const speaker = new Speaker();
const mic = new Mic();
const wake = new WakeListener({
  onWake: () => capture({ reply: false }),
  onCommand: (text, lang) => { speaker.earcon("done"); sendText(text, lang); setTimeout(() => resumeWake(), 600); },
  onState: (st) => { if (!S.capturing && !S.speaking) setGeo(st === "denied" ? "idle" : "waiting"); },
});

// ------------------------------------------------------------------ UI state
const STATUS = {
  idle: () => (wake.supported ? "Tap the orb to talk" : "Tap the orb to talk"),
  waiting: () => "Say “Hey Geo”",
  listening: () => "Listening…",
  thinking: () => "Thinking…",
  speaking: () => "Geo",
};
function setGeo(state) {
  document.body.dataset.geo = state;
  $("status").textContent = STATUS[state] ? STATUS[state]() : "Geo";
}
const fmtDist = (m) => (m >= 1000 ? `${(m / 1000).toFixed(m >= 10000 ? 0 : 1)} km` : `${m < 100 ? Math.max(10, Math.round(m / 10) * 10) : Math.round(m / 50) * 50} m`);

const ARROW_ROT = { TURN_LEFT: -90, TURN_RIGHT: 90, KEEP_LEFT: -40, KEEP_RIGHT: 40, BEAR_LEFT: -40, BEAR_RIGHT: 40,
  SHARP_LEFT: -135, SHARP_RIGHT: 135, MOTORWAY_EXIT_LEFT: -40, MOTORWAY_EXIT_RIGHT: 40 };
function arrowSvg(man = "STRAIGHT") {
  if (man.startsWith("ARRIVE")) return '<svg viewBox="0 0 24 24"><path d="M6 21V4m0 0h11l-2.5 4L17 12H6" fill="none" stroke="#fff" stroke-width="2.2" stroke-linejoin="round"/></svg>';
  if (man.includes("UTURN")) return '<svg viewBox="0 0 24 24"><path d="M8 21V9a5 5 0 0110 0v4m0 0l-3-3m3 3l3-3" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  if (man.startsWith("ROUNDABOUT")) return '<svg viewBox="0 0 24 24"><circle cx="12" cy="10" r="4.5" fill="none" stroke="#fff" stroke-width="2.2"/><path d="M12 21v-6.5M15.5 6.8L19 3.5m0 0h-4m4 0v4" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/></svg>';
  const rot = ARROW_ROT[man] || 0;
  return `<svg viewBox="0 0 24 24"><g transform="rotate(${rot} 12 12)"><path d="M12 20V5m0 0l-6 6m6-6l6 6" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></g></svg>`;
}

function setNav(on) {
  S.navOn = on;
  $("searchForm").hidden = on;
  $("banner").hidden = !on;
  $("trip").hidden = !on;
  $("btnOverview").hidden = !on;
  map.navigating = on;
}

const CHIP_SETS = {
  reroute: [["Yes, switch", "yes", true], ["Stay on this route", "no"]],
  "followup:companies": [["Tell me more", "tell me more", true], ["Another company", "another company"], ["Food instead", "food"], ["No thanks", "no thanks"]],
  "followup:food": [["Remind me", "yes remind me", true], ["Another place", "another one"], ["Companies instead", "companies"], ["No thanks", "no thanks"]],
  "followup:news": [["More news", "more news", true], ["Companies", "companies"], ["Food", "food"], ["No thanks", "no thanks"]],
};
const TOPIC_LABEL = { companies: "🏢 Companies", food: "🍽 Food", news: "📰 Local news" };
function setChips(msg) {
  const box = $("chips");
  box.innerHTML = "";
  if (!msg || !msg.asks) return;
  let set = CHIP_SETS[msg.asks === "followup" ? `followup:${msg.topic}` : msg.asks];
  if (msg.asks === "topic_choice") set = [...(msg.options || ["companies", "food", "news"]).map((o, i) => [TOPIC_LABEL[o] || o, o, i === 0]), ["Not now", "no thanks"]];
  if (msg.asks === "destination") set = [["🏢 Office", "office"], ["🏠 Home", "home"]].filter(() => S.mode === "demo");
  (set || []).forEach(([label, text, primary]) => {
    const b = document.createElement("button");
    b.className = "chip" + (primary ? " primary" : "");
    b.textContent = label;
    b.onclick = () => { mic.cancel(); sendText(text, "en"); box.innerHTML = ""; };
    box.appendChild(b);
  });
}

// ------------------------------------------------------------------ socket
function connect() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  S.ws = ws;
  ws.onopen = () => {
    send({ type: "hello", user_id: user, lang: S.lang, mode: S.mode });
    if (S.fix) send({ type: "location", ...S.fix });
  };
  ws.onmessage = (e) => onMessage(JSON.parse(e.data));
  ws.onclose = () => { setTimeout(connect, 1500); };
}
function send(m) { if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify(m)); }
function sendText(text, lang) {
  if (!text || !text.trim()) return;
  $("youLine").textContent = text;
  send({ type: "utterance_text", text, lang: lang || S.lang });
  setGeo("thinking");
}

async function onMessage(m) {
  switch (m.type) {
    case "hello":
      S.features = m.features;
      mic.setMode(m.features.sarvam_voice);
      map.setTraffic(m.features.live_traffic && $("btnTraffic").classList.contains("on"));
      $("btnTraffic").hidden = !m.features.live_traffic;
      if (m.mode === "demo" && S.started && S.mode === "demo") startDemo(m.demo);
      if (m.mode === "drive" && S.started && S.fix && !S.readySent) { S.readySent = true; send({ type: "ready" }); }
      break;
    case "route":
      if (!m.main) { S.route = null; map.setRoute(null); setNav(false); break; }
      const firstRoute = !S.navOn;
      S.route = m.main; S.cum = cumulative(m.main.points);
      await map.setRoute(m.main, m.alt, m.dest);
      setNav(true);
      if (S.sim.on) S.sim.m = nearestOffset(S.route.points, S.cum, S.pos);
      if (firstRoute) { map.overview(m.main); setTimeout(() => map.recenter(), 3500); }
      break;
    case "nav": updateNav(m); break;
    case "say": await onSay(m); break;
    case "stop_say": speaker.stop(m.id); break;
    case "transcript": if (m.who === "you") $("youLine").textContent = m.text; break;
    case "thinking": if (!S.speaking) setGeo("thinking"); break;
    case "poi": map.addPoi(m.place); break;
    case "locality": $("where").textContent = [m.road, m.name].filter(Boolean).join(" · "); break;
    case "arrived":
      setTimeout(() => { setNav(false); map.setRoute(null); }, 6000);
      if (S.sim.on) stopSim();
      break;
    case "stt_unavailable": mic.setMode(false); break;
  }
}

function updateNav(n) {
  const nx = n.next;
  $("bArrow").innerHTML = arrowSvg(nx ? nx.maneuver : "STRAIGHT");
  $("bDist").textContent = nx ? fmtDist(nx.dist_m) : fmtDist(n.remaining_m);
  $("bStreet").textContent = nx ? (nx.street || nx.message || "Continue") : (n.street || n.dest || "");
  $("tEta").textContent = n.eta_min;
  $("tArrive").textContent = n.arrive_at;
  $("tKm").textContent = (n.remaining_m / 1000).toFixed(1);
  $("tDelay").textContent = n.delay_min;
  $("tDelayBox").classList.toggle("bad", n.delay_min >= 5);
}

// ------------------------------------------------------------------ Geo speaking / listening
async function onSay(m) {
  wake.pause();
  mic.cancel();
  S.speaking = true;
  setGeo("speaking");
  $("geoLine").textContent = m.text;
  setChips(m);
  const res = await speaker.say(m);
  S.speaking = false;
  send({ type: "say_done", id: m.id, completed: res.completed });
  if (m.expect_reply && res.completed) capture({ reply: true });
  else if (!S.capturing) resumeWake();
}

function resumeWake() {
  if (S.speaking || S.capturing) return;
  setGeo(wake.supported && wake.enabled ? "waiting" : "idle");
  wake.resume();
}

// Record one utterance: after "Hey Geo", after Geo asks a question (no wake word needed), or on orb tap.
async function capture({ reply }) {
  if (S.capturing) return;
  S.capturing = true;
  wake.pause();
  speaker.earcon("listen");
  setGeo("listening");
  await new Promise((r) => setTimeout(r, 180)); // don't record our own earcon
  let res = null;
  try {
    res = await mic.listen({ lang: S.lang, auto: true, maxMs: 9000, noSpeechMs: reply ? 6500 : 5000 });
  } catch (e) {
    console.warn("mic", e);
  }
  mic.release();
  S.capturing = false;
  if (res && res.wav) { setGeo("thinking"); send({ type: "utterance_audio", audio: res.wav, lang: S.lang }); }
  else if (res && res.text) sendText(res.text, res.lang);
  else { resumeWake(); return; }
  setTimeout(() => { if (!S.speaking && !S.capturing) resumeWake(); }, 9000);
}

$("orb").onclick = () => {
  speaker.unlock();
  if (S.speaking) { speaker.stop(); send({ type: "barge_in" }); S.speaking = false; capture({ reply: false }); return; }
  if (S.capturing) { mic.stop(); return; }
  capture({ reply: false });
};

// ------------------------------------------------------------------ live GPS (Drive)
function onFix(p) {
  const c = p.coords;
  const pos = [c.latitude, c.longitude];
  let heading = c.heading != null && !Number.isNaN(c.heading) && (c.speed || 0) > 1 ? c.heading : null;
  if (heading == null && S.lastHeadingPos) {
    const moved = Math.hypot((pos[0] - S.lastHeadingPos[0]) * 111000, (pos[1] - S.lastHeadingPos[1]) * 108000);
    if (moved > 8) { heading = bearing(S.lastHeadingPos, pos); S.lastHeadingPos = pos; }
  } else if (!S.lastHeadingPos) S.lastHeadingPos = pos;
  if (heading != null) S.heading = heading;
  const kmh = c.speed != null && c.speed >= 0 ? c.speed * 3.6 : 0;
  pushLocation(pos, S.heading, kmh, c.accuracy);
}

function pushLocation(pos, heading, kmh, accuracy = 10) {
  if (!S.pos && /GPS|Finding|denied/.test($("where").textContent)) $("where").textContent = "";
  S.pos = pos;
  S.fix = { lat: pos[0], lng: pos[1], heading, speed_kmh: Math.round(kmh * 10) / 10, accuracy };
  map.setPosition(pos[0], pos[1], heading, kmh);
  const now = performance.now();
  if (now - S.lastSent > (S.sim.on ? 240 : 900)) { S.lastSent = now; send({ type: "location", ...S.fix }); }
  if (S.mode === "drive" && S.started && !S.readySent && S.features.default_mode !== undefined) {
    S.readySent = true; send({ type: "ready" });
  }
}

function startGps() {
  if (!navigator.geolocation || S.watchId != null) return;
  S.watchId = navigator.geolocation.watchPosition(onFix, (e) => {
    if (!S.pos || e.code === 1) $("where").textContent = e.code === 1 ? "Location permission denied" : "Waiting for GPS…";
  }, { enableHighAccuracy: true, maximumAge: 1000, timeout: 20000 });
}
function stopGps() { if (S.watchId != null) navigator.geolocation.clearWatch(S.watchId); S.watchId = null; }

async function keepAwake() {
  try { if ("wakeLock" in navigator && !S.wakeLock) { S.wakeLock = await navigator.wakeLock.request("screen"); S.wakeLock.onrelease = () => { S.wakeLock = null; }; } } catch {}
}
document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && S.started) { keepAwake(); resumeWake(); } });

// ------------------------------------------------------------------ simulated GPS (Demo)
function nearestOffset(pts, cum, pos) {
  if (!pos) return 0;
  let best = 0, bd = Infinity;
  pts.forEach((p, i) => { const d = (p[0] - pos[0]) ** 2 + (p[1] - pos[1]) ** 2; if (d < bd) { bd = d; best = i; } });
  return cum[best];
}
function startDemo(demo) {
  stopSim();
  map.clearPois();
  S.sim = { ...S.sim, on: true, paused: false, m: 0 };
  S.route = null;
  const start = demo ? demo.start : [12.9166, 77.6101];
  pushLocation(start, 90, 0);
  send({ type: "start_demo", start });
  $("demoPlay").textContent = "❚❚";
  let last = performance.now();
  S.sim.timer = setInterval(() => {
    const now = performance.now(), dt = (now - last) / 1000; last = now;
    const r = S.route;
    if (!r || S.sim.paused) return;
    const jam = r.jams.find(([a, b]) => S.sim.m >= a && S.sim.m < b);
    const kmh = jam ? Math.max(jam[2], 2.5) : 26;
    S.sim.m = Math.min(r.length_m, S.sim.m + (kmh / 3.6) * S.sim.x * dt);
    const p = pointAt(r.points, S.cum, S.sim.m), ahead = pointAt(r.points, S.cum, S.sim.m + 15);
    pushLocation(p, bearing(p, ahead), kmh);
    if (S.sim.m >= r.length_m) stopSim();
  }, 120);
}
function stopSim() { clearInterval(S.sim.timer); S.sim.on = false; }

$("demoPlay").onclick = () => { S.sim.paused = !S.sim.paused; $("demoPlay").textContent = S.sim.paused ? "▶" : "❚❚"; };
$("demoRestart").onclick = () => { speaker.stop(); send({ type: "hello", user_id: user, lang: S.lang, mode: "demo" }); };
document.querySelectorAll(".speed").forEach((b) => b.onclick = () => {
  document.querySelectorAll(".speed").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); S.sim.x = Number(b.dataset.x);
});

// ------------------------------------------------------------------ tabs, start, controls
function setMode(mode) {
  S.mode = mode;
  $("tabDrive").classList.toggle("active", mode === "drive");
  $("tabDemo").classList.toggle("active", mode === "demo");
  $("demoCtl").hidden = mode !== "demo";
  speaker.stop(); mic.cancel(); setChips(null);
  map.setRoute(null); setNav(false); map.clearPois();
  S.readySent = false; S.fix = null; S.pos = null; map.pos = null;
  $("where").textContent = mode === "demo" ? "Simulated GPS · BTM Layout" : "Finding you…";
  if (mode === "demo") { stopGps(); }
  else { stopSim(); startGps(); }
  $("geoLine").textContent = mode === "demo"
    ? "Demo: a real Bengaluru rush-hour drive from BTM Layout through Silk Board, on a simulated GPS. Talk to Geo like you would in the car."
    : "Hi, I'm Geo. Tell me where we're going, or just say “Hey Geo”.";
  $("youLine").textContent = "";
  send({ type: "hello", user_id: user, lang: S.lang, mode });
}

async function begin(mode) {
  speaker.unlock();
  $("start").hidden = true;
  S.started = true;
  keepAwake();
  // ask for the mic once up front so later captures are instant
  try { const st = await navigator.mediaDevices.getUserMedia({ audio: true }); st.getTracks().forEach((t) => t.stop()); } catch {}
  if (wake.supported) wake.start(S.lang);
  setGeo(wake.supported ? "waiting" : "idle");
  setMode(mode);
}
$("btnStart").onclick = () => begin("drive");
$("btnDemo").onclick = () => begin("demo");
$("tabDrive").onclick = () => S.started ? setMode("drive") : begin("drive");
$("tabDemo").onclick = () => S.started ? setMode("demo") : begin("demo");
$("lang").onchange = (e) => {
  S.lang = e.target.value; localStorage.setItem("geo.lang", S.lang);
  send({ type: "set_lang", lang: S.lang }); wake.setLang(S.lang);
};
$("btnTraffic").onclick = () => { const on = !$("btnTraffic").classList.contains("on"); $("btnTraffic").classList.toggle("on", on); map.setTraffic(on); };
$("btnCenter").onclick = () => { map.recenter(); $("btnCenter").hidden = true; };
$("btnOverview").onclick = () => { if (S.route) { map.overview(S.route); $("btnCenter").hidden = false; } };
$("btnStop").onclick = () => send({ type: "stop_nav" });
$("askForm").onsubmit = (e) => { e.preventDefault(); speaker.unlock(); sendText($("askInput").value); $("askInput").value = ""; };

// destination search box (typing is for passengers / before you drive)
let searchTimer = null;
$("searchInput").oninput = () => {
  clearTimeout(searchTimer);
  const q = $("searchInput").value.trim();
  if (q.length < 3) { $("results").hidden = true; return; }
  searchTimer = setTimeout(async () => {
    const qs = new URLSearchParams({ q, ...(S.pos ? { lat: S.pos[0], lng: S.pos[1] } : {}) });
    const { results } = await (await fetch(`/api/search?${qs}`)).json();
    const ul = $("results");
    ul.innerHTML = "";
    results.forEach((r) => {
      const li = document.createElement("li");
      li.innerHTML = "<div></div><small></small>";
      li.firstChild.textContent = r.name;
      li.lastChild.textContent = [r.area || r.address, r.distance_m != null ? fmtDist(r.distance_m) : ""].filter(Boolean).join(" · ");
      li.onclick = () => { speaker.unlock(); send({ type: "navigate", place: r }); ul.hidden = true; $("searchInput").value = ""; $("searchInput").blur(); };
      ul.appendChild(li);
    });
    ul.hidden = !results.length;
  }, 350);
};
$("searchForm").onsubmit = (e) => {
  e.preventDefault();
  const q = $("searchInput").value.trim();
  if (q) { speaker.unlock(); send({ type: "navigate", query: q }); $("results").hidden = true; $("searchInput").value = ""; $("searchInput").blur(); }
};

connect();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
window.geo = { S, map }; // handy for debugging from the console
