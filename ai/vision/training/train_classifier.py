"""Fine-tuning CLI for EfficientNet-B0, ViT-B/16, and Hugging Face ViT vision classifiers."""

import argparse
import json
import random
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np

from ai.vision.evaluation.metrics import classification_report
from ai.vision.models.loader import build_torchvision_backbone
from ai.vision.models.model_card import VisionModelCard
from ai.vision.preprocessing.image import preprocess_rgb_batch
from ai.vision.training.config import VisionTrainingConfig, load_vision_training_config
from ai.vision.training.datasets import (
    VisionManifestSample,
    apply_forensic_augmentations,
    load_rgb_for_training,
    load_vision_manifest,
)


def _set_seeds(seed: int, torch_mod: Any) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch_mod.manual_seed(seed)
    if torch_mod.cuda.is_available():
        torch_mod.cuda.manual_seed_all(seed)


def _resolve_device(requested: str, torch_mod: Any) -> str:
    if requested in ("cuda", "auto") and torch_mod.cuda.is_available():
        return "cuda"
    return "cpu"


def _encode_batch(
    samples: list[VisionManifestSample],
    *,
    config: VisionTrainingConfig,
    processor: Any | None,
    augment: bool,
    rng: random.Random,
    device: str,
) -> Any:
    rgb_list = [load_rgb_for_training(s.image_path) for s in samples]
    if augment:
        rgb_list = [
            apply_forensic_augmentations(
                rgb,
                rng=rng,
                jpeg_quality_range=config.jpeg_aug_quality_range,
            )
            for rgb in rgb_list
        ]

    if config.architecture == "hf_vit":
        from PIL import Image

        pil_imgs = [Image.fromarray(rgb, mode="RGB") for rgb in rgb_list]
        encoded = processor(images=pil_imgs, return_tensors="pt")  # type: ignore[misc]
        return {k: v.to(device) if hasattr(v, "to") else v for k, v in encoded.items()}

    return preprocess_rgb_batch(rgb_list, input_size=config.input_size).to(device)


def _forward_logits(model: Any, batch_inputs: Any, architecture: str) -> Any:
    if architecture == "hf_vit":
        return model(**batch_inputs).logits
    return model(batch_inputs)


def _save_checkpoint(
    *,
    model: Any,
    processor: Any | None,
    architecture: str,
    target_dir: Path,
) -> None:
    if architecture == "hf_vit":
        model.save_pretrained(str(target_dir))
        if processor is not None:
            processor.save_pretrained(str(target_dir))
        return

    from safetensors.torch import save_file

    state_dict = {k: v.detach().cpu().contiguous() for k, v in model.state_dict().items()}
    save_file(state_dict, str(target_dir / "model.safetensors"))


def _evaluate_valid(
    model: Any,
    processor: Any | None,
    samples: list[VisionManifestSample],
    label2id: dict[str, int],
    config: VisionTrainingConfig,
    device: str,
    torch_mod: Any,
) -> dict[str, Any]:
    if not samples:
        return {"total": 0, "accuracy": 0.0, "macro_f1": 0.0}

    model.eval()
    rng = random.Random(config.seed)
    y_true = [label2id[s.label] for s in samples]
    y_pred: list[int] = []
    with torch_mod.inference_mode():
        for start in range(0, len(samples), config.eval_batch_size):
            batch = samples[start : start + config.eval_batch_size]
            batch_inputs = _encode_batch(
                batch,
                config=config,
                processor=processor,
                augment=False,
                rng=rng,
                device=device,
            )
            logits = _forward_logits(model, batch_inputs, config.architecture)
            preds = logits.argmax(dim=-1).detach().cpu().tolist()
            y_pred.extend(int(p) for p in preds)
    return classification_report(y_true, y_pred, config.labels)


