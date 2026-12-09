# System Test Report

## Current verification for 7 December 2026

Commands were run on Windows with Python 3.12 and Node 24. The isolated API used a
fresh SQLite database and the project model registry. The frontend compiled and served
through a local Vite proxy. Browser interaction was unavailable on this host. Vitest
ran the component and workflow tests using jsdom.

| Check | Observed result |
| --- | --- |
| Baseline backend `python -m pytest -q` from `backend/` | 205 passed and 2 failed. Both failures used the prior 60-second duration limit. The updated tests cover the current 300-second contract. |
| Post-fix full backend suite | 209 passed with 13 PyTorch/EasyOCR quantization deprecation warnings in 533.75 seconds. Three targeted tests passed again after the claim report copy update. |
| Focused verification, clustering, publisher and adaptive-news tests | 29 passed. |
| Focused middleware and migration tests before PostgreSQL rehearsal | 9 passed. The subsequent live PostgreSQL drill exposed a constraint naming bug outside those original assertions. |
| Post-fix migration and shared-contract regression tests | 22 passed. |
| PostgreSQL 16 isolated migration and restore | Upgraded, downgraded one revision and upgraded again. A custom-format backup restored revision `20261207_0003` and both 60- and 300-second metadata records into a second empty database. CI now exercises the real PostgreSQL upgrade and downgrade. |
| Focused structured logging tests | 4 passed, including a mock HTTP provider with a confidential query value. |
| Frontend baseline then upgraded candidate `npm run test` | Baseline 46 passed, 3 failed. Upgraded candidate 49 passed, 0 failed. Updated the map empty-state assertion and allowed for cold lazy route loading in two tests. |
| Frontend `npm ci`, lint, TypeScript/Vite build, Prettier and `npm audit --audit-level=high` | Passed. npm reported zero known vulnerabilities for the resulting lockfile. |
| Live local analysis `POST /api/v1/analyze/text` and GET report | The initial overlapping cold run returned 500 on a Transformers import. After synchronizing lazy imports, the concurrent cold run completed and persisted a result with TinyBERT v2.2, low NLP confidence, seven live evidence passages and a contested retrieval verdict. |
| Live local `POST /api/v1/verify` on cold process | HTTP 504 at about 63 seconds on three attempts, including one with two CPU math threads. Publisher RSS and public reference endpoints had returned data. Full cold verification remains a release gap. |
| Warm live verification through the running frontend proxy | The `/verify` frontend served HTTP 200. The proxied API completed in 16.9 seconds and returned cited Markdown, seven evidence passages and a contested verdict. |

Re-run the focused backend paths with:

```powershell
Set-Location backend
python -m pytest -c pyproject.toml -q tests/test_url_and_verification.py tests/test_event_clustering.py tests/test_publisher_news.py tests/test_adaptive_news.py tests/test_middleware_and_errors.py tests/test_migrations.py tests/test_logging.py ../tests/unit/test_shared_constants.py ../tests/contract/test_pydantic_contracts.py
```

See the [performance report](PERFORMANCE_REPORT.md) for observed timings. Earlier test
results below apply to their original snapshots.

## Historical report from 28 November 2026

**Project:** Multimodal AI-Powered Fake News and Misinformation Detection System  
**Schema Version:** `1.0.0`  
**QA Execution Date:** `2026-11-28`  
**Overall QA Verdict:** **PASS** (after remediation of 6 High-priority and 2 Medium-priority defects)

---

## 1. Executive Summary

Complete system quality control and security testing were executed across the **React/TypeScript frontend**, **FastAPI backend**, **SQLAlchemy/Alembic persistence layer**, **five AI modules** (`nlp`, `vision`, `ocr`, `geolocation`, `fusion`), **end-to-end multimodal workflows**, and **security boundaries**.

- **Backend, Shared Contracts, AI Modules & Security Integration (`pytest`):** `155 passed` across `42` test files (`56.53s`).
- **Python Formatting & Linting (`ruff`):** `242` Python files checked; format check and lint check passed with `0` errors.
- **Frontend Formatting & Linting (`prettier` / `eslint`):** Passed with `0` errors.
- **Frontend TypeScript (`tsc --noEmit`) & Production Build (`vite build`):** Passed (`1,753` modules transformed in `7.35s`).
- **Frontend Unit, Component, Route, Map, History, Workflow & QA Suites (`vitest`):** `8` test files, `39 passed` (`12.35s`).

