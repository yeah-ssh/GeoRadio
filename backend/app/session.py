"""One driver's live session with Geo: location, navigation, traffic and the conversation.

Geo is a co-passenger, not a radio. It only speaks when:
  * something on the road matters (traffic ahead, a turn, a faster route, arrival)  -> P0
  * you asked it something                                                           -> P1
  * you're stuck / crawling and it has been quiet for a while: it ASKS what you'd
    like to hear about (companies around you, food, local news) and follows up      -> P2
Everything it offers ends in a question, and your answer decides what comes next.
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

import httpx

from . import config
from .companies import Companies
from .director import P0, P1, P2, Director, Item
from .events import Events, spoken_time
from .geo import LatLng, haversine, point_at, project
from .geocode import Geocoder
from .i18n import dist, maneuver, norm_lang, options_phrase, t, w
from .intents import Intent, choose, classify, ordinal, wants_another, wants_more, yes_no
from .news import News
from .places import Places
from .prefs import Prefs
from .sarvam import Sarvam
from .search import find_destination, tokens
from .traffic import OsrmProvider, Route, TomTomProvider, alt_name, detect, make_provider, same_path
from .weather import Weather

log = logging.getLogger("georadio.session")
CHOICE_TOPICS = ["companies", "food", "news"]
# Commands answered instantly and deterministically; everything else goes to the LLM brain.
FAST_INTENTS = {"quiet", "stop_nav", "skip", "destination", "eta", "traffic", "nearby", "where", "companies",
                "news", "weather", "profile", "save_place", "other_route"}


async def _drop(_msg: dict) -> None:  # socket gone: messages go nowhere until the phone reconnects
    return None


@dataclass
class Services:
    client: httpx.AsyncClient
    sarvam: Sarvam
    places: Places
    geocoder: Geocoder
    news: News
    events: Events
    prefs: Prefs
    companies: Companies
    weather: Weather

    @classmethod
    def create(cls) -> "Services":
        client = httpx.AsyncClient()
        news = News(client)
        return cls(client, Sarvam(client), Places(client), Geocoder(client), news, Events(), Prefs(),
                   Companies(client, news), Weather(client))


class Session:
    def __init__(self, svc: Services, send: Callable[[dict], Awaitable[None]]):
        self.svc = svc
        self._send = send
        self.user = "anon"
        self.lang = "en"
        self.mode = "drive"
        self.provider = make_provider(svc.client, "drive")
        self.pos: Optional[LatLng] = None
        self.speed_kmh = 0.0
        self.heading = 0.0
        self.moved = False
        self.slow_since: Optional[float] = None
        self.locality: dict = {}
        self.saved: dict[str, dict] = {}
        self.greeted = False
        self.pending: Optional[dict] = None
        self.director = Director(self._play_item, self._stop_item)
        self._task: Optional[asyncio.Task] = None
        self._talk_lock = asyncio.Lock()
        self._last_nav_sent = 0.0
        self._last_loc = 0.0
        self.quiet_until = 0.0
        self.last_ask = 0.0
        self.said: dict[str, set] = {"companies": set(), "food": set()}
        self.recent: list[dict] = []
        self.log: list[dict] = []            # conversation history, replayed after a reconnect
        self.last_question: Optional[Item] = None
        self.detached_at: Optional[float] = None
        self.chattiness = "normal"           # quiet | normal | chatty
        self.voice_muted = False
        self._notified: set[str] = set()
        self._fallback = None
        self.reset_nav()
        from .brain import Brain  # local import to avoid a cycle
        self.brain = Brain(self)

    def reset_nav(self) -> None:
        self.dest: Optional[dict] = None
        self.route: Optional[Route] = None
        self.alt: Optional[Route] = None
        self.pos_m = 0.0
        self.rerouted = False
        self.last_poll = 0.0
        self.announced: set[str] = set()
        self.clearing_said: set[str] = set()
        self.jam = None
        self.turns_cued: set[tuple] = set()
        self.off_route_n = 0
        self.last_recalc = 0.0
        self.offered_at = 0.0
        self.declined_at = 0.0
        self.poi_target: Optional[dict] = None
        self.arrived = False
        self.announcing = False  # true while Geo is setting up a new route (turn cues wait for the intro)
        self.cue_hold_until = 0.0
        self.others: list[Route] = []  # alternative routes the driver can pick

    @property
    def nav_active(self) -> bool:
        return self.dest is not None and self.route is not None and not self.arrived

    def _pace(self, name: str) -> float:
        """Pacing knobs; the compressed demo ride uses shorter ones."""
        return getattr(config, ("DEMO_" if self.mode == "demo" else "") + name)

    # ------------------------------------------------------------ transport
    async def send(self, msg: dict) -> None:
        try:
            await self._send(msg)
        except Exception as e:  # socket closed
            log.debug("send failed: %s", e)

    def attach(self, send: Callable[[dict], Awaitable[None]]) -> None:
        """A reconnecting phone takes over this session (route, open question and history survive)."""
        self._send = send
        self.detached_at = None
        self.director.current = None  # whatever was playing never reached the phone

    def detach(self, send) -> None:
        if self._send is send:
            self._send = _drop
            self.detached_at = time.time()

    @property
    def detached(self) -> bool:
        return self.detached_at is not None

    async def notice(self, key: str, text: str, level: str = "warn", once: bool = True) -> None:
        if once and key in self._notified:
            return
        self._notified.add(key)
        await self.send({"type": "notice", "key": key, "level": level, "text": text})

    def _say_msg(self, item: Item, audio) -> dict:
        p = item.pending or {}
        opts = p.get("options")
        if p.get("type") in ("pick_place", "pick_company"):
            opts = [{"name": o["name"], "area": o.get("area", "")} for o in opts]
        return {"type": "say", "id": item.id, "text": item.text, "lang": item.lang, "kind": item.kind,
                "priority": item.priority, "expect_reply": item.expect_reply, "asks": p.get("type"),
                "topic": p.get("topic"), "options": opts, "audio": audio}

    async def _play_item(self, item: Item, _start: bool) -> None:
        if item.pending:  # people answer before the question finishes ("haan" mid-sentence)
            self.pending = {**item.pending, "expires": time.time() + 60}
            self.last_question = item
        self._log("geo", item.text)
        audio = None if self.voice_muted else await self.svc.sarvam.tts(item.text, item.lang)
        await self.send(self._say_msg(item, audio))

    def _log(self, who: str, text: str) -> None:
        self.log = (self.log + [{"who": who, "text": text, "ts": round(time.time())}])[-30:]

    async def _stop_item(self, item_id: int) -> None:
        await self.send({"type": "stop_say", "id": item_id})

    def say(self, key_or_text: str, priority: int = P1, kind: str = "answer", raw: bool = False,
            **kw) -> Item:
        extra = {k: kw.pop(k) for k in ("expect_reply", "pending", "meta", "ttl_s", "topic") if k in kw}
        text = key_or_text if raw else t(key_or_text, self.lang, **kw)
        return self.director.enqueue(Item(priority, kind, text, self.lang, **extra))

    def ask(self, text: str, pending: dict, priority: int = P1, kind: str = "companion", **kw) -> Item:
        """Say something that ends in a question; the mic opens for the answer, no wake word needed."""
        return self.say(text, priority, kind=kind, raw=True, expect_reply=True, pending=pending, **kw)

    # ------------------------------------------------------------ lifecycle
    async def handle(self, msg: dict) -> None:
        typ = msg.get("type")
        if typ == "hello":
            await self.on_hello(msg)
        elif typ == "set_lang":
            self.lang = norm_lang(msg.get("lang"))
        elif typ == "location":
            await self.on_location(msg)
        elif typ == "ready":  # audio unlocked + first fix: Geo introduces itself once
            await self.greet()
        elif typ == "start_demo":
            await self.start_demo(msg)
        elif typ == "navigate":
            asyncio.create_task(self._guarded(self.start_navigation(
                query=msg.get("query"), place=msg.get("place"))))
        elif typ == "stop_nav":
            await self.stop_navigation(announce=not msg.get("quiet"))
        elif typ == "choose_route":
            await self.choose_route(int(msg.get("idx", 0)))
        elif typ == "save_place":
            await self.save_place(msg.get("label", "home"), msg.get("place"))
        elif typ == "set_prefs":
            self.set_prefs(msg)
        elif typ == "say_done":
            item = self.director.done(int(msg.get("id", -1)))
            if item and item.pending and msg.get("completed", True):
                self.pending = {**item.pending, "expires": time.time() + 30}
        elif typ == "barge_in":  # wake word heard while Geo was talking
            await self.director.interrupt()
        elif typ in ("utterance_audio", "utterance_text"):
            # conversation runs off the socket loop so slow lookups never block location updates
            asyncio.create_task(self._converse(msg))
            return
        await self.director.pump()

    async def _guarded(self, coro) -> None:
        try:
            await coro
            await self.director.pump()
        except Exception:
            log.exception("task failed")

    async def on_hello(self, msg: dict) -> None:
        self.user = str(msg.get("user_id") or "anon")[:64]
        self.lang = norm_lang(msg.get("lang"))
        self.set_prefs(msg.get("prefs") or {})
        mode = "demo" if msg.get("mode") == "demo" else "drive"
        resumed = mode == self.mode and (self.greeted or self.route is not None)
        if mode != self.mode:
            self.mode = mode
            self.reset_nav()
            self.greeted = False
            self.pending = None
            self.director.drop(lambda _i: True)
            await self.director.interrupt()
        if not resumed:
            self.provider = make_provider(self.svc.client, self.mode)
        info = {}
        if self.mode == "demo":
            d = self.provider.data
            self.saved = {"home": {"name": "BTM Layout", "lat": d["start"][0], "lng": d["start"][1]},
                          "office": {"name": "HSR Layout office", "lat": d["end"][0], "lng": d["end"][1]}}
            info = {"demo": {"start": d["start"], "end": d["end"]}}
        else:
            self._load_places()
        if self._task is None:
            self._task = asyncio.create_task(self._loop())
        await self.send({"type": "hello", "mode": self.mode, "features": config.features(), "resumed": resumed,
                         "saved": self.saved if self.mode == "drive" else {}, "recent": self.recent,
                         "history": self.log[-12:] if resumed else [], **info})
        if resumed:
            await self.replay()

    async def replay(self) -> None:
        """After a reconnect: put the route, the banner and Geo's open question back on the phone."""
        if self.route is not None and self.dest:
            await self.send(self._route_msg(force=True))
            await self.send(self.nav_status())
        q = self.last_question
        if self.pending and q is not None and q.pending and q.pending.get("type") == self.pending.get("type"):
            self.pending["expires"] = time.time() + 60
            await self.send({**self._say_msg(q, None), "replay": True})

    # ------------------------------------------------------------ saved + recent places, settings
    def _load_places(self) -> None:
        facts = self.svc.prefs.facts(self.user)
        self.saved = {}
        for k, v in facts.items():
            if k.startswith("place:"):
                try:
                    self.saved[k[6:]] = json.loads(v)
                except ValueError:
                    pass
        try:
            self.recent = json.loads(facts.get("recent", "[]"))
        except ValueError:
            self.recent = []

    async def save_place(self, label: str, place: Optional[dict] = None) -> None:
        label = "office" if label in ("work", "office") else "home"
        if place is None:
            if self.arrived and self.dest:
                place = self.dest
            elif self.pos:
                loc = await self.svc.geocoder.reverse(self.pos)
                place = {"name": loc.get("locality") or w(label, self.lang), "lat": self.pos[0], "lng": self.pos[1]}
            else:
                self.say("offline", P1)
                return
        place = {"name": place["name"], "lat": float(place["lat"]), "lng": float(place["lng"]),
                 "area": place.get("area") or ""}
        self.saved[label] = place
        if self.mode == "drive":
            self.svc.prefs.set_fact(self.user, f"place:{label}", json.dumps(place))
        self.say("place_saved", P1, label=w(label, self.lang))
        await self.send({"type": "saved", "saved": self.saved})

    def _add_recent(self, place: dict) -> None:
        if self.mode != "drive":
            return
        item = {k: place.get(k) for k in ("name", "area", "lat", "lng")}
        self.recent = ([item] + [r for r in self.recent if r.get("name") != item["name"]])[:6]
        self.svc.prefs.set_fact(self.user, "recent", json.dumps(self.recent))

    def set_prefs(self, p: dict) -> None:
        if p.get("chattiness") in ("quiet", "normal", "chatty"):
            self.chattiness = p["chattiness"]
        if "voice_muted" in p:
            self.voice_muted = bool(p["voice_muted"])

    async def greet(self) -> None:
        if self.greeted or self.mode != "drive":
            return
        self.greeted = True
        self.ask(t("greet_drive", self.lang), {"type": "destination"}, kind="greeting")

    async def start_demo(self, msg: dict) -> None:
        self.reset_nav()
        self.pending = None
        self.quiet_until = 0.0
        self.last_ask = 0.0
        self.said = {"companies": set(), "food": set()}
        self.pos = tuple(msg.get("start") or self.provider.data["start"])
        self.dest = dict(self.saved["office"])
        await self.poll_route(force=True)
        self.greeted = True
        self.say("greet_demo", P1, kind="greeting", dest=self.dest["name"],
                 eta=max(1, round(self.route.remaining_s(self.pos_m) / 60)))

    async def close(self) -> None:
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(1.0)
                await self.tick()
            except asyncio.CancelledError:
                return
            except Exception:
                log.exception("tick failed")

    async def tick(self) -> None:
        if self.pos and time.time() - self._last_loc > 25:
            self._last_loc = time.time()
            asyncio.create_task(self._send_locality())
        if self.nav_active:
            await self.poll_route()
        if self.pending and time.time() > self.pending.get("expires", 1e18):
            self.pending = None
        await self.director.pump()
        self.companion_tick()
        await self.director.pump()

    async def _send_locality(self) -> None:
        loc = await self.svc.geocoder.reverse(self.pos)
        self.locality = loc or self.locality
        await self.send({"type": "locality", "name": loc.get("locality") or "", "road": loc.get("road") or ""})

    # ------------------------------------------------------------ location + navigation
    async def on_location(self, msg: dict) -> None:
        self.pos = (float(msg["lat"]), float(msg["lng"]))
        self.speed_kmh = max(0.0, float(msg.get("speed_kmh") or 0))
        if msg.get("heading") is not None:
            self.heading = float(msg["heading"])
        if self.speed_kmh > 12:
            self.moved = True
        if self.speed_kmh < config.STUCK_SPEED_KMH:
            self.slow_since = self.slow_since or time.time()
        else:
            self.slow_since = None
        if not self.nav_active:
            return
        self.pos_m, off_by, _ = project(self.pos, self.route.points, self.route.cum)
        if self.mode == "drive" and off_by > 60 and (msg.get("accuracy") or 0) < 50:
            self.off_route_n += 1
            if self.off_route_n >= 3 and time.time() - self.last_recalc > 20:
                self.last_recalc = time.time()
                self.off_route_n = 0
                self.say("recalculating", P0, kind="nav", ttl_s=8)
                self.route = None  # take whatever the router says is best from here
                asyncio.create_task(self._guarded(self.poll_route(force=True)))
                return
        else:
            self.off_route_n = 0
        self.check_traffic()
        self.check_turns()
        self.check_poi_reminder()
        self.check_arrival()
        if time.time() - self._last_nav_sent > 0.8 and self.route:
            self._last_nav_sent = time.time()
            await self.send(self.nav_status())
        await self.director.pump()

    def nav_status(self) -> dict:
        r = self.route
        nxt = r.next_instruction(self.pos_m)
        rem_s = r.remaining_s(self.pos_m)
        free_s = (r.length_m - self.pos_m) / r.free_mps if r.free_mps else rem_s
        return {"type": "nav", "pos_m": round(self.pos_m), "remaining_m": round(r.length_m - self.pos_m),
                "eta_min": max(1, round(rem_s / 60)),
                "arrive_at": (datetime.now() + timedelta(seconds=rem_s)).strftime("%H:%M"),
                "delay_min": max(0, round((rem_s - free_s) / 60)),
                "next": {"maneuver": nxt.maneuver, "street": nxt.street, "message": nxt.message,
                         "dist_m": round(nxt.offset_m - self.pos_m), "offset_m": round(nxt.offset_m)} if nxt else None,
                "then": ({"maneuver": nx2.maneuver, "street": nx2.street}
                         if nxt and (nx2 := r.next_instruction(nxt.offset_m + 1)) and nx2.offset_m - nxt.offset_m < 400
                         else None),
                "street": r.street_at(self.pos_m), "dest": self.dest["name"] if self.dest else None}

    async def fetch_routes(self) -> list[Route]:
        dest = (self.dest["lat"], self.dest["lng"])
        try:
            if hasattr(self.provider, "all_routes"):
                return await self.provider.all_routes(self.pos, dest)
            main, alt = await self.provider.routes(self.pos, dest, self.rerouted)
            return [main] + ([alt] if alt else [])
        except Exception as e:
            if not isinstance(self.provider, TomTomProvider):
                raise
            # TomTom down or out of free quota: keep navigating without live traffic
            log.warning("TomTom failed (%s); falling back to OSRM", e)
            await self.notice("traffic_down", "Live traffic is unavailable right now. Routing still works, "
                                              "but without traffic delays.")
            self._fallback = self._fallback or OsrmProvider(self.svc.client)
            main, _ = await self._fallback.routes(self.pos, dest)
            return [main]

    def _route_msg(self, force: bool = False) -> dict:
        alts = []
        for r in self.others:
            alts.append({**r.to_client(), "via": alt_name(self.route, r),
                         "minutes": max(1, round(r.travel_s / 60)), "km": round(r.length_m / 1000, 1)})
        main = self.route.to_client()
        main.update({"via": self.route.street_at(min(self.route.length_m / 2, self.pos_m + 2000)),
                     "minutes": max(1, round(self.route.remaining_s(self.pos_m) / 60)),
                     "km": round((self.route.length_m - self.pos_m) / 1000, 1)})
        return {"type": "route", "main": main, "alt": alts[0] if alts else None, "alts": alts,
                "dest": self.dest, "rerouted": self.rerouted, "replay": force}

    async def poll_route(self, force: bool = False) -> None:
        if not self.pos or not self.dest:
            return
        gap = 3 if self.mode == "demo" else config.ROUTE_POLL_S
        if not force and time.time() - self.last_poll < gap:
            return
        self.last_poll = time.time()
        try:
            routes = await self.fetch_routes()
        except Exception as e:
            log.warning("routing failed: %s", e)
            return
        if not routes or not self.dest or not self.pos:
            return
        # stay on the route the driver is on (incl. one they chose); the rest are alternatives
        cur = routes[0]
        if self.route is not None and self.mode == "drive":
            pos_m = project(self.pos, self.route.points, self.route.cum)[0]
            for r in routes:
                if same_path(self.route, r, pos_m):
                    cur = r
                    break
        others = sorted((r for r in routes if r is not cur), key=lambda r: r.travel_s)
        alt = others[0] if others and others[0].travel_s < cur.travel_s else None
        self.others = others
        changed = (self.route is None or abs(cur.length_m - self.route.length_m) > 5
                   or len(cur.sections) != len(self.route.sections)
                   or (alt is None) != (self.alt is None))
        cur.label = "main"
        if alt:
            alt.label = "alt"
        self.route, self.alt = cur, alt
        self.pos_m = project(self.pos, cur.points, cur.cum)[0]
        # never re-cue turns that are already behind us on this geometry
        self.turns_cued |= {(round(i.offset_m / 10), s) for i in cur.instructions for s in ("far", "near")
                            if i.offset_m <= self.pos_m + 30}
        if changed or force:
            await self.send(self._route_msg())
        self.check_faster_route()

    def check_traffic(self) -> None:
        ev = detect(self.route, self.alt, self.pos_m)
        self.jam = ev if ev and ev.inside else None
        if ev is None:
            return
        if ev.inside and ev.remaining_jam_m < 120 and ev.key not in self.clearing_said:
            self.clearing_said.add(ev.key)
            if ev.key in self.announced:
                self.say("clearing", P1, kind="traffic", ttl_s=20)
        if ev.key in self.announced or ev.delay_s < 120 or ev.remaining_jam_m < 200:
            return
        self.announced.add(ev.key)
        near = t("near", self.lang, place=ev.place) if ev.place else ""
        text = t("jam", self.lang, len=int(round(ev.length_m / 50) * 50), near=near,
                 clear=max(1, round(ev.clear_s / 60)))
        if self.alt is not None and not ev.inside and ev.alt_saves_s >= 180 and ev.alt_via:
            self.offered_at = time.time()
            self.ask(text + t("jam_alt", self.lang, via=ev.alt_via, saves=round(ev.alt_saves_s / 60)),
                     {"type": "reroute", "via": ev.alt_via}, P0, kind="traffic")
        else:
            self.declined_at = time.time()  # nothing to switch to: the companion may offer company sooner
            self.say(text + t("jam_fill", self.lang), P0, kind="traffic", raw=True)

    def check_faster_route(self) -> None:
        """A clearly faster route appeared because traffic changed: offer it, at most every 5 minutes."""
        if not self.alt or self.mode == "demo" or self.pending or time.time() - self.offered_at < 300:
            return
        saves = self.route.remaining_s(self.pos_m) - self.alt.travel_s
        via = alt_name(self.route, self.alt)
        if saves < 240 or not via:
            return
        self.offered_at = time.time()
        self.ask(t("faster_route", self.lang, via=via, saves=round(saves / 60)),
                 {"type": "reroute", "via": via}, P0, kind="traffic")

    def check_turns(self) -> None:
        if self.announcing or time.time() < self.cue_hold_until:
            return
        r, here = self.route, self.pos_m
        ins = [i for i in r.instructions if i.offset_m > here + 15 and i.maneuver != "DEPART"]
        if not ins:
            return
        nxt = ins[0]
        if nxt.maneuver.startswith("ARRIVE") or nxt.maneuver in ("STRAIGHT", "FOLLOW"):
            return
        action = maneuver(nxt.maneuver, self.lang)
        if not action:
            return
        ahead = nxt.offset_m - here
        fast = self.speed_kmh > 45
        far_lo, far_hi = (350, 900) if fast else (220, 600)
        stage = "far" if far_lo < ahead <= far_hi else "near" if ahead <= (160 if fast else 110) else None
        k = (round(nxt.offset_m / 10), stage)
        if stage is None or k in self.turns_cued:
            return
        self.turns_cued.add(k)
        if stage == "far" and nxt.maneuver.startswith(("KEEP", "BEAR")):
            return  # forks only need the close-up cue
        if stage == "near":
            self.turns_cued.add((k[0], "far"))
        else:  # skip the early cue when the previous maneuver was only just before this one
            prev = [i for i in r.instructions if i.offset_m <= here + 15]
            if prev and nxt.offset_m - prev[-1].offset_m < far_lo:
                return
        d = int(max(50, round(ahead / 50) * 50)) if stage == "far" else int(max(20, round(ahead / 10) * 10))
        then = ""
        if len(ins) > 1 and ins[1].offset_m - nxt.offset_m < 120:
            a2 = maneuver(ins[1].maneuver, self.lang)
            if a2 and ins[1].maneuver not in ("STRAIGHT", "FOLLOW") and not ins[1].maneuver.startswith("ARRIVE"):
                then = t("then", self.lang, action=a2)
        onto = t("onto", self.lang, street=nxt.street) if nxt.street else ""
        self.say("turn_cue", P0, kind="turn", d=dist(d, self.lang), action=action, onto=onto, then=then, ttl_s=12)

    def check_poi_reminder(self) -> None:
        p = self.poi_target
        if p and self.pos and haversine(self.pos, (p["lat"], p["lng"])) < 180:
            self.poi_target = None
            self.say("poi_close", P0, kind="poi", name=p["name"], side=w(p.get("side") or "left", self.lang))

    def check_arrival(self) -> None:
        if self.arrived or not self.route:
            return
        if self.route.length_m - self.pos_m < 50:
            self.arrived = True
            self.pending, self.jam, self.declined_at = None, None, 0.0
            self.director.drop(lambda i: i.kind == "companion")
            self.say("arrived", P1, kind="arrived", dest=self.dest["name"])
            asyncio.create_task(self.send({"type": "arrived", "dest": self.dest}))

    async def start_navigation(self, query: Optional[str] = None, place: Optional[dict] = None,
                               announce: bool = True) -> dict:
        if not self.pos:
            if announce:
                self.say("offline", P1)
            return {"error": "waiting for GPS location"}
        if place is None:
            q = (query or "").strip()
            if q.lower() in self.saved:
                place = self.saved[q.lower()]
            else:
                found = await find_destination(self.svc.client, self.svc.geocoder, q, self.pos)
                if not found:
                    if announce:
                        self.say("dest_unknown", P1, q=q)
                    return {"error": f"could not find {q}"}
                options = self._ambiguous(q, found)
                if options:
                    if not announce:
                        return {"ambiguous": [{"name": o["name"], "area": o.get("area"),
                                               "km_away": round((o.get("distance_m") or 0) / 1000, 1)} for o in options],
                                "note": "ask the driver which one, then call start_navigation with a more specific name"}
                    self.ask_which(options)
                    return {"asked": "which one"}
                place = found[0]
        self.reset_nav()
        self.announcing = True
        self.dest = {"name": place["name"], "lat": float(place["lat"]), "lng": float(place["lng"]),
                     "area": place.get("area") or ""}
        await self.poll_route(force=True)
        if not self.route:
            self.dest = None
            self.announcing = False
            if announce:
                self.say("dest_unknown", P1, q=place["name"])
            return {"error": "no route found"}
        r = self.route
        heavy = max((s for s in r.sections if s.delay_s >= 90), key=lambda s: s.delay_s, default=None)
        where = None
        if heavy:
            where = (self.svc.geocoder.nearest_locality(point_at(heavy.start_m, r.points, r.cum), within_m=1500)
                     or r.street_at(heavy.start_m))
        traffic = t("nav_heavy", self.lang, place=where) if where else t("nav_clear", self.lang)
        area = self.dest["area"]
        info = {"destination": self.dest["name"], "area": area, "km": round(r.length_m / 1000, 1),
                "minutes": max(1, round(r.travel_s / 60)), "heavy_traffic_near": where}
        if announce:
            show_area = area and area.lower() not in self.dest["name"].lower()
            self.say("nav_start", P1, kind="nav", dest=self.dest["name"],
                     area=t("nav_area", self.lang, area=area) if show_area else "",
                     km=info["km"], min=info["minutes"], traffic=traffic)
        self.announcing = False
        if self.pending and self.pending.get("type") in ("destination", "pick_place"):
            self.pending = None
        if not announce:
            self.cue_hold_until = time.time() + 6  # let the LLM's own answer go first
        self._add_recent(self.dest)
        await self.send(self.nav_status())
        return info

    def _ambiguous(self, q: str, found: list[dict]) -> list[dict]:
        """Several equally good matches far apart ("Phoenix mall": Whitefield or Rajajinagar?)."""
        qt = tokens(q)
        good = [f for f in found if qt and qt <= tokens(f"{f['name']} {f.get('area', '')}")]
        if len(good) < 2:
            return []
        a = good[0]
        far = [g for g in good[1:] if haversine((a["lat"], a["lng"]), (g["lat"], g["lng"])) > 2500]
        return [a] + far[:2] if far else []

    def _label(self, o: dict) -> str:
        area = o.get("area") or ""
        return o["name"] + (w("in", self.lang) + area if area and area.lower() not in o["name"].lower() else "")

    def ask_which(self, options: list[dict]) -> None:
        names = [self._label(o) for o in options]
        key = "which_one3" if len(names) == 3 else "which_one"
        self.ask(t(key, self.lang, a=names[0], b=names[1], c=names[2] if len(names) > 2 else ""),
                 {"type": "pick_place", "options": options}, kind="nav")

    async def choose_route(self, idx: int) -> None:
        """Driver picked an alternative (tap on the preview, or "take the other route")."""
        if not self.nav_active or not (0 <= idx < len(self.others)):
            self.say("no_other_route", P1)
            return
        new = self.others[idx]
        via = alt_name(self.route, new) or new.street_at(new.length_m / 2) or "the other road"
        self.others = [self.route] + [r for i, r in enumerate(self.others) if i != idx]
        self.route, self.alt, self.rerouted = new, None, True
        self.route.label = "main"
        self.pos_m = project(self.pos, new.points, new.cum)[0]
        self.turns_cued = {(round(i.offset_m / 10), s) for i in new.instructions
                           for s in ("far", "near") if i.offset_m <= self.pos_m + 30}
        await self.send(self._route_msg())
        await self.send(self.nav_status())
        self.say("route_chosen", P1, kind="nav", via=via, min=max(1, round(new.remaining_s(self.pos_m) / 60)))

    async def stop_navigation(self, announce: bool = True) -> None:
        self.reset_nav()
        self.pending = None
        await self.send({"type": "route", "main": None, "alt": None, "alts": [], "dest": None})
        if announce:
            self.say("nav_stopped", P1, kind="nav")

    async def accept_reroute(self, via: Optional[str] = None) -> Optional[str]:
        if not self.alt:
            self.say("no_traffic", P1)
            return None
        via = via or alt_name(self.route, self.alt)
        self.rerouted = True
        self.route, self.alt = self.alt, None
        self.route.label = "main"
        self.pos_m = project(self.pos, self.route.points, self.route.cum)[0]
        self.turns_cued = {(round(i.offset_m / 10), s) for i in self.route.instructions
                           for s in ("far", "near") if i.offset_m <= self.pos_m + 30}
        self.others = [r for r in self.others if r is not self.route]
        await self.send(self._route_msg())
        self.say("reroute_yes", P1, via=via or self.route.street_at(self.pos_m + 300) or "the new route")
        return via

    # ------------------------------------------------------------ the companion
    def stuck(self) -> bool:
        if self.jam is not None:
            return True
        return bool(self.moved and self.slow_since and time.time() - self.slow_since > self._pace("STUCK_AFTER_S"))

    def companion_tick(self) -> None:
        now = time.time()
        if (self.pending or self.director.talking or self.director.queued() or now < self.quiet_until
                or not self.greeted or self.arrived or self.detached or self.chattiness == "quiet"):
            return
        just_declined = 0 < now - self.declined_at < 120
        if not (self.stuck() or just_declined):
            return
        if (self.director.idle_for() < self._pace("COMPANION_QUIET_S")
                or now - self.last_ask < self._pace("COMPANION_ASK_GAP_S") * (0.5 if self.chattiness == "chatty" else 1)):
            return
        self.last_ask = now
        self.declined_at = 0
        scores = self.svc.prefs.scores(self.user)
        opts = sorted(CHOICE_TOPICS, key=lambda o: -scores.get(o, 0))
        ev = detect(self.route, None, self.pos_m) if self.route else None
        mins = round(ev.clear_s / 60) if ev else 0
        key = "companion_ask" if mins >= 2 else "companion_ask_slow"
        self.ask(t(key, self.lang, min=mins, opts=options_phrase(opts, self.lang)),
                 {"type": "topic_choice", "options": opts}, P2)

    async def offer(self, topic: str) -> None:
        self.last_ask = time.time()
        self.svc.prefs.bump(self.user, topic, 0.5, "chose")
        if topic == "companies":
            await self.company_next()
        elif topic == "food":
            await self.food_next()
        else:
            await self.news_next()

    def _nothing(self) -> None:
        self.ask(t("nothing_found", self.lang), {"type": "topic_choice", "options": CHOICE_TOPICS})

    def _where(self, c: dict) -> str:
        return (t("where_ahead", self.lang, dist=dist(c["ahead_m"], self.lang), side=w(c["side"], self.lang))
                if c.get("ahead_m") else t("where_away", self.lang, dist=dist(c["distance_m"], self.lang)))

    async def company_next(self) -> None:
        """A short list of companies along the way; the driver picks one to hear about."""
        if not self.pos:
            return
        comps = await self.svc.companies.nearby(self.pos, self.route, self.pos_m, exclude=self.said["companies"],
                                                limit=5)
        if not comps:
            self._nothing()
            return
        # Offer the ones worth hearing about: real news and a known story beat an anonymous office.
        profs = await asyncio.gather(*(self.svc.companies.profile(c["name"], self.lang) for c in comps),
                                     return_exceptions=True)
        def score(i: int) -> int:
            p = profs[i] if isinstance(profs[i], dict) else {}
            return 2 * bool(p.get("news")) + bool((p.get("about") or {}).get("summary"))
        best = sorted(range(len(comps)), key=lambda i: (-score(i), i))[:3]
        comps = [comps[i] for i in best]
        # then read them out in the order we'll pass them: on the route first, nearest first
        comps.sort(key=lambda c: (not c.get("ahead_m"), c.get("ahead_m") or c.get("distance_m") or 0))
        if len(comps) == 1:
            await self.company_detail(comps[0])
            return
        for c in comps:
            self.said["companies"].add(c["name"])
            await self.send({"type": "poi", "place": {"name": c["name"], "lat": c["lat"], "lng": c["lng"],
                                                      "category": "company"}})
        items = [t("company_item", self.lang, name=c["name"], where=self._where(c)) for c in comps]
        sep, last = {"hi": (", ", " और "), "kn": (", ", " ಮತ್ತು "), "ta": (", ", " மற்றும் ")}.get(self.lang, (", ", ", and "))
        listing = sep.join(items[:-1]) + last + items[-1]
        options = [{"name": c["name"], "area": self._where(c)} for c in comps]
        self.ask(t("company_options", self.lang, n=len(comps), list=listing),
                 {"type": "pick_company", "topic": "companies", "options": options, "comps": comps})

    async def company_detail(self, c: dict) -> None:
        self.said["companies"].add(c["name"])
        await self.send({"type": "poi", "place": {"name": c["name"], "lat": c["lat"], "lng": c["lng"],
                                                  "category": "company"}})
        prof = await self.svc.companies.profile(c["name"], self.lang)
        where = self._where(c)
        text = await self.brain.company_brief(c, prof, where)
        if not text:
            about = ""
            if prof.get("about"):
                a = prof["about"]
                about = (a.get("summary") or "").split(". ")[0].rstrip(".") + "." if self.lang == "en" and a.get("summary") \
                    else (a.get("description") or "")
            h = (prof.get("news") or [None])[0]
            news = t("in_news", self.lang, src=h["source"], title=h["title"].rstrip(".")) if h else ""
            text = t("company_brief", self.lang, name=c["name"], where=where,
                     about=(about.strip() + " ") if about else "", news=(news + " ") if news else "")
            text = re.sub(r"\s{2,}", " ", text)
        self.ask(text, {"type": "followup", "topic": "companies", "name": c["name"], "profile": prof})

    async def company_more(self, name: str, prof: dict) -> None:
        text = await self.brain.company_more(name, prof)
        if not text:
            heads = (prof.get("news") or [])[1:3]
            if not heads:
                text = t("no_more_news", self.lang)
            else:
                text = " ".join(t("news_item", self.lang, src=h["source"], title=h["title"].rstrip(".")) for h in heads)
                text += t("news_followup", self.lang)
        self.ask(text, {"type": "followup", "topic": "companies", "name": name, "profile": prof, "more_done": True})

    async def food_next(self) -> None:
        if not self.pos:
            return
        hour = datetime.now().hour
        cats = (["dosa", "coffee", "tea"] if hour < 11 else ["food", "dosa"] if hour < 16
                else ["tea", "coffee", "food"] if hour < 19 else ["food", "dosa"])
        best = None
        for c in dict.fromkeys(cats + ["food", "coffee"]):
            places = await self.svc.places.search(c, self.pos, self.route, self.pos_m, radius=2500)
            places = [p for p in places if p.name not in self.said["food"]]
            ahead = [p for p in places if p.ahead_m and 120 < p.ahead_m < 3000]
            near = [p for p in places if p.away_m < 1500]
            best = (ahead or near or [None])[0]
            if best:
                break
        if not best:
            self._nothing()
            return
        self.said["food"].add(best.name)
        await self.send({"type": "poi", "place": best.to_client()})
        place = {"name": best.name, "lat": best.lat, "lng": best.lng, "side": best.side}
        if best.ahead_m:
            text = t("food_offer", self.lang, name=best.name, dist=dist(best.ahead_m, self.lang),
                     side=w(best.side, self.lang))
        else:
            text = t("food_offer_away", self.lang, name=best.name, dist=dist(best.away_m, self.lang))
        self.ask(text, {"type": "followup", "topic": "food", "place": place, "ahead": bool(best.ahead_m)})

    async def news_next(self) -> None:
        loc = await self.svc.geocoder.reverse(self.pos) if self.pos else {}
        self.locality = loc or self.locality
        heads = await self.svc.news.headlines(self.lang, loc.get("locality"), loc.get("city") or "Bengaluru", "local")
        if not heads:
            self._nothing()
            return
        body = await self.brain.news_brief(heads, "local", loc.get("locality"))
        if not body:
            body = " ".join(t("news_item", self.lang, src=h.source, title=h.title.rstrip(".।")) for h in heads)
        intro = t("news_local", self.lang, loc=loc.get("locality") or "Bengaluru")
        self.ask(f"{intro} {body}{t('news_followup', self.lang)}",
                 {"type": "followup", "topic": "news", "headlines": [h.title for h in heads]},
                 meta={"links": [h.link for h in heads]})

    # ------------------------------------------------------------ conversation
    async def _converse(self, msg: dict) -> None:
        async with self._talk_lock:
            try:
                if msg["type"] == "utterance_audio":
                    await self.on_audio(msg)
                else:
                    await self.on_text(msg.get("text", ""), msg.get("lang"))
                await self.director.pump()
            except Exception:
                log.exception("conversation turn failed")
                self.say("not_understood", P1)
                await self.director.pump()
            finally:
                await self.send({"type": "turn_done"})

    async def on_audio(self, msg: dict) -> None:
        try:
            wav = base64.b64decode(msg["audio"])
        except Exception:
            return
        await self.send({"type": "thinking"})
        res = await self.svc.sarvam.stt(wav)
        if res is None:
            await self.send({"type": "stt_unavailable"})
            return
        text, lang = res
        if not text:
            self.say("not_understood", P1, ttl_s=10)
            return
        await self.on_text(text, lang)

    async def on_text(self, text: str, lang: Optional[str]) -> None:
        text = (text or "").strip()
        if not text:
            return
        if lang:
            self.lang = norm_lang(lang)
        self._log("you", text)
        await self.send({"type": "transcript", "who": "you", "text": text})
        await self.send({"type": "thinking"})
        # the driver talking always wins over whatever Geo was saying (except safety cues)
        if self.director.current and self.director.current.priority >= P1:
            await self.director.interrupt()
        self.director.drop(lambda i: i.priority >= P2)
        if self.pending and await self.resolve_pending(text):
            return
        self.pending = None
        intent = classify(text)
        if intent and intent.name in FAST_INTENTS:
            await self.run_intent(intent)
            return
        answer = await self.brain.ask(text)
        if answer:
            if answer.rstrip().endswith("?"):
                self.ask(answer, {"type": "followup", "topic": "chat"}, P1, kind="answer")
            else:
                self.say(answer, P1, raw=True)
        elif intent:
            await self.run_intent(intent)
        else:
            self.say("not_understood", P1)

    async def resolve_pending(self, text: str) -> bool:
        """Interpret a reply to Geo's last question. Returns False if it wasn't an answer to it."""
        p = self.pending
        typ = p["type"]
        yn = yes_no(text)
        intent = classify(text)
        quiet = bool(intent and intent.name == "quiet")
        if typ == "reroute":
            if yn is None:
                return False
            self.pending = None
            if yn:
                await self.accept_reroute(p.get("via"))
            else:
                self.declined_at = time.time()
                self.say("reroute_no", P1)
            return True
        if typ == "pick_company":
            comps = p.get("comps") or []
            idx = ordinal(text)
            if idx is None:
                tt = tokens(text)
                scored = [(len(tt & tokens(c["name"])), i) for i, c in enumerate(comps)]
                best = max(scored, default=(0, None))
                idx = best[1] if best[0] > 0 else None
            if idx is not None and idx < len(comps):
                self.pending = None
                await self.company_detail(comps[idx])
                return True
            pick = choose(text)
            if wants_another(text) or pick == "companies":
                self.pending = None
                await self.company_next()
                return True
            if pick:
                self.pending = None
                await self.offer(pick)
                return True
            if yn is True and comps:
                self.pending = None
                await self.company_detail(comps[0])
                return True
            if yn is False or quiet:
                self.pending = None
                self.say("ok", P1)
                return True
            return False
        if typ == "pick_place":
            opts = p.get("options") or []
            idx = ordinal(text)
            if idx is None:
                tt = tokens(text)
                scored = [(len(tt & tokens(f"{o['name']} {o.get('area', '')}")), i) for i, o in enumerate(opts)]
                best = max(scored, default=(0, None))
                idx = best[1] if best[0] > 0 else None
            if idx is None and yn is True:
                idx = 0
            if idx is not None and idx < len(opts):
                self.pending = None
                await self.start_navigation(place=opts[idx])
                return True
            if yn is False:
                self.pending = None
                self.say("ok", P1)
                return True
            return False
        if typ == "destination":
            if yn is False or quiet:
                self.pending = None
                self.say("quiet_ack", P1)
                return True
            if intent and intent.name != "destination" and intent.name in FAST_INTENTS:
                return False
            q = intent.query if intent and intent.name == "destination" and intent.query else text
            if intent and intent.place and intent.place in self.saved:
                self.pending = None
                await self.start_navigation(place=self.saved[intent.place])
                return True
            if len(q.split()) <= 7:
                self.pending = None
                await self.start_navigation(query=q)
                return True
            return False  # a whole sentence: let the brain work out where to go
        if typ == "topic_choice":
            pick = choose(text)
            if pick:
                self.pending = None
                await self.offer(pick)
                return True
            if yn is True:
                self.pending = None
                await self.offer(p.get("options", CHOICE_TOPICS)[0])
                return True
            if yn is False or quiet:
                self.pending = None
                self.quiet_until = time.time() + (120 if self.mode == "demo" else 600)
                self.say("quiet_ack", P1)
                return True
            return False
        if typ == "followup":
            topic = p.get("topic")
            if topic == "chat":
                return False  # free conversation: the brain has the history
            pick = choose(text)
            if pick and pick != topic and not wants_more(text):
                self.pending = None
                await self.offer(pick)
                return True
            if (yn is False and not wants_another(text)) or quiet:
                self.pending = None
                self.svc.prefs.bump(self.user, topic, -0.3, "followup_no")
                self.say("ok", P1)
                return True
            if topic == "companies":
                if wants_more(text) and not p.get("more_done"):
                    self.pending = None
                    await self.company_more(p["name"], p.get("profile") or {})
                    return True
                if yn is True or wants_another(text) or pick == "companies":
                    self.pending = None
                    self.svc.prefs.bump(self.user, "companies", 0.5, "followup_yes")
                    await self.company_next()
                    return True
            elif topic == "food":
                if wants_another(text):
                    self.pending = None
                    await self.food_next()
                    return True
                if yn is True or "remind" in text.lower() or "yaad" in text.lower():
                    self.pending = None
                    self.svc.prefs.bump(self.user, "food", 0.5, "followup_yes")
                    if p.get("ahead"):
                        self.poi_target = p["place"]
                        self.say("poi_yes", P1)
                    else:
                        await self.food_next()
                    return True
            elif topic == "news":
                if yn is True or wants_another(text) or wants_more(text):
                    self.pending = None
                    await self.news_next()
                    return True
            return False
        return False

    async def run_intent(self, it: Intent) -> None:
        if it.name == "quiet":
            self.quiet_until = time.time() + 900
            await self.director.interrupt()
            self.say("quiet_ack", P1)
        elif it.name == "stop_nav":
            await self.stop_navigation()
        elif it.name == "skip":
            await self.director.interrupt()
            self.pending = None
            self.say("ok", P1, ttl_s=8)
        elif it.name == "save_place":
            await self.save_place(it.place or "home")
        elif it.name == "other_route":
            if self.others:
                await self.choose_route(0)
            else:
                self.say("no_other_route", P1)
        elif it.name == "destination":
            target = self.saved.get(it.place) if it.place else None
            bare = (it.query or "").lower().strip() in ("home", "work", "office", "ghar", "my home", "my office")
            if it.place and not target and (bare or not it.query):
                self.say("place_unknown", P1, label=w(it.place, self.lang))
            elif target or it.query:
                await self.start_navigation(query=None if target else it.query, place=target)
            else:
                self.ask(t("no_dest", self.lang), {"type": "destination"})
        elif it.name == "eta":
            if it.place and it.place in self.saved and (not self.dest or self.dest["name"] != self.saved[it.place]["name"]):
                await self.start_navigation(place=self.saved[it.place], announce=False)
            d = self.eta_data()
            if "error" in d:
                self.ask(t("no_dest", self.lang), {"type": "destination"})
            else:
                self.say("eta", P1, min=d["minutes"], dest=d["destination"], time=spoken_time(d["arrive_at"], self.lang))
        elif it.name == "traffic":
            self.say_traffic()
        elif it.name == "nearby":
            await self.say_nearby(it.category)
        elif it.name == "where":
            await self.say_where()
        elif it.name == "companies":
            await self.offer("companies")
        elif it.name == "news":
            await self.offer("news")
        elif it.name == "weather":
            d = await self.weather_data()
            if "error" in d:
                self.say("not_understood", P1)
            else:
                self.say("weather", P1, now=d["now"], temp=d["temp_c"], rain=d["rain_chance_next_3h_pct"],
                         dest=t("weather_at", self.lang, dest=d["place"]) if d.get("place") else "")
        elif it.name in ("like", "dislike"):
            topic = it.topic or "local"
            self.svc.prefs.bump(self.user, topic, 2 if it.name == "like" else -2, "explicit")
            self.say("pref_like" if it.name == "like" else "pref_dislike", P1, topic=w(topic, self.lang))
        elif it.name == "profile":
            self.say_profile()

    # ------------------------------------------------------------ data helpers (rule path + LLM tools)
    def eta_data(self) -> dict:
        if not self.nav_active:
            return {"error": "no destination set"}
        s = self.route.remaining_s(self.pos_m)
        return {"destination": self.dest["name"], "minutes": max(1, round(s / 60)),
                "arrive_at": (datetime.now() + timedelta(seconds=s)).strftime("%H:%M"),
                "remaining_km": round((self.route.length_m - self.pos_m) / 1000, 1)}

    def traffic_data(self) -> dict:
        if not self.nav_active:
            return {"status": "no route yet; ask where they are going"}
        ev = detect(self.route, self.alt, self.pos_m, horizon_m=8000)
        if not ev:
            return {"status": "clear"}
        return {"status": "slow", "starts_in_m": round(ev.starts_in_m), "length_m": round(ev.length_m),
                "clear_minutes": round(ev.clear_s / 60), "near": ev.place, "inside_it_now": ev.inside,
                "faster_alternative_saves_minutes": round(ev.alt_saves_s / 60) if ev.alt_via else 0,
                "alternative_via": ev.alt_via}

    def say_traffic(self) -> None:
        d = self.traffic_data()
        if d["status"] != "slow":
            self.say("no_traffic", P1)
            return
        near = t("near", self.lang, place=d["near"]) if d.get("near") else ""
        text = t("jam", self.lang, len=int(round(d["length_m"] / 50) * 50), near=near, clear=max(1, d["clear_minutes"]))
        if d["faster_alternative_saves_minutes"] >= 3:
            self.ask(text + t("jam_alt", self.lang, via=d["alternative_via"], saves=d["faster_alternative_saves_minutes"]),
                     {"type": "reroute", "via": d["alternative_via"]}, P1, kind="traffic")
        else:
            self.say(text, P1, raw=True)

    async def nearby_data(self, category: str) -> dict:
        if not self.pos:
            return {"error": "no location yet"}
        places = await self.svc.places.search(category, self.pos, self.route, self.pos_m)
        if not places:
            return {"results": []}
        await self.send({"type": "poi", "place": places[0].to_client()})
        return {"category": category, "results": [
            {"name": p.name, "ahead_on_route_m": round(p.ahead_m) if p.ahead_m else None,
             "distance_m": round(p.away_m), "side": p.side, "lat": p.lat, "lng": p.lng} for p in places[:3]]}

    async def say_nearby(self, cat: str) -> None:
        d = await self.nearby_data(cat)
        res = d.get("results") or []
        if not res:
            self.say("nearby_none", P1, cat=w(cat, self.lang))
            return
        p = res[0]
        if p["ahead_on_route_m"]:
            self.poi_target = {"name": p["name"], "lat": p["lat"], "lng": p["lng"], "side": p["side"]}
            self.say("nearby_ahead", P1, cat=w(cat, self.lang), name=p["name"],
                     dist=dist(p["ahead_on_route_m"], self.lang), side=w(p["side"], self.lang))
        else:
            self.say("nearby_away", P1, cat=w(cat, self.lang), name=p["name"], dist=dist(p["distance_m"], self.lang))

    async def where_data(self) -> dict:
        if not self.pos:
            return {"error": "no location yet"}
        loc = await self.svc.geocoder.reverse(self.pos)
        road = (self.route.street_at(self.pos_m) if self.route else None) or loc.get("road")
        return {"locality": loc.get("locality"), "road": road, "city": loc.get("city")}

    async def say_where(self) -> None:
        d = await self.where_data()
        if d.get("road"):
            self.say("where", P1, road=d["road"], locality=d.get("locality") or "Bengaluru")
        else:
            self.say("where_noroad", P1, locality=d.get("locality") or "Bengaluru")

    async def weather_data(self) -> dict:
        if not self.pos:
            return {"error": "no location yet"}
        p = (self.dest["lat"], self.dest["lng"]) if self.dest else self.pos
        d = await self.svc.weather.at(p)
        return {**d, "place": self.dest["name"] if self.dest else None}

    def say_profile(self) -> None:
        likes, dislikes = self.svc.prefs.summary(self.user)
        if not likes and not dislikes:
            self.say("profile_empty", P1)
            return
        joiner = w("and", self.lang)
        like_s = joiner.join(w(x, self.lang) for x in likes) if likes else w("local", self.lang)
        dis_s = t("profile_dislikes", self.lang, x=joiner.join(w(x, self.lang) for x in dislikes)) if dislikes else ""
        self.say("profile", P1, likes=like_s, dislikes=dis_s)
