# sentilliQ — Production Readiness Report

## Release assessment for 7 December 2026

**Commercial release blocked.** The current FastAPI and React workspace supports local,
request-driven investigation. The release still requires ownership and access controls for
stored reports and media, approved model and data rights, receiver-side outbound network
controls, a durable event pipeline, representative model evaluation, and verified staging,
restore and rollback. The [repository audit](PROJECT_AUDIT.md) records current findings and
links to observed tests. The [implementation plan](IMPLEMENTATION_PLAN.md) defines proposed pilot gates.

## Historical verification from 30 November 2026

The results below describe the earlier deployment candidate and its model. Use the current
assessment above for release decisions on the working tree.

Verified date: `2026-11-30`  
Target branch: `main` (starting from baseline `1e4845a`)  
Active NLP registry target: `deberta-v3-small-liar-binary` (`weights_sha256: ecc218bb46dc12cda938d4a5668dee8bf6ebbc8358619dd27fe3fc4d7f30e551`)

---

## 1. Executive Summary

Infrastructure, database persistence, security guardrails, input validation, model integrity verification, automated weights delivery (Hugging Face Hub or signed HTTPS URL), honest UI reporting, and CI automation are implemented and verified. Two explicit blockers remain before live public launch:

1. **Trained NLP weights delivery & model accuracy**: `deberta-v3-small-liar-binary` weights (`ecc218bb...`) currently live only in Google Drive/Colab and are not yet hosted on Hugging Face Hub (`NLP_MODEL_HF_REPO`) or a signed HTTPS URL (`NLP_MODEL_WEIGHTS_URL`), and the v1 DeBERTa checkpoint itself has weak selective coverage (`31.8%` at confidence threshold `0.50`, `2/7` verification cases decisive and correct).
2. **Backend deployment**: The FastAPI API is verified locally against PostgreSQL 16, not yet deployed to Render or Oracle Cloud (`https://sentilliq.netlify.app/` shows `Offline` / `HTTP_503` until a live backend URL is configured).

---

## 2. Verification & Hardening Checklist (Steps 1–8)

### Step 1 — Clean Frontend UI & Netlify SPA Deployment
- Replaced all `indigo`, `gradient`, and `animate-pulse` classes across `frontend/src` with a clean monochrome `slate` / `sky` / `teal` UI (`Remaining hits: 0`).
- Added an Axios response guard in `frontend/src/services/http.ts` to reject Netlify's `200 text/html` SPA fallback on `/api/v1/*` cleanly as an API-unavailable (`503`) error, eliminating React `ErrorBoundary` crashes on `/`, `/results`, `/map`, and `/history` while the backend is offline.
- Frontend checks passed (`npm ci`, `prettier --check`, `eslint .`, `tsc --noEmit && vite build`, `vitest run`: **8/8 files, 44/44 tests**).
- Verified live `https://sentilliq.netlify.app/` routes (`/`, `/analyze/text`, `/analyze/url`, `/analyze/image`, `/analyze/video`, `/results`, `/map`, `/history`, `/about`) return HTTP `200` with zero Netlify 404s and zero ErrorBoundary crashes.

### Step 2 — PostgreSQL Production Persistence
- Verified `Settings.get_database_url()` normalizes `postgres://`, `postgresql://`, and `postgresql+psycopg2://` to `postgresql+psycopg://`.
- Added strict production enforcement in `backend/app/core/config.py`: `APP_ENV=production` rejects any `sqlite` `DATABASE_URL`, with no runtime SQLite fallback.
- Verified `alembic upgrade head` against local PostgreSQL 16 creates all tables (`alembic_version`, `analyses`, `extracted_locations`, `module_results`, `uploaded_file_metadata`).
- Inserted an `Analysis` record into PostgreSQL 16, restarted the PostgreSQL server (`pg_ctl stop` / `start`), confirmed the record persisted across restart, and confirmed `GET /api/v1/health/ready` returned `200 OK` with `checks.database == "connected"` and `model_registry == "loaded"`.

### Step 3 — Automated Model Weights Delivery & SHA-256 Verification
- Implemented `ai/base/fetch.py` and CLI entrypoint `scripts/fetch_models.py`, wired into FastAPI startup (`backend/app/main.py`) and `render.yaml` (`MODEL_REGISTRY_PATH=./model_artifacts/registry.yaml`).
- Supports two Drive-free delivery mechanisms:
  - **Hugging Face Hub repo** (`NLP_MODEL_HF_REPO` + optional `HF_TOKEN` for private repositories).
  - **Signed HTTPS URL** (`NLP_MODEL_WEIGHTS_URL`, supporting `.tar.gz`, `.tgz`, `.zip` archives with path-traversal protection or raw weights files).