### Important Environment & Scope Disclosures

1. **Database engine in automated tests:** Backend and integration test suites executed against isolated per-test SQLite databases with foreign keys enabled (`PRAGMA foreign_keys=ON`), while PostgreSQL DDL generation (`JSONB`, `UUID`, `TIMESTAMP WITH TIME ZONE`, `ON DELETE CASCADE`, indexes) and round-trip `compare_metadata` parity were verified offline via Alembic in `backend/tests/test_migrations.py`. A live PostgreSQL server daemon was not started in this test run.
2. **Trained model checkpoints:** `model_artifacts/registry.yaml` currently contains `models: {}` (no trained deepfake/manipulation/credibility checkpoints installed locally). Accordingly, neural classifier pipelines were verified via:
   - Real baseline/deterministic pipelines (`NLPService`, `VisionService` ELA/EXIF, `OCRService`, `GeolocationService`, `FusionService`, `OpenCVVideoFrameSampler`),
   - Model-unavailable fallback behavior (`unavailable_model` -> non-penalizing `partial` / `inconclusive` handling), and
   - Protocol-conforming predictive test stubs for calibrated neural inference and OCR-to-NLP double-counting tests.
3. **Frontend transport in automated tests:** Vitest component and workflow tests execute against real `httpClient` Axios interceptors (`tests/workflows.test.tsx`, `tests/systemQa.test.tsx`) using deterministic in-process Axios adapters and service spies rather than a separate live Uvicorn HTTP server.

---

## 2. Test Environment & Verification Commands

| Component | Version / Configuration |
| :--- | :--- |
| Operating System | Windows (`win32`) |
| Python Runtime | Python `3.12.10` (`pytest 9.2.0`, `anyio 4.16.0`, `pytest-asyncio 1.5.0`) |
| Frontend Build/Test | Vite `v6.4.6`, Vitest `v2.1.9`, TypeScript `~5.7.2`, ESLint `9.17.0`, jsdom `25.0.1` |
| Authoritative Check Script | `powershell -ExecutionPolicy Bypass -File scripts\check.ps1` |
| Formatting Script | `powershell -ExecutionPolicy Bypass -File scripts\format.ps1` |

Executed check pipeline (`scripts/check.ps1` — exited with code `0`):
1. `ruff format --check` across `backend/app`, `backend/tests`, `shared`, `ai`, `tests`
2. `ruff check` across `backend/app`, `backend/tests`, `shared`, `ai`, `tests`
3. `pytest` (`backend/pyproject.toml` `testpaths`)
4. `npm run format:check` (`prettier --check`)
5. `npm run lint` (`eslint .`)
6. `npm run typecheck` (`tsc --noEmit`)
7. `npm run build` (`tsc --noEmit && vite build`)
8. `npm run test` (`vitest run`)

---

## 3. Automated Test Suite Results

### 3.1 Python Backend, AI & System Suites (`155 passed`)

| Domain / Scope | Test Modules | Tests Passed |
| :--- | :--- | :---: |
| **Backend API, Config, Logging & DB** | `test_analyses_integration.py` (3), `test_config.py` (5), `test_db_config_and_session.py` (6), `test_db_models_and_repositories.py` (6), `test_health.py` (7), `test_logging.py` (3), `test_middleware_and_errors.py` (6), `test_migrations.py` (2), `test_ocr_nlp_handoff.py` (3) | **41** |
| **Shared Unit & Cross-Stack Contracts** | `tests/unit/test_shared_constants.py` (3), `tests/contract/test_docs_and_ts_parity.py` (3), `tests/contract/test_nlp_result_contract.py` (2), `tests/contract/test_pydantic_contracts.py` (17) | **25** |
| **System QA & Security Integration** | `tests/integration/test_system_qa_and_security.py` (6) | **6** |
| **AI: NLP Module** | `test_nlp_datasets.py` (2), `test_nlp_decision.py` (2), `test_nlp_metrics.py` (3), `test_nlp_ner.py` (3), `test_nlp_preprocessing.py` (4), `test_nlp_registry_and_loader.py` (2), `test_nlp_service.py` (7), `test_nlp_training_smoke.py` (1) | **24** |
| **AI: Vision & Video Module** | `test_vision_forensics_ela_exif.py` (2), `test_vision_models_and_aggregation.py` (4), `test_vision_service.py` (5), `test_vision_training_and_eval_smoke.py` (2), `test_vision_validation_and_preprocessing.py` (3), `test_vision_video_pipeline.py` (3) | **19** |
| **AI: OCR Module** | `test_ocr_engines.py` (3), `test_ocr_extraction_and_cleaning.py` (4), `test_ocr_preprocessing.py` (4), `test_ocr_service_and_handoff.py` (5) | **16** |
| **AI: Geolocation Module** | `test_geo_disambiguation_and_resolution.py` (3), `test_geo_extraction_and_normalization.py` (3), `test_geo_nominatim_and_caching.py` (3), `test_geo_service.py` (3) | **12** |
| **AI: Score Fusion Module** | `test_fusion_calibration_and_weights.py` (3), `test_fusion_missing_and_failed_modules.py` (2), `test_fusion_scoring_and_double_counting.py` (4), `test_fusion_service_and_evaluation.py` (3) | **12** |
| **Total (`pytest`)** | **42 test files** | **155 passed, 0 failed** |

