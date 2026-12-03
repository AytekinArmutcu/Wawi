#!/usr/bin/env bash
#
# Sicherung von Datenbank und Uploads (AUDIT.md #37).
#
# Bis 2026-09-09 war "Backup" ein von Hand getipptes `mongodump --gzip` ins
# Home-Verzeichnis: unverschluesselt, ohne Rotation, ohne Kopie ausserhalb des
# Servers - und **ohne die Uploads**. Die Eingangsrechnungen und die
# Frachtdokumente liegen in eigenen Volumes; ein Dump der Datenbank haette
# nach einem Ausfall Belege wiederhergestellt, deren Dateien fehlen.
#
# Dieses Skript macht daraus einen Vorgang:
#
#   1. Datenbank sichern (`mongodump`, Archiv direkt aus dem Container)
#   2. beide Upload-Volumes sichern, dazu die Einstellungen des Servers
#   3. alles mit einem Manifest zusammenpacken
#   4. verschluesseln (GnuPG, AES-256, symmetrisch)
#   5. **pruefen, dass sich das Ergebnis wieder oeffnen laesst**
#   6. ausserhalb des Servers ablegen
#   7. alte Sicherungen wegraeumen
#
# Schritt 5 ist kein Beiwerk. Eine Sicherung, die niemand geoeffnet hat, ist
# eine Vermutung. Sie wird deshalb bei **jedem** Lauf geprueft, nicht einmal
# im Jahr.
#
# Aufruf:
#   ./deploy/backup.sh              # normaler Lauf
#   ./deploy/backup.sh --probelauf  # zeigt, was passieren wuerde
#
# Einrichtung und der Weg zurueck: deploy/README-Server.md, Abschnitt 10.

set -euo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UMGEBUNG="${BACKUP_ENV_FILE:-$WURZEL/deploy/server.env}"
PROBELAUF=0
[ "${1:-}" = "--probelauf" ] && PROBELAUF=1

meldung() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
abbruch() { meldung "FEHLER: $*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# Einstellungen
# ---------------------------------------------------------------------------
[ -f "$UMGEBUNG" ] || abbruch "$UMGEBUNG fehlt - siehe deploy/server.env.example"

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
BACKUP_DIR="$(einstellung BACKUP_DIR)"; BACKUP_DIR="${BACKUP_DIR:-/var/backups/wawi}"
BACKUP_KEEP_DAYS="$(einstellung BACKUP_KEEP_DAYS)"; BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-30}"
BACKUP_PASSPHRASE_FILE="$(einstellung BACKUP_PASSPHRASE_FILE)"
BACKUP_PASSPHRASE_FILE="${BACKUP_PASSPHRASE_FILE:-/etc/wawi/backup.passphrase}"
BACKUP_REMOTE="$(einstellung BACKUP_REMOTE)"
BACKUP_DRIVE_URL="$(einstellung BACKUP_DRIVE_URL)"
MONGO_CONTAINER="$(einstellung MONGO_CONTAINER)"; MONGO_CONTAINER="${MONGO_CONTAINER:-wawi_mongodb}"
# Datenbankzugang ohne Passwort in der Prozessliste (AUDIT.md #107).
# shellcheck source=deploy/mongo-zugang.sh
. "$WURZEL/deploy/mongo-zugang.sh"
MONGO_DB="$(einstellung DB_NAME)"; MONGO_DB="${MONGO_DB:-business_central}"
# Kommagetrennt wie `CORS_ORIGINS` - eine Env-Datei kennt keine Listen, und ein
# Leerzeichen im Wert bricht jeden Leser, der sie doch ausfuehrt.
VOLUMES="$(einstellung BACKUP_VOLUMES | tr ',' ' ')"
VOLUMES="${VOLUMES:-wawi_incoming_invoices wawi_freight_docs}"

