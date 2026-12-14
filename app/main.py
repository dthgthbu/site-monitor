
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import text

from app.core.database import Base, engine
from app.core.redis import get_redis
from app.sites import models
from app.users import models as user_models
from app.sites.router import router as sites_router
from app.users.router import router as auth_router

LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)

WEB_DIR = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Site Monitor API")

    Base.metadata.create_all(bind=engine)

    yield

    logger.info("Stopping Site Monitor API")
    engine.dispose()


app = FastAPI(
    title="Site Monitor",
    description="Website availability monitoring service",
    version="0.4.0",
    lifespan=lifespan,
)

app.include_router(sites_router)
app.include_router(auth_router)

@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/health/ready")
async def readiness_check():
    checks = {}

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["postgres"] = "ok"
    except Exception:
        logger.exception("PostgreSQL health check failed")
        checks["postgres"] = "error"

    try:
        get_redis().ping()
        checks["redis"] = "ok"
    except Exception:
        logger.exception("Redis health check failed")
        checks["redis"] = "error"

    if any(value != "ok" for value in checks.values()):
        raise HTTPException(
            status_code=503,
            detail={"status": "not_ready", "checks": checks},
        )

    return {"status": "ready", "checks": checks}
