# Geo: talk to your map

**Geo is a voice co-passenger on a live map, built for Indian roads.** Say *"Hey Geo, take me to
Manyata Tech Park"* and it navigates with live traffic. It warns you about jams before you reach
them and **asks** before rerouting. If you're stuck, or chose to stay on the road, it asks
what you'd like to hear about:
- companies around you (what they build, their latest news)
- somewhere good to eat on the way
- local news

Then it follows up on your answer. It talks with you, not at you, in English, Hindi, Kannada and Tamil.

What makes it more than a voice assistant on a map:

- **Jam Sense.** The moment the road under you turns red, with or without a destination, Geo starts
  the conversation within about 12 seconds. It knows the jam from three signals: the route's traffic,
  TomTom's live flow at your exact spot, and your own crawl. It says how long the jam will last and how
  that compares with your usual, then offers what fits: a quick quiz about where you are, the story of
  the junction, a Kannada phrase, companies around you, food or news. When the road opens up it pauses
  ("we'll pick the quiz up at question 3, eyes ahead") and offers to resume in the next jam.
- **Trip Journal.** Every drive is saved: the path with the jam in red, what you talked about, what Geo
  suggested, your voice notes. On arrival Geo gives a two-line recap. Later you can ask "where was
  that cafe you suggested yesterday?", open **Your trips**, navigate to a suggestion, or share a commute
  card. "Forget my trips" deletes all of it.
