import logging
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.db.session import SessionLocal
from app.models.analysis import Analysis
from app.models.scan import Scan
from app.scanner.pipeline import analyze
from app.scanner.source import github_coordinates, github_files, read_archive
from app.services.results import save_report

logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=20)


def claim():
    with SessionLocal.begin() as db:
        now = datetime.now(timezone.utc)
        expired = (select(Scan.id).join(Analysis).where(
            Scan.status == "running", Scan.started_at < now - LEASE
        ))
        db.execute(update(Analysis).where(Analysis.scan_id.in_(expired)).values(
            failure="The worker timed out. Submit the repository again.", payload=None
        ))
        db.execute(update(Scan).where(Scan.id.in_(expired)).values(status="failed", ended_at=now))

        candidate = db.scalar(select(Scan.id).join(Analysis).where(Scan.status == "pending").order_by(Scan.id).limit(1))
        if candidate is None:
            return None
        result = db.execute(update(Scan).where(Scan.id == candidate, Scan.status == "pending")
                            .values(status="running", started_at=now))
        if result.rowcount != 1:
            return None
        analysis = db.get(Analysis, candidate)
        return candidate, analysis.source, analysis.payload


def run_one():
    job = claim()
    if job is None:
        return False
    scan_id, source, payload = job
    report = failure = None
    try:
        files = github_files(payload.decode()) if source == "github" else read_archive(payload)
        if not files:
            raise ValueError("No readable UTF-8 source files were found.")
        report = analyze(files)
        if source == "github":
            owner, repository = github_coordinates(payload.decode())
            report["repository_url"] = f"https://github.com/{owner}/{repository}"
    except ValueError as exc:
        failure = str(exc)
    except Exception:
        logger.error("Analysis failed for scan %s", scan_id)
        failure = "Analysis failed. Submit the repository again."
    with SessionLocal.begin() as db:
        result = db.execute(update(Scan).where(Scan.id == scan_id, Scan.status == "running")
                            .values(status="failed" if failure else "completed", ended_at=datetime.now(timezone.utc)))
        if result.rowcount == 1:
            analysis = db.get(Analysis, scan_id)
            analysis.payload = None
            if report is not None:
                save_report(db, analysis, report)
            analysis.failure = failure
    return True


def serve(stop=None):
    while stop is None or not stop.is_set():
        try:
            if run_one():
                continue
        except Exception as exc:
            logger.error("Worker database operation failed (%s)", type(exc).__name__)
        if stop is None:
            time.sleep(1)
        else:
            stop.wait(1)


if __name__ == "__main__":
    serve()
