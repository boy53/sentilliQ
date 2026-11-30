"""Explicit opt-in CLI for downloading verified baseline vision artifacts."""

import argparse
from datetime import UTC, datetime
from pathlib import Path

from ai.vision.config import REPO_ROOT
from ai.vision.models.model_card import VisionModelCard


def download_yunet_face_detector(output_dir: Path) -> Path:
    """Download OpenCV Zoo YuNet face detector ONNX weights (MIT license)."""
    from huggingface_hub import hf_hub_download

    target_dir = Path(output_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    downloaded = hf_hub_download(
        repo_id="opencv/face_detection_yunet",
        filename="face_detection_yunet_2023mar.onnx",
        local_dir=str(target_dir),
    )
    return Path(downloaded)


def download_vit_deepfake_baseline(output_dir: Path) -> Path:
    """Download dima806/deepfake_vs_real_image_detection (Apache-2.0) + write model card."""
    from huggingface_hub import HfApi, snapshot_download

    repo_id = "dima806/deepfake_vs_real_image_detection"
    api = HfApi()
    revision = api.model_info(repo_id).sha

    target_dir = Path(output_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id=repo_id,
        revision=revision,
        local_dir=str(target_dir),
        allow_patterns=["config.json", "preprocessor_config.json", "model.safetensors"],
    )

    card = VisionModelCard(
        model_id="vit-deepfake-vs-real-baseline",
        version="1.0.0",
        task="deepfake",
        architecture="hf_vit",
        base_model=repo_id,
        is_task_finetuned=True,
        labels=["Real", "Fake"],
        label_polarity={"Real": "authentic", "Fake": "deepfake"},
        input_size=224,
        temperature=1.0,
        calibrated=False,
        is_baseline=True,
        training_datasets=[
            "Deepfake vs Real Faces Kaggle/community subset (concept-drift caveat per author)"
        ],
        license="Apache-2.0 (per Hugging Face model card)",
        source_url=f"https://huggingface.co/{repo_id}",
        source_revision=revision,
        created_at=datetime.now(UTC),
    )
    return card.save(target_dir)


def main() -> None:
    """CLI entrypoint for downloading verified baseline vision models."""
    parser = argparse.ArgumentParser(description="Download baseline vision artifacts.")
    parser.add_argument(
        "--preset",
        choices=["yunet-face-detector", "vit-deepfake-baseline"],
        required=True,
        help="Baseline artifact preset to download locally.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Optional target output directory.",
    )
    args = parser.parse_args()

    if args.preset == "yunet-face-detector":
        out = args.output_dir or (REPO_ROOT / "model_artifacts" / "vision" / "yunet_face_detector")
        path = download_yunet_face_detector(out)
        print(f"Downloaded YuNet face detector to {path}")
    else:
        out = args.output_dir or (
            REPO_ROOT / "model_artifacts" / "vision" / "vit_deepfake_baseline"
        )
        card_path = download_vit_deepfake_baseline(out)
        print(f"Downloaded ViT deepfake baseline and wrote model card to {card_path}")


if __name__ == "__main__":
    main()
