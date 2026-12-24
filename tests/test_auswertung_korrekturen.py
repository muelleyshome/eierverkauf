"""Umbenannte Kunden, Umsatz-Rangliste, Konfigurationsprüfung, Export-Titel, Grenzen."""
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

import data.db as db
import main
from export import pdf_export


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    with TestClient(main.app) as c:
        yield c


def _position(datum, nummer, name, eier, gesamt, rg="R1", artikel="Lose 20", einheit="stk"):
    conn = db.get_conn()
    conn.execute(
        """INSERT INTO verkaufspositionen (rechnungsdatum, rechnungsnummer, kundennummer,
             kundenname, menge, einheit, eier_stueck, artikel_code, beschreibung, gesamt)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'x', ?)""",
        (datum, rg, nummer, name, eier or 1, einheit, eier, artikel, gesamt))
    conn.commit()
    conn.close()


@pytest.fixture()
def umbenannt(client):
    _position("2026-01-10", "10001", "Alter Name", 100, 10.0, "R1")
    _position("2026-03-10", "10001", "Neuer Name", 50, 5.0, "R2")
    _position("2026-02-10", "10002", "Anderer", 120, 99.0, "R3")
    return client


@pytest.mark.parametrize("pfad", ["/api/kunden", "/api/ranking"])
def test_umbenannter_kunde_erscheint_einmal_mit_juengstem_namen(umbenannt, pfad):
    zeilen = umbenannt.get(pfad).json()

    assert [(z["kundenname"], z["eier"]) for z in zeilen] == [("Neuer Name", 150), ("Anderer", 120)]


def test_uebersicht_fuehrt_umbenannten_kunden_einmal(umbenannt):
    top = umbenannt.get("/api/dashboard").json()["top5_kunden"]

    assert [(z["kundenname"], z["eier"]) for z in top] == [("Neuer Name", 150), ("Anderer", 120)]


def test_name_ist_auch_im_alten_zeitraum_der_juengste(umbenannt):
    zeilen = umbenannt.get("/api/kunden?von=2026-01-01&bis=2026-01-31").json()

    assert [z["kundenname"] for z in zeilen] == ["Neuer Name"]


def test_stammdaten_umfassen_alle_schreibweisen(umbenannt):
    assert umbenannt.get("/api/kunden/10001").json() == {
        "kundennummer": "10001", "kundenname": "Neuer Name",
        "erster_kauf": "2026-01-10", "letzter_kauf": "2026-03-10", "positionen": 2}


def test_beleg_behaelt_damaligen_namen(umbenannt):
    namen = {b["rechnungsnummer"]: b["kundenname"] for b in umbenannt.get("/api/belege").json()}

    assert namen["R1"] == "Alter Name"


def test_beleg_mit_zwei_schreibweisen_ist_ein_beleg(client):
    _position("2026-01-10", "10001", "A", 1, 1.0)
    _position("2026-01-10", "10001", "A GmbH", 2, 1.0)

    assert [b["positionen"] for b in client.get("/api/belege").json()] == [2]


def test_umsatz_nach_verpackung_ist_nach_umsatz_sortiert(client):
    for i, artikel in enumerate(["a", "b", "c", "d", "e"]):
        _position("2026-01-10", "1", "K", 100 + i, 10.0 + i, artikel=artikel)
    _position("2026-01-10", "1", "K", None, 500.0, artikel="Gewicht (kg)", einheit="kg")

    top = client.get("/api/dashboard").json()["top5_artikel"]

    assert [a["artikel_code"] for a in top] == ["Gewicht (kg)", "e", "d", "c", "b"]


# --- Konfiguration ----------------------------------------------------------

@pytest.mark.parametrize("eintrag", [
    {"artikel_code": "10er Kvp", "faktor": -10},
    {"artikel_code": "10er Kvp", "faktor": 10**20},
    {"artikel_code": "<x>", "faktor": 1},
])
def test_konfiguration_lehnt_unsinnige_werte_ab(client, eintrag):
    vorher = client.get("/api/konfiguration/artikel-eier").json()

    antwort = client.put("/api/konfiguration/artikel-eier", json=[eintrag])

    assert antwort.status_code == 422
    assert client.get("/api/konfiguration/artikel-eier").json() == vorher


def test_konfiguration_nimmt_gueltige_werte_an(client):
    antwort = client.put("/api/konfiguration/artikel-eier", json=[
        {"artikel_code": "10er Kvp", "faktor": 12}, {"artikel_code": "Gewicht (kg)", "faktor": None}])

    assert antwort.status_code == 200


# --- Artikel-Detail mit Kundenfilter ----------------------------------------

def test_artikel_monate_beachten_kundenfilter(client):
    _position("2026-01-10", "10001", "A", 100, 10.0)
    _position("2026-01-10", "10002", "B", 5, 1.0)

    monate = client.get("/api/artikel/Lose 20/monate?kunden=10001").json()

    assert [m["eier"] for m in monate] == [100]


def test_artikel_export_beachtet_kundenfilter(client):
    _position("2026-01-10", "10001", "A", 100, 10.0)
    _position("2026-01-10", "10002", "B", 5, 1.0)

    ws = _excel(client, "typ=artikel_monate&code=Lose 20&kunden=10001")

    assert "Kunde: A" in ws["A1"].value
    assert ws["C4"].value == 100


# --- Exporte ----------------------------------------------------------------

