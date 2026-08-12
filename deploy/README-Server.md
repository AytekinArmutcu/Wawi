# Zwischenstand auf einem Linux-Server zeigen

Schritt-für-Schritt-Anleitung, um den aktuellen Stand für eine Kundenpräsentation
online zu stellen — und danach lokal normal weiterzuentwickeln.

Alles, was hier steht, benutzt nur `docker-compose.server.yml`, `Caddyfile` und
`server.env`. Das lokale Setup (`docker-compose.yml`) bleibt unangetastet.

---

## 0. Voraussetzungen

| | |
|---|---|
| Server | 2 vCPU, **4 GB RAM**, 20 GB Platte, Ubuntu 22.04/24.04 |
| Zugang | SSH als Benutzer mit `sudo` |
| Domain | optional, aber empfohlen — ohne Domain gibt es kein HTTPS |

> **4 GB RAM sind kein Richtwert, sondern nötig.** Der React-Build
> (`yarn build`) läuft im Container und kippt auf 1-GB-Instanzen mit
> „JavaScript heap out of memory". Auf einem kleinen Server hilft eine
> Swap-Datei (Schritt 1c).

---

## 1. Server vorbereiten

### 1a. Docker installieren

```bash
ssh benutzer@dein-server
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker $USER
exit          # neu einloggen, damit die Gruppe greift
```

Nach dem erneuten Login prüfen:

```bash
docker compose version
```

### 1b. Firewall

```bash
sudo ufw allow OpenSSH
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable
```

Mehr Ports braucht es nicht: MongoDB und das Backend veröffentlichen im
Server-Compose **keine** Ports nach außen, sie sind nur im Docker-Netz
erreichbar.

### 1c. Swap (nur bei weniger als 4 GB RAM)

```bash
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

---

## 2. Domain zeigen lassen (falls vorhanden)

Beim Domain-Anbieter einen **A-Record** anlegen:

```
wawi.deine-domain.de.   A   <IP des Servers>
```

Prüfen (kann bis zu ~30 Minuten dauern):

```bash
dig +short wawi.deine-domain.de
```

Erst weitermachen, wenn hier die Server-IP steht — sonst scheitert die
Zertifikatsausstellung in Schritt 5.

*Keine Domain?* Dann in Schritt 4 `SITE_ADDRESS=:80` eintragen und die Demo
über `http://<IP>` zeigen. Funktioniert, ist aber unverschlüsselt: das
Login-Passwort geht im Klartext über die Leitung. Für eine einmalige
Präsentation vertretbar, für dauerhaften Kundenzugang nicht.

---

## 3. Code auf den Server holen

Das Repo ist privat, also braucht der Server einen Zugang. Am einfachsten ist
ein **Deploy Key** (nur Lesezugriff auf genau dieses eine Repo):

```bash
ssh-keygen -t ed25519 -C "wawi-demo-server" -f ~/.ssh/id_ed25519 -N ""
cat ~/.ssh/id_ed25519.pub
```

Den ausgegebenen Schlüssel auf GitHub eintragen:
`github.com/AytekinArmutcu/Wawi` → **Settings → Deploy keys → Add deploy key**,
Häkchen „Allow write access" **nicht** setzen.

Dann klonen:

```bash
git clone git@github.com:AytekinArmutcu/Wawi.git ~/wawi
cd ~/wawi
```

> Vorher lokal `git push` nicht vergessen — der Server holt sich, was auf
> GitHub liegt, nicht was auf deinem Rechner liegt.

---

## 4. Konfiguration anlegen

```bash
cd ~/wawi
cp deploy/server.env.example deploy/server.env
nano deploy/server.env
```

Auszufüllen:

```ini
SITE_ADDRESS=wawi.deine-domain.de      # oder  :80  ohne Domain
MONGO_PASSWORD=<openssl rand -base64 24>
JWT_SECRET=<openssl rand -hex 32>
```

Die beiden Werte erzeugst du in einem zweiten Terminal:

