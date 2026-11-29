# Risk Register, Technical Constraints & 14-Week Scope Boundaries

## 1. Risk Matrix Summary

| ID | Risk Title | Category | Owner | Likelihood | Impact | Severity | Mitigation Summary |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `RISK-01` | NLP Shortcut Learning & Breaking-News Blindness | ML / NLP | M1 | High | High | **Critical** | Strip publisher/dateline leaks; merge long + short claim corpora; frame output as linguistic risk + disclaimer. |
| `RISK-02` | Deepfake Generalization & Compression False Positives | ML / CV | M2 | High | High | **Critical** | Video-level train/test splits; heavy JPEG/resize augmentation; cross-dataset eval on Celeb-DF; neutral no-face handling. |
| `RISK-03` | Video Latency Timeouts & Memory Exhaustion (OOM) | Systems / BE | M3, M2 | High | High | **Critical** | Async `202` jobs; cap video `≤ 60s` (`1 fps`, max `30` frames); singleton ONNX models under `6–8 GB` RAM. |
| `RISK-04` | Noisy OCR & Social UI Chrome Corrupting NLP/Geo | Integration | M2, M1 | Medium | High | **High** | PaddleOCR `0.65` confidence filter, regex UI-chrome stripping, cross-frame fuzzy deduplication, `< 15` token guardrail. |
| `RISK-05` | Toponym Ambiguity & Geocoder Rate Limiting | Geo / API | M1, M3 | Medium | Medium | **Medium** | PostgreSQL geocoding cache + offline `geonamescache` + co-occurring context disambiguation + `1 req/s` throttling. |
| `RISK-06` | Out-of-Context ("Cheapfake") Media Passing Single-Mode Checks | Multimodal | M2, M1 | Medium | Medium | **Medium** | Add zero-shot CLIP image-text similarity check + explicit disclaimer that unedited photos can carry false captions. |
| `RISK-07` | Late Module Integration & ML Dependency Conflicts | Engineering | M3, All | Medium | High | **High** | Unified Docker image in Week 2; frozen OpenAPI contract; mandatory Week-6 vertical slice with baseline models. |
| `RISK-08` | Cloud GPU Hosting Cost Overruns | Cloud / Ops | M3 | High | Medium | **Medium** | Export models to ONNX Runtime for CPU-viable inference; train on Colab/Kaggle GPUs, host inference on affordable CPU VM. |
| `RISK-09` | Scope Creep Across Four Parallel Streams | Management | All | Medium | High | **High** | Enforce MoSCoW exclusions and Week-9 emergency descoping ladder. |
| `RISK-10` | User Misinterpretation of Probabilistic AI Verdicts | Ethics / UX | M4, M1 | Medium | Medium | **Medium** | Prominent disclaimer banner + modular evidence cards instead of binary "TRUE / FALSE" stamps. |

---

## 2. Detailed Risk Analysis & Mitigations

### `RISK-01`: NLP Shortcut Learning, Domain Shift & Real-Time Event Blindness
- **Description**: Standard academic fake-news datasets (especially ISOT) contain publisher tags like `"WASHINGTON (Reuters) -"` exclusively in real articles, allowing models to achieve `99%` validation accuracy via trivial keyword shortcuts while failing on real-world inputs. Additionally, a static fine-tuned classifier cannot verify whether a breaking news event from yesterday actually occurred, and models trained solely on 500-word articles degrade on 20-word meme OCR captions.
- **Mitigation**:
  1. Strip outlet names, datelines, and URLs before training; deduplicate across WELFake, FakeNewsNet, and short-claim corpora (LIAR/Constraint).
  2. Apply **temperature scaling** so confidence scores are calibrated, and enforce a `< 15` alphabetic token guardrail (`insufficient_text`).
  3. Explicitly label the output as **Linguistic Misinformation Risk & Sensationalism**, never as live world-fact verification.
- **Contingency**: If merged corpus fine-tuning lags, fall back to a fine-tuned `distilroberta-base` / `deberta-v3-small` checkpoint trained on cleaned WELFake + Constraint with clear domain-scope documentation.

### `RISK-02`: Deepfake Generalization Failure & Social-Media Compression Artifacts
- **Description**: Social platforms (WhatsApp, X, Instagram) aggressively recompress and resize images and videos, destroying subtle manipulation signals and causing naive detectors to flag authentic screenshots as fake. Conversely, splitting FaceForensics++ randomly by *frame* rather than *video ID* causes identity leakage and misleadingly high lab accuracy.
- **Mitigation**:
  1. Strictly split video datasets by **source video/identity ID**.
  2. Train with heavy **JPEG compression (`QF 50–90`), downscale/upscale, and Gaussian noise** augmentations.
  3. Report cross-dataset validation on unseen Celeb-DF v2 clips and surface ELA + frame thumbnails so users inspect visual evidence directly.
