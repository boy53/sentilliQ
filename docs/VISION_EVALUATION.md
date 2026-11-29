# Vision Evaluation Protocol & Reproducibility (`ai/vision/evaluation/`)

## 1. Evaluation Protocol

1. **Video / Identity-Level Split Disjointness (`RISK-02`)**: `load_vision_manifest()` enforces `require_disjoint_groups=True` for `deepfake` training/evaluation, raising `ValueError` if any `group_id` / `video_id` appears in more than one split (`train`, `valid`, `test`).
2. **Cross-Dataset Generalization**: Deepfake classifiers trained on FaceForensics++ (`c23`) should be evaluated on held-out Celeb-DF v2 manifests to measure out-of-distribution generalization.
3. **Social-Compression Robustness Slices**: `ai.vision.evaluation.evaluate` automatically re-evaluates the test split under simulated JPEG recompression (`QF=70` and `QF=50`) alongside native image quality.
4. **Post-Hoc Calibration**: `ai.vision.training.calibrate` fits a scalar temperature \( T \in [0.50, 5.00] \) on validation logits minimizing NLL, reporting pre/post NLL and ECE.

---

## 2. Recorded Metrics (`ai/vision/evaluation/metrics.py`)

- **Frame / Image-Level**: Per-class Precision/Recall/F1, Accuracy, Macro-F1, Weighted-F1, Confusion Matrix, `ROC-AUC`, `ECE` (15 bins), multiclass `Brier Score`, and `NLL`.
- **Video-Level Aggregation**: Pools per-frame probabilities by `group_id` / `video_id` using both `top_k_mean` (`k=3`) and `max_pool`, reporting video-level Macro-F1 and `ROC-AUC`.
- **Compression Slices**: Accuracy, Macro-F1, and `ROC-AUC` at native quality, `QF=70`, and `QF=50`.

---

## 3. Benchmark Results

> **Status: Not yet evaluated — populate from `eval_<split>.json`**
>
> No trained manipulation or deepfake weights are bundled in `model_artifacts/`, and no fabricated accuracy or AUC numbers are reported. Run the commands in Section 4 after obtaining dataset access and populate this table strictly from `eval_test.json`.

| Model ID | Task & Test Split | Image/Frame Acc | Image/Frame AUC | Video `top_k_mean` AUC | `QF=50` AUC | ECE |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `efficientnet-b0-ffpp-deepfake` | FF++ `c23` (`test`) | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* |
| `efficientnet-b0-ffpp-deepfake` | Celeb-DF v2 (cross-dataset) | *Pending* | *Pending* | *Pending* | *Pending* | *Pending* |
| `vit-b16-casia-manipulation` | CASIA v2.0 + CIFAKE (`test`) | *Pending* | *Pending* | *N/A* | *Pending* | *Pending* |

---

## 4. Reproducibility Commands

```powershell
. .\scripts\_common.ps1
$VenvPython = Join-Path (Get-BackendVenvDir -RepoRoot $PWD) "Scripts\python.exe"

# 1. Fine-tune
& $VenvPython -m ai.vision.training.train_classifier --config ai/vision/training/configs/deepfake_ffpp_efficientnet.yaml

# 2. Calibrate on validation split
& $VenvPython -m ai.vision.training.calibrate --model-dir model_artifacts/vision/efficientnet-b0-ffpp-deepfake --config ai/vision/training/configs/deepfake_ffpp_efficientnet.yaml

# 3. Evaluate (writes eval_test.json and eval_test.md)
& $VenvPython -m ai.vision.evaluation.evaluate --model-dir model_artifacts/vision/efficientnet-b0-ffpp-deepfake --config ai/vision/training/configs/deepfake_ffpp_efficientnet.yaml --split test

# 4. Register evaluated model
& $VenvPython -m ai.vision.training.register_model --role vision_deepfake --model-dir model_artifacts/vision/efficientnet-b0-ffpp-deepfake
```

---

## 5. Automated Test Suite (`ai/vision/tests/`)

The automated Vision test suite runs offline using synthetic images/MP4 clips and a test-only randomly initialized tiny ViT (`test-tiny-vision-random`) inside `tmp_path` to validate end-to-end plumbing, ImageNet rejection, EXIF/ELA forensics, video duration/size limits, and CLI workflows without registering or reporting test fixtures as real models.
