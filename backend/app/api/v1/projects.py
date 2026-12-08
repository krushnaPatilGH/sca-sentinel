from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.project import Project
from app.models.scan import Scan
from app.schemas.project import ProjectCreate, ProjectRead
from app.schemas.scan import ScanRead
from app.services import access

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.post(
    "",
    response_model=ProjectRead,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
):
    access.project_query(db)
    user = db.info.get('user')
    project = Project(
        owner_id=user.id if user else None,
        name=payload.name.strip(),
        repository=payload.repository,
    )

    if not project.name:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Project name cannot be blank.",
        )

    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("", response_model=list[ProjectRead])
def list_projects(db: Session = Depends(get_db)):
    return db.scalars(access.project_query(db).order_by(Project.id.desc())).all()


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: int,
    db: Session = Depends(get_db),
):
    project = access.get_project(db, project_id)

    return project


@router.post(
    "/{project_id}/scans",
    response_model=ScanRead,
    status_code=status.HTTP_201_CREATED,
)
def create_scan(
    project_id: int,
    db: Session = Depends(get_db),
):
    project = access.get_project(db, project_id)

    scan = Scan(project_id=project.id, status="pending")
    db.add(scan)
    db.commit()
    db.refresh(scan)
    return scan


@router.get("/{project_id}/scans", response_model=list[ScanRead])
def list_project_scans(
    project_id: int,
    db: Session = Depends(get_db),
):
    project = access.get_project(db, project_id)

    return (
        db.query(Scan)
        .filter(Scan.project_id == project_id)
        .order_by(Scan.id.desc())
        .all()
    )
