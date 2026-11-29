"""Thin HTTP endpoints for health, liveness, readiness, and database probes."""

from fastapi import APIRouter

from app.dependencies import HealthServiceDep
from app.schemas.health import (
    DatabaseHealthResponse,
    HealthResponse,
    LivenessResponse,
    ReadinessResponse,
)

router = APIRouter()


@router.get("/health", response_model=HealthResponse, summary="Service health summary")
def health_check(health_service: HealthServiceDep) -> HealthResponse:
    """Return service health metadata without touching external dependencies."""
    return health_service.get_health()


@router.get("/health/live", response_model=LivenessResponse, summary="Process liveness probe")
def liveness_check(health_service: HealthServiceDep) -> LivenessResponse:
    """Return immediate process liveness without external I/O."""
    return health_service.get_liveness()


@router.get("/health/ready", response_model=ReadinessResponse, summary="Dependency readiness probe")
def readiness_check(health_service: HealthServiceDep) -> ReadinessResponse:
    """Report connectivity to PostgreSQL and availability of model_artifacts/registry.yaml."""
    return health_service.get_readiness()


@router.get("/health/db", response_model=DatabaseHealthResponse, summary="Database health probe")
def database_health_check(health_service: HealthServiceDep) -> DatabaseHealthResponse:
    """Report PostgreSQL connectivity status and ping latency without raising on outage."""
    return health_service.get_database_health()
