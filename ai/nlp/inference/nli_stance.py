"""Local Transformers NLI cross-encoder for RAG evidence stance verification."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Protocol

from ai.base.fetch import ModelChecksumError, locate_weights_file
from ai.base.registry import sha256_file
from ai.nlp.models.errors import NLPModelUnavailableError
from shared.contracts.verification import NewsStanceHint


@dataclass(frozen=True, slots=True)
class NLIStanceScores:
    """Calibrated probability breakdown and mapped stance for one (evidence, claim) pair."""

    entailment: float
    contradiction: float
    neutral: float
    stance: NewsStanceHint
    confidence: float


class NLIStanceClassifierProtocol(Protocol):
    """Protocol for batched NLI stance scoring on (premise, hypothesis) text pairs."""

    def predict_stance_batch(self, pairs: Sequence[tuple[str, str]]) -> list[NLIStanceScores]:
        """Classify a batch of (evidence_premise, claim_hypothesis) pairs."""


def resolve_nli_label_indices(id2label: Mapping[int | str, str]) -> tuple[int, int, int]:
    """Resolve (entailment, contradiction, neutral) class indices from model config id2label."""
    entailment_idx: int | None = None
    contradiction_idx: int | None = None
    neutral_idx: int | None = None

    for raw_idx, raw_label in id2label.items():
        try:
            idx = int(raw_idx)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Non-integer id2label key: {raw_idx!r}") from exc

        label = str(raw_label).strip().lower()
        if "entail" in label:
            entailment_idx = idx
        elif "contradict" in label:
            contradiction_idx = idx
        elif "neutral" in label:
            neutral_idx = idx

    if entailment_idx is None or contradiction_idx is None or neutral_idx is None:
        raise ValueError(
            "NLI model id2label must define entailment, contradiction, and neutral labels; "
            f"got {dict(id2label)!r}."
        )
    return entailment_idx, contradiction_idx, neutral_idx


def scores_to_stance(
    entailment: float,
    contradiction: float,
    neutral: float,
    *,
    entailment_threshold: float = 0.55,
    contradiction_threshold: float = 0.55,
    margin: float = 0.10,
) -> NLIStanceScores:
    """Map NLI probabilities onto sentilliQ's corroborating / contradicting / related stance."""
    if contradiction >= contradiction_threshold and contradiction >= entailment + margin:
        stance: NewsStanceHint = "contradicting"
        confidence = contradiction
    elif entailment >= entailment_threshold and entailment >= contradiction + margin:
        stance = "corroborating"
        confidence = entailment
    else:
        stance = "related"
        confidence = max(neutral, 1.0 - max(entailment, contradiction))

    return NLIStanceScores(
        entailment=round(float(entailment), 4),
        contradiction=round(float(contradiction), 4),
        neutral=round(float(neutral), 4),
        stance=stance,
        confidence=round(min(1.0, max(0.0, float(confidence))), 4),
    )


def _resolve_device(requested: str, torch_mod: Any) -> str:
    if requested in ("cuda", "auto"):
        return "cuda" if torch_mod.cuda.is_available() else "cpu"
    return "cpu"


class TransformersNLIStanceClassifier:
    """Thread-safe, lazy-loading local NLI cross-encoder with SHA-256 verification."""

    def __init__(
        self,
        *,
        model_dir: Path,
        expected_sha256: str | None = None,
        device: str = "auto",
        batch_size: int = 8,
        max_length: int = 512,
        entailment_threshold: float = 0.55,
        contradiction_threshold: float = 0.55,
        margin: float = 0.10,
    ) -> None:
        self._model_dir = Path(model_dir)
        self._expected_sha256 = expected_sha256
        self._requested_device = device
        self._batch_size = max(1, int(batch_size))
        self._max_length = max(64, int(max_length))
        self._entailment_threshold = float(entailment_threshold)
        self._contradiction_threshold = float(contradiction_threshold)
        self._margin = float(margin)

        self._load_lock = Lock()
        self._tokenizer: Any = None
        self._model: Any = None
        self._device: str = "cpu"
        self._label_indices: tuple[int, int, int] | None = None

    def is_available(self) -> bool:
        """Return True when local NLI weights exist on disk."""
        return locate_weights_file(self._model_dir, runtime="pytorch") is not None

    def _ensure_loaded(self) -> None:
        if self._model is not None and self._tokenizer is not None:
            return
        with self._load_lock:
            if self._model is not None and self._tokenizer is not None:
                return

            weights_path = locate_weights_file(self._model_dir, runtime="pytorch")
            if weights_path is None:
                raise NLPModelUnavailableError(
                    f"NLI stance model weights not found in '{self._model_dir}'."
                )

            if self._expected_sha256 is not None:
                actual_sha = sha256_file(weights_path)
                if actual_sha != self._expected_sha256:
                    raise ModelChecksumError(
                        f"SHA-256 mismatch for NLI stance model at '{weights_path}': "
                        f"expected {self._expected_sha256}, got {actual_sha}."
                    )

            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            resolved_device = _resolve_device(self._requested_device, torch)
            tokenizer = AutoTokenizer.from_pretrained(str(self._model_dir), local_files_only=True)
            model = AutoModelForSequenceClassification.from_pretrained(
                str(self._model_dir),
                local_files_only=True,
            )
            label_indices = resolve_nli_label_indices(model.config.id2label)
            model.to(resolved_device)
            model.eval()

            self._tokenizer = tokenizer
            self._model = model
            self._device = resolved_device
            self._label_indices = label_indices

    def predict_stance_batch(self, pairs: Sequence[tuple[str, str]]) -> list[NLIStanceScores]:
        """Run batched NLI inference over (evidence_premise, claim_hypothesis) pairs."""
        if not pairs:
            return []

        self._ensure_loaded()
        import torch

        assert self._tokenizer is not None
        assert self._model is not None
        assert self._label_indices is not None
        ent_idx, con_idx, neu_idx = self._label_indices

        results: list[NLIStanceScores] = []
        with torch.inference_mode():
            for start in range(0, len(pairs), self._batch_size):
                chunk = pairs[start : start + self._batch_size]
                premises = [str(p or "").strip() for p, _ in chunk]
                hypotheses = [str(h or "").strip() for _, h in chunk]
                encoded = self._tokenizer(
                    premises,
                    hypotheses,
                    padding=True,
                    truncation="only_first",
                    max_length=self._max_length,
                    return_tensors="pt",
                )
                moved = {
                    key: value.to(self._device) if hasattr(value, "to") else value
                    for key, value in encoded.items()
                }
                outputs = self._model(**moved)
                probs = torch.softmax(outputs.logits, dim=-1).detach().cpu().tolist()
                for row in probs:
                    results.append(
                        scores_to_stance(
                            entailment=float(row[ent_idx]),
                            contradiction=float(row[con_idx]),
                            neutral=float(row[neu_idx]),
                            entailment_threshold=self._entailment_threshold,
                            contradiction_threshold=self._contradiction_threshold,
                            margin=self._margin,
                        )
                    )
        return results
