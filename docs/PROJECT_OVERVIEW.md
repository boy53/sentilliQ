# Project Overview — Multimodal AI-Powered Fake News and Misinformation Detection System

## 1. Project Summary & Core Objective

This Final Year Project (FYP) delivers a **Multimodal AI-Powered Fake News and Misinformation Detection System** exposed through a modern web application. Users can submit **news text, standard images, memes, social-media screenshots, and short videos** for automated, multi-layered credibility inspection.

Rather than claiming to operate as an infallible real-time "truth oracle," the system functions as an **explainable multimodal intelligence and forensic indicator platform**. It decomposes every submission into verifiable signals across four complementary pillars:

1. **Natural Language Processing (NLP)**: Estimates linguistic misinformation risk, sensationalism/clickbait patterns, ideological media bias (Left / Center / Right), and loaded-language framing, surfacing the specific sentences that contributed to the verdict.
2. **Computer Vision (CV) & Optical Character Recognition (OCR)**: Extracts embedded text from memes, screenshots, and video keyframes; detects visual tampering (Error Level Analysis, EXIF anomalies, synthetic/manipulated imagery); and scores sampled human faces for deepfake indicators.
3. **Cross-Modal Consistency**: Measures semantic alignment between submitted/extracted text and visual media to flag out-of-context ("cheapfake") pairings.
4. **Geospatial Intelligence**: Extracts geographical references (`GPE`, `LOC`, `FAC`) from both user-supplied text and OCR-extracted text, resolves ambiguities, merges EXIF GPS coordinates when present, and plots all spatial claims on an interactive Leaflet map.

All modules are orchestrated by a **FastAPI** backend, persisted in **PostgreSQL** for auditability and history retrieval, and rendered in a responsive **React + Leaflet** dashboard.

---

## 2. Input Modalities & Capability Matrix

Different submission types activate different combinations of the analytical pipeline:

| Input Modality | OCR Extraction | NLP Fake-News & Bias | CV Forensics (ELA / EXIF / Tamper) | Video Keyframe & Face Deepfake | Cross-Modal CLIP Check | Geospatial NER + Map |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **News Text** | Skipped | Active (Full article / claim) | Skipped | Skipped | Skipped | Active (`user_text`) |
| **Standard Image** | Conditional (if text overlay exists) | Active (if caption or OCR ≥ 15 tokens) | Active (ELA + EXIF + Synthetic/Tamper) | Active if human face detected | Active (vs. caption/OCR) | Active (`user_text` + `ocr_text` + EXIF GPS) |
| **Meme** | Active (Stylized/multi-region text) | Active (on cleaned OCR + caption) | Active (Tamper / Synthetic check) | Active if human face detected | Active (Meme image vs. text) | Active (`ocr_text` + `user_text`) |
| **Social Screenshot** | Active (UI-chrome filtered) | Active (on extracted post body) | Active (Metadata + Tamper check) | Active if human face detected | Active (if embedded media exists) | Active (`ocr_text` + `user_text`) |
| **Short Video (≤ 60s)** | Active (1 fps keyframes + fuzzy dedup) | Active (on deduplicated OCR + caption) | Active (Keyframe synthetic/tamper check) | Active (Per-frame face crop + temporal score) | Active (Representative frames vs. text) | Active (`ocr_text` + `user_text`) |

---

## 3. End-to-End System Architecture

The system follows a **modular, contract-driven, asynchronous-capable service architecture** so heavy CV/video tasks never block interactive UI responsiveness.

