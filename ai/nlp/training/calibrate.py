"""Post-hoc temperature scaling calibration CLI minimizing validation NLL."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import numpy as np

from ai.nlp.evaluation.metrics import expected_calibration_error, negative_log_likelihood
from ai.nlp.models.model_card import NLPModelCard
from ai.nlp.preprocessing.tokenization import tokenize_batch
from ai.nlp.training.config import TrainingConfig, load_training_config
from ai.nlp.training.dataset_loader import load_training_splits


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits, axis=-1, keepdims=True)
    exp_vals = np.exp(shifted)
    return exp_vals / np.sum(exp_vals, axis=-1, keepdims=True)


def calibrate_model(
    model_dir: Path,
    config: TrainingConfig,
    *,
    split: Literal["valid", "test"] = "valid",
) -> Path:
    """Fit a scalar temperature on validation logits and update model_card.json."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    resolved_dir = Path(model_dir).resolve()
    card = NLPModelCard.load(resolved_dir)
    splits = load_training_splits(config)
    examples = splits.valid if split == "valid" else splits.test
    if not examples:
        raise ValueError(f"Calibration split '{split}' is empty.")

    label2id = {label: idx for idx, label in enumerate(card.labels)}
    y_true = [label2id[ex.label] for ex in examples]

    device = "cuda" if (config.device in ("cuda", "auto") and torch.cuda.is_available()) else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(str(resolved_dir), local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(
        str(resolved_dir),
        local_files_only=True,
    )
    model.to(device)
    model.eval()

    logit_batches: list[np.ndarray] = []
    with torch.inference_mode():
        for start in range(0, len(examples), config.eval_batch_size):
            batch_texts = [ex.text for ex in examples[start : start + config.eval_batch_size]]
            encoded = tokenize_batch(tokenizer, batch_texts, card.max_length)
            moved = {
                key: val.to(device) if hasattr(val, "to") else val for key, val in encoded.items()
            }
            logits = model(**moved).logits.detach().cpu().numpy()
            logit_batches.append(logits)

    all_logits = np.concatenate(logit_batches, axis=0)
    probs_before = _softmax(all_logits)
    nll_before = negative_log_likelihood(y_true, probs_before)
    ece_before = expected_calibration_error(y_true, probs_before)

    candidates = [round(0.50 + 0.02 * step, 2) for step in range(101)] + [
        round(2.55 + 0.05 * step, 2) for step in range(50)
    ]
    best_temp = 1.0
    best_nll = float("inf")
    for temp in candidates:
        scaled = _softmax(all_logits / temp)
        nll = negative_log_likelihood(y_true, scaled)
        if nll < best_nll:
            best_nll = nll
            best_temp = temp

    probs_after = _softmax(all_logits / best_temp)
    nll_after = negative_log_likelihood(y_true, probs_after)
    ece_after = expected_calibration_error(y_true, probs_after)

    def _coverage_at_0_50(prob_mat: np.ndarray) -> tuple[float, float | None]:
        margins = (
            np.abs(prob_mat[:, 0] - prob_mat[:, 1])
            if prob_mat.shape[1] == 2
            else (np.max(prob_mat, axis=1) - np.partition(prob_mat, -2, axis=1)[:, -2])
        )
        preds = np.argmax(prob_mat, axis=1)
        accepted = margins >= 0.50
        cov = round(float(np.mean(accepted)), 6) if len(margins) else 0.0
        if not np.any(accepted):
            return cov, None
        acc = round(float(np.mean(preds[accepted] == np.asarray(y_true)[accepted])), 6)
        return cov, acc

    cov_before, acc_before = _coverage_at_0_50(probs_before)
    cov_after, acc_after = _coverage_at_0_50(probs_after)

    updated_card = card.model_copy(
        update={
            "temperature": best_temp,
            "calibrated": True,
        }
    )
    updated_card.save(resolved_dir)

    report = {
        "model_id": card.model_id,
        "split": split,
        "samples": len(examples),
        "best_temperature": best_temp,
        "nll_before": nll_before,
        "nll_after": nll_after,
        "ece_before": ece_before,
        "ece_after": ece_after,
        "selective_coverage_before_0_50": cov_before,
        "selective_accuracy_before_0_50": acc_before,
        "selective_coverage_after_0_50": cov_after,
        "selective_accuracy_after_0_50": acc_after,
        "calibrated_at": datetime.now(UTC).isoformat(),
    }
    cal_path = resolved_dir / "calibration.json"
    cal_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return cal_path


def main() -> None:
    """CLI entrypoint for temperature scaling calibration."""
    parser = argparse.ArgumentParser(
        description="Calibrate NLP model temperature on validation set."
    )
    parser.add_argument("--model-dir", type=Path, required=True, help="Trained model directory.")
    parser.add_argument("--config", type=Path, required=True, help="Training YAML config.")
    parser.add_argument(
        "--split",
        choices=["valid", "test"],
        default="valid",
        help="Validation split used for temperature search.",
    )
    args = parser.parse_args()

    cfg = load_training_config(args.config)
    cal_path = calibrate_model(args.model_dir, cfg, split=args.split)
    print(f"Calibration complete. Report written to {cal_path}")


if __name__ == "__main__":
    main()
