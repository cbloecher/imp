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
        assert client.put(
            f"/api/items/{item_data['id']}/sprint?sprint_date={today.isoformat()}",
            json={"included": True, "kind": "focus"},
        ).status_code == 200

        carry = client.post(
            f"/api/sprint/carry-over?sprint_date={tomorrow.isoformat()}"
        ).json()
        assert carry["copied"] >= 1

        tomorrow_items = client.get(
            f"/api/items?sprint=true&sprint_date={tomorrow.isoformat()}"
        ).json()
        assert item_data["id"] in {entry["id"] for entry in tomorrow_items}
