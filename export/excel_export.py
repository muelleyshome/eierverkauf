"""Excel-Export mit openpyxl: Kopfzeile Anthrazit/weiß, deutsche Zahlenformate."""
from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Optional, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from export.darstellung import TYP_TITEL, monat_text, zeitraum_text

# Stilkonstanten
# Buchenhof-Palette (www.buchenhof.de), synchron zu frontend/src/index.css
FARBE_KOPF = "FF353535"      # Anthrazit
FARBE_AKZENT = "FFB5D556"    # Buchenhof-Hellgrün
FARBE_TEXT = "FF313131"
SCHRIFT_WEISS_BOLD = Font(color="FFFFFFFF", bold=True, name="Calibri", size=11)
FILL_KOPF = PatternFill(start_color=FARBE_KOPF, end_color=FARBE_KOPF, fill_type="solid")
FILL_AKZENT = PatternFill(start_color=FARBE_AKZENT, end_color=FARBE_AKZENT, fill_type="solid")
HOEHE_AKZENTZEILE = 4  # Punkt — dünner grüner Balken unter dem Titel
ALIGN_CENTER = Alignment(horizontal="center", vertical="center")

ZAHLENFORMAT_INT = "#,##0"
ZAHLENFORMAT_DECIMAL = "#,##0.00"
ZAHLENFORMAT_EURO = '#,##0.00 "€"'
FORMAT_DATUM = "DD.MM.YYYY"   # ISO-Text → echtes Datum (in Excel sortierbar)
FORMAT_MONAT = "monat"        # 1 bzw. "2026-01" → Monatsname als Text


# Spalten-Definitionen pro Export-Typ -----------------------------------------
# Jeder Eintrag: (Anzeige-Spaltenname, Quell-Key, Zahlenformat oder None)
SPALTEN_DEFINITIONEN: dict[str, list[tuple[str, str, Optional[str]]]] = {
    "kunden": [
        ("Kundennummer", "kundennummer", None),
        ("Kundenname", "kundenname", None),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
        ("Positionen", "positionen", ZAHLENFORMAT_INT),
        ("Letzter Kauf", "letzter_kauf", FORMAT_DATUM),
    ],
    "artikel": [
        ("Artikel", "artikel_code", None),
        ("Menge", "menge", ZAHLENFORMAT_DECIMAL),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
        ("Positionen", "positionen", ZAHLENFORMAT_INT),
    ],
    "ranking": [
        ("Kundennummer", "kundennummer", None),
        ("Kundenname", "kundenname", None),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
    ],
    "belege": [
        ("Datum", "rechnungsdatum", FORMAT_DATUM),
        ("Beleg-Nr.", "rechnungsnummer", None),
        ("Kundennummer", "kundennummer", None),
        ("Kundenname", "kundenname", None),
        ("Positionen", "positionen", ZAHLENFORMAT_INT),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
    ],
    "kunde_monate": [
        ("Monat", "monat", FORMAT_MONAT),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
        ("Positionen", "positionen", ZAHLENFORMAT_INT),
    ],
    "artikel_monate": [
        ("Monat", "monat", FORMAT_MONAT),
        ("Menge", "menge", ZAHLENFORMAT_DECIMAL),
        ("Eier (Stück)", "eier", ZAHLENFORMAT_INT),
        ("Umsatz", "umsatz", ZAHLENFORMAT_EURO),
    ],
    "jahresvergleich": [
        ("Monat", "monat", FORMAT_MONAT),
        ("Eier (Jahr)", "jahr", ZAHLENFORMAT_INT),
        ("Eier (Vorjahr)", "vorjahr", ZAHLENFORMAT_INT),
        ("Differenz", "differenz", ZAHLENFORMAT_INT),
        ("Umsatz (Jahr)", "jahr_umsatz", ZAHLENFORMAT_EURO),
        ("Umsatz (Vorjahr)", "vorjahr_umsatz", ZAHLENFORMAT_EURO),
        ("Differenz €", "differenz_umsatz", ZAHLENFORMAT_EURO),
    ],
    "zeitraumvergleich": [
        ("Zeitraum", "zeitraum", None),
        ("Eier (Vorjahr)", "vorjahr", ZAHLENFORMAT_INT),
        ("Eier (Zeitraum)", "jahr", ZAHLENFORMAT_INT),
        ("Differenz", "differenz", ZAHLENFORMAT_INT),
        ("Umsatz (Vorjahr)", "vorjahr_umsatz", ZAHLENFORMAT_EURO),
        ("Umsatz (Zeitraum)", "jahr_umsatz", ZAHLENFORMAT_EURO),
        ("Differenz €", "differenz_umsatz", ZAHLENFORMAT_EURO),
    ],
}


