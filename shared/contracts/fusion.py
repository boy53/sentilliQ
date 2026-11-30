"""Multimodal fusion, cross-modal consistency, and non-penalizing aggregation contracts."""

from typing import Final, Literal

from pydantic import Field, model_validator

from shared.contracts.base import ConfidenceScore, ContractBaseModel, Score01
from shared.contracts.common import ModelMetadata, ModuleResultBase
from shared.contracts.enums import (
    NON_PREDICTIVE_MODULE_STATUSES,
    ModalityName,
    ModuleStatus,
    RiskTier,
)

DEFAULT_AI_DISCLAIMER: Final[str] = (
    "Outputs reflect linguistic credibility signals, not fact-checking against live sources, "
    "and probabilistic linguistic and forensic indicators."
)

FusionAssessmentLabel = Literal[
    "higher_credibility_indicators",
    "needs_verification",
    "suspicious_indicators",
    "insufficient_evidence",
]


class CrossModalConsistency(ContractBaseModel):
    """Image-text semantic alignment check (out-of-context / cheapfake indicator)."""

    status: ModuleStatus
    similarity_score: Score01 | None = None
    confidence: ConfidenceScore | None = None
    mismatch_suspected: bool | None = None
    summary: str | None = Field(default=None, max_length=500)
    model_meta: ModelMetadata | None = None

    @model_validator(mode="after")
    def _validate_cross_modal(self) -> "CrossModalConsistency":
        if self.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            if self.similarity_score is None or self.confidence is None:
                raise ValueError(
                    "similarity_score and confidence are required when CrossModalConsistency "
                    f"status is '{self.status.value}'"
                )
        elif self.status in NON_PREDICTIVE_MODULE_STATUSES:
            if (
                self.similarity_score is not None
                or self.confidence is not None
                or self.mismatch_suspected is not None
            ):
                raise ValueError(
                    "CrossModalConsistency predictive fields must be None when status is "
                    f"'{self.status.value}'"
                )
        return self


class ModalityContribution(ContractBaseModel):
    """Transparent per-module weight accounting ensuring unavailable modules never penalize."""

    modality: ModalityName
    module_status: ModuleStatus
    included_in_score: bool
    raw_risk_score: Score01 | None = None
    base_weight: Score01 = 0.0
    normalized_weight: Score01 = 0.0
    rationale: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _validate_contribution(self) -> "ModalityContribution":
        if self.module_status in NON_PREDICTIVE_MODULE_STATUSES:
            if (
                self.included_in_score
                or self.normalized_weight != 0.0
                or self.raw_risk_score is not None
            ):
                raise ValueError(
                    "Unavailable, missing, insufficient, processing, or failed modules "
                    "cannot be treated as predictions or weighted in fusion"
                )
            return self

        if self.included_in_score:
            if self.raw_risk_score is None:
                raise ValueError("raw_risk_score is required when included_in_score is True")
            if self.normalized_weight <= 0.0:
                raise ValueError("normalized_weight must be > 0 when included_in_score is True")
        elif self.normalized_weight != 0.0:
            raise ValueError("normalized_weight must be 0.0 when included_in_score is False")

        return self


class FusionResult(ModuleResultBase):
    """Final aggregated multimodal credibility and forensic risk report."""

    overall_risk_score: Score01 | None = None
    risk_tier: RiskTier
    assessment_label: FusionAssessmentLabel | None = None
    summary: str = Field(min_length=1, max_length=2000)
    disclaimer: str = Field(default=DEFAULT_AI_DISCLAIMER, min_length=20, max_length=500)
    cross_modal: CrossModalConsistency | None = None
    contributions: list[ModalityContribution] = Field(default_factory=list)
    evaluated_modalities: list[ModalityName] = Field(default_factory=list)
    unavailable_modalities: list[ModalityName] = Field(default_factory=list)
    key_findings: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _validate_fusion_invariants(self) -> "FusionResult":
        if self.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            if self.overall_risk_score is None:
                raise ValueError(
                    "overall_risk_score is required when FusionResult status is "
                    f"'{self.status.value}'"
                )
            if self.risk_tier == RiskTier.INCONCLUSIVE:
                raise ValueError(
                    "risk_tier cannot be 'inconclusive' when FusionResult status is "
                    f"'{self.status.value}'"
                )
            active = [item for item in self.contributions if item.included_in_score]
            if not active:
                raise ValueError(
                    "At least one included_in_score contribution is required for predictive fusion"
                )
            weight_sum = sum(item.normalized_weight for item in active)
            if abs(weight_sum - 1.0) > 0.01:
                raise ValueError(
                    f"Active normalized_weight values must sum to 1.0 (±0.01), got {weight_sum:.4f}"
                )
            weighted_score = sum(
                (item.raw_risk_score or 0.0) * item.normalized_weight for item in active
            )
            if abs(self.overall_risk_score - weighted_score) > 0.02:
                raise ValueError(
                    f"overall_risk_score {self.overall_risk_score:.4f} does not match weighted "
                    f"active contribution score {weighted_score:.4f}"
                )
            if self.assessment_label is not None:
                if (
                    self.status == ModuleStatus.LOW_CONFIDENCE
                    and self.assessment_label != "needs_verification"
                ):
                    raise ValueError(
                        "assessment_label must be 'needs_verification' when status is "
                        "'low_confidence'"
                    )
                if (
                    self.status == ModuleStatus.SUCCESS
                    and self.assessment_label == "insufficient_evidence"
                ):
                    raise ValueError(
                        "assessment_label cannot be 'insufficient_evidence' when status is "
                        "'success'"
                    )
        elif self.status in NON_PREDICTIVE_MODULE_STATUSES:
            if self.overall_risk_score is not None:
                raise ValueError(
                    "overall_risk_score must be None when FusionResult status is "
                    f"'{self.status.value}'"
                )
            if self.risk_tier != RiskTier.INCONCLUSIVE:
                raise ValueError(
                    "risk_tier must be 'inconclusive' when FusionResult status is "
                    f"'{self.status.value}'"
                )
            if (
                self.assessment_label is not None
                and self.assessment_label != "insufficient_evidence"
            ):
                raise ValueError(
                    "assessment_label must be 'insufficient_evidence' when FusionResult "
                    f"status is '{self.status.value}'"
                )

        return self
