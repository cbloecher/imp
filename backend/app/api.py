import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import models, schemas, service
from .db import get_db

router = APIRouter(prefix="/api")


@router.get("/lookups", response_model=schemas.LookupsOut)
def list_lookups(db: Session = Depends(get_db)):
    result = {}
    for kind, model in service.LOOKUP_MODELS.items():
        result[kind] = list(
            db.scalars(select(model).where(model.archived.is_(False)).order_by(model.name)).all()
        )
    return result


@router.post("/lookups/{kind}", response_model=schemas.LookupOut, status_code=201)
def create_lookup(kind: str, payload: schemas.LookupCreate, db: Session = Depends(get_db)):
    model = service.LOOKUP_MODELS.get(kind)
    if model is None:
        raise HTTPException(404, "Unknown lookup kind")
    row = model(name=payload.name.strip(), slug=service.unique_slug(db, model, payload.name))
    db.add(row)
    db.flush()
    service.ensure_context_fallbacks(db)
    db.commit()
    db.refresh(row)
    return row


@router.patch("/lookups/{kind}/{lookup_id}", response_model=schemas.LookupOut)
def rename_lookup(kind: str, lookup_id: uuid.UUID, payload: schemas.LookupUpdate, db: Session = Depends(get_db)):
    model = service.LOOKUP_MODELS.get(kind)
    if model is None:
        raise HTTPException(404, "Unknown lookup kind")
    row = db.get(model, lookup_id)
    if row is None:
        raise HTTPException(404, "Lookup not found")
    row.name = payload.name.strip()
    db.commit()
    db.refresh(row)
    return row


