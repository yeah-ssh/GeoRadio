"""Edit decision list -> remotion/src/data/manifest.json + media in remotion/public/.

The live-demo act is cut from the real recordings (capture/footage/<scene>). Segments only skip or
speed up waiting time (speed-ups are labelled on screen); every sound Geo makes is placed at the exact
moment it happened, and only inside real-time (1x) segments.

    video/.venv/bin/python video/build.py
"""
from __future__ import annotations

import json
import shutil
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
FOOT = HERE / "capture" / "footage"
REM = HERE / "remotion"
PUB = REM / "public"
FPS = 30

PROBLEM, REVEAL, STACK, OUTRO = 330, 449, 540, 255  # frames, must match the scene components
TITLE = 2.5  # "Live demo" card before the footage

# (scene, from_s, to_s, rate)
EDL = [
    ("drive", 2.3, 7.5, 3.0),
    ("drive", 7.5, 26.7, 1.0),
    ("hindi", 11.6, 24.6, 1.0),
    ("demo", 17.0, 36.0, 1.0),
    ("demo", 36.0, 45.5, 8.0),
    ("demo", 45.5, 56.2, 1.0),
    ("demo", 56.2, 60.5, 4.0),
    ("demo", 60.5, 79.3, 1.0),
    ("demo", 79.3, 81.7, 3.0),
    ("demo", 81.7, 104.0, 1.0),
    ("demo", 104.0, 105.7, 3.0),
    ("demo", 105.7, 120.5, 1.0),
]

# Left-hand step titles, keyed to a moment in a recording
STEPS = [
    ("drive", 2.3, "Start driving", "Location and mic check, then Geo says hello."),
    ("drive", 12.2, "Just say where", "Geo asked, so it's already listening. No tapping."),
    ("drive", 16.6, "Live traffic routes", "Real TomTom traffic. The trip starts by itself."),
    ("hindi", 11.6, "Speaks your language", "Ask in Hindi, hear Hindi back. Kannada and Tamil too."),
    ("demo", 17.0, "It asks before rerouting", "A jam ahead? Geo tells you, then lets you decide."),
    ("demo", 45.5, "Stuck? Geo keeps you company", "Companies, food or local news. Your pick."),
    ("demo", 60.5, "Companies on your route", "Geo lists the ones you're about to pass."),
    ("demo", 79.3, "Pick one, hear the news", "What they do, and their latest headline."),
    ("demo", 104.0, "Hungry? Food ahead", "A place on your side of the road, and a reminder."),
]

SCENE_LABEL = {"drive": "Real phone, real GPS route, Indiranagar to Koramangala",
               "hindi": "Real voice, in Hindi",
               "demo": "Demo ride, simulated GPS along a real Bengaluru route"}


def wav_dur(p: Path) -> float:
    with wave.open(str(p)) as w:
        return w.getnframes() / w.getframerate()


def tone(freq: float) -> str:
    name = f"tone_{int(freq)}.wav"
    p = PUB / "sfx" / name
    if not p.exists():
        sr = 44100
        t = np.arange(int(0.2 * sr)) / sr
        env = np.minimum(1, t / 0.01) * np.exp(-t * 28)
        x = (np.sin(2 * np.pi * freq * t) * env * 0.5 * 32767).astype("<i2")
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(x.tobytes())
    return f"sfx/{name}"


