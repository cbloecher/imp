# Umsetzung

## Referenzstack

Der erste PoC wird direkt mit dem vorgesehenen Zielstack umgesetzt:

- Vue 3 + TypeScript
- Bootstrap 5
- FastAPI
- SQLAlchemy 2
- Alembic
- PostgreSQL 17
- Docker Compose

## Lokaler Start

```bash
cp .env.example .env
docker compose up --build
```

Danach:

- Frontend: http://localhost:5173
- FastAPI/OpenAPI: http://localhost:8000/docs
- Healthcheck: http://localhost:8000/health

## Erster Vertical Slice

Der erste Slice bildet den Schmierzettel-Workflow ab:

1. Item über eine einzelne Texteingabe erfassen.
2. Ungeordnete Items landen in `Inbox / ungeordnet`.
3. Navigation über `Ich → Organisation → Funktion → Thema`.
4. Klick auf einen Knoten filtert die Item-Liste.
5. Klick auf ein Item öffnet die Detailansicht.
6. Dort können Typ, Bearbeitungsstatus, Organisation, Funktion, Thema und Tags gepflegt werden.
7. Horizontale Arbeitsmerkmale: Delegation, Warten auf, Wiedervorlage.
8. Item kann in den aktuellen persönlichen Sprint aufgenommen werden.
9. Tags sind Lookup-Objekte und zentral umbenennbar.
10. Organisation, Funktion und Thema können direkt in der GUI neu angelegt werden.
11. Bei ausgewähltem Item aktiviert „Zuordnen“ einen Modus, in dem ein Klick auf Organisation, Funktion oder Thema im Baum das Item dorthin einordnet.
12. Mehrere Items können markiert und zu einem neuen Vorgang/Paket gebündelt werden. Gemeinsame Organisationen, Funktionen und Themen werden auf das Paket übernommen; die ausgewählten Items erhalten eine `part_of`-Relation.

Der Baum ist eine Projektion des Arbeitsgraphen, nicht die Datenstruktur selbst.

## Föderierte Quellen

Das Datenbankschema enthält bereits `sources` und `source_objects`.

Externe Connectoren sind im ersten Slice noch nicht implementiert. Der erwartete Fluss ist:

```text
Quelle → Adapter → Source Object → IMP Item + Overlay → UI
```

Damit kann der PoC zunächst mit nativen IMP-Items arbeiten, ohne später die Architektur für GitHub, YAML, SQL, Jira oder Outlook umzubauen.

## Nächste Schritte

- Kontextknoten unabhängig von vorhandenen Items miteinander verbinden; dadurch können neu angelegte Funktionen/Themen auch ohne bestehendes Item an einer konkreten Stelle im Baum sichtbar sein
- optional zusätzlich Drag & Drop vom Item auf Baumknoten
- Paketinhalt und weitere Item-Relationen in der Detailansicht darstellen
- Vorgänge weiter zerlegen (Teilvorgänge / Actions)
- Sprint-Reihenfolge und Fokus/Optional sowie Abend-/Morgenreview
- Source-Adapter-Interface
- erster Adapter: YAML/JSON oder GitHub
- Authentifizierung über Keycloak/OIDC
- Tests und CI
