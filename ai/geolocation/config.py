"""Configuration schema and Nominatim policy guardrails for ai/geolocation."""

from pathlib import Path
from typing import Literal

from pydantic import ConfigDict, Field, field_validator

from shared.contracts.base import ContractBaseModel

REPO_ROOT = Path(__file__).resolve().parents[2]

_GENERIC_USER_AGENT_PREFIXES: tuple[str, ...] = (
    "geopy",
    "python-requests",
    "python-urllib",
    "urllib",
    "mozilla",
    "curl",
)


class GeolocationConfig(ContractBaseModel):
    """Runtime settings for geoparsing, Nominatim compliance, disambiguation, and caching."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        populate_by_name=True,
        validate_assignment=True,
    )

    registry_path: Path = Field(
        default_factory=lambda: REPO_ROOT / "model_artifacts" / "registry.yaml"
    )
    ner_role: str = "geo_ner"
    spacy_model_fallback: str = "en_core_web_sm"
    allowed_geo_labels: tuple[str, ...] = ("GPE", "LOC", "FAC")
    max_mentions: int = Field(default=50, ge=1, le=200)
    context_window_chars: int = Field(default=90, ge=20, le=240)

    user_agent: str = "multimodal-misinfo-fyp/0.1.0 (academic-research)"
    contact_email: str | None = None
    nominatim_domain: str = "nominatim.openstreetmap.org"
    nominatim_scheme: Literal["https", "http"] = "https"
    min_delay_seconds: float = Field(default=1.1, ge=1.0, le=30.0)
    timeout_seconds: float = Field(default=5.0, ge=1.0, le=30.0)
    max_retries_on_error: int = Field(default=0, ge=0, le=1)
    max_online_queries_per_call: int = Field(default=10, ge=0, le=25)
    max_candidates_per_query: int = Field(default=5, ge=1, le=10)
    nominatim_language: str = "en"
    allow_live_nominatim: bool = True

    min_resolution_confidence: float = Field(default=0.38, ge=0.10, le=1.0)
    ambiguity_margin_threshold: float = Field(default=0.15, ge=0.0, le=1.0)
    tie_refusal_margin: float = Field(default=0.06, ge=0.0, le=0.5)
    distinct_place_distance_km: float = Field(default=25.0, gt=0.0)
    conflict_distance_km: float = Field(default=250.0, gt=0.0)

    cache_max_entries: int = Field(default=2048, ge=16, le=100_000)
    cache_ttl_seconds: int = Field(default=604_800, ge=60)
    negative_cache_ttl_seconds: int = Field(default=3600, ge=60)
    sqlite_cache_path: Path | None = None

    @field_validator("user_agent")
    @classmethod
    def _validate_user_agent(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 8:
            raise ValueError("Nominatim User-Agent must be at least 8 characters long.")
        lowered = cleaned.lower()
        for prefix in _GENERIC_USER_AGENT_PREFIXES:
            if lowered.startswith(prefix):
                raise ValueError(
                    f"Nominatim User-Agent must not use generic prefix '{prefix}'; "
                    "identify your specific application."
                )
        return cleaned

    def effective_user_agent(self) -> str:
        """Return compliant Nominatim User-Agent string with optional contact info."""
        if self.contact_email and self.contact_email.strip():
            email = self.contact_email.strip()
            if email not in self.user_agent:
                return f"{self.user_agent} ({email})"
        return self.user_agent
