import asyncio
import os
import time
import uuid
from contextlib import asynccontextmanager

import asyncpg
import httpx
import redis.asyncio as redis
from fastapi import FastAPI, Request

DATABASE_URL = os.getenv("DATABASE_URL")
REDIS_URL = os.getenv("REDIS_URL")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: create shared async connection pools
    app.state.db_pool = await asyncpg.create_pool(DATABASE_URL, min_size=2, max_size=10)
    app.state.redis = redis.from_url(REDIS_URL, decode_responses=True)
    app.state.http = httpx.AsyncClient(timeout=5.0)
    yield
    # Shutdown: release connections cleanly
    await app.state.http.aclose()
    await app.state.redis.aclose()
    await app.state.db_pool.close()


app = FastAPI(title="Backend 30-Concepts Lab", lifespan=lifespan)


# Middleware: observe every HTTP request lifecycle + latency in real time
@app.middleware("http")
async def add_observability_headers(request: Request, call_next):
    request_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()

    response = await call_next(request)

    elapsed_ms = (time.perf_counter() - start) * 1000
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
    return response


@app.get("/health")
async def health_check():
    async with app.state.db_pool.acquire() as conn:
        db_ok = await conn.fetchval("SELECT 1")
    redis_ok = await app.state.redis.ping()
    return {
        "status": "healthy",
        "postgres": db_ok == 1,
        "redis": redis_ok,
    }


# Built-in fake "Paid External API" (simulates slow latency & rupee cost)
@app.get("/mock-paid-api")
async def mock_paid_api(prompt: str = "hello"):
    await asyncio.sleep(0.4)  # Simulates 400ms upstream latency
    return {
        "provider": "MockPaidAI",
        "prompt": prompt,
        "answer": f"Simulated paid response for: {prompt}",
        "billed_inr": 2.50,
    }


# Mini Proxy Skeleton (You'll upgrade this with Auth, Rate Limiting, Caching & Circuit Breakers!)
@app.get("/proxy")
async def proxy_request(prompt: str = "hello"):
    resp = await app.state.http.get(
        "http://127.0.0.1:8000/mock-paid-api",
        params={"prompt": prompt},
    )
    return {"via": "MyProxyLab", "upstream": resp.json()}