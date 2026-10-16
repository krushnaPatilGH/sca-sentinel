from fastapi import FastAPI 
from contextlib import asynccontextmanager

from app.core.config import settings
from app.db.base import Base
from app.db.session import engine
from app import models

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(
    title="SCA Sentinel",
    description="software supply-chain security analysis",
    version="0.1.0"
)

@app.get("/health")
def health_check():
    return {
        "status" : "ok",
        "service" : "sca-sentinel-api",
    }

@app.get("/api/v1/health")
def versioned_health_check():
    return {
        "status" : "ok",
        "api_version" : "v1",
    }