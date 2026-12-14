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
13. Organisation → Funktion → Thema ist als eigener Kontextgraph persistiert. Der Baum zeigt dadurch auch leere Strukturknoten mit Zähler 0.
14. `Sonstige` existiert auf Organisation-, Funktions- und Themenebene. Völlig ungeklärte Items bleiben in der Inbox; teilweise klassifizierte Items erhalten für fehlende Ebenen automatisch `Sonstige`. Sobald eine konkrete Zuordnung existiert, wird der jeweilige Fallback am Item entfernt.
15. Pakete/Vorgänge zeigen ihre enthaltenen Items und übergeordneten Vorgänge. Ein Vorgang kann direkt in Aktionen oder Teilvorgänge zerlegt werden; neue Kinder erben Organisation/Funktion/Thema.
16. Die Tagesplanung unterstützt `Fokus` und `Optional`, Reihenfolge sowie die bewusste Übernahme unerledigter Punkte aus dem vorherigen Sprint.
17. Das Planungsdatum ist explizit wählbar. Damit kann morgens der heutige und abends bereits der morgige Sprint vorbereitet werden.

Der Baum ist eine Projektion des Arbeitsgraphen, nicht die Datenstruktur selbst.

## Föderierte Quellen

Das Datenbankschema enthält bereits `sources` und `source_objects`.

Externe Connectoren sind im ersten Slice noch nicht implementiert. Der erwartete Fluss ist:

```text
Quelle → Adapter → Source Object → IMP Item + Overlay → UI
```

Damit kann der PoC zunächst mit nativen IMP-Items arbeiten, ohne später die Architektur für GitHub, YAML, SQL, Jira oder Outlook umzubauen.

## Nächste Schritte

- Kontextgraph komfortabler pflegen: vorhandene Funktionen/Themen an weitere Eltern hängen, Relationen lösen/archivieren
- optional zusätzlich Drag & Drop vom Item auf Baumknoten
- weitere Relationstypen wie `depends_on`, `blocks`, `related` in der UI pflegen
- Sprint-Historie und Abschluss eines Tages-Sprints
- Querschnittsansichten für Überfällig, Demnächst, Warten auf und blockiert
- Source-Adapter-Interface
- erster Adapter: YAML/JSON oder GitHub
- Authentifizierung über Keycloak/OIDC
- Tests und CI


## Context- und Principal-Refactor

Organisation, Funktion und Thema werden technisch als generische `Context`-Knoten geführt. Ihre fachliche Bedeutung bleibt über `kind` erhalten.

Die Struktur wird unter **Einstellungen** gepflegt. Dort lassen sich:

- Contexts anlegen,
- Contexts n:m über `contains` verbinden,
- Personen und Gruppen lokal anlegen,
- Personen mehreren Gruppen zuordnen,
- Gruppen in mehreren anderen Gruppen verschachteln,
- Personen/Gruppen n:m mit Contexts verbinden.

Für Personen und Gruppen gilt:

```text
Principal
- kind: person | group
```

Es gibt bewusst kein `isUser`-Flag. Eine Person oder Gruppe kann optional über `principal_external_bindings` mit einem Keycloak-User bzw. einer Keycloak-Gruppe verbunden werden.

Item-Zuordnungen zu Personen/Gruppen sind typisierte n:m-Kanten. Initial in der GUI vorgesehen:

- Auftraggeber (`requester`)
- verantwortlich (`responsible`)
- delegiert an (`delegated_to`)
- wartet auf (`waiting_for`)
- blockiert durch (`blocked_by`)
- beteiligt (`participant`)

Gruppenmitgliedschaft wird als gerichtete `member_of`-Kante modelliert. Person→Gruppe und Gruppe→Gruppe sind erlaubt. Zyklische Gruppenverschachtelung wird abgewiesen.

Der Refactor ist bewusst ein Pre-Production-Cutover ohne Legacy-Kompatibilität.


## Item-Relationen

Item↔Item-Beziehungen sind typisierte, gerichtete Kanten.

Unterstützte Relationstypen:

