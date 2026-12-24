"""Tests für Update, Rollback und Backup in eierverkauf-helper.sh.

Echtes git (Bare-Repo in tmp_path) und echtes sqlite3; alles, was das System
verändern würde (systemctl, chown, pip, npm), ist ersetzt.
"""
import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
HELPER = REPO / "eierverkauf-helper.sh"

pytestmark = pytest.mark.skipif(
    not (shutil.which("sqlite3") and shutil.which("git")), reason="sqlite3/git fehlt"
)


def _git(ordner: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(ordner), *args],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def _werte(db: Path) -> list[int]:
    conn = sqlite3.connect(db)
    try:
        return [r[0] for r in conn.execute("SELECT x FROM t ORDER BY x")]
    finally:
        conn.close()


@pytest.fixture
def server(tmp_path) -> Path:
    """Installierte App (Stand „alt“), auf origin/main liegt bereits „neu“."""
    quelle = tmp_path / "quelle"
    (quelle / "frontend").mkdir(parents=True)
    _git(tmp_path, "init", "-q", "-b", "main", str(quelle))
    (quelle / ".gitignore").write_text("data/\nbackups/\nlogs/\nuploads/\nvenv/\nfrontend/dist/\n")
    (quelle / "VERSION").write_text("alt\n")
    (quelle / "requirements.txt").write_text("")
    (quelle / "frontend" / "package.json").write_text("{}")
    shutil.copy(HELPER, quelle / "eierverkauf-helper.sh")
    _git(quelle, "add", ".")
    _git(quelle, "commit", "-qm", "alt")

    app = tmp_path / "app"
    _git(tmp_path, "clone", "-q", str(quelle), str(app))
    (quelle / "VERSION").write_text("neu\n")
    _git(quelle, "commit", "-qam", "neu")

    for ordner in ("data", "backups", "logs", "uploads", "venv/bin", "frontend/dist"):
        (app / ordner).mkdir(parents=True)
    (app / "frontend/dist/index.html").write_text("alt")
    conn = sqlite3.connect(app / "data/eierverkauf.db")
    conn.execute("CREATE TABLE t (x INTEGER)")
    conn.execute("INSERT INTO t VALUES (1)")
    conn.commit()
    conn.close()
    pip = app / "venv/bin/pip"
    pip.write_text("#!/bin/sh\nexit 0\n")
    pip.chmod(0o755)
    (tmp_path / "bin").mkdir()
    return app


def _lauf(app: Path, befehl: str, ersatz: str = "") -> subprocess.CompletedProcess:
    tmp = app.parent
    skript = f"""
set -euo pipefail
source "{HELPER}"
APP_DIR="{app}"
DB_FILE="$APP_DIR/data/eierverkauf.db"
BACKUP_DIR="$APP_DIR/backups"
VERSION_FILE="$APP_DIR/VERSION"
LOG_FILE="{tmp}/helper.log"
HELPER_ZIEL="{tmp}/bin/eierverkauf"
UNIT_DATEI="{tmp}/unit"
UMGEBUNG_DATEI="{tmp}/umgebung"
chown() {{ :; }}
systemctl() {{ echo "$*" >> "{tmp}/systemctl.log"; }}
sleep() {{ :; }}
timeout() {{ shift; "$@"; }}
curl() {{ echo ok; }}
npm() {{ if [ "$1" = run ]; then echo neu > dist/index.html; fi; }}
{ersatz}
{befehl}
"""
    return subprocess.run(["bash", "-c", skript], capture_output=True, text=True,
                          timeout=60, stdin=subprocess.DEVNULL)


def _systemctl(app: Path) -> str:
    log = app.parent / "systemctl.log"
    return log.read_text() if log.exists() else ""


def test_update_erfolgreich(server):
    ergebnis = _lauf(server, "do_update")

    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert (server / "VERSION").read_text() == "neu\n"
    assert (server / "frontend/dist/index.html").read_text() == "neu\n"
    assert "Update erfolgreich" in ergebnis.stdout
    # Keine Arbeitsreste neben dem einen Pre-Update-Backup.
    assert len(list((server / "backups").iterdir())) == 1


def test_git_fehler_wird_gemeldet_und_laesst_alles_unveraendert(server):
    shutil.rmtree(server.parent / "quelle")

    ergebnis = _lauf(server, "do_update")

    assert ergebnis.returncode == 11
    assert "Update fehlgeschlagen" in ergebnis.stdout
    assert "Rollback" in (server.parent / "helper.log").read_text()
    assert (server / "VERSION").read_text() == "alt\n"
    assert _werte(server / "data/eierverkauf.db") == [1]
    # Die laufende App ist nicht betroffen und wird nicht angefasst.
    assert _systemctl(server) == ""


