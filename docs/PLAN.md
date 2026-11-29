# GeoRadio: Build Plan

The goal is a **working prototype that covers every idea in the brief**:

1. Auto-start when the phone connects to a helmet or car over Bluetooth
2. Live, location-aware radio
3. Spoken traffic alerts: jam length, time to clear, faster alternative, "Want to switch?" answered by voice
4. Voice Q&A: "How long to office?", "Nearest petrol pump?"
5. While stuck, the radio fills the time with hyperlocal content: local news, nearby events or matches, food spots ahead
6. Voice control of the content: "play tech news", "something lighter", "skip this"
7. Personalisation that improves the more you talk to it
8. Multilingual: Hindi, Kannada, Tamil, English and code-mixed speech

Total time for one full-stack developer: about **12–14 weeks** to a field-tested prototype, or **8–9 weeks** with two people (one on backend and AI, one on Android).

---

## Guiding decisions

| Decision | Choice | Why |
|---|---|---|
| Voice AI | **Sarvam AI** for STT, TTS, LLM and translation | Built for Indian languages, handles code-mixed speech, and offers realtime WebSocket STT and streaming TTS. You already have the key. |
| Traffic and routing | **Google Routes API** (primary) | `TRAFFIC_AWARE_OPTIMAL` routing, `computeAlternativeRoutes`, and **per-segment speed readings** (`extraComputations: TRAFFIC_ON_POLYLINE`). These give exactly "slow traffic for the next 600 m". |
| Places | **Google Places API (New)**: Nearby Search and Text Search with `searchAlongRouteParameters` | Finds "dosa place 300 m **ahead on my route**", not just nearby |
| Mobile | **Native Android (Kotlin)** | About 95% of the target users are on Android. Bluetooth auto-start, foreground services, audio focus and Android Auto all need native APIs. iOS comes after the MVP. |
| Backend | **Python FastAPI** + WebSockets, Redis, Postgres/PostGIS | Sarvam's Python SDK, async streaming, and geo queries |
| Dev loop | **Web simulator first**, Android second | Rides can't be the test loop. A browser app replays recorded GPS traces of real Bengaluru routes through the same backend. |
| Talk trigger | **Media-button push-to-talk** first, wake word later | Helmets are loud at 40 km/h, so always-listening speech detection triggers falsely. A single tap on the intercom button works reliably. |

---

## Phase 0: Foundations and technical spikes (week 1)

Goal: prove the three riskiest assumptions before writing product code.

**Step 0.1: Accounts and keys**
- [ ] Sarvam AI key → `SARVAM_API_KEY`. Check rate limits and credits on the dashboard.
- [ ] Google Cloud project. Enable the Routes API, Places API (New) and Geocoding API, and set up India billing (India pricing SKUs).
- [ ] newsdata.io free key
- [ ] (Optional) Mappls developer account for India-native traffic fallback

**Step 0.2: Spike A, the voice round-trip latency**
- Script: mic → Sarvam realtime STT WebSocket (`wss://api.sarvam.ai/speech-to-text-realtime/ws`, `saaras:v3-realtime`, 16 kHz PCM) → Sarvam-30B chat completion → Bulbul TTS streaming (`bulbul:v4-flash`) → speaker.
- Measure: end of speech → first audio byte. **Target ≤ 1.8 s, hard ceiling 2.5 s.**
- Test with Hindi, Kannada, Tamil and Hinglish utterances, including traffic noise mixed in at 0 to +10 dB SNR (use recorded helmet audio, or YouTube traffic noise for tests only).

**Step 0.3: Spike B, traffic segments**
- Call `computeRoutes` for 5 known Bengaluru choke points (Silk Board, Hebbal flyover, KR Puram, Marathahalli bridge, Tin Factory) at 9 am and 6 pm.
- Request `routingPreference=TRAFFIC_AWARE_OPTIMAL`, `computeAlternativeRoutes=true`, `extraComputations=[TRAFFIC_ON_POLYLINE]`, and the field mask `routes.duration,routes.staticDuration,routes.distanceMeters,routes.polyline,routes.travelAdvisory.speedReadingIntervals,routes.legs.steps`.
- Verify that we can compute: the distance of the jammed stretch ahead, its delay (`duration − staticDuration`), and the time saved by the alternative. Compare against what the Google Maps app shows.
- Also check `travelMode=TWO_WHEELER`, which is supported in India. Riders take different roads than cars.

