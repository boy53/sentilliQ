"""OCR double-counting prevention and standalone structural overlay risk heuristics."""

import re

from shared.contracts.enums import LocationProvenance, ModuleStatus
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult

_SENSATIONAL_OVERLAY_TERMS: frozenset[str] = frozenset(
    {
        "banned",
        "breaking",
        "censored",
        "confirmed",
        "curfew",
        "emergency",
        "exposed",
        "hoax",
        "leaked",
        "lockdown",
        "secret",
        "shocking",
        "truth",
        "urgent",
        "viral",
        "warning",
    }
)
_WORD_RE = re.compile(r"[A-Za-z]+")


def is_ocr_text_already_in_nlp(
    nlp: NLPResult | None,
    ocr: OCRResult | None,
    explicit_flag: bool | None = None,
) -> bool:
    """Determine whether NLP already scored the OCR-derived text to avoid double counting."""
    nlp_predictive = (
        nlp is not None
        and nlp.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}
        and nlp.credibility is not None
    )
    if not nlp_predictive:
        return False
    if explicit_flag is not None:
        return bool(explicit_flag)
    if ocr is None:
        return False
    return bool(ocr.cleaned_text.strip())


def compute_standalone_ocr_overlay_signal(
    ocr: OCRResult,
    *,
    geolocation: GeolocationResult | None = None,
    exif_conflict_boost: float = 0.75,
) -> tuple[float | None, float | None, str]:
    """Compute a bounded auxiliary OCR structural-overlay signal when NLP did not run on it.

    Returns (risk_score, confidence, rationale) or (None, None, reason) when OCR lacked
    sufficient legible tokens or returned a non-predictive state. Never verifies facts.
    """
    if ocr.status not in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
        return None, None, f"OCR status is '{ocr.status.value}'; excluded without penalty."
    if ocr.confidence is None or ocr.alphabetic_token_count < 3 or not ocr.cleaned_text.strip():
        return (
            None,
            None,
            "Insufficient substantive OCR tokens (< 3) for standalone OCR indicator.",
        )

    text = ocr.cleaned_text.strip()
    words = _WORD_RE.findall(text)
    if len(words) < 3:
        return None, None, "Too few alphabetic OCR words for structural overlay scoring."

    uppercase_words = sum(1 for w in words if len(w) >= 3 and w.isupper())
    caps_ratio = uppercase_words / float(len(words))
    exclam_count = text.count("!") + text.count("?")
    punct_density = min(1.0, exclam_count / 3.0)
    cue_hits = sum(1 for w in words if w.lower() in _SENSATIONAL_OVERLAY_TERMS)
    cue_score = min(1.0, cue_hits / 2.0)

    # Structural overlay heuristic reflecting urgent banner styling (not fact checking).
    risk = 0.20 + 0.25 * caps_ratio + 0.15 * punct_density + 0.30 * cue_score

    note_parts: list[str] = ["standalone OCR overlay formatting/cue heuristic"]
    if geolocation is not None and geolocation.coordinate_conflict_detected:
        has_ocr_loc = any(
            loc.provenance == LocationProvenance.OCR_TEXT for loc in geolocation.locations
        )
        if has_ocr_loc:
            risk = max(risk, exif_conflict_boost)
            note_parts.append("EXIF-vs-OCR location discrepancy flagged")

    bounded_risk = round(max(0.05, min(0.95, risk)), 4)
    bounded_conf = round(max(0.0, min(1.0, float(ocr.confidence) * 0.85)), 4)
    return bounded_risk, bounded_conf, "; ".join(note_parts) + "."
