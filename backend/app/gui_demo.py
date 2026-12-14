from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import models, service
from .config import settings
from .db import SessionLocal


RESET_ORDER = [
    models.SprintItem,
    models.ItemEvent,
    models.ItemRelation,
    models.ItemPrincipalRelation,
    models.ItemTag,
    models.ItemContext,
    models.ContextPrincipalRelation,
    models.PrincipalRelation,
    models.PrincipalExternalBinding,
    models.Item,
    models.Sprint,
    models.SavedView,
    models.SourceObject,
    models.Source,
    models.ContextRelation,
    models.Principal,
    models.Tag,
    models.Context,
]


def _context(db: Session, kind: str, name: str) -> models.Context:
    value = db.scalar(
        select(models.Context).where(
            models.Context.kind == kind,
            models.Context.name == name,
        )
    )
    if value is None:
        raise RuntimeError(f"Missing demo context: {kind}/{name}")
    return value


def _create_tag(db: Session, name: str) -> models.Tag:
    tag = models.Tag(name=name, slug=service.unique_tag_slug(db, name))
    db.add(tag)
    db.flush()
    return tag


def _create_principal(
    db: Session,
    kind: str,
    name: str,
    description: str = "",
) -> models.Principal:
    principal = models.Principal(
        kind=kind,
        slug=service.unique_principal_slug(db, kind, name),
        name=name,
        description=description,
    )
    db.add(principal)
    db.flush()
    return principal


def _create_item(
    db: Session,
    *,
    title: str,
    item_type: str = "action",
    state: str = "open",
    description: str = "",
    contexts: list[models.Context] | None = None,
    tags: list[models.Tag] | None = None,
    due_offset: int | None = None,
    review_offset: int | None = None,
) -> models.Item:
    today = service.local_today()
    item = models.Item(
        title=title,
        description=description,
        type=item_type,
        state=state,
        due_at=(today + timedelta(days=due_offset)) if due_offset is not None else None,
        review_after=(
            today + timedelta(days=review_offset)
            if review_offset is not None
            else None
        ),
    )
    service.set_item_contexts(item, contexts or [])
    service.set_item_tags(item, tags or [])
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
            "demo": True,
        },
    )
    return item


def _assign_principal(
    db: Session,
    item: models.Item,
    principal: models.Principal,
    relation_type: str,
) -> None:
    db.add(
        models.ItemPrincipalRelation(
            item_id=item.id,
            principal_id=principal.id,
            relation_type=relation_type,
            properties={},
        )
    )
    service.record_principal_item_event(
        db,
        item.id,
        principal,
        relation_type,
        "added",
    )


def _relate(
    db: Session,
    source: models.Item,
    target: models.Item,
    relation_type: str,
) -> None:
    db.add(
        models.ItemRelation(
            from_item_id=source.id,
            to_item_id=target.id,
            type=relation_type,
        )
    )
    service.record_relation_event(
        db,
        item_id=source.id,
        relation_type=relation_type,
        direction="outgoing",
        other_item=target,
        operation="added",
    )
    service.record_relation_event(
        db,
        item_id=target.id,
        relation_type=relation_type,
        direction="incoming",
        other_item=source,
        operation="added",
    )