**Step 0.4: Spike C, Android Bluetooth auto-start**
- Minimal Kotlin app: pair the helmet or car through **CompanionDeviceManager**, call `startObservingDevicePresence()`, and on `onDeviceAppeared` start a foreground service (`mediaPlayback|location|microphone`) that plays a tone.
- Test on Android 12, 13, 14 and 15 with a helmet intercom (Cardo, Sena, or a cheap Indian brand) and car Bluetooth.
- Test SCO (mic) and A2DP (music) switching. Many intercoms drop A2DP while the mic is open. Record the behaviour per device.

**Exit criteria:** all three spikes pass, or we have a documented fallback for each (for example, Mappls if Google segments are poor, or a manual "Start ride" button if a device blocks auto-start). Results are written to `docs/SPIKES.md`.

---

## Phase 1: The talking radio core (weeks 2–3)

Goal: a conversation you can have through the web simulator in four languages.

**Step 1.1: Repo scaffold**
```
georadio/
  backend/            FastAPI app
    app/
      main.py         HTTP + /ws/session
      session/        per-ride session state (Redis)
      voice/          sarvam_stt.py, sarvam_tts.py, vad.py
      brain/          llm.py, tools.py, prompts/
      director/       radio director (Phase 3)
      geo/            routes.py, places.py, geocode.py
      content/        news.py, events.py, music.py
      prefs/          personalisation (Phase 5)
    tests/
  simulator/          Vite + React web simulator
  android/            Kotlin app (Phase 4)
  infra/              docker-compose (postgres+postgis, redis)
  data/traces/        recorded GPX rides
```

**Step 1.2: Session WebSocket protocol** (`/ws/session`). Client to server:
- `{"type":"hello","user_id","lang_pref","device":"helmet|car|sim"}`
- `{"type":"location","lat","lng","speed","heading","ts"}` every 1–2 s
- `{"type":"ptt_start"}` / binary PCM frames / `{"type":"ptt_end"}`
- `{"type":"set_destination","place":"office"}`

Server to client:
- `{"type":"play","stream":"program","url|chunks"}`: the music or content bed
- binary TTS audio frames tagged `announce`
- `{"type":"duck","level":0.2}` / `{"type":"unduck"}`
- `{"type":"transcript","text","final"}` (shown in the simulator only)

**Step 1.3: Voice pipeline**
- Sarvam realtime STT with partial transcripts. End of turn is either `ptt_end` or VAD silence (`silence_duration_ms` ≈ 700 for riders).
- Detect the language per utterance and reply in the same language unless the user has set a preference.
- Bulbul streaming TTS. Pick one voice per language and keep it consistent, so it feels like "a radio host".
- **Barge-in:** if the user taps PTT while TTS is playing, stop the TTS right away.

**Step 1.4: LLM brain with tools.** Use Sarvam-105B (flagship, tool calling) for quality, with Sarvam-30B as the faster fallback. Tools, stubbed with fake data in this phase:
`get_eta(destination)`, `find_nearby(category, along_route)`, `reroute(accept: bool)`, `play_content(topic|mood)`, `skip()`, `set_preference(key, value)`, `save_place(name)`.

The system prompt sets the radio-host persona: answers of **one to two sentences**, numbers rounded the way people speak ("about 12 minutes"), never asks the user to look at the screen, and code-mixes when the user does.

**Step 1.5: Web simulator v1**
- A map (Leaflet + OSM tiles) with a moving dot, a "Hold to talk" button or spacebar, an audio player, and a transcript panel.
- Load a GPX trace and play it back at 1× or 5×.

**Exit criteria:** in the simulator, asking "office pahunchne mein kitna time lagega?" gets a spoken Hindi answer within 2 s. The same holds in Kannada, Tamil and English. Speaking during TTS interrupts it.

---

## Phase 2: Geo and traffic intelligence (weeks 3–5)

Goal: the radio knows your road and warns you about jams before you reach them.

**Step 2.1: Destination inference.** Explicit: "take me to office", and saved places (home, office) set by voice. Implicit: learn commute patterns (weekday 8–10 am from home cluster A → cluster B), so most rides need no destination at all. Without a destination, use **corridor mode**: assume the current road and heading continue, and check the next 3 km.

