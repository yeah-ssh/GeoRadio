"""Jam Sessions: the quiz, story, Kannada phrase, voice notes, running-late and the planner."""
import asyncio
from datetime import datetime

from app.intents import classify, deadline_from, hazard_kind, is_report, note_text
from app.segments import EST, plan
from tests.test_companion import finish_current, said, session  # noqa: F401  (fixture)


async def _demo(s, lang="en"):
    await s.handle({"type": "hello", "mode": "demo", "lang": lang})
    await s.handle({"type": "start_demo"})
    await finish_current(s)
    s.pending = None


async def drain(s):
    await s.director.pump()
    while s.director.current or s.director.queued():
        await finish_current(s)


async def _say(s, text, lang="en"):
    await finish_current(s)
    await s.on_text(text, lang)
    await s.director.pump()
    return said(s)[-1]


def test_quiz_full_round(session):
    async def run():
        s = session
        await _demo(s)
        await s.offer("quiz")
        await s.director.pump()
        q1 = said(s)[-1]
        assert q1["asks"] == "segment" and q1["options"] and len(s.segment.qs) == 3
        a = await _say(s, "hmm, the tea board maybe")           # wrong
        assert "Central Silk Board" in a["text"] and a["asks"] == "segment"
        b = await _say(s, "banana")                              # not an option: asked again once
        assert b["asks"] == "segment" and "was that" in b["text"]
        c = await _say(s, "no idea")                             # reveal
        assert c["asks"] == "segment"
        ans = s.segment.qs[2]["o"][s.segment.qs[2]["answer"]]
        d = await _say(s, ans)                                   # right
        assert d["asks"] == "followup" and d["topic"] == "quiz" and "1 out of 3" in d["text"]
        assert s.segment is None
        ev = s.svc.journal.events(s.trip["id"], "quiz")
        assert ev and ev[0]["score"] == 1 and ev[0]["total"] == 3
    asyncio.run(run())


def test_quiz_stop_and_hindi_dont_know(session):
    async def run():
        s = session
        await _demo(s, "hi")
        await s.offer("quiz")
        await s.director.pump()
        r = await _say(s, "nahi pata", "hi")
        assert r["asks"] == "segment" and s.segment is not None  # "don't know" is not "stop"
        r = await _say(s, "bas karo", "hi")
        assert s.segment is None and r.get("asks") is None
    asyncio.run(run())


def test_question_mid_quiz_is_answered_then_quiz_resumes(session):
    async def run():
        s = session
        await _demo(s)
        await s.offer("quiz")
        await s.director.pump()
        await _say(s, "banana")  # uses up the retry
        await finish_current(s)
        await s.on_text("how long to office", "en")
        await drain(s)
        texts = [m for m in said(s)][-2:]
        assert texts[-1]["asks"] == "segment" and s.segment is not None
    asyncio.run(run())


def test_story_and_phrase(session):
    async def run():
        s = session
        await _demo(s)
        s.pos = (12.9177, 77.6233)  # Silk Board
        await s.offer("story")
        await s.director.pump()
        st = said(s)[-1]
        assert st["asks"] == "followup" and st["topic"] == "story" and "Silk" in st["text"]
        await finish_current(s)
        s.pending = None
        await s.offer("phrase")
        await s.director.pump()
        ph = said(s)[-1]
        assert ph["asks"] == "segment" and "Kannada" in ph["text"]
        r = await _say(s, "swalpa adjust maadi")
        assert r["asks"] == "followup" and s.segment is None
    asyncio.run(run())


def test_topic_choice_ordinals_follow_the_offer(session):
    async def run():
        s = session
        await _demo(s)
        s.ask("x", {"type": "topic_choice", "options": ["quiz", "story", "companies"]})
        await s.director.pump()
        await _say(s, "the second one")
        assert any(m.get("topic") == "story" for m in said(s)[-1:])
    asyncio.run(run())


def test_voice_note_mid_conversation_keeps_question(session):
    async def run():
        s = session
        await _demo(s)
        await s.offer("quiz")
        await s.director.pump()
        await finish_current(s)
        await s.on_text("note: call the bank tomorrow", "en")
        await s.director.pump()
        assert "call the bank tomorrow" in said(s)[-1]["text"]
        assert s.trip["notes"] == ["call the bank tomorrow"] and s.segment is not None
    asyncio.run(run())


def test_running_late_drafts_message(session):
    async def run():
        s = session
        await _demo(s)
        await _say(s, "I have a meeting at 6 am")
        assert s.deadline is not None
        s.late_warned = False
        s.deadline = datetime.now()  # already past: we're late
        s.late_tick(force=True)
        await drain(s)
        ask = said(s)[-1]
        assert ask["asks"] == "late_msg"
        await _say(s, "yes")
        draft = [m for m in s.sent if m["type"] == "share_draft"]
        assert draft and "late" in draft[-1]["text"].lower()
    asyncio.run(run())


def test_intent_helpers():
    assert note_text("Geo, note: buy milk") == "buy milk"
    assert note_text("remind me to call mom") == "call mom"
    assert hazard_kind("big pothole here") == "pothole" and hazard_kind("paani bhara hai") == "waterlogging"
    assert is_report("pothole") and is_report("report an accident") and not is_report("any potholes ahead?")
    assert classify("quiz me").name == "quiz" and classify("tell me a story").name == "story"
    assert classify("forget my trips").name == "forget_trips"
    d = deadline_from("my meeting is at 7", datetime(2026, 1, 5, 17, 0))
    assert d.hour == 19 and d.day == 5
    d = deadline_from("meeting at 9:30", datetime(2026, 1, 5, 22, 0))
    assert d.hour == 9 and d.day == 6


def test_planner_fits_the_jam(session):
    async def run():
        s = session
        await s.handle({"type": "hello", "mode": "drive", "lang": "en"})
        assert plan(s, 900, hour=16)[0] == "quiz"
        assert plan(s, 900, hour=16)[0] != "quiz"  # just offered: something else leads next time
        short = plan(s, 20, hour=16)
        assert all(EST[k] <= 120 for k in short) and len(short) == 3
    asyncio.run(run())


def test_planner_offers_food_at_lunch(session):
    async def run():
        await session.handle({"type": "hello", "mode": "drive", "lang": "en"})
        assert plan(session, 600, hour=13)[0] == "food"
    asyncio.run(run())
