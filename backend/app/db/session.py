"""Lazy SQLAlchemy 2.0 engine, session lifecycle, and connection health checks."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Lock
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import (
    DisconnectionError,
    InterfaceError,
    OperationalError,
    SQLAlchemyError,
)
from sqlalchemy.exc import (
    TimeoutError as SQLAlchemyTimeoutError,
)
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.exceptions import DatabaseError
from app.core.logging import get_logger

logger = get_logger(__name__)

_engine_lock = Lock()
_cached_url: str | None = None
_cached_engine: Engine | None = None
_cached_session_factory: sessionmaker[Session] | None = None


@dataclass(frozen=True, slots=True)
class DatabaseHealthStatus:
    """Result of probing database connectivity and query latency."""

    connected: bool
    latency_ms: float | None = None
    error: str | None = None


def _is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


def create_db_engine(settings: Settings) -> Engine:
    """Create a configured SQLAlchemy 2.0 Engine from environment-backed Settings."""
    url = settings.require_database_url()
    if _is_sqlite_url(url):
        kwargs: dict[str, Any] = {
            "echo": settings.db_echo,
            "connect_args": {"check_same_thread": False},
        }
        if url in ("sqlite://", "sqlite:///:memory:"):
            kwargs["poolclass"] = StaticPool
        engine = create_engine(url, **kwargs)

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fk(dbapi_conn: Any, _connection_record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    connect_args: dict[str, Any] = {}
    if url.startswith("postgresql"):
        connect_args["connect_timeout"] = settings.database_connect_timeout_seconds

    return create_engine(
        url,
        echo=settings.db_echo,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        connect_args=connect_args,
    )


def get_engine(settings: Settings | None = None) -> Engine:
    """Return a lazily initialized Engine, recreating it if the configured URL changed."""
    global _cached_url, _cached_engine, _cached_session_factory
    active_settings = settings if settings is not None else Settings()
    url = active_settings.require_database_url()

    with _engine_lock:
        if _cached_engine is None or _cached_url != url:
            if _cached_engine is not None:
                _cached_engine.dispose()
            _cached_engine = create_db_engine(active_settings)
            _cached_session_factory = sessionmaker(
                bind=_cached_engine,
                autoflush=False,
                autocommit=False,
                expire_on_commit=False,
            )
            _cached_url = url
        return _cached_engine


def get_session_factory(settings: Settings | None = None) -> sessionmaker[Session]:
    """Return the sessionmaker bound to the active lazy Engine."""
    get_engine(settings)
    with _engine_lock:
        if _cached_session_factory is None:  # pragma: no cover - defensive guard
            raise DatabaseError(message="Database session factory is not initialized.")
        return _cached_session_factory


def dispose_engine() -> None:
    """Dispose the cached SQLAlchemy Engine cleanly during application shutdown."""
    global _cached_url, _cached_engine, _cached_session_factory
    with _engine_lock:
        if _cached_engine is not None:
            _cached_engine.dispose()
        _cached_engine = None
        _cached_session_factory = None
        _cached_url = None


@contextmanager
def session_scope(
    settings: Settings | None = None,
    *,
    session_factory: sessionmaker[Session] | None = None,
) -> Iterator[Session]:
    """Provide a transactional database session with safe rollback and error translation."""
    factory = session_factory if session_factory is not None else get_session_factory(settings)
    session = factory()
    try:
        yield session
        session.commit()
    except (OperationalError, InterfaceError, DisconnectionError, SQLAlchemyTimeoutError) as exc:
        session.rollback()
        logger.warning(
            "Database connection failure during session execution.",
            extra={"error_type": type(exc).__name__},
        )
        raise DatabaseError(
            message="Database service is currently unavailable.",
            details={"reason": type(exc).__name__},
        ) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_health(
    settings: Settings | None = None,
    *,
    engine_override: Engine | None = None,
) -> DatabaseHealthStatus:
    """Execute a lightweight SELECT 1 probe and report connection status and latency."""
    active_settings = settings if settings is not None else Settings()
    if engine_override is None and active_settings.get_database_url() is None:
        return DatabaseHealthStatus(
            connected=False,
            latency_ms=None,
            error="Database credentials are not configured.",
        )

    started = time.perf_counter()
    try:
        target_engine = (
            engine_override if engine_override is not None else get_engine(active_settings)
        )
        with target_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return DatabaseHealthStatus(connected=True, latency_ms=elapsed_ms, error=None)
    except (SQLAlchemyError, DatabaseError, OSError) as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.warning(
            "Database health probe failed.",
            extra={"error_type": type(exc).__name__, "latency_ms": elapsed_ms},
        )
        return DatabaseHealthStatus(
            connected=False,
            latency_ms=elapsed_ms,
            error="Database connection unavailable.",
        )


def check_database_connection(settings: Settings | None = None) -> bool:
    """Return True when the configured database responds to a lightweight ping."""
    return check_database_health(settings=settings).connected