**Step 2.2: Route polling engine**
- Poll `computeRoutes` every **60–90 s** while moving, every 30 s near a known choke point, and pause when stationary for more than 5 minutes (we're parked).
- Parse `speedReadingIntervals` into segments `[start_m, end_m, NORMAL|SLOW|TRAFFIC_JAM]` and project the user's position onto the polyline.
- Cache per H3 cell plus a time bucket in Redis, so many users on the same corridor share calls. This is the main cost lever.

**Step 2.3: Jam detector → `TrafficEvent`**
```
TrafficEvent {
  kind: SLOW | JAM | CLEARING
  starts_in_m, length_m
  delay_s           # (duration − staticDuration) over that stretch
  clear_eta_s
  alternative?: { saves_s, via_name ("service road", "Outer Ring Road"), route_token }
  confidence
}
```
Rules:
- Announce when an event starts within 1.5 km (or 500 m at under 15 km/h), and `delay_s ≥ 120`.
- Offer an alternative only if it saves at least 3 minutes **and** at least 15% of the remaining time.
- Don't announce the same event twice. Re-announce only if the delay changes by more than 40%.
- Name the alternative from the first distinctive step of the alternate route (`legs.steps.navigationInstruction` / road names).

**Step 2.4: Voice reroute flow**
- "…saves you 5 minutes. Want to switch?" → listen for 6 s with the mic auto-opened (the one place we open it without a tap) → yes/no intent (`haan/ha/sari/aamaa/yes/okay` vs `nahi/beda/vendaam/no`).
- **Yes** → switch the active route, then give turn-by-turn **spoken cues only** at the key turns ("In 200 metres, take the left onto the service road"). GeoRadio is not a full navigator. Optionally open the route in Google Maps through an intent for the car screen.
- **No** or silence → "Okay, staying on this road." Log the rejection for personalisation.

**Step 2.5: Q&A tools made real**
- `get_eta`: Routes API ETA. Answer like "About 34 minutes, you'll reach by 9:52."
- `find_nearby`: Places API (New) `searchNearby`, or Text Search with `searchAlongRouteParameters` when we have a route. Rank by detour time, rating and open-now status. Answer like "Nearest petrol pump is an Indian Oil, 800 metres ahead on the left."
- Reverse geocode → "where am I" / locality name (used for content in Phase 3).

**Step 2.6: Record real traces.** Ride 10+ real commutes in Bengaluru (and Pune, if possible) with a logger app (GPX + timestamps). These become the simulator's regression suite.

**Exit criteria:** replaying a 9 am Silk Board trace makes the simulator announce the jam before reaching it, with a delay within ±30% of what the Google Maps app shows. It offers the alternative, and "haan" switches the route.

---

## Phase 3: The Radio Director and hyperlocal content (weeks 5–8)

Goal: the fun part. It feels like radio, and the waiting time gets filled with relevant local content.

**Step 3.1: Radio Director (the core state machine).** See [ARCHITECTURE.md § Radio Director](ARCHITECTURE.md#radio-director). In short, there is a priority queue of audio items:

| Priority | Item type | Interrupts? |
|---|---|---|
| P0 | Safety / traffic alert, reroute prompt | Ducks everything, plays now |
| P1 | Answer to the user's question | Ducks the program, plays now |
| P2 | Hyperlocal "spot" (POI, event) | Waits for a gap between items, max 1 per 4 min |
| P3 | Program segment (news brief, story) | Scheduled |
| P4 | Music bed / tracks | Default filler |

- **Jam-aware scheduling:** when a `TrafficEvent` says we're stuck for about 12 minutes, the director builds a **12-minute block**, for example a 90-second local news brief, then 2 tracks, then a 30-second POI spot, then an event mention, then "you're almost through". It finishes the block when the jam clears.
- When moving fast (over 30 km/h), cut talk to a minimum and play mostly music. Talk-heavy content is for when you're stopped or crawling, which is when attention is free.

**Step 3.2: Content sources → "spots"**
- **Local news:** newsdata.io, filtered by country=in, language and query = locality, city and ward names (from reverse geocode), plus city-level RSS (The Hindu city, Deccan Herald, Prajavani, Vijaya Karnataka, Dinamalar…). The LLM turns each item into a **20–40 s spoken brief** in the user's language, and Mayura translates when the source language differs.
- **Events and matches:** a sports fixtures API for cricket and ISL, plus a curated `venues` table (Chinnaswamy, Kanteerava, Wankhede, Jawaharlal Nehru Stadium…), so we can say "RCB vs CSK at Chinnaswamy tonight at 7:30. Expect traffic on MG Road after 6." Concerts and comedy: seed manually for the prototype. Later, partner or scrape BookMyShow/District listings, but check their terms of service first.
- **Food / POI spots:** Places API (New) along the route, filtered by rating ≥ 4.2 and open now, with personal preference tags (veg, South Indian, chai). Example: "There's a really good dosa place, Rameshwaram Cafe, 300 metres ahead. Interested?" → Yes → "Added it as a stop" (reroute through it) or "I'll remind you on your way back."
- **Music:** for the prototype, use a **royalty-free / CC-licensed** catalogue (Free Music Archive, Pixabay Music, or commissioned tracks) bucketed by mood (lighter, upbeat, devotional, Bollywood-style instrumentals). Streaming copyrighted film music needs IPRS/PPL/label licences. See RISKS.md. Podcasts (RSS) are a legal, cheap way to fill longer jams.
- **Pre-generation:** render spots to audio ahead of time (TTS during the previous track) so there is no dead air. Cache TTS for common phrases.

**Step 3.3: Voice content control.** Intents: `play_topic` ("tech news", "cricket", "Bollywood"), `change_mood` ("something lighter", "kuch energetic"), `skip`, `more_like_this`, `less_of_this`, `pause_talk` ("just music"), `volume`, and `stop`. These map to director commands, and each one also writes a preference signal.

**Step 3.4: Audio mixing.** On the client: two players (program and announce) and duck the program to 20% for 300 ms before an announcement, so speech is clear over the intercom. Keep a loudness target of around −16 LUFS for TTS and program, because intercom speakers are small.

**Exit criteria:** a 25-minute simulated rush-hour Bengaluru ride produces a natural-sounding mix: a traffic alert, a reroute offer, 2+ local news briefs relevant to the localities passed, 1 event mention, 1 food spot, music in the gaps, and a correct response to "skip this" and "something lighter". No silence gaps longer than 3 s.

---

## Phase 4: Android app (weeks 6–10, overlaps Phase 3)

Goal: the real thing on a phone, connected to a helmet or car.

**Step 4.1: Onboarding (the only screen time)**
- Language, saved places (home and office, typed or spoken), and "Pair your helmet / car" through the **CompanionDeviceManager** association dialog.
- Permissions: location (including background), microphone, notifications, `BLUETOOTH_CONNECT`. Explain each in the user's language.

**Step 4.2: Auto-start**
- `CompanionDeviceService.onDeviceAppeared` → start `RideService` (foreground; types `mediaPlayback`, `location`, `microphone`). The CDM association gives the background FGS-start exemption on Android 12+.
- Fallback: a `BluetoothDevice.ACTION_ACL_CONNECTED` receiver plus a notification with a "Start GeoRadio" action.
- Disconnect → after 60 s grace, end the ride, save the session, and stop.

**Step 4.3: Playback and audio focus**
- Media3 `MediaSessionService` / `MediaLibraryService`. This also makes it appear in **Android Auto** as a media app (car screen shows "Now playing", steering-wheel buttons work).
- Announcements use `AudioFocusRequest` with `AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK` so other navigation apps and calls behave. Pause everything during phone calls.

**Step 4.4: Talk trigger**
- **Primary:** intercept the media button (single press = talk, double = skip) through `MediaSession.Callback.onMediaButtonEvent`. Most intercoms and steering wheels send play/pause.
- Open the mic through Bluetooth SCO (`setCommunicationDevice` on API 31+), with an earcon beep on start and end.
- **Optional:** Porcupine wake word "Hey Radio" (or a Hindi or Kannada custom phrase), enabled only below 20 km/h or in cars.
- On-device VAD (Silero / WebRTC) to trim silence before streaming.

**Step 4.5: Networking**
- One WebSocket to the backend, auto-reconnect, location batching, and Opus-encoded uplink to save mobile data. Decode to PCM on the server for Sarvam.
- **Poor network:** keep a 3–5 minute local buffer of program audio and pre-fetched spots. Traffic alerts are short. If offline, say "I've lost the network, I'll be back in a moment" once, and keep playing the buffered audio.

**Step 4.6: Lock screen / glanceable UI.** A minimal now-playing view with big "Talk" and "Skip" buttons, for passengers or when parked. No reading is required while moving.

**Exit criteria:** you get on the bike, the helmet connects, and GeoRadio starts on its own within 5 s without touching the phone. You can complete a full commute using only the intercom button and voice. This works on 3 helmet models and 2 cars.

---

## Phase 5: Personalisation and memory (weeks 9–11)

**Step 5.1: Profile store** (Postgres): language, voice speed, saved places, dietary tags, topic affinities, mood by time of day, talk-density preference, and reroute acceptance rate.

**Step 5.2: Signals**
- Explicit: "I love cricket", "don't tell me about restaurants", "always speak Kannada" → `set_preference` tool.
- Implicit: skip within 10 s (strong negative), listen to the end (weak positive), "more like this" (strong positive), and reroute yes/no.

**Step 5.3: Ranking.** Each candidate spot gets a score: `relevance(locality, distance) × affinity(topic) × freshness × novelty − fatigue`. Start with a weighted score, then move to a contextual bandit (Thompson sampling per topic) once there is data. Embed content with a multilingual embedding model, so affinity carries across languages.

**Step 5.4: Conversational memory.** Store a short per-user memory summary that the LLM reads at session start, for example "Prefers chai over coffee; works at Manyata Tech Park; dislikes long news." It is updated after each ride by an LLM summarisation step. Users can say "forget that" or "what do you know about me?"

**Exit criteria:** after 5 simulated rides with consistent skips of politics and "more like this" on tech, the content mix shifts measurably (politics share drops by at least 70%, tech increases).

---

## Phase 6: Field testing and hardening (weeks 11–13)

- **Pilot:** 10–20 riders and drivers in Bengaluru (mix of office commuters, a delivery rider, an auto and a cab driver), 2 weeks.
- **Metrics:**
  - Alert accuracy: announced delay vs actual delay (target ±30%)
  - Reroute acceptance and actual time saved
  - Time to first audio after Bluetooth connect (≤ 5 s)
  - Voice turn latency p50/p90 (≤ 1.8 s / 2.5 s)
  - STT word error rate on real helmet audio, per language
  - Skips per hour, session length, D7 retention
  - "Did you look at your phone?" self-report (target ≈ 0)
- **Hardening:** crash-free sessions (Firebase Crashlytics), battery drain per hour (target under 8%/h), data usage per hour (target under 40 MB/h), and a load test of the backend at 1k concurrent sessions.
- **Cost check:** measure the real ₹/ride-hour from Sarvam, Google and news usage (see ARCHITECTURE.md § Cost model) and tune polling and caching.

---

## Phase 7: Beta launch prep (week 14+)

- Privacy policy and DPDP Act 2023 compliance: consent for location and voice, retention limits, and data export and delete on voice command plus in the app.
- Play Store listing. Foreground-service and background-location declarations with a demo video. These reviews take time, so start early.
- Music licensing decision (stay royalty-free + podcasts, or license).
- Monetisation experiments: sponsored hyperlocal spots ("brought to you by…"), clearly labelled and capped. A fleet/B2B tier for cab and delivery companies.
- iOS (CarPlay audio app entitlement + AVAudioSession) as the next platform.

---

## Milestone summary

| Week | Milestone | Demo |
|---|---|---|
| 1 | Spikes done | Latency numbers, traffic segment printouts, Bluetooth auto-start tone |
| 3 | M1: Talking radio | Ask questions in 4 languages through the simulator |
| 5 | M2: Traffic-aware | Silk Board jam warning + voice reroute in the simulator |
| 8 | M3: Full radio | 25-minute simulated rush-hour ride with mixed content |
| 10 | M4: On the road | Real ride with a helmet, phone in pocket |
| 11 | M5: It knows me | Personalised mix after a week |
| 13 | M6: Pilot report | Metrics from 10–20 real users |

## What you need (checklist)

**APIs and keys:** Sarvam AI ✅ (have), Google Maps Platform (Routes, Places New, Geocoding) with billing, newsdata.io, a sports fixtures API, optional Mappls and Picovoice.
**Hardware:** 2–3 Android phones (Android 12–15; one budget device such as a Redmi or Realme), 2–3 Bluetooth helmet intercoms (one cheap ₹2–3k model, because that's what most riders use), access to 2 cars with Bluetooth or Android Auto, and a two-wheeler for field tests.
**Infra:** one small cloud VM in the Mumbai region (AWS ap-south-1 / GCP asia-south1) for low latency to Sarvam and the users, managed Postgres and Redis, and object storage for cached TTS audio.
**Content:** a royalty-free music catalogue, a list of city RSS feeds, and a venues seed table.
**People (ideal):** 1 backend/AI engineer, 1 Android engineer, and part-time help for voice and content curation plus native-speaker QA for Kannada and Tamil.