@router.get("/tree", response_model=list[schemas.TreeNode])
def tree(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    return service.build_tree(db, sprint_date)


@router.put("/context/organisations/{organisation_id}/functions/{function_id}")
def link_organisation_function(
    organisation_id: uuid.UUID,
    function_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    organisation = db.get(models.Organisation, organisation_id)
    function = db.get(models.WorkFunction, function_id)
    if organisation is None or function is None:
        raise HTTPException(404, "Organisation or function not found")
    if function.id not in {entry.id for entry in organisation.functions}:
        organisation.functions.append(function)
        db.commit()
    return {"ok": True}


@router.put("/context/functions/{function_id}/topics/{topic_id}")
def link_function_topic(
    function_id: uuid.UUID,
    topic_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    function = db.get(models.WorkFunction, function_id)
    topic = db.get(models.Topic, topic_id)
    if function is None or topic is None:
        raise HTTPException(404, "Function or topic not found")
    if topic.id not in {entry.id for entry in function.topics}:
        function.topics.append(topic)
        db.commit()
    return {"ok": True}


@router.get("/items", response_model=list[schemas.ItemOut])
def list_items(
    organisation_id: uuid.UUID | None = None,
    function_id: uuid.UUID | None = None,
    topic_id: uuid.UUID | None = None,
    tag_id: uuid.UUID | None = None,
    state: str | None = None,
    inbox: bool = False,
    sprint: bool = False,
    sprint_date: date | None = None,
    has_review: bool = False,
    delegated: bool = False,
    db: Session = Depends(get_db),
):
    stmt = service.item_query().order_by(models.Item.updated_at.desc())

    if organisation_id:
        stmt = stmt.where(models.Item.organisations.any(models.Organisation.id == organisation_id))
    if function_id:
        stmt = stmt.where(models.Item.functions.any(models.WorkFunction.id == function_id))
    if topic_id:
        stmt = stmt.where(models.Item.topics.any(models.Topic.id == topic_id))
    if tag_id:
        stmt = stmt.where(models.Item.tags.any(models.Tag.id == tag_id))
    if state:
        stmt = stmt.where(models.Item.state == state)
    if inbox:
        stmt = stmt.where(
            ~models.Item.organisations.any(),
            ~models.Item.functions.any(),
            ~models.Item.topics.any(),
        )
    if has_review:
        stmt = stmt.where(models.Item.review_after.is_not(None))
    if delegated:
        stmt = stmt.where(models.Item.delegated_to.is_not(None))

    items = list(db.scalars(stmt).unique().all())
    item_ids = [item.id for item in items]
    memberships = service.sprint_membership_map(db, item_ids, sprint_date)
    if sprint:
        positions = service.sprint_position_map(db, item_ids, sprint_date)
        items = [item for item in items if item.id in memberships]
        items.sort(
            key=lambda item: (
                0 if memberships.get(item.id) == "focus" else 1,
                positions.get(item.id, 999999),
                item.title.lower(),
            )
        )
    return [service.serialize_item(item, memberships.get(item.id)) for item in items]


@router.get("/items/{item_id}", response_model=schemas.ItemOut)
def get_item(
    item_id: uuid.UUID,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    item = db.scalar(service.item_query().where(models.Item.id == item_id))
    if item is None:
        raise HTTPException(404, "Item not found")
    memberships = service.sprint_membership_map(db, [item.id], sprint_date)
    return service.serialize_item(item, memberships.get(item.id))


@router.post("/items", response_model=schemas.ItemOut, status_code=201)
def create_item(payload: schemas.ItemCreate, db: Session = Depends(get_db)):
    item = models.Item(
        title=payload.title.strip(),
        description=payload.description,
        type=payload.type,
        state=payload.state,
        due_at=payload.due_at,
        review_after=payload.review_after,
        delegated_to=payload.delegated_to,
        waiting_for=payload.waiting_for,
    )
    try:
        item.organisations = service.get_lookups(db, "organisations", payload.organisation_ids)
        item.functions = service.get_lookups(db, "functions", payload.function_ids)
        item.topics = service.get_lookups(db, "topics", payload.topic_ids)
        item.tags = service.get_lookups(db, "tags", payload.tag_ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    db.add(item)
    service.ensure_item_context_links(db, item)
    db.commit()
    item = db.scalar(service.item_query().where(models.Item.id == item.id))
    return service.serialize_item(item)


@router.post("/items/bundle", response_model=schemas.ItemOut, status_code=201)
def create_bundle(payload: schemas.BundleCreate, db: Session = Depends(get_db)):
    item_ids = list(dict.fromkeys(payload.item_ids))
    if len(item_ids) < 2:
        raise HTTPException(400, "A bundle needs at least two distinct items")

    items = list(
        db.scalars(service.item_query().where(models.Item.id.in_(item_ids))).unique().all()
    )
    if len(items) != len(item_ids):
        raise HTTPException(400, "One or more items do not exist")

    def common_values(attribute: str):
        values = [getattr(item, attribute) for item in items]
        common_ids = {entry.id for entry in values[0]}
        for entries in values[1:]:
            common_ids &= {entry.id for entry in entries}
        return [entry for entry in values[0] if entry.id in common_ids]

    bundle = models.Item(
        title=payload.title.strip(),
        description="",
        type="process",
        state="open",
    )
    bundle.organisations = common_values("organisations")
    bundle.functions = common_values("functions")
    bundle.topics = common_values("topics")

    db.add(bundle)
    service.ensure_item_context_links(db, bundle)
    db.flush()

    for item in items:
        db.add(
            models.ItemRelation(
                from_item_id=item.id,
                to_item_id=bundle.id,
                type="part_of",
            )
        )

    db.commit()
    bundle = db.scalar(service.item_query().where(models.Item.id == bundle.id))
    return service.serialize_item(bundle)


@router.get("/items/{item_id}/relations", response_model=schemas.ItemRelationsOut)
def get_item_relations(item_id: uuid.UUID, db: Session = Depends(get_db)):
    item = db.get(models.Item, item_id)
    if item is None:
        raise HTTPException(404, "Item not found")

    incoming = list(
        db.scalars(
            select(models.ItemRelation)
            .where(models.ItemRelation.to_item_id == item_id)
            .options(selectinload(models.ItemRelation.from_item))
            .order_by(models.ItemRelation.type)
        ).all()
    )
    outgoing = list(
        db.scalars(
            select(models.ItemRelation)
            .where(models.ItemRelation.from_item_id == item_id)
            .options(selectinload(models.ItemRelation.to_item))
            .order_by(models.ItemRelation.type)
        ).all()
    )

    return {
        "incoming": [
            {
                "relation_id": relation.id,
                "relation_type": relation.type,
                "direction": "incoming",
                "item_id": relation.from_item.id,
                "title": relation.from_item.title,
                "type": relation.from_item.type,
                "state": relation.from_item.state,
            }
            for relation in incoming
        ],
        "outgoing": [
            {
                "relation_id": relation.id,
                "relation_type": relation.type,
                "direction": "outgoing",
                "item_id": relation.to_item.id,
                "title": relation.to_item.title,
                "type": relation.to_item.type,
                "state": relation.to_item.state,
            }
            for relation in outgoing
        ],
    }


@router.post("/items/{parent_id}/children", response_model=schemas.ItemOut, status_code=201)
def create_child(
    parent_id: uuid.UUID,
    payload: schemas.ChildCreate,
    db: Session = Depends(get_db),
):
    parent = db.scalar(service.item_query().where(models.Item.id == parent_id))
    if parent is None:
        raise HTTPException(404, "Parent item not found")

    child = models.Item(
        title=payload.title.strip(),
        description="",
        type=payload.type,
        state="open",
    )
    child.organisations = list(parent.organisations)
    child.functions = list(parent.functions)
    child.topics = list(parent.topics)

    db.add(child)
    service.ensure_item_context_links(db, child)
    db.flush()
    db.add(
        models.ItemRelation(
            from_item_id=child.id,
            to_item_id=parent.id,
            type="part_of",
        )
    )
    db.commit()

    child = db.scalar(service.item_query().where(models.Item.id == child.id))
    return service.serialize_item(child)


@router.patch("/items/{item_id}", response_model=schemas.ItemOut)
def update_item(
    item_id: uuid.UUID,
    payload: schemas.ItemUpdate,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    item = db.scalar(service.item_query().where(models.Item.id == item_id))
    if item is None:
        raise HTTPException(404, "Item not found")

    fields = payload.model_fields_set
    for field in ["title", "description", "type", "state", "due_at", "review_after", "delegated_to", "waiting_for"]:
        if field in fields:
            value = getattr(payload, field)
            if field == "title":
                if value is None:
                    raise HTTPException(400, "title cannot be null")
                value = value.strip()
            setattr(item, field, value)

    lookup_fields = {
        "organisation_ids": ("organisations", "organisations"),
        "function_ids": ("functions", "functions"),
        "topic_ids": ("topics", "topics"),
        "tag_ids": ("tags", "tags"),
    }
    try:
        for payload_field, (attribute, kind) in lookup_fields.items():
            if payload_field in fields:
                setattr(item, attribute, service.get_lookups(db, kind, getattr(payload, payload_field) or []))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    service.ensure_item_context_links(db, item)
    db.commit()
    item = db.scalar(service.item_query().where(models.Item.id == item.id))
    membership = service.sprint_membership_map(db, [item.id], sprint_date).get(item.id)
    return service.serialize_item(item, membership)


@router.put("/items/{item_id}/sprint", response_model=schemas.ItemOut)
def toggle_sprint(
    item_id: uuid.UUID,
    payload: schemas.SprintToggle,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    item = db.scalar(service.item_query().where(models.Item.id == item_id))
    if item is None:
        raise HTTPException(404, "Item not found")

    sprint = service.get_or_create_sprint(db, sprint_date)
    membership = db.scalar(
        select(models.SprintItem).where(
            models.SprintItem.sprint_id == sprint.id,
            models.SprintItem.item_id == item.id,
        )
    )
    if payload.included:
        if membership is None:
            last_position = db.scalar(
                select(models.SprintItem.position)
                .where(models.SprintItem.sprint_id == sprint.id)
                .order_by(models.SprintItem.position.desc())
                .limit(1)
            )
            membership = models.SprintItem(
                sprint_id=sprint.id,
                item_id=item.id,
                kind=payload.kind,
                position=(last_position + 1) if last_position is not None else 0,
            )
            db.add(membership)
        else:
            membership.kind = payload.kind
    elif membership is not None:
        db.delete(membership)

    db.commit()
    kind = payload.kind if payload.included else None
    return service.serialize_item(item, kind)


@router.put("/sprint/order")
def set_sprint_order(
    payload: schemas.SprintOrder,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    sprint = service.get_or_create_sprint(db, sprint_date)
    item_ids = list(dict.fromkeys(payload.item_ids))
    memberships = list(
        db.scalars(
            select(models.SprintItem).where(
                models.SprintItem.sprint_id == sprint.id,
                models.SprintItem.item_id.in_(item_ids),
            )
        ).all()
    )
    by_item = {entry.item_id: entry for entry in memberships}
    if len(by_item) != len(item_ids):
        raise HTTPException(400, "Order contains items outside the current sprint")

    for position, item_id in enumerate(item_ids):
        by_item[item_id].position = position

    db.commit()
    return {"ok": True}


@router.post("/sprint/carry-over")
def carry_over_previous_sprint(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = sprint_date or service.local_today()
    previous = service.previous_sprint(db, target_date)
    if previous is None:
        return {"copied": 0}

    current = service.get_or_create_sprint(db, target_date)
    existing = {
        item_id
        for item_id in db.scalars(
            select(models.SprintItem.item_id).where(models.SprintItem.sprint_id == current.id)
        ).all()
    }
    previous_items = list(
        db.scalars(
            select(models.SprintItem)
            .where(models.SprintItem.sprint_id == previous.id)
            .options(selectinload(models.SprintItem.item))
            .order_by(models.SprintItem.position)
        ).all()
    )

    last_position = db.scalar(
        select(models.SprintItem.position)
        .where(models.SprintItem.sprint_id == current.id)
        .order_by(models.SprintItem.position.desc())
        .limit(1)
    )
    next_position = (last_position + 1) if last_position is not None else 0
    copied = 0

    for previous_item in previous_items:
        item = previous_item.item
        if item.id in existing or item.state in {"done", "cancelled", "archived"}:
            continue
        db.add(
            models.SprintItem(
                sprint_id=current.id,
                item_id=item.id,
                kind=previous_item.kind,
                position=next_position,
            )
        )
        existing.add(item.id)
        next_position += 1
        copied += 1

    db.commit()
    return {"copied": copied}
