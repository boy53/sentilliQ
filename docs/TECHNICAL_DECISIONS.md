# Technical & Architecture Decision Records (ADRs)

This document records the foundational architectural decisions governing the **Multimodal AI-Powered Fake News and Misinformation Detection System**. Each decision optimizes for a **4-person team delivering a reliable, independently testable system within 14 weeks**.

---

## ADR-001: Modular Monorepo & Modular Monolith Backend over Distributed Microservices

- **Status**: Accepted
- **Context**: Four developers work concurrently across NLP/Geo, CV/OCR, Backend/Cloud, and Frontend. A polyrepo creates cross-repo versioning friction, while splitting NLP, CV, OCR, Geo, and Gateway into separate gRPC/HTTP microservices introduces network serialization overhead, distributed tracing complexity, and deployment fragility.
- **Decision**: Adopt a **single modular monorepo** (`multimodal-misinformation-system/`) with strict package boundaries (`shared/`, `ai/`, `backend/`, `frontend/`) and a **modular monolith backend** that can optionally run the async worker in a separate container built from the exact same image.
- **Alternatives Rejected**:
  - *Multi-repo microservices (5 separate FastAPI services + Kafka)*: Excessive DevOps overhead for a 14-week FYP; slows integration debugging.
  - *Flat single-package FastAPI app*: Causes tight coupling and circular imports between ML models and DB/routes.
- **Consequences**:
  - (+) Shared Pydantic contracts enforce instant compile/test-time validation across all streams.
  - (+) Simple `docker compose up` onboarding and atomic PRs when schemas evolve.
  - (-) Requires CI import-linting (`import-linter`) so developers respect package boundaries.

---

## ADR-002: Physical Separation of `ai/<domain>/inference` and `ai/<domain>/training` with Manifest Registry

- **Status**: Accepted
- **Context**: Fine-tuning workflows rely on heavy dependencies (`datasets`, experiment loggers, augmentations, notebook helpers) and produce rapidly iterating checkpoints. Mixing training scripts into production backend imports bloats Docker images and risks breaking live inference during experimentation.
- **Decision**: Physically isolate `ai/<domain>/training/` from `ai/<domain>/inference/`, and decouple checkpoint paths from Python code using `model_artifacts/registry.yaml`.
- **Alternatives Rejected**:
  - *Hardcoding HuggingFace Hub IDs or local `.pt` paths inside FastAPI services*: Couples model experimentation to backend releases and forces runtime internet downloads.
- **Consequences**:
  - (+) Slim production Docker containers containing only inference dependencies.
  - (+) Seamless Week-6 baseline to Week-10 fine-tuned model replacement via YAML update + checksum verification.

---

## ADR-003: Protocol-Based Dependency Injection & Deterministic `USE_MOCK_AI` Mode

- **Status**: Accepted
- **Context**: Backend routes, PostgreSQL persistence, and React UI cannot wait for Member 1 and Member 2 to finish training models before testing end-to-end flows.
- **Decision**: Define `typing.Protocol` interfaces for every AI domain in `shared/interfaces/`. Wire concrete vs. deterministic mock implementations in FastAPI's composition root (`backend/app/core/dependencies.py`) controlled by `USE_MOCK_AI=true|false`.
- **Alternatives Rejected**:
  - *Direct imports of `ai.nlp.service` inside FastAPI route handlers*: Blocks backend/frontend tests unless multi-gigabyte ML models are loaded into RAM.
- **Consequences**:
  - (+) Backend integration suite runs in seconds without GPU or model downloads.
  - (+) Contract tests verify that both `Real*Service` and `Mock*Service` return identical Pydantic schemas.

---

## ADR-004: Shared Pydantic v2 Contracts (`shared/contracts`) & Zero-Sibling-Import DAG

