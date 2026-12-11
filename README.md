# SCA Sentinel

**SCA Sentinel** is a Software Composition Analysis (SCA) project focused on identifying third-party dependencies in software projects and building a foundation for vulnerability detection.

The project is being developed incrementally, starting with the backend API, database models, and dependency-ingestion pipeline.

## Current Status

### Scan reporting improvements

- Search by package or source and filter affected packages or packages with no known matches.
- Download timestamped JSON and CSV reports with coverage warnings and unique advisory counts.
- Explicit incomplete-result messaging when no exact versions can be checked.
- Hardened manifest and upstream-response validation with positive and negative tests.

See [TEST_RESULTS.md](TEST_RESULTS.md) for measured results, screenshots, live OSV evidence, sample uploads, and reproducible commands.

### Sprint 0 — Backend Foundation

- FastAPI application with health endpoints.
- Project creation, listing, and retrieval.
- Scan creation, retrieval, and status management.
- SQLAlchemy models backed by PostgreSQL.
- Alembic database migrations.
- Automated API tests using pytest and an isolated SQLite test database.
- Browser upload page for ZIP projects and supported dependency manifests.
- One-shot vulnerability lookup for pinned PyPI and npm packages using OSV.

### Planned Work

- Support more manifest types and version ranges.
- Persist discovered dependencies, vulnerabilities, and scan reports.
- Add a full source-code analysis workflow.

**Note:** The browser upload scan runs independently of the project and scan-record endpoints. Results are returned immediately and are not persisted.

## Technology Stack

- **Language:** Python
- **API:** FastAPI
- **Validation:** Pydantic
- **ORM:** SQLAlchemy
- **Database:** PostgreSQL
- **Migrations:** Alembic
- **Testing:** pytest
- **Containers:** Docker Compose

## Prerequisites

- Git
- Docker Engine and Docker Compose
- Python 3.12 or compatible Python version for local development

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/krushnaPatilGH/sca-sentinel.git
cd sca-sentinel
```

### 2. Configure environment variables

Create a root-level `.env` file:

```bash
cp .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env` to a strong development password. Do not commit `.env` or real credentials.

Docker Compose supplies `DATABASE_URL` to the API container using this password.

### 3. Start the application

```bash
docker compose up --build -d
```

Check the running services:

```bash
docker compose ps
docker compose logs --tail=100 api
```

The API should be available at:

- **Project upload and vulnerability scan:** http://localhost:8000/
- **Swagger UI:** http://localhost:8000/docs
- **OpenAPI schema:** http://localhost:8000/openapi.json
- **Health check:** http://localhost:8000/health
- **Versioned health check:** http://localhost:8000/api/v1/health

On the home page, upload a project ZIP containing `requirements.txt`, `package-lock.json`, or `package.json`, or upload one of those files directly. The scan checks exact package versions against OSV. It does not save uploads or scan history; unpinned versions are skipped. The upload limit is 20 MB and vulnerability lookup requires internet access.

### 4. Database migrations

Apply pending migrations to the configured database:

```bash
docker compose run --rm \
  -v "$PWD:/workspace" \
  -w /workspace \
  api \
  python -m alembic -c /workspace/alembic.ini upgrade head
```

For a fresh database, this creates the schema from the migration history. For an existing database, verify its schema and current Alembic revision before applying migrations.

## API Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Application health check |
| GET | `/api/v1/health` | Versioned API health check |
| POST | `/api/v1/analyze` | Upload a manifest or ZIP and return a timestamped vulnerability report |
| POST | `/api/v1/projects` | Create a project |
| GET | `/api/v1/projects` | List projects |
| GET | `/api/v1/projects/{project_id}` | Retrieve a project |
| POST | `/api/v1/projects/{project_id}/scans` | Create a scan record |
| GET | `/api/v1/projects/{project_id}/scans` | List a project's scans |
| GET | `/api/v1/scans/{scan_id}` | Retrieve a scan |
| PATCH | `/api/v1/scans/{scan_id}/status` | Update scan status |

## Local Development and Tests

Create and activate a virtual environment from the backend directory:

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
```

Run the tests with a placeholder SQLite URL. The test fixture creates its own isolated in-memory database, so this command does not require a running PostgreSQL instance:

```bash
DATABASE_URL=sqlite:///./test-placeholder.db python -m pytest -v
```

The test configuration overrides the application's database dependency. Keep tests isolated from production data.

## Project Structure

```text
sca-sentinel/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # Versioned API endpoints
│   │   ├── core/            # Application configuration
│   │   ├── db/              # Database setup and session
│   │   ├── models/          # SQLAlchemy models
│   │   ├── schemas/         # Pydantic schemas
│   │   ├── scanner/         # Manifest parsing
│   │   ├── services/        # Application services
│   │   └── main.py          # FastAPI application
│   ├── migrations/          # Alembic migrations
│   ├── tests/               # Automated tests
│   ├── requirements.txt
│   └── requirements-dev.txt
├── compose.yaml
├── alembic.ini
├── .env.example
└── README.md
```

## Security Notes

- Never commit `.env` files, credentials, or private tokens.
- Only scan repositories and software you own or have permission to assess.
- The current API is a development foundation; authentication, authorization, and production hardening remain future work.

## Development Workflow

Work on feature branches, run tests before committing, and merge completed milestones into `main` through pull requests.
