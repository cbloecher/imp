import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session, selectinload
from slugify import slugify
from zoneinfo import ZoneInfo

from . import models
from .config import settings


CONTEXT_KIND_BY_LOOKUP = {
    "organisations": "organisation",
    "functions": "function",
    "topics": "topic",
}


def local_today() -> date:
    return datetime.now(ZoneInfo(settings.imp_timezone)).date()


def item_query():
    return select(models.Item).options(
        selectinload(models.Item.context_links).selectinload(models.ItemContext.context),
        selectinload(models.Item.tag_links).selectinload(models.ItemTag.tag),
        selectinload(models.Item.principal_relations)
        .selectinload(models.ItemPrincipalRelation.principal)
        .selectinload(models.Principal.external_bindings),
        selectinload(models.Item.source_object).selectinload(models.SourceObject.source),
        selectinload(models.Item.incoming_relations).selectinload(models.ItemRelation.from_item),
        selectinload(models.Item.outgoing_relations).selectinload(models.ItemRelation.to_item),
    )


def parse_uuid_csv(value: str | None) -> list[uuid.UUID]:
    if not value:
        return []
    result: list[uuid.UUID] = []
    for raw in value.split(","):
        raw = raw.strip()
        if raw:
            result.append(uuid.UUID(raw))
    return list(dict.fromkeys(result))


def parse_str_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return list(dict.fromkeys(part.strip() for part in value.split(",") if part.strip()))


INHERITED_CONTEXT_ROLES = {"member", "viewer"}


def principal_membership_maps(
    db: Session,
) -> tuple[
    dict[uuid.UUID, set[uuid.UUID]],
    dict[uuid.UUID, set[uuid.UUID]],
]:
    active_ids = set(
        db.scalars(
            select(models.Principal.id).where(
                models.Principal.archived.is_(False)
            )
        ).all()
    )
    outbound: dict[uuid.UUID, set[uuid.UUID]] = {}
    inbound: dict[uuid.UUID, set[uuid.UUID]] = {}
    rows = db.execute(
        select(
            models.PrincipalRelation.from_principal_id,
            models.PrincipalRelation.to_principal_id,
        ).where(models.PrincipalRelation.relation_type == "member_of")
    ).all()
    for member_id, group_id in rows:
        if member_id not in active_ids or group_id not in active_ids:
            continue
        outbound.setdefault(member_id, set()).add(group_id)
        inbound.setdefault(group_id, set()).add(member_id)
    return outbound, inbound


def _reachable_principals(
    start_id: uuid.UUID,
    adjacency: dict[uuid.UUID, set[uuid.UUID]],
) -> set[uuid.UUID]:
    found: set[uuid.UUID] = set()
    stack = list(adjacency.get(start_id, set()))
    while stack:
        current = stack.pop()
        if current in found:
            continue
        found.add(current)
        stack.extend(adjacency.get(current, set()))
    return found


def ancestor_group_ids(
    principal_id: uuid.UUID,
    outbound: dict[uuid.UUID, set[uuid.UUID]],
) -> set[uuid.UUID]:
    return _reachable_principals(principal_id, outbound)


def descendant_member_ids(
    group_id: uuid.UUID,
    inbound: dict[uuid.UUID, set[uuid.UUID]],
) -> set[uuid.UUID]:
    return _reachable_principals(group_id, inbound)


def effective_principal_scope(
    db: Session,
    principal_id: uuid.UUID,
    membership_maps: tuple[
        dict[uuid.UUID, set[uuid.UUID]],
        dict[uuid.UUID, set[uuid.UUID]],
    ] | None = None,
) -> set[uuid.UUID]:
    principal = db.get(models.Principal, principal_id)
    if principal is None or principal.archived:
        return {principal_id}

    outbound, inbound = membership_maps or principal_membership_maps(db)
    if principal.kind == "person":
        return {principal.id, *ancestor_group_ids(principal.id, outbound)}
    if principal.kind == "group":
        return {principal.id, *descendant_member_ids(principal.id, inbound)}
    return {principal.id}


def effective_context_roles(
    db: Session,
    principal_id: uuid.UUID,
) -> list[dict]:
    principal = db.get(models.Principal, principal_id)
    if principal is None:
        raise ValueError("Principal not found")

    outbound, _ = principal_membership_maps(db)
    ancestor_ids = ancestor_group_ids(principal.id, outbound)
    source_ids = {principal.id, *ancestor_ids}

    rows = list(
        db.scalars(
            select(models.ContextPrincipalRelation)
            .where(
                models.ContextPrincipalRelation.principal_id.in_(source_ids)
            )
            .options(
                selectinload(models.ContextPrincipalRelation.context),
                selectinload(models.ContextPrincipalRelation.principal),
            )
        ).all()
    )

    result = []
    for row in rows:
        inherited = row.principal_id != principal.id
        if inherited and row.relation_type not in INHERITED_CONTEXT_ROLES:
            continue
        if row.context.archived or row.principal.archived:
            continue
        result.append(
            {
                "context_id": row.context.id,
                "context_name": row.context.name,
                "context_kind": row.context.kind,
                "relation_type": row.relation_type,
                "inherited": inherited,
                "via_principal_id": row.principal.id,
                "via_principal_name": row.principal.name,
            }
        )
    result.sort(
        key=lambda entry: (
            entry["context_kind"],
            entry["context_name"].lower(),
            entry["relation_type"],
            entry["inherited"],
        )
    )
    return result


