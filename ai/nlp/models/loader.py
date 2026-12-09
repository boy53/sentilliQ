"""Lazy Transformers sequence classifier loader with local-only and SHA-256 enforcement."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Protocol

from ai.base.fetch import stage_local_ntfs_model_dir
from ai.base.registry import ModelRegistry, RegistryEntry, sha256_file
from ai.base.transformers_runtime import transformers_import_lock
from ai.nlp.config import NLPConfig
from ai.nlp.models.errors import (
    ModelCardError,
    ModelIntegrityError,
    NLPModelUnavailableError,
)
from ai.nlp.models.model_card import NLPModelCard
from ai.nlp.preprocessing.tokenization import count_model_tokens, tokenize_batch
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModelRuntime


class SequenceClassifierProtocol(Protocol):
    """Protocol implemented by sequence classification wrappers and test stubs."""

    @property
    def card(self) -> NLPModelCard:
        """Return the model card describing labels and runtime constraints."""

    @property
    def metadata(self) -> ModelMetadata:
        """Return provenance metadata for NLPResult.model_meta / sub_models."""

    def predict_proba(self, texts: Sequence[str]) -> list[list[float]]:
        """Return calibrated class probabilities aligned with card.labels."""

    def count_tokens(self, text: str) -> int:
        """Return full model token count for truncation detection."""


def find_weights_file(model_dir: Path) -> Path | None:
    """Locate the serialized weights file inside a Hugging Face model directory."""
    for filename in ("model.safetensors", "pytorch_model.bin"):
        candidate = model_dir / filename
        if candidate.is_file():
            return candidate
    return None


def _resolve_device(requested: str, torch_mod: Any) -> str:
    if requested == "cuda":
        return "cuda" if torch_mod.cuda.is_available() else "cpu"
    if requested == "auto":
        return "cuda" if torch_mod.cuda.is_available() else "cpu"
    return "cpu"


class TransformersSequenceClassifier:
    """Stateless PyTorch/Transformers sequence classifier wrapper."""

    def __init__(
        self,
        *,
        card: NLPModelCard,
        model: Any,
        tokenizer: Any,
        device: str,
        batch_size: int,
        weights_sha256: str | None = None,
    ) -> None:
        self._card = card
        self._model = model
        self._tokenizer = tokenizer
        self._device = device
        self._batch_size = batch_size
        self._metadata = ModelMetadata(
            model_id=card.model_id,
            model_version=card.version,
            runtime=ModelRuntime.PYTORCH,
            weights_sha256=weights_sha256,
            calibrated=card.calibrated,
            is_baseline=card.is_baseline,
        )

    @property
    def card(self) -> NLPModelCard:
        return self._card

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    def count_tokens(self, text: str) -> int:
        """Return subword token count (with special tokens) prior to truncation."""
        return count_model_tokens(self._tokenizer, text)

    def predict_proba(self, texts: Sequence[str]) -> list[list[float]]:
        """Run batched inference under torch.inference_mode with temperature scaling."""
        if not texts:
            return []
        import torch

        all_probs: list[list[float]] = []
        with torch.inference_mode():
            for start in range(0, len(texts), self._batch_size):
                batch = texts[start : start + self._batch_size]
                encoded = tokenize_batch(self._tokenizer, batch, self._card.max_length)
                moved = {
                    key: value.to(self._device) if hasattr(value, "to") else value
                    for key, value in encoded.items()
                }
                outputs = self._model(**moved)
                logits = outputs.logits / self._card.temperature
                probs = torch.softmax(logits, dim=-1)
                all_probs.extend(probs.detach().cpu().tolist())
        return all_probs


def load_sequence_classifier(
    model_dir: Path,
    *,
    device: str = "cpu",
    batch_size: int = 16,
    expected_sha256: str | None = None,
    registry_entry: RegistryEntry | None = None,
) -> TransformersSequenceClassifier:
    """Load a local sequence classifier directory, verifying card and optional SHA-256."""
    resolved_dir = Path(model_dir).resolve()
    if not resolved_dir.is_dir():
        raise NLPModelUnavailableError(f"Model directory '{resolved_dir}' does not exist.")

    card = NLPModelCard.load(resolved_dir)
    weights_file = find_weights_file(resolved_dir)
    computed_sha: str | None = sha256_file(weights_file) if weights_file is not None else None

    target_sha = expected_sha256 or (
        registry_entry.weights_sha256 if registry_entry is not None else None
    )
    if target_sha is not None and (weights_file is None or computed_sha != target_sha):
        raise ModelIntegrityError(
            f"SHA-256 verification failed for model directory '{resolved_dir}'."
        )

    load_dir = stage_local_ntfs_model_dir(resolved_dir, computed_sha)

    import torch

    with transformers_import_lock:
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

    resolved_device = _resolve_device(device, torch)
    try:
        tokenizer = AutoTokenizer.from_pretrained(str(load_dir), local_files_only=True)
        model = AutoModelForSequenceClassification.from_pretrained(
            str(load_dir),
            local_files_only=True,
        )
    except Exception as exc:
        raise NLPModelUnavailableError(
            f"Failed to load local Transformers artifacts from '{resolved_dir}': {exc}"
        ) from exc

    num_labels = getattr(model.config, "num_labels", None)
    if num_labels != len(card.labels):
        raise ModelCardError(
            f"Model config num_labels ({num_labels}) does not match "
            f"model_card.json labels ({len(card.labels)})."
        )

    model.to(resolved_device)
    model.eval()
    return TransformersSequenceClassifier(
        card=card,
        model=model,
        tokenizer=tokenizer,
        device=resolved_device,
        batch_size=batch_size,
        weights_sha256=computed_sha,
    )


def load_from_registry(
    registry: ModelRegistry,
    role: str,
    config: NLPConfig,
) -> SequenceClassifierProtocol | None:
    """Load a classifier registered under `role`, or return None if unregistered."""
    entry = registry.get(role)
    if entry is None:
        return None
    model_dir = registry.resolve_path(entry)
    return load_sequence_classifier(
        model_dir,
        device=config.device,
        batch_size=config.batch_size,
        expected_sha256=entry.weights_sha256,
        registry_entry=entry,
    )
