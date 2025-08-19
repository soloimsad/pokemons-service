from fastapi import FastAPI, Request, Response
import asyncio
import logging
import os
import time
import uuid
import random
from typing import Callable, Optional, List, Dict

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pythonjsonlogger import jsonlogger
from pydantic import BaseModel

SERVICE_NAME = os.getenv("SERVICE_NAME", "app-b")
ENV = os.getenv("ENV", "dev")
POLL_INTERVAL = int(os.getenv("POLL_INTERVAL", "5"))
SERVICE_A_URL = os.getenv("SERVICE_A_URL", "http://app-a:8000")

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)
handler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter(fmt="%(asctime)s %(levelname)s %(name)s %(message)s")
handler.setFormatter(formatter)
root_logger.handlers = [handler]

app = FastAPI(title=f"{SERVICE_NAME}")


class BattleRequest(BaseModel):
    pokemon: str
    trainer: Optional[str] = None


async def poll_pending_loop():
    logging.info("poller started", extra={"service": SERVICE_NAME})
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            try:
                resp = await client.get(f"{SERVICE_A_URL}/pending")
                if resp.status_code == 200:
                    data = resp.json()
                    pending = data.get("pending", [])
                    for enc in pending:
                        pokemon = enc.get("pokemon")
                        trainer = enc.get("trainer")
                        result = await do_battle(pokemon, trainer)
                        logging.info("resolved_pending", extra={"service": SERVICE_NAME, "pokemon": pokemon, "trainer": trainer, "result": result})
            except Exception as e:
                logging.error("poll failed", extra={"service": SERVICE_NAME, "error": str(e)})
            await asyncio.sleep(POLL_INTERVAL)


@app.on_event("startup")
async def start_poll():
    asyncio.create_task(poll_pending_loop())


@app.middleware("http")
async def request_logger(request: Request, call_next: Callable):
    rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    start = time.perf_counter()
    try:
        response: Response = await call_next(request)
        status = response.status_code
        return response
    finally:
        dur_ms = round((time.perf_counter() - start) * 1000, 2)
        logging.info(
            "request",
            extra={
                "service": SERVICE_NAME,
                "env": ENV,
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status_code": status if "status" in locals() else 500,
                "duration_ms": dur_ms,
                "level": "INFO",
            },
        )


@app.get("/health")
def health():
    logging.info("healthcheck", extra={"service": SERVICE_NAME, "level": "INFO"})
    return {"status": "ok", "service": SERVICE_NAME, "env": ENV}


@app.get("/ping")
def ping():
    logging.info("ping", extra={"service": SERVICE_NAME, "level": "INFO"})
    return {"message": "pong", "service": SERVICE_NAME}


async def do_battle(pokemon: str, trainer: str | None = None):
    trainer = trainer or "unknown"
    strength = {
        "Pikachu": 0.4,
        "Charmander": 0.5,
        "Bulbasaur": 0.45,
        "Squirtle": 0.45,
        "Pidgey": 0.2,
        "Rattata": 0.15,
        "Eevee": 0.35,
        "Gastly": 0.3,
        "Magikarp": 0.05,
        "Onix": 0.6,
    }
    base = strength.get(pokemon, 0.3)
    roll = random.random()
    defeated = roll < base
    if defeated:
        moves = ["tackle", "super effective hit"]
        msg = f"{trainer} defeated {pokemon}"
    else:
        moves = ["counter attack", "escape"]
        msg = f"{trainer} failed to defeat {pokemon}"
    return {"pokemon": pokemon, "trainer": trainer, "defeated": defeated, "moves": moves, "message": msg}


@app.post("/battle")
async def battle(payload: BattleRequest):
    result = await do_battle(payload.pokemon, payload.trainer)
    logging.info("battle_result", extra={"service": SERVICE_NAME, "pokemon": payload.pokemon, "trainer": payload.trainer, "defeated": result.get("defeated")})
    return JSONResponse(result)


@app.get("/demo")
def demo():
    logging.info("demo info", extra={"service": SERVICE_NAME, "level": "INFO"})
    logging.warning("demo warn", extra={"service": SERVICE_NAME, "level": "WARNING"})
    logging.error("demo error", extra={"service": SERVICE_NAME, "level": "ERROR"})
    return JSONResponse({"ok": True, "emitted": ["info", "warning", "error"]})