def apply_item_filters(
    stmt,
    *,
    context_path_ids: list[uuid.UUID] | None = None,
    tag_id: uuid.UUID | None = None,
    principal_id: uuid.UUID | None = None,
    principal_relation_type: str | None = None,
    state: str | None = None,
    inbox: bool = False,
    has_review: bool = False,
    has_principal: bool = False,
    q: str | None = None,
    context_ids: list[uuid.UUID] | None = None,
    principal_scopes: list[set[uuid.UUID]] | None = None,
    tag_ids: list[uuid.UUID] | None = None,
    states: list[str] | None = None,
    types: list[str] | None = None,
):
    for context_id in context_path_ids or []:
        stmt = stmt.where(
            models.Item.context_links.any(
                models.ItemContext.context_id == context_id
            )
        )

    for context_id in context_ids or []:
        stmt = stmt.where(
            models.Item.context_links.any(
                models.ItemContext.context_id == context_id
            )
        )

    if tag_id:
        stmt = stmt.where(
            models.Item.tag_links.any(models.ItemTag.tag_id == tag_id)
        )
    for selected_tag_id in tag_ids or []:
        stmt = stmt.where(
            models.Item.tag_links.any(models.ItemTag.tag_id == selected_tag_id)
        )

    if principal_id:
        stmt = stmt.where(
            models.Item.principal_relations.any(
                models.ItemPrincipalRelation.principal_id == principal_id
            )
        )
    for principal_scope in principal_scopes or []:
        stmt = stmt.where(
            models.Item.principal_relations.any(
                models.ItemPrincipalRelation.principal_id.in_(principal_scope)
            )
        )

    if principal_relation_type:
        stmt = stmt.where(
            models.Item.principal_relations.any(
                models.ItemPrincipalRelation.relation_type
                == principal_relation_type
            )
        )

    if state:
        stmt = stmt.where(models.Item.state == state)
    if states:
        stmt = stmt.where(models.Item.state.in_(states))
    if types:
        stmt = stmt.where(models.Item.type.in_(types))

    if inbox:
        stmt = stmt.where(~models.Item.context_links.any())
    if has_review:
        stmt = stmt.where(models.Item.review_after.is_not(None))
    if has_principal:
        stmt = stmt.where(models.Item.principal_relations.any())

    if q and q.strip():
        document = func.to_tsvector(
            literal_column("'simple'"),
            func.coalesce(models.Item.title, "")
            + " "
            + func.coalesce(models.Item.description, ""),
        )
        query = func.websearch_to_tsquery(
            literal_column("'simple'"),
            q.strip(),
        )
        stmt = stmt.where(document.op("@@")(query))

    return stmt


def filtered_items(
    db: Session,
    *,
    context_path_ids: list[uuid.UUID] | None = None,
    tag_id: uuid.UUID | None = None,
    principal_id: uuid.UUID | None = None,
    principal_relation_type: str | None = None,
    state: str | None = None,
    inbox: bool = False,
    has_review: bool = False,
    has_principal: bool = False,
    operational: bool = False,
    operational_view: str | None = None,
    sprint: bool = False,
    sprint_date: date | None = None,
    q: str | None = None,
    context_ids: list[uuid.UUID] | None = None,
    principal_ids: list[uuid.UUID] | None = None,
    tag_ids: list[uuid.UUID] | None = None,
    states: list[str] | None = None,
    types: list[str] | None = None,
) -> list[models.Item]:
    membership_maps = (
        principal_membership_maps(db)
        if principal_ids
        else None
    )
    principal_scopes = [
        effective_principal_scope(db, principal_id, membership_maps)
        for principal_id in (principal_ids or [])
    ]

    stmt = apply_item_filters(
        item_query().order_by(models.Item.updated_at.desc()),
        context_path_ids=context_path_ids,
        tag_id=tag_id,
        principal_id=principal_id,
        principal_relation_type=principal_relation_type,
        state=state,
        inbox=inbox,
        has_review=has_review,
        has_principal=has_principal,
        q=q,
        context_ids=context_ids,
        principal_scopes=principal_scopes,
        tag_ids=tag_ids,
        states=states,
        types=types,
    )
    items = list(db.scalars(stmt).unique().all())

    if operational_view:
        items = filter_operational_items(items, operational_view)
        if operational_view in {"today", "overdue", "upcoming"}:
            items.sort(key=lambda item: (item.due_at or date.max, item.title.lower()))
        elif operational_view == "review_due":
            items.sort(
                key=lambda item: (
                    item.review_after or date.max,
                    item.title.lower(),
                )
            )
    elif operational:
        items = filter_any_operational_items(items)

    if sprint:
        memberships = sprint_membership_map(
            db,
            [item.id for item in items],
            sprint_date,
        )
        positions = sprint_position_map(
            db,
            [item.id for item in items],
            sprint_date,
        )
        items = [item for item in items if item.id in memberships]
        items.sort(
            key=lambda item: (
                0 if memberships.get(item.id) == "focus" else 1,
                positions.get(item.id, 999999),
                item.title.lower(),
            )
        )

    return items


