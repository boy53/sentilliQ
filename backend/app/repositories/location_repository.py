"""Repository for normalized ExtractedLocation spatial rows."""

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import ExtractedLocation
from app.repositories.base import BaseRepository
from shared.contracts.enums import LocationProvenance
from shared.contracts.geolocation import ResolvedLocation


class ExtractedLocationRepository(BaseRepository):
    """Data-access operations for extracted_locations geospatial records."""

    def __init__(self, db: Session) -> None:
        super().__init__(db=db)

    def add_many(
        self,
        analysis_id: UUID,
        locations: Sequence[ResolvedLocation],
    ) -> list[ExtractedLocation]:
        """Persist a sequence of ResolvedLocation contracts for an Analysis."""
        if not locations:
            return []
        with self._db_op() as session:
            records = [
                ExtractedLocation(
                    analysis_id=analysis_id,
                    surface_form=loc.surface_form,
                    resolved_name=loc.resolved_name,
                    entity_type=loc.entity_type,
                    provenance=loc.provenance,
                    latitude=loc.latitude,
                    longitude=loc.longitude,
                    country_code=loc.country_code,
                    admin_level=loc.admin_level,
                    provider=loc.provider,
                    confidence=loc.confidence,
                    context_snippet=loc.context_snippet,
                    ambiguity_note=loc.ambiguity_note,
                )
                for loc in locations
            ]
            session.add_all(records)
            session.flush()
            return records

    def replace_for_analysis(
        self,
        analysis_id: UUID,
        locations: Sequence[ResolvedLocation],
    ) -> list[ExtractedLocation]:
        """Atomically replace all ExtractedLocation rows for an Analysis."""
        with self._db_op() as session:
            session.execute(
                delete(ExtractedLocation).where(ExtractedLocation.analysis_id == analysis_id)
            )
            session.flush()
        return self.add_many(analysis_id, locations)

    def list_by_analysis(self, analysis_id: UUID) -> list[ExtractedLocation]:
        """Return all ExtractedLocation rows associated with an Analysis."""
        with self._db_op() as session:
            stmt = (
                select(ExtractedLocation)
                .where(ExtractedLocation.analysis_id == analysis_id)
                .order_by(ExtractedLocation.created_at.asc())
            )
            return list(session.scalars(stmt).all())

    def list_in_bounding_box(
        self,
        *,
        min_lat: float,
        max_lat: float,
        min_lon: float,
        max_lon: float,
        provenance: LocationProvenance | None = None,
        limit: int = 200,
    ) -> list[ExtractedLocation]:
        """Query persisted locations within WGS-84 bounding box coordinates."""
        conditions = [
            ExtractedLocation.latitude >= min_lat,
            ExtractedLocation.latitude <= max_lat,
            ExtractedLocation.longitude >= min_lon,
            ExtractedLocation.longitude <= max_lon,
        ]
        if provenance is not None:
            conditions.append(ExtractedLocation.provenance == provenance)

        with self._db_op() as session:
            stmt = (
                select(ExtractedLocation)
                .where(*conditions)
                .order_by(ExtractedLocation.created_at.desc())
                .limit(limit)
            )
            return list(session.scalars(stmt).all())
