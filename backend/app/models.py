import uuid
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def uuid_pk():
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Context(Base):
    __tablename__ = "contexts"
    __table_args__ = (
        UniqueConstraint("kind", "slug", name="uq_context_kind_slug"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(40), index=True)
    slug: Mapped[str] = mapped_column(String(120), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    position: Mapped[int] = mapped_column(Integer, default=0, index=True)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    item_links: Mapped[list["ItemContext"]] = relationship(
        back_populates="context", cascade="all, delete-orphan"
    )
    parent_relations: Mapped[list["ContextRelation"]] = relationship(
        foreign_keys="ContextRelation.child_id",
        back_populates="child",
        cascade="all, delete-orphan",
    )
    child_relations: Mapped[list["ContextRelation"]] = relationship(
        foreign_keys="ContextRelation.parent_id",
        back_populates="parent",
        cascade="all, delete-orphan",
    )


class ContextRelation(Base):
    __tablename__ = "context_relations"
    __table_args__ = (
        UniqueConstraint(
            "parent_id",
            "child_id",
            "relation_type",
            name="uq_context_relation",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    parent_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contexts.id", ondelete="CASCADE"), index=True
    )
    child_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contexts.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(40), default="contains", index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)

    parent: Mapped[Context] = relationship(
        foreign_keys=[parent_id], back_populates="child_relations"
    )
    child: Mapped[Context] = relationship(
        foreign_keys=[child_id], back_populates="parent_relations"
    )


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[uuid.UUID] = uuid_pk()
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    archived: Mapped[bool] = mapped_column(Boolean, default=False)


class Principal(Base):
    __tablename__ = "principals"
    __table_args__ = (
        UniqueConstraint("kind", "slug", name="uq_principal_kind_slug"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    kind: Mapped[str] = mapped_column(String(20), index=True)  # person | group
    slug: Mapped[str] = mapped_column(String(120), index=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    external_bindings: Mapped[list["PrincipalExternalBinding"]] = relationship(
        back_populates="principal", cascade="all, delete-orphan"
    )


class PrincipalExternalBinding(Base):
    __tablename__ = "principal_external_bindings"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "external_kind",
            "external_id",
            name="uq_principal_external_binding",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    principal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("principals.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80), index=True)
    external_kind: Mapped[str] = mapped_column(String(40), index=True)  # user | group
    external_id: Mapped[str] = mapped_column(String(300))
    username: Mapped[str | None] = mapped_column(String(200), nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)

    principal: Mapped[Principal] = relationship(back_populates="external_bindings")


class PrincipalRelation(Base):
    __tablename__ = "principal_relations"
    __table_args__ = (
        UniqueConstraint(
            "from_principal_id",
            "to_principal_id",
            "relation_type",
            name="uq_principal_relation",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    from_principal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("principals.id", ondelete="CASCADE"), index=True
    )
    to_principal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("principals.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(50), index=True)
    properties: Mapped[dict] = mapped_column(JSONB, default=dict)


class ContextPrincipalRelation(Base):
    __tablename__ = "context_principal_relations"
    __table_args__ = (
        UniqueConstraint(
            "context_id",
            "principal_id",
            "relation_type",
            name="uq_context_principal_relation",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    context_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contexts.id", ondelete="CASCADE"), index=True
    )
    principal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("principals.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(50), index=True)
    properties: Mapped[dict] = mapped_column(JSONB, default=dict)

    context: Mapped[Context] = relationship()
    principal: Mapped[Principal] = relationship()


class ItemContext(Base):
    __tablename__ = "item_contexts"
    __table_args__ = (
        UniqueConstraint("item_id", "context_id", name="uq_item_context"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    context_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("contexts.id", ondelete="CASCADE"), index=True
    )

    item: Mapped["Item"] = relationship(back_populates="context_links")
    context: Mapped[Context] = relationship(back_populates="item_links")


class ItemTag(Base):
    __tablename__ = "item_tags"

    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True
    )

    item: Mapped["Item"] = relationship(back_populates="tag_links")
    tag: Mapped[Tag] = relationship()


class ItemPrincipalRelation(Base):
    __tablename__ = "item_principal_relations"
    __table_args__ = (
        UniqueConstraint(
            "item_id",
            "principal_id",
            "relation_type",
            name="uq_item_principal_relation",
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    principal_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("principals.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[str] = mapped_column(String(50), index=True)
    properties: Mapped[dict] = mapped_column(JSONB, default=dict)

    item: Mapped["Item"] = relationship(back_populates="principal_relations")
    principal: Mapped[Principal] = relationship()


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[uuid.UUID] = uuid_pk()
    type: Mapped[str] = mapped_column(String(50), index=True)
    name: Mapped[str] = mapped_column(String(160))
    writable: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    objects: Mapped[list["SourceObject"]] = relationship(back_populates="source")


class SourceObject(Base):
    __tablename__ = "source_objects"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_source_external_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE")
    )
    external_id: Mapped[str] = mapped_column(String(300))
    external_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    external_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_state: Mapped[str] = mapped_column(String(30), default="active", index=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)

    source: Mapped[Source] = relationship(back_populates="objects")
    item: Mapped["Item | None"] = relationship(back_populates="source_object", uselist=False)


class Item(Base):
    __tablename__ = "items"

    id: Mapped[uuid.UUID] = uuid_pk()
    title: Mapped[str] = mapped_column(String(300), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    type: Mapped[str] = mapped_column(String(30), default="idea", index=True)
    state: Mapped[str] = mapped_column(String(30), default="open", index=True)
    due_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    review_after: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_object_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source_objects.id", ondelete="SET NULL"), nullable=True, unique=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    context_links: Mapped[list[ItemContext]] = relationship(
        back_populates="item", cascade="all, delete-orphan", lazy="selectin"
    )
    tag_links: Mapped[list[ItemTag]] = relationship(
        back_populates="item", cascade="all, delete-orphan", lazy="selectin"
    )
    principal_relations: Mapped[list[ItemPrincipalRelation]] = relationship(
        back_populates="item", cascade="all, delete-orphan", lazy="selectin"
    )
    source_object: Mapped[SourceObject | None] = relationship(
        back_populates="item", lazy="selectin"
    )
    events: Mapped[list["ItemEvent"]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="ItemEvent.created_at.desc()",
    )

    outgoing_relations: Mapped[list["ItemRelation"]] = relationship(
        foreign_keys="ItemRelation.from_item_id",
        back_populates="from_item",
        cascade="all, delete-orphan",
    )
    incoming_relations: Mapped[list["ItemRelation"]] = relationship(
        foreign_keys="ItemRelation.to_item_id",
        back_populates="to_item",
        cascade="all, delete-orphan",
    )


class ItemEvent(Base):
    __tablename__ = "item_events"

    id: Mapped[uuid.UUID] = uuid_pk()
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    data: Mapped[dict] = mapped_column(JSONB, default=dict)
    actor_principal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("principals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        index=True,
    )

    item: Mapped[Item] = relationship(back_populates="events")
    actor: Mapped[Principal | None] = relationship()


class ItemRelation(Base):
    __tablename__ = "item_relations"
    __table_args__ = (
        UniqueConstraint("from_item_id", "to_item_id", "type", name="uq_item_relation"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    from_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE")
    )
    to_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String(40), index=True)

    from_item: Mapped[Item] = relationship(
        foreign_keys=[from_item_id], back_populates="outgoing_relations"
    )
    to_item: Mapped[Item] = relationship(
        foreign_keys=[to_item_id], back_populates="incoming_relations"
    )


class SavedView(Base):
    __tablename__ = "saved_views"

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    filters: Mapped[dict] = mapped_column(JSONB, default=dict)
    position: Mapped[int] = mapped_column(Integer, default=0)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Sprint(Base):
    __tablename__ = "sprints"
    __table_args__ = (
        UniqueConstraint("date", name="uq_sprint_date"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    date: Mapped[date] = mapped_column(Date, index=True)
    state: Mapped[str] = mapped_column(String(30), default="open", index=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["SprintItem"]] = relationship(
        back_populates="sprint", cascade="all, delete-orphan"
    )


class SprintItem(Base):
    __tablename__ = "sprint_items"
    __table_args__ = (
        UniqueConstraint("sprint_id", "item_id", name="uq_sprint_item"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    sprint_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sprints.id", ondelete="CASCADE")
    )
    item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE")
    )
    position: Mapped[int] = mapped_column(default=0)
    kind: Mapped[str] = mapped_column(String(20), default="focus")
    review_outcome: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)

    sprint: Mapped[Sprint] = relationship(back_populates="items")
    item: Mapped[Item] = relationship()
