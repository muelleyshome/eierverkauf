"""CSV-Import: Parsing, Eiermenge-Berechnung, Artikelnormierung, DB-Insert.

Robustheit:
- Die Kopfzeile wird automatisch in den ersten 30 Zeilen gesucht (nach den
  Schlüsselwörtern Datum/Nummer/Kunde/Menge). Anzahl der Metazeilen davor
  ist egal.
- Die kanonischen Spalten werden **anhand des Header-Textes** zugeordnet
  (Substring-Match, case-insensitive). Für `#`/`#.1`/`#2` greift ein
  Positions-Fallback (erstes Vorkommen = Kundennummer, zweites = PackCode).
  Dadurch ist die Reihenfolge nicht mehr fix vorgegeben.
- Pro fehlerhafte oder übersprungene Zeile wird ein Eintrag in
  ``import_zeilen_protokoll`` persistiert (CSV-Zeilennummer, Grund, Rohdaten).
  Über die Detail-Seite ``/import/:id`` nachträglich einsehbar.
- Fehlende *kritische* Header (Datum, Kunde, Menge, Einheit, Beschreibung,
  Kundennummer) brechen den Import sofort mit klarer Fehlermeldung ab.
  Fehlende *wichtige* Header (Gesamt, Nummer, PackCode) werden als Warnung
  in ``ImportErgebnis.header_warnungen`` zurückgemeldet.
"""
from __future__ import annotations

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

from .db import get_conn
from .konfiguration import lade_eier_konfig

# Substring-Keywords je kanonischem Namen (alle lowercase). Erste Übereinstimmung
# mit einer noch nicht zugeordneten Quellspalte gewinnt.
#
# Reihenfolge dieser dict-Einträge = Verarbeitungs-Priorität. Spezifischere
# kanonische Namen müssen VOR ihren weniger spezifischen Geschwistern stehen
# (z.B. "Kundennummer" vor "Nummer", "Kundennummer" vor "Kunde"), damit das
# Substring-Matching nicht versehentlich die falsche Spalte beansprucht.
HEADER_PATTERNS: dict[str, list[str]] = {
    "Datum":         ["datum"],
    # Kundennummer ZUERST: ein Header "Kundennummer" enthält "nummer" und würde
    # sonst von "Nummer" beansprucht.
    "Kundennummer":  ["kundennummer", "kunden-nr", "kunden nr", "kunden_nr",
                      "kdn-nr", "kdn-nummer", "kdnnr", "kdnr"],
    "Nummer":        ["rechnungsnummer", "rechnungsnr", "rg-nr", "rg.nr",
                      "belegnr", "beleg-nr", "nummer"],
    "Kunde":         ["kundenname", "kunde", "name"],
    "Mitarbeiter":   ["mitarb", "vertreter"],
    "Menge":         ["menge", "anzahl"],
    "Einheit":       ["einheit", "einh"],
    # PackCode: in der Quelle oft nur "#.1"/"#2" (literal) — positionsbasierter
    # Fallback unten greift das zweite literale "#". Header-Keywords decken
    # benannte Varianten ab.
    "PackCode":      ["pack-code", "packcode", "pack", "art-nr", "artikelnr",
                      "artikelnummer"],
    "Beschreibung":  ["beschreibung", "bezeichnung", "artikel"],
    "Preis":         ["preis"],
    "Mwst":          ["mwst", "ust"],
    "Diesel":        ["diesel"],
    "RabattRg":      ["rabatt rg", "rabatt rech", "rabatt-rg"],
    "RabattPos":     ["rabatt pos", "rabatt-pos"],
    "Gesamt":        ["gesamt", "betrag", "summe"],
}

# Kanonische Namen, ohne die der Import nicht funktionieren kann — fehlt einer,
# Abbruch mit ValueError.
REQUIRED_CANONICALS: set[str] = {
    "Datum", "Kundennummer", "Kunde", "Menge", "Einheit", "Beschreibung",
}

# Kanonische Namen, deren Fehlen den Import nicht verhindert, aber zur Warnung
# im UI führen (z.B. kein Umsatz ohne "Gesamt", keine Eierberechnung ohne
# "PackCode" für PACK-Zeilen).
WICHTIGE_CANONICALS: set[str] = {"Gesamt", "Nummer", "PackCode"}

