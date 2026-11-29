"""Geo's v2 behaviour: turn guidance, staying on the chosen route, and the companion conversation."""
import asyncio
import time

import pytest

from app import config
from app.companies import core_name, spoken_name
from app.director import P2
from app.session import Services, Session
from app.traffic import DemoProvider, parse_tomtom, same_path

TOMTOM_ROUTE = {
    "summary": {"lengthInMeters": 1200, "travelTimeInSeconds": 300, "noTrafficTravelTimeInSeconds": 200},
    "legs": [{"points": [{"latitude": 12.90 + i * 0.001, "longitude": 77.60} for i in range(12)]}],
    "sections": [],
    "guidance": {"instructions": [
        {"routeOffsetInMeters": 0, "maneuver": "DEPART", "street": "Hosur Road", "message": "Leave from <street>Hosur Road</street>"},
        {"routeOffsetInMeters": 500, "maneuver": "TURN_LEFT", "street": "Outer Ring Road",
         "message": "Turn left onto <street>Outer Ring Road</street>"},
        {"routeOffsetInMeters": 1200, "maneuver": "ARRIVE", "message": "You have arrived"},
    ]},
}


def test_tagged_guidance_parsed():
    r = parse_tomtom(TOMTOM_ROUTE)
    assert [i.maneuver for i in r.instructions] == ["DEPART", "TURN_LEFT", "ARRIVE"]
    assert r.instructions[1].message == "Turn left onto Outer Ring Road"  # tags stripped
    nxt = r.next_instruction(100)
    assert nxt.maneuver == "TURN_LEFT" and nxt.street == "Outer Ring Road"


def test_same_path_keeps_chosen_route():
    main, alt = DemoProvider().build()
    assert same_path(main, main)
    assert not same_path(main, alt)  # the alternative leaves the main road early


def test_company_names_for_speech():
    assert spoken_name("Thoughtworks Technologies (India) Pvt. Ltd.") == "Thoughtworks Technologies"
    assert core_name("Thoughtworks Technologies (India) Pvt. Ltd.") == "Thoughtworks"
    assert spoken_name("Flipkart") == "Flipkart"


# ---------------------------------------------------------------- the companion loop (no network)
class FakeCompanies:
    def __init__(self):
        self.items = [{"name": "Flipkart", "lat": 12.92, "lng": 77.62, "kind": "company", "distance_m": 500,
                       "ahead_m": 400, "side": "left", "well_known": True},
                      {"name": "Wipro", "lat": 12.93, "lng": 77.63, "kind": "it", "distance_m": 900,
                       "ahead_m": None, "side": None, "well_known": True}]

    async def nearby(self, p, route=None, pos_m=0.0, radius=2500, exclude=None, limit=5):
        return [c for c in self.items if c["name"] not in (exclude or set())][:limit]

    async def profile(self, name, lang="en"):
        return {"name": name, "about": {"description": "Indian e-commerce company", "summary": "Flipkart sells things."},
                "news": [{"title": f"{name} launches something new", "source": "Mint"}]}


class FakeGeocoder:
    gazetteer = []

    async def reverse(self, p):
        return {"locality": "Koramangala", "city": "Bengaluru", "road": "Hosur Road"}

    def nearest_locality(self, p, within_m=1e9):
        return "Silk Board"


@pytest.fixture
def session(tmp_path):
    svc = Services.create()
    svc.companies = FakeCompanies()
    svc.geocoder = FakeGeocoder()
    from app.prefs import Prefs
    svc.prefs = Prefs(tmp_path / "p.db")
    out = []

    async def send(m):
        out.append(m)

    s = Session(svc, send)
    s.sent = out
    return s


def said(s):
    return [m for m in s.sent if m["type"] == "say"]


async def finish_current(s):
    """Pretend the phone finished playing whatever Geo is saying."""
    await s.director.pump()
    cur = s.director.current
    if cur:
        await s.handle({"type": "say_done", "id": cur.id, "completed": True})


