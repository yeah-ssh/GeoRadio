"""Jam sessions: things to do with your ears while the road is red.

Each segment knows roughly how long it takes (`est_s`), can take spoken replies, and can pause
when traffic clears and pick up again at the next jam ("back to our quiz, question 3"). The
planner offers the ones that fit the predicted jam, the driver's taste and the time of day.

  quiz     3 questions about where you are (multiple choice, answer by voice)
  story    the story of the junction / neighbourhood you're stuck in
  phrase   a Kannada phrase for the jam, with a repeat-after-me turn
  companies / food / news   the original companion topics (session.py)
"""
from __future__ import annotations

import logging
import random
import re
from typing import TYPE_CHECKING, Optional

from ..director import P1
from ..geo import haversine
from ..i18n import t, w
from ..intents import _norm, classify, has_any, ordinal, yes_no
from ..search import tokens
from .bank import PHRASES, QUIZ, STORIES

if TYPE_CHECKING:
    from ..session import Session

log = logging.getLogger("georadio.segments")

EST = {"quiz": 100, "story": 60, "phrase": 35, "companies": 60, "food": 30, "news": 40}
BASE = {"quiz": 1.3, "story": 1.2, "companies": 1.0, "food": 0.6, "news": 0.6, "phrase": 0.5}
DONT_KNOW = ["don't know", "dont know", "no idea", "not sure", "pata nahi", "nahi pata", "pata nahin", "gottilla",
             "theriyala", "theriyadhu", "skip", "pass", "पता नहीं", "नहीं पता", "ಗೊತ್ತಿಲ್ಲ", "தெரியல", "தெரியாது"]
STOP = ["stop", "enough", "end the quiz", "stop the quiz", "no more", "quit", "bas", "bas karo", "ruko", "nillisu",
        "podhum", "pothum", "बस", "रुको", "ನಿಲ್ಲಿಸು", "ಸಾಕು", "போதும்", "நிறுத்து"]
FILLER = {"the", "a", "an", "it", "is", "its", "it's", "one", "i", "think", "maybe", "answer", "of", "and"}


class Segment:
    id = ""
    est_s = 60

    def __init__(self, s: "Session"):
        self.s = s
        self.done = False

    def ask(self, text: str, **pend) -> None:
        self.s.ask(text, {"type": "segment", "seg": self.id, **pend}, P1, kind="segment")

    async def start(self) -> None: ...

    async def reply(self, text: str) -> bool:
        return False

    def pause_label(self) -> str:
        return w("seg_" + self.id, self.s.lang)

    async def resume(self) -> None:
        await self.start()


