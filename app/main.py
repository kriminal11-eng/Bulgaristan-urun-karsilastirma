"""Web uygulaması (FastAPI). Çalıştırmak için: python run.py"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .engine import Engine
from .storage import Storage

STATIC = Path(__file__).parent / "static"
engine: Engine


@asynccontextmanager
async def lifespan(_app: FastAPI):
    global engine
    engine = Engine(Storage())
    yield
    await engine.close()


app = FastAPI(title="Bulgaristan Fiyat Karşılaştırma", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/stores")
async def stores():
    return engine.stores()


@app.get("/api/search")
async def search(q: str = Query(..., min_length=2), refresh: bool = False,
                 stores: Optional[str] = None):
    ids = [s for s in (stores or "").split(",") if s] or None
    return await engine.search(q, refresh=refresh, stores=ids)


@app.get("/api/library")
async def library(q: str = Query(..., min_length=2)):
    return engine.library(q)


@app.get("/api/history")
async def history(store: str, url: str, name: str):
    return engine.storage.history(store, url, name)


@app.post("/api/cache/clear")
async def clear_cache():
    engine.storage.clear_cache()
    return {"ok": True}
