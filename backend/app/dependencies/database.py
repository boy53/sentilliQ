"""Database session dependency provider with connection failure translation."""

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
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
from app.db.session import get_session_factory
from app.dependencies.settings import SettingsDep

logger = get_logger(__name__)


def get_db(settings: SettingsDep) -> Generator[Session, None, None]:
    """Yield a request-scoped SQLAlchemy session and handle connection failures safely."""
    factory = get_session_factory(settings)
    db = factory()
    try:
        yield db
    except (OperationalError, InterfaceError, DisconnectionError, SQLAlchemyTimeoutError) as exc:
        db.rollback()
        logger.warning(
            "Database operational error during request.",
            extra={"error_type": type(exc).__name__},
        )
        raise DatabaseError(
            message="Database service is currently unavailable.",
            details={"reason": type(exc).__name__},
        ) from exc
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DbSessionDep = Annotated[Session, Depends(get_db)]