- **Contingency**: If custom cross-dataset AUC remains borderline, combine a fine-tuned FF++ `c23` face classifier with EXIF/ELA forensic checks and label visual scores as **Manipulation Indicators** with calibrated uncertainty thresholds.

### `RISK-03`: Video Processing Bottlenecks, HTTP Timeouts & Memory Exhaustion
- **Description**: Loading PaddleOCR, DeBERTa, RoBERTa, spaCy, CLIP, and EfficientNet concurrently can exceed `8–12 GB` RAM, while synchronous HTTP requests will time out (`504 Gateway Timeout`) during 30–60 second video processing.
- **Mitigation**:
  1. Cap videos at **`≤ 60 seconds` and `≤ 50 MB`**, sampling at **`1 fps` (max `24–30` frames)**.
  2. Use async job processing (`202 Accepted` + polling) and singleton model loading at worker startup.
  3. Export transformer/CNN models to **ONNX Runtime (`onnxruntime`)** to shrink RAM footprint and speed up CPU inference.
- **Contingency**: Cap video sampling to `0.5 fps` (max `15` keyframes) and run lightweight `en_core_web_sm` / `en_core_web_md` spaCy models if server RAM is constrained to `4 GB`.

### `RISK-04`: OCR Extraction Noise Corrupting NLP & Geoparsing
- **Description**: Social screenshots contain UI metadata (`"12.4K Likes"`, `"9:41 AM"`, `"Sponsored"`) and memes contain stylized fonts that yield garbled tokens (`"BReAK1NG N3WS"`), degrading downstream NLP bias/fake-news scores and causing false NER place matches.
- **Mitigation**:
  1. Filter detections below `0.65` OCR confidence.
  2. Apply deterministic regex/layout heuristics to strip timestamps, engagement counters, and handle prefixes.
  3. Deduplicate consecutive video frame OCR lines (`≥ 0.85` fuzzy similarity).
- **Contingency**: Display both raw and cleaned OCR text in the UI so users can verify what text entered the NLP model.

### `RISK-05`: Geospatial Ambiguity & Geocoder Rate-Limiting
- **Description**: Place names like `"Georgia"` (US state vs. country), `"Springfield"`, or `"London"` (UK vs. Ontario) are ambiguous without context, and OpenStreetMap Nominatim strictly enforces `1 req/sec` and blocks bursts with HTTP `429`.
- **Mitigation**:
  1. Check PostgreSQL `geocoding_cache` first, then offline `geonamescache` (population/importance prior + co-occurring country/admin entities in the text).
  2. Throttle live Nominatim queries strictly (`1.1s` delay + custom `User-Agent`) and cap geocoded entities per submission (e.g., top `10` distinct locations).
- **Contingency**: Operate fully offline via `geonamescache` + cached PostgreSQL entries if Nominatim is temporarily unreachable (`status: "partial"`).

### `RISK-06`: Cross-Modal Contradictions ("Cheapfakes")
- **Description**: A large percentage of real-world misinformation uses an **unedited, authentic photograph** taken years ago in another country paired with a fabricated current caption. Visual forgery detectors rightly score the photo as authentic, while text alone may appear plausible.
- **Mitigation**: Include a zero-shot **CLIP (`clip-vit-base-patch32`)** image-text semantic similarity score and highlight when visual content weakly aligns with the accompanying text/caption.
- **Contingency**: If CLIP latency or RAM becomes tight on CPU deployments, compute CLIP only on the primary image or middle video keyframe.

### `RISK-07`: Late Module Integration & Dependency Conflicts
- **Description**: `PaddlePaddle`, `PyTorch`, `OpenCV`, and `spaCy` frequently clash on `numpy`, `protobuf`, or CUDA versions when merged late in the semester.
- **Mitigation**: Lock a single `Dockerfile` (`python:3.11-slim`) in **Week 2**, validate all package imports together, and enforce the **Week-6 End-to-End Vertical Slice** milestone.

### `RISK-08`: Cloud Hosting & GPU Cost Overruns
- **Description**: Always-on cloud GPU VMs cost hundreds of USD per month, exceeding student FYP budgets.
- **Mitigation**: Perform model fine-tuning on **free/low-cost Colab, Kaggle, or university GPUs**, export inference weights to **ONNX**, and deploy the live web app on an affordable CPU instance (e.g., `2–4 vCPU, 8 GB RAM`).

### `RISK-09`: Scope Creep Across Four Parallel Streams
- **Description**: Adding extra languages, browser extensions, live URL crawlers, or multi-minute video support mid-semester can derail core stability and thesis writing.
- **Mitigation**: Enforce the explicit exclusion tables below and require all four members + supervisor sign-off before adding any non-baseline feature.

