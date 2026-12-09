"""Repository for Analysis persistence, deduplication, and paginated history."""

import math
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.analysis_access import analysis_access
from app.db.audit import audit
from app.db.models import Analysis, ExtractedLocation
from app.repositories.base import BaseRepository
from app.schemas.history import AnalysisHistory, AnalysisHistoryItem, AnalysisHistoryQuery
from app.utils.datetime import utc_now
from shared.contracts.enums import (
    AnalysisStatus,
    ConfidenceLevel,
    ErrorCode,
    InputType,
    PipelineStage,
    RiskTier,
)


class AnalysisRepository(BaseRepository):
    """Data-access operations for the analyses table and related aggregates."""

    def __init__(self, db: Session) -> None:
        super().__init__(db=db)
        self._access = analysis_access.get()
        self._scope = self._access.scope if self._access else None

    def _by_id(self, analysis_id: UUID):
        return select(Analysis).where(
            Analysis.id == analysis_id, Analysis.access_scope == self._scope
        )

    def create(
        self,
        *,
        input_type: InputType,
        input_text: str | None = None,
        source_context: str | None = None,
        title_or_snippet: str | None = None,
        content_sha256: str | None = None,
        cached: bool = False,
        analysis_id: UUID | None = None,
    ) -> Analysis:
        """Insert a new queued Analysis record and flush to assign defaults."""
        with self._db_op() as session:
            kwargs: dict[str, Any] = {
                "input_type": input_type,
                "status": AnalysisStatus.QUEUED,
                "stage": PipelineStage.QUEUED,
                "progress_percent": 0,
                "input_text": input_text,
                "source_context": source_context,
                "title_or_snippet": title_or_snippet,
                "content_sha256": content_sha256,
                "cached": cached,
                "access_scope": self._scope,
            }
            if analysis_id is not None:
                kwargs["id"] = analysis_id
            record = Analysis(**kwargs)
            session.add(record)
            session.flush()
            return record

    def get_by_id(
        self,
        analysis_id: UUID,
        *,
        include_relations: bool = False,
    ) -> Analysis | None:
        """Fetch an Analysis by primary key, optionally eager-loading child rows."""
        with self._db_op() as session:
            stmt = self._by_id(analysis_id)
            if include_relations:
                stmt = stmt.options(
                    selectinload(Analysis.uploaded_file),
                    selectinload(Analysis.module_results),
                    selectinload(Analysis.extracted_locations),
                )
            return session.scalar(stmt)

    def find_cached_by_sha256(
        self,
        content_sha256: str,
        input_type: InputType,
    ) -> Analysis | None:
        """Return the most recent completed or partial analysis matching content SHA-256."""
        with self._db_op() as session:
            stmt = (
                select(Analysis)
                .where(
                    Analysis.content_sha256 == content_sha256,
                    Analysis.input_type == input_type,
                    Analysis.status.in_([AnalysisStatus.COMPLETED, AnalysisStatus.PARTIAL]),
                    Analysis.access_scope == self._scope,
                )
                .order_by(Analysis.created_at.desc())
                .limit(1)
            )
            return session.scalar(stmt)

    def update_stage(
        self,
        analysis_id: UUID,
        *,
        status: AnalysisStatus,
        stage: PipelineStage,
        progress_percent: int,
    ) -> Analysis | None:
        """Update execution lifecycle status, stage, and progress percentage."""
        with self._db_op() as session:
            record = session.scalar(self._by_id(analysis_id).with_for_update())
            if record is None or record.status == AnalysisStatus.FAILED:
                return record
            record.status = status
            record.stage = stage
            record.progress_percent = progress_percent
            record.updated_at = utc_now()
            session.flush()
            return record

    def mark_completed(
        self,
        analysis_id: UUID,
        *,
        status: AnalysisStatus = AnalysisStatus.COMPLETED,
        overall_risk_score: float | None,
        risk_tier: RiskTier | None,
        confidence: float | None,
        confidence_level: ConfidenceLevel | None,
        fusion_payload: dict[str, Any] | None,
        report_payload: dict[str, Any] | None,
        processing_ms: int | None,
        completed_at: datetime | None = None,
    ) -> Analysis | None:
        """Persist final aggregated results and transition an Analysis to terminal completion."""
        with self._db_op() as session:
            record = session.scalar(self._by_id(analysis_id).with_for_update())
            if record is None or record.status == AnalysisStatus.FAILED:
                return record
            now = utc_now()
            resolved_completed = max(completed_at or now, record.created_at)
            record.status = status
            record.stage = PipelineStage.COMPLETED
            record.progress_percent = 100
            record.overall_risk_score = overall_risk_score
            record.risk_tier = risk_tier
            record.confidence = confidence
            record.confidence_level = confidence_level
            record.fusion_payload = fusion_payload
            record.report_payload = report_payload
            record.processing_ms = processing_ms
            record.completed_at = resolved_completed
            record.updated_at = max(now, record.created_at)
            record.error_code = None
            record.error_message = None
            record.error_payload = None
            session.flush()
            return record

    def mark_failed(
        self,
        analysis_id: UUID,
        *,
        error_code: ErrorCode,
        error_message: str,
        error_payload: dict[str, Any] | None = None,
        processing_ms: int | None = None,
    ) -> Analysis | None:
        """Transition an Analysis to failed with structured error metadata."""
        with self._db_op() as session:
            record = session.scalar(self._by_id(analysis_id).with_for_update())
            if record is None:
                return None
            now = utc_now()
            record.status = AnalysisStatus.FAILED
            record.stage = PipelineStage.FAILED
            record.error_code = error_code
            record.error_message = error_message[:1000]
            record.error_payload = error_payload
            record.processing_ms = processing_ms
            record.completed_at = max(now, record.created_at)
            record.updated_at = max(now, record.created_at)
            session.flush()
            return record

    def list_history(
        self,
        query: AnalysisHistoryQuery,
    ) -> tuple[list[tuple[Analysis, int]], int]:
        """Return paginated (Analysis, location_count) tuples and total matching row count."""
        conditions = [Analysis.access_scope == self._scope]
        if query.input_type is not None:
            conditions.append(Analysis.input_type == query.input_type)
        if query.status is not None:
            conditions.append(Analysis.status == query.status)
        if query.risk_tier is not None:
            conditions.append(Analysis.risk_tier == query.risk_tier)
        if query.search:
            pattern = f"%{query.search.strip()}%"
            conditions.append(
                or_(
                    Analysis.title_or_snippet.ilike(pattern),
                    Analysis.input_text.ilike(pattern),
                    Analysis.source_context.ilike(pattern),
                )
            )

        with self._db_op() as session:
            count_stmt = select(func.count(Analysis.id)).where(*conditions)
            total = int(session.scalar(count_stmt) or 0)

            offset = (query.page - 1) * query.page_size
            rows_stmt = (
                select(Analysis, func.count(ExtractedLocation.id).label("location_count"))
                .outerjoin(ExtractedLocation, ExtractedLocation.analysis_id == Analysis.id)
                .where(*conditions)
                .group_by(Analysis.id)
                .order_by(Analysis.created_at.desc())
                .offset(offset)
                .limit(query.page_size)
            )
            rows = session.execute(rows_stmt).all()
            return [(row[0], int(row[1])) for row in rows], total

    def get_history_page(self, query: AnalysisHistoryQuery) -> AnalysisHistory:
        """Query and format a paginated AnalysisHistory contract response."""
        rows, total = self.list_history(query)
        items = [
            AnalysisHistoryItem(
                analysis_id=analysis.id,
                input_type=analysis.input_type,
                status=analysis.status,
                risk_tier=analysis.risk_tier,
                overall_risk_score=analysis.overall_risk_score,
                confidence=analysis.confidence,
                title_or_snippet=analysis.title_or_snippet,
                location_count=location_count,
                created_at=analysis.created_at,
                completed_at=analysis.completed_at,
            )
            for analysis, location_count in rows
        ]
        total_pages = 0 if total == 0 else math.ceil(total / query.page_size)
        return AnalysisHistory(
            items=items,
            total=total,
            page=query.page,
            page_size=query.page_size,
            total_pages=total_pages,
            has_next=query.page < total_pages,
        )

    def delete_by_id(self, analysis_id: UUID) -> bool:
        """Delete an Analysis and cascade-remove dependent child rows."""
        with self._db_op() as session:
            record = session.scalar(self._by_id(analysis_id).with_for_update())
            if record is None:
                return False
            if self._access:
                audit(
                    session,
                    "analysis.deleted",
                    actor_id=self._access.account_id,
                    workspace_id=self._access.workspace_id,
                    target_id=analysis_id,
                )
            session.delete(record)
            session.flush()
            return True
