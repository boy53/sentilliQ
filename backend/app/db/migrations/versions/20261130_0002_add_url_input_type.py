"""Add 'url' value to InputType check constraint on analyses table.

Revision ID: 20261130_0002
Revises: 20261127_0001
Create Date: 2026-11-30 18:00:00+00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "20261130_0002"
down_revision: str | Sequence[str] | None = "20261127_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_ENUM = sa.Enum(
    "text",
    "image",
    "meme",
    "screenshot",
    "video",
    name="inputtype",
    native_enum=False,
    create_constraint=True,
    length=32,
)
_NEW_ENUM = sa.Enum(
    "text",
    "image",
    "meme",
    "screenshot",
    "video",
    "url",
    name="inputtype",
    native_enum=False,
    create_constraint=True,
    length=32,
)


def upgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        op.drop_constraint(op.f("ck_analyses_inputtype"), "analyses", type_="check")
        op.create_check_constraint(
            op.f("ck_analyses_inputtype"),
            "analyses",
            "input_type IN ('text', 'image', 'meme', 'screenshot', 'video', 'url')",
        )
        return

    with op.batch_alter_table("analyses", recreate="always") as batch_op:
        batch_op.alter_column(
            "input_type",
            existing_type=_OLD_ENUM,
            type_=_NEW_ENUM,
            existing_nullable=False,
        )


def downgrade() -> None:
    dialect = op.get_context().dialect.name
    if dialect == "postgresql":
        op.drop_constraint(op.f("ck_analyses_inputtype"), "analyses", type_="check")
        op.create_check_constraint(
            op.f("ck_analyses_inputtype"),
            "analyses",
            "input_type IN ('text', 'image', 'meme', 'screenshot', 'video')",
        )
        return

    with op.batch_alter_table("analyses", recreate="always") as batch_op:
        batch_op.alter_column(
            "input_type",
            existing_type=_NEW_ENUM,
            type_=_OLD_ENUM,
            existing_nullable=False,
        )
