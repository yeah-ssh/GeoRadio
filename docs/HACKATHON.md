# GeoRadio: Hackathon Plan (free tier only · 24–36 h · web PWA)

The long-term product plan is in [PLAN.md](PLAN.md). This document is the hackathon cut: every idea from the brief, demoable, with **no paid service anywhere**.

## Free-tier stack

| Need | Service | Cost | Fallback when missing |
|---|---|---|---|
| STT / TTS / LLM, Indian languages | Sarvam AI (`saaras:v3`, `bulbul`, `sarvam-105b`) | signup credits | Browser SpeechRecognition + speechSynthesis, rule-based brain |
| Live traffic, routes, alternatives | TomTom Routing (`sectionType=traffic`, `maxAlternatives=1`) | 2,500 req/day, no card | OSRM (routes and ETA, no traffic) |
| Demo traffic | Real OSRM geometry + scripted Silk Board jam | free | — |
| POIs ("petrol pump", "dosa ahead") | Local OSM snapshot → TomTom Search → Overpass | free | — |
| Locality names | Nominatim + offline Bengaluru gazetteer | free | gazetteer |
| Local news | Google News RSS per locality and language | free, keyless | skip segment, play music |
| Events | `data/events.json` (sample seed) | — | — |
| Music | Generative lo-fi in Web Audio | free, licence-safe | — |
| Map | Leaflet + OSM tiles | free | — |
| HTTPS for the phone | `cloudflared` quick tunnel | free | — |
| Preferences | SQLite | — | — |

## Build order and status

| # | Block | Status |
|---|---|---|
| 1 | Skeleton: FastAPI + WS + static PWA, config, smoke script | ✅ |
| 2 | Voice loop: hold-to-talk → STT → brain → TTS, 4 languages, fast-path intents | ✅ (Sarvam path written; needs a key to verify live) |
| 3 | Traffic: TomTom/OSRM/Demo providers, jam detection, alert, voice reroute, turn cues, ETA | ✅ |
| 4 | Places & Q&A: nearest X ahead on route, left/right side, where am I | ✅ |
| 5 | Radio Director: priority queue, ducking, jam filler (news → food spot → event → taste-weighted), skip/mood/topic | ✅ |
| 6 | Personalisation: SQLite affinities, skip/listen/like signals, "what do you know about me" | ✅ |
| 7 | Polish: PWA manifest + SW, headset button (Media Session), mobile layout, README, demo script | ✅ |
| 8 | Real-key verification (Sarvam, TomTom), phone test over tunnel, pitch video | ⏳ needs your keys and a phone |

Stretch goals: Sarvam realtime STT WebSocket, Android wrapper for real Bluetooth auto-start, Render free-tier deploy.

## 3-minute demo script

1. *(Laptop, demo mode, Hindi selected.)* "Imagine I just got on my bike. My helmet connects…" → tap **Connect helmet**. The greeting gives the ETA and the music starts.
2. Set **15×**. Point at the red stretch at Silk Board. The alert plays: *"…13 मिनट लगेंगे। Tank Bund Road से जाएँ तो 7 मिनट बचेंगे। रास्ता बदलें?"*
3. Say **"nahi"** (to show the jam filler) or **"haan"** (to show the reroute and turn cues).
4. In the jam (set **5×**):
   - local news for Madiwala/HSR with sources
   - "Indian Oil 450 m ahead on your left"
   - a food spot ("interested?" → "yes")
   - an event
5. Say *"kuch halka bajao"* → the music changes. Say *"skip this"* during news → it skips and learns.
6. Switch to Kannada: *"ಹತ್ತಿರದ ಎಟಿಎಂ ಎಲ್ಲಿ?"* → the answer comes in Kannada.
7. Say *"I love cricket"*, then *"what do you know about me"* → it reads back your tastes.
8. Close: "No screen, no hands. 168 hours a year in Bengaluru traffic, made useful."

## Verification
- `cd backend && .venv/bin/python -m pytest -q` runs 41 tests.
- `scripts/e2e_ride.py` drives a full headless ride (both reroute paths) and prints every spoken line.
- `scripts/smoke.py` checks each external service with your keys.
- UI checked in Chrome (desktop + 400 px mobile) via Playwright: no console errors, alert → "haan" → route switch → POI answer.
