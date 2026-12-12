# Datenmodell

## 1. Grundprinzip: Arbeitsgraph

IMP modelliert Arbeit als Graph aus vier wesentlichen Knotentypen:

```text
Item
Context
Principal
Source Object
```

Dazu kommen typisierte Kanten.

```text
Context   ↔ Context
Principal ↔ Principal
Principal ↔ Context
Principal ↔ Item
Item      ↔ Item
Item      ↔ Source Object
```

Die PostgreSQL-Datenbank materialisiert diesen Arbeitsgraphen. Eine Graphdatenbank ist dafür nicht erforderlich.

## 2. Context

Organisation, Funktion und Thema sind technisch dieselbe Entität mit unterschiedlicher fachlicher Semantik.

```text
contexts
- id
- kind: organisation | function | topic
- slug
- name
- description
- is_fallback
- archived
```

Beispiele:

```text
FKM             kind=organisation
IT              kind=function
Infrastruktur   kind=topic
```

### Context-Kanten

Context-Knoten werden n:m verbunden:

```text
context_relations
- parent_id
- child_id
- relation_type
- position
```

Für den Navigationsbaum wird zunächst `relation_type=contains` verwendet.

```text
FKM
 ├─ IT
 │   ├─ Infrastruktur
 │   └─ KI
 └─ Strategie
     └─ KI
```

Dasselbe Thema oder dieselbe Funktion kann damit unter mehreren Eltern vorkommen.

Zyklische `contains`-Beziehungen werden verhindert.

## 3. Sonstige und Inbox

`Inbox / ungeordnet` bedeutet: Ein Item wurde noch nicht klassifiziert.

`Sonstige` ist dagegen ein regulärer Context mit:

```text
is_fallback = true
```

Für Organisation, Funktion und Thema existiert jeweils ein Fallback.

Sobald ein Item teilweise klassifiziert ist, werden fehlende Ebenen durch den passenden Fallback ergänzt. Existiert später eine konkrete Zuordnung, wird der Fallback dieser Ebene am Item entfernt.

## 4. Item ↔ Context

Items werden generisch n:m mit Contexts verbunden:

```text
item_contexts
- item_id
- context_id
```

Es gibt keine separaten Tabellen `item_organisations`, `item_functions` oder `item_topics`.

Der Baum ist eine Projektion des Context-Graphen plus Item-Zuordnungen.

## 5. Principal: Person und Gruppe

Eine Person und eine Gruppe sind fachliche Identitäten innerhalb von IMP:

```text
principals
- id
- kind: person | group
- slug
- name
- description
- archived
```

Eine Person ist **nicht automatisch ein Benutzerkonto**.

Beispiele:

```text
Christian        person
Alex             person
FKM-IT           group
Projekt Scanner  group
```

Damit können auch Personen gepflegt werden, die niemals selbst IMP benutzen.

## 6. Externe Identitätsbindung / Keycloak

Login-Identitäten werden nicht über ein `isUser`-Flag modelliert.

Stattdessen besitzt ein Principal optional eine oder mehrere externe Bindungen:

```text
principal_external_bindings
- principal_id
- provider
- external_kind: user | group
- external_id
- username
- display_name
```

Beispiel:

```text
Principal: Christian
  ↕
provider=keycloak
external_kind=user
external_id=<Keycloak subject>
```

Eine lokal angelegte Person kann damit später mit einem Keycloak-User verbunden werden, ohne ihre fachliche Identität zu ändern.

Grundsatz:

> Authentifizierung extern, fachliche IMP-Autorisierung und Zuordnung lokal.

## 7. Principal ↔ Principal

Personen und Gruppen können n:m miteinander verbunden werden:

```text
principal_relations
- from_principal_id
- to_principal_id
- relation_type
- properties JSON
```

Wichtiger Relationstyp:

```text
member_of
```

Erlaubt sind:

```text
Person → Gruppe
Gruppe → Gruppe
```

Damit sind verschachtelte Gruppen möglich:

```text
Alex
  → member_of → FKM-IT
                    → member_of → FKM-Technik
```

Eine Person oder Gruppe kann mehreren Gruppen angehören.

Bei `member_of` muss das Ziel eine Gruppe sein. Zyklische Gruppenverschachtelung wird verhindert.