```mermaid
flowchart TD
    UI["React + TypeScript + Leaflet Frontend (Member 4)"] -->|"HTTPS / REST JSON & Multipart"| API["FastAPI API Gateway & Job Orchestrator (Member 3)"]
    API -->|"Read / Write Reports & Geo Cache"| DB["PostgreSQL Database (Member 3)"]
    API -->|"Store Uploaded Media & ELA Artifacts"| Store["Local / Object Media Store (Member 3)"]

    API -->|"Dispatch Media Payload"| CV["CV & OCR Engine (Member 2)"]
    CV -->|"Keyframe Sampler (1 fps, max 30 frames)"| Deepfake["Face Crop & Deepfake / Tamper Models (Member 2)"]
    CV -->|"PaddleOCR + Fuzzy Deduplication"| OCR["Normalized OCR Text & BBoxes (Member 2)"]
    CV -->|"ELA Heatmap + EXIF GPS"| Forensics["Visual Forensics Artifacts (Member 2)"]

    OCR -->|"Cleaned OCR Text + User Caption"| NLP["NLP Credibility & Media-Bias Engine (Member 1)"]
    OCR -->|"Combined Text Stream"| Geo["Geoparsing NER & Disambiguation (Member 1)"]
    Forensics -->|"EXIF GPS Coordinates"| Geo
    CV -->|"Image Embedding + Claim Text"| CLIP["Cross-Modal CLIP Consistency (Member 2 / 1)"]

    NLP -->|"Structured JSON Result"| Agg["Multimodal Aggregator (Member 3)"]
    Deepfake -->|"Structured JSON Result"| Agg
    Forensics -->|"Structured JSON Result"| Agg
    CLIP -->|"Similarity Score"| Agg
    Geo -->|"Resolved Coordinates & Provenance"| Agg

    Agg -->|"Persist UnifiedAnalysisReport"| DB
    DB -->|"Paginated History & Map GeoJSON"| UI
```

### Execution Paths

1. **Fast Path (Text-Only Submissions)**:
   - Validated by FastAPI (`50–10,000` characters).
   - Routed directly to Member 1's NLP and Geoparsing pipeline; completes synchronously or via fast background task in under 3 seconds.
2. **Async Job Path (Images, Memes, Screenshots, Short Videos)**:
   - FastAPI validates magic bytes, file size, and video duration (`ffprobe`), computes a SHA-256 content hash to check for cached identical submissions, stores the media safely with a UUID key, and returns `202 Accepted` with a `job_id`.
   - The background worker runs **Member 2's CV/OCR pipeline first** (because OCR output and EXIF GPS are upstream inputs to Member 1), passes combined text + EXIF GPS to **Member 1's NLP/Geospatial pipeline**, executes the cross-modal consistency check, and writes a unified `UnifiedAnalysisReport` to PostgreSQL.
   - The React frontend polls `GET /api/v1/analyses/{job_id}` (or subscribes to status updates) and renders progressive module states until completion.

---

## 4. Cross-Module Integration Dependencies

The project succeeds or fails on clean handoffs between the four streams. The sequence below defines the exact runtime dependency chain:

```mermaid
sequenceDiagram
    participant U as "React + Leaflet UI (M4)"
    participant B as "FastAPI + PostgreSQL (M3)"
    participant C as "CV & OCR Engine (M2)"
    participant N as "NLP & Geospatial Engine (M1)"

    U->>B: "POST /api/v1/analyses (text, file, modality_hint)"
    B->>B: "Validate magic bytes, size, duration, SHA-256 cache check"
    B-->>U: "202 Accepted (job_id, status: queued)"

    B->>C: "Process media (image / meme / screenshot / video)"
    Note over C: "Videos: sample 1 fps (max 30 frames) -> face deepfake + OCR"
    C->>C: "Run PaddleOCR, strip UI chrome, fuzzy-deduplicate frames"
    C->>C: "Generate ELA heatmap, extract EXIF GPS, score tamper/deepfake"
    C-->>B: "CVResult (ocr_text, ela_url, exif_gps, manipulation_scores, frame_flags)"

    B->>N: "Analyze (user_text, ocr_text, exif_gps)"
    Note over N: "Guardrail: if combined tokens < 15, return Insufficient Text"
    N->>N: "Run DeBERTa Fake-News + Media-Bias + Loaded-Language spans"
    N->>N: "Run spaCy NER (GPE/LOC/FAC) + disambiguation + Geo Cache/Nominatim"
    N-->>B: "NLPGeoResult (credibility, bias, spans, resolved_locations)"

    B->>B: "Compute CLIP cross-modal similarity & UnifiedAnalysisReport"
    B->>B: "Persist report + locations to PostgreSQL"
    U->>B: "GET /api/v1/analyses/{job_id}"
    B-->>U: "200 OK (Complete Report + Map Coordinates + Artifact URLs)"
```

### Explicit Interface Contract Matrix

