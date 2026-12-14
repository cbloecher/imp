# IMP – Integrated Management Plane

IMP bündelt Aufgaben, Ideen, Vorgänge und Prioritäten über mehrere Organisationen, Funktionen, Themen und bestehende Systeme hinweg.

IMP ersetzt Jira, Outlook, Teams, Kalender, GitHub oder andere operative Systeme **nicht**. Es bildet die persönliche Steuerungsebene darüber.

## Problem

Arbeit entsteht heute verteilt:

- auf dem klassischen Schreibtischzettel,
- in E-Mails und Kalendern,
- in Jira, Teams, Planner oder anderen Fachsystemen,
- in Git-Repositories und YAML/Markdown-Dateien,
- in Datenbanken,
- aus Gesprächen, Recherchen und spontanen Ideen.

Dabei vermischen sich Ideen, unverbindliche nächste Schritte und harte Verpflichtungen. Gleichzeitig gehören Themen zu unterschiedlichen Organisationen, Funktionen und fachlichen Bereichen.

IMP soll diese Arbeit **erfassen, zusammenführen, strukturieren, zerlegen, bündeln, filtern und priorisieren**, ohne bestehende Source-of-Truth-Systeme unnötig zu ersetzen.

## Architekturgrundsatz: föderierte Quellen

IMP benötigt nicht eine einzige globale Source of Truth.

Stattdessen kann jedes Objekt dort fachlich führend bleiben, wo es entsteht:

- Jira-Ticket → Jira
- Outlook-Termin → Outlook / Kalender
- GitHub-Issue → GitHub
- YAML-/Markdown-Item → entsprechendes Data-Repository
- natives IMP-Item → IMP-PostgreSQL

IMP normalisiert diese Quellen in ein gemeinsames Modell und führt sie in einem lokalen, materialisierten Arbeitsgraphen zusammen.

```text
Jira ---------\
Outlook -------\
GitHub ---------+--> Source Adapter --> IMP Arbeitsgraph --> Views / Sprint / Suche
YAML / Git -----/
SQL / DB -------/
IMP PostgreSQL -/
```

PostgreSQL ist dabei:

- operative Heimat nativer IMP-Objekte,
- lokaler Index und materialisierte Projektion externer Quellen,
- Speicher für IMP-eigene Overlays wie Priorität, Sprint, Tags oder persönliche Zuordnungen.

Externe Quellen behalten ihre jeweilige fachliche Autorität.

## Leitgedanken

1. **Capture first** – neue Gedanken dürfen zunächst ungeordnet in einer Inbox landen.
2. **Idee ist nicht Aufgabe** – unterschiedliche Verbindlichkeitsgrade bleiben sichtbar.
3. **Föderierte Sources of Truth** – jedes Objekt kann in seiner Ursprungquelle führend bleiben.
4. **IMP als Overlay** – persönliche Steuerungsdaten können externe Objekte ergänzen, ohne sie vollständig zu kopieren.
5. **Arbeitsgraph statt starrer Baum** – Vorgänge, Beziehungen und Kontextknoten bilden einen Graphen.
6. **Mehrfachzuordnung** – ein Item kann mehreren Organisationen, Funktionen, Themen und Tags angehören.
7. **Materialisierte lokale Sicht** – PostgreSQL führt Quellen für Suche, Filter, Graph und Sprint zusammen.
8. **Drift sichtbar machen** – fehlende, veraltete oder gelöschte Quellobjekte werden erkannt und nicht stillschweigend entfernt.
9. **Reparierbarkeit** – verwaiste Referenzen können neu zugeordnet, übernommen oder bewusst entfernt werden.
10. **Offene Integrationsarchitektur** – neue Source Adapter sollen ohne Änderung des Kernmodells ergänzt werden können.

## Begriffe

- **Item** – generisches Objekt in IMP.
- **Idee** – interessant, aber noch keine Verpflichtung.
- **Next Action** – konkret ausführbarer nächster Schritt ohne zwingenden Termin.
- **Commitment** – verbindliche Aufgabe mit Termin, Zusage oder anderer harter Verpflichtung.
- **Vorgang / Paket** – übergeordnetes Arbeitsthema, das weitere Items bündeln kann.
- **Context** – generischer Strukturknoten; `kind` unterscheidet Organisation, Funktion und Thema.
- **Principal** – Person oder Gruppe; unabhängig davon, ob eine Login-Identität existiert.
- **Tag** – frei verwendbarer, zentral verwalteter Marker.
- **Source Object** – Objekt in einem externen oder internen führenden System.
- **IMP Overlay** – persönliche Steuerungsinformationen, die IMP zu einem Source Object ergänzt.
- **Materialisierte Projektion** – lokale PostgreSQL-Repräsentation für Suche, Filter, Graph und Views.

## Dokumente

- [Konzept](docs/concept.md)
- [Datenmodell](docs/data-model.md)
- [Storage und Quellen](docs/storage.md)
- [Beispiele](examples/)
- [Umsetzung / lokaler Start](docs/implementation.md)

## Technische Arbeitsannahme

Für den ersten PoC:

- PostgreSQL
- FastAPI
- SQLAlchemy / Alembic
- Vue 3
- Bootstrap 5

Authentifizierung, Graph-Darstellung, konkrete Source Adapter und Detail-Schema bleiben noch offen.


## Schnellstart

```bash
cp .env.example .env
docker compose up --build
```

Danach ist das Vue-Frontend unter `http://localhost:5173` und die FastAPI-Dokumentation unter `http://localhost:8000/docs` erreichbar.

Der aktuelle PoC unterstützt bereits:

- schnelle Inbox-Erfassung,
- einen persistierten, rekursiven Context-Graphen mit `Sonstige`-Fallback,
- Konfiguration von Organisation/Funktion/Thema als `Context(kind=…)`,
- lokale Personen und Gruppen sowie verschachtelte Gruppenmitgliedschaften,
- optionale externe Identitätsbindungen für eine spätere Keycloak-Anbindung,
- n:m-Kanten Person/Gruppe ↔ Context und Person/Gruppe ↔ Item,
- Zuordnung eines Items per Baumklick,
- Item-Details mit typisierten Kanten wie Auftraggeber, verantwortlich, delegiert, wartet auf und blockiert durch,
- Mehrfachauswahl und Bündelung zu Vorgängen/Paketen,
- sichtbare Paketstruktur und Zerlegung in Aktionen/Teilvorgänge,
- datierte Tages-Sprints für heute oder morgen,
- `Fokus` / `Optional`, Reihenfolge und bewusste Übernahme offener Punkte vom vorherigen Sprint.

Föderierte Source Objects sind im Datenmodell vorbereitet; konkrete Source Adapter sind der nächste größere Integrationsschritt.


## GUI-Abnahme

Für eine reproduzierbare lokale GUI-Abnahme:

```bash
bash scripts/gui-acceptance-start.sh
```

Damit wird ein definierter Demo-Datensatz geladen und der getestete Commit samt Build-Zeit in der Oberfläche angezeigt. Details zu Reset, Playwright und den CI-Referenzscreenshots stehen in [docs/implementation.md](docs/implementation.md#gui-abnahme).
