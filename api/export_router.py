"""API-Endpunkte für Excel- und PDF-Export."""
from __future__ import annotations

from datetime import date
from io import BytesIO
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from api.kundenfilter import kunden_hinweis, kunden_param
from data import queries, verlauf
from export.darstellung import TYP_TITEL
from export.excel_export import build_excel
from export.pdf_export import build_pdf

router = APIRouter(tags=["export"])

ExportTyp = Literal[
    "kunden", "artikel", "ranking", "belege",
    "kunde_monate", "artikel_monate", "jahresvergleich", "zeitraumvergleich",
]

# Export-Typen, deren Seiten den Kundenfilter anbieten („ranking" = Export der Übersicht).
TYPEN_MIT_KUNDENFILTER = frozenset(
    {"kunden", "artikel", "belege", "jahresvergleich", "zeitraumvergleich", "ranking",
     "artikel_monate"}
)


def _iso(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


def _daten_laden(typ: str, von: Optional[str], bis: Optional[str],
                 kunde_nr: Optional[str], code: Optional[str],
                 jahr: Optional[int], sort: str, kunden: list[str]) -> list[dict]:
    if typ == "kunden":
        return queries.kunden_uebersicht(von, bis, kunden)
    if typ == "artikel":
        return queries.artikel_uebersicht(von, bis, kunden)
    if typ == "ranking":
        return queries.ranking(von, bis, sort, kunden)
    if typ == "belege":
        return queries.belege_uebersicht(von, bis, kunden)
    if typ == "kunde_monate":
        if not kunde_nr:
            raise HTTPException(status_code=400, detail="Parameter 'kunde_nr' erforderlich.")
        return queries.kunde_monate(kunde_nr, von, bis)
    if typ == "artikel_monate":
        if not code:
            raise HTTPException(status_code=400, detail="Parameter 'code' erforderlich.")
        return queries.artikel_monate(code, von, bis, kunden)
    if typ == "jahresvergleich":
        if not jahr:
            raise HTTPException(status_code=400, detail="Parameter 'jahr' erforderlich.")
        return queries.jahresvergleich(jahr, kunden)
    if typ == "zeitraumvergleich":
        return _zeitraumvergleich(von, bis, kunden)
    raise HTTPException(status_code=400, detail=f"Unbekannter Export-Typ: {typ}")


def _zeitraumvergleich(von: Optional[str], bis: Optional[str],
                       kunden: list[str]) -> list[dict]:
    if not (von and bis):
        raise HTTPException(status_code=400, detail="Parameter 'von' und 'bis' erforderlich.")
    try:
        daten = verlauf.zeitraum_verlauf(
            date.fromisoformat(von), date.fromisoformat(bis), granularitaet="monat",
            kunden=kunden,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return verlauf.zeitraumvergleich_zeilen(daten)


def _beschriftung(typ: str, kunde_nr: Optional[str], code: Optional[str],
                  jahr: Optional[int]) -> dict[str, Optional[str]]:
    """Titel und ggf. Zeitraumtext, damit ein Export für sich allein verständlich ist."""
    titel = TYP_TITEL[typ]
    if typ == "kunde_monate" and kunde_nr:
        kunde = queries.stammdaten_kunde(kunde_nr)
        titel = f"{titel} {kunde['kundenname']} ({kunde_nr})" if kunde else f"{titel} {kunde_nr}"
    if typ == "artikel_monate":
        titel = f"{titel} {code}"
    if typ == "jahresvergleich" and jahr:
        return {"titel": f"{titel} {jahr}", "zeitraum": f"{jahr} im Vergleich zu {jahr - 1}"}
    return {"titel": titel, "zeitraum": None}


def _dateiname(typ: str, ext: str, von: Optional[str], bis: Optional[str]) -> str:
    teile = ["eierverkauf", typ]
    if von:
        teile.append(von)
    if bis:
        teile.append(bis)
    return "_".join(teile) + f".{ext}"


@router.get("/export/excel")
def export_excel(
    typ: ExportTyp = Query(...),
    von: Optional[date] = Query(None),
    bis: Optional[date] = Query(None),
    kunde_nr: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    jahr: Optional[int] = Query(None),
    sort: Literal["menge", "umsatz"] = "menge",
    kunden: list[str] = Depends(kunden_param),
):
    v, b = _iso(von), _iso(bis)
    daten = _daten_laden(typ, v, b, kunde_nr, code, jahr, sort, kunden)
    hinweis = kunden_hinweis(kunden) if typ in TYPEN_MIT_KUNDENFILTER else None
    bytes_ = build_excel(typ, v, b, daten, filter_hinweis=hinweis,
                         **_beschriftung(typ, kunde_nr, code, jahr))
    headers = {"Content-Disposition": f'attachment; filename="{_dateiname(typ, "xlsx", v, b)}"'}
    return StreamingResponse(
        BytesIO(bytes_),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


@router.get("/export/pdf")
def export_pdf(
    typ: ExportTyp = Query(...),
    von: Optional[date] = Query(None),
    bis: Optional[date] = Query(None),
    kunde_nr: Optional[str] = Query(None),
    code: Optional[str] = Query(None),
    jahr: Optional[int] = Query(None),
    sort: Literal["menge", "umsatz"] = "menge",
    kunden: list[str] = Depends(kunden_param),
):
    v, b = _iso(von), _iso(bis)
    daten = _daten_laden(typ, v, b, kunde_nr, code, jahr, sort, kunden)
    hinweis = kunden_hinweis(kunden) if typ in TYPEN_MIT_KUNDENFILTER else None
    try:
        bytes_ = build_pdf(typ, v, b, daten, filter_hinweis=hinweis,
                           kennzahl="umsatz" if sort == "umsatz" else "eier",
                           **_beschriftung(typ, kunde_nr, code, jahr))
    except OSError as exc:
        # WeasyPrint kann auf Systemen ohne GTK-Runtime mit OSError fehlschlagen.
        raise HTTPException(
            status_code=500,
            detail=(
                "PDF-Export nicht möglich: WeasyPrint-Systemabhängigkeiten "
                "(GTK / Pango / Cairo) fehlen. " + str(exc)
            ),
        ) from exc
    headers = {"Content-Disposition": f'attachment; filename="{_dateiname(typ, "pdf", v, b)}"'}
    return StreamingResponse(BytesIO(bytes_), media_type="application/pdf", headers=headers)
