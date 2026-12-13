"""End-to-end UI tests: a real Chrome against a real Geo server (live TomTom + Sarvam from your .env).

    scripts/check.sh            # runs these after the unit tests
    backend/.venv/bin/python -m pytest tests/ui -x -q

Covers: onboarding (happy + blocked location), search -> route preview -> auto-start -> banner counting
down while GPS moves, a spoken request through the real microphone path (Sarvam TTS makes the audio,
Chrome's fake mic plays it, Sarvam STT hears it), the demo ride's conversation chips, surviving a
page reload / dropped socket mid-trip, the offline toast, and zero console errors throughout.
Screenshots land in tests/ui/out/ for a human look.
"""
from __future__ import annotations

import base64
import io
import os
import socket
import subprocess
import sys
import time
import wave
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).parent / "out"
OUT.mkdir(exist_ok=True)
KORAMANGALA = {"latitude": 12.9352, "longitude": 77.6245, "accuracy": 8}
IGNORED = ("wood-pattern", "ScriptProcessorNode", "cannot fit within canvas", "favicon", "styleimagemissing",
           "Failed to load resource")  # map style sprite noise and Chrome deprecation notices


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


@pytest.fixture(scope="session")
def server(tmp_path_factory):
    port = _free_port()
    env = {**os.environ, "DB_PATH": str(tmp_path_factory.mktemp("db") / "ui.db")}
    py = ROOT / "backend" / ".venv" / "bin" / "python"
    proc = subprocess.Popen([str(py if py.exists() else sys.executable), "-m", "uvicorn", "app.main:app",
                             "--port", str(port)], cwd=ROOT / "backend", env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            if httpx.get(url + "/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.25)
    else:
        proc.kill()
        pytest.fail("server did not start")
    yield url
    proc.terminate()
    proc.wait(5)


def _voice_fixture(url: str) -> Path | None:
    """'Take me to Koramangala' spoken by Sarvam, padded with silence, for Chrome's fake microphone."""
    path = OUT / "take_me_to_koramangala.wav"
    if path.exists():
        return path
    sys.path.insert(0, str(ROOT / "backend"))
    try:
        import asyncio
        from concurrent.futures import ThreadPoolExecutor

        from app.sarvam import Sarvam
        with ThreadPoolExecutor(1) as ex:  # playwright's sync API owns this thread's event loop
            clips = ex.submit(lambda: asyncio.run(_tts(Sarvam))).result(60)
    except Exception as e:
        print("voice fixture failed:", e)
        return None
    if not clips:
        return None
    with wave.open(io.BytesIO(base64.b64decode(clips[0]))) as w:
        params, frames = w.getparams(), w.readframes(w.getnframes())
    silence = b"\x00" * (params.sampwidth * params.nchannels * params.framerate * 3)
    with wave.open(str(path), "wb") as out:
        out.setparams(params)
        out.writeframes(silence + frames + silence)
    return path


async def _tts(Sarvam):
    async with httpx.AsyncClient(timeout=30) as client:
        return await Sarvam(client).tts("Take me to Koramangala.", "en")


@pytest.fixture(scope="session")
def pw():
    with sync_playwright() as p:
        yield p


def _browser(pw, extra_args=()):
    args = ["--autoplay-policy=no-user-gesture-required", "--use-fake-ui-for-media-stream",
            "--use-fake-device-for-media-stream", "--use-gl=angle", "--enable-unsafe-swiftshader", *extra_args]
    try:
        return pw.chromium.launch(channel="chrome", headless=True, args=args)
    except Exception:
        return pw.chromium.launch(headless=True, args=args)


@pytest.fixture(scope="session")
def browser(pw):
    b = _browser(pw)
    yield b
    b.close()


class Errors(list):
    def check(self):
        bad = [e for e in self if not any(i in e for i in IGNORED)]
        assert not bad, "console errors:\n" + "\n".join(bad)


def _page(browser, url, *, geo=True, mobile=True, storage=None):
    ctx = browser.new_context(
        viewport={"width": 412, "height": 915} if mobile else {"width": 1366, "height": 860},
        device_scale_factor=2 if mobile else 1, has_touch=mobile, storage_state=storage,
        geolocation=KORAMANGALA if geo else None, permissions=["geolocation", "microphone"] if geo else ["microphone"])
    page = ctx.new_page()
    errs = Errors()
    page.on("console", lambda m: errs.append(f"{m.type}: {m.text}") if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(f"PAGEERROR: {e}"))
    page.goto(url)
    return ctx, page, errs


def _onboard(page: Page):
    page.click("#btnStart")
    # wake-word check can't hear anything headless: skip it, like a user would
    page.wait_for_selector("#btnSkip:visible, #btnGo:visible, #start[hidden]", state="attached", timeout=20000)
    if page.is_visible("#btnSkip"):
        page.click("#btnSkip")
    page.wait_for_selector("#start", state="hidden", timeout=10000)


def _shot(page, name):
    page.screenshot(path=str(OUT / f"{name}.png"))


# --------------------------------------------------------------------------- tests
def test_onboarding_and_idle(server, browser):
    ctx, page, errs = _page(browser, server)
    expect(page.locator("#startTitle")).to_have_text("Geo")
    _shot(page, "01_start")
    page.click("#btnStart")
    expect(page.locator("#ckLoc")).to_have_attribute("data-s", "ok", timeout=15000)
    expect(page.locator("#ckMic")).to_have_attribute("data-s", "ok", timeout=15000)
    _shot(page, "02_checks")
    if page.is_visible("#btnSkip"):
        page.click("#btnSkip")
    expect(page.locator("#start")).to_be_hidden(timeout=10000)
    expect(page.locator("#geoLine")).to_contain_text("Where are we headed", timeout=20000)  # Geo greets and asks
    expect(page.locator("#quick button")).to_have_count(8)  # home, work, petrol, food, companies, where, report, trips
    _shot(page, "03_idle")
    errs.check()
    ctx.close()


def test_location_blocked_shows_the_fix(server, browser):
    ctx, page, errs = _page(browser, server, geo=False)
    page.click("#btnStart")
    loc = page.locator("#ckLoc")
    expect(loc).to_have_attribute("data-s", "bad", timeout=15000)
    expect(loc).to_contain_text("lock icon")
    expect(page.locator("#btnRetry")).to_be_visible()
    expect(page.locator("#btnSkip")).to_have_text("Watch the demo instead")
    _shot(page, "04_location_blocked")
    page.click("#btnSkip")  # the way out still works
    expect(page.locator("#start")).to_be_hidden()
    expect(page.locator("body")).to_have_attribute("data-mode", "demo")
    ctx.close()


def test_search_preview_navigate_and_survive_reload(server, browser):
    ctx, page, errs = _page(browser, server)
    _onboard(page)
    page.click("#searchInput")
    page.fill("#searchInput", "Manyata Tech Park")
    first = page.locator("#results li[role=option]").first
    expect(first).to_contain_text("Manyata", timeout=15000)
    _shot(page, "05_search")
    first.click()
    expect(page.locator("#preview")).to_be_visible(timeout=20000)
    expect(page.locator("#pvRoutes li")).not_to_have_count(0)
    _shot(page, "06_preview")
    expect(page.locator("#preview")).to_be_hidden(timeout=12000)  # starts by itself
    expect(page.locator("#banner")).to_be_visible()
    expect(page.locator("#tEta")).not_to_have_text("-")

    # drive 600 m along the route: the banner's distance and the trip strip follow
    pts = page.evaluate("geo.S.route.points")
    before = page.evaluate("geo.S.nav.remaining_m")
    for p in pts[1:40]:
        ctx.set_geolocation({"latitude": p[0], "longitude": p[1], "accuracy": 6})
        page.wait_for_timeout(120)
    page.wait_for_function(f"geo.S.nav && geo.S.nav.remaining_m < {before}", timeout=15000)
    _shot(page, "07_navigating")

    # phone drops the connection / the page reloads: the trip comes back
    storage = ctx.storage_state()
    page.reload()
    page.click("#btnStart")  # already onboarded + permissions granted: straight in
    expect(page.locator("#start")).to_be_hidden(timeout=10000)
    expect(page.locator("#banner")).to_be_visible(timeout=15000)
    assert page.evaluate("geo.S.dest && geo.S.dest.name").startswith("Manyata")
    _shot(page, "08_after_reload")

    page.evaluate("geo.net.drop()")
    page.wait_for_function("geo.net.online", timeout=15000)
    expect(page.locator("#banner")).to_be_visible()

    page.click("#btnStop")
    expect(page.locator("#banner")).to_be_hidden(timeout=10000)
    errs.check()
    ctx.close()
    del storage


def test_offline_toast_when_server_unreachable(server, browser):
    ctx, page, errs = _page(browser, server)
    _onboard(page)
    page.route_web_socket("**/ws", lambda ws: ws.close())
    page.evaluate("geo.net.drop()")
    expect(page.locator(".toast")).to_contain_text("Can't reach Geo's server", timeout=10000)
    _shot(page, "09_offline")
    page.unroute_all()
    ctx.close()


def test_demo_ride_conversation(server, browser):
    ctx, page, errs = _page(browser, server)
    page.click("#btnDemo")
    expect(page.locator("#start")).to_be_hidden(timeout=10000)
    page.click(".speed[data-x='12']")
    expect(page.locator("#demoBar")).to_be_visible()
    # Road Watch: the demo camera is on the map, the speed chip shows the 40 km/h limit
    expect(page.locator(".rw-camera")).to_have_count(1, timeout=20000)
    expect(page.locator("#spLimit")).to_have_text("40", timeout=20000)
    stay = page.locator("#chips .chip", has_text="Stay on this route")
    expect(stay).to_be_visible(timeout=90000)
    _shot(page, "10_demo_jam")
    stay.click()
    # Jam Sense: in the red, Geo offers something to do; the quiz is first
    quiz = page.locator("#chips .chip", has_text="Quick quiz")
    expect(quiz).to_be_visible(timeout=60000)
    expect(page.locator("#chips .chip", has_text="Companies nearby")).to_be_visible()
    _shot(page, "11_demo_companion")
    quiz.click()
    expect(page.locator("#chips .chip", has_text="Central Silk Board")).to_be_visible(timeout=30000)
    _shot(page, "12_demo_quiz")
    page.locator("#chips .chip", has_text="Central Silk Board").click()
    expect(page.locator("#geoLine")).to_contain_text("Correct", timeout=30000)
    expect(page.locator("#chips .chip", has_text="Don't know")).to_be_visible(timeout=30000)
    expect(page.locator("#history li.geo")).not_to_have_count(0)
    page.evaluate("geo.setSnap('full')")
    page.wait_for_timeout(500)
    _shot(page, "13_history")
    page.evaluate("geo.setSnap('peek')")
    # fast-forward through the jam to the end: arrival shows the recap and opens the saved trip
    page.evaluate("geo.S.sim.jamX = 60")
    expect(page.locator("#placeCard")).to_be_visible(timeout=120000)
    expect(page.locator("#pcSub")).to_contain_text("stuck at Silk Board", timeout=20000)
    _shot(page, "14_demo_arrived")
    page.locator("#pcActions .chip", has_text="See trip").click()
    expect(page.locator("#trips")).to_be_visible()
    expect(page.locator(".tr-stats")).to_be_visible(timeout=10000)
    expect(page.locator("#trBody")).to_contain_text("vs usual")
    page.wait_for_timeout(1200)  # let the map fit the trip's path
    cam = page.evaluate("({z: geo.map.map.getZoom(), pitch: geo.map.map.getPitch()})")
    assert cam["pitch"] < 1 and cam["z"] < 15, f"the map should show the whole trip, got {cam}"
    _shot(page, "15_trip_detail")
    page.click("#trBack")
    expect(page.locator(".tr-item")).to_have_count(5, timeout=10000)  # this ride + 4 earlier commutes
    _shot(page, "16_trips")
    page.wait_for_timeout(500)
    page.click("#trClose")
    expect(page.locator("#trips")).to_be_hidden()
    errs.check()
    ctx.close()


def test_spoken_request_through_real_mic(server, pw):
    wav = _voice_fixture(server)
    if not wav:
        pytest.skip("Sarvam TTS unavailable: cannot make the voice fixture")
    b = _browser(pw, [f"--use-file-for-fake-audio-capture={wav}"])
    try:
        ctx, page, errs = _page(b, server)
        _onboard(page)
        page.wait_for_function("geo.S.features && geo.S.pos", timeout=15000)
        page.wait_for_function("document.body.dataset.geo !== 'speaking'", timeout=30000)
        page.click("#talk")
        expect(page.locator("#youLine")).to_contain_text("Koramangala", timeout=30000)
        expect(page.locator("#banner")).to_be_visible(timeout=25000)
        _shot(page, "17_voice")
        errs.check()
        ctx.close()
    finally:
        b.close()


def test_desktop_layout(server, browser):
    ctx, page, errs = _page(browser, server, mobile=False)
    _onboard(page)
    page.wait_for_timeout(1500)
    box = page.locator("#sheet").bounding_box()
    assert box["width"] <= 460 and box["x"] < 40  # floating panel on the left, map stays visible
    _shot(page, "18_desktop")
    errs.check()
    ctx.close()