### `RISK-10`: Ethical & User Misinterpretation of AI Outputs
- **Description**: Presenting a binary `"FAKE: 94%"` badge encourages over-trust in probabilistic ML models.
- **Mitigation**: Use risk tiers (`Low / Moderate / High Indicator`), show confidence + explainable artifacts (ELA, highlighted sentences, frame timestamps, provenance tags), and display a permanent educational disclaimer.

---

## 3. Realistic Scoping: What to Cut vs. What to Cap in a 14-Week FYP

### Table A — Unrealistic Features (Cut Completely)

| Excluded Feature | Why It Is Unrealistic in 14 Weeks | Recommended Alternative |
| :--- | :--- | :--- |
| **Training LLMs, ViTs, or OCR from scratch** | Requires massive compute, millions of samples, and months of tuning. | Fine-tune compact pretrained backbones (`DeBERTa-v3-small`, `EfficientNet-B0`, `ConvNeXt-Tiny`) + use pretrained `PaddleOCR`. |
| **Live Breaking-News Fact-Checking** | Requires real-time web search, multi-hop RAG retrieval, claim decomposition, and trusted source ranking—an entire FYP on its own. | Scope NLP strictly to **linguistic credibility patterns, sensationalism, and media-bias framing**. |
| **Pixel-Only Visual Geolocation (GeoGuessr AI)** | Training global street-view/terrain visual embeddings (`PlaNet`/`PIGEON`) requires terabytes of imagery and massive compute. | Scope geolocation to **NER geoparsing (`user_text + ocr_text`) + EXIF GPS metadata**. |
| **Audio / Voice-Clone & Lip-Sync Deepfakes** | Adds a second acoustic ML pipeline (`Wav2Vec2`, mel-spectrograms, AV sync), doubling CV/media complexity and storage/compute cost. | Scope video analysis to **visual keyframes (`1 fps`) + facial deepfake + on-screen OCR**. |
| **Direct Social-Media URL Scraping** | X, Instagram, TikTok, and Facebook actively block scrapers via CAPTCHAs, login walls, and shifting DOMs. | Require **direct text paste or image/screenshot/video file upload**. |
| **Multilingual NLP & OCR** | Requires separate labeled datasets, cross-lingual bias corpora, and multilingual NER/OCR validation. | Restrict strictly to **English** inputs and state this explicitly in the UI and thesis. |

### Table B — Features That Must Be Capped / Scoped

| Feature Area | Unbounded Risk | 14-Week Scoped Cap |
| :--- | :--- | :--- |
| **Short Video Analysis** | Processing full 30-fps HD videos causes multi-minute stalls and OOM crashes. | **Cap at `≤ 60s` and `≤ 50 MB`, sampled at `1 fps` (max `24–30` frames)**. |
| **Media-Bias Detection** | Fine-grained 7-point bias + topic-specific stance detection lacks clean unified training data. | **3-class ideological slant (`Left`, `Center`, `Right`) + lexical subjectivity/loaded-language score**. |
| **Image Manipulation Forensics** | Training pixel-accurate segmentation masks (e.g., TruFor/ManTraNet from scratch) is fragile on compressed memes. | **ELA heatmap + EXIF inspection + whole-image/crop tampering & synthetic classifier + face deepfake score**. |
| **Geospatial Resolution** | Full-world street-address parsing with zero ambiguity is intractable without commercial GIS APIs. | **Country / State / City / Landmark (`GPE`/`LOC`/`FAC`) resolution via `spaCy` + context heuristics + cached OSM Nominatim**. |

---

## 4. Week-9 Emergency Descoping Ladder

If any stream falls behind schedule at the **Week-9 checkpoint**, the team will execute the following ordered fallbacks without compromising the core 4-member deliverable:

1. **Level 1 Fallback (Video Load)**: Reduce video sampling from `1 fps` (30 frames) to `0.5 fps` (max `12` frames) to cut inference latency by 60%.
2. **Level 2 Fallback (CLIP Cross-Modal)**: Defer CLIP consistency to an optional/async badge if memory ceiling exceeds `8 GB` RAM on cloud hosting.
3. **Level 3 Fallback (Dual CV Fine-Tuning)**: Keep Member 2's **fine-tuned FaceForensics++ deepfake model** as the primary trained CV contribution and retain pretrained ViT + ELA + EXIF for general image tampering.
4. **Level 4 Fallback (Bias Granularity)**: Retain fine-tuned fake-news classification (`DeBERTa-v3-small`) and use a lightweight zero-shot/pretrained bias & lexical-subjectivity scorer if BABE/AllSides training stalls.
5. **Level 5 Fallback (Cloud Deployment)**: Present the complete containerized system via `docker compose up` on a local GPU/CPU workstation with pre-seeded PostgreSQL history if cloud VM provisioning hits budget/quota blocks.