- `part_of`
- `depends_on`
- `blocks`
- `related`
- `follows`
- `derived_from`

Die Arbeitsoberfläche verwendet fachliche Bezeichnungen relativ zum aktuell geöffneten Item, z. B. `ist Teil von` / `enthält` oder `blockiert` / `wird blockiert von`.

`related` ist semantisch symmetrisch und wird intern nur einmal gespeichert. Für `part_of`, `depends_on`, `blocks`, `follows` und `derived_from` werden gerichtete Zyklen verhindert.

Bestehende `part_of`-Kanten können gelöst und anschließend zu einem anderen Vorgang neu angelegt werden; damit lassen sich Items zwischen Paketen umhängen.


## Operative Views

Unter `Operativ` bündelt IMP abgeleitete Arbeitsansichten. Sie verändern keine Items, sondern filtern den Arbeitsgraphen:

- `Heute` – Fälligkeit am aktuellen lokalen Datum
- `Überfällig` – Fälligkeit vor heute
- `Demnächst` – Fälligkeit in den nächsten 7 Tagen, ohne heute
- `Wiedervorlage` – `review_after <= heute`
- `Blockiert` – aktive eingehende `blocks`-Kante oder `blocked_by`-Principal-Kante
- `Warten auf` – `waiting_for`-Principal-Kante
- `Delegiert` – `delegated_to`-Principal-Kante
- `Vorgänge ohne Next Action` – offener Vorgang ohne offene ausführbare Action/Commitment, auch über Teilvorgänge geprüft

Die Filter sind mit `context_path`, Tags, Principals und Status kombinierbar. Der Navigationsbaum zeigt für jede operative Sicht einen Zähler; der Knoten `Operativ` zeigt die Anzahl unterschiedlicher Items, die in mindestens einer operativen Sicht vorkommen.


## Review- und Sprint-Lifecycle

Pro Kalendertag existiert genau ein Sprint.

Zustände:

- `open` – planbar und veränderbar
- `closed` – abgeschlossen und nur lesbar

Beim Abschluss wird für jedes Sprint-Item eine Review-Entscheidung gespeichert:

- `done` – Item ist erledigt, verworfen oder archiviert
- `pool` – Item bleibt offen, wird aber nicht automatisch weitergetragen
- `carry_over` – Item wurde bewusst in einen späteren Sprint übernommen

Der Review des Ziel-Sprints zeigt offene Items des vorherigen Sprints einzeln zur Auswahl. Nicht ausgewählte Items bleiben im Pool. Fokus/Optional und Reihenfolge werden bei der Übernahme erhalten.

Geschlossene Sprints bleiben über die Historie auswählbar. Ein Sprint kann für Korrekturen explizit wieder geöffnet werden; IMP erzeugt nie einen zweiten Sprint für dasselbe Datum.

Damit ist der tägliche Kreislauf:

```text
Pool
 → Tagesplanung
 → Sprint
 → Abarbeitung
 → Abschluss
 → offene Items: Pool oder bewusste Übernahme
 → nächster Sprint
```


## Volltextsuche und Facetten

Die Arbeitsliste lässt sich zusätzlich zur Baum-/View-Auswahl über kombinierbare Facetten verfeinern.

Unterstützt:

- PostgreSQL-Volltextsuche über Titel und Beschreibung
- Contexts (Organisation, Funktion, Thema)
- Personen/Gruppen
- Tags
- Status
- Item-Typ

Semantik:

- mehrere Contexts, Principals und Tags werden mit **UND** verknüpft,
- mehrere Status- oder Typwerte werden innerhalb der jeweiligen Facette mit **ODER** verknüpft,
- unterschiedliche Facetten werden miteinander mit **UND** kombiniert.

Beispiel:

```text
FKM + IT + Alex + Security + (offen | aktiv)
```

Die Facetten zeigen Trefferzahlen für den aktuellen Arbeitsbereich. Baumknoten und operative Views bleiben der Grundbereich und werden durch Facetten weiter eingeschränkt.

### Gespeicherte Views

Eine gespeicherte View enthält:

