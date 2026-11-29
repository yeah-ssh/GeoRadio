import { RadioAudio } from "./audio.js";
import { Mic } from "./mic.js";

const $ = (id) => document.getElementById(id);
const audio = new RadioAudio();
const mic = new Mic();
const S = {
  ws: null, features: {}, lang: localStorage.lang || "en", userId: localStorage.uid || crypto.randomUUID(),
  mode: "replay", started: false, route: null, cum: [], mult: 5, paused: false,
  replay: { m: 0, waiting: true, timer: null }, pos: null, speed: 0, heading: 0, pendingReply: false,
};
localStorage.uid = S.userId;
$("lang").value = S.lang;

// ------------------------------------------------------------------ map
const map = L.map("map", { zoomControl: false, attributionControl: true }).setView([12.9177, 77.6233], 14);
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19, attribution: "© OpenStreetMap contributors" }).addTo(map);
const rider = L.marker([12.9177, 77.6233], { icon: L.divIcon({ className: "", html: '<div class="rider"></div>', iconSize: [18, 18] }) }).addTo(map);
const layers = { main: null, jams: L.layerGroup().addTo(map), alt: null, pois: L.layerGroup().addTo(map) };

function hav(a, b) {
  const R = 6371000, r = Math.PI / 180;
  const dp = (b[0] - a[0]) * r, dl = (b[1] - a[1]) * r;
  const h = Math.sin(dp / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(dl / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
function bearing(a, b) {
  const r = Math.PI / 180, y = Math.sin((b[1] - a[1]) * r) * Math.cos(b[0] * r);
  const x = Math.cos(a[0] * r) * Math.sin(b[0] * r) - Math.sin(a[0] * r) * Math.cos(b[0] * r) * Math.cos((b[1] - a[1]) * r);
  return (Math.atan2(y, x) / r + 360) % 360;
}
const cumulative = (pts) => pts.reduce((acc, p, i) => (acc.push(i ? acc[i - 1] + hav(pts[i - 1], p) : 0), acc), []);
function pointAt(pts, cum, m) {
  if (m <= 0) return pts[0];
  for (let i = 1; i < pts.length; i++) if (cum[i] >= m) {
    const t = (m - cum[i - 1]) / Math.max(cum[i] - cum[i - 1], 1e-6), a = pts[i - 1], b = pts[i];
    return [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])];
  }
  return pts[pts.length - 1];
}
function slice(pts, cum, a, b) {
  const out = [pointAt(pts, cum, a)];
  for (let i = 0; i < pts.length; i++) if (cum[i] > a && cum[i] < b) out.push(pts[i]);
  out.push(pointAt(pts, cum, b));
  return out;
}
function nearestM(pts, cum, p) {
  let best = 0, bd = Infinity;
  pts.forEach((q, i) => { const d = hav(p, q); if (d < bd) { bd = d; best = i; } });
  return cum[best];
}

function drawRoute(msg) {
  const r = msg.main;
  S.route = r; S.cum = cumulative(r.points);
  if (layers.main) layers.main.remove();
  if (layers.alt) { layers.alt.remove(); layers.alt = null; }
  layers.jams.clearLayers();
  layers.main = L.polyline(r.points, { color: "#59a6ff", weight: 6, opacity: .85 }).addTo(map);
  r.jams.forEach(([a, b, kmh]) => L.polyline(slice(r.points, S.cum, a, b),
    { color: kmh < 8 ? "#ff5a52" : "#ffb547", weight: 8, opacity: .95 }).addTo(layers.jams));
  if (msg.alt) layers.alt = L.polyline(msg.alt.points, { color: "#3ddc97", weight: 5, opacity: .8, dashArray: "8 8" }).addTo(map);
  if (S.pos) S.replay.m = nearestM(r.points, S.cum, S.pos);
  if (!msg.rerouted) map.fitBounds(layers.main.getBounds(), { padding: [40, 40] });
  if (msg.rerouted) { toast("Route switched: green route is now active"); $("jamcard").classList.add("hidden"); }
}

// ------------------------------------------------------------------ socket
function connectWS() {
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  S.ws = ws;
  ws.onopen = () => send({ type: "hello", user_id: S.userId, lang: S.lang });
  ws.onmessage = (e) => onMessage(JSON.parse(e.data));
  ws.onclose = () => { toast("Reconnecting…"); setTimeout(connectWS, 1500); };
}
const send = (m) => S.ws && S.ws.readyState === 1 && S.ws.send(JSON.stringify(m));

async function onMessage(m) {
  switch (m.type) {
    case "hello":
      S.features = m.features; renderChips();
      mic.setMode(m.features.sarvam_voice);
      if (m.demo) { S.pos = m.demo.start; rider.setLatLng(S.pos); }
      if (S.started) send({ type: "start_ride", lat: S.pos?.[0], lng: S.pos?.[1] }); // reconnect
      break;
    case "route": drawRoute(m); break;
    case "say": await onSay(m); break;
    case "stop_say": audio.stopSay(m.id); break;
    case "music":
      if (m.action === "play") audio.playMusic(m.mood);
      else if (m.action === "mood") audio.setMood(m.mood);
      else if (m.action === "next") audio.newTrack();
      $("eq").classList.add("playing");
      break;
    case "volume": audio.setVolume(audio.volume + m.delta); break;
    case "transcript": log(m.who, m.text, m.kind); break;
    case "poi":
      layers.pois.clearLayers();
      L.marker([m.place.lat, m.place.lng], { icon: L.divIcon({ className: "", html: '<div class="poi-pin">📍</div>', iconSize: [22, 22] }) })
        .bindTooltip(m.place.name).addTo(layers.pois);
      break;
    case "stt_unavailable":
      mic.setMode(false); toast("Sarvam STT unavailable, switched to browser speech recognition"); break;
    case "ride_end": S.replay.paused = true; break;
    case "locality": $("freq-loc").textContent = m.name; break;
  }
}

async function onSay(m) {
  caption("radio", m.text, m.kind);
  $("eq").classList.add("ducked");
  if (m.kind === "traffic") showJam(m.text);
  const res = await audio.say(m);
  $("eq").classList.remove("ducked");
  send({ type: "say_done", id: m.id, completed: res.completed });
  if (m.kind === "greeting" && S.replay.waiting) { S.replay.waiting = false; }
  if (res.completed && m.expect_reply) listen({ auto: true, noSpeechMs: 6000 });
}

// ------------------------------------------------------------------ ride (replay / GPS)
function startReplay() {
  S.replay.timer = setInterval(() => {
    if (!S.route || S.replay.waiting || S.paused || S.replay.paused) return;
    const r = S.route;
    const jam = r.jams.find(([a, b]) => S.replay.m >= a && S.replay.m < b);
    const kmh = jam ? jam[2] : 28;
    S.replay.m = Math.min(r.length_m, S.replay.m + (kmh / 3.6) * S.mult * 0.5);
    const p = pointAt(r.points, S.cum, S.replay.m), ahead = pointAt(r.points, S.cum, S.replay.m + 20);
    updatePos(p, kmh, bearing(p, ahead));
  }, 500);
}

function startGPS() {
  if (!navigator.geolocation) return toast("No GPS available in this browser");
  let last = 0;
  navigator.geolocation.watchPosition((g) => {
    const p = [g.coords.latitude, g.coords.longitude];
    const kmh = g.coords.speed != null ? g.coords.speed * 3.6 : (S.pos ? hav(S.pos, p) / Math.max((Date.now() - last) / 1000, 1) * 3.6 : 0);
    last = Date.now();
    updatePos(p, kmh, g.coords.heading ?? (S.pos ? bearing(S.pos, p) : 0));
  }, () => toast("Location permission needed"), { enableHighAccuracy: true, maximumAge: 1000 });
}

let lastSent = 0;
function updatePos(p, kmh, heading) {
  S.pos = p; S.speed = kmh; S.heading = heading;
  rider.setLatLng(p);
  if (!map.getBounds().pad(-0.25).contains(p)) map.panTo(p);
  $("spd-v").innerHTML = `${Math.round(kmh)}<small> km/h</small>`;
  if (S.route) {
    const left = Math.max(0, S.route.length_m - nearestM(S.route.points, S.cum, p));
    $("left-v").textContent = left > 950 ? `${(left / 1000).toFixed(1)} km` : `${Math.round(left)} m`;
    const jam = S.route.jams.find(([a, b]) => nearestM(S.route.points, S.cum, p) < b);
    if (!jam) $("jamcard").classList.add("hidden");
  }
  if (Date.now() - lastSent > 900) {
    lastSent = Date.now();
    send({ type: "location", lat: p[0], lng: p[1], speed_kmh: kmh, heading });
  }
}

// ------------------------------------------------------------------ talk
async function listen(opts = {}) {
  if (mic.listening) { mic.stop(); return; }
  if (mic.mode === "none") { toast("No speech input in this browser. Type below instead."); $("typed").focus(); return; }
  audio.stopSay();
  audio.duck(true);
  audio.beep(880);
  $("talk").classList.add("listening"); $("talk-l").textContent = "LISTENING";
  let res = null;
  try {
    res = await mic.listen({ lang: S.lang, auto: opts.auto !== false, noSpeechMs: opts.noSpeechMs || 5000,
      onLevel: (rms) => { $("ring").style.transform = `scale(${1 + Math.min(rms * 8, 0.35)})`; } });
  } catch (e) { toast("Microphone blocked: " + e.message); }
  $("talk").classList.remove("listening"); $("talk-l").textContent = "HOLD TO TALK"; $("ring").style.transform = "";
  audio.beep(660);
  audio.duck(false);
  if (!res) return;
  if (res.wav) { send({ type: "utterance_audio", audio: res.wav }); caption("you", "…"); }
  else if (res.text) send({ type: "utterance_text", text: res.text, lang: res.lang });
}

let pressAt = 0;
$("talk").addEventListener("pointerdown", (e) => { e.preventDefault(); pressAt = Date.now(); listen({ auto: true }); });
$("talk").addEventListener("pointerup", () => { if (Date.now() - pressAt > 450 && mic.listening) mic.stop(); }); // hold = push-to-talk, tap = auto end
document.addEventListener("keydown", (e) => { if (e.code === "Space" && document.activeElement.tagName !== "INPUT" && !e.repeat) { e.preventDefault(); pressAt = Date.now(); listen({ auto: true }); } });
document.addEventListener("keyup", (e) => { if (e.code === "Space" && document.activeElement.tagName !== "INPUT" && Date.now() - pressAt > 450 && mic.listening) mic.stop(); });
$("skip").onclick = () => send({ type: "skip" });
$("lang").onchange = (e) => { S.lang = localStorage.lang = e.target.value; send({ type: "set_lang", lang: S.lang }); };
$("typebox").onsubmit = (e) => {
  e.preventDefault();
  const v = $("typed").value.trim(); if (!v) return;
  send({ type: "utterance_text", text: v, lang: S.lang }); $("typed").value = "";
};
document.querySelectorAll(".sim [data-x]").forEach((b) => b.onclick = () => {
  S.mult = +b.dataset.x; document.querySelectorAll(".sim [data-x]").forEach((x) => x.classList.toggle("on", x === b));
});
$("pause").onclick = () => { S.paused = !S.paused; $("pause").textContent = S.paused ? "▶" : "⏸"; };

function setupMediaSession() {
  if (!("mediaSession" in navigator)) return;
  navigator.mediaSession.metadata = new MediaMetadata({ title: "GeoRadio", artist: "Live · location-aware" });
  const talk = () => { audio.el && audio.el.play(); listen({ auto: true }); };
  ["play", "pause"].forEach((a) => { try { navigator.mediaSession.setActionHandler(a, talk); } catch {} });
  try { navigator.mediaSession.setActionHandler("nexttrack", () => send({ type: "skip" })); } catch {}
}

// ------------------------------------------------------------------ start ("helmet connected")
$("connect").onclick = async () => {
  S.mode = document.querySelector('input[name="mode"]:checked').value;
  const headset = $("headset").checked;
  await audio.unlock({ mediaElement: headset });
  if (headset) setupMediaSession();
  audio.onTrack = ({ name, mood }) => { $("np-title").textContent = name; $("np-mood").textContent = mood; };
  $("start").classList.add("hidden");
  $("onair").classList.add("live");
  S.started = true;
  if (S.mode === "gps") { S.replay.waiting = false; $("sim").classList.add("hidden"); startGPS(); }
  else startReplay();
  audio.beep(520, 0.12); setTimeout(() => audio.beep(780, 0.12), 140);
  setTimeout(() => { S.replay.waiting = false; }, 12000); // never block the replay on a missed greeting
  send({ type: "start_ride", lat: S.pos?.[0], lng: S.pos?.[1] });
  setInterval(updateEta, 2000);
};

function updateEta() {
  if (!S.route || !S.pos) return;
  const m = nearestM(S.route.points, S.cum, S.pos);
  let t = 0, cur = m; const free = (S.route.length_m - S.route.jams.reduce((n, [a, b]) => n + b - a, 0)) /
    Math.max(S.route.travel_s - S.route.jams.reduce((n, [a, b, k]) => n + (b - a) / (k / 3.6), 0), 1);
  for (const [a, b, k] of S.route.jams) { if (b <= cur) continue; if (a > cur) { t += (a - cur) / free; cur = a; } t += (b - cur) / (k / 3.6); cur = b; }
  t += Math.max(0, S.route.length_m - cur) / free;
  $("eta-v").textContent = `${Math.max(1, Math.round(t / 60))} min`;
}

// ------------------------------------------------------------------ ui bits
function caption(who, text, kind) {
  const c = $("caption");
  c.className = "caption " + (who === "you" ? "you" : kind === "traffic" || kind === "turn" ? "traffic" : "");
  $("cap-who").textContent = who === "you" ? "YOU" : ({ traffic: "TRAFFIC ALERT", turn: "TURN", news: "LOCAL NEWS", poi: "NEARBY", event: "EVENTS" }[kind] || "ON AIR");
  $("cap-text").textContent = text;
}
function showJam(text) { $("jam-text").textContent = text.split(/[.।]/).slice(0, 2).join(". "); $("jamcard").classList.remove("hidden"); }
function log(who, text, kind = "") {
  if (who === "you") caption("you", text);
  const d = document.createElement("div");
  d.className = `msg ${who} ${kind || ""}`;
  d.innerHTML = `<span class="w">${who === "you" ? "YOU" : (kind || "radio").toUpperCase()}</span>`;
  d.appendChild(document.createTextNode(text));
  $("log").appendChild(d); $("log").scrollTop = 1e9;
}
function renderChips() {
  const f = S.features;
  $("chips").innerHTML = [
    [f.demo_mode ? "Demo ride" : "Live", true],
    [f.sarvam_voice ? "Sarvam voice" : "Browser voice", f.sarvam_voice],
    [f.llm ? "Sarvam LLM" : "Rule brain", f.llm],
    [f.demo_mode ? "Scripted traffic" : f.live_traffic ? "TomTom live traffic" : "No traffic key", f.live_traffic || f.demo_mode],
  ].map(([t, on]) => `<span class="chip ${on ? "on" : ""}">${t}</span>`).join("");
  if (!f.demo_mode) { document.querySelector('input[value="gps"]').checked = true; }
}
let toastT;
function toast(t) { const el = $("toast"); el.textContent = t; el.classList.remove("hidden"); clearTimeout(toastT); toastT = setTimeout(() => el.classList.add("hidden"), 3500); }

// locality on the "frequency" display
setInterval(async () => {
  if (!S.pos) return;
  $("freq-num").textContent = (88 + ((S.pos[0] * 1000 + S.pos[1] * 1000) % 20)).toFixed(1);
}, 5000);

window.speechSynthesis && speechSynthesis.getVoices();
connectWS();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
