// Geo web client: real map + live GPS + "Hey Geo" + Geo's voice. Two tabs:
//   Drive: your real location (watchPosition), real destinations, TomTom live traffic.
//   Demo:  the same app on a simulated GPS drive through Silk Board's rush-hour jam.
// Built to survive real phones: reconnects without losing the trip, permission checks with fixes,
// timeouts on every voice state, GPS smoothing and a watchdog.
import { GeoMap, cumulative, pointAt, bearing, project, isNight } from "./map.js";
import { Mic } from "./mic.js";
import { Speaker } from "./speaker.js";
import { WakeListener } from "./voice.js";
import { Net } from "./net.js";
import { Ribbon } from "./ribbon.js";
import { icon, hydrateIcons } from "./icons.js";
import { Trips } from "./trips.js";

hydrateIcons();
if (isNight()) document.body.classList.add("night"); // the map goes dark after sunset: so does Geo
const $ = (id) => document.getElementById(id);
const store = {
  get: (k, d) => { try { const v = localStorage.getItem("geo." + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => { try { localStorage.setItem("geo." + k, JSON.stringify(v)); } catch {} },
};
const prefs = Object.assign({ lang: "en", chattiness: "normal", voice: true, wake: true, traffic: true }, store.get("prefs", {}));
const S = {
  mode: "drive", features: null, started: false,
  pos: null, fix: null, lastFixAt: 0, lastSent: 0, readySent: false, heading: null, lastHeadingPos: null,
  route: null, cum: null, alts: [], dest: null, nav: null, navOn: false,
  speaking: false, capturing: false, geo: "idle", saved: {}, recent: [], hist: [],
  watchId: null, wakeLock: null, wakeTest: null, hiddenWhileNav: false, wasOffline: false,
  sim: { on: false, paused: false, x: 6, jamX: 4, m: 0, timer: null },
  limit: null, lastTrip: null,
};
let user = store.get("user", null);
if (!user) { user = crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2); store.set("user", user); }

// ------------------------------------------------------------------ modules
const map = new GeoMap($("map"), {
  trafficTiles: prefs.traffic,
  onUserPan: () => { $("btnCenter").hidden = false; },
  onPickRoute: (idx) => chooseRoute(idx),
  onLongPress: (ll) => droppedPin(ll.lat, ll.lng),
});
const trips = new Trips({
  user, map, mode: () => S.mode,
  onNavigate: (place) => net.send({ type: "navigate", place }),
  onOpen: () => { closePlace(); $("preview").hidden = true; setSnap("peek"); },
  onClose: () => { if (S.navOn || S.pos) map.recenter(); },
});
map.bottomInset = () => (window.innerWidth >= 760 ? 0 : parseFloat(document.documentElement.style.getPropertyValue("--sheet-vis")) || 0);
const speaker = new Speaker();
speaker.muted = !prefs.voice;
const mic = new Mic();
const wake = new WakeListener({
  onWake: () => { if (S.wakeTest) return S.wakeTest(true); capture({ reply: false }); },
  onCommand: (text, lang) => {
    if (S.wakeTest) return S.wakeTest(true);
    speaker.earcon("done"); sendText(text, lang); wake.pause();
  },
  onState: (st) => {
    if (st === "denied") toast("wake", "Microphone is blocked, so “Hey Geo” is off. Allow the mic in site settings, or type to Geo.", "warn");
    if (st === "trouble") toast("wake", "“Hey Geo” keeps dropping on this phone. Tap the ribbon to talk.", "warn");
    if (!S.capturing && !S.speaking && S.geo !== "thinking") setGeo(restState());
  },
});
const levelOf = () => ({ state: S.geo, level: S.geo === "speaking" ? speaker.level() : S.geo === "listening" ? mic.level : 0 });
new Ribbon($("ribbon"), levelOf);
const startRibbon = new Ribbon($("startRibbon"), () => ({ state: S.startState || "waiting", level: S.startState === "listening" ? mic.level || 0.4 : 0 }));
void startRibbon;
const net = new Net({
  url: `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`,
  hello: () => ({ type: "hello", user_id: user, lang: prefs.lang, mode: S.mode, prefs: serverPrefs() }),
  onMessage: (m) => onMessage(m),
  onStatus: (st) => {
    if (st === "offline" && S.started) {
      S.wasOffline = true;
      // say what is actually wrong: the phone's internet, or Geo's server (e.g. the laptop/tunnel is down)
      const phoneOffline = navigator.onLine === false;
      toast("net", phoneOffline ? "Your phone is offline. Geo will reconnect when the internet is back."
                                : "Can't reach Geo's server. Retrying…", "warn", { sticky: true, icon: phoneOffline ? "wifi-off" : "triangle-alert" });
    } else if (st === "online") {
      dismiss("net");
      if (S.fix) net.send({ type: "location", ...S.fix });
    }
  },
});
const serverPrefs = () => ({ chattiness: prefs.chattiness, voice_muted: !prefs.voice });

// ------------------------------------------------------------------ toasts
const toasts = new Map();
function toast(key, text, level = "info", { sticky = false, ms = 4500, action, icon: ico } = {}) {
  dismiss(key);
  const el = document.createElement("div");
  el.className = `toast ${level}`;
  el.setAttribute("role", level === "bad" ? "alert" : "status");
  el.innerHTML = icon(ico || (level === "info" ? "check" : "triangle-alert"), 18) + "<span></span>";
  el.querySelector("span").textContent = text;
  if (action) {
    const b = document.createElement("button"); b.textContent = action.label;
    b.onclick = () => { dismiss(key); action.run(); }; el.appendChild(b);
  }
  $("toasts").appendChild(el);
  const t = sticky ? null : setTimeout(() => dismiss(key), ms);
  toasts.set(key, { el, t });
}
function dismiss(key) {
  const x = toasts.get(key);
  if (!x) return;
  clearTimeout(x.t); x.el.remove(); toasts.delete(key);
}

// ------------------------------------------------------------------ Geo's state (one place, with timeouts)
const STATUS = {
  idle: () => "Tap the ribbon to talk",
  waiting: () => "Say “Hey Geo”, or tap the ribbon",
  listening: () => "Listening…",
  thinking: () => "Thinking…",
  speaking: () => "Geo",
};
let geoTimer = null;
function restState() { return wake.listening || (prefs.wake && wake.supported && wake.enabled) ? "waiting" : "idle"; }
function setGeo(state) {
  S.geo = state;
  document.body.dataset.geo = state;
  $("status").textContent = STATUS[state]();
  $("talk").setAttribute("aria-label", state === "speaking" ? "Stop Geo and talk" : state === "listening" ? "Stop listening" : "Talk to Geo");
  clearTimeout(geoTimer);
  if (state === "thinking") {
    geoTimer = setTimeout(() => {
      toast("slow", "Geo didn't get an answer back. Try asking again.", "warn");
      resumeWake();
    }, 15000);
  }
}

// ------------------------------------------------------------------ the sheet (peek / half / full)
const SNAPS = ["peek", "half", "full"];
let snap = "half";
function sheetHeights() {
  const sh = $("sheet");
  const pad = parseFloat(getComputedStyle(sh).paddingBottom) || 0;
  const base = $("handle").offsetHeight + sh.querySelector(".peek").offsetHeight + pad;
  return { total: sh.offsetHeight, peek: base, half: base + sh.querySelector(".half").offsetHeight, full: sh.offsetHeight };
}
function layoutSheet() {
  const h = sheetHeights();
  const vis = Math.min(h.total, h[snap]);
  const y = Math.max(0, h.total - vis);
  const sh = $("sheet");
  sh.style.setProperty("--sheet-y", `${y}px`);
  sh.dataset.snap = snap;
  document.documentElement.style.setProperty("--sheet-vis", `${vis}px`);
  sh.querySelector(".half").inert = snap === "peek";
  sh.querySelector(".full").inert = snap !== "full";
  $("handle").setAttribute("aria-label", snap === "full" ? "Show less" : "Show more");
  if (window.innerWidth < 760) for (const id of ["preview", "placeCard"]) $(id).style.bottom = `${vis + 10}px`;
}
function setSnap(s) { snap = s; layoutSheet(); }
new ResizeObserver(() => layoutSheet()).observe($("sheet"));
["peek", "half"].forEach((c) => new ResizeObserver(() => layoutSheet()).observe($("sheet").querySelector("." + c)));
window.addEventListener("resize", layoutSheet);
(() => {
  const sh = $("sheet"), handle = $("handle");
  let drag = null;
  handle.addEventListener("pointerdown", (e) => {
    const h = sheetHeights();
    drag = { y0: e.clientY, t0: h.total - Math.min(h.total, h[snap]), moved: 0, h };
    handle.setPointerCapture(e.pointerId);
    sh.classList.add("dragging");
  });
  handle.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dy = e.clientY - drag.y0;
    drag.moved = Math.max(drag.moved, Math.abs(dy));
    const y = Math.max(0, Math.min(drag.h.total - drag.h.peek, drag.t0 + dy));
    sh.style.setProperty("--sheet-y", `${y}px`);
    drag.y = y;
  });
  const end = () => {
    if (!drag) return;
    sh.classList.remove("dragging");
    if (drag.moved < 6) setSnap(SNAPS[(SNAPS.indexOf(snap) + 1) % SNAPS.length]);
    else {
      const vis = drag.h.total - drag.y;
      setSnap(SNAPS.reduce((best, s) => (Math.abs(drag.h[s] - vis) < Math.abs(drag.h[best] - vis) ? s : best), "peek"));
    }
    drag = null;
  };
  handle.addEventListener("pointerup", end);
  handle.addEventListener("pointercancel", end);
  handle.addEventListener("keydown", (e) => {
    if (e.key === "ArrowUp") { e.preventDefault(); setSnap(SNAPS[Math.min(2, SNAPS.indexOf(snap) + 1)]); }
    if (e.key === "ArrowDown") { e.preventDefault(); setSnap(SNAPS[Math.max(0, SNAPS.indexOf(snap) - 1)]); }
  });
})();

