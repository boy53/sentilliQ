"""Common model metadata and module result base invariants."""

from pydantic import Field, model_validator

from shared.contracts.base import (
    LOW_CONFIDENCE_THRESHOLD,
    SCHEMA_VERSION,
    ConfidenceScore,
    ContractBaseModel,
    NonNegativeInt,
    SemVerStr,
    Sha256Str,
    confidence_to_level,
)
from shared.contracts.enums import ConfidenceLevel, ModelRuntime, ModuleStatus
from shared.contracts.errors import ErrorDetail


class ModelMetadata(ContractBaseModel):
    """Provenance and runtime metadata for an executed model or deterministic algorithm."""

    model_id: str = Field(min_length=1, max_length=128)
    model_version: str = Field(min_length=1, max_length=64)
    runtime: ModelRuntime
    weights_sha256: Sha256Str | None = None
    calibrated: bool = False
    is_baseline: bool = False
    latency_ms: NonNegativeInt | None = None


class ModuleResultBase(ContractBaseModel):
    """Shared lifecycle envelope inherited by all analytical module outputs."""

    schema_version: SemVerStr = SCHEMA_VERSION
    status: ModuleStatus
    status_reason: str | None = Field(default=None, max_length=500)
    confidence: ConfidenceScore | None = None
    confidence_level: ConfidenceLevel | None = None
    model_meta: ModelMetadata | None = None
    sub_models: list[ModelMetadata] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: ErrorDetail | None = None
    processing_ms: NonNegativeInt | None = None

    @model_validator(mode="after")
    def _validate_module_status_invariants(self) -> "ModuleResultBase":
        if self.status == ModuleStatus.SUCCESS:
            if self.confidence is None:
                raise ValueError("confidence is required when status is 'success'")
            if self.confidence < LOW_CONFIDENCE_THRESHOLD:
                raise ValueError(
                    "status cannot be 'success' when confidence is below "
                    f"{LOW_CONFIDENCE_THRESHOLD}; use 'low_confidence'"
                )
            if self.error is not None:
                raise ValueError("error must be None when status is 'success'")
        elif self.status == ModuleStatus.LOW_CONFIDENCE:
            if self.confidence is None:
                raise ValueError("confidence is required when status is 'low_confidence'")
            if self.confidence >= LOW_CONFIDENCE_THRESHOLD:
                raise ValueError(
                    f"status 'low_confidence' requires confidence < {LOW_CONFIDENCE_THRESHOLD}"
                )
            if self.error is not None:
                raise ValueError("error must be None when status is 'low_confidence'")
        elif self.status == ModuleStatus.FAILURE:
            if self.error is None:
                raise ValueError("error is required when status is 'failure'")
            if self.confidence is not None:
                raise ValueError("confidence must be None when status is 'failure'")
        else:
            if self.confidence is not None:
                raise ValueError(f"confidence must be None when status is '{self.status.value}'")
            if self.error is not None:
                raise ValueError(f"error must be None when status is '{self.status.value}'")

        if self.confidence is not None:
            expected_level = confidence_to_level(self.confidence)
            if self.confidence_level is None:
                object.__setattr__(self, "confidence_level", expected_level)
            elif self.confidence_level != expected_level:
                raise ValueError(
                    f"confidence_level '{self.confidence_level.value}' does not match "
                    f"confidence {self.confidence} (expected '{expected_level.value}')"
                )
        elif self.confidence_level is not None:
            raise ValueError("confidence_level must be None when confidence is None")

        return self
