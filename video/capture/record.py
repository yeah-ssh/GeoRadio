"""Record the real Geo app for the launch video: sharp screencast frames + every sound Geo makes.

    backend/.venv/bin/python video/capture/record.py [drive|hindi|demo ...]

Nothing in web/ is changed. An init script only *observes* audio playback (decodeAudioData /
AudioBufferSourceNode.start / OscillatorNode.start) and the mic recording the app sends, so the
soundtrack can be rebuilt in sync with the picture. Output per scene in footage/<scene>/:
scene.mp4 (H.264, 30 fps), timeline.json (events in seconds from the first frame), clip_N.wav.
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
FOOT = HERE / "footage"
VOICES = HERE / "voices"
INDIRANAGAR = {"latitude": 12.9784, "longitude": 77.6408, "accuracy": 6}

INIT = r"""
(() => {
  const log = window.__geoLog = [], clips = window.__geoClips = [];
  const at = (ctx, when) => Date.now() + Math.max(0, ((when || 0) - ctx.currentTime)) * 1000;
  const dec = BaseAudioContext.prototype.decodeAudioData;
  BaseAudioContext.prototype.decodeAudioData = function (buf, ...r) {
    const copy = buf.slice(0);
    return dec.call(this, buf, ...r).then((ab) => { ab.__clip = clips.length; clips.push(copy); return ab; });
  };
  const s0 = AudioBufferSourceNode.prototype.start, s1 = AudioBufferSourceNode.prototype.stop;
  AudioBufferSourceNode.prototype.start = function (when, ...r) {
    if (this.buffer && this.buffer.__clip !== undefined) log.push({ t: at(this.context, when), kind: "clip", clip: this.buffer.__clip });
    return s0.call(this, when, ...r);
  };
  AudioBufferSourceNode.prototype.stop = function (...r) {
    if (this.buffer && this.buffer.__clip !== undefined) log.push({ t: Date.now(), kind: "clip_stop", clip: this.buffer.__clip });
    return s1.call(this, ...r);
  };
  const o0 = OscillatorNode.prototype.start;
  OscillatorNode.prototype.start = function (when, ...r) {
    log.push({ t: at(this.context, when), kind: "tone", f: this.frequency.value });
    return o0.call(this, when, ...r);
  };
  const send = WebSocket.prototype.send;
  WebSocket.prototype.send = function (d) {
    try { const m = JSON.parse(d); if (m.type === "utterance_audio") log.push({ t: Date.now(), kind: "mic", audio: m.audio }); } catch {}
    return send.call(this, d);
  };
  window.__geoDump = () => {
    const b64 = (ab) => { const u = new Uint8Array(ab); let s = ""; for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
    return { log, clips: clips.map(b64) };
  };
})();
"""


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class Server:
    def __enter__(self):
        port = free_port()
        db = HERE / "footage" / "video.db"
        db.parent.mkdir(exist_ok=True)
        if db.exists():
            db.unlink()
        env = {**os.environ, "DB_PATH": str(db)}
        self.proc = subprocess.Popen([str(ROOT / "backend/.venv/bin/python"), "-m", "uvicorn", "app.main:app",
                                      "--port", str(port)], cwd=ROOT / "backend", env=env,
                                     stdout=subprocess.DEVNULL, stderr=open(FOOT / "server.log", "w"))
        self.url = f"http://127.0.0.1:{port}"
        for _ in range(80):
            try:
                if httpx.get(self.url + "/api/health", timeout=1).status_code == 200:
                    return self
            except httpx.HTTPError:
                time.sleep(0.25)
        raise SystemExit("server did not start")

    def __exit__(self, *a):
        self.proc.terminate(); self.proc.wait(5)


LAST: list = []


class Take:
    """One continuous recording of one page."""

    def __init__(self, pw, url, name, mic_wav=None, headed=False):
        LAST[:] = [self]
        self.name, self.dir = name, FOOT / name
        shutil.rmtree(self.dir, ignore_errors=True)
        (self.dir / "frames").mkdir(parents=True)
        args = ["--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream",
                "--use-fake-device-for-media-stream", "--use-gl=angle", "--enable-unsafe-swiftshader",
                "--hide-scrollbars"]
        if mic_wav:
            args.append(f"--use-file-for-fake-audio-capture={mic_wav}")
        self.browser = pw.chromium.launch(channel="chrome", headless=not headed, args=args)
        self.ctx = self.browser.new_context(viewport={"width": 412, "height": 915}, device_scale_factor=2,
                                            has_touch=True, is_mobile=True, geolocation=INDIRANAGAR,
                                            permissions=["geolocation", "microphone"])
        self.ctx.add_init_script(INIT)
        self.page = self.ctx.new_page()
        self.frames: list[tuple[float, str]] = []
        self.events: list[dict] = []
        self.clips: list[str] = []
        self.marks: list[dict] = []
        self.page.on("websocket", self._ws)
        self.cdp = self.ctx.new_cdp_session(self.page)
        self.cdp.on("Page.screencastFrame", self._frame)
        self.page.goto(url)
        self._cast(True)

    def _cast(self, on):
        try:
            self._cast_raw(on)
        except Exception as e:
            print("  screencast:", str(e)[-60:])

    def _cast_raw(self, on):
        if on:
            self.cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "maxWidth": 824,
                                                    "maxHeight": 1830, "everyNthFrame": 1})
        else:
            self.cdp.send("Page.stopScreencast")

    def _frame(self, p):
        n = len(self.frames)
        f = self.dir / "frames" / f"f{n:06d}.jpg"
        f.write_bytes(base64.b64decode(p["data"]))
        self.frames.append((p["metadata"]["timestamp"], f.name))
        try:
            self.cdp.send("Page.screencastFrameAck", {"sessionId": p["sessionId"]})
        except Exception:
            pass

    def _ws(self, ws):
        def rx(payload):
            if isinstance(payload, bytes):
                return
            try:
                m = json.loads(payload)
            except ValueError:
                return
            m.pop("audio", None)
            self.events.append({"t": time.time() * 1000, "kind": "rx", "msg": m})
        ws.on("framereceived", rx)

    def mark(self, label):
        self.marks.append({"t": time.time() * 1000, "kind": "mark", "label": label})
        print(f"  [{self.name}] {label}", flush=True)

    def wait(self, s):
        self.page.wait_for_timeout(int(s * 1000))

    def harvest(self):
        """Pull logged audio before a reload/close (the page forgets it)."""
        d = self.page.evaluate("window.__geoDump ? window.__geoDump() : {log: [], clips: []}")
        base = len(self.clips)
        self.clips += d["clips"]
        for e in d["log"]:
            if "clip" in e:
                e["clip"] += base
            self.events.append(e)

    def speaking_done(self, timeout=40):
        self.page.wait_for_function("document.body.dataset.geo !== 'speaking'", timeout=timeout * 1000)

    def finish(self):
        self.harvest()
        self._cast(False)
        time.sleep(0.5)
        self.browser.close()
        self._encode()

    def _encode(self):
        fr = sorted(self.frames)
        t0 = fr[0][0]
        lst = self.dir / "frames.txt"
        with open(lst, "w") as f:
            for i, (t, name) in enumerate(fr):
                nxt = fr[i + 1][0] if i + 1 < len(fr) else t + 0.5
                f.write(f"file 'frames/{name}'\nduration {max(0.001, nxt - t):.4f}\n")
            f.write(f"file 'frames/{fr[-1][1]}'\n")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lst),
                        "-vf", "fps=30,scale=824:-2:flags=lanczos,format=yuv420p", "-c:v", "libx264",
                        "-crf", "16", "-preset", "slow", str(self.dir / "scene.mp4")], check=True)
        wavs = []
        for i, c in enumerate(self.clips):
            p = self.dir / f"clip_{i}.wav"
            p.write_bytes(base64.b64decode(c))
            wavs.append(p.name)
        tl = []
        for e in sorted(self.events + self.marks, key=lambda e: e["t"]):
            e = dict(e)
            e["t"] = round(e["t"] / 1000 - t0, 3)
            if e["kind"] == "mic":
                p = self.dir / f"mic_{len([x for x in tl if x['kind'] == 'mic'])}.wav"
                p.write_bytes(base64.b64decode(e.pop("audio")))
                e["file"] = p.name
            if e["kind"] == "clip":
                e["file"] = wavs[e["clip"]]
            tl.append(e)
        dur = fr[-1][0] - t0
        (self.dir / "timeline.json").write_text(json.dumps({"duration": dur, "fps": len(fr) / max(dur, 1),
                                                            "events": tl}, indent=1, ensure_ascii=False))
        shutil.rmtree(self.dir / "frames")
        lst.unlink()
        print(f"  [{self.name}] {dur:.1f}s, {len(fr)} frames ({len(fr) / max(dur, 1):.1f} fps), "
              f"{len(self.clips)} clips", flush=True)


def onboard(t: Take):
    t.wait(2.5)
    t.mark("start_tap")
    t.page.click("#btnStart")
    t.page.wait_for_selector("#btnSkip:visible, #start[hidden]", state="attached", timeout=20000)
    t.wait(2.2)
    if t.page.is_visible("#btnSkip"):
        t.mark("skip_wake")
        t.page.click("#btnSkip")
    t.page.wait_for_selector("#start", state="hidden", timeout=10000)
    t.page.wait_for_function("document.body.dataset.geo === 'speaking'", timeout=20000)
    t.mark("greeting")
    t.speaking_done()
    t.wait(1.0)


def drive_along(t: Take, n=60, step=0.32, start=1):
    pts = t.page.evaluate("geo.S.route.points")
    for p in pts[start:start + n]:
        t.ctx.set_geolocation({"latitude": p[0], "longitude": p[1], "accuracy": 6})
        t.wait(step)
    return start + n


def scene_drive(pw, url):
    t = Take(pw, url, "drive", VOICES / "koramangala.wav")
    onboard(t)  # Geo asked "where are we headed?" and is already listening: just answer, hands-free
    t.mark("answer")
    t.page.wait_for_selector("#preview:not([hidden])", state="attached", timeout=30000)
    t.mark("preview")
    t.page.wait_for_selector("#preview[hidden]", state="attached", timeout=20000)
    t.mark("navigating")
    t.speaking_done(60)
    nxt = drive_along(t, 45)
    t.mark("half_sheet")
    t.page.evaluate("geo.setSnap('half')")
    nxt = drive_along(t, 25, start=nxt)
    t.page.evaluate("geo.setSnap('peek')")
    t.wait(1.5)
    t.mark("reload")
    t.harvest()
    t.page.reload()
    t._cast(True)
    t.wait(1.5)
    t.page.click("#btnStart")
    t.page.wait_for_selector("#banner:not([hidden])", state="attached", timeout=20000)
    t.mark("restored")
    t.wait(4)
    drive_along(t, 10, start=nxt)
    t.mark("offline")
    block = [True]
    t.page.route_web_socket("**/ws", lambda ws: ws.close() if block[0] else ws.connect_to_server())
    t.page.evaluate("geo.net.drop()")
    t.page.wait_for_selector(".toast", timeout=10000)
    t.wait(3.5)
    block[0] = False
    t.page.wait_for_function("geo.net.online", timeout=20000)
    t.mark("online")
    t.wait(3)
    t.finish()


def scene_hindi(pw, url):
    t = Take(pw, url, "hindi", VOICES / "hindi.wav")
    onboard(t)  # Geo asks where we're headed and listens; the driver answers in Hindi
    t.mark("answer")
    t.page.wait_for_function("document.body.dataset.geo === 'speaking'", timeout=40000)
    t.mark("hindi_answer")
    t.speaking_done(40)
    t.wait(2)
    t.finish()


def chip(t: Take, text: str, timeout=120):
    loc = t.page.locator("#chips .chip", has_text=text).first
    loc.wait_for(timeout=timeout * 1000)
    return loc


def scene_demo(pw, url):
    pick = int(os.getenv("PICK", "0"))
    t = Take(pw, url, "demo")
    t.wait(2)
    t.mark("demo_tap")
    t.page.click("#btnDemo")
    t.page.wait_for_selector("#start", state="hidden", timeout=10000)
    t.wait(1)
    t.page.click(".speed[data-x='6']")
    stay = chip(t, "Stay on this route", 180)
    t.mark("jam_question")
    t.speaking_done(40)
    t.wait(1.0)
    t.mark("stay_tap")
    stay.click()
    topic = chip(t, "Companies nearby")
    t.mark("companion_question")
    t.speaking_done(40)
    t.wait(1.0)
    t.mark("companies_tap")
    topic.click()
    t.page.wait_for_selector("#chips .chip small", timeout=60000)  # the company list
    t.mark("company_list")
    t.speaking_done(60)
    t.wait(1.2)
    t.mark("company_pick")
    want = os.getenv("PICK_NAME", "Spectro")
    names = t.page.locator("#chips .chip span").all_inner_texts()
    idx = next((i for i, n in enumerate(names) if want.lower() in n.lower()), pick)
    print("  options:", names, "-> picking", idx, flush=True)
    t.page.locator("#chips .chip").nth(idx).click()
    food = chip(t, "Food instead", 60)
    t.page.wait_for_selector("#chips .chip:has-text('Tell me more')", timeout=60000)
    t.mark("company_detail")
    t.speaking_done(60)
    t.wait(1.2)
    t.mark("food_tap")
    food.click()
    remind = chip(t, "Remind me", 60)
    t.mark("food_offer")
    t.speaking_done(40)
    t.wait(1.0)
    t.mark("remind_tap")
    remind.click()
    t.wait(1.0)
    t.speaking_done(30)
    t.wait(2.0)
    t.finish()


SCENES = {"drive": scene_drive, "hindi": scene_hindi, "demo": scene_demo}

if __name__ == "__main__":
    want = sys.argv[1:] or list(SCENES)
    FOOT.mkdir(exist_ok=True)
    with Server() as srv, sync_playwright() as pw:
        for name in want:
            print("recording", name, flush=True)
            for attempt in range(4):
              try:
                SCENES[name](pw, srv.url)
                break
              except Exception as e:
                t = LAST[0]
                try:
                    t.page.screenshot(path=str(FOOT / f"fail_{name}.png"))
                except Exception:
                    pass
                for ev in t.events[-12:]:
                    if ev["kind"] == "rx" and ev["msg"].get("type") in ("say", "transcript"):
                        print("   rx", json.dumps(ev["msg"], ensure_ascii=False)[:200])
                print("RETAKE", name, str(e).splitlines()[0], flush=True)
                try:
                    t.browser.close()
                except Exception:
                    pass
