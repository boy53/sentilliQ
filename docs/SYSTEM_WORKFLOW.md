# System Workflow & End-to-End Data Flow

## 1. End-to-End Multimodal Data Flow Overview

Every user submission follows a deterministic **Validate -> Persist -> Extract (CV/OCR) -> Analyze (NLP/Geo) -> Fuse -> Render** lifecycle:

1. **Synchronous Ingestion & Guardrails**: The API immediately validates payload size, true MIME magic bytes, and video duration (`ffprobe`), computes a `SHA-256` content hash for deduplication, persists an initial `queued` record in PostgreSQL, and returns `202 Accepted` (`job_id`) so HTTP connections never time out.
2. **Upstream Media Extraction (`CV & OCR`)**: For visual submissions, Member 2's modules execute first because extracted OCR text and EXIF GPS coordinates are required inputs for Member 1's NLP and Geospatial pipelines. For videos, a **single-pass keyframe sampler** decodes `1 fps` (capped at `30` frames) once and shares those frames across Vision and OCR.
3. **Downstream Semantic & Spatial Analysis (`NLP & Geo`)**: Cleaned OCR text merges with any user-submitted caption/article text. If the combined text passes the `≥ 15` alphabetic token guardrail, NLP computes misinformation risk, media bias, and sentence attributions. Simultaneously, Geolocation extracts entities (`GPE`, `LOC`, `FAC`), merges EXIF GPS, and resolves coordinates via the 3-tier cache/geocoder chain.
4. **Multimodal Fusion & Persistence**: `MultimodalFusionService` computes optional CLIP image-text consistency, calculates the transparent weighted composite risk tier while preserving all independent module scores and partial statuses, writes the final `UnifiedAnalysisReport` to PostgreSQL, and serves it to the React + Leaflet UI.

---

## 2. Complete End-to-End Sequence Diagram

```mermaid
sequenceDiagram
    participant U as "React + Leaflet UI (M4)"
    participant API as "FastAPI Analyses Router (M3)"
    participant SEC as "Security & Media Validator (M3)"
    participant DB as "PostgreSQL + Media Store (M3)"
    participant WRK as "Async Worker & Orchestrator (M3)"
    participant CV as "Vision & OCR Services (M2)"
    participant NLP as "NLP & Geo Services (M1)"
    participant FUS as "Multimodal Fusion Service"

    U->>API: "POST /api/v1/analyses (text, file, modality_hint)"
    API->>SEC: "Validate magic bytes, size cap, ffprobe duration <= 300s"
    SEC-->>API: "ValidatedMediaMetadata + content_sha256"
    API->>DB: "Check SHA-256 cache; if miss, store artifact & create queued job"
    DB-->>API: "job_id (status: queued)"
    API-->>U: "202 Accepted (job_id, poll_url)"

    WRK->>DB: "Mark status = processing_cv_ocr"
    alt "Input contains Image, Meme, Screenshot, or Video"
        WRK->>CV: "Sample frames (if video: 1 fps, max 30 frames)"
        par "Parallel / Shared-Frame Extraction"
            CV->>CV: "OCRService: PaddleOCR + >=0.65 filter + UI clean + fuzzy dedup"
        and
            CV->>CV: "VisionService: ELA PNG + EXIF GPS + Face Deepfake + Tamper"
        end
        CV-->>WRK: "OCRResult + VisionResult + stored ELA/frame artifact URLs"
    end

    WRK->>DB: "Mark status = processing_nlp_geo"
    WRK->>NLP: "Combine user_text + cleaned_ocr_text; check >=15 token guardrail"
    par "Semantic & Spatial Inference"
        NLP->>NLP: "NLPService: DeBERTa Fake-News + Bias + Loaded-Language Spans"
    and
        NLP->>NLP: "GeoService: spaCy NER + DB Cache -> GeoNames -> Nominatim + EXIF GPS"
    end
    NLP-->>WRK: "NLPResult + GeoResult"

    WRK->>DB: "Mark status = fusing_report"
    WRK->>FUS: "Fuse (OCRResult, VisionResult, NLPResult, GeoResult, primary_frame)"
    FUS->>FUS: "Compute CLIP image-text similarity + transparent weighted verdict"
    FUS-->>WRK: "UnifiedAnalysisReport"
    WRK->>DB: "Persist report JSONB + extracted_locations; status = completed"

    loop "Polling every 1.5s until terminal state"
        U->>API: "GET /api/v1/analyses/{job_id}"
        API->>DB: "Fetch job status / completed report"
        DB-->>API: "JobStatusResponse / UnifiedAnalysisReport"
        API-->>U: "200 OK (Render progress stepper or full Dashboard + Leaflet Map)"
    end
```

