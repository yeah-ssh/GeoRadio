"""Headless end-to-end drive: talks to the real backend over WebSocket exactly like the browser.

Usage:
  python scripts/e2e_ride.py demo  [ws://localhost:8000/ws]   # scripted Silk Board ride, simulated GPS
  python scripts/e2e_ride.py drive [ws://localhost:8000/ws]   # live TomTom route Koramangala -> Manyata
Prints every line Geo says and how the simulated driver answers, so the whole
companion flow (traffic heads-up -> decline reroute -> "what do you want to hear?" -> follow-ups)
can be checked without a phone.
"""
import asyncio
import json
import math
import sys

import websockets

MODE = "drive" if "drive" in sys.argv[1:] else "demo"
URL = next((a for a in sys.argv[1:] if a.startswith("ws")), "ws://localhost:8000/ws")
SPEEDUP = 8 if MODE == "demo" else 15

# How the simulated driver answers each kind of question (in order, per question type)
ANSWERS = {
    "destination": ["take me to Manyata Tech Park"],
    "reroute": ["nahi, isi raste pe chalo"],
    "topic_choice": ["quiz", "companies", "no thanks"],
    "segment": ["the first one", "no idea", "kempe gowda"],
    "followup:quiz": ["something else"],
    "followup:story": ["no"],
    "hazard_confirm": ["yes, still there"],
    "late_msg": ["yes"],
    "followup:companies": ["tell me more", "another one", "no"],
    "followup:food": ["yes remind me"],
    "followup:news": ["no"],
    "followup:chat": ["no thanks"],
}


def hav(a, b):
    r = math.pi / 180
    h = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


async def main():
    async with websockets.connect(URL, max_size=2**24) as ws:
        st = {"route": None, "cum": None, "m": 0.0, "said": [], "pos": [12.9352, 77.6245], "done": False}
        used = {k: 0 for k in ANSWERS}

        async def send(m):
            await ws.send(json.dumps(m))

        async def answer(m):
            key = m["asks"] + (f":{m['topic']}" if m["asks"] == "followup" else "")
            opts = ANSWERS.get(key, [])
            if used.get(key, 0) >= len(opts):
                return
            text = opts[used[key]]
            used[key] += 1
            await asyncio.sleep(1.0)
            print(f"        >> driver: {text}")
            await send({"type": "utterance_text", "text": text, "lang": "en"})

        async def reader():
            async for raw in ws:
                m = json.loads(raw)
                if m["type"] == "say":
                    st["said"].append(m)
                    tag = f"{m['kind']}/{m['asks']}" if m.get("asks") else m["kind"]
                    print(f"  GEO [{tag:>22}] {m['text']}" + ("  (voice)" if m.get("audio") else ""))
                    await asyncio.sleep(0.4)
                    await send({"type": "say_done", "id": m["id"], "completed": True})
                    if m.get("asks"):
                        asyncio.create_task(answer(m))
                elif m["type"] == "route":
                    if not m.get("main"):
                        continue
                    pts = m["main"]["points"]
                    cum = [0.0]
                    for i in range(1, len(pts)):
                        cum.append(cum[-1] + hav(pts[i - 1], pts[i]))
                    st["m"] = cum[min(range(len(pts)), key=lambda i: hav(st["pos"], pts[i]))]
                    print(f"  ~~ route {m['main']['length_m']} m, {len(m['main']['jams'])} slow sections, "
                          f"alt={'yes' if m.get('alt') else 'no'}{' (rerouted)' if m.get('rerouted') else ''}")
                    st.update(route=m["main"], cum=cum)
                elif m["type"] == "hello":
                    if m.get("demo"):
                        st["pos"] = m["demo"]["start"]
                    print("hello:", m["mode"], m["features"])
                elif m["type"] == "nav" and m.get("next") and not st.get("nav_shown"):
                    st["nav_shown"] = True
                    print("  ~~ nav banner:", m["next"], "eta", m["eta_min"], "min")
                elif m["type"] == "arrived":
                    st["arrived"] = True
                elif m["type"] == "trip_saved":
                    print("  ~~ trip saved:", m["trip"]["card"])
                    st["done"] = True
                elif m["type"] in ("limit", "roadwatch", "share_draft"):
                    print(f"  ~~ {m['type']}:", {k: (v if not isinstance(v, list) else len(v)) for k, v in m.items() if k != "type"})
                elif m["type"] == "transcript":
                    pass

        task = asyncio.create_task(reader())
        await send({"type": "hello", "user_id": f"e2e-{MODE}", "lang": "en", "mode": MODE})
        await asyncio.sleep(0.5)
        await send({"type": "location", "lat": st["pos"][0], "lng": st["pos"][1], "speed_kmh": 0, "accuracy": 10})
        if MODE == "demo":
            await send({"type": "start_demo", "start": st["pos"]})
        else:
            await send({"type": "ready"})
        extra = {60: "Hey Geo, how long till we reach?", 140: "is there a petrol pump on the way?",
                 220: "what's the weather like there?", 260: "note: call the bank tomorrow",
                 300: "pothole"} if MODE == "drive" else {40: "note: buy milk on the way back"}
        for step in range(900):
            r = st["route"]
            if r:
                jam = next((j for j in r["jams"] if j[0] <= st["m"] < j[1]), None)
                kmh = max(jam[2], 2) if jam else 28
                st["m"] = min(r["length_m"], st["m"] + kmh / 3.6 * SPEEDUP * 0.25)
                pts, cum = r["points"], st["cum"]
                i = next((k for k in range(len(cum)) if cum[k] >= st["m"]), len(cum) - 1)
                st["pos"] = pts[i]
                await send({"type": "location", "lat": pts[i][0], "lng": pts[i][1], "speed_kmh": kmh,
                            "heading": 0, "accuracy": 8})
            if step in extra:
                print(f"        >> driver: {extra[step]}")
                await send({"type": "utterance_text", "text": extra[step], "lang": "en"})
            await asyncio.sleep(0.25)
            if st["done"] or (r and st["m"] >= r["length_m"] and not st.get("arrived")):
                await asyncio.sleep(6)
                break
        task.cancel()
        kinds = [f"{s['kind']}/{s.get('asks') or '-'}" for s in st["said"]]
        print("\nSUMMARY:", {k: kinds.count(k) for k in dict.fromkeys(kinds)})


asyncio.run(main())
