"""Bug-proofing: reconnect/resume, ambiguous places, route choice, fallbacks, settings, saved places."""
import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from app import session as session_mod
from app.prefs import Prefs
from app.session import Services, Session
from app.traffic import DemoProvider, TomTomProvider


class FakeGeocoder:
    gazetteer = []

    async def reverse(self, p):
        return {"locality": "Koramangala", "city": "Bengaluru", "road": "80 Feet Road"}

    async def search(self, q, near):
        return None

    def nearest_locality(self, p, within_m=1e9):
        return None


@pytest.fixture
def s(tmp_path):
    svc = Services.create()
    svc.geocoder = FakeGeocoder()
    svc.prefs = Prefs(tmp_path / "p.db")
    out = []

    async def send(m):
        out.append(m)

    sess = Session(svc, send)
    sess.sent = out
    return sess


def run(coro):
    return asyncio.run(coro)


def says(sess):
    return [m for m in sess.sent if m["type"] == "say"]


async def drain(sess, n=10):
    for _ in range(n):
        await sess.director.pump()
        cur = sess.director.current
        if not cur:
            break
        await sess.handle({"type": "say_done", "id": cur.id, "completed": True})


def test_resume_replays_route_and_open_question(s):
    async def go():
        await s.handle({"type": "hello", "mode": "demo", "user_id": "u1"})
        await s.handle({"type": "start_demo"})
        await drain(s)
        s.ask("Want to hear about companies, food or news?", {"type": "topic_choice", "options": ["companies"]})
        await s.director.pump()
        # phone loses signal ...
        old_send = s._send
        s.detach(old_send)
        assert s.detached
        s.companion_tick()  # nothing is said into the void
        # ... and reconnects on a new socket
        fresh = []

        async def send2(m):
            fresh.append(m)

        s.attach(send2)
        await s.handle({"type": "hello", "mode": "demo", "user_id": "u1"})
        types = [m["type"] for m in fresh]
        assert fresh[0]["type"] == "hello" and fresh[0]["resumed"] is True
        assert "route" in types and "nav" in types
        replay = [m for m in fresh if m["type"] == "say" and m.get("replay")]
        assert replay and replay[0]["asks"] == "topic_choice"
        assert s.pending and s.pending["type"] == "topic_choice"
        assert any(h["who"] == "geo" for h in fresh[0]["history"])

    run(go())


def test_ambiguous_place_asks_which_one(s, monkeypatch):
    opts = [{"name": "Phoenix Marketcity", "area": "Whitefield", "lat": 12.997, "lng": 77.696, "distance_m": 9000},
            {"name": "Phoenix Mall of Asia", "area": "Hebbal", "lat": 13.059, "lng": 77.596, "distance_m": 14000}]

    async def fake_find(client, geocoder, q, near, limit=3):
        return opts

    monkeypatch.setattr(session_mod, "find_destination", fake_find)

    async def go():
        await s.handle({"type": "hello", "mode": "demo"})
        s.pos = (12.93, 77.62)
        await s.on_text("take me to Phoenix", "en")
        await s.director.pump()
        q = says(s)[-1]
        assert q["asks"] == "pick_place" and "Whitefield" in q["text"] and "Hebbal" in q["text"]
        assert [o["name"] for o in q["options"]] == ["Phoenix Marketcity", "Phoenix Mall of Asia"]
        await drain(s)
        await s.on_text("the second one", "en")
        assert s.dest["name"] == "Phoenix Mall of Asia" and s.route is not None

    run(go())


def test_unambiguous_place_goes_straight(s, monkeypatch):
    async def fake_find(client, geocoder, q, near, limit=3):
        return [{"name": "Manyata Tech Park", "area": "", "lat": 13.04, "lng": 77.62, "distance_m": 12000},
                {"name": "Manyata Tech Park Road", "area": "Nagavara", "lat": 13.05, "lng": 77.61, "distance_m": 13000}]

    monkeypatch.setattr(session_mod, "find_destination", fake_find)

    async def go():
        await s.handle({"type": "hello", "mode": "demo"})
        s.pos = (12.93, 77.62)
        await s.on_text("take me to Manyata Tech Park", "en")
        assert s.dest["name"] == "Manyata Tech Park"

    run(go())