---

## 3. Modality-Specific Pipeline Branching

The orchestrator inspects the validated submission modality and executes only the required branches, skipping irrelevant models to save latency and RAM:

```mermaid
flowchart TD
    IN["Validated Submission (Text and/or Media File)"] --> TYPE{"Check Modality"}

    TYPE -->|"News Text Only"| T1["Skip Storage, OCR, Vision & CLIP"]
    T1 --> T2["Check >= 15 Alphabetic Tokens"]
    T2 -->|"Pass"| T3["Run NLP (Fake-News + Bias + Spans) & Geo NER"]
    T2 -->|"Fail (< 15 tokens)"| T4["NLP = insufficient_text; Run Geo NER if entities exist"]
    T3 --> FUSE["Multimodal Fusion Aggregator"]
    T4 --> FUSE

    TYPE -->|"Image / Meme / Screenshot"| I1["Store Media Artifact (UUID)"]
    I1 --> I2["Run PaddleOCR + UI-Chrome Cleaner"]
    I1 --> I3["Run ELA Heatmap + EXIF GPS + Tamper/Synthetic + Face Deepfake"]
    I2 --> MERGE["Merge user_text + cleaned_ocr_text"]
    I3 --> MERGE
    MERGE --> N1["Run NLP (with 15-token guardrail) & Geo (NER + EXIF GPS)"]
    N1 --> CLIP1["Run CLIP Consistency (Primary Image vs. Combined Text)"]
    CLIP1 --> FUSE

    TYPE -->|"Short Video (<= 300s, <= 50MB)"| V1["ffprobe Check + Single-Pass 1 fps Sampler (Max 30 Frames)"]
    V1 --> V2["Keyframe PaddleOCR + >= 0.85 Cross-Frame Fuzzy Deduplication"]
    V1 --> V3["Per-Frame Face Crop + Deepfake Top-K Pooling + Keyframe Tamper"]
    V2 --> MERGE_V["Merge user_text + deduplicated_ocr_text"]
    V3 --> MERGE_V
    MERGE_V --> N2["Run NLP (with 15-token guardrail) & Geo NER"]
    N2 --> CLIP2["Run CLIP Consistency (Median/Representative Frame vs. Text)"]
    CLIP2 --> FUSE

    FUSE --> OUT["Persist UnifiedAnalysisReport & Extracted Locations in PostgreSQL"]
```

---

## 4. Job Lifecycle State Machine & Graceful Degradation

### 4.1 Job State Transitions

```mermaid
flowchart LR
    Q["queued"] --> V["validating"]
    V -->|"Validation Error"| FL["failed"]
    V -->|"Text Only"| NG["processing_nlp_geo"]
    V -->|"Image / Video"| CO["processing_cv_ocr"]
    CO --> NG
    NG --> FS["fusing_report"]
    FS -->|"All Modules OK"| CP["completed"]
    FS -->|"Non-Fatal Sub-Module Warning"| PT["completed_partial"]
    CO -->|"Unhandled Fatal Error"| FL
    NG -->|"Unhandled Fatal Error"| FL
```

### 4.2 Partial-Failure & Edge-Case Degradation Rules

A non-fatal limitation in one modality **must never crash the entire analysis**. Every sub-report carries an explicit `status` enum (`completed`, `partial`, `not_applicable`, `insufficient_text`, `failed`):

