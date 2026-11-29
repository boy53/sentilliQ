"""Typed exceptions for NLP model loading, card validation, and integrity checks."""

from shared.exceptions import DomainError, ServiceUnavailableError


class NLPModelUnavailableError(ServiceUnavailableError):
    """Raised when a registered NLP model directory or checkpoint is missing."""


class ModelIntegrityError(DomainError):
    """Raised when a model checkpoint fails SHA-256 verification."""


class ModelCardError(DomainError):
    """Raised when model_card.json is missing, malformed, or inconsistent with weights."""
