import io
from pathlib import Path
from zipfile import ZipFile

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db import session
from app.main import app
from app.models.results import DependencyRelationship
from app.scanner import advisories, maintenance
from app.services import worker


def test_workflow_from_migrations_to_export(tmp_path, monkeypatch):
    database_url = f"sqlite:///{(tmp_path / 'sentinel.db').as_posix()}"
    monkeypatch.setattr(settings, "database_url", database_url)
    monkeypatch.setattr(settings, "require_auth", True)
    root = Path(__file__).resolve().parents[2]
    command.upgrade(Config(str(root / "alembic.ini")), "head")

    engine = create_engine(database_url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(session, "SessionLocal", factory)
    monkeypatch.setattr(worker, "SessionLocal", factory)
    monkeypatch.setattr(advisories, "scan", lambda _: ([], 0))
    monkeypatch.setattr(maintenance, "metadata", lambda _: None)

    archive = io.BytesIO()
    with ZipFile(archive, "w") as upload:
        upload.writestr("Dockerfile", "FROM alpine:3")
        upload.writestr("package-lock.json", """{"packages":{
            "":{"dependencies":{"demo":"1.0.0"}},
            "node_modules/demo":{"version":"1.0.0","dependencies":{"child":"1.0.0"}},
            "node_modules/child":{"version":"1.0.0"}
        }}""")

    with TestClient(app) as owner, TestClient(app) as other:
        assert owner.get("/api/v1/projects").status_code == 401
        for client, username in ((owner, "owner"), (other, "another")):
            assert client.post("/api/v1/auth/register", json={
                "username": username, "password": "test-password",
            }).status_code == 201
        project = owner.post("/api/v1/projects", json={"name": "Test project"}).json()["id"]
        assert other.get(f"/api/v1/projects/{project}").status_code == 404

        failed = owner.post(f"/api/v1/projects/{project}/analyses?source=zip",
                            content=b"PK invalid archive", headers={"Content-Type": "application/zip"})
        assert failed.status_code == 202
        assert worker.run_one()
        assert owner.get(f"/api/v1/scans/{failed.json()['id']}/analysis").json()["status"] == "failed"

        queued = owner.post(f"/api/v1/projects/{project}/analyses?source=zip",
                            content=archive.getvalue(), headers={"Content-Type": "application/zip"})
        assert queued.status_code == 202
        scan = queued.json()["id"]
        assert owner.get(f"/api/v1/scans/{scan}/analysis").json()["status"] == "pending"
        assert worker.run_one()
        assert not worker.run_one()
        result = owner.get(f"/api/v1/scans/{scan}/analysis").json()
        assert result["status"] == "completed"
        assert len(result["report"]["relationships"]) == 1
        with factory() as db:
            assert db.query(DependencyRelationship).count() == 1
        assert owner.get(f"/api/v1/scans/{scan}/report/pdf").content.startswith(b"%PDF")
        assert "Findings and remediation" in owner.get(f"/api/v1/scans/{scan}/report/markdown").text
        assert owner.get(f"/api/v1/scans/{scan}/report/json").json()["project"] == "Test project"
        assert other.get(f"/api/v1/scans/{scan}/report/json").status_code == 404
    engine.dispose()
