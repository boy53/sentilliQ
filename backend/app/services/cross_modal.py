"""Cross-modal consistency checks for submitted text and OCR overlays."""

from __future__ import annotations

import math

from ai.nlp.preprocessing.text import count_alphabetic_tokens
from app.services.event_clustering import (
    _entities_shared,
    _extract_event_proper_entities,
    different_event_date,
)
from app.services.rag_retrieval import tokenize_terms
from shared.contracts.base import LOW_CONFIDENCE_THRESHOLD
from shared.contracts.common import ModelMetadata
from shared.contracts.enums import ModuleStatus
from shared.contracts.fusion import CrossModalConsistency
from shared.contracts.ocr import OCRResult

_PREDICTIVE_STATUSES = frozenset({ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE})


def _cosine_similarity(a: list[float], b: list[float]) -> float | None:
    if len(a) != len(b) or not a:
        return None
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return None
    similarity = dot / (norm_a * norm_b)
    return max(-1.0, min(1.0, similarity)) if math.isfinite(similarity) else None


def _status_for_confidence(conf: float) -> ModuleStatus:
    return ModuleStatus.LOW_CONFIDENCE if conf < LOW_CONFIDENCE_THRESHOLD else ModuleStatus.SUCCESS


def compute_cross_modal_consistency(
    *,
    primary_text: str | None,
    ocr_res: OCRResult | None,
    sentence_embedder: object | None = None,
) -> CrossModalConsistency | None:
    """Assess agreement when both submitted text and OCR provide usable content."""
    text_clean = (primary_text or "").strip()
    if (
        count_alphabetic_tokens(text_clean) < 5
        or ocr_res is None
        or ocr_res.status not in _PREDICTIVE_STATUSES
        or ocr_res.confidence is None
    ):
        return None

    ocr_text = ocr_res.cleaned_text.strip()
    if count_alphabetic_tokens(ocr_text) < 5:
        return None

    text_terms = {tok for tok in tokenize_terms(text_clean) if len(tok) >= 3}
    ocr_terms = {tok for tok in tokenize_terms(ocr_text) if len(tok) >= 3}
    min_terms = min(len(text_terms), len(ocr_terms))
    if min_terms < 3:
        return None
    containment = len(text_terms & ocr_terms) / min_terms

    cos_sim: float | None = None
    embed_meta: ModelMetadata | None = None
    if sentence_embedder is not None:
        is_avail = getattr(sentence_embedder, "is_available", None)
        embed_fn = getattr(sentence_embedder, "embed_texts", None)
        if callable(is_avail) and callable(embed_fn):
            try:
                if is_avail():
                    vecs = embed_fn([text_clean, ocr_text])
                    if isinstance(vecs, list) and len(vecs) == 2:
                        cos_sim = _cosine_similarity(list(vecs[0]), list(vecs[1]))
                        meta_attr = getattr(sentence_embedder, "model_meta", None)
                        if cos_sim is not None and isinstance(meta_attr, ModelMetadata):
                            embed_meta = meta_attr
            except Exception:
                cos_sim = None

    alignment = max(containment, cos_sim if cos_sim is not None else 0.0)
    if containment >= 0.50 and different_event_date(text_clean, ocr_text):
        similarity = 1.0 - alignment
        mismatch = True
        summary = "The text and OCR discuss a similar topic with conflicting event dates."
    elif containment < 0.12 and alignment < 0.28:
        text_entities = _extract_event_proper_entities(text_clean)
        ocr_entities = _extract_event_proper_entities(ocr_text)
        disjoint_entities = bool(
            text_entities
            and ocr_entities
            and not _entities_shared(text_clean, ocr_text, text_entities, ocr_entities)
        )
        if not disjoint_entities and (cos_sim is None or cos_sim >= 0.22):
            return None
        similarity = alignment
        mismatch = True
        summary = (
            "The accompanying text and OCR mention different entities and share little wording."
            if disjoint_entities
            else "The text and OCR have low semantic similarity and little shared wording."
        )
    elif (cos_sim is not None and cos_sim >= 0.42) or containment >= 0.35:
        similarity = alignment
        mismatch = False
        summary = "The accompanying text and OCR are topically consistent."
    else:
        return None

    strength = 1.0 - similarity if mismatch else similarity
    confidence = round(ocr_res.confidence * strength, 4)
    return CrossModalConsistency(
        status=_status_for_confidence(confidence),
        similarity_score=round(similarity, 4),
        confidence=confidence,
        mismatch_suspected=mismatch,
        summary=summary,
        model_meta=embed_meta,
    )