def test_companion_asks_when_stuck_then_follows_up(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)  # greeting
        # drive into the Silk Board jam
        main = s.route
        jam = main.sections[0]
        p = main.points[min(range(len(main.cum)), key=lambda i: abs(main.cum[i] - (jam.start_m + 50)))]
        await s.handle({"type": "location", "lat": p[0], "lng": p[1], "speed_kmh": 3})
        assert s.jam is not None
        while s.director.current or s.director.queued():
            await finish_current(s)
        s.pending = None
        s.director.last_end = time.time() - 60
        s.last_ask = 0
        s.companion_tick()
        await s.director.pump()
        ask = said(s)[-1]
        assert ask["asks"] == "topic_choice" and ask["priority"] == P2
        assert "companies" in ask["text"] and ask["expect_reply"]

        await s.on_text("companies please", "en")
        await s.director.pump()
        menu = said(s)[-1]  # a short list along the way; the driver picks one
        assert menu["asks"] == "pick_company" and [o["name"] for o in menu["options"]] == ["Flipkart", "Wipro"]
        assert "Flipkart" in menu["text"] and "Wipro" in menu["text"]
        assert any(m["type"] == "poi" and m["place"]["name"] == "Wipro" for m in s.sent)

        await finish_current(s)
        await s.on_text("the second one", "en")
        await s.director.pump()
        brief = said(s)[-1]
        assert brief["asks"] == "followup" and brief["topic"] == "companies" and "Wipro" in brief["text"]

        await finish_current(s)
        s.pending = {"type": "pick_company", "topic": "companies", "options": menu["options"],
                     "comps": s.svc.companies.items, "expires": time.time() + 30}
        await s.on_text("flipkart", "en")
        await s.director.pump()
        brief = said(s)[-1]
        assert "Flipkart" in brief["text"] and "Mint" in brief["text"]  # what they do + the latest headline

        await finish_current(s)
        await s.on_text("no thanks", "en")
        await s.director.pump()
        assert said(s)[-1]["text"] == "Okay." and s.pending is None

    asyncio.run(run())


def test_declining_companion_backs_off(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "hi"})
        s.greeted = True
        s.pending = {"type": "topic_choice", "options": ["companies", "food", "news"], "expires": time.time() + 30}
        await s.on_text("nahi", "hi")
        assert s.quiet_until > time.time() + 60
        s.jam = object()
        s.director.last_end = 0
        s.last_ask = 0
        n = len(s.director._q)
        s.companion_tick()
        assert len(s.director._q) == n  # stays quiet

    asyncio.run(run())


def test_declined_reroute_keeps_route_and_opens_companion(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        before = s.route.length_m
        s.pending = {"type": "reroute", "via": "Tank Bund Road", "expires": time.time() + 30}
        await s.on_text("no, stay on this road", "en")
        assert s.route.length_m == before and not s.rerouted
        assert time.time() - s.declined_at < 5

    asyncio.run(run())


def test_same_company_not_offered_twice():
    from app.companies import Companies

    class C(Companies):
        def __init__(self):
            self.offices = [
                {"name": "Thoughtworks Technologies (India) Pvt Ltd", "lat": 12.92, "lng": 77.62, "chain": False, "kind": "company"},
                {"name": "Thoughtworks", "lat": 12.921, "lng": 77.621, "chain": False, "kind": "company"},
                {"name": "Flipkart", "lat": 12.922, "lng": 77.622, "chain": False, "kind": "company"},
                {"name": "Wipro", "lat": 12.923, "lng": 77.623, "chain": False, "kind": "company"}]

    got = asyncio.run(C().nearby((12.92, 77.62), exclude={"Thoughtworks Technologies"}))
    assert [c["name"] for c in got] == ["Flipkart", "Wipro"] or "Thoughtworks" not in " ".join(c["name"] for c in got)
