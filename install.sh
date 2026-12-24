#!/usr/bin/env bash
# ----------------------------------------------------------------------------
# Eierverkauf-Auswertungs-App — Interaktiver Installer
#
# Verwendung:
#   sudo bash install.sh                       # interaktiv (whiptail)
#   sudo NONINTERACTIVE=1 bash install.sh      # ohne Dialoge (für CI/Cron)
#
# Voraussetzungen:
#   - Debian 13 (Trixie) oder kompatibel
#   - Root-Rechte
#   - Internetzugang (Pakete + npm-Registry)
# ----------------------------------------------------------------------------
set -euo pipefail

APP_DIR="/opt/eierverkauf"
SERVICE="eierverkauf"
SERVICE_USER="eierverkauf"
PORT="8050"
LOG_FILE="/var/log/eierverkauf-install.log"
NONINTERACTIVE="${NONINTERACTIVE:-0}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Farben für nicht-whiptail Modus
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'

touch "$LOG_FILE" 2>/dev/null || LOG_FILE="/tmp/eierverkauf-install.log"
log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"; }

# ---------------------------------------------------------------------------
# Helfer
# ---------------------------------------------------------------------------
have_wt() {
    [ "$NONINTERACTIVE" = "0" ] && command -v whiptail >/dev/null 2>&1
}

wmsg() {  # title, text
    if have_wt; then whiptail --title "$1" --msgbox "$2" 14 70
    else echo -e "${GREEN}=== $1 ===${NC}"; echo "$2"; fi
}

werror() { # title, text
    if have_wt; then whiptail --title "$1" --msgbox "$2" 14 70
    else echo -e "${RED}!!! $1 !!!${NC}"; echo "$2" >&2; fi
}

wyesno() { # title, text
    if have_wt; then whiptail --title "$1" --yesno "$2" 10 65
    elif [ "$NONINTERACTIVE" = "1" ]; then return 0
    else read -r -p "$1 — $2 [j/N] " a; [[ "$a" =~ ^[jJyY]$ ]]
    fi
}

wmenu() { # title, prompt, options as alternating key/desc
    local title="$1" prompt="$2"; shift 2
    if have_wt; then
        whiptail --title "$title" --menu "$prompt" 16 70 6 "$@" 3>&1 1>&2 2>&3
    else
        # Anzeige nach stderr: stdout ist der Rückgabewert (Aufruf in $(…)).
        echo "$title — $prompt" >&2
        local schluessel=() ans=""
        while [ $# -gt 0 ]; do
            schluessel+=("$1")
            echo "  ${#schluessel[@]}) $2" >&2
            shift 2
        done
        echo "(Eingabe Zahl, leer = Abbruch):" >&2
        read -r ans || true
        if [[ "$ans" =~ ^[1-9]$ ]] && [ "$ans" -le "${#schluessel[@]}" ]; then
            echo "${schluessel[$((ans-1))]}"
        fi
    fi
}

errortrap() {
    local rc=$? line=${BASH_LINENO[0]} cmd=${BASH_COMMAND}
    log "FEHLER (Exit $rc) in Zeile $line: $cmd"
    werror "Installation fehlgeschlagen" \
        "Ein Fehler ist aufgetreten.\nExit-Code: $rc\nDetails: $LOG_FILE"
    exit "$rc"
}
trap errortrap ERR

# ---------------------------------------------------------------------------
# Voraussetzungen
# ---------------------------------------------------------------------------
check_root() {
    if [ "$(id -u)" -ne 0 ]; then
        werror "Root erforderlich" "Bitte als root oder mit sudo starten."
        exit 1
    fi
}

check_voraussetzungen() {
    log "Prüfe Voraussetzungen…"
    local issues=""
    if ! grep -qi "trixie\|debian\|ubuntu" /etc/os-release 2>/dev/null; then
        issues+="• Nur auf Debian/Ubuntu getestet.\n"
    fi
    local free_gb
    free_gb=$(df -BG / | awk 'NR==2 {gsub("G","",$4); print $4}')
    if [ -n "$free_gb" ] && [ "$free_gb" -lt 2 ]; then
        issues+="• Wenig Speicher frei ($free_gb GB)\n"
    fi
    if ! ping -c 1 -W 3 deb.debian.org >/dev/null 2>&1; then
        issues+="• Keine Internetverbindung erreichbar\n"
    fi
    if [ -n "$issues" ]; then
        wyesno "Warnung" "Hinweise zum System:\n$issues\nTrotzdem fortfahren?" || exit 0
    fi
}

# ---------------------------------------------------------------------------
# Existierende Installation
# ---------------------------------------------------------------------------
detect_existing() {
    if [ -d "$APP_DIR" ]; then
        local choice
        choice=$(wmenu "Bestehende Installation gefunden" \
            "Was möchten Sie tun?" \
            "reparieren" "Reparieren (Daten erhalten)" \
            "neu" "Neu installieren (alle Daten löschen!)" \
            "abbruch" "Abbrechen")
        case "$choice" in
            reparieren) MODE="repair" ;;
            neu)
                wyesno "Daten löschen" "Wirklich alle Daten und die Datenbank löschen?" || exit 0
                systemctl stop "$SERVICE" 2>/dev/null || true
                rm -rf "$APP_DIR"
                MODE="fresh"
                ;;
            *) exit 0 ;;
        esac
    else
        MODE="fresh"
    fi
    log "Installationsmodus: $MODE"
}

