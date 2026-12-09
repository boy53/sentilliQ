"""Fine-tune TinyBERT for short claims and compare it on held-out data."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    """Save intermediate features and the fitted head so an interrupted run can resume."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    parser.add_argument("--last-block", action="store_true", help="Train the final encoder block.")
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be positive")

    import torch
    from torch.nn import functional as F
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    from ai.base.fetch import stage_local_ntfs_model_dir
    from ai.base.registry import sha256_file
    from ai.nlp.evaluation.metrics import classification_report
    from ai.nlp.models.model_card import NLPModelCard
    from ai.nlp.preprocessing.text import count_alphabetic_tokens
    from ai.nlp.preprocessing.tokenization import tokenize_batch
    from ai.nlp.training.config import load_training_config
    from ai.nlp.training.dataset_loader import load_training_splits

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    torch.manual_seed(42)
    target = args.output.resolve()
    cache = args.cache.resolve()
    baseline = REPO_ROOT / "model_artifacts/nlp/tinybert-4l-credibility-v2"
    if target == baseline or (target / "comparison.json").exists():
        parser.error("Choose an output directory without a completed comparison")
    target.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)

    def write_json(name, payload):
        destination = target / name
        tmp = destination.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(destination)

    cfg = load_training_config(
        REPO_ROOT / "ai/nlp/training/configs/credibility_multi_v2_tinybert_cpu.yaml"
    )
    card = NLPModelCard.load(baseline)
    model_sha = sha256_file(baseline / "model.safetensors")
    stage = stage_local_ntfs_model_dir(baseline, model_sha)
    print("Loading the baseline and checking dataset splits.", flush=True)
    model = AutoModelForSequenceClassification.from_pretrained(str(stage), local_files_only=True)
    model.eval()
    tokenizer = AutoTokenizer.from_pretrained(str(stage), local_files_only=True)
    if model.config.model_type != "bert" or card.labels != ["reliable", "fake"]:
        raise ValueError("This recipe expects the binary TinyBERT credibility model.")

    splits = load_training_splits(cfg)
    pools: dict[tuple[bool, str], list] = {
        (short, label): [] for short in (True, False) for label in card.labels
    }
    rng = random.Random(42)
    for example in splits.train:
        words = count_alphabetic_tokens(example.text)
        if words >= 15:
            pools[(words <= 60, example.label)].append((example, words))
    train = [
        row
        for (short, _), group in pools.items()
        for row in rng.sample(group, min(len(group), 1200 if short else 160))
    ]
    to_id = {label: i for i, label in enumerate(card.labels)}

    def encode_split(name, rows, *, checkpoint_sha=None):
        # Rows stay in length order to avoid padding short claims out to article length.
        rows = sorted(rows, key=lambda row: row[1])
        fingerprint = hashlib.sha256(
            f"{checkpoint_sha or model_sha}:{card.max_length}:{name}".encode()
        )
        for example, _ in rows:
            fingerprint.update(json.dumps([example.text, example.label]).encode())
        path = cache / f"{name}-{fingerprint.hexdigest()[:16]}.pt"
        if path.is_file():
            print(f"Resuming from cached {name} features.", flush=True)
            return torch.load(path, weights_only=True)
        features = []
        for start in range(0, len(rows), 32):
            items = rows[start : start + 32]
            with torch.inference_mode():
                batch = tokenize_batch(tokenizer, [ex.text for ex, _ in items], card.max_length)
                features.append(model.bert(**batch).pooler_output)
            if start == 0 or (start // 32 + 1) % 25 == 0 or start + 32 >= len(rows):
                print(f"{name}: encoded {min(start + 32, len(rows))}/{len(rows)}", flush=True)
        data = {
            "features": torch.cat(features),
            "labels": torch.tensor([to_id[ex.label] for ex, _ in rows]),
            "words": torch.tensor([words for _, words in rows]),
        }
        tmp = path.with_suffix(".tmp")
        torch.save(data, tmp)
        tmp.replace(path)
        return data

    baseline_weight = (model.classifier.weight[1] - model.classifier.weight[0]).detach()
    baseline_bias = (model.classifier.bias[1] - model.classifier.bias[0]).detach()

    def baseline_margin(data):
        return data["features"] @ baseline_weight + baseline_bias

    def split_rows(examples):
        return [(ex, count_alphabetic_tokens(ex.text)) for ex in examples]

    def comparison(data, margin, temperature):
        words = data["words"]
        labels = data["labels"]
        preds = (margin > 0).long()
        result = {}
        for key, mask in (
            ("all", words >= 0),
            ("short_15_to_60", (words >= 15) & (words <= 60)),
            ("short_15_to_30", (words >= 15) & (words <= 30)),
            ("long_over_60", words > 60),
        ):
            stats = classification_report(labels[mask].tolist(), preds[mask].tolist(), card.labels)
            result[key] = {k: stats[k] for k in ("total", "accuracy", "macro_f1")}
        accepted = (2 * (margin / temperature).sigmoid() - 1).abs() >= 0.5
        result["confidence_gate"] = {
            "coverage": round(accepted.float().mean().item(), 6),
            "accuracy_when_decisive": (
                round((preds[accepted] == labels[accepted]).float().mean().item(), 6)
                if accepted.any()
                else None
            ),
        }
        return result

    def calibrate(data, margin):
        return min(
            (round(0.5 + i * 0.05, 2) for i in range(51)),
            key=lambda value: F.binary_cross_entropy_with_logits(
                margin / value, data["labels"].float()
            ).item(),
        )

    def save_checkpoint(temperature, metrics):
        model.save_pretrained(target)
        tokenizer.save_pretrained(target)
        card.model_copy(
            update={
                "model_id": target.name,
                "version": "2.3.0" if args.last_block else "2.2.0",
                "base_model": card.model_id,
                "temperature": temperature,
                "calibrated": True,
                "created_at": datetime.now(UTC),
                "metrics_files": metrics,
            }
        ).save(target)

    def within_guardrails(result, baseline_result):
        return all(
            result[group]["macro_f1"] >= baseline_result[group]["macro_f1"] - tolerance
            for group, tolerance in (("all", 0.003), ("long_over_60", 0.005))
        )

    def save_comparison(validation, test_before, test_after):
        write_json(
            "comparison.json",
            {
                "baseline_model": card.model_id,
                "baseline_weights_sha256": model_sha,
                "candidate_model": target.name,
                "train_samples": len(train),
                "train_short_claims": sum(words <= 60 for _, words in train),
                "validation": validation,
                "test": {"baseline": test_before, "candidate": test_after},
            },
        )
        print(json.dumps({"baseline": test_before, "candidate": test_after}, indent=2), flush=True)

    if args.last_block:
        valid = encode_split("valid", split_rows(splits.valid))
        valid_before = comparison(valid, baseline_margin(valid), card.temperature)
        for parameter in model.parameters():
            parameter.requires_grad_(False)
        last_block = model.bert.encoder.layer[-1]
        for module in (last_block, model.bert.pooler, model.classifier):
            for parameter in module.parameters():
                parameter.requires_grad_(True)
        optimizer = torch.optim.AdamW(
            (p for p in model.parameters() if p.requires_grad), lr=2e-5, weight_decay=0.01
        )
        ordered = sorted(train, key=lambda row: row[1])
        batches = [ordered[i : i + 24] for i in range(0, len(ordered), 24)]
        best = (-1, -1.0)
        history = []
        for epoch in range(1, 3):
            last_block.train()
            rng.shuffle(batches)
            for step, batch in enumerate(batches, 1):
                encoded = tokenize_batch(tokenizer, [ex.text for ex, _ in batch], card.max_length)
                labels = torch.tensor([to_id[ex.label] for ex, _ in batch])
                optimizer.zero_grad(set_to_none=True)
                loss = F.cross_entropy(model(**encoded).logits, labels, label_smoothing=0.03)
                loss.backward()
                optimizer.step()
                if step == 1 or step % 25 == 0 or step == len(batches):
                    print(
                        f"last block epoch {epoch}/2 batch {step}/{len(batches)}: "
                        f"loss={loss.item():.4f}",
                        flush=True,
                    )
            model.eval()
            # Keep the first trained checkpoint even if validation is interrupted.
            checkpoint = target / f"checkpoint-{epoch}"
            model.save_pretrained(checkpoint)
            state_sha = sha256_file(checkpoint / "model.safetensors")
            tuned = encode_split(
                "valid-last-block", split_rows(splits.valid), checkpoint_sha=state_sha
            )
            with torch.no_grad():
                margin = model.classifier(tuned["features"]).diff(dim=1).flatten()
            temperature = calibrate(tuned, margin)
            scores = comparison(tuned, margin, temperature)
            eligible = within_guardrails(scores, valid_before)
            selection = (eligible, scores["short_15_to_60"]["macro_f1"])
            history.append({"epoch": epoch, "passes_validation_guardrails": eligible, **scores})
            print(f"last block validation: {json.dumps(history[-1])}", flush=True)
            if selection > best:
                best = selection
                validation = {
                    "baseline": valid_before,
                    "candidate": scores,
                    "selected_epoch": epoch,
                    "temperature": temperature,
                    "passes_validation_guardrails": eligible,
                    "improves_validation_short_f1": (
                        selection[1] > valid_before["short_15_to_60"]["macro_f1"]
                    ),
                }
                save_checkpoint(temperature, ["comparison.json", "validation.json"])
                write_json("validation.json", validation)
        validation["epochs"] = history
        write_json("validation.json", validation)
        model = AutoModelForSequenceClassification.from_pretrained(
            str(target), local_files_only=True
        )
        model.eval()
        print("Evaluating the selected final-block checkpoint on the test split.", flush=True)
        # Baseline test features come from the frozen base model, not the tuned checkpoint.
        selected_model = model
        model = AutoModelForSequenceClassification.from_pretrained(
            str(stage), local_files_only=True
        )
        model.eval()
        test = encode_split("test", split_rows(splits.test))
        model = selected_model
        selected_sha = sha256_file(target / "model.safetensors")
        tuned_test = encode_split(
            "test-last-block", split_rows(splits.test), checkpoint_sha=selected_sha
        )
        with torch.no_grad():
            margin = model.classifier(tuned_test["features"]).diff(dim=1).flatten()
        save_comparison(
            validation,
            comparison(test, baseline_margin(test), card.temperature),
            comparison(tuned_test, margin, validation["temperature"]),
        )
        return

    print("Preparing balanced short claims and an article replay sample.", flush=True)
    training = encode_split("train", train)
    train_features = training["features"]
    train_baseline = baseline_margin(training)
    train_short = training["words"] <= 60

    def fit_head(penalty):
        delta = torch.zeros(train_features.shape[1], requires_grad=True)
        bias = torch.zeros((), requires_grad=True)
        optimizer = torch.optim.LBFGS([delta, bias], max_iter=45, line_search_fn="strong_wolfe")

        def loss():
            optimizer.zero_grad()
            margin = train_baseline + train_features @ delta + bias
            supervised = F.binary_cross_entropy_with_logits(
                margin[train_short], training["labels"][train_short].float()
            )
            replay = F.binary_cross_entropy_with_logits(
                margin[~train_short], train_baseline[~train_short].sigmoid()
            )
            objective = supervised + replay + penalty * (delta.square().sum() + bias.square())
            objective.backward()
            return objective

        optimizer.step(loss)
        return delta.detach(), bias.detach()

    heads = {penalty: fit_head(penalty) for penalty in (0.03, 0.15, 0.6)}
    torch.save(heads, cache / "fitted_heads.pt")
    print("Fitted heads saved. Selecting a candidate on validation data.", flush=True)
    valid = encode_split("valid", split_rows(splits.valid))
    valid_base = baseline_margin(valid)
    valid_before = comparison(valid, valid_base, card.temperature)
    candidates = []
    for penalty, (delta, bias) in heads.items():
        for strength in (0.25, 0.5, 0.75, 1.0):
            changes = strength * (valid["features"] @ delta + bias)
            scores = comparison(valid, valid_base + changes, card.temperature)
            eligible = within_guardrails(scores, valid_before)
            candidates.append((eligible, scores["short_15_to_60"]["macro_f1"], penalty, strength))
    eligible_candidates = [row for row in candidates if row[0]]
    _, short_f1, penalty, strength = max(eligible_candidates or candidates)
    delta, bias = heads[penalty]
    valid_tuned = valid_base + strength * (valid["features"] @ delta + bias)
    temperature = calibrate(valid, valid_tuned)
    with torch.no_grad():
        model.classifier.weight[0].sub_(delta * (strength / 2))
        model.classifier.weight[1].add_(delta * (strength / 2))
        model.classifier.bias[0].sub_(bias * (strength / 2))
        model.classifier.bias[1].add_(bias * (strength / 2))
        exported_margin = model.classifier(valid["features"]).diff(dim=1).flatten()
        torch.testing.assert_close(exported_margin, valid_tuned, rtol=1e-4, atol=1e-5)
    save_checkpoint(temperature, ["comparison.json", "validation.json"])
    validation = {
        "baseline": valid_before,
        "candidate": comparison(valid, valid_tuned, temperature),
        "penalty": penalty,
        "strength": strength,
        "temperature": temperature,
        "passes_validation_guardrails": bool(eligible_candidates),
        "improves_validation_short_f1": short_f1 > valid_before["short_15_to_60"]["macro_f1"],
    }
    write_json("validation.json", validation)
    print("Candidate checkpoint saved. Evaluating the untouched test split.", flush=True)

    test = encode_split("test", split_rows(splits.test))
    test_base = baseline_margin(test)
    test_tuned = test_base + strength * (test["features"] @ delta + bias)
    save_comparison(
        validation,
        comparison(test, test_base, card.temperature),
        comparison(test, test_tuned, temperature),
    )


if __name__ == "__main__":
    main()
