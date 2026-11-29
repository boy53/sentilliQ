"""Base Pydantic configuration, schema versioning, and constrained scalar types."""

from typing import Annotated, Final

from pydantic import BaseModel, ConfigDict, Field

from shared.contracts.enums import ConfidenceLevel

SCHEMA_VERSION: Final[str] = "1.0.0"
LOW_CONFIDENCE_THRESHOLD: Final[float] = 0.50
HIGH_CONFIDENCE_THRESHOLD: Final[float] = 0.80

SemVerStr = Annotated[str, Field(pattern=r"^\d+\.\d+\.\d+$")]
Score01 = Annotated[float, Field(ge=0.0, le=1.0)]
ConfidenceScore = Annotated[float, Field(ge=0.0, le=1.0)]
NonNegativeInt = Annotated[int, Field(ge=0)]
NonNegativeFloat = Annotated[float, Field(ge=0.0)]
Latitude = Annotated[float, Field(ge=-90.0, le=90.0)]
Longitude = Annotated[float, Field(ge=-180.0, le=180.0)]
Sha256Str = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def confidence_to_level(score: float) -> ConfidenceLevel:
    """Map a normalized [0.0, 1.0] confidence score into a discrete ConfidenceLevel."""
    if score < LOW_CONFIDENCE_THRESHOLD:
        return ConfidenceLevel.LOW
    if score < HIGH_CONFIDENCE_THRESHOLD:
        return ConfidenceLevel.MEDIUM
    return ConfidenceLevel.HIGH


class ContractBaseModel(BaseModel):
    """Strict base contract forbidding unknown fields and validating assignments."""

    model_config = ConfigDict(
        extra="forbid",
        populate_by_name=True,
        validate_assignment=True,
    )
