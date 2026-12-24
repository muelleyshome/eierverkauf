"""Gemeinsame Texte für Excel- und PDF-Export: Titel, Zeitraum, Monate, Daten."""
from __future__ import annotations

from datetime import date
from typing import Optional

from utils.formatierung import monatsname

TYP_TITEL: dict[str, str] = {
    "kunden": "Kunden",
    "artikel": "Artikel",
    "ranking": "Ranking",
    "belege": "Belege",
    "kunde_monate": "Monatsverlauf Kunde",
    "artikel_monate": "Monatsverlauf Artikel",
    "jahresvergleich": "Jahresvergleich",
    "zeitraumvergleich": "Zeitraumvergleich",
}


def datum_text(iso: str) -> str:
    """'2026-03-10' → '10.03.2026'; anderes bleibt unverändert."""
    try:
        return date.fromisoformat(iso).strftime("%d.%m.%Y")
    except ValueError:
        return iso


def monat_text(wert: object) -> str:
    """1 → 'Januar', '2026-01' → 'Januar 2026'; anderes bleibt unverändert."""
    if isinstance(wert, (int, float)):
        return monatsname(int(wert))
    jahr, _, monat = str(wert).partition("-")
    return f"{monatsname(int(monat))} {jahr}" if monat.isdigit() else str(wert)


def zeitraum_text(von: Optional[str], bis: Optional[str]) -> str:
    if not (von or bis):
        return "Gesamtzeitraum"
    return f"{datum_text(von) if von else '–'} bis {datum_text(bis) if bis else '–'}"


__all__ = ["TYP_TITEL", "datum_text", "monat_text", "zeitraum_text"]
