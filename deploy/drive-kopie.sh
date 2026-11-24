#!/usr/bin/env bash
#
# Kopie einer Sicherung nach Google Drive (seit 2026-11-24).
#
#   ./deploy/drive-kopie.sh <sicherung>
#
# `backup.sh` ruft es auf, wenn `BACKUP_DRIVE_URL` gesetzt ist. Die Gegenstelle
# ist `drive-empfang.gs` in Google Apps Script - sie nimmt nur an; loeschen
# oder lesen kann dieser Server dort nichts.
#
# Einrichtung: deploy/README-Server.md, Abschnitt 10f.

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

DATEI="${1:-}"
[ -n "$DATEI" ] && [ -f "$DATEI" ] || abbruch "Sicherung '$DATEI' gibt es nicht"
ADRESSE="$(einstellung BACKUP_DRIVE_URL)"
KENNWORT="$(einstellung BACKUP_DRIVE_KENNWORT)"
[ -n "$KENNWORT" ] || abbruch "BACKUP_DRIVE_KENNWORT fehlt in $UMGEBUNG"
case "$ADRESSE" in
    https://script.google.com/*/exec) ;;
    *) abbruch "BACKUP_DRIVE_URL muss mit https://script.google.com/ beginnen und auf /exec enden (README-Server.md 10f)" ;;
esac
case "$KENNWORT" in
    *[!A-Za-z0-9]*) abbruch "BACKUP_DRIVE_KENNWORT darf nur Buchstaben und Ziffern enthalten" ;;
esac
for werkzeug in curl base64 sha256sum; do
    command -v "$werkzeug" >/dev/null || abbruch "$werkzeug ist nicht installiert"
done

# Als Base64 im JSON waechst die Datei um ein Drittel; Google nimmt je Anfrage
# nicht beliebig viel an. Vor der Grenze warnen, nicht erst daran scheitern.
BYTES="$(wc -c < "$DATEI" | tr -d ' ')"
[ "$BYTES" -le $((30 * 1024 * 1024)) ] || abbruch \
    "die Sicherung ist mit $((BYTES / 1024 / 1024)) MB zu gross fuer diesen Weg - bitte auf BACKUP_REMOTE wechseln"
[ "$BYTES" -le $((20 * 1024 * 1024)) ] || meldung \
    "WARNUNG: die Sicherung hat $((BYTES / 1024 / 1024)) MB, ab 30 MB geht sie nicht mehr nach Drive - bald auf BACKUP_REMOTE wechseln."

SUMME="$(sha256sum < "$DATEI" | cut -c1-64)"
ARBEIT="$(mktemp -d)"
trap 'rm -rf "$ARBEIT"' EXIT

# Adresse und Kennwort stehen in Dateien, nicht auf der Kommandozeile: `ps`
# zeigt Argumente jedem Benutzer (AUDIT.md #107). `printf` ist eingebaut.
printf 'url = "%s"\n' "$ADRESSE" > "$ARBEIT/ziel"
{
    printf '{"kennwort":"%s","name":"%s","sha256":"%s","daten":"' \
        "$KENNWORT" "$(basename "$DATEI")" "$SUMME"
    base64 < "$DATEI" | tr -d '\r\n'
    printf '"}'
} > "$ARBEIT/rumpf.json"

# Google antwortet mit einer Weiterleitung auf das Ergebnis; `--location` holt
# es per GET ab (der POST ist da schon verarbeitet).
STATUS="$(curl --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --max-time 300 --retry 2 --retry-delay 20 \
    --config "$ARBEIT/ziel" --header 'Content-Type: application/json' \
    --data-binary @"$ARBEIT/rumpf.json" \
    --output "$ARBEIT/antwort" --write-out '%{http_code}')" \
    || abbruch "Google Drive ist nicht erreichbar"

# Erst die zurueckgemeldete Pruefsumme beweist, dass die Datei ganz ankam.
if grep -q '"ok":true' "$ARBEIT/antwort" 2>/dev/null \
        && grep -qF "\"sha256\":\"$SUMME\"" "$ARBEIT/antwort"; then
    meldung "Kopie in Google Drive abgelegt ($(sed -n 's/.*"anzahl":\([0-9]*\).*/\1/p' "$ARBEIT/antwort") dort)."
    exit 0
fi
GRUND="$(sed -n 's/.*"fehler":"\([^"]*\)".*/\1/p' "$ARBEIT/antwort" 2>/dev/null | head -c 200)"
if [ -z "$GRUND" ] && grep -qi -E 'accounts\.google|<html' "$ARBEIT/antwort" 2>/dev/null; then
    GRUND="Google verlangt eine Anmeldung - Zugriff der Bereitstellung steht nicht auf 'Jeder' (README-Server.md 10f)"
fi
abbruch "Kopie nach Google Drive fehlgeschlagen (HTTP $STATUS): ${GRUND:-unerwartete Antwort}"