# **Die Passphrase steht nicht in server.env.** Dort steht auch das
# Datenbankpasswort; ein Angreifer mit dieser Datei haette sonst Sicherung und
# Schluessel in einem Griff. Sie liegt in einer eigenen Datei, die nur root
# lesen darf - und ohne die es kein Zurueck gibt: **Kopie an einem zweiten
# Ort aufbewahren**, sonst ist jede Sicherung wertloses Rauschen.
[ -f "$BACKUP_PASSPHRASE_FILE" ] || abbruch \
    "Passphrase-Datei $BACKUP_PASSPHRASE_FILE fehlt (siehe README-Server.md 10a)"
RECHTE="$(stat -c '%a' "$BACKUP_PASSPHRASE_FILE")"
case "$RECHTE" in
    600|400) ;;
    *) abbruch "$BACKUP_PASSPHRASE_FILE hat Rechte $RECHTE - erwartet 600 oder 400" ;;
esac
[ -s "$BACKUP_PASSPHRASE_FILE" ] || abbruch "$BACKUP_PASSPHRASE_FILE ist leer"

for werkzeug in docker gpg tar; do
    command -v "$werkzeug" >/dev/null || abbruch "$werkzeug ist nicht installiert"
done

STEMPEL="$(date +%Y-%m-%d-%H%M)"
ZIEL="$BACKUP_DIR/wawi-$STEMPEL.tar.gz.gpg"

if [ "$PROBELAUF" = 1 ]; then
    meldung "Probelauf - es wird nichts geschrieben."
    meldung "  Datenbank : $MONGO_DB aus $MONGO_CONTAINER"
    meldung "  Volumes   : $VOLUMES"
    meldung "  Ziel      : $ZIEL"
    if [ -z "$BACKUP_REMOTE$BACKUP_DRIVE_URL" ]; then
        meldung "  Auswaerts : <keins - die Sicherung bleibt auf diesem Server>"
    else
        meldung "  Auswaerts : $BACKUP_REMOTE ${BACKUP_DRIVE_URL:+Google Drive}"
    fi
    meldung "  Aufbewahrung: $BACKUP_KEEP_DAYS Tage"
    exit 0
fi

# **Ab hier gehoert der Lauf root.** Die Passphrase darf nur root lesen,
# `BACKUP_DIR` liegt unter `/var/backups`, und der Docker-Socket gehoert root.
# Der systemd-Dienst laeuft deshalb mit `User=root`; von Hand braucht es
# `sudo`. Der **Probelauf** oben kommt bewusst ohne aus: er schreibt nichts,
# und wer nur sehen will, was passieren wuerde, soll dafuer nicht root sein
# muessen.
#
# Ohne diese Pruefung starb der Lauf mit einem nackten "mkdir: cannot create
# directory ... Permission denied" - der Grund stand nirgends. Am 2026-09-10
# beim ersten Einrichten genau so passiert.
if [ "$(id -u)" -ne 0 ]; then
    abbruch "bitte als root laufen lassen:  sudo $0"
fi
[ -r "$BACKUP_PASSPHRASE_FILE" ] || abbruch \
    "$BACKUP_PASSPHRASE_FILE ist nicht lesbar - als root laufen lassen: sudo $0"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"

ARBEIT="$(mktemp -d)"
trap 'rm -rf "$ARBEIT"' EXIT

# ---------------------------------------------------------------------------
# 1. Datenbank
# ---------------------------------------------------------------------------
meldung "Datenbank $MONGO_DB sichern ..."
# Das Passwort geht nicht als Argument mit (AUDIT.md #107, `mongo-zugang.sh`).
mongo_werkzeug mongodump --db "$MONGO_DB" \
    --archive --gzip --quiet > "$ARBEIT/mongodb.archive.gz"
[ -s "$ARBEIT/mongodb.archive.gz" ] || abbruch "mongodump hat nichts geliefert"

