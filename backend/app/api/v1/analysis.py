import io

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.analysis import Analysis
from app.models.scan import Scan
from app.scanner.source import MAX_UPLOAD, github_coordinates
from app.schemas.scan import ScanRead
from app.services import access
from app.services.exports import markdown, pdf
from app.services.results import load_report

router = APIRouter(tags=["Repository analysis"])


@router.post("/projects/{project_id}/analyses", response_model=ScanRead, status_code=202)
async def submit_analysis(
    project_id: int, request: Request, source: str = Query(pattern="^(github|zip|folder)$"),
    db: Session = Depends(get_db),
):
    access.get_project(db, project_id)
    data = io.BytesIO()
    limit = 400 if source == "github" else MAX_UPLOAD
    async for chunk in request.stream():
        if data.tell() + len(chunk) > limit:
            raise HTTPException(413, "The repository upload exceeds the size limit.")
        data.write(chunk)
    payload = data.getvalue()
    if source == "github":
        try:
            github_coordinates(payload.decode())
        except ValueError as exc:
            raise HTTPException(422, "Enter a valid public GitHub repository URL.") from exc
    elif not payload.startswith(b"PK"):
        raise HTTPException(422, "Choose a ZIP archive or a local repository folder.")
    scan = Scan(project_id=project_id, status="pending")
    db.add(scan)
    db.flush()
    db.add(Analysis(scan_id=scan.id, source=source, payload=payload))
    db.commit()
    db.refresh(scan)
    return scan


@router.get("/scans/{scan_id}/analysis")
def read_analysis(scan_id: int, db: Session = Depends(get_db)):
    scan = access.get_scan(db, scan_id)
    analysis = db.get(Analysis, scan_id)
    if analysis is None:
        raise HTTPException(404, "This record has no repository analysis.")
    return {"status": scan.status, "source": analysis.source, "failure": analysis.failure, "report": load_report(db, analysis)}


@router.get("/scans/{scan_id}/report/{format}")
def download_report(scan_id: int, format: str, db: Session = Depends(get_db)):
    scan = access.get_scan(db, scan_id)
    analysis = db.get(Analysis, scan_id)
    if analysis is None or analysis.report is None:
        raise HTTPException(404, "No report is available for this scan.")
    project = access.get_project(db, scan.project_id)
    report = load_report(db, analysis)
    suffix = {"json": "json", "markdown": "md", "pdf": "pdf"}.get(format)
    if not suffix:
        raise HTTPException(404, "Unknown report format.")
    headers = {"Content-Disposition": f'attachment; filename="sentinel-{scan_id}.{suffix}"'}
    if format == "json":
        return JSONResponse({"scan": scan_id, "project": project.name, **report}, headers=headers)
    if format == "markdown":
        return Response(markdown(project.name, report), media_type="text/markdown", headers=headers)
    return Response(pdf(project.name, report), media_type="application/pdf", headers=headers)