# Schlüsselwörter, die in der Kopfzeile vorkommen müssen — für die
# automatische Header-Erkennung (Suche nach der Header-Zeile in den
# ersten 30 Zeilen).
_HEADER_KEYWORDS = ("Datum", "Nummer", "Kunde", "Menge")

# Maximale Anzahl Fehlerdetails, die direkt in der Upload-Response landen
# (Backward-Compat zur Anzeige in Import.tsx). Vollständige Protokoll-Daten
# stehen über GET /imports/{id} zur Verfügung.
_FEHLER_DETAILS_MAX = 50

# So viele Zeilennummern nennt eine Sammelwarnung (unlesbare Beträge/Pack-Codes).
_WARNUNG_BEISPIELE_MAX = 10

# Inhalte, die „kein Wert" bedeuten (keine Warnung wert).
_LEERE_WERTE = frozenset({"", "nan", "none", "-"})

# Ein in Anführungszeichen stehendes Feld darf höchstens so viele Zeilen umfassen.
_MAX_ZEILEN_JE_POSITION = 5
_DATUM_AM_ZEILENANFANG = re.compile(r"\s*\d{1,2}\.\d{1,2}\.\d{2}")


@dataclass
class ImportErgebnis:
    import_id: int
    zeilen_importiert: int
    zeilen_uebersprungen: int
    zeilen_fehlerhaft: int
    datumsbereich: str
    dateiname: str
    fehler_details: list[str] = field(default_factory=list)
    header_warnungen: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "import_id": self.import_id,
            "zeilen_importiert": self.zeilen_importiert,
            "zeilen_uebersprungen": self.zeilen_uebersprungen,
            "zeilen_fehlerhaft": self.zeilen_fehlerhaft,
            "datumsbereich": self.datumsbereich,
            "dateiname": self.dateiname,
            "fehler_details": list(self.fehler_details),
            "header_warnungen": list(self.header_warnungen),
        }


# ---------------------------------------------------------------------------
# Parsing-Hilfsfunktionen
# ---------------------------------------------------------------------------

def parse_german_number(value: object) -> Optional[float]:
    """'1.080,000' -> 1080.0  |  '12,50' -> 12.5  |  leer/NaN -> None."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and pd.isna(value):
            return None
        return float(value)
    s = str(value).strip()
    if s.lower() in _LEERE_WERTE:
        return None
    # Punkte sind Tausendertrenner, Komma ist Dezimaltrenner.
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def parse_german_date(value: object) -> Optional[str]:
    """Akzeptiert sowohl 'DD.MM.YY' als auch 'DD.MM.YYYY' -> 'YYYY-MM-DD'.

    Zweistellige Jahre werden immer als 20YY interpretiert (Eierverkäufe
    sind 21. Jh.).
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s or s.lower() == "nan":
        return None
    # Vierstellig zuerst (präziser).
    try:
        dt = datetime.strptime(s, "%d.%m.%Y")
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass
    # Zweistellig — strptime nutzt POSIX-Cutoff (00–68 → 20XX, 69–99 → 19XX).
    # Wir zwingen alles ins 21. Jh.
    try:
        dt = datetime.strptime(s, "%d.%m.%y")
        if dt.year < 2000:
            dt = dt.replace(year=dt.year + 100)
        return dt.strftime("%Y-%m-%d")
    except ValueError:
        return None


def berechne_eier(
    menge: Optional[float],
    einheit: Optional[str],
    artikel_code: Optional[str],
    konfig: dict[str, Optional[int]],
) -> Optional[int]:
    """Anzahl Eier aus Menge, Einheit und Faktor(artikel_code) berechnen.

    Die Einheit entscheidet, was `menge` zählt — der konfigurierbare Faktor
    (Tabelle `artikel_eier_konfiguration`, editierbar über die UI) greift
    **nur bei Einheit PACK**:

      kg          → None (Gewicht, keine Stückzahl-Aussage)
      PACK        → menge × Faktor(artikel_code); Faktor None/unbekannt → None
      stk / leer  → menge × 1 (Menge zählt bereits einzelne Eier —
                    auch wenn PackCode 110/111 die Zeile dem Artikel
                    „10er/6er Kvp" zuordnet!)

    Muss synchron bleiben mit dem SQL-Spiegel `EIER_STUECK_CASE_SQL` in
    `data/konfiguration.py` (rückwirkende Neuberechnung).
    """
    if menge is None:
        return None
    e = (einheit or "").strip().lower()
    if e == "kg":
        return None
    if e == "pack":
        if artikel_code is None:
            return None
        faktor = konfig.get(artikel_code)
        if faktor is None:
            return None
        return int(menge * faktor)
    return int(menge)


