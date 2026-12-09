# 14-Week Implementation Roadmap

## 1. Delivery Philosophy

A 4-member multimodal AI project frequently fails when teams develop models in isolation until Week 11 and then attempt a "big-bang" integration. This roadmap prevents integration shock using four principles:

1. **Contract-First Engineering (Week 2)**: Lock the PostgreSQL schema and FastAPI OpenAPI JSON contracts early so Member 3 and Member 4 never block on ML training.
2. **Pretrained Vertical Slice by Week 6**: Wire the entire React -> FastAPI -> CV/OCR -> NLP/Geo -> PostgreSQL -> Leaflet pipeline end-to-end by **Week 6** using pretrained baseline models.
3. **Hot-Swappable Fine-Tuned Models (Weeks 7–10)**: Member 1 and Member 2 curate datasets, train, calibrate, and export fine-tuned models behind identical inference interfaces, swapping them cleanly into the working pipeline.
4. **Dedicated Stabilization & Thesis Window (Weeks 11–14)**: Reserve the final 4 weeks exclusively for cross-modal calibration, cloud deployment, quantitative evaluation, and thesis/viva preparation.

---

## 2. Phase Overview & Milestone Gates

```mermaid
flowchart LR
    P1["Phase 1: Weeks 1-2\nFoundation & Contracts"] --> G1["Gate 1 (Wk 2)\nOpenAPI & DB Schema Freeze"]
    G1 --> P2["Phase 2: Weeks 3-6\nCore Pipelines & Pretrained MVP"]
    P2 --> G2["Gate 2 (Wk 6)\nEnd-to-End Vertical Slice Demo"]
    G2 --> P3["Phase 3: Weeks 7-10\nDataset Fine-Tuning & Video"]
    P3 --> G3["Gate 3 (Wk 10)\nFine-Tuned Models + Video Integrated"]
    G3 --> P4["Phase 4: Weeks 11-12\nCalibration, Hardening & Cloud"]
    P4 --> G4["Gate 4 (Wk 12)\nFeature Freeze & Deployed App"]
    G4 --> P5["Phase 5: Weeks 13-14\nEvaluation, Thesis & Viva"]
    P5 --> G5["Gate 5 (Wk 14)\nFinal FYP Submission"]
```

---

## 3. Detailed Week-by-Week Execution Plan

### Phase 1: Foundation, Contracts & Environment Setup (Weeks 1–2)

| Week | Member 1 (NLP & Geo) | Member 2 (CV & OCR) | Member 3 (Backend & Cloud) | Member 4 (Frontend & Docs) | Integration Sync |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Week 1** | Audit datasets (WELFake, FakeNewsNet, BABE, AllSides); prototype spaCy NER on sample claims & OCR snippets. | Benchmark PaddleOCR vs. EasyOCR on 15 noisy memes/screenshots; test ELA & EXIF scripts. | Initialize monorepo structure, Docker Compose (Postgres 16 + Python 3.11), and shared environment dependencies. | Initialize React + Vite + TypeScript + Tailwind + Leaflet scaffold; draft low-fidelity wireframes. | Agree on shared Python version (`3.11`) and repository branching workflow. |
| **Week 2** | Define `NLPResult` & `GeoResult` schemas; design geocoding cache schema & disambiguation rules. | Define `CVResult` & `OCRResult` schemas; verify `ffmpeg` + `PaddleOCR` + `PyTorch` coexist in Docker. | Implement **frozen Pydantic v2 schemas**, PostgreSQL tables, Alembic initial migration, and mock API endpoints. | Configure TypeScript API client types from OpenAPI spec; build navigation shell & Upload/History layouts. | **GATE 1**: Freeze `UnifiedAnalysisReport` JSON contract and DB schema. |

### Phase 2: Core Pipelines & Pretrained Vertical Slice (Weeks 3–6)

