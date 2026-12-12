"""generic contexts and principals

Revision ID: 0003_generic_context_principals
Revises: 0002_context_graph
Create Date: 2026-12-12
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
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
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
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("context_id", uuid, sa.ForeignKey("contexts.id", ondelete="CASCADE"), nullable=False),
        sa.UniqueConstraint("item_id", "context_id", name="uq_item_context"),
    )
    op.create_index("ix_item_contexts_item_id", "item_contexts", ["item_id"])
    op.create_index("ix_item_contexts_context_id", "item_contexts", ["context_id"])

    op.create_table(
        "principals",
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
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
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("external_kind", sa.String(length=40), nullable=False),
        sa.Column("external_id", sa.String(length=300), nullable=False),
        sa.Column("username", sa.String(length=200)),
        sa.Column("display_name", sa.String(length=200)),
        sa.UniqueConstraint("provider", "external_kind", "external_id", name="uq_principal_external_binding"),
    )
    op.create_index("ix_principal_external_bindings_principal_id", "principal_external_bindings", ["principal_id"])
    op.create_index("ix_principal_external_bindings_provider", "principal_external_bindings", ["provider"])
    op.create_index("ix_principal_external_bindings_external_kind", "principal_external_bindings", ["external_kind"])

    op.create_table(
        "principal_relations",
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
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
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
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
        sa.Column("id", uuid, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), nullable=False),
        sa.Column("principal_id", uuid, sa.ForeignKey("principals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=50), nullable=False),
        sa.Column("properties", jsonb, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.UniqueConstraint("item_id", "principal_id", "relation_type", name="uq_item_principal_relation"),
    )
    op.create_index("ix_item_principal_relations_item_id", "item_principal_relations", ["item_id"])
    op.create_index("ix_item_principal_relations_principal_id", "item_principal_relations", ["principal_id"])
    op.create_index("ix_item_principal_relations_relation_type", "item_principal_relations", ["relation_type"])

    # Preserve IDs so existing semantic references remain stable.
    op.execute(
        """
        INSERT INTO contexts (id, kind, slug, name, description, is_fallback, archived)
        SELECT id, 'organisation', slug, name, '', slug = 'sonstige', archived
        FROM organisations
        UNION ALL
        SELECT id, 'function', slug, name, '', slug = 'sonstige', archived
        FROM work_functions
        UNION ALL
        SELECT id, 'topic', slug, name, '', slug = 'sonstige', archived
        FROM topics
        """
    )

    op.execute(
        """
        INSERT INTO context_relations (parent_id, child_id, relation_type, position)
        SELECT organisation_id, function_id, 'contains', 0
        FROM organisation_functions
        UNION ALL
        SELECT function_id, topic_id, 'contains', 0
        FROM function_topics
        """
    )

    op.execute(
        """
        INSERT INTO item_contexts (item_id, context_id)
        SELECT item_id, organisation_id FROM item_organisations
        UNION
        SELECT item_id, function_id FROM item_functions
        UNION
        SELECT item_id, topic_id FROM item_topics
        """
    )

    # Convert legacy free-text delegation/waiting fields to local person principals.
    op.execute(
        """
        INSERT INTO principals (kind, slug, name, description, archived)
        SELECT DISTINCT
            'person',
            'legacy-' || md5(lower(btrim(name))),
            btrim(name),
            'Migrated from legacy item text field',
            false
        FROM (
            SELECT delegated_to AS name FROM items
            WHERE delegated_to IS NOT NULL AND btrim(delegated_to) <> ''
            UNION
            SELECT waiting_for AS name FROM items
            WHERE waiting_for IS NOT NULL AND btrim(waiting_for) <> ''
        ) names
        ON CONFLICT (kind, slug) DO NOTHING
        """
    )

    op.execute(
        """
        INSERT INTO item_principal_relations (item_id, principal_id, relation_type, properties)
        SELECT i.id, p.id, 'delegated_to', '{}'::jsonb
        FROM items i
        JOIN principals p
          ON p.kind = 'person'
         AND p.slug = 'legacy-' || md5(lower(btrim(i.delegated_to)))
        WHERE i.delegated_to IS NOT NULL AND btrim(i.delegated_to) <> ''
        ON CONFLICT DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO item_principal_relations (item_id, principal_id, relation_type, properties)
        SELECT i.id, p.id, 'waiting_for', '{}'::jsonb
        FROM items i
        JOIN principals p
          ON p.kind = 'person'
         AND p.slug = 'legacy-' || md5(lower(btrim(i.waiting_for)))
        WHERE i.waiting_for IS NOT NULL AND btrim(i.waiting_for) <> ''
        ON CONFLICT DO NOTHING
        """
    )

    op.drop_column("items", "delegated_to")
    op.drop_column("items", "waiting_for")

    op.drop_table("organisation_functions")
    op.drop_table("function_topics")
    op.drop_table("item_organisations")
    op.drop_table("item_functions")
    op.drop_table("item_topics")
    op.drop_table("organisations")
    op.drop_table("work_functions")
    op.drop_table("topics")


def downgrade() -> None:
    uuid = postgresql.UUID(as_uuid=True)

    for table in ["organisations", "work_functions", "topics"]:
        op.create_table(
            table,
            sa.Column("id", uuid, primary_key=True),
            sa.Column("slug", sa.String(length=120), nullable=False),
            sa.Column("name", sa.String(length=160), nullable=False),
            sa.Column("archived", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.UniqueConstraint("slug"),
        )

    op.create_table(
        "item_organisations",
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("organisation_id", uuid, sa.ForeignKey("organisations.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "item_functions",
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("function_id", uuid, sa.ForeignKey("work_functions.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table(
        "item_topics",
        sa.Column("item_id", uuid, sa.ForeignKey("items.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("topic_id", uuid, sa.ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True),
    )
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

    op.execute("INSERT INTO organisations SELECT id, slug, name, archived FROM contexts WHERE kind = 'organisation'")
    op.execute("INSERT INTO work_functions SELECT id, slug, name, archived FROM contexts WHERE kind = 'function'")
    op.execute("INSERT INTO topics SELECT id, slug, name, archived FROM contexts WHERE kind = 'topic'")
    op.execute(
        """
        INSERT INTO item_organisations
        SELECT ic.item_id, ic.context_id
        FROM item_contexts ic JOIN contexts c ON c.id = ic.context_id
        WHERE c.kind = 'organisation'
        """
    )
    op.execute(
        """
        INSERT INTO item_functions
        SELECT ic.item_id, ic.context_id
        FROM item_contexts ic JOIN contexts c ON c.id = ic.context_id
        WHERE c.kind = 'function'
        """
    )
    op.execute(
        """
        INSERT INTO item_topics
        SELECT ic.item_id, ic.context_id
        FROM item_contexts ic JOIN contexts c ON c.id = ic.context_id
        WHERE c.kind = 'topic'
        """
    )
    op.execute(
        """
        INSERT INTO organisation_functions
        SELECT cr.parent_id, cr.child_id
        FROM context_relations cr
        JOIN contexts p ON p.id = cr.parent_id AND p.kind = 'organisation'
        JOIN contexts c ON c.id = cr.child_id AND c.kind = 'function'
        WHERE cr.relation_type = 'contains'
        """
    )
    op.execute(
        """
        INSERT INTO function_topics
        SELECT cr.parent_id, cr.child_id
        FROM context_relations cr
        JOIN contexts p ON p.id = cr.parent_id AND p.kind = 'function'
        JOIN contexts c ON c.id = cr.child_id AND c.kind = 'topic'
        WHERE cr.relation_type = 'contains'
        """
    )

    op.add_column("items", sa.Column("delegated_to", sa.String(length=200)))
    op.add_column("items", sa.Column("waiting_for", sa.String(length=300)))
    op.execute(
        """
        UPDATE items i
        SET delegated_to = p.name
        FROM item_principal_relations r
        JOIN principals p ON p.id = r.principal_id
        WHERE r.item_id = i.id AND r.relation_type = 'delegated_to'
        """
    )
    op.execute(
        """
        UPDATE items i
        SET waiting_for = p.name
        FROM item_principal_relations r
        JOIN principals p ON p.id = r.principal_id
        WHERE r.item_id = i.id AND r.relation_type = 'waiting_for'
        """
    )

    for table in [
        "item_principal_relations",
        "context_principal_relations",
        "principal_relations",
        "principal_external_bindings",
        "principals",
        "item_contexts",
        "context_relations",
        "contexts",
    ]:
        op.drop_table(table)