def facet_snapshot(
    db: Session,
    *,
    contexts: list[models.Context],
    principals: list[models.Principal],
    tags: list[models.Tag],
    filter_kwargs: dict,
) -> dict:
    fully_filtered = filtered_items(db, **filter_kwargs)

    state_kwargs = dict(filter_kwargs)
    state_kwargs["states"] = []
    state_kwargs["state"] = None
    state_items = filtered_items(db, **state_kwargs)

    type_kwargs = dict(filter_kwargs)
    type_kwargs["types"] = []
    type_items = filtered_items(db, **type_kwargs)

    context_counts = {context.id: 0 for context in contexts}
    principal_counts = {principal.id: 0 for principal in principals}
    tag_counts = {tag.id: 0 for tag in tags}

    item_principal_ids = {
        item.id: {relation.principal_id for relation in item.principal_relations}
        for item in fully_filtered
    }
    membership_maps = principal_membership_maps(db)

    for item in fully_filtered:
        for link in item.context_links:
            if link.context_id in context_counts:
                context_counts[link.context_id] += 1
        for link in item.tag_links:
            if link.tag_id in tag_counts:
                tag_counts[link.tag_id] += 1

    for principal in principals:
        scope = effective_principal_scope(db, principal.id, membership_maps)
        principal_counts[principal.id] = sum(
            1
            for item in fully_filtered
            if item_principal_ids[item.id] & scope
        )

    state_counts: dict[str, int] = {}
    for item in state_items:
        state_counts[item.state] = state_counts.get(item.state, 0) + 1

    type_counts: dict[str, int] = {}
    for item in type_items:
        type_counts[item.type] = type_counts.get(item.type, 0) + 1

    return {
        "total": len(fully_filtered),
        "contexts": [
            {
                "key": str(context.id),
                "label": context.name,
                "kind": context.kind,
                "count": context_counts[context.id],
            }
            for context in contexts
        ],
        "principals": [
            {
                "key": str(principal.id),
                "label": principal.name,
                "kind": principal.kind,
                "count": principal_counts[principal.id],
            }
            for principal in principals
        ],
        "tags": [
            {
                "key": str(tag.id),
                "label": tag.name,
                "count": tag_counts[tag.id],
            }
            for tag in tags
        ],
        "states": [
            {
                "key": value,
                "label": value,
                "count": state_counts.get(value, 0),
            }
            for value in ["open", "active", "done", "cancelled", "archived"]
        ],
        "types": [
            {
                "key": value,
                "label": value,
                "count": type_counts.get(value, 0),
            }
            for value in [
                "idea",
                "action",
                "commitment",
                "process",
                "waiting",
                "reference",
            ]
        ],
    }


def _event_json_value(value):
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _event_json_value(entry) for key, entry in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_event_json_value(entry) for entry in value]
    return value


def record_item_event(
    db: Session,
    item_id: uuid.UUID,
    event_type: str,
    data: dict | None = None,
    actor_principal_id: uuid.UUID | None = None,
) -> models.ItemEvent:
    event = models.ItemEvent(
        item_id=item_id,
        event_type=event_type,
        data=_event_json_value(data or {}),
        actor_principal_id=actor_principal_id,
    )
    db.add(event)
    return event


def _context_event_map(item: models.Item) -> dict[uuid.UUID, dict]:
    return {
        context.id: {
            "id": str(context.id),
            "name": context.name,
            "kind": context.kind,
        }
        for context in item_contexts(item)
    }


def _tag_event_map(item: models.Item) -> dict[uuid.UUID, dict]:
    return {
        tag.id: {
            "id": str(tag.id),
            "name": tag.name,
        }
        for tag in item_tags(item)
    }


def item_change_snapshot(item: models.Item) -> dict:
    return {
        "fields": {
            "title": item.title,
            "description": item.description,
            "type": item.type,
            "state": item.state,
            "due_at": item.due_at,
            "review_after": item.review_after,
        },
        "contexts": _context_event_map(item),
        "tags": _tag_event_map(item),
    }