// ------------------------------------------------------------------ conversation history + captions
function addHist(who, text) {
  if (!text) return;
  const last = S.hist[S.hist.length - 1];
  if (last && last.who === who && last.text === text) return;
  S.hist.push({ who, text });
  if (S.hist.length > 40) S.hist.shift();
  renderHist();
}
function renderHist() {
  const ol = $("history");
  ol.innerHTML = "";
  if (!S.hist.length) {
    const li = document.createElement("li"); li.className = "empty";
    li.textContent = "What you and Geo say shows up here.";
    ol.appendChild(li); return;
  }
  S.hist.forEach((h) => { const li = document.createElement("li"); li.className = h.who; li.textContent = h.text; ol.appendChild(li); });
  const full = $("sheet").querySelector(".full");
  full.scrollTop = full.scrollHeight;
}
function caption(text, frac = 1) {
  const el = $("geoLine");
  if (frac >= 1) { el.textContent = text; return; }
  const words = text.split(/(\s+)/);
  const n = Math.ceil(words.length * Math.max(0.08, frac));
  el.innerHTML = "";
  el.append(document.createTextNode(words.slice(0, n).join("")));
  const later = document.createElement("span"); later.className = "later"; later.textContent = words.slice(n).join("");
  el.append(later);
}

// ------------------------------------------------------------------ banner
const fmtDist = (m) => (m >= 1000 ? `${(m / 1000).toFixed(m >= 10000 ? 0 : 1)} km` : `${m < 100 ? Math.max(10, Math.round(m / 10) * 10) : Math.round(m / 50) * 50} m`);
const ARROW_ROT = { TURN_LEFT: -90, TURN_RIGHT: 90, KEEP_LEFT: -40, KEEP_RIGHT: 40, BEAR_LEFT: -40, BEAR_RIGHT: 40,
  SHARP_LEFT: -135, SHARP_RIGHT: 135, MOTORWAY_EXIT_LEFT: -40, MOTORWAY_EXIT_RIGHT: 40, ENTER_MOTORWAY: 0 };
function arrowSvg(man = "STRAIGHT") {
  const s = 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"';
  if (man.startsWith("ARRIVE")) return `<svg viewBox="0 0 24 24"><path d="M6 21V4m0 0h11l-2.5 4L17 12H6" ${s} stroke-width="2.2"/></svg>`;
  if (man.includes("UTURN")) return `<svg viewBox="0 0 24 24"><path d="M8 21V9a5 5 0 0110 0v4m0 0l-3-3m3 3l3-3" ${s} stroke-width="2.4"/></svg>`;
  if (man.startsWith("ROUNDABOUT")) return `<svg viewBox="0 0 24 24"><circle cx="12" cy="10" r="4.5" ${s} stroke-width="2.2"/><path d="M12 21v-6.5M15.5 6.8L19 3.5m0 0h-4m4 0v4" ${s} stroke-width="2.2"/></svg>`;
  const rot = ARROW_ROT[man] || 0;
  return `<svg viewBox="0 0 24 24"><g transform="rotate(${rot} 12 12)"><path d="M12 20V5m0 0l-6 6m6-6l6 6" ${s} stroke-width="2.6"/></g></svg>`;
}
function renderBanner() {
  const n = S.nav;
  if (!n) return;
  const nx = n.next;
  let dist = nx ? nx.dist_m : n.remaining_m;
  if (S.route && S.pos) {  // count down between server updates using our own (smoothed) position
    const mine = project(S.route.points, S.cum, S.pos);
    dist = Math.max(0, dist - Math.max(0, mine - n.pos_m));
  }
  $("bArrow").innerHTML = arrowSvg(nx ? nx.maneuver : "STRAIGHT");
  $("bDist").textContent = fmtDist(dist);
  $("bStreet").textContent = nx ? (nx.street || nx.message || "Continue") : (n.street || n.dest || "Continue");
  const th = n.then;
  $("bThen").hidden = !th || !S.navOn;
  if (th) $("bThen").innerHTML = `<span>Then</span>${arrowSvg(th.maneuver)}<span></span>`, ($("bThen").lastChild.textContent = th.street || "");
}
function setNav(on) {
  S.navOn = on;
  document.body.dataset.nav = on ? "on" : "off";
  $("searchForm").hidden = on;
  $("banner").hidden = !on;
  $("bThen").hidden = !on || !(S.nav && S.nav.then);
  $("trip").hidden = !on;
  $("btnOverview").hidden = !on;
  map.setNavigating(on);
  renderQuick();
}
function updateNav(n) {
  S.nav = n;
  renderBanner();
  $("tEta").textContent = n.eta_min;
  $("tArrive").textContent = n.arrive_at;
  $("tKm").textContent = (n.remaining_m / 1000).toFixed(1);
  $("tDelay").textContent = n.delay_min;
  $("tDelayBox").classList.toggle("bad", n.delay_min >= 5);
}

