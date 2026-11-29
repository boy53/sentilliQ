# PostgreSQL Database & Alembic Setup Guide

This project uses **PostgreSQL 16** with **SQLAlchemy 2.0** and **Alembic** migrations. All database credentials are loaded exclusively from environment variables—never hardcoded in source files or `alembic.ini`.

---

## 1. Schema Overview

The initial migration (`20261127_0001`) creates four relational tables with `ON DELETE CASCADE` foreign keys, check constraints, and query indexes:

| Table | ORM Model | Purpose |
| :--- | :--- | :--- |
| `analyses` | `Analysis` | Top-level analysis job lifecycle, SHA-256 deduplication key, risk summary, and JSONB report payload |
| `module_results` | `ModuleResult` | Independent per-modality results (`nlp`, `vision`, `ocr`, `geolocation`, `cross_modal`) with non-penalization constraints |
| `extracted_locations` | `ExtractedLocation` | Normalized WGS-84 coordinates, provenance (`user_text`, `ocr_text`, `exif_gps`), and disambiguation notes |
| `uploaded_file_metadata` | `UploadedFileMetadata` | File metadata (`mime_type`, `size_bytes`, `sha256`, dimensions/duration) and external storage keys (`storage_key`, `ela_storage_key`) |

> **Externalized Media Storage**: Raw uploaded images, videos, and generated ELA heatmaps are **never** stored as PostgreSQL `BYTEA` blobs or inline `data:` URIs. Binary artifacts live in `MEDIA_STORAGE_DIR` (or S3-compatible object storage), while PostgreSQL persists only validated metadata and external `storage_key` pointers.

---

## 2. Provision PostgreSQL

### Option A: Docker (Recommended for Local Development)

Start a PostgreSQL 16 container supplying your own password via environment variables:

```powershell
docker run -d `
  --name misinfo-postgres `
  -e POSTGRES_USER=postgres `
  -e POSTGRES_PASSWORD=YOUR_LOCAL_PASSWORD `
  -e POSTGRES_DB=misinfo_db `
  -p 5432:5432 `
  postgres:16-alpine
```

### Option B: Native PostgreSQL 16 Installation

1. Install PostgreSQL 16 and open `psql` as the superuser.
2. Create the database and role (replace `YOUR_LOCAL_PASSWORD` with your chosen password):

```sql
CREATE USER misinfo_app WITH PASSWORD 'YOUR_LOCAL_PASSWORD';
CREATE DATABASE misinfo_db OWNER misinfo_app;
GRANT ALL PRIVILEGES ON DATABASE misinfo_db TO misinfo_app;
```

---

## 3. Configure Environment Variables

Copy `.env.example` to `.env` if you have not already done so, then set either `POSTGRES_*` variables **or** `DATABASE_URL`:

```dotenv
POSTGRES_USER=postgres
POSTGRES_PASSWORD=YOUR_LOCAL_PASSWORD
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=misinfo_db
```

Or provide a full SQLAlchemy DSN directly (takes precedence over `POSTGRES_*`; URL-encode special characters in passwords):

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:YOUR_LOCAL_PASSWORD@localhost:5432/misinfo_db
```

Optional pool and timeout settings:

```dotenv
DATABASE_CONNECT_TIMEOUT_SECONDS=2
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT_SECONDS=10
DB_POOL_RECYCLE_SECONDS=1800
```

---

## 4. Run Alembic Migrations

All Alembic commands run from the `backend/` directory using the project virtual environment.

### Apply all migrations (`upgrade head`)

Windows (PowerShell):

```powershell
. .\scripts\_common.ps1
$VenvPython = Join-Path (Get-BackendVenvDir -RepoRoot $PWD) "Scripts\python.exe"
Push-Location backend
& $VenvPython -m alembic upgrade head
Pop-Location
```

Linux / macOS:

```bash
cd backend
../.venv/bin/python -m alembic upgrade head
```

### Check migration status & inspect DDL

```powershell
# Current applied revision
& $VenvPython -m alembic current

# Preview SQL DDL offline without connecting to PostgreSQL
& $VenvPython -m alembic upgrade head --sql

# Roll back one migration
& $VenvPython -m alembic downgrade -1
```

### Creating future migrations

After modifying ORM models in `backend/app/db/models.py`:

```powershell
& $VenvPython -m alembic revision --autogenerate -m "describe_schema_change"
```

---

## 5. Database Health Checks & Failure Handling

- **`GET /api/v1/health/live`**: Process liveness only (succeeds even when PostgreSQL is offline).
- **`GET /api/v1/health/db`**: Runs `SELECT 1`, returning `{ "status": "connected" | "unavailable", "latency_ms": ..., "detail": ..., "timestamp": ... }` without crashing or leaking credentials.
- **`GET /api/v1/health/ready`**: Combines PostgreSQL connectivity and `model_artifacts/registry.yaml` availability (`"ready"` vs `"degraded"`).
- **Runtime Outage Handling**: If PostgreSQL is unconfigured or unreachable when a database-backed session or repository method executes, SQLAlchemy connection errors are rolled back cleanly and mapped to HTTP `503 Service Unavailable` with canonical `ErrorCode.DATABASE_ERROR` (`retryable: true`).
