# Performance Report

## Current local measurements for 7 December 2026

| Measurement | Result |
| --- | --- |
| Liveness HTTP requests during AI activity, Windows loopback, 12 sequential samples | Nearest-rank p50 454 ms, p95 3,160 ms. This sample captures local contention and has a wide range. |
| Cold text analysis with a verification request in flight | Completed, persisted and retrieved in 89.2 seconds after the Transformers import change. |
| Warm text analysis, including report retrieval | 19.4 seconds and a completed stored result. |
| Cold standalone live claim verification | HTTP 504 after 62.6–63.4 seconds across three attempts, including one with two CPU math threads. |
| Warm live claim verification through Vite proxy | 16.9 seconds, seven evidence passages and cited Markdown. |
| Final frontend production bundle, Node 24 and Vite 8 | Build step 9.96 seconds excluding TypeScript startup. Entry JS 307.56 kB, 99.21 kB gzip. The geography bundle is 177.54 kB, 51.71 kB gzip, and loads with its route. |

The probes ran from a Windows development host with source on a Google Drive mount,
local model files, SQLite and live provider traffic. They establish a configuration-specific
baseline. Capacity, provider timeouts, memory headroom, tenant concurrency, database
pool behavior and sustainable article throughput need a representative staged workload.
The historical report below records earlier configurations.

## Historical report from 28 November 2026

**Project:** Multimodal AI-Powered Fake News and Misinformation Detection System  
**Measurement Date:** `2026-11-28`  
**Execution Host:** Windows (`win32`), Python `3.12.10`, Vite `v6.4.6` / Vitest `v2.1.9`

---

## 1. Benchmark Methodology & Scope

All timings below were directly measured on the target codebase after all bug fixes were applied:

- **Backend & Pipeline Latency Benchmark:** Executed in-process via FastAPI `TestClient` against an isolated SQLite database and temporary media storage directory (`geocoder_allow_live=False`, `model_artifacts/registry.yaml` containing `models: {}`). Neural checkpoints are unloaded locally; image and video runs exercise real byte validation, magic-byte sniffing, Pillow image decoding, Error Level Analysis (`compute_ela`), EXIF parsing (`inspect_exif`), OpenCV `1 fps` video frame sampling (`OpenCVVideoFrameSampler`), EasyOCR/NLP/Geolocation service orchestration, and SQLAlchemy persistence.
- **Suite & Build Timings:** Captured directly from `scripts/check.ps1`.
- **Frontend Production Bundle:** Captured directly from `tsc --noEmit && vite build`.

---

## 2. Measured Backend Endpoint & Pipeline Latencies

| Operation / Endpoint | Samples ($n$) | Min (ms) | Median p50 (ms) | Mean (ms) | p95 / Max (ms) | Notes |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `GET /api/v1/health` | 10 | 4.18 | **4.71** | 10.82 | 44.96 | Lightweight liveness metadata; zero DB/ML I/O |
| `GET /api/v1/health/ready` | 10 | 10.70 | **10.91** | 11.48 | 14.97 | Executes `SELECT 1` DB probe + `registry.yaml` parse |
| `POST /api/v1/analyze/text` (cold first call) | 1 | 7,726.67 | — | 7,726.67 | 7,726.67 | Includes one-time lazy initialization of NLP/Geolocation modules & SQLite geocode cache |
| `POST /api/v1/analyze/text` (warm cache miss) | 5 | 57.39 | **59.24** | 63.15 | 80.48 | Full preprocessing, module execution, Fusion & DB commit |
| `POST /api/v1/analyze/text` (SHA-256 cache hit) | 5 | 16.00 | **16.77** | 16.79 | 17.33 | **3.76x faster** mean latency than warm cache miss (~460x vs cold start) |
| `POST /api/v1/analyze/image` (`96×96` JPEG) | 3 | 173.20 | **186.95** | 1,444.52 | 3,973.40 | Max `3,973.40 ms` on first sample due to one-time lazy Vision/OCR module imports (`PIL`, `numpy`, `cv2`, `easyocr` init) |
| `POST /api/v1/analyze/image` (`512×512` JPEG, warm) | 3 | 116.05 | **203.76** | 215.67 | 327.20 | Warm ELA generation + EXIF + OCR/NLP/Geo + `/media/ela/{id}.png` artifact write |
| `POST /api/v1/analyze/video` (`12-frame` MP4 `4 fps`) | 3 | 143.82 | **224.28** | 213.45 | 272.25 | Single-pass OpenCV `1 fps` sampling (`shared_frames` reused by Vision & OCR) |
| `GET /api/v1/analyses?page=1&page_size=20` | 10 | 23.44 | **35.48** | 34.10 | 44.15 | Paginated history query with `COUNT(extracted_locations)` outer join |
| `GET /media/ela/{id}.png` | 10 | 12.67 | **14.89** | 19.78 | 53.97 | Authorized `FileResponse` + DB record ownership verification + PNG header check |

---

## 3. Concurrency, Timeout & Resource-Bound Behavior

