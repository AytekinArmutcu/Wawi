#!/usr/bin/env bash
#
# E-Mail, wenn die naechtliche Sicherung scheitert (seit 2026-11-24).
#
# Ein gescheiterter Lauf stand bis dahin nur im Journal - dort sieht niemand
# nach, solange nichts fehlt. `wawi-backup.service` ruft dieses Skript jetzt
# ueber `OnFailure=` auf. Das faengt auch, was `backup.sh` selbst nicht mehr
# melden koennte: Zeitueberschreitung, abgeschossener Prozess, Docker nicht da.
#
#   ./deploy/backup-meldung.sh           # so ruft es systemd auf
#   ./deploy/backup-meldung.sh --test    # Testmail, aendert nichts
#
# **Was es nicht kann:** steht der ganze Server, startet kein Lauf und es geht
# auch keine Mail raus. Dagegen hilft nur ein Waechter ausserhalb.
#
# Einrichtung: deploy/README-Server.md, Abschnitt 10a.

set -euo pipefail

WURZEL="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UMGEBUNG="${BACKUP_ENV_FILE:-$WURZEL/deploy/server.env}"

meldung() { printf '%s  %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
abbruch() { meldung "FEHLER: $*" >&2; exit 1; }

TEST=0
[ "${1:-}" = "--test" ] && TEST=1

[ -f "$UMGEBUNG" ] || abbruch "$UMGEBUNG fehlt"

# Gelesen, nicht ausgefuehrt - Begruendung in backup.sh.
einstellung() {
    sed -n "s/^$1=//p" "$UMGEBUNG" | tail -n 1
}

AN="$(einstellung BACKUP_MELDUNG_AN)"
# Ein eigener Schluessel fuer die Meldung: so bleibt der Mailversand der
# Anwendung abschaltbar (`RESEND_API_KEY` leer), ohne dass die Meldung mit
# verstummt. Ohne ihn gilt der der Anwendung.
SCHLUESSEL="$(einstellung BACKUP_RESEND_API_KEY)"
[ -n "$SCHLUESSEL" ] || SCHLUESSEL="$(einstellung RESEND_API_KEY)"
VON="$(einstellung BACKUP_MELDUNG_VON)"
[ -n "$VON" ] || VON="$(einstellung SENDER_EMAIL)"

[ -n "$AN" ] || abbruch "BACKUP_MELDUNG_AN ist leer - niemand wird benachrichtigt"
[ -n "$SCHLUESSEL" ] || abbruch "weder BACKUP_RESEND_API_KEY noch RESEND_API_KEY gesetzt - keine Mail moeglich"
[ -n "$VON" ] || abbruch "weder BACKUP_MELDUNG_VON noch SENDER_EMAIL gesetzt - keine Mail moeglich"
command -v curl >/dev/null || abbruch "curl ist nicht installiert"

# Text als JSON-Zeichenkette: Backslash und Anfuehrungszeichen maskiert,
# Steuerzeichen raus, Zeilenumbruch als \n. Ohne jq und ohne python.
json() {
    printf '%s' "$1" | tr -d '\000-\010\013\014\015\016-\037' \
        | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/\t/ /g' \
        | awk 'NR > 1 { printf "\\n" } { printf "%s", $0 }'
}

RECHNER="$(hostname)"
if [ "$TEST" = 1 ]; then
    BETREFF="Wawi-Sicherung: Testmail von $RECHNER"
    TEXT="Die Benachrichtigung funktioniert. An der Sicherung wurde nichts geaendert."
else
    BETREFF="Wawi-Sicherung FEHLGESCHLAGEN auf $RECHNER"
    PROTOKOLL="$(journalctl -u wawi-backup.service -n 25 --no-pager -o cat 2>/dev/null || true)"
    TEXT="Die naechtliche Sicherung ist gescheitert ($(date '+%Y-%m-%d %H:%M %Z')).

Letzte Zeilen des Protokolls:

${PROTOKOLL:-(nicht lesbar)}

Nachsehen auf dem Server:
  sudo journalctl -u wawi-backup.service -n 50
Von Hand wiederholen:
  sudo $WURZEL/deploy/backup.sh"
fi

RUMPF="{\"from\":\"$(json "$VON")\",\"to\":[\"$(json "$AN")\"],\"subject\":\"$(json "$BETREFF")\",\"text\":\"$(json "$TEXT")\"}"

# **Der Schluessel steht nicht auf der Kommandozeile** (dieselbe Regel wie
# beim Datenbankpasswort, AUDIT.md #107): `ps` zeigt Argumente jedem Benutzer.
# Er kommt ueber `--config` aus einer Datei, die nur dieser Prozess lesen kann.
ARBEIT="$(mktemp -d)"
trap 'rm -rf "$ARBEIT"' EXIT
printf 'header = "Authorization: Bearer %s"\n' "$SCHLUESSEL" > "$ARBEIT/kopf"
printf '%s' "$RUMPF" > "$ARBEIT/rumpf.json"

if ! STATUS="$(curl --silent --show-error --max-time 30 --retry 3 --retry-connrefused \
        --config "$ARBEIT/kopf" \
        --header 'Content-Type: application/json' \
        --data-binary @"$ARBEIT/rumpf.json" \
        --output "$ARBEIT/antwort" --write-out '%{http_code}' \
        https://api.resend.com/emails)"; then
    abbruch "die Meldung liess sich nicht verschicken (keine Verbindung)"
fi
case "$STATUS" in
    2??) meldung "Meldung verschickt." ;;
    *) abbruch "die Meldung liess sich nicht verschicken (HTTP $STATUS): $(head -c 300 "$ARBEIT/antwort" 2>/dev/null)" ;;
esac
