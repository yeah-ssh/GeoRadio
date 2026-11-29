# Hackathon build: Geo v2

**Pitch:** Maps tell you where to go. Geo also *talks with you* while you're stuck getting there.
It's a voice co-passenger on a live map: traffic heads-ups, a "shall we reroute?" question, and
when you're crawling, it asks what you'd like to hear about (companies around you, food, local
news) and follows up on your answer.

Everything runs on free tiers: Sarvam (voice + LLM), TomTom (traffic, routing, search, tiles),
OpenFreeMap (vector map), OSM, Wikipedia, Google News RSS, Open-Meteo, and a cloudflared tunnel.

## Status

| Feature | State |
|---|---|
| Real vector map (MapLibre + OpenFreeMap), 3D buildings, heading-up follow camera | ✅ |
| Live GPS puck, re-centre, route overview, screen wake lock | ✅ |
| Destination by voice ("Hey Geo, take me to …") or search box | ✅ TomTom search + local tech-park/locality boost |
| Live traffic overlay on the map (TomTom flow tiles via server proxy) | ✅ |
| Route coloured by traffic, faster-alternative shown dashed | ✅ |
| Turn-by-turn banner + spoken cues (500 m / 100 m, "then …" chaining) in 4 languages | ✅ |
| Off-route → "Recalculating"; stays on the route you chose; offers faster routes (≥4 min) | ✅ |
| Jam heads-up with reroute question; "no" respected | ✅ |
| Companion: stuck/crawling → "companies, food or news?" → content → follow-up loop | ✅ |
| Companies: OSM snapshot (1,818 offices) + TomTom → Wikipedia + company news | ✅ |
| "Hey Geo" wake word (Chrome continuous recognition), auto-listen after Geo's questions | ✅ |
| Free conversation via Sarvam-105B with 13 tools + memory | ✅ |
| Quick-reply chips (passenger / noisy car) | ✅ |
| Demo tab: simulated GPS Silk Board ride with speed controls | ✅ |
| Music, helmet/Bluetooth framing | ❌ removed on purpose |

## 3-minute demo script

1. **Open on a phone** via `./run.sh --tunnel` → *Start driving*. The real map centres on you.
   Geo: "Hi, I'm Geo, your co-passenger. Where are we headed today?"
2. Say **"Manyata Tech Park"**. The route draws in traffic colours. Geo gives the distance, ETA and where it's heavy.
3. Switch to the **Demo** tab at 6×, for a reliable jam on stage:
   - Turn cue, then: "Heads up… a route via Tank Bund Road saves 7 minutes. Want to switch?"
   - Say **"No, stay on this road."** Geo: "Okay, staying on this road. I'll keep you company."
   - Soon after: "Looks like we'll be crawling for about 13 more minutes. Want to hear about companies around here, a good place to eat, or local news?"
   - Say **"Companies."** You get the company, where it is, what they do, and a headline. Say "Tell me more", then "Another one".
   - Say **"Food."** Geo names a place ahead and asks whether to remind you, then reminds you as you pass it.
4. Show **Hindi**: switch language, say "Hey Geo, kitna time lagega?"
5. Close: "Google Maps tells you where. Geo keeps you company while you get there."

## Judge-proofing

- No keys or no network: the Demo tab still runs (browser TTS + rule brain + local OSM data).
- `scripts/e2e_ride.py demo|drive` prints a whole conversation headlessly, as a backup if Wi-Fi dies on stage.
- `scripts/smoke.py` checks every external service in about 10 s before going on.
