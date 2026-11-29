# Bug & Defect Report

**QA Review Date:** `2026-11-28`  
**Scope:** Full-stack audit across Frontend, Backend API, AI Modules, Persistence, and Security  
**Summary:** `8` functional/security defects identified and fixed (`6 High`, `2 Medium`), plus `2` low/informational build and test-log observations. All `8` resolved bugs are covered by regression tests and verified passing.

---

## Defect Summary Table

| ID | Severity / Priority | Component | Summary | Status |
| :--- | :--- | :--- | :--- | :--- |
| **BUG-001** | **High** (Functional + Security) | Backend Media / Frontend Proxy | Persisted ELA heatmap `artifact_url` (`/media/ela/{id}.png`) had no backend route or Vite proxy and risked naive static exposure | **Fixed & Verified** |
| **BUG-002** | **High** (Security / Validation) | Backend Upload Handling | Raw client `original_filename` stored without path-traversal/control-char/Windows-device sanitization; multipart `source_context` > 500 chars and `\x00` NUL bytes bypassed validation | **Fixed & Verified** |
| **BUG-003** | **High** (Reliability / Security) | Backend DB Error Handling | Non-connection SQLAlchemy errors (e.g., `ProgrammingError` on missing tables) and raw unhandled orchestrator exceptions leaked `500` details instead of returning `503 DATABASE_ERROR` / sanitized `500` | **Fixed & Verified** |
| **BUG-004** | **Medium** (Reliability / SLA) | Backend Orchestrator | Parallel Vision + OCR futures awaited sequentially with full `module_timeout_seconds` each (up to `2x` timeout budget) | **Fixed & Verified** |
| **BUG-005** | **High** (Security / Config) | Backend Settings | `Settings` allowed `CORS_ORIGINS=["*"]` with `cors_allow_credentials=True` and allowed `debug=True` / placeholder DB passwords in `production` | **Fixed & Verified** |
| **BUG-006** | **High** (AI Accuracy) | AI Geolocation Disambiguator | Substring matching (`if cue in combined_lower` and `qual_norm in field`) caused `"exhausting"` to trigger `"austin"` and `"US"` to falsely match `"Australia"`/`"Russia"`/`"Austria"` | **Fixed & Verified** |
| **BUG-007** | **Medium** (HTTP Validation) | Backend ASGI Middleware | Already guarded in source, expanded regression coverage for malformed `Content-Length` headers (`-5`, `abc`) | **Verified** *(pre-existing mitigation validated)* |
| **BUG-008** | **Medium** (Frontend UX / State) | Frontend Upload & Results | Async `onLoad` image dimension error did not disable `Analyze image` submit button; navigating `/results/:id1` -> uncached `/results/:id2` kept stale report actions visible on error; ELA heatmap link was not rendered | **Fixed & Verified** |

*(Note: `BUG-007` was audited during middleware inspection and confirmed already mitigated in `UploadSizeLimitMiddleware`; regression assertions were added in `tests/integration/test_system_qa_and_security.py` so every tested boundary is tracked cleanly.)*

---

## Detailed Defect Records

### BUG-001 — Missing Authorized ELA Heatmap Endpoint & Proxy Support
- **Priority:** High
- **Files:** `backend/app/api/v1/media.py` (new), `backend/app/main.py`, `frontend/vite.config.ts`, `frontend/src/features/results/AnalysisReportView.tsx`
- **Root Cause:** `persist_ela_artifact()` wrote `ela/<analysis_id>.png` and emitted `artifact_url = "/media/ela/{analysis_id}.png"`, but `backend/app/main.py` registered no `/media` router and `vite.config.ts` only proxied `/api`.
- **Security Consideration:** Exposing `storage/media` via `StaticFiles` would allow unauthenticated enumeration, directory probing, symlink following, and reading orphaned artifacts without database verification.
- **Resolution:**
  - Added authorized `GET /media/ela/{raw_analysis_id}.png` (`backend/app/api/v1/media.py`) requiring a valid UUID, verifying that the corresponding `Analysis` record exists in persistence, checking `.is_symlink()`, `.resolve().is_relative_to(ela_root)`, and PNG magic header `\x89PNG\r\n\x1a\n`, and setting `X-Content-Type-Options: nosniff`.
  - Denied all other `/media/...` paths with uniform `404 ANALYSIS_NOT_FOUND`.
  - Proxied `/media` in `frontend/vite.config.ts` and added safe `/media/ela/*.png` link rendering in `AnalysisReportView.tsx`.