def _autosize(ws) -> None:
    for col_idx, col in enumerate(ws.columns, start=1):
        max_len = 0
        for cell in col:
            v = cell.value
            if v is None:
                continue
            length = len(str(v))
            if length > max_len:
                max_len = length
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max(max_len + 2, 12), 40)


def _zellwert(wert: object, fmt: Optional[str]) -> object:
    if wert is None:
        return None
    if fmt == FORMAT_MONAT:
        return monat_text(wert)
    if fmt == FORMAT_DATUM and isinstance(wert, str):
        try:
            return date.fromisoformat(wert)
        except ValueError:
            return wert
    return wert


def build_excel(typ: str, von: Optional[str], bis: Optional[str], daten: Sequence[dict],
                titel: Optional[str] = None, filter_hinweis: Optional[str] = None,
                zeitraum: Optional[str] = None) -> bytes:
    """Erzeugt ein .xlsx mit Titelzeile und formatierter Tabelle."""
    spalten = SPALTEN_DEFINITIONEN.get(typ)
    if spalten is None:
        raise ValueError(f"Unbekannter Export-Typ: {typ}")

    wb = Workbook()
    ws = wb.active
    ws.title = "Auswertung"

    # Titelzeile -------------------------------------------------------------
    titel_text = (f"Kerba Bio-Ei GbR — {titel or TYP_TITEL[typ]} — "
                  f"Zeitraum: {zeitraum or zeitraum_text(von, bis)}")
    if filter_hinweis:
        titel_text = f"{titel_text} — {filter_hinweis}"
    ws.cell(row=1, column=1, value=titel_text).font = Font(bold=True, size=14, color=FARBE_TEXT)
    ws.merge_cells(start_row=1, end_row=1, start_column=1, end_column=len(spalten))

    # Grüner Akzentbalken ----------------------------------------------------
    for idx in range(1, len(spalten) + 1):
        ws.cell(row=2, column=idx).fill = FILL_AKZENT
    ws.row_dimensions[2].height = HOEHE_AKZENTZEILE

    # Kopfzeile --------------------------------------------------------------
    for idx, (name, _, _) in enumerate(spalten, start=1):
        cell = ws.cell(row=3, column=idx, value=name)
        cell.font = SCHRIFT_WEISS_BOLD
        cell.fill = FILL_KOPF
        cell.alignment = ALIGN_CENTER

    # Daten ------------------------------------------------------------------
    for row_idx, eintrag in enumerate(daten, start=4):
        for col_idx, (_, key, num_fmt) in enumerate(spalten, start=1):
            wert = _zellwert(eintrag.get(key), num_fmt)
            cell = ws.cell(row=row_idx, column=col_idx, value=wert)
            if isinstance(wert, str):
                # Text aus der CSV (Kundenname, Beleg-Nr.) nie als Formel
                # speichern: openpyxl typisiert "=…" sonst als Formel, die
                # Excel/LibreOffice beim Öffnen auswerten würden.
                cell.data_type = "s"
            if num_fmt and isinstance(wert, (int, float, date)):
                cell.number_format = num_fmt

    ws.freeze_panes = "A4"
    _autosize(ws)

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


__all__ = ["build_excel", "SPALTEN_DEFINITIONEN"]
