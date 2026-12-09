"""spaCy GPE/LOC/FAC geoparsing and strict entity filtering for ai/geolocation."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from ai.base.registry import ModelRegistry
from ai.geolocation.config import GeolocationConfig
from ai.geolocation.extraction.normalizer import (
    is_plausible_location_mention,
    normalize_place_name,
)
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import LocationEntityType, LocationProvenance, ModelRuntime
from shared.contracts.nlp import NamedEntity
from shared.exceptions import ServiceUnavailableError

_QUALIFIER_AFTER_COMMA_RE = re.compile(
    r"^\s*,\s*([A-Z][A-Za-z.\-]*(?:\s+(?:of\s+)?[A-Z][A-Za-z.\-]*){0,2})"
)


class GeoModelUnavailableError(ServiceUnavailableError):
    """Raised when no spaCy geoparsing model is available on disk."""


@dataclass(frozen=True, slots=True)
class LocationMention:
    """Normalized geographic candidate mention tagged with text provenance."""

    surface_form: str
    normalized_name: str
    entity_type: LocationEntityType
    provenance: LocationProvenance
    context_snippet: str | None = None
    paired_qualifier: str | None = None


class GeoEntityExtractorProtocol(Protocol):
    """Protocol for spaCy NER location extractors and deterministic test stubs."""

    @property
    def metadata(self) -> ModelMetadata:
        """Return NER model metadata."""

    def extract_mentions(
        self,
        *,
        user_text: str | None,
        ocr_text: str | None,
    ) -> list[LocationMention]:
        """Extract plausible GPE, LOC, and FAC mentions from text streams."""


def extract_context_snippet(
    full_text: str,
    start_char: int,
    end_char: int,
    *,
    window_chars: int = 90,
) -> str | None:
    """Slice bounded surrounding context characters around a character span."""
    if not full_text:
        return None
    left = max(0, start_char - window_chars)
    right = min(len(full_text), end_char + window_chars)
    snippet = " ".join(full_text[left:right].split()).strip()
    return snippet[:500] if snippet else None


def extract_paired_qualifier(full_text: str, end_char: int) -> str | None:
    """Extract an immediate comma-separated country/state qualifier like 'Springfield, Illinois'."""
    if not full_text or end_char >= len(full_text):
        return None
    match = _QUALIFIER_AFTER_COMMA_RE.match(full_text[end_char:])
    if not match:
        return None
    raw_qual = match.group(1).strip().rstrip(".,;:")
    normalized = normalize_place_name(raw_qual)
    if not normalized or not is_plausible_location_mention(normalized):
        return None
    return normalized


def filter_named_entities(
    entities: Sequence[NamedEntity],
    *,
    user_text: str | None = None,
    ocr_text: str | None = None,
    config: GeolocationConfig | None = None,
) -> list[LocationMention]:
    """Filter NamedEntity records to plausible GPE/LOC/FAC geographic mentions only."""
    cfg = config or GeolocationConfig()
    allowed = frozenset(cfg.allowed_geo_labels)
    mentions: list[LocationMention] = []

    for ent in entities:
        if ent.label not in allowed:
            continue
        if ent.location_entity_type == LocationEntityType.EXIF_GPS:
            continue
        try:
            entity_type = (
                ent.location_entity_type
                if ent.location_entity_type is not None
                else LocationEntityType(ent.label)
            )
        except ValueError:
            continue

        if not is_plausible_location_mention(ent.text):
            continue

        normalized = normalize_place_name(ent.text)
        if not normalized:
            continue

        provenance = (
            LocationProvenance.OCR_TEXT
            if ent.source == "ocr_text"
            else LocationProvenance.USER_TEXT
        )
        source_text = ocr_text if provenance == LocationProvenance.OCR_TEXT else user_text
        context_snippet: str | None = None
        qualifier: str | None = None
        if (
            source_text
            and ent.end_char <= len(source_text)
            and source_text[ent.start_char : ent.end_char] == ent.text
        ):
            context_snippet = extract_context_snippet(
                source_text,
                ent.start_char,
                ent.end_char,
                window_chars=cfg.context_window_chars,
            )
            qualifier = extract_paired_qualifier(source_text, ent.end_char)
        elif source_text:
            idx = source_text.find(ent.text)
            if idx >= 0:
                context_snippet = extract_context_snippet(
                    source_text,
                    idx,
                    idx + len(ent.text),
                    window_chars=cfg.context_window_chars,
                )
                qualifier = extract_paired_qualifier(source_text, idx + len(ent.text))
        elif user_text:
            idx = user_text.find(ent.text)
            if idx >= 0:
                context_snippet = extract_context_snippet(
                    user_text,
                    idx,
                    idx + len(ent.text),
                    window_chars=cfg.context_window_chars,
                )
                qualifier = extract_paired_qualifier(user_text, idx + len(ent.text))

        mentions.append(
            LocationMention(
                surface_form=ent.text.strip()[:255],
                normalized_name=normalized,
                entity_type=entity_type,
                provenance=provenance,
                context_snippet=context_snippet,
                paired_qualifier=qualifier,
            )
        )
        if len(mentions) >= cfg.max_mentions:
            break

    return mentions


class SpacyGeoExtractor:
    """Lazy-loading spaCy NER extractor extracting GPE/LOC/FAC mentions per stream."""

    def __init__(
        self,
        nlp: Any,
        *,
        config: GeolocationConfig | None = None,
    ) -> None:
        self._nlp = nlp
        self._config = config or GeolocationConfig()
        meta = getattr(nlp, "meta", {}) or {}
        lang = str(meta.get("lang") or "en")
        name = str(meta.get("name") or "spacy_geo")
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

    @classmethod
    def from_registry_or_fallback(
        cls,
        registry: ModelRegistry | None,
        config: GeolocationConfig,
    ) -> "SpacyGeoExtractor":
        """Load configured spaCy pipeline lazily or raise GeoModelUnavailableError."""
        import spacy

        target: str | Path | None = None
        entry = registry.get(config.ner_role) if registry is not None else None
        if entry is not None:
            resolved = registry.resolve_path(entry)  # type: ignore[union-attr]
            target = resolved if resolved.exists() else entry.model_id
        elif config.spacy_model_fallback:
            target = config.spacy_model_fallback

        if not target:
            raise GeoModelUnavailableError("No spaCy geoparsing model is configured.")

        try:
            nlp = spacy.load(str(target))
        except (OSError, ImportError) as exc:
            raise GeoModelUnavailableError(
                f"Failed to load spaCy NER model '{target}': {exc}"
            ) from exc

        return cls(nlp, config=config)

    def _extract_stream(
        self,
        text: str | None,
        *,
        provenance: LocationProvenance,
    ) -> list[LocationMention]:
        if not text or not text.strip():
            return []

        allowed = frozenset(self._config.allowed_geo_labels)
        doc = self._nlp(text)
        extracted: list[LocationMention] = []
        seen_spans: set[tuple[int, int, str]] = set()

        for ent in doc.ents:
            if ent.label_ not in allowed:
                continue
            span_key = (ent.start_char, ent.end_char, ent.label_)
            if span_key in seen_spans:
                continue
            seen_spans.add(span_key)

            raw_surface = ent.text.strip()[:255]
            if not is_plausible_location_mention(raw_surface):
                continue
            normalized = normalize_place_name(raw_surface)
            if not normalized:
                continue

            extracted.append(
                LocationMention(
                    surface_form=raw_surface,
                    normalized_name=normalized,
                    entity_type=LocationEntityType(ent.label_),
                    provenance=provenance,
                    context_snippet=extract_context_snippet(
                        text,
                        ent.start_char,
                        ent.end_char,
                        window_chars=self._config.context_window_chars,
                    ),
                    paired_qualifier=extract_paired_qualifier(text, ent.end_char),
                )
            )
            if len(extracted) >= self._config.max_mentions:
                break

        return extracted

    def extract_mentions(
        self,
        *,
        user_text: str | None,
        ocr_text: str | None,
    ) -> list[LocationMention]:
        """Extract plausible GPE, LOC, and FAC mentions from user and OCR text."""
        mentions = self._extract_stream(user_text, provenance=LocationProvenance.USER_TEXT)
        remaining = self._config.max_mentions - len(mentions)
        if remaining > 0:
            ocr_mentions = self._extract_stream(ocr_text, provenance=LocationProvenance.OCR_TEXT)
            mentions.extend(ocr_mentions[:remaining])
        return mentions
