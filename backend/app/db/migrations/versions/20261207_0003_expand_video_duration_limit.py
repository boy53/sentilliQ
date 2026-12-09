"""Expand uploaded_file_metadata duration_seconds check constraint from 60s to 300s.

Revision ID: 20261207_0003
Revises: 20261130_0002
Create Date: 2026-12-07 01:00:00+00:00

"""

from collections.abc import Sequence

from alembic import op
from app.db.models import NAMING_CONVENTION

# revision identifiers, used by Alembic.
revision: str = "20261207_0003"
down_revision: str | Sequence[str] | None = "20261130_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CONSTRAINT_RAW_NAME = "duration_seconds_bounds"
_CONSTRAINT_FULL_NAME = "ck_uploaded_file_metadata_duration_seconds_bounds"
_OLD_EXPR = "duration_seconds IS NULL OR (duration_seconds > 0.0 AND duration_seconds <= 60)"
_NEW_EXPR = "duration_seconds IS NULL OR (duration_seconds > 0.0 AND duration_seconds <= 300)"


def upgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        constraint_name = op.f(_CONSTRAINT_FULL_NAME)
        op.drop_constraint(constraint_name, "uploaded_file_metadata", type_="check")
        op.create_check_constraint(
            constraint_name,
            "uploaded_file_metadata",
            _NEW_EXPR,
        )
        return

    with op.batch_alter_table(
        "uploaded_file_metadata",
        recreate="always",
        naming_convention=NAMING_CONVENTION,
    ) as batch_op:
        batch_op.drop_constraint(_CONSTRAINT_RAW_NAME, type_="check")
        batch_op.create_check_constraint(_CONSTRAINT_RAW_NAME, _NEW_EXPR)


def downgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        constraint_name = op.f(_CONSTRAINT_FULL_NAME)
        op.drop_constraint(constraint_name, "uploaded_file_metadata", type_="check")
        op.create_check_constraint(
            constraint_name,
            "uploaded_file_metadata",
            _OLD_EXPR,
        )
        return

    with op.batch_alter_table(
        "uploaded_file_metadata",
        recreate="always",
        naming_convention=NAMING_CONVENTION,
    ) as batch_op:
        batch_op.drop_constraint(_CONSTRAINT_RAW_NAME, type_="check")
        batch_op.create_check_constraint(_CONSTRAINT_RAW_NAME, _OLD_EXPR)