- Rejects Google Drive URLs explicitly (`ModelDeliveryError`).
- Enforces strict SHA-256 verification against `model_artifacts/registry.yaml` both during download staging and at FastAPI startup (`verify_present_models`) / model loading (`ModelChecksumError` / `ModelIntegrityError`). Verified by `backend/tests/test_model_fetch.py` (`3/3` passed, including tampered-archive and post-deploy tamper rejection).

### Step 4 — Registered Module Audit (`model_artifacts/registry.yaml`)

| Registry Role / Module | Model ID & SHA-256 | Sample Input Used | Observed Status | Observed Output / Notes |
| --- | --- | --- | --- | --- |
| `vision_face_detector` | `yunet-face-detector` v`2023mar` (`8f2383e4...`) | 320x320 synthetic portrait JPEG | `success` | Loaded cleanly from disk; detected `1` face (`0` faces on blank 64x64 JPEG). |
| `vision_deepfake` | `vit-deepfake-vs-real-baseline` v`1.0.0` (`b38e7d3d...`) | Cropped face from 320x320 JPEG | `low_confidence` (real inference) | `deepfake_score=0.6685`, `confidence=0.3370`, `risk_tier="moderate"` (`calibrated=false`). |
| `vision_manipulation` | `dinov2-forensics-guard-tiny` v`1.0.0` (`68c4b9a7...`) | 320x320 portrait JPEG & 64x64 JPEG | `success` / `low_confidence` | 320x320: `manipulation_score=0.8992`, `confidence=0.7984`, `risk_tier="high"`. 64x64: `0.3202`, `confidence=0.3597`. |
| `nlp_credibility` | `deberta-v3-small-liar-binary` v`1.0.0` (`ecc218bb...`) | 22-word English news claim | `unavailable_model` | Weights do not exist in repo/local filesystem (`model_artifacts/nlp/deberta-v3-small-liar-binary` missing). Delivery pipeline ready via Step 3. |
| `nlp_media_bias` / `nlp_loaded_language` | Not registered (`missing`) | — | Explicitly unavailable in UI | `NLPService.describe_models()` reports `missing`; `AnalysisReportView.tsx` and `/about` clearly state no media-bias or loaded-language model is registered. |
| `ocr` (auxiliary, EasyOCR) | `easyocr-en` | 320x320 text-free JPEG & E2E text image | `missing_results` / `success` | Cleanly returns `missing_results` on text-free images and `success` when readable text is present. |

### Step 5 — Input Validation & Honest Results Display
- Backend (`backend/app/services/analysis_orchestrator.py`) and frontend (`frontend/src/utils/validation.ts`) enforce `>= 50` non-whitespace characters, `<= 10,000` characters, and `>= 15` alphabetic words (excluding URLs), rejecting empty and link-only text inputs with HTTP `422` (`TEXT_TOO_SHORT`) and plain guidance.
- Image validation (`<= 10 MB`, magic-byte verified `JPEG`/`PNG`/`WebP`, corrupt images rejected `422`) and video validation (`<= 50 MB`, `<= 300s`, `MP4`/`WebM`) verified via integration tests.
- Shared `DEFAULT_AI_DISCLAIMER` and the Results page explicitly state: `"Outputs reflect linguistic credibility signals, not fact-checking against live sources, and probabilistic linguistic and forensic indicators."` and always render confidence alongside verdict.

### Step 6 — Security, Rate Limiting & Log Redaction
- Added `AnalyzeRateLimitMiddleware` (`30` `POST /api/v1/analyze/*` requests per `60` seconds per IP); verified the 31st request returns HTTP `429` (`RATE_LIMIT_EXCEEDED`, `Retry-After` header, CORS headers, `X-Request-ID`).
- Production `Settings` blocks `debug=True`, placeholder DB passwords, SQLite URLs, and wildcard `CORS_ORIGINS: ["*"]`; `render.yaml` limits `CORS_ORIGINS` to `["https://sentilliq.netlify.app"]`.
- Orchestrator logs emit `request_id`, `analysis_id`, `input_type`, `status`, `verdict`, `confidence`, `latency_ms`, and `cached` only; verified via `test_step6_analysis_logs_exclude_user_text_and_media_contents` that user claims, source context, OCR text, and uploaded filenames never appear in stdout/stderr logs.