### 3.2 Frontend Vitest Suites (`39 passed`)

| Test File | Scope Covered | Tests Passed |
| :--- | :--- | :---: |
| `frontend/tests/services.test.ts` | Axios interceptors, `X-Request-ID`, multipart FormData handling, error normalization (`422`, `504`, network) | **7** |
| `frontend/tests/components.test.tsx` | UI primitives, dark/light/system `ThemeToggle`, `RiskTierBadge`, formatters, upload validation utilities | **7** |
| `frontend/tests/App.test.tsx` | AppShell navigation links, mobile Escape-closable drawer, Overview Dashboard KPIs/charts, empty DB states, `/unknown-route` 404 | **6** |
| `frontend/tests/pages.test.tsx` | Text, Image, Video upload forms, progress tracking, report fields, model provenance badges, History deletion, About page | **6** |
| `frontend/tests/workflows.test.tsx` | Axios end-to-end Text/Image/Video workflows, timeouts, retries, partial module crashes, report refresh, 404 handling | **4** |
| `frontend/tests/mapAndHistory.test.tsx` | Leaflet interactive map, city/country labels, non-origin disclaimers, empty geo states, History pagination & delete alertdialog | **3** |
| `frontend/tests/contracts.test.ts` | TS enum/contract parity with `SCHEMA_VERSION` | **2** |
| `frontend/tests/systemQa.test.tsx` | Sidebar collapse/expand, `/workspace` redirect, skip-to-content link, image drag-and-drop & `<16px` rejection, cancel, safe ELA links, stale header cleanup on `/results/:id` switch, `503 DATABASE_ERROR` retry, `ErrorBoundary` recovery | **4** |
| **Total (`vitest run`)** | **8 test files** | **39 passed, 0 failed** |

---

## 4. QA Verification Coverage Matrix

### 4.1 Frontend

| Area | Verification Result | Evidence |
| :--- | :--- | :--- |
| All Pages (`/`, `/workspace`, `/analyze/text`, `/analyze/image`, `/analyze/video`, `/results/:id`, `/map`, `/history`, `/about`, `*`) | **PASS** | `App.test.tsx`, `pages.test.tsx`, `mapAndHistory.test.tsx`, `systemQa.test.tsx` |
| Navigation & Routing | **PASS** | Primary sidebar links, `/workspace` redirect, active highlight, URL-synced `/results/:analysisId` and `/map?analysisId=`, `NotFoundPage` |
| Responsive Layout | **PASS** | Mobile menu drawer open/close + Escape key, desktop collapse/expand toggle (`aria-expanded`), skip-to-main link (`DashboardLayout.tsx`, `Sidebar.tsx`) |
| Upload Forms | **PASS** | Drag-and-drop + file picker, MIME/size/pixel-dimension (`16..8192` px) & duration (`<=300s`) validation, metadata preview, caption/context revalidation, upload progress (`onUploadProgress`) |
| Loading States | **PASS** | `LoadingState`, `CardSkeleton`, `ProgressBar` determinate & indeterminate transitions, cancel (`AbortController`) mid-request |
| Error Handling | **PASS** | Normalized client validation, `422` field issues, `503 DATABASE_ERROR` retry, `404 ANALYSIS_NOT_FOUND`, `504`/timeout recovery, network errors, React `ErrorBoundary` |

### 4.2 Backend

