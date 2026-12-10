"""HTTP layer: GET /health and POST /decide. Run with ONE worker (state is in memory)."""
from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import compiler
from .engine import Engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("nightwatch")
engine = Engine()


async def _keepalive(url: str, every: float) -> None:
    """Ping our own public /health so a free host that sleeps when idle stays awake."""
    async with httpx.AsyncClient(timeout=20.0) as client:
        while True:
            await asyncio.sleep(every)
            try:
                await client.get(url.rstrip("/") + "/health")
            except Exception as e:  # never let keep-alive affect the service
                log.warning("keep-alive ping failed: %s", e)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    log.info("Night Watch up; model=%s fallback=%s effort=%s keys=%d gemini_key=%s", compiler.MODEL,
             compiler.FALLBACK_MODELS, compiler.REASONING_EFFORT, len(compiler._api_keys()),
             bool(compiler._gemini_key()))
    url = os.getenv("KEEPALIVE_URL") or os.getenv("RENDER_EXTERNAL_URL")
    task = None
    if url and os.getenv("KEEPALIVE", "1") != "0":
        every = float(os.getenv("KEEPALIVE_INTERVAL_S", "300"))
        task = asyncio.create_task(_keepalive(url, every))
        log.info("keep-alive pinging %s/health every %.0fs", url, every)
    yield
    if task:
        task.cancel()
    await compiler.aclose()


app = FastAPI(title="Night Watch", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/")
async def root():
    return {"status": "ok"}


@app.post("/decide")
async def decide(request: Request):
    arrival = asyncio.get_running_loop().time()
    try:
        raw = await request.body()
        status, body = await engine.handle(raw, arrival)
    except Exception:
        log.exception("unhandled error in /decide")
        status, body = 500, {"error": "INTERNAL_ERROR"}
    return JSONResponse(body, status_code=status)