# ---------------------------------------------------------------------------
# Installationsschritte mit Fortschrittsanzeige
# ---------------------------------------------------------------------------
# Vor einer Reparatur: Datenbank sichern, dann den Dienst stoppen. Ein
# gescheitertes Backup bricht die Reparatur ab.
bestand_sichern() {
    local db="$APP_DIR/data/eierverkauf.db"
    if [ -f "$db" ]; then
        mkdir -p "$APP_DIR/backups"
        sqlite3 "$db" "VACUUM INTO '$APP_DIR/backups/eierverkauf_$(date +%Y-%m-%d_%H-%M-%S).db'"
    fi
    systemctl stop "$SERVICE" || true
}

# In data/ liegen Programmcode UND Datenbank: *.db* schützt die Datenbank samt
# Write-Ahead-Log (-wal/-shm) und Migrations-Backups (.bak) vor --delete.
code_kopieren() {
    rsync -a --checksum --delete \
        --exclude '.venv' --exclude 'venv' \
        --exclude 'node_modules' --exclude 'frontend/dist' \
        --exclude 'data/*.db*' --exclude 'backups' --exclude 'uploads' \
        --exclude '/logs' --exclude '__pycache__' --exclude '.git' \
        "$SCRIPT_DIR/" "$APP_DIR/"
    # Git im App-Ordner auf den kopierten Stand stellen (ohne Dateien zu
    # ändern). Sonst gälten sie als örtliche Änderungen, und jedes weitere
    # `eierverkauf update` würde abbrechen.
    if [ -d "$APP_DIR/.git" ] && [ -d "$SCRIPT_DIR/.git" ]; then
        git -C "$APP_DIR" fetch -q "$SCRIPT_DIR" HEAD
        git -C "$APP_DIR" reset -q --mixed FETCH_HEAD
    fi
}