def reset_demo_data(db: Session) -> dict:
    if not settings.imp_allow_demo_reset:
        raise RuntimeError(
            "Demo reset is disabled. Set IMP_ALLOW_DEMO_RESET=true for this command."
        )

    for model in RESET_ORDER:
        db.execute(delete(model))
    db.commit()

    service.seed_defaults(db)

    fkm = _context(db, "organisation", "FKM")
    it = _context(db, "function", "IT")
    strategy = _context(db, "function", "Strategie")
    infosec = _context(db, "topic", "Informationssicherheit")
    ai = _context(db, "topic", "KI")

    security = _create_tag(db, "Security")
    ki = _create_tag(db, "KI")
    kunde = _create_tag(db, "Kunde")
    review = _create_tag(db, "Review")

    alex = _create_principal(
        db,
        "person",
        "Alex",
        "Demo-Person für GUI-Abnahme",
    )
    einkauf = _create_principal(
        db,
        "group",
        "Einkauf Team",
        "Demo-Gruppe",
    )
    leitung = _create_principal(
        db,
        "group",
        "Leitung",
        "Übergeordnete Demo-Gruppe",
    )

    db.add_all(
        [
            models.PrincipalRelation(
                from_principal_id=alex.id,
                to_principal_id=einkauf.id,
                relation_type="member_of",
                properties={},
            ),
            models.PrincipalRelation(
                from_principal_id=einkauf.id,
                to_principal_id=leitung.id,
                relation_type="member_of",
                properties={},
            ),
            models.ContextPrincipalRelation(
                context_id=fkm.id,
                principal_id=leitung.id,
                relation_type="viewer",
                properties={},
            ),
            models.ContextPrincipalRelation(
                context_id=it.id,
                principal_id=einkauf.id,
                relation_type="member",
                properties={},
            ),
        ]
    )

    inbox_customer = _create_item(
        db,
        title="Kundenanfrage Werkstoff prüfen",
        item_type="idea",
        description="Ungeordnete Anfrage aus dem Posteingang.",
        tags=[kunde],
    )
    inbox_automation = _create_item(
        db,
        title="Idee: Angebotscheck automatisieren",
        item_type="idea",
        description="Noch ohne Context – bewusst für den Inbox-Test.",
    )

    vpn = _create_item(
        db,
        title="VPN-Konfiguration prüfen",
        item_type="action",
        state="open",
        description="Remote-Access-Regeln gegen aktuellen Sicherheitsstandard prüfen.",
        contexts=[fkm, it, infosec],
        tags=[security, review],
        due_offset=0,
    )
    before = service.item_change_snapshot(vpn)
    vpn.state = "active"
    service.record_item_changes(db, vpn, before)
    _assign_principal(db, vpn, alex, "responsible")

    tisax = _create_item(
        db,
        title="TISAX Maßnahmenpaket",
        item_type="process",
        description="Demo-Vorgang mit Teilaufgaben, Blockierung und Historie.",
        contexts=[fkm, it, infosec],
        tags=[security],
    )
    remote_policy = _create_item(
        db,
        title="Richtlinie Remote Access finalisieren",
        item_type="action",
        contexts=[fkm, it, infosec],
        tags=[security],
    )
    supplier_access = _create_item(
        db,
        title="Lieferantenzugänge prüfen",
        item_type="action",
        contexts=[fkm, it, infosec],
        tags=[security],
    )
    blocker = _create_item(
        db,
        title="Freigabe IT-Leitung einholen",
        item_type="commitment",
        contexts=[fkm, it, infosec],
        due_offset=1,
    )
    _relate(db, remote_policy, tisax, "part_of")
    _relate(db, supplier_access, tisax, "part_of")
    _relate(db, blocker, supplier_access, "blocks")
    service.record_item_event(
        db,
        tisax.id,
        "bundle.created",
        {
            "title": tisax.title,
            "children": [
                {"id": str(remote_policy.id), "title": remote_policy.title},
                {"id": str(supplier_access.id), "title": supplier_access.title},
            ],
            "demo": True,
        },
    )

    delegated = _create_item(
        db,
        title="Lieferantenfreigabe nachfassen",
        item_type="waiting",
        contexts=[fkm, it, infosec],
        tags=[kunde],
        review_offset=0,
    )
    _assign_principal(db, delegated, einkauf, "delegated_to")
    _assign_principal(db, delegated, alex, "waiting_for")

    overdue = _create_item(
        db,
        title="Offene Auditabweichung schließen",
        item_type="commitment",
        contexts=[fkm, it, infosec],
        tags=[security],
        due_offset=-2,
    )
    _assign_principal(db, overdue, alex, "responsible")

    ai_poc = _create_item(
        db,
        title="KI-PoC bewerten",
        item_type="action",
        contexts=[fkm, strategy, ai],
        tags=[ki, review],
        due_offset=3,
    )
    _assign_principal(db, ai_poc, leitung, "participant")

    previous_open = _create_item(
        db,
        title="Review vom Vortag übernehmen",
        item_type="action",
        contexts=[fkm, strategy, ai],
        tags=[review],
    )

    today = service.local_today()
    yesterday = today - timedelta(days=1)

    previous_sprint = models.Sprint(
        date=yesterday,
        state="closed",
        closed_at=datetime.now(timezone.utc),
    )
    current_sprint = models.Sprint(date=today, state="open")
    db.add_all([previous_sprint, current_sprint])
    db.flush()

    db.add(
        models.SprintItem(
            sprint_id=previous_sprint.id,
            item_id=previous_open.id,
            kind="focus",
            position=0,
            review_outcome="pool",
        )
    )
    db.add_all(
        [
            models.SprintItem(
                sprint_id=current_sprint.id,
                item_id=vpn.id,
                kind="focus",
                position=0,
            ),
            models.SprintItem(
                sprint_id=current_sprint.id,
                item_id=ai_poc.id,
                kind="optional",
                position=1,
            ),
        ]
    )
    service.record_item_event(
        db,
        vpn.id,
        "sprint.added",
        {"date": today, "kind": "focus", "demo": True},
    )
    service.record_item_event(
        db,
        ai_poc.id,
        "sprint.added",
        {"date": today, "kind": "optional", "demo": True},
    )

    db.add(
        models.SavedView(
            name="FKM IT offen",
            filters={
                "base_filters": {},
                "base_label": "Alle",
                "facets": {
                    "q": "",
                    "context_ids": [str(fkm.id), str(it.id)],
                    "principal_ids": [],
                    "tag_ids": [],
                    "states": ["open", "active"],
                    "types": [],
                },
            },
            position=0,
        )
    )

    db.commit()

    return {
        "date": str(today),
        "items": 10,
        "inbox_items": [inbox_customer.title, inbox_automation.title],
        "principals": [alex.name, einkauf.name, leitung.name],
        "sprint": {
            "focus": vpn.title,
            "optional": ai_poc.title,
            "review_candidate": previous_open.title,
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="IMP GUI demo data utility")
    parser.add_argument("command", choices=["reset"])
    args = parser.parse_args()

    if args.command == "reset":
        with SessionLocal() as db:
            result = reset_demo_data(db)
        print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