- den aktuellen Grundbereich (z. B. Context-Knoten oder operative View),
- Suchtext,
- ausgewählte Contexts,
- Principals,
- Tags,
- Status und Typen.

Bis zur Benutzeranbindung sind gespeicherte Views lokal für die IMP-Instanz. Eine spätere Zuordnung zu einem Principal/User kann ergänzt werden, ohne das Filterformat zu ändern.


## Inbox-Bulkbearbeitung

Markierte Items können gemeinsam nachklassifiziert werden.

Bulk-Aktionen:

- Context hinzufügen/entfernen
- Tag hinzufügen/entfernen
- Person/Gruppe mit typisierter Rolle zuordnen/entfernen
- Item-Typ setzen
- Status setzen
- als Fokus/Optional in den gewählten Sprint aufnehmen oder daraus entfernen
- weiterhin mehrere Items zu einem Vorgang/Paket bündeln

Die API arbeitet atomar. Ungültige Referenzen, widersprüchliche Add/Remove-Aktionen oder ein geschlossener Ziel-Sprint brechen die gesamte Bulk-Aktion ab.

Contexts und Tags werden standardmäßig **ergänzt**, nicht ersetzt. Damit zerstört eine gemeinsame Nachklassifizierung keine bereits vorhandenen Zuordnungen.

### Review-Tastatur

Außerhalb von Eingabefeldern:

- `A` – alle sichtbaren Items markieren
- `X` – aktuell geöffnetes Item markieren/abwählen
- `J` – nächstes Item
- `K` – vorheriges Item
- `Esc` – Auswahl löschen

Nach einer Bulk-Klassifizierung wird die Liste neu geladen. Verlässt ein Item dadurch die aktuelle View – insbesondere `Inbox / ungeordnet` – verschwindet es automatisch aus der Auswahl.


## Context- und Principal-Administration

Die Einstellungen verwenden einen Master/Detail-Editor.

### Contexts

- Name und Beschreibung ändern; der technische `slug` bleibt stabil
- archivieren und reaktivieren
- Fallback-Contexts (`Sonstige`) sind gegen Archivierung geschützt
- Reihenfolge innerhalb eines Context-Typs ändern; `Sonstige` bleibt zuletzt
- mehrere Elternknoten direkt am Context pflegen
- Kindkanten anzeigen, hinzufügen und lösen
- zyklische `contains`-Kanten werden vom Backend abgewiesen und als Fehler in der GUI angezeigt
- Context↔Principal-Rollen direkt am Context pflegen

Archivierte Contexts bleiben in den Einstellungen sichtbar, wenn „Archivierte anzeigen“ aktiviert ist, werden aber in der Arbeitsoberfläche nicht mehr angeboten.

### Personen und Gruppen

- Name und Beschreibung ändern
- archivieren und reaktivieren
- direkte Gruppenmitgliedschaften am Principal pflegen
- bei Gruppen direkte Mitglieder anzeigen
- externe Identity-Bindings sichtbar verwalten und lösen
- lokale Person/Gruppe bleibt unabhängig von der externen Bindung bestehen

Externe Bindungen sind eindeutig über `provider + external_kind + external_id`. Erneutes Binden derselben externen Identität an denselben Principal ist idempotent; eine Bindung an einen anderen Principal wird als Konflikt abgewiesen.

Konflikte und Zyklusfehler werden in der Einstellungsansicht angezeigt statt als unbehandelter UI-Fehler zu enden.


## Effektiver Principal-Graph

Verschachtelte Gruppen werden transitiv ausgewertet.

### Effektiver Arbeitsumfang

Für eine **Person** gilt:

```text
Person
+ direkte Gruppen
+ alle übergeordneten Gruppen
```

Damit enthält „alles bei Alex“ sowohl direkt Alex zugeordnete Items als auch Items, die einer Gruppe zugeordnet sind, in der Alex direkt oder indirekt Mitglied ist.

Für eine **Gruppe** gilt:

```text
Gruppe
+ direkte Mitglieder
+ alle indirekten Mitglieder
```

