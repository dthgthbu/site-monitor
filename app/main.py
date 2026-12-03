from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.database import Base, engine
from app.sites import models
from app.sites.router import router as sites_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Site Monitor",
    description="Website availability monitoring service",
    version="0.2.0",
    lifespan=lifespan,
)


app.include_router(sites_router)


@app.get("/health")
async def health_check():
    return {"status": "ok"}
