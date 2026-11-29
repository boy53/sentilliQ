# Technology Stack & Model Strategy

## 1. End-to-End Technology Stack

| Layer | Selected Technology | Purpose & Justification | Owner |
| :--- | :--- | :--- | :--- |
| **Frontend UI** | **React 18+ (Vite) + TypeScript + Tailwind CSS** | Fast SPA tooling, strict compile-time typing matching FastAPI OpenAPI schemas, clean responsive dashboard layout. | M4 |
| **Geospatial UI** | **Leaflet (`react-leaflet` + `leaflet.markercluster`)** | Open-source, zero-licensing-cost interactive maps using OpenStreetMap / CartoDB tiles, custom provenance pins, and cluster popups. | M4 |
| **Backend API** | **FastAPI (Python 3.11) + Pydantic v2 + Uvicorn** | Native async support, automatic OpenAPI/Swagger documentation, strict request/response validation across all four team streams. | M3 |
| **Task Execution** | **FastAPI BackgroundTasks / lightweight ARQ or Redis-backed worker** | Decouples slow video/CV inference from HTTP request timeouts (`202 Accepted` + polling). Start with in-process async queue/ThreadPool; add Redis/ARQ if multi-worker scaling is needed. | M3 |
| **Database & ORM** | **PostgreSQL 16 + SQLAlchemy 2.0 + Alembic** | Reliable relational persistence for analysis history, JSONB sub-reports, normalized extracted locations, and local geocoding cache. | M3 |
| **Media Processing** | **FFmpeg (`ffmpeg-python` / CLI `ffprobe`) + OpenCV + Pillow** | Safe duration inspection (`ffprobe`), `1 fps` keyframe extraction, JPEG recompression for ELA, and EXIF extraction. | M2, M3 |
| **OCR Engine** | **PaddleOCR (`PP-OCRv4` English)** | Superior accuracy on stylized meme fonts, tilted text, and dense screenshots compared to Tesseract; fast CPU/ONNX execution. | M2 |
| **CV & Deepfake** | **PyTorch + `timm` + `facenet-pytorch` (MTCNN) / MediaPipe + OpenCLIP** | Mature ecosystem for EfficientNet/ConvNeXt manipulation classifiers, fast face cropping, and zero-shot CLIP image-text consistency. | M2 |
| **NLP & Geoparsing** | **HuggingFace `transformers` + `spaCy` + `geopy` + `geonamescache`** | Standard transformer fine-tuning (`DeBERTa-v3` / `RoBERTa`), fast `GPE`/`LOC`/`FAC` NER, and hybrid offline+online geocoding. | M1 |
| **Inference Optimization** | **ONNX Runtime (`onnxruntime` / `optimum`)** | Reduces memory footprint and accelerates CPU inference by 2–3x so deployed cloud instances do not require expensive dedicated GPUs. | M1, M2, M3 |
| **DevOps & Deployment** | **Docker + Docker Compose + GitHub Actions** | Eliminates "works on my machine" dependency conflicts across M1–M4; deploys cleanly to Render / Railway / AWS EC2 / HuggingFace Spaces. | M3 |

---

## 2. Features Implemented Using Pretrained Models (Zero Custom Training)

To maximize engineering velocity and reach a working end-to-end prototype by **Week 6**, the following modules use **pretrained off-the-shelf models or deterministic algorithms**:

| Feature | Pretrained Model / Algorithm | Owner | Why Pretrained Is Optimal |
| :--- | :--- | :--- | :--- |
| **OCR (Images, Memes, Screenshots, Video Frames)** | **PaddleOCR (`PP-OCRv4` English)** (with `EasyOCR` fallback only if packaging issues arise) | M2 | Scene/meme text detection and recognition already exceed `90%+` accuracy out of the box; training custom OCR adds zero FYP value and high risk. |
| **Face Detection & Cropping** | **MediaPipe Face Detection** or **`facenet-pytorch` (MTCNN)** | M2 | Reliable bounding-box cropping on portraits and video frames without custom training; isolates faces prior to deepfake scoring. |
| **Cross-Modal Consistency ("Cheapfake" Check)** | **`openai/clip-vit-base-patch32`** (or `google/siglip-base-patch16-224`) | M2 / M1 | Zero-shot image-text cosine similarity flags obvious mismatches (e.g., an unrelated disaster photo paired with a breaking news claim) without a custom dataset. |
| **Error Level Analysis (ELA) & EXIF Inspection** | **Deterministic CV / Metadata (`Pillow`, `OpenCV`, `exifread`)** | M2 | Purely algorithmic JPEG recompression residual (`QF=90` difference amplification) and EXIF tag extraction; produces immediate visual evidence. |
| **Named Entity Recognition (Geoparsing)** | **`spaCy` (`en_core_web_trf` or `en_core_web_lg`)** | M1 | Pretrained OntoNotes 5 NER accurately extracts `GPE` (countries, cities, states), `LOC` (rivers, regions), and `FAC` (airports, buildings) out of the box. |
| **Geocoding & Offline Country/City Lookup** | **`geonamescache` + `geopy` (OSM Nominatim / Photon) + PostgreSQL Cache** | M1 | Deterministic database lookup paired with context-based disambiguation heuristics; requires no ML training. |
| **Week-6 Baseline Synthetic / Deepfake Checkpoints** | Pretrained HuggingFace ViT checkpoints (e.g., **`umm-maybe/AI-image-detector`** / **`dima806/deepfake_vs_real_image_detection`**) | M2 | Serves strictly as a **placeholder baseline for the Week-6 vertical slice** so backend/frontend integration is tested early, before swapping in M2's fine-tuned weights in Phase 3. |

