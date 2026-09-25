# shellcheck shell=bash
# Zugang zur Datenbank fuer backup.sh und restore.sh - ohne das Passwort in
# der Prozessliste (AUDIT.md #107).
#
# Bis 2026-09-25 stand es als `--password "$MONGO_PASSWORD"` auf der
# Kommandozeile von `docker exec` und `mongodump`. Beides sind Prozesse auf dem
# Wirt (Container-Prozesse auch), und `ps aux` zeigt ihre Argumente jedem
# Benutzer der Maschine - fuer die Dauer der Sicherung, jede Nacht.
#
# Der Weg jetzt, fuer beide Werkzeugarten:
#
#   * Auf dem Wirt steht das Passwort nur in der **Umgebung** des
#     `docker`-Aufrufs (`VAR=… docker exec -e VAR`). Die Umgebung eines
#     Prozesses liest nur sein Besitzer und root, nicht jeder.
#   * `mongodump`/`mongorestore` bekommen es im Container ueber `--config`,
#     eine Datei mit Rechten 600 aus `mktemp`, die nach dem Lauf wieder
#     verschwindet. Die Variable wird vorher aus der Umgebung genommen.
#   * `mongosh` kennt kein `--config`; dort baut ein kurzes Skript die
#     Verbindung aus `process.env` selbst. Auf der Kommandozeile steht nur der
#     Name der Variable.
#
# Wird eingebunden (`. mongo-zugang.sh`), nicht ausgefuehrt. Erwartet
# `MONGO_CONTAINER` und `MONGO_PASSWORD`.

# Konfiguration fuer `--config`: YAML, einfache Anfuehrungszeichen, ein
# Apostroph im Passwort wird verdoppelt. `printf` ist in bash eingebaut und
# erscheint nicht als eigener Prozess.
_mongo_konfiguration() {
    printf "password: '%s'\n" "${MONGO_PASSWORD//\'/\'\'}"
}

# mongo_werkzeug <programm> [argumente ...]
#   Ein Werkzeug der Database Tools als `admin`. stdin und stdout gehen durch
#   (Archive fliessen darueber).
mongo_werkzeug() {
    WAWI_MONGO_KONFIG="$(_mongo_konfiguration)" \
        docker exec -i -e WAWI_MONGO_KONFIG "$MONGO_CONTAINER" sh -c '
            datei="$(mktemp)" || exit 1
            trap '"'"'rm -f "$datei"'"'"' EXIT
            printf "%s\n" "$WAWI_MONGO_KONFIG" > "$datei"
            unset WAWI_MONGO_KONFIG
            # Nicht das letzte Kommando: sonst ersetzte `sh` sich u. U. per
            # exec durch das Werkzeug, und die Falle raeumte nie auf.
            "$@" --config "$datei" --username admin --authenticationDatabase admin
            ergebnis=$?
            rm -f "$datei"
            exit "$ergebnis"
        ' mongo_werkzeug "$@"
}

# mongo_js <javascript>
#   Fuehrt JavaScript in `mongosh` aus; die Verbindung steht als `zugang`
#   bereit (eine Datenbank, wie `db`). Ausgegeben wird der Wert des letzten
#   Ausdrucks.
#
#   `MONGO_JS_UMGEBUNG` nennt weitere Variablen, die das Skript ueber
#   `process.env` lesen soll (z. B. ein zweites Passwort, AUDIT.md #119) -
#   durchgereicht per `-e NAME`, also wieder nur ueber die Umgebung.
mongo_js() {
    local weitere=() name
    for name in ${MONGO_JS_UMGEBUNG:-}; do weitere+=(-e "$name"); done
    WAWI_MONGO_PW="$MONGO_PASSWORD" \
        docker exec -i -e WAWI_MONGO_PW "${weitere[@]}" "$MONGO_CONTAINER" mongosh --quiet --nodb --eval "
            const zugang = connect('mongodb://admin:' + encodeURIComponent(process.env.WAWI_MONGO_PW)
                                   + '@127.0.0.1:27017/admin?authSource=admin');
            $1"
}
