"""Shared test fixtures for ai/nlp/tests (no network, no lazy torch import at import time)."""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from ai.nlp.models.model_card import NLPModelCard, NLPTask, Polarity
from ai.nlp.models.ner import SpacyEntityExtractor
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import BiasSlant, ModelRuntime

_TINY_WORDS = (
    "breaking",
    "officials",
    "in",
    "geneva",
    "paris",
    "london",
    "confirmed",
    "that",
    "emergency",
    "reserves",
    "remain",
    "above",
    "seasonal",
    "targets",
    "despite",
    "rumors",
    "circulating",
    "online",
    "today",
    "the",
    "a",
    "an",
    "of",
    "and",
    "to",
    "for",
    "with",
    "on",
    "at",
    "from",
    "by",
    "this",
    "report",
    "claim",
    "false",
    "true",
    "verified",
    "evidence",
    "shows",
    "government",
    "minister",
    "announced",
    "new",
    "policy",
    "election",
    "study",
    "data",
    "protests",
    "erupt",
    "across",
    "downtown",
    "city",
    "said",
    "stated",
    "yesterday",
    "tonight",
    "sources",
    "media",
    "viral",
    "post",
)


def build_tiny_classifier_dir(
    target_dir: Path,
    *,
    labels: list[str] | None = None,
    task: NLPTask = "credibility",
    label_polarity: dict[str, Polarity] | None = None,
    label_slant: dict[str, BiasSlant] | None = None,
    biased_label: str | None = None,
    temperature: float = 1.0,
    max_length: int = 32,
) -> Path:
    """Create a RANDOMLY INITIALIZED tiny BERT directory (TEST-ONLY — NEVER REGISTERED)."""
    import torch
    from tokenizers import Tokenizer
    from tokenizers.models import WordLevel
    from tokenizers.pre_tokenizers import Whitespace
    from tokenizers.processors import TemplateProcessing
    from transformers import BertConfig, BertForSequenceClassification, PreTrainedTokenizerFast

    resolved_labels = labels or ["reliable", "fake"]
    if task == "credibility" and label_polarity is None:
        label_polarity = {"reliable": "reliable", "fake": "fake"}

    vocab: dict[str, int] = {"[PAD]": 0, "[UNK]": 1, "[CLS]": 2, "[SEP]": 3}
    for word in _TINY_WORDS:
        if word not in vocab:
            vocab[word] = len(vocab)

    tok = Tokenizer(WordLevel(vocab=vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = Whitespace()
    tok.post_processor = TemplateProcessing(
        single="[CLS] $A [SEP]",
        pair="[CLS] $A [SEP] $B:1 [SEP]:1",
        special_tokens=[("[CLS]", 2), ("[SEP]", 3)],
    )
    fast_tok = PreTrainedTokenizerFast(
        tokenizer_object=tok,
        unk_token="[UNK]",
        pad_token="[PAD]",
        cls_token="[CLS]",
        sep_token="[SEP]",
        model_max_length=64,
    )

    id2label = {idx: lbl for idx, lbl in enumerate(resolved_labels)}
    label2id = {lbl: idx for idx, lbl in enumerate(resolved_labels)}
    cfg = BertConfig(
        vocab_size=len(vocab),
        hidden_size=16,
        num_hidden_layers=1,
        num_attention_heads=2,
        intermediate_size=32,
        max_position_embeddings=64,
        num_labels=len(resolved_labels),
        id2label=id2label,
        label2id=label2id,
    )
    torch.manual_seed(0)
    model = BertForSequenceClassification(cfg)

    target_dir.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(target_dir))
    fast_tok.save_pretrained(str(target_dir))

    card = NLPModelCard(
        model_id="test-tiny-random",
        version="0.0.1",
        task=task,
        base_model="test-tiny-bert",
        labels=resolved_labels,
        label_polarity=label_polarity,
        label_slant=label_slant,
        biased_label=biased_label,
        max_length=max_length,
        temperature=temperature,
        calibrated=False,
        is_baseline=True,
        training_datasets=["synthetic-test-fixture"],
        created_at=datetime.now(UTC),
    )
    card.save(target_dir)
    return target_dir


class StubClassifier:
    """Deterministic SequenceClassifierProtocol double for unit testing."""

    def __init__(
        self,
        card: NLPModelCard,
        *,
        probs_fn: Callable[[str], list[float]] | None = None,
        fixed_probs: list[float] | None = None,
        token_count: int = 20,
        raise_exc: Exception | None = None,
    ) -> None:
        self._card = card
        self._probs_fn = probs_fn
        self._fixed_probs = fixed_probs or [1.0 / len(card.labels)] * len(card.labels)
        self._token_count = token_count
        self._raise_exc = raise_exc
        self.calls: list[list[str]] = []
        self._metadata = ModelMetadata(
            model_id=card.model_id,
            model_version=card.version,
            runtime=ModelRuntime.PYTORCH,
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
        return self._token_count

    def predict_proba(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        if self._raise_exc is not None:
            raise self._raise_exc
        if self._probs_fn is not None:
            return [self._probs_fn(t) for t in texts]
        return [list(self._fixed_probs) for _ in texts]


@pytest.fixture()
def tiny_classifier_factory(tmp_path: Path) -> Callable[..., Path]:
    """Return a factory creating isolated randomly-initialized tiny BERT model directories."""
    counter = 0

    def _factory(**kwargs: Any) -> Path:
        nonlocal counter
        counter += 1
        subdir = tmp_path / f"tiny_model_{counter}"
        return build_tiny_classifier_dir(subdir, **kwargs)

    return _factory


@pytest.fixture()
def ruler_extractor() -> SpacyEntityExtractor:
    """Deterministic spaCy blank('en') + entity_ruler extractor needing no downloaded model."""
    import spacy

    nlp = spacy.blank("en")
    nlp.meta["name"] = "test_ruler"
    nlp.meta["version"] = "0.0.1"
    ruler = nlp.add_pipe("entity_ruler")
    ruler.add_patterns(
        [
            {"label": "GPE", "pattern": "Geneva"},
            {"label": "GPE", "pattern": "Paris"},
            {"label": "LOC", "pattern": "Atlantic Ocean"},
            {"label": "FAC", "pattern": "Logan Airport"},
            {"label": "ORG", "pattern": "Reuters"},
        ]
    )
    return SpacyEntityExtractor(nlp)
