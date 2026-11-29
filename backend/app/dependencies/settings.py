"""Settings and request correlation dependency providers."""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings
from app.core.exceptions import resolve_request_id_from_request


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()


def get_request_id_dep(request: Request) -> str:
    """Return the correlation request ID for the active HTTP request."""
    return resolve_request_id_from_request(request)


SettingsDep = Annotated[Settings, Depends(get_settings)]
RequestIDDep = Annotated[str, Depends(get_request_id_dep)]