```bash
openssl rand -base64 24     # -> MONGO_PASSWORD
openssl rand -hex 32        # -> JWT_SECRET
```

`RESEND_API_KEY` **leer lassen**. Resend verschickt echt: mit gesetztem Key
geht ein versehentlicher Klick auf „Angebot senden" an die echte
Kundenadresse aus dem Datensatz. Ohne Key meldet die App sauber
„RESEND_API_KEY not configured" und schickt nichts.

Datei absichern:

```bash
chmod 600 deploy/server.env
```

---

## 5. Starten

```bash
cd ~/wawi
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

Der erste Durchlauf dauert **10–20 Minuten** (React-Build und die
WeasyPrint-Systempakete). Danach:

```bash
docker compose -f docker-compose.server.yml --env-file deploy/server.env ps
```

Alle vier Dienste (`mongodb`, `backend`, `frontend`, `caddy`) sollen `running`
sein, die ersten drei zusätzlich `healthy`. Das `healthy` beim Backend *ist*
der Health-Check — nach außen ist `/health` nicht erreichbar, weil Caddy nur
`/api/*` ans Backend gibt.

Erreichbarkeit von außen prüfen:

```bash
curl -sI https://wawi.deine-domain.de | head -1        # -> HTTP/2 200
curl -s  https://wawi.deine-domain.de/api/auth/login -X POST   # -> 422, also Backend antwortet
```

Dann im Browser `https://wawi.deine-domain.de` aufrufen.

---

## 6. Ersten Admin anlegen

Die Datenbank ist leer, also gibt es noch keinen Login:

```bash
curl -X POST https://wawi.deine-domain.de/api/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@deinefirma.de","password":"EinSicheresPasswort123!","first_name":"Aytekin","last_name":"Armutcu","role":"admin"}'
```

Danach einloggen und unter **Einstellungen → Unternehmen** die Firmendaten
eintragen — ohne die sehen alle PDFs leer aus, was in einer Präsentation
sofort auffällt.

---

## 7. Daten für die Demo

**Variante A — sauber leer anfangen** (empfohlen): Nichts weiter tun, im
Termin ein paar Datensätze live anlegen. Zeigt den Workflow und enthält
garantiert keine echten Geschäftsdaten.

**Variante B — lokalen Stand mitnehmen.** Deine lokale Datenbank enthält
echte Daten; überleg vorher, ob die auf einen erreichbaren Server und vor
fremde Augen gehören.

Lokal exportieren (Windows, PowerShell, lokale Wawi-Container laufen):

```powershell
docker exec business_central_mongodb mongodump `
  --username admin --password business_central_2024 --authenticationDatabase admin `
  --db business_central --archive=/tmp/wawi.archive --gzip
docker cp business_central_mongodb:/tmp/wawi.archive .\wawi.archive
scp .\wawi.archive benutzer@dein-server:~/wawi.archive
```

Auf dem Server einspielen:

```bash
docker cp ~/wawi.archive wawi_mongodb:/tmp/wawi.archive
docker exec wawi_mongodb mongorestore \
  --username admin --password "$(grep '^MONGO_PASSWORD=' ~/wawi/deploy/server.env | cut -d= -f2-)" \
  --authenticationDatabase admin --archive=/tmp/wawi.archive --gzip --drop
docker compose -f ~/wawi/docker-compose.server.yml --env-file ~/wawi/deploy/server.env restart backend
```

`--drop` überschreibt die Server-Datenbank vollständig. Auf dem frisch
aufgesetzten Server ist das gewollt; **nach** dem Kundentermin nicht mehr
blind ausführen, sonst sind die im Termin angelegten Daten weg.

Hochgeladene Dateien (Eingangsrechnungen, Frachtdokumente) sind im
Mongo-Dump **nicht** enthalten — die liegen im Dateisystem. Für eine Demo in
der Regel verzichtbar.

---

## 8. Weiterarbeiten und neu ausrollen

Der übliche Zyklus, nachdem du lokal etwas geändert und gepusht hast:

```bash
cd ~/wawi
git pull
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

Compose baut nur neu, was sich geändert hat, und tauscht die betroffenen
Container. Die Datenbank und alle Uploads liegen in benannten Volumes und
bleiben erhalten.

Nur Backend neu bauen (schnell, ~1 Minute, ohne React-Build):

```bash
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build backend
```

Als Einzeiler ablegen, damit du das nicht jedes Mal tippst:

```bash
echo "alias wawi='docker compose -f ~/wawi/docker-compose.server.yml --env-file ~/wawi/deploy/server.env'" >> ~/.bashrc
source ~/.bashrc
# danach:  wawi ps  /  wawi logs -f backend  /  wawi up -d --build
```

---

## 9. Nützliche Befehle

```bash
wawi logs -f backend          # Backend-Log mitlesen
wawi logs -f caddy            # Zertifikatsprobleme stehen hier
wawi restart backend
wawi down                     # alles stoppen (Daten bleiben)
wawi down -v                  # ACHTUNG: löscht auch Datenbank und Uploads
```

Backup der Datenbank vor größeren Änderungen:

```bash
docker exec wawi_mongodb mongodump --username admin \
  --password "$(grep '^MONGO_PASSWORD=' ~/wawi/deploy/server.env | cut -d= -f2-)" \
  --authenticationDatabase admin --db business_central \
  --archive=/tmp/backup.archive --gzip
docker cp wawi_mongodb:/tmp/backup.archive ~/backup-$(date +%F).archive
```

---

## 10. Wenn etwas nicht läuft

| Symptom | Ursache / Lösung |
|---|---|
| Build bricht mit „heap out of memory" ab | Zu wenig RAM. Swap anlegen (Schritt 1c). |
| Kein Zertifikat, Caddy-Log zeigt ACME-Fehler | DNS zeigt nicht auf den Server, oder Port 80 ist zu. `dig +short <domain>` und `sudo ufw status` prüfen. |
| Seite lädt, aber jede Aktion meldet Netzwerkfehler | Backend nicht gesund: `wawi logs backend`. Fast immer fehlendes `JWT_SECRET` oder falsches `MONGO_PASSWORD`. |
| Login schlägt fehl, obwohl Passwort stimmt | `JWT_SECRET` wurde nach der Anmeldung geändert. Im Browser abmelden / `localStorage` leeren. |
| „405 Method Not Allowed" auf einer neuen Route | Container läuft mit altem Code — hier gibt es kein `--reload`. `up -d --build backend`. |
| PDF-Download öffnet leeres Fenster | Popup-Blocker. Downloads laufen über Top-Level-Navigation (`downloadFile.js`). |

---

## Was dieses Setup bewusst *nicht* ist

Es ist ein Demo-/Vorführ-Deployment, kein Produktivbetrieb. Vor echtem
Wirkbetrieb fehlen mindestens:

- **CORS steht im Code auf `*`** (`backend/server.py`) — für Produktion auf die
  eigene Domain einschränken.
- **Kein automatisches Backup.** Schritt 9 ist manuell; produktiv gehört das in
  einen Cronjob mit Off-Site-Kopie.
- **Kein Monitoring, kein Log-Versand.**
- `mongodb/init/init-business-central.js` legt beim ersten Start zusätzlich
  einen DB-Benutzer mit fest im Repo stehendem Passwort an. Die App nutzt ihn
  nicht, und MongoDB ist hier nicht nach außen veröffentlicht — vor
  Produktivbetrieb trotzdem entfernen.
- `docker-compose.prod.yml` im Repo-Root ist **nicht verwendbar**: es verweist
  auf `backend/Dockerfile.prod`, `frontend/Dockerfile.prod`,
  `nginx/nginx.prod.conf` und ein `./backup`-Verzeichnis, die alle nicht
  existieren. Diese Anleitung umgeht das mit `docker-compose.server.yml`.
