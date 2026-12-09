"""Add workspace identities, revocable sessions and per-analysis access scopes."""

import sqlalchemy as sa
from alembic import op

revision = "20261207_0004"
down_revision = "20261207_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(254), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(128), nullable=False),
    )
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
    )
    op.create_table(
        "workspace_memberships",
        sa.Column("workspace_id", sa.Uuid(), sa.ForeignKey("workspaces.id"), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), primary_key=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.CheckConstraint("role IN ('owner', 'admin', 'analyst', 'viewer')", name="role_allowed"),
    )
    op.create_index("ix_workspace_memberships_account_id", "workspace_memberships", ["account_id"])
    op.create_table(
        "login_sessions",
        sa.Column("token_hash", sa.String(64), primary_key=True),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_login_sessions_account_id", "login_sessions", ["account_id"])
    op.create_table(
        "access_audit",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("workspace_id", sa.Uuid()),
        sa.Column("actor_id", sa.Uuid()),
        sa.Column("target_id", sa.Uuid()),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("request_id", sa.String(128)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_access_audit_workspace_created", "access_audit", ["workspace_id", "created_at"]
    )
    op.add_column("analyses", sa.Column("access_scope", sa.String(80), nullable=True))
    op.create_index(
        "ix_analyses_access_scope_created_at", "analyses", ["access_scope", "created_at"]
    )


def downgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Workspace access downgrade requires an online ownership check.")
    connection = op.get_bind()
    has_access_data = connection.scalar(
        sa.text(
            "SELECT count(*) FROM ("
            "SELECT 1 FROM accounts UNION ALL SELECT 1 FROM workspaces "
            "UNION ALL SELECT 1 FROM access_audit "
            "UNION ALL SELECT 1 FROM analyses WHERE access_scope IS NOT NULL"
            ") AS access_data"
        )
    )
    if has_access_data:
        raise RuntimeError("Workspace access migration cannot be downgraded with owned data.")
    op.drop_index("ix_analyses_access_scope_created_at", table_name="analyses")
    op.drop_column("analyses", "access_scope")
    op.drop_table("access_audit")
    op.drop_table("login_sessions")
    op.drop_table("workspace_memberships")
    op.drop_table("workspaces")
    op.drop_table("accounts")
