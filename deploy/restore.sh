#!/usr/bin/env bash
#
# Der Weg zurueck (AUDIT.md #37).
#
# Eine Sicherung, die nie jemand eingespielt hat, ist eine Vermutung. Dieses
# Skript ist die andere Haelfte von `backup.sh` - und es ist so gebaut, dass
# man es **ueben** kann, ohne etwas zu riskieren:
#
#   ./deploy/restore.sh --datei <sicherung> --probe [--behalten]
#       Spielt die Datenbank unter einem anderen Namen ein
#       (`business_central_probe`) und ruehrt weder die echte Datenbank noch
#       die Uploads an. Das ist der Lauf fuer den ruhigen Dienstagvormittag.
#       Am Ende wird die Probe-Datenbank wieder entfernt (AUDIT.md #135);
#       `--behalten` laesst sie zum Nachsehen stehen.
#
#   ./deploy/restore.sh --datei <sicherung> --ernstfall
#       Spielt Datenbank **und** Uploads ueber den laufenden Bestand.
#       Fragt vorher nach und nennt, was ueberschrieben wird.
#
#   ./deploy/restore.sh --datei <sicherung> --anschauen
#       Entpackt nur das Manifest und listet den Inhalt. Aendert nichts.
#
#   ./deploy/restore.sh --datei <sicherung> --einstellungen <neuer-ordner>
#       Legt `server.env` und die Gast-Sites aus der Sicherung in einem neuen
#       Ordner ab. Der einzige Gang ohne `server.env` - fuer den leeren Server
#       (README-Server.md 10e). Ueberschreibt nichts.
#
# In jedem Gang werden die Pruefsummen aus dem Manifest verglichen.
#
# Ohne einen dieser vier Schalter tut das Skript nichts. Ein Wiederherstellen
# aus Versehen waere schlimmer als gar keines.

set -euo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UMGEBUNG="${BACKUP_ENV_FILE:-$WURZEL/deploy/server.env}"

DATEI=""
MODUS=""
BEHALTEN=0
NACH=""

meldung() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
abbruch() { meldung "FEHLER: $*" >&2; exit 1; }

while [ $# -gt 0 ]; do
    case "$1" in
        # Ein Wert, der selbst wie ein Schalter aussieht, ist keiner: bleibt
        # `$(ls …)` leer - etwa weil der Glob als normaler Benutzer nicht auf
        # das root-Verzeichnis kam -, schluckte `--datei` sonst still das
        # nachfolgende `--probe` und meldete "--probe gibt es nicht"
        # (2026-09-10). Der Grund lag zwei Schritte davor.
        --datei)
            case "${2:-}" in
                --*|"") abbruch "--datei braucht einen Dateinamen, bekommen: '${2:-<nichts>}'. Der Dateiname ist vermutlich leer geblieben - /var/backups/wawi gehoert root, ein Glob als normaler Benutzer trifft dort nichts." ;;
            esac
            DATEI="$2"; shift 2 ;;
        --probe|--ernstfall|--anschauen) MODUS="${1#--}"; shift ;;
        --einstellungen)
            case "${2:-}" in
                --*|"") abbruch "--einstellungen braucht einen neuen Ordner als Ziel" ;;
            esac
            MODUS="einstellungen"; NACH="$2"; shift 2 ;;
        --behalten) BEHALTEN=1; shift ;;
        *) abbruch "unbekannter Schalter: $1" ;;
    esac
done

[ -n "$DATEI" ] || abbruch "--datei <sicherung> fehlt"
[ -f "$DATEI" ] || abbruch "$DATEI gibt es nicht"
[ -n "$MODUS" ] || abbruch \
    "einer von --probe, --ernstfall, --anschauen oder --einstellungen muss dabeistehen"

# Wer die Einstellungen erst aus der Sicherung holt, hat noch keine.
[ -f "$UMGEBUNG" ] || [ "$MODUS" = "einstellungen" ] || abbruch "$UMGEBUNG fehlt"
[ "$MODUS" != "einstellungen" ] || [ ! -e "$NACH" ] || abbruch \
    "$NACH gibt es schon - bitte einen neuen Ordner nennen, hier wird nichts ueberschrieben"

