# Model evaluation and usage rights

The current manifest is `model_artifacts/registry.yaml`. Its model identifiers, versions,
checksum and license annotations identify the configured artifacts. Commercial use
requires verified rights for model, training data and distribution.

| Component | Registry and expected output | Evaluation status |
| --- | --- | --- |
| TinyBERT credibility | `tinybert-4l-credibility-v2-2` v2.2.0, English linguistic indicator, PyTorch. Registry marks combined training corpus research-only. | Checked-in local artifact report lists 3,413 test items, accuracy 0.875769, macro-F1 0.875557, ECE 0.038205 and selective coverage 0.812189. These are historical artifact results. Independence and applicability to operational claims were not verified in this pass. |
| Stance | `nli-deberta-v3-xsmall` v1.0.0, passage–claim stance, PyTorch. Registry records MIT/Apache terms for the base. | Service paths and regression fixtures are available. Operational contradiction precision and calibration remain unmeasured. |
| Embedding | `all-MiniLM-L6-v2` v1.0.0, sentence embeddings, PyTorch, Apache-2.0 per manifest. | Used for passage ranking and HDBSCAN evidence groups when available. Stable longitudinal event quality remains unmeasured. |
| Vision | YuNet ONNX face detection, ViT deepfake baseline and DINOv2 manipulation baseline. Registry records MIT or Apache-2.0. | See [vision evaluation](VISION_EVALUATION.md) for historical evaluations. Operational transformations, device/source shift, and video sampling error need new tests. |
| OCR and geolocation | EasyOCR, spaCy, local caches and optional Nominatim. | See [OCR](OCR_TESTING.md) and [geolocation](GEOLOCATION_MODULE.md). Text extraction and topological context are evidence cues. Representative Urdu and Roman Urdu quality remains unmeasured. |

The evidence score uses heuristic relevance, stance, document diversity and cluster
signals. It has no probability interpretation. Validate ranking with recall@k and
citation precision. Report stance confusion matrices and abstention coverage,
event B-cubed precision/recall and time-to-cluster, media robustness slices, and cold
and warm throughput and peak RSS. Use independent labels and group training splits by
event, time and source to reduce leakage. Record misses, calibration, license and
hardware costs with each model version.
