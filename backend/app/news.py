"""Hyperlocal news from Google News RSS (free, keyless), per locality and language."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from urllib.parse import quote

import feedparser
import httpx

from . import config
from .i18n import norm_lang

log = logging.getLogger("georadio.news")

HL = {"en": ("en-IN", "IN:en"), "hi": ("hi", "IN:hi"), "kn": ("kn", "IN:kn"), "ta": ("ta", "IN:ta")}
# words that prove a headline is actually about this city (any script)
CITY_WORDS = {
    "bengaluru": ["bengaluru", "bangalore", "bbmp", "gba", "bmtc", "namma metro", "बेंगलुरु", "बेंगलुरू",
                  "बेंगलूरु", "बैंगलोर", "ಬೆಂಗಳೂರು", "ಬಿಬಿಎಂಪಿ", "பெங்களூரு", "பெங்களூர்"],
}
# locality names that also mean something else ("Central Silk Board" is a sericulture body)
AMBIGUOUS = {"silk board", "agara", "madiwala"}
JUNK = ("scorecard", "statistics", "live score", "matches, ", "squads", "horoscope", "राशिफल", "gold rate",
        "सोना", "live updates", "live blog", "funding rounds", "list of investors", "company profile",
        "competitors", "employees, revenue", "share price today")

TOPIC_QUERY = {"tech": "technology", "cricket": "cricket", "business": "business",
               "movies": "cinema", "events": "events", "food_spots": "restaurant"}


@dataclass
class Headline:
    title: str
    source: str
    link: str


class News:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self._cache: dict = {}
        self._served: set[str] = set()  # don't repeat headlines in a session-ish window

    async def _fetch(self, query: str, lang: str, window: str = "2d") -> list[Headline]:
        lang = norm_lang(lang)
        key = (query, lang, window)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 900:
            return hit[1]
        hl, ceid = HL[lang]
        url = f"https://news.google.com/rss/search?q={quote(query + f' when:{window}')}&hl={hl}&gl=IN&ceid={ceid}"
        items: list[Headline] = []
        try:
            r = await self.client.get(url, headers={"User-Agent": config.USER_AGENT}, timeout=8,
                                      follow_redirects=True)
            r.raise_for_status()
            for e in feedparser.parse(r.text).entries[:15]:
                title, _, src = e.title.rpartition(" - ")
                if not title:
                    title, src = e.title, ""
                src = src or getattr(getattr(e, "source", None), "title", "") or "Google News"
                items.append(Headline(title.strip(), src.strip(), e.link))
        except Exception as ex:
            log.warning("news fetch failed (%s): %s", query, ex)
        self._cache[key] = (time.time(), items)
        return items

    async def about(self, name: str, n: int = 3) -> list[Headline]:
        """Recent headlines that actually name a company (one request, last 30 days)."""
        key = name.lower().split()[0]
        out: list[Headline] = []
        for h in await self._fetch(name, "en", "30d"):
            low = h.title.lower()
            if key not in low or any(j in low for j in JUNK) or len(h.title) < 25:
                continue
            if all(h.title != o.title for o in out):
                out.append(h)
            if len(out) >= n:
                break
        return out

    async def headlines(self, lang: str, locality: str | None, city: str = "Bengaluru",
                        topic: str = "local", n: int = 2) -> list[Headline]:
        city_words = CITY_WORDS.get(city.lower(), [city.lower()])
        if topic == "local":
            queries = ([f'"{locality}" {city}'] if locality else []) + [f"{city} traffic", f"{city} BBMP", city]
        else:
            queries = [f"{TOPIC_QUERY.get(topic, topic)} {city}", TOPIC_QUERY.get(topic, topic) + " India"]
        out: list[Headline] = []
        window = "30d" if topic.startswith('"') else "2d"  # a named company: its last month, not just today
        for q in queries:
            for lang_try in dict.fromkeys([lang, "en"]):
                for h in await self._fetch(q, lang_try, window):
                    low = h.title.lower()
                    if (h.title in self._served or any(j in low for j in JUNK) or h.title.count("#") > 1
                            or len(h.title) < 25):
                        continue
                    loc_ok = bool(locality) and locality.lower() not in AMBIGUOUS and locality.lower() in low
                    if topic == "local" and not (loc_ok or any(wd in low for wd in city_words)):
                        continue  # "local" must really be local
                    if len(out) < n and all(h.title != o.title for o in out):
                        out.append(h)
                if len(out) >= n:
                    break
            if len(out) >= n:
                break
        for h in out:
            self._served.add(h.title)
        if len(self._served) > 500:
            self._served.clear()
        return out
