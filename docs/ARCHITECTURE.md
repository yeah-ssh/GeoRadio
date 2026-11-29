# GeoRadio: Architecture

## 1. System overview

```
 ┌──────────── Helmet intercom / Car BT / Android Auto ────────────┐
 │   A2DP (program audio) · SCO/HFP (mic) · media buttons           │
 └───────────────────────────────┬──────────────────────────────────┘
                                 │
 ┌───────────────────────── Android app ────────────────────────────┐
 │ CompanionDeviceService ─► RideService (foreground)                │
 │   • FusedLocation 1 Hz   • Media3 session (program + announce)    │
 │   • PTT via media button • VAD + Opus encode                      │
 │   • local audio buffer   • audio focus / ducking                  │
 └───────────────────────────────┬──────────────────────────────────┘
                                 │  one WebSocket per ride
 ┌────────────────────────── Backend (FastAPI) ─────────────────────┐
 │  Session Gateway ── Redis (session state, geo cache)              │
 │      │                                                            │
 │      ├─ Voice Pipeline:  Sarvam STT (realtime WS) ─► Brain ─►     │
 │      │                   Sarvam TTS (stream) ─► client            │
 │      ├─ Brain: Sarvam-105B/30B + tools                            │
 │      ├─ Geo Engine: Routes API poller · jam detector · places     │
 │      ├─ Radio Director: priority queue · jam-aware block builder  │
 │      ├─ Content Service: news · events · POI · music · podcasts   │
 │      └─ Prefs Service: profile · signals · ranking · memory       │
 │  Postgres + PostGIS (users, places, venues, content, signals)     │
 │  Object storage (pre-rendered TTS, music)                         │
 └───────────────────────────────────────────────────────────────────┘
        │ Sarvam AI   │ Google Routes/Places/Geocode   │ newsdata.io, sports API, RSS
```

All servers run in the **Mumbai region** to keep the voice round-trip short.

## 2. Voice pipeline

```
PTT down ──► mic (SCO 16 kHz) ──► VAD trim ──► Opus ──► WS ──► decode PCM16
   ──► Sarvam realtime STT (saaras:v3-realtime, partials)
   ──► end-of-turn (PTT up or 700 ms silence)
   ──► Brain (LLM + tools, streamed)
   ──► sentence chunker ──► Bulbul TTS stream (bulbul:v4-flash, 22.05/24 kHz)
   ──► WS ──► announce player (program ducked to 20%)
```

**Latency budget (target ~1.8 s from end of speech to first audio)**

| Stage | Budget |
|---|---|
| STT finalisation after end of turn | 300 ms |
| LLM first token (incl. 1 tool call when needed) | 800 ms |
| First sentence → TTS first byte | 400 ms |
| Network + playout | 300 ms |

Tricks:
- **Speculative start:** begin the LLM call on a stable partial transcript.
- **Filler earcon:** if a tool call is slow, play a 200 ms "thinking" chime rather than silence.
- **Pre-rendered stock phrases:** "Okay, switching route", "Skipping".
- **Fast path for simple intents:** a regex or classifier handles yes/no, skip and volume before the LLM, so these respond in about 300 ms.

**Language handling:** the LLM sees the transcript in its original script, with the detected language code. It replies in the user's language, or in their fixed preference. Place names stay as spoken ("Silk Board", "Hebbal"), and numbers are formatted so TTS pronounces them well.

## 3. Brain: LLM tools

```jsonc
get_eta({destination: "office" | place_id})            -> {minutes, arrive_at, delay_min}
get_traffic_ahead({})                                  -> TrafficEvent | null
reroute({accept: boolean})                             -> {ok, saves_min, via}
find_nearby({category, along_route?: bool, max_detour_min?: int})
                                                       -> [{name, distance_m, side, rating, open_now}]
where_am_i({})                                         -> {locality, road, city}
play_content({topic?: string, mood?: "lighter"|"upbeat"|"calm"|"news"|"music_only"})
skip({}) ; more_like_this({}) ; less_like_this({})
set_preference({key, value}) ; save_place({label, use_current_location: bool})
remember({fact}) ; forget({fact_query})
```

System prompt essentials:
- You are a friendly local radio host riding along with the user.
- Answers are 1–2 sentences. Round numbers the way people speak. Never refer to a screen.
- Match the user's language and code-mixing. Use local place names.
- When unsure, ask a yes/no question rather than an open one.
- Safety: never encourage phone use, speeding or wrong-side driving.

## 4. Geo engine

**Route polling**
- Inputs: the current fix, the active route (or corridor mode), and the destination.
- `POST https://routes.googleapis.com/directions/v2:computeRoutes` with `travelMode` (DRIVE or TWO_WHEELER), `routingPreference: TRAFFIC_AWARE_OPTIMAL`, `computeAlternativeRoutes: true`, `extraComputations: ["TRAFFIC_ON_POLYLINE"]`, and a tight field mask.
- Frequency: 60–90 s, 30 s near choke points, paused when parked.
- **Shared cache:** results are keyed by (origin H3 res-8 cell, destination H3 res-7 cell, travel mode, 2-minute bucket). Many commuters hit the same corridors, so this cuts calls a lot.

