"""Typed exceptions for vision model loading, card validation, and SHA-256 verification."""

from shared.exceptions import DomainError, ServiceUnavailableError


class VisionModelUnavailableError(ServiceUnavailableError):
    """Raised when a registered vision artifact directory or checkpoint is missing."""


class VisionIntegrityError(DomainError):
    """Raised when a vision checkpoint fails SHA-256 verification."""


class VisionModelCardError(DomainError):
    """Raised when model_card.json is missing, un-finetuned, or invalid for the task."""
