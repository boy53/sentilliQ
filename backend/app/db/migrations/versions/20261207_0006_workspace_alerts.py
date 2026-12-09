"""Add organization watch rules and idempotent in-app alerts."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_0006"
down_revision = "20261207_0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    timestamp = sa.DateTime(timezone=True)
    op.create_table(
        "watch_rules",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("keywords", sa.String(200), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.UniqueConstraint("workspace_id", "name"),
    )
    op.create_index("ix_watch_rules_workspace_enabled", "watch_rules", ["workspace_id", "enabled"])
    op.create_table(
        "intelligence_alerts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("rule_id", sa.Uuid(), sa.ForeignKey("watch_rules.id"), nullable=False),
        sa.Column("event_id", sa.Uuid(), sa.ForeignKey("intelligence_events.id"), nullable=False),
        sa.Column("report_id", sa.Uuid(), sa.ForeignKey("ingested_reports.id"), nullable=False),
        sa.Column("matched_terms", sa.String(200), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("first_matched_at", timestamp, nullable=False),
        sa.Column("last_matched_at", timestamp, nullable=False),
        sa.Column("acknowledged_at", timestamp),
        sa.Column("acknowledged_by", sa.Uuid(), sa.ForeignKey("accounts.id")),
        sa.UniqueConstraint("rule_id", "event_id"),
    )
    op.create_index(
        "ix_intelligence_alerts_workspace_match",
        "intelligence_alerts",
        ["workspace_id", "last_matched_at"],
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Watch-rule downgrade requires an online data check.")
    if op.get_bind().scalar(sa.text("SELECT count(*) FROM watch_rules")):
        raise RuntimeError("Watch-rule downgrade would discard monitoring configuration or alerts.")
    op.drop_table("intelligence_alerts")
    op.drop_table("watch_rules")