def record_item_changes(
    db: Session,
    item: models.Item,
    before: dict,
) -> None:
    after = item_change_snapshot(item)

    changes = {}
    for field, old_value in before["fields"].items():
        new_value = after["fields"][field]
        if old_value != new_value:
            changes[field] = {
                "from": _event_json_value(old_value),
                "to": _event_json_value(new_value),
            }
    if changes:
        record_item_event(
            db,
            item.id,
            "item.updated",
            {"changes": changes},
        )

    before_contexts = before["contexts"]
    after_contexts = after["contexts"]
    added_context_ids = set(after_contexts) - set(before_contexts)
    removed_context_ids = set(before_contexts) - set(after_contexts)
    if added_context_ids or removed_context_ids:
        record_item_event(
            db,
            item.id,
            "contexts.changed",
            {
                "added": [after_contexts[value] for value in added_context_ids],
                "removed": [before_contexts[value] for value in removed_context_ids],
            },
        )

    before_tags = before["tags"]
    after_tags = after["tags"]
    added_tag_ids = set(after_tags) - set(before_tags)
    removed_tag_ids = set(before_tags) - set(after_tags)
    if added_tag_ids or removed_tag_ids:
        record_item_event(
            db,
            item.id,
            "tags.changed",
            {
                "added": [after_tags[value] for value in added_tag_ids],
                "removed": [before_tags[value] for value in removed_tag_ids],
            },
        )


def record_principal_item_event(
    db: Session,
    item_id: uuid.UUID,
    principal: models.Principal,
    relation_type: str,
    operation: str,
) -> None:
    record_item_event(
        db,
        item_id,
        f"principal.{operation}",
        {
            "principal": {
                "id": str(principal.id),
                "name": principal.name,
                "kind": principal.kind,
            },
            "relation_type": relation_type,
        },
    )


def record_relation_event(
    db: Session,
    *,
    item_id: uuid.UUID,
    relation_type: str,
    direction: str,
    other_item: models.Item,
    operation: str,
) -> None:
    record_item_event(
        db,
        item_id,
        f"relation.{operation}",
        {
            "relation_type": relation_type,
            "direction": direction,
            "other_item": {
                "id": str(other_item.id),
                "title": other_item.title,
                "type": other_item.type,
            },
        },
    )


def unique_context_slug(db: Session, kind: str, name: str) -> str:
    base = slugify(name) or "context"
    candidate = base
    suffix = 2
    while db.scalar(
        select(models.Context.id).where(
            models.Context.kind == kind,
            models.Context.slug == candidate,
        )
    ):
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def unique_principal_slug(db: Session, kind: str, name: str) -> str:
    base = slugify(name) or kind
    candidate = base
    suffix = 2
    while db.scalar(
        select(models.Principal.id).where(
            models.Principal.kind == kind,
            models.Principal.slug == candidate,
        )
    ):
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def unique_tag_slug(db: Session, name: str) -> str:
    base = slugify(name) or "tag"
    candidate = base
    suffix = 2
    while db.scalar(select(models.Tag.id).where(models.Tag.slug == candidate)):
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def get_contexts(db: Session, ids: list[uuid.UUID]) -> list[models.Context]:
    if not ids:
        return []
    rows = list(
        db.scalars(
            select(models.Context).where(
                models.Context.id.in_(ids),
                models.Context.archived.is_(False),
            )
        ).all()
    )
    if len(rows) != len(set(ids)):
        raise ValueError("Unknown context id")
    return rows


def get_principals(
    db: Session,
    ids: list[uuid.UUID],
) -> list[models.Principal]:
    if not ids:
        return []
    rows = list(
        db.scalars(
            select(models.Principal).where(
                models.Principal.id.in_(ids),
                models.Principal.archived.is_(False),
            )
        ).all()
    )
    if len(rows) != len(set(ids)):
        raise ValueError("Unknown principal id")
    return rows


def get_tags(db: Session, ids: list[uuid.UUID]) -> list[models.Tag]:
    if not ids:
        return []
    rows = list(
        db.scalars(
            select(models.Tag).where(
                models.Tag.id.in_(ids),
                models.Tag.archived.is_(False),
            )
        ).all()
    )
    if len(rows) != len(set(ids)):
        raise ValueError("Unknown tag id")
    return rows


def get_lookup_contexts(
    db: Session,
    kind: str,
    ids: list[uuid.UUID],
) -> list[models.Context]:
    rows = get_contexts(db, ids)
    if any(row.kind != kind for row in rows):
        raise ValueError(f"Context is not of kind {kind}")
    return rows


def item_contexts(item: models.Item) -> list[models.Context]:
    return [link.context for link in item.context_links]


def item_tags(item: models.Item) -> list[models.Tag]:
    return [link.tag for link in item.tag_links]


