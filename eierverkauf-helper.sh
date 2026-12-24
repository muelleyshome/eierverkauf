#!/usr/bin/env bash
# ----------------------------------------------------------------------------
# Eierverkauf-Helper — Verwaltung der Eierverkauf-Auswertungs-App
#
# Aufrufe:
#   eierverkauf            # Interaktives whiptail-Menü
#   eierverkauf status     # Direkter Status
#   eierverkauf update     # Direktes Update (für Cron geeignet)
#   eierverkauf logs       # Live-Logs
#   eierverkauf diagnose   # Befund bei hängender App (vor Neustart!)
#   eierverkauf backup     # Direktes Backup
# ----------------------------------------------------------------------------
set -euo pipefail

APP_DIR="/opt/eierverkauf"
DB_FILE="$APP_DIR/data/eierverkauf.db"
BACKUP_DIR="$APP_DIR/backups"
VERSION_FILE="$APP_DIR/VERSION"
SERVICE="eierverkauf"
SERVICE_USER="eierverkauf"
LOG_FILE="/var/log/eierverkauf-helper.log"
# root-eigene Kopie dieses Skripts (bis v1.14 ein Symlink in den App-Baum).
HELPER_ZIEL="/usr/local/bin/eierverkauf"
UNIT_DATEI="/etc/systemd/system/eierverkauf.service"
UMGEBUNG_DATEI="/etc/default/eierverkauf"
# Ordner, in die die laufende App schreibt — nur diese gehören dem Dienstkonto.
LAUFZEIT_ORDNER=(data uploads logs)

log() { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" >> "$LOG_FILE"; }

# Whiptail-Helfer mit Fallback (ohne whiptail oder ohne Terminal, z. B. Cron) --
if command -v whiptail >/dev/null 2>&1 && [ -t 0 ] && [ -t 1 ]; then
    HAS_WT=1
else
    HAS_WT=0
fi

msg() {
    local title="$1" text="$2"
    if [ "$HAS_WT" = 1 ]; then
        whiptail --title "$title" --msgbox "$text" 12 70
    else
        echo "=== $title ==="; echo -e "$text"; echo
    fi
}

yesno() {
    local title="$1" text="$2"
    if [ "$HAS_WT" = 1 ]; then
        whiptail --title "$title" --yesno "$text" 10 60
    else
        read -r -p "$title — $text [j/N] " ans
        [[ "$ans" =~ ^[jJyY]$ ]]
    fi
}

errortrap() {
    local rc=$?
    log "FEHLER (Exit $rc) in Zeile ${BASH_LINENO[0]}: ${BASH_COMMAND}"
    msg "Fehler" "Ein Fehler ist aufgetreten (Code $rc).\nSiehe Logdatei: $LOG_FILE"
    exit "$rc"
}

# Nebenwirkungen erst beim Aufruf, nicht beim Sourcen (install.sh und Tests
# laden dieses Skript als Funktionsbibliothek).
helper_init() {
    mkdir -p "$BACKUP_DIR"
    touch "$LOG_FILE" 2>/dev/null || LOG_FILE="/tmp/eierverkauf-helper.log"
    trap errortrap ERR
}

# ---------------------------------------------------------------------------
# Rechtetrennung Dienstkonto / root (seit v1.15.0)
#
# root führt dieses Skript, venv/bin/pip und npm aus. Gehören diese Dateien
# dem Dienstkonto der Web-App, kann ein kompromittierter App-Prozess Code als
# root ausführen. Daher: Code-Baum root-eigen und nicht gruppen-/welt-
# beschreibbar, Dienstkonto nur für die Laufzeit-Ordner.
# ---------------------------------------------------------------------------

rechte_setzen() {
    local eintrag ordner
    local pfade=()
    chown root:root "$APP_DIR"
    chmod go-w "$APP_DIR"
    shopt -s dotglob nullglob
    for eintrag in "$APP_DIR"/*; do
        # Einzeln statt rekursiv über APP_DIR: data/ (die DB) darf während
        # eines laufenden Dienstes nie kurzzeitig root gehören.
        case " ${LAUFZEIT_ORDNER[*]} " in
            *" $(basename "$eintrag") "*) continue ;;
        esac
        chown -R root:root "$eintrag"
        chmod -R go-w "$eintrag"
    done
    shopt -u dotglob nullglob

    for ordner in "${LAUFZEIT_ORDNER[@]}"; do
        mkdir -p "$APP_DIR/$ordner"
        pfade+=("$APP_DIR/$ordner")
    done
    chown -R "$SERVICE_USER:$SERVICE_USER" "${pfade[@]}"

    mkdir -p "$BACKUP_DIR"
    chmod 0700 "$BACKUP_DIR"
}

helper_installieren() {
    # Atomar per rename ersetzen: ein laufendes bash liest sein Skript
    # stückweise und darf keine halb überschriebene Datei sehen.
    local tmp="${HELPER_ZIEL}.neu.$$"
    cp "$APP_DIR/eierverkauf-helper.sh" "$tmp"
    chown root:root "$tmp"
    chmod 0755 "$tmp"
    mv -f "$tmp" "$HELPER_ZIEL"
    chown root:root "$HELPER_ZIEL"
}

migration_noetig() {
    # Altinstallation (≤ v1.14): Helper-Befehl ist ein Symlink in den App-Baum.
    [ -L "$HELPER_ZIEL" ] || [ ! -e "$HELPER_ZIEL" ]
}

umgebung_vorlage_anlegen() {
    [ -e "$UMGEBUNG_DATEI" ] && return 0
    cat > "$UMGEBUNG_DATEI" <<'UMGEBUNG'
# Konfiguration der Eierverkauf-App (gelesen von der systemd-Unit).
# Nach Änderungen: systemctl restart eierverkauf

# Hostnamen, unter denen die App aufgerufen wird (kommagetrennt). Schützt
# gegen DNS-Rebinding. Leer = Prüfung inaktiv (nur Warnung im Log).
# IP-Adressen und localhost sind immer erlaubt.
#EIERVERKAUF_ALLOWED_HOSTS=eier.example

# Bind-Adresse von uvicorn. 127.0.0.1, wenn ein Reverse-Proxy (Nginx/Caddy)
# auf demselben Server davor läuft; sonst 0.0.0.0 (Standard).
#EIERVERKAUF_BIND=127.0.0.1
UMGEBUNG
    chmod 0644 "$UMGEBUNG_DATEI"
}

unit_schreiben() {  # $1 = gehaertet | einfach
    local haertung=""
    if [ "${1:-gehaertet}" = "gehaertet" ]; then
        haertung="NoNewPrivileges=yes
ProtectSystem=strict
ProtectHome=yes
PrivateTmp=yes
ReadWritePaths=$APP_DIR/data $APP_DIR/uploads $APP_DIR/logs"
    else
        haertung="NoNewPrivileges=yes"
    fi
    cat > "$UNIT_DATEI" <<UNIT
[Unit]
Description=Eierverkauf Auswertungs-App
After=network.target

[Service]
Type=simple
User=$SERVICE_USER
WorkingDirectory=$APP_DIR
Environment=EIERVERKAUF_BIND=0.0.0.0
EnvironmentFile=-$UMGEBUNG_DATEI
Environment=PYTHONDONTWRITEBYTECODE=1
# matplotlib/fontconfig brauchen einen beschreibbaren Cache; der Code-Baum
# (HOME des Dienstkontos) ist seit v1.15.0 schreibgeschützt.
CacheDirectory=eierverkauf
Environment=XDG_CACHE_HOME=/var/cache/eierverkauf
Environment=MPLCONFIGDIR=/var/cache/eierverkauf/matplotlib
ExecStart=$APP_DIR/venv/bin/uvicorn main:app --host \${EIERVERKAUF_BIND} --port 8050
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal
$haertung

[Install]
WantedBy=multi-user.target
UNIT
}

dienst_neu_starten() {
    # Gehärtete Unit zuerst; scheitert sie (z. B. unprivilegierter LXC ohne
    # Mount-Namespaces → Exit 226/NAMESPACE), Fallback ohne Sandbox.
    unit_schreiben gehaertet
    systemctl daemon-reload
    systemctl restart "$SERVICE" || true
    sleep 3
    if ! systemctl is-active --quiet "$SERVICE"; then
        log "Gehärtete Unit startet nicht — Fallback ohne Dateisystem-Sandbox"
        unit_schreiben einfach
        systemctl daemon-reload
        systemctl restart "$SERVICE"
    fi
}

rechte_migrieren() {
    log "Migration Rechtetrennung (v1.15.0) gestartet"
    rechte_setzen
    umgebung_vorlage_anlegen
    helper_installieren
    dienst_neu_starten
    log "Migration Rechtetrennung abgeschlossen"
}

# ---------------------------------------------------------------------------
# Funktionen
# ---------------------------------------------------------------------------

do_status() {
    local svc version db_size record_count last_import ip
    svc=$(systemctl is-active "$SERVICE" 2>/dev/null || echo "unbekannt")
    version=$(cat "$VERSION_FILE" 2>/dev/null || echo "—")
    db_size=$(du -sh "$DB_FILE" 2>/dev/null | cut -f1 || echo "—")
    record_count=$(sqlite3 "$DB_FILE" "SELECT COUNT(*) FROM verkaufspositionen" 2>/dev/null || echo "—")
    last_import=$(sqlite3 "$DB_FILE" \
        "SELECT dateiname || ' (' || import_datum || ')' FROM imports ORDER BY id DESC LIMIT 1" \
        2>/dev/null || echo "Noch kein Import")
    ip=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "—")

    local hosts_hinweis="gesetzt"
    if ! grep -qE '^EIERVERKAUF_ALLOWED_HOSTS=.+' "$UMGEBUNG_DATEI" 2>/dev/null; then
        hosts_hinweis="NICHT gesetzt — siehe $UMGEBUNG_DATEI"
    fi

    msg "Status" "Dienst:         $svc
Version:        $version
URL:            http://$ip:8050
DB-Größe:       $db_size
Datensätze:     $record_count
Letzter Import: $last_import
Host-Schutz:    $hosts_hinweis"
}

# Gibt den Pfad des Backups aus. Fehler werden ausdrücklich zurückgegeben:
# in $(…) gilt `set -e` nicht, ein gescheitertes Backup bliebe sonst unbemerkt.
do_backup_silent() {
    local backup_file
    backup_file="$BACKUP_DIR/eierverkauf_$(date +%Y-%m-%d_%H-%M-%S).db"
    if ! sqlite3 "$DB_FILE" "VACUUM INTO '$backup_file'"; then
        log "Backup fehlgeschlagen: $backup_file"
        return 1
    fi
    # Nur die letzten 10 Backups behalten
    # shellcheck disable=SC2012
    ls -t "$BACKUP_DIR"/*.db 2>/dev/null | tail -n +11 | xargs -r rm -f
    echo "$backup_file"
}

do_backup() {
    local backup_file
    if ! backup_file=$(do_backup_silent); then
        msg "Backup fehlgeschlagen" "Es wurde KEIN Backup erstellt. Ist genug Speicher frei?"
        return 1
    fi
    local size; size=$(du -h "$backup_file" | cut -f1)
    msg "Backup" "Backup erstellt:\n$backup_file\nGröße: $size"
}

do_restart() {
    yesno "App neu starten" "Dienst '$SERVICE' wirklich neu starten?" || return 0
    systemctl restart "$SERVICE"
    sleep 1
    msg "Neustart" "Status: $(systemctl is-active "$SERVICE")"
}

do_stop() {
    yesno "App stoppen" "Dienst '$SERVICE' wirklich stoppen?" || return 0
    systemctl stop "$SERVICE"
    msg "Gestoppt" "Dienst ist nun: $(systemctl is-active "$SERVICE")"
}

do_start() {
    systemctl start "$SERVICE"
    sleep 1
    msg "Gestartet" "Dienst ist nun: $(systemctl is-active "$SERVICE")"
}

do_logs() {
    if [ "$HAS_WT" = 1 ]; then
        msg "Logs" "Live-Logs öffnen sich im Terminal. Mit Strg+C beenden."
    fi
    journalctl -u "$SERVICE" -f --no-pager
}

# Diagnose bei App-Hänger (seit v1.16.2) --------------------------------------
# VOR einem Neustart ausführen: trennt "Server hängt" (lokale Anfrage hängt,
# Thread-Stacks zeigen die Stelle) von "Browser/Netz hängt" (lokal OK).
# Jeder Schritt mit `|| true`: ein hängender Dienst darf den Bericht nicht
# abbrechen.
DIAGNOSE_TIMEOUT_S=5

diagnose_anfrage() {  # $1 = Pfad, z. B. /api/health
    local start ende
    start=$(date +%s)
    if curl -sS -m "$DIAGNOSE_TIMEOUT_S" -o /dev/null -w '%{http_code}' \
            "http://127.0.0.1:8050$1" 2>&1; then
        ende=$(date +%s)
        echo "  (in $((ende - start)) s)"
    else
        echo "  KEINE ANTWORT innerhalb ${DIAGNOSE_TIMEOUT_S} s"
    fi
}

do_diagnose() {
    local bericht pid wal
    bericht="$APP_DIR/logs/diagnose-$(date +%Y-%m-%d_%H-%M-%S).txt"
    pid=$(systemctl show -p MainPID --value "$SERVICE" 2>/dev/null || echo "?")
    wal=$(du -h "$DB_FILE-wal" 2>/dev/null | cut -f1 || true)
    {
        echo "=== Eierverkauf-Diagnose $(date '+%Y-%m-%d %H:%M:%S') ==="
        echo "Dienst: $(systemctl is-active "$SERVICE" 2>/dev/null || true), PID $pid"
        echo
        echo "--- Lokale Anfrage GET /api/health ---"
        diagnose_anfrage /api/health || true
        echo "--- Lokale Anfrage GET /api/imports (mit DB) ---"
        diagnose_anfrage /api/imports || true
        echo
        echo "WAL-Datei: ${wal:-nicht vorhanden}"
        echo "Offene Verbindungen auf :8050: $(ss -tn 2>/dev/null | grep -c ':8050 ' || true)"
        echo "Threads im App-Prozess: $(($(ps -L -p "$pid" 2>/dev/null | wc -l) - 1))"
        echo
        echo "--- Thread-Stacks (SIGUSR1) und letzte Journal-Zeilen ---"
        systemctl kill -s USR1 "$SERVICE" 2>/dev/null || true
        sleep 1
        journalctl -u "$SERVICE" -n 300 --no-pager 2>/dev/null || true
    } > "$bericht" 2>&1
    echo "Diagnose gespeichert: $bericht"
    echo "Bitte VOR dem Neustart zusätzlich prüfen: Lädt die App auf einem anderen Gerät?"
}

# Update-Prozedur ------------------------------------------------------------
ERREICHBAR_VERSUCHE=45  # je 2 s Pause: Migrationen beim Start dürfen dauern

app_antwortet() {  # wartet, bis die App nach dem Neustart Anfragen beantwortet
    local bind versuch
    bind=$(sed -n 's/^EIERVERKAUF_BIND=//p' "$UMGEBUNG_DATEI" 2>/dev/null | tail -1) || true
    case "$bind" in ""|0.0.0.0) bind="127.0.0.1" ;; esac
    for ((versuch = 0; versuch < ERREICHBAR_VERSUCHE; versuch++)); do
        curl -fsS -m 5 "http://$bind:8050/api/health" 2>/dev/null && return 0
        sleep 2
    done
    return 1
}

# Setzt ein gescheitertes Update zurück. Die Datenbank wird nur angefasst, wenn
# die neue Version schon gestartet war (dann liegt vor-neustart.db vor) — sonst
# gingen Importe verloren, die während des Updates gemacht wurden.
update_zuruecksetzen() {  # $1 = alter Commit, $2 = Arbeitsordner; Fehler → Exit 1
    local alter_stand="$1" arbeit="$2" rc=0
    if [ -n "$alter_stand" ] && [ "$(git -C "$APP_DIR" rev-parse HEAD)" != "$alter_stand" ]; then
        # --keep statt --hard: örtliche Änderungen im App-Ordner nicht verwerfen.
        # Vorher den Index auffrischen: rechte_setzen hat die Zeitstempel verändert,
        # git hielte sonst alle Dateien für geändert und verweigerte das Zurücksetzen.
        git -C "$APP_DIR" update-index -q --refresh || true
        git -C "$APP_DIR" reset --keep "$alter_stand" || rc=1
        timeout 300 "$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt" -q || rc=1
        if [ -d "$arbeit/dist" ]; then
            rm -rf "$APP_DIR/frontend/dist"
            cp -a "$arbeit/dist" "$APP_DIR/frontend/dist" || rc=1
        fi
        rechte_setzen || rc=1
        helper_installieren || rc=1
    fi
    if [ -f "$arbeit/vor-neustart.db" ]; then
        systemctl stop "$SERVICE" || true
        # Altes Write-Ahead-Log entfernen, sonst spielt SQLite es in die
        # wiederhergestellte DB ein (App läuft seit v1.11.2 im WAL-Modus).
        if cp -f "$arbeit/vor-neustart.db" "$DB_FILE"; then
            rm -f "$DB_FILE-wal" "$DB_FILE-shm"
        else
            rc=1
        fi
    fi
    if [ -f "$arbeit/dienst-gestoppt" ]; then
        systemctl start "$SERVICE" || rc=1
    fi
    return "$rc"
}

# Nicht mit `||` oder in einem `if` aufrufen: bash schaltet darin `set -e` ab,
# und Fehler in den Update-Schritten blieben unbemerkt.
do_update() {
    log "Update gestartet"
    local backup_file alter_stand arbeit
    if ! backup_file=$(do_backup_silent); then
        msg "Update abgebrochen" "Das Backup vor dem Update ist fehlgeschlagen. Es wurde nichts verändert.\nIst genug Speicher frei?"
        exit 1
    fi
    log "Pre-Update-Backup: $backup_file"
    alter_stand=$(git -C "$APP_DIR" rev-parse HEAD 2>/dev/null) || alter_stand=""
    arbeit=$(mktemp -d "$BACKUP_DIR/.update-XXXXXX")
    if [ -d "$APP_DIR/frontend/dist" ]; then
        cp -a "$APP_DIR/frontend/dist" "$arbeit/dist"
    fi

    local progress_log="/tmp/eierverkauf-update.log"
    : > "$progress_log"

    # `set +e` außen, damit nach einem Fehler der Rollback läuft; in der
    # Subshell bricht `set -e` beim ersten gescheiterten Schritt ab.
    set +e
    (
        set -e
        # Niemals interaktiv auf Credentials warten — sonst friert die whiptail-Gauge
        # bei 15 % ein, wenn git ohne TTY auf einen Auth-Prompt wartet (z. B. nach
        # einer kurzzeitig privaten Repo-Phase mit gecachten Stale-Credentials).
        export GIT_TERMINAL_PROMPT=0
        export GIT_ASKPASS=/bin/true
        export SSH_ASKPASS=/bin/true

        echo 5;  echo "# Aktuelle Version prüfen…"
        cd "$APP_DIR"
        timeout 60 git fetch origin --progress >>"$progress_log" 2>&1 || true

        echo 15; echo "# Git-Repository aktualisieren…"
        pull_rc=0
        timeout 120 git pull --ff-only origin main --progress >>"$progress_log" 2>&1 || pull_rc=$?
        if [ "$pull_rc" -ne 0 ]; then
            if [ "$pull_rc" -eq 124 ]; then
                echo "# GIT-Timeout (>120 s) — vermutlich Auth- oder Netz-Problem"
            else
                echo "# GIT-Fehler (Exit $pull_rc)"
            fi
            sleep 2
            exit 11
        fi

        echo 30; echo "# Dateirechte setzen…"
        rechte_setzen >>"$progress_log" 2>&1
        umgebung_vorlage_anlegen

        echo 35; echo "# Python-Abhängigkeiten…"
        timeout 300 "$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt" -q >>"$progress_log" 2>&1

        # Kein --silent: npm-Fehler müssen im Progress-Log landen, sonst zeigt
        # die Fehlerbox nach einem Abbruch nichts an. Timeout gegen Netz-Hänger.
        echo 55; echo "# Node.js-Abhängigkeiten…"
        (cd "$APP_DIR/frontend" && timeout 600 npm ci --no-audit --no-fund >>"$progress_log" 2>&1)

        echo 75; echo "# Frontend bauen…"
        (cd "$APP_DIR/frontend" && timeout 600 npm run build >>"$progress_log" 2>&1)

        echo 85; echo "# Verwaltungsbefehl aktualisieren…"
        rechte_setzen >>"$progress_log" 2>&1
        helper_installieren

        echo 90; echo "# Dienst neu starten…"
        # Stand unmittelbar vor dem Start der neuen Version (die ihre
        # Migrationen beim Start ausführt) — inklusive Importe seit Updatebeginn.
        touch "$arbeit/dienst-gestoppt"
        systemctl stop "$SERVICE" >>"$progress_log" 2>&1
        sqlite3 "$DB_FILE" "VACUUM INTO '$arbeit/vor-neustart.db'" >>"$progress_log" 2>&1
        dienst_neu_starten >>"$progress_log" 2>&1
        if ! app_antwortet >>"$progress_log" 2>&1; then
            echo "# App antwortet nach dem Neustart nicht"
            exit 12
        fi

        echo 100; echo "# Update abgeschlossen"
    ) | (
        if [ "$HAS_WT" = 1 ]; then
            whiptail --gauge "Update wird durchgeführt…" 8 70 0
        else
            cat
        fi
    )
    local rc=${PIPESTATUS[0]}
    set -e

    if [ "$rc" -ne 0 ]; then
        log "Update fehlgeschlagen (Code $rc) — Rollback"
        local ergebnis="Die vorherige Version ist wieder aktiv, die Daten sind unverändert."
        if update_zuruecksetzen "$alter_stand" "$arbeit" >>"$progress_log" 2>&1; then
            rm -rf "$arbeit"
        else
            log "Rollback unvollständig, Arbeitsstand: $arbeit"
            ergebnis="ACHTUNG: Rollback unvollständig. Bitte 'eierverkauf status' prüfen.\nBackup: $backup_file\nArbeitsstand: $arbeit"
        fi
        local log_tail
        log_tail=$(tail -15 "$progress_log" 2>/dev/null || echo "(kein Log)")
        msg "Update fehlgeschlagen" "Code: $rc\n$ergebnis\n\n--- Letzte Log-Zeilen ($progress_log) ---\n$log_tail"
        exit "$rc"
    fi
    rm -rf "$arbeit"

    local new_version; new_version=$(cat "$VERSION_FILE" 2>/dev/null || echo "?")
    local changelog=""
    if [ -f "$APP_DIR/CHANGELOG.md" ]; then
        changelog=$(awk '/^## \[/{c++} c==1{print} c==2{exit}' "$APP_DIR/CHANGELOG.md" | head -20)
    fi
    msg "Update erfolgreich" "Neue Version: $new_version\n\n$changelog"
    log "Update abgeschlossen, neue Version: $new_version"
}

do_restore() {
    # shellcheck disable=SC2012
    local backups=( $(ls -t "$BACKUP_DIR"/*.db 2>/dev/null) )
    if [ ${#backups[@]} -eq 0 ]; then
        msg "Wiederherstellung" "Keine Backups vorhanden."
        return 0
    fi

    if [ "$HAS_WT" = 0 ]; then
        echo "Verfügbare Backups:"
        local i=1
        for b in "${backups[@]}"; do echo "  $i) $(basename "$b")"; i=$((i+1)); done
        read -r -p "Nummer wählen (oder leer für Abbruch): " ans
        [ -z "$ans" ] && return 0
        local sel="${backups[$((ans-1))]}"
    else
        local menu=()
        for b in "${backups[@]}"; do
            local size; size=$(du -h "$b" | cut -f1)
            menu+=("$b" "$(basename "$b")  ($size)")
        done
        local sel
        sel=$(whiptail --title "Backup wählen" --menu "Welches Backup wiederherstellen?" 20 78 10 "${menu[@]}" 3>&1 1>&2 2>&3) || return 0
    fi

    yesno "Warnung" "Aktuelle Datenbank wird überschrieben!\nFortfahren?" || return 0

    systemctl stop "$SERVICE"
    cp -f "$sel" "$DB_FILE"
    # Altes Write-Ahead-Log entfernen, sonst spielt SQLite es in die
    # wiederhergestellte DB ein (App läuft seit v1.11.2 im WAL-Modus).
    rm -f "$DB_FILE-wal" "$DB_FILE-shm"
    systemctl start "$SERVICE"
    msg "Wiederherstellung" "Wiederhergestellt: $(basename "$sel")"
}

do_uninstall() {
    yesno "Deinstallation" "App und Daten wirklich entfernen?" || return 0
    yesno "Letzte Warnung" "ALLE Daten gehen verloren. Fortfahren?" || return 0

    if yesno "Backup" "Vorher Datenbank-Backup erstellen?"; then
        local b
        if ! b=$(do_backup_silent); then
            msg "Deinstallation abgebrochen" "Das Backup ist fehlgeschlagen. Es wurde nichts entfernt."
            return 1
        fi
        echo "Backup gespeichert unter: $b"
        msg "Backup" "Backup gespeichert:\n$b\n\nDieses Backup bleibt erhalten."
        # Backup außerhalb von APP_DIR sichern, da wir gleich rm -rf machen.
        cp "$b" "/root/$(basename "$b")"
    fi

    systemctl stop "$SERVICE" 2>/dev/null || true
    systemctl disable "$SERVICE" 2>/dev/null || true
    rm -f "/etc/systemd/system/${SERVICE}.service"
    rm -f "/usr/local/bin/eierverkauf"
    systemctl daemon-reload

    # APP_DIR zuletzt entfernen — sonst kann das Skript sich nicht mehr lesen.
    local script_path="$0"
    if [[ "$script_path" == "$APP_DIR"* ]]; then
        cp "$script_path" "/tmp/eierverkauf-uninstall-$$.sh"
        rm -rf "$APP_DIR"
        echo "App wurde deinstalliert."
    else
        rm -rf "$APP_DIR"
        echo "App wurde deinstalliert."
    fi
}

# ---------------------------------------------------------------------------
# Menü
# ---------------------------------------------------------------------------

show_menu() {
    while true; do
        local svc; svc=$(systemctl is-active "$SERVICE" 2>/dev/null || echo "?")
        local ver; ver=$(cat "$VERSION_FILE" 2>/dev/null || echo "?")
        local choice
        choice=$(whiptail --title "Eierverkauf App — Verwaltung" \
            --menu "Version: $ver  |  Dienst: $svc" 20 60 10 \
            "1" "Status anzeigen" \
            "2" "Update durchführen" \
            "3" "App neu starten" \
            "4" "App stoppen" \
            "5" "App starten" \
            "6" "Logs anzeigen (live)" \
            "7" "Datenbank-Backup erstellen" \
            "8" "Backup wiederherstellen" \
            "9" "Deinstallieren" \
            "0" "Beenden" \
            3>&1 1>&2 2>&3) || break

        case "$choice" in
            1) do_status ;;
            2) do_update ;;
            3) do_restart ;;
            4) do_stop ;;
            5) do_start ;;
            6) do_logs ;;
            7) do_backup || true ;;
            8) do_restore ;;
            9) do_uninstall ; break ;;
            0) break ;;
        esac
    done
}

# ---------------------------------------------------------------------------
# Dispatch
# ---------------------------------------------------------------------------

main() {
    helper_init
    # Altinstallationen (Symlink-Helper, App-Baum dem Dienstkonto gehörig)
    # beim ersten Aufruf nach dem Update auf v1.15.0 automatisch umstellen.
    if [ "$(id -u)" -eq 0 ] && migration_noetig; then
        rechte_migrieren
    fi

    case "${1:-}" in
        status)   do_status ;;
        update)   do_update ;;
        restart)  do_restart ;;
        stop)     do_stop ;;
        start)    do_start ;;
        logs)     do_logs ;;
        diagnose) do_diagnose ;;
        backup)   do_backup || exit 1 ;;
        restore)  do_restore ;;
        uninstall) do_uninstall ;;
        "")
            if [ "$HAS_WT" = 1 ]; then
                show_menu
            else
                echo "Whiptail nicht verfügbar. Direkte Aufrufe:"
                echo "  eierverkauf status | update | logs | diagnose | backup | restore | uninstall"
            fi
            ;;
        *)
            echo "Unbekannter Befehl: $1"
            echo "Aufrufe: status | update | restart | stop | start | logs | diagnose | backup | restore | uninstall"
            exit 1
            ;;
    esac
}

# Nur bei direktem Aufruf ausführen, nicht beim Sourcen (install.sh, Tests).
if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    main "$@"
fi
