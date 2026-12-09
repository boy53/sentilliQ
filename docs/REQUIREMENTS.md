# System Requirements Specification

## 1. Prioritization Key (MoSCoW)

Every requirement is scoped for a **4-person team over 14 weeks**:

- **Must Have (`Must`)**: Mandatory for Final Year Project defense and minimum viable multimodal system.
- **Should Have (`Should`)**: High-value feature targeted for full completion unless an emergency descoping trigger occurs.
- **Could Have (`Could`)**: Stretch enhancement implemented only if core milestones complete ahead of schedule.
- **Won't Have (`Won't`)**: Explicitly excluded from the 14-week scope to protect delivery quality.

---

## 2. Functional Requirements (FR)

### 2.1 Ingestion & Input Validation (`FR-ING`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-ING-01` | **Text Submission** | M3, M4 | `Must` | Accepts UTF-8 news text/claims between `50` and `10,000` characters; rejects empty/whitespace-only payloads with `422 Unprocessable Entity`. |
| `FR-ING-02` | **Image, Meme & Screenshot Upload** | M3, M4 | `Must` | Accepts `.jpg`, `.jpeg`, `.png`, and `.webp` files up to `10 MB`; supports optional accompanying user caption/context text. |
| `FR-ING-03` | **Short Video Upload** | M3, M4 | `Must` | Accepts `.mp4` and `.webm` files up to `50 MB` and duration `≤ 300 seconds`; rejects oversized or longer clips with a clear client & server error. |
| `FR-ING-04` | **Magic-Byte & Media Validation** | M3 | `Must` | Server verifies true file signature (magic bytes) and video duration via `ffprobe` rather than trusting client extensions; stores files under sanitized UUID filenames. |
| `FR-ING-05` | **Content-Hash Deduplication** | M3 | `Should` | Computes SHA-256 of normalized input (or file + caption); offers cached previous report lookup when an identical artifact was already analyzed. |

### 2.2 Optical Character Recognition Pipeline (`FR-OCR`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-OCR-01` | **Image, Meme & Screenshot OCR** | M2 | `Must` | Extracts text blocks from stylized meme fonts, dark/light-mode screenshots, and embedded banners using PaddleOCR; returns raw text, cleaned text, bounding boxes, and confidence scores. |
| `FR-OCR-02` | **Confidence Filtering & UI-Chrome Stripping** | M2 | `Must` | Discards OCR detections below `0.65` confidence and filters common social-UI noise (timestamps, battery/signal indicators, `"Reply"`, `"Retweet"`, `"Like"` counts) before NLP handoff. |
| `FR-OCR-03` | **Video Keyframe OCR Sampling** | M2 | `Must` | Samples short videos at `1 fps` (capped at `24–30` frames) and extracts on-screen headlines, lower-thirds, and captions. |
| `FR-OCR-04` | **Cross-Frame Fuzzy Deduplication** | M2 | `Must` | Merges near-identical consecutive frame text (`≥ 0.85` normalized similarity) so static video captions are not repeated 20 times in NLP/Geo inputs. |

### 2.3 NLP Fake-News & Media-Bias Analysis (`FR-NLP`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-NLP-01` | **Fake-News Linguistic Risk Scoring** | M1 | `Must` | Classifies combined text (`user_text + cleaned_ocr_text`) into calibrated misinformation risk (`0.0–1.0`), categorical tier (`Low` / `Medium` / `High`), and model confidence. |
| `FR-NLP-02` | **Media-Bias & Political Slant Analysis** | M1 | `Must` | Predicts 3-class ideological slant (`Left`, `Center`, `Right`) with class probabilities and a lexical subjectivity / loaded-language score (`0.0–1.0`). |
| `FR-NLP-03` | **Sensationalism / Clickbait Signal** | M1 | `Should` | Outputs a secondary sensationalism indicator (hyperbolic modifiers, excessive punctuation/caps, emotional framing). |
| `FR-NLP-04` | **Sentence-Level Explainability** | M1 | `Must` | Returns the top `3–5` sentences or phrases most influential to the misinformation/bias score so the UI can highlight evidence spans. |
| `FR-NLP-05` | **Short-Text Guardrail** | M1 | `Must` | If combined cleaned text has `< 15` alphabetic tokens (e.g., textless photo or 2-word meme), NLP returns `status: "insufficient_text"` instead of fabricating a confident fake-news verdict. |

