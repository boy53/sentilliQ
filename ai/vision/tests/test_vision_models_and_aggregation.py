"""Unit tests for VisionModelCard guardrails, loaders, pooling, and flagged frames."""

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from ai.base.registry import sha256_file
from ai.vision.models.errors import VisionIntegrityError, VisionModelCardError
from ai.vision.models.loader import (
    build_torchvision_backbone,
    find_vision_weights_file,
    load_vision_classifier,
)
from ai.vision.models.model_card import VisionModelCard
from ai.vision.video.aggregator import build_flagged_frames, pool_frame_scores
from shared.interfaces.vision_service import SampledFrame


def test_model_card_rejects_unfinetuned_or_imagenet_models() -> None:
    """VisionModelCard rejects un-finetuned models, 1000-class ImageNet, and ImageNet-only data."""
    with pytest.raises(ValidationError):
        VisionModelCard(
            model_id="imagenet-resnet",
            version="1.0.0",
            task="deepfake",
            architecture="torchvision_efficientnet_b0",
            base_model="resnet50",
            is_task_finetuned=False,
            labels=["authentic", "deepfake"],
            label_polarity={"authentic": "authentic", "deepfake": "deepfake"},
            training_datasets=["FaceForensics++"],
            created_at=datetime.now(UTC),
        )

    with pytest.raises(ValidationError):
        VisionModelCard(
            model_id="imagenet-only",
            version="1.0.0",
            task="manipulation",
            architecture="torchvision_vit_b_16",
            base_model="vit_b_16",
            is_task_finetuned=True,
            labels=["authentic", "manipulated"],
            label_polarity={"authentic": "authentic", "manipulated": "manipulated"},
            training_datasets=["ImageNet-1K"],
            created_at=datetime.now(UTC),
        )


def test_torchvision_efficientnet_safetensors_save_load_and_sha_check(tmp_path: Path) -> None:
    """Torchvision EfficientNet-B0 saves/loads via safetensors and verifies SHA-256."""
    from safetensors.torch import save_file

    model_dir = tmp_path / "effnet_manip"
    model_dir.mkdir()
    model = build_torchvision_backbone(
        "torchvision_efficientnet_b0",
        num_labels=2,
        pretrained_imagenet_stem=False,
    )
    state_dict = {k: v.detach().cpu().contiguous() for k, v in model.state_dict().items()}
    weights_path = model_dir / "model.safetensors"
    save_file(state_dict, str(weights_path))

    card = VisionModelCard(
        model_id="effnet-manip-test",
        version="0.1.0",
        task="manipulation",
        architecture="torchvision_efficientnet_b0",
        base_model="torchvision/efficientnet_b0",
        is_task_finetuned=True,
        labels=["authentic", "manipulated"],
        label_polarity={"authentic": "authentic", "manipulated": "manipulated"},
        input_size=64,
        training_datasets=["synthetic-test-fixture"],
        created_at=datetime.now(UTC),
    )
    card.save(model_dir)

    digest = sha256_file(weights_path)
    clf = load_vision_classifier(model_dir, expected_sha256=digest)
    img = np.zeros((64, 64, 3), dtype=np.uint8)
    probs = clf.predict_proba([img])
    assert len(probs) == 1
    assert abs(sum(probs[0]) - 1.0) < 1e-4

    with pytest.raises(VisionIntegrityError):
        load_vision_classifier(model_dir, expected_sha256="0" * 64)


def test_hf_vit_temperature_and_label_mismatch_checks(
    tiny_vision_classifier_factory,
) -> None:
    """HF ViT loader checks num_labels against card and applies temperature scaling."""
    model_dir = tiny_vision_classifier_factory(task="deepfake")
    weights = find_vision_weights_file(model_dir)
    assert weights is not None

    clf = load_vision_classifier(model_dir, expected_sha256=sha256_file(weights))
    img = np.full((32, 32, 3), 128, dtype=np.uint8)
    p_base = clf.predict_proba([img])[0]

    card = VisionModelCard.load(model_dir)
    card.model_copy(update={"temperature": 5.0, "calibrated": True}).save(model_dir)
    hot_clf = load_vision_classifier(model_dir)
    p_hot = hot_clf.predict_proba([img])[0]
    assert abs(p_hot[0] - 0.5) <= abs(p_base[0] - 0.5) + 1e-6

    card.model_copy(
        update={
            "labels": ["authentic", "deepfake", "swap"],
            "label_polarity": {
                "authentic": "authentic",
                "deepfake": "deepfake",
                "swap": "deepfake",
            },
        }
    ).save(model_dir)
    with pytest.raises(VisionModelCardError):
        load_vision_classifier(model_dir)


def test_temporal_pooling_and_flagged_video_frame_thumbnails(tmp_path: Path) -> None:
    """pool_frame_scores supports single_image/max_pool/top_k_mean and builds thumbnails."""
    scores = [0.10, 0.80, 0.90, 0.40, 0.70]
    assert pool_frame_scores(scores, method="max_pool") == 0.9
    assert pool_frame_scores(scores, method="top_k_mean", top_k=3) == 0.8

    arr = np.zeros((64, 64, 3), dtype=np.uint8)
    frames = [
        SampledFrame(frame_index=0, timestamp_seconds=0.0, rgb_array=arr, width=64, height=64),
        SampledFrame(frame_index=5, timestamp_seconds=1.25, rgb_array=arr, width=64, height=64),
    ]
    flagged = build_flagged_frames(
        [(frames[0], 0.20), (frames[1], 0.85)],
        flag_threshold=0.50,
        artifact_output_dir=tmp_path / "thumbs",
        artifact_stem="vid",
        artifact_url_prefix="/media/frames",
    )
    assert len(flagged) == 1
    assert flagged[0].frame_index == 5
    assert flagged[0].thumbnail_url == "/media/frames/vid_frame_5.png"
    assert (tmp_path / "thumbs" / "vid_frame_5.png").is_file()
