"""GeoRadio backend: one WebSocket per drive, a traffic-tile proxy, search, and the static web client.

Run:  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from contextlib import asynccontextmanager

from collections import OrderedDict

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from . import config
from .search import find_destination
from .session import Services, Session

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("georadio")
svc: Services | None = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global svc
    svc = Services.create()
    log.info("GeoRadio up. features=%s", config.features())
    yield
    await svc.client.aclose()


app = FastAPI(title="GeoRadio", lifespan=lifespan)


@app.get("/api/health")
async def health():
    return {"ok": True, "features": config.features()}


_tiles: "OrderedDict[tuple, tuple[float, bytes]]" = OrderedDict()


@app.get("/api/traffic-tile/{z}/{x}/{y}.png")
async def traffic_tile(z: int, x: int, y: int):
    """TomTom live traffic-flow tiles, proxied so the API key never reaches the browser."""
    if not config.TOMTOM_API_KEY or not (0 <= z <= 22):
        raise HTTPException(404)
    key = (z, x, y)
    hit = _tiles.get(key)
    if hit and time.time() - hit[0] < 120:
        return Response(hit[1], media_type="image/png", headers={"Cache-Control": "max-age=120"})
    r = await svc.client.get(f"https://api.tomtom.com/traffic/map/4/tile/flow/relative0/{z}/{x}/{y}.png",
                             params={"key": config.TOMTOM_API_KEY, "tileSize": 256}, timeout=8)
    if r.status_code != 200:
        raise HTTPException(r.status_code)
    _tiles[key] = (time.time(), r.content)
    while len(_tiles) > 3000:
        _tiles.popitem(last=False)
    return Response(r.content, media_type="image/png", headers={"Cache-Control": "max-age=120"})


@app.get("/api/search")
async def search(q: str, lat: float | None = None, lng: float | None = None):
    near = (lat, lng) if lat is not None and lng is not None else None
    return {"results": await find_destination(svc.client, svc.geocoder, q, near, limit=5)}


@app.get("/api/reverse")
async def reverse(lat: float, lng: float):
    loc = await svc.geocoder.reverse((lat, lng))
    return {"name": loc.get("road") or loc.get("locality") or "Pinned place", "area": loc.get("locality") or ""}


def _trip_card(tr: dict) -> dict:
    keep = ("id", "mode", "started", "ended", "origin_name", "dest_name", "dest_lat", "dest_lng", "arrived", "km",
            "minutes", "jam_minutes", "worst_jam", "recap_text", "recap")
    return {k: tr.get(k) for k in keep}


@app.get("/api/trips")
async def trips(user: str, mode: str | None = None, limit: int = 30):
    """The Trips screen: past drives, newest first (only ever the asking user's own)."""
    rows = svc.journal.trips(user[:64], mode if mode in ("drive", "demo") else None, min(max(limit, 1), 100))
    return {"trips": [_trip_card(r) for r in rows]}


@app.get("/api/trips/{trip_id}")
async def trip(trip_id: int, user: str):
    tr = svc.journal.trip(user[:64], trip_id)
    if not tr:
        raise HTTPException(404)
    return {**_trip_card(tr), "path": tr["path"], "events": tr["events"]}


@app.delete("/api/trips/{trip_id}")
async def delete_trip(trip_id: int, user: str):
    if not svc.journal.delete(user[:64], trip_id):
        raise HTTPException(404)
    return {"ok": True}


SESSIONS: dict[str, Session] = {}
RESUME_S = 180  # a dropped phone can reconnect within 3 minutes and keep its route + conversation


async def _reap(user: str, session: Session) -> None:
    await asyncio.sleep(RESUME_S + 1)
    if session.detached and time.time() - session.detached_at >= RESUME_S and SESSIONS.get(user) is session:
        SESSIONS.pop(user, None)
        await session.close()


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()

    async def send(msg: dict):
        await websocket.send_text(json.dumps(msg, ensure_ascii=False))

    session: Session | None = None
    user = ""
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if msg.get("type") == "ping":
                await send({"type": "pong", "t": msg.get("t")})
                continue
            if session is None:
                user = str(msg.get("user_id") or "")[:64] if msg.get("type") == "hello" else ""
                old = SESSIONS.get(user) if user else None
                if old is not None:
                    old.attach(send)
                    session = old
                    log.info("session resumed for %s", user[:8])
                else:
                    session = Session(svc, send)
                    if user:
                        prev = SESSIONS.pop(user, None)
                        if prev:
                            await prev.close()
                        SESSIONS[user] = session
            try:
                await session.handle(msg)
            except Exception:
                log.exception("error handling %s", msg.get("type"))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        if session is not None:
            session.detach(send)
            if user and SESSIONS.get(user) is session:
                asyncio.create_task(_reap(user, session))
            else:
                await session.close()


@app.get("/")
async def index():
    return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=config.WEB), name="web")
