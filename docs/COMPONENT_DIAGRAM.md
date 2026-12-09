# Component & Database Diagrams

This document provides multi-level structural diagrams (C4 Context, Container, Internal Backend/AI Components, Frontend Component Tree, and PostgreSQL Entity-Relationship Model) along with a master ownership matrix.

---

## 1. C4 Level 1 — System Context Diagram

```mermaid
flowchart TD
    User["End User (Journalist / Researcher / Student)"] -->|"Uploads text, images, memes, screenshots, short videos via Browser"| System["Multimodal Misinformation Detection System"]
    System -->|"Geocodes ambiguous toponyms (1 req/s throttled fallback)"| Nominatim["OpenStreetMap Nominatim / Photon API"]
    System -->|"Loads street/terrain map tiles in Browser"| Tiles["OpenStreetMap / CartoDB Tile CDN"]
    Admin["FYP Team / Operator"] -->|"Updates registry.yaml & ONNX model weights"| System
```

---

## 2. C4 Level 2 — Container Diagram

```mermaid
flowchart TD
    SPA["React + TypeScript + Leaflet SPA (Container: frontend / Nginx)"] -->|"HTTPS REST JSON & Multipart Upload"| API["FastAPI API Server (Container: backend-api)"]
    SPA -->|"Fetches map tiles"| Tiles["OSM / CartoDB Tile Server"]

    API -->|"Reads & Writes Jobs, Reports, Geo Cache"| PG["PostgreSQL 16 Database (Container: postgres)"]
    API -->|"Writes Uploaded Media; Serves Static ELA/Thumbnails"| Store["Media & Artifacts Storage (Local Volume / S3)"]
    API -->|"Dispatches Async Analysis Tasks"| WRK["Async Inference Worker (Container: ai-worker)"]

    WRK -->|"Reads & Updates Job Status / Final Report"| PG
    WRK -->|"Reads Raw Media; Writes ELA & Flagged Frames"| Store
    WRK -->|"Loads Active ONNX / PyTorch Checkpoints"| Art["Model Artifacts Volume (model_artifacts/)"]
    WRK -->|"Throttled Fallback Query on Cache Miss"| ExtGeo["OSM Nominatim API"]
```

---

## 3. C4 Level 3 — Backend & AI Internal Component Diagram

```mermaid
flowchart TD
    subgraph BackendAPI["FastAPI Layer (backend/app/api/v1)"]
        R_An["analyses.py (POST /analyses, GET /analyses/id, Export)"]
        R_Hi["history.py (GET /history, DELETE /analyses/id)"]
        R_He["health.py (GET /health, Model Registry Status)"]
    end

    subgraph CoreDI["Core & Composition Root (backend/app/core)"]
        DI["dependencies.py (DI Container: Real vs USE_MOCK_AI)"]
        SEC["security.py (Magic Bytes, ffprobe, Rate Limiter)"]
        CFG["config.py (Pydantic Settings)"]
    end

    subgraph Services["Backend Services (backend/app/services)"]
        ORCH["AnalysisOrchestrator"]
        HIST["HistoryService"]
        STOR["MediaStorageService"]
        GADP["PostgresGeoCacheAdapter"]
        TASK["AsyncTaskRunner"]
    end

    subgraph DataLayer["Persistence (backend/app/db)"]
        AREP["AnalysisRepository"]
        GREP["GeoCacheRepository"]
    end

    subgraph Shared["Shared Interfaces (shared/interfaces)"]
        P_OCR["OCRServiceProtocol"]
        P_VIS["VisionServiceProtocol"]
        P_NLP["NLPServiceProtocol"]
        P_GEO["GeolocationServiceProtocol"]
        P_FUS["FusionServiceProtocol"]
    end

    subgraph AI["AI Inference Packages (ai/*/inference)"]
        S_OCR["PaddleOCRService (PaddleOCR + Cleaner + Dedup)"]
        S_VIS["VisionForensicsService (VideoSampler + ELA + EXIF + Face/Tamper)"]
        S_NLP["NLPAnalysisService (DeBERTa Fake-News + Bias + Explainer)"]
        S_GEO["GeolocationService (spaCy NER + Disambiguator + 3-Tier Chain)"]
        S_FUS["MultimodalFusionService (CLIP Consistency + ScoreAggregator)"]
        LOAD["ModelArtifactLoader (ai/base/model_loader.py)"]
    end

    R_An --> SEC
    R_An --> DI
    R_Hi --> DI
    DI --> ORCH
    DI --> HIST
    DI --> TASK

    ORCH --> STOR
    ORCH --> AREP
    ORCH --> P_OCR
    ORCH --> P_VIS
    ORCH --> P_NLP
    ORCH --> P_GEO
    ORCH --> P_FUS

    HIST --> AREP
    GADP --> GREP

    P_OCR -.->|"Implemented by"| S_OCR
    P_VIS -.->|"Implemented by"| S_VIS
    P_NLP -.->|"Implemented by"| S_NLP
    P_GEO -.->|"Implemented by"| S_GEO
    P_FUS -.->|"Implemented by"| S_FUS

    S_GEO -->|"Uses Injected"| GADP
    S_OCR --> LOAD
    S_VIS --> LOAD
    S_NLP --> LOAD
    S_FUS --> LOAD
```

