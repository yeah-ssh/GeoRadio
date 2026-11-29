"""GeoRadio backend: one WebSocket per drive, a traffic-tile proxy, search, and the static web client.

Run:  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import json
import logging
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
    import time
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


@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()

    async def send(msg: dict):
        await websocket.send_text(json.dumps(msg, ensure_ascii=False))

    session = Session(svc, send)
    try:
        while True:
            raw = await websocket.receive_text()
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue
            try:
                await session.handle(msg)
            except Exception:
                log.exception("error handling %s", msg.get("type"))
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        await session.close()


@app.get("/")
async def index():
    return FileResponse(config.WEB / "index.html", headers={"Cache-Control": "no-cache"})


app.mount("/", StaticFiles(directory=config.WEB), name="web")