| Week | Member 1 (NLP & Geo) | Member 2 (CV & OCR) | Member 3 (Backend & Cloud) | Member 4 (Frontend & Docs) | Integration Sync |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Week 3** | Implement baseline NLP inference wrapper (pretrained DeBERTa/RoBERTa) + `< 15` token short-text guardrail. | Implement production PaddleOCR extractor with `0.65` confidence filter & social UI-chrome regex cleaner. | Implement file validation (magic bytes, size, `ffprobe`), UUID media storage, and `POST /analyses` job creation. | Build Multimodal Uploader (text paste + image/meme/video dropzone with client validation) wired to mock/live API. | Verify image upload -> FastAPI -> OCR -> clean text roundtrip. |
| **Week 4** | Build Geoparsing service (`spaCy` NER + `geonamescache` + Nominatim with PostgreSQL cache + context disambiguation). | Implement ELA heatmap generator, EXIF/GPS extractor, and baseline pretrained synthetic-image scorer. | Build async job execution flow, status polling endpoint (`GET /analyses/{id}`), and partial-failure error handling. | Build modular Results Dashboard cards (Overall Verdict, NLP Credibility, Media Bias, OCR text viewer). | Verify text + image submission writes real OCR + Geo + ELA to Postgres. |
| **Week 5** | Begin cleaning/deduplicating WELFake + FakeNewsNet + LIAR; strip Reuters/dateline shortcut leaks. | Implement face cropping (`MTCNN`/`MediaPipe`) + baseline face deepfake scorer; begin FF++ (`c23`) & CASIA prep. | Implement initial Multimodal Aggregator (combining NLP, Geo, CV, OCR) and `/history` pagination/filter API. | Build **Leaflet Interactive Map** (provenance-colored pins, clustering, popups) + ELA original/heatmap toggle slider. | First full UI-to-DB integration test using real image/meme fixtures. |
| **Week 6** | Verify NLP & Geo unit tests; finalize clean training/validation/test splits for Fake-News & Bias datasets. | Implement CLIP zero-shot image-text similarity check; validate image + meme vertical slice end-to-end. | Containerize backend + worker + DB; run end-to-end integration test suite on text, image, meme, and screenshot. | Complete History Explorer UI + probabilistic AI disclaimer banner; document system architecture draft. | **GATE 2**: Live team demo of complete **Text + Image + Meme + Screenshot** vertical slice. |

### Phase 3: Dataset Fine-Tuning & Video Pipeline (Weeks 7–10)

| Week | Member 1 (NLP & Geo) | Member 2 (CV & OCR) | Member 3 (Backend & Cloud) | Member 4 (Frontend & Docs) | Integration Sync |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Week 7** | Fine-tune `deberta-v3-small` on merged fake-news corpus; evaluate Macro-F1 across long articles & short claims. | Implement video `1 fps` keyframe sampler (`max 30 frames`) + cross-frame fuzzy OCR deduplication (`≥ 0.85`). | Add video job progress stages (`sampling_frames`, `running_cv_ocr`, `running_nlp_geo`), SHA-256 hash cache, and JSON export endpoint. | Add Video Upload preview, multi-stage progress stepper, and suspicious video frame thumbnail strip UI. | Test video upload -> keyframe extraction -> deduplicated OCR -> NLP/Geo pipeline. |
| **Week 8** | Fine-tune `roberta-base` / `deberta-v3-small` on BABE + AllSides for 3-class Bias & loaded-language scoring. | Fine-tune `EfficientNet-B0` / `ConvNeXt-Tiny` on FF++ (`c23`) face crops (strict video-level split) with compression augmentation. | Optimize singleton model registry (lazy/startup preload, memory profiling under `6–8 GB` ceiling). | Implement sentence-level highlight rendering in NLP card + EXIF metadata & CLIP consistency UI badges. | Cross-test M2 video deepfake outputs with M3 aggregator and M4 frame strip. |
| **Week 9** | Extract sentence-level explainability spans + apply temperature scaling calibration to NLP probabilities. | Fine-tune tampering/synthetic detector on CASIA v2 + CIFAKE/GenImage subset; benchmark on Celeb-DF v2. | Convert/benchmark ONNX Runtime inference wrappers for M1 and M2 models to ensure CPU deployment speed. | Polish responsive layout, empty states (no faces, no locations, insufficient text), and error banners. | **Checkpoint**: Review all metrics; trigger emergency descoping ladder if any fine-tuning lags. |
| **Week 10** | Swap fine-tuned Fake-News & Bias ONNX/PyTorch weights into FastAPI module; run regression benchmarks. | Swap fine-tuned Deepfake & Tampering weights into CV worker; validate full short-video pipeline (`≤ 300s`). | Run full multi-modality stress & fault-injection tests (Nominatim offline, zero-face video, corrupted EXIF). | Draft User Manual, API Guide screenshots, and Methodology chapters for FYP report. | **GATE 3**: All **fine-tuned models + short video pipeline** integrated and passing tests. |

