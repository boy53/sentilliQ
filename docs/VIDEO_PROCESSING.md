# Video Processing & Resource Guardrails (`ai/vision/video/`)

## 1. Supported Formats & Validation Gateways

`validate_and_probe_video()` (`ai/vision/video/probe.py`) enforces synchronous pre-extraction checks before any frame decoding begins:

- **Supported containers**: `video/mp4` (`ftyp` box signature at byte offsets `4..8`) and `video/webm` (EBML magic `\x1a\x45\xdf\xa3`). Any mismatch against `declared_mime_type` raises `SignatureMismatchError` (`MEDIA_SIGNATURE_MISMATCH`).
- **File size cap**: `<= 50 MiB` (`MAX_VIDEO_SIZE_BYTES = 52,428,800` bytes). Oversized files raise `MediaTooLargeError` (`PAYLOAD_TOO_LARGE`).
- **Duration & stream probe**: Queries `ffprobe` (`-v error -select_streams v:0 ... -of json`, `10s` subprocess timeout) and falls back to `cv2.VideoCapture` properties if `ffprobe` is unavailable or omits stream duration.
  - Duration `> 60.0s` (`MAX_VIDEO_DURATION_SECONDS`) raises `VideoDurationExceededError` (`VIDEO_DURATION_EXCEEDED`).
  - Zero width/height, missing video stream, or unreadable containers raise `CorruptMediaError` (`VALIDATION_ERROR`).

---

## 2. Streaming Keyframe Extraction (`extractor.py`)

To avoid loading entire videos into RAM (`RISK-03`), `iter_sampled_video_frames()` streams frames via OpenCV `VideoCapture`:

1. Advances un-sampled packets using **`cap.grab()`** (demuxing without full RGB pixel decoding).
2. Calls **`cap.retrieve()`** only when `timestamp >= next_target_sec` at **`1.0 fps`** (`VIDEO_SAMPLE_FPS = 1`).
3. Hard-caps extraction at **`30` keyframes** (`MAX_VIDEO_KEYFRAMES = 30`) and **`7,200` total grabs** (`max_total_grabs`).
4. Immediately downscales frames whose longest edge exceeds **`1024` px** (`max_frame_edge`) using `cv2.INTER_AREA`.
5. Guarantees `cap.release()` in a `finally:` block.
6. **Corrupt frame tolerance**: Isolated `retrieve()` decode errors increment `skipped_corrupt_frames` and attach a diagnostic warning; if `0` valid keyframes can be decoded from the clip, `CorruptMediaError` is raised.

---

## 3. Shared Frames & Temporal Aggregation

- **Single-pass sharing (`shared_frames`)**: `VisionService.analyze(..., input_type=InputType.VIDEO, shared_frames=...)` accepts pre-extracted `SampledFrame` objects so the backend orchestrator can decode a clip once and pass the exact same bounded keyframes to both Vision and OCR.
- **Frame count reporting**: `VisionResult.sampled_frame_count` records total keyframes inspected (`<= 30`), and `DeepfakePrediction.frames_evaluated` records evaluated frames alongside `DeepfakePrediction.faces_detected`.
- **Temporal pooling (`aggregator.py`)**:
  - Within each frame, multiple detected faces are pooled via **`max`** (`p_deepfake`).
  - Across frames with `>= 1` face, scores are aggregated via **`top_k_mean`** (`k=3`, default) or **`max_pool`**.
  - Frames meeting `frame_flag_threshold` (`0.50`) populate `DeepfakePrediction.flagged_frames` (`FlaggedVideoFrame`) with frame index, timestamp, score, and optional thumbnail PNG URLs.
  - If `0` faces appear across all sampled frames, `DeepfakePrediction` emits `status="missing_results"` without penalizing `visual_risk_score`.
