"""Repository for per-modality ModuleResult persistence."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ModuleResult
from app.repositories.base import BaseRepository
from app.utils.datetime import utc_now
from shared.contracts.enums import (
    ConfidenceLevel,
    ErrorCode,
    ModalityName,
    ModelRuntime,
    ModuleStatus,
)


class ModuleResultRepository(BaseRepository):
    """Data-access operations for module_results rows."""

    def __init__(self, db: Session) -> None:
        super().__init__(db=db)

    def upsert(
        self,
        *,
        analysis_id: UUID,
        module_name: ModalityName,
        status: ModuleStatus,
        result_payload: dict[str, Any],
        status_reason: str | None = None,
        risk_score: float | None = None,
        confidence: float | None = None,
        confidence_level: ConfidenceLevel | None = None,
        model_id: str | None = None,
        model_version: str | None = None,
        runtime: ModelRuntime | None = None,
        processing_ms: int | None = None,
        warnings: list[str] | None = None,
        error_code: ErrorCode | None = None,
        error_message: str | None = None,
    ) -> ModuleResult:
        """Insert or update the single ModuleResult row for (analysis_id, module_name)."""
        with self._db_op() as session:
            stmt = select(ModuleResult).where(
                ModuleResult.analysis_id == analysis_id,
                ModuleResult.module_name == module_name,
            )
            existing = session.scalar(stmt)
            if existing is None:
                record = ModuleResult(
                    analysis_id=analysis_id,
                    module_name=module_name,
                    status=status,
                    status_reason=status_reason,
                    risk_score=risk_score,
                    confidence=confidence,
                    confidence_level=confidence_level,
                    model_id=model_id,
                    model_version=model_version,
                    runtime=runtime,
                    processing_ms=processing_ms,
                    result_payload=result_payload,
                    warnings=warnings or [],
                    error_code=error_code,
                    error_message=error_message[:1000] if error_message else None,
                )
                session.add(record)
                session.flush()
                return record

            existing.status = status
            existing.status_reason = status_reason
            existing.risk_score = risk_score
            existing.confidence = confidence
            existing.confidence_level = confidence_level
            existing.model_id = model_id
            existing.model_version = model_version
            existing.runtime = runtime
            existing.processing_ms = processing_ms
            existing.result_payload = result_payload
            existing.warnings = warnings or []
            existing.error_code = error_code
            existing.error_message = error_message[:1000] if error_message else None
            existing.updated_at = utc_now()
            session.flush()
            return existing

    def get_by_analysis_and_module(
        self,
        analysis_id: UUID,
        module_name: ModalityName,
    ) -> ModuleResult | None:
        """Return a single ModuleResult by (analysis_id, module_name)."""
        with self._db_op() as session:
            stmt = select(ModuleResult).where(
                ModuleResult.analysis_id == analysis_id,
                ModuleResult.module_name == module_name,
            )
            return session.scalar(stmt)

    def list_by_analysis(self, analysis_id: UUID) -> list[ModuleResult]:
        """Return all ModuleResult rows belonging to an Analysis."""
        with self._db_op() as session:
            stmt = (
                select(ModuleResult)
                .where(ModuleResult.analysis_id == analysis_id)
                .order_by(ModuleResult.created_at.asc())
            )
            return list(session.scalars(stmt).all())
