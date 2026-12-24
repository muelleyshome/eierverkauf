# CLAUDE.md

Orientierung für Claude Code (claude.ai/code) in diesem Repository.

## Projekt

Auswertung von Eierverkäufen für **Kerba Bio-Ei GbR**: FastAPI + SQLite, React/Vite. Läuft im
LAN ohne Internet und bewusst **ohne Login**, produktiv in einem Debian-13-LXC unter
`/opt/eierverkauf/`. Oberfläche, Logs und Fehlermeldungen sind **deutsch**.

- `README.md`: Kurzreferenz und Projektstruktur
- `DEPLOYMENT.md`: Installation, Updates, Backup, Fehlersuche
- `docs/design.md`: **verbindliche Design-Regeln**, vor jeder Änderung an der Oberfläche lesen

Das Repository ist öffentlich. `eierverkauf update` zieht `origin/main`: **Ein Push auf main ist
beim nächsten Update produktiv.**

## Befehle

```bash
bash dev-setup.sh                     # einmalig (Windows: .\dev-setup.ps1)
bash dev-start.sh                     # Backend 8050, Vite 5173 (Windows: .\dev-start.ps1)
.venv/bin/python -m pytest            # Backend, eigene SQLite-Datei je Test
cd frontend && npm run test           # Vitest, nur reine Funktionen (kein jsdom)
cd frontend && npm run build          # Typprüfung + Build nach frontend/dist/
docker compose up --build             # wie Produktion, inkl. PDF-Bibliotheken
```

Vor jedem Commit alle drei Prüfungen. Neue Endpunkte und Filter mit Integrationstest über
`TestClient(main.app)`. PDF-Export braucht GTK/Pango und geht unter Windows meist nur in Docker.
Auf Windows `python -m pip` statt `pip.exe` verwenden.

Die App nie zum Ausprobieren gegen echte Daten starten: Sie migriert beim Start. Andere
Datenbank über `EIERVERKAUF_DB`.

## Backend

- **Reihenfolge in `main.py`:** Router vor dem StaticFiles-Mount. Middleware von außen nach
  innen: `api/diagnose.py` (meldet Anfragen über 5 s; `SIGUSR1` schreibt Thread-Stacks), dann
  `api/sicherheit.py` (Host-Liste `EIERVERKAUF_ALLOWED_HOSTS`, Origin-Prüfung schreibender
  Anfragen, Schutz-Header). Schreibende Endpunkte nicht daran vorbei bauen.
- **Fehler:** `detail` ist ein deutscher Text für die Oberfläche. Interne Fehler → 500 mit
  allgemeiner Meldung, Einzelheiten ins Protokoll.
- **SQL** liegt in `data/queries.py` und `data/verlauf.py`, ohne ORM. Zeitraum- und Kundenfilter
  nur über `_zeitraum_filter`; Query-Parameter `kunden` über `kunden_param`. Die Seite Ranking
  nutzt den Kundenfilter bewusst nicht.
- **Kunden** werden nach Nummer gruppiert und tragen den jüngsten Namen (`_NAMEN_CTE`); Belege
  behalten den damaligen. Kundennummern bleiben Text (`15.100.008` ≠ `15100008`).
- **Netto:** Retouren sind negative Positionen, alle Summen sind netto. In `dashboard_kpis()`
  gilt `brutto + retouren = netto`.
- **Vorjahr:** Vergleichswerte als zusätzliche, nullbare Felder liefern, nicht als neue Endpunkte.
- **`/api/verlauf`:** Abschnitte beginnen bei `von` (Wochen also nicht montags), damit das Vorjahr
  positionsgleich liegt. Der Zeitraumvergleich rechnet immer in Monaten.

### Migrationen (`data/db.py`)

`init_db()` läuft bei jedem Start und muss wiederholbar sein. Vor jeder Migration `_datei_backup`
aufrufen (inklusive WAL-Checkpoint, sonst fehlt der Kopie Inhalt). `SCHEMA_SQL` und die
`CREATE`-Blöcke der Rebuild-Migrationen synchron halten.

### CSV-Importer (`data/importer.py`)

Reihenfolge nicht ändern:

1. Kopfzeile in den ersten 30 Zeilen **suchen**, keine feste Zeilenzahl annehmen.
2. Spalten nach Namen zuordnen. Die Reihenfolge in `HEADER_PATTERNS` ist Priorität (Spezielles
   zuerst). Spalten namens `#`: die erste ist die Kundennummer, die zweite der PackCode.
3. Fehlende Pflichtspalte → Fehler, fehlende wichtige Spalte → Hinweis in `header_warnungen`.

- **Keine Zeile still verwerfen:** fehlerhafte und doppelte Zeilen mit echter CSV-Zeilennummer
  protokollieren. Nur Summenzeilen nach der letzten Datumszeile werden abgeschnitten.
- **Duplikate:** Index `ux_vkp_dedup` mit `COALESCE`. Der Zähler für `key_lauf` in `import_csv()`
  muss exakt dieselbe Normalisierung nutzen (`None` → `''`, bei `pack_code` `-1`).
- **`berechne_eier()`:** PACK 110 × 10, PACK 111 × 6, `stk` oder leer × 1, `kg` → `None`. Faktoren
  sind in der App konfigurierbar.
- **`normiere_artikel()`** vergibt feste Codes. Änderungen brauchen eine Migration des Bestands
  und Anpassung von `frontend/src/lib/artikel.ts`.

### Export (`export/`)

CSV-Inhalte gelten als feindlich: im PDF jeden Wert mit `html.escape` maskieren und nur mit
`pdf_url_fetcher()` rendern, in Excel Text mit `data_type="s"` schreiben (keine Formeln). Titel
und Datumstexte kommen aus `export/darstellung.py`.

## Frontend (`frontend/src/`)

- Zeitraum und Kundenfilter kommen aus `ZeitraumContext` und `KundenFilterContext`, nie aus
  eigenem State. Datumsfelder erst nach `pruefeZeitraum(...) === null` übernehmen.
- Daten laden mit `useLaden` und `useCallback`; Fehlertexte nur über `fehlerText()`.
- API-Aufrufe und Typen in `api/client.ts`, ohne `any`.
- Zahlen, Datum, Währung nur über `lib/formatierung.ts`; Datum bilden mit `isoDatumLokal()`, nie
  `toISOString()` (Vortag in MEZ). Artikelnamen über `artikelLabel()`.

## Release

Nur auf Wunsch. Synchron ändern: `VERSION`, `version` in `main.py`, `CHANGELOG.md` (Abschnitt und
Link-Referenzen am Ende; Schemaänderungen unter „Datenmigration"). Dann annotierter Tag
`vX.Y.Z`. Für v1.10.0 gibt es absichtlich keinen Tag.

## Deployment-Skripte

- `install.sh` richtet ein und repariert, `eierverkauf-helper.sh` verwaltet. Beide lassen sich per
  `source` laden und sind getestet (`tests/test_installer.py`, `tests/test_helper_*.py`).
- **Rechtetrennung:** root führt `/usr/local/bin/eierverkauf` (Kopie, kein Symlink), `pip` und
  `npm` aus. Der Code gehört root, dem Dienstkonto nur `data/`, `uploads/`, `logs/`. Nie
  `chown -R eierverkauf` auf Code, `venv` oder `.git`.
- `do_update` nicht in `if` oder mit `||` aufrufen: bash schaltet darin `set -e` ab, und Fehler
  blieben unbemerkt.
- Der Installer kopiert ohne `.git`; danach ist DEPLOYMENT.md §4.5 von Hand nötig.
