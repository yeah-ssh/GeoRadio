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
from collections import Counter

from .companies import Companies
from .director import P0, P1, P2, Director, Item
from .events import Events, spoken_time
from .flow import Flow
from .geo import LatLng, haversine, point_at, project
from .geocode import Geocoder
from .i18n import dist, kmh, maneuver, norm_lang, options_phrase, t, w
from .intents import (Intent, choose, classify, deadline_from, has_any, hazard_kind, is_report, note_text, ordinal,
                      wants_another, wants_more, yes_no, _norm)
from .jam import JamPace, JamTracker
from .journal import RECOMMEND, Journal, _ago
from .news import News
from .places import Places
from .prefs import Prefs
from .roadwatch import RoadWatch
from .sarvam import Sarvam
from .search import find_destination, tokens
from .segments import SEGMENTS, plan
from .traffic import OsrmProvider, Route, TomTomProvider, alt_name, detect, make_provider, same_path
from .weather import Weather
from .wiki import Wiki

log = logging.getLogger("georadio.session")
CHOICE_TOPICS = ["companies", "food", "news"]
# Commands answered instantly and deterministically; everything else goes to the LLM brain.
FAST_INTENTS = {"quiet", "stop_nav", "skip", "destination", "eta", "traffic", "nearby", "where", "companies",
                "news", "weather", "profile", "save_place", "other_route",
                "quiz", "story", "phrase", "note", "recall", "late", "deadline", "forget_trips"}
SOMETHING_ELSE = ["something else", "anything else", "kuch aur", "kuch or", "koi aur cheez", "कुछ और", "ಬೇರೆ ಏನಾದ್ರೂ",
                  "ಬೇರೆ ಏನಾದರೂ", "வேற ஏதாவது"]
RECALL_STOP = {"you", "suggested", "recommended", "told", "tell", "me", "about", "that", "the", "where", "was", "what",
               "did", "place", "which", "yesterday", "today", "hey", "geo", "take", "go", "to", "there", "a", "is",
               "mentioned", "of", "again", "one", "last", "time", "week", "jio"}