def test_build_fehler_setzt_code_und_oberflaeche_zurueck(server):
    ersatz = 'npm() { if [ "$1" = run ]; then echo kaputt > dist/index.html; return 1; fi; }'

    ergebnis = _lauf(server, "do_update", ersatz)

    assert ergebnis.returncode != 0
    assert "Update fehlgeschlagen" in ergebnis.stdout
    assert (server / "VERSION").read_text() == "alt\n"
    assert (server / "frontend/dist/index.html").read_text() == "alt"


def test_rollback_trotz_geaenderter_zeitstempel(server):
    # Das echte chown/chmod in rechte_setzen ändert die Zeitstempel aller Dateien.
    ersatz = """chown() { touch -t 200001010000 "$APP_DIR/VERSION"; }
    npm() { return 1; }"""

    ergebnis = _lauf(server, "do_update", ersatz)

    assert ergebnis.returncode != 0
    assert "Rollback unvollständig" not in ergebnis.stdout
    assert (server / "VERSION").read_text() == "alt\n"


def test_import_waehrend_eines_gescheiterten_updates_bleibt_erhalten(server):
    ersatz = """npm() { if [ "$1" = run ]; then
        sqlite3 "$DB_FILE" "INSERT INTO t VALUES (2)"; return 1; fi; }"""

    ergebnis = _lauf(server, "do_update", ersatz)

    assert ergebnis.returncode != 0
    assert _werte(server / "data/eierverkauf.db") == [1, 2]


def test_app_startet_nach_update_nicht_code_und_datenbank_zurueck(server):
    # Ein Import während des Builds (2) bleibt, die Änderung durch die neue
    # Version beim Start (99) wird zurückgenommen.
    ersatz = f"""
npm() {{ if [ "$1" = run ]; then sqlite3 "$DB_FILE" "INSERT INTO t VALUES (2)"; fi; }}
systemctl() {{
    echo "$*" >> "{server.parent}/systemctl.log"
    if [ "$1" = restart ]; then sqlite3 "$DB_FILE" "INSERT INTO t VALUES (99)"; fi
}}
curl() {{ return 7; }}
"""
    ergebnis = _lauf(server, "do_update", ersatz)

    assert ergebnis.returncode != 0
    assert (server / "VERSION").read_text() == "alt\n"
    assert _werte(server / "data/eierverkauf.db") == [1, 2]
    assert _systemctl(server).splitlines()[-1] == "start eierverkauf"


def test_update_bricht_ohne_backup_ab(server):
    ergebnis = _lauf(server, "do_update", 'sqlite3() { echo "disk full" >&2; return 1; }')

    assert ergebnis.returncode != 0
    assert "Backup" in ergebnis.stdout
    assert (server / "VERSION").read_text() == "alt\n"
    assert list((server / "backups").iterdir()) == []


def test_backup_fehler_wird_gemeldet(server):
    ergebnis = _lauf(server, "do_backup", 'sqlite3() { return 1; }')

    assert ergebnis.returncode != 0
    assert "Backup fehlgeschlagen" in ergebnis.stdout
    assert "Backup erstellt:" not in ergebnis.stdout


def test_zwei_backups_kurz_nacheinander(server):
    ergebnis = _lauf(server, "do_backup; command sleep 1.1; do_backup")

    assert ergebnis.returncode == 0, ergebnis.stdout + ergebnis.stderr
    assert len(list((server / "backups").glob("*.db"))) == 2


@pytest.mark.parametrize("bind, host", [
    ("", "127.0.0.1"),
    ("EIERVERKAUF_BIND=0.0.0.0", "127.0.0.1"),
    ("EIERVERKAUF_BIND=192.168.1.5", "192.168.1.5"),
])
def test_erreichbarkeit_fragt_bind_adresse(server, bind, host):
    (server.parent / "umgebung").write_text(bind + "\n")

    ergebnis = _lauf(server, "app_antwortet", 'curl() { echo "${@: -1}"; }')

    assert ergebnis.stdout.strip() == f"http://{host}:8050/api/health"


def test_ohne_terminal_keine_dialoge(server):
    # Cron: whiptail ist installiert, aber es gibt kein Terminal.
    fake = server.parent / "bin" / "whiptail"
    fake.write_text("#!/bin/sh\nexit 255\n")
    fake.chmod(0o755)
    ergebnis = subprocess.run(
        ["bash", "-c", f'PATH="{server.parent}/bin:$PATH"; source "{HELPER}"; echo $HAS_WT'],
        capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

    assert ergebnis.stdout.strip() == "0"
