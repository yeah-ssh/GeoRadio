"""Sarvam AI client: speech-to-text, text-to-speech, chat (tool calling).

Every call degrades gracefully: on any failure we return None, and the caller falls back
(browser speech recognition / speechSynthesis on the client, rule-based brain on the server).
Model ids are configurable in .env because Sarvam renames models fairly often.
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Optional

import httpx

from . import config
from .i18n import BCP47, norm_lang

log = logging.getLogger("georadio.sarvam")

# One consistent voice for Geo in every language (bulbul:v3 speakers; override in .env)
SPEAKERS = {"en": config.SARVAM_TTS_SPEAKER, "hi": config.SARVAM_TTS_SPEAKER,
            "kn": config.SARVAM_TTS_SPEAKER, "ta": config.SARVAM_TTS_SPEAKER}


class Sarvam:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        self.key = config.SARVAM_API_KEY
        self._tts_cache: dict[str, list[str]] = {}
        self._tts_simple = False  # flips on if the configured model/speaker is rejected

    @property
    def headers(self) -> dict:
        return {"api-subscription-key": self.key, "Authorization": f"Bearer {self.key}"}

    # ------------------------------------------------------------------ STT
    async def stt(self, wav: bytes) -> Optional[tuple[str, str]]:
        if not config.USE_SARVAM_VOICE:
            return None
        for model in dict.fromkeys([config.SARVAM_STT_MODEL, "saarika:v2.5"]):
            try:
                r = await self.client.post(
                    f"{config.SARVAM_BASE}/speech-to-text", headers=self.headers,
                    files={"file": ("speech.wav", wav, "audio/wav")},
                    data={"model": model, "language_code": "unknown"}, timeout=20)
                if r.status_code >= 400:
                    log.warning("STT %s -> %s %s", model, r.status_code, r.text[:200])
                    continue
                j = r.json()
                return j.get("transcript", "").strip(), norm_lang(j.get("language_code"))
            except Exception as e:  # network etc.
                log.warning("STT error: %s", e)
        return None

    # ------------------------------------------------------------------ TTS
    @staticmethod
    def _chunks(text: str, limit: int = 450) -> list[str]:
        parts, cur = [], ""
        for s in re.split(r"(?<=[.!?।])\s+", text):
            if len(cur) + len(s) + 1 > limit and cur:
                parts.append(cur)
                cur = s
            else:
                cur = f"{cur} {s}".strip()
        if cur:
            parts.append(cur)
        return parts

    async def tts(self, text: str, lang: str) -> Optional[list[str]]:
        """Returns a list of base64 WAV clips (played back-to-back), or None."""
        if not config.USE_SARVAM_VOICE or not text.strip():
            return None
        lang = norm_lang(lang)
        ck = hashlib.sha1(f"{lang}|{text}".encode()).hexdigest()
        if ck in self._tts_cache:
            return self._tts_cache[ck]
        out = []
        for chunk in self._chunks(text):
            body = {"text": chunk, "target_language_code": BCP47[lang]}
            if not self._tts_simple:
                body.update({"model": config.SARVAM_TTS_MODEL, "speaker": SPEAKERS[lang]})
            try:
                r = await self.client.post(f"{config.SARVAM_BASE}/text-to-speech", headers=self.headers,
                                           json=body, timeout=20)
                if r.status_code >= 400 and not self._tts_simple:
                    log.warning("TTS %s rejected (%s), retrying with API defaults: %s",
                                config.SARVAM_TTS_MODEL, r.status_code, r.text[:200])
                    self._tts_simple = True
                    r = await self.client.post(f"{config.SARVAM_BASE}/text-to-speech", headers=self.headers,
                                               json={"text": chunk, "target_language_code": BCP47[lang]}, timeout=20)
                r.raise_for_status()
                out.extend(r.json().get("audios", []))
            except Exception as e:
                log.warning("TTS error: %s", e)
                return None
        if len(self._tts_cache) > 300:
            self._tts_cache.clear()
        self._tts_cache[ck] = out
        return out or None

    # ------------------------------------------------------------------ LLM
    async def chat(self, messages: list[dict], tools: Optional[list[dict]] = None,
                   max_tokens: int = 400) -> Optional[dict]:
        if not config.USE_LLM:
            return None
        body = {"model": config.SARVAM_LLM_MODEL, "messages": messages, "temperature": 0.4,
                "max_tokens": max_tokens}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            r = await self.client.post(f"{config.SARVAM_BASE}/v1/chat/completions", headers=self.headers,
                                       json=body, timeout=30)
            if r.status_code >= 400:
                log.warning("chat -> %s %s", r.status_code, r.text[:300])
                return None
            msg = r.json()["choices"][0]["message"]
            if msg.get("content"):
                msg["content"] = re.sub(r"<think>.*?</think>", "", msg["content"], flags=re.S).strip()
            return msg
        except Exception as e:
            log.warning("chat error: %s", e)
            return None