Weitere Principal-Relationen können später ergänzt werden, ohne das Schema zu ändern.

## 8. Principal ↔ Context

Personen und Gruppen können n:m mit Contexts verbunden werden:

```text
context_principal_relations
- context_id
- principal_id
- relation_type
- properties JSON
```

Beispiele:

```text
FKM → IT  ↔ Gruppe FKM-IT          member
FKM → IT  ↔ Alex                   responsible
FKM       ↔ Geschäftsführung       owner
```

Mögliche Relationstypen:

- `member`
- `responsible`
- `owner`
- `viewer`

Diese Kanten können später auch für die IMP-Autorisierung ausgewertet werden.

## 9. Principal ↔ Item

Personen und Gruppen werden nicht als Textfelder auf Items gespeichert, sondern über typisierte n:m-Kanten:

```text
item_principal_relations
- item_id
- principal_id
- relation_type
- properties JSON
```

Beispiele für Relationstypen:

- `requester` – Auftraggeber
- `responsible` – verantwortlich
- `delegated_to` – delegiert an
- `waiting_for` – wartet auf
- `blocked_by` – durch Person/Gruppe blockiert
- `participant` – beteiligt

Ein Item darf mehrere Principals mit derselben oder unterschiedlichen Rollen besitzen.

Beispiele:

```text
Item
 ├─ requester     → Christian
 ├─ responsible   → Alex
 ├─ participant   → Gruppe FKM-IT
 └─ delegated_to  → Gruppe Einkauf
```

`blocked_by` kann damit sowohl fachlich als Item↔Item-Kante als auch als Item↔Principal-Kante existieren. Die Knotentypen machen die Bedeutung eindeutig.

## 10. Item

```text
items
- id
- title
- description
- type
- state
- due_at
- review_after
- source_object_id?
- created_at
- updated_at
```

Initiale Typen:

- `idea`
- `action`
- `commitment`
- `process`
- `waiting`
- `reference`

Primärer Bearbeitungsstatus bleibt getrennt von horizontalen Beziehungen und Metadaten.

## 11. Item ↔ Item

Arbeit wird über generische Item-Kanten strukturiert:

```text
item_relations
- from_item_id
- to_item_id
- type
```

Vorgesehene Relationstypen:

- `part_of`
- `depends_on`
- `related`
- `blocks`
- `follows`
- `derived_from`

Ein Vorgang/Paket ist selbst ein Item.

## 12. Tags

Tags bleiben bewusst separat vom Context-Graphen.

```text
tags
item_tags
```

Context ist bewusst gepflegte Struktur. Tags sind schnelle, flexible Querschnittsmarker.

## 13. Tages-/Sprint-Auswahl

Ein Sprint ist eine datierte Auswahl von Items.

```text
sprints
- id
- date
- state

sprint_items
- sprint_id
- item_id
- position
- kind: focus | optional
```

Das Planungsdatum ist explizit wählbar. Offene Punkte eines früheren Sprints können bewusst übernommen werden.

## 14. Föderierte Quellen

IMP erzwingt keine globale Source of Truth.

```text
sources
source_objects
```

Ein externes Objekt kann beispielsweise in GitHub, Jira, Outlook, YAML/Git oder einer SQL-Datenquelle fachlich führend bleiben.

IMP speichert dazu:

- normalisierte Projektion,
- Source-Identität,
- Sync-/Drift-Zustand,
- IMP-eigene Context-, Principal-, Tag- und Sprint-Overlays.

## 15. Source State / Drift

Vorgesehene Zustände:

- `active`
- `missing`
- `stale`
- `error`
- `detached`
- `deleted`

Ein einmal fehlendes Quellobjekt wird nicht automatisch gelöscht.

## 16. Architekturgrundsatz

Die drei Graphbereiche haben unterschiedliche Bedeutung:

```text
Context-Graph
  = Wo / in welchem fachlichen Zusammenhang?

Principal-Graph
  = Wer / welche Gruppe?

Item-Graph
  = Was hängt fachlich oder operativ zusammen?
```

Die Kanten zwischen diesen Bereichen verbinden die Sichten, ohne die Knotentypen miteinander zu vermischen.