- **Verification:** `test_validation_matrix_unsafe_filenames_and_authorized_media_access` (`pytest`) and `systemQa.test.tsx` (`vitest`).

### BUG-002 — Unsanitized Upload Filenames, Missing `source_context` Bound on Multipart, and NUL Bytes
- **Priority:** High
- **Files:** `backend/app/utils/uploads.py`, `backend/app/api/v1/analyses.py`, `backend/app/services/analysis_orchestrator.py`
- **Root Cause:**
  - `analyze_image` and `analyze_video` sliced `file.filename[:255]` directly without stripping directory traversal (`../`, `..\`), Windows device stems (`CON`, `PRN`, `NUL`), NTFS ADS (`:Zone.Identifier`), control bytes, or mismatched extensions.
  - Multipart form fields `source_context` and `text`, plus `GET /analyses?search=`, did not reject `\x00` (which raises unhandled driver errors in PostgreSQL UTF-8 text columns), and multipart `source_context` bypassed the `max_length=500` check present on the JSON text schema.
- **Resolution:** Added `reject_null_bytes`, `normalize_source_context`, and `sanitize_upload_filename` in `backend/app/utils/uploads.py`, enforced across `analyses.py` and `analysis_orchestrator.py`, and derived `storage_key` suffixes exclusively from `sanitize_extension_for_mime(declared_mime)`.
- **Verification:** `test_filename_sanitization_and_null_byte_guards` and `test_validation_matrix_unsafe_filenames_and_authorized_media_access`.

### BUG-003 — Database ProgrammingError / Connection-Drop Leaks & Raw 500 Exception Messages
- **Priority:** High
- **Files:** `backend/app/core/exceptions.py`, `backend/app/services/analysis_orchestrator.py`
- **Root Cause:** Only `(OperationalError, InterfaceError, DisconnectionError, SQLAlchemyTimeoutError)` were translated to `DatabaseError` (`503`); other `SQLAlchemyError` failures (such as `ProgrammingError` on unmigrated tables) fell through to `500`, and orchestrator `analyze_*` catch-all handlers formatted `f"... {exc}"` into HTTP `500` error bodies.
- **Resolution:**
  - Registered `@app.exception_handler(SQLAlchemyError)` in `backend/app/core/exceptions.py` returning canonical `503 DATABASE_ERROR` without SQL internals.
  - Added `except SQLAlchemyError` before generic `except Exception` across all orchestrator methods and replaced `{exc}` interpolation in HTTP `500` messages with static safe messages while logging full tracebacks server-side.
- **Verification:** `test_database_failures_and_unhandled_error_sanitization`.

### BUG-004 — Sequential Timeout Budget Across Parallel Vision + OCR Futures
- **Priority:** Medium
- **Files:** `backend/app/services/analysis_orchestrator.py`
- **Root Cause:** Although Vision and OCR ran concurrently in a 2-worker `ThreadPoolExecutor`, `_execute_image_sync` and `_execute_video_sync` called `_await_future(..., timeout_seconds=mod_timeout)` sequentially on each future, permitting up to `2 * module_timeout_seconds` total elapsed wait when both stalled.
- **Resolution:** Introduced a shared `stage_deadline = time.perf_counter() + mod_timeout` so both futures share one wall-clock budget.
- **Verification:** `test_parallel_vision_ocr_shared_timeout_budget` (`module_timeout_seconds=0.10` with `0.35s` slow stubs completed in `< 0.30s`).

### BUG-005 — Permissive CORS Wildcard + Credentials & Unsafe Production Defaults
- **Priority:** High
- **Files:** `backend/app/core/config.py`
- **Root Cause:** `Settings` accepted `cors_origins=["*"]` with `cors_allow_credentials=True` and allowed `app_env="production"` with `debug=True` or `.env.example` placeholder `CHANGE_ME_STRONG_PASSWORD`.
- **Resolution:** Added `@model_validator(mode="after") def _validate_security_settings` in `Settings` enforcing startup rejection of those insecure configurations.
- **Verification:** `test_security_environment_settings_validation_and_secret_masking`.

### BUG-006 — Substring False Positives in Geolocation Disambiguation
- **Priority:** High
- **Files:** `ai/geolocation/resolution/disambiguator.py`
- **Root Cause:** `extract_document_context` used `if cue in combined_lower:` (allowing `"exhausting"` to match `"austin"` and inject `US`/`texas`), and `_qualifier_matches_candidate` checked `qual_norm in field` before `infer_country_iso2(qualifier)` (allowing `"US"` to substring-match `"Australia"`, `"Russia"`, and `"Austria"`).
- **Resolution:** Replaced substring checks with precompiled word-boundary regexes (`\b...\b`) and moved `infer_country_iso2(qualifier)` check ahead of field text matching while preserving ambiguous `"Georgia"` support.
- **Verification:** `test_geolocation_word_boundary_disambiguation_regressions` and all `12` existing geolocation tests.

### BUG-007 — Malformed `Content-Length` Validation in Middleware
- **Priority:** Medium *(Verified)*
- **Files:** `backend/app/middleware/upload_limits.py`
- **Finding:** Audited negative (`-5`) and non-numeric (`abc`) `Content-Length` headers against `UploadSizeLimitMiddleware`; confirmed HTTP `400 VALIDATION_ERROR` responses work as designed and added explicit regression assertions in `tests/integration/test_system_qa_and_security.py`.

### BUG-008 — Frontend Async Image Dimension Gate, Caption/Context Error Clearing & Stale Results State
- **Priority:** Medium
- **Files:** `frontend/src/features/image-analysis/ImageAnalysisFeature.tsx`, `frontend/src/features/video-analysis/VideoAnalysisFeature.tsx`, `frontend/src/pages/AnalysisResultsPage.tsx`, `frontend/src/features/results/AnalysisReportView.tsx`
- **Root Cause:**
  1. `ImageAnalysisFeature.tsx` used `disabled={!file}` on submit instead of `disabled={!file || Boolean(validationError)}`, allowing submission despite `< 16 px` `onLoad` dimension errors.
  2. Changing `captionText` or `sourceContext` in Image/Video upload forms did not clear resolved validation errors.
  3. Navigating directly from `/results/{validId}` to uncached `/results/{failingId}` did not clear prior `report` state before fetching, leaving the previous report's header actions visible if the next fetch failed.
- **Resolution:** Updated submit disabled gating, added live caption/context revalidation on change, cleared `report` on non-refresh `fetchById`, and added safe `/media/ela/*.png` link rendering in `AnalysisReportView.tsx` (rejecting non-matching schemes like `javascript:`).
- **Verification:** `frontend/tests/systemQa.test.tsx`.

---

## Low / Informational Observations (Non-Blocking)

1. **Frontend Bundle Chunk Size Warning (`554.68 kB` raw / `161.82 kB` gzip):** Vite emits a Rollup warning that `dist/assets/index-BkyavshD.js` exceeds `500 kB` raw because `leaflet` and all route pages are bundled into a single entry chunk. Documented in `docs/PERFORMANCE_REPORT.md` as an optimization candidate (`React.lazy` route splitting / `manualChunks`).
2. **React Router v7 Future-Flag Warnings in Vitest:** Test stderr displays React Router `v6.28.0` opt-in notices (`v7_startTransition`, `v7_relativeSplatPath`). Non-breaking in React Router v6.
