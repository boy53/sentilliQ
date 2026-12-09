"""Persistent, organization-scoped sources, reports and event timelines."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models import Base, UTCDateTime


class InformationSource(Base):
    __tablename__ = "information_sources"
    __table_args__ = (
        UniqueConstraint("workspace_id", "url"),
        Index("ix_information_sources_due", "enabled", "next_poll_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2048))
    permission_note: Mapped[str] = mapped_column(String(500))
    enabled: Mapped[bool] = mapped_column(default=True)
    interval_seconds: Mapped[int]
    next_poll_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_success_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    failure_count: Mapped[int] = mapped_column(default=0)
    last_error: Mapped[str | None] = mapped_column(String(120))
    etag: Mapped[str | None] = mapped_column(String(255))
    last_modified: Mapped[str | None] = mapped_column(String(255))
    lease_token: Mapped[UUID | None]
    lease_expires_at: Mapped[datetime | None] = mapped_column(UTCDateTime())


class IngestionRun(Base):
    __tablename__ = "ingestion_runs"
    __table_args__ = (Index("ix_ingestion_runs_source_started", "source_id", "started_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True)
    source_id: Mapped[UUID] = mapped_column(ForeignKey("information_sources.id"))
    state: Mapped[str] = mapped_column(String(16))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime())
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    reports_added: Mapped[int] = mapped_column(default=0)
    reports_changed: Mapped[int] = mapped_column(default=0)
    failure_reason: Mapped[str | None] = mapped_column(String(120))


class IntelligenceEvent(Base):
    __tablename__ = "intelligence_events"
    __table_args__ = (
        Index("ix_intelligence_events_workspace_updated", "workspace_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    title: Mapped[str] = mapped_column(String(500))
    state: Mapped[str] = mapped_column(String(16), default="open")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime())
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime())
    event_time: Mapped[datetime] = mapped_column(UTCDateTime())


class IngestedReport(Base):
    __tablename__ = "ingested_reports"
    __table_args__ = (
        UniqueConstraint("source_id", "url_sha256"),
        Index("ix_ingested_reports_workspace_url", "workspace_id", "url_sha256"),
        Index("ix_ingested_reports_event", "event_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    source_id: Mapped[UUID] = mapped_column(ForeignKey("information_sources.id"))
    event_id: Mapped[UUID] = mapped_column(ForeignKey("intelligence_events.id"))
    url: Mapped[str] = mapped_column(String(2048))
    url_sha256: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str] = mapped_column(Text())
    content_sha256: Mapped[str] = mapped_column(String(64))
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_seen_at: Mapped[datetime] = mapped_column(UTCDateTime())


class EventTimelineEntry(Base):
    __tablename__ = "event_timeline_entries"
    __table_args__ = (Index("ix_event_timeline_entries_event_time", "event_id", "recorded_at"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    event_id: Mapped[UUID] = mapped_column(ForeignKey("intelligence_events.id"))
    report_id: Mapped[UUID] = mapped_column(ForeignKey("ingested_reports.id"))
    action: Mapped[str] = mapped_column(String(16))
    title: Mapped[str] = mapped_column(String(500))
    summary: Mapped[str] = mapped_column(Text())
    published_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    recorded_at: Mapped[datetime] = mapped_column(UTCDateTime())


class WatchRule(Base):
    __tablename__ = "watch_rules"
    __table_args__ = (
        UniqueConstraint("workspace_id", "name"),
        Index("ix_watch_rules_workspace_enabled", "workspace_id", "enabled"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    name: Mapped[str] = mapped_column(String(120))
    keywords: Mapped[str] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(16))
    enabled: Mapped[bool] = mapped_column(default=True)


class IntelligenceAlert(Base):
    __tablename__ = "intelligence_alerts"
    __table_args__ = (
        UniqueConstraint("rule_id", "event_id"),
        Index("ix_intelligence_alerts_workspace_match", "workspace_id", "last_matched_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    workspace_id: Mapped[UUID] = mapped_column(ForeignKey("workspaces.id"))
    rule_id: Mapped[UUID] = mapped_column(ForeignKey("watch_rules.id"))
    event_id: Mapped[UUID] = mapped_column(ForeignKey("intelligence_events.id"))
    report_id: Mapped[UUID] = mapped_column(ForeignKey("ingested_reports.id"))
    matched_terms: Mapped[str] = mapped_column(String(200))
    priority: Mapped[str] = mapped_column(String(16))
    first_matched_at: Mapped[datetime] = mapped_column(UTCDateTime())
    last_matched_at: Mapped[datetime] = mapped_column(UTCDateTime())
    acknowledged_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    acknowledged_by: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