def normiere_artikel(einheit: Optional[str], pack_code: Optional[int], beschreibung: str) -> str:
    """Liefert einheitlichen Artikel-Code gemäß Spezifikation.

    Kvp-Artikel (PackCode 110/111) werden seit v1.5.0 je Abrechnungsart
    getrennt: PACK-Positionen (Menge zählt Verpackungen) behalten den
    Basis-Code „10er/6er Kvp"; pro Stück fakturierte Positionen (Einheit
    stk oder leer — Menge zählt einzelne Eier) bekommen den Suffix „(stk)",
    damit die Artikel-Auswertung Einheiten nicht mischt.
    """
    b = (beschreibung or "").lower()
    e = (einheit or "").strip()
    ist_pack = e.lower() == "pack"
    if pack_code == 110:
        return "10er Kvp" if ist_pack else "10er Kvp (stk)"
    if pack_code == 111:
        return "6er Kvp" if ist_pack else "6er Kvp (stk)"
    if e.lower() == "kg":
        return "Gewicht (kg)"
    if e.lower() == "stk":
        if "180 lose" in b or "180lose" in b:
            return "Lose 180"
        if "unsortiert" in b:
            return "Lose unsortiert"
        if "20" in b and "180" not in b:
            return "Lose 20"
    return "Sonstige"


_GROESSEN_RE = re.compile(r"\b(XL|L|M|S)\b", re.IGNORECASE)


def extrahiere_groesse(beschreibung: str) -> Optional[str]:
    if not beschreibung:
        return None
    m = _GROESSEN_RE.search(beschreibung)
    return m.group(1).upper() if m else None


# ---------------------------------------------------------------------------
# CSV-Parsing
# ---------------------------------------------------------------------------

def _finde_header_zeile(file_path: str | Path) -> int:
    """Sucht die Kopfzeile in den ersten 30 Zeilen und liefert ihren 0-basierten Index.

    Erkennt sie daran, dass ``datum``, ``nummer``, ``kunde`` und ``menge``
    (case-insensitive) alle in derselben Zeile auftauchen. Wirft
    ``ValueError``, wenn nichts gefunden wird.
    """
    keywords_lower = [kw.lower() for kw in _HEADER_KEYWORDS]
    with open(file_path, "r", encoding="utf-8-sig", errors="replace") as fp:
        for idx, line in enumerate(fp):
            if idx >= 30:
                break
            line_lower = line.lower()
            if all(kw in line_lower for kw in keywords_lower):
                return idx
    raise ValueError(
        "Kopfzeile nicht gefunden. Erwartet eine Zeile mit den Spalten "
        f"{', '.join(_HEADER_KEYWORDS)} in den ersten 30 Zeilen der CSV."
    )


