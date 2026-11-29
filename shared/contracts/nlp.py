"""NLP credibility, media-bias, NER, and explainability contracts."""

from typing import Literal

from pydantic import Field, model_validator

from shared.constants import MIN_NLP_ALPHA_TOKENS
from shared.contracts.base import ConfidenceScore, ContractBaseModel, NonNegativeInt, Score01
from shared.contracts.common import ModuleResultBase
from shared.contracts.enums import (
    NON_PREDICTIVE_MODULE_STATUSES,
    BiasSlant,
    LocationEntityType,
    ModuleStatus,
    RiskTier,
)

NLPVerdict = Literal[
    "potentially_fake",
    "potentially_reliable",
    "uncertain",
    "insufficient_information",
]


class NamedEntity(ContractBaseModel):
    """Named entity mention extracted from user or OCR text."""

    text: str = Field(min_length=1, max_length=255)
    label: str = Field(min_length=1, max_length=32)
    start_char: NonNegativeInt
    end_char: NonNegativeInt
    source: Literal["user_text", "ocr_text", "combined"] = "combined"
    is_geographic: bool = False
    location_entity_type: LocationEntityType | None = None
    confidence: ConfidenceScore | None = None

    @model_validator(mode="after")
    def _validate_entity(self) -> "NamedEntity":
        if self.end_char <= self.start_char:
            raise ValueError("end_char must be strictly greater than start_char")
        if self.location_entity_type == LocationEntityType.EXIF_GPS:
            raise ValueError("NamedEntity.location_entity_type cannot be 'EXIF_GPS'")
        if self.is_geographic != (self.location_entity_type is not None):
            raise ValueError("is_geographic must be True iff location_entity_type is provided")
        return self


class EvidenceSpan(ContractBaseModel):
    """Sentence or phrase attribution contributing to linguistic credibility or bias."""

    text: str = Field(min_length=1, max_length=2000)
    start_char: NonNegativeInt | None = None
    end_char: NonNegativeInt | None = None
    impact_score: Score01
    signal_type: Literal[
        "misinformation_risk",
        "bias_framing",
        "sensationalism",
        "loaded_language",
    ]
    source: Literal["user_text", "ocr_text", "combined"] = "combined"

    @model_validator(mode="after")
    def _validate_offsets(self) -> "EvidenceSpan":
        if (
            self.start_char is not None
            and self.end_char is not None
            and self.end_char <= self.start_char
        ):
            raise ValueError("end_char must be strictly greater than start_char")
        return self


class CredibilityPrediction(ContractBaseModel):
    """Calibrated linguistic misinformation risk indicator."""

    risk_score: Score01
    risk_tier: RiskTier
    confidence: ConfidenceScore

    @model_validator(mode="after")
    def _validate_tier(self) -> "CredibilityPrediction":
        if self.risk_tier == RiskTier.INCONCLUSIVE:
            raise ValueError("CredibilityPrediction.risk_tier cannot be 'inconclusive'")
        return self


class BiasProbabilities(ContractBaseModel):
    """Three-class political/ideological slant distribution."""

    left: Score01
    center: Score01
    right: Score01

    @model_validator(mode="after")
    def _validate_sum(self) -> "BiasProbabilities":
        total = self.left + self.center + self.right
        if abs(total - 1.0) > 0.01:
            raise ValueError(f"Bias probabilities must sum to 1.0 (±0.01), got {total:.4f}")
        return self


class MediaBiasPrediction(ContractBaseModel):
    """Ideological framing slant and optional loaded-language intensity."""

    slant: BiasSlant
    probabilities: BiasProbabilities
    loaded_language_score: Score01 | None = None
    confidence: ConfidenceScore


class NLPResult(ModuleResultBase):
    """Output contract for the NLP linguistic credibility, bias, and NER module."""

    alphabetic_token_count: NonNegativeInt = 0
    verdict: NLPVerdict | None = None
    predicted_label: str | None = Field(default=None, min_length=1, max_length=64)
    label_probabilities: dict[str, Score01] = Field(default_factory=dict, max_length=20)
    credibility: CredibilityPrediction | None = None
    bias: MediaBiasPrediction | None = None
    sensationalism_score: Score01 | None = None
    evidence_spans: list[EvidenceSpan] = Field(default_factory=list, max_length=10)
    entities: list[NamedEntity] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def _validate_nlp_predictions(self) -> "NLPResult":
        if self.label_probabilities:
            total = sum(self.label_probabilities.values())
            if abs(total - 1.0) > 0.01:
                raise ValueError(f"label_probabilities must sum to 1.0 (±0.01), got {total:.4f}")

        if self.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            if self.alphabetic_token_count < MIN_NLP_ALPHA_TOKENS:
                raise ValueError(
                    f"NLP status '{self.status.value}' requires at least "
                    f"{MIN_NLP_ALPHA_TOKENS} alphabetic tokens"
                )
            if self.credibility is None:
                raise ValueError(
                    f"credibility prediction is required when status is '{self.status.value}'"
                )
            if self.verdict == "insufficient_information":
                raise ValueError(
                    "verdict cannot be 'insufficient_information' when status is predictive"
                )
            if (
                self.status == ModuleStatus.LOW_CONFIDENCE
                and self.verdict is not None
                and self.verdict != "uncertain"
            ):
                raise ValueError(
                    "verdict must be 'uncertain' (or None) when status is 'low_confidence'"
                )
        elif self.status in NON_PREDICTIVE_MODULE_STATUSES:
            if (
                self.credibility is not None
                or self.bias is not None
                or self.sensationalism_score is not None
                or self.evidence_spans
                or self.predicted_label is not None
                or self.label_probabilities
            ):
                raise ValueError(
                    "NLP predictions, label_probabilities, and evidence_spans must be "
                    f"empty/None when status is '{self.status.value}'"
                )
            if self.status == ModuleStatus.INSUFFICIENT_INPUT:
                if self.verdict not in {None, "insufficient_information"}:
                    raise ValueError(
                        "verdict must be 'insufficient_information' or None when status is "
                        "'insufficient_input'"
                    )
            elif self.verdict is not None:
                raise ValueError(f"verdict must be None when status is '{self.status.value}'")
        return self
