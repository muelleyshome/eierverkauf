"""Tests für install.sh: „Reparieren (Daten erhalten)“ und Fehlerbehandlung."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

INSTALLER = Path(__file__).resolve().parent.parent / "install.sh"


def _lauf(tmp_path: Path, befehl: str, eingabe: str = "") -> subprocess.CompletedProcess:
    skript = f"""
source "{INSTALLER}"
LOG_FILE="{tmp_path}/install.log"
APP_DIR="{tmp_path}/app"
SCRIPT_DIR="{tmp_path}/quelle"
systemctl() {{ echo "$*" >> "{tmp_path}/systemctl.log"; }}
{befehl}
"""
    return subprocess.run(["bash", "-c", skript], input=eingabe, capture_output=True,
                          text=True, timeout=30)


@pytest.fixture
def bestand(tmp_path) -> Path:
    app = tmp_path / "app"
    for ordner in ("data", "logs", "backups", "uploads", "api"):
        (app / ordner).mkdir(parents=True)
    for datei in ("data/eierverkauf.db", "data/eierverkauf.db-wal", "data/eierverkauf.db-shm",
                  "data/eierverkauf.db.pre-v1.13.0.bak", "logs/diagnose-1.txt",
                  "backups/b.db", "uploads/u.csv", "api/veraltet.py", "data/veraltet.py"):
        (app / datei).write_text("bestand")
    quelle = tmp_path / "quelle"
    (quelle / "data").mkdir(parents=True)
    (quelle / "data/db.py").write_text("neu")
    (quelle / "data/eierverkauf.db").write_text("entwicklung")
    return app


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync fehlt")
def test_reparieren_behaelt_alle_laufzeitdaten(tmp_path, bestand):
    ergebnis = _lauf(tmp_path, "code_kopieren")

    assert ergebnis.returncode == 0, ergebnis.stderr
    for datei in ("data/eierverkauf.db", "data/eierverkauf.db-wal", "data/eierverkauf.db-shm",
                  "data/eierverkauf.db.pre-v1.13.0.bak", "logs/diagnose-1.txt",
                  "backups/b.db", "uploads/u.csv"):
        assert (bestand / datei).read_text() == "bestand", datei
    assert (bestand / "data/db.py").read_text() == "neu"
    assert not (bestand / "api/veraltet.py").exists()
    assert not (bestand / "data/veraltet.py").exists()


@pytest.mark.skipif(not shutil.which("rsync"), reason="rsync fehlt")
def test_reparieren_ersetzt_datei_gleicher_groesse_und_zeit(tmp_path, bestand):
    (bestand / "VERSION").write_text("1")
    (tmp_path / "quelle/VERSION").write_text("2")
    for datei in (bestand / "VERSION", tmp_path / "quelle/VERSION"):
        os.utime(datei, (1_700_000_000, 1_700_000_000))

    _lauf(tmp_path, "code_kopieren")

    assert (bestand / "VERSION").read_text() == "2"


def test_vor_reparatur_erst_backup_dann_dienst_stoppen(tmp_path, bestand):
    log = tmp_path / "systemctl.log"
    ergebnis = _lauf(tmp_path, f'sqlite3() {{ echo "backup $2" >> "{log}"; }}; bestand_sichern')

    assert ergebnis.returncode == 0, ergebnis.stderr
    zeilen = log.read_text().splitlines()
    assert zeilen[0].startswith("backup VACUUM INTO")
    assert zeilen[1] == "stop eierverkauf"


def test_gescheitertes_backup_bricht_reparatur_ab(tmp_path, bestand):
    ergebnis = _lauf(tmp_path, "sqlite3() { return 1; }; bestand_sichern; echo WEITER")

    assert ergebnis.returncode != 0
    assert "WEITER" not in ergebnis.stdout


def test_fehler_im_installationsschritt_wird_gemeldet(tmp_path, bestand):
    ergebnis = _lauf(tmp_path, "NONINTERACTIVE=1; MODE=repair; apt-get() { return 9; }; install_steps")

    assert ergebnis.returncode == 9
    assert "Installation fehlgeschlagen" in ergebnis.stdout
    # Reparatur gescheitert: der vorhandene Dienst soll wieder laufen.
    assert (tmp_path / "systemctl.log").read_text().splitlines()[-1] == "start eierverkauf"


def test_auswahl_ohne_whiptail_liefert_schluessel_statt_zahl(tmp_path):
    ergebnis = _lauf(
        tmp_path,
        'have_wt() { return 1; }; w=$(wmenu T P reparieren "Reparieren" neu "Neu"); echo "wahl=$w"',
        eingabe="1\n")

    assert "wahl=reparieren" in ergebnis.stdout
    assert "Reparieren" in ergebnis.stderr


def test_node_version_wird_noch_gepflegt():
    # Node 20 erhält seit April 2026 keine Updates mehr.
    assert "setup_24.x" in INSTALLER.read_text()
    assert "FROM node:24" in (INSTALLER.parent / "Dockerfile").read_text()


@pytest.mark.skipif(not (shutil.which("rsync") and shutil.which("git")), reason="rsync/git fehlt")
def test_nach_reparatur_mit_neuerer_version_bleibt_update_moeglich(tmp_path):
    ergebnis = _lauf(tmp_path, f"""
export GIT_CONFIG_GLOBAL=/dev/null GIT_AUTHOR_NAME=T GIT_COMMITTER_NAME=T
export GIT_AUTHOR_EMAIL=t@example.invalid GIT_COMMITTER_EMAIL=t@example.invalid
git init -q -b main "$SCRIPT_DIR"; cd "$SCRIPT_DIR"
echo 1 > VERSION; git add .; git commit -qm 1
git clone -q "$SCRIPT_DIR" "$APP_DIR"
echo 2 > VERSION; echo x > neue_datei; git add .; git commit -qm 2
code_kopieren
git -C "$APP_DIR" status --short
echo 3 > VERSION; echo y > neue_datei; git commit -qam 3
git -C "$APP_DIR" pull -q --ff-only origin main
""")

    assert ergebnis.returncode == 0, ergebnis.stderr
    assert ergebnis.stdout == ""
    assert (tmp_path / "app/VERSION").read_text() == "3\n"
