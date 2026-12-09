"""Analysis data scope established by the request authentication dependency."""

from contextvars import ContextVar
from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class AnalysisAccess:
    scope: str
    account_id: UUID | None = None
    workspace_id: UUID | None = None


analysis_access: ContextVar[AnalysisAccess | None] = ContextVar("analysis_access", default=None)
