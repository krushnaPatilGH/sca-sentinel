from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from app.api.v1.router import api_router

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

app.include_router(api_router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "static" / "index.html")
