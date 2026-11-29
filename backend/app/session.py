"""One rider's live session: location, route, traffic, conversation and the radio timeline."""
from __future__ import annotations

import asyncio
import base64
import logging
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Awaitable, Callable, Optional

import httpx

from . import config
from .director import P0, P1, P2, P3, Director, Item
from .events import Events, spoken_time
from .geo import LatLng, destination, haversine, point_at, project
from .geocode import Geocoder
from .i18n import dist, norm_lang, part_of_day, t, w
from .intents import Intent, classify, yes_no
from .news import News
from .places import Places
from .prefs import Prefs
from .sarvam import Sarvam
from .traffic import Route, TrafficEvent, detect, make_provider

log = logging.getLogger("georadio.session")


@dataclass
class Services:
    client: httpx.AsyncClient
    sarvam: Sarvam
    provider: object
    places: Places
    geocoder: Geocoder
    news: News
    events: Events
    prefs: Prefs

    @classmethod
    def create(cls) -> "Services":
        client = httpx.AsyncClient()
        return cls(client, Sarvam(client), make_provider(client), Places(client), Geocoder(client),
                   News(client), Events(), Prefs())


class Session:
    def __init__(self, svc: Services, send: Callable[[dict], Awaitable[None]]):
        self.svc = svc
        self._send = send
        self.user = "anon"
        self.lang = "en"
        self.pos: Optional[LatLng] = None
        self.speed_kmh = 0.0
        self.heading = 0.0
        self.saved: dict[str, dict] = {}
        self.dest: Optional[dict] = None
        self.route: Optional[Route] = None
        self.alt: Optional[Route] = None
        self.pos_m = 0.0
        self.rerouted = False
        self.ride_active = False
        self.last_poll = 0.0
        self.announced: list[LatLng] = []
        self.jam: Optional[TrafficEvent] = None
        self.clearing_said: set[str] = set()
        self.turns_cued: set[float] = set()
        self.pending: Optional[dict] = None
        self.poi_target: Optional[dict] = None
        self.music_only = False
        self.mood = "chill"
        self.last_filler_topic: Optional[tuple[str, float]] = None
        self.last_poi_spot = 0.0
        self.events_said: set[str] = set()
        self.filler_busy = False
        self.filler_count = 0
        self.locality: dict = {}
        self.arrived = False
        self.director = Director(self._play_item, self._stop_item)
        self._task: Optional[asyncio.Task] = None
        self._talk_lock = asyncio.Lock()
        from .brain import Brain  # local import to avoid a cycle
        self.brain = Brain(self)

    # ------------------------------------------------------------ transport
    async def send(self, msg: dict) -> None:
        try:
            await self._send(msg)
        except Exception as e:  # socket closed
            log.debug("send failed: %s", e)

    async def _play_item(self, item: Item, _start: bool) -> None:
        if item.pending:  # riders often answer before the question finishes ("haan" mid-sentence)
            self.pending = {**item.pending, "expires": time.time() + 60}
        audio = await self.svc.sarvam.tts(item.text, item.lang)
        await self.send({"type": "say", "id": item.id, "text": item.text, "lang": item.lang,
                         "kind": item.kind, "priority": item.priority, "expect_reply": item.expect_reply,
                         "audio": audio})
        await self.send({"type": "transcript", "who": "radio", "text": item.text, "kind": item.kind})

    async def _stop_item(self, item_id: int) -> None:
        await self.send({"type": "stop_say", "id": item_id})

    def say(self, key_or_text: str, priority: int = P1, kind: str = "answer", raw: bool = False,
            **kw) -> Item:
        extra = {k: kw.pop(k) for k in ("expect_reply", "pending", "meta", "ttl_s") if k in kw}
        text = key_or_text if raw else t(key_or_text, self.lang, **kw)
        return self.director.enqueue(Item(priority, kind, text, self.lang, **extra))

    # ------------------------------------------------------------ lifecycle
    async def handle(self, msg: dict) -> None:
        typ = msg.get("type")
        if typ == "hello":
            self.user = str(msg.get("user_id") or "anon")[:64]
            self.lang = norm_lang(msg.get("lang"))
            await self.send({"type": "hello", "features": config.features(), **self.demo_info()})
        elif typ == "set_lang":
            self.lang = norm_lang(msg.get("lang"))
        elif typ == "location":
            await self.on_location(msg)
        elif typ == "start_ride":
            await self.start_ride(msg)
        elif typ == "stop_ride":
            self.ride_active = False
        elif typ == "say_done":
            item = self.director.done(int(msg.get("id", -1)))
            if item:
                self.on_item_done(item, bool(msg.get("completed", True)))
        elif typ in ("utterance_audio", "utterance_text"):
            # conversation runs off the socket loop so slow lookups never block location updates
            asyncio.create_task(self._converse(msg))
            return
        elif typ == "skip":
            await self.cmd_skip()
        elif typ == "set_place":
            self.saved[msg["label"]] = {"name": msg.get("name", msg["label"]), "lat": msg["lat"], "lng": msg["lng"]}
        await self.director.pump()

    def demo_info(self) -> dict:
        if not config.DEMO_MODE:
            return {}
        d = self.svc.provider.data  # type: ignore[attr-defined]
        self.saved = {"home": {"name": "BTM Layout", "lat": d["start"][0], "lng": d["start"][1]},
                      "office": {"name": "HSR Layout office", "lat": d["end"][0], "lng": d["end"][1]}}
        return {"demo": {"start": d["start"], "saved": self.saved}}

    async def start_ride(self, msg: dict) -> None:
        if msg.get("lat") is not None:
            self.pos = (float(msg["lat"]), float(msg["lng"]))
        self.ride_active, self.arrived = True, False
        if config.DEMO_MODE and not self.dest:
            self.dest = self.saved["office"]
        if self.dest and self.pos:
            await self.poll_traffic(force=True)
        if self._task is None:
            self._task = asyncio.create_task(self._loop())
        await self.send({"type": "music", "action": "play", "mood": self.mood})
        part = part_of_day(datetime.now().hour)
        if self.route and self.dest:
            self.say("greeting", P1, kind="greeting", part=part, dest=self.dest["name"],
                     eta=max(1, round(self.route.remaining_s(self.pos_m) / 60)))
        else:
            self.say("greeting_nodest", P1, kind="greeting", part=part)

    async def close(self) -> None:
        self.ride_active = False
        if self._task:
            self._task.cancel()

    async def _loop(self) -> None:
        while True:
            try:
                await asyncio.sleep(1.0)
                if self.ride_active:
                    await self.tick()
            except asyncio.CancelledError:
                return
            except Exception:
                log.exception("tick failed")

    # ------------------------------------------------------------ location / traffic
    async def on_location(self, msg: dict) -> None:
        self.pos = (float(msg["lat"]), float(msg["lng"]))
        self.speed_kmh = float(msg.get("speed_kmh") or 0)
        self.heading = float(msg.get("heading") or self.heading)
        if self.route:
            self.pos_m, off_route, _ = project(self.pos, self.route.points, self.route.cum)
            if off_route > 120 and not config.DEMO_MODE:
                self.last_poll = 0  # off route -> recompute soon

    async def poll_traffic(self, force: bool = False) -> None:
        if not self.pos:
            return
        if not force and time.time() - self.last_poll < config.TRAFFIC_POLL_S:
            return
        self.last_poll = time.time()
        dest = self.dest
        if not dest:  # corridor mode: look 3 km down the road we're on
            if self.speed_kmh < 5:
                return
            p = destination(self.pos, self.heading, 3000)
            dest = {"name": "ahead", "lat": p[0], "lng": p[1]}
        try:
            main, alt = await self.svc.provider.routes(self.pos, (dest["lat"], dest["lng"]), self.rerouted)
        except Exception as e:
            log.warning("routing failed: %s", e)
            return
        changed = self.route is None or abs(main.length_m - self.route.length_m) > 5 or main.label != self.route.label
        self.route, self.alt = main, alt
        self.pos_m = project(self.pos, main.points, main.cum)[0]
        if changed:
            await self.send({"type": "route", "main": main.to_client(),
                             "alt": alt.to_client() if alt else None,
                             "dest": dest if self.dest else None})

    async def tick(self) -> None:
        await self.poll_traffic()
        if self.pos and time.time() - getattr(self, "_last_loc", 0) > 20:
            self._last_loc = time.time()
            asyncio.create_task(self._send_locality())
        if not self.route or not self.pos:
            await self.director.pump()
            return
        self.check_traffic()
        self.check_turns()
        self.check_poi_reminder()
        self.check_arrival()
        if self.pending and time.time() > self.pending.get("expires", 1e18):
            self.pending = None
        await self.director.pump()
        await self.maybe_filler()

    async def _send_locality(self) -> None:
        loc = await self.svc.geocoder.reverse(self.pos)
        self.locality = loc
        await self.send({"type": "locality", "name": loc.get("locality") or ""})

    def check_traffic(self) -> None:
        ev = detect(self.route, self.alt, self.pos_m)
        self.jam = ev if ev and ev.inside else None
        if ev is None:
            return
        start_pt = point_at(ev.start_m, self.route.points, self.route.cum)
        if ev.inside:
            if ev.remaining_jam_m < 120 and ev.key not in self.clearing_said:
                self.clearing_said.add(ev.key)
                self.say("clearing", P1, kind="traffic")
        is_new = all(haversine(start_pt, a) > 400 for a in self.announced) and ev.key not in self.clearing_said
        if not is_new or ev.delay_s < 120 or ev.remaining_jam_m < 200:
            return
        self.announced.append(start_pt)
        near = t("near", self.lang, place=ev.place) if ev.place else ""
        text = t("jam", self.lang, len=int(round(ev.length_m / 50) * 50), near=near,
                 clear=max(1, round(ev.clear_s / 60)))
        offer = self.alt is not None and not ev.inside and ev.alt_saves_s >= 180 and ev.alt_via
        if offer:
            text += t("jam_alt", self.lang, via=ev.alt_via, saves=round(ev.alt_saves_s / 60))
            self.say(text, P0, kind="traffic", raw=True, expect_reply=True,
                     pending={"type": "reroute", "via": ev.alt_via, "saves": ev.alt_saves_s})
        else:
            self.say(text + t("jam_fill", self.lang), P0, kind="traffic", raw=True)

    def check_turns(self) -> None:
        if not self.rerouted or not self.route:
            return
        streets = self.route.streets
        cur = self.route.street_at(self.pos_m)
        for i, (off, name) in enumerate(streets):
            seg_len = (streets[i + 1][0] if i + 1 < len(streets) else self.route.length_m) - off
            ahead = off - self.pos_m
            if 40 < ahead < 250 and name and name != cur and seg_len > 150 and off not in self.turns_cued:
                self.turns_cued.add(off)
                self.say("turn", P0, kind="turn", d=int(max(50, round(ahead / 50) * 50)), street=name, ttl_s=20)
                break

    def check_poi_reminder(self) -> None:
        p = self.poi_target
        if p and self.pos and haversine(self.pos, (p["lat"], p["lng"])) < 150:
            self.poi_target = None
            self.say("poi_close", P0, kind="poi", name=p["name"], side=w(p["side"], self.lang))

    def check_arrival(self) -> None:
        if self.arrived or not self.dest or not self.route:
            return
        if self.route.length_m - self.pos_m < 60:
            self.arrived = True
            self.say("arrived", P1, kind="arrived", dest=self.dest["name"])
            asyncio.create_task(self.send({"type": "ride_end"}))

    # ------------------------------------------------------------ filler ("the fun part")
    @property
    def talk_allowed(self) -> bool:
        return (self.jam is not None) or self.speed_kmh < 12

    async def maybe_filler(self) -> None:
        if (self.music_only or self.filler_busy or self.director.talking or self.director.queued()
                or self.pending or not self.talk_allowed or self.arrived
                or self.director.idle_for() < config.FILLER_GAP_S):
            return
        self.filler_busy = True
        asyncio.create_task(self._make_filler())

    async def _make_filler(self) -> None:
        try:
            for _ in range(3):  # try a few topics in case one has no content
                # every ride opens with local news, a food spot and an event, then follows the listener's taste
                opening = ["local", "food_spots", "events"]
                topic = (opening[self.filler_count] if self.filler_count < len(opening)
                         and opening[self.filler_count] not in self._exclude() and _ == 0
                         else self.svc.prefs.pick_topic(self.user, self._exclude()))
                if topic is None:
                    return
                item = await self.content_item(topic)
                if item:
                    self.filler_count += 1
                    self.director.enqueue(item)
                    await self.director.pump()
                    return
        finally:
            self.filler_busy = False

    def _exclude(self) -> set[str]:
        ex = set()
        if time.time() - self.last_poi_spot < config.POI_SPOT_GAP_S:
            ex.add("food_spots")
        if self.last_filler_topic and time.time() - self.last_filler_topic[1] < 60:
            ex.add(self.last_filler_topic[0])
        return ex

    async def content_item(self, topic: str, priority: int = P3) -> Optional[Item]:
        if topic == "food_spots":
            return await self.poi_spot()
        if topic == "events":
            return self.event_spot()
        return await self.news_item(topic, priority)

    async def news_item(self, topic: str, priority: int = P3) -> Optional[Item]:
        loc = await self.svc.geocoder.reverse(self.pos) if self.pos else {}
        self.locality = loc or self.locality
        heads = await self.svc.news.headlines(self.lang, loc.get("locality"), loc.get("city") or "Bengaluru", topic)
        if not heads:
            return None
        intro = (t("news_local", self.lang, loc=loc.get("locality") or "Bengaluru") if topic == "local"
                 else t("news_topic", self.lang, topic=w(topic, self.lang)))
        body = await self.brain.news_brief(heads, topic, loc.get("locality"))
        if not body:
            body = " ".join(t("news_item", self.lang, src=h.source, title=h.title.rstrip(".।")) for h in heads)
        self.last_filler_topic = (topic, time.time())
        return Item(priority, "news", f"{intro} {body}", self.lang, topic=topic,
                    meta={"links": [h.link for h in heads]})

    async def poi_spot(self) -> Optional[Item]:
        hour = datetime.now().hour
        cat = random.choice(["dosa", "tea", "coffee"] if hour < 11 else ["food", "dosa"] if hour < 16
                            else ["tea", "coffee", "dosa"] if hour < 19 else ["food", "dosa"])
        ahead = []
        for c in dict.fromkeys([cat, "dosa", "food", "coffee"]):
            places = await self.svc.places.search(c, self.pos, self.route, self.pos_m, radius=2000)
            ahead = [p for p in places if p.ahead_m and 150 < p.ahead_m < 1500]
            if ahead:
                break
        if not ahead:
            return None
        p = ahead[0]
        self.last_poi_spot = time.time()
        self.last_filler_topic = ("food_spots", time.time())
        await self.send({"type": "poi", "place": p.to_client()})
        return Item(P2, "poi", t("poi_spot", self.lang, name=p.name, dist=dist(p.ahead_m, self.lang),
                                 side=w(p.side, self.lang)), self.lang, expect_reply=True, topic="food_spots",
                    pending={"type": "poi", "place": {"name": p.name, "lat": p.lat, "lng": p.lng, "side": p.side}})

    def event_spot(self) -> Optional[Item]:
        if not self.pos:
            return None
        for e in self.svc.events.nearby(self.pos):
            if e["title"] + e["venue"] in self.events_said:
                continue
            self.events_said.add(e["title"] + e["venue"])
            self.last_filler_topic = ("events", time.time())
            when = t("when_today", self.lang, t=spoken_time(e["time"], self.lang))
            return Item(P2, "event", t("event", self.lang, title=e["title"], venue=e["venue"], when=when),
                        self.lang, topic=e.get("topic", "events"))
        return None

    def on_item_done(self, item: Item, completed: bool) -> None:
        if item.pending:
            self.pending = {**item.pending, "expires": time.time() + 25}
        if completed and item.topic and item.kind in ("news", "event"):
            self.svc.prefs.bump(self.user, item.topic, 0.5, "listened")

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

    async def on_audio(self, msg: dict) -> None:
        try:
            wav = base64.b64decode(msg["audio"])
        except Exception:
            return
        res = await self.svc.sarvam.stt(wav)
        if res is None:
            await self.send({"type": "stt_unavailable"})
            return
        text, lang = res
        if not text:
            self.say("not_understood", P1)
            return
        await self.on_text(text, lang)

    async def on_text(self, text: str, lang: Optional[str]) -> None:
        text = (text or "").strip()
        if not text:
            return
        if lang:
            self.lang = norm_lang(lang)
        await self.send({"type": "transcript", "who": "you", "text": text})
        # an answer interrupts any filler that is playing
        if self.director.current and self.director.current.priority >= P2:
            await self.director.interrupt()
        if self.pending:
            yn = yes_no(text)
            if yn is not None:
                await self.resolve_pending(yn)
                return
        intent = classify(text)
        if intent:
            await self.run_intent(intent)
            return
        answer = await self.brain.ask(text)
        if answer:
            self.say(answer, P1, raw=True)
        else:
            self.say("not_understood", P1)

    async def resolve_pending(self, yes: bool) -> None:
        p, self.pending = self.pending, None
        if p["type"] == "reroute":
            if yes:
                await self.accept_reroute(p.get("via"))
            else:
                self.say("reroute_no", P1)
        elif p["type"] == "poi":
            self.svc.prefs.bump(self.user, "food_spots", 0.5 if yes else -0.5, "poi_answer")
            if yes:
                self.poi_target = p["place"]
                self.say("poi_yes", P1)
            else:
                self.say("ok", P1)

    async def accept_reroute(self, via: Optional[str] = None) -> Optional[str]:
        if not self.alt:
            self.say("no_traffic", P1)
            return None
        if not via:
            ev = detect(self.route, self.alt, self.pos_m, horizon_m=5000)
            via = ev.alt_via if ev else None
        self.rerouted = True
        self.route, self.alt = self.alt, None
        self.route.label = "main"
        self.pos_m = project(self.pos, self.route.points, self.route.cum)[0]
        self.turns_cued = {off for off, _ in self.route.streets if off <= self.pos_m + 40}
        await self.send({"type": "route", "main": self.route.to_client(), "alt": None, "rerouted": True})
        self.say("reroute_yes", P1, via=via or self.route.street_at(self.pos_m + 300) or "the new route")
        return via

    async def run_intent(self, it: Intent) -> None:
        L = self.lang
        if it.name == "eta":
            if it.place and it.place in self.saved and (not self.dest or self.dest["name"] != self.saved[it.place]["name"]):
                await self.set_destination(self.saved[it.place], announce=False)
            self.say_eta()
        elif it.name == "destination":
            target = self.saved.get(it.place) if it.place else None
            if not target and it.query and self.pos:
                target = await self.svc.geocoder.search(it.query, self.pos)
            if target:
                await self.set_destination(target)
            else:
                self.say("dest_unknown", P1, q=it.query or "")
        elif it.name == "nearby":
            await self.say_nearby(it.category)
        elif it.name == "where":
            await self.say_where()
        elif it.name == "traffic":
            self.say_traffic()
        elif it.name == "news":
            await self.cmd_play(topic=it.topic)
        elif it.name in ("lighter", "upbeat"):
            await self.cmd_play(mood=it.name)
        elif it.name == "music_only":
            self.music_only = True
            self.say("music_only", P1)
        elif it.name == "talk_on":
            self.music_only = False
            self.say("talk_on", P1)
        elif it.name == "skip":
            await self.cmd_skip()
        elif it.name in ("louder", "quieter"):
            await self.send({"type": "volume", "delta": 0.15 if it.name == "louder" else -0.15})
            self.say(it.name, P1)
        elif it.name in ("like", "dislike"):
            topic = it.topic or (self.last_filler_topic[0] if self.last_filler_topic else None)
            if not topic:
                self.say("ok", P1)
                return
            self.svc.prefs.bump(self.user, topic, 2 if it.name == "like" else -2, "explicit")
            self.say("pref_like" if it.name == "like" else "pref_dislike", P1, topic=w(topic, L))
        elif it.name == "profile":
            self.say_profile()

    # data helpers shared by the rule path and the LLM tools
    def eta_data(self) -> dict:
        if not self.route or not self.dest:
            return {"error": "no destination set"}
        s = self.route.remaining_s(self.pos_m)
        return {"destination": self.dest["name"], "minutes": max(1, round(s / 60)),
                "arrive_at": (datetime.now() + timedelta(seconds=s)).strftime("%H:%M"),
                "remaining_km": round((self.route.length_m - self.pos_m) / 1000, 1)}

    def say_eta(self) -> None:
        d = self.eta_data()
        if "error" in d:
            self.say("no_dest", P1)
        else:
            self.say("eta", P1, min=d["minutes"], dest=d["destination"], time=spoken_time(d["arrive_at"], self.lang))

    async def set_destination(self, target: dict, announce: bool = True) -> None:
        self.dest = {"name": target["name"], "lat": target["lat"], "lng": target["lng"]}
        self.rerouted, self.announced, self.route = False, [], None
        await self.poll_traffic(force=True)
        if announce and self.route:
            self.say("dest_set", P1, dest=self.dest["name"], min=max(1, round(self.route.remaining_s(self.pos_m) / 60)))

    def traffic_data(self) -> dict:
        if not self.route:
            return {"status": "unknown"}
        ev = detect(self.route, self.alt, self.pos_m, horizon_m=5000)
        if not ev:
            return {"status": "clear"}
        return {"status": "slow", "starts_in_m": round(ev.starts_in_m), "length_m": round(ev.length_m),
                "clear_minutes": round(ev.clear_s / 60), "near": ev.place,
                "alternative_saves_minutes": round(ev.alt_saves_s / 60) if ev.alt_via else 0,
                "alternative_via": ev.alt_via}

    def say_traffic(self) -> None:
        d = self.traffic_data()
        if d["status"] != "slow":
            self.say("no_traffic", P1)
            return
        near = t("near", self.lang, place=d["near"]) if d.get("near") else ""
        text = t("jam", self.lang, len=d["length_m"], near=near, clear=max(1, d["clear_minutes"]))
        if d["alternative_saves_minutes"] >= 3 and not self.rerouted:
            text += t("jam_alt", self.lang, via=d["alternative_via"], saves=d["alternative_saves_minutes"])
            self.say(text, P1, raw=True, expect_reply=True,
                     pending={"type": "reroute", "via": d["alternative_via"]})
        else:
            self.say(text, P1, raw=True)

    async def nearby_data(self, category: str) -> dict:
        if not self.pos:
            return {"error": "no location yet"}
        places = await self.svc.places.search(category, self.pos, self.route, self.pos_m)
        if not places:
            return {"results": []}
        res = []
        for p in places[:3]:
            res.append({"name": p.name, "ahead_on_route_m": round(p.ahead_m) if p.ahead_m else None,
                        "distance_m": round(p.away_m), "side": p.side})
        await self.send({"type": "poi", "place": places[0].to_client()})
        return {"category": category, "results": res}

    async def say_nearby(self, cat: str) -> None:
        d = await self.nearby_data(cat)
        res = d.get("results") or []
        if not res:
            self.say("nearby_none", P1, cat=w(cat, self.lang))
            return
        p = res[0]
        if p["ahead_on_route_m"]:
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
            self.say("where", P1, road=d["road"], locality=d["locality"])
        else:
            self.say("where_noroad", P1, locality=d.get("locality") or "Bengaluru")

    async def cmd_play(self, topic: Optional[str] = None, mood: Optional[str] = None) -> None:
        if mood:
            self.mood = mood
            await self.send({"type": "music", "action": "mood", "mood": mood})
            self.say("mood_lighter" if mood == "lighter" else "mood_upbeat", P1)
            return
        topic = topic or "local"
        self.music_only = False
        self.svc.prefs.bump(self.user, topic, 1, "requested")
        item = await self.content_item(topic, priority=P1)
        if item:
            item.priority = P1
            self.director.enqueue(item)
        else:
            self.say("no_news", P1)

    async def cmd_skip(self) -> None:
        cur = self.director.current
        if cur and cur.kind in ("news", "event", "poi"):
            await self.director.interrupt()
            if cur.topic:
                self.svc.prefs.bump(self.user, cur.topic, -1, "skip")
            if cur.pending:
                self.pending = None
        else:
            await self.send({"type": "music", "action": "next"})
            if self.last_filler_topic and time.time() - self.last_filler_topic[1] < 20:
                self.svc.prefs.bump(self.user, self.last_filler_topic[0], -1, "skip")
        self.say("skip", P1, ttl_s=10)

    def say_profile(self) -> None:
        likes, dislikes = self.svc.prefs.summary(self.user)
        if not likes and not dislikes:
            self.say("profile_empty", P1)
            return
        joiner = w("and", self.lang)
        like_s = joiner.join(w(x, self.lang) for x in likes) if likes else w("local", self.lang)
        dis_s = t("profile_dislikes", self.lang, x=joiner.join(w(x, self.lang) for x in dislikes)) if dislikes else ""
        self.say("profile", P1, likes=like_s, dislikes=dis_s)