### 2.4 Computer Vision & Deepfake Detection (`FR-CV`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-CV-01` | **Error Level Analysis (ELA)** | M2 | `Must` | Generates an ELA residual heatmap PNG for uploaded images/memes/screenshots and returns its accessible static URL alongside a quantitative anomaly summary. |
| `FR-CV-02` | **EXIF & Metadata Forensics** | M2 | `Must` | Extracts camera make/model, software tags (e.g., Photoshop/AI generators), timestamps, and GPS coordinates when present; flags missing/stripped EXIF neutrally (common on social media). |
| `FR-CV-03` | **Visual Manipulation / Synthetic Image Detection** | M2 | `Must` | Scores images and representative video keyframes for AI-generated or spliced tampering (`0.0–1.0` manipulation risk + label). |
| `FR-CV-04` | **Face Detection & Video Deepfake Scoring** | M2 | `Must` | Detects human faces across images and sampled video keyframes; runs face-crop deepfake classification per frame, aggregates via max/top-k temporal pooling, and lists suspicious frame timestamps + thumbnail URLs. |
| `FR-CV-05` | **No-Face Graceful Handling** | M2 | `Must` | When no human face is detected in an image or video, deepfake sub-check returns `status: "not_applicable"` (`faces_detected: 0`) without failing the rest of the CV pipeline. |
| `FR-CV-06` | **Cross-Modal Image-Text Consistency** | M2, M1 | `Should` | Computes CLIP cosine similarity between the primary visual frame and submitted/OCR text to flag potentially out-of-context ("cheapfake") pairings. |

### 2.5 Geospatial Intelligence & Leaflet Visualization (`FR-GEO`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-GEO-01` | **Multimodal Geoparsing (NER)** | M1 | `Must` | Extracts `GPE`, `LOC`, and `FAC` entities from both `user_text` and `ocr_text`, tagging each mention with its exact provenance (`user_text` or `ocr_text`). |
| `FR-GEO-02` | **Context-Aware Disambiguation & Geocoding** | M1 | `Must` | Resolves ambiguous place names (e.g., `"Georgia"`, `"Springfield"`) using co-occurring country/admin context and geocodes to `{lat, lon, country_code, admin_level, confidence}`. |
| `FR-GEO-03` | **Local Geocoding Cache** | M1, M3 | `Must` | Caches normalized toponym resolutions in PostgreSQL (plus offline `geonamescache` lookup for countries/major cities) to avoid external rate-limit failures. |
| `FR-GEO-04` | **EXIF GPS Integration** | M1, M2 | `Should` | Merges extracted image EXIF GPS coordinates into the geospatial result set with distinct provenance (`exif_gps`). |
| `FR-GEO-05` | **Interactive Leaflet Map Visualization** | M4 | `Must` | Renders all resolved locations on a Leaflet map with provenance-colored markers, marker clustering, click popups showing mention snippet + confidence, and empty-state handling when zero locations exist. |

### 2.6 Backend Orchestration & Analysis History (`FR-BE`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-BE-01` | **Async Job Lifecycle API** | M3 | `Must` | Exposes `POST /api/v1/analyses` and `GET /api/v1/analyses/{id}` returning job state (`queued`, `processing_cv_ocr`, `processing_nlp_geo`, `completed`, `partial`, `failed`) and progress metadata. |
| `FR-BE-02` | **Modular Multimodal Verdict Aggregation** | M3 | `Must` | Produces a `UnifiedAnalysisReport` retaining **independent per-module scores** alongside a weighted overall risk level and explanatory summary notes (never collapsing failures into silent zeros). |
| `FR-BE-03` | **PostgreSQL Persistence** | M3 | `Must` | Persists `analyses`, `extracted_locations`, `geocoding_cache`, and `media_artifacts` tables using SQLAlchemy + Alembic migrations. |
| `FR-BE-04` | **Searchable Analysis History API** | M3 | `Must` | Exposes `GET /api/v1/history` with pagination, modality filter, risk-tier filter, keyword search, and `DELETE /api/v1/analyses/{id}`. |
| `FR-BE-05` | **Structured Report Export** | M3, M4 | `Should` | Allows downloading the complete analysis report as structured JSON (`GET /api/v1/analyses/{id}/export`). |

### 2.7 Frontend User Experience (`FR-FE`)