install_steps() {
    local progress_log="/tmp/eierverkauf-install-progress.log"
    : > "$progress_log"

    # `set +e` außen, damit ein Fehler unten gemeldet wird; in der Subshell
    # bricht `set -e` beim ersten gescheiterten Schritt ab.
    set +e
    (
        set -e
        echo 5;  echo "# Pakete aktualisieren…"
        apt-get update -qq >>"$progress_log" 2>&1

        echo 15; echo "# Systempakete installieren…"
        DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
            python3 python3-venv python3-pip \
            git curl whiptail sqlite3 rsync \
            libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz0b libfontconfig1 \
            libcairo2 libgdk-pixbuf-2.0-0 >>"$progress_log" 2>&1

        echo 25; echo "# Node.js 24 LTS einrichten…"
        if ! command -v node >/dev/null 2>&1 || [ "$(node -v | sed 's/v//;s/\..*//')" -lt 22 ]; then
            curl -fsSL https://deb.nodesource.com/setup_24.x | bash - >>"$progress_log" 2>&1
            DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs >>"$progress_log" 2>&1
        fi

        echo 35; echo "# Systembenutzer anlegen…"
        if ! id "$SERVICE_USER" >/dev/null 2>&1; then
            useradd -r -s /usr/sbin/nologin -d "$APP_DIR" "$SERVICE_USER"
        fi

        echo 40; echo "# Verzeichnisbaum anlegen…"
        mkdir -p "$APP_DIR"/{data,uploads,backups,logs}

        echo 45; echo "# Code kopieren…"
        if [ "$MODE" = "repair" ]; then
            bestand_sichern >>"$progress_log" 2>&1
        fi
        code_kopieren >>"$progress_log" 2>&1

        echo 55; echo "# Python venv + Abhängigkeiten…"
        python3 -m venv "$APP_DIR/venv"
        "$APP_DIR/venv/bin/pip" install --upgrade pip -q >>"$progress_log" 2>&1
        "$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt" -q >>"$progress_log" 2>&1

        echo 70; echo "# Node-Abhängigkeiten installieren…"
        (cd "$APP_DIR/frontend" && npm install --silent >>"$progress_log" 2>&1)

        echo 85; echo "# Frontend bauen…"
        (cd "$APP_DIR/frontend" && npm run build --silent >>"$progress_log" 2>&1)

        # Unit, Rechte und Verwaltungsbefehl kommen aus dem Helper-Skript,
        # damit Installer und `eierverkauf update` identisch vorgehen.
        # Subshell: das Sourcen überschreibt sonst log()/LOG_FILE des Installers.
        (
            # shellcheck source=eierverkauf-helper.sh
            source "$APP_DIR/eierverkauf-helper.sh"

            echo 90; echo "# Berechtigungen setzen…"
            # Code-Baum root-eigen; das Dienstkonto schreibt nur in
            # data/, uploads/, logs/ (Schutz vor Rechteausweitung zu root).
            rechte_setzen

            echo 93; echo "# Verwaltungsbefehl und Konfiguration…"
            helper_installieren
            umgebung_vorlage_anlegen

            echo 96; echo "# Systemd-Unit installieren und Dienst starten…"
            unit_schreiben gehaertet
            systemctl daemon-reload
            systemctl enable "$SERVICE" >>"$progress_log" 2>&1
            dienst_neu_starten >>"$progress_log" 2>&1
        )

        echo 100; echo "# Installation abgeschlossen"
        sleep 1
    ) | (
        if have_wt; then
            whiptail --title "Installation" --gauge "Eierverkauf-App wird installiert…" 9 70 0
        else
            cat
        fi
    )
    local rc=${PIPESTATUS[0]}
    set -e
    if [ "$rc" -ne 0 ]; then
        if [ "$MODE" = "repair" ]; then
            systemctl start "$SERVICE" || true
        fi
        werror "Installation fehlgeschlagen" "Details siehe $progress_log"
        exit "$rc"
    fi
}

# ---------------------------------------------------------------------------
# Hauptablauf
# ---------------------------------------------------------------------------

main() {
    check_root
    log "Installer gestartet (Modus: ${NONINTERACTIVE:-interaktiv})"

    if have_wt; then
        whiptail --title "Eierverkauf-App — Installation" --msgbox \
            "Willkommen!\n\nDieser Installer richtet die Eierverkauf-Auswertungs-App ein.\n\nZiel: $APP_DIR\nDienst: $SERVICE (Port $PORT)\nProtokoll: $LOG_FILE" 14 70
    fi

    if [ "$NONINTERACTIVE" = "0" ]; then
        wyesno "Installation starten" "App jetzt installieren?" || { echo "Abgebrochen."; exit 0; }
    fi

    check_voraussetzungen
    detect_existing
    install_steps

    sleep 2
    local svc_status; svc_status=$(systemctl is-active "$SERVICE" || echo "?")
    local ip; ip=$(hostname -I | awk '{print $1}')
    local version; version=$(cat "$APP_DIR/VERSION" 2>/dev/null || echo "?")

    wmsg "Installation erfolgreich" "Eierverkauf-App ist eingerichtet.

Version:  $version
Dienst:   $svc_status
URL:      http://$ip:$PORT
Befehl:   eierverkauf

Geben Sie 'eierverkauf' in der Shell ein,
um das Verwaltungsmenü zu öffnen."

    if have_wt && wyesno "Verwaltungsmenü" "Helper-Menü jetzt starten?"; then
        exec /usr/local/bin/eierverkauf
    fi
}

# Nur bei direktem Aufruf ausführen, nicht beim Sourcen (Tests).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    main "$@"
fi
