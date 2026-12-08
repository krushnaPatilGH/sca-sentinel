from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import settings
from app.models.project import Project
from app.models.scan import Scan


def project_query(db):
    user = db.info.get("user")
    if settings.require_auth and user is None:
        raise HTTPException(401, "Sign in to continue.")
    return select(Project).where(Project.owner_id == (user.id if user else None))


def get_project(db, project_id):
    project = db.scalar(project_query(db).where(Project.id == project_id))
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


def get_scan(db, scan_id):
    allowed_projects = project_query(db).with_only_columns(Project.id)
    scan = db.scalar(select(Scan).where(Scan.id == scan_id, Scan.project_id.in_(allowed_projects)))
    if scan is None:
        raise HTTPException(404, "Scan not found.")
    return scan
