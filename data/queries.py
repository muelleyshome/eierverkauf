"""Alle SQL-Abfragen für Auswertungen. Reine Datenzugriffsschicht."""
from __future__ import annotations

import time
from typing import Optional, Sequence

from .db import get_conn

# Filter-Helper -------------------------------------------------------------

def _zeitraum_filter(
    von: Optional[str],
    bis: Optional[str],
    prefix: str = "WHERE",
    kunden: Optional[Sequence[str]] = None,
) -> tuple[str, list]:
    """Liefert SQL-Snippet '<prefix> <bedingungen>' + Parameter.

    Bedingungen: Rechnungsdatum im Zeitraum und — falls ``kunden`` nicht
    leer — ``kundennummer IN (…)`` (Kundenfilter, seit v1.16.0).
    """
    bedingungen: list[str] = []
    params: list = []
    if von:
        bedingungen.append("rechnungsdatum >= ?")
        params.append(von)
    if bis:
        bedingungen.append("rechnungsdatum <= ?")
        params.append(bis)
    if kunden:
        platzhalter = ", ".join("?" for _ in kunden)
        bedingungen.append(f"kundennummer IN ({platzhalter})")
        params.extend(kunden)
    if not bedingungen:
        return "", []
    return f" {prefix} " + " AND ".join(bedingungen) + " ", params


# Jüngste Namensschreibweise je Kunde (gesamter Bestand, unabhängig vom Filter):
# nach einer Umbenennung erscheint ein Kunde überall genau einmal.
# SQLite-Garantie: bei einem einzelnen MAX() stammen die übrigen Spalten aus der
# Max-Zeile.
_NAMEN_CTE = """
    WITH namen AS (
        SELECT kundennummer AS nr, kundenname AS name, MAX(rechnungsdatum)
        FROM verkaufspositionen
        GROUP BY kundennummer
    )
"""


def _row_to_dict(row) -> dict:
    return {k: row[k] for k in row.keys()}


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