| Mechanism | Verified Behavior | Observed Timing |
| :--- | :--- | :--- |
| **Non-blocking async event loop** (`asyncio.to_thread`) | Concurrent `GET /api/v1/health` completes immediately while a `300 ms` simulated NLP request runs on a worker thread (`test_validation_partial_failure_timeout_and_non_blocking_event_loop`). | `< 200 ms` (`< 0.20s` assertion passed) |
| **Shared Vision + OCR stage deadline** (`BUG-004` fix) | Two `350 ms` stalled Vision and OCR workers share a single `100 ms` `module_timeout_seconds` budget instead of waiting `2 × 100 ms` sequentially (`test_parallel_vision_ocr_shared_timeout_budget`). | `< 300 ms` total HTTP turnaround |
| **Process startup isolation** | Importing `app.main` loads **zero** heavy ML libraries (`torch`, `transformers`, `easyocr`, `spacy`, `cv2`), keeping API cold-boot fast and health probes responsive (`test_backend_starts_without_ml_libraries_or_trained_models`). | Verified in clean subprocess |
| **Single-pass video keyframe sharing** | `OpenCVVideoFrameSampler` decodes at most `1 fps` up to `30` keyframes and passes `shared_frames` in memory to both `VisionService` and `OCRService` — avoiding duplicate `cv2.VideoCapture` passes. | `12-frame` clip processed in `224.28 ms` p50 (baseline) |
| **Upload stream bounding** | `UploadSizeLimitMiddleware` rejects oversized requests immediately via `Content-Length` header before body buffering, plus incremental chunk counting in `read_upload_with_limit`. | Zero full-buffer allocation on oversized `Content-Length` |

---

## 4. Test Suite & Build Execution Times

| Phase (`scripts/check.ps1`) | Scope | Measured Duration |
| :--- | :--- | :---: |
| **Backend & Shared Pytest** | `155` tests across `42` files (API, DB, migrations, contracts, AI modules, security QA) | `56.53s` |
| **Frontend Vite Build** (`tsc --noEmit && vite build`) | `1,753` transformed modules | `7.35s` |
| **Frontend Vitest Run** (`vitest run`) | `39` tests across `8` files in `jsdom` | `12.35s` |

---

## 5. Frontend Production Bundle Analysis

Measured output from `vite v6.4.6` production build:

| Artifact | Uncompressed Size | Gzip Size | Assessment |
| :--- | :---: | :---: | :--- |
| `dist/index.html` | `0.64 kB` | `0.39 kB` | Minimal shell HTML |
| `dist/assets/index-DMvZ3ktz.css` | `47.73 kB` | `12.77 kB` | Compact Tailwind + Leaflet CSS |
| `dist/assets/index-BkyavshD.js` | `554.68 kB` | `161.82 kB` | **Exceeds Rollup 500 kB raw warning threshold** (acceptable `161.82 kB` gzipped over wire, but monolithically loaded on initial route) |

---

## 6. Database Schema & Indexing Profile

1. **Composite indexes present (`backend/app/db/models.py`):**
   - `ix_analyses_created_at`, `ix_analyses_status_created_at`, `ix_analyses_input_type_created_at`, `ix_analyses_risk_tier_created_at`
   - `ix_analyses_sha256_input_type_status` (accelerates exact SHA-256 cache hits to `16.77 ms` p50)
   - `ix_extracted_locations_lat_lon`, `ix_extracted_locations_country_code`, `ix_extracted_locations_provenance`
   - `ix_module_results_analysis_id`, `ix_uploaded_file_metadata_sha256`
2. **Externalized binary storage:** Zero `LargeBinary` BLOB columns in PostgreSQL (`UploadedFileMetadata` stores external `storage_key` pointers only), preventing WAL bloat and keeping `GET /api/v1/analyses` queries lightweight (`35.48 ms` p50).
3. **Pooled DB configuration:** Configured via `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`, `DB_POOL_TIMEOUT_SECONDS=10`, `DB_POOL_RECYCLE_SECONDS=1800`, and `pool_pre_ping=True`.

---

## 7. Prioritized Performance Recommendations

1. **Medium Priority — Route-based Code Splitting on Frontend (`vite.config.ts` / `router.tsx`):** Lazy-load `GeographicalDashboardPage` (which bundles `leaflet` + `react-leaflet`) and `AboutProjectPage` / `AnalysisResultsPage` via `React.lazy`, or split vendor chunks via `build.rollupOptions.output.manualChunks` so initial `/` load stays well under the `500 kB` raw chunk threshold.
2. **Medium Priority — Optional Startup Model Warm-Up Hook for Production:** Cold first-call latency spikes (`7.73s` for NLP/Geo first init, `3.97s` for Vision/OCR first init) can be eliminated on production workers via an opt-in background warm-up flag after `/health/live` is ready, while preserving model-free startup in development/test.
3. **Low Priority — Pre-Aggregated Overview Stats Endpoint:** `OverviewDashboardFeature.tsx` currently issues up to `6`–`10` parallel `listAnalyses` requests (`page_size=1` count queries per `input_type` and `risk_tier`). Adding a dedicated `/api/v1/analyses/stats` SQL `GROUP BY` endpoint would reduce dashboard mount round-trips from `6–10` HTTP calls to `1`.
4. **Low Priority — Load Testing with Trained Checkpoints & PostgreSQL:** Once PyTorch/ONNX checkpoints are populated in `model_artifacts/registry.yaml`, re-benchmark p50/p95 inference latency under concurrent load against a live PostgreSQL instance to validate `TEXT_ANALYSIS_TIMEOUT_SECONDS=30`, `IMAGE_ANALYSIS_TIMEOUT_SECONDS=60`, and `VIDEO_ANALYSIS_TIMEOUT_SECONDS=120`.
