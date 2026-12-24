"""Der Importer darf keine Zeile und keinen Betrag still verlieren."""
import pytest
from fastapi.testclient import TestClient

import data.db as db
import main
from data import queries
from data.importer import import_csv, vorschau

KOPF = "Datum;Nummer;#;Kunde;Menge;Einheit;#;Beschreibung;Gesamt\n"


@pytest.fixture()
def importiere(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    db.init_db()

    def _importiere(inhalt: str, kopf: str = KOPF):
        pfad = tmp_path / "test.csv"
        pfad.write_text(kopf + inhalt, encoding="utf-8")
        ergebnis = import_csv(pfad, "test.csv")
        return ergebnis, queries.protokoll_zeilen(ergebnis.import_id, "fehler")

    return _importiere


def _zeilen(spalten: str) -> list[tuple]:
    conn = db.get_conn()
    try:
        return [tuple(r) for r in conn.execute(f"SELECT {spalten} FROM verkaufspositionen ORDER BY id")]
    finally:
        conn.close()


def test_zeile_mit_zu_vielen_spalten_wird_als_fehler_gemeldet(importiere):
    ergebnis, fehler = importiere(
        "01.05.26;R1;10001;A;1;stk;;Eier; Größe L;5,00\n"
        "02.05.26;R2;10001;A;2;stk;;Eier;6,00\n")

    assert (ergebnis.zeilen_importiert, ergebnis.zeilen_fehlerhaft) == (1, 1)
    assert fehler[0]["csv_zeile"] == 2
    assert "Spalten" in fehler[0]["grund"]
    assert "Größe L" in fehler[0]["rohdaten"]


def test_leere_zusatzspalten_am_zeilenende_sind_kein_fehler(importiere):
    ergebnis, _ = importiere("01.05.26;R1;10001;A;1;stk;;Eier;5,00;;\n")

    assert ergebnis.zeilen_importiert == 1
    assert _zeilen("kundennummer, gesamt") == [("10001", 5.0)]


def test_offenes_anfuehrungszeichen_verschluckt_keine_zeilen(importiere):
    ergebnis, _ = importiere(
        '01.05.26;R1;10001;A;1;stk;;"Eier 10er;5,00\n'
        "02.05.26;R2;10001;A;2;stk;;Eier;6,00\n"
        "03.05.26;R3;10001;A;3;stk;;Eier;7,00\n")

    assert ergebnis.zeilen_importiert == 3
    assert _zeilen("beschreibung, gesamt")[0] == ('"Eier 10er', 5.0)


def test_korrekt_quotierte_felder_bleiben_erhalten(importiere):
    ergebnis, _ = importiere(
        '01.05.26;R1;10001;"A; B";1;stk;;"Eier ""Bio""";5,00\n'
        '02.05.26;R2;10001;"A; B";1;stk;;"Eier\nzweite Zeile";6,00\n'
        "03.05.26;R3;10001;A;x;stk;;Eier;7,00\n")

    assert ergebnis.zeilen_importiert == 2
    assert _zeilen("kundenname, beschreibung") == [
        ("A; B", 'Eier "Bio"'), ("A; B", "Eier\nzweite Zeile")]
    # Die mehrzeilige Position belegt zwei Zeilen der Datei.
    assert ergebnis.fehler_details[0].startswith("Zeile 5:")


@pytest.mark.parametrize("zeile, grund", [
    ("01.05.26;R1;;A;1;stk;;Eier;5,00", "Kundennummer fehlt"),
    ("01.05.26;R1;10001;;1;stk;;Eier;5,00", "Kundenname fehlt"),
])
def test_fehlende_kundendaten_sind_ein_fehler(importiere, zeile, grund):
    ergebnis, fehler = importiere(zeile + "\n")

    assert ergebnis.zeilen_importiert == 0
    assert fehler[0]["grund"] == grund


def test_leere_felder_werden_nicht_zu_text_nan(importiere):
    importiere("01.05.26;;10001;A;1;;;;5,00\n")

    assert _zeilen("rechnungsnummer, einheit, beschreibung") == [(None, None, "")]


@pytest.mark.parametrize("betrag", ["12,50 €", "12,50-"])
def test_unlesbarer_betrag_wird_importiert_und_gemeldet(importiere, betrag):
    ergebnis, _ = importiere(f"01.05.26;R1;10001;A;1;stk;;Eier;{betrag}\n")

    assert ergebnis.zeilen_importiert == 1
    warnung = " ".join(ergebnis.header_warnungen)
    assert "Zeile 2" in warnung and betrag in warnung


def test_unlesbarer_pack_code_wird_gemeldet(importiere):
    ergebnis, _ = importiere("01.05.26;R1;10001;A;1;PACK;110,0;Eier;5,00\n")

    assert any("Pack-Code" in w and "Zeile 2" in w for w in ergebnis.header_warnungen)


def test_leerer_betrag_ist_keine_warnung(importiere):
    ergebnis, _ = importiere("01.05.26;R1;10001;A;1;stk;;Eier;\n")

    assert ergebnis.header_warnungen == []


def test_zeilennummer_stimmt_trotz_leerzeilen(importiere):
    ergebnis, _ = importiere(
        "01.05.26;R1;10001;A;1;stk;;Eier;5,00\n\n;;;;;;;;\n"
        "02.05.26;R2;10001;A;x;stk;;Eier;6,00\n", kopf="Meta\n\n" + KOPF)

    assert ergebnis.fehler_details[0].startswith("Zeile 7:")


def test_summenzeilen_am_ende_bleiben_ohne_meldung(importiere):
    ergebnis, _ = importiere(
        "01.05.26;R1;10001;A;1;stk;;Eier;5,00\nSumme;;;;1;;;;5,00;zu;viel\n")

    assert (ergebnis.zeilen_importiert, ergebnis.zeilen_fehlerhaft) == (1, 0)


def test_falsche_kodierung_nennt_abhilfe(tmp_path):
    pfad = tmp_path / "ansi.csv"
    pfad.write_bytes((KOPF + "01.05.26;R1;10001;Müller;1;stk;;Eier;5,00\n").encode("cp1252"))

    with pytest.raises(ValueError, match="UTF-8"):
        vorschau(pfad)


def test_upload_verbirgt_interne_fehler_und_protokolliert_sie(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")

    def kaputt(*_args):
        raise RuntimeError("interner-pfad")

    monkeypatch.setattr("api.import_router.import_csv", kaputt)
    with TestClient(main.app) as client:
        antwort = client.post("/api/import", files={"file": ("a.csv", b"x")})

    assert antwort.status_code == 500
    assert "interner-pfad" not in antwort.text
    ausgabe = capsys.readouterr()
    assert "interner-pfad" in ausgabe.out + ausgabe.err


@pytest.mark.parametrize("pfad", ["/api/import", "/api/import/preview"])
def test_zu_grosser_upload_wird_abgelehnt(tmp_path, monkeypatch, pfad):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr("api.import_router.MAX_UPLOAD_BYTES", 10)
    with TestClient(main.app) as client:
        antwort = client.post(pfad, files={"file": ("a.csv", b"x" * 11)})

    assert antwort.status_code == 413
    assert "groß" in antwort.json()["detail"]


# --- Bestandsdaten: Text „nan" aus früheren Importen ------------------------

def _alt(conn, **werte) -> None:
    satz = {"rechnungsdatum": "2026-05-01", "rechnungsnummer": "nan", "kundennummer": "10001",
            "kundenname": "A", "menge": 1, "einheit": "nan", "beschreibung": "nan",
            "eier_stueck": 1, "gesamt": 5.0, "key_lauf": 1, **werte}
    conn.execute(
        f"INSERT INTO verkaufspositionen ({', '.join(satz)}) VALUES ({', '.join('?' * len(satz))})",
        list(satz.values()))
    conn.commit()


def test_migration_bereinigt_nan_und_reimport_erzeugt_keine_dubletten(importiere, tmp_path):
    conn = db.get_conn()
    _alt(conn)
    conn.close()

    db.init_db()

    assert _zeilen("rechnungsnummer, einheit, beschreibung") == [(None, None, "")]
    assert (tmp_path / "test.db.pre-nan-bereinigung.bak").exists()
    ergebnis, _ = importiere("01.05.26;;10001;A;1;;;;5,00\n")
    assert (ergebnis.zeilen_importiert, ergebnis.zeilen_uebersprungen) == (0, 1)


def test_migration_behaelt_zeilen_mit_dann_gleichem_schluessel(importiere):
    conn = db.get_conn()
    _alt(conn, rechnungsnummer=None, einheit=None, beschreibung="")
    _alt(conn)
    conn.close()

    db.init_db()

    assert _zeilen("rechnungsnummer, key_lauf") == [(None, 1), (None, 2)]


def test_migration_laeuft_nur_bei_bedarf(importiere, tmp_path, capsys):
    capsys.readouterr()

    db.init_db()

    assert "[migration]" not in capsys.readouterr().out
    assert not (tmp_path / "test.db.pre-nan-bereinigung.bak").exists()


@pytest.mark.parametrize("name, werte", [
    ("pre-v1.4.1", {"einheit": "stk", "eier_stueck": 10}),
    ("pre-v1.5.0", {"einheit": "stk", "pack_code": 110, "artikel_code": "10er Kvp"}),
])
def test_migrationsbackup_enthaelt_auch_ungesicherte_wal_daten(importiere, tmp_path, name, werte):
    import sqlite3
    offen = db.get_conn()  # hält das WAL offen, wie eine laufende App
    _alt(offen, rechnungsnummer="R1", beschreibung="x", **werte)

    db.init_db()

    sicherung = sqlite3.connect(tmp_path / f"test.db.{name}.bak")
    assert sicherung.execute("SELECT COUNT(*) FROM verkaufspositionen").fetchone()[0] == 1
    sicherung.close()
    offen.close()
