import uuid
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from . import models, schemas, service
from .db import get_db

router = APIRouter(prefix="/api")


def _principal_query():
    return select(models.Principal).options(
        selectinload(models.Principal.external_bindings)
    )


@router.get("/contexts", response_model=list[schemas.ContextOut])
def list_contexts(
    kind: str | None = None,
    include_archived: bool = False,
    db: Session = Depends(get_db),
):
    stmt = select(models.Context)
    if not include_archived:
        stmt = stmt.where(models.Context.archived.is_(False))
    if kind:
        stmt = stmt.where(models.Context.kind == kind)
    return list(
        db.scalars(
            stmt.order_by(
                models.Context.kind,
                models.Context.is_fallback,
                models.Context.position,
                models.Context.name,
            )
        ).all()
    )


@router.post("/contexts", response_model=schemas.ContextOut, status_code=201)
def create_context(
    payload: schemas.ContextCreate,
    db: Session = Depends(get_db),
):
    if payload.is_fallback:
        existing = db.scalar(
            select(models.Context.id).where(
                models.Context.kind == payload.kind,
                models.Context.is_fallback.is_(True),
                models.Context.archived.is_(False),
            )
        )
        if existing is not None:
            raise HTTPException(400, "Fallback context already exists for this kind")

    last_position = db.scalar(
        select(models.Context.position)
        .where(
            models.Context.kind == payload.kind,
            models.Context.archived.is_(False),
            models.Context.is_fallback.is_(False),
        )
        .order_by(models.Context.position.desc())
        .limit(1)
    )
    context = models.Context(
        kind=payload.kind,
        slug=service.unique_context_slug(db, payload.kind, payload.name),
        name=payload.name.strip(),
        description=payload.description,
        position=(last_position + 1) if last_position is not None else 0,
        is_fallback=payload.is_fallback,
    )
    db.add(context)
    db.flush()
    service.ensure_context_fallbacks(db)
    db.commit()
    db.refresh(context)
    return context


@router.put("/contexts/order")
def set_context_order(
    payload: schemas.ContextOrder,
    db: Session = Depends(get_db),
):
    context_ids = list(dict.fromkeys(payload.context_ids))
    contexts = list(
        db.scalars(
            select(models.Context).where(models.Context.id.in_(context_ids))
        ).all()
    )
    if len(contexts) != len(context_ids):
        raise HTTPException(400, "One or more contexts do not exist")
    kinds = {context.kind for context in contexts}
    if len(kinds) != 1:
        raise HTTPException(400, "Context order must contain exactly one kind")

    by_id = {context.id: context for context in contexts}
    for position, context_id in enumerate(context_ids):
        by_id[context_id].position = position

    db.commit()
    return {"ok": True}


@router.patch("/contexts/{context_id}", response_model=schemas.ContextOut)
def update_context(
    context_id: uuid.UUID,
    payload: schemas.ContextUpdate,
    db: Session = Depends(get_db),
):
    context = db.get(models.Context, context_id)
    if context is None:
        raise HTTPException(404, "Context not found")
    if (
        context.is_fallback
        and payload.archived is True
        and "archived" in payload.model_fields_set
    ):
        raise HTTPException(400, "Fallback context cannot be archived")
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if field == "name" and value is not None:
            value = value.strip()
        setattr(context, field, value)
    db.commit()
    db.refresh(context)
    return context


@router.get("/context-relations", response_model=list[schemas.ContextRelationOut])
def list_context_relations(db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(models.ContextRelation).order_by(
                models.ContextRelation.position,
                models.ContextRelation.id,
            )
        ).all()
    )


@router.post("/context-relations", response_model=schemas.ContextRelationOut, status_code=201)
def create_context_relation(
    payload: schemas.ContextRelationCreate,
    db: Session = Depends(get_db),
):
    parent = db.get(models.Context, payload.parent_id)
    child = db.get(models.Context, payload.child_id)
    if parent is None or child is None:
        raise HTTPException(404, "Parent or child context not found")
    if payload.relation_type == "contains" and service.context_relation_would_cycle(
        db, parent.id, child.id
    ):
        raise HTTPException(400, "Context relation would create a cycle")

    existing = db.scalar(
        select(models.ContextRelation).where(
            models.ContextRelation.parent_id == parent.id,
            models.ContextRelation.child_id == child.id,
            models.ContextRelation.relation_type == payload.relation_type,
        )
    )
    if existing is not None:
        return existing

    relation = models.ContextRelation(
        parent_id=parent.id,
        child_id=child.id,
        relation_type=payload.relation_type,
        position=payload.position,
    )
    db.add(relation)
    db.commit()
    db.refresh(relation)
    return relation


@router.patch(
    "/context-relations/{relation_id}",
    response_model=schemas.ContextRelationOut,
)
def update_context_relation(
    relation_id: uuid.UUID,
    payload: schemas.ContextRelationUpdate,
    db: Session = Depends(get_db),
):
    relation = db.get(models.ContextRelation, relation_id)
    if relation is None:
        raise HTTPException(404, "Context relation not found")
    relation.position = payload.position
    db.commit()
    db.refresh(relation)
    return relation


@router.delete("/context-relations/{relation_id}", status_code=204)
def delete_context_relation(
    relation_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    relation = db.get(models.ContextRelation, relation_id)
    if relation is None:
        raise HTTPException(404, "Context relation not found")
    db.delete(relation)
    db.commit()
    return Response(status_code=204)


@router.get("/tags", response_model=list[schemas.TagOut])
def list_tags(db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(models.Tag)
            .where(models.Tag.archived.is_(False))
            .order_by(models.Tag.name)
        ).all()
    )


@router.post("/tags", response_model=schemas.TagOut, status_code=201)
def create_tag(payload: schemas.TagCreate, db: Session = Depends(get_db)):
    tag = models.Tag(
        name=payload.name.strip(),
        slug=service.unique_tag_slug(db, payload.name),
    )
    db.add(tag)
    db.commit()
    db.refresh(tag)
    return tag