# **Die Datei wird gelesen, nicht ausgefuehrt.** `deploy/server.env` ist eine
# Env-Datei fuer `docker compose --env-file` - einfache `KEY=VALUE`-Zeilen ohne
# Anfuehrungszeichen. Ein `. datei` haette daraus Shell-Code gemacht: ein Wert
# mit einem Leerzeichen (die Volume-Liste) waere als Befehl gelaufen, und ein
# Backtick in einem Passwort ebenso. In dieser Datei stehen Zugangsdaten - sie
# gehoert gelesen, nicht ausgefuehrt.
einstellung() {
    [ -f "$UMGEBUNG" ] || return 0
    sed -n "s/^$1=//p" "$UMGEBUNG" | tail -n 1
}

MONGO_PASSWORD="$(einstellung MONGO_PASSWORD)"
if [ "$MODUS" != "einstellungen" ]; then
    [ -n "$MONGO_PASSWORD" ] || abbruch "MONGO_PASSWORD fehlt in $UMGEBUNG"
fi
# Ohne `server.env` (leerer Server) darf der Pfad aus der Umgebung kommen;
# steht er in der Datei, gilt die Datei.
PASSPHRASE_AUS_DATEI="$(einstellung BACKUP_PASSPHRASE_FILE)"
BACKUP_PASSPHRASE_FILE="${PASSPHRASE_AUS_DATEI:-${BACKUP_PASSPHRASE_FILE:-}}"
BACKUP_PASSPHRASE_FILE="${BACKUP_PASSPHRASE_FILE:-/etc/wawi/backup.passphrase}"
MONGO_CONTAINER="$(einstellung MONGO_CONTAINER)"; MONGO_CONTAINER="${MONGO_CONTAINER:-wawi_mongodb}"
# Datenbankzugang ohne Passwort in der Prozessliste (AUDIT.md #107).
# shellcheck source=deploy/mongo-zugang.sh
. "$WURZEL/deploy/mongo-zugang.sh"
MONGO_DB="$(einstellung DB_NAME)"; MONGO_DB="${MONGO_DB:-business_central}"
PROBE_DB="$(einstellung RESTORE_PROBE_DB)"; PROBE_DB="${PROBE_DB:-${MONGO_DB}_probe}"
# Die Probe spielt mit `--drop` ein und raeumt danach ab - zeigte
# RESTORE_PROBE_DB auf die echte Datenbank, waere beides der Ernstfall ohne
# Rueckfrage.
[ "$PROBE_DB" != "$MONGO_DB" ] || abbruch \
    "RESTORE_PROBE_DB ist die echte Datenbank '$MONGO_DB' - bitte einen anderen Namen"
[ "$BEHALTEN" = 0 ] || [ "$MODUS" = "probe" ] || abbruch "--behalten gibt es nur mit --probe"
VOLUMES="$(einstellung BACKUP_VOLUMES | tr ',' ' ')"
VOLUMES="${VOLUMES:-wawi_incoming_invoices wawi_freight_docs}"

# **Auch das Zurueckspielen gehoert root** - und zwar in *allen* Gaengen:
# schon `--anschauen` muss die Sicherung entschluesseln, und die Passphrase
# darf nur root lesen. Anders als bei `backup.sh --probelauf` gibt es hier
# keinen Modus, der ohne auskommt.
if [ "$(id -u)" -ne 0 ]; then
    abbruch "bitte als root laufen lassen:  sudo $0 --datei $DATEI --$MODUS"
fi

[ -f "$BACKUP_PASSPHRASE_FILE" ] || abbruch \
    "Passphrase-Datei $BACKUP_PASSPHRASE_FILE fehlt - ohne sie gibt es kein Zurueck"
[ -r "$BACKUP_PASSPHRASE_FILE" ] || abbruch \
    "$BACKUP_PASSPHRASE_FILE ist nicht lesbar - als root laufen lassen"