def train_vision_from_config(
    config: VisionTrainingConfig,
    *,
    output_dir: Path | None = None,
    epochs: int | None = None,
    max_train_examples: int | None = None,
) -> Path:
    """Fine-tune a task-specific vision classifier and save weights, card, and training log."""
    import torch
    import torchvision

    started_at = datetime.now(UTC)
    _set_seeds(config.seed, torch)
    device = _resolve_device(config.device, torch)

    splits = load_vision_manifest(
        config.dataset.manifest_path,
        require_disjoint_groups=config.dataset.require_disjoint_groups,
        valid_labels=set(config.labels),
    )
    train_cap = max_train_examples if max_train_examples is not None else config.max_train_examples
    train_samples = splits["train"][:train_cap] if train_cap is not None else list(splits["train"])
    valid_samples = list(splits["valid"])
    if not train_samples:
        raise ValueError("Vision training split is empty.")

    labels = list(config.labels)
    label2id = {lbl: idx for idx, lbl in enumerate(labels)}
    id2label = {idx: lbl for idx, lbl in enumerate(labels)}

    processor: Any = None
    if config.architecture == "hf_vit":
        from transformers import AutoImageProcessor, AutoModelForImageClassification

        local_only = Path(config.base_model).is_dir()
        processor = AutoImageProcessor.from_pretrained(
            config.base_model,
            local_files_only=local_only,
        )
        model = AutoModelForImageClassification.from_pretrained(
            config.base_model,
            num_labels=len(labels),
            id2label=id2label,
            label2id=label2id,
            ignore_mismatched_sizes=True,
            local_files_only=local_only,
        )
    else:
        model = build_torchvision_backbone(
            config.architecture,
            num_labels=len(labels),
            pretrained_imagenet_stem=config.pretrained_backbone,
        )
    model.to(device)

    label_counts = Counter(s.label for s in train_samples)
    weights_tensor = None
    if config.class_weighting:
        total_train = float(len(train_samples))
        num_classes = float(len(labels))
        weights = [
            (total_train / (num_classes * float(label_counts[lbl])))
            if label_counts[lbl] > 0
            else 1.0
            for lbl in labels
        ]
        weights_tensor = torch.tensor(weights, dtype=torch.float32, device=device)

    criterion = torch.nn.CrossEntropyLoss(weight=weights_tensor)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=config.learning_rate,
        weight_decay=config.weight_decay,
    )

    target_dir = (output_dir if output_dir is not None else config.resolved_output_dir()).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    num_epochs = epochs if epochs is not None else config.epochs
    rng = random.Random(config.seed)
    best_macro_f1 = -1.0
    no_improve = 0
    epoch_history: list[dict[str, Any]] = []

    for epoch_idx in range(1, num_epochs + 1):
        model.train()
        shuffled = list(train_samples)
        rng.shuffle(shuffled)
        total_loss = 0.0
        batches_run = 0

        for start in range(0, len(shuffled), config.batch_size):
            batch = shuffled[start : start + config.batch_size]
            batch_inputs = _encode_batch(
                batch,
                config=config,
                processor=processor,
                augment=True,
                rng=rng,
                device=device,
            )
            targets = torch.tensor(
                [label2id[s.label] for s in batch],
                dtype=torch.long,
                device=device,
            )
            optimizer.zero_grad()
            logits = _forward_logits(model, batch_inputs, config.architecture)
            loss = criterion(logits, targets)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), config.grad_clip)
            optimizer.step()

            total_loss += float(loss.detach().cpu().item())
            batches_run += 1

        avg_loss = round(total_loss / float(max(1, batches_run)), 6)
        val_report = _evaluate_valid(
            model,
            processor,
            valid_samples,
            label2id,
            config,
            device,
            torch,
        )
        val_macro_f1 = float(val_report.get("macro_f1", 0.0))
        epoch_history.append(
            {
                "epoch": epoch_idx,
                "train_loss": avg_loss,
                "valid_accuracy": val_report.get("accuracy", 0.0),
                "valid_macro_f1": val_macro_f1,
            }
        )

        if not valid_samples or val_macro_f1 > best_macro_f1:
            best_macro_f1 = val_macro_f1
            no_improve = 0
            _save_checkpoint(
                model=model,
                processor=processor,
                architecture=config.architecture,
                target_dir=target_dir,
            )
        else:
            no_improve += 1
            if no_improve >= config.early_stopping_patience:
                break

    finished_at = datetime.now(UTC)
    card = VisionModelCard(
        model_id=config.model_id,
        version=config.version,
        task=config.task,
        architecture=config.architecture,
        base_model=config.base_model,
        is_task_finetuned=True,
        labels=labels,
        label_polarity=config.label_polarity,
        synthetic_labels=config.synthetic_labels,
        input_size=config.input_size,
        temperature=1.0,
        calibrated=False,
        is_baseline=False,
        training_datasets=config.training_datasets,
        license=config.license,
        created_at=finished_at,
        metrics_files=[],
    )
    card.save(target_dir)

    log_payload = {
        "model_id": config.model_id,
        "version": config.version,
        "task": config.task,
        "architecture": config.architecture,
        "base_model": config.base_model,
        "device": device,
        "seed": config.seed,
        "started_at": started_at.isoformat(),
        "finished_at": finished_at.isoformat(),
        "torch_version": torch.__version__,
        "torchvision_version": torchvision.__version__,
        "split_sizes": {
            "train": len(train_samples),
            "valid": len(valid_samples),
            "test": len(splits["test"]),
        },
        "train_label_distribution": dict(label_counts),
        "epochs": epoch_history,
        "best_valid_macro_f1": best_macro_f1,
    }
    (target_dir / "training_log.json").write_text(
        json.dumps(log_payload, indent=2),
        encoding="utf-8",
    )
    return target_dir


def main() -> None:
    """CLI entrypoint for fine-tuning Vision manipulation or deepfake classifiers."""
    parser = argparse.ArgumentParser(description="Fine-tune a Vision forensics/deepfake model.")
    parser.add_argument("--config", type=Path, required=True, help="Path to YAML config.")
    parser.add_argument("--output-dir", type=Path, default=None, help="Override output dir.")
    parser.add_argument("--epochs", type=int, default=None, help="Override epoch count.")
    parser.add_argument("--max-train-examples", type=int, default=None, help="Optional cap.")
    args = parser.parse_args()

    cfg = load_vision_training_config(args.config)
    saved = train_vision_from_config(
        cfg,
        output_dir=args.output_dir,
        epochs=args.epochs,
        max_train_examples=args.max_train_examples,
    )
    print(f"Vision training complete. Artifacts saved to {saved}")


if __name__ == "__main__":
    main()