| Area | Verification Result | Evidence |
| :--- | :--- | :--- |
| All API Endpoints | **PASS** | `/`, `/api/v1/health`, `/health/live`, `/health/ready`, `/health/db`, `POST /analyze/{text,image,video}`, `GET /analyses`, `GET /analyses/{id}`, `DELETE /analyses/{id}`, `GET /media/ela/{id}.png` verified against OpenAPI & live TestClient |
| Request Validation | **PASS** | `TEXT_TOO_SHORT`, `TEXT_TOO_LONG`, `INVALID_INPUT_TYPE`, `source_context > 500`, negative/invalid `Content-Length` (`400`), NUL-byte rejection (`422`), query bounds (`page >= 1`, `page_size <= 100`) |
| File Validation | **PASS** | Magic-byte container sniffing (JPEG/PNG/WebP, MP4/WebM), `MEDIA_SIGNATURE_MISMATCH` (`422`), `UNSUPPORTED_MEDIA_TYPE` (`415`), `PAYLOAD_TOO_LARGE` (`413`), Pillow dimensions & decompression bomb limits, `VIDEO_DURATION_EXCEEDED` (`422`) |
| Database Operations | **PASS** | CRUD lifecycle, SHA-256 deduplication cache lookup, paginated filters, atomic location replacement, idempotent module upserts, cascade delete + derivative file cleanup, offline PostgreSQL & SQLite Alembic roundtrip |
| Error Responses | **PASS** | Canonical `ErrorResponse` envelope across HTTP, Pydantic, domain, SQLAlchemy (`503 DATABASE_ERROR`), timeout (`504`), and internal `500` errors with `X-Request-ID` propagation |

### 4.3 AI Modules & Integration

| Area | Verification Result | Evidence |
| :--- | :--- | :--- |
| NLP Inference | **PASS** | Preprocessing, 15-token domain floor (`INSUFFICIENT_INPUT`), label-polarity decision logic, uncertain thresholding, sentence occlusion, spaCy NER, unregistered-model `UNAVAILABLE_MODEL` |
| Vision Inference & Video Processing | **PASS** | Magic-byte/dimension/duration probing, `1 fps` bounded `<= 30` keyframe OpenCV sampling shared across Vision & OCR, ELA heatmap + EXIF GPS forensics, non-penalizing aggregation |
| OCR Extraction | **PASS** | Preprocessing, EasyOCR wrapper, UI-chrome stripping, cross-frame deduplication, OCR-to-NLP handoff, double-counting prevention |
| Geolocation | **PASS** | GPE/LOC/FAC extraction, normalizer, tiered memory+SQLite cache, rate-limited Nominatim client, word-boundary disambiguation, refusal on near-ties, EXIF GPS conflict detection |
| Score Fusion | **PASS** | Temperature/confidence calibration, active-weight renormalization, zero-modality `inconclusive`, disagreement flagging, strict non-penalization invariant |
| Multimodal Workflows & Fault Tolerance | **PASS** | Text, image, and video E2E integration; partial failures (crashing/slow Vision or OCR under shared stage deadline); missing `registry.yaml`; unmigrated/failing DB (`503 DATABASE_ERROR`); non-blocking async event loop |

### 4.4 Security

| Control Tested | Verification Result | Evidence |
| :--- | :--- | :--- |
| Invalid & Spoofed Files | **PASS** | Extension spoofing (`exploit.html` with JPEG bytes or JPEG bytes as `image/png`), corrupt payloads, tiny/oversized dimensions rejected |
| Oversized Uploads | **PASS** | Rejected early via `UploadSizeLimitMiddleware` (`Content-Length` + streaming byte counter) and `read_upload_with_limit` (`413`) |
| Unsafe Filenames | **PASS** | Traversal (`../../etc/passwd`, `..\..\Windows\System32\cmd.exe`), NTFS ADS (`:Zone.Identifier`), NUL bytes, Windows device names (`CON`, `PRN`), mismatched extensions sanitized before persistence |
| Environment Variable Handling | **PASS** | Rejects wildcard `CORS_ORIGINS=["*"]` with credentials, rejects `debug=True` or placeholder `CHANGE_ME_STRONG_PASSWORD` in `production`, masks `SecretStr` in `repr()` |
| Unauthorized File Access | **PASS** | `/media/ela/{id}.png` checks DB `Analysis` ownership, confines resolved paths under `storage/ela`, rejects symlinks/non-PNGs/unmapped paths/post-delete reads with uniform `404`, and suppresses internal error strings/SQL traces |
