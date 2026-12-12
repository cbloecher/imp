"""sprint review lifecycle

Revision ID: 0004_sprint_lifecycle
Revises: 0003_generic_context_principals
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_sprint_lifecycle"
down_revision: Union[str, None] = "0003_generic_context_principals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint("uq_sprint_date_state", "sprints", type_="unique")
    op.create_unique_constraint("uq_sprint_date", "sprints", ["date"])
    op.add_column(
        "sprints",
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "sprint_items",
        sa.Column("review_outcome", sa.String(length=20), nullable=True),
    )
    op.create_index(
        "ix_sprint_items_review_outcome",
        "sprint_items",
        ["review_outcome"],
    )


def downgrade() -> None:
    op.drop_index("ix_sprint_items_review_outcome", table_name="sprint_items")
    op.drop_column("sprint_items", "review_outcome")
    op.drop_column("sprints", "closed_at")
    op.drop_constraint("uq_sprint_date", "sprints", type_="unique")
    op.create_unique_constraint(
        "uq_sprint_date_state",
        "sprints",
        ["date", "state"],
    )