**Jam detection**
1. Decode the polyline and compute cumulative distance per point.
2. Map `speedReadingIntervals[start/endPolylinePointIndex, speed]` → distance segments.
3. Snap the user to the polyline (nearest segment + heading check) → `pos_m`.
4. Find the first SLOW/TRAFFIC_JAM segment ahead within the horizon, merging segments that are less than 150 m apart.
5. Estimate the delay of that stretch: `(segment length / jam speed) − (segment length / free-flow speed)`, and calibrate against `duration − staticDuration` for the whole route.
6. Alternative: the best alternative route with `saves = main.duration − alt.duration`. Its name comes from its first divergent step.
7. Emit `TrafficEvent` when it crosses the thresholds (PLAN.md §2.3) and de-duplicate by segment ID.

**Mappls fallback:** if Google returns no speed intervals or the call fails, call Mappls Routing with live-traffic ETA (India only) and use the duration delta alone (coarser, with no "600 m" precision).

**Places:** Places API (New) `places:searchNearby` (type filters such as `gas_station`, `restaurant`, `atm`, `hospital`, `ev_charging_station`), or `places:searchText` with `searchAlongRouteParameters.polyline` for "ahead on my route". Compute the "left/right side" from the bearing.

## 5. Radio Director

The Director is a per-session async loop that owns the audio timeline.

```
state: { mode: CRUISING | CRAWLING | STOPPED | PARKED,
         now_playing, queue: PriorityQueue[AudioItem],
         jam_block?: {ends_at, budget_s, plan[]},
         last_spot_at, talk_density }

AudioItem { id, priority(P0..P4), kind, text?, audio_url?, duration_s,
            expires_at, interruptible, topic_tags[], source_ref }

loop every 500 ms:
  update mode from speed (>30 km/h CRUISING, 5–30 CRAWLING, <5 STOPPED, >5 min stopped PARKED)
  if P0/P1 in queue:   duck/interrupt now_playing → play it
  elif now_playing ends within 3 s:  pick next:
       if jam_block: next from plan (re-plan if ETA changed > 2 min)
       else: by mode → CRUISING: music (talk ≤ 10%)
                       CRAWLING/STOPPED: spots & segments allowed (talk ≤ 50%)
  pre-render (TTS) the next 2 items ahead of time
```

**Jam block builder:** given `budget_s` (for example 720 s), the director ranks candidates from the Content Service (news for current and upcoming localities, events nearby, POIs ahead on the route, podcasts matching affinities). It then fills the block greedily, with the constraints of at least one music track between talk items, no more than 2 POI spots, and a final "almost through" line at `ends_at − 60 s`.

**User commands** (`skip`, `more/less`, `play_topic`, `mood`) mutate the queue right away and write a preference signal.

## 6. Content service

| Source | Fetch | Transform |
|---|---|---|
| newsdata.io + city RSS | Every 15 min per city; tag with localities via NER + gazetteer | LLM → 20–40 s spoken brief per language, cached as audio |
| Sports fixtures API + `venues` table | Daily | Template + LLM: match, time, traffic impact |
| Curated events (sheet → DB) | Manual for the prototype | Template |
| Places API (New) | On demand, along the route | "X, 300 m ahead on the left, 4.6 stars. Interested?" |
| Music (royalty-free) | Static catalogue in object storage, tagged mood/tempo/language | — |
| Podcasts (RSS) | Daily | Chapters/segments for long jams |

Every content item carries `geo` (a point or polygon), `valid_until`, `language`, `topic_tags` and an `embedding`.

## 7. Data model (Postgres + PostGIS)

```
users(id, phone_hash, lang, voice, created_at)
saved_places(id, user_id, label, geom POINT)
rides(id, user_id, started_at, ended_at, device_kind, distance_m)
ride_events(id, ride_id, ts, kind, payload jsonb)        -- alerts, reroutes, Q&A, skips
prefs(user_id, key, value jsonb, source explicit|implicit, updated_at)
topic_affinity(user_id, topic, alpha, beta)              -- Thompson sampling
memory(user_id, summary text, updated_at)
content_items(id, kind, title, text, lang, geom, valid_until, tags text[], embedding vector)
venues(id, name, geom, kind, city)
tts_cache(hash, lang, voice, url, created_at)
```

## 8. Cost model (per ride-hour, to be measured in Phase 0/6)

```
cost/hr = STT_min_used × STT_rate            (only while PTT/mic is open, ~2–4 min/hr)
        + TTS_chars × TTS_rate               (~3–6k chars/hr announcements + spots)
        + LLM_tokens × LLM_rate              (~20–40 turns × ~2k tokens)
        + Routes_calls × rate / cache_hit    (~40–60 calls/hr before caching)
        + Places_calls × rate                (~5–10/hr)
        + news (flat plan)
```

The main levers are the route cache, pre-rendered and shared TTS (the same news brief is used by every Kannada listener in Koramangala), and keeping the mic closed except during PTT. Check current prices on the Sarvam and Google Maps India pricing pages before building a budget.

## 9. Security and privacy

- Voice audio is streamed and **not stored** by default. Storing it is opt-in for quality improvement.
- Location traces are kept for 30 days for personalisation, then aggregated to H3 cells.
- Phone numbers are hashed. JWT per device. All third-party keys stay server-side.
- Voice commands: "delete my data", "what do you know about me".
