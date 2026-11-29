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

    async def _fetch(self, query: str, lang: str) -> list[Headline]:
        lang = norm_lang(lang)
        key = (query, lang)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < 900:
            return hit[1]
        hl, ceid = HL[lang]
        url = f"https://news.google.com/rss/search?q={quote(query + ' when:2d')}&hl={hl}&gl=IN&ceid={ceid}"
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

    async def headlines(self, lang: str, locality: str | None, city: str = "Bengaluru",
                        topic: str = "local", n: int = 2) -> list[Headline]:
        if topic == "local":
            queries = [f"{locality} {city}"] if locality else []
            queries.append(f"{city} traffic OR civic OR BBMP")
            queries.append(city)
        else:
            queries = [f"{TOPIC_QUERY.get(topic, topic)} {city}", TOPIC_QUERY.get(topic, topic) + " India"]
        out: list[Headline] = []
        for q in queries:
            for lang_try in dict.fromkeys([lang, "en"]):
                for h in await self._fetch(q, lang_try):
                    if h.title not in self._served and len(out) < n:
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