def _zuordne_spalten(headers: list[str]) -> Tuple[dict[int, str], list[str]]:
    """Mappt CSV-Spaltenindex → kanonischer Name anhand der Header-Texte.

    Strategie:
      1. Pandas hängt bei doppelten Spaltennamen automatisch ``.1``, ``.2`` an
         (``#`` → ``#``, ``#.1``). Manche Exports verwenden auch ``#2``.
         Wir behandeln **literale "#"-Spalten** positionsbasiert:
         erstes "#" = Kundennummer (falls noch nicht gemappt),
         zweites "#" = PackCode (falls noch nicht gemappt).
      2. Anschließend Header-Name-Matching: pro kanonischem Namen die erste
         noch unbenutzte Quellspalte suchen, deren Header eines der
         Keywords als Substring enthält (case-insensitive).
      3. Fehlt ein REQUIRED_CANONICAL danach → ValueError mit Diagnose.
         Fehlen WICHTIGE_CANONICALS → Warnung.

    Returns:
        (mapping, warnungen)
        mapping:    {csv_spalten_index: canonical_name}
        warnungen:  Liste menschenlesbarer Warnungen (für UI-Anzeige)
    """
    mapping: dict[int, str] = {}
    benutzte_indizes: set[int] = set()
    benutzte_canonicals: set[str] = set()

    # Lowercase-Variante für Substring-Matching, Original behalten für Diagnose.
    norm = [h.strip().lower() for h in headers]
    raw = [h.strip() for h in headers]

    # --- Schritt 1: literale "#"-Spalten positionsbasiert behandeln. ---
    # Pandas duplicates: 1. "#" bleibt "#", 2. wird zu "#.1". Beide auf "#"
    # normalisieren für das Matching. Auch "#2" (literal) abdecken.
    hash_indices = [
        i for i, h in enumerate(raw)
        if h == "#" or h == "#.1" or h == "#2"
    ]
    if len(hash_indices) >= 1 and "Kundennummer" not in benutzte_canonicals:
        idx = hash_indices[0]
        mapping[idx] = "Kundennummer"
        benutzte_indizes.add(idx)
        benutzte_canonicals.add("Kundennummer")
    if len(hash_indices) >= 2 and "PackCode" not in benutzte_canonicals:
        idx = hash_indices[1]
        mapping[idx] = "PackCode"
        benutzte_indizes.add(idx)
        benutzte_canonicals.add("PackCode")

    # --- Schritt 2: Header-Name-Matching. ---
    # Reihenfolge: zuerst spezifischere Patterns (Kundennummer vor Kunde).
    for canonical, patterns in HEADER_PATTERNS.items():
        if canonical in benutzte_canonicals:
            continue
        for i, h_lower in enumerate(norm):
            if i in benutzte_indizes:
                continue
            if not h_lower:
                continue
            for pat in patterns:
                if pat in h_lower:
                    mapping[i] = canonical
                    benutzte_indizes.add(i)
                    benutzte_canonicals.add(canonical)
                    break
            if canonical in benutzte_canonicals:
                break

    # --- Schritt 3: Validierung. ---
    fehlende_required = REQUIRED_CANONICALS - benutzte_canonicals
    if fehlende_required:
        raise ValueError(
            "Folgende Pflicht-Spalten konnten in der CSV-Kopfzeile nicht "
            f"erkannt werden: {sorted(fehlende_required)}. "
            f"Tatsächlich gefundene Header: {raw}. "
            "Bitte stellen Sie sicher, dass der CSV-Export diese Spalten enthält."
        )

    warnungen: list[str] = []
    for c in sorted(WICHTIGE_CANONICALS - benutzte_canonicals):
        if c == "Gesamt":
            warnungen.append(
                "Spalte 'Gesamt' nicht im Header gefunden — Umsatzwerte "
                "können nicht importiert werden (Umsatz erscheint als 0 €). "
                f"Tatsächlich erkannte Header: {raw}"
            )
        elif c == "Nummer":
            warnungen.append(
                "Spalte 'Nummer' (Rechnungsnummer) nicht im Header gefunden — "
                "Duplikaterkennung greift möglicherweise zu großzügig, da "
                "die Rechnungsnummer als Teil des UNIQUE-Schlüssels fehlt."
            )
        elif c == "PackCode":
            warnungen.append(
                "Spalte für Pack-Code (Artikelnummer) nicht im Header gefunden — "
                "Eier-Stückzahl für PACK-Zeilen kann nicht berechnet werden."
            )

    return mapping, warnungen


def _lies_zeilen(file_path: str | Path) -> list[str]:
    try:
        with open(file_path, "r", encoding="utf-8-sig") as fp:
            return [zeile.rstrip("\n") for zeile in fp]
    except UnicodeDecodeError as exc:
        raise ValueError(
            "Die Datei ist nicht als UTF-8 gespeichert. Bitte unverändert aus der "
            "Warenwirtschaft exportieren oder beim Speichern „CSV UTF-8“ wählen."
        ) from exc


