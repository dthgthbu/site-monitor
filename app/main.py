from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from app.core.database import Base, engine
from app.sites import models
from app.sites.router import router as sites_router


WEB_DIR = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Site Monitor",
    description="Website availability monitoring service",
    version="0.3.0",
    lifespan=lifespan,
)


app.include_router(sites_router)


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/health")
async def health_check():
    return {"status": "ok"}
