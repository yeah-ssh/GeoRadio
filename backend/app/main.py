"""GeoRadio backend: one WebSocket per ride + static web client.

Run:  cd backend && .venv/bin/uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import config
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
