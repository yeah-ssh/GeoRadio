"""Headless end-to-end ride: drives the real backend over WebSocket like the browser would.

Usage: python scripts/e2e_ride.py [ws://localhost:8000/ws] [--reroute yes|no]
Prints every spoken line so you can check the whole radio flow without a browser.
"""
import asyncio
import json
import math
import sys

import websockets

URL = next((a for a in sys.argv[1:] if a.startswith("ws")), "ws://localhost:8000/ws")
REROUTE = "haan" if "--reroute" not in sys.argv or sys.argv[sys.argv.index("--reroute") + 1] == "yes" else "nahi"


def hav(a, b):
    r = math.pi / 180
    h = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


async def main():
    async with websockets.connect(URL, max_size=2**24) as ws:
        state = {"route": None, "cum": None, "m": 0.0, "said": [], "asked": False}

        async def send(m):
            await ws.send(json.dumps(m))

        async def reader():
            async for raw in ws:
                m = json.loads(raw)
                if m["type"] == "say":
                    state["said"].append(m)
                    print(f"  [{m['kind']:>8} P{m['priority']}] {m['text']}" + ("  (audio)" if m.get("audio") else ""))
                    await asyncio.sleep(0.3)
                    await send({"type": "say_done", "id": m["id"], "completed": True})
                    if m.get("expect_reply") and m["kind"] == "traffic" and not state["asked"]:
                        state["asked"] = True
                        print(f"  >> rider: {REROUTE}")
                        await send({"type": "utterance_text", "text": REROUTE, "lang": "hi"})
                elif m["type"] == "route":
                    pts = m["main"]["points"]
                    cum = [0.0]
                    for i in range(1, len(pts)):
                        cum.append(cum[-1] + hav(pts[i - 1], pts[i]))
                    if state["route"] is not None:
                        pos = state["pos"]
                        state["m"] = cum[min(range(len(pts)), key=lambda i: hav(pos, pts[i]))]
                        print("  ~~ route switched, now", m["main"]["length_m"], "m")
                    state.update(route=m["main"], cum=cum)
                elif m["type"] == "hello":
                    state["pos"] = m.get("demo", {}).get("start")
                    print("features:", m["features"])

        task = asyncio.create_task(reader())
        await send({"type": "hello", "user_id": "e2e-test", "lang": "hi"})
        await asyncio.sleep(0.5)
        await send({"type": "start_ride", "lat": state["pos"][0], "lng": state["pos"][1]})
        await asyncio.sleep(2)
        script = {8: ("office pahunchne mein kitna time lagega?", "hi"),
                  22: ("Where's the nearest petrol pump?", "en"),
                  40: ("play tech news", "en"),
                  48: ("skip this", "en"),
                  55: ("kuch halka bajao", "hi"),
                  62: ("ಹತ್ತಿರದ ಎಟಿಎಂ ಎಲ್ಲಿ?", "kn"),
                  70: ("I love cricket", "en"),
                  76: ("what do you know about me", "en")}
        for step in range(400):
            r = state["route"]
            if r:
                jam = next((j for j in r["jams"] if j[0] <= state["m"] < j[1]), None)
                kmh = jam[2] if jam else 28
                state["m"] = min(r["length_m"], state["m"] + kmh / 3.6 * 8)  # 8x speed, 1 tick/s
                pts, cum = r["points"], state["cum"]
                i = next((k for k in range(len(cum)) if cum[k] >= state["m"]), len(cum) - 1)
                state["pos"] = pts[i]
                await send({"type": "location", "lat": pts[i][0], "lng": pts[i][1], "speed_kmh": kmh, "heading": 90})
            if step in script:
                text, lang = script[step]
                print(f"  >> rider ({lang}): {text}")
                await send({"type": "utterance_text", "text": text, "lang": lang})
            await asyncio.sleep(0.25)
            if r and state["m"] >= r["length_m"]:
                await asyncio.sleep(2)
                break
        task.cancel()
        kinds = [s["kind"] for s in state["said"]]
        print("\nSUMMARY kinds:", {k: kinds.count(k) for k in set(kinds)})


asyncio.run(main())
