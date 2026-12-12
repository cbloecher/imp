import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from slugify import slugify
from zoneinfo import ZoneInfo

from .config import settings

from . import models


def local_today() -> date:
    return datetime.now(ZoneInfo(settings.imp_timezone)).date()


LOOKUP_MODELS = {
    "organisations": models.Organisation,
    "functions": models.WorkFunction,
    "topics": models.Topic,
    "tags": models.Tag,
}


def item_query():
    return select(models.Item).options(
        selectinload(models.Item.organisations),
        selectinload(models.Item.functions),
        selectinload(models.Item.topics),
        selectinload(models.Item.tags),
        selectinload(models.Item.source_object).selectinload(models.SourceObject.source),
    )


def unique_slug(db: Session, model, name: str) -> str:
    base = slugify(name) or "item"
    candidate = base
    suffix = 2
    while db.scalar(select(model.id).where(model.slug == candidate)):
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def get_lookups(db: Session, kind: str, ids: list[uuid.UUID]):
    model = LOOKUP_MODELS[kind]
    if not ids:
        return []
    rows = list(db.scalars(select(model).where(model.id.in_(ids), model.archived.is_(False))).all())
    if len(rows) != len(set(ids)):
        raise ValueError(f"Unknown {kind} id")
    return rows


def ensure_item_context_links(db: Session, item: models.Item) -> None:
    """Complete partial classification with Sonstige and persist implied context edges."""
    has_context = bool(item.organisations or item.functions or item.topics)
    if not has_context:
        return

    other_organisation = db.scalar(
        select(models.Organisation).where(models.Organisation.slug == "sonstige")
    )
    other_function = db.scalar(
        select(models.WorkFunction).where(models.WorkFunction.slug == "sonstige")
    )
    other_topic = db.scalar(
        select(models.Topic).where(models.Topic.slug == "sonstige")
    )

    def prefer_specific(values, fallback):
        if fallback is None:
            return values
        specific = [entry for entry in values if entry.id != fallback.id]
        return specific if specific else values

    item.organisations = prefer_specific(item.organisations, other_organisation)
    item.functions = prefer_specific(item.functions, other_function)
    item.topics = prefer_specific(item.topics, other_topic)

    if not item.organisations and other_organisation is not None:
        item.organisations.append(other_organisation)
    if not item.functions and other_function is not None:
        item.functions.append(other_function)
    if not item.topics and other_topic is not None:
        item.topics.append(other_topic)

    for organisation in item.organisations:
        current = {entry.id for entry in organisation.functions}
        for function in item.functions:
            if function.id not in current:
                organisation.functions.append(function)
                current.add(function.id)

    for function in item.functions:
        current = {entry.id for entry in function.topics}
        for topic in item.topics:
            if topic.id not in current:
                function.topics.append(topic)
                current.add(topic.id)


def ensure_context_fallbacks(db: Session) -> None:
    """Keep Sonstige available as a deliberate fallback on every context path."""
    organisations = list(
        db.scalars(
            select(models.Organisation)
            .where(models.Organisation.archived.is_(False))
            .options(selectinload(models.Organisation.functions))
        ).unique().all()
    )
    functions = list(
        db.scalars(
            select(models.WorkFunction)
            .where(models.WorkFunction.archived.is_(False))
            .options(selectinload(models.WorkFunction.topics))
        ).unique().all()
    )
    other_function = db.scalar(
        select(models.WorkFunction).where(models.WorkFunction.slug == "sonstige")
    )
    other_topic = db.scalar(
        select(models.Topic).where(models.Topic.slug == "sonstige")
    )

    if other_function is not None:
        for organisation in organisations:
            if other_function.id not in {entry.id for entry in organisation.functions}:
                organisation.functions.append(other_function)

    if other_topic is not None:
        for function in functions:
            if other_topic.id not in {entry.id for entry in function.topics}:
                function.topics.append(other_topic)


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
        "delegated_to": item.delegated_to,
        "waiting_for": item.waiting_for,
        "organisations": item.organisations,
        "functions": item.functions,
        "topics": item.topics,
        "tags": item.tags,
        "source": source,
        "in_current_sprint": sprint_kind is not None,
        "sprint_kind": sprint_kind,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def _sort_context(entries):
    return sorted(entries, key=lambda entry: (entry.slug == "sonstige", entry.name.lower()))


def build_tree(db: Session, sprint_date: date | None = None) -> list[dict]:
    items = list(
        db.scalars(
            item_query().where(models.Item.state.not_in(["done", "cancelled", "archived"]))
        ).unique().all()
    )

    def ids_for(values):
        return {entry.id for entry in values}

    inbox_count = sum(
        1 for item in items if not item.organisations and not item.functions and not item.topics
    )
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

    organisations = list(
        db.scalars(
            select(models.Organisation)
            .where(models.Organisation.archived.is_(False))
            .options(
                selectinload(models.Organisation.functions)
                .selectinload(models.WorkFunction.topics)
            )
        ).unique().all()
    )

    for org in _sort_context(organisations):
        org_items = [item for item in items if org.id in ids_for(item.organisations)]
        org_node = {
            "id": f"organisation:{org.id}",
            "text": org.name,
            "kind": "organisation",
            "count": len(org_items),
            "filters": {"organisation_id": str(org.id)},
            "children": [],
        }

        for function in _sort_context([fn for fn in org.functions if not fn.archived]):
            fn_items = [
                item
                for item in org_items
                if function.id in ids_for(item.functions)
            ]
            fn_node = {
                "id": f"function:{function.id}:org:{org.id}",
                "text": function.name,
                "kind": "function",
                "count": len(fn_items),
                "filters": {
                    "organisation_id": str(org.id),
                    "function_id": str(function.id),
                },
                "children": [],
            }

            for topic in _sort_context([topic for topic in function.topics if not topic.archived]):
                topic_count = sum(
                    1 for item in fn_items if topic.id in ids_for(item.topics)
                )
                fn_node["children"].append(
                    {
                        "id": f"topic:{topic.id}:function:{function.id}:org:{org.id}",
                        "text": topic.name,
                        "kind": "topic",
                        "count": topic_count,
                        "filters": {
                            "organisation_id": str(org.id),
                            "function_id": str(function.id),
                            "topic_id": str(topic.id),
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
                "count": len(sprint_membership_map(db, [item.id for item in items], sprint_date)),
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
                "count": sum(1 for item in items if item.delegated_to),
                "filters": {"delegated": True},
                "children": [],
            },
        ]
    )
    return [root]


def seed_defaults(db: Session) -> None:
    defaults = {
        models.Organisation: ["FKM", "Giesserei Blöcher", "Familie", "Selbst", "Sonstige"],
        models.WorkFunction: ["GF", "IT", "Personal", "Strategie", "Technik", "Privat", "Sonstige"],
        models.Topic: [
            "KI",
            "Infrastruktur",
            "Informationssicherheit",
            "Personal",
            "Organisation",
            "Digitalisierung",
            "Sonstige",
        ],
    }
    for model, names in defaults.items():
        for name in names:
            slug = slugify(name)
            if db.scalar(select(model.id).where(model.slug == slug)) is None:
                db.add(model(name=name, slug=slug))

    db.flush()

    # "Sonstige" is deliberate classification, distinct from an unclassified inbox item.
    ensure_context_fallbacks(db)

    # Promote context that was previously only implicit in item assignments.
    items = list(db.scalars(item_query()).unique().all())
    for item in items:
        ensure_item_context_links(db, item)

    db.commit()
