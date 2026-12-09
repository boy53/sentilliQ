"""Persist authorized feed sources, ingestion leases, reports and event timelines."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_0005"
down_revision = "20261207_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    timestamp = sa.DateTime(timezone=True)
    op.create_table(
        "information_sources",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("permission_note", sa.String(500), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("interval_seconds", sa.Integer(), nullable=False),
        sa.Column("next_poll_at", timestamp, nullable=False),
        sa.Column("last_success_at", timestamp),
        sa.Column("failure_count", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(120)),
        sa.Column("etag", sa.String(255)),
        sa.Column("last_modified", sa.String(255)),
        sa.Column("lease_token", sa.Uuid()),
        sa.Column("lease_expires_at", timestamp),
        sa.UniqueConstraint("workspace_id", "url"),
    )
    op.create_index(
        "ix_information_sources_due", "information_sources", ["enabled", "next_poll_at"]
    )
    op.create_table(
        "ingestion_runs",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), sa.ForeignKey("information_sources.id"), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("started_at", timestamp, nullable=False),
        sa.Column("completed_at", timestamp),
        sa.Column("reports_added", sa.Integer(), nullable=False),
        sa.Column("reports_changed", sa.Integer(), nullable=False),
        sa.Column("failure_reason", sa.String(120)),
    )
    op.create_index(
        "ix_ingestion_runs_source_started", "ingestion_runs", ["source_id", "started_at"]
    )
    op.create_table(
        "intelligence_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("state", sa.String(16), nullable=False),
        sa.Column("created_at", timestamp, nullable=False),
        sa.Column("updated_at", timestamp, nullable=False),
        sa.Column("event_time", timestamp, nullable=False),
    )
    op.create_index(
        "ix_intelligence_events_workspace_updated",
        "intelligence_events",
        ["workspace_id", "updated_at"],
    )
    op.create_table(
        "ingested_reports",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("source_id", sa.Uuid(), sa.ForeignKey("information_sources.id"), nullable=False),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("intelligence_events.id"), nullable=False),
        sa.Column("url", sa.String(2048), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("url_sha256", sa.String(64), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("content_sha256", sa.String(64), nullable=False),
        sa.Column("published_at", timestamp),
        sa.Column("first_seen_at", timestamp, nullable=False),
        sa.Column("last_seen_at", timestamp, nullable=False),
        sa.UniqueConstraint("source_id", "url_sha256"),
    )
    op.create_index(
        "ix_ingested_reports_workspace_url", "ingested_reports", ["workspace_id", "url_sha256"]
    )
    op.create_index("ix_ingested_reports_event", "ingested_reports", ["event_id"])
    op.create_table(
        "event_timeline_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("intelligence_events.id"), nullable=False),
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("ingested_reports.id"), nullable=False),
        sa.Column("action", sa.String(16), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("published_at", timestamp),
        sa.Column("recorded_at", timestamp, nullable=False),
    )
    op.create_index(
        "ix_event_timeline_entries_event_time",
        "event_timeline_entries",
        ["event_id", "recorded_at"],
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Event storage downgrade requires an online data check.")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM information_sources")):
        raise RuntimeError("Event storage downgrade would discard configured sources or history.")
    for name in (
        "event_timeline_entries",
        "ingested_reports",
        "intelligence_events",
        "ingestion_runs",
        "information_sources",
    ):
        op.drop_table(name)