def main():
    (PUB / "media").mkdir(parents=True, exist_ok=True)
    (PUB / "sfx").mkdir(parents=True, exist_ok=True)
    tls = {}
    for sc in {e[0] for e in EDL}:
        tls[sc] = json.loads((FOOT / sc / "timeline.json").read_text())
        shutil.copy(FOOT / sc / "scene.mp4", PUB / "media" / f"{sc}.mp4")

    segs, out = [], TITLE
    for sc, a, b, r in EDL:
        dur = (b - a) / r
        segs.append({"scene": sc, "from": a, "to": b, "rate": r, "at": round(out, 3), "dur": round(dur, 3)})
        out += dur
    demo_len = out + 0.6

    def place(sc, t):
        for s in segs:
            if s["scene"] == sc and s["from"] <= t < s["to"]:
                return s, s["at"] + (t - s["from"]) / s["rate"]
        return None, None

    audio, subs, speech = [], [], []
    for sc, tl in tls.items():
        ev = tl["events"]
        stops = {}
        for e in ev:
            if e["kind"] == "clip_stop":
                stops.setdefault(e["clip"], e["t"])
        says = [e for e in ev if e["kind"] == "rx" and e["msg"].get("type") == "say"]
        for e in ev:
            if e["kind"] == "clip":
                seg, at = place(sc, e["t"])
                if not seg or seg["rate"] != 1:
                    continue
                src = FOOT / sc / e["file"]
                dur = wav_dur(src)
                end_src = min(e["t"] + dur, stops.get(e["clip"], 1e9), seg["to"])
                dst = f"media/{sc}_{e['file']}"
                shutil.copy(src, PUB / dst)
                play = end_src - e["t"]
                audio.append({"src": dst, "at": round(at, 3), "dur": round(play, 3), "vol": 1.0})
                speech.append([round(at, 3), round(at + play, 3)])
                say = min(says, key=lambda m: abs(m["t"] - e["t"]))
                subs.append({"who": "Geo", "text": say["msg"]["text"], "at": round(at, 3), "dur": round(play, 3)})
            elif e["kind"] == "mic":
                src = FOOT / sc / e["file"]
                dur = wav_dur(src)
                seg, at_end = place(sc, e["t"] - 0.01)
                seg0, _ = place(sc, e["t"] - dur)
                if not seg or seg is not seg0 or seg["rate"] != 1:
                    continue
                dst = f"media/{sc}_{e['file']}"
                shutil.copy(src, PUB / dst)
                audio.append({"src": dst, "at": round(at_end - dur, 3), "dur": round(dur, 3), "vol": 1.0})
                speech.append([round(at_end - dur, 3), round(at_end, 3)])
            elif e["kind"] == "tone":
                seg, at = place(sc, e["t"])
                if seg and seg["rate"] == 1:
                    audio.append({"src": tone(e["f"]), "at": round(at, 3), "dur": 0.2, "vol": 0.5})
            elif e["kind"] == "rx" and e["msg"].get("type") == "transcript":
                seg, at = place(sc, e["t"])
                if not seg:
                    continue
                text = e["msg"]["text"]
                tapped = {"no": "Stay on this route", "companies": "Companies nearby", "the third one": "Thoughtworks Technologies",
                          "the first one": "first company", "the second one": "second company", "food": "Food instead",
                          "yes remind me": "Remind me"}.get(text.lower())
                subs.append({"who": "Tap" if tapped else "You", "text": tapped or text,
                             "at": round(at - (0.2 if tapped else 1.4), 3), "dur": 2.4})

    steps = []
    for sc, t, title, sub in STEPS:
        seg, at = place(sc, t)
        assert seg, (sc, t)
        steps.append({"at": round(at, 3), "title": title, "sub": sub})

    scenes = {}
    for sc, tl in tls.items():
        marks = {e["label"]: e["t"] for e in tl["events"] if e["kind"] == "mark"}
        scenes[sc] = {"marks": marks, "duration": tl["duration"]}

    labels = []
    prev = None
    for s in segs:
        if s["scene"] != prev:
            labels.append({"at": s["at"], "text": SCENE_LABEL[s["scene"]]})
            prev = s["scene"]

    t0 = PROBLEM / FPS
    t1 = t0 + REVEAL / FPS
    t2 = t1 + demo_len
    t3 = t2 + STACK / FPS
    t4 = t3 + OUTRO / FPS
    man = {
        "fps": FPS,
        "total": round(t4, 3),
        "sections": {"problem": [0, t0], "reveal": [t0, t1], "demo": [t1, t2], "stack": [t2, t3], "outro": [t3, t4]},
        "scenes": scenes,
        "demo": {"length": round(demo_len, 3), "title": TITLE, "segments": segs, "audio": audio,
                 "subs": sorted(subs, key=lambda x: x["at"]), "steps": steps, "labels": labels,
                 "speech": sorted(speech), "cuts": [s["at"] for s in segs]},
    }
    (REM / "src/data/manifest.json").write_text(json.dumps(man, indent=1, ensure_ascii=False))
    print(f"total {t4:.1f}s  (demo act {demo_len:.1f}s), {len(audio)} audio events, {len(subs)} subtitles")


if __name__ == "__main__":
    main()
