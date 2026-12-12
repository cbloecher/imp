"""persistent context graph

Revision ID: 0002_context_graph
Revises: 0001_initial
Create Date: 2026-12-12
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_context_graph"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)

    op.create_table(
        "organisation_functions",
        sa.Column("organisation_id", uuid, sa.ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("function_id", uuid, sa.ForeignKey("work_functions.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "function_topics",
        sa.Column("function_id", uuid, sa.ForeignKey("work_functions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("topic_id", uuid, sa.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    )

    # Preserve the structure implicit in existing items.
    op.execute(
        """
        INSERT INTO organisation_functions (organisation_id, function_id)
        SELECT DISTINCT io.organisation_id, ifn.function_id
        FROM item_organisations io
        JOIN item_functions ifn ON ifn.item_id = io.item_id
        ON CONFLICT DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO function_topics (function_id, topic_id)
        SELECT DISTINCT ifn.function_id, it.topic_id
        FROM item_functions ifn
        JOIN item_topics it ON it.item_id = ifn.item_id
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_table("function_topics")
    op.drop_table("organisation_functions")