| Condition Encountered | Affected Sub-Module | Recorded Module Status | Downstream & UI Behavior |
| :--- | :--- | :--- | :--- |
| Combined text has `< 15` alphabetic tokens (e.g., textless photo) | `NLPResult` | `insufficient_text` | Skips fake-news/bias classifiers; fusion excludes NLP weight and UI shows neutral `"Insufficient text for linguistic analysis"` badge. |
| Zero human faces detected in image or video frames | `VisionResult.deepfake` | `not_applicable` | Sets `faces_detected = 0`; tampering/ELA/EXIF still run normally and UI hides deepfake gauge with `"No faces detected"`. |
| EXIF metadata stripped (standard on WhatsApp/X downloads) | `VisionResult.exif` | `completed` (`exif_present: false`) | Treated as normal social-media behavior—not penalized as tampering. |
| Nominatim rate-limited (`429`) or offline | `GeoResult` | `partial` | Resolves known places via PostgreSQL cache + `geonamescache`; marks unresolved obscure names as `unresolved` without failing job. |
| Zero geographic entities found in text/OCR/EXIF | `GeoResult` | `not_applicable` | Returns empty `locations: []`; Leaflet map renders clean empty state (`"No geographical references detected"`). |
| Magic-byte mismatch or video `> 300s` / `> 50MB` | Ingestion | `422` / `failed` | Rejected synchronously before queueing; zero worker resources consumed. |

---

## 5. Concrete Data Flow Walkthrough (Sample Viral Meme Scenario)

To illustrate how contracts transform across boundaries, consider a user uploading a **viral meme image** (`riot_meme.jpg`) with an optional caption: `"Breaking protests erupt in Springfield tonight!"`.

1. **Ingestion (`POST /api/v1/analyses`)**:
   - Server verifies JPEG magic bytes (`FF D8 FF`), computes `content_sha256`, stores `media/raw/<uuid>.jpg`, creates job `job_id = "a1b2..."` (`status: "queued"`), and returns `202 Accepted`.
2. **OCR Service (`OCRResult`)**:
   - `PaddleOCR` extracts `"BREAKING: CURFEW DECLARED DOWNTOWN SPRINGFIELD"` (`avg_confidence: 0.91`), strips a watermark timestamp `"10:42 PM"`, and outputs `cleaned_ocr_text`.
3. **Vision Service (`VisionResult`)**:
   - `ELAAnalyzer` generates `media/ela/<uuid>_ela.png`.
   - `EXIFInspector` finds stripped camera EXIF (`exif_present: false`, `gps: null`).
   - `FaceDetector` detects `0` faces (`deepfake.status = "not_applicable"`).
   - `TamperPredictor` returns `manipulation_score: 0.18` (`Low`).
4. **NLP Service (`NLPResult`)**:
   - Merged text (`"Breaking protests erupt in Springfield tonight! BREAKING: CURFEW DECLARED DOWNTOWN SPRINGFIELD"`) has `13` tokens (`< 15` threshold) OR if user pasted a 25-word caption alongside it, passes threshold and outputs `credibility_risk: 0.74 (High)`, `bias_label: "Right"` (or `"Center"`), `sensationalism: 0.88`, and highlights `"CURFEW DECLARED"` as top evidence span.
5. **Geolocation Service (`GeoResult`)**:
   - `spaCy` extracts `GPE: "Springfield"` (`source: "ocr_text"`). Disambiguator flags ambiguity (multiple US cities named Springfield) and resolves highest-prior match with `confidence: 0.58`, `ambiguity_note: "Multiple matches; defaulted to Springfield, IL"`, `lat: 39.7817, lon: -89.6501`.
6. **Fusion & Persistence (`UnifiedAnalysisReport`)**:
   - `CLIPConsistency` checks `riot_meme.jpg` against the merged claim (`similarity: 0.21`, flagging `out_of_context_warning: true` if image depicts an unrelated daytime crowd).
   - `ScoreAggregator` stores the unified JSONB report + `EXTRACTED_LOCATIONS` rows in PostgreSQL.
   - React renders the Executive Risk card, ELA slider, OCR text block, highlighted NLP spans, and the Leaflet marker in Springfield with provenance badge `OCR + User Text`.