// ------------------------------------------------------------------ reply chips + quick actions
const CHIP_SETS = {
  reroute: [["Yes, switch", "yes"], ["Stay on this route", "no"]],
  "followup:companies": [["Tell me more", "tell me more"], ["Another company", "another company"], ["Food instead", "food"], ["No thanks", "no thanks"]],
  "followup:food": [["Remind me", "yes remind me"], ["Another place", "another one"], ["Companies instead", "companies"], ["No thanks", "no thanks"]],
  "followup:news": [["More news", "more news"], ["Companies", "companies"], ["Food", "food"], ["No thanks", "no thanks"]],
  "followup:quiz": [["Another quiz", "another quiz"], ["Something else", "something else"], ["No thanks", "no thanks"]],
  "followup:story": [["Tell me another", "yes another one"], ["Something else", "something else"], ["No thanks", "no thanks"]],
  "followup:phrase": [["Another phrase", "yes another one"], ["Something else", "something else"], ["No thanks", "no thanks"]],
  segment: [["Say it again", "say it again"], ["Skip", "skip"]],
  hazard_confirm: [["Still there", "yes"], ["It's gone", "no"]],
  late_msg: [["Yes, draft it", "yes"], ["No", "no"]],
  confirm_forget: [["Yes, delete", "yes"], ["Keep them", "no"]],
  recall_company: [["Tell me", "yes"], ["No", "no"]],
  report_kind: [["Pothole", "pothole"], ["Waterlogging", "waterlogging"], ["Accident", "accident"], ["Breakdown", "breakdown"], ["Road work", "road work"]],
};
const TOPIC = { companies: ["Companies nearby", "building-2"], food: ["Food", "utensils"], news: ["Local news", "newspaper"], chat: ["Just chat", "sparkles"],
  quiz: ["Quick quiz", "circle-help"], story: ["Story of this place", "book-open"], phrase: ["Kannada phrase", "languages"],
  resume_quiz: ["Finish the quiz", "circle-help"], resume_story: ["Rest of the story", "book-open"] };
const ORD = ["first", "second", "third"];
function chip(label, onClick, { lead = false, sub = "", ico = "" } = {}) {
  const b = document.createElement("button");
  b.className = "chip" + (lead ? " lead" : "");
  b.innerHTML = (ico ? icon(ico, 18) : "") + "<span></span>" + (sub ? "<small></small>" : "");
  b.querySelector("span").textContent = label;
  if (sub) b.querySelector("small").textContent = sub;
  b.onclick = () => { if (S.speaking) speaker.stop(); mic.cancel(); $("chips").innerHTML = ""; onClick(); };
  return b;
}
function setChips(msg) {
  const box = $("chips");
  box.innerHTML = "";
  if (!msg || !msg.asks) return;
  const say = (t) => () => sendText(t, "en");
  let items = [];
  if (msg.asks === "topic_choice") {
    items = (msg.options || ["companies", "food", "news"]).map((o, i) => chip((TOPIC[o] || [o])[0], say(o), { lead: i === 0, ico: (TOPIC[o] || [])[1] }));
    items.push(chip("Not now", say("no thanks")));
  } else if (msg.asks === "segment" && msg.options && msg.options.length) {
    // quiz answers: tap one (sent as the ordinal so it always matches)
    items = msg.options.map((o, i) => chip(o, say(`the ${ORD[i]} one`), { lead: false }));
    items.push(chip("Don't know", say("don't know")), chip("Stop quiz", say("stop the quiz")));
  } else if (msg.asks === "pick_company") {
    items = (msg.options || []).map((o, i) => chip(o.name, say(`the ${ORD[i]} one`), { lead: i === 0, sub: o.area || "", ico: "building-2" }));
    items.push(chip("Food instead", say("food"), { ico: "utensils" }));
  } else if (msg.asks === "pick_place") {
    items = (msg.options || []).map((o, i) => chip(o.name, say(`the ${ORD[i]} one`), { lead: i === 0, sub: o.area || "" }));
    items.push(chip("Neither", say("no")));
  } else if (msg.asks === "destination") {
    const go = (p) => () => net.send({ type: "navigate", place: p });
    if (S.saved.home) items.push(chip("Home", go(S.saved.home), { ico: "house", lead: true }));
    if (S.saved.office) items.push(chip("Work", go(S.saved.office), { ico: "briefcase" }));
    S.recent.slice(0, 3).forEach((r) => items.push(chip(r.name, go(r), { ico: "history" })));
    if (S.mode === "demo") items = [chip("Office", say("office"), { ico: "briefcase", lead: true }), chip("Home", say("home"), { ico: "house" })];
  } else {
    const set = CHIP_SETS[msg.asks === "followup" ? `followup:${msg.topic}` : msg.asks] || [];
    items = set.map(([l, t], i) => chip(l, say(t), { lead: i === 0 }));
  }
  items.forEach((b) => box.appendChild(b));
}
function renderQuick() {
  const q = $("quick");
  q.innerHTML = "";
  const btn = (label, ico, run) => {
    const b = document.createElement("button");
    b.innerHTML = icon(ico, 18) + "<span></span>";
    b.querySelector("span").textContent = label;
    b.onclick = () => { speaker.unlock(); run(); };
    q.appendChild(b);
  };
  const say = (t) => () => sendText(t, "en");
  if (S.navOn) {
    btn("Traffic ahead", "traffic-cone", say("how is the traffic ahead"));
    btn("Quiz me", "circle-help", say("quiz me"));
    btn("Report hazard", "flag", say("report"));
    btn("Petrol pump", "fuel", say("nearest petrol pump"));
    btn("Food", "utensils", say("food"));
    btn("Companies", "building-2", say("companies around here"));
    btn("News", "newspaper", say("local news"));
  } else {
    const place = (label, key, ico, text) => btn(label, ico, S.saved[key] ? () => net.send({ type: "navigate", place: S.saved[key] }) : say(text));
    place("Home", "home", "house", "take me home");
    place("Work", "office", "briefcase", "take me to work");
    btn("Petrol pump", "fuel", say("nearest petrol pump"));
    btn("Food", "utensils", say("food"));
    btn("Companies", "building-2", say("companies around here"));
    btn("Where am I?", "map-pin", say("where am I"));
    btn("Report hazard", "flag", say("report"));
  }
  btn("Your trips", "history", () => trips.open());
}