---

## 4. Frontend Component Architecture Diagram (`frontend/src/`)

```mermaid
flowchart TD
    APP["App.tsx (Router + Query Client + Error Boundary)"] --> NAV["TopNavLayout + Global Probabilistic AI Disclaimer"]
    NAV --> P_AN["AnalyzePage"]
    NAV --> P_RP["ReportDetailPage"]
    NAV --> P_HI["HistoryPage"]

    P_AN --> UP["MultimodalDropzone (Text + Image/Meme/Screenshot/Video)"]
    P_AN --> VAL["ClientValidationBar (Size/MIME/300s Guard)"]
    P_AN --> STP["LiveAnalysisStepper (Polling Progress via useAnalysisPolling)"]

    P_RP --> VER["ExecutiveVerdictCard (Composite Risk Tier + Confidence + Modality Pills)"]
    P_RP --> NLP_C["NLPCredibilityPanel (Risk Score + Highlighted Evidence Spans)"]
    P_RP --> BIAS_C["MediaBiasGauge (Left/Center/Right + Loaded Language Score)"]
    P_RP --> OCR_C["ExtractedOCRPanel (Cleaned Text + Confidence + Raw Toggle)"]
    P_RP --> CV_C["VisualForensicsPanel (Tamper/Deepfake Score + EXIF Table + CLIP Check)"]
    CV_C --> ELA_C["ELAComparisonSlider (Original vs ELA Heatmap Toggle)"]
    CV_C --> VID_C["VideoKeyframeStrip (Suspicious Timestamps & Frame Thumbnails)"]
    P_RP --> MAP_C["GeospatialMapPanel (Leaflet Map + MarkerCluster + Provenance Legend)"]

    P_HI --> FLT["HistoryFilterBar (Search, Modality, Risk Tier)"]
    P_HI --> TBL["HistoryTable (Paginated Records + Open/Export/Delete Actions)"]
```

---

## 5. Database Entity-Relationship Diagram (PostgreSQL 16)

