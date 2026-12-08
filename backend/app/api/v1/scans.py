from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.analysis import Analysis
from app.services import access
from app.schemas.scan import ScanRead, ScanStatus, ScanStatusUpdate

router = APIRouter(prefix="/scans", tags=["Scans"])

ALLOWED_TRANSITIONS = {
    ScanStatus.PENDING.value: {
        ScanStatus.RUNNING.value,
        ScanStatus.FAILED.value,
    },
    ScanStatus.RUNNING.value: {
        ScanStatus.COMPLETED.value,
        ScanStatus.FAILED.value,
    },
    ScanStatus.COMPLETED.value: set(),
    ScanStatus.FAILED.value: set(),
}


@router.get("/{scan_id}", response_model=ScanRead)
def get_scan(
    scan_id: int,
    db: Session = Depends(get_db),
):
    scan = access.get_scan(db, scan_id)

    return scan


@router.patch("/{scan_id}/status", response_model=ScanRead)
def update_scan_status(
    scan_id: int,
    payload: ScanStatusUpdate,
    db: Session = Depends(get_db),
):
    scan = access.get_scan(db, scan_id)

    if db.get(Analysis, scan_id) is not None:
        raise HTTPException(409, 'Repository analysis status is managed by the worker.')

    new_status = payload.status.value
    current_status = scan.status

    if new_status == current_status:
        return scan

    if new_status not in ALLOWED_TRANSITIONS.get(current_status, set()):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Invalid scan status transition: "
                f"{current_status} -> {new_status}"
            ),
        )

    now = datetime.now(timezone.utc)

    if new_status == ScanStatus.RUNNING.value and scan.started_at is None:
        scan.started_at = now

    if new_status in {
        ScanStatus.COMPLETED.value,
        ScanStatus.FAILED.value,
    }:
        scan.ended_at = now

    scan.status = new_status
    db.commit()
    db.refresh(scan)
    return scan
