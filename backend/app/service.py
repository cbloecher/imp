import uuid
from datetime import date, datetime

from sqlalchemy import select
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


def get_or_create_sprint(db: Session, sprint_date: date | None = None) -> models.Sprint:
    target_date = sprint_date or local_today()
    sprint = db.scalar(
        select(models.Sprint).where(
            models.Sprint.date == target_date,
            models.Sprint.state == "open",
        )
    )
    if sprint is None:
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
    sprint = db.scalar(
        select(models.Sprint).where(
            models.Sprint.date == target_date,
            models.Sprint.state == "open",
        )
    )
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
    sprint = db.scalar(
        select(models.Sprint).where(
            models.Sprint.date == target_date,
            models.Sprint.state == "open",
        )
    )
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
        key=lambda entry: (entry.is_fallback, entry.name.lower()),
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
            select(models.ContextRelation).where(
                models.ContextRelation.relation_type == "contains"
            )
        ).all()
    )
    children_by_parent: dict[uuid.UUID, list[models.Context]] = {}
    for relation in relations:
        child = context_by_id.get(relation.child_id)
        if child is not None:
            children_by_parent.setdefault(relation.parent_id, []).append(child)

    item_context_ids = {
        item.id: {link.context_id for link in item.context_links}
        for item in items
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

    organisations = _sort_context(
        [context for context in contexts if context.kind == "organisation"]
    )

    for organisation in organisations:
        org_items = [
            item
            for item in items
            if organisation.id in item_context_ids[item.id]
        ]
        org_node = {
            "id": f"context:{organisation.id}",
            "text": organisation.name,
            "kind": "organisation",
            "count": len(org_items),
            "filters": {
                "context_path": str(organisation.id),
            },
            "children": [],
        }

        functions = _sort_context(
            [
                context
                for context in children_by_parent.get(organisation.id, [])
                if context.kind == "function" and not context.archived
            ]
        )
        for function in functions:
            fn_items = [
                item
                for item in org_items
                if function.id in item_context_ids[item.id]
            ]
            fn_node = {
                "id": f"context:{function.id}:parent:{organisation.id}",
                "text": function.name,
                "kind": "function",
                "count": len(fn_items),
                "filters": {
                    "context_path": f"{organisation.id},{function.id}",
                },
                "children": [],
            }

            topics = _sort_context(
                [
                    context
                    for context in children_by_parent.get(function.id, [])
                    if context.kind == "topic" and not context.archived
                ]
            )
            for topic in topics:
                topic_count = sum(
                    1
                    for item in fn_items
                    if topic.id in item_context_ids[item.id]
                )
                fn_node["children"].append(
                    {
                        "id": f"context:{topic.id}:parent:{function.id}",
                        "text": topic.name,
                        "kind": "topic",
                        "count": topic_count,
                        "filters": {
                            "context_path": f"{organisation.id},{function.id},{topic.id}",
                        },
                        "children": [],
                    }
                )
            org_node["children"].append(fn_node)
        root["children"].append(org_node)

    root["children"].extend(
        [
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
            },
            {
                "id": "view:review",
                "text": "Wiedervorlage",
                "kind": "view",
                "count": sum(1 for item in items if item.review_after is not None),
                "filters": {"has_review": True},
                "children": [],
            },
            {
                "id": "view:delegated",
                "text": "Delegiert",
                "kind": "view",
                "count": sum(
                    1
                    for item in items
                    if any(
                        relation.relation_type == "delegated_to"
                        for relation in item.principal_relations
                    )
                ),
                "filters": {"principal_relation_type": "delegated_to"},
                "children": [],
            },
            {
                "id": "view:waiting",
                "text": "Warten auf",
                "kind": "view",
                "count": sum(
                    1
                    for item in items
                    if any(
                        relation.relation_type == "waiting_for"
                        for relation in item.principal_relations
                    )
                ),
                "filters": {"principal_relation_type": "waiting_for"},
                "children": [],
            },
        ]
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