RECALL_TYPES = {"cafe": "food", "coffee": "food", "restaurant": "food", "eat": "food", "food": "food", "dosa": "food",
                "chai": "food", "tea": "food", "hotel": "food", "company": "company", "companies": "company",
                "office": "company", "startup": "company"}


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
    flow: Flow
    journal: Journal
    roadwatch: RoadWatch
    wiki: Wiki

    @classmethod
    def create(cls) -> "Services":
        client = httpx.AsyncClient()
        news = News(client)
        return cls(client, Sarvam(client), Places(client), Geocoder(client), news, Events(), Prefs(),
                   Companies(client, news), Weather(client), Flow(client), Journal(), RoadWatch(), Wiki(client))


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
        # Jam Sense + jam sessions
        self.jam_tracker = JamTracker(self._jam_pace())
        self.jam_open_due = False
        self.jam_opened_at = 0.0
        self.segment = None                   # the quiz / story / phrase that's running
        self._last_story = None
        self.jam_said_at = 0.0
        self.jam_offers = 0                   # extra offers made in this jam (Geo never nags)
        self.paused_segment = None            # ... or the one the clearing road interrupted
        self._flow_busy = False
        self._last_fix: Optional[tuple[float, LatLng]] = None
        self._last_tick = time.time()
        # Trip Journal
        self.trip: Optional[dict] = None
        self.last_recap: Optional[dict] = None
        self.deadline: Optional[datetime] = None
        self.late_warned = False
        # Road Watch
        self.speed_limit: Optional[int] = None
        self._over_since: Optional[float] = None
        self._limit_said: set = set()
        self._rw_said: set = set()            # cameras / hazards already announced
        self._rw_watch: dict = {}             # hazard id -> closest approach, to ask "still there?" after passing
        self._rw_near: tuple[float, list, list] = (0.0, [], [])
        self._rw_sent: Optional[tuple] = None
        self.demo_rw: dict = {"cameras": [], "reports": []}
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

    def _jam_pace(self) -> JamPace:
        demo = self.mode == "demo"
        return JamPace(open_after_s=self._pace("JAM_OPEN_AFTER_S"), stuck_kmh=config.STUCK_SPEED_KMH,
                       stuck_after_s=self._pace("STUCK_AFTER_S"), clear_kmh=12 if demo else config.JAM_CLEAR_KMH,
                       clear_after_s=self._pace("JAM_CLEAR_AFTER_S"), settle_s=8 if demo else 30,
                       flow_ratio=config.JAM_FLOW_RATIO, window_s=4 if demo else 12)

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
                "topic": p.get("topic") or p.get("seg"), "options": opts, "audio": audio}

    async def _play_item(self, item: Item, _start: bool) -> None:
        if item.pending:  # people answer before the question finishes ("haan" mid-sentence)
            self.pending = {**item.pending, "expires": time.time() + 60, "asked": time.time()}
            self.last_question = item
        self._log("geo", item.text)
        audio = None if self.voice_muted else await self.svc.sarvam.tts(item.text, item.lang)
        await self.send(self._say_msg(item, audio))

    def _log(self, who: str, text: str) -> None:
        self.log = (self.log + [{"who": who, "text": text, "ts": round(time.time())}])[-30:]
        if who in ("you", "geo") and text:
            self.trip_event(who, text=text[:600])  # the trip's conversation, for the Trips screen and recall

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
            if item and item.pending and msg.get("completed", True) and (
                    self.pending is None or self.pending.get("type") == item.pending.get("type")):
                self.pending = {**item.pending, "expires": time.time() + 30, "asked": time.time()}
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
            await self.finish_trip(arrived=False, speak=False)
            self.mode = mode
            self.reset_nav()
            self.greeted = False
            self.pending = None
            self.segment = self.paused_segment = None
            self.jam_tracker = JamTracker(self._jam_pace())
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
            try:  # the demo driver has done this commute before: "usual" times and a Trips history
                main, _ = self.provider.build()
                planned = main.travel_s / 60
                self.svc.journal.seed_demo(self.user, main.points, self.saved["home"], self.saved["office"],
                                           [planned - 5, planned - 4, planned - 6, planned - 5.5])
            except Exception:
                log.exception("demo seed failed")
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
        await self.finish_trip(arrived=False, speak=False)
        self.reset_nav()
        self.pending = None
        self.quiet_until = 0.0
        self.last_ask = 0.0
        self.said = {"companies": set(), "food": set()}
        self.segment = self.paused_segment = None
        self.jam_tracker = JamTracker(self._jam_pace())
        self.jam_open_due = False
        self.director.drop(lambda _i: True)
        self.deadline, self.late_warned = None, False
        self._rw_said, self._rw_watch, self._limit_said, self._rw_sent = set(), {}, set(), None
        self.pos = tuple(msg.get("start") or self.provider.data["start"])
        self.dest = dict(self.saved["office"])
        await self.poll_route(force=True)
        self._demo_roadwatch()
        self.start_trip()
        self.greeted = True
        self.say("greet_demo", P1, kind="greeting", dest=self.dest["name"],
                 eta=max(1, round(self.route.remaining_s(self.pos_m) / 60)))
        await self._send_roadwatch(force=True)

    def _demo_roadwatch(self) -> None:
        """Scripted like the Silk Board jam: a speed camera on Hosur Road before it, and a waterlogging
        report another driver left after it (so the demo shows the 'still there?' check)."""
        r = self.route
        jam_start = r.sections[0].start_m if r.sections else r.length_m * 0.4
        jam_end = r.sections[0].end_m if r.sections else r.length_m * 0.5
        cam = point_at(max(250.0, jam_start * 0.45), r.points, r.cum)
        wet = point_at(jam_end + (r.length_m - jam_end) * 0.45, r.points, r.cum)
        self.demo_rw = {
            "cameras": [{"id": "demo-cam", "lat": cam[0], "lng": cam[1], "kind": "speed", "limit": 40,
                         "source": "demo"}],
            "reports": [{"id": "demo-wet", "kind": "waterlogging", "lat": wet[0], "lng": wet[1], "heading": None,
                         "ts": time.time() - 1800, "user": "another-driver", "yes": 2, "no": 0,
                         "expires": time.time() + 3600}],
        }

    async def close(self) -> None:
        if self._task:
            self._task.cancel()
        try:
            await self.finish_trip(arrived=False, speak=False)
        except Exception:
            log.exception("could not close the trip")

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
        now = time.time()
        dt, self._last_tick = min(5.0, now - self._last_tick), now
        if self.pos and now - self._last_loc > 25:
            self._last_loc = now
            asyncio.create_task(self._send_locality())
        if self.nav_active:
            await self.poll_route()
        if self.pending and now > self.pending.get("expires", 1e18):
            if self.pending.get("type") == "topic_choice":
                self.jam_offers = 99  # an offer nobody answered: don't ask again in this jam
            self.pending = None
        await self.director.pump()
        await self.jam_tick(now, dt)
        self.companion_tick()
        self.late_tick()
        await self.trip_tick(now)
        if self.pos and now - self._rw_near[0] > 20:
            await self._send_roadwatch()
        await self.director.pump()

    async def _send_locality(self) -> None:
        loc = await self.svc.geocoder.reverse(self.pos)
        self.locality = loc or self.locality
        await self.send({"type": "locality", "name": loc.get("locality") or "", "road": loc.get("road") or ""})

    # ------------------------------------------------------------ location + navigation
    async def on_location(self, msg: dict) -> None:
        now = time.time()
        pos = (float(msg["lat"]), float(msg["lng"]))
        raw = msg.get("speed_kmh")
        if raw is None and self._last_fix and 0.5 < now - self._last_fix[0] < 15:
            # phone didn't report a speed: work it out from how far we moved (smoothed)
            v = haversine(self._last_fix[1], pos) / (now - self._last_fix[0]) * 3.6
            raw = 0.6 * self.speed_kmh + 0.4 * min(v, 150)
        self._last_fix = (now, pos)
        self.pos = pos
        self.speed_kmh = max(0.0, float(raw or 0))
        if msg.get("heading") is not None:
            self.heading = float(msg["heading"])
        if self.speed_kmh > 12:
            self.moved = True
        if self.speed_kmh < config.STUCK_SPEED_KMH:
            self.slow_since = self.slow_since or now
        else:
            self.slow_since = None
        if (msg.get("accuracy") or 0) < 80:
            self.jam_tracker.feed(now, self.speed_kmh)
        if self.trip is None and self.mode == "drive" and self.moved and self.speed_kmh > 12:
            self.start_trip()
        self.record_path()
        if not self.nav_active:
            self.check_roadwatch()
            await self.director.pump()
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
        self.check_roadwatch()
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
        self.jam_said_at = time.time()
        near = t("near", self.lang, place=ev.place) if ev.place else ""
        text = t("jam", self.lang, len=int(round(ev.length_m / 50) * 50), near=near,
                 clear=max(1, round(ev.clear_s / 60)))
        if self.alt is not None and not ev.inside and ev.alt_saves_s >= 180 and ev.alt_via:
            self.offered_at = time.time()
            self.trip_event("reroute_offer", via=ev.alt_via, saves_min=round(ev.alt_saves_s / 60))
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
            self.segment = self.paused_segment = None
            self.jam_open_due = False
            self.director.drop(lambda i: i.kind in ("companion", "segment"))
            self.say("arrived", P1, kind="arrived", dest=self.dest["name"])
            asyncio.create_task(self.send({"type": "arrived", "dest": self.dest}))
            asyncio.create_task(self._guarded(self.finish_trip(arrived=True, speak=True)))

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
        if self.trip is None:
            self.start_trip()
        else:
            self.svc.journal.set_dest(self.trip["id"], self.dest)
            self.trip["planned_s"] = r.travel_s
        self.trip_event("destination", name=self.dest["name"], km=info["km"], minutes=info["minutes"])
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
        was_done = self.arrived
        self.reset_nav()
        self.pending = None
        if self.mode == "demo" and not was_done:
            await self.finish_trip(arrived=False, speak=False)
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
        self.trip_event("reroute_yes", via=via)
        self.say("reroute_yes", P1, via=via or self.route.street_at(self.pos_m + 300) or "the new route")
        return via

    # ------------------------------------------------------------ the companion + Jam Sense
    def stuck(self) -> bool:
        if self.jam_tracker.stuck or self.jam is not None:
            return True
        return bool(self.moved and self.slow_since and time.time() - self.slow_since > self._pace("STUCK_AFTER_S"))

    def _may_talk(self) -> bool:
        return not (self.arrived or self.detached or self.chattiness == "quiet" or time.time() < self.quiet_until
                    or (not self.greeted and self.mode == "drive"))

    async def jam_tick(self, now: float, dt: float) -> None:
        """1 Hz: feed TomTom flow while slow, advance the jam state machine, react to transitions."""
        tr = self.jam_tracker
        if (self.mode == "drive" and self.pos and self.moved and self.speed_kmh < 20 and not self._flow_busy
                and now - tr.flow_at > config.FLOW_POLL_S and config.TOMTOM_API_KEY):
            self._flow_busy = True
            asyncio.create_task(self._fetch_flow(self.pos))
        ev = detect(self.route, self.alt, self.pos_m) if self.nav_active else None
        change = tr.update(now, ev, self.moved)
        if tr.stuck and self.trip:
            self.trip["jam_s"] += dt
            place = self._jam_place()
            if place:
                self.trip["jam_places"][place] += dt
        if change == "stuck":
            self.jam_open_due = True
            self.jam_offers = 0
            self.trip_event("jam_in", place=self._jam_place(), minutes=tr.minutes(), source=tr.source)
        elif change == "restuck":
            seg = self.paused_segment
            if seg is not None and not seg.done and self._may_talk() and not self.pending:
                self.ask(t("jam_restuck", self.lang, what=seg.pause_label()),
                         {"type": "topic_choice", "options": ["resume_" + seg.id]}, P1, kind="companion")
        elif change == "clearing":
            self.jam_open_due = False
            await self.jam_clearing()
            self.trip_event("jam_out", minutes=round((now - tr.entered_at) / 60, 1))
        elif change == "clear":
            self.jam_opened_at, self.jam_offers = 0.0, 0
        if self.jam_open_due and tr.stuck:
            self.jam_open()

    async def _fetch_flow(self, p: LatLng) -> None:
        try:
            f = await self.svc.flow.at(p)
            self.jam_tracker.set_flow(time.time(), f)
        finally:
            self._flow_busy = False

    def _jam_place(self) -> Optional[str]:
        if not self.pos:
            return None
        ev = self.jam
        if ev is not None and getattr(ev, "place", None):
            near = self.svc.geocoder.nearest_locality(self.pos, within_m=1500)
            return near or ev.place
        return (self.svc.geocoder.nearest_locality(self.pos, within_m=1500)
                or (self.route.street_at(self.pos_m) if self.route else None) or self.locality.get("road"))

    def _usual_line(self) -> str:
        """' That's about 6 minutes worse than your usual.' (needs 2+ past trips to this destination)."""
        if not (self.nav_active and self.trip):
            return ""
        u = self.svc.journal.usual(self.user, self.mode, self.dest, exclude=self.trip["id"])
        if not u:
            return ""
        if self.mode == "demo":
            total = (self.trip.get("planned_s") or self.route.travel_s) / 60
        else:
            total = (time.time() - self.trip["started"] + self.route.remaining_s(self.pos_m)) / 60
        d = round(total - u["minutes"])
        self.trip["usual_min"] = u["minutes"]
        if d >= 3:
            return t("jam_usual_worse", self.lang, d=d)
        if d <= -3:
            return t("jam_usual_better", self.lang, d=-d)
        return ""

    def jam_open(self) -> None:
        """The self-starter: the road turned red under us, so Geo starts the conversation."""
        now = time.time()
        if not self._may_talk():
            return
        if self.segment is not None and not self.segment.done:
            self.jam_open_due = False  # already doing something together
            return
        p = self.pending
        if p is not None:
            if p.get("type") in ("reroute", "pick_place", "destination", "hazard_confirm", "late_msg",
                                 "confirm_forget", "note", "report_kind"):
                return  # let the driver answer that first
            if now - p.get("asked", now) < 15:
                return
            self.pending = None  # a stale offer nobody answered: replace it
        if self.director.talking or self.director.queued() or self.director.idle_for() < 1.5:
            return
        self.jam_open_due = False
        tr = self.jam_tracker
        place = self._jam_place()
        near = t("jam_near", self.lang, place=place) if place else ""
        heads_up = self.jam is not None and self.jam.key in self.announced and now - self.jam_said_at < 150
        mins = tr.minutes()
        if heads_up:
            head = ""  # the traffic heads-up a moment ago already said where and how long
        elif mins and tr.source in ("route", "flow"):
            head = t("jam_open", self.lang, near=near, min=mins)
        else:
            head = t("jam_open_nomin", self.lang, near=near)
        opts = plan(self, tr.clear_s or 300)
        text = (head + self._usual_line() + t("jam_offer", self.lang, opts=options_phrase(opts, self.lang))).strip()
        self.last_ask = self.jam_opened_at = now
        self.declined_at = 0
        self.ask(text, {"type": "topic_choice", "options": opts}, P1, kind="companion")

    async def jam_clearing(self) -> None:
        """Traffic is moving again: wrap up long segments, park them for the next jam, eyes on the road."""
        self.director.drop(lambda i: i.priority >= P2 or i.kind in ("companion", "segment"))
        cur = self.director.current
        seg = self.segment if self.segment is not None and not self.segment.done else None
        if seg is None and cur is not None and cur.kind == "segment" and len(cur.text) > 160 \
                and self._last_story is not None:
            seg = self._last_story
            seg.done = False  # interrupted mid-story: offer the rest next time
        if self.pending and self.pending.get("type") in ("topic_choice", "segment", "followup"):
            self.pending = None
        talking_long = cur is not None and cur.kind in ("segment", "companion")
        if talking_long:
            await self.director.interrupt()
        if seg is not None:
            self.paused_segment, self.segment = seg, None
            self.say(t("jam_pause", self.lang, what=seg.pause_label()), P1, raw=True, kind="nav", ttl_s=15)
        elif talking_long:
            self.say("jam_clearing", P1, kind="nav", ttl_s=15)

    def companion_tick(self) -> None:
        """One gentle second offer later in the same jam (or right after the driver declined a reroute).
        The first offer in a jam is the Jam Sense opener; an offer nobody answered is never repeated."""
        now = time.time()
        if (self.pending or self.director.talking or self.director.queued() or not self._may_talk()
                or self.jam_open_due or (self.segment is not None and not self.segment.done)):
            return
        just_declined = 0 < now - self.declined_at < 120
        in_jam = self.stuck() and self.jam_offers < 1
        if not (in_jam or just_declined):
            return
        gap = self._pace("JAM_REOFFER_S") if self.jam_opened_at else self._pace("COMPANION_ASK_GAP_S")
        if (self.director.idle_for() < self._pace("COMPANION_QUIET_S")
                or now - self.last_ask < gap * (0.5 if self.chattiness == "chatty" else 1)):
            return
        self.last_ask = now
        self.declined_at = 0
        self.jam_offers += 1 if in_jam else 0
        tr = self.jam_tracker
        opts = plan(self, tr.clear_s or 300)
        ev = detect(self.route, None, self.pos_m) if self.route else None
        mins = round(ev.clear_s / 60) if ev else tr.minutes()
        if in_jam and self.jam_opened_at:
            text = t("jam_reoffer", self.lang, opts=options_phrase(opts, self.lang))
        else:
            key = "companion_ask" if mins >= 2 else "companion_ask_slow"
            text = t(key, self.lang, min=mins, opts=options_phrase(opts, self.lang))
        self.ask(text, {"type": "topic_choice", "options": opts}, P2)

    def companion_menu(self) -> None:
        opts = plan(self, self.jam_tracker.clear_s or 300)
        self.ask(t("jam_reoffer", self.lang, opts=options_phrase(opts, self.lang)).split(". ", 1)[-1],
                 {"type": "topic_choice", "options": opts}, P1, kind="companion")

    async def offer(self, topic: str) -> None:
        self.last_ask = time.time()
        if topic.startswith("resume"):
            seg = self.paused_segment
            self.paused_segment = None
            if seg is None:
                topic = topic.split("_", 1)[-1] if "_" in topic else "quiz"
            else:
                self.segment = None if seg.id == "story" else seg
                await seg.resume()
                return
        self.svc.prefs.bump(self.user, topic, 0.5, "chose")
        if topic in SEGMENTS:
            if self.paused_segment is not None and self.paused_segment.id == topic:
                self.paused_segment = None
            seg = SEGMENTS[topic](self)
            self.segment = None if topic == "story" else seg
            if topic == "story":
                self._last_story = seg
            await seg.start()
        elif topic == "companies":
            await self.company_next()
        elif topic == "food":
            await self.food_next()
        else:
            await self.news_next()

    def _nothing(self) -> None:
        self.ask(t("nothing_found", self.lang), {"type": "topic_choice", "options": CHOICE_TOPICS})

    def _where(self, c: dict) -> str:
        if c.get("ahead_m") and c.get("side"):
            return t("where_ahead", self.lang, dist=dist(c["ahead_m"], self.lang), side=w(c["side"], self.lang))
        d = c.get("distance_m")
        if d is None and self.pos and c.get("lat") is not None:
            d = haversine(self.pos, (c["lat"], c["lng"]))
        return t("where_away", self.lang, dist=dist(d, self.lang)) if d is not None and d < 5000 else ""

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
        self.trip_event(RECOMMEND, type="company", name=c["name"], lat=c.get("lat"), lng=c.get("lng"))
        if self.trip is not None and c["name"] not in self.trip["heard"]:
            self.trip["heard"].append(c["name"])
        if c.get("lat") is not None:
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
        self.trip_event(RECOMMEND, type="food", category=c, name=best.name, lat=best.lat, lng=best.lng)
        if self.trip is not None:
            self.trip["recs"].append({"name": best.name, "lat": best.lat, "lng": best.lng, "type": "food"})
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
        intent = classify(text)
        ptype = (self.pending or {}).get("type")
        # a hazard or a note is said in passing, mid-anything: handle it and keep the open question
        if ptype not in ("report_kind", "hazard_confirm", "note"):
            if is_report(text):
                self.report_hazard(hazard_kind(text))
                return
            if intent and intent.name in ("note", "forget_trips"):
                await self.run_intent(intent, text)
                return
        seg = self.segment
        if self.pending and await self.resolve_pending(text):
            return
        self.pending = None
        if intent and intent.name in FAST_INTENTS:
            await self.run_intent(intent, text)
        else:
            answer = await self.brain.ask(text)
            if answer:
                if answer.rstrip().endswith("?"):
                    self.ask(answer, {"type": "followup", "topic": "chat"}, P1, kind="answer")
                else:
                    self.say(answer, P1, raw=True)
            elif intent:
                await self.run_intent(intent, text)
            else:
                self.say("not_understood", P1)
        # the driver asked something else mid-quiz: answer it, then go back to the question
        if seg is not None and seg is self.segment and not seg.done and self.pending is None:
            await seg.resume()

    async def resolve_pending(self, text: str) -> bool:
        """Interpret a reply to Geo's last question. Returns False if it wasn't an answer to it."""
        p = self.pending
        typ = p["type"]
        yn = yes_no(text)
        intent = classify(text)
        quiet = bool(intent and intent.name == "quiet")
        if typ == "segment":
            seg = self.segment
            if seg is None or seg.id != p.get("seg"):
                return False
            self.pending = None
            if await seg.reply(text):
                return True
            self.pending = p
            return False
        if typ == "hazard_confirm":
            if yn is None:
                return False
            self.pending = None
            self.confirm_hazard(p["id"], yn)
            return True
        if typ == "report_kind":
            kind = hazard_kind(text)
            self.pending = None
            if kind:
                self.report_hazard(kind)
                return True
            if yn is False or quiet:
                self.say("ok", P1)
                return True
            return False
        if typ == "note":
            self.pending = None
            if yn is False or quiet:
                self.say("ok", P1)
            else:
                self.add_note(note_text(text) or text)
            return True
        if typ == "late_msg":
            if yn is None:
                return False
            self.pending = None
            if yn:
                await self.send({"type": "share_draft", "text": p["text"], "title": "Running late"})
                self.trip_event("late_msg", text=p["text"])
                self.say("late_ready", P1)
            else:
                self.say("ok", P1)
            return True
        if typ == "confirm_forget":
            if yn is None:
                return False
            self.pending = None
            if yn:
                self.svc.journal.delete(self.user)
                self.trip = None
                await self.send({"type": "trips_changed"})
                self.say("forget_done", P1)
            else:
                self.say("ok", P1)
            return True
        if typ == "recall_company":
            if yn is None and not wants_more(text):
                return False
            self.pending = None
            if yn is False:
                self.say("ok", P1)
            else:
                await self.company_detail({"name": p["name"], "lat": p.get("lat"), "lng": p.get("lng")})
            return True
        if typ == "reroute":
            if yn is None:
                return False
            self.pending = None
            if yn:
                await self.accept_reroute(p.get("via"))
            else:
                self.declined_at = time.time()
                self.trip_event("reroute_no", via=p.get("via"))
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
            opts = p.get("options") or CHOICE_TOPICS
            idx = ordinal(text)
            pick = opts[idx] if idx is not None and idx < len(opts) else choose(text)
            if pick == "resume" or (pick and "resume_" + pick in opts):
                pick = next((o for o in opts if o.startswith("resume_")), None) or pick
            if pick == "resume":
                pick = "quiz"
            if pick:
                self.pending = None
                await self.offer(pick)
                return True
            if yn is True:
                self.pending = None
                await self.offer(opts[0])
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
            if has_any(_norm(text), SOMETHING_ELSE):
                self.pending = None
                self.companion_menu()
                return True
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
                        self.trip_event("accepted", type="food", name=p["place"]["name"])
                        self.say("poi_yes", P1)
                    else:
                        await self.food_next()
                    return True
            elif topic == "news":
                if yn is True or wants_another(text) or wants_more(text):
                    self.pending = None
                    await self.news_next()
                    return True
            elif topic in SEGMENTS:
                if yn is True or wants_another(text) or wants_more(text) or pick == topic:
                    self.pending = None
                    await self.offer(topic)
                    return True
            return False
        return False

    async def run_intent(self, it: Intent, text: str = "") -> None:
        if it.name == "quiet":
            self.quiet_until = time.time() + 900
            self.segment = None
            self.jam_open_due = False
            await self.director.interrupt()
            self.say("quiet_ack", P1)
        elif it.name == "stop_nav":
            await self.stop_navigation()
        elif it.name == "skip":
            await self.director.interrupt()
            self.pending = None
            self.segment = None
            self.say("ok", P1, ttl_s=8)
        elif it.name in ("quiz", "story", "phrase"):
            await self.offer(it.name)
        elif it.name == "note":
            note = note_text(text)
            if note and len(note) > 1:
                self.add_note(note)
            else:
                self.ask(t("note_what", self.lang), {"type": "note"}, P1)
        elif it.name == "recall":
            await self.recall(text)
        elif it.name in ("late", "deadline"):
            await self.running_late(text, set_only=it.name == "deadline")
        elif it.name == "forget_trips":
            self.ask(t("forget_confirm", self.lang), {"type": "confirm_forget"}, P1)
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
        self.trip_event(RECOMMEND, type="place", category=cat, name=p["name"], lat=p["lat"], lng=p["lng"])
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

    # ------------------------------------------------------------ Trip Journal
    def start_trip(self) -> None:
        if self.trip is not None or not self.pos:
            return
        origin = {"name": self.locality.get("locality") or self.svc.geocoder.nearest_locality(self.pos, within_m=3000)
                  or "", "lat": self.pos[0], "lng": self.pos[1]}
        if self.mode == "demo":
            origin["name"] = self.saved.get("home", {}).get("name", origin["name"])
        tid = self.svc.journal.start(self.user, self.mode, origin, self.dest)
        self.trip = {"id": tid, "started": time.time(), "km": 0.0, "last": self.pos, "seq": 0, "jam_s": 0.0,
                     "jam_places": Counter(), "heard": [], "recs": [], "notes": [], "quiz": None, "reports": 0,
                     "alerts": 0, "last_move": time.time(), "origin": origin,
                     "planned_s": self.route.travel_s if self.route else None}
        self.svc.journal.path(tid, 0, self.pos, self.speed_kmh, False)

    def trip_event(self, kind: str, **payload) -> None:
        tr = self.trip
        if tr is None:
            return
        try:
            self.svc.journal.event(tr["id"], kind, self.pos, **payload)
        except Exception:
            log.exception("journal write failed")
        if kind == "quiz":
            tr["quiz"] = {"score": payload.get("score", 0), "total": payload.get("total", 0)}
        elif kind == "report":
            tr["reports"] += 1
        elif kind == "alert":
            tr["alerts"] += 1

    def record_path(self) -> None:
        tr = self.trip
        if tr is None or not self.pos:
            return
        d = haversine(tr["last"], self.pos)
        if self.speed_kmh > 3:
            tr["last_move"] = time.time()
        if d < 40:
            return
        if d < 2000:  # ignore GPS teleports
            tr["km"] += d / 1000
        tr["last"] = self.pos
        tr["seq"] += 1
        self.svc.journal.path(tr["id"], tr["seq"], self.pos, self.speed_kmh, self.jam_tracker.stuck)

    async def trip_tick(self, now: float) -> None:
        tr = self.trip
        if tr is None or self.mode != "drive" or self.nav_active:
            return
        if now - tr["last_move"] > config.TRIP_IDLE_END_S:  # free drive: parked for a while = the trip is over
            await self.finish_trip(arrived=False, speak=False)

    def _demo_jam_minutes(self) -> float:
        r = self.route
        if not r:
            return 0.0
        return sum(sec.traverse_s for sec in r.sections if sec.speed_kmh < 12) / 60

    async def finish_trip(self, arrived: bool, speak: bool) -> Optional[dict]:
        tr, self.trip = self.trip, None
        if tr is None:
            return None
        now = time.time()
        demo = self.mode == "demo"
        minutes = (tr.get("planned_s") or 0) / 60 if demo and arrived else (now - tr["started"]) / 60
        if not arrived and (tr["km"] < 0.3 or minutes < 1.5 or demo):
            self.svc.journal.discard(tr["id"])  # a few metres, or an abandoned demo: not a trip
            return None
        km = tr["km"] if not demo else (self.route.length_m / 1000 if self.route else tr["km"])
        jam_min = self._demo_jam_minutes() if demo else tr["jam_s"] / 60
        worst = tr["jam_places"].most_common(1)[0][0] if tr["jam_places"] else None
        if demo and jam_min and not worst:
            worst = "Silk Board"
        dest = self.dest if arrived else None
        usual = self.svc.journal.usual(self.user, self.mode, dest, exclude=tr["id"]) if dest else None
        notes = list(tr["notes"])
        recs = tr["recs"][-3:]
        card = {"minutes": max(1, round(minutes)), "km": round(km, 1), "jam_minutes": round(jam_min),
                "worst_jam": worst, "usual_minutes": round(usual["minutes"]) if usual else None,
                "heard": tr["heard"][-3:], "suggested": recs, "notes": notes, "quiz": tr["quiz"],
                "reports": tr["reports"], "alerts": tr["alerts"], "dest": (dest or {}).get("name"),
                "origin": tr["origin"].get("name")}
        spoken = self._recap_text(card)
        if not demo and speak:
            llm = await self.brain.recap({k: v for k, v in card.items() if k != "notes"})
            if llm:
                spoken = llm + (t("notes_readback", self.lang, notes="; ".join(notes)) if notes else "")
        self.svc.journal.finish(tr["id"], ended=now, km=km, minutes=minutes, jam_minutes=jam_min, worst_jam=worst,
                                arrived=arrived, recap_text=spoken, recap=card)
        self.last_recap = {"id": tr["id"], "text": spoken, "card": card}
        await self.send({"type": "trip_saved", "trip": self.last_recap})
        if speak:
            self.say(spoken + t("recap_saved", self.lang), P1, raw=True, kind="recap", ttl_s=60)
        return self.last_recap

    def _recap_text(self, c: dict) -> str:
        lang = self.lang
        jam = ""
        if c["jam_minutes"] >= 2:
            jam = (t("recap_jam", lang, jam=c["jam_minutes"], place=c["worst_jam"]) if c["worst_jam"]
                   else t("recap_jam_any", lang, jam=c["jam_minutes"]))
        usual = ""
        if c["usual_minutes"]:
            d = c["minutes"] - c["usual_minutes"]
            usual = t("recap_slower", lang, d=d) if d >= 3 else t("recap_faster", lang, d=-d) if d <= -3 else ""
        names = c["heard"] + [r["name"] for r in c["suggested"]]
        heard = t("recap_heard", lang, names=w("and", lang).join(names[:3])) if names else ""
        notes = t("notes_readback", lang, notes="; ".join(c["notes"])) if c["notes"] else ""
        if c.get("quiz") and c["quiz"].get("total"):
            heard += t("recap_quiz", lang, score=c["quiz"]["score"], n=c["quiz"]["total"])
        return t("recap", lang, min=c["minutes"], jam=jam, usual=usual, heard=heard, notes=notes)

    def city_names(self) -> list[str]:
        """Names an article about where we are should mention (Wikipedia geotags can be wrong)."""
        city = (self.locality or {}).get("city") or ""
        names = [city] if city else []
        if not city or city.lower() in ("bengaluru", "bangalore", "bengaluru urban", "bangalore urban"):
            names += ["Bengaluru", "Bangalore"]
        return names

    def trip_summaries(self, n: int = 5) -> list[dict]:
        out = []
        for tr in self.svc.journal.trips(self.user, self.mode, n):
            out.append({**tr, "when": _ago(tr["started"])})
        return out

    def add_note(self, note: str) -> None:
        note = note.strip()
        if not note:
            return
        if self.trip is None and self.pos:
            self.start_trip()
        if self.trip is not None:
            self.trip["notes"].append(note)
        self.trip_event("note", text=note)
        self.say("note_saved", P1, note=note)

    async def recall(self, text: str) -> None:
        """'Where was that cafe you suggested yesterday?' / 'take me to the place you suggested'."""
        words = [x for x in tokens(text) if x not in RECALL_STOP]
        query = " ".join(RECALL_TYPES.get(x, x) for x in words)
        recs = self.svc.journal.recommendations(self.user, 14, query) or self.svc.journal.recommendations(self.user, 14)
        if self.mode == "drive":
            recs = [r for r in recs if r.get("lat") is not None] or recs
        if not recs:
            self.say("recall_none", P1)
            return
        r = recs[0]
        when = r["when"][:1].upper() + r["when"][1:] if self.lang == "en" else r["when"]
        if r.get("type") == "company":
            self.ask(t("recall_company", self.lang, when=when, name=r["name"]),
                     {"type": "recall_company", "name": r["name"], "lat": r.get("lat"), "lng": r.get("lng")}, P1)
            return
        place = {"name": r["name"], "lat": r["lat"], "lng": r["lng"], "area": ""}
        go = has_any(_norm(text), ["take me", "go", "navigate", "chalo", "le chalo", "ले चलो", "ಕರ್ಕೊಂಡು", "போலாம்"])
        if go and r.get("lat") is not None:
            await self.start_navigation(place=place)
            return
        onway = t("recall_onway", self.lang, dest=r["on_way_to"]) if r.get("on_way_to") else ""
        self.ask(t("recall_place", self.lang, when=when, name=r["name"], onway=onway),
                 {"type": "pick_place", "options": [place]}, P1)

    # ------------------------------------------------------------ running late
    def _eta(self) -> Optional[datetime]:
        if not self.nav_active:
            return None
        return datetime.now() + timedelta(seconds=self.route.remaining_s(self.pos_m))

    async def running_late(self, text: str, set_only: bool = False) -> None:
        d = deadline_from(text)
        if d:
            self.deadline, self.late_warned = d, False
        eta = self._eta()
        if set_only and d:
            self.say("deadline_set", P1, time=spoken_time(d.strftime("%H:%M"), self.lang))
            if eta and (eta - d).total_seconds() > 180:
                self.late_tick(force=True)
            return
        if eta is None:
            self.ask(t("no_dest", self.lang), {"type": "destination"})
            return
        eta_s = spoken_time(eta.strftime("%H:%M"), self.lang)
        if self.deadline:
            late = round((eta - self.deadline).total_seconds() / 60)
            if late <= 1:
                self.say("late_fine", P1, eta=eta_s)
                return
            self._ask_late(eta, late)
            return
        msg = t("late_msg_eta", self.lang, eta=eta.strftime("%H:%M"))
        await self.send({"type": "share_draft", "text": msg, "title": "Running late"})
        self.trip_event("late_msg", text=msg)
        self.say("late_ready", P1)

    def _ask_late(self, eta: datetime, late: int) -> None:
        self.late_warned = True
        msg = t("late_msg", self.lang, late=late, eta=eta.strftime("%H:%M"))
        self.ask(t("late_ask", self.lang, eta=spoken_time(eta.strftime("%H:%M"), self.lang), late=late),
                 {"type": "late_msg", "text": msg}, P1, kind="late")

    def late_tick(self, force: bool = False) -> None:
        if not self.deadline or self.late_warned or not self.nav_active:
            return
        if not force and (self.pending or self.director.talking or self.director.queued()):
            return
        eta = self._eta()
        late = round((eta - self.deadline).total_seconds() / 60)
        if late >= 3:
            self._ask_late(eta, late)

    # ------------------------------------------------------------ Road Watch
    def _rw_items(self) -> tuple[list, list]:
        """Cameras and live hazard reports within ~3 km (refreshed every 20 s)."""
        now = time.time()
        if self.pos and (now - self._rw_near[0] > 20 or not self._rw_near[0]):
            if self.mode == "demo":
                cams, reps = self.demo_rw["cameras"], [r for r in self.demo_rw["reports"] if r["expires"] > now]
            else:
                cams = self.svc.roadwatch.cameras_near(self.pos)
                reps = self.svc.roadwatch.reports_near(self.pos)
            self._rw_near = (now, cams, reps)
        return self._rw_near[1], self._rw_near[2]

    async def _send_roadwatch(self, force: bool = False) -> None:
        if not self.pos:
            return
        self._rw_near = (0.0, [], [])
        cams, reps = self._rw_items()
        sig = (tuple(c["id"] for c in cams), tuple((r["id"], r["expires"] > time.time()) for r in reps))
        if not force and sig == self._rw_sent:
            return
        self._rw_sent = sig
        await self.send({"type": "roadwatch",
                         "cameras": [{k: c.get(k) for k in ("id", "lat", "lng", "kind", "limit")} for c in cams],
                         "hazards": [{k: r.get(k) for k in ("id", "kind", "lat", "lng", "yes")} for r in reps]})

    def check_roadwatch(self) -> None:
        if not self.pos:
            return
        now = time.time()
        route = self.route if self.nav_active else None
        # speed limit: the route's own limits, else the OSM road we're on
        limit = route.limit_at(self.pos_m) if route and route.limits else None
        if limit is None and self.mode == "drive" and self.speed_kmh > 5:
            limit = self.svc.roadwatch.limit_at(self.pos, self.heading if self.speed_kmh > 8 else None)
        if limit != self.speed_limit and (limit is not None or self.speed_kmh > 5):
            self.speed_limit = limit
            asyncio.create_task(self.send({"type": "limit", "kmh": limit}))
        if limit and self.speed_kmh > limit * config.SPEED_TOLERANCE:
            self._over_since = self._over_since or now
            stretch = (limit, round(self.pos_m / 800) if route else (round(self.pos[0] * 120), round(self.pos[1] * 120)))
            if now - self._over_since > 5 and stretch not in self._limit_said:
                self._limit_said.add(stretch)
                self.trip_event("alert", type="speed", limit=limit, speed=round(self.speed_kmh))
                self.say("speed_over", P0, kind="alert", limit=limit, ttl_s=8)
        else:
            self._over_since = None
        heading = self.heading if self.speed_kmh > 3 or route else None
        cams, reps = self._rw_items()
        horizon = 500 if self.speed_kmh > 40 else 350
        for c in cams:
            key = "cam:" + str(c["id"])
            if key in self._rw_said:
                continue
            ahead = self.svc.roadwatch.ahead_of(c, self.pos, heading, route, self.pos_m, horizon)
            if ahead is None or ahead < 60:
                continue
            self._rw_said.add(key)
            d = dist(ahead, self.lang)
            if c.get("kind") == "red_light":
                text = t("camera_red", self.lang, d=d, dist=d)
            else:
                lim = c.get("limit") or limit
                text = t("camera_ahead", self.lang, dist=d, limit=t("camera_limit", self.lang, limit=lim) if lim else "")
                if lim and self.speed_kmh > lim:
                    text = text.rstrip(".।") + t("camera_speed", self.lang, speed=kmh(self.speed_kmh, self.lang)) + "."
            self.trip_event("alert", type="camera", id=str(c["id"]))
            self.say(text, P0, kind="alert", raw=True, ttl_s=10)
        for r in reps:
            key = "hz:" + str(r["id"])
            if r.get("user") == self.user:
                continue  # your own report: no need to warn or ask you
            d_now = haversine(self.pos, (r["lat"], r["lng"]))
            if key not in self._rw_said:
                ahead = self.svc.roadwatch.ahead_of(r, self.pos, heading, route, self.pos_m, 600)
                if ahead is not None and ahead > 80:
                    self._rw_said.add(key)
                    self._rw_watch[key] = {"id": r["id"], "kind": r["kind"], "min": d_now, "asked": False}
                    self.say(t("hazard_ahead", self.lang, hazard=w("hz_" + r["kind"], self.lang),
                               dist=dist(ahead, self.lang)), P0, kind="alert", raw=True, ttl_s=10)
                continue
            watch = self._rw_watch.get(key)
            if not watch or watch["asked"]:
                continue
            watch["min"] = min(watch["min"], d_now)
            if watch["min"] < 120 and d_now > watch["min"] + 60:  # we've passed it: was it still there?
                watch["asked"] = True
                self.ask(t("hazard_still", self.lang, hazard=w("hzb_" + r["kind"], self.lang)),
                         {"type": "hazard_confirm", "id": r["id"], "kind": r["kind"]}, P1, kind="alert", ttl_s=40)

    def report_hazard(self, kind: Optional[str], speak: bool = True) -> Optional[dict]:
        if not kind:
            self.ask(t("report_what", self.lang), {"type": "report_kind"}, P1)
            return None
        if not self.pos:
            self.say("offline", P1)
            return None
        if self.mode == "demo":
            r = {"id": f"demo-{int(time.time() * 1000)}", "kind": kind, "lat": self.pos[0], "lng": self.pos[1],
                 "heading": self.heading, "ts": time.time(), "user": self.user, "yes": 0, "no": 0,
                 "expires": time.time() + 3600}
            self.demo_rw["reports"].append(r)
        else:
            r = self.svc.roadwatch.report(self.user, kind, self.pos, self.heading if self.speed_kmh > 3 else None)
        self.trip_event("report", hazard=kind)
        asyncio.create_task(self._send_roadwatch(force=True))
        if speak:
            self.say("report_saved", P1, hazard=w("hz_" + kind, self.lang))
        return r

    def confirm_hazard(self, rid, still_there: bool) -> None:
        if self.mode == "demo":
            for r in self.demo_rw["reports"]:
                if r["id"] == rid:
                    r["yes" if still_there else "no"] += 1
                    if not still_there:
                        r["expires"] = time.time()
        else:
            self.svc.roadwatch.confirm(int(rid), still_there)
        self.trip_event("hazard_confirm", id=str(rid), still_there=still_there)
        asyncio.create_task(self._send_roadwatch(force=True))
        self.say("hazard_yes" if still_there else "hazard_no", P1)
