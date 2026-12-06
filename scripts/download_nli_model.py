"""Download and register the local NLI cross-encoder model for RAG stance verification."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.base.fetch import locate_weights_file  # noqa: E402
from ai.base.registry import RegistryEntry, register_model, sha256_file  # noqa: E402

DEFAULT_MODEL_ID = "nli-deberta-v3-xsmall"
DEFAULT_BASE_MODEL = "cross-encoder/nli-deberta-v3-xsmall"
DEFAULT_ROLE = "verification_nli"
DEFAULT_TARGET_REL = "nlp/nli-stance-verifier"

logger = logging.getLogger("scripts.download_nli_model")


def download_and_register_nli(
    *,
    registry_path: Path,
    base_model: str = DEFAULT_BASE_MODEL,
    model_id: str = DEFAULT_MODEL_ID,
    role: str = DEFAULT_ROLE,
    target_rel: str = DEFAULT_TARGET_REL,
) -> Path:
    """Download an NLI sequence classification model as safetensors and register its SHA-256."""
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    resolved_registry = Path(registry_path).resolve()
    target_dir = (resolved_registry.parent / target_rel).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    logger.info("Downloading NLI tokenizer & weights for %s into %s", base_model, target_dir)
    tokenizer = AutoTokenizer.from_pretrained(base_model)
    model = AutoModelForSequenceClassification.from_pretrained(base_model)
    model.eval()
    # Ensure float32 weights on disk for clean CPU inference across platforms.
    model = model.float()

    tokenizer.save_pretrained(str(target_dir))
    model.save_pretrained(str(target_dir), safe_serialization=True)

    weights_path = locate_weights_file(target_dir, runtime="pytorch")
    if weights_path is None:
        raise RuntimeError(f"Saved NLI model directory '{target_dir}' has no weights file.")

    digest = sha256_file(weights_path)
    entry = RegistryEntry(
        model_id=model_id,
        version="1.0.0",
        task="nli_stance",
        runtime="pytorch",
        path=target_rel,
        weights_sha256=digest,
        base_model=base_model,
        is_baseline=False,
        calibrated=False,
        license=f"MIT / Apache-2.0 ({base_model})",
    )
    register_model(resolved_registry, role, entry)
    logger.info("Registered role=%s model_id=%s sha256=%s", role, model_id, digest)
    return weights_path


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Download and register local NLI stance model.")
    parser.add_argument(
        "--registry",
        type=Path,
        default=REPO_ROOT / "model_artifacts" / "registry.yaml",
        help="Path to model_artifacts/registry.yaml.",
    )
    parser.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--model-id", default=DEFAULT_MODEL_ID)
    parser.add_argument("--role", default=DEFAULT_ROLE)
    parser.add_argument("--target-rel", default=DEFAULT_TARGET_REL)
    args = parser.parse_args(argv)
    download_and_register_nli(
        registry_path=args.registry,
        base_model=args.base_model,
        model_id=args.model_id,
        role=args.role,
        target_rel=args.target_rel,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