def set_item_contexts(item: models.Item, contexts: list[models.Context]) -> None:
    desired = {context.id: context for context in contexts}
    existing = {
        (link.context_id or (link.context.id if link.context else None)): link
        for link in item.context_links
    }
    item.context_links[:] = [
        existing.get(context_id) or models.ItemContext(context=context)
        for context_id, context in desired.items()
    ]


def set_item_tags(item: models.Item, tags: list[models.Tag]) -> None:
    desired = {tag.id: tag for tag in tags}
    existing = {
        (link.tag_id or (link.tag.id if link.tag else None)): link
        for link in item.tag_links
    }
    item.tag_links[:] = [
        existing.get(tag_id) or models.ItemTag(tag=tag)
        for tag_id, tag in desired.items()
    ]


def ensure_context_relation(
    db: Session,
    parent: models.Context,
    child: models.Context,
    relation_type: str = "contains",
) -> None:
    if parent.id == child.id:
        return
    exists = db.scalar(
        select(models.ContextRelation.id).where(
            models.ContextRelation.parent_id == parent.id,
            models.ContextRelation.child_id == child.id,
            models.ContextRelation.relation_type == relation_type,
        )
    )
    if exists is None:
        db.add(
            models.ContextRelation(
                parent_id=parent.id,
                child_id=child.id,
                relation_type=relation_type,
            )
        )


def fallback_context(db: Session, kind: str) -> models.Context | None:
    return db.scalar(
        select(models.Context).where(
            models.Context.kind == kind,
            models.Context.is_fallback.is_(True),
            models.Context.archived.is_(False),
        )
    )


def ensure_item_context_links(db: Session, item: models.Item) -> None:
    """Complete partial classification with fallback contexts and learn graph edges."""
    contexts = item_contexts(item)
    if not contexts:
        return

    by_kind: dict[str, list[models.Context]] = {
        "organisation": [],
        "function": [],
        "topic": [],
    }
    for context in contexts:
        if context.kind in by_kind:
            by_kind[context.kind].append(context)

    for kind in by_kind:
        specific = [context for context in by_kind[kind] if not context.is_fallback]
        if specific:
            by_kind[kind] = specific
        elif not by_kind[kind]:
            fallback = fallback_context(db, kind)
            if fallback is not None:
                by_kind[kind] = [fallback]

    normalized = [
        context
        for kind in ("organisation", "function", "topic")
        for context in by_kind[kind]
    ]
    set_item_contexts(item, normalized)

    for organisation in by_kind["organisation"]:
        for function in by_kind["function"]:
            ensure_context_relation(db, organisation, function)

    for function in by_kind["function"]:
        for topic in by_kind["topic"]:
            ensure_context_relation(db, function, topic)


def ensure_context_fallbacks(db: Session) -> None:
    organisations = list(
        db.scalars(
            select(models.Context).where(
                models.Context.kind == "organisation",
                models.Context.archived.is_(False),
            )
        ).all()
    )
    functions = list(
        db.scalars(
            select(models.Context).where(
                models.Context.kind == "function",
                models.Context.archived.is_(False),
            )
        ).all()
    )
    other_function = fallback_context(db, "function")
    other_topic = fallback_context(db, "topic")

    if other_function is not None:
        for organisation in organisations:
            ensure_context_relation(db, organisation, other_function)

    if other_topic is not None:
        for function in functions:
            ensure_context_relation(db, function, other_topic)


def relation_would_create_cycle(
    edges: list[tuple[uuid.UUID, uuid.UUID]],
    from_id: uuid.UUID,
    to_id: uuid.UUID,
) -> bool:
    if from_id == to_id:
        return True

    adjacency: dict[uuid.UUID, set[uuid.UUID]] = {}
    for source, target in edges:
        adjacency.setdefault(source, set()).add(target)

    stack = [to_id]
    seen: set[uuid.UUID] = set()
    while stack:
        current = stack.pop()
        if current == from_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(adjacency.get(current, set()))
    return False


def context_relation_would_cycle(
    db: Session,
    parent_id: uuid.UUID,
    child_id: uuid.UUID,
) -> bool:
    edges = list(
        db.execute(
            select(
                models.ContextRelation.parent_id,
                models.ContextRelation.child_id,
            ).where(models.ContextRelation.relation_type == "contains")
        ).all()
    )
    return relation_would_create_cycle(edges, parent_id, child_id)


def principal_membership_would_cycle(
    db: Session,
    member_id: uuid.UUID,
    group_id: uuid.UUID,
) -> bool:
    edges = list(
        db.execute(
            select(
                models.PrincipalRelation.from_principal_id,
                models.PrincipalRelation.to_principal_id,
            ).where(models.PrincipalRelation.relation_type == "member_of")
        ).all()
    )
    return relation_would_create_cycle(edges, member_id, group_id)