def _felder_ab(zeilen: list[str], start: int, anzahl_spalten: Optional[int]) -> Tuple[list[str], int]:
    """Zerlegt die Position ab ``start`` in Felder; liefert auch die Zahl ihrer Zeilen.

    Ein Feld in Anführungszeichen darf Zeilenumbrüche enthalten. Ein nicht
    geschlossenes Anführungszeichen würde aber alle Folgezeilen verschlucken.
    Mehrere Zeilen gelten deshalb nur dann als eine Position, wenn die
    Spaltenzahl genau passt und keine Folgezeile mit einem Datum beginnt;
    sonst ist das Anführungszeichen normaler Text.
    """
    fenster = zeilen[start:start + _MAX_ZEILEN_JE_POSITION]
    # Die leere Zusatzzeile verrät ein bis zum Ende offenes Anführungszeichen.
    leser = csv.reader([z + "\n" for z in fenster] + [""], delimiter=";")
    felder = next(leser, [])
    verbraucht = leser.line_num
    if verbraucht <= 1:
        return felder, 1
    folgezeilen = fenster[1:verbraucht]
    if (verbraucht <= len(fenster) and len(felder) == anzahl_spalten
            and not any(_DATUM_AM_ZEILENANFANG.match(z) for z in folgezeilen)):
        return felder, verbraucht
    return [
        f[1:-1].replace('""', '"') if len(f) >= 2 and f[0] == f[-1] == '"' else f
        for f in zeilen[start].split(";")
    ], 1


def _eindeutige_spalten(kopf: list[str]) -> list[str]:
    """Macht Spaltennamen eindeutig: zweites '#' → '#.1', leere → 'Spalte <n>'."""
    vorkommen: Counter = Counter()
    ergebnis = []
    for i, roh in enumerate(kopf, start=1):
        name = roh.strip() or f"Spalte {i}"
        ergebnis.append(f"{name}.{vorkommen[name]}" if vorkommen[name] else name)
        vorkommen[name] += 1
    return ergebnis


def parse_csv(file_path: str | Path) -> Tuple[pd.DataFrame, list[str]]:
    """Liest die CSV und liefert (DataFrame mit kanonischen Spaltennamen, Header-Warnungen).

    Die Anzahl der Metazeilen vor der Kopfzeile wird automatisch ermittelt
    (siehe ``_finde_header_zeile``). Anschließend werden die Spalten anhand
    ihrer Header-Texte den kanonischen Namen zugeordnet (siehe
    ``_zuordne_spalten``).

    Der Index des DataFrames ist die Zeilennummer in der Datei (1-basiert).
    ``df.attrs["zeilenfehler"]`` nennt je Zeilennummer Grund und Rohtext der
    Zeilen, die sich nicht eindeutig den Spalten zuordnen lassen.
    """
    zeilen = _lies_zeilen(file_path)
    header_idx = _finde_header_zeile(file_path)
    kopf, _ = _felder_ab(zeilen, header_idx, None)
    spalten = _eindeutige_spalten(kopf)
    mapping, warnungen = _zuordne_spalten(spalten)
    # Gemappte Spalten erhalten den kanonischen Namen; ungemappte behalten
    # ihren Original-Header (werden in _row_to_record nicht abgefragt).
    spalten = [mapping.get(i, name) for i, name in enumerate(spalten)]

    daten: list[list[str]] = []
    nummern: list[int] = []
    zeilenfehler: dict[int, Tuple[str, str]] = {}
    i = header_idx + 1
    while i < len(zeilen):
        nummer = i + 1
        felder, verbraucht = _felder_ab(zeilen, i, len(spalten))
        i += verbraucht
        if not any(f.strip() for f in felder):
            continue
        if any(f.strip() for f in felder[len(spalten):]):
            zeilenfehler[nummer] = (
                f"Zu viele Spalten ({len(felder)} statt {len(spalten)}) — "
                "vermutlich ein Semikolon innerhalb eines Feldes",
                zeilen[nummer - 1],
            )
        felder = felder[:len(spalten)]
        daten.append(felder + [""] * (len(spalten) - len(felder)))
        nummern.append(nummer)
    df = pd.DataFrame(daten, columns=spalten, index=nummern, dtype=object)

    # Trailing-Zusammenfassung am Datei-Ende abschneiden: Die letzte Zeile mit
    # parseesbarem Datum markiert das Ende der Daten-Sektion. Alle weiteren
    # Zeilen (Saldo, Gesamtsumme, Statistik etc.) sind eine erwartete
    # Strukturkomponente jedes Warenwirtschafts-Exports und werden
    # stillschweigend ignoriert — sonst würden sie als „fehlerhaft" gezählt.
    if "Datum" in df.columns and len(df) > 0:
        date_valid = df["Datum"].apply(lambda v: parse_german_date(v) is not None)
        if date_valid.any():
            letzte = int(date_valid[date_valid].index.max())
            n_dropped = int((df.index > letzte).sum())
            if n_dropped:
                df = df.loc[:letzte].copy()
                print(
                    f"[parse_csv] {n_dropped} trailing Zeile(n) nach der letzten "
                    f"Datumszeile ignoriert (vermutlich Zusammenfassung)."
                )

    df.attrs["zeilenfehler"] = {n: f for n, f in zeilenfehler.items() if n in df.index}
    return df, warnungen


