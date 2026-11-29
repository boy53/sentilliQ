"""Smoke tests for video-level split leakage check, training, calibration, eval, register."""

import json
from pathlib import Path

import pytest

from ai.base.registry import ModelRegistry
from ai.vision.evaluation.evaluate import evaluate_vision_model
from ai.vision.models.model_card import VisionModelCard
from ai.vision.tests.conftest import make_synthetic_image
from ai.vision.training.calibrate import calibrate_vision_model
from ai.vision.training.config import VisionDatasetConfig, VisionTrainingConfig
from ai.vision.training.datasets import load_vision_manifest
from ai.vision.training.register_model import register_vision_artifact
from ai.vision.training.train_classifier import train_vision_from_config


def test_deepfake_manifest_rejects_cross_split_video_leakage(tmp_path: Path) -> None:
    """load_vision_manifest raises ValueError when the same video_id spans train and test."""
    img1 = make_synthetic_image(tmp_path / "f1.jpg", size=(32, 32))
    img2 = make_synthetic_image(tmp_path / "f2.jpg", size=(32, 32))
    manifest = tmp_path / "leaky.jsonl"
    rows = [
        {"image_path": str(img1), "label": "deepfake", "split": "train", "video_id": "vid_001"},
        {"image_path": str(img2), "label": "deepfake", "split": "test", "video_id": "vid_001"},
    ]
    manifest.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="leakage"):
        load_vision_manifest(manifest, require_disjoint_groups=True)


def test_vision_training_calibration_evaluation_and_registration_smoke(
    tiny_vision_classifier_factory,
    tmp_path: Path,
) -> None:
    """Offline Vision train -> calibrate -> evaluate (video + JPEG slices) -> register smoke."""
    base_dir = tiny_vision_classifier_factory(task="deepfake")
    img_dir = tmp_path / "imgs"
    manifest_rows = []
    for split_name, groups in (
        ("train", [("g_tr_a", "authentic"), ("g_tr_b", "deepfake")]),
        ("valid", [("g_va_a", "authentic"), ("g_va_b", "deepfake")]),
        ("test", [("g_te_a", "authentic"), ("g_te_b", "deepfake")]),
    ):
        for gid, lbl in groups:
            for frame_idx in range(2):
                p = make_synthetic_image(
                    img_dir / f"{gid}_{frame_idx}.jpg",
                    fmt="JPEG",
                    size=(32, 32),
                )
                manifest_rows.append(
                    {
                        "image_path": str(p),
                        "label": lbl,
                        "split": split_name,
                        "video_id": gid,
                    }
                )

    manifest_path = tmp_path / "manifest.jsonl"
    manifest_path.write_text(
        "\n".join(json.dumps(r) for r in manifest_rows) + "\n",
        encoding="utf-8",
    )
    out_dir = tmp_path / "trained_vision"

    cfg = VisionTrainingConfig(
        task="deepfake",
        architecture="hf_vit",
        model_id="smoke-deepfake-vit",
        version="0.1.0",
        base_model=str(base_dir),
        pretrained_backbone=False,
        dataset=VisionDatasetConfig(manifest_path=manifest_path, require_disjoint_groups=True),
        labels=["authentic", "deepfake"],
        label_polarity={"authentic": "authentic", "deepfake": "deepfake"},
        input_size=32,
        batch_size=2,
        eval_batch_size=2,
        epochs=1,
        jpeg_aug_quality_range=(60, 90),
        device="cpu",
        output_dir=out_dir,
        training_datasets=["synthetic-smoke-fixture"],
    )

    saved_dir = train_vision_from_config(cfg)
    assert (saved_dir / "model_card.json").is_file()
    assert (saved_dir / "training_log.json").is_file()
    assert VisionModelCard.load(saved_dir).calibrated is False

    reg_path = tmp_path / "registry.yaml"
    with pytest.raises(RuntimeError):
        register_vision_artifact(
            role="vision_deepfake",
            model_dir=saved_dir,
            registry_path=reg_path,
        )

    cal_path = calibrate_vision_model(saved_dir, cfg, split="valid")
    assert cal_path.is_file()
    assert VisionModelCard.load(saved_dir).calibrated is True

    eval_json, eval_md = evaluate_vision_model(saved_dir, cfg, split="test")
    assert eval_json.is_file()
    assert eval_md.is_file()
    eval_data = json.loads(eval_json.read_text(encoding="utf-8"))
    assert "video_top_k_mean" in eval_data
    assert "qf_70" in eval_data["jpeg_robustness_slices"]
    assert "qf_50" in eval_data["jpeg_robustness_slices"]

    entry = register_vision_artifact(
        role="vision_deepfake",
        model_dir=saved_dir,
        registry_path=reg_path,
    )
    assert entry.model_id == "smoke-deepfake-vit"
    assert ModelRegistry.load(reg_path).get("vision_deepfake") is not None