def _excel(client, query):
    antwort = client.get(f"/api/export/excel?{query}")
    assert antwort.status_code == 200, antwort.text
    return load_workbook(BytesIO(antwort.content)).active


def test_kunden_export_nennt_kunde_und_deutsche_daten(umbenannt):
    ws = _excel(umbenannt, "typ=kunde_monate&kunde_nr=10001&von=2026-01-01&bis=2026-12-31")

    assert "Neuer Name" in ws["A1"].value and "10001" in ws["A1"].value
    assert "01.01.2026 bis 31.12.2026" in ws["A1"].value
    assert ws["A4"].value == "Januar 2026"


def test_artikel_export_nennt_artikel(umbenannt):
    assert "Lose 20" in _excel(umbenannt, "typ=artikel_monate&code=Lose 20")["A1"].value


def test_jahresvergleich_export_nennt_jahre_und_monate(umbenannt):
    ws = _excel(umbenannt, "typ=jahresvergleich&jahr=2026")

    assert "2026" in ws["A1"].value and "2025" in ws["A1"].value
    assert "Gesamtzeitraum" not in ws["A1"].value
    assert ws["A4"].value == "Januar"


def test_datumsspalten_sind_echte_deutsche_datumswerte(umbenannt):
    zelle = _excel(umbenannt, "typ=kunden")["F4"]

    assert zelle.value.strftime("%Y-%m-%d") == "2026-03-10"
    assert zelle.number_format == "DD.MM.YYYY"


def test_pdf_titel_und_daten_deutsch(umbenannt, monkeypatch):
    html = {}
    monkeypatch.setattr("export.pdf_export._pdf_aus_html", lambda h: html.setdefault("h", h).encode())

    umbenannt.get("/api/export/pdf?typ=belege&von=2026-01-01&bis=2026-12-31")

    assert "01.01.2026 bis 31.12.2026" in html["h"]
    assert "<td>10.01.2026</td>" in html["h"]


@pytest.fixture()
def balken(monkeypatch):
    """Fängt Balkenbreiten, Beschriftungen und Achsentitel des PDF-Diagramms ab."""
    gefangen = {}
    schliessen = pdf_export.plt.close

    def close(fig=None):
        ax = fig.axes[0]
        gefangen.update(
            breiten=sorted(int(b.get_width()) for b in ax.patches),
            plaetze=len({round(b.get_y(), 3) for b in ax.patches}), achse=ax.get_xlabel())
        schliessen(fig)

    monkeypatch.setattr(pdf_export.plt, "close", close)
    return gefangen


GLEICHE_NAMEN = [{"kundenname": "Müller", "eier": 100, "umsatz": 5.0},
                 {"kundenname": "Müller", "eier": 60, "umsatz": 90.0}]


def test_pdf_ranking_trennt_gleichnamige_kunden(balken):
    pdf_export.baue_pdf_html("ranking", None, None, GLEICHE_NAMEN)

    assert balken == {"breiten": [60, 100], "plaetze": 2, "achse": "Eier (Stück)"}


def test_pdf_ranking_zeigt_bei_umsatzsortierung_den_umsatz(balken):
    pdf_export.baue_pdf_html("ranking", None, None, GLEICHE_NAMEN, kennzahl="umsatz")

    assert balken == {"breiten": [5, 90], "plaetze": 2, "achse": "Umsatz (€)"}


# --- Grenzen und Header -----------------------------------------------------

def test_verlauf_begrenzt_anzahl_der_punkte(client):
    antwort = client.get("/api/verlauf?von=0001-01-01&bis=9999-12-31&granularitaet=tag")

    assert antwort.status_code == 422


@pytest.mark.parametrize("granularitaet, von", [("tag", "2017-01-01"), ("monat", "1990-01-01")])
def test_verlauf_erlaubt_realistische_zeitraeume(client, granularitaet, von):
    antwort = client.get(f"/api/verlauf?von={von}&bis=2026-12-31&granularitaet={granularitaet}")

    assert antwort.status_code == 200


@pytest.mark.parametrize("methode, pfad, header", [
    ("GET", "/api/health", {}),
    ("POST", "/api/import", {"Origin": "http://boese.example"}),
])
def test_schutz_header_auf_jeder_antwort(client, methode, pfad, header):
    antwort = client.request(methode, pfad, headers=header)

    assert antwort.headers["x-frame-options"] == "DENY"
    assert antwort.headers["x-content-type-options"] == "nosniff"
    assert antwort.headers["content-security-policy"] == "frame-ancestors 'none'"


def _belegpositionen(client, **parameter):
    antwort = client.get("/api/belege/positionen", params=parameter)
    assert antwort.status_code == 200
    return [p["gesamt"] for p in antwort.json()]


def test_positionen_eines_belegs_ohne_nummer(client):
    _position("2026-01-10", "10001", "A", 1, 1.0, rg=None)
    _position("2026-01-10", "10002", "B", 1, 2.0, rg=None)

    assert _belegpositionen(client, datum="2026-01-10", kundennummer="10001") == [1.0]


def test_positionen_passen_zu_kunde_und_nummer_mit_schraegstrich(client):
    _position("2026-01-10", "10001", "A", 1, 1.0, rg="R/1")
    _position("2026-01-10", "10002", "B", 1, 2.0, rg="R/1")
    _position("2026-01-11", "10001", "A", 1, 3.0, rg="R/1")

    assert _belegpositionen(
        client, datum="2026-01-10", kundennummer="10001", rechnungsnummer="R/1") == [1.0]
