import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import get_settings
from routers import attacks, classify, radar, trends, websocket
from services.scheduler import start_scheduler, stop_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(__name__)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http_client = httpx.AsyncClient(timeout=15.0)
    await start_scheduler(app.state.http_client)
    yield
    await stop_scheduler()
    await app.state.http_client.aclose()


app = FastAPI(
    title="Live DDoS Attack Map API",
    version="1.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

app.include_router(attacks.router, prefix="/api/attacks", tags=["Attacks"])
app.include_router(trends.router, prefix="/api/trends", tags=["Trends"])
app.include_router(radar.router, prefix="/api/radar", tags=["Radar"])
app.include_router(classify.router, prefix="/api/classify", tags=["Classification"])
app.include_router(websocket.router, tags=["WebSocket"])


@app.get("/")
async def root():
    return {"status": "DDoS Map API running"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "mode": "demo" if settings.USE_MOCK_DATA else "live",
        "radar_configured": bool(settings.CLOUDFLARE_API_TOKEN),
    }