// ------------------------------------------------------------------ route preview
let pvTimer = null;
function showPreview() {
  const r = S.route;
  if (!r) return;
  $("pvName").textContent = S.dest ? S.dest.name : "Your trip";
  $("pvArea").textContent = [S.dest && S.dest.area, `${r.km ?? (r.length_m / 1000).toFixed(1)} km`].filter(Boolean).join(", ");
  const ul = $("pvRoutes");
  ul.innerHTML = "";
  const jamMin = (x) => x.jams.filter((j) => j[2] < 12).reduce((n, j) => n + (j[1] - j[0]), 0);
  [r, ...S.alts].forEach((x, i) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.setAttribute("aria-pressed", i === 0 ? "true" : "false");
    const heavy = jamMin(x) > 400;
    const diff = i === 0 ? 0 : x.minutes - r.minutes;
    b.innerHTML = `<span class="swatch"></span><span class="via"></span><span class="mins${heavy ? " slow" : ""}"></span><span class="meta"></span>`;
    b.querySelector(".via").textContent = x.via ? `Via ${x.via}` : i === 0 ? "Fastest route" : "Other route";
    b.querySelector(".mins").textContent = `${x.minutes} min`;
    b.querySelector(".meta").textContent = [i === 0 ? "Fastest now" : diff > 0 ? `${diff} min slower` : "About the same",
      heavy ? "heavy traffic on the way" : "light traffic", `${x.km} km`].join(", ");
    if (i > 0) b.onclick = () => chooseRoute(i - 1);
    else b.onclick = () => startTrip();
    li.appendChild(b); ul.appendChild(li);
  });
  $("preview").hidden = false;
  layoutSheet();
  map.overview([r, ...S.alts], { top: 140, bottom: ($("preview").offsetHeight || 260) + 230, left: 40, right: 70 });
  restartCountdown();
}
function restartCountdown() {
  clearTimeout(pvTimer);
  const go = $("pvGo"), secs = S.mode === "demo" ? 5 : 7;
  go.style.setProperty("--count", `${secs}s`);
  go.classList.remove("counting"); void go.offsetWidth; go.classList.add("counting");
  go.querySelector("span").textContent = "Start";
  pvTimer = setTimeout(startTrip, secs * 1000);
}
function startTrip() {
  clearTimeout(pvTimer);
  if ($("preview").hidden) return;
  $("preview").hidden = true;
  map.recenter(); $("btnCenter").hidden = true;
  setSnap("peek");
}
function chooseRoute(idx) {
  if (!S.navOn) return;
  net.send({ type: "choose_route", idx });
  if (!$("preview").hidden) restartCountdown();
}
$("pvGo").onclick = startTrip;
$("pvCancel").onclick = () => { clearTimeout(pvTimer); $("preview").hidden = true; net.send({ type: "stop_nav" }); };

// ------------------------------------------------------------------ place card (arrival, dropped pin)
let pcTimer = null;
function placeCard(title, sub, actions, autoCloseMs) {
  $("pcTitle").textContent = title;
  $("pcSub").textContent = sub || "";
  const box = $("pcActions");
  box.innerHTML = "";
  actions.forEach(([label, run, lead]) => box.appendChild(chip(label, () => { closePlace(); run(); }, { lead })));
  $("placeCard").hidden = false;
  layoutSheet();
  clearTimeout(pcTimer);
  if (autoCloseMs) pcTimer = setTimeout(closePlace, autoCloseMs);
}
function closePlace() { clearTimeout(pcTimer); $("placeCard").hidden = true; $("placeCard").dataset.kind = ""; }
$("pcClose").onclick = closePlace;
const savePlace = (label, place) => net.send({ type: "save_place", label, place });
async function droppedPin(lat, lng) {
  if (!S.started) return;
  let info = { name: "Pinned place", area: "" };
  try { info = await (await fetch(`/api/reverse?lat=${lat}&lng=${lng}`)).json(); } catch {}
  const place = { name: info.name, area: info.area, lat, lng };
  placeCard(info.name, info.area, [
    ["Go here", () => net.send({ type: "navigate", place }), true],
    ["Save as home", () => savePlace("home", place)],
    ["Save as work", () => savePlace("office", place)],
  ], 20000);
}

function arrivalCard() {
  const dest = S.arrivedDest;
  const tr = S.lastTrip && S.lastTrip.card && (!dest || S.lastTrip.card.dest === dest.name) ? S.lastTrip : null;
  const acts = [["Done", () => net.send({ type: "stop_nav", quiet: true }), true]];
  if (tr) acts.push(["See trip", () => { net.send({ type: "stop_nav", quiet: true }); trips.open(tr.id); }]);
  if (S.mode === "drive") acts.push(["Save as home", () => savePlace("home", dest)], ["Save as work", () => savePlace("office", dest)]);
  let sub = dest ? dest.name : "";
  if (tr) {
    const c = tr.card;
    const bits = [`${c.minutes} min`, c.jam_minutes ? `${c.jam_minutes} stuck${c.worst_jam ? " at " + c.worst_jam : ""}` : "",
      c.usual_minutes ? (c.minutes - c.usual_minutes >= 3 ? `${c.minutes - c.usual_minutes} slower than usual` : c.usual_minutes - c.minutes >= 3 ? `${c.usual_minutes - c.minutes} faster than usual` : "about usual") : "",
      c.quiz ? `quiz ${c.quiz.score}/${c.quiz.total}` : "", c.notes && c.notes.length ? `${c.notes.length} note${c.notes.length > 1 ? "s" : ""}` : ""];
    sub = [sub, bits.filter(Boolean).join(", ")].filter(Boolean).join(". ");
  }
  placeCard("You've arrived", sub, acts, 45000);
  $("placeCard").dataset.kind = "arrived";
  $("pcClose").onclick = () => { closePlace(); net.send({ type: "stop_nav", quiet: true }); $("pcClose").onclick = closePlace; };
}

// "Tell them I'm running late": Geo drafts it, you send it yourself, only once you've stopped
function shareDraft(m) {
  const moving = S.mode === "drive" && S.fix && (S.fix.speed_kmh || 0) > 5;
  const send = () => {
    if (navigator.share) navigator.share({ text: m.text }).catch(() => {});
    else window.open(`https://wa.me/?text=${encodeURIComponent(m.text)}`, "_blank", "noopener");
  };
  const acts = [
    ["Send on WhatsApp", () => window.open(`https://wa.me/?text=${encodeURIComponent(m.text)}`, "_blank", "noopener"), true],
    ["Share…", send],
  ];
  placeCard(m.title || "Message ready", moving ? `“${m.text}” (send it when you've stopped)` : `“${m.text}”`, moving ? [] : acts, 60000);
  $("placeCard").dataset.kind = "share";
  if (moving) S.pendingShare = m;
}

// speed + limit, like a road sign: red when you're more than 10% over
function speedChip() {
  const c = $("speedChip");
  const v = S.fix && S.fix.speed_kmh != null ? Math.round(S.fix.speed_kmh) : null;
  if (!S.started || (v == null && !S.limit) || (!S.limit && (v || 0) < 3)) { c.hidden = true; return; }
  c.hidden = false;
  $("spNow").textContent = v == null ? "-" : v;
  $("spLimit").hidden = !S.limit;
  $("spLimit").textContent = S.limit || "";
  c.classList.toggle("over", !!(S.limit && v != null && v > S.limit * 1.1));
}