ACYCLIC_ITEM_RELATIONS = {
    "part_of",
    "depends_on",
    "blocks",
    "follows",
    "derived_from",
}


def item_relation_would_cycle(
    db: Session,
    from_item_id: uuid.UUID,
    to_item_id: uuid.UUID,
    relation_type: str,
) -> bool:
    if relation_type not in ACYCLIC_ITEM_RELATIONS:
        return from_item_id == to_item_id

    edges = list(
        db.execute(
            select(
                models.ItemRelation.from_item_id,
                models.ItemRelation.to_item_id,
            ).where(models.ItemRelation.type == relation_type)
        ).all()
    )
    return relation_would_create_cycle(edges, from_item_id, to_item_id)


ACTIVE_ITEM_STATES = {"open", "active"}
UPCOMING_DAYS = 7

OPERATIONAL_VIEW_LABELS = {
    "today": "Heute",
    "overdue": "Überfällig",
    "upcoming": "Demnächst",
    "review_due": "Wiedervorlage",
    "blocked": "Blockiert",
    "waiting": "Warten auf",
    "delegated": "Delegiert",
    "process_without_next_action": "Vorgänge ohne Next Action",
}


def _has_principal_relation(item: models.Item, relation_type: str) -> bool:
    return any(
        relation.relation_type == relation_type
        for relation in item.principal_relations
    )


def item_is_blocked(item: models.Item) -> bool:
    if _has_principal_relation(item, "blocked_by"):
        return True
    return any(
        relation.type == "blocks"
        and relation.from_item.state in ACTIVE_ITEM_STATES
        for relation in item.incoming_relations
        if relation.from_item is not None
    )


def process_has_open_next_action(
    item: models.Item,
    seen: set[uuid.UUID] | None = None,
) -> bool:
    if item.type != "process":
        return False

    visited = set(seen or set())
    if item.id in visited:
        return False
    visited.add(item.id)

    for relation in item.incoming_relations:
        if relation.type != "part_of" or relation.from_item is None:
            continue
        child = relation.from_item
        if child.state not in ACTIVE_ITEM_STATES:
            continue
        if child.type in {"action", "commitment"}:
            return True
        if child.type == "process" and process_has_open_next_action(child, visited):
            return True
    return False


def item_matches_operational_view(
    item: models.Item,
    view: str,
    today: date | None = None,
) -> bool:
    current_date = today or local_today()
    if item.state not in ACTIVE_ITEM_STATES:
        return False

    if view == "today":
        return item.due_at == current_date
    if view == "overdue":
        return item.due_at is not None and item.due_at < current_date
    if view == "upcoming":
        return (
            item.due_at is not None
            and current_date < item.due_at <= current_date + timedelta(days=UPCOMING_DAYS)
        )
    if view == "review_due":
        return item.review_after is not None and item.review_after <= current_date
    if view == "blocked":
        return item_is_blocked(item)
    if view == "waiting":
        return _has_principal_relation(item, "waiting_for")
    if view == "delegated":
        return _has_principal_relation(item, "delegated_to")
    if view == "process_without_next_action":
        return item.type == "process" and not process_has_open_next_action(item)
    raise ValueError(f"Unknown operational view: {view}")


def filter_operational_items(
    items: list[models.Item],
    view: str,
    today: date | None = None,
) -> list[models.Item]:
    return [
        item
        for item in items
        if item_matches_operational_view(item, view, today)
    ]


def filter_any_operational_items(
    items: list[models.Item],
    today: date | None = None,
) -> list[models.Item]:
    current_date = today or local_today()
    return [
        item
        for item in items
        if any(
            item_matches_operational_view(item, view, current_date)
            for view in OPERATIONAL_VIEW_LABELS
        )
    ]


def sprint_for_date(
    db: Session,
    sprint_date: date | None = None,
) -> models.Sprint | None:
    target_date = sprint_date or local_today()
    return db.scalar(
        select(models.Sprint).where(models.Sprint.date == target_date)
    )


def get_or_create_sprint(db: Session, sprint_date: date | None = None) -> models.Sprint:
    target_date = sprint_date or local_today()
    sprint = sprint_for_date(db, target_date)
    if sprint is not None:
        if sprint.state != "open":
            raise ValueError(f"Sprint {target_date} is closed")
        return sprint

    sprint = models.Sprint(date=target_date, state="open")
    db.add(sprint)
    db.flush()
    return sprint


def sprint_membership_map(
    db: Session,
    item_ids: list[uuid.UUID],
    sprint_date: date | None = None,
) -> dict[uuid.UUID, str]:
    if not item_ids:
        return {}
    target_date = sprint_date or local_today()
    sprint = sprint_for_date(db, target_date)
    if sprint is None:
        return {}
    rows = db.execute(
        select(models.SprintItem.item_id, models.SprintItem.kind).where(
            models.SprintItem.sprint_id == sprint.id,
            models.SprintItem.item_id.in_(item_ids),
        )
    ).all()
    return {row.item_id: row.kind for row in rows}


