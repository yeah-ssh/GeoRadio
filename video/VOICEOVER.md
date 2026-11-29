# Voiceover script for `out/geo-launch.mp4` (2:59)

Read it at an easy pace, about 2.5 words a second. In the live demo, Geo's own voice is part of the
soundtrack, so the lines there are short and fall in the gaps where Geo is silent.

**Recording tips:**

- Record the voiceover over `out/geo-launch.mp4` (music plus Geo's voice).
- If you want to mix the music yourself, use `out/geo-launch-nomusic.mp4` (Geo's voice only) with `remotion/public/sfx/score.wav`.

## The problem (0:00 – 0:27)

| Time | On screen | Say |
|---|---|---|
| 0:00 | 7:42 pm, Silk Board Junction | "Seven forty-two pm. Silk Board Junction." |
| 0:04 | 36 min to drive 10 km | "In Bengaluru, ten kilometres now takes thirty-six minutes." |
| 0:09 | Second most congested city | "That's about a week of every year, sitting on the road." |
| 0:13 | Tap. Scroll. Type. | "And the whole time, your map wants your eyes and your hands. At forty kilometres an hour." |
| 0:21 | Maps were built for screens | "Maps were built for screens. Driving needs a voice." |

## The reveal (0:27 – 0:47)

| Time | On screen | Say |
|---|---|---|
| 0:28 | Geo sign, voice ribbon | "Meet Geo. A co-passenger that talks." |
| 0:34 | Voice first, four languages | "Voice first, hands free. In English, Hindi, Kannada and Tamil." |
| 0:38 | Say where you're going | "Tell it where you're going, and it takes the fastest route through live traffic." |
| 0:43 | Stuck? Geo keeps you company | "And when you're stuck, it keeps you company." |

## Live demo (0:47 – 2:31)

Speak only in the gaps. Geo talks in the other moments.

| Time | On screen | Say |
|---|---|---|
| 0:47 | "Live demo" card | "This is the real app, recorded as it ran." |
| 0:50 | 1 of 8: Start driving | "I tap Start driving. It checks location and the mic." |
| 0:53 – 1:12 | Geo greets you, you answer, the route appears | *(silence: Geo and the driver talk)* |
| 1:12 | 4 of 8: Turn by turn | "Turn by turn, every turn spoken." |
| 1:15 | 5 of 8: It never drops your trip | "Reload the page, or lose the network. The trip comes right back." |
| 1:22 | 6 of 8: Speaks your language | "Now in Hindi." |
| 1:24 – 1:35 | Hindi question and answer | *(silence)* |
| 1:36 – 1:49 | Jam heads-up | *(silence: Geo warns about the jam)* |
| 1:49 | You tap "Stay on this route" | "I'll stay." |
| 1:56 | 8 of 8: Stuck? | "Ten minutes later, still crawling." |
| 2:06 | You tap "Companies nearby" | "Companies, please." |
| 2:09 – 2:30 | Geo talks about a company | *(silence)* |

## How it's built (2:31 – 2:50)

"Under the hood: the phone runs Geo in Chrome, with a 'Hey Geo' wake word and a live 3D map.
A Python FastAPI server streams voice over a single WebSocket. Sarvam AI hears, thinks and speaks,
in four Indian languages. TomTom brings live traffic, with an open-source fallback. All on free tiers."

## Close (2:50 – 2:59)

"Geo. Eyes on the road. Ears on Geo."
