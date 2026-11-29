"""LLM brain (Sarvam chat + tool calling) for anything the fast-path intents don't cover.

Returns None when the LLM is unavailable so the session can fall back gracefully.
"""
from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING, Optional

from .i18n import BCP47

if TYPE_CHECKING:
    from .news import Headline
    from .session import Session

log = logging.getLogger("georadio.brain")

LANG_NAME = {"en": "English", "hi": "Hindi", "kn": "Kannada", "ta": "Tamil"}

SYSTEM = """You are GeoRadio, a warm, witty local radio host riding along with a commuter in {city}.
The listener is driving or riding a two-wheeler: they can ONLY listen, never look at a screen.
Rules:
- Reply in {lang_name} ({lang_code}), matching the user's code-mixing (e.g. Hinglish) if they used it.
- 1-2 short sentences, spoken style. Round numbers the way people speak ("about 12 minutes").
- Never tell the user to look at, tap or read anything. Never encourage speeding or phone use.
- Use the tools for any fact about traffic, time, places, or to change what's playing. Never invent places or numbers.
- If a tool returns nothing useful, say so briefly and offer something else.
Context: locality={locality}; speed={speed} km/h; destination={dest}; likes={likes}."""

TOOLS = [
    {"type": "function", "function": {"name": "get_eta", "description": "Time and distance remaining to the destination.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "get_traffic_ahead", "description": "Traffic on the route ahead: slow stretch, time to clear, faster alternative.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "reroute", "description": "Switch to the faster alternative route (only if the user agreed).",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "find_nearby", "description": "Find the nearest place of a category, preferring ones ahead on the route.",
        "parameters": {"type": "object", "properties": {"category": {"type": "string", "enum": [
            "fuel", "ev", "atm", "hospital", "dosa", "tea", "coffee", "toilet", "food"]}}, "required": ["category"]}}},
    {"type": "function", "function": {"name": "where_am_i", "description": "Current road and locality.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "play_content", "description": "Change what the radio plays: a news topic or a music mood.",
        "parameters": {"type": "object", "properties": {
            "topic": {"type": "string", "enum": ["local", "tech", "cricket", "business", "movies", "events", "food_spots"]},
            "mood": {"type": "string", "enum": ["lighter", "upbeat"]}}}}},
    {"type": "function", "function": {"name": "skip", "description": "Skip the current segment or song.",
                                      "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "set_preference", "description": "Remember that the user likes or dislikes a topic.",
        "parameters": {"type": "object", "properties": {
            "topic": {"type": "string", "enum": ["local", "tech", "cricket", "business", "movies", "events", "food_spots"]},
            "like": {"type": "boolean"}}, "required": ["topic", "like"]}}},
    {"type": "function", "function": {
        "name": "set_destination", "description": "Set where the user is going (a saved place like office/home, or a locality name).",
        "parameters": {"type": "object", "properties": {"place": {"type": "string"}}, "required": ["place"]}}},
]


class Brain:
    def __init__(self, session: "Session"):
        self.s = session
        self.history: list[dict] = []

    def _system(self) -> str:
        s = self.s
        likes, _ = s.svc.prefs.summary(s.user)
        return SYSTEM.format(city=s.locality.get("city", "Bengaluru"), lang_name=LANG_NAME[s.lang],
                             lang_code=BCP47[s.lang], locality=s.locality.get("locality", "unknown"),
                             speed=round(s.speed_kmh), dest=(s.dest or {}).get("name", "not set"),
                             likes=", ".join(likes) or "unknown")

    async def _tool(self, name: str, args: dict) -> dict:
        s = self.s
        if name == "get_eta":
            return s.eta_data()
        if name == "get_traffic_ahead":
            return s.traffic_data()
        if name == "reroute":
            via = await s.accept_reroute()
            return {"ok": via is not None, "via": via, "note": "confirmation already spoken"}
        if name == "find_nearby":
            return await s.nearby_data(args.get("category", "food"))
        if name == "where_am_i":
            return await s.where_data()
        if name == "play_content":
            await s.cmd_play(topic=args.get("topic"), mood=args.get("mood"))
            return {"ok": True, "note": "content queued; just acknowledge in a few words"}
        if name == "skip":
            await s.cmd_skip()
            return {"ok": True, "note": "already acknowledged"}
        if name == "set_preference":
            s.svc.prefs.bump(s.user, args["topic"], 2 if args.get("like") else -2, "explicit")
            return {"ok": True}
        if name == "set_destination":
            q = args.get("place", "")
            target = s.saved.get(q.lower()) or (await s.svc.geocoder.search(q, s.pos) if s.pos else None)
            if not target:
                return {"error": f"could not find {q}"}
            await s.set_destination(target, announce=False)
            return {"ok": True, **s.eta_data()}
        return {"error": "unknown tool"}

    async def ask(self, text: str) -> Optional[str]:
        msgs = [{"role": "system", "content": self._system()}, *self.history[-6:], {"role": "user", "content": text}]
        for _ in range(3):
            msg = await self.s.svc.sarvam.chat(msgs, TOOLS)
            if msg is None:
                return None
            calls = msg.get("tool_calls") or []
            if not calls:
                answer = (msg.get("content") or "").strip()
                if answer:
                    self.history += [{"role": "user", "content": text}, {"role": "assistant", "content": answer}]
                return answer or None
            msgs.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls})
            for c in calls:  # sarvam-105b may return several calls even with parallel_tool_calls=false
                fn = c.get("function", {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                try:
                    result = await self._tool(fn.get("name", ""), args)
                except Exception as e:
                    log.warning("tool %s failed: %s", fn.get("name"), e)
                    result = {"error": str(e)}
                msgs.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": json.dumps(result, ensure_ascii=False)})
        return None

    async def news_brief(self, heads: list["Headline"], topic: str, locality: Optional[str]) -> Optional[str]:
        """Turn headlines into a ~25 s spoken brief. Grounded strictly in the given headlines."""
        listing = "\n".join(f"- {h.title} (source: {h.source})" for h in heads)
        msgs = [{"role": "system", "content":
                 f"You write spoken radio news briefs in {LANG_NAME[self.s.lang]}. Use ONLY the facts in the "
                 "headlines given; do not add details. Mention each source by name. Max 55 words, no lists, "
                 "no greeting, no sign-off."},
                {"role": "user", "content": f"Topic: {topic}. Area: {locality or 'the city'}.\nHeadlines:\n{listing}"}]
        msg = await self.s.svc.sarvam.chat(msgs, max_tokens=250)
        return (msg or {}).get("content") or None