# ---------------------------------------------------------------------------
# 2. Uploads
# ---------------------------------------------------------------------------
# Die Volumes werden **nicht** ueber den Host-Pfad gelesen: unter
# `/var/lib/docker/volumes/...` haengt das an Dockers Innerem und braucht root.
# Ein Wegwerf-Container sieht sie so, wie die Anwendung sie sieht.
#
# Das Ergebnis kommt ueber **stdout**, nicht ueber ein zweites Bind-Mount:
# `-v "$ARBEIT":/ziel` waere ein Pfad, den der Docker-Daemon sehen muss.
# Auf dem Server trifft das zu - aber es macht den Ablauf unpruefbar,
# sobald man ihn woanders nachstellt, und genau daran ist die erste
# Fassung in der Generalprobe gescheitert. Als Pipe funktioniert es
# ueberall gleich, und ein Mount weniger ist ohnehin richtig.
for volume in $VOLUMES; do
    if ! docker volume inspect "$volume" >/dev/null 2>&1; then
        abbruch "Volume $volume gibt es nicht - Namen in BACKUP_VOLUMES pruefen"
    fi
    meldung "Volume $volume sichern ..."
    docker run --rm -v "$volume":/quelle:ro alpine:3.20 \
        tar czf - -C /quelle . > "$ARBEIT/$volume.tar.gz" \
        || abbruch "Volume $volume liess sich nicht sichern"
    [ -s "$ARBEIT/$volume.tar.gz" ] || abbruch "Volume $volume ergab ein leeres Archiv"
done

# ---------------------------------------------------------------------------
# 2b. Einstellungen
# ---------------------------------------------------------------------------
# Ohne sie kommt auf einem neuen Server nichts hoch: `server.env` traegt
# Passwoerter und JWT-Secret, `deploy/sites` die Gast-Sites. Beide sind
# gitignored und lagen bis 2026-11-24 in keiner Sicherung.
#
# Die Passphrase ist **nicht** dabei - sie liegt ausserhalb dieses Ordners und
# bleibt dort. Wer Sicherung und Passphrase hat, hat damit auch diese
# Zugangsdaten; die zwei gehoeren deshalb an getrennte Orte.
meldung "Einstellungen sichern ..."
mkdir -p "$ARBEIT/einstellungen/sites"
cp "$UMGEBUNG" "$ARBEIT/einstellungen/server.env"
find "$WURZEL/deploy/sites" -maxdepth 1 -name '*.caddy' \
    -exec cp {} "$ARBEIT/einstellungen/sites/" \; 2>/dev/null || true
tar czf "$ARBEIT/einstellungen.tar.gz" -C "$ARBEIT/einstellungen" .
rm -rf "$ARBEIT/einstellungen"