- **Status**: Accepted
- **Context**: In multimodal pipelines, OCR feeds NLP and Geolocation, and EXIF feeds Geolocation. If `ai/nlp` imports `ai/ocr` or `ai/geolocation` imports `backend/app/db`, circular dependencies and team bottlenecks emerge immediately.
- **Decision**: All inter-module data structures live in zero-dependency `shared/contracts/` (Pydantic v2), and `AnalysisOrchestrator` mediates every cross-module handoff. Sibling `ai/*` packages are forbidden from importing each other or `backend.*` (including DB access, which uses injected `GeocodingCacheProtocol`).
- **Alternatives Rejected**:
  - *Chaining AI services directly (`NLPService` calling `OCRService` internally)*: Hides execution stages from job status tracking and prevents independent unit testing.
- **Consequences**:
  - (+) Clean, acyclic dependency graph enforced automatically in CI.
  - (+) Pydantic schemas automatically generate `openapi.json`, keeping TypeScript frontend types aligned.

---

## ADR-005: Asynchronous Job Queue & HTTP Polling (`202 Accepted`) over Synchronous Requests

- **Status**: Accepted
- **Context**: Short video analysis (`≤ 300s` cap, `30` sampled frames across OCR + face detection + deepfake scoring + NLP + Geo) takes `15–75 seconds`, exceeding standard HTTP proxy/browser timeouts (`30s`) and blocking FastAPI worker threads.
- **Decision**: `POST /api/v1/analyses` validates inputs synchronously, persists a `queued` job, dispatches execution to a background worker, and immediately returns `202 Accepted` with `job_id`. The React UI polls `GET /api/v1/analyses/{job_id}` every `1.5s` to display live stage progress.
- **Alternatives Rejected**:
  - *Synchronous `POST` waiting for completion*: Triggers `504 Gateway Timeout` on cloud reverse proxies during video inference.
  - *WebSockets / SSE*: Adds stateful connection management and proxy reconnect complexity with negligible UX benefit over simple polling for 5–45s jobs.
- **Consequences**:
  - (+) Zero HTTP timeouts on media/video uploads and instant UI feedback via stage progress stepper.
  - (+) Clean migration path from in-process background runner to a separate Redis/ARQ worker container without changing API contracts.

---

## ADR-006: Single-Pass Shared Video Keyframe Extraction (`1 fps`, Cap `30` Frames)

- **Status**: Accepted
- **Context**: Both Video Deepfake Detection and Video Keyframe OCR need sampled frames from uploaded `.mp4`/`.webm` clips. Decoding video twice wastes I/O and CPU, while analyzing all `30 fps` (`1,800` frames per minute) causes severe latency and OOM failures.
- **Decision**: `VideoFrameSampler` decodes each video **once** at `1 fps` (hard-capped at `30` keyframes) into a bounded in-memory/temp frame list shared across `VisionForensicsService` and `PaddleOCRService`. OCR applies cross-frame fuzzy deduplication (`≥ 0.85` similarity) before NLP handoff.
- **Alternatives Rejected**:
  - *Full-FPS decoding or independent sampling inside OCR and Vision*: Multiplies compute cost by `30x–60x` with minimal added signal for short news/social clips.
- **Consequences**:
  - (+) Bounded, predictable upper limit on video memory and runtime (`NFR-PERF-03`).
  - (-) Fast sub-second visual flashes between 1-second intervals are intentionally out of scope.

---

## ADR-007: ONNX Runtime as Default Production Inference Engine

- **Status**: Accepted
- **Context**: Loading PyTorch checkpoints for DeBERTa, RoBERTa, EfficientNet/ConvNeXt, CLIP, and PaddlePaddle simultaneously can easily exceed cloud CPU VM RAM limits or require costly dedicated GPU instances (`RISK-08`).
- **Decision**: Fine-tune models in PyTorch on Colab/Kaggle/university GPUs, then export finalized weights to **ONNX (`onnxruntime`)** for unified production serving (`model_artifacts/registry.yaml`), retaining PyTorch loading as a config-switched fallback during experimentation.
- **Alternatives Rejected**:
  - *Dedicated cloud GPU hosting (e.g., AWS `g4dn.xlarge` 24/7)*: Cost-prohibitive (`> \$350 USD/month`) for a student FYP budget.
