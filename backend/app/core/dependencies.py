"""Compatibility re-exports for backend dependency injection helpers."""

from app.dependencies import DbSessionDep, SettingsDep, get_db, get_settings

__all__ = [
    "DbSessionDep",
    "SettingsDep",
    "get_db",
    "get_settings",
]
