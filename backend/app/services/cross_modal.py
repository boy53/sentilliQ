"""Cross-modal consistency evaluation comparing text claims, OCR overlays, and EXIF GPS."""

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
from shared.contracts.geolocation import GeolocationResult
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
    return max(-1.0, min(1.0, dot / (norm_a * norm_b)))


def _status_for_confidence(conf: float) -> ModuleStatus:
    return (
        ModuleStatus.LOW_CONFIDENCE
        if conf < LOW_CONFIDENCE_THRESHOLD
        else ModuleStatus.SUCCESS
    )


def compute_cross_modal_consistency(
    *,
    primary_text: str | None,
    ocr_res: OCRResult | None,
    geo_res: GeolocationResult | None,
    sentence_embedder: object | None = None,
) -> CrossModalConsistency | None:
    """Assess semantic, entity, date, and spatial agreement across submitted modalities.

    Returns ``None`` (abstaining cleanly without penalty) unless substantive cross-modal
    signals exist: either both user/article text and OCR text contain >= 5 alphabetic tokens,
    or EXIF GPS conflicts with locations extracted from the accompanying text.
    """
    text_clean = (primary_text or "").strip()
    has_text = count_alphabetic_tokens(text_clean) >= 5
    if not has_text:
        return None

    geo_conflict = bool(geo_res is not None and geo_res.coordinate_conflict_detected)
    ocr_text = ""
    if ocr_res is not None and ocr_res.status in _PREDICTIVE_STATUSES:
        ocr_text = ocr_res.cleaned_text.strip()
    has_ocr = count_alphabetic_tokens(ocr_text) >= 5

    if not has_ocr:
        if geo_conflict:
            return CrossModalConsistency(
                status=ModuleStatus.SUCCESS,
                similarity_score=0.18,
                confidence=0.76,
                mismatch_suspected=True,
                summary=(
                    "Cross-modal geolocation mismatch: image EXIF coordinates diverge "
                    "significantly from places named in the accompanying text."
                ),
            )
        return None

    date_conflict = different_event_date(text_clean, ocr_text)
    text_terms = {tok for tok in tokenize_terms(text_clean) if len(tok) >= 3}
    ocr_terms = {tok for tok in tokenize_terms(ocr_text) if len(tok) >= 3}
    min_terms = min(len(text_terms), len(ocr_terms))
    containment = (len(text_terms & ocr_terms) / float(min_terms)) if min_terms > 0 else 0.0

    text_ents = _extract_event_proper_entities(text_clean)
    ocr_ents = _extract_event_proper_entities(ocr_text)
    ents_overlap = _entities_shared(text_clean, ocr_text, text_ents, ocr_ents)
    disjoint_ents = bool(text_ents and ocr_ents and not ents_overlap)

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
                        if isinstance(meta_attr, ModelMetadata):
                            embed_meta = meta_attr
            except Exception:
                cos_sim = None

    effective_cos = max(0.0, cos_sim) if cos_sim is not None else containment

    if date_conflict or geo_conflict or (
        disjoint_ents and effective_cos < 0.28 and containment < 0.12
    ):
        reasons: list[str] = []
        if date_conflict:
            reasons.append("conflicting event dates")
        if geo_conflict:
            reasons.append("EXIF GPS vs text location divergence")
        if disjoint_ents and effective_cos < 0.28:
            reasons.append("disjoint entities and low topical similarity")
        sim_score = round(max(0.08, min(0.32, 0.50 * effective_cos + 0.12)), 4)
        conf = 0.78
        reason_str = "; ".join(reasons or ["factual divergence"])
        return CrossModalConsistency(
            status=_status_for_confidence(conf),
            similarity_score=sim_score,
            confidence=conf,
            mismatch_suspected=True,
            summary=f"Cross-modal mismatch suspected ({reason_str})."[:500],
            model_meta=embed_meta,
        )

    if cos_sim is not None and cos_sim < 0.22 and containment < 0.12:
        sim_score = round(max(0.12, min(0.35, max(0.0, cos_sim) + 0.08)), 4)
        conf = 0.68
        return CrossModalConsistency(
            status=_status_for_confidence(conf),
            similarity_score=sim_score,
            confidence=conf,
            mismatch_suspected=True,
            summary=(
                f"Low semantic alignment between text and visual OCR content "
                f"(cosine {cos_sim:.2f}, token overlap {containment:.2f})."
            )[:500],
            model_meta=embed_meta,
        )

    if (cos_sim is not None and cos_sim >= 0.42) or containment >= 0.35:
        raw_align = max(cos_sim if cos_sim is not None else 0.0, containment)
        sim_score = round(min(0.95, 0.65 + 0.30 * raw_align), 4)
        conf = 0.74
        return CrossModalConsistency(
            status=_status_for_confidence(conf),
            similarity_score=sim_score,
            confidence=conf,
            mismatch_suspected=False,
            summary=(
                f"Accompanying text and image OCR content are topically consistent "
                f"(alignment {sim_score:.2f})."
            )[:500],
            model_meta=embed_meta,
        )

    # Ambiguous middle similarity band: abstain cleanly without penalizing or rewarding.
    return None
