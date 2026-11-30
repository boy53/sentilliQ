"""Base repository classes, transaction error wrapper, and health protocols."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Literal, Protocol

from sqlalchemy.exc import (
    DisconnectionError,
    InterfaceError,
    OperationalError,
)
from sqlalchemy.exc import (
    TimeoutError as SQLAlchemyTimeoutError,
)
from sqlalchemy.orm import Session

from app.core.exceptions import DatabaseError
from app.core.logging import get_logger
from app.db.session import DatabaseHealthStatus

logger = get_logger(__name__)


class BaseRepository:
    """Base class for SQLAlchemy-backed repositories with connection error handling."""

    def __init__(self, db: Session | None = None) -> None:
        self.db = db

    def require_session(self) -> Session:
        """Return the bound SQLAlchemy Session or raise DatabaseError if absent."""
        if self.db is None:
            raise DatabaseError(message="Repository has no active database session.")
        return self.db

    @contextmanager
    def _db_op(self) -> Iterator[Session]:
        """Yield active Session and translate connection failures into DatabaseError."""
        session = self.require_session()
        try:
            yield session
        except (
            OperationalError,
            InterfaceError,
            DisconnectionError,
            SQLAlchemyTimeoutError,
        ) as exc:
            session.rollback()
            logger.warning(
                "Database connection failure inside repository operation.",
                extra={"repository": type(self).__name__, "error_type": type(exc).__name__},
            )
            raise DatabaseError(
                message="Database service is currently unavailable.",
                details={"reason": type(exc).__name__},
            ) from exc


@dataclass(frozen=True, slots=True)
class ModelRegistryProbeResult:
    """Result of probing the configured model registry YAML file."""

    status: Literal["loaded", "missing"]
    models_registered: int
    registered_roles: tuple[str, ...] = ()


class HealthRepositoryProtocol(Protocol):
    """Protocol for probing database connectivity and model registry availability."""

    def check_database(self) -> bool:
        """Return True if PostgreSQL is reachable."""

    def check_database_health(self) -> DatabaseHealthStatus:
        """Return detailed database connectivity and latency status."""

    def check_model_registry(self) -> ModelRegistryProbeResult:
        """Probe the model registry manifest without loading AI model weights."""
