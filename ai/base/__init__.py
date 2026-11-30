"""Shared AI base utilities."""

from ai.base.fetch import (
    ModelChecksumError,
    ModelDeliveryError,
    ModelFetchResult,
    ensure_registered_models,
    verify_entry_weights,
    verify_present_models,
)
from ai.base.registry import (
    ModelRegistry,
    RegistryEntry,
    RegistryError,
    register_model,
    sha256_file,
)

__all__ = [
    "ModelChecksumError",
    "ModelDeliveryError",
    "ModelFetchResult",
    "ModelRegistry",
    "RegistryEntry",
    "RegistryError",
    "ensure_registered_models",
    "register_model",
    "sha256_file",
    "verify_entry_weights",
    "verify_present_models",
]