def dashboard_kpis(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> dict:
    """KPI-Kacheln: Gesamteier, Umsatz, Anzahl Kunden, Anzahl Positionen.

    Die Summen sind Netto (Retouren/Gutschriften stehen als negative
    Positionen in der Tabelle). Für den Beleg-Abgleich gegen Brutto-Reports
    der Warenwirtschaft werden Brutto und Retouren zusätzlich ausgewiesen —
    je Kennzahl gilt: brutto + retouren = netto (retouren sind negativ).
    """
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        SELECT
            COALESCE(SUM(eier_stueck), 0)              AS gesamt_eier,
            COALESCE(SUM(gesamt), 0)                   AS umsatz,
            COUNT(DISTINCT kundennummer)               AS anzahl_kunden,
            COUNT(*)                                   AS anzahl_positionen,
            COALESCE(SUM(CASE WHEN eier_stueck > 0 THEN eier_stueck END), 0) AS brutto_eier,
            COALESCE(SUM(CASE WHEN eier_stueck < 0 THEN eier_stueck END), 0) AS retouren_eier,
            COALESCE(SUM(CASE WHEN gesamt > 0 THEN gesamt END), 0)           AS brutto_umsatz,
            COALESCE(SUM(CASE WHEN gesamt < 0 THEN gesamt END), 0)           AS retouren_umsatz
        FROM verkaufspositionen
        {wh}
    """
    conn = get_conn()
    try:
        row = conn.execute(sql, params).fetchone()
        return _row_to_dict(row) if row else {}
    finally:
        conn.close()


def top5_kunden(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        {_NAMEN_CTE}
        SELECT kundennummer, name AS kundenname,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz
        FROM verkaufspositionen JOIN namen ON nr = kundennummer
        {wh}
        GROUP BY kundennummer
        ORDER BY eier DESC
        LIMIT 5
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def top5_artikel(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    """Fünf umsatzstärkste Artikel (Karte „Umsatz nach Verpackung")."""
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        SELECT artikel_code,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(menge), 0)       AS menge,
               COALESCE(SUM(gesamt), 0)      AS umsatz
        FROM verkaufspositionen
        {wh}
        GROUP BY artikel_code
        ORDER BY umsatz DESC
        LIMIT 5
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Kunden
# ---------------------------------------------------------------------------

def kunden_uebersicht(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        {_NAMEN_CTE}
        SELECT kundennummer, name AS kundenname,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz,
               COUNT(*)                       AS positionen,
               MAX(rechnungsdatum)            AS letzter_kauf
        FROM verkaufspositionen JOIN namen ON nr = kundennummer
        {wh}
        GROUP BY kundennummer
        ORDER BY eier DESC
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def kunde_monate(kundennummer: str, von: Optional[str], bis: Optional[str]) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, prefix="AND")
    sql = f"""
        SELECT substr(rechnungsdatum, 1, 7) AS monat,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz,
               COUNT(*)                       AS positionen
        FROM verkaufspositionen
        WHERE kundennummer = ?
        {wh}
        GROUP BY monat
        ORDER BY monat
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, [kundennummer, *params]).fetchall()]
    finally:
        conn.close()


def kunde_jahresvergleich(kundennummer: str, jahr: int) -> list[dict]:
    """12 Zeilen (Monat 1..12) mit Werten Jahr + Vorjahr."""
    sql = """
        SELECT CAST(substr(rechnungsdatum, 6, 2) AS INTEGER) AS monat,
               CAST(substr(rechnungsdatum, 1, 4) AS INTEGER) AS jahr,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz
        FROM verkaufspositionen
        WHERE kundennummer = ?
          AND substr(rechnungsdatum, 1, 4) IN (?, ?)
        GROUP BY monat, jahr
        ORDER BY monat, jahr
    """
    conn = get_conn()
    try:
        rows = conn.execute(sql, [kundennummer, str(jahr), str(jahr - 1)]).fetchall()
    finally:
        conn.close()

    daten: dict[int, dict] = {m: {"monat": m, "jahr": 0.0, "vorjahr": 0.0,
                                  "jahr_umsatz": 0.0, "vorjahr_umsatz": 0.0,
                                  "jahr_eier_umsatz": 0.0, "vorjahr_eier_umsatz": 0.0,
                                  "differenz": 0.0, "differenz_umsatz": 0.0} for m in range(1, 13)}
    for r in rows:
        m = r["monat"]
        if r["jahr"] == jahr:
            daten[m]["jahr"] = float(r["eier"])
            daten[m]["jahr_umsatz"] = float(r["umsatz"])
            daten[m]["jahr_eier_umsatz"] = float(r["eier_umsatz"])
        else:
            daten[m]["vorjahr"] = float(r["eier"])
            daten[m]["vorjahr_umsatz"] = float(r["umsatz"])
            daten[m]["vorjahr_eier_umsatz"] = float(r["eier_umsatz"])
    for d in daten.values():
        d["differenz"] = d["jahr"] - d["vorjahr"]
        d["differenz_umsatz"] = d["jahr_umsatz"] - d["vorjahr_umsatz"]
    return list(daten.values())


# ---------------------------------------------------------------------------
# Artikel
# ---------------------------------------------------------------------------

def artikel_uebersicht(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        SELECT artikel_code,
               COALESCE(SUM(menge), 0)       AS menge,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz,
               COUNT(*)                       AS positionen
        FROM verkaufspositionen
        {wh}
        GROUP BY artikel_code
        ORDER BY umsatz DESC
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def artikel_monate(
    code: str, von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, prefix="AND", kunden=kunden)
    sql = f"""
        SELECT substr(rechnungsdatum, 1, 7) AS monat,
               COALESCE(SUM(menge), 0)       AS menge,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz
        FROM verkaufspositionen
        WHERE artikel_code = ?
        {wh}
        GROUP BY monat
        ORDER BY monat
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, [code, *params]).fetchall()]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Belege
# ---------------------------------------------------------------------------