# ---------------------------------------------------------------- quiz
class Quiz(Segment):
    id = "quiz"
    est_s = EST["quiz"]

    def __init__(self, s: "Session", n: int = 3):
        super().__init__(s)
        self.n = n
        self.qs: list[dict] = []
        self.i = 0
        self.score = 0
        self.retry = False

    def ask(self, text: str, **pend) -> None:
        if self.qs and self.i < len(self.qs):
            pend.setdefault("options", self.qs[self.i]["o"])
        super().ask(text, **pend)

    def _local(self, q: dict) -> dict:
        loc = q.get(self.s.lang) or q["en"]
        return {"id": q["id"], "q": loc["q"], "o": loc["o"], "fact": loc["fact"], "answer": q["answer"],
                "keys": q.get("keys") or [[]] * 3}

    async def _questions(self) -> list[dict]:
        s = self.s
        asked = s.said.setdefault("quiz", set())
        bank = [q for q in QUIZ if q["id"] not in asked] or list(QUIZ)
        if s.pos:
            near = sorted((q for q in bank if q.get("near") and haversine(s.pos, q["near"]) < 3000),
                          key=lambda q: haversine(s.pos, q["near"]))
        else:
            near = []
        rest = [q for q in bank if q not in near and not q.get("near")]
        if s.mode != "demo":
            random.shuffle(rest)
        picked = [self._local(q) for q in (near + rest)[: self.n]]
        if s.mode != "demo":  # real drives: one fresh question from what's around you, if the LLM can write it
            try:
                fresh = await s.brain.quiz_question()
            except Exception as e:
                log.warning("quiz llm failed: %s", e)
                fresh = None
            if fresh:
                picked = [fresh] + picked[: self.n - 1]
        for q in picked:
            asked.add(q["id"])
        return picked

    def _q_text(self) -> str:
        q = self.qs[self.i]
        a, b, c = q["o"]
        return t("quiz_q", self.s.lang, q=q["q"], a=a, b=b, c=c)

    async def start(self) -> None:
        self.qs = await self._questions()
        self.i, self.score, self.done = 0, 0, False
        self.ask(t("quiz_intro", self.s.lang, n=len(self.qs)) + self._q_text(), q=0)

    async def resume(self) -> None:
        if not self.qs or self.done:
            return await self.start()
        self.retry = False
        self.ask(t("quiz_resume", self.s.lang, n=self.i + 1) + self._q_text(), q=self.i)

    def pause_label(self) -> str:
        return w("seg_quiz_at", self.s.lang).format(n=self.i + 1) if not self.done else w("seg_quiz", self.s.lang)

    def match(self, text: str) -> Optional[int]:
        q = self.qs[self.i]
        idx = ordinal(text)
        if idx is not None:
            return idx
        norm = _norm(text)
        tt = tokens(text) - FILLER
        opts = [tokens(o) - FILLER for o in q["o"]]
        shared = set.intersection(*opts) if opts else set()  # "Board" in all three answers tells us nothing
        score = [len(tt & (o - shared)) + (2 if has_any(norm, [k.lower() for k in q["keys"][j]]) else 0)
                 for j, o in enumerate(opts)]
        best = max(score)
        if best == 0 or score.count(best) > 1:
            return None
        return score.index(best)

    async def reply(self, text: str) -> bool:
        s, lang = self.s, self.s.lang
        norm = _norm(text)
        it = classify(text)
        dk = has_any(norm, DONT_KNOW)
        if not dk and (has_any(norm, STOP) or (it and it.name == "quiet")
                       or (yes_no(text) is False and self.match(text) is None)):
            self.done = True
            s.segment = None
            s.trip_event("quiz", score=self.score, total=self.i, stopped=True)
            s.say(t("quiz_stop", lang, score=self.score, n=self.i), P1, raw=True)
            return True
        q = self.qs[self.i]
        idx = self.match(text)
        if idx is None and not dk:
            if not self.retry:
                self.retry = True
                a, b, c = q["o"]
                self.ask(t("quiz_again", lang, a=a, b=b, c=c), q=self.i)
                return True
            if it is not None:  # clearly asking for something else ("how long to office?")
                return False
        self.retry = False
        ans = q["o"][q["answer"]]
        if idx == q["answer"]:
            self.score += 1
            line = t("quiz_right", lang, fact=q["fact"])
        elif idx is None:
            line = t("quiz_reveal", lang, ans=ans, fact=q["fact"])
        else:
            line = t("quiz_wrong", lang, ans=ans, fact=q["fact"])
        self.i += 1
        if self.i < len(self.qs):
            self.ask(line + t("quiz_next", lang) + self._q_text(), q=self.i)
            return True
        self.done = True
        s.segment = None
        n = len(self.qs)
        cheer = "quiz_cheer_top" if self.score == n else "quiz_cheer_ok" if self.score * 2 >= n else "quiz_cheer_low"
        s.trip_event("quiz", score=self.score, total=n)
        s.svc.prefs.bump(s.user, "quiz", 0.5, "finished")
        s.ask(line + t("quiz_end", lang, score=self.score, n=n, cheer=t(cheer, lang)),
              {"type": "followup", "topic": "quiz"}, P1, kind="segment")
        return True


