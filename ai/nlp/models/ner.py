"""spaCy Named Entity Recognition (NER) wrapper tagging geographic entities."""

from collections.abc import Collection
from pathlib import Path
from typing import Any, Protocol

from ai.base.registry import ModelRegistry
from ai.nlp.config import NLPConfig
from ai.nlp.preprocessing.text import PreparedText
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import LocationEntityType, ModelRuntime
from shared.contracts.nlp import NamedEntity


class EntityExtractorProtocol(Protocol):
    """Protocol implemented by NER extractors and deterministic test doubles."""

    @property
    def metadata(self) -> ModelMetadata:
        """Return NER pipeline metadata."""

    @property
    def last_warnings(self) -> list[str]:
        """Return warnings emitted during the latest extraction call."""

    def extract(self, prepared: PreparedText) -> list[NamedEntity]:
        """Extract named entities with provenance and geographic flags."""


class SpacyEntityExtractor:
    """Named Entity Recognition wrapper backed by a spaCy Language pipeline."""

    def __init__(
        self,
        nlp: Any,
        *,
        geo_labels: Collection[str] = ("GPE", "LOC", "FAC"),
        max_entities: int = 100,
        min_entity_confidence: float = 0.0,
    ) -> None:
        self._nlp = nlp
        self._geo_labels = frozenset(geo_labels)
        self._max_entities = max_entities
        self._min_entity_confidence = min_entity_confidence
        self._last_warnings: list[str] = []

        meta = getattr(nlp, "meta", {}) or {}
        lang = str(meta.get("lang") or "en")
        name = str(meta.get("name") or "spacy_ner")
        version = str(meta.get("version") or "0.0.0")
        self._metadata = ModelMetadata(
            model_id=f"{lang}_{name}",
            model_version=version,
            runtime=ModelRuntime.SPACY,
            is_baseline=True,
        )

    @property
    def metadata(self) -> ModelMetadata:
        return self._metadata

    @property
    def last_warnings(self) -> list[str]:
        return list(self._last_warnings)

    @classmethod
    def from_name_or_path(
        cls,
        name_or_path: str | Path,
        *,
        geo_labels: Collection[str] = ("GPE", "LOC", "FAC"),
        max_entities: int = 100,
        min_entity_confidence: float = 0.0,
    ) -> "SpacyEntityExtractor":
        """Load a spaCy pipeline by installed package name or local directory path."""
        import spacy

        nlp = spacy.load(str(name_or_path))
        return cls(
            nlp,
            geo_labels=geo_labels,
            max_entities=max_entities,
            min_entity_confidence=min_entity_confidence,
        )

    def extract(self, prepared: PreparedText) -> list[NamedEntity]:
        """Extract deduplicated NamedEntity items from PreparedText."""
        self._last_warnings = []
        if not prepared.text:
            return []

        doc = self._nlp(prepared.text)
        entities: list[NamedEntity] = []
        seen: set[tuple[int, int, str]] = set()

        for ent in doc.ents:
            key = (ent.start_char, ent.end_char, ent.label_)
            if key in seen:
                continue
            seen.add(key)

            cleaned_text = ent.text.strip()[:255]
            if not cleaned_text or ent.end_char <= ent.start_char:
                continue

            entity_conf: float | None = None
            if hasattr(ent._, "confidence"):
                raw_conf = ent._.confidence
                if raw_conf is not None:
                    entity_conf = float(raw_conf)
                    if entity_conf < self._min_entity_confidence:
                        continue

            is_geo = ent.label_ in self._geo_labels
            loc_type = LocationEntityType(ent.label_) if is_geo else None
            entities.append(
                NamedEntity(
                    text=cleaned_text,
                    label=ent.label_[:32],
                    start_char=ent.start_char,
                    end_char=ent.end_char,
                    source=prepared.source_for_span(ent.start_char, ent.end_char),
                    is_geographic=is_geo,
                    location_entity_type=loc_type,
                    confidence=entity_conf,
                )
            )

        if len(entities) > self._max_entities:
            entities = entities[: self._max_entities]
            self._last_warnings.append("ner_entities_truncated")

        return entities


def load_entity_extractor(
    registry: ModelRegistry,
    config: NLPConfig,
) -> EntityExtractorProtocol | None:
    """Load the configured spaCy NER extractor, returning None if unavailable."""
    entry = registry.get(config.ner_role)
    target: str | Path | None = None
    if entry is not None:
        resolved = registry.resolve_path(entry)
        target = resolved if resolved.exists() else entry.model_id
    elif config.ner_model_fallback:
        target = config.ner_model_fallback

    if target is None:
        return None

    try:
        return SpacyEntityExtractor.from_name_or_path(
            target,
            geo_labels=config.geo_entity_labels,
            max_entities=config.max_entities,
            min_entity_confidence=config.min_entity_confidence,
        )
    except (OSError, ImportError):
        return None
