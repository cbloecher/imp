import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


ItemType = Literal["idea", "action", "commitment", "process", "waiting", "reference"]
ItemState = Literal["open", "active", "done", "cancelled", "archived"]
ContextKind = Literal["organisation", "function", "topic"]
PrincipalKind = Literal["person", "group"]


class ContextOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    slug: str
    name: str
    description: str = ""
    position: int = 0
    is_fallback: bool = False
    archived: bool = False


class ContextCreate(BaseModel):
    kind: ContextKind
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    is_fallback: bool = False


class ContextUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = None
    position: int | None = None
    archived: bool | None = None


class ContextOrder(BaseModel):
    context_ids: list[uuid.UUID] = Field(min_length=1)


class ContextRelationCreate(BaseModel):
    parent_id: uuid.UUID
    child_id: uuid.UUID
    relation_type: str = Field(default="contains", min_length=1, max_length=40)
    position: int = 0


class ContextRelationUpdate(BaseModel):
    position: int


class ContextRelationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    parent_id: uuid.UUID
    child_id: uuid.UUID
    relation_type: str
    position: int


class TagOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    name: str


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class TagUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class PrincipalExternalBindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    external_kind: str
    external_id: str
    username: str | None = None
    display_name: str | None = None


class PrincipalExternalBindingCreate(BaseModel):
    provider: str = Field(min_length=1, max_length=80)
    external_kind: Literal["user", "group"]
    external_id: str = Field(min_length=1, max_length=300)
    username: str | None = Field(default=None, max_length=200)
    display_name: str | None = Field(default=None, max_length=200)


class PrincipalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    slug: str
    name: str
    description: str = ""
    archived: bool = False
    external_bindings: list[PrincipalExternalBindingOut] = Field(default_factory=list)


class PrincipalCreate(BaseModel):
    kind: PrincipalKind
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class PrincipalUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    archived: bool | None = None


