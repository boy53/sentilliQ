"""Train and evaluate an isolated local candidate without changing the registry."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def main() -> None:
    """Continue training, calibrate on validation, then report held-out results."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be positive")

    os.chdir(REPO_ROOT)
    import torch

    from ai.nlp.evaluation.evaluate import evaluate_model
    from ai.nlp.training.calibrate import calibrate_model
    from ai.nlp.training.config import load_training_config
    from ai.nlp.training.train_classifier import train_from_config
    from scripts.benchmark_nlp_probe import render_probe_markdown, run_probe_benchmark

    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    cfg = load_training_config(args.config)
    target = cfg.resolved_output_dir()
    baseline = Path(cfg.base_model).resolve()
    if target == baseline or target.exists():
        raise FileExistsError(f"Use a new candidate output directory: {target}")
    if not (baseline / "model.safetensors").is_file():
        raise FileNotFoundError(f"Expected a local baseline checkpoint: {baseline}")
    baseline_log = json.loads((baseline / "training_log.json").read_text(encoding="utf-8"))
    target.mkdir(parents=True)
    (target / "run_config.json").write_text(cfg.model_dump_json(indent=2), encoding="utf-8")
    started = datetime.now(UTC).isoformat()

    def status(stage: str, **details: object) -> None:
        payload = {
            "stage": stage,
            "pid": os.getpid(),
            "started_at": started,
            "updated_at": datetime.now(UTC).isoformat(),
            "model_id": cfg.model_id,
            "registry_changed": False,
            **details,
        }
        temp = target / "run_status.tmp"
        temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        temp.replace(target / "run_status.json")
        print(json.dumps(payload), flush=True)

    try:
        status("training", threads=args.threads, epochs=cfg.epochs)
        train_from_config(cfg)
        status("calibrating")
        calibrate_model(target, cfg, split="valid")
        status("evaluating_validation")
        evaluate_model(target, cfg, split="valid")
        status("evaluating_test")
        evaluate_model(target, cfg, split="test")
        status("probing")
        probe = run_probe_benchmark(model_dir=target, threshold=0.50)
        (target / "probe_report.json").write_text(json.dumps(probe, indent=2), encoding="utf-8")
        (target / "probe_report.md").write_text(render_probe_markdown(probe), encoding="utf-8")
        training = json.loads((target / "training_log.json").read_text(encoding="utf-8"))
        before = baseline_log["best_valid_macro_f1"]
        after = training["best_valid_macro_f1"]
        status(
            "complete",
            baseline_valid_macro_f1=before,
            candidate_valid_macro_f1=after,
            validation_improved=after > before,
            validation_macro_f1_delta=round(after - before, 6),
        )
    except BaseException as exc:
        status("failed", error=f"{type(exc).__name__}: {exc}")
        raise


if __name__ == "__main__":
    main()
