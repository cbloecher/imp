from datetime import timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.service import local_today


def by_name(entries, name, kind=None):
    return next(
        entry
        for entry in entries
        if entry["name"] == name and (kind is None or entry.get("kind") == kind)
    )


def find_node(nodes, text):
    return next(node for node in nodes if node["text"] == text)


def contexts_by_kind(item, kind):
    return [entry for entry in item["contexts"] if entry["kind"] == kind]


def test_imp_vertical_slice():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        contexts = client.get("/api/contexts").json()
        fkm = by_name(contexts, "FKM", "organisation")
        other_org = by_name(contexts, "Sonstige", "organisation")
        other_function = by_name(contexts, "Sonstige", "function")
        other_topic = by_name(contexts, "Sonstige", "topic")
        assert other_org["is_fallback"]
        assert other_function["is_fallback"]
        assert other_topic["is_fallback"]

        tree = client.get("/api/tree").json()[0]
        sonstige_org = find_node(tree["children"], "Sonstige")
        assert sonstige_org["count"] == 0
        fkm_node = find_node(tree["children"], "FKM")
        sonstige_function = find_node(fkm_node["children"], "Sonstige")
        assert find_node(sonstige_function["children"], "Sonstige")

        new_function = client.post(
            "/api/contexts",
            json={"kind": "function", "name": "Einkauf"},
        )
        assert new_function.status_code == 201
        einkauf = new_function.json()

        context_edge = client.post(
            "/api/context-relations",
            json={
                "parent_id": fkm["id"],
                "child_id": einkauf["id"],
                "relation_type": "contains",
            },
        )
        assert context_edge.status_code == 201

        tree = client.get("/api/tree").json()[0]
        fkm_node = find_node(tree["children"], "FKM")
        einkauf_node = find_node(fkm_node["children"], "Einkauf")
        assert einkauf_node["count"] == 0
        assert find_node(einkauf_node["children"], "Sonstige")

        item = client.post(
            "/api/items",
            json={
                "title": "Kontext testen",
                "description": "",
                "type": "action",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        )
        assert item.status_code == 201
        item_data = item.json()
        assert [entry["name"] for entry in contexts_by_kind(item_data, "organisation")] == ["FKM"]
        assert [entry["name"] for entry in contexts_by_kind(item_data, "function")] == ["Sonstige"]
        assert [entry["name"] for entry in contexts_by_kind(item_data, "topic")] == ["Sonstige"]

        person = client.post(
            "/api/principals",
            json={"kind": "person", "name": "Alex"},
        )
        assert person.status_code == 201
        alex = person.json()

        team = client.post(
            "/api/principals",
            json={"kind": "group", "name": "Einkauf Team"},
        ).json()
        leadership = client.post(
            "/api/principals",
            json={"kind": "group", "name": "Leitung"},
        ).json()

        assert client.post(
            f"/api/principals/{alex['id']}/relations",
            json={
                "to_principal_id": team["id"],
                "relation_type": "member_of",
            },
        ).status_code == 201

        assert client.post(
            f"/api/principals/{team['id']}/relations",
            json={
                "to_principal_id": leadership["id"],
                "relation_type": "member_of",
            },
        ).status_code == 201

        cycle = client.post(
            f"/api/principals/{leadership['id']}/relations",
            json={
                "to_principal_id": team["id"],
                "relation_type": "member_of",
            },
        )
        assert cycle.status_code == 400

        context_principal = client.post(
            f"/api/contexts/{fkm['id']}/principals",
            json={
                "principal_id": leadership["id"],
                "relation_type": "responsible",
            },
        )
        assert context_principal.status_code == 201

        requester = client.post(
            f"/api/items/{item_data['id']}/principals",
            json={
                "principal_id": alex["id"],
                "relation_type": "requester",
            },
        )
        assert requester.status_code == 201

        delegated = client.post(
            f"/api/items/{item_data['id']}/principals",
            json={
                "principal_id": team["id"],
                "relation_type": "delegated_to",
            },
        )
        assert delegated.status_code == 201

        refreshed = client.get(f"/api/items/{item_data['id']}").json()
        assert {edge["relation_type"] for edge in refreshed["principal_relations"]} == {
            "requester",
            "delegated_to",
        }

        delegated_items = client.get(
            "/api/items?principal_relation_type=delegated_to"
        ).json()
        assert item_data["id"] in {entry["id"] for entry in delegated_items}

        inherited_viewer = client.post(
            f"/api/contexts/{fkm['id']}/principals",
            json={
                "principal_id": leadership["id"],
                "relation_type": "viewer",
            },
        )
        assert inherited_viewer.status_code == 201

        alex_effective = client.get(
            f"/api/principals/{alex['id']}/effective"
        )
        assert alex_effective.status_code == 200
        alex_effective_data = alex_effective.json()
        assert {entry["id"] for entry in alex_effective_data["ancestor_groups"]} == {
            team["id"],
            leadership["id"],
        }
        assert any(
            role["context_id"] == fkm["id"]
            and role["relation_type"] == "viewer"
            and role["inherited"] is True
            and role["via_principal_id"] == leadership["id"]
            for role in alex_effective_data["context_roles"]
        )
        assert not any(
            role["relation_type"] == "responsible"
            and role["inherited"] is True
            for role in alex_effective_data["context_roles"]
        )

        leadership_effective = client.get(
            f"/api/principals/{leadership['id']}/effective"
        ).json()
        assert {entry["id"] for entry in leadership_effective["descendant_members"]} == {
            team["id"],
            alex["id"],
        }

        leadership_item = client.post(
            "/api/items",
            json={
                "title": "Arbeit der Leitung",
                "description": "",
                "type": "action",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()
        assert client.post(
            f"/api/items/{leadership_item['id']}/principals",
            json={
                "principal_id": leadership["id"],
                "relation_type": "responsible",
            },
        ).status_code == 201

        alex_only_item = client.post(
            "/api/items",
            json={
                "title": "Arbeit direkt bei Alex",
                "description": "",
                "type": "action",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()
        assert client.post(
            f"/api/items/{alex_only_item['id']}/principals",
            json={
                "principal_id": alex["id"],
                "relation_type": "responsible",
            },
        ).status_code == 201

        alex_work_ids = {
            entry["id"]
            for entry in client.get(
                f"/api/items?principal_ids={alex['id']}"
            ).json()
        }
        assert leadership_item["id"] in alex_work_ids
        assert alex_only_item["id"] in alex_work_ids

        leadership_work_ids = {
            entry["id"]
            for entry in client.get(
                f"/api/items?principal_ids={leadership['id']}"
            ).json()
        }
        assert alex_only_item["id"] in leadership_work_ids
        assert item_data["id"] in leadership_work_ids

        principal_facets = client.get("/api/facets").json()
        alex_facet = next(
            entry
            for entry in principal_facets["principals"]
            if entry["key"] == alex["id"]
        )
        assert alex_facet["count"] >= 2

        principal_tree = client.get("/api/tree").json()[0]
        principal_group_node = find_node(
            principal_tree["children"],
            "Personen / Gruppen",
        )
        alex_node = find_node(principal_group_node["children"], "Alex")
        leadership_node = find_node(principal_group_node["children"], "Leitung")
        assert alex_node["count"] >= 2
        assert leadership_node["count"] >= 2

        second = client.post(
            "/api/items",
            json={
                "title": "Zweiter Punkt",
                "description": "",
                "type": "idea",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()

        bundle = client.post(
            "/api/items/bundle",
            json={
                "title": "Gemeinsamer Vorgang",
                "item_ids": [item_data["id"], second["id"]],
            },
        )
        assert bundle.status_code == 201
        bundle_data = bundle.json()
        relations = client.get(f"/api/items/{bundle_data['id']}/relations").json()
        assert len(relations["incoming"]) == 2

        child = client.post(
            f"/api/items/{bundle_data['id']}/children",
            json={"title": "Nächste Aktion", "type": "action"},
        )
        assert child.status_code == 201
        relations = client.get(f"/api/items/{bundle_data['id']}/relations").json()
        assert len(relations["incoming"]) == 3

        dependency = client.post(
            f"/api/items/{item_data['id']}/relations",
            json={
                "target_item_id": second["id"],
                "relation_type": "depends_on",
                "direction": "outgoing",
            },
        )
        assert dependency.status_code == 201

        cycle = client.post(
            f"/api/items/{second['id']}/relations",
            json={
                "target_item_id": item_data["id"],
                "relation_type": "depends_on",
                "direction": "outgoing",
            },
        )
        assert cycle.status_code == 400

        bundle_relations = client.get(
            f"/api/items/{bundle_data['id']}/relations"
        ).json()
        second_part_of = next(
            relation
            for relation in bundle_relations["incoming"]
            if relation["item_id"] == second["id"]
            and relation["relation_type"] == "part_of"
        )
        assert client.delete(
            f"/api/item-relations/{second_part_of['relation_id']}"
        ).status_code == 204

        other_bundle = client.post(
            "/api/items",
            json={
                "title": "Anderer Vorgang",
                "description": "",
                "type": "process",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()
        moved = client.post(
            f"/api/items/{second['id']}/relations",
            json={
                "target_item_id": other_bundle["id"],
                "relation_type": "part_of",
                "direction": "outgoing",
            },
        )
        assert moved.status_code == 201

        old_bundle_relations = client.get(
            f"/api/items/{bundle_data['id']}/relations"
        ).json()
        assert second["id"] not in {
            relation["item_id"]
            for relation in old_bundle_relations["incoming"]
            if relation["relation_type"] == "part_of"
        }
        new_bundle_relations = client.get(
            f"/api/items/{other_bundle['id']}/relations"
        ).json()
        assert second["id"] in {
            relation["item_id"]
            for relation in new_bundle_relations["incoming"]
            if relation["relation_type"] == "part_of"
        }

        hierarchy_cycle = client.post(
            f"/api/items/{other_bundle['id']}/relations",
            json={
                "target_item_id": second["id"],
                "relation_type": "part_of",
                "direction": "outgoing",
            },
        )
        assert hierarchy_cycle.status_code == 400

        today = local_today()
        tomorrow = today + timedelta(days=1)
        yesterday = today - timedelta(days=1)

        today_item = client.post(
            "/api/items",
            json={
                "title": "Heute fällig",
                "description": "",
                "type": "action",
                "state": "open",
                "due_at": today.isoformat(),
                "context_ids": [fkm["id"]],
            },
        ).json()
        overdue_item = client.post(
            "/api/items",
            json={
                "title": "Überfällig",
                "description": "",
                "type": "action",
                "state": "open",
                "due_at": yesterday.isoformat(),
                "context_ids": [fkm["id"]],
            },
        ).json()
        upcoming_item = client.post(
            "/api/items",
            json={
                "title": "Demnächst",
                "description": "",
                "type": "action",
                "state": "open",
                "due_at": (today + timedelta(days=3)).isoformat(),
                "context_ids": [fkm["id"]],
            },
        ).json()
        far_future = client.post(
            "/api/items",
            json={
                "title": "Später",
                "description": "",
                "type": "action",
                "state": "open",
                "due_at": (today + timedelta(days=10)).isoformat(),
                "context_ids": [fkm["id"]],
            },
        ).json()
        review_item = client.post(
            "/api/items",
            json={
                "title": "Wiedervorlage fällig",
                "description": "",
                "type": "action",
                "state": "open",
                "review_after": yesterday.isoformat(),
                "context_ids": [fkm["id"]],
            },
        ).json()

        waiting_edge = client.post(
            f"/api/items/{review_item['id']}/principals",
            json={
                "principal_id": alex["id"],
                "relation_type": "waiting_for",
            },
        )
        assert waiting_edge.status_code == 201

        blocker = client.post(
            "/api/items",
            json={
                "title": "Blocker",
                "description": "",
                "type": "action",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()
        blocked = client.post(
            "/api/items",
            json={
                "title": "Blockiertes Item",
                "description": "",
                "type": "action",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()
        assert client.post(
            f"/api/items/{blocker['id']}/relations",
            json={
                "target_item_id": blocked["id"],
                "relation_type": "blocks",
                "direction": "outgoing",
            },
        ).status_code == 201

        empty_process = client.post(
            "/api/items",
            json={
                "title": "Vorgang ohne Next Action",
                "description": "",
                "type": "process",
                "state": "open",
                "context_ids": [fkm["id"]],
            },
        ).json()

        assert today_item["id"] in {
            entry["id"]
            for entry in client.get("/api/items?operational_view=today").json()
        }
        assert overdue_item["id"] in {
            entry["id"]
            for entry in client.get("/api/items?operational_view=overdue").json()
        }
        upcoming_ids = {
            entry["id"]
            for entry in client.get("/api/items?operational_view=upcoming").json()
        }
        assert upcoming_item["id"] in upcoming_ids
        assert far_future["id"] not in upcoming_ids

        review_ids = {
            entry["id"]
            for entry in client.get("/api/items?operational_view=review_due").json()
        }
        assert review_item["id"] in review_ids

        blocked_ids = {
            entry["id"]
            for entry in client.get("/api/items?operational_view=blocked").json()
        }
        assert blocked["id"] in blocked_ids
        assert blocker["id"] not in blocked_ids

        waiting_ids = {
            entry["id"]
            for entry in client.get("/api/items?operational_view=waiting").json()
        }
        assert review_item["id"] in waiting_ids

        delegated_ids = {
            entry["id"]
            for entry in client.get("/api/items?operational_view=delegated").json()
        }
        assert item_data["id"] in delegated_ids

        without_action_ids = {
            entry["id"]
            for entry in client.get(
                "/api/items?operational_view=process_without_next_action"
            ).json()
        }
        assert empty_process["id"] in without_action_ids
        assert bundle_data["id"] not in without_action_ids

        context_today_ids = {
            entry["id"]
            for entry in client.get(
                f"/api/items?context_path={fkm['id']}&operational_view=today"
            ).json()
        }
        assert today_item["id"] in context_today_ids

        security_tag = client.post(
            "/api/tags",
            json={"name": "Security"},
        ).json()
        enriched = client.patch(
            f"/api/items/{item_data['id']}",
            json={
                "description": "VPN Security Netzwerk",
                "tag_ids": [security_tag["id"]],
            },
        )
        assert enriched.status_code == 200

        search_ids = {
            entry["id"]
            for entry in client.get("/api/items?q=VPN").json()
        }
        assert item_data["id"] in search_ids

        combined = client.get(
            "/api/items",
            params={
                "q": "Security",
                "context_ids": f"{fkm['id']},{other_function['id']}",
                "principal_ids": f"{alex['id']},{team['id']}",
                "tag_ids": security_tag["id"],
                "states": "open,active",
                "types": "action,commitment",
            },
        )
        assert combined.status_code == 200
        assert {entry["id"] for entry in combined.json()} == {item_data["id"]}

        facets = client.get(
            "/api/facets",
            params={
                "q": "Security",
                "context_ids": fkm["id"],
                "principal_ids": alex["id"],
                "tag_ids": security_tag["id"],
                "states": "open",
                "types": "action",
            },
        )
        assert facets.status_code == 200
        facet_data = facets.json()
        assert facet_data["total"] == 1
        assert next(
            entry for entry in facet_data["contexts"] if entry["key"] == fkm["id"]
        )["count"] == 1
        assert next(
            entry for entry in facet_data["principals"] if entry["key"] == alex["id"]
        )["count"] == 1
        assert next(
            entry for entry in facet_data["tags"] if entry["key"] == security_tag["id"]
        )["count"] == 1
        assert next(
            entry for entry in facet_data["states"] if entry["key"] == "open"
        )["count"] >= 1
        assert next(
            entry for entry in facet_data["types"] if entry["key"] == "action"
        )["count"] >= 1

        saved = client.post(
            "/api/saved-views",
            json={
                "name": "FKM IT offen",
                "filters": {
                    "base_filters": {"context_path": fkm["id"]},
                    "base_label": "FKM",
                    "facets": {
                        "q": "Security",
                        "context_ids": [other_function["id"]],
                        "principal_ids": [alex["id"]],
                        "tag_ids": [security_tag["id"]],
                        "states": ["open"],
                        "types": ["action"],
                    },
                },
            },
        )
        assert saved.status_code == 201
        saved_data = saved.json()
        saved_views = client.get("/api/saved-views").json()
        assert saved_data["id"] in {entry["id"] for entry in saved_views}

        renamed = client.patch(
            f"/api/saved-views/{saved_data['id']}",
            json={"name": "FKM Security offen"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "FKM Security offen"

        assert client.delete(
            f"/api/saved-views/{saved_data['id']}"
        ).status_code == 204
        saved_views = client.get("/api/saved-views").json()
        assert saved_data["id"] not in {entry["id"] for entry in saved_views}

        bulk_tag = client.post(
            "/api/tags",
            json={"name": "Bulk Review"},
        ).json()
        bulk_one = client.post(
            "/api/items",
            json={
                "title": "Bulk Inbox Eins",
                "description": "",
                "type": "idea",
                "state": "open",
            },
        ).json()
        bulk_two = client.post(
            "/api/items",
            json={
                "title": "Bulk Inbox Zwei",
                "description": "",
                "type": "idea",
                "state": "open",
            },
        ).json()
        bulk_ids = [bulk_one["id"], bulk_two["id"]]
        bulk_date = today + timedelta(days=2)

        bulk_result = client.post(
            f"/api/items/bulk?sprint_date={bulk_date.isoformat()}",
            json={
                "item_ids": bulk_ids,
                "add_context_ids": [fkm["id"]],
                "add_tag_ids": [bulk_tag["id"]],
                "principal_mutations": [
                    {
                        "principal_id": alex["id"],
                        "relation_type": "responsible",
                        "operation": "add",
                    }
                ],
                "type": "action",
                "state": "active",
                "sprint": {
                    "included": True,
                    "kind": "optional",
                },
            },
        )
        assert bulk_result.status_code == 200
        bulk_items = bulk_result.json()
        assert {entry["id"] for entry in bulk_items} == set(bulk_ids)
        for entry in bulk_items:
            assert entry["type"] == "action"
            assert entry["state"] == "active"
            assert entry["sprint_kind"] == "optional"
            assert bulk_tag["id"] in {tag["id"] for tag in entry["tags"]}
            assert fkm["id"] in {
                context["id"] for context in entry["contexts"]
            }
            assert any(
                relation["principal"]["id"] == alex["id"]
                and relation["relation_type"] == "responsible"
                for relation in entry["principal_relations"]
            )

        bulk_sprint_ids = {
            entry["id"]
            for entry in client.get(
                f"/api/items?sprint=true&sprint_date={bulk_date.isoformat()}"
            ).json()
        }
        assert set(bulk_ids).issubset(bulk_sprint_ids)

        first_bulk_context_ids = [
            context["id"] for context in bulk_items[0]["contexts"]
        ]
        bulk_remove = client.post(
            f"/api/items/bulk?sprint_date={bulk_date.isoformat()}",
            json={
                "item_ids": bulk_ids,
                "remove_context_ids": first_bulk_context_ids,
                "remove_tag_ids": [bulk_tag["id"]],
                "principal_mutations": [
                    {
                        "principal_id": alex["id"],
                        "relation_type": "responsible",
                        "operation": "remove",
                    }
                ],
                "sprint": {
                    "included": False,
                    "kind": "optional",
                },
            },
        )
        assert bulk_remove.status_code == 200
        for entry in bulk_remove.json():
            assert entry["contexts"] == []
            assert bulk_tag["id"] not in {tag["id"] for tag in entry["tags"]}
            assert not any(
                relation["principal"]["id"] == alex["id"]
                and relation["relation_type"] == "responsible"
                for relation in entry["principal_relations"]
            )
            assert not entry["in_current_sprint"]

        inbox_ids = {
            entry["id"]
            for entry in client.get("/api/items?inbox=true").json()
        }
        assert set(bulk_ids).issubset(inbox_ids)

        atomic_tag = client.post(
            "/api/tags",
            json={"name": "Atomic Test"},
        ).json()
        invalid_bulk = client.post(
            "/api/items/bulk",
            json={
                "item_ids": [bulk_one["id"]],
                "add_context_ids": ["00000000-0000-0000-0000-000000000001"],
                "add_tag_ids": [atomic_tag["id"]],
            },
        )
        assert invalid_bulk.status_code == 400
        unchanged_bulk_one = client.get(
            f"/api/items/{bulk_one['id']}"
        ).json()
        assert atomic_tag["id"] not in {
            tag["id"] for tag in unchanged_bulk_one["tags"]
        }

        conflict_bulk = client.post(
            "/api/items/bulk",
            json={
                "item_ids": [bulk_one["id"]],
                "add_context_ids": [fkm["id"]],
                "remove_context_ids": [fkm["id"]],
            },
        )
        assert conflict_bulk.status_code == 400

        settings_org = client.post(
            "/api/contexts",
            json={"kind": "organisation", "name": "Settings Org"},
        ).json()
        settings_fn_a = client.post(
            "/api/contexts",
            json={"kind": "function", "name": "Settings A"},
        ).json()
        settings_fn_b = client.post(
            "/api/contexts",
            json={"kind": "function", "name": "Settings B"},
        ).json()

        renamed_context = client.patch(
            f"/api/contexts/{settings_org['id']}",
            json={
                "name": "Settings Org Renamed",
                "description": "Admin test",
            },
        )
        assert renamed_context.status_code == 200
        assert renamed_context.json()["name"] == "Settings Org Renamed"
        assert renamed_context.json()["description"] == "Admin test"

        ordered = client.put(
            "/api/contexts/order",
            json={"context_ids": [settings_fn_b["id"], settings_fn_a["id"]]},
        )
        assert ordered.status_code == 200
        all_contexts = client.get(
            "/api/contexts?include_archived=true"
        ).json()
        fn_a_after = next(
            entry for entry in all_contexts if entry["id"] == settings_fn_a["id"]
        )
        fn_b_after = next(
            entry for entry in all_contexts if entry["id"] == settings_fn_b["id"]
        )
        assert fn_b_after["position"] == 0
        assert fn_a_after["position"] == 1

        second_parent = client.post(
            "/api/contexts",
            json={"kind": "organisation", "name": "Settings Parent 2"},
        ).json()
        edge_one = client.post(
            "/api/context-relations",
            json={
                "parent_id": settings_org["id"],
                "child_id": settings_fn_a["id"],
                "relation_type": "contains",
            },
        )
        assert edge_one.status_code == 201
        edge_two = client.post(
            "/api/context-relations",
            json={
                "parent_id": second_parent["id"],
                "child_id": settings_fn_a["id"],
                "relation_type": "contains",
            },
        )
        assert edge_two.status_code == 201

        cycle_edge = client.post(
            "/api/context-relations",
            json={
                "parent_id": settings_fn_a["id"],
                "child_id": settings_org["id"],
                "relation_type": "contains",
            },
        )
        assert cycle_edge.status_code == 400

        repositioned_edge = client.patch(
            f"/api/context-relations/{edge_two.json()['id']}",
            json={"position": 7},
        )
        assert repositioned_edge.status_code == 200
        assert repositioned_edge.json()["position"] == 7

        archived_context = client.patch(
            f"/api/contexts/{settings_org['id']}",
            json={"archived": True},
        )
        assert archived_context.status_code == 200
        assert archived_context.json()["archived"] is True
        default_context_ids = {
            entry["id"] for entry in client.get("/api/contexts").json()
        }
        assert settings_org["id"] not in default_context_ids
        all_context_ids = {
            entry["id"]
            for entry in client.get(
                "/api/contexts?include_archived=true"
            ).json()
        }
        assert settings_org["id"] in all_context_ids

        assert client.patch(
            f"/api/contexts/{settings_org['id']}",
            json={"archived": False},
        ).status_code == 200
        assert client.patch(
            f"/api/contexts/{other_function['id']}",
            json={"archived": True},
        ).status_code == 400

        settings_person = client.post(
            "/api/principals",
            json={"kind": "person", "name": "Settings Person"},
        ).json()
        renamed_person = client.patch(
            f"/api/principals/{settings_person['id']}",
            json={
                "name": "Settings Person Renamed",
                "description": "Principal details",
            },
        )
        assert renamed_person.status_code == 200
        assert renamed_person.json()["name"] == "Settings Person Renamed"

        binding = client.post(
            f"/api/principals/{settings_person['id']}/external-bindings",
            json={
                "provider": "keycloak",
                "external_kind": "user",
                "external_id": "subject-settings-person",
                "username": "settings.person",
                "display_name": "Settings Person KC",
            },
        )
        assert binding.status_code == 201
        binding_data = binding.json()

        duplicate_binding = client.post(
            f"/api/principals/{settings_person['id']}/external-bindings",
            json={
                "provider": "keycloak",
                "external_kind": "user",
                "external_id": "subject-settings-person",
            },
        )
        assert duplicate_binding.status_code == 201
        assert duplicate_binding.json()["id"] == binding_data["id"]

        other_person = client.post(
            "/api/principals",
            json={"kind": "person", "name": "Settings Person Other"},
        ).json()
        conflicting_binding = client.post(
            f"/api/principals/{other_person['id']}/external-bindings",
            json={
                "provider": "keycloak",
                "external_kind": "user",
                "external_id": "subject-settings-person",
            },
        )
        assert conflicting_binding.status_code == 409

        principal_with_binding = next(
            entry
            for entry in client.get(
                "/api/principals?include_archived=true"
            ).json()
            if entry["id"] == settings_person["id"]
        )
        assert binding_data["id"] in {
            entry["id"]
            for entry in principal_with_binding["external_bindings"]
        }

        assert client.delete(
            f"/api/principal-external-bindings/{binding_data['id']}"
        ).status_code == 204

        archived_principal = client.patch(
            f"/api/principals/{settings_person['id']}",
            json={"archived": True},
        )
        assert archived_principal.status_code == 200
        assert archived_principal.json()["archived"] is True
        default_principal_ids = {
            entry["id"] for entry in client.get("/api/principals").json()
        }
        assert settings_person["id"] not in default_principal_ids
        all_principal_ids = {
            entry["id"]
            for entry in client.get(
                "/api/principals?include_archived=true"
            ).json()
        }
        assert settings_person["id"] in all_principal_ids
        assert client.patch(
            f"/api/principals/{settings_person['id']}",
            json={"archived": False},
        ).status_code == 200

        history_item = client.post(
            "/api/items",
            json={
                "title": "Historie prüfen",
                "description": "",
                "type": "idea",
                "state": "open",
            },
        ).json()

        history_events = client.get(
            f"/api/items/{history_item['id']}/history"
        ).json()
        assert history_events[0]["event_type"] == "item.created"

        history_update = client.patch(
            f"/api/items/{history_item['id']}",
            json={
                "state": "active",
                "context_ids": [fkm["id"]],
                "tag_ids": [security_tag["id"]],
            },
        )
        assert history_update.status_code == 200
        history_types = {
            event["event_type"]
            for event in client.get(
                f"/api/items/{history_item['id']}/history"
            ).json()
        }
        assert {"item.updated", "contexts.changed", "tags.changed"}.issubset(
            history_types
        )

        history_principal = client.post(
            f"/api/items/{history_item['id']}/principals",
            json={
                "principal_id": alex["id"],
                "relation_type": "responsible",
            },
        )
        assert history_principal.status_code == 201
        history_principal_id = history_principal.json()["id"]

        history_target = client.post(
            "/api/items",
            json={
                "title": "Historie Beziehung",
                "description": "",
                "type": "action",
                "state": "open",
            },
        ).json()
        history_relation = client.post(
            f"/api/items/{history_item['id']}/relations",
            json={
                "target_item_id": history_target["id"],
                "relation_type": "related",
                "direction": "outgoing",
            },
        )
        assert history_relation.status_code == 201
        history_relation_id = history_relation.json()["relation_id"]

        history_sprint_date = today + timedelta(days=4)
        assert client.put(
            f"/api/items/{history_item['id']}/sprint?sprint_date={history_sprint_date.isoformat()}",
            json={"included": True, "kind": "focus"},
        ).status_code == 200
        assert client.put(
            f"/api/items/{history_item['id']}/sprint?sprint_date={history_sprint_date.isoformat()}",
            json={"included": True, "kind": "optional"},
        ).status_code == 200
        assert client.put(
            f"/api/items/{history_item['id']}/sprint?sprint_date={history_sprint_date.isoformat()}",
            json={"included": False, "kind": "optional"},
        ).status_code == 200

        assert client.delete(
            f"/api/item-principal-relations/{history_principal_id}"
        ).status_code == 204
        assert client.delete(
            f"/api/item-relations/{history_relation_id}"
        ).status_code == 204

        history_types = [
            event["event_type"]
            for event in client.get(
                f"/api/items/{history_item['id']}/history"
            ).json()
        ]
        for expected_type in [
            "principal.added",
            "principal.removed",
            "relation.added",
            "relation.removed",
            "sprint.added",
            "sprint.kind_changed",
            "sprint.removed",
        ]:
            assert expected_type in history_types

        bundle_history = client.get(
            f"/api/items/{bundle_data['id']}/history"
        ).json()
        assert "bundle.created" in {
            event["event_type"] for event in bundle_history
        }
        assert any(
            event["event_type"] == "relation.added"
            and event["data"].get("relation_type") == "part_of"
            for event in bundle_history
        )

        bulk_history = client.get(
            f"/api/items/{bulk_one['id']}/history"
        ).json()
        bulk_history_types = {event["event_type"] for event in bulk_history}
        assert "item.updated" in bulk_history_types
        assert "contexts.changed" in bulk_history_types
        assert "tags.changed" in bulk_history_types
        assert "principal.added" in bulk_history_types
        assert "principal.removed" in bulk_history_types
        assert "sprint.added" in bulk_history_types
        assert "sprint.removed" in bulk_history_types

        operational_tree = client.get("/api/tree").json()[0]
        operational_node = find_node(operational_tree["children"], "Operativ")
        assert find_node(operational_node["children"], "Heute")["count"] >= 1
        assert find_node(operational_node["children"], "Überfällig")["count"] >= 1
        assert find_node(operational_node["children"], "Blockiert")["count"] >= 1
        assert find_node(
            operational_node["children"],
            "Vorgänge ohne Next Action",
        )["count"] >= 1

        assert client.put(
            f"/api/items/{item_data['id']}/sprint?sprint_date={today.isoformat()}",
            json={"included": True, "kind": "focus"},
        ).status_code == 200
        assert client.put(
            f"/api/items/{today_item['id']}/sprint?sprint_date={today.isoformat()}",
            json={"included": True, "kind": "optional"},
        ).status_code == 200

        assert client.patch(
            f"/api/items/{today_item['id']}",
            json={"state": "done"},
        ).status_code == 200

        pre_close_review = client.get(
            f"/api/sprint/review?sprint_date={tomorrow.isoformat()}"
        ).json()
        assert pre_close_review["previous_date"] == today.isoformat()
        assert pre_close_review["previous_state"] == "open"
        assert {entry["item_id"] for entry in pre_close_review["candidates"]} == {
            item_data["id"]
        }

        closed = client.post(
            f"/api/sprint/close?sprint_date={today.isoformat()}"
        )
        assert closed.status_code == 200
        closed_summary = closed.json()
        assert closed_summary["state"] == "closed"
        assert closed_summary["done_items"] == 1
        assert closed_summary["open_items"] == 1
        assert closed_summary["pool_items"] == 1

        locked_write = client.put(
            f"/api/items/{overdue_item['id']}/sprint?sprint_date={today.isoformat()}",
            json={"included": True, "kind": "focus"},
        )
        assert locked_write.status_code == 409

        history = client.get("/api/sprints").json()
        today_history = next(
            entry for entry in history if entry["date"] == today.isoformat()
        )
        assert today_history["state"] == "closed"

        review = client.get(
            f"/api/sprint/review?sprint_date={tomorrow.isoformat()}"
        ).json()
        assert review["previous_state"] == "closed"
        assert {entry["item_id"] for entry in review["candidates"]} == {
            item_data["id"]
        }

        carry = client.post(
            f"/api/sprint/carry-over?sprint_date={tomorrow.isoformat()}",
            json={"item_ids": [item_data["id"]]},
        ).json()
        assert carry["copied"] == 1

        tomorrow_items = client.get(
            f"/api/items?sprint=true&sprint_date={tomorrow.isoformat()}"
        ).json()
        tomorrow_ids = {entry["id"] for entry in tomorrow_items}
        assert item_data["id"] in tomorrow_ids
        assert today_item["id"] not in tomorrow_ids

        history = client.get("/api/sprints").json()
        today_history = next(
            entry for entry in history if entry["date"] == today.isoformat()
        )
        assert today_history["carried_items"] == 1
        assert today_history["pool_items"] == 0

        reopened = client.post(
            f"/api/sprint/reopen?sprint_date={today.isoformat()}"
        )
        assert reopened.status_code == 200
        assert reopened.json()["state"] == "open"

        reclosed = client.post(
            f"/api/sprint/close?sprint_date={today.isoformat()}"
        )
        assert reclosed.status_code == 200
        assert reclosed.json()["state"] == "closed"