### Phase 4: Calibration, Hardening & Cloud Deployment (Weeks 11–12)

| Week | Member 1 (NLP & Geo) | Member 2 (CV & OCR) | Member 3 (Backend & Cloud) | Member 4 (Frontend & Docs) | Integration Sync |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Week 11** | Tune ensemble thresholds & short-text edge cases across 30+ curated multimodal test cases (memes, tweets, clips). | Calibrate video temporal pooling (top-k/max frame scoring) and social-compression false-positive thresholds. | Provision cloud environment (DB, object/local volume, HTTPS, CORS, rate limiting); deploy staging stack. | Run end-to-end UX QA against staging URL; add printable report layout (`Could` if time permits). | Full-team bug bash across 25 realistic fake, biased, out-of-context, and authentic test fixtures. |
| **Week 12** | Freeze NLP/Geo weights and compile final quantitative tables (F1, ROC-AUC, Geo accuracy). | Freeze CV/OCR weights and compile final benchmark tables (FF++, Celeb-DF, CASIA, OCR CER/WER). | Finalize production cloud deployment, CI checks, and backup/restore verification. | Freeze frontend UI; capture high-res UI screenshots and architecture diagrams for thesis. | **GATE 4**: **Code & Feature Freeze** on deployed production URL. |

### Phase 5: Evaluation, Thesis Writing & Viva Preparation (Weeks 13–14)

| Week | Member 1 (NLP & Geo) | Member 2 (CV & OCR) | Member 3 (Backend & Cloud) | Member 4 (Frontend & Docs) | Integration Sync |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Week 13** | Author NLP & Geolocation methodology, dataset curation, and ablation chapters; review error cases. | Author CV Forensics, Deepfake & OCR methodology and generalization analysis chapters. | Author System Architecture, API Design, Database, Security & Latency benchmark chapters; prepare live demo seed data. | Assemble, edit, and format complete FYP Thesis Document; verify citations, figures, and reproducibility `README.md`. | Dry-run end-to-end presentation with frozen demo fixtures. |
| **Week 14** | Prepare defense slides (NLP/Geo demo & limitations). | Prepare defense slides (CV/OCR/ELA/Deepfake demo & limitations). | Verify deployed server stability, pre-warm SHA-256 demo cache, prepare backup local Docker demo. | Finalize presentation deck, user guide, and submission archive; lead full-dress rehearsal. | **GATE 5**: Final FYP Thesis Submission & Viva Defense. |

---

## 4. Integration Checkpoints & Definition of Done (DoD)

| Gate | Target Week | Mandatory Exit Criteria |
| :--- | :--- | :--- |
| **Gate 1** | Week 2 | Shared `schemas.py` / OpenAPI JSON frozen; Postgres + Alembic migrations running; Docker image builds cleanly with `ffmpeg`, `PaddleOCR`, `PyTorch`, and `spaCy`. |
| **Gate 2** | Week 6 | Text, image, meme, and screenshot inputs run end-to-end from React UI -> FastAPI -> Baseline ML -> Postgres -> Leaflet Map with zero manual script glue. |
| **Gate 3** | Week 10 | Fine-tuned NLP (Fake-News + Bias) and CV (Deepfake + Tamper) models swapped in via identical APIs; short video (`≤ 300s`) runs asynchronously and renders frame flags + deduplicated OCR. |
| **Gate 4** | Week 12 | Deployed web app accessible via HTTPS; fault-injection tests pass; latency and memory targets verified; feature freeze enforced. |
| **Gate 5** | Week 14 | Thesis report submitted, quantitative evaluation tables complete, reproducible repository tagged, and live + offline backup demos rehearsed. |