---

## 3. Features Requiring Dataset Preparation & Fine-Tuning

Purely off-the-shelf checkpoints struggle with domain-specific fake news phrasing, political media bias, short OCR meme text, and social-media-compressed deepfakes. **Member 1 and Member 2 will own dataset curation and fine-tuning during Weeks 4–10:**

| Feature | Model Backbone | Curated Training & Validation Datasets | Key Preprocessing & Pitfall Controls | Owner |
| :--- | :--- | :--- | :--- | :--- |
| **Fake-News Linguistic Classifier** | **`microsoft/deberta-v3-small`** (or `roberta-base`) | **WELFake** + **FakeNewsNet (PolitiFact/GossipCop)** + **Constraint / LIAR** (short claims) | **Critical**: Strip publisher/dateline prefixes (e.g., `"WASHINGTON (Reuters) -"`), URLs, and boilerplate; deduplicate near-identical articles via MinHash/exact match; include short social claims so meme/screenshot OCR text is in-distribution; apply **temperature scaling** for calibrated confidence. | M1 |
| **Media-Bias & Framing Classifier** | **`roberta-base`** or **`microsoft/deberta-v3-small`** | **AllSides / MBIC / Baly et al.** (3-class Left/Center/Right) + **BABE** (Bias Annotations By Experts for lexical/sentence-level framing bias) | Balance classes across `Left`, `Center`, and `Right`; decouple outlet-name tokens so the model learns ideological framing rather than memorizing domain names; evaluate using Macro-F1. | M1 |
| **Facial Deepfake Classifier (Images & Video Frames)** | **`EfficientNet-B0` / `ConvNeXt-Tiny`** (via `timm`) | **FaceForensics++ (`c23` compressed subset)** + **Celeb-DF v2** (held-out cross-dataset evaluation) | **Critical**: Perform train/val/test split strictly at the **video/identity level** (never let frames from the same video appear in both train and test); crop faces with margin (`1.3x`) and augment with JPEG compression (`QF 50–90`), scaling, and Gaussian blur. | M2 |
| **Image Manipulation & Synthetic Media Classifier** | **`ConvNeXt-Tiny` / `EfficientNet-B0`** (or dual-branch RGB + ELA input) | **CASIA v2.0** (copy-move/splicing tampering) + balanced subset of **CIFAKE / GenImage** (AI-generated imagery) | Apply aggressive social-media recompression & screenshot resize augmentations during training so ordinary compressed JPEGs/PNGs do not produce high false-positive rates. | M2 |

### Quantitative Evaluation Expectations

Both ML owners (M1 and M2) will log confusion matrices, **Macro-F1**, **ROC-AUC**, and **cross-dataset generalization scores** (e.g., training on FF++ and testing on Celeb-DF; evaluating NLP separately on long articles vs. short OCR claims) for inclusion in the final FYP thesis.

---

## 4. Technical & System Dependencies

### 4.1 System & Runtime Binaries

- **Python `3.11`** (standardized across all ML/Backend containers to maintain compatibility between `torch`, `paddlepaddle`, `transformers`, and `spacy`).
- **`ffmpeg` & `ffprobe`**: Required inside the backend/worker Docker image for validating uploaded video codecs/durations and extracting `1 fps` keyframes safely.
- **`libgl1` & `libglib2.0-0`**: Required Linux shared libraries for `opencv-python-headless` and `paddleocr` inside Docker containers.
- **Node.js `20 LTS`**: Required for building and serving the React + Vite + TypeScript frontend.

### 4.2 Environment & Packaging Strategy (Avoiding ML Dependency Hell)

Because `PaddlePaddle` + `PyTorch` + `spaCy` can trigger native C++/CUDA library conflicts if installed haphazardly:

1. Pin a unified **`requirements.txt` / `pyproject.toml`** tested inside a single `python:3.11-slim` Docker image by Week 2.
2. Prefer **`opencv-python-headless`** over `opencv-python` in server environments.
3. Export fine-tuned DeBERTa/RoBERTa and EfficientNet/ConvNeXt models to **ONNX (`onnxruntime`)** for production inference so the unified FastAPI/worker service runs reliably within `4–8 GB` RAM without GPU lock-in.

### 4.3 External Network Dependencies & Fallbacks

| External Service | Usage | Rate Limit / Constraint | Built-in Fallback |
| :--- | :--- | :--- | :--- |
| **OSM Nominatim / Photon API** | Geocoding ambiguous or granular toponyms (`FAC`, small towns) | Nominatim strict `1 req/sec` limit + mandatory custom `User-Agent` | PostgreSQL `geocoding_cache` hit first + offline `geonamescache` dictionary for countries/major cities; graceful `"unresolved"` tag if offline. |
| **OpenStreetMap / CartoDB Tile Server** | Base map tiles in Leaflet UI | Requires internet access from user's browser | Clean fallback styling + tabular coordinate list remains visible if map tiles fail to load. |
| **HuggingFace Hub** | Downloading pretrained weights during image build / training | Build-time network dependency | Bake / volume-mount finalized ONNX/PyTorch weights inside deployment artifacts so runtime startup requires zero external downloads. |