def vorschau(file_path: str | Path, n: int = 10) -> list[dict]:
    """Liefert die ersten `n` geparsten Zeilen als Liste von Dicts (für Vorschau-UI)."""
    df, _ = parse_csv(file_path)
    return df.head(n).fillna("").to_dict(orient="records")


# ---------------------------------------------------------------------------
# Import
# ---------------------------------------------------------------------------

def _text(row: pd.Series, spalte: str) -> str:
    """Feldinhalt ohne Rand-Leerzeichen; fehlende Werte sind '' (nie 'nan')."""
    wert = row.get(spalte)
    return "" if wert is None or pd.isna(wert) else str(wert).strip()


def _row_to_record(
    row: pd.Series,
    konfig: dict[str, Optional[int]],
) -> Tuple[Optional[dict], Optional[str]]:
    """Wandelt eine CSV-Zeile in einen Verkaufspositionen-Record um.

    Rückgabe: ``(record, None)`` bei Erfolg, ``(None, grund)`` bei Fehler.
    """
    datum_raw = row.get("Datum")
    datum = parse_german_date(datum_raw)
    if datum is None:
        return None, f"Datum '{datum_raw}' nicht erkannt (erwartet DD.MM.YY oder DD.MM.YYYY)"

    menge_raw = row.get("Menge")
    menge = parse_german_number(menge_raw)
    if menge is None:
        return None, f"Menge '{menge_raw}' nicht numerisch"

    kundennummer = _text(row, "Kundennummer")
    if not kundennummer:
        return None, "Kundennummer fehlt"
    kundenname = _text(row, "Kunde")
    if not kundenname:
        return None, "Kundenname fehlt"

    einheit = _text(row, "Einheit") or None

    pack_code_raw = _text(row, "PackCode")
    pack_code: Optional[int] = None
    if pack_code_raw and pack_code_raw.lower() != "nan":
        try:
            pack_code = int(float(pack_code_raw))
        except ValueError:
            # Pack-Code unleserlich — Zeile importieren wir trotzdem (eier_stueck
            # bleibt None). Kein harter Fehler.
            pack_code = None

    beschreibung = _text(row, "Beschreibung")
    artikel_code = normiere_artikel(einheit, pack_code, beschreibung)
    eier = berechne_eier(menge, einheit, artikel_code, konfig)
    groesse = extrahiere_groesse(beschreibung)
    preis = parse_german_number(row.get("Preis"))
    gesamt = parse_german_number(row.get("Gesamt"))
    rechnungsnummer = _text(row, "Nummer") or None

    return (
        {
            "rechnungsdatum": datum,
            "rechnungsnummer": rechnungsnummer,
            "kundennummer": kundennummer,
            "kundenname": kundenname,
            "menge": menge,
            "einheit": einheit,
            "pack_code": pack_code,
            "eier_stueck": eier,
            "artikel_code": artikel_code,
            "groesse": groesse,
            "beschreibung": beschreibung,
            "preis_einheit": preis,
            "gesamt": gesamt,
        },
        None,
    )


def _rohdaten(row: pd.Series, columns: list[str]) -> str:
    """Pipe-getrennte Zusammenfassung einer CSV-Zeile für Diagnose-Anzeige."""
    parts = []
    for c in columns:
        v = row.get(c)
        if v is None or (isinstance(v, float) and pd.isna(v)):
            parts.append("")
        else:
            parts.append(str(v).strip())
    return " | ".join(parts)