Damit enthält „alles Gruppe Einkauf“ auch Arbeit, die einzelnen Mitgliedern oder Untergruppen zugeordnet ist.

Diese Semantik wird einheitlich verwendet für:

- Principal-Facetten,
- gespeicherte Views mit Principal-Filtern,
- die Navigation `Personen / Gruppen`,
- Trefferzahlen.

Die Navigation erzeugt für jeden aktiven Principal eine eigene effektive Arbeitsansicht.

### Vererbung von Context-Rollen

Context↔Principal-Rollen werden bewusst nicht pauschal vererbt.

Vererbbar über Gruppenmitgliedschaften:

- `member`
- `viewer`

Nicht vererbbar:

- `responsible`
- `owner`

Damit führt beispielsweise die Verantwortung einer Gruppe nicht automatisch dazu, dass jedes Gruppenmitglied persönlich als verantwortlich gilt. Sicht-/Mitgliedschaftsrechte können dagegen transitiv wirken.

Die effektiven Gruppen, Mitglieder und Context-Rollen werden in den Principal-Details angezeigt. Dieses Modell bildet zugleich die Grundlage für eine spätere lokale Autorisierung nach Keycloak-Authentifizierung.


## Änderungshistorie

Wesentliche Änderungen an einem Item werden als strukturierte Events gespeichert:

```text
item_events
- id
- item_id
- event_type
- data JSONB
- actor_principal_id?
- created_at
```

Der Actor ist bereits optional vorgesehen. Solange noch keine Authentifizierung aktiv ist, bleibt er leer; nach der Keycloak-Anbindung kann dort der lokale Principal des angemeldeten Benutzers hinterlegt werden.

Initial protokolliert IMP:

- `item.created`
- `item.updated` – Titel, Beschreibung, Typ, Status, Fälligkeit, Wiedervorlage
- `contexts.changed`
- `tags.changed`
- `principal.added` / `principal.removed`
- `relation.added` / `relation.removed`
- `bundle.created`
- `sprint.added` / `sprint.removed`
- `sprint.kind_changed`
- `sprint.carried_over`

Events werden nur bei tatsächlichen Änderungen erzeugt. Idempotente API-Aufrufe erzeugen keinen zusätzlichen Verlauf.

Relationen werden auf beiden betroffenen Items protokolliert. Dadurch ist z. B. sowohl am Paket als auch am enthaltenen Item nachvollziehbar, wann eine `part_of`-Kante angelegt oder gelöst wurde.

Die Detailansicht lädt die Historie separat und zeigt zunächst die letzten acht Events kompakt an; ältere Events können aufgeklappt werden. Die Nutzdaten bleiben strukturiert, sodass sie später auch für Audit, Filter oder Actor-Auswertung genutzt werden können.


## Drag & Drop und Keyboard-Workflow

Drag & Drop ergänzt die vorhandenen expliziten Bedienwege; keine Funktion ist ausschließlich per Drag erreichbar.

### Drag & Drop

Aus der Arbeitsliste kann ein Item gezogen werden:

- auf einen Context-Knoten im Navigationsbaum → der vollständige Context-Pfad wird dem Item hinzugefügt,
- auf einen Vorgang/Paket in einer normalen Arbeitsliste → eine `part_of`-Relation wird angelegt,
- in der Sprint-Ansicht auf ein anderes Item derselben Gruppe → Reihenfolge innerhalb `Fokus` bzw. `Optional` wird geändert.

Wichtige Regeln:

- Context-Drop behält die aktuelle View bei. Ein neu klassifiziertes Inbox-Item verschwindet dadurch unmittelbar aus `Inbox / ungeordnet`.
- Sprint-Drag ist ausschließlich Sortierung; Paketbeziehungen können dort nicht versehentlich per Drop entstehen.
- Fokus und Optional werden nicht durch Drag vermischt.
- Geschlossene Sprints sind gegen Drag-Sortierung gesperrt.
- Die bestehenden Pfeiltasten, der Zuordnen-Modus und der Relationseditor bleiben als Alternativen erhalten.
- Auf Geräten mit grobem Touch-Pointer werden Drag-Hinweise ausgeblendet; die normalen Bedienwege bleiben bestehen.

