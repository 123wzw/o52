import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import api, ws, melt_curve
from app.services.elasticsearch import es_service
from app.services.ws_manager import manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s backend...", settings.app_name)
    await es_service.connect()
    yield
    logger.info("Shutting down %s...", settings.app_name)
    await es_service.close()


app = FastAPI(
    title=settings.app_name,
    description="Clipboard sync backend with real-time WebSocket and Elasticsearch",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(ws.router)
app.include_router(api.router)
app.include_router(melt_curve.router)


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "online_users": len(manager.get_all_online_users()),
    }