def belege_uebersicht(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    """Aggregat pro Rechnung: Eier, Umsatz, Positionen. Sortiert nach Eier DESC.

    Gruppierung schließt ``rechnungsdatum`` ein, weil der UNIQUE-Constraint ab
    v1.0.4 das Datum mit umfasst — derselbe Rechnungsnummer-String an einem
    anderen Tag wird bewusst als separater Beleg geführt. ``kundenname`` ist die
    Schreibweise auf dem Beleg (bei mehreren die der letzten Position).
    """
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        SELECT rechnungsnummer,
               rechnungsdatum,
               kundennummer,
               kundenname,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz,
               COUNT(*)                       AS positionen,
               MAX(id)                        AS letzte_id
        FROM verkaufspositionen
        {wh}
        GROUP BY rechnungsnummer, rechnungsdatum, kundennummer
        ORDER BY eier DESC, rechnungsdatum DESC
    """
    conn = get_conn()
    try:
        return [{k: v for k, v in _row_to_dict(r).items() if k != "letzte_id"}
                for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def beleg_positionen(
    rechnungsnummer: Optional[str], rechnungsdatum: str, kundennummer: Optional[str] = None
) -> list[dict]:
    """Einzelne Positionen eines Belegs (Rechnungsnummer + Datum, optional Kunde).

    ``rechnungsnummer=None`` findet Belege ohne Nummer.
    """
    sql = """
        SELECT artikel_code, beschreibung, menge, einheit, pack_code,
               eier_stueck, preis_einheit, gesamt
        FROM verkaufspositionen
        WHERE rechnungsnummer IS ? AND rechnungsdatum = ?
          AND (? IS NULL OR kundennummer = ?)
        ORDER BY id
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(
            sql, (rechnungsnummer, rechnungsdatum, kundennummer, kundennummer)).fetchall()]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Ranking & Jahresvergleich
# ---------------------------------------------------------------------------

