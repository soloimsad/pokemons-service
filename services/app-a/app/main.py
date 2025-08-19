import asyncio
import logging
import os
import time
import uuid
import random
from typing import Callable, List, Dict

import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from pythonjsonlogger import jsonlogger

SERVICE_NAME = os.getenv("SERVICE_NAME", "app-a")
ENV = os.getenv("ENV", "dev")
SERVICE_B_URL = os.getenv("SERVICE_B_URL", "http://app-b:8000")
ENCOUNTER_INTERVAL = int(os.getenv("ENCOUNTER_INTERVAL", "10"))

root_logger = logging.getLogger()
root_logger.setLevel(logging.INFO)

handler = logging.StreamHandler()
formatter = jsonlogger.JsonFormatter(
    fmt="%(asctime)s %(levelname)s %(name)s %(message)s"
)
handler.setFormatter(formatter)
root_logger.handlers = [handler]
app = FastAPI(title=f"{SERVICE_NAME}")
PENDING: List[Dict] = []
PENDING_LOCK = asyncio.Lock()

POKEMONS = [
    "Pikachu",
    "Charmander",
    "Bulbasaur",
    "Squirtle",
    "Pidgey",
    "Rattata",
    "Eevee",
    "Gastly",
    "Magikarp",
    "Onix",
    "Caterpie",
    "Metapod",
    "Butterfree",
    "Weedle",
    "Kakuna",
    "Beedrill",
    "Spearow",
    "Fearow",
    "Jigglypuff",
    "Meowth",
    "Psyduck",
    "Mankey",
    "Growlithe",
    "Poliwag",
    "Abra",
    "Machop",
    "Geodude",
    "Ponyta",
    "Slowpoke",
    "Magnemite",
    "Doduo",
    "Seel",
    "Grimer",
    "Shellder",
    "Krabby",
    "Voltorb",
    "Cubone",
    "Hitmonlee",
    "Hitmonchan",
    "Lickitung",
    "Koffing",
    "Rhyhorn",
    "Chansey",
    "Tangela",
    "Kangaskhan",
    "Horsea",
    "Staryu",
    "Scyther",
    "Jynx",
    "Electabuzz",
    "Magmar",
    "Pinsir",
    "Tauros",
    "Lapras",
    "Ditto",
    "Snorlax",
    "Articuno",
    "Zapdos",
    "Moltres",
    "Dratini",
    "Dragonair",
    "Dragonite",
    "Mewtwo",
    "Mew",
]



async def encounter_generator():
    logging.info("encounter_generator started", extra={"service": SERVICE_NAME})
    while True:
        try:
            pokemon = random.choice(POKEMONS)
            trainer = "autobot"
            encounter = {"pokemon": pokemon, "trainer": trainer, "ts": time.time()}
            async with PENDING_LOCK:
                PENDING.append(encounter)
            logging.info("encounter", extra={"service": SERVICE_NAME, "event": "encountered", "encounter_pokemon": pokemon, "encounter_trainer": trainer})
        except Exception as e:
            logging.exception("encounter generator failed", extra={"service": SERVICE_NAME, "error": str(e)})
        await asyncio.sleep(ENCOUNTER_INTERVAL)


@app.on_event("startup")
async def start_background_tasks():
    asyncio.create_task(encounter_generator())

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

@app.post("/encounter")
async def encounter(trainer: str = "ash"):
    pokemon = random.choice(POKEMONS)
    logging.info("encounter", extra={"service": SERVICE_NAME, "pokemon": pokemon, "trainer": trainer})
    async with httpx.AsyncClient(timeout=5.0) as client:
        try:
            resp = await client.post(f"{SERVICE_B_URL}/battle", json={"pokemon": pokemon, "trainer": trainer})
            resp.raise_for_status()
            result = resp.json()
        except Exception as e:
            logging.error("failed to contact service-b", extra={"service": SERVICE_NAME, "error": str(e)})
            return JSONResponse({"encountered": pokemon, "error": "could not determine battle result", "service_b_url": SERVICE_B_URL}, status_code=502)
    return JSONResponse({"encountered": pokemon, "battle_result": result})


@app.get("/pending")
async def get_pending():
    async with PENDING_LOCK:
        items = list(PENDING)
        PENDING.clear()
    return JSONResponse({"pending": items})


@app.get("/demo")
def demo():
    logging.info("demo info", extra={"service": SERVICE_NAME, "level": "INFO"})
    logging.warning("demo warn", extra={"service": SERVICE_NAME, "level": "WARNING"})
    logging.error("demo error", extra={"service": SERVICE_NAME, "level": "ERROR"})
    return JSONResponse({"ok": True, "emitted": ["info", "warning", "error"]})
