"""Protocol contract for multimodal score-fusion services."""

from typing import Protocol

from shared.contracts.fusion import CrossModalConsistency, FusionResult
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult


class FusionServiceProtocol(Protocol):
    """Domain service interface combining independent modality outputs safely."""

    def fuse(
        self,
        *,
        nlp: NLPResult | None = None,
        vision: VisionResult | None = None,
        ocr: OCRResult | None = None,
        geolocation: GeolocationResult | None = None,
        cross_modal: CrossModalConsistency | None = None,
        ocr_text_analyzed_by_nlp: bool | None = None,
    ) -> FusionResult:
        """Fuse independent module outputs into a calibrated, non-penalizing FusionResult."""