def _sammelwarnung(folge: str, funde: list[Tuple[int, str]]) -> list[str]:
    """Eine Warnung für alle Fundstellen: 'Zeile 5 („12,50 €“), …'."""
    if not funde:
        return []
    beispiele = ", ".join(f"Zeile {z} („{wert}“)" for z, wert in funde[:_WARNUNG_BEISPIELE_MAX])
    rest = len(funde) - _WARNUNG_BEISPIELE_MAX
    return [f"{folge}: {beispiele}" + (f" und {rest} weitere" if rest > 0 else "")]


def import_csv(file_path: str | Path, dateiname: str) -> ImportErgebnis:
    """Parst eine CSV-Datei und schreibt die Verkaufspositionen in die DB.

    Duplikate (gemäß UNIQUE-Constraint) werden via INSERT OR IGNORE übersprungen
    und gezählt — kein Fehler. Fehlerhafte Zeilen werden gezählt und die ersten
    ``_FEHLER_DETAILS_MAX`` Gründe samt Zeilennummer in der Response gemeldet.
    Vollständige Detail-Daten (alle Fehler + alle Duplikate, mit Rohdaten)
    werden in ``import_zeilen_protokoll`` persistiert.
    """
    df, header_warnungen = parse_csv(file_path)
    zeilenfehler = df.attrs["zeilenfehler"]
    spalten = list(df.columns)

    # Eier-Konfig einmal pro Import aus der DB laden (statt pro Zeile).
    konfig_conn = get_conn()
    try:
        konfig = lade_eier_konfig(konfig_conn)
    finally:
        konfig_conn.close()

    records: list[Tuple[int, dict]] = []   # (csv_zeile, record)
    fehlerhaft = 0
    fehler_details: list[str] = []
    # Persistierte Detail-Zeilen, vor dem DB-Insert gesammelt:
    protokoll_fehler: list[Tuple[int, str, str]] = []   # (csv_zeile, grund, rohdaten)

    ohne_betrag: list[Tuple[int, str]] = []
    ohne_pack_code: list[Tuple[int, str]] = []

    for index, row in df.iterrows():
        zeile = int(index)
        if zeile in zeilenfehler:
            rec, (grund, rohdaten) = None, zeilenfehler[zeile]
        else:
            rec, grund = _row_to_record(row, konfig)
            rohdaten = _rohdaten(row, spalten)
        if rec is None:
            fehlerhaft += 1
            protokoll_fehler.append((zeile, grund or "Unbekannter Fehler", rohdaten))
            if len(fehler_details) < _FEHLER_DETAILS_MAX:
                fehler_details.append(f"Zeile {zeile}: {grund}")
            continue
        records.append((zeile, rec))
        for feld, spalte, funde in (("gesamt", "Gesamt", ohne_betrag),
                                    ("pack_code", "PackCode", ohne_pack_code)):
            roh = _text(row, spalte)
            if rec[feld] is None and roh.lower() not in _LEERE_WERTE:
                funde.append((zeile, roh))

    header_warnungen = [
        *header_warnungen,
        *_sammelwarnung("Betrag nicht lesbar, Position ohne Umsatz importiert", ohne_betrag),
        *_sammelwarnung("Pack-Code nicht lesbar, Eierzahl kann falsch sein", ohne_pack_code),
    ]

    # Datumsbereich für die Import-Tabelle
    daten = sorted(r["rechnungsdatum"] for _, r in records)
    datumsbereich = f"{daten[0]} – {daten[-1]}" if daten else "—"

    conn = get_conn()
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO imports
                 (import_datum, dateiname, datumsbereich,
                  zeilen_importiert, zeilen_uebersprungen, zeilen_fehlerhaft)
               VALUES (?, ?, ?, 0, 0, ?)""",
            (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), dateiname, datumsbereich, fehlerhaft),
        )
        import_id = int(cur.lastrowid)

        importiert = 0
        uebersprungen = 0
        protokoll_duplikat: list[Tuple[int, str, str]] = []
        # Vorkommens-Zähler je Duplikat-Schlüssel innerhalb dieser Datei: das
        # n-te identische Vorkommen bekommt key_lauf = n. Zwei echte
        # Doppel-Positionen einer Rechnung bleiben so unterscheidbar; ein
        # Re-Import derselben Datei erzeugt dieselben Lauf-Nummern und wird
        # weiterhin vollständig als Duplikat erkannt. Die None-Normalisierung
        # muss exakt dem COALESCE im Index ux_vkp_dedup (data/db.py,
        # _UX_VKP_DEDUP_SQL) entsprechen, sonst gruppieren Python und SQLite
        # unterschiedlich.
        key_zaehler: Counter = Counter()

        for zeile, rec in records:
            key = (
                rec["rechnungsdatum"],
                rec["rechnungsnummer"] if rec["rechnungsnummer"] is not None else "",
                rec["kundennummer"],
                rec["menge"],
                rec["einheit"] if rec["einheit"] is not None else "",
                rec["pack_code"] if rec["pack_code"] is not None else -1,
                rec["beschreibung"] if rec["beschreibung"] is not None else "",
            )
            key_zaehler[key] += 1
            cur.execute(
                """INSERT OR IGNORE INTO verkaufspositionen
                     (import_id, rechnungsdatum, rechnungsnummer, kundennummer, kundenname,
                      menge, einheit, pack_code, eier_stueck, artikel_code, groesse,
                      beschreibung, preis_einheit, gesamt, key_lauf)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    import_id,
                    rec["rechnungsdatum"], rec["rechnungsnummer"],
                    rec["kundennummer"], rec["kundenname"],
                    rec["menge"], rec["einheit"], rec["pack_code"], rec["eier_stueck"],
                    rec["artikel_code"], rec["groesse"], rec["beschreibung"],
                    rec["preis_einheit"], rec["gesamt"], key_zaehler[key],
                ),
            )
            if cur.rowcount == 1:
                importiert += 1
            else:
                uebersprungen += 1
                # Bei INSERT OR IGNORE: rowcount=0 → Duplikat-Treffer.
                # Schlüssel ab v1.13.0: (rechnungsdatum, rechnungsnummer, kundennummer,
                # menge, einheit, pack_code, beschreibung, key_lauf).
                grund = (
                    f"Duplikat (Datum {rec.get('rechnungsdatum')}, "
                    f"R-Nr {rec.get('rechnungsnummer') or '∅'}, "
                    f"Kd {rec.get('kundennummer')}, Menge {rec.get('menge')}, "
                    f"{rec.get('einheit') or '—'}, "
                    f"Pack {rec.get('pack_code') or '—'}, "
                    f"{(rec.get('beschreibung') or '')[:40]})"
                )
                # Rohdaten aus dem rec (statt aus dem df, da df nach Reset reindiziert)
                rohdaten = " | ".join(
                    str(rec.get(k) or "") for k in (
                        "rechnungsdatum", "rechnungsnummer", "kundennummer", "kundenname",
                        "menge", "einheit", "pack_code", "beschreibung",
                        "preis_einheit", "gesamt",
                    )
                )
                protokoll_duplikat.append((zeile, grund, rohdaten))

        # Protokoll-Zeilen persistieren (alle Fehler + alle Duplikate).
        protokoll_rows = (
            [(import_id, z, "fehler", g, r) for z, g, r in protokoll_fehler]
            + [(import_id, z, "duplikat", g, r) for z, g, r in protokoll_duplikat]
        )
        if protokoll_rows:
            cur.executemany(
                """INSERT INTO import_zeilen_protokoll
                     (import_id, csv_zeile, status, grund, rohdaten)
                   VALUES (?, ?, ?, ?, ?)""",
                protokoll_rows,
            )

        cur.execute(
            "UPDATE imports SET zeilen_importiert = ?, zeilen_uebersprungen = ? WHERE id = ?",
            (importiert, uebersprungen, import_id),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return ImportErgebnis(
        import_id=import_id,
        zeilen_importiert=importiert,
        zeilen_uebersprungen=uebersprungen,
        zeilen_fehlerhaft=fehlerhaft,
        datumsbereich=datumsbereich,
        dateiname=dateiname,
        fehler_details=fehler_details,
        header_warnungen=header_warnungen,
    )


__all__ = [
    "ImportErgebnis",
    "parse_german_number", "parse_german_date",
    "berechne_eier", "normiere_artikel", "extrahiere_groesse",
    "parse_csv", "vorschau", "import_csv",
]