// ------------------------------------------------------------------ messages from Geo
function sendText(text, lang) {
  if (!text || !text.trim()) return;
  speaker.unlock();
  $("youLine").textContent = text;
  addHist("you", text);
  net.send({ type: "utterance_text", text, lang: lang || prefs.lang });
  setGeo("thinking");
}

async function onMessage(m) {
  switch (m.type) {
    case "hello":
      S.features = m.features;
      mic.setMode(m.features.sarvam_voice);
      $("btnTraffic").hidden = !m.features.live_traffic;
      map.setTraffic(m.features.live_traffic && prefs.traffic);
      if (m.mode === "drive") { S.saved = m.saved || {}; S.recent = m.recent || []; }
      if (m.resumed && m.history && m.history.length && !S.hist.length) { S.hist = m.history.slice(); renderHist(); }
      if (m.resumed && S.wasOffline) toast("net", S.navOn ? "Back online. Your trip is still on." : "Back online.", "info", { ms: 2500 });
      S.wasOffline = false;
      renderQuick();
      if (m.mode === "demo" && S.started && S.mode === "demo" && !m.resumed) startDemo(m.demo);
      if (m.mode === "drive" && S.started && S.fix && !S.readySent) { S.readySent = true; net.send({ type: "ready" }); }
      break;
    case "route": {
      if (!m.main) {
        S.route = null; S.alts = []; S.dest = null; S.nav = null;
        map.setRoute(null); setNav(false); $("preview").hidden = true; clearTimeout(pvTimer);
        if (snap === "peek" && !trips.isOpen) setSnap("half");
        break;
      }
      const d = m.dest || {};
      const newTrip = !S.navOn || !S.dest || S.dest.lat !== d.lat || S.dest.lng !== d.lng;
      S.route = m.main; S.cum = cumulative(m.main.points); S.alts = m.alts || []; S.dest = m.dest;
      await map.setRoute(m.main, S.alts, m.dest);
      closePlace();
      setNav(true);
      if (S.sim.on) S.sim.m = project(S.route.points, S.cum, S.pos);
      renderDemoBar();
      if (m.replay) { map.recenter(); break; }
      if (newTrip) showPreview();
      else if (!$("preview").hidden) showPreview();
      break;
    }
    case "nav": updateNav(m); break;
    case "say": await onSay(m); break;
    case "stop_say": speaker.stop(m.id); break;
    case "transcript": if (m.who === "you") { $("youLine").textContent = m.text; addHist("you", m.text); } break;
    case "thinking": if (!S.speaking) setGeo("thinking"); break;
    case "turn_done": if (S.geo === "thinking" && !S.speaking) resumeWake(); break;
    case "poi": map.addPoi(m.place); break;
    case "locality": $("where").textContent = [m.road, m.name].filter(Boolean).join(", "); break;
    case "saved":
      S.saved = m.saved || {}; renderQuick();
      toast("saved", "Saved. Say “take me home” or tap Home any time.", "info");
      break;
    case "notice": toast(m.key || "notice", m.text, m.level || "warn", { ms: 7000 }); break;
    case "arrived":
      if (S.sim.on) stopSim();
      S.arrivedDest = m.dest;
      setTimeout(arrivalCard, 1500);
      break;
    case "limit": S.limit = m.kmh; speedChip(); break;
    case "roadwatch": map.setRoadwatch(m.cameras, m.hazards); break;
    case "trip_saved":
      S.lastTrip = m.trip;
      if (!$("placeCard").hidden && $("placeCard").dataset.kind === "arrived") arrivalCard();
      trips.refresh();
      break;
    case "trips_changed": trips.refresh(); toast("trips", "Your trips are deleted.", "info"); break;
    case "share_draft": shareDraft(m); break;
    case "stt_unavailable":
      mic.setMode(false);
      toast("stt", "Voice recognition is unavailable right now. Using the phone's own recogniser.", "warn");
      break;
  }
}

async function onSay(m) {
  caption(m.text);
  setChips(m);
  if (m.replay) { setGeo(restState()); return; }   // reconnect: show the open question, don't repeat it
  addHist("geo", m.text);
  if (m.kind === "turn" && navigator.vibrate) navigator.vibrate(80);
  if (m.kind === "alert") { speaker.earcon("alert"); if (navigator.vibrate) navigator.vibrate([60, 60, 60]); await new Promise((r) => setTimeout(r, 250)); }
  if (m.asks && snap === "peek") layoutSheet();
  wake.pause();
  mic.cancel();
  S.speaking = true;
  setGeo("speaking");
  const res = await speaker.say(m, (f) => caption(m.text, f));
  S.speaking = false;
  net.send({ type: "say_done", id: m.id, completed: res.completed });
  if (m.expect_reply && res.completed && !S.capturing) capture({ reply: true });
  else if (!S.capturing) resumeWake();
}

function resumeWake() {
  if (S.speaking || S.capturing) return;
  if (prefs.wake && wake.supported && S.started) wake.resume(300);
  setGeo(restState());
}

// Record one utterance: after "Hey Geo", after Geo asks a question (no wake word needed), or on a tap.
async function capture({ reply }) {
  if (S.capturing) return;
  if (mic.mode === "none") {
    toast("mic", "Voice input isn't available in this browser. Type to Geo instead.", "warn");
    setSnap("half"); $("askInput").focus(); return;
  }
  S.capturing = true;
  wake.pause();
  speaker.earcon("listen");
  setGeo("listening");
  await new Promise((r) => setTimeout(r, 180)); // don't record our own earcon
  let res = null;
  try {
    res = await mic.listen({ lang: prefs.lang, auto: true, maxMs: 9000, noSpeechMs: reply ? 6500 : 5000 });
  } catch (e) {
    console.warn("mic", e);
    toast("mic", "Microphone is blocked. Tap the lock icon next to the address, then Permissions, then Microphone. Or type to Geo.", "bad", { ms: 8000 });
  }
  mic.release();
  S.capturing = false;
  if (res && res.wav) { speaker.earcon("done"); setGeo("thinking"); net.send({ type: "utterance_audio", audio: res.wav, lang: prefs.lang }); }
  else if (res && res.text) sendText(res.text, res.lang);
  else {
    if (!reply) $("status").textContent = "Didn't hear anything";
    setTimeout(resumeWake, reply ? 0 : 1200);
  }
}

$("talk").onclick = () => {
  speaker.unlock();
  if (S.speaking) { speaker.stop(); net.send({ type: "barge_in" }); S.speaking = false; capture({ reply: false }); return; }
  if (S.capturing) { mic.stop(); return; }
  capture({ reply: false });
};

