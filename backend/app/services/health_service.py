"""Health, liveness, readiness, and database connectivity service."""

from app.core.config import Settings
from app.db.session import DatabaseHealthStatus
from app.repositories.base import HealthRepositoryProtocol
from app.schemas.health import (
    DatabaseHealthResponse,
    HealthResponse,
    LivenessResponse,
    ReadinessChecks,
    ReadinessResponse,
)
from app.utils.datetime import utc_now


class HealthService:
    """Application service assembling health, liveness, readiness, and DB probes."""

    def __init__(
        self,
        settings: Settings,
        health_repository: HealthRepositoryProtocol,
    ) -> None:
        self.settings = settings
        self.health_repository = health_repository

    def _probe_db_health(self) -> DatabaseHealthStatus:
        probe_fn = getattr(self.health_repository, "check_database_health", None)
        if callable(probe_fn):
            result = probe_fn()
            if isinstance(result, DatabaseHealthStatus):
                return result
        connected = self.health_repository.check_database()
        return DatabaseHealthStatus(
            connected=connected,
            latency_ms=None,
            error=None if connected else "Database connection unavailable.",
        )

    def get_health(self) -> HealthResponse:
        """Return service health metadata without touching external dependencies."""
        return HealthResponse(
            status="ok",
            service=self.settings.app_name,
            version=self.settings.app_version,
            environment=self.settings.app_env,
            timestamp=utc_now(),
        )

    def get_liveness(self) -> LivenessResponse:
        """Return immediate process liveness without external I/O."""
        return LivenessResponse(
            status="alive",
            service=self.settings.app_name,
            version=self.settings.app_version,
            timestamp=utc_now(),
        )

    def get_database_health(self) -> DatabaseHealthResponse:
        """Probe PostgreSQL connectivity and report status and latency."""
        db_status = self._probe_db_health()
        return DatabaseHealthResponse(
            status="connected" if db_status.connected else "unavailable",
            latency_ms=db_status.latency_ms,
            detail=db_status.error,
            timestamp=utc_now(),
        )

    def get_readiness(self) -> ReadinessResponse:
        """Probe PostgreSQL and model registry status to report readiness."""
        db_status = self._probe_db_health()
        registry = self.health_repository.check_model_registry()
        overall = "ready" if (db_status.connected and registry.status == "loaded") else "degraded"
        return ReadinessResponse(
            status=overall,
            checks=ReadinessChecks(
                database="connected" if db_status.connected else "unavailable",
                database_latency_ms=db_status.latency_ms,
                model_registry=registry.status,
            ),
            models_registered=registry.models_registered,
            registered_roles=list(registry.registered_roles),
            timestamp=utc_now(),
        )