def sprint_position_map(
    db: Session,
    item_ids: list[uuid.UUID],
    sprint_date: date | None = None,
) -> dict[uuid.UUID, int]:
    if not item_ids:
        return {}
    target_date = sprint_date or local_today()
    sprint = sprint_for_date(db, target_date)
    if sprint is None:
        return {}
    rows = db.execute(
        select(models.SprintItem.item_id, models.SprintItem.position).where(
            models.SprintItem.sprint_id == sprint.id,
            models.SprintItem.item_id.in_(item_ids),
        )
    ).all()
    return {row.item_id: row.position for row in rows}


def previous_sprint(db: Session, before_date: date | None = None) -> models.Sprint | None:
    target_date = before_date or local_today()
    return db.scalar(
        select(models.Sprint)
        .where(models.Sprint.date < target_date)
        .order_by(models.Sprint.date.desc())
        .limit(1)
    )


def sprint_summary(sprint: models.Sprint) -> dict:
    entries = list(sprint.items)
    done_states = {"done", "cancelled", "archived"}
    return {
        "id": sprint.id,
        "date": sprint.date,
        "state": sprint.state,
        "closed_at": sprint.closed_at,
        "total_items": len(entries),
        "focus_items": sum(1 for entry in entries if entry.kind == "focus"),
        "optional_items": sum(1 for entry in entries if entry.kind == "optional"),
        "done_items": sum(
            1 for entry in entries if entry.item.state in done_states
        ),
        "open_items": sum(
            1 for entry in entries if entry.item.state not in done_states
        ),
        "carried_items": sum(
            1 for entry in entries if entry.review_outcome == "carry_over"
        ),
        "pool_items": sum(
            1 for entry in entries if entry.review_outcome == "pool"
        ),
    }


def sprint_with_items_query():
    return select(models.Sprint).options(
        selectinload(models.Sprint.items).selectinload(models.SprintItem.item)
    )


