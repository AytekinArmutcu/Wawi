# Gast-Sites hinter dem Wawi-Caddy

Auf dem Server hält `wawi_caddy` die Ports 80 und 443. Ein zweites Tool mit
eigener Domain kann deshalb keinen eigenen Proxy davorstellen; es hängt sich
hier ein. Dieser Ordner ist der Ort dafür.

- `deploy/Caddyfile` liest am Ende `import /etc/caddy/sites/*.caddy`.
- `docker-compose.server.yml` bindet diesen Ordner schreibgeschützt nach
  `/etc/caddy/sites` ein.
- `*.caddy` hier drin ist per `.gitignore` ausgeschlossen. Die Dateien sind
  **serverlokal**, sie gehören zum Gast, nicht zur Wawi. Damit kollidieren sie
  bei keinem Update.

Ohne Datei hier ändert sich nichts. Caddy schreibt nur beim Start die Warnung
„No files matching import glob pattern“.

## Einen Gast einhängen

**1. Site-Datei anlegen**, etwa `deploy/sites/beispiel.caddy`:

```caddy
app.beispiel.de {
	encode zstd gzip
	reverse_proxy beispiel-app:3000
}
```

- **Nur eigene Domains.** Ein Site-Block für die Wawi-Domain kollidiert mit
  dem Wawi-Block, und Caddy startet nicht.
- **Kein globaler Optionsblock** (`{ … }` ohne Adresse). Den gibt es nur
  einmal, ganz oben im Caddyfile.
- **Ein Site-Block erbt nichts** vom Wawi-Block. Zugriffslog,
  Kopfzeilen und Upload-Grenzen setzt der Gast selbst, wenn er sie braucht.

**2. Den Dienst des Gastes ins Netz `wawi-proxy` bringen**, in der
Compose-Datei des Gastes:

```yaml
services:
  app:
    networks:
      proxy:
        aliases: [beispiel-app]   # der Name aus reverse_proxy oben

networks:
  proxy:
    external: true
    name: wawi-proxy
```

In diesem Netz steht von der Wawi nur Caddy. Der Gast erreicht darüber weder
Backend noch Datenbank. Die Admin-Schnittstelle von Caddy lauscht nur
innerhalb des Caddy-Containers.

Heißt das Netz auf einem Server anders (es gab es schon vorher, etwa von
Hand angelegt), steht sein Name als `PROXY_NETZ` in `deploy/server.env`.
Compose übernimmt ein vorhandenes Netz mit einer Warnung und lässt es bei
`down` stehen.

**3. Caddy die neue Datei lesen lassen**, ohne Neustart:

```bash
docker exec wawi_caddy caddy reload --config /etc/caddy/Caddyfile
```

`reload` prüft die Konfiguration vorher. Ist sie ungültig, läuft der alte
Stand weiter, und die Fehlermeldung steht in der Ausgabe. Ein `restart` würde
dagegen mit einer kaputten Datei die Wawi mit vom Netz nehmen.

Das Zertifikat für die neue Domain holt Caddy selbst. Dafür muss ihr DNS auf
diesen Server zeigen.

## Einen Gast entfernen

Datei löschen, dann wie oben `caddy reload`. Das Netz bleibt stehen. Es
gehört der Wawi und schadet ohne Gast nicht.
