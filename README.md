# GeoRadio 📻🛵

**A live radio that knows where you are, and that you can talk to.**

GeoRadio starts on its own when your phone connects to your helmet intercom or your car's Bluetooth. It plays like a radio. When you reach a jam, it lowers the music and tells you what a map would:

> "Slow traffic for the next 600 metres. About 12 minutes to clear. There's a route through the service road that saves you 5 minutes. Want to switch?"

You answer **yes** or **no** out loud. Then it fills the waiting time with things about where you are: local news, a match at the stadium nearby, or a good dosa place 300 m ahead. You can steer it at any time ("play tech news", "something lighter", "skip this"), and it learns what you like.

It works entirely by voice and supports Hindi, Kannada, Tamil, English and code-mixed speech (Hinglish and similar). It is built for riders and drivers whose hands are on the handlebars or the wheel.

## Why

TomTom Traffic Index 2025: rush-hour traffic costs commuters **168 h/yr in Bengaluru, 152 h in Pune, 126 h in Mumbai and 104 h in New Delhi**. Today, the only ways to find out how long you'll be stuck are to look at your phone (unsafe and illegal while driving) or listen to city-wide FM radio, which doesn't know your road and can't answer questions.

## Documents

| Doc | What's in it |
|---|---|
| [docs/PLAN.md](docs/PLAN.md) | **Build plan, step by step and phase by phase**, with acceptance criteria |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, the "Radio Director" state machine, the voice pipeline, data model, LLM tools, cost model |
| [docs/RESEARCH.md](docs/RESEARCH.md) | Research on the APIs and platforms we depend on, with trade-offs and sources |
| [docs/CONVERSATION_DESIGN.md](docs/CONVERSATION_DESIGN.md) | Voice UX: example scripts, rules for interrupting, multilingual behaviour |
| [docs/RISKS.md](docs/RISKS.md) | Safety, legal, licensing, cost and technical risks, with how we handle each |
| [.env.example](.env.example) | Every API key the prototype needs |

## Stack (planned)

- **Voice AI:** [Sarvam AI](https://docs.sarvam.ai): Saaras STT (realtime WebSocket), Bulbul TTS (streaming), Sarvam-105B / 30B LLM with tool calling, translation
- **Traffic, routing and places:** Google Routes API (traffic-aware, alternative routes, per-segment speed) and Places API (New). Mappls is the India-native fallback.
- **Backend:** Python 3.12, FastAPI, WebSockets, Redis, Postgres + PostGIS
- **Client:** Android (Kotlin, Media3, foreground service, Companion Device Manager for Bluetooth auto-start, Android Auto media support). A **web simulator** replays GPS routes for development and demos.

## Status

📐 Planning. See [docs/PLAN.md](docs/PLAN.md) → Phase 0.
