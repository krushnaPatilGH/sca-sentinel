# SCA Sentinel

SCA Sentinel turns software repositories into dependency inventories, prioritized security findings, impact graphs, and remediation reports. The dashboard accepts public GitHub repositories, ZIP archives, and local repository folders.

## Docker Compose

From the repository root, use a URL-safe development password for PostgreSQL.

```powershell
$env:POSTGRES_PASSWORD = "replace-with-a-local-development-password"
docker compose up --build -d
```

Open http://localhost:3000. Create an account, create a project, then choose **Scan repository**. FastAPI serves API documentation at http://localhost:8000/docs. Compose starts PostgreSQL, applies Alembic migrations, and runs the analysis worker separately from the API.

## Local development without Docker

Requires Python 3.12 and Node.js 20.9 or newer. From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
$env:DATABASE_URL = "sqlite:///./sentinel-local.db"
$env:REQUIRE_AUTH = "true"
$env:EMBEDDED_WORKER = "true"
.venv\Scripts\python.exe -m alembic upgrade head
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend
```

In another terminal:

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000. For a separate local worker, set `EMBEDDED_WORKER=false` in the API terminal and run `python -m app.services.worker` from `backend` with the same absolute database URL.

## Scan coverage

- **Repository ingestion** reads bounded ZIP data in memory. GitHub scans use the default branch of a public repository. Local folders are packaged in the browser. Uploaded archives are removed from the queue after processing.
- **Dependencies** come from `package.json`, npm lockfiles v2/v3, Python `requirements.txt`, and PEP 621 or Poetry dependencies in `pyproject.toml`. npm lockfiles provide transitive links. Python manifests and npm ranges can list unresolved dependencies.
- **Vulnerabilities** use OSV for exact versions. Reports include available CVSS scores, affected ranges, and published fixed versions. Coverage shows when advisory matching or enrichment is unavailable.
- **Static checks** flag likely credentials, lookalike package names, lifecycle script indicators, suspicious lockfile downloads, deprecation and release-age signals from a bounded sample of direct dependencies, Docker configuration risks, and GitHub Actions risks. Detected credential values are omitted from findings.
- **Risk and impact** use weighted severity, exploitability, reachability, exposure, and confidence. The graph connects the project, known dependency links, affected files, and potential impact. Static indicators call for review.
- **Reports** are available in the dashboard and as PDF, JSON, and Markdown downloads.

Analysis does not execute package installers, Dockerfiles, workflows, or project code. The app is configured for local development. An HTTPS deployment should use secure session cookies and restrict API and database access.

## Verification

```powershell
$env:DATABASE_URL = "sqlite://"
$env:REQUIRE_AUTH = "false"
$env:EMBEDDED_WORKER = "false"
Push-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Pop-Location
cd frontend
npm run build
```

The original project, scan-record, health, and status APIs remain available. With authentication enabled, account access is limited to owned projects and scans. The repository pipeline adds `POST /api/v1/projects/{id}/analyses`, `GET /api/v1/scans/{id}/analysis`, and `GET /api/v1/scans/{id}/report/{format}`.
