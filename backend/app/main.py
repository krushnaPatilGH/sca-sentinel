from contextlib import asynccontextmanager
from threading import Event, Thread

from fastapi import FastAPI

from app.api.v1.router import api_router
from app.core.config import settings
from app.services.worker import serve


@asynccontextmanager
async def lifespan(app):
    stop = Event()
    worker = None
    if settings.embedded_worker:
        worker = Thread(target=serve, args=(stop,), daemon=True)
        worker.start()
    try:
        yield
    finally:
        stop.set()
        if worker:
            worker.join(timeout=2)


app = FastAPI(
    title="SCA Sentinel",
    description="Software supply-chain security analysis",
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "sca-sentinel-api"}


@app.get("/api/v1/health")
def versioned_health_check():
    return {"status": "ok", "api_version": "v1"}


app.include_router(api_router)