def test_choose_alternative_route(s):
    async def go():
        await s.handle({"type": "hello", "mode": "demo"})
        await s.handle({"type": "start_demo"})
        route_msg = [m for m in s.sent if m["type"] == "route"][-1]
        assert len(route_msg["alts"]) == 1 and route_msg["alts"][0]["minutes"] > 0
        before = s.route.length_m
        await s.handle({"type": "choose_route", "idx": 0})
        assert s.rerouted and s.route.length_m != before
        assert len(s.others) == 1 and s.others[0].length_m == before  # old route is now the alternative
        assert any("taking the route via" in i.text for _, _, i in s.director._q)

    run(go())


def test_tomtom_failure_falls_back_with_notice(s):
    class Broken(TomTomProvider):
        async def all_routes(self, origin, dest):
            raise RuntimeError("403 quota exceeded")

    class FakeOsrm:
        async def routes(self, origin, dest, rerouted=False):
            main, _ = DemoProvider().build()
            return main, None

    async def go():
        await s.handle({"type": "hello", "mode": "drive"})
        s.provider = Broken(s.svc.client)
        s._fallback = FakeOsrm()
        s.pos = tuple(DemoProvider().data["start"])
        info = await s.start_navigation(place={"name": "HSR", "lat": 12.91, "lng": 77.64})
        assert "km" in info and s.route is not None
        notes = [m for m in s.sent if m["type"] == "notice"]
        assert notes and notes[0]["key"] == "traffic_down"

    run(go())


def test_llm_down_falls_back_to_rules(s):
    async def no_llm(*a, **k):
        return None

    s.svc.sarvam.chat = no_llm

    async def go():
        await s.handle({"type": "hello", "mode": "demo"})
        await s._converse({"type": "utterance_text", "text": "what do you think about cricket", "lang": "en"})
        await s.director.pump()
        assert says(s) and says(s)[-1]["text"]  # Geo still answers something
        assert s.sent[-1]["type"] == "turn_done"  # the client's "thinking" spinner always ends

    run(go())


def test_quiet_setting_silences_companion(s):
    async def go():
        await s.handle({"type": "hello", "mode": "demo", "prefs": {"chattiness": "quiet"}})
        s.greeted, s.jam = True, object()
        s.director.last_end, s.last_ask = 0, 0
        s.companion_tick()
        assert not s.director.queued()
        s.set_prefs({"chattiness": "normal"})
        s.companion_tick()
        assert s.director.queued() == 1

    run(go())


def test_saved_home(s):
    async def go():
        await s.handle({"type": "hello", "mode": "drive", "user_id": "u2"})
        await s.on_text("take me home", "en")
        await s.director.pump()
        assert "don't know where home is" in says(s)[-1]["text"]
        await drain(s)
        s.pos = (12.9352, 77.6245)
        await s.on_text("set this as home", "en")
        assert s.saved["home"]["name"] == "Koramangala"
        # persisted: a new session for the same user knows home
        s2 = Session(s.svc, s._send)
        await s2.handle({"type": "hello", "mode": "drive", "user_id": "u2"})
        assert s2.saved["home"]["lat"] == 12.9352

    run(go())


def test_websocket_reconnect_resumes_same_session():
    from app import main

    with TestClient(main.app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "user_id": "reconnect-test", "mode": "demo", "lang": "en"})
            first = ws.receive_json()
            assert first["type"] == "hello" and first["resumed"] is False
            ws.send_json({"type": "ping", "t": 1})
            assert ws.receive_json()["type"] in ("pong", "say", "route", "nav")
        sess = main.SESSIONS["reconnect-test"]
        assert sess.detached
        sess.greeted = True
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"type": "hello", "user_id": "reconnect-test", "mode": "demo", "lang": "en"})
            again = ws.receive_json()
            assert again["resumed"] is True and main.SESSIONS["reconnect-test"] is sess
