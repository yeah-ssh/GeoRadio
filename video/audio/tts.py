"""Small Sarvam Bulbul v3 helper for the launch video (narrator + the driver's voice)."""
from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import wave
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
CACHE = Path(__file__).parent / "cache"
CACHE.mkdir(exist_ok=True)


def _key() -> str:
    if os.getenv("SARVAM_API_KEY"):
        return os.environ["SARVAM_API_KEY"]
    for line in (ROOT / ".env").read_text().splitlines():
        if line.startswith("SARVAM_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"')
    raise SystemExit("SARVAM_API_KEY missing")


def tts(text: str, speaker: str, lang: str = "en-IN", pace: float = 1.0) -> bytes:
    """Returns WAV bytes (cached on disk by text+voice)."""
    ck = hashlib.sha1(json.dumps([text, speaker, lang, pace]).encode()).hexdigest()[:16]
    path = CACHE / f"{ck}.wav"
    if path.exists():
        return path.read_bytes()
    body = {"text": text, "target_language_code": lang, "model": "bulbul:v3", "speaker": speaker,
            "pace": pace, "speech_sample_rate": 24000}
    r = httpx.post("https://api.sarvam.ai/text-to-speech", json=body, timeout=60,
                   headers={"api-subscription-key": _key()})
    if r.status_code >= 400:
        raise RuntimeError(f"TTS {r.status_code}: {r.text[:300]}")
    clips = [base64.b64decode(a) for a in r.json()["audios"]]
    data = join_wavs(clips)
    path.write_bytes(data)
    return data


def join_wavs(clips: list[bytes], pad_s: tuple[float, float] = (0, 0)) -> bytes:
    frames, params = [], None
    for c in clips:
        with wave.open(io.BytesIO(c)) as w:
            params = params or w.getparams()
            frames.append(w.readframes(w.getnframes()))
    bps = params.sampwidth * params.nchannels * params.framerate
    pre, post = b"\x00" * int(bps * pad_s[0]) , b"\x00" * int(bps * pad_s[1])
    pre, post = pre[: len(pre) // 2 * 2], post[: len(post) // 2 * 2]
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setparams(params)
        w.writeframes(pre + b"".join(frames) + post)
    return out.getvalue()