// ------------------------------------------------------------------ live GPS (Drive)
function onFix(p) {
  const c = p.coords;
  const pos = [c.latitude, c.longitude];
  // a wildly inaccurate fix (wifi/cell) is worse than a slightly old good one
  if (c.accuracy > 80 && S.pos && Date.now() - S.lastFixAt < 10000 && S.fix && S.fix.accuracy <= 80) return;
  let heading = c.heading != null && !Number.isNaN(c.heading) && (c.speed || 0) > 1 ? c.heading : null;
  if (heading == null && S.lastHeadingPos) {
    const moved = Math.hypot((pos[0] - S.lastHeadingPos[0]) * 111000, (pos[1] - S.lastHeadingPos[1]) * 108000);
    if (moved > 8) { heading = bearing(S.lastHeadingPos, pos); S.lastHeadingPos = pos; }
  } else if (!S.lastHeadingPos) S.lastHeadingPos = pos;
  if (heading != null) S.heading = heading;
  const kmh = c.speed != null && c.speed >= 0 && !Number.isNaN(c.speed) ? c.speed * 3.6 : null;  // null: Geo works it out
  pushLocation(pos, S.heading, kmh, c.accuracy);
}

function pushLocation(pos, heading, kmh, accuracy = 10) {
  if (!S.pos && S.mode === "drive") $("where").textContent = "";
  S.pos = pos;
  S.lastFixAt = Date.now();
  S.gpsLost = false;
  S.fix = { lat: pos[0], lng: pos[1], heading, speed_kmh: kmh == null ? null : Math.round(kmh * 10) / 10, accuracy: Math.round(accuracy) };
  speedChip();
  if (S.pendingShare && (kmh || 0) < 5) { const d = S.pendingShare; S.pendingShare = null; if (!$("placeCard").hidden && $("placeCard").dataset.kind === "share") shareDraft(d); }
  map.setPosition(pos[0], pos[1], heading, kmh, accuracy);
  gpsChip();
  if (S.navOn) renderBanner();
  const now = performance.now();
  if (now - S.lastSent > (S.sim.on ? 240 : 900)) { S.lastSent = now; net.send({ type: "location", ...S.fix }); }
  if (S.mode === "drive" && S.started && !S.readySent && S.features) { S.readySent = true; net.send({ type: "ready" }); }
}

function gpsChip(err) {
  const c = $("gpsChip");
  if (S.mode !== "drive" || !S.started) { c.hidden = true; return; }
  let text = "", bad = false;
  if (err === 1) { text = "Location is off. Allow it in site settings."; bad = true; }
  else if (!S.pos) text = "Finding your location…";
  else if (S.gpsLost && Date.now() - S.lastFixAt > 15000) { text = "Waiting for GPS…"; bad = true; }
  else if (S.fix && S.fix.accuracy > 60) text = `Weak GPS, about ${Math.round(S.fix.accuracy)} m`;
  c.hidden = !text; c.textContent = text; c.classList.toggle("bad", bad);
}
// a parked phone may simply stop reporting: ask once before calling the GPS lost
let probing = false;
setInterval(() => {
  if (S.mode === "drive" && S.started && S.pos && Date.now() - S.lastFixAt > 12000 && !probing && navigator.geolocation) {
    probing = true;
    navigator.geolocation.getCurrentPosition((p) => { probing = false; onFix(p); },
      () => { probing = false; S.gpsLost = true; gpsChip(); }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 3000 });
  }
  gpsChip();
}, 5000);

function startGps() {
  if (!navigator.geolocation || S.watchId != null) return;
  S.watchId = navigator.geolocation.watchPosition(onFix, (e) => {
    gpsChip(e.code);
    if (e.code === 1) { stopGps(); toast("gps", "Location is blocked. Tap the lock icon next to the address, then Permissions, then Location, then Allow.", "bad", { sticky: true, action: { label: "Retry", run: () => startGps() } }); }
  }, { enableHighAccuracy: true, maximumAge: 1000, timeout: 20000 });
}
function stopGps() { if (S.watchId != null) navigator.geolocation.clearWatch(S.watchId); S.watchId = null; }

async function keepAwake() {
  try {
    if ("wakeLock" in navigator && !S.wakeLock && document.visibilityState === "visible") {
      S.wakeLock = await navigator.wakeLock.request("screen");
      S.wakeLock.onrelease = () => { S.wakeLock = null; };
    }
  } catch {}
}
document.addEventListener("visibilitychange", () => {
  if (!S.started) return;
  if (document.visibilityState === "hidden") { if (S.navOn && S.mode === "drive") S.hiddenWhileNav = true; return; }
  keepAwake();
  if (!S.speaking && !S.capturing) resumeWake();
  if (S.hiddenWhileNav) {
    S.hiddenWhileNav = false;
    toast("screen", "Geo can't hear “Hey Geo” while the screen is off or another app is open. Keep Geo on screen in a mount.", "warn", { ms: 7000 });
  }
});

// ------------------------------------------------------------------ simulated GPS (Demo)
function startDemo(demo) {
  stopSim();
  map.clearPois();
  S.sim = { ...S.sim, on: true, paused: false, m: 0 };
  S.route = null;
  const start = demo ? demo.start : [12.9166, 77.6101];
  pushLocation(start, 90, 0);
  net.send({ type: "start_demo", start });
  setPlayIcon();
  let last = performance.now();
  S.sim.timer = setInterval(() => {
    const now = performance.now(), dt = (now - last) / 1000; last = now;
    const r = S.route;
    if (!r || S.sim.paused || !$("preview").hidden) return;
    const jam = r.jams.find(([a, b]) => S.sim.m >= a && S.sim.m < b);
    const kmh = jam ? Math.max(jam[2], 3) : 26;
    // the jam is time-lapsed less (about 3 minutes), so there's time for the quiz Geo offers in it
    const x = jam ? Math.min(S.sim.x, S.sim.jamX) : S.sim.x;
    S.sim.m = Math.min(r.length_m, S.sim.m + (kmh / 3.6) * x * dt);
    const p = pointAt(r.points, S.cum, S.sim.m), ahead = pointAt(r.points, S.cum, S.sim.m + 15);
    pushLocation(p, bearing(p, ahead), kmh);
    $("demoFill").style.width = `${(100 * S.sim.m) / r.length_m}%`;
    if (S.sim.m >= r.length_m) stopSim();
  }, 120);
}
function stopSim() { clearInterval(S.sim.timer); S.sim.on = false; }
function renderDemoBar() {
  if (S.mode !== "demo" || !S.route) return;
  const r = S.route;
  $("demoJams").innerHTML = r.jams.filter((j) => j[2] < 15)
    .map(([a, b]) => `<span style="left:${(100 * a) / r.length_m}%;width:${(100 * (b - a)) / r.length_m}%"></span>`).join("");
}
function setPlayIcon() {
  $("demoPlay").innerHTML = icon(S.sim.paused ? "play" : "pause", 16);
  $("demoPlay").setAttribute("aria-label", S.sim.paused ? "Play" : "Pause");
}
$("demoPlay").onclick = () => { S.sim.paused = !S.sim.paused; setPlayIcon(); };
$("demoRestart").onclick = () => { speaker.stop(); $("preview").hidden = true; closePlace(); startDemo(null); };
document.querySelectorAll(".speed").forEach((b) => b.onclick = () => {
  document.querySelectorAll(".speed").forEach((x) => x.classList.remove("active"));
  b.classList.add("active"); S.sim.x = Number(b.dataset.x);
});

