"""End-to-end Google Colab T4 GPU pipeline: dataset prep -> train -> calibrate -> eval -> probe."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _upload_to_hf(model_dir: Path, hf_repo: str, hf_token: str | None) -> str:
    from huggingface_hub import HfApi

    api = HfApi(token=hf_token)
    api.create_repo(repo_id=hf_repo, repo_type="model", private=True, exist_ok=True)
    allow_patterns = [
        "config.json",
        "model.safetensors",
        "pytorch_model.bin",
        "tokenizer*",
        "spm.model",
        "special_tokens_map.json",
        "added_tokens.json",
        "model_card.json",
        "training_log.json",
        "calibration.json",
        "eval_test.json",
        "eval_test.md",
        "probe_report.json",
        "probe_report.md",
    ]
    api.upload_folder(
        folder_path=str(model_dir),
        repo_id=hf_repo,
        repo_type="model",
        allow_patterns=allow_patterns,
        commit_message="Upload calibrated sentilliQ v2 NLP credibility checkpoint",
    )
    return f"https://huggingface.co/{hf_repo}"


def main() -> None:
    """Run full v2 NLP training, calibration, evaluation, and optional HF upload."""
    import torch

    from ai.base.registry import sha256_file
    from ai.nlp.evaluation.evaluate import evaluate_model
    from ai.nlp.models.loader import find_weights_file
    from ai.nlp.training.calibrate import calibrate_model
    from ai.nlp.training.config import load_training_config
    from ai.nlp.training.prepare_v2_dataset import build_combined_v2_dataset
    from ai.nlp.training.train_classifier import train_from_config
    from scripts.benchmark_nlp_probe import render_probe_markdown, run_probe_benchmark

    parser = argparse.ArgumentParser(description="Turnkey Colab GPU NLP v2 training runner.")
    parser.add_argument(
        "--config",
        type=Path,
        default=REPO_ROOT / "ai" / "nlp" / "training" / "configs" / "credibility_multi_v2.yaml",
    )
    parser.add_argument("--epochs", type=int, default=None)
    parser.add_argument("--news-train-per-class", type=int, default=6000)
    parser.add_argument("--news-eval-per-class", type=int, default=1200)
    parser.add_argument("--skip-dataset-prep", action="store_true")
    parser.add_argument("--hf-repo", type=str, default=os.getenv("NLP_MODEL_HF_REPO", "").strip())
    parser.add_argument(
        "--hf-token",
        type=str,
        default=(os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN") or "").strip(),
    )
    args = parser.parse_args()

    print(
        f"PyTorch {torch.__version__} | cuda_available={torch.cuda.is_available()}"
        + (f" ({torch.cuda.get_device_name(0)})" if torch.cuda.is_available() else " [CPU SLOW!]")
    )
    if not torch.cuda.is_available():
        print(
            "WARNING: Running without CUDA GPU. Select 'T4 GPU' in Colab Runtime for fast training."
        )

    if not args.skip_dataset_prep:
        print("Step 1/5: Preparing cleaned multi-domain combined_v2 dataset...")
        ds_dir = build_combined_v2_dataset(
            news_train_per_class=args.news_train_per_class,
            news_eval_per_class=args.news_eval_per_class,
        )
        print(f"Dataset ready at {ds_dir}")

    cfg = load_training_config(args.config)
    print(f"Step 2/5: Fine-tuning {cfg.base_model} -> {cfg.model_id}...")
    model_dir = train_from_config(cfg, epochs=args.epochs)

    print("Step 3/5: Fitting temperature calibration on valid split...")
    cal_path = calibrate_model(model_dir, cfg, split="valid")
    print(cal_path.read_text(encoding="utf-8"))

    print("Step 4/5: Evaluating test split (@ confidence threshold 0.50)...")
    eval_json, eval_md = evaluate_model(model_dir, cfg, split="test", threshold=0.50)
    print(eval_md.read_text(encoding="utf-8"))

    print("Step 5/5: Running 7-case real-world & hoax verification probe benchmark...")
    probe = run_probe_benchmark(model_dir=model_dir, threshold=0.50)
    probe_md = render_probe_markdown(probe)
    (model_dir / "probe_report.json").write_text(json.dumps(probe, indent=2), encoding="utf-8")
    (model_dir / "probe_report.md").write_text(probe_md, encoding="utf-8")
    print(probe_md)

    weights = find_weights_file(model_dir)
    if weights is None:
        raise FileNotFoundError(f"Expected trained weights file in {model_dir}.")
    weights_sha = sha256_file(weights)
    print("\n=== Registry Snippet for model_artifacts/registry.yaml ===")
    print(
        f"  nlp_credibility:\n"
        f"    model_id: {cfg.model_id}\n"
        f"    version: {cfg.version}\n"
        f"    task: credibility\n"
        f"    runtime: pytorch\n"
        f"    path: nlp/{cfg.model_id}\n"
        f"    weights_sha256: {weights_sha}\n"
        f"    base_model: {cfg.base_model}\n"
        f"    is_baseline: false\n"
        f"    calibrated: true\n"
        f"    license: {cfg.license}"
    )

    if args.hf_repo:
        print(f"\nUploading trained checkpoint to Hugging Face Hub repo '{args.hf_repo}'...")
        repo_url = _upload_to_hf(model_dir, args.hf_repo, args.hf_token or None)
        print(f"Uploaded to: {repo_url}")


if __name__ == "__main__":
    main()
