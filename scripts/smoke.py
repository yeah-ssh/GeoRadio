"""Check every external service GeoRadio uses, with your real keys from .env.

Usage: backend/.venv/bin/python scripts/smoke.py
Sarvam: TTS -> feed that audio back into STT (round trip) -> chat with a tool call.
Free services: TomTom (if key), OSRM, Google News RSS, Nominatim, Overpass.
"""
import asyncio
import base64
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

import httpx  # noqa: E402

from app import config  # noqa: E402
from app.brain import TOOLS  # noqa: E402
from app.news import News  # noqa: E402
from app.places import Places  # noqa: E402
from app.sarvam import Sarvam  # noqa: E402
from app.traffic import OsrmProvider, TomTomProvider  # noqa: E402

SB, HSR = (12.9177, 77.6233), (12.9119, 77.6527)


async def check(name, coro):
    t = time.time()
    try:
        res = await coro
        ok = bool(res)
        print(f"{'OK  ' if ok else 'FAIL'} {name:<34} {time.time() - t:5.1f}s  {str(res)[:110]}")
        return res
    except Exception as e:
        print(f"FAIL {name:<34} {time.time() - t:5.1f}s  {type(e).__name__}: {e}")


async def main():
    print("features:", config.features())
    async with httpx.AsyncClient() as c:
        if config.SARVAM_API_KEY:
            sv = Sarvam(c)
            clips = await check("Sarvam TTS (hi)", sv.tts("आगे 600 मीटर तक ट्रैफ़िक धीमा है।", "hi"))
            if clips:
                await check("Sarvam STT (round trip)", sv.stt(base64.b64decode(clips[0])))
            await check("Sarvam chat", sv.chat([{"role": "user", "content": "Say hello in Kannada in 5 words."}]))
            msg = await check("Sarvam chat + tool call", sv.chat(
                [{"role": "system", "content": "Use tools for facts."},
                 {"role": "user", "content": "Where is the nearest petrol pump?"}], TOOLS))
            if msg is not None and not msg.get("tool_calls"):
                print("     note: model answered without a tool call; brain still works but check SARVAM_LLM_MODEL")
        else:
            print("SKIP Sarvam (no SARVAM_API_KEY) -> browser speech + rule brain will be used")
        if config.TOMTOM_API_KEY:
            routes = await check("TomTom route + traffic + speed limits", TomTomProvider(c).routes(SB, HSR))
            if routes:
                lims = routes[0].limits
                print(("OK  " if lims else "WARN") + f" TomTom speed-limit sections        {len(lims)}"
                      + (f" (e.g. {lims[0][2]} km/h)" if lims else " (none on this route)"))
            from app.flow import Flow
            await check("TomTom traffic flow (Jam Sense)", Flow(c).at(SB))
        else:
            print("SKIP TomTom (no TOMTOM_API_KEY) -> live mode has no traffic; demo mode unaffected")
        if config.TOMTOM_API_KEY:
            from app.search import find_destination
            from app.geocode import Geocoder
            await check("TomTom search", find_destination(c, Geocoder(c), "Manyata Tech Park", SB))
            r = await c.get(f"https://api.tomtom.com/traffic/map/4/tile/flow/relative0/14/11732/7576.png",
                            params={"key": config.TOMTOM_API_KEY, "tileSize": 256})
            print(("OK  " if r.status_code == 200 else "FAIL") + f" TomTom traffic tile              {r.status_code}")
        from app.companies import Companies
        from app.weather import Weather
        await check("Company profile (Wikipedia+news)", Companies(c, News(c)).profile("Flipkart"))
        await check("Weather (Open-Meteo)", Weather(c).at(SB))
        await check("OSRM route (keyless)", OsrmProvider(c).routes(SB, HSR))
        await check("Google News RSS", News(c).headlines("en", "Koramangala"))
        await check("POIs (local cache/Overpass)", Places(c).search("fuel", SB))


asyncio.run(main())
