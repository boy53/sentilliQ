"""Shared domain exceptions decoupled from HTTP transport details."""


class DomainError(Exception):
    """Base exception for domain-level failures."""


class InputValidationError(DomainError):
    """Raised when text or request parameters violate domain bounds."""


class MediaValidationError(DomainError):
    """Raised when uploaded media fails signature, size, or duration checks."""


class ServiceUnavailableError(DomainError):
    """Raised when a required external service or runtime dependency is unavailable."""