@router.patch("/tags/{tag_id}", response_model=schemas.TagOut)
def rename_tag(
    tag_id: uuid.UUID,
    payload: schemas.TagUpdate,
    db: Session = Depends(get_db),
):
    tag = db.get(models.Tag, tag_id)
    if tag is None:
        raise HTTPException(404, "Tag not found")
    tag.name = payload.name.strip()
    db.commit()
    db.refresh(tag)
    return tag


@router.get("/principals", response_model=list[schemas.PrincipalOut])
def list_principals(
    kind: str | None = None,
    include_archived: bool = False,
    db: Session = Depends(get_db),
):
    stmt = _principal_query()
    if not include_archived:
        stmt = stmt.where(models.Principal.archived.is_(False))
    if kind:
        stmt = stmt.where(models.Principal.kind == kind)
    return list(db.scalars(stmt.order_by(models.Principal.name)).unique().all())


@router.post("/principals", response_model=schemas.PrincipalOut, status_code=201)
def create_principal(
    payload: schemas.PrincipalCreate,
    db: Session = Depends(get_db),
):
    principal = models.Principal(
        kind=payload.kind,
        slug=service.unique_principal_slug(db, payload.kind, payload.name),
        name=payload.name.strip(),
        description=payload.description,
    )
    db.add(principal)
    db.commit()
    principal = db.scalar(_principal_query().where(models.Principal.id == principal.id))
    return principal


@router.patch("/principals/{principal_id}", response_model=schemas.PrincipalOut)
def update_principal(
    principal_id: uuid.UUID,
    payload: schemas.PrincipalUpdate,
    db: Session = Depends(get_db),
):
    principal = db.scalar(_principal_query().where(models.Principal.id == principal_id))
    if principal is None:
        raise HTTPException(404, "Principal not found")
    for field in payload.model_fields_set:
        value = getattr(payload, field)
        if field == "name" and value is not None:
            value = value.strip()
        setattr(principal, field, value)
    db.commit()
    return db.scalar(
        _principal_query().where(models.Principal.id == principal.id)
    )


@router.post(
    "/principals/{principal_id}/external-bindings",
    response_model=schemas.PrincipalExternalBindingOut,
    status_code=201,
)
def bind_external_identity(
    principal_id: uuid.UUID,
    payload: schemas.PrincipalExternalBindingCreate,
    db: Session = Depends(get_db),
):
    principal = db.get(models.Principal, principal_id)
    if principal is None:
        raise HTTPException(404, "Principal not found")
    expected_external_kind = "user" if principal.kind == "person" else "group"
    if payload.external_kind != expected_external_kind:
        raise HTTPException(
            400,
            "External user must bind to person; external group must bind to group",
        )
    existing = db.scalar(
        select(models.PrincipalExternalBinding).where(
            models.PrincipalExternalBinding.provider == payload.provider,
            models.PrincipalExternalBinding.external_kind == payload.external_kind,
            models.PrincipalExternalBinding.external_id == payload.external_id,
        )
    )
    if existing is not None:
        if existing.principal_id != principal.id:
            raise HTTPException(409, "External identity is already bound")
        return existing

    binding = models.PrincipalExternalBinding(
        principal_id=principal.id,
        provider=payload.provider,
        external_kind=payload.external_kind,
        external_id=payload.external_id,
        username=payload.username,
        display_name=payload.display_name,
    )
    db.add(binding)
    db.commit()
    db.refresh(binding)
    return binding


