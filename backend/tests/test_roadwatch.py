"""Road Watch: speed limits, cameras, and voice hazard reports with the 'still there?' check."""
import asyncio
import time

from app.roadwatch import RoadWatch
from app.traffic import DemoProvider
from tests.test_companion import finish_current, said, session  # noqa: F401  (fixture)


def test_reports_merge_confirm_and_expire(tmp_path):
    rw = RoadWatch(tmp_path / "r.db")
    a = rw.report("u1", "pothole", (12.93, 77.62), 90)
    b = rw.report("u2", "pothole", (12.9302, 77.6201), 90)  # ~25 m away: same pothole
    assert b.get("merged") and len(rw.reports_near((12.93, 77.62))) == 1
    rw.confirm(a["id"], False)
    assert rw.reports_near((12.93, 77.62))  # one "gone" vs one "still there": keep it
    rw.confirm(a["id"], False)
    rw.confirm(a["id"], False)
    assert rw.reports_near((12.93, 77.62)) == []
    c = rw.report("u1", "accident", (12.95, 77.60), None)
    assert c["expires"] - c["ts"] == 45 * 60
    rw.confirm(c["id"], False)  # nobody confirmed it yet and it's gone: retire
    assert rw.reports_near((12.95, 77.60)) == []


def test_ahead_of_uses_route_or_heading():
    main, _ = DemoProvider().build()
    item = {"lat": main.points[40][0], "lng": main.points[40][1]}
    d = RoadWatch.ahead_of(item, main.points[30], None, main, main.cum[30], 2000)
    assert d is not None and d > 0
    assert RoadWatch.ahead_of(item, main.points[45], None, main, main.cum[45], 2000) is None  # behind us
    pos = (12.90, 77.60)
    north = {"lat": 12.903, "lng": 77.60}
    assert RoadWatch.ahead_of(north, pos, 0, None, 0, 600) is not None
    assert RoadWatch.ahead_of(north, pos, 180, None, 0, 600) is None


def test_osm_snapshot_loads():
    rw = RoadWatch()
    assert len(rw.cameras) > 5 and rw.limits


def test_demo_camera_speeding_and_hazard_still_there(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)
        s.pending = None
        rwmsg = [m for m in s.sent if m["type"] == "roadwatch"]
        assert rwmsg and rwmsg[-1]["cameras"] and rwmsg[-1]["hazards"]
        r = s.route
        cam = s.demo_rw["cameras"][0]
        cam_m = min(range(len(r.cum)), key=lambda i: abs(r.points[i][0] - cam["lat"]) + abs(r.points[i][1] - cam["lng"]))
        i = min(range(len(r.cum)), key=lambda k: abs(r.cum[k] - (r.cum[cam_m] - 250)))
        await s.handle({"type": "location", "lat": r.points[i][0], "lng": r.points[i][1], "speed_kmh": 55})
        await s.director.pump()
        for _ in range(3):
            await asyncio.sleep(0)
        assert any(m["type"] == "limit" and m["kmh"] == 40 for m in s.sent)
        while s.director.current or s.director.queued():
            await finish_current(s)
        s.pending = None
        cam_line = [m for m in said(s) if "camera" in m["text"].lower()]
        assert cam_line and "55" in cam_line[-1]["text"] and cam_line[-1]["kind"] == "alert"
        # over the limit for a while: one gentle line, not a nag
        clock = time.time
        for k in range(3):
            s._over_since = clock() - 10
            s.check_roadwatch()
        await s.director.pump()
        while s.director.current or s.director.queued():
            await finish_current(s)
        assert sum("limit" in m["text"].lower() and "camera" not in m["text"].lower() for m in said(s)) == 1

        hz = s.demo_rw["reports"][0]
        hz_i = min(range(len(r.cum)), key=lambda k: abs(r.points[k][0] - hz["lat"]) + abs(r.points[k][1] - hz["lng"]))
        for d in (-400, -60, 0, 150):
            j = min(range(len(r.cum)), key=lambda k: abs(r.cum[k] - (r.cum[hz_i] + d)))
            s._rw_near = (0.0, [], [])
            await s.handle({"type": "location", "lat": r.points[j][0], "lng": r.points[j][1], "speed_kmh": 25})
            await s.director.pump()
            while s.director.current or s.director.queued():
                await finish_current(s)
        texts = [m["text"] for m in said(s)]
        assert any("waterlogging" in t and "ahead" in t for t in texts)
        ask = said(s)[-1]
        assert ask["asks"] == "hazard_confirm"
        await s.on_text("nahi, it's gone", "en")
        await s.director.pump()
        assert hz["no"] == 1 and hz["expires"] <= time.time()
    asyncio.run(run())


def test_voice_report_saved(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "drive", "lang": "hi"})
        s.greeted = True
        await s.handle({"type": "location", "lat": 12.93, "lng": 77.62, "speed_kmh": 20})
        await s.on_text("yahan bada gaddha hai", "hi")
        await s.director.pump()
        reps = s.svc.roadwatch.reports_near((12.93, 77.62))
        assert reps and reps[0]["kind"] == "pothole"
        await finish_current(s)
        await s.on_text("report", "en")
        await s.director.pump()
        assert said(s)[-1]["asks"] == "report_kind"
        await finish_current(s)
        await s.on_text("accident", "en")
        assert any(r["kind"] == "accident" for r in s.svc.roadwatch.reports_near((12.93, 77.62)))
    asyncio.run(run())
