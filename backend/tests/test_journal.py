"""Trip Journal: trips are recorded, recapped on arrival, recalled by voice, and deletable."""
import asyncio
import time

from app.journal import RECOMMEND, Journal
from tests.test_companion import finish_current, said, session  # noqa: F401  (fixture)

OFFICE = {"name": "Office", "lat": 12.91, "lng": 77.64}


def test_trip_lifecycle_and_user_scoping(tmp_path):
    j = Journal(tmp_path / "j.db")
    tid = j.start("u1", "drive", {"name": "Home", "lat": 12.93, "lng": 77.62}, OFFICE)
    j.path(tid, 0, (12.93, 77.62), 20, False)
    j.path(tid, 1, (12.92, 77.63), 3, True)
    j.event(tid, RECOMMEND, (12.92, 77.63), type="food", name="Rameshwaram Cafe", lat=12.92, lng=77.63)
    j.event(tid, "note", None, text="call the bank")
    j.finish(tid, ended=time.time(), km=4.2, minutes=31, jam_minutes=12, worst_jam="Silk Board", arrived=True,
             recap_text="31 minutes", recap={"minutes": 31})
    assert [t["id"] for t in j.trips("u1")] == [tid]
    assert j.trips("u2") == [] and j.trip("u2", tid) is None  # someone else can't read it
    full = j.trip("u1", tid)
    assert full["path"][1][3] == 1 and [e["kind"] for e in full["events"]] == [RECOMMEND, "note"]
    assert full["recap"] == {"minutes": 31}
    recs = j.recommendations("u1", query="cafe")
    assert recs[0]["name"] == "Rameshwaram Cafe" and recs[0]["on_way_to"] == "Office" and recs[0]["when"]
    assert j.search("u1", "bank")[0]["text"] == "call the bank"
    assert j.delete("u2") == 0 and j.delete("u1", tid) == 1 and j.trips("u1") == []


def test_usual_needs_two_trips_and_uses_median(tmp_path):
    j = Journal(tmp_path / "j.db")

    def trip(mins, dest=OFFICE):
        t = j.start("u", "drive", None, dest)
        j.finish(t, ended=time.time(), km=5, minutes=mins, jam_minutes=5, worst_jam=None, arrived=True,
                 recap_text="", recap={})

    trip(30)
    assert j.usual("u", "drive", OFFICE) is None
    trip(20)
    trip(25)
    trip(90, {"name": "Airport", "lat": 13.2, "lng": 77.7})
    assert j.usual("u", "drive", OFFICE)["minutes"] == 25


def test_demo_seed_runs_once(tmp_path):
    j = Journal(tmp_path / "j.db")
    pts = [(12.93 + i * 0.001, 77.62) for i in range(50)]
    j.seed_demo("u", pts, {"name": "Home"}, OFFICE, [22, 24])
    j.seed_demo("u", pts, {"name": "Home"}, OFFICE, [22, 24])
    assert len(j.trips("u", "demo")) == 2 and j.usual("u", "demo", OFFICE)["minutes"] == 23


def test_demo_drive_records_and_recaps(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)
        assert s.trip is not None
        s.add_note("call the bank")
        await s.company_detail({"name": "Flipkart", "lat": 12.92, "lng": 77.62})
        end = s.route.points[-1]
        await s.handle({"type": "location", "lat": end[0], "lng": end[1], "speed_kmh": 5})
        for _ in range(5):
            await asyncio.sleep(0)
        await s.director.pump()
        saved = [m for m in s.sent if m["type"] == "trip_saved"]
        assert saved, "arrival should save the trip"
        card = saved[-1]["trip"]["card"]
        assert card["notes"] == ["call the bank"] and "Flipkart" in card["heard"]
        assert card["jam_minutes"] > 0 and card["worst_jam"] and card["usual_minutes"]
        while s.director.current or s.director.queued():
            await finish_current(s)
        recap = [m for m in said(s) if m["kind"] == "recap"]
        assert recap and "call the bank" in recap[-1]["text"] and "trips" in recap[-1]["text"]
        trips = s.svc.journal.trips(s.user, "demo")
        assert trips[0]["arrived"] == 1 and trips[0]["seeded"] == 0
    asyncio.run(run())


def test_voice_recall_and_forget(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "demo", "lang": "en"})
        await s.handle({"type": "start_demo"})
        await finish_current(s)
        s.trip_event(RECOMMEND, type="food", category="cafe", name="Third Wave Coffee", lat=12.93, lng=77.62)
        await s.on_text("where was that cafe you suggested", "en")
        await s.director.pump()
        ask = said(s)[-1]
        assert "Third Wave Coffee" in ask["text"] and ask["asks"] == "pick_place"
        await finish_current(s)
        s.pending = None
        await s.on_text("forget my trips", "en")
        await s.director.pump()
        assert said(s)[-1]["asks"] == "confirm_forget"
        await finish_current(s)
        await s.on_text("yes", "en")
        assert s.svc.journal.trips(s.user) == [] and s.trip is None
        assert any(m["type"] == "trips_changed" for m in s.sent)
    asyncio.run(run())


def test_trips_api_is_scoped_to_user(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    j = Journal(tmp_path / "api.db")
    tid = j.start("alice", "drive", {"name": "Home"}, OFFICE)
    j.finish(tid, ended=time.time(), km=3, minutes=20, jam_minutes=4, worst_jam=None, arrived=True,
             recap_text="20 minutes", recap={"minutes": 20})
    with TestClient(main.app) as c:
        monkeypatch.setattr(main.svc, "journal", j)
        _api_checks(c, tid)


def _api_checks(c, tid):
    assert [t["id"] for t in c.get("/api/trips", params={"user": "alice"}).json()["trips"]] == [tid]
    assert c.get("/api/trips", params={"user": "bob"}).json()["trips"] == []
    assert c.get(f"/api/trips/{tid}", params={"user": "bob"}).status_code == 404
    assert c.get(f"/api/trips/{tid}", params={"user": "alice"}).json()["recap"]["minutes"] == 20
    assert c.delete(f"/api/trips/{tid}", params={"user": "bob"}).status_code == 404
    assert c.delete(f"/api/trips/{tid}", params={"user": "alice"}).json() == {"ok": True}
