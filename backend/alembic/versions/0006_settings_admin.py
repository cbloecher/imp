"""context settings administration

Revision ID: 0006_settings_admin
Revises: 0005_saved_views
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_settings_admin"
down_revision: Union[str, None] = "0005_saved_views"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "contexts",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_contexts_position", "contexts", ["position"])


def downgrade() -> None:
    op.drop_index("ix_contexts_position", table_name="contexts")
    op.drop_column("contexts", "position")