def ranking(
    von: Optional[str], bis: Optional[str], sort: str = "menge", kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    order_col = "umsatz" if sort == "umsatz" else "eier"
    sql = f"""
        {_NAMEN_CTE}
        SELECT kundennummer, name AS kundenname,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz
        FROM verkaufspositionen JOIN namen ON nr = kundennummer
        {wh}
        GROUP BY kundennummer
        ORDER BY {order_col} DESC
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def jahresvergleich(jahr: int, kunden: Optional[Sequence[str]] = None) -> list[dict]:
    """Gesamt-Jahresvergleich Monat 1..12, Jahr vs. Vorjahr (optional nur ``kunden``)."""
    kunden_wh, kunden_params = _zeitraum_filter(None, None, prefix="AND", kunden=kunden)
    sql = f"""
        SELECT CAST(substr(rechnungsdatum, 6, 2) AS INTEGER) AS monat,
               CAST(substr(rechnungsdatum, 1, 4) AS INTEGER) AS jahr,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz
        FROM verkaufspositionen
        WHERE substr(rechnungsdatum, 1, 4) IN (?, ?)
        {kunden_wh}
        GROUP BY monat, jahr
        ORDER BY monat, jahr
    """
    conn = get_conn()
    try:
        rows = conn.execute(sql, [str(jahr), str(jahr - 1), *kunden_params]).fetchall()
    finally:
        conn.close()
    daten: dict[int, dict] = {m: {"monat": m, "jahr": 0.0, "vorjahr": 0.0,
                                  "jahr_umsatz": 0.0, "vorjahr_umsatz": 0.0,
                                  "jahr_eier_umsatz": 0.0, "vorjahr_eier_umsatz": 0.0,
                                  "differenz": 0.0, "differenz_umsatz": 0.0} for m in range(1, 13)}
    for r in rows:
        m = r["monat"]
        if r["jahr"] == jahr:
            daten[m]["jahr"] = float(r["eier"])
            daten[m]["jahr_umsatz"] = float(r["umsatz"])
            daten[m]["jahr_eier_umsatz"] = float(r["eier_umsatz"])
        else:
            daten[m]["vorjahr"] = float(r["eier"])
            daten[m]["vorjahr_umsatz"] = float(r["umsatz"])
            daten[m]["vorjahr_eier_umsatz"] = float(r["eier_umsatz"])
    for d in daten.values():
        d["differenz"] = d["jahr"] - d["vorjahr"]
        d["differenz_umsatz"] = d["jahr_umsatz"] - d["vorjahr_umsatz"]
    return list(daten.values())


def tageswerte(
    von: Optional[str], bis: Optional[str], kunden: Optional[Sequence[str]] = None
) -> list[dict]:
    """Netto-Eier, -Umsatz und Eier-Umsatz je Rechnungsdatum (Basis für ``data.verlauf``)."""
    wh, params = _zeitraum_filter(von, bis, kunden=kunden)
    sql = f"""
        SELECT rechnungsdatum AS datum,
               COALESCE(SUM(eier_stueck), 0) AS eier,
               COALESCE(SUM(gesamt), 0)      AS umsatz,
               COALESCE(SUM(CASE WHEN eier_stueck IS NOT NULL THEN gesamt END), 0) AS eier_umsatz
        FROM verkaufspositionen
        {wh}
        GROUP BY rechnungsdatum
        ORDER BY rechnungsdatum
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def kundenauswahl() -> list[dict]:
    """Alle Kunden des Bestands für den Kundenfilter, nach Name sortiert.

    Ein Kunde kann unter mehreren Namensschreibweisen vorkommen — angezeigt
    wird die jüngste.
    """
    sql = """
        -- SQLite-Garantie: bei MAX() stammen die übrigen Spalten aus der Max-Zeile.
        SELECT kundennummer, kundenname, MAX(rechnungsdatum) AS letzter_kauf
        FROM verkaufspositionen
        GROUP BY kundennummer
        ORDER BY kundenname COLLATE NOCASE, kundennummer
    """
    conn = get_conn()
    try:
        return [{"kundennummer": r["kundennummer"], "kundenname": r["kundenname"]}
                for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


def datenbereich() -> tuple[Optional[str], Optional[str]]:
    """Frühestes und spätestes Rechnungsdatum im Bestand (``(None, None)`` ohne Daten)."""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT MIN(rechnungsdatum) AS von, MAX(rechnungsdatum) AS bis "
            "FROM verkaufspositionen"
        ).fetchone()
    finally:
        conn.close()
    return row["von"], row["bis"]


# ---------------------------------------------------------------------------
# Import-Verwaltung
# ---------------------------------------------------------------------------

def import_historie() -> list[dict]:
    sql = "SELECT * FROM imports ORDER BY id DESC"
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql).fetchall()]
    finally:
        conn.close()


# Zeilen je Lösch-Transaktion: kurz genug, dass parallele Auswertungs-Queries
# zwischen den Batches I/O bekommen und das Write-Ahead-Log klein bleibt.
LOESCH_BATCH = 5_000

# Obergrenze der Atempause zwischen den Batches. Die Pause selbst ist adaptiv
# (so lang wie der Batch, 50 %-Duty-Cycle): auf schnellem Storage Mikro-Pausen,
# auf gesättigtem Storage echte I/O-Fenster für Leser. Zeigt das Dauer-Logging
# Batch-Dauern über dem Cap, LOESCH_BATCH weiter senken statt den Cap anheben
# (sonst kippt der Duty-Cycle zulasten der Leser).
LOESCH_PAUSE_MAX = 2.0


def _loesch_pause(batch_dauer: float) -> float:
    """Adaptive Atempause: so lang wie der Batch selbst, gedeckelt auf LOESCH_PAUSE_MAX."""
    return min(max(batch_dauer, 0.0), LOESCH_PAUSE_MAX)


