# GeoRadio 📻🛵

**A live radio that knows where you are, and that you can talk to.**

GeoRadio plays like a radio and starts when your phone connects to your helmet or car. When you reach a jam, it lowers the music and tells you what a map would:

> "Heads up. Slow traffic for the next 650 metres near Outer Ring Road. About 13 minutes to clear. There's a route via Tank Bund Road that saves you 7 minutes. Want to switch?"

You say **"haan"** or **"nahi"**. While you're stuck, it fills the time with your area:
- local news (with sources named)
- an event nearby
- "there's an Indian Oil pump 450 m ahead on your left"
- a dosa place up the road

You steer it with your voice: *"play tech news"*, *"kuch halka bajao"*, *"skip this"*, *"what do you know about me"*. It speaks **English, Hindi, Kannada and Tamil**, including code-mixed speech.

> Hackathon build. **Free tier only.** Runs with **zero API keys** in demo mode. See [docs/HACKATHON.md](docs/HACKATHON.md) for the plan and what's done.

## Quick start

```bash
./run.sh                 # → http://localhost:8000  (creates the venv on first run)
./run.sh --tunnel        # + free HTTPS URL for your phone (mic & GPS need HTTPS)
```

Open the page, choose **Replay a rush-hour ride**, then tap **Connect helmet & start**. Then:
- **Hold the big button** (or the space bar) to talk, or type a command in the side panel.
- Use **5× or 15×** replay speed to reach Silk Board quickly.
- Change the language from the selector. GeoRadio also switches to whatever language you speak.

### Add keys (optional, all free)

```bash
cp .env.example .env     # then fill in:
SARVAM_API_KEY=...       # Sarvam STT + TTS + LLM, Indian languages (natural voice, real tool-calling brain)
TOMTOM_API_KEY=...       # live traffic for real rides (2,500 req/day free, no card)
backend/.venv/bin/python scripts/smoke.py   # checks every service with your keys
```

| Without the key | With the key |
|---|---|
| Browser `speechSynthesis` voice + browser speech recognition | Sarvam Bulbul voice + Sarvam Saaras STT (handles Hinglish, Kannada and Tamil far better) |
| Rule-based brain: about 20 intents in 4 languages | Sarvam-105B with tool calling for open questions, plus LLM-written news briefs |
| Demo: scripted jam on real Silk Board road geometry. Live: routes and ETA only | TomTom live traffic, jam sections, alternative routes |

## What's in the demo ride
A real road route from BTM Layout through **Central Silk Board** to HSR Layout. The geometry comes from OSRM/OpenStreetMap, and a scripted rush-hour jam (600 m at 3 km/h) is placed on the junction.
1. **Connect** → greeting with ETA, and generative lo-fi music starts.
2. About 1.3 km before Silk Board → **traffic alert** and **reroute offer** (the alternative is drawn as a green dashed line).
3. **"haan"** → switches route and gives spoken turn cues. **"nahi"** → stays, and the jam gets filled with content:
   - local news for the locality you're in (live Google News, sources named)
   - a food spot ahead, from real OSM data ("interested?" → "yes" → reminder when you're close)
   - a nearby event
   - topic news weighted by your preferences
4. Ask anything, any time:
   - "office kitna time?"
   - "nearest petrol pump"
   - "ಹತ್ತಿರದ ಎಟಿಎಂ ಎಲ್ಲಿ?"
   - "where am I"
   - "just music"
   - "I love cricket"
   - "what do you know about me"
5. Arrival announcement.

## How it works

```
Browser (PWA)                              FastAPI backend (one WebSocket per ride)
 map + replay/GPS ── location 1 Hz ──────► Session ─► traffic.py  jam detection, reroute (TomTom | OSRM | Demo)
 hold-to-talk ───── WAV / text ──────────►   │        intents.py  fast path, 4 languages, no LLM
                                             │        brain.py    Sarvam LLM + tools (open questions)
 voice + ducking ◄── say (text + audio) ─────┤        director.py priority queue: P0 alerts > P1 answers > P2 spots > P3 news
 generative music ◄─ music mood/next ────────┤        news.py (Google News RSS) · places.py (OSM/TomTom) · events.py
                                             └──────  prefs.py    SQLite: likes, skips, listens → what plays next
```

- **Radio Director:** traffic alerts interrupt anything. Your questions interrupt filler. Talk segments only play when you're crawling or stopped (under 12 km/h, or inside a jam). At cruising speed it's music only.
- **Personalisation:** skips count −1, finishing a segment +0.5, "I love X" +2, "less of this" −2. Topics at −2 or below are dropped. You can ask "what do you know about me".
- **Music** is synthesised live in the browser (Web Audio), so there are no licensing issues. Moods are chill, lighter and upbeat.
- **Helmet button:** tick "Use headset / helmet play-pause button" and the Bluetooth play/pause button opens the mic. Next-track skips. This is best-effort through the Media Session API.

## Tests
```bash
cd backend && .venv/bin/python -m pytest -q                 # 41 unit tests: traffic, intents, director, prefs, events
.venv/bin/python ../scripts/e2e_ride.py ws://localhost:8000/ws --reroute no   # headless full ride against a running server
```

## Project layout
```
backend/app/   main.py (WS + static) · session.py (ride state) · director.py · traffic.py · intents.py · brain.py
               sarvam.py · news.py · places.py · geocode.py · events.py · prefs.py · i18n.py (all phrases, 4 languages)
web/           index.html · app.js (map, replay, UI) · audio.js (music + voice + ducking) · mic.js (WAV/VAD) · sw.js
data/          demo/routes.json (OSRM) · demo/pois.json (OSM snapshot) · localities.json · events.json (SAMPLE seed)
scripts/       smoke.py · e2e_ride.py · build_demo_routes.py · build_demo_pois.py
docs/          HACKATHON.md (this build) · PLAN.md, ARCHITECTURE.md, … (long-term product plan)
```

## Honest limitations
- `data/events.json` is **sample seed data** for the demo. Replace it with real listings before presenting events as fact.
- Demo traffic is scripted. Live traffic needs a TomTom key and has only been checked by the smoke test, not on a real ride yet.
- A web app can't start itself on Bluetooth connect. The "Connect helmet" button simulates this. Real auto-start needs the Android wrapper (see `docs/PLAN.md`, Phase 4).
- Public Overpass servers are slow, so POIs come from a local OSM snapshot of south-east Bengaluru (`scripts/build_demo_pois.py` rebuilds it for any area).

Map data © OpenStreetMap contributors. Road geometry from OSRM. News from Google News RSS (headlines with sources named).