### Step 7 — Regression Fixes, Test Suite & CI
- Fixed Windows 64-bit `OverflowError: Python int too large to convert to C long` at import time in `ai/nlp/datasets/fakenewsnet.py` with a cross-platform `csv.field_size_limit` helper.
- Added/verified tests for `DATABASE_URL` driver normalization + production SQLite rejection, `train_classifier.py` float16-to-float32 (`model.float()`) conversion, FakeNewsNet CSV fields `> 128 KB`, NLP `0.50` confidence threshold boundary (`< 0.50 -> uncertain`), `/analyze/text` happy & `insufficient_input` paths, rate limiting, CORS, and model checksum verification.
- Local backend & AI `pytest` suite: **171 passed, 0 failed** across all 9 configured testpaths (`backend/pyproject.toml`), with Ruff format & lint passing across all **251** Python files.

---

## 3. End-to-End Verification Run (Step 8)

Run environment: Local PostgreSQL 16.16 (`APP_ENV=production`, `alembic upgrade head`, `DEBUG=false`, `CORS_ORIGINS=["https://sentilliq.netlify.app"]`, `MODEL_REGISTRY_PATH=./model_artifacts/registry.yaml`, `VERIFY_MODEL_CHECKSUMS_ON_STARTUP=true`).

- `GET /api/v1/health/live` -> `200` (`status: alive`)
- `GET /api/v1/health/ready` -> `200` (`status: ready`, `checks.database: connected`, `database_latency_ms: 241.69`, `model_registry: loaded`, `models_registered: 4`)
- Note: Because `deberta-v3-small-liar-binary` weights (`ecc218bb...`) are not yet present outside Google Drive, all 5 `POST /api/v1/analyze/text` cases cleanly returned `nlp_status: "unavailable_model"` and `final_status: "unavailable_model"` (`inconclusive`, no invented score), persisted in PostgreSQL, and cleaned up (`204 No Content`).

| Case | HTTP | Analysis Status | NLP Status | Verdict (`assessment_label`) | Risk Tier / Score | Confidence | Latency |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `fake_1` (cancer cure hoax) | `200` | `partial` | `unavailable_model` | `insufficient_evidence` | `inconclusive` / `null` | `null` | `6189 ms` |
| `fake_2` (biometric bank confiscation) | `200` | `partial` | `unavailable_model` | `insufficient_evidence` | `inconclusive` / `null` | `null` | `28 ms` |
| `true_1` (WMO temperature report) | `200` | `partial` | `unavailable_model` | `insufficient_evidence` | `inconclusive` / `null` | `null` | `594 ms` |
| `true_2` (Statistics Canada labor survey) | `200` | `partial` | `unavailable_model` | `insufficient_evidence` | `inconclusive` / `null` | `null` | `758 ms` |
| `real_world_paragraph` (Zurich water utility) | `200` | `partial` | `unavailable_model` | `insufficient_evidence` | `inconclusive` / `null` | `null` | `1036 ms` |

Previously verified Colab baseline metrics for kept `deberta-v3-small-liar-binary` (v1, SHA `ecc218bb...`, recorded `2026-11-30`):
- Test accuracy: `0.6713`
- Macro-F1: `0.6711`
- ROC-AUC: `0.7233`
- Selective coverage at confidence threshold `0.50`: `31.8%`
- Verification probe set: `2/7` decisive and correct (most real news classified as `uncertain`).

---

## 4. Known Weaknesses & Pre-Launch Handover Items

1. **Upload / Host `deberta-v3-small-liar-binary` (or successor trained model)**: Upload weights to a private Hugging Face Hub repo and set `NLP_MODEL_HF_REPO` + `HF_TOKEN` (or `NLP_MODEL_WEIGHTS_URL`) in deployment env vars, then verify `scripts/fetch_models.py --strict` passes.
2. **Retrain NLP Credibility Classifier**: Next model training run (on fixed `train_classifier.py` + `fakenewsnet.py`) should improve selective coverage and factual-news calibration above the v1 baseline (`2/7` decisive).
3. **Host Sizing & Warmup**: Cold-loading ViT + DINOv2 + YuNet + EasyOCR on CPU requires >1 GB RAM and ~35s initial warmup; deploy on Render Standard (2 GB+ RAM) or Oracle Free Tier ARM VM with `WARMUP_ON_STARTUP=true`.
4. **In-Memory Rate Limiter Scope**: `AnalyzeRateLimitMiddleware` stores sliding windows per worker process; switch to Redis if scaling horizontally across multiple backend replicas.
5. **Frontend API Routing**: Once backend is live, set `VITE_API_BASE_URL` (or add a `/api/*` proxy target in `frontend/netlify.toml`) before triggering Netlify redeploy.