# ---------------------------------------------------------------------------
# 3. Manifest
# ---------------------------------------------------------------------------
# Wer in zwei Jahren eine Sicherung einspielt, muss wissen, *wohin* sie
# gehoert: welcher Stand, welche Volumes, welche Groessen.
#
# `safe.directory`: der Lauf gehoert root, der Klon nicht - Git verweigert
# dann die Auskunft ("dubious ownership"), und im Manifest stand bis
# 2026-11-24 `git_commit=unbekannt`.
stand() { git -c safe.directory="$WURZEL" -C "$WURZEL" rev-parse "$@" 2>/dev/null || echo unbekannt; }
{
    echo "erstellt_am=$(date --iso-8601=seconds)"
    echo "host=$(hostname)"
    echo "datenbank=$MONGO_DB"
    echo "volumes=$VOLUMES"
    echo "git_commit=$(stand --short HEAD)"
    echo "git_branch=$(stand --abbrev-ref HEAD)"
    echo "---"
    (cd "$ARBEIT" && sha256sum ./*.gz)
} > "$ARBEIT/MANIFEST.txt"

# ---------------------------------------------------------------------------
# 4. Packen und verschluesseln
# ---------------------------------------------------------------------------
meldung "verschluesseln ..."
tar czf - -C "$ARBEIT" . \
    | gpg --batch --yes --symmetric --cipher-algo AES256 \
          --passphrase-file "$BACKUP_PASSPHRASE_FILE" \
          --output "$ZIEL"
chmod 600 "$ZIEL"

# ---------------------------------------------------------------------------
# 5. Nachsehen, ob sie sich oeffnen laesst
# ---------------------------------------------------------------------------
# Ohne diesen Schritt faellt eine kaputte Passphrase, ein volles Dateisystem
# oder ein abgebrochenes `gpg` erst am Tag des Ausfalls auf.
meldung "Sicherung gegenlesen ..."
INHALT="$(gpg --batch --quiet --decrypt \
              --passphrase-file "$BACKUP_PASSPHRASE_FILE" "$ZIEL" \
          | tar tzf - )" || abbruch "die Sicherung laesst sich nicht wieder oeffnen"
echo "$INHALT" | grep -q "MANIFEST.txt" || abbruch "im Archiv fehlt das Manifest"
echo "$INHALT" | grep -q "mongodb.archive.gz" || abbruch "im Archiv fehlt die Datenbank"
echo "$INHALT" | grep -q "einstellungen.tar.gz" || abbruch "im Archiv fehlen die Einstellungen"
for volume in $VOLUMES; do
    echo "$INHALT" | grep -q "$volume.tar.gz" || abbruch "im Archiv fehlt $volume"
done

GROESSE="$(du -h "$ZIEL" | cut -f1)"
meldung "fertig: $ZIEL ($GROESSE)"

# ---------------------------------------------------------------------------
# 6. Auswaerts
# ---------------------------------------------------------------------------
# Eine Sicherung, die neben dem Original liegt, ueberlebt genau die Ausfaelle,
# die das Original auch ueberlebt haette.
#
# Zwei Wege, einzeln oder zusammen. Scheitert der eine, wird der andere
# trotzdem versucht; der Lauf gilt danach als gescheitert und meldet sich.
KOPIE_FEHLT=""
if [ -n "$BACKUP_REMOTE" ]; then
    meldung "Kopie nach $BACKUP_REMOTE ..."
    KOPIE_OK=1
    if command -v rsync >/dev/null; then
        rsync -a --chmod=F600 "$ZIEL" "$BACKUP_REMOTE/" \
            || KOPIE_OK=0
    else
        scp -q "$ZIEL" "$BACKUP_REMOTE/" \
            || KOPIE_OK=0
    fi
    if [ "$KOPIE_OK" = 1 ]; then meldung "Kopie abgelegt."; else KOPIE_FEHLT="$BACKUP_REMOTE"; fi
fi
if [ -n "$BACKUP_DRIVE_URL" ]; then
    meldung "Kopie nach Google Drive ..."
    "$WURZEL/deploy/drive-kopie.sh" "$ZIEL" || KOPIE_FEHLT="$KOPIE_FEHLT Google Drive"
fi
[ -z "$KOPIE_FEHLT" ] || abbruch "Kopie ausser Haus fehlgeschlagen: $KOPIE_FEHLT"
if [ -z "$BACKUP_REMOTE$BACKUP_DRIVE_URL" ]; then
    meldung "WARNUNG: kein Ziel ausser Haus gesetzt - die Sicherung liegt nur"
    meldung "         auf diesem Server. Ein Ausfall der Maschine nimmt sie mit."
fi

# ---------------------------------------------------------------------------
# 7. Aufraeumen
# ---------------------------------------------------------------------------
# **Erst nachdem die neue Sicherung geprueft und kopiert ist.** Andersherum
# raeumte ein Lauf die alten weg und scheiterte danach an der neuen.
ALT="$(find "$BACKUP_DIR" -maxdepth 1 -name 'wawi-*.tar.gz.gpg' \
        -mtime +"$BACKUP_KEEP_DAYS" -print)"
if [ -n "$ALT" ]; then
    echo "$ALT" | while read -r datei; do
        meldung "aelter als $BACKUP_KEEP_DAYS Tage, entfernt: $(basename "$datei")"
        rm -f "$datei"
    done
fi

ANZAHL="$(find "$BACKUP_DIR" -maxdepth 1 -name 'wawi-*.tar.gz.gpg' | wc -l)"
meldung "$ANZAHL Sicherungen in $BACKUP_DIR"
