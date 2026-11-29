# GeoRadio: Research Notes

Researched in November 2026. Model names and prices change often, so check the linked docs before you build.

## 1. Voice AI: Sarvam AI

> The brief says "Servo AI". We read this as **Sarvam AI** (sarvam.ai), the Indian-language voice and LLM platform. If you meant a different provider, only the `voice/` and `brain/` adapters change.

| Capability | Model / endpoint | Notes |
|---|---|---|
| Streaming STT | `wss://api.sarvam.ai/speech-to-text-realtime/ws`, `saaras:v3-realtime` (also `saaras:v4`) | Partial transcripts. VAD end of turn is `silence_duration_ms` (default 500). Accepts **raw PCM only** (linear16/32, mulaw, alaw), so we decode Opus on the server. |
| Batch / REST STT | `/speech-to-text`, default `saaras:v3` | `saarika:v2.5` is legacy |
| TTS | Bulbul. `bulbul:v4-flash` is the latest and recommended model. `bulbul:v3` is the default. REST, HTTP streaming and WebSocket. | 2,500 chars per WS message. Streaming sample rates 8k/16k/22.05k/24k |
| LLM | `sarvam-105b` (flagship, 128K context, tool calling), `sarvam-30b` (64K, tool calling) | Sarvam-M is **deprecated**. Note: `parallel_tool_calls:false` is not enforced on sarvam-105b, so handle multiple tool calls. |
| Translate | Mayura / Sarvam translate | For news in other languages |

What this means for us: Sarvam handles Indian languages and code-mixed speech natively, which is the core of the product. We'll keep an adapter interface so the STT, TTS or LLM can be swapped for latency or cost (for example a faster general LLM for tool routing) without touching the Director.

Sources: [Sarvam changelog](https://docs.sarvam.ai/api/getting-started/changelog) · [Realtime STT](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/realtime-streaming) · [Streaming STT](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/streaming-api) · [Which STT API](https://docs.sarvam.ai/api/api-guides-tutorials/speech-to-text/which-api-to-use) · [Bulbul](https://docs.sarvam.ai/api/getting-started/models/bulbul) · [Chat completions](https://docs.sarvam.ai/api/chat-completion/overview) · [Sarvam-30B](https://docs.sarvam.ai/api/getting-started/models/sarvam-30b.md) · [Sarvam-105B](https://docs.sarvam.ai/api/token-factory/models/sarvam-105b.md)

## 2. Traffic and routing

| Option | Pros | Cons |
|---|---|---|
| **Google Routes API** (chosen) | Best traffic density in Indian cities. Traffic-aware routing, alternatives, **per-segment speed intervals**, `TWO_WHEELER` mode in India. India pricing tier. | Paid per call, so caching matters. Legacy Directions is being retired in favour of Routes. |
| **Mappls (MapmyIndia)** | India-native. Routing with live-traffic ETA (India only). Signal-timer data in Bengaluru. | Coarser segment info through the public API. Some live-traffic options don't work with `rtype=1`. |
| **Ola Maps** | Cheap, generous free tier (sources disagree on the size) | Quality and reliability reports are mixed |
| TomTom / HERE | Good global traffic APIs | Thinner coverage of Indian side roads |

Sources: [Google Maps Platform India pricing](https://developers.google.com/maps/billing-and-pricing/pricing-india) · [India billing FAQ](https://developers.google.com/maps/billing-and-pricing/india) · [Mappls Routing API](https://developer.mappls.com/mapping/Routing-API-methods/) · [Mappls traffic analytics](https://about.mappls.com/traffic-analytics/) · [Mappls vs Google vs OSM](https://tatvic.com/blog/mapmyindia-vs-googlemaps-vs-openstreetmap-indepth-comparison/) · [Ola Maps](https://swadeshiapps.com/utilities/ola-maps) · [Indian alternatives to Google Maps](https://nextbillion.ai/feeds/blog/indian-alternative-google-maps)

## 3. Places

Google Places API (New): `searchNearby` and `searchText` with `searchAlongRouteParameters` (for POIs ahead on the route). India SKUs are tiered (Pro / Enterprise / Enterprise + Atmosphere). Request only the fields we need, such as name, location, rating, openNow and primaryType, so calls stay on the cheaper tiers.

## 4. Local news and events

- **newsdata.io**: India news, filterable by language (Hindi, Tamil, Kannada, Marathi, Bengali…) and region. Check coverage per city. [Guide](https://newsdata.io/blog/news-api-for-india/)
- **Apify India Multilingual News**: a scraper covering English, Hindi, Kannada and Tamil sources (Vijaya Karnataka, Prajavani, OneIndia Kannada), about $1.75 per 1k articles. [Link](https://apify.com/vivpm99/indian-news-watcher)
- Hyperlocal apps (Way2News, Lokal) have no public API. They are potential partners later.
- **Gap:** there's no clean hyperlocal (ward-level) news API. Our approach is city-level feeds plus locality tagging (NER + a gazetteer from reverse geocoding), and curated city RSS.
- Events: there's no open BookMyShow-style API. Use a sports fixtures API plus a curated `venues` table for the prototype, and partner with providers later.

## 5. Android platform

- **Audio focus / ducking:** from Android 12 (API 31) the system enforces focus and fades out the app that loses it. Use `AUDIOFOCUS_GAIN_TRANSIENT_MAY_DUCK` for announcements. Android Auto ducks media for navigation prompts. [Manage audio focus](https://developer.android.com/media/optimize/audio-focus) · [AAOS audio focus](https://source.android.com/docs/automotive/audio/audio-focus) · [Why Android Auto lowers volume](https://engadget.com/2244675/android-auto-lowering-volume-reason-why) · [VLC ducking bug (what not to do)](https://code.videolan.org/videolan/vlc-android/-/issues/1740)
- **Auto-start on Bluetooth:** Android 12+ restricts starting foreground services from the background. The supported route is to **CompanionDeviceManager**-associate the helmet or car and observe device presence, which gives an FGS-start exemption. Fallback: an ACL_CONNECTED broadcast plus a notification action.
- **Android Auto:** implement a Media3 `MediaLibraryService`. GeoRadio then appears as a media app in cars without extra UI work.
- **Mic over Bluetooth:** HFP/SCO gives 8–16 kHz audio. Many intercoms pause A2DP while SCO is open. This must be tested per device (Phase 0 Spike C).

## 6. Market context

TomTom Traffic Index 2025: Bengaluru is the #2 most congested city in the world (168 h lost per year), Pune #5 (152 h), Mumbai #18 (126 h) and New Delhi #23 (104 h, 60.2% congestion level). [TomTom Bengaluru](https://www.tomtom.com/traffic-index/bengaluru-traffic) · [Deccan Herald](https://www.deccanherald.com/india/bengaluru-ranks-second-pune-fifth-in-global-traffic-congestion-index-3871530) · [Down To Earth](https://www.downtoearth.org.in/urbanisation/bengaluru-kolkata-among-worlds-slowest-cities-as-india-ranks-high-on-congestion-index) · [Outlook Traveller](https://www.outlooktraveller.com/News/global-traffic-index-2025-indian-cities-among-the-most-congested-on-earth)

## 7. Open questions to settle in Phase 0

1. Do Sarvam's realtime STT accuracy and latency hold up on helmet-mic audio at speed? (Test with recordings.)
2. How fine-grained are Google `speedReadingIntervals` on Bengaluru arterial and service roads?
3. Which popular Indian intercoms (Steelbird, Vega, Cardo, Sena, generic) send media-button events, and which keep A2DP while the mic is open?
4. Sarvam rate limits per key: how many concurrent realtime STT sockets are allowed?