def import_loeschen(import_id: int) -> int:
    """Löscht einen Import inkl. Verkaufspositionen und Protokollzeilen — häppchenweise.

    Eine monolithische CASCADE-Transaktion schreibt bei großen Imports jede
    geänderte Seite von Tabelle + Indizes ins WAL (wächst auf ~DB-Größe) und
    sättigt beim anschließenden Checkpoint minutenlang das Storage — die App
    wirkt blockiert. Deshalb bewusst nicht-atomar: Kind-Tabellen zuerst in
    Batches, die ``imports``-Zeile zuletzt. Bricht der Vorgang ab, bleibt der
    Import in der Historie sichtbar und erneutes Löschen räumt die Reste weg
    (das FK-CASCADE auf der letzten Zeile ist zusätzliches Sicherheitsnetz).

    Returns:
        Anzahl gelöschter ``imports``-Zeilen (0 wenn unbekannte ID).
    """
    conn = get_conn()
    try:
        for tabelle in ("verkaufspositionen", "import_zeilen_protokoll"):
            while True:
                start = time.perf_counter()
                cur = conn.execute(
                    f"DELETE FROM {tabelle} WHERE rowid IN ("
                    f"  SELECT rowid FROM {tabelle} WHERE import_id = ? LIMIT ?)",
                    (import_id, LOESCH_BATCH),
                )
                conn.commit()
                if cur.rowcount < LOESCH_BATCH:
                    break
                time.sleep(_loesch_pause(time.perf_counter() - start))
        cur = conn.execute("DELETE FROM imports WHERE id = ?", (import_id,))
        conn.commit()
        # Best effort: WAL sofort zurückstutzen; bei aktiven Lesern übernimmt
        # später der Autocheckpoint.
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return cur.rowcount
    finally:
        conn.close()


def import_eintrag(import_id: int) -> Optional[dict]:
    """Einzelner Import-Eintrag (gleicher Shape wie ein Element aus ``import_historie``)."""
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM imports WHERE id = ?", (import_id,)).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


def protokoll_zeilen(import_id: int, status: str) -> list[dict]:
    """Liefert alle Protokoll-Zeilen eines Imports mit gegebenem Status.

    ``status`` ist entweder ``'fehler'`` oder ``'duplikat'``. Sortiert nach
    CSV-Zeilennummer.
    """
    sql = """
        SELECT csv_zeile, grund, rohdaten
        FROM import_zeilen_protokoll
        WHERE import_id = ? AND status = ?
        ORDER BY csv_zeile
    """
    conn = get_conn()
    try:
        return [_row_to_dict(r) for r in conn.execute(sql, (import_id, status)).fetchall()]
    finally:
        conn.close()


def stammdaten_kunde(kundennummer: str) -> Optional[dict]:
    sql = f"""
        {_NAMEN_CTE}
        SELECT kundennummer, name AS kundenname,
               MIN(rechnungsdatum) AS erster_kauf,
               MAX(rechnungsdatum) AS letzter_kauf,
               COUNT(*)            AS positionen
        FROM verkaufspositionen JOIN namen ON nr = kundennummer
        WHERE kundennummer = ?
        GROUP BY kundennummer
    """
    conn = get_conn()
    try:
        row = conn.execute(sql, (kundennummer,)).fetchone()
        return _row_to_dict(row) if row else None
    finally:
        conn.close()


__all__ = [
    "dashboard_kpis", "top5_kunden", "top5_artikel",
    "kunden_uebersicht", "kunde_monate", "kunde_jahresvergleich",
    "artikel_uebersicht", "artikel_monate",
    "belege_uebersicht", "beleg_positionen",
    "ranking", "jahresvergleich",
    "import_historie", "import_loeschen", "import_eintrag", "protokoll_zeilen",
    "stammdaten_kunde",
]
