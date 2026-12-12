from datetime import timedelta

from fastapi.testclient import TestClient

from app.main import app
from app.service import local_today


def lookup_by_name(entries, name):
    return next(entry for entry in entries if entry["name"] == name)


def find_node(nodes, text):
    return next(node for node in nodes if node["text"] == text)


def test_imp_vertical_slice():
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        lookups = client.get("/api/lookups").json()
        fkm = lookup_by_name(lookups["organisations"], "FKM")
        assert any(entry["name"] == "Sonstige" for entry in lookups["organisations"])
        assert any(entry["name"] == "Sonstige" for entry in lookups["functions"])
        assert any(entry["name"] == "Sonstige" for entry in lookups["topics"])

        tree = client.get("/api/tree").json()[0]
        sonstige_org = find_node(tree["children"], "Sonstige")
        assert sonstige_org["count"] == 0
        fkm_node = find_node(tree["children"], "FKM")
        sonstige_function = find_node(fkm_node["children"], "Sonstige")
        assert find_node(sonstige_function["children"], "Sonstige")

        item = client.post(
            "/api/items",
            json={
                "title": "Kontext testen",
                "description": "",
                "type": "action",
                "state": "open",
                "organisation_ids": [fkm["id"]],
            },
        )
        assert item.status_code == 201
        item_data = item.json()
        assert [entry["name"] for entry in item_data["organisations"]] == ["FKM"]
        assert [entry["name"] for entry in item_data["functions"]] == ["Sonstige"]
        assert [entry["name"] for entry in item_data["topics"]] == ["Sonstige"]

        new_function = client.post(
            "/api/lookups/functions",
            json={"name": "Einkauf"},
        ).json()
        assert client.put(
            f"/api/context/organisations/{fkm['id']}/functions/{new_function['id']}"
        ).status_code == 200
        tree = client.get("/api/tree").json()[0]
        fkm_node = find_node(tree["children"], "FKM")
        einkauf = find_node(fkm_node["children"], "Einkauf")
        assert einkauf["count"] == 0
        assert find_node(einkauf["children"], "Sonstige")

        second = client.post(
            "/api/items",
            json={
                "title": "Zweiter Punkt",
                "description": "",
                "type": "idea",
                "state": "open",
                "organisation_ids": [fkm["id"]],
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
        tomorrow_ids = {entry["id"] for entry in tomorrow_items}
        assert item_data["id"] in tomorrow_ids