ARBEIT="$(mktemp -d)"
trap 'rm -rf "$ARBEIT"' EXIT

meldung "entschluesseln ..."
gpg --batch --quiet --decrypt --passphrase-file "$BACKUP_PASSPHRASE_FILE" "$DATEI" \
    | tar xzf - -C "$ARBEIT" \
    || abbruch "die Sicherung liess sich nicht oeffnen (falsche Passphrase?)"

[ -f "$ARBEIT/MANIFEST.txt" ] || abbruch "kein Manifest im Archiv"

echo
echo "--- Manifest ------------------------------------------------------"
cat "$ARBEIT/MANIFEST.txt"
echo "-------------------------------------------------------------------"
echo

# ---------------------------------------------------------------------------
# Pruefsummen
# ---------------------------------------------------------------------------
# `backup.sh` schreibt sie seit jeher ins Manifest, verglichen hat sie bis
# 2026-11-24 niemand. Vor allem anderen: ein beschaedigter Teil soll auffallen,
# **bevor** etwas ueberschrieben ist.
( cd "$ARBEIT" && grep -E '^[0-9a-f]{64}  ' MANIFEST.txt > .summen || true )
if [ -s "$ARBEIT/.summen" ]; then
    ( cd "$ARBEIT" && sha256sum --quiet -c .summen ) \
        || abbruch "die Pruefsummen stimmen nicht - die Sicherung ist beschaedigt"
    # Ein Teil ohne Summe waere ungeprueft durchgerutscht.
    for teil in "$ARBEIT"/*.gz; do
        grep -qF "  ./$(basename "$teil")" "$ARBEIT/.summen" \
            || abbruch "$(basename "$teil") steht nicht im Manifest"
    done
    meldung "Pruefsummen stimmen ($(wc -l < "$ARBEIT/.summen" | tr -d ' ') Teile)."
else
    meldung "WARNUNG: das Manifest nennt keine Pruefsummen - ungeprueft."
fi

if [ "$MODUS" = "einstellungen" ]; then
    [ -f "$ARBEIT/einstellungen.tar.gz" ] || abbruch \
        "diese Sicherung enthaelt keine Einstellungen (vor 2026-11-24 erstellt)"
    (umask 077 && mkdir -p "$NACH" && tar xzf "$ARBEIT/einstellungen.tar.gz" -C "$NACH")
    chmod 700 "$NACH"
    chmod 600 "$NACH/server.env"
    meldung "Einstellungen liegen in $NACH - weiter mit README-Server.md 10e."
    exit 0
fi

if [ "$MODUS" = "anschauen" ]; then
    meldung "nur angesehen - es wurde nichts geaendert."
    exit 0
fi

# ---------------------------------------------------------------------------
# Probe: in eine eigene Datenbank, ohne die Uploads
# ---------------------------------------------------------------------------
if [ "$MODUS" = "probe" ]; then
    meldung "Probe: Datenbank wird als '$PROBE_DB' eingespielt."
    meldung "Die echte Datenbank '$MONGO_DB' und die Uploads bleiben unberuehrt."

    # Die Uploads werden nicht eingespielt, aber **gelesen** (seit 2026-11-24):
    # vorher sagte eine gelungene Probe ueber sie gar nichts aus.
    for volume in $VOLUMES; do
        [ -f "$ARBEIT/$volume.tar.gz" ] || abbruch "im Archiv fehlt $volume"
        LISTE="$(tar tzf "$ARBEIT/$volume.tar.gz")" || abbruch "$volume laesst sich nicht lesen"
        meldung "Uploads $volume: $(printf '%s\n' "$LISTE" | grep -vc '/$' || true) Datei(en), lesbar."
    done

    # Die Probe hinterlaesst nichts (AUDIT.md #135). Vorher blieb nach jeder
    # Uebung eine vollstaendige Kopie aller Echtdaten liegen, bis jemand sie
    # von Hand entfernte - eine zweite Datenbank, die niemand im Blick hat.
    # Die Falle greift auch, wenn das Einspielen mittendrin scheitert.
    probe_verwerfen() {
        [ "$BEHALTEN" = 1 ] && return 0
        if [ "$(mongo_js "zugang.getSiblingDB('$PROBE_DB').dropDatabase().ok" 2>/dev/null)" = 1 ]; then
            meldung "Probe-Datenbank '$PROBE_DB' wieder entfernt."
        else
            meldung "WARNUNG: '$PROBE_DB' liess sich nicht entfernen - bitte von Hand (README-Server.md 10c)." >&2
        fi
    }
    trap 'probe_verwerfen; rm -rf "$ARBEIT"' EXIT

    mongo_werkzeug mongorestore \
        --archive --gzip --drop \
        --nsFrom "$MONGO_DB.*" --nsTo "$PROBE_DB.*" \
        < "$ARBEIT/mongodb.archive.gz" \
        || abbruch "mongorestore ist gescheitert"

    ANZAHL="$(mongo_js "zugang.getSiblingDB('$PROBE_DB').getCollectionNames().length")"
    BELEGE="$(mongo_js "zugang.getSiblingDB('$PROBE_DB').invoices.countDocuments({})")"

    echo
    meldung "Probe gelungen: $ANZAHL Sammlungen, davon $BELEGE Rechnungen."
    if [ "$BEHALTEN" = 1 ]; then
        meldung "Behalten. Nachsehen:  docker exec -it $MONGO_CONTAINER mongosh -u admin --authenticationDatabase admin"
        meldung "Danach unbedingt aufraeumen: db.getSiblingDB('$PROBE_DB').dropDatabase()"
    fi
    exit 0
fi

# ---------------------------------------------------------------------------
# Ernstfall
# ---------------------------------------------------------------------------
echo "Es werden ueberschrieben:"
echo "  - Datenbank $MONGO_DB im Container $MONGO_CONTAINER"
for volume in $VOLUMES; do
    echo "  - Volume $volume (der heutige Inhalt wird geloescht)"
done
echo
printf 'Zum Fortfahren "JA, WIEDERHERSTELLEN" eingeben: '
read -r ANTWORT
[ "$ANTWORT" = "JA, WIEDERHERSTELLEN" ] || abbruch "abgebrochen."

# Die Anwendung wird angehalten: sie schriebe sonst waehrend der
# Wiederherstellung weiter und man haette am Ende zwei Staende vermischt.
meldung "Backend anhalten ..."
docker compose -f "$WURZEL/docker-compose.server.yml" --env-file "$UMGEBUNG" \
    stop backend >/dev/null 2>&1 || meldung "(Backend lief nicht)"

meldung "Datenbank einspielen ..."
mongo_werkzeug mongorestore \
    --archive --gzip --drop \
    < "$ARBEIT/mongodb.archive.gz" \
    || abbruch "mongorestore ist gescheitert - Backend bleibt aus"

for volume in $VOLUMES; do
    [ -f "$ARBEIT/$volume.tar.gz" ] || { meldung "$volume nicht im Archiv - uebersprungen"; continue; }
    meldung "Volume $volume einspielen ..."
    # Erst leeren, dann auspacken: sonst blieben Dateien stehen, die es im
    # Sicherungsstand nicht mehr gab. Das Archiv kommt ueber **stdin**
    # herein (Begruendung in `backup.sh`).
    docker run --rm -i -v "$volume":/ziel alpine:3.20 \
        sh -c 'rm -rf /ziel/* /ziel/.[!.]* 2>/dev/null; tar xzf - -C /ziel' \
        < "$ARBEIT/$volume.tar.gz" \
        || abbruch "Volume $volume liess sich nicht einspielen"
done

meldung "Backend starten ..."
docker compose -f "$WURZEL/docker-compose.server.yml" --env-file "$UMGEBUNG" \
    up -d backend >/dev/null

meldung "fertig. Bitte anmelden und stichprobenartig pruefen:"
meldung "  - eine Rechnung oeffnen (Belege)"
meldung "  - eine Eingangsrechnungs-Datei herunterladen (Uploads)"
