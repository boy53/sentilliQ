"""Repository probing infrastructure dependencies for readiness and DB health checks."""

import yaml

from app.core.config import Settings
from app.db.session import DatabaseHealthStatus, check_database_health
from app.repositories.base import BaseRepository, ModelRegistryProbeResult


class HealthRepository(BaseRepository):
    """Probes PostgreSQL connectivity and model_artifacts/registry.yaml status."""

    def __init__(self, settings: Settings) -> None:
        super().__init__(db=None)
        self.settings = settings

    def check_database(self) -> bool:
        """Return True when the configured database responds to a lightweight ping."""
        return self.check_database_health().connected

    def check_database_health(self) -> DatabaseHealthStatus:
        """Return database connectivity and latency status without raising."""
        return check_database_health(settings=self.settings)

    def check_model_registry(self) -> ModelRegistryProbeResult:
        """Read and validate registry.yaml structure without loading model weights."""
        registry_path = self.settings.resolve_repo_path(self.settings.model_registry_path)
        if not registry_path.is_file():
            return ModelRegistryProbeResult(status="missing", models_registered=0)
        try:
            data = yaml.safe_load(registry_path.read_text(encoding="utf-8"))
        except Exception:
            return ModelRegistryProbeResult(status="missing", models_registered=0)

        if not isinstance(data, dict):
            return ModelRegistryProbeResult(status="missing", models_registered=0)

        models = data.get("models")
        if isinstance(models, dict):
            roles = tuple(sorted(str(k) for k in models.keys()))
            models_count = len(roles)
        else:
            roles = ()
            models_count = 0
        return ModelRegistryProbeResult(
            status="loaded",
            models_registered=models_count,
            registered_roles=roles,
        )