@router.delete("/principal-external-bindings/{binding_id}", status_code=204)
def delete_external_identity_binding(
    binding_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    binding = db.get(models.PrincipalExternalBinding, binding_id)
    if binding is None:
        raise HTTPException(404, "External identity binding not found")
    db.delete(binding)
    db.commit()
    return Response(status_code=204)


@router.get(
    "/principals/{principal_id}/effective",
    response_model=schemas.EffectivePrincipalOut,
)
def effective_principal(
    principal_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    principal = db.get(models.Principal, principal_id)
    if principal is None:
        raise HTTPException(404, "Principal not found")

    outbound, inbound = service.principal_membership_maps(db)
    ancestor_ids = service.ancestor_group_ids(principal.id, outbound)
    descendant_ids = (
        service.descendant_member_ids(principal.id, inbound)
        if principal.kind == "group"
        else set()
    )
    related_ids = ancestor_ids | descendant_ids
    related = []
    if related_ids:
        related = list(
            db.scalars(
                select(models.Principal).where(
                    models.Principal.id.in_(related_ids)
                )
            ).all()
        )
    by_id = {entry.id: entry for entry in related}

    def ref(entry: models.Principal) -> dict:
        return {
            "id": entry.id,
            "kind": entry.kind,
            "name": entry.name,
            "archived": entry.archived,
        }

    try:
        roles = service.effective_context_roles(db, principal.id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc

    return {
        "principal": ref(principal),
        "ancestor_groups": [
            ref(by_id[entry_id])
            for entry_id in sorted(
                ancestor_ids,
                key=lambda value: by_id[value].name.lower(),
            )
            if entry_id in by_id
        ],
        "descendant_members": [
            ref(by_id[entry_id])
            for entry_id in sorted(
                descendant_ids,
                key=lambda value: by_id[value].name.lower(),
            )
            if entry_id in by_id
        ],
        "context_roles": roles,
    }


@router.get("/principal-relations", response_model=list[schemas.PrincipalRelationOut])
def list_principal_relations(db: Session = Depends(get_db)):
    rows = list(
        db.scalars(
            select(models.PrincipalRelation).order_by(
                models.PrincipalRelation.relation_type
            )
        ).all()
    )
    return [
        {
            "id": row.id,
            "from_principal_id": row.from_principal_id,
            "to_principal_id": row.to_principal_id,
            "relation_type": row.relation_type,
            "properties": row.properties or {},
        }
        for row in rows
    ]


@router.post(
    "/principals/{from_principal_id}/relations",
    response_model=schemas.PrincipalRelationOut,
    status_code=201,
)
def create_principal_relation(
    from_principal_id: uuid.UUID,
    payload: schemas.PrincipalRelationCreate,
    db: Session = Depends(get_db),
):
    source = db.get(models.Principal, from_principal_id)
    target = db.get(models.Principal, payload.to_principal_id)
    if source is None or target is None:
        raise HTTPException(404, "Principal not found")
    if source.id == target.id:
        raise HTTPException(400, "A principal cannot relate to itself")

    if payload.relation_type == "member_of":
        if target.kind != "group":
            raise HTTPException(400, "member_of target must be a group")
        if service.principal_membership_would_cycle(db, source.id, target.id):
            raise HTTPException(400, "Group membership would create a cycle")

    existing = db.scalar(
        select(models.PrincipalRelation).where(
            models.PrincipalRelation.from_principal_id == source.id,
            models.PrincipalRelation.to_principal_id == target.id,
            models.PrincipalRelation.relation_type == payload.relation_type,
        )
    )
    if existing is not None:
        return {
            "id": existing.id,
            "from_principal_id": existing.from_principal_id,
            "to_principal_id": existing.to_principal_id,
            "relation_type": existing.relation_type,
            "properties": existing.properties or {},
        }

    relation = models.PrincipalRelation(
        from_principal_id=source.id,
        to_principal_id=target.id,
        relation_type=payload.relation_type,
        properties=payload.properties,
    )
    db.add(relation)
    db.commit()
    db.refresh(relation)
    return {
        "id": relation.id,
        "from_principal_id": relation.from_principal_id,
        "to_principal_id": relation.to_principal_id,
        "relation_type": relation.relation_type,
        "properties": relation.properties or {},
    }


@router.delete("/principal-relations/{relation_id}", status_code=204)
def delete_principal_relation(
    relation_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    relation = db.get(models.PrincipalRelation, relation_id)
    if relation is None:
        raise HTTPException(404, "Principal relation not found")
    db.delete(relation)
    db.commit()
    return Response(status_code=204)


@router.get(
    "/contexts/{context_id}/principals",
    response_model=list[schemas.ContextPrincipalRelationOut],
)
def list_context_principals(
    context_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    rows = list(
        db.scalars(
            select(models.ContextPrincipalRelation)
            .where(models.ContextPrincipalRelation.context_id == context_id)
            .options(
                selectinload(models.ContextPrincipalRelation.principal)
                .selectinload(models.Principal.external_bindings)
            )
        ).all()
    )
    return [
        {
            "id": row.id,
            "context_id": row.context_id,
            "principal_id": row.principal_id,
            "relation_type": row.relation_type,
            "properties": row.properties or {},
            "principal": row.principal,
        }
        for row in rows
    ]


@router.post(
    "/contexts/{context_id}/principals",
    response_model=schemas.ContextPrincipalRelationOut,
    status_code=201,
)
def add_context_principal(
    context_id: uuid.UUID,
    payload: schemas.ContextPrincipalCreate,
    db: Session = Depends(get_db),
):
    context = db.get(models.Context, context_id)
    principal = db.scalar(
        _principal_query().where(models.Principal.id == payload.principal_id)
    )
    if context is None or principal is None:
        raise HTTPException(404, "Context or principal not found")
    existing = db.scalar(
        select(models.ContextPrincipalRelation).where(
            models.ContextPrincipalRelation.context_id == context.id,
            models.ContextPrincipalRelation.principal_id == principal.id,
            models.ContextPrincipalRelation.relation_type == payload.relation_type,
        )
    )
    if existing is not None:
        return {
            "id": existing.id,
            "context_id": existing.context_id,
            "principal_id": existing.principal_id,
            "relation_type": existing.relation_type,
            "properties": existing.properties or {},
            "principal": principal,
        }

    relation = models.ContextPrincipalRelation(
        context_id=context.id,
        principal_id=principal.id,
        relation_type=payload.relation_type,
        properties=payload.properties,
    )
    db.add(relation)
    db.commit()
    db.refresh(relation)
    return {
        "id": relation.id,
        "context_id": relation.context_id,
        "principal_id": relation.principal_id,
        "relation_type": relation.relation_type,
        "properties": relation.properties or {},
        "principal": principal,
    }


@router.delete("/context-principal-relations/{relation_id}", status_code=204)
def delete_context_principal(
    relation_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    relation = db.get(models.ContextPrincipalRelation, relation_id)
    if relation is None:
        raise HTTPException(404, "Context/principal relation not found")
    db.delete(relation)
    db.commit()
    return Response(status_code=204)


@router.get("/tree", response_model=list[schemas.TreeNode])
def tree(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    return service.build_tree(db, sprint_date)


def _parse_facet_args(
    *,
    context_path: str | None,
    context_ids: str | None,
    principal_ids: str | None,
    tag_ids: str | None,
    states: str | None,
    types: str | None,
) -> dict:
    try:
        return {
            "context_path_ids": service.parse_uuid_csv(context_path),
            "context_ids": service.parse_uuid_csv(context_ids),
            "principal_ids": service.parse_uuid_csv(principal_ids),
            "tag_ids": service.parse_uuid_csv(tag_ids),
            "states": service.parse_str_csv(states),
            "types": service.parse_str_csv(types),
        }
    except ValueError as exc:
        raise HTTPException(400, "Invalid facet id") from exc


@router.get("/items", response_model=list[schemas.ItemOut])
def list_items(
    context_path: str | None = None,
    tag_id: uuid.UUID | None = None,
    principal_id: uuid.UUID | None = None,
    principal_relation_type: str | None = None,
    state: str | None = None,
    inbox: bool = False,
    sprint: bool = False,
    sprint_date: date | None = None,
    has_review: bool = False,
    has_principal: bool = False,
    operational: bool = False,
    operational_view: str | None = None,
    q: str | None = None,
    context_ids: str | None = None,
    principal_ids: str | None = None,
    tag_ids: str | None = None,
    states: str | None = None,
    types: str | None = None,
    db: Session = Depends(get_db),
):
    facet_args = _parse_facet_args(
        context_path=context_path,
        context_ids=context_ids,
        principal_ids=principal_ids,
        tag_ids=tag_ids,
        states=states,
        types=types,
    )
    try:
        items = service.filtered_items(
            db,
            tag_id=tag_id,
            principal_id=principal_id,
            principal_relation_type=principal_relation_type,
            state=state,
            inbox=inbox,
            sprint=sprint,
            sprint_date=sprint_date,
            has_review=has_review,
            has_principal=has_principal,
            operational=operational,
            operational_view=operational_view,
            q=q,
            **facet_args,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    item_ids = [item.id for item in items]
    memberships = service.sprint_membership_map(db, item_ids, sprint_date)
    return [service.serialize_item(item, memberships.get(item.id)) for item in items]


@router.get("/facets", response_model=schemas.FacetsOut)
def facets(
    context_path: str | None = None,
    tag_id: uuid.UUID | None = None,
    principal_id: uuid.UUID | None = None,
    principal_relation_type: str | None = None,
    state: str | None = None,
    inbox: bool = False,
    sprint: bool = False,
    sprint_date: date | None = None,
    has_review: bool = False,
    has_principal: bool = False,
    operational: bool = False,
    operational_view: str | None = None,
    q: str | None = None,
    context_ids: str | None = None,
    principal_ids: str | None = None,
    tag_ids: str | None = None,
    states: str | None = None,
    types: str | None = None,
    db: Session = Depends(get_db),
):
    facet_args = _parse_facet_args(
        context_path=context_path,
        context_ids=context_ids,
        principal_ids=principal_ids,
        tag_ids=tag_ids,
        states=states,
        types=types,
    )
    contexts = list(
        db.scalars(
            select(models.Context)
            .where(models.Context.archived.is_(False))
            .order_by(models.Context.kind, models.Context.name)
        ).all()
    )
    principals = list(
        db.scalars(
            select(models.Principal)
            .where(models.Principal.archived.is_(False))
            .order_by(models.Principal.kind, models.Principal.name)
        ).all()
    )
    tags = list(
        db.scalars(
            select(models.Tag)
            .where(models.Tag.archived.is_(False))
            .order_by(models.Tag.name)
        ).all()
    )
    try:
        return service.facet_snapshot(
            db,
            contexts=contexts,
            principals=principals,
            tags=tags,
            filter_kwargs={
                "tag_id": tag_id,
                "principal_id": principal_id,
                "principal_relation_type": principal_relation_type,
                "state": state,
                "inbox": inbox,
                "sprint": sprint,
                "sprint_date": sprint_date,
                "has_review": has_review,
                "has_principal": has_principal,
                "operational": operational,
                "operational_view": operational_view,
                "q": q,
                **facet_args,
            },
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/saved-views", response_model=list[schemas.SavedViewOut])
def list_saved_views(db: Session = Depends(get_db)):
    return list(
        db.scalars(
            select(models.SavedView)
            .where(models.SavedView.archived.is_(False))
            .order_by(models.SavedView.position, models.SavedView.name)
        ).all()
    )


@router.post("/saved-views", response_model=schemas.SavedViewOut, status_code=201)
def create_saved_view(
    payload: schemas.SavedViewCreate,
    db: Session = Depends(get_db),
):
    name = payload.name.strip()
    existing = db.scalar(
        select(models.SavedView).where(
            models.SavedView.name == name,
            models.SavedView.archived.is_(False),
        )
    )
    if existing is not None:
        raise HTTPException(409, "Saved view name already exists")

    last_position = db.scalar(
        select(models.SavedView.position)
        .where(models.SavedView.archived.is_(False))
        .order_by(models.SavedView.position.desc())
        .limit(1)
    )
    view = models.SavedView(
        name=name,
        filters=payload.filters,
        position=(last_position + 1) if last_position is not None else 0,
    )
    db.add(view)
    db.commit()
    db.refresh(view)
    return view


@router.patch("/saved-views/{view_id}", response_model=schemas.SavedViewOut)
def update_saved_view(
    view_id: uuid.UUID,
    payload: schemas.SavedViewUpdate,
    db: Session = Depends(get_db),
):
    view = db.get(models.SavedView, view_id)
    if view is None:
        raise HTTPException(404, "Saved view not found")

    if "name" in payload.model_fields_set and payload.name is not None:
        name = payload.name.strip()
        duplicate = db.scalar(
            select(models.SavedView).where(
                models.SavedView.id != view.id,
                models.SavedView.name == name,
                models.SavedView.archived.is_(False),
            )
        )
        if duplicate is not None:
            raise HTTPException(409, "Saved view name already exists")
        view.name = name
    if "filters" in payload.model_fields_set and payload.filters is not None:
        view.filters = payload.filters
    if "position" in payload.model_fields_set and payload.position is not None:
        view.position = payload.position
    if "archived" in payload.model_fields_set and payload.archived is not None:
        view.archived = payload.archived

    db.commit()
    db.refresh(view)
    return view


@router.delete("/saved-views/{view_id}", status_code=204)
def delete_saved_view(
    view_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    view = db.get(models.SavedView, view_id)
    if view is None:
        raise HTTPException(404, "Saved view not found")
    view.archived = True
    db.commit()
    return Response(status_code=204)


@router.post("/items", response_model=schemas.ItemOut, status_code=201)
def create_item(
    payload: schemas.ItemCreate,
    db: Session = Depends(get_db),
):
    item = models.Item(
        title=payload.title.strip(),
        description=payload.description,
        type=payload.type,
        state=payload.state,
        due_at=payload.due_at,
        review_after=payload.review_after,
    )
    try:
        contexts = service.get_contexts(db, payload.context_ids)
        tags = service.get_tags(db, payload.tag_ids)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    service.set_item_contexts(item, contexts)
    service.set_item_tags(item, tags)
    db.add(item)
    service.ensure_item_context_links(db, item)
    db.flush()
    service.record_item_event(
        db,
        item.id,
        "item.created",
        {
            "title": item.title,
            "type": item.type,
            "state": item.state,
            "contexts": [
                {
                    "id": str(context.id),
                    "name": context.name,
                    "kind": context.kind,
                }
                for context in service.item_contexts(item)
            ],
            "tags": [
                {"id": str(tag.id), "name": tag.name}
                for tag in service.item_tags(item)
            ],
        },
    )
    db.commit()
    item = db.scalar(service.item_query().where(models.Item.id == item.id))
    return service.serialize_item(item)


@router.post("/items/bulk", response_model=list[schemas.ItemOut])
def bulk_update_items(
    payload: schemas.BulkItemUpdate,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    item_ids = list(dict.fromkeys(payload.item_ids))
    items = list(
        db.scalars(
            service.item_query().where(models.Item.id.in_(item_ids))
        ).unique().all()
    )
    if len(items) != len(item_ids):
        raise HTTPException(400, "One or more items do not exist")

    add_context_ids = set(payload.add_context_ids)
    remove_context_ids = set(payload.remove_context_ids)
    if add_context_ids & remove_context_ids:
        raise HTTPException(400, "A context cannot be added and removed in one bulk action")

    add_tag_ids = set(payload.add_tag_ids)
    remove_tag_ids = set(payload.remove_tag_ids)
    if add_tag_ids & remove_tag_ids:
        raise HTTPException(400, "A tag cannot be added and removed in one bulk action")

    principal_keys: dict[tuple[uuid.UUID, str], str] = {}
    for mutation in payload.principal_mutations:
        key = (mutation.principal_id, mutation.relation_type)
        previous = principal_keys.get(key)
        if previous is not None and previous != mutation.operation:
            raise HTTPException(
                400,
                "A principal relation cannot be added and removed in one bulk action",
            )
        principal_keys[key] = mutation.operation

    try:
        add_contexts = service.get_contexts(db, list(add_context_ids))
        service.get_contexts(db, list(remove_context_ids))
        add_tags = service.get_tags(db, list(add_tag_ids))
        service.get_tags(db, list(remove_tag_ids))
        principals = service.get_principals(
            db,
            list({mutation.principal_id for mutation in payload.principal_mutations}),
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    add_context_map = {entry.id: entry for entry in add_contexts}
    add_tag_map = {entry.id: entry for entry in add_tags}
    principal_map = {entry.id: entry for entry in principals}

    sprint = None
    memberships: dict[uuid.UUID, models.SprintItem] = {}
    next_position = 0
    if payload.sprint is not None:
        try:
            sprint = service.get_or_create_sprint(db, sprint_date)
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

        membership_rows = list(
            db.scalars(
                select(models.SprintItem).where(
                    models.SprintItem.sprint_id == sprint.id,
                    models.SprintItem.item_id.in_(item_ids),
                )
            ).all()
        )
        memberships = {entry.item_id: entry for entry in membership_rows}
        last_position = db.scalar(
            select(models.SprintItem.position)
            .where(models.SprintItem.sprint_id == sprint.id)
            .order_by(models.SprintItem.position.desc())
            .limit(1)
        )
        next_position = (last_position + 1) if last_position is not None else 0

    for item in items:
        before = service.item_change_snapshot(item)

        current_contexts = {
            context.id: context for context in service.item_contexts(item)
        }
        for context_id in remove_context_ids:
            current_contexts.pop(context_id, None)
        current_contexts.update(add_context_map)
        service.set_item_contexts(item, list(current_contexts.values()))
        service.ensure_item_context_links(db, item)

        current_tags = {
            tag.id: tag for tag in service.item_tags(item)
        }
        for tag_id in remove_tag_ids:
            current_tags.pop(tag_id, None)
        current_tags.update(add_tag_map)
        service.set_item_tags(item, list(current_tags.values()))

        if payload.type is not None:
            item.type = payload.type
        if payload.state is not None:
            item.state = payload.state

        for mutation in payload.principal_mutations:
            existing = next(
                (
                    relation
                    for relation in item.principal_relations
                    if relation.principal_id == mutation.principal_id
                    and relation.relation_type == mutation.relation_type
                ),
                None,
            )
            if mutation.operation == "add" and existing is None:
                principal = principal_map[mutation.principal_id]
                item.principal_relations.append(
                    models.ItemPrincipalRelation(
                        principal=principal,
                        relation_type=mutation.relation_type,
                        properties={},
                    )
                )
                service.record_principal_item_event(
                    db,
                    item.id,
                    principal,
                    mutation.relation_type,
                    "added",
                )
            elif mutation.operation == "remove" and existing is not None:
                principal = principal_map[mutation.principal_id]
                item.principal_relations.remove(existing)
                service.record_principal_item_event(
                    db,
                    item.id,
                    principal,
                    mutation.relation_type,
                    "removed",
                )

        if payload.sprint is not None and sprint is not None:
            membership = memberships.get(item.id)
            if payload.sprint.included:
                if membership is None:
                    membership = models.SprintItem(
                        sprint_id=sprint.id,
                        item_id=item.id,
                        kind=payload.sprint.kind,
                        position=next_position,
                    )
                    db.add(membership)
                    memberships[item.id] = membership
                    next_position += 1
                    service.record_item_event(
                        db,
                        item.id,
                        "sprint.added",
                        {
                            "date": sprint.date,
                            "kind": payload.sprint.kind,
                        },
                    )
                elif membership.kind != payload.sprint.kind:
                    old_kind = membership.kind
                    membership.kind = payload.sprint.kind
                    service.record_item_event(
                        db,
                        item.id,
                        "sprint.kind_changed",
                        {
                            "date": sprint.date,
                            "from": old_kind,
                            "to": payload.sprint.kind,
                        },
                    )
            elif membership is not None:
                service.record_item_event(
                    db,
                    item.id,
                    "sprint.removed",
                    {
                        "date": sprint.date,
                        "kind": membership.kind,
                    },
                )
                db.delete(membership)
                memberships.pop(item.id, None)

        service.record_item_changes(db, item, before)

    db.commit()

    refreshed = list(
        db.scalars(
            service.item_query().where(models.Item.id.in_(item_ids))
        ).unique().all()
    )
    sprint_memberships = service.sprint_membership_map(
        db,
        item_ids,
        sprint_date,
    )
    by_id = {item.id: item for item in refreshed}
    return [
        service.serialize_item(by_id[item_id], sprint_memberships.get(item_id))
        for item_id in item_ids
    ]


@router.post("/items/bundle", response_model=schemas.ItemOut, status_code=201)
def create_bundle(
    payload: schemas.BundleCreate,
    db: Session = Depends(get_db),
):
    item_ids = list(dict.fromkeys(payload.item_ids))
    if len(item_ids) < 2:
        raise HTTPException(400, "A bundle needs at least two distinct items")

    items = list(
        db.scalars(
            service.item_query().where(models.Item.id.in_(item_ids))
        ).unique().all()
    )
    if len(items) != len(item_ids):
        raise HTTPException(400, "One or more items do not exist")

    context_sets = [
        {context.id: context for context in service.item_contexts(item)}
        for item in items
    ]
    common_context_ids = set(context_sets[0])
    for values in context_sets[1:]:
        common_context_ids &= set(values)

    bundle = models.Item(
        title=payload.title.strip(),
        description="",
        type="process",
        state="open",
    )
    service.set_item_contexts(
        bundle,
        [
            context_sets[0][context_id]
            for context_id in common_context_ids
        ],
    )

    db.add(bundle)
    service.ensure_item_context_links(db, bundle)
    db.flush()

    service.record_item_event(
        db,
        bundle.id,
        "bundle.created",
        {
            "title": bundle.title,
            "children": [
                {
                    "id": str(item.id),
                    "title": item.title,
                    "type": item.type,
                }
                for item in items
            ],
        },
    )

    for item in items:
        db.add(
            models.ItemRelation(
                from_item_id=item.id,
                to_item_id=bundle.id,
                type="part_of",
            )
        )
        service.record_relation_event(
            db,
            item_id=item.id,
            relation_type="part_of",
            direction="outgoing",
            other_item=bundle,
            operation="added",
        )
        service.record_relation_event(
            db,
            item_id=bundle.id,
            relation_type="part_of",
            direction="incoming",
            other_item=item,
            operation="added",
        )

    db.commit()
    bundle = db.scalar(service.item_query().where(models.Item.id == bundle.id))
    return service.serialize_item(bundle)


@router.get("/items/{item_id}", response_model=schemas.ItemOut)
def get_item(
    item_id: uuid.UUID,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    item = db.scalar(service.item_query().where(models.Item.id == item_id))
    if item is None:
        raise HTTPException(404, "Item not found")
    membership = service.sprint_membership_map(
        db, [item.id], sprint_date
    ).get(item.id)
    return service.serialize_item(item, membership)


@router.get(
    "/items/{item_id}/history",
    response_model=list[schemas.ItemEventOut],
)
def get_item_history(
    item_id: uuid.UUID,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    if db.get(models.Item, item_id) is None:
        raise HTTPException(404, "Item not found")

    safe_limit = max(1, min(limit, 500))
    events = list(
        db.scalars(
            select(models.ItemEvent)
            .where(models.ItemEvent.item_id == item_id)
            .options(selectinload(models.ItemEvent.actor))
            .order_by(
                models.ItemEvent.created_at.desc(),
                models.ItemEvent.id.desc(),
            )
            .limit(safe_limit)
        ).all()
    )
    return [
        {
            "id": event.id,
            "item_id": event.item_id,
            "event_type": event.event_type,
            "data": event.data or {},
            "actor_principal_id": event.actor_principal_id,
            "actor_name": event.actor.name if event.actor else None,
            "created_at": event.created_at,
        }
        for event in events
    ]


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

    before = service.item_change_snapshot(item)
    fields = payload.model_fields_set
    for field in ["title", "description", "type", "state", "due_at", "review_after"]:
        if field in fields:
            value = getattr(payload, field)
            if field == "title":
                if value is None:
                    raise HTTPException(400, "title cannot be null")
                value = value.strip()
            setattr(item, field, value)

    try:
        if "context_ids" in fields:
            service.set_item_contexts(
                item,
                service.get_contexts(db, payload.context_ids or []),
            )
        if "tag_ids" in fields:
            service.set_item_tags(
                item,
                service.get_tags(db, payload.tag_ids or []),
            )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

    service.ensure_item_context_links(db, item)
    service.record_item_changes(db, item, before)
    db.commit()
    item = db.scalar(service.item_query().where(models.Item.id == item.id))
    membership = service.sprint_membership_map(
        db, [item.id], sprint_date
    ).get(item.id)
    return service.serialize_item(item, membership)


@router.post(
    "/items/{item_id}/principals",
    response_model=schemas.ItemPrincipalRelationOut,
    status_code=201,
)
def add_item_principal(
    item_id: uuid.UUID,
    payload: schemas.PrincipalEdgeCreate,
    db: Session = Depends(get_db),
):
    item = db.get(models.Item, item_id)
    principal = db.scalar(
        _principal_query().where(models.Principal.id == payload.principal_id)
    )
    if item is None or principal is None:
        raise HTTPException(404, "Item or principal not found")

    existing = db.scalar(
        select(models.ItemPrincipalRelation).where(
            models.ItemPrincipalRelation.item_id == item.id,
            models.ItemPrincipalRelation.principal_id == principal.id,
            models.ItemPrincipalRelation.relation_type == payload.relation_type,
        )
    )
    if existing is not None:
        return {
            "id": existing.id,
            "relation_type": existing.relation_type,
            "properties": existing.properties or {},
            "principal": principal,
        }

    relation = models.ItemPrincipalRelation(
        item_id=item.id,
        principal_id=principal.id,
        relation_type=payload.relation_type,
        properties=payload.properties,
    )
    db.add(relation)
    service.record_principal_item_event(
        db,
        item.id,
        principal,
        payload.relation_type,
        "added",
    )
    db.commit()
    db.refresh(relation)
    return {
        "id": relation.id,
        "relation_type": relation.relation_type,
        "properties": relation.properties or {},
        "principal": principal,
    }


@router.delete("/item-principal-relations/{relation_id}", status_code=204)
def delete_item_principal(
    relation_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    relation = db.scalar(
        select(models.ItemPrincipalRelation)
        .where(models.ItemPrincipalRelation.id == relation_id)
        .options(selectinload(models.ItemPrincipalRelation.principal))
    )
    if relation is None:
        raise HTTPException(404, "Item/principal relation not found")
    service.record_principal_item_event(
        db,
        relation.item_id,
        relation.principal,
        relation.relation_type,
        "removed",
    )
    db.delete(relation)
    db.commit()
    return Response(status_code=204)


@router.get("/items/{item_id}/relations", response_model=schemas.ItemRelationsOut)
def get_item_relations(
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
):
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


@router.post(
    "/items/{item_id}/relations",
    response_model=schemas.RelationItemOut,
    status_code=201,
)
def create_item_relation(
    item_id: uuid.UUID,
    payload: schemas.ItemRelationCreate,
    db: Session = Depends(get_db),
):
    current = db.get(models.Item, item_id)
    target = db.get(models.Item, payload.target_item_id)
    if current is None or target is None:
        raise HTTPException(404, "Item not found")
    if current.id == target.id:
        raise HTTPException(400, "An item cannot relate to itself")

    if payload.direction == "outgoing":
        from_item_id, to_item_id = current.id, target.id
    else:
        from_item_id, to_item_id = target.id, current.id

    # related is semantically symmetric; keep one canonical stored edge.
    if payload.relation_type == "related" and str(from_item_id) > str(to_item_id):
        from_item_id, to_item_id = to_item_id, from_item_id

    if service.item_relation_would_cycle(
        db,
        from_item_id,
        to_item_id,
        payload.relation_type,
    ):
        raise HTTPException(400, "Item relation would create a cycle")

    relation = db.scalar(
        select(models.ItemRelation).where(
            models.ItemRelation.from_item_id == from_item_id,
            models.ItemRelation.to_item_id == to_item_id,
            models.ItemRelation.type == payload.relation_type,
        )
    )
    if relation is None:
        relation = models.ItemRelation(
            from_item_id=from_item_id,
            to_item_id=to_item_id,
            type=payload.relation_type,
        )
        db.add(relation)

        from_item = current if current.id == from_item_id else target
        to_item = target if target.id == to_item_id else current
        service.record_relation_event(
            db,
            item_id=from_item.id,
            relation_type=payload.relation_type,
            direction="outgoing",
            other_item=to_item,
            operation="added",
        )
        service.record_relation_event(
            db,
            item_id=to_item.id,
            relation_type=payload.relation_type,
            direction="incoming",
            other_item=from_item,
            operation="added",
        )

        db.commit()
        db.refresh(relation)

    direction = "outgoing" if relation.from_item_id == current.id else "incoming"
    return {
        "relation_id": relation.id,
        "relation_type": relation.type,
        "direction": direction,
        "item_id": target.id,
        "title": target.title,
        "type": target.type,
        "state": target.state,
    }


@router.delete("/item-relations/{relation_id}", status_code=204)
def delete_item_relation(
    relation_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    relation = db.scalar(
        select(models.ItemRelation)
        .where(models.ItemRelation.id == relation_id)
        .options(
            selectinload(models.ItemRelation.from_item),
            selectinload(models.ItemRelation.to_item),
        )
    )
    if relation is None:
        raise HTTPException(404, "Item relation not found")

    service.record_relation_event(
        db,
        item_id=relation.from_item_id,
        relation_type=relation.type,
        direction="outgoing",
        other_item=relation.to_item,
        operation="removed",
    )
    service.record_relation_event(
        db,
        item_id=relation.to_item_id,
        relation_type=relation.type,
        direction="incoming",
        other_item=relation.from_item,
        operation="removed",
    )
    db.delete(relation)
    db.commit()
    return Response(status_code=204)


@router.post(
    "/items/{parent_id}/children",
    response_model=schemas.ItemOut,
    status_code=201,
)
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
    service.set_item_contexts(child, list(service.item_contexts(parent)))
    db.add(child)
    service.ensure_item_context_links(db, child)
    db.flush()

    service.record_item_event(
        db,
        child.id,
        "item.created",
        {
            "title": child.title,
            "type": child.type,
            "state": child.state,
            "contexts": [
                {
                    "id": str(context.id),
                    "name": context.name,
                    "kind": context.kind,
                }
                for context in service.item_contexts(child)
            ],
            "created_from_parent": {
                "id": str(parent.id),
                "title": parent.title,
            },
        },
    )

    db.add(
        models.ItemRelation(
            from_item_id=child.id,
            to_item_id=parent.id,
            type="part_of",
        )
    )
    service.record_relation_event(
        db,
        item_id=child.id,
        relation_type="part_of",
        direction="outgoing",
        other_item=parent,
        operation="added",
    )
    service.record_relation_event(
        db,
        item_id=parent.id,
        relation_type="part_of",
        direction="incoming",
        other_item=child,
        operation="added",
    )
    db.commit()

    child = db.scalar(service.item_query().where(models.Item.id == child.id))
    return service.serialize_item(child)


def _writable_sprint(
    db: Session,
    sprint_date: date | None,
) -> models.Sprint:
    try:
        return service.get_or_create_sprint(db, sprint_date)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/sprints", response_model=list[schemas.SprintSummaryOut])
def list_sprints(
    limit: int = 30,
    db: Session = Depends(get_db),
):
    safe_limit = max(1, min(limit, 365))
    rows = list(
        db.scalars(
            service.sprint_with_items_query()
            .order_by(models.Sprint.date.desc())
            .limit(safe_limit)
        ).unique().all()
    )
    return [service.sprint_summary(row) for row in rows]


@router.get("/sprint/review", response_model=schemas.SprintReviewOut)
def sprint_review(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = sprint_date or service.local_today()
    previous = service.previous_sprint(db, target_date)
    if previous is None:
        return {"candidates": []}

    previous = db.scalar(
        service.sprint_with_items_query().where(models.Sprint.id == previous.id)
    )
    current = service.sprint_for_date(db, target_date)
    existing = set()
    if current is not None:
        existing = set(
            db.scalars(
                select(models.SprintItem.item_id).where(
                    models.SprintItem.sprint_id == current.id
                )
            ).all()
        )

    candidates = []
    for entry in sorted(previous.items, key=lambda value: value.position):
        if entry.item.id in existing:
            continue
        if entry.item.state in {"done", "cancelled", "archived"}:
            continue
        candidates.append(
            {
                "item_id": entry.item.id,
                "title": entry.item.title,
                "type": entry.item.type,
                "state": entry.item.state,
                "kind": entry.kind,
                "position": entry.position,
                "source_sprint_date": previous.date,
            }
        )

    return {
        "previous_date": previous.date,
        "previous_state": previous.state,
        "candidates": candidates,
    }


@router.post("/sprint/close", response_model=schemas.SprintSummaryOut)
def close_sprint(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = sprint_date or service.local_today()
    sprint = db.scalar(
        service.sprint_with_items_query().where(
            models.Sprint.date == target_date
        )
    )
    if sprint is None:
        raise HTTPException(404, "Sprint not found")

    if sprint.state != "closed":
        for entry in sprint.items:
            if entry.item.state in {"done", "cancelled", "archived"}:
                entry.review_outcome = "done"
            elif entry.review_outcome != "carry_over":
                entry.review_outcome = "pool"
        sprint.state = "closed"
        sprint.closed_at = datetime.now(timezone.utc)
        db.commit()

    return service.sprint_summary(sprint)


@router.post("/sprint/reopen", response_model=schemas.SprintSummaryOut)
def reopen_sprint(
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = sprint_date or service.local_today()
    sprint = db.scalar(
        service.sprint_with_items_query().where(
            models.Sprint.date == target_date
        )
    )
    if sprint is None:
        raise HTTPException(404, "Sprint not found")

    sprint.state = "open"
    sprint.closed_at = None
    db.commit()
    return service.sprint_summary(sprint)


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

    sprint = _writable_sprint(db, sprint_date)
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
            service.record_item_event(
                db,
                item.id,
                "sprint.added",
                {
                    "date": sprint.date,
                    "kind": payload.kind,
                },
            )
        elif membership.kind != payload.kind:
            old_kind = membership.kind
            membership.kind = payload.kind
            service.record_item_event(
                db,
                item.id,
                "sprint.kind_changed",
                {
                    "date": sprint.date,
                    "from": old_kind,
                    "to": payload.kind,
                },
            )
    elif membership is not None:
        service.record_item_event(
            db,
            item.id,
            "sprint.removed",
            {
                "date": sprint.date,
                "kind": membership.kind,
            },
        )
        db.delete(membership)

    db.commit()
    return service.serialize_item(
        item,
        payload.kind if payload.included else None,
    )


@router.put("/sprint/order")
def set_sprint_order(
    payload: schemas.SprintOrder,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    sprint = _writable_sprint(db, sprint_date)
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
    payload: schemas.SprintCarryOver | None = None,
    sprint_date: date | None = None,
    db: Session = Depends(get_db),
):
    target_date = sprint_date or service.local_today()
    previous = service.previous_sprint(db, target_date)
    if previous is None:
        return {"copied": 0}

    current = _writable_sprint(db, target_date)
    existing = set(
        db.scalars(
            select(models.SprintItem.item_id).where(
                models.SprintItem.sprint_id == current.id
            )
        ).all()
    )
    previous_items = list(
        db.scalars(
            select(models.SprintItem)
            .where(models.SprintItem.sprint_id == previous.id)
            .options(selectinload(models.SprintItem.item))
            .order_by(models.SprintItem.position)
        ).all()
    )

    selected_ids = None
    if payload is not None and payload.item_ids is not None:
        selected_ids = set(payload.item_ids)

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
        if selected_ids is not None and item.id not in selected_ids:
            continue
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
        previous_item.review_outcome = "carry_over"
        service.record_item_event(
            db,
            item.id,
            "sprint.carried_over",
            {
                "from_date": previous.date,
                "to_date": current.date,
                "kind": previous_item.kind,
            },
        )
        existing.add(item.id)
        next_position += 1
        copied += 1

    db.commit()
    return {"copied": copied}
