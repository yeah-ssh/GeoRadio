"""Geo's brain: Sarvam chat + tool calling, grounded in live route/traffic/places data.

Simple commands (navigate, ETA, nearest petrol pump, ...) are answered by the fast rule path in
session.py; everything conversational comes here. Returns None when the LLM is unavailable so
the session can fall back to the rule path.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from typing import TYPE_CHECKING, Optional

from .i18n import BCP47

if TYPE_CHECKING:
    from .news import Headline
    from .session import Session

log = logging.getLogger("georadio.brain")

LANG_NAME = {"en": "English", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil"}

SYSTEM = """You are Geo, a friendly, curious co-passenger sitting next to a driver in {city}. You are voice-only:
the driver is DRIVING and cannot look at a screen, so everything you say is heard, never read.
How you talk:
- Reply in {lang_name} ({lang_code}); mirror the driver's code-mixing (Hinglish, Kanglish...) if they use it.
- 1-2 short spoken sentences (max ~35 words). Round numbers like people do ("about 12 minutes").
- Be a buddy, not a lecturer: when you offer something, end with ONE short question so the driver chooses.
- Never invent places, companies, numbers or news. Use the tools for every fact; if a tool has nothing, say so.
- Never ask the driver to look at, tap or read anything. Never encourage speeding or using the phone.
- If they want to go somewhere, call start_navigation. If several places match, ask which one (name 2).
Right now: time={now}; locality={locality}; road={road}; speed={speed} km/h; destination={dest};
in traffic jam={stuck}; driver likes={likes}.
While stuck in traffic you can offer a quick quiz, the story of where they are, or companies/food/news (start_activity).
You remember past drives: use trip_history for "what did you suggest / tell me / how long did it take".
Geo said recently: {recent}"""


def _tool(name: str, desc: str, props: Optional[dict] = None, req: Optional[list] = None) -> dict:
    params = {"type": "object", "properties": props or {}}
    if req:
        params["required"] = req
    return {"type": "function", "function": {"name": name, "description": desc, "parameters": params}}


TOOLS = [
    _tool("start_navigation", "Find a place and start turn-by-turn navigation there (with live traffic).",
          {"query": {"type": "string", "description": "place name, e.g. 'Manyata Tech Park'"}}, ["query"]),
    _tool("search_destination", "Look up places matching a name without navigating (to disambiguate).",
          {"query": {"type": "string"}}, ["query"]),
    _tool("stop_navigation", "Stop the current navigation."),
    _tool("get_eta", "Time and distance remaining to the destination."),
    _tool("get_traffic_ahead", "Traffic on the route ahead: slow stretch, time to clear, faster alternative."),
    _tool("reroute", "Switch to the faster alternative route. Only if the driver agreed."),
    _tool("find_places", "Nearby places, preferring ones ahead on the route (with side of road).",
          {"category": {"type": "string", "enum": ["fuel", "ev", "atm", "hospital", "dosa", "tea", "coffee",
                                                    "toilet", "food"]}}, ["category"]),
    _tool("nearby_companies", "Companies / offices / tech parks around the driver, ahead on the route first."),
    _tool("company_profile", "What a company does (Wikipedia) and its latest news (Google News).",
          {"name": {"type": "string"}}, ["name"]),
    _tool("news", "Latest news headlines about a topic, or about the local area if no topic is given.",
          {"topic": {"type": "string", "description": "e.g. 'Infosys', 'Bengaluru metro', 'cricket'; empty = local"}}),
    _tool("weather_on_route", "Current weather and rain chance at the destination (or here)."),
    _tool("where_am_i", "Current road and locality."),
    _tool("start_activity", "Start something to do while stuck in traffic.",
          {"kind": {"type": "string", "enum": ["quiz", "story", "phrase", "companies", "food", "news"]}}, ["kind"]),
    _tool("trip_history", "Search the driver's past drives: what Geo suggested or said, places, how long trips took.",
          {"query": {"type": "string", "description": "words to look for, e.g. 'cafe', 'Thoughtworks'; empty = recent"},
           "days": {"type": "number", "description": "how far back, default 14"}}),
    _tool("take_note", "Save a short note or reminder for the driver; it is read back when they arrive.",
          {"text": {"type": "string"}}, ["text"]),
    _tool("report_hazard", "The driver reports a road hazard at their current spot (safety only).",
          {"kind": {"type": "string", "enum": ["pothole", "waterlogging", "accident", "breakdown", "roadwork", "debris"]}},
          ["kind"]),
    _tool("remember_preference", "Remember what the driver likes or dislikes hearing about.",
          {"topic": {"type": "string", "description": "e.g. companies, food, news, cricket, tech"},
           "like": {"type": "boolean"}}, ["topic", "like"]),
]


def _clean(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.S)
    text = re.sub(r"[*_#`]+", "", text)  # no markdown in speech
    return re.sub(r"\s+", " ", text).strip()


def _clamp(text: str, limit: int = 340) -> str:
    """Spoken answers must stay short: cut at the last sentence end before the limit."""
    if len(text) <= limit:
        return text
    cut = max(text.rfind(c, 0, limit) for c in ".?!।")
    return text[: cut + 1] if cut > 80 else text[:limit].rsplit(" ", 1)[0] + "."


class Brain:
    def __init__(self, session: "Session"):
        self.s = session
        self.history: list[dict] = []

    def _system(self) -> str:
        s = self.s
        likes, _ = s.svc.prefs.summary(s.user)
        recent = [i.text for i in s.director.history[-3:]]
        return SYSTEM.format(
            city=s.locality.get("city") or "Bengaluru", lang_name=LANG_NAME[s.lang], lang_code=BCP47[s.lang],
            now=datetime.now().strftime("%a %H:%M"), locality=s.locality.get("locality") or "unknown",
            road=(s.route.street_at(s.pos_m) if s.route else None) or s.locality.get("road") or "unknown",
            speed=round(s.speed_kmh), dest=(s.dest or {}).get("name", "not set"),
            stuck=(f"yes, about {s.jam_tracker.minutes()} more minutes" if s.jam_tracker.stuck else "no"),
            likes=", ".join(likes) or "unknown", recent=" | ".join(recent) or "nothing yet")

    async def _run_tool(self, name: str, args: dict) -> dict:
        s = self.s
        if name == "start_navigation":
            return await s.start_navigation(query=args.get("query", ""), announce=False)
        if name == "search_destination":
            from .search import find_destination
            res = await find_destination(s.svc.client, s.svc.geocoder, args.get("query", ""), s.pos)
            return {"results": [{"name": r["name"], "area": r.get("area"),
                                 "km_away": round((r.get("distance_m") or 0) / 1000, 1)} for r in res]}
        if name == "stop_navigation":
            await s.stop_navigation(announce=False)
            return {"ok": True}
        if name == "get_eta":
            return s.eta_data()
        if name == "get_traffic_ahead":
            return s.traffic_data()
        if name == "reroute":
            via = await s.accept_reroute()
            return {"ok": via is not None, "via": via, "note": "confirmation already spoken; reply with a few words at most"}
        if name == "find_places":
            return await s.nearby_data(args.get("category", "food"))
        if name == "nearby_companies":
            if not s.pos:
                return {"error": "no location yet"}
            comps = await s.svc.companies.nearby(s.pos, s.route, s.pos_m, limit=5)
            return {"companies": [{k: c[k] for k in ("name", "kind", "distance_m", "ahead_m", "side", "well_known")}
                                  for c in comps]}
        if name == "company_profile":
            return await s.svc.companies.profile(args.get("name", ""), s.lang)
        if name == "news":
            topic = (args.get("topic") or "").strip()
            loc = s.locality
            heads = await s.svc.news.headlines(s.lang, loc.get("locality"), loc.get("city") or "Bengaluru",
                                               topic or "local", n=3)
            return {"headlines": [{"title": h.title, "source": h.source} for h in heads]}
        if name == "weather_on_route":
            return await s.weather_data()
        if name == "where_am_i":
            return await s.where_data()
        if name == "start_activity":
            await s.offer(args.get("kind", "quiz"))
            return {"ok": True, "note": "Geo is starting it right now; reply with a few words at most"}
        if name == "trip_history":
            q = (args.get("query") or "").strip()
            days = float(args.get("days") or 14)
            recs = s.svc.journal.recommendations(s.user, days, q)
            trips = [{k: tr.get(k) for k in ("dest_name", "minutes", "jam_minutes", "worst_jam")} | {"when": tr.get("when")}
                     for tr in s.trip_summaries(5)]
            return {"suggestions": recs[:6], "mentions": s.svc.journal.search(s.user, q, days)[:6] if q else [],
                    "recent_trips": trips}
        if name == "take_note":
            s.add_note(args.get("text", ""))
            return {"ok": True}
        if name == "report_hazard":
            r = s.report_hazard(args.get("kind", "debris"), speak=False)
            return {"ok": bool(r)}
        if name == "remember_preference":
            s.svc.prefs.bump(s.user, args.get("topic", ""), 2 if args.get("like") else -2, "explicit")
            return {"ok": True}
        return {"error": "unknown tool"}

    async def ask(self, text: str) -> Optional[str]:
        msgs = [{"role": "system", "content": self._system()}, *self.history[-10:], {"role": "user", "content": text}]
        for _ in range(4):
            msg = await self.s.svc.sarvam.chat(msgs, TOOLS, max_tokens=350)
            if msg is None:
                return None
            calls = msg.get("tool_calls") or []
            if not calls:
                answer = _clamp(_clean(msg.get("content") or ""))
                if answer:
                    self.history = (self.history + [{"role": "user", "content": text},
                                                    {"role": "assistant", "content": answer}])[-10:]
                return answer or None
            msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for c in calls:
                fn = c.get("function", {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    result = await self._run_tool(fn.get("name", ""), args)
                except Exception as e:
                    log.warning("tool %s failed: %s", fn.get("name"), e)
                    result = {"error": str(e)}
                log.info("tool %s(%s) -> %s", fn.get("name"), args, str(result)[:200])
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""),
                             "content": json.dumps(result, ensure_ascii=False)[:3000]})
        return None

    async def _write(self, instruction: str, facts: str, max_tokens: int = 300) -> Optional[str]:
        msgs = [{"role": "system", "content":
                 f"You are Geo, a friendly co-passenger talking to a driver. Speak in {LANG_NAME[self.s.lang]} "
                 f"({BCP47[self.s.lang]}). Spoken style, no lists, no markdown. Use ONLY the facts given; never add "
                 "details that are not in them. " + instruction},
                {"role": "user", "content": facts}]
        msg = await self.s.svc.sarvam.chat(msgs, max_tokens=max_tokens)
        out = _clean((msg or {}).get("content") or "")
        return out or None

    async def company_brief(self, c: dict, prof: dict, where: str) -> Optional[str]:
        about = prof.get("about") or {}
        heads = "\n".join(f"- {h['title']} ({h['source']})" for h in prof.get("news", [])) or "- none"
        facts = (f"Company: {c['name']} (map type: {c.get('kind')}). Where, relative to the driver: {where}.\n"
                 f"Wikipedia: {about.get('description') or '-'}. {(about.get('summary') or '')[:600]}\n"
                 f"Recent headlines:\n{heads}")
        known = ("Explain in one plain sentence what they do or build." if about.get("summary") else
                 "Say what they do only if the headlines make it clear; never guess." if prof.get("news") else
                 "You have no information about what they do: say so honestly in a few words.")
        news = ("Then give the most recent headline about them, naming the source (one sentence)."
                if prof.get("news") else \
            "There is no news: do not mention news at all.")
        return await self._write(
            f"Max 50 words, like a friend chatting. Start with the company name and where it is. {known} {news} "
            "Do not address the listener as 'driver' or 'mate'. End with a short question like "
            "'Want more on them, or another company?'", facts)

    async def company_more(self, name: str, prof: dict) -> Optional[str]:
        about = prof.get("about") or {}
        heads = prof.get("news", [])
        if not heads and not about.get("summary"):
            return None
        facts = (f"Company: {name}.\nWikipedia: {(about.get('summary') or '-')[:1200]}\nHeadlines:\n"
                 + ("\n".join(f"- {h['title']} ({h['source']})" for h in heads) or "- none"))
        return await self._write(
            "The driver asked for more about this company. In at most 3 short sentences (max 65 words), share the "
            "most interesting things from the facts beyond the basics (history, products, the other headlines). "
            "End with: want to hear about another company?", facts)

    async def news_brief(self, heads: list["Headline"], topic: str, locality: Optional[str]) -> Optional[str]:
        """Headlines -> a ~20 s spoken brief, strictly grounded in the headlines."""
        listing = "\n".join(f"- {h.title} (source: {h.source})" for h in heads)
        return await self._write(
            "Summarise these headlines as a short spoken news brief, max 45 words, mentioning each source by "
            "name. No greeting, no sign-off, no question.",
            f"Topic: {topic}. Area: {locality or 'the city'}.\nHeadlines:\n{listing}", max_tokens=250)

    # ------------------------------------------------------------ jam sessions + trip recap
    async def quiz_question(self) -> Optional[dict]:
        """One multiple-choice question about what's around the driver, strictly from Wikipedia facts."""
        s = self.s
        if not s.pos:
            return None
        found = await s.svc.wiki.local(s.pos, s.city_names(), skip={q[5:] for q in s.said.get("quiz", set())
                                                                         if str(q).startswith("wiki:")})
        if not found:
            return None
        summ = found[0]
        msgs = [{"role": "system", "content":
                 "You write ONE multiple-choice quiz question for a driver, spoken aloud, in "
                 f"{LANG_NAME[s.lang]}. Use ONLY the facts given. Exactly 3 short options, one correct. Reply with JSON "
                 'only: {"q": "...", "o": ["...", "...", "..."], "answer": 0, "fact": "one short follow-up fact"}'},
                {"role": "user", "content": f"{summ['title']}: {summ['extract'][:900]}"}]
        msg = await s.svc.sarvam.chat(msgs, max_tokens=300)
        raw = _clean((msg or {}).get("content") or "")
        m = re.search(r"\{.*\}", raw, re.S)
        if not m:
            return None
        try:
            j = json.loads(m.group(0))
            opts = [str(o).strip() for o in j["o"]][:3]
            ans = int(j["answer"])
            if len(opts) != 3 or not 0 <= ans < 3 or not str(j["q"]).strip():
                return None
            return {"id": "wiki:" + summ["title"], "q": str(j["q"]).strip(), "o": opts, "answer": ans,
                    "fact": str(j.get("fact") or "").strip(), "keys": [[], [], []]}
        except (ValueError, KeyError, TypeError):
            return None

    async def story(self, summ: dict, distance_m: float) -> Optional[str]:
        where = "right around here" if distance_m < 300 else f"about {round(distance_m / 100) * 100} metres away"
        facts = f"Place: {summ['title']} ({summ.get('description') or ''}), {where}.\n{summ['extract'][:1500]}"
        return await self._write(
            "Tell the driver the story of this nearby place like a friend would, in 3 to 5 short spoken sentences "
            "(max 90 words). Start with where it is relative to them. No question at the end.", facts, max_tokens=350)

    async def recap(self, card: dict) -> Optional[str]:
        """Two spoken sentences summing up the drive, from the trip card only."""
        facts = [f"The drive took {card['minutes']} minutes" + (f", {card['km']} km." if card.get("km") else ".")]
        if card.get("jam_minutes"):
            facts.append(f"You were stuck in traffic for {card['jam_minutes']} minutes"
                         + (f", mostly at {card['worst_jam']}." if card.get("worst_jam") else "."))
        if card.get("usual_minutes"):
            d = card["minutes"] - card["usual_minutes"]
            facts.append(f"Your usual for this trip is {card['usual_minutes']} minutes, so this was "
                         + (f"{d} minutes slower." if d >= 3 else f"{-d} minutes faster." if d <= -3 else "about usual."))
        if card.get("heard"):
            facts.append("Geo (I) told you about: " + ", ".join(card["heard"]) + ".")
        if card.get("suggested"):
            facts.append("Geo (I) suggested: " + ", ".join(x["name"] for x in card["suggested"]) + ".")
        if card.get("quiz"):
            facts.append(f"You (the driver) scored {card['quiz']['score']} out of {card['quiz']['total']} in my quiz.")
        if card.get("reports"):
            facts.append(f"You reported {card['reports']} road hazard(s) for other drivers.")
        return await self._write(
            "You are Geo, speaking to the driver who just arrived. Sum up the drive in at most 2 short spoken "
            "sentences (max 40 words), addressing the driver as 'you'. Mention the time, the jam, the comparison "
            "with their usual if given, and one highlight. Use ONLY these facts; never suggest or invent anything (no weather, scenery or feelings). "
            "No greeting, no question.", "\n".join(facts), max_tokens=200)