| ID | Requirement | Owner | Priority | Acceptance Criteria |
| :--- | :--- | :--- | :--- | :--- |
| `FR-FE-01` | **Multimodal Submission Workspace** | M4 | `Must` | Single cohesive workspace supporting text paste, drag-and-drop image/meme/screenshot/video upload, modality preview, and client-side size/type validation. |
| `FR-FE-02` | **Live Analysis Progress Stepper** | M4 | `Must` | Displays real-time stage feedback while media/video jobs execute (`Uploading` -> `OCR & Forensics` -> `NLP & Geolocation` -> `Ready`). |
| `FR-FE-03` | **Modular Results Dashboard** | M4 | `Must` | Displays clear panels for: Overall Risk Summary, NLP Credibility & Highlighted Evidence, Media Bias & Loaded Language, CV Forensics (Original vs. ELA toggle + flagged video frame strip), Extracted OCR Text, and Leaflet Map. |
| `FR-FE-04` | **Probabilistic AI Disclaimer Banner** | M4 | `Must` | Every result screen clearly states that outputs are probabilistic linguistic/forensic indicators and not definitive real-world fact verification. |
| `FR-FE-05` | **Analysis History Explorer** | M4 | `Must` | Dedicated History view backed by PostgreSQL API allowing filtering by modality/risk, searching past claims, and reopening any past report. |
| `FR-FE-06` | **Printable / PDF Report Layout** | M4 | `Could` | Clean print CSS / browser PDF export view summarizing all scores, artifacts, and map coordinates. |

---

## 3. Non-Functional Requirements (NFR)

| ID | Category | Target / Metric | Verification Method |
| :--- | :--- | :--- | :--- |
| `NFR-PERF-01` | **Text Analysis Latency** | `≤ 3 seconds` end-to-end (95th percentile) for text up to `10,000` chars. | Automated API benchmark script (`pytest` / `locust`) on target hardware. |
| `NFR-PERF-02` | **Image / Meme / Screenshot Latency** | `≤ 8 seconds` (GPU) or `≤ 15 seconds` (ONNX CPU) end-to-end. | Timed integration run across 20 sample images/memes/screenshots. |
| `NFR-PERF-03` | **Short Video Latency** | `≤ 35 seconds` (GPU) or `≤ 75 seconds` (CPU) for a `60s` reference clip (`1 fps`, max `30` frames) via async worker; latency scales with sampled frames up to the `300s` cap. | Timed integration run on `15s`, `30s`, `60s`, and `300s` MP4 fixtures. |
| `NFR-REL-01` | **Fault Isolation & Partial Resilience** | External geocoder timeouts, missing EXIF, zero faces, or `< 15` OCR tokens must degrade only the affected sub-module (`status: "partial"` or `"not_applicable"`); valid inputs achieve `≥ 99%` non-500 completion. | Fault-injection tests (network disabled for Nominatim, blank image, corrupted EXIF). |
| `NFR-RES-01` | **Memory Footprint** | Total inference worker memory `≤ 6 GB` GPU VRAM (or `≤ 8 GB` system RAM in quantized/ONNX CPU mode) via singleton model registry loaded once at startup. | Container memory profiling (`docker stats`) under concurrent test requests. |
| `NFR-SEC-01` | **Upload & Input Security** | Magic-byte inspection, UUID-renamed file storage outside web root, parameterized SQLAlchemy queries, CORS allowlist, and upload rate limiting. | Security checklist review and negative upload tests (spoofed `.exe` renamed to `.jpg`). |
| `NFR-EXP-01` | **Explainability & Transparency** | Zero "black-box single number" outputs: every score includes confidence, status, and concrete artifacts (highlighted text, ELA map, frame timestamps, or map provenance). | UI/UX walkthrough against every input modality. |
| `NFR-MNT-01` | **Reproducibility & Maintainability** | Full OpenAPI v3 schema auto-generated from Pydantic v2 models, Alembic DB migrations, `≥ 70%` unit/integration test coverage on backend contracts, and single-command `docker compose up` local setup. | CI lint/test run and clean-machine Docker Compose smoke test. |

---

## 4. Explicit Scope Exclusions (`Won't Have`)

To keep the 14-week timeline realistic, the following capabilities are **explicitly excluded** (detailed rationale in [PROJECT_RISKS.md](file:///g:/My%20Drive/final%20fyp/docs/PROJECT_RISKS.md)):

1. Training foundation LLMs, Vision Transformers, or OCR engines from scratch.
2. Live web-search / RAG real-time fact verification against breaking daily news.
3. Pixel-only visual geolocation (predicting GPS coordinates from street/mountain scenery without text or EXIF).
4. Audio deepfake / voice-cloning or lip-sync acoustic modeling in videos.
5. Automated scraping of login-walled or anti-bot social platforms (X, Instagram, TikTok, Facebook).
6. Multilingual NLP/OCR classification beyond English.