def serialize_item(item: models.Item, sprint_kind: str | None = None) -> dict:
    contexts = item_contexts(item)
    tags = item_tags(item)

    principal_relations = [
        {
            "id": relation.id,
            "relation_type": relation.relation_type,
            "properties": relation.properties or {},
            "principal": relation.principal,
        }
        for relation in item.principal_relations
    ]

    delegated = next(
        (
            relation.principal.name
            for relation in item.principal_relations
            if relation.relation_type == "delegated_to"
        ),
        None,
    )
    waiting = next(
        (
            relation.principal.name
            for relation in item.principal_relations
            if relation.relation_type == "waiting_for"
        ),
        None,
    )

    source = None
    if item.source_object and item.source_object.source:
        source = {
            "source_type": item.source_object.source.type,
            "source_name": item.source_object.source.name,
            "external_id": item.source_object.external_id,
            "external_url": item.source_object.external_url,
            "source_state": item.source_object.source_state,
        }

    return {
        "id": item.id,
        "title": item.title,
        "description": item.description,
        "type": item.type,
        "state": item.state,
        "due_at": item.due_at,
        "review_after": item.review_after,
        "contexts": contexts,
        "tags": tags,
        "principal_relations": principal_relations,
        "delegated_to": delegated,
        "waiting_for": waiting,
        "source": source,
        "in_current_sprint": sprint_kind is not None,
        "sprint_kind": sprint_kind,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _sort_context(entries: list[models.Context]) -> list[models.Context]:
    return sorted(
        entries,
        key=lambda entry: (
            entry.is_fallback,
            entry.position,
            entry.name.lower(),
        ),
    )


def build_tree(db: Session, sprint_date: date | None = None) -> list[dict]:
    items = list(
        db.scalars(
            item_query().where(
                models.Item.state.not_in(["done", "cancelled", "archived"])
            )
        ).unique().all()
    )

    contexts = list(
        db.scalars(
            select(models.Context).where(models.Context.archived.is_(False))
        ).all()
    )
    context_by_id = {context.id: context for context in contexts}

    relations = list(
        db.scalars(
            select(models.ContextRelation)
            .where(models.ContextRelation.relation_type == "contains")
            .order_by(models.ContextRelation.position, models.ContextRelation.id)
        ).all()
    )

    children_by_parent: dict[uuid.UUID, list[models.Context]] = {}
    incoming_ids: set[uuid.UUID] = set()
    for relation in relations:
        child = context_by_id.get(relation.child_id)
        if child is None:
            continue
        children_by_parent.setdefault(relation.parent_id, []).append(child)
        incoming_ids.add(relation.child_id)

    item_context_ids = {
        item.id: {link.context_id for link in item.context_links}
        for item in items
    }

    def matching_items(path: list[uuid.UUID]) -> list[models.Item]:
        required = set(path)
        return [
            item
            for item in items
            if required.issubset(item_context_ids[item.id])
        ]

    def context_node(context: models.Context, path: list[uuid.UUID]) -> dict:
        next_path = [*path, context.id]
        path_items = matching_items(next_path)
        children = _sort_context(
            [
                child
                for child in children_by_parent.get(context.id, [])
                if not child.archived
            ]
        )
        return {
            "id": "context:" + ":".join(str(value) for value in next_path),
            "text": context.name,
            "kind": context.kind,
            "count": len(path_items),
            "filters": {
                "context_path": ",".join(str(value) for value in next_path),
            },
            "children": [
                context_node(child, next_path)
                for child in children
            ],
        }

    inbox_count = sum(1 for item in items if not item.context_links)
    root = {
        "id": "person:self",
        "text": "Ich",
        "kind": "person",
        "count": len(items),
        "filters": {},
        "children": [
            {
                "id": "view:inbox",
                "text": "Inbox / ungeordnet",
                "kind": "view",
                "count": inbox_count,
                "filters": {"inbox": True},
                "children": [],
            }
        ],
    }

    operational_children = []
    operational_item_ids: set[uuid.UUID] = set()
    for view, label in OPERATIONAL_VIEW_LABELS.items():
        view_items = filter_operational_items(items, view)
        operational_item_ids.update(item.id for item in view_items)
        operational_children.append(
            {
                "id": f"view:operational:{view}",
                "text": label,
                "kind": "view",
                "count": len(view_items),
                "filters": {"operational_view": view},
                "children": [],
            }
        )

    root["children"].append(
        {
            "id": "view:operational",
            "text": "Operativ",
            "kind": "view_group",
            "count": len(operational_item_ids),
            "filters": {"operational": True},
            "children": operational_children,
        }
    )

    organisation_roots = _sort_context(
        [
            context
            for context in contexts
            if context.kind == "organisation"
        ]
    )
    root["children"].extend(
        context_node(context, [])
        for context in organisation_roots
    )

    active_principals = list(
        db.scalars(
            select(models.Principal)
            .where(models.Principal.archived.is_(False))
            .order_by(models.Principal.kind, models.Principal.name)
        ).all()
    )
    membership_maps = principal_membership_maps(db)
    item_principal_ids = {
        item.id: {relation.principal_id for relation in item.principal_relations}
        for item in items
    }

    def principal_view_node(principal: models.Principal) -> dict:
        scope = effective_principal_scope(db, principal.id, membership_maps)
        count = sum(
            1
            for item in items
            if item_principal_ids[item.id] & scope
        )
        return {
            "id": f"view:principal:{principal.id}",
            "text": principal.name,
            "kind": f"principal_{principal.kind}",
            "count": count,
            "filters": {"principal_ids": str(principal.id)},
            "children": [],
        }

    principal_nodes = [
        principal_view_node(principal)
        for principal in active_principals
    ]
    principal_item_ids = {
        item.id
        for item in items
        if item_principal_ids[item.id]
    }

    root["children"].append(
        {
            "id": "view:principals",
            "text": "Personen / Gruppen",
            "kind": "view_group",
            "count": len(principal_item_ids),
            "filters": {"has_principal": True},
            "children": principal_nodes,
        }
    )

    root["children"].append(
        {
            "id": "view:sprint",
            "text": "Nächster Sprint",
            "kind": "view",
            "count": len(
                sprint_membership_map(
                    db,
                    [item.id for item in items],
                    sprint_date,
                )
            ),
            "filters": {
                "sprint": True,
                "sprint_date": str(sprint_date or local_today()),
            },
            "children": [],
        }
    )
    return [root]


def seed_defaults(db: Session) -> None:
    defaults = {
        "organisation": ["FKM", "Giesserei Blöcher", "Familie", "Selbst", "Sonstige"],
        "function": ["GF", "IT", "Personal", "Strategie", "Technik", "Privat", "Sonstige"],
        "topic": [
            "KI",
            "Infrastruktur",
            "Informationssicherheit",
            "Personal",
            "Organisation",
            "Digitalisierung",
            "Sonstige",
        ],
    }
    for kind, names in defaults.items():
        for name in names:
            slug = slugify(name)
            existing = db.scalar(
                select(models.Context).where(
                    models.Context.kind == kind,
                    models.Context.slug == slug,
                )
            )
            if existing is None:
                db.add(
                    models.Context(
                        kind=kind,
                        name=name,
                        slug=slug,
                        is_fallback=(slug == "sonstige"),
                    )
                )

    db.flush()
    ensure_context_fallbacks(db)

    items = list(db.scalars(item_query()).unique().all())
    for item in items:
        ensure_item_context_links(db, item)

    db.commit()
