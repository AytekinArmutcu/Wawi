#!/usr/bin/env bash
#
# Der Datenbanknutzer der Anwendung (AUDIT.md #119).
#
# Bis 2026-09-25 verband sich das Backend als Mongo-**Administrator**. Wer im
# Backend Code ausfuehren konnte, hatte damit alle Rechte auf dem ganzen
# Datenbankserver: Nutzer anlegen, fremde Datenbanken lesen, den Server
# herunterfahren. Die Anwendung braucht davon nichts - sie liest und schreibt
# eine einzige Datenbank.
#
# Dieses Skript legt den Nutzer `wawi_app` mit genau diesem Recht an
# (`readWrite` auf `DB_NAME`). Laeuft es erneut, setzt es Passwort und Rolle
# neu - so wird auch ein Passwortwechsel gemacht. Sicherung und
# Wiederherstellung (`backup.sh`, `restore.sh`) bleiben beim Administrator.
#
# Aufruf, auf dem Server im Repo-Verzeichnis:
#
#   docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d mongodb
#   ./deploy/mongo-app-nutzer.sh
#   docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
#
# Beide Passwoerter gehen nur ueber die Umgebung an `docker exec` und `mongosh`,
# nie als Argument (AUDIT.md #107, `mongo-zugang.sh`).

set -euo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UMGEBUNG="${BACKUP_ENV_FILE:-$WURZEL/deploy/server.env}"

meldung() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
abbruch() { meldung "FEHLER: $*" >&2; exit 1; }

[ -f "$UMGEBUNG" ] || abbruch "$UMGEBUNG fehlt"

# Gelesen, nicht ausgefuehrt - Begruendung in backup.sh.
einstellung() {
    sed -n "s/^$1=//p" "$UMGEBUNG" | tail -n 1
}

MONGO_PASSWORD="$(einstellung MONGO_PASSWORD)"
[ -n "$MONGO_PASSWORD" ] || abbruch "MONGO_PASSWORD fehlt in $UMGEBUNG"
MONGO_APP_PASSWORD="$(einstellung MONGO_APP_PASSWORD)"
[ -n "$MONGO_APP_PASSWORD" ] || abbruch \
    "MONGO_APP_PASSWORD fehlt in $UMGEBUNG - erzeugen mit: openssl rand -hex 32"
# Das Passwort steht in der Verbindungs-URL des Backends. Zeichen wie @ : / ?
# zerschoessen sie; die Vorgabe `openssl rand -hex 32` kommt ohne aus.
case "$MONGO_APP_PASSWORD" in
    *[!A-Za-z0-9_-]*) abbruch "MONGO_APP_PASSWORD darf nur Buchstaben, Ziffern, - und _ enthalten (openssl rand -hex 32)" ;;
esac
[ "${#MONGO_APP_PASSWORD}" -ge 24 ] || abbruch "MONGO_APP_PASSWORD ist kuerzer als 24 Zeichen"
[ "$MONGO_APP_PASSWORD" != "$MONGO_PASSWORD" ] || abbruch \
    "MONGO_APP_PASSWORD darf nicht das Administrator-Passwort sein"

MONGO_CONTAINER="$(einstellung MONGO_CONTAINER)"; MONGO_CONTAINER="${MONGO_CONTAINER:-wawi_mongodb}"
MONGO_DB="$(einstellung DB_NAME)"; MONGO_DB="${MONGO_DB:-business_central}"
case "$MONGO_DB" in
    *[!A-Za-z0-9_-]*) abbruch "DB_NAME '$MONGO_DB' enthaelt unerwartete Zeichen" ;;
esac

# shellcheck source=deploy/mongo-zugang.sh
. "$WURZEL/deploy/mongo-zugang.sh"

meldung "Nutzer wawi_app fuer '$MONGO_DB' einrichten ..."
export WAWI_APP_PW="$MONGO_APP_PASSWORD"
ERGEBNIS="$(MONGO_JS_UMGEBUNG="WAWI_APP_PW" mongo_js "
    const admin = zugang.getSiblingDB('admin');
    const rollen = [{ role: 'readWrite', db: '$MONGO_DB' }];
    if (admin.getUser('wawi_app')) {
        admin.updateUser('wawi_app', { pwd: process.env.WAWI_APP_PW, roles: rollen });
        'aktualisiert';
    } else {
        admin.createUser({ user: 'wawi_app', pwd: process.env.WAWI_APP_PW, roles: rollen });
        'angelegt';
    }")" || abbruch "Nutzer liess sich nicht einrichten - laeuft der Container $MONGO_CONTAINER?"
unset WAWI_APP_PW

case "$ERGEBNIS" in
    *angelegt*|*aktualisiert*) meldung "wawi_app ${ERGEBNIS##*$'\n'}: readWrite auf '$MONGO_DB', sonst nichts." ;;
    *) abbruch "unerwartete Antwort: $ERGEBNIS" ;;
esac
meldung "Jetzt das Backend neu starten, damit es sich als wawi_app anmeldet."