class PrincipalRefOut(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    archived: bool = False


class EffectiveContextRoleOut(BaseModel):
    context_id: uuid.UUID
    context_name: str
    context_kind: str
    relation_type: str
    inherited: bool
    via_principal_id: uuid.UUID
    via_principal_name: str


class EffectivePrincipalOut(BaseModel):
    principal: PrincipalRefOut
    ancestor_groups: list[PrincipalRefOut] = Field(default_factory=list)
    descendant_members: list[PrincipalRefOut] = Field(default_factory=list)
    context_roles: list[EffectiveContextRoleOut] = Field(default_factory=list)


class PrincipalEdgeCreate(BaseModel):
    principal_id: uuid.UUID
    relation_type: str = Field(min_length=1, max_length=50)
    properties: dict[str, Any] = Field(default_factory=dict)


class PrincipalRelationCreate(BaseModel):
    to_principal_id: uuid.UUID
    relation_type: str = Field(min_length=1, max_length=50)
    properties: dict[str, Any] = Field(default_factory=dict)


class PrincipalRelationOut(BaseModel):
    id: uuid.UUID
    from_principal_id: uuid.UUID
    to_principal_id: uuid.UUID
    relation_type: str
    properties: dict[str, Any]


class ContextPrincipalCreate(BaseModel):
    principal_id: uuid.UUID
    relation_type: str = Field(min_length=1, max_length=50)
    properties: dict[str, Any] = Field(default_factory=dict)


class ContextPrincipalRelationOut(BaseModel):
    id: uuid.UUID
    context_id: uuid.UUID
    principal_id: uuid.UUID
    relation_type: str
    properties: dict[str, Any]
    principal: PrincipalOut


class ItemPrincipalRelationOut(BaseModel):
    id: uuid.UUID
    relation_type: str
    properties: dict[str, Any]
    principal: PrincipalOut


class ItemBase(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    description: str = ""
    type: ItemType = "idea"
    state: ItemState = "open"
    due_at: date | None = None
    review_after: date | None = None


class ItemCreate(ItemBase):
    context_ids: list[uuid.UUID] = Field(default_factory=list)
    tag_ids: list[uuid.UUID] = Field(default_factory=list)


class ItemUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = None
    type: ItemType | None = None
    state: ItemState | None = None
    due_at: date | None = None
    review_after: date | None = None
    context_ids: list[uuid.UUID] | None = None
    tag_ids: list[uuid.UUID] | None = None


class SourceInfo(BaseModel):
    source_type: str
    source_name: str
    external_id: str
    external_url: str | None = None
    source_state: str


class ItemOut(ItemBase):
    id: uuid.UUID
    contexts: list[ContextOut]
    tags: list[TagOut]
    principal_relations: list[ItemPrincipalRelationOut] = Field(default_factory=list)
    source: SourceInfo | None = None
    in_current_sprint: bool = False
    sprint_kind: str | None = None
    created_at: datetime
    updated_at: datetime


class ItemEventOut(BaseModel):
    id: uuid.UUID
    item_id: uuid.UUID
    event_type: str
    data: dict[str, Any]
    actor_principal_id: uuid.UUID | None = None
    actor_name: str | None = None
    created_at: datetime


class SprintToggle(BaseModel):
    included: bool
    kind: Literal["focus", "optional"] = "focus"


class SprintOrder(BaseModel):
    item_ids: list[uuid.UUID]


class SprintCarryOver(BaseModel):
    item_ids: list[uuid.UUID] | None = None


class SprintReviewCandidate(BaseModel):
    item_id: uuid.UUID
    title: str
    type: str
    state: str
    kind: str
    position: int
    source_sprint_date: date


class SprintReviewOut(BaseModel):
    previous_date: date | None = None
    previous_state: str | None = None
    candidates: list[SprintReviewCandidate] = Field(default_factory=list)


class SprintSummaryOut(BaseModel):
    id: uuid.UUID
    date: date
    state: str
    closed_at: datetime | None = None
    total_items: int
    focus_items: int
    optional_items: int
    done_items: int
    open_items: int
    carried_items: int
    pool_items: int


class BulkPrincipalMutation(BaseModel):
    principal_id: uuid.UUID
    relation_type: str = Field(min_length=1, max_length=50)
    operation: Literal["add", "remove"] = "add"


class BulkSprintMutation(BaseModel):
    included: bool
    kind: Literal["focus", "optional"] = "focus"


class BulkItemUpdate(BaseModel):
    item_ids: list[uuid.UUID] = Field(min_length=1)
    add_context_ids: list[uuid.UUID] = Field(default_factory=list)
    remove_context_ids: list[uuid.UUID] = Field(default_factory=list)
    add_tag_ids: list[uuid.UUID] = Field(default_factory=list)
    remove_tag_ids: list[uuid.UUID] = Field(default_factory=list)
    principal_mutations: list[BulkPrincipalMutation] = Field(default_factory=list)
    type: ItemType | None = None
    state: ItemState | None = None
    sprint: BulkSprintMutation | None = None


class BundleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    item_ids: list[uuid.UUID] = Field(min_length=2)


class ChildCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    type: Literal["action", "process"] = "action"


ItemRelationType = Literal[
    "part_of",
    "depends_on",
    "blocks",
    "related",
    "follows",
    "derived_from",
]


class ItemRelationCreate(BaseModel):
    target_item_id: uuid.UUID
    relation_type: ItemRelationType
    direction: Literal["outgoing", "incoming"] = "outgoing"


class RelationItemOut(BaseModel):
    relation_id: uuid.UUID
    relation_type: str
    direction: Literal["incoming", "outgoing"]
    item_id: uuid.UUID
    title: str
    type: str
    state: str


class ItemRelationsOut(BaseModel):
    incoming: list[RelationItemOut] = Field(default_factory=list)
    outgoing: list[RelationItemOut] = Field(default_factory=list)


class FacetOptionOut(BaseModel):
    key: str
    label: str
    count: int
    kind: str | None = None


class FacetsOut(BaseModel):
    total: int
    contexts: list[FacetOptionOut] = Field(default_factory=list)
    principals: list[FacetOptionOut] = Field(default_factory=list)
    tags: list[FacetOptionOut] = Field(default_factory=list)
    states: list[FacetOptionOut] = Field(default_factory=list)
    types: list[FacetOptionOut] = Field(default_factory=list)


class SavedViewCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    filters: dict[str, Any] = Field(default_factory=dict)


class SavedViewUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    filters: dict[str, Any] | None = None
    position: int | None = None
    archived: bool | None = None


class SavedViewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    filters: dict[str, Any]
    position: int
    archived: bool
    created_at: datetime
    updated_at: datetime


class TreeNode(BaseModel):
    id: str
    text: str
    kind: str
    count: int
    filters: dict[str, str | bool] = Field(default_factory=dict)
    children: list["TreeNode"] = Field(default_factory=list)
