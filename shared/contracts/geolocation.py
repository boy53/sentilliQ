"""Geoparsing, toponym disambiguation, and geocoding output contracts."""

from typing import Literal

from pydantic import Field, model_validator

from shared.contracts.base import ConfidenceScore, ContractBaseModel, Latitude, Longitude
from shared.contracts.common import ModuleResultBase
from shared.contracts.enums import (
    GeocoderProvider,
    LocationEntityType,
    LocationProvenance,
    ModuleStatus,
)


class ResolvedLocation(ContractBaseModel):
    """Geocoded spatial claim ready for persistence and Leaflet map plotting."""

    surface_form: str = Field(min_length=1, max_length=255)
    resolved_name: str = Field(min_length=1, max_length=500)
    entity_type: LocationEntityType
    provenance: LocationProvenance
    latitude: Latitude
    longitude: Longitude
    country_code: str | None = Field(default=None, pattern=r"^[A-Z]{2}$")
    admin_level: str | None = Field(default=None, max_length=100)
    provider: GeocoderProvider
    confidence: ConfidenceScore
    context_snippet: str | None = Field(default=None, max_length=500)
    ambiguity_note: str | None = Field(default=None, max_length=500)


class UnresolvedLocationMention(ContractBaseModel):
    """Detected location mention that could not be safely geocoded."""

    surface_form: str = Field(min_length=1, max_length=255)
    entity_type: LocationEntityType
    provenance: LocationProvenance
    reason: Literal[
        "rate_limited",
        "geocoder_offline",
        "no_match",
        "ambiguous_low_confidence",
    ]


class GeolocationResult(ModuleResultBase):
    """Output contract for the multimodal geoparsing and geocoding module."""

    locations: list[ResolvedLocation] = Field(default_factory=list)
    unresolved_mentions: list[UnresolvedLocationMention] = Field(default_factory=list)
    exif_gps_present: bool = False
    coordinate_conflict_detected: bool = False
    conflict_summary: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _validate_geo_locations(self) -> "GeolocationResult":
        if self.status in {ModuleStatus.SUCCESS, ModuleStatus.LOW_CONFIDENCE}:
            if not self.locations:
                raise ValueError(
                    "At least one resolved location is required when GeolocationResult "
                    f"status is '{self.status.value}'"
                )
        elif self.status in {
            ModuleStatus.PROCESSING,
            ModuleStatus.UNAVAILABLE_MODEL,
            ModuleStatus.MISSING_RESULTS,
            ModuleStatus.FAILURE,
        }:
            if self.locations:
                raise ValueError(
                    "locations must be empty when GeolocationResult status is "
                    f"'{self.status.value}'"
                )
        return self


GeoResult = GeolocationResult
