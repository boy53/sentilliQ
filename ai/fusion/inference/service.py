"""FusionService implementing configurable, calibrated, non-penalizing fusion."""

import time

from ai.fusion.aggregation.assembler import FusionAssessmentBundle, assemble_fusion_result
from ai.fusion.config import FusionConfig
from ai.fusion.scoring.normalizer import extract_and_normalize_signals
from shared.contracts.analysis import AnalysisResults
from shared.contracts.fusion import CrossModalConsistency, FusionResult
from shared.contracts.geolocation import GeolocationResult
from shared.contracts.nlp import NLPResult
from shared.contracts.ocr import OCRResult
from shared.contracts.vision import VisionResult


class FusionService:
    """Stateless configurable score-fusion engine implementing FusionServiceProtocol."""

    def __init__(self, config: FusionConfig | None = None) -> None:
        self.config = config or FusionConfig()

    def with_weights(
        self,
        *,
        nlp_weight: float,
        vision_weight: float,
        ocr_weight: float,
    ) -> "FusionService":
        """Return a new FusionService configured with custom experimental weights."""
        updated = self.config.model_copy(
            update={
                "nlp_weight": nlp_weight,
                "vision_weight": vision_weight,
                "ocr_weight": ocr_weight,
            }
        )
        return FusionService(updated)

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
        """Fuse independent module predictions into a validated FusionResult."""
        started = time.perf_counter()
        signals = extract_and_normalize_signals(
            nlp=nlp,
            vision=vision,
            ocr=ocr,
            geolocation=geolocation,
            cross_modal=cross_modal,
            config=self.config,
            ocr_text_analyzed_by_nlp=ocr_text_analyzed_by_nlp,
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return assemble_fusion_result(
            signals,
            nlp=nlp,
            vision=vision,
            ocr=ocr,
            geolocation=geolocation,
            cross_modal=cross_modal,
            config=self.config,
            processing_ms=elapsed_ms,
        )

    def assess(
        self,
        *,
        nlp: NLPResult | None = None,
        vision: VisionResult | None = None,
        ocr: OCRResult | None = None,
        geolocation: GeolocationResult | None = None,
        cross_modal: CrossModalConsistency | None = None,
        ocr_text_analyzed_by_nlp: bool | None = None,
    ) -> FusionAssessmentBundle:
        """Preserve raw module outputs alongside the unified FusionResult assessment."""
        final_result = self.fuse(
            nlp=nlp,
            vision=vision,
            ocr=ocr,
            geolocation=geolocation,
            cross_modal=cross_modal,
            ocr_text_analyzed_by_nlp=ocr_text_analyzed_by_nlp,
        )
        return FusionAssessmentBundle(
            results=AnalysisResults(
                nlp=nlp,
                vision=vision,
                ocr=ocr,
                geolocation=geolocation,
            ),
            final_result=final_result,
        )