### Globale Arbeitstastatur

Außerhalb von Eingabefeldern:

- `C` oder `N` – Quick Capture fokussieren
- `I` – Inbox öffnen
- `R` – Tages-/Sprint-Review öffnen
- `J` – nächstes sichtbares Item
- `K` – vorheriges sichtbares Item
- `X` – aktuelles Item markieren/abwählen
- `A` – alle sichtbaren Items markieren
- `Esc` – Auswahl löschen

Sobald der Fokus in einem Input, Select, Textarea oder editierbaren Bereich liegt, greifen diese globalen Kürzel nicht.


## GUI-Abnahme

Vor einer manuellen GUI-Abnahme wird IMP mit einem reproduzierbaren Demo-Datensatz gestartet.

### Ein-Kommando-Start

Vom Repository-Root:

```bash
bash scripts/gui-acceptance-start.sh
```

Das Skript:

1. ermittelt den aktuellen Git-Commit,
2. setzt eine UTC-Build-Zeit,
3. startet PostgreSQL, Backend und Frontend per Docker Compose,
4. wartet auf den Backend-Healthcheck,
5. setzt die Anwendungsdaten auf den definierten GUI-Demo-Datensatz zurück.

Danach:

- Frontend: `http://127.0.0.1:5173`
- Backend/OpenAPI: `http://127.0.0.1:8000/docs`

Der aktuell getestete Stand ist rechts oben sichtbar:

```text
PoC
<Commit> · <Build-Zeit>
```

Die Werte kommen aus `IMP_BUILD_COMMIT` und `IMP_BUILD_TIME`. Im CI entspricht der Commit dem GitHub-SHA.

### Demo-Datensatz zurücksetzen

Bei laufender Compose-Umgebung:

```bash
bash scripts/gui-demo-reset.sh
```

Der Reset ist absichtlich **kein HTTP-Endpunkt**. Er ist nur per CLI möglich und benötigt `IMP_ALLOW_DEMO_RESET=true`. Das Hilfsskript setzt diese Freigabe ausschließlich für den Reset-Prozess.

Der Demo-Datensatz enthält gezielt:

- zwei ungeordnete Inbox-Items,
- FKM/IT/Informationssicherheit sowie FKM/Strategie/KI,
- Personen und verschachtelte Gruppen,
- Verantwortlichkeit, Delegation und `waiting_for`,
- ein Paket mit Teilaufgaben,
- eine Blockierung,
- überfällige, heutige und demnächst fällige Items,
- Tags und eine gespeicherte Filter-View,
- einen offenen Tages-Sprint mit Fokus/Optional,
- einen abgeschlossenen Vortag mit offenem Review-Kandidaten,
- strukturierte Item-Historie.

Der Reset löscht nur IMP-Anwendungsdaten und baut sie neu auf. Schema und Alembic-Migrationsstand bleiben unverändert.

### Playwright GUI-Smoke

`frontend/e2e/gui-smoke.spec.ts` prüft die wichtigsten GUI-Wege und erzeugt Referenzscreenshots:

1. `01-inbox.png`
2. `02-filter-facets.png`
3. `03-item-history-relations.png`
4. `04-sprint-review.png`
5. `05-settings-principal.png`

Zusätzlich wird geprüft:

- Build-Kennung ist sichtbar und enthält eine Build-Zeit,
- zentrale Demo-Elemente sind erreichbar,
- während des Tests tritt kein ungefangener JavaScript-`pageerror` auf.

Der GitHub-CI-Job `gui-smoke` startet PostgreSQL, Backend und Vite separat, setzt den Demo-Datensatz zurück, installiert Chromium und führt Playwright aus.

Die Screenshots und der Playwright-Report werden für 14 Tage als CI-Artefakt gespeichert:

```text
imp-gui-reference-<github-sha>
```

Damit kann eine manuelle GUI-Abnahme immer einem konkreten Commit und einem reproduzierbaren Ausgangszustand zugeordnet werden.