- **Consequences**:
  - (+) Cuts runtime memory footprint and accelerates CPU inference by `2x–3x`.
  - (-) Requires an explicit `export_onnx.py` verification step in Phase 3 to guarantee numerical parity (`±1e-4`) with PyTorch checkpoints.

---

## ADR-008: Hybrid Relational + JSONB PostgreSQL Persistence with Externalized Media Storage

- **Status**: Accepted
- **Context**: Analysis reports contain deeply nested, modality-dependent payloads (optional ELA maps, optional video frame strips, variable NLP spans), while History filtering and Leaflet map queries require fast indexed lookups by `modality`, `risk_tier`, `content_sha256`, and `lat/lon`.
- **Decision**: Store indexed query columns (`id`, `content_sha256`, `modality`, `status`, `overall_risk_tier`, `created_at`) plus full `report_payload` as `JSONB` in `ANALYSIS_JOBS`, normalize spatial pins into `EXTRACTED_LOCATIONS`, and store binary media/ELA PNGs outside PostgreSQL via `MediaStorageProtocol` (local Docker volume or S3-compatible bucket).
- **Alternatives Rejected**:
  - *Storing raw images/videos as PostgreSQL `BYTEA` blobs*: Bloats database backups and degrades query cache performance.
  - *Adding MongoDB alongside PostgreSQL*: Unnecessary dual-database maintenance when PostgreSQL `JSONB` natively handles structured report payloads.
- **Consequences**:
  - (+) Single database technology (`PostgreSQL 16`) handles relational integrity, SHA-256 deduplication, geocoding cache, and flexible JSONB reports.

---

## ADR-009: Three-Tier Geocoding Resolution Chain (DB Cache -> Offline GeoNames -> Throttled Nominatim)

- **Status**: Accepted
- **Context**: OpenStreetMap Nominatim strictly enforces `1 req/sec` and blocks bursts (`HTTP 429`), while repeated or common mentions (`"Washington"`, `"London"`, `"Gaza"`) appear constantly across news claims.
- **Decision**: `GeolocationService` resolves extracted toponyms through a strict three-tier chain: (1) PostgreSQL `GEOCODING_CACHE` via injected `GeocodingCacheProtocol`, (2) offline `geonamescache` dictionary with context-aware country/admin disambiguation, and (3) `1.1s`-throttled Nominatim/Photon API call (capped at `10` new queries per job), persisting hits back to `GEOCODING_CACHE`.
- **Alternatives Rejected**:
  - *Uncached live Nominatim calls for every entity*: Guaranteed HTTP `429` bans during demos and high latency.
  - *Paid commercial geocoding APIs (Google Maps Geocoding)*: Requires credit-card billing and API keys not needed for academic scope.
- **Consequences**:
  - (+) Instant, zero-network resolution for previously seen or major global cities; gracefully marks uncached offline misses as `unresolved` (`status: "partial"`).

---

## ADR-010: Transparent Rule-Weighted Fusion Preserving Independent Modality Verdicts

- **Status**: Accepted
- **Context**: Multimodal inputs vary widely—a submission might be text-only, a textless photo, or an authentic photo with a fake caption ("cheapfake"). An opaque black-box meta-classifier struggles with missing modalities and hides *why* an item was flagged.
- **Decision**: `ScoreAggregator` combines available modality scores using transparent, documented weights (renormalized dynamically when a modality is `not_applicable` or `insufficient_text`) and always returns every independent sub-module verdict, confidence, and evidence artifact in `UnifiedAnalysisReport`.
- **Alternatives Rejected**:
  - *End-to-end multimodal neural fusion network trained across all 5 modalities*: Requires large aligned text+image+video+OCR+geo datasets that do not exist publicly and destroys per-module explainability.
- **Consequences**:
  - (+) High transparency for end users and FYP evaluators; handles missing modalities and partial failures cleanly without retraining when individual models improve.