```mermaid
erDiagram
    ANALYSIS_JOBS ||--o| MEDIA_ARTIFACTS : "references optional input"
    ANALYSIS_JOBS ||--o{ EXTRACTED_LOCATIONS : "extracts zero or more"

    ANALYSIS_JOBS {
        uuid id PK
        varchar content_sha256 "Indexed for deduplication"
        varchar modality "text | image | meme | screenshot | video"
        varchar status "queued | processing_cv_ocr | processing_nlp_geo | fusing_report | completed | completed_partial | failed"
        text user_text "Original submitted text or caption"
        text combined_text "Merged user_text + cleaned_ocr_text"
        varchar overall_risk_tier "low | medium | high | insufficient_data"
        float overall_risk_score "0.0 - 1.0 composite indicator"
        jsonb report_payload "Full UnifiedAnalysisReport JSON"
        varchar error_message "Nullable failure detail"
        integer processing_ms "Total execution duration"
        timestamp created_at
        timestamp completed_at
    }

    MEDIA_ARTIFACTS {
        uuid id PK
        varchar storage_key "UUID-safe path or S3 key"
        varchar mime_type
        bigint file_size_bytes
        float duration_seconds "Nullable for images"
        varchar ela_artifact_key "Nullable generated ELA PNG path"
        jsonb frame_thumbnail_keys "Flagged video frame paths"
        jsonb exif_metadata "Sanitized camera/software/GPS tags"
        timestamp created_at
    }

    EXTRACTED_LOCATIONS {
        uuid id PK
        uuid analysis_id FK
        varchar surface_form "Raw mention e.g. Springfield"
        varchar resolved_name "Canonical e.g. Springfield, IL, US"
        varchar entity_type "GPE | LOC | FAC | EXIF_GPS"
        varchar provenance "user_text | ocr_text | exif_gps"
        float latitude
        float longitude
        varchar country_code
        float confidence
        text context_snippet
    }

    GEOCODING_CACHE {
        varchar normalized_query PK "Lowercased toponym + country hint"
        varchar resolved_name
        float latitude
        float longitude
        varchar country_code
        varchar admin_level
        varchar provider "geonamescache | nominatim"
        timestamp cached_at
    }
```

---

## 6. Master Component & Interface Reference Matrix

| Component | Monorepo Path | Owner | Consumes | Produces | Statefulness |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Analyses & History Routers** | `backend/app/api/v1/` | M3 | HTTP Multipart / Query Params | `202 JobStatus`, `200 UnifiedAnalysisReport`, `422` Errors | Stateless |
| **Security & Media Validator** | `backend/app/core/security.py` | M3 | Raw upload stream | Validated file metadata, SHA-256 hash, `ffprobe` duration | Stateless |
| **AnalysisOrchestrator** | `backend/app/services/analysis_orchestrator.py` | M3 | Protocols (`OCR`, `Vision`, `NLP`, `Geo`, `Fusion`) | Complete persisted job & locations | Stateless (DB-backed) |
| **MediaStorageService** | `backend/app/services/storage_service.py` | M3 | Byte streams, PNG artifacts | Storage keys & safe serving URLs | Disk / S3 backed |
| **PaddleOCRService** | `ai/ocr/inference/service.py` | M2 | Image path or sampled video frames | `OCRResult` (raw/cleaned text, boxes, confidences) | Singleton model |
| **VisionForensicsService** | `ai/vision/inference/service.py` | M2 | Image/video path + shared frames | `VisionResult` (ELA PNG, EXIF, deepfake, tamper) | Singleton models |
| **NLPAnalysisService** | `ai/nlp/inference/service.py` | M1 | Combined text (`user_text + ocr_text`) | `NLPResult` (credibility, bias, spans, status) | Singleton ONNX models |
| **GeolocationService** | `ai/geolocation/inference/service.py` | M1 | Text streams + EXIF GPS + `GeoCacheProtocol` | `GeoResult` (resolved pins + provenance) | Stateless (uses cache) |
| **MultimodalFusionService** | `ai/fusion/inference/service.py` | M1/M2/M3 | All 4 sub-reports + primary frame | `UnifiedAnalysisReport` + CLIP consistency | Singleton CLIP model |
| **React + Leaflet SPA** | `frontend/src/` | M4 | Backend REST JSON + static artifact URLs | Interactive dashboard, ELA slider, Leaflet map | Browser state |
