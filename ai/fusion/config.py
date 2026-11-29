"""Configuration schema for experimental score-fusion weights, calibration, and labels."""

from pydantic import ConfigDict, Field, model_validator

from shared.contracts.base import LOW_CONFIDENCE_THRESHOLD, ContractBaseModel


class FusionConfig(ContractBaseModel):
    """Configurable weights, calibration temperatures, and risk-label thresholds.

    The default weights (NLP 0.50, Vision 0.35, OCR-related 0.15) are experimental
    starting values only and can be overridden via config or offline grid tuning.
    """

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
        validate_assignment=True,
    )

    nlp_weight: float = Field(default=0.50, ge=0.0, le=1.0)
    vision_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    ocr_weight: float = Field(default=0.15, ge=0.0, le=1.0)

    prevent_ocr_double_counting: bool = True
    enable_standalone_ocr_heuristics: bool = True
    exif_conflict_risk_boost: float = Field(default=0.75, ge=0.0, le=1.0)

    nlp_temperature: float = Field(default=1.0, gt=0.0, le=10.0)
    vision_temperature: float = Field(default=1.0, gt=0.0, le=10.0)
    ocr_temperature: float = Field(default=1.0, gt=0.0, le=10.0)
    confidence_shrinkage_gamma: float = Field(default=0.0, ge=0.0, le=3.0)
    confidence_weighting_power: float = Field(default=0.0, ge=0.0, le=3.0)

    moderate_risk_threshold: float = Field(default=0.40, gt=0.0, lt=1.0)
    high_risk_threshold: float = Field(default=0.70, gt=0.0, lt=1.0)
    decision_confidence_threshold: float = Field(
        default=0.55,
        ge=LOW_CONFIDENCE_THRESHOLD,
        le=0.99,
    )
    modality_disagreement_threshold: float = Field(default=0.45, ge=0.10, le=1.0)

    @model_validator(mode="after")
    def _validate_weights_and_thresholds(self) -> "FusionConfig":
        if (self.nlp_weight + self.vision_weight + self.ocr_weight) <= 0.0:
            raise ValueError("At least one fusion base weight must be strictly positive.")
        if self.high_risk_threshold <= self.moderate_risk_threshold:
            raise ValueError("high_risk_threshold must be > moderate_risk_threshold.")
        return self