| Upstream Producer | Downstream Consumer | Data / Artifact Passed | Blocking Dependency? |
| :--- | :--- | :--- | :--- |
| **M3 (FastAPI Ingestion)** | **M2 (CV & OCR)** | Validated file path, MIME type, SHA-256 hash, modality hint | Yes — M2 only processes validated files |
| **M2 (Video Sampler)** | **M2 (Deepfake & OCR)** | Sampled keyframe list (`1 fps`, capped at `24–30` frames) with timestamps | Yes — prevents decoding video twice |
| **M2 (OCR + Cleaner)** | **M1 (NLP Classifiers)** | Cleaned `ocr_text`, per-region confidence, token count | Yes — meme/screenshot/video NLP depends on OCR |
| **M2 (OCR + EXIF)** | **M1 (Geospatial Engine)** | `ocr_text` + optional `exif_gps {lat, lon}` | Yes — unifies visual and textual spatial signals |
| **M2 (Visual Encoder) + M1 (Text)** | **M3 (Aggregator)** | Image embedding / primary frame + claim text for CLIP score | Soft — skipped gracefully if no text or image exists |
| **M1 & M2 Modules** | **M3 (Aggregator + DB)** | Typed Pydantic sub-reports (`NLPResult`, `GeoResult`, `CVResult`, `OCRResult`) | Yes — enforced via shared `schemas.py` contract |
| **M3 (FastAPI REST API)** | **M4 (React + Leaflet)** | OpenAPI v3 JSON schema, `UnifiedAnalysisReport`, static ELA/frame URLs | Yes — M4 builds against frozen Week-2 OpenAPI spec |

---

## 5. Team Responsibilities & Ownership Matrix

| Team Member | Primary Domain | Core Deliverables | Key Integration Touchpoints |
| :--- | :--- | :--- | :--- |
| **Member 1** | **NLP & Geolocation** | Fake-news classification model, media-bias (Left/Center/Right) + loaded-language model, explainable sentence attribution, spaCy NER geoparsing, toponym disambiguation, geocoding cache service | Consumes `user_text + cleaned_ocr_text` and `exif_gps` from M2/M3; outputs typed `NLPResult` and `GeoResult` JSON to M3 |
| **Member 2** | **Computer Vision & OCR** | PaddleOCR pipeline (meme/screenshot/video keyframes), fuzzy cross-frame text deduplication, ELA heatmap generator, EXIF/GPS extractor, fine-tuned image manipulation & face-crop video deepfake classifier, CLIP cross-modal checker | Consumes validated media files from M3; produces `CVResult` & `OCRResult` + artifact images (ELA, flagged frame thumbnails) for M3/M4 |
| **Member 3** | **Backend & Cloud** | FastAPI service, Pydantic v2 OpenAPI contracts, async background worker, multimodal score aggregator with partial-failure resilience, PostgreSQL schema + Alembic migrations, media storage, Docker Compose & cloud deployment | Owns shared contracts (`schemas.py`), orchestrates M1 & M2 inference pipelines, serves APIs consumed by M4 |
| **Member 4** | **Frontend & Documentation** | React + TypeScript + Tailwind SPA, multimodal drag-and-drop uploader, live job status polling, modular explainability dashboard, Leaflet interactive map with clustered/provenance pins, PostgreSQL history explorer, FYP thesis & user/API docs | Consumes M3 REST endpoints & static artifact URLs; collaborates with M1/M2/M3 on explainability visual cues and evaluation metrics in docs |

---

## 6. 14-Week Scope Guardrails

To guarantee a production-grade, well-evaluated delivery within **14 weeks**, the following scope boundaries apply from Day 1:

- **Language Scope**: **English-only** text and OCR processing.
- **Video Constraints**: Short clips capped at **≤ 60 seconds** and **≤ 50 MB**, analyzed via **1 fps keyframe sampling (max 24–30 frames)** rather than full temporal 3D-CNN video streams or audio/lip-sync deepfake modeling.
- **Submission Mechanism**: Direct text paste and local file upload (images, memes, screenshots, short videos). Brittle live scraping of anti-bot social platforms (X, Instagram, TikTok, Facebook) is excluded.
- **Truth Framing**: Claims are scored using **linguistic credibility patterns, media-bias framing, visual manipulation forensics, and cross-modal consistency**—not presented as automated real-time breaking-news fact verification.
- **Geolocation Scope**: Location extraction relies on **NER geoparsing (text + OCR) and EXIF GPS metadata**, not GeoGuessr-style pixel-only landmark/terrain prediction.
