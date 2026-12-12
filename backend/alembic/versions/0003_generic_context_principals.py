"""generic contexts and principals

Revision ID: 0003_generic_context_principals
Revises: 0002_context_graph
Create Date: 2026-12-12

No compatibility migration is required: IMP is still pre-production.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_generic_context_principals"
down_revision: Union[str, None] = "0002_context_graph"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)
    jsonb = postgresql.JSONB()

    # Pre-production cut: old context tables are replaced, not migrated.
    op.drop_table("organisation_functions")
    op.drop_table("function_topics")
    op.drop_table("item_organisations")
    op.drop_table("item_functions")
    op.drop_table("item_topics")
    op.drop_table("organisations")
    op.drop_table("work_functions")
    op.drop_table("topics")

    op.drop_column("items", "delegated_to")
    op.drop_column("items", "waiting_for")

    op.create_table(
        "contexts",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("kind", sa.String(length=40), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("kind", "slug", name="uq_context_kind_slug"),
    )
    op.create_index("ix_contexts_kind", "contexts", ["kind"])
    op.create_index("ix_contexts_slug", "contexts", ["slug"])
    op.create_index("ix_contexts_is_fallback", "contexts", ["is_fallback"])
    op.create_index("ix_contexts_archived", "contexts", ["archived"])

    op.create_table(
        "context_relations",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("parent_id", uuid, sa.ForeignKey("contexts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("child_id", uuid, sa.ForeignKey("contexts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=40), nullable=False, server_default="contains"),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("parent_id", "child_id", "relation_type", name="uq_context_relation"),
    )
    op.create_index("ix_context_relations_parent_id", "context_relations", ["parent_id"])
    op.create_index("ix_context_relations_child_id", "context_relations", ["child_id"])
    op.create_index("ix_context_relations_relation_type", "context_relations", ["relation_type"])

    op.create_table(
        "item_contexts",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("context_id", uuid, sa.ForeignKey("contexts.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("item_id", "context_id", name="uq_item_context"),
    )
    op.create_index("ix_item_contexts_item_id", "item_contexts", ["item_id"])
    op.create_index("ix_item_contexts_context_id", "item_contexts", ["context_id"])

    op.create_table(
        "principals",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("kind", "slug", name="uq_principal_kind_slug"),
    )
    op.create_index("ix_principals_kind", "principals", ["kind"])
    op.create_index("ix_principals_slug", "principals", ["slug"])
    op.create_index("ix_principals_archived", "principals", ["archived"])

    op.create_table(
        "principal_external_bindings",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("external_kind", sa.String(length=40), nullable=False),
        sa.Column("external_id", sa.String(length=300), nullable=False),
        sa.Column("username", sa.String(length=200)),
        sa.Column("display_name", sa.String(length=200)),
        sa.UniqueConstraint("provider", "external_kind", "external_id", name="uq_principal_external_binding"),
    )
    op.create_index("ix_principal_external_bindings_principal_id", "principal_external_bindings", ["principal_id"])

    op.create_table(
        "principal_relations",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("from_principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("to_principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=50), nullable=False),
        sa.Column("properties", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("from_principal_id", "to_principal_id", "relation_type", name="uq_principal_relation"),
    )
    op.create_index("ix_principal_relations_from_principal_id", "principal_relations", ["from_principal_id"])
    op.create_index("ix_principal_relations_to_principal_id", "principal_relations", ["to_principal_id"])
    op.create_index("ix_principal_relations_relation_type", "principal_relations", ["relation_type"])

    op.create_table(
        "context_principal_relations",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("context_id", uuid, sa.ForeignKey("contexts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=50), nullable=False),
        sa.Column("properties", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("context_id", "principal_id", "relation_type", name="uq_context_principal_relation"),
    )
    op.create_index("ix_context_principal_relations_context_id", "context_principal_relations", ["context_id"])
    op.create_index("ix_context_principal_relations_principal_id", "context_principal_relations", ["principal_id"])
    op.create_index("ix_context_principal_relations_relation_type", "context_principal_relations", ["relation_type"])

    op.create_table(
        "item_principal_relations",
        sa.Column("id", uuid, primary_key=True),
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=50), nullable=False),
        sa.Column("properties", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("item_id", "principal_id", "relation_type", name="uq_item_principal_relation"),
    )
    op.create_index("ix_item_principal_relations_item_id", "item_principal_relations", ["item_id"])
    op.create_index("ix_item_principal_relations_principal_id", "item_principal_relations", ["principal_id"])
    op.create_index("ix_item_principal_relations_relation_type", "item_principal_relations", ["relation_type"])


def downgrade() -> None:
    raise RuntimeError("Pre-production context/principal refactor is intentionally not downgradable")
