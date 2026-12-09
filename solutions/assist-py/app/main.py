from contextlib import asynccontextmanager
from datetime import datetime, timezone
import os
import json
import socket

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
import httpx
import psycopg
import redis.asyncio as redis

DATABASE_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL")
CACHE_TTL = int(os.getenv("CACHE_TTL", "120"))
redis_client = redis.from_url(REDIS_URL, decode_responses=True) if REDIS_URL else None

# In Kubernetes gethostname() returns the Pod name, so the field also proves that
# the request reached a Pod and not the Docker container of the previous lab.
HOSTNAME = socket.gethostname()


def connect_db():
    return psycopg.connect(DATABASE_URL, connect_timeout=3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if DATABASE_URL:
        with connect_db() as connection:
            # Serialize schema initialization if several workers start together.
            connection.execute("SELECT pg_advisory_xact_lock(467857)")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS notes (
                    id bigint GENERATED ALWAYS AS IDENTITY (MINVALUE 0 START WITH 0) PRIMARY KEY,
                    body text NOT NULL
                )
            """)
    yield
    if redis_client:
        await redis_client.aclose()


app = FastAPI(title="Personal Assistant", lifespan=lifespan)

OWNER = os.getenv("APP_OWNER", "anonymous")
SECRET_KEY = os.getenv("APP_SECRET", "default_secret")


class Note(BaseModel):
    text: str


notes: list[str] = []


def check_database() -> None:
    """Raise psycopg.Error when the database is not usable."""
    with connect_db() as connection:
        connection.execute("SELECT 1 FROM notes LIMIT 1")


@app.get("/")
async def root():
    return {
        "message": f"👋 Привет, {OWNER}! ЛР6: обновлённая версия.",
        "service": "personal-assistant",
        "version": "1.1",
        "hostname": HOSTNAME,
        "server_time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "endpoints": ["/me", "/notes", "/weather/{city}", "/cache/stats", "/secret/{key}"],
    }


@app.get("/health")
async def health():
    database = "not_configured"
    if DATABASE_URL:
        try:
            await run_in_threadpool(check_database)
        except psycopg.Error as error:
            raise HTTPException(status_code=503, detail="Database unavailable") from error
        database = "connected"

    redis_available = False
    if redis_client is not None:
        try:
            redis_available = bool(await redis_client.ping())
        except redis.RedisError:
            redis_available = False

    return {
        "status": "healthy",
        "owner": OWNER,
        "hostname": HOSTNAME,
        "database": database,
        "redis": redis_available,
        "cache_ttl": CACHE_TTL,
    }


@app.get("/me")
async def me():
    return {
        "owner": OWNER,
        "secret_prefix": SECRET_KEY[:6]
        if SECRET_KEY != "default_secret"
        else "NOT_SET",
    }


@app.get("/secret/{key}")
async def secret(key: str):
    """Secret endpoint - checking environment variables"""
    if key == SECRET_KEY:
        return {
            "flag": f"LAB2_SUCCESS_{OWNER.upper()}",
            "message": "The secret key is correct!",
        }
    return {
        "error": "The secret key is incorrect",
        "hint": "Check the APP_SECRET environment variable",
    }


WEATHER_CODES: dict[int, str] = {
    0: "☀️ Ясно", 1: "🌤 Малооблачно", 2: "⛅ Переменная облачность",
    3: "☁️ Пасмурно", 45: "🌫 Туман", 48: "🌫 Изморозь",
    51: "🌦 Лёгкая морось", 53: "🌦 Морось", 55: "🌧 Сильная морось",
    61: "🌧 Небольшой дождь", 63: "🌧 Дождь", 65: "🌧 Сильный дождь",
    71: "🌨 Небольшой снег", 73: "🌨 Снег", 75: "❄️ Сильный снег",
    80: "🌦 Ливень", 81: "🌧 Сильный ливень", 82: "⛈ Штормовой ливень",
    95: "⛈ Гроза", 96: "⛈ Гроза с градом", 99: "⛈ Сильная гроза с градом",
}


@app.get("/weather/{city}")
async def weather(city: str):
    cache_key = f"weather:{OWNER}:{city.lower()}"
    if redis_client:
        try:
            cached = await redis_client.get(cache_key)
            if cached:
                result = json.loads(cached)
                result["source"] = "cache"
                return result
        except redis.RedisError as error:
            raise HTTPException(status_code=503, detail="Cache unavailable") from error
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            geo_resp = await client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": city, "count": 1, "language": "ru"},
            )
            geo_data = geo_resp.json()

            if not geo_data.get("results"):
                return {"error": f"City «{city}» not found"}

            location = geo_data["results"][0]
            lat = location["latitude"]
            lon = location["longitude"]
            city_name = location.get("name", city)
            country = location.get("country", "")

            weather_resp = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code",
                },
            )
            weather_data = weather_resp.json()["current"]

            code = weather_data.get("weather_code", -1)

            result = {
                "city": city_name,
                "country": country,
                "coordinates": {"lat": lat, "lon": lon},
                "temperature_c": weather_data["temperature_2m"],
                "humidity_pct": weather_data["relative_humidity_2m"],
                "wind_km_h": weather_data["wind_speed_10m"],
                "condition": WEATHER_CODES.get(code, f"Code {code}"),
                "source": "api",
            }
            if redis_client:
                try:
                    await redis_client.setex(cache_key, CACHE_TTL, json.dumps(result))
                except redis.RedisError as error:
                    raise HTTPException(status_code=503, detail="Cache unavailable") from error
            return result
    except HTTPException:
        raise
    except Exception as e:
        return {"error": f"Failed to get weather: {type(e).__name__}: {e}"}


@app.get("/cache/stats")
async def cache_stats():
    if redis_client is None:
        raise HTTPException(status_code=503, detail="Cache is not configured")
    try:
        keys = [key async for key in redis_client.scan_iter(match=f"weather:{OWNER}:*")]
    except redis.RedisError as error:
        raise HTTPException(status_code=503, detail="Cache unavailable") from error
    return {
        "owner": OWNER,
        "ttl_seconds": CACHE_TTL,
        "cached_count": len(keys),
        "cached_cities": sorted(key.rsplit(":", 1)[-1] for key in keys),
    }


@app.post("/notes")
def create_note(note: Note):
    if not DATABASE_URL:
        notes.append(note.text)
        return {"status": "saved", "note_id": len(notes) - 1, "total": len(notes)}
    try:
        with connect_db() as connection:
            note_id, = connection.execute(
                "INSERT INTO notes (body) VALUES (%s) RETURNING id", (note.text,)
            ).fetchone()
            total, = connection.execute("SELECT count(*) FROM notes").fetchone()
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"status": "saved", "note_id": note_id, "total": total}


@app.get("/notes")
def list_notes():
    if not DATABASE_URL:
        return {"notes": notes, "count": len(notes)}
    try:
        with connect_db() as connection:
            stored_notes = [
                body for (body,) in connection.execute("SELECT body FROM notes ORDER BY id")
            ]
    except psycopg.Error as error:
        raise HTTPException(status_code=503, detail="Database unavailable") from error
    return {"notes": stored_notes, "count": len(stored_notes)}