// ------------------------------------------------------------------ modes
// keep=true: first entry into the mode the server already restored (page reload mid-trip): don't wipe it
function setMode(mode, keep = false) {
  S.mode = mode;
  document.body.dataset.mode = mode;
  $("tabDrive").setAttribute("aria-selected", String(mode === "drive"));
  $("tabDemo").setAttribute("aria-selected", String(mode === "demo"));
  $("demoBar").hidden = mode !== "demo";
  if (keep) {
    if (mode === "drive") startGps();
    gpsChip();
    setSnap(S.navOn ? "peek" : "half");
    if (S.navOn) map.recenter();
    return;
  }
  speaker.stop(); mic.cancel(); setChips(null);
  clearTimeout(pvTimer); $("preview").hidden = true; closePlace();
  map.setRoute(null); setNav(false); map.clearPois();
  S.readySent = false; S.fix = null; S.pos = null; S.route = null; S.nav = null; S.dest = null;
  map.pos = null; map.shown = null; map.follow = true;
  $("where").textContent = mode === "demo" ? "Simulated GPS, BTM Layout" : "Finding you…";
  if (mode === "demo") stopGps(); else { stopSim(); startGps(); }
  S.limit = null; speedChip(); map.setRoadwatch([], []);
  if (trips.isOpen) trips.close();
  caption(mode === "demo"
    ? "A rush-hour drive from BTM Layout through Silk Board. Watch Geo spot the jam, start a quiz, warn you about a speed camera and a waterlogged road, and recap the trip at the end. Answer out loud or tap a reply."
    : "Hi, I'm Geo. Tell me where we're going, or just say “Hey Geo”.");
  $("youLine").textContent = "";
  gpsChip();
  setSnap("half");
  if (net.online) net.send(net.hello()); else net.kick();
}

// ------------------------------------------------------------------ start + permission checks
function check(id, state, text) {
  const li = $(id);
  li.dataset.s = state;
  li.querySelector(".ck-ico").innerHTML = state === "ok" ? icon("check", 16) : state === "bad" ? icon("triangle-alert", 15) : "";
  li.querySelector("p").textContent = text || "";
}
const showBtns = (ids) => ["btnRetry", "btnGo", "btnSkip"].forEach((b) => { $(b).hidden = !ids.includes(b); });

function askLocation() {
  return new Promise((resolve) => {
    if (!navigator.geolocation) return resolve({ ok: false, code: 2 });
    navigator.geolocation.getCurrentPosition((p) => { onFix(p); resolve({ ok: true }); },
      (e) => resolve({ ok: false, code: e.code }), { enableHighAccuracy: true, timeout: 12000, maximumAge: 5000 });
  });
}
async function askMic() {
  try {
    const st = await navigator.mediaDevices.getUserMedia({ audio: true });
    st.getTracks().forEach((t) => t.stop());
    return true;
  } catch { return false; }
}
function wakeCheck() {
  return new Promise((resolve) => {
    let done = false;
    const finish = (ok) => { if (done) return; done = true; S.wakeTest = null; clearTimeout(t); S.startState = "waiting"; resolve(ok); };
    S.wakeTest = finish;
    S.startState = "listening";
    const t = setTimeout(() => finish(false), 12000);
    $("btnSkip").onclick = () => finish(null);
    wake.start(prefs.lang);
  });
}

async function runChecks() {
  $("stepIntro").hidden = true;
  $("stepChecks").hidden = false;
  showBtns([]);
  check("ckLoc", "wait", "Asking for your location…");
  check("ckMic", "", "");
  check("ckWake", "", "");
  const loc = await askLocation();
  if (loc.ok) check("ckLoc", "ok", "Found you.");
  else if (loc.code === 1) {
    check("ckLoc", "bad", "Location is blocked. Tap the lock icon next to the address, then Permissions, then Location, then Allow. Then tap Try again.");
    $("btnSkip").textContent = "Watch the demo instead";
    $("btnSkip").onclick = () => enterApp("demo");
    $("btnGo").textContent = "Continue anyway";
    $("btnRetry").onclick = runChecks;
    $("btnGo").onclick = () => enterApp("drive");
    return showBtns(["btnRetry", "btnGo", "btnSkip"]);
  } else check("ckLoc", "skip", "No GPS fix yet. Geo will keep looking once you start.");

  check("ckMic", "wait", "Asking for the microphone…");
  const micOk = await askMic();
  if (micOk) check("ckMic", "ok", "Geo can hear you.");
  else check("ckMic", "bad", "Microphone is blocked. Tap the lock icon, then Permissions, then Microphone. You can still type to Geo.");

  if (!micOk || !wake.supported) {
    check("ckWake", "skip", wake.supported ? "Needs the microphone." : "This browser can't listen for a wake word. Tap the ribbon to talk instead.");
    prefs.wake = prefs.wake && wake.supported && micOk;
  } else {
    check("ckWake", "wait", "Say it now, loud and clear.");
    $("btnSkip").textContent = "Skip";
    showBtns(["btnSkip"]);
    const ok = await wakeCheck();
    if (ok) { check("ckWake", "ok", "Heard you. Say it any time while Geo is on screen."); speaker.earcon("done"); }
    else if (ok === null) check("ckWake", "skip", "Skipped. Tap the ribbon if “Hey Geo” doesn't work.");
    else {
      check("ckWake", "bad", "Didn't hear it. Try again, or tap the ribbon to talk instead.");
      $("btnRetry").onclick = runChecks;
      $("btnGo").textContent = "Let's go";
      $("btnGo").onclick = () => enterApp("drive");
      return showBtns(["btnRetry", "btnGo"]);
    }
  }
  store.set("onboarded", true);
  $("btnGo").textContent = "Let's go";
  $("btnGo").onclick = () => enterApp("drive");
  showBtns(["btnGo"]);
  setTimeout(() => { if (!$("start").hidden && !$("btnGo").hidden) enterApp("drive"); }, 900);
}

async function permState(name) {
  try { return (await navigator.permissions.query({ name })).state; } catch { return "prompt"; }
}

async function begin(mode) {
  speaker.unlock();
  if (mode === "demo") { askMic().then(() => {}); return enterApp("demo"); }
  const [g, m] = await Promise.all([permState("geolocation"), permState("microphone")]);
  if (store.get("onboarded", false) && g === "granted" && m === "granted") return enterApp("drive");
  runChecks();
}

function enterApp(mode) {
  if (S.started) return setMode(mode);
  speaker.unlock();
  $("start").hidden = true;
  S.started = true;
  keepAwake();
  if (prefs.wake && wake.supported) wake.start(prefs.lang);
  setMode(mode, mode === S.mode && mode === "drive");
  setGeo(restState());
}
$("btnStart").onclick = () => begin("drive");
$("btnDemo").onclick = () => begin("demo");
$("tabDrive").onclick = () => (S.started ? setMode("drive") : begin("drive"));
$("tabDemo").onclick = () => (S.started ? setMode("demo") : begin("demo"));

