#!/usr/bin/env bash
#
# Der Weg zurueck (AUDIT.md #37).
#
# Eine Sicherung, die nie jemand eingespielt hat, ist eine Vermutung. Dieses
# Skript ist die andere Haelfte von `backup.sh` - und es ist so gebaut, dass
# man es **ueben** kann, ohne etwas zu riskieren:
#
#   ./deploy/restore.sh --datei <sicherung> --probe
#       Spielt die Datenbank unter einem anderen Namen ein
#       (`business_central_probe`) und ruehrt weder die echte Datenbank noch
#       die Uploads an. Das ist der Lauf fuer den ruhigen Dienstagvormittag.
#
#   ./deploy/restore.sh --datei <sicherung> --ernstfall
#       Spielt Datenbank **und** Uploads ueber den laufenden Bestand.
#       Fragt vorher nach und nennt, was ueberschrieben wird.
#
#   ./deploy/restore.sh --datei <sicherung> --anschauen
#       Entpackt nur das Manifest und listet den Inhalt. Aendert nichts.
#
# Ohne einen dieser drei Schalter tut das Skript nichts. Ein Wiederherstellen
# aus Versehen waere schlimmer als gar keines.

set -euo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UMGEBUNG="${BACKUP_ENV_FILE:-$WURZEL/deploy/server.env}"

DATEI=""
MODUS=""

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
        *) abbruch "unbekannter Schalter: $1" ;;
    esac
done

[ -n "$DATEI" ] || abbruch "--datei <sicherung> fehlt"
[ -f "$DATEI" ] || abbruch "$DATEI gibt es nicht"
[ -n "$MODUS" ] || abbruch \
    "einer von --probe, --ernstfall oder --anschauen muss dabeistehen"

[ -f "$UMGEBUNG" ] || abbruch "$UMGEBUNG fehlt"

# **Die Datei wird gelesen, nicht ausgefuehrt.** `deploy/server.env` ist eine
# Env-Datei fuer `docker compose --env-file` - einfache `KEY=VALUE`-Zeilen ohne
# Anfuehrungszeichen. Ein `. datei` haette daraus Shell-Code gemacht: ein Wert
# mit einem Leerzeichen (die Volume-Liste) waere als Befehl gelaufen, und ein
# Backtick in einem Passwort ebenso. In dieser Datei stehen Zugangsdaten - sie
# gehoert gelesen, nicht ausgefuehrt.
einstellung() {
    sed -n "s/^$1=//p" "$UMGEBUNG" | tail -n 1
}

MONGO_PASSWORD="$(einstellung MONGO_PASSWORD)"
[ -n "$MONGO_PASSWORD" ] || abbruch "MONGO_PASSWORD fehlt in $UMGEBUNG"
BACKUP_PASSPHRASE_FILE="$(einstellung BACKUP_PASSPHRASE_FILE)"
BACKUP_PASSPHRASE_FILE="${BACKUP_PASSPHRASE_FILE:-/etc/wawi/backup.passphrase}"
MONGO_CONTAINER="$(einstellung MONGO_CONTAINER)"; MONGO_CONTAINER="${MONGO_CONTAINER:-wawi_mongodb}"
MONGO_DB="$(einstellung DB_NAME)"; MONGO_DB="${MONGO_DB:-business_central}"
PROBE_DB="$(einstellung RESTORE_PROBE_DB)"; PROBE_DB="${PROBE_DB:-${MONGO_DB}_probe}"
VOLUMES="$(einstellung BACKUP_VOLUMES | tr ',' ' ')"
VOLUMES="${VOLUMES:-wawi_incoming_invoices wawi_freight_docs}"

# **Auch das Zurueckspielen gehoert root** - und zwar in *allen* drei Gaengen:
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

    docker exec -i "$MONGO_CONTAINER" mongorestore \
        --username admin --password "$MONGO_PASSWORD" \
        --authenticationDatabase admin \
        --archive --gzip --drop \
        --nsFrom "$MONGO_DB.*" --nsTo "$PROBE_DB.*" \
        < "$ARBEIT/mongodb.archive.gz" \
        || abbruch "mongorestore ist gescheitert"

    ANZAHL="$(docker exec -i "$MONGO_CONTAINER" mongosh --quiet \
        --username admin --password "$MONGO_PASSWORD" \
        --authenticationDatabase admin \
        --eval "db.getSiblingDB('$PROBE_DB').getCollectionNames().length")"
    BELEGE="$(docker exec -i "$MONGO_CONTAINER" mongosh --quiet \
        --username admin --password "$MONGO_PASSWORD" \
        --authenticationDatabase admin \
        --eval "db.getSiblingDB('$PROBE_DB').invoices.countDocuments({})")"

    echo
    meldung "Probe gelungen: $ANZAHL Sammlungen, davon $BELEGE Rechnungen."
    meldung "Nachsehen:  docker exec -it $MONGO_CONTAINER mongosh -u admin --authenticationDatabase admin"
    meldung "Aufraeumen: db.getSiblingDB('$PROBE_DB').dropDatabase()"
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
docker exec -i "$MONGO_CONTAINER" mongorestore \
    --username admin --password "$MONGO_PASSWORD" \
    --authenticationDatabase admin \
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
