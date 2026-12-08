from fastapi import APIRouter

from app.api.v1 import analysis, auth, projects, scans

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(projects.router)
api_router.include_router(scans.router)
api_router.include_router(auth.router)
api_router.include_router(analysis.router)