- **Road Watch (safety only).** Speed limits on your route (TomTom, plus an OpenStreetMap snapshot for
  free driving), speed and red-light cameras, and hazards you report by voice ("pothole", "paani bhara
  hai"). The next driver hears "someone reported waterlogging 300 metres ahead", and after passing it
  Geo asks "was it still there?", so reports clean themselves up. No police-checkpoint reports.

> Repo name is GeoRadio for history; the product is **Geo**. There is no music. "Radio" means a
> voice that's with you for the whole drive.

## Try it in 1 minute

```bash
cp .env.example .env      # add SARVAM_API_KEY and TOMTOM_API_KEY (both free tier)
./run.sh                  # http://localhost:8000
./run.sh --tunnel         # + a free HTTPS URL for your phone (GPS + mic need HTTPS)
```

**With Docker** (nothing else to install):

```bash
cp .env.example .env                          # add SARVAM_API_KEY and TOMTOM_API_KEY
docker compose up --build                     # http://localhost:8000
docker compose --profile phone up --build     # + an HTTPS link for your phone, printed in the "tunnel" logs
```

**Permanent link (free):** [![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/yeah-ssh/GeoRadio)
Sign in to Render, paste the two API keys, and you get an `https://….onrender.com` link that works for anyone.
The free plan sleeps after 15 minutes without visitors; the first visit after that takes about a minute.

Open it in **Chrome on Android** and tap **Start driving**. A short check asks for location and the
microphone (with the exact fix if either is blocked) and has you say "Hey Geo" once to confirm the wake
word works on your phone. Mount the phone and keep Geo on screen.

| Tab | What it is |
|---|---|
| **Drive** | Real map, your real GPS, real destinations, TomTom live traffic. This is the product. |
| **Demo** | The same app on a simulated GPS: BTM Layout → Silk Board (rush-hour jam) → HSR Layout, with speed controls. In about 5 minutes at 6× it shows everything: a speed camera, the jam opener and quiz, the pause when the road clears, a waterlogging report with "still there?", the arrival recap against four earlier commutes, and the Trips screen. Use it for pitching. |

## What you can say

| You | Geo |
|---|---|
| "Hey Geo, take me to Phoenix Marketcity" | Finds it, routes with live traffic: "It's 9 km, about 35 minutes, heavy near Marathahalli. Let's go." |
| *(nothing, you're driving)* | Turn cues at about 500 m and 100 m. "Heads up, slow traffic for 650 m near Silk Board. A route via Tank Bund Road saves 7 minutes. Want to switch?" |
| "No, stay on this road" | "Okay." A bit later: "We'll be crawling about 12 more minutes. Want to hear about companies around here, a good place to eat, or local news?" |
| "Companies" | "There are 3 companies along the way: Ascent HR, 400 metres ahead on your right, Spectro Cloud, 600 metres ahead on your right, and Thoughtworks, about 1.7 km away. Which one should I tell you about?" |
| "Thoughtworks" (or "the third one") | What they do, plus their latest headline: "…Computer Weekly reports their CEO is making the case for a cross-vendor AI agent control plane. Want more on them, or another company?" |
| "Hungry, something to eat?" | "There's Rameshwaram Cafe 800 m ahead on your left. Want me to remind you when we're close?" |
| "Hey Geo, how long?" / "nearest petrol pump" / "will it rain there?" / "where am I?" | Short answers from live data. |
| "Be quiet" / "chup" | Geo backs off. It never fills silence on its own when you're moving freely. |
| "Take me to Phoenix" | Several far-apart matches? "I found Phoenix Marketcity in Whitefield and Phoenix Mall of Asia in Hebbal. Which one?" Say "the second one". |
| "Take the other route" | Switches to the alternative. Or tap a grey route on the map or in the route preview. |
| "Set this as home" / "take me home" | Saves where you are (or the place you just reached) as home or work. Long-pressing the map does the same. |
| *(the road turns red)* | "Silk Board's red for about 12 minutes, 5 worse than your usual. Want a quick quiz, the story of this junction, or companies around here?" |
| "Quiz me" / "the first one" / "no idea" | Three questions about where you are, answered by voice or by tapping. Geo keeps score. |
| "Tell me a story" | 60 to 90 seconds on the nearest landmark, from Wikipedia. |
| "Note: call the bank tomorrow" / "remind me to buy milk" | Saved to the trip and read back when you arrive. |
| "Pothole" / "accident ahead" / "gaddha" | A hazard report at your exact spot, no taps. |
| "I have a meeting at 7" / "tell them I'm running late" | Geo watches your ETA and drafts the message; you send it with one tap once you've stopped. |
| "Where was that cafe you suggested?" / "take me to the place you suggested" | Recalls it from your past trips and offers to navigate. |
| "Forget my trips" | Deletes your trip history after a yes. |

Every proactive line ends in a question, the mic opens automatically for the answer (no wake
word needed), and your answers tune what Geo offers first next time.

## On screen

- **Signboard** (top): the next turn in highway-sign green, a "Then…" strip for back-to-back turns, and a distance that counts down between GPS updates.
- **Route preview**: a new trip shows the fastest route and the alternatives with minutes and traffic. Tap one, or let it start by itself after a few seconds.
- **Geo's sheet** (bottom): drag it between three heights. Collapsed, it shows Geo's voice ribbon (it moves with Geo's voice and yours), the live caption and reply chips. Halfway up, it adds the trip strip and quick actions (home, work, petrol, food, companies). Fully open, it shows the whole conversation and the settings: language, how often Geo chats, voice on/off, "Hey Geo" on/off, and the traffic layer.
- **Speed chip** (top): your speed and the limit as a road sign; it turns red when you're more than 10% over. Cameras and reported hazards show on the map.
- **Arrival card**: "You've arrived", the trip in one line (minutes, time stuck, versus usual, quiz score), "See trip", and buttons to save the place as home or work.
- **Your trips** (clock button on the right): past drives with a red jam bar; a trip shows its path, what Geo suggested (with Navigate), your notes, the conversation and a shareable commute card.
- **Night**: after 7 pm the map and the UI switch to dark.

## Built not to break mid-drive

- **Dropped connection or page reload**: the server keeps your session for 3 minutes. On reconnect the route, the banner, the conversation and Geo's open question all come back. Messages you send while offline are queued, and a heartbeat notices a dead socket within seconds.
- **TomTom down or out of quota**: routing falls back to OSRM and Geo tells you live traffic is unavailable. If the Sarvam LLM fails, simple rules answer instead. If text-to-speech fails, the phone's own voice takes over.
- **Voice**: every state has a timeout, so Geo never gets stuck on "Thinking…". A watchdog restarts the "Hey Geo" recogniser when Chrome quietly kills it, and repeated errors back off instead of hammering the mic.
- **GPS**: the dot glides between fixes. Inaccurate fixes are ignored, and a chip shows weak GPS or GPS that has dropped. A parked phone is checked before it's reported lost.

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
scripts/check.sh                                         # everything below, plus the browser tests
cd backend && .venv/bin/python -m pytest -q             # 71 tests, no network
.venv/bin/python ../scripts/smoke.py                     # checks every live service with your keys
.venv/bin/python ../scripts/e2e_ride.py demo             # headless demo drive: prints the whole conversation
.venv/bin/python ../scripts/e2e_ride.py drive            # headless live drive with real TomTom routing
python3 scripts/build_offices.py                         # refresh the companies snapshot from OSM
```

`tests/ui/` drives real Chrome against a real server through:
- onboarding, including blocked location;
- search, the route preview, auto-start, and the banner following a moving GPS;
- surviving a page reload mid-trip, and the offline notice;
- the demo conversation;
- a spoken request through the real microphone path: Sarvam TTS makes the audio, Chrome's fake mic plays it, and Sarvam STT hears it.

Screenshots go to `tests/ui/out/`.

## Honest limitations (hackathon build)

- **Wake word needs the screen on.** Chrome stops recognition when the screen locks, so the app holds a screen wake lock. Some Android phones play a short beep each time recognition restarts. The production fix is a native shell with an on-device wake-word engine (e.g. Porcupine).
- **You can't interrupt Geo by voice.** The mic is paused while Geo speaks to avoid hearing itself. Tap the voice ribbon to cut it off.
- The companies snapshot covers Bengaluru; elsewhere Geo falls back to TomTom POI search (names only, plus whatever Wikipedia knows).
- The Demo tab's jam is scripted, so it's identical every time. The Drive tab is all live data.