# ---------------------------------------------------------------- story
class Story(Segment):
    id = "story"
    est_s = EST["story"]

    def __init__(self, s: "Session"):
        super().__init__(s)
        self.text = ""
        self.title = ""

    async def _find(self) -> Optional[tuple[str, str]]:
        s = self.s
        told = s.said.setdefault("stories", set())
        if s.pos:
            local = sorted((x for x in STORIES if x["id"] not in told and haversine(s.pos, x["near"]) < x["radius_m"]),
                           key=lambda x: haversine(s.pos, x["near"]))
            if local:
                x = local[0]
                told.add(x["id"])
                return x["id"], x.get(s.lang) or x["en"]
        if s.mode == "demo" or not s.pos:
            return None
        for summ in await s.svc.wiki.local(s.pos, s.city_names(), skip=told):
            told.add(summ["title"])
            text = await s.brain.story(summ, summ["distance_m"])
            if not text:
                sentences = re.split(r"(?<=[.!?])\s+", summ["extract"])
                text = " ".join(sentences[:3])
            return summ["title"], text
        return None

    async def start(self) -> None:
        found = await self._find()
        self.done = True
        self.s.segment = None
        if not found:
            self.s.ask(t("story_none", self.s.lang), {"type": "topic_choice", "options": ["quiz", "companies", "news"]},
                       P1, kind="segment")
            return
        self.title, self.text = found
        self.s.trip_event("story", title=self.title)
        self.s.svc.prefs.bump(self.s.user, "story", 0.3, "listened")
        self.s.ask(self.text + t("story_more", self.s.lang), {"type": "followup", "topic": "story"}, P1, kind="segment")

    async def resume(self) -> None:
        if self.text:
            self.done = True
            self.s.ask(self.text + t("story_more", self.s.lang), {"type": "followup", "topic": "story"}, P1,
                       kind="segment")
        else:
            await self.start()


# ---------------------------------------------------------------- Kannada phrase of the jam
class Phrase(Segment):
    id = "phrase"
    est_s = EST["phrase"]

    async def start(self) -> None:
        s = self.s
        used = s.said.setdefault("phrases", set())
        pool = [p for p in PHRASES if p["id"] not in used] or PHRASES
        p = pool[0]
        used.add(p["id"])
        lang = s.lang if s.lang in ("en", "hi", "ta") else "en"
        self.ask(t("phrase_teach", lang, say=p["say"][lang], meaning=p["meaning"][lang], when=p["when"][lang]))
        s.trip_event("phrase", phrase=p["say"]["en"])

    async def reply(self, text: str) -> bool:
        s = self.s
        self.done = True
        s.segment = None
        it = classify(text)
        if (it and it.name == "quiet") or yes_no(text) is False:
            s.say("ok", P1)
            return True
        s.ask(t("phrase_praise", s.lang), {"type": "followup", "topic": "phrase"}, P1, kind="segment")
        return True


SEGMENTS = {"quiz": Quiz, "story": Story, "phrase": Phrase}


def plan(s: "Session", clear_s: float, n: int = 3, hour: Optional[int] = None) -> list[str]:
    """What to offer for a jam of about `clear_s` seconds, best first."""
    if s.mode == "demo":
        opts = ["quiz", "story", "companies"]
    else:
        from datetime import datetime
        hour = datetime.now().hour if hour is None else hour
        scores = s.svc.prefs.scores(s.user)
        recent = s.said.setdefault("offered", [])
        cands = [k for k in EST if k != "phrase" or s.lang != "kn"]
        fit = [k for k in cands if EST[k] <= max(clear_s, 90) + 30] or cands

        def score(k: str) -> float:
            v = BASE[k] + scores.get(k, 0.0)
            if k == "food" and (11 <= hour < 14 or 19 <= hour < 22):
                v += 1.2
            if k == "news" and hour < 11:
                v += 0.6
            if k in recent[-3:]:
                v -= 0.8
            return v

        opts = sorted(fit, key=lambda k: -score(k))[:n]
    seg = s.paused_segment
    if seg is not None and not seg.done and seg.id in ("quiz", "story"):
        opts = ["resume_" + seg.id] + [o for o in opts if o != seg.id][: n - 1]
    s.said.setdefault("offered", []).extend(opts)
    return opts