// ------------------------------------------------------------------ settings
function syncSettings() {
  document.querySelectorAll("#setLang button").forEach((b) => b.classList.toggle("on", b.dataset.v === prefs.lang));
  document.querySelectorAll("#setChat button").forEach((b) => b.classList.toggle("on", b.dataset.v === prefs.chattiness));
  $("setVoice").checked = prefs.voice;
  $("setWake").checked = prefs.wake && wake.supported;
  $("setWake").disabled = !wake.supported;
  $("setTraffic").checked = prefs.traffic;
  $("btnTraffic").classList.toggle("on", prefs.traffic);
  $("btnTraffic").setAttribute("aria-pressed", String(prefs.traffic));
  document.documentElement.lang = prefs.lang;
}
function savePrefs() { store.set("prefs", prefs); syncSettings(); }
document.querySelectorAll("#setLang button").forEach((b) => b.onclick = () => {
  prefs.lang = b.dataset.v; savePrefs();
  net.send({ type: "set_lang", lang: prefs.lang }); wake.setLang(prefs.lang);
});
document.querySelectorAll("#setChat button").forEach((b) => b.onclick = () => {
  prefs.chattiness = b.dataset.v; savePrefs(); net.send({ type: "set_prefs", ...serverPrefs() });
});
$("setVoice").onchange = (e) => { prefs.voice = e.target.checked; speaker.muted = !prefs.voice; savePrefs(); net.send({ type: "set_prefs", ...serverPrefs() }); };
$("setWake").onchange = (e) => {
  prefs.wake = e.target.checked; savePrefs();
  if (prefs.wake && S.started) wake.start(prefs.lang); else wake.stop();
  setGeo(S.speaking ? "speaking" : restState());
};
const setTraffic = (on) => { prefs.traffic = on; savePrefs(); map.setTraffic(on && (!S.features || S.features.live_traffic)); };
$("setTraffic").onchange = (e) => setTraffic(e.target.checked);
$("btnTraffic").onclick = () => setTraffic(!prefs.traffic);
$("btnSettings").onclick = () => {
  const open = $("settings").hidden;
  $("settings").hidden = !open;
  $("btnSettings").setAttribute("aria-expanded", String(open));
  setSnap(open ? "full" : "half");
};
$("btnCenter").onclick = () => { map.recenter(); $("btnCenter").hidden = true; };
$("btnOverview").onclick = () => { if (S.route) { map.overview([S.route]); $("btnCenter").hidden = false; } };
$("btnStop").onclick = () => net.send({ type: "stop_nav" });
$("askForm").onsubmit = (e) => { e.preventDefault(); sendText($("askInput").value); $("askInput").value = ""; $("askInput").blur(); };

// ------------------------------------------------------------------ destination search
let searchTimer = null, searchAbort = null, results = [], sel = -1;
const ul = $("results");
function row(r, ico) {
  const li = document.createElement("li");
  li.setAttribute("role", "option");
  li.innerHTML = `<span class="r-ico">${icon(ico, 18)}</span><span class="r-txt"><div class="r-name"></div><small></small></span>`;
  li.querySelector(".r-name").textContent = r.name;
  const area = r.area || r.address;
  li.querySelector("small").textContent = [area && area !== r.name ? area : "", r.distance_m != null ? fmtDist(r.distance_m) : ""].filter(Boolean).join(", ");
  li.onmousedown = (e) => e.preventDefault();
  li.onclick = () => pick(r);
  return li;
}
function note(text, head = false) {
  const li = document.createElement("li");
  li.className = head ? "r-head" : "r-note";
  li.textContent = text;
  return li;
}
function showList(items) {
  ul.innerHTML = "";
  results = [];
  sel = -1;
  items.forEach((x) => {
    if (x.note) ul.appendChild(note(x.note, x.head));
    else { results.push(x.r); ul.appendChild(row(x.r, x.ico)); }
  });
  ul.hidden = !items.length;
}
function savedAndRecent() {
  const items = [];
  const saved = [["home", "Home", "house"], ["office", "Work", "briefcase"]].filter(([k]) => S.saved[k]);
  if (saved.length) items.push({ note: "Saved", head: true }, ...saved.map(([k, l, i]) => ({ r: { ...S.saved[k], name: l, area: S.saved[k].name }, ico: i })));
  if (S.recent.length) items.push({ note: "Recent", head: true }, ...S.recent.slice(0, 5).map((r) => ({ r, ico: "history" })));
  return items;
}
function pick(r) {
  speaker.unlock();
  net.send({ type: "navigate", place: r });
  ul.hidden = true;
  $("searchInput").value = ""; $("searchClear").hidden = true;
  $("searchInput").blur();
}
$("searchInput").onfocus = () => { if (!$("searchInput").value.trim()) showList(savedAndRecent()); };
$("searchInput").onblur = () => setTimeout(() => { ul.hidden = true; }, 150);
$("searchInput").oninput = () => {
  clearTimeout(searchTimer);
  const q = $("searchInput").value.trim();
  $("searchClear").hidden = !q;
  if (q.length < 2) { showList(q ? [] : savedAndRecent()); return; }
  showList([{ note: "Searching…" }]);
  searchTimer = setTimeout(async () => {
    if (searchAbort) searchAbort.abort();
    searchAbort = new AbortController();
    try {
      const qs = new URLSearchParams({ q, ...(S.pos ? { lat: S.pos[0], lng: S.pos[1] } : {}) });
      const res = await fetch(`/api/search?${qs}`, { signal: searchAbort.signal });
      if (!res.ok) throw new Error(res.status);
      const { results: rs } = await res.json();
      if ($("searchInput").value.trim() !== q) return;
      showList(rs.length ? rs.map((r) => ({ r, ico: "map-pin" })) : [{ note: `No match for “${q}”. Try a landmark or an area name.` }]);
    } catch (e) {
      if (e.name !== "AbortError") showList([{ note: "Search isn't reachable right now. Check your connection and try again." }]);
    }
  }, 300);
};
$("searchInput").onkeydown = (e) => {
  const lis = [...ul.querySelectorAll("li[role=option]")];
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    if (!lis.length) return;
    sel = (sel + (e.key === "ArrowDown" ? 1 : -1) + lis.length) % lis.length;
    lis.forEach((li, i) => li.setAttribute("aria-selected", String(i === sel)));
    lis[sel].scrollIntoView({ block: "nearest" });
  } else if (e.key === "Escape") { ul.hidden = true; $("searchInput").blur(); }
};
$("searchForm").onsubmit = (e) => {
  e.preventDefault();
  if (sel >= 0 && results[sel]) return pick(results[sel]);
  const q = $("searchInput").value.trim();
  if (q) { speaker.unlock(); net.send({ type: "navigate", query: q }); ul.hidden = true; $("searchInput").value = ""; $("searchClear").hidden = true; $("searchInput").blur(); }
};
$("searchClear").onclick = () => { $("searchInput").value = ""; $("searchClear").hidden = true; $("searchInput").focus(); showList(savedAndRecent()); };

// ------------------------------------------------------------------ boot
syncSettings();
renderHist();
renderQuick();
caption("Hi, I'm Geo. Tell me where we're going, or just say “Hey Geo”.");
setGeo("idle");
layoutSheet();
net.connect();
setTimeout(() => { if (!map.map.loaded() && map.loadFailed) toast("map", "The map couldn't load. Check your connection; Geo can still talk.", "warn", { ms: 8000 }); }, 9000);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
$("btnTrips").onclick = () => (trips.isOpen ? trips.close() : trips.open());
window.geo = { S, map, net, prefs, setSnap, trips }; // handy for debugging and the UI tests
