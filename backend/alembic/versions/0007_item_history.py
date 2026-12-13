"""item event history

Revision ID: 0007_item_history
Revises: 0006_settings_admin
Create Date: 2026-12-13
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_item_history"
down_revision: Union[str, None] = "0006_settings_admin"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "item_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=60), nullable=False),
        sa.Column(
            "data",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "actor_principal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("principals.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_item_events_item_id", "item_events", ["item_id"])
    op.create_index("ix_item_events_event_type", "item_events", ["event_type"])
    op.create_index(
        "ix_item_events_actor_principal_id",
        "item_events",
        ["actor_principal_id"],
    )
    op.create_index("ix_item_events_created_at", "item_events", ["created_at"])


def downgrade() -> None:
    op.drop_table("item_events")
