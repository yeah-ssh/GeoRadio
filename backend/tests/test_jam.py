"""Jam Sense: the state machine, and the self-starter that opens a conversation when the road turns red."""
import asyncio
import time

from app.director import P1
from app.jam import JamPace, JamTracker
from app.traffic import TrafficEvent
from tests.test_companion import finish_current, said, session  # noqa: F401  (fixture)

PACE = JamPace(open_after_s=12, stuck_kmh=8, stuck_after_s=40, clear_kmh=20, clear_after_s=15, settle_s=30)


def ev(inside=True, remaining=500.0, clear_s=600.0):
    return TrafficEvent(key="k", starts_in_m=0, length_m=600, clear_s=clear_s, delay_s=300, category="jam",
                        inside=inside, remaining_jam_m=remaining, place="Silk Board")


def drive(tr, t0, secs, kmh, route=None, moved=True, step=1.0):
    out, t = [], t0
    while t < t0 + secs:
        tr.feed(t, kmh)
        ch = tr.update(t, route, moved)
        if ch:
            out.append((round(t - t0), ch))
        t += step
    return out, t


def test_route_jam_opens_after_12s():
    tr = JamTracker(PACE)
    out, _ = drive(tr, 0, 20, 3, ev())
    assert out and out[0][1] == "stuck" and 12 <= out[0][0] <= 14
    assert tr.source == "route" and tr.minutes() == 10


def test_flow_red_opens_without_a_route():
    tr = JamTracker(PACE)
    tr.set_flow(0, {"current_kmh": 6, "free_kmh": 40, "ratio": 0.15, "confidence": 0.9, "closed": False,
                    "length_m": 700})
    out, _ = drive(tr, 0, 20, 4)
    assert out[0][1] == "stuck" and tr.source == "flow" and out[0][0] <= 14


def test_gps_only_needs_a_longer_crawl():
    tr = JamTracker(PACE)
    out, _ = drive(tr, 0, 30, 4)
    assert out == []
    out, _ = drive(tr, 30, 15, 4)
    assert out and out[0][1] == "stuck" and tr.source == "gps"


def test_parked_phone_is_never_a_jam():
    tr = JamTracker(PACE)
    tr.set_flow(0, {"current_kmh": 6, "free_kmh": 40, "ratio": 0.15, "confidence": 0.9, "closed": False})
    out, _ = drive(tr, 0, 120, 0, moved=False)
    assert out == []


def test_one_bad_fix_does_not_flip_state():
    tr = JamTracker(PACE)
    _, t = drive(tr, 0, 20, 3, ev())
    assert tr.stuck
    tr.feed(t, 60)  # a GPS jump
    assert tr.update(t, ev(), True) is None and tr.stuck


def test_clearing_then_restuck_then_clear():
    tr = JamTracker(PACE)
    _, t = drive(tr, 0, 20, 3, ev())
    out, t = drive(tr, t, 25, 30, None)
    assert [c for _, c in out] == ["clearing"]
    out, t = drive(tr, t, 22, 3, ev())
    assert [c for _, c in out] == ["restuck"]
    out, t = drive(tr, t, 80, 30, None)
    assert [c for _, c in out] == ["clearing", "clear"] and tr.state == "cruising"


def test_route_jam_ending_clears_early():
    tr = JamTracker(PACE)
    _, t = drive(tr, 0, 20, 3, ev())
    out, _ = drive(tr, t, 10, 10, ev(remaining=80))
    assert [c for _, c in out] == ["clearing"]


def _into_jam(s, speed=3.0, secs=8):
    """Drive into the demo's Silk Board jam with the session's own (fake) clock."""
    main = s.route
    jam = main.sections[0]
    i = min(range(len(main.cum)), key=lambda k: abs(main.cum[k] - (jam.start_m + 60)))
    return main.points[i]


def test_demo_jam_opens_quickly_and_offers_a_quiz(session, monkeypatch):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)
        p = _into_jam(s)
        clock = [time.time()]
        monkeypatch.setattr(time, "time", lambda: clock[0])
        s.director.last_end = clock[0] - 60
        s.pending = None
        opened = None
        for k in range(30):
            await s.handle({"type": "location", "lat": p[0], "lng": p[1], "speed_kmh": 3})
            await s.tick()
            while s.director.current and s.director.current.kind != "companion":
                await finish_current(s)
            asks = [m for m in said(s) if m.get("asks") == "topic_choice" and m["kind"] == "companion"]
            if asks:
                opened = k
                break
            clock[0] += 1
        assert opened is not None and opened <= 12, "the jam opener should fire within ~12 s"
        ask = asks[-1]
        assert ask["priority"] == P1 and "quiz" in ask["text"] and ask["options"][0] == "quiz"
        assert "usual" in ask["text"]  # the demo has seeded history for this commute
        await finish_current(s)
        await s.on_text("the first one", "en")
        await s.director.pump()
        q = said(s)[-1]
        assert q["asks"] == "segment" and "Silk Board" in q["text"] and len(q["options"]) == 3
    asyncio.run(run())


def test_clearing_pauses_the_quiz_and_resumes_next_jam(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)
        s.pending = None
        await s.offer("quiz")
        await s.director.pump()
        assert s.segment is not None and s.segment.id == "quiz"
        await s.jam_clearing()
        await s.director.pump()
        assert s.segment is None and s.paused_segment is not None
        assert "pause the quiz" in said(s)[-1]["text"]
        assert s.pending is None
        await finish_current(s)
        await s.offer("resume_quiz")
        await s.director.pump()
        assert s.segment is not None and s.paused_segment is None
        assert said(s)[-1]["asks"] == "segment"
    asyncio.run(run())


def test_free_drive_jam_without_destination_opens(session, monkeypatch):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "drive", "lang": "en"})
        s.greeted = True
        clock = [time.time()]
        monkeypatch.setattr(time, "time", lambda: clock[0])
        lat = 12.9177
        for _ in range(5):  # move a bit first so it isn't a parked phone
            lat += 0.0004
            await s.handle({"type": "location", "lat": lat, "lng": 77.6233, "speed_kmh": 25})
            clock[0] += 2
        s.jam_tracker.set_flow(clock[0], {"current_kmh": 5, "free_kmh": 40, "ratio": 0.12, "confidence": 0.9,
                                          "closed": False, "length_m": 900})
        s.director.last_end = clock[0] - 60
        for _ in range(26):
            lat += 0.00001
            await s.handle({"type": "location", "lat": lat, "lng": 77.6233, "speed_kmh": 3})
            await s.tick()
            clock[0] += 1
            s.jam_tracker.flow_at = clock[0]
        await s.director.pump()
        asks = [m for m in said(s) if m.get("asks") == "topic_choice"]
        assert asks and "Silk Board" in asks[-1]["text"] and s.trip is not None
    asyncio.run(run())
