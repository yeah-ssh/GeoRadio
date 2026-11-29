# GeoRadio: Risks and Mitigations

| # | Risk | Impact | Mitigation |
|---|---|---|---|
| 1 | **Rider distraction / safety.** Voice can still distract. | Critical | Strict talk budget while moving. P0 alerts are short. No screen interaction while moving (lock the UI above 5 km/h). Never prompt during sharp manoeuvres (detect with heading change). Earcons before speech. |
| 2 | **Legal: phone use while driving.** Handheld use is penalised under the Motor Vehicles Act. | High | Hands-free by design. Auto-start, button-press talk, no screen. State this in onboarding. Get a legal review before launch. |
| 3 | **Helmet noise wrecks STT** | High | PTT instead of always-on. Noise-robust mic settings. Test on real helmet recordings in Phase 0. Fast-path yes/no keyword matching. Re-prompt once. |
| 4 | **Bluetooth fragmentation.** Intercoms vary, and SCO kills A2DP. | High | Device compatibility matrix. CDM association. Fallback notification start. Short SCO windows. |
| 5 | **Music licensing.** Streaming film or label music needs IPRS/PPL/label licences. | High | Prototype uses royalty-free music and podcasts only. Licensing decision in Phase 7. |
| 6 | **News content rights / accuracy** | Medium | Summarise with attribution ("according to Deccan Herald"). Short excerpts only. Prefer licensed APIs and RSS. LLM grounding with no invented facts (summarise only the fetched text). |
| 7 | **Traffic data accuracy** | Medium | Calibrate against ground truth from field traces. Say "about". Mappls fallback. |
| 8 | **API cost at scale** (Routes, TTS) | Medium | Shared geo cache. Shared pre-rendered briefs. Adaptive polling. Measure ₹ per ride-hour in the pilot. |
| 9 | **Latency over 2.5 s feels broken** | Medium | Mumbai region. Streaming everywhere. Speculative LLM start. Fast-path intents. Earcons. |
| 10 | **Battery / data drain** | Medium | 1 Hz GPS only while moving. Opus uplink. Cached audio. Target under 8%/h battery and under 40 MB/h data. |
| 11 | **Privacy (DPDP Act 2023)**: location and voice are sensitive | High | Explicit consent. No voice storage by default. Retention limits. Delete by voice. Keys server-side. |
| 12 | **Play Store review**: background location and FGS types | Medium | Declare and justify early. Demo video. Minimal permissions. |
| 13 | **Sarvam model or endpoint churn** (Sarvam-M already deprecated) | Low–Med | Adapter layer. Pin model IDs. Watch the changelog. |
