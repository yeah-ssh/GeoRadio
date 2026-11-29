# Geo: talk to your map

**Geo is a voice co-passenger on a live map, built for Indian roads.** Say *"Hey Geo, take me to
Manyata Tech Park"* and it navigates with live traffic. It warns you about jams before you reach
them and **asks** before rerouting. If you're stuck, or chose to stay on the road, it asks
what you'd like to hear about:
- companies around you (what they build, their latest news)
- somewhere good to eat on the way
- local news

Then it follows up on your answer. It talks with you, not at you, in English, Hindi, Kannada and Tamil.

> Repo name is GeoRadio for history; the product is **Geo**. There is no music. "Radio" means a
> voice that's with you for the whole drive.

## Try it in 1 minute

```bash
cp .env.example .env      # add SARVAM_API_KEY and TOMTOM_API_KEY (both free tier)
./run.sh                  # http://localhost:8000
./run.sh --tunnel         # + a free HTTPS URL for your phone (GPS + mic need HTTPS)
```

Open it in **Chrome on Android**, tap **Start driving**, allow location and microphone, mount the phone and keep the screen on.

| Tab | What it is |
|---|---|
| **Drive** | Real map, your real GPS, real destinations, TomTom live traffic. This is the product. |
| **Demo** | The same app on a simulated GPS: BTM Layout → Silk Board (rush-hour jam) → HSR Layout, with speed controls. Use it for pitching. |

## What you can say

| You | Geo |
|---|---|
| "Hey Geo, take me to Phoenix Marketcity" | Finds it, routes with live traffic: "It's 9 km, about 35 minutes, heavy near Marathahalli. Let's go." |
| *(nothing, you're driving)* | Turn cues at about 500 m and 100 m. "Heads up, slow traffic for 650 m near Silk Board. A route via Tank Bund Road saves 7 minutes. Want to switch?" |
| "No, stay on this road" | "Okay." A bit later: "We'll be crawling about 12 more minutes. Want to hear about companies around here, a good place to eat, or local news?" |
| "Companies" | "Flipkart's office is 400 m ahead on your left. They run India's biggest e-commerce marketplace; Mint says they're doubling down on quick commerce. More on them, or another company?" |
| "Hungry, something to eat?" | "There's Rameshwaram Cafe 800 m ahead on your left. Want me to remind you when we're close?" |
| "Hey Geo, how long?" / "nearest petrol pump" / "will it rain there?" / "where am I?" | Short answers from live data. |
| "Be quiet" / "chup" | Geo backs off. It never fills silence on its own when you're moving freely. |

Every proactive line ends in a question, the mic opens automatically for the answer (no wake
word needed), and your answers tune what Geo offers first next time.

## How it works

```
Phone (Chrome PWA)                                  Backend (FastAPI, one WebSocket per drive)
 MapLibre GL + OpenFreeMap vector map ◄─ route ──── Session
 GPS watchPosition ─────────── location ──────────►  ├─ TomTom routing + traffic + guidance (re-polled 75 s)
 "Hey Geo" (continuous SpeechRecognition)            ├─ Director: P0 traffic/turns > P1 answers > P2 companion
 VAD recorder ──────────── utterance (WAV) ────────►  ├─ Sarvam saaras STT → fast intents │ Sarvam-105B + tools
 Speaker ◄──────────── say (Bulbul TTS audio) ──────  ├─ Companion: stuck? → ask → companies/food/news → follow-up
 TomTom traffic tiles ◄── /api/traffic-tile proxy     └─ Companies (OSM + Wikipedia + Google News), POIs, weather
```

| Need | Free-tier choice |
|---|---|
| Map | MapLibre GL JS + [OpenFreeMap](https://openfreemap.org) vector tiles (no key) |
| Live traffic, routes, turn guidance, search, traffic tiles | TomTom (2,500 req/day free; the tile proxy keeps the key server-side) |
| Speech in/out, brain | Sarvam AI: saaras:v3 STT, bulbul:v3 TTS, sarvam-105b-conversations with tool calling |
| Wake word | Chrome's built-in SpeechRecognition (continuous), matching "Hey Geo / Hey Jio" in 4 scripts |
| Companies | OpenStreetMap office/tech-park snapshot of Bengaluru (`data/offices.json`) + TomTom POIs → Wikipedia summary + Google News |
| Food & places | Local OSM snapshot → TomTom → Overpass |
| Weather | Open-Meteo (no key) |

## Develop

```bash
cd backend && .venv/bin/python -m pytest -q             # 61 tests, no network
.venv/bin/python ../scripts/smoke.py                     # checks every live service with your keys
.venv/bin/python ../scripts/e2e_ride.py demo             # headless demo drive: prints the whole conversation
.venv/bin/python ../scripts/e2e_ride.py drive            # headless live drive with real TomTom routing
python3 scripts/build_offices.py                         # refresh the companies snapshot from OSM
```

## Honest limitations (hackathon build)

- **Wake word needs the screen on.** Chrome stops recognition when the screen locks, so the app holds a screen wake lock. Some Android phones play a short beep each time recognition restarts. The production fix is a native shell with an on-device wake-word engine (e.g. Porcupine).
- **You can't interrupt Geo by voice.** The mic is paused while Geo speaks to avoid hearing itself. Tap the orb to cut it off.
- The companies snapshot covers Bengaluru; elsewhere Geo falls back to TomTom POI search (names only, plus whatever Wikipedia knows).
- The Demo tab's jam is scripted, so it's identical every time. The Drive tab is all live data.

See `docs/HACKATHON.md` for the demo script and `docs/PLAN.md` / `docs/ARCHITECTURE.md` for the longer-term product plan.
