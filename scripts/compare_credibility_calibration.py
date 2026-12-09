"""Compare local credibility checkpoints on the same held-out TSV without editing artifacts."""

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.nlp.evaluation.metrics import (  # noqa: E402
    classification_report,
    expected_calibration_error,
    negative_log_likelihood,
    selective_metrics,
)
from ai.nlp.models.loader import load_sequence_classifier  # noqa: E402


def temperature_variant(
    probabilities: list[list[float]], fitted_temperature: float, target_temperature: float
) -> list[list[float]]:
    if fitted_temperature == target_temperature:
        return probabilities
    result = []
    power = fitted_temperature / target_temperature
    for row in probabilities:
        scaled = [max(probability, 1e-12) ** power for probability in row]
        total = sum(scaled)
        result.append([value / total for value in scaled])
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("checkpoints", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.set_num_interop_threads(1)
    with args.dataset.open(encoding="utf-8", newline="") as handle:
        csv.field_size_limit(32 * 1024 * 1024)
        cases = list(csv.DictReader(handle, delimiter="\t"))
    texts = [sample["text"] for sample in cases]
    result = {
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "samples": len(cases),
        "threshold": 0.50,
        "checkpoints": {},
    }
    for path in args.checkpoints:
        model = load_sequence_classifier(path, batch_size=64)
        labels = [model.card.labels.index(sample["label"]) for sample in cases]
        probabilities = model.predict_proba(texts)
        output = {}
        for target in sorted({0.95, 1.18, model.card.temperature}):
            scaled = temperature_variant(probabilities, model.card.temperature, target)
            predictions = [max(range(len(row)), key=row.__getitem__) for row in scaled]
            margins = [max(row) - min(row) for row in scaled]
            output[str(target)] = {
                "accuracy": classification_report(labels, predictions, model.card.labels)[
                    "accuracy"
                ],
                "ece": expected_calibration_error(labels, scaled),
                "nll": negative_log_likelihood(labels, scaled),
                "selective": selective_metrics(
                    margins, [a == b for a, b in zip(labels, predictions, strict=True)], 0.50
                ),
            }
        result["checkpoints"][model.card.model_id] = output
    rendered = json.dumps(result, indent=2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
