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
MONGO_APP_PASSWORD=<openssl rand -hex 32>
JWT_SECRET=<openssl rand -hex 32>
```

Die Werte erzeugst du in einem zweiten Terminal:

```bash
openssl rand -base64 24     # -> MONGO_PASSWORD      (Administrator: Sicherung, Wiederherstellung)
openssl rand -hex 32        # -> MONGO_APP_PASSWORD  (Anwendung, nur ihre Datenbank)
openssl rand -hex 32        # -> JWT_SECRET
```

Die Anwendung meldet sich **nicht** als Administrator an, sondern als
`wawi_app` mit Lese- und Schreibrecht auf die eine Datenbank (AUDIT.md #119).
Den Nutzer legt Schritt 5 an.

`RESEND_API_KEY` **leer lassen**. Resend verschickt echt: mit gesetztem Key
geht ein versehentlicher Klick auf „Angebot senden" an die echte
Kundenadresse aus dem Datensatz. Ohne Key meldet die App sauber
„RESEND_API_KEY not configured" und schickt nichts.

`MAIL_FROM_DOMAINS` (leer = aus) lässt Mitarbeiter mit einer Adresse dieser
Domains unter ihrer eigenen Adresse versenden; sonst kommt jede Mail von
`SENDER_EMAIL` mit dem Namen des Mitarbeiters und seiner Adresse als
Antwortadresse. **Die Domain muss bei Resend bestätigt sein**, sonst lehnt
Resend jede Mail dieser Mitarbeiter ab (CLAUDE.md §5.9a).

`SMTP_SECRET_KEY` schaltet den **Versand über das eigene Postfach** ein
(CLAUDE.md §5.9a): Mitarbeiter hinterlegen im Profil Benutzername, Passwort
und Absenderadresse ihres Postfachs, ihre Belegmails gehen dann per SMTP von
dort statt über Resend. Ohne den Schlüssel ist die Funktion aus.

1. Schlüssel erzeugen und eintragen:

   ```bash
   openssl rand -hex 32        # -> SMTP_SECRET_KEY (mindestens 32 Zeichen)
   ```

2. Stack neu erstellen, nicht nur neu starten — erst dann steht die Variable
   im Container:

   ```bash
   docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d
   ```

3. Als Admin unter Einstellungen → E-Mail → Mailserver den Mailserver eintragen
   (Hostname, Port 465 = SSL/TLS oder 587 = STARTTLS).

- Der **ausgehende** Port 465 bzw. 587 muss vom Server aus offen sein (Firewall
  des Hosters prüfen; manche sperren ausgehendes SMTP).
- Die Postfach-Passwörter stehen verschlüsselt in der Datenbank, also auch in
  jeder Sicherung — der Schlüssel steht nur in `server.env`. **Geht er
  verloren oder wird er geändert, tragen alle ihr Passwort im Profil neu
  ein**; eine Mail geht bis dahin nicht hinaus (kein Rückfall auf Resend).

`SENT_EMAILS_AUFBEWAHRUNG_TAGE` legt fest, wie lange das Versandprotokoll
(Empfängeradressen) aufgehoben wird (AUDIT.md #120). Leer heißt unbegrenzt.
Die Zahl ist deine Entscheidung, am besten mit dem Steuerberater abgestimmt;
für Handelsbriefe sind sechs Jahre üblich (`2192`). Eine kürzere Frist löscht
beim nächsten Start alles Ältere, zurück geht das nur über eine Sicherung.

Datei absichern:

```bash
chmod 600 deploy/server.env
```

---

## 5. Starten

> **Vorher prüfen, dass hier nicht schon der Dev-Stack läuft** (`docker ps` —
> keine Container namens `business_central_*`). Beide Compose-Dateien teilen
> sich denselben Projektnamen und damit dasselbe Mongo-Datenvolume; laufen
> beide gleichzeitig, landen Anfragen je nach aufgerufenem Port im falschen
> Stack (siehe Troubleshooting-Tabelle, Schritt 10). Falls doch: die
> Dev-Container **gezielt über ihren Namen** entfernen —
> `docker rm -f business_central_nginx business_central_frontend
> business_central_backend business_central_mongodb`. Bewusst **kein**
> `docker compose down` ohne `-f`: wegen des gemeinsamen Projektnamens kann das
> die Container des Server-Stacks mitreißen.

```bash
cd ~/wawi
# 1. Erst die Datenbank, dann ihren Nutzer fuer die Anwendung, dann alles.
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d mongodb
./deploy/mongo-app-nutzer.sh
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

`mongo-app-nutzer.sh` meldet „wawi_app angelegt". Ein zweiter Lauf ist
harmlos („aktualisiert") - so wird auch ein geändertes `MONGO_APP_PASSWORD`
übernommen, danach das Backend neu starten.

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

Die Datenbank ist leer, also gibt es noch keinen Login — und **über die API
geht es nicht**: `POST /api/auth/register` ist seit AUDIT.md #1 Admins
vorbehalten. Vorher konnte sich jeder selbst registrieren und dabei
`role: "admin"` mitgeben; unter öffentlicher Domain war das der kürzeste Weg
zu Vollzugriff.

Das ist ein Henne-Ei-Problem, und dafür gibt es genau einen Weg hinein — ein
Skript, das **neben** der Anwendung läuft, nicht über HTTP:

```bash
cd ~/wawi
docker compose -f docker-compose.server.yml --env-file deploy/server.env \
  exec backend python -m scripts.create_admin --email admin@deinefirma.de
```

Das Passwort wird abgefragt und landet nicht in der Shell-History.
**Mindestens 12 Zeichen** (`MIN_PASSWORD_LENGTH`). Gibt es bereits einen
Admin, bricht das Skript ab und ändert nichts — es setzt insbesondere kein
Passwort zurück, sonst wäre es eine Hintertür.

> Der Modulpfad ist `scripts.…`, nicht `backend.scripts.…` wie lokal: im Image
> *ist* `/app` der Backend-Ordner.

Alle weiteren Mitarbeiter legt danach ein Admin in der Oberfläche an:
**Einstellungen → Mitarbeiter**.

Danach einloggen und unter **Einstellungen → Unternehmen** die Firmendaten
eintragen — ohne die sehen alle PDFs leer aus, was in einer Präsentation
sofort auffällt.

---

## 7. Daten für die Demo

**Variante A — sauber leer anfangen** (empfohlen): Nichts weiter tun, im
Termin ein paar Datensätze live anlegen. Zeigt den Workflow und enthält
garantiert keine echten Geschäftsdaten.

**Variante B — Demobestand** (seit 2026-11-10, CLAUDE.md §5.16): 12 Kunden,
6 Lieferanten, 8 Produkte, vier Demo-Mitarbeiter und 32 Vorgänge über rund
drei Monate, angelegt über die echten Endpunkte. Nur Demo-Adressen
(`example.com`), keine Mail, kein Make-Aufruf. Er entsteht **nur in einer
Datenbank ohne Geschäftsdaten**; Einstellungen, Zugänge und Templates dürfen
schon da sein, die Firmendaten nur dann, wenn sie fehlen.

*Über das Skript* (nach Schritt 6, ein Admin muss existieren). Das Passwort
der Demo-Zugänge kommt aus der Umgebung der aufrufenden Shell und steht nie
in der Befehlszeile:

```bash
cd ~/wawi
read -rs DEMO_PASSWORD; export DEMO_PASSWORD     # mindestens 12 Zeichen
docker exec -e DEMO_PASSWORD wawi_backend python -m scripts.seed_demo           # Probelauf
docker exec -e DEMO_PASSWORD wawi_backend python -m scripts.seed_demo --apply   # schreibt
unset DEMO_PASSWORD
```

Der Probelauf zeigt, ob die Datenbank leer ist, als welcher Admin
geschrieben würde und was entstünde. Bricht `--apply` mitten im Lauf ab,
ist die Datenbank halb gefüllt: über Einstellungen → Datenbank zurücksetzen
und neu starten.

*Über den Reset-Dialog*: Einstellungen → Datenbank, „Nach dem
Zurücksetzen: Vollständiger Demobestand“, `RESET` eingeben. Leert und füllt
in einem Schritt (rund 10 Sekunden). Das Passwort der Demo-Zugänge ist dort
`DEMO_PASSWORD` aus `deploy/server.env`; leer bleiben die Zugänge
deaktiviert und werden unter Einstellungen → Mitarbeiter freigeschaltet.
Nach einem Demobestand stehen gebuchte Rechnungen in der Datenbank – jeder
weitere Reset verlangt deshalb `RESET-INCLUDING-INVOICES`.

> **Ein Server mit echtem Bestand wird dafür bewusst zurückgesetzt** – und
> vorher gesichert (`deploy/backup.sh`, Abschnitt 10). Der Reset löscht alle
> Geschäftsdaten; zurück geht es nur aus der Sicherung.

**Variante C — lokalen Stand mitnehmen.** Deine lokale Datenbank enthält
echte Daten; überleg vorher, ob die auf einen erreichbaren Server und vor
fremde Augen gehören.

Lokal exportieren (Windows, PowerShell, lokale Wawi-Container laufen):

```powershell
# fragt nach dem Passwort (MONGO_PASSWORD aus der lokalen .env)
docker exec -it business_central_mongodb mongodump `
  --username admin --authenticationDatabase admin `
  --db business_central --archive=/tmp/wawi.archive --gzip
docker cp business_central_mongodb:/tmp/wawi.archive .\wawi.archive
docker exec business_central_mongodb rm /tmp/wawi.archive
scp .\wawi.archive benutzer@dein-server:~/wawi.archive
```

> Das Passwort steht **nicht** auf der Kommandozeile (AUDIT.md #107) -
> `mongodump` fragt es ab. Bis 2026-09-25 stand hier das alte Dev-Passwort im
> Klartext als `--password`.

Auf dem Server einspielen:

```bash
(
  cd ~/wawi
  MONGO_CONTAINER=wawi_mongodb
  MONGO_PASSWORD="$(grep '^MONGO_PASSWORD=' deploy/server.env | cut -d= -f2-)"
  . deploy/mongo-zugang.sh
  mongo_werkzeug mongorestore --archive --gzip --drop
) < ~/wawi.archive
docker compose -f ~/wawi/docker-compose.server.yml --env-file ~/wawi/deploy/server.env restart backend
```

> **Kein `docker cp` mehr** (seit 2026-09-25, AUDIT.md #106): Der Mongo-Container
> ist schreibgeschützt, und `docker cp` lehnt dann mit „container rootfs is
> marked read-only" ab. Das Archiv fließt deshalb über stdin hinein, und das
> Passwort geht über `deploy/mongo-zugang.sh` statt als `--password` (#107).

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

> **`-f docker-compose.server.yml --env-file deploy/server.env` gehört an
> *jeden* Compose-Aufruf.** Ohne `-f` nimmt Compose `docker-compose.yml`, also
> den Dev-Stack — und der startet gegen dieselbe Datenbank. Details und die
> Bereinigung stehen in der Tabelle in Schritt 10.

### 8a. Größeres Update auf einem Server mit echten Daten

Bei einem Sprung über viele Commits lohnt der ausführliche Weg.

**Rollback-Anker setzen.** Der Hash ist dein Rückweg:

```bash
cd ~/wawi
git rev-parse --abbrev-ref HEAD    # sollte "main" sein
git rev-parse --short HEAD         # NOTIEREN
git status --porcelain             # muss leer sein
```

**Backup ziehen** - nicht optional, sobald echte Daten drin sind. Seit
2026-09-09 macht das ein Aufruf, und er sichert **auch die Uploads**
(Abschnitt 10):

```bash
~/wawi/deploy/backup.sh
ls -lh /var/backups/wawi/          # die neueste muss deutlich groesser als 0 sein
```

**Holen und bauen.** `--ff-only` bricht ab, statt still einen Merge zu bauen,
falls auf dem Server doch eigene Commits liegen:

```bash
git fetch origin
git log --oneline HEAD..origin/main | head -20     # was kommt
git pull --ff-only origin main
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
docker compose -f docker-compose.server.yml --env-file deploy/server.env ps
```

Die alte Version läuft während des Builds weiter; getauscht wird erst am Ende.

> **Einmalig beim Update über den 2026-09-25 hinweg** (AUDIT.md #119): Das
> Backend meldet sich seitdem als `wawi_app` statt als Administrator an. Vor
> dem `up -d --build` oben deshalb:
>
> ```bash
> echo "MONGO_APP_PASSWORD=$(openssl rand -hex 32)" >> deploy/server.env
> ./deploy/mongo-app-nutzer.sh
> ```
>
> Ohne `MONGO_APP_PASSWORD` bricht `docker compose` mit einer Meldung ab, die
> genau das sagt - das Backend startet also nie versehentlich ohne Nutzer.

> **Ab und zu `--pull` dazu** (AUDIT.md #59): keines der Basis-Images ist auf
> einen Digest gepinnt, `node:22-alpine`, `nginx:alpine` und `caddy:2-alpine`
> sind bewegliche Tags. Ohne `--pull` baut Docker gegen den lokalen Cache
> weiter — der kann Monate alt sein, samt der Sicherheitslücken, die
> zwischenzeitlich geschlossen wurden:
>
> ```bash
> docker compose -f docker-compose.server.yml --env-file deploy/server.env build --pull
> docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d
> ```
>
> Nicht bei jedem Update nötig — aber einmal im Quartal, zusammen mit der
> Wiederherstellungsprobe (Abschnitt 10c).

### 8b. Migrationen

Datenmodell-Änderungen kommen mit Skripten in `backend/scripts/`. Sie sind
**idempotent** — ein zweiter Lauf meldet „nichts zu tun" — und die meisten
kennen `--dry-run`. Erst trocken, dann echt.

> **Modulpfad im Container ist `scripts.…`, nicht `backend.scripts.…`** wie
> lokal: im Image *ist* `/app` der `backend`-Ordner.

```bash
docker exec wawi_backend python -m scripts.migrate_packing_item_dates --dry-run
docker exec wawi_backend python -m scripts.migrate_packing_item_dates
```

Die derzeit relevanten:

| Skript | Wofür | Dringlichkeit |
|---|---|---|
| `migrate_packing_item_dates` | `created_at` der Verpackungs-Positionen als echtes Datum | **hoch** — ohne sie entnimmt der Lager-FIFO in der falschen Reihenfolge |
| `migrate_beleg_dates` | `created_at` der Belege (Angebote, ABs, Bestellungen, Rechnungen …) als echtes Datum | mittel — ohne sie stehen Belege aus der Schnellanlage in den Übersichten dauerhaft oben |
| `migrate_stock_articles` | Lagerware-Stammsätze aus vorhandenem Bestand, **inaktiv und ohne Preis** | mittel — Preis und Mindestbestand danach im UI nachtragen |
| `migrate_sample_source_orders` | Bestellnummern an vorhandenen Musterartikeln | niedrig — nur für den Filter „nach Bestellung" |
| `migrate_datev_accounts` | Debitoren-/Kreditorenkonten vorab vergeben | optional — der Export vergibt sie sonst beim ersten Lauf |
| `migrate_nutzer_namen` | Namen von Mitarbeitern an Lagerpositionen, Bewegungen und Auslagerungen durch die Nutzer-ID ersetzen (AUDIT.md #141). Nur eindeutige Namen | mittel — sonst finden Auskunft und Löschen eines Mitarbeiters diese Stellen nicht |
| `migrate_kundendatei_namen` | Klarnamen an Kundendateien entfernen, nur die Nutzer-ID bleibt | niedrig — die Anzeige ist dieselbe, aber der Name liegt sonst in jeder Datei und Sicherung |
| `migrate_vertreter_ids` | Handelsvertreter am Kunden als ID statt als Name (AUDIT.md #85). Nicht eindeutige Namen bleiben stehen und werden aufgelistet | niedrig — ohne sie zeigt die Kundenmaske den alten Namen weiter an, eine Umbenennung zieht dort aber nicht nach |
| `migrate_nutzer_ids` | E-Mail-Adressen an Belegen durch die Nutzer-ID ersetzen | mittel — der Altbestand bleibt auch ohne sie lesbar, aber die Adresse liegt bis dahin verstreut über ein Dutzend Sammlungen |
| `cleanup_freight_docs` | Frachtdokumente ohne Fracht aus dem Upload-Volume entfernen (AUDIT.md #84). **Ohne `--apply` wird nur aufgelistet**, vorher sichern | mittel — Papiere gelöschter Frachten liegen sonst mit Namen und Unterschriften weiter im Volume und in jeder Sicherung |
| `repair_versandstatus` | Belege zurückholen, die ein E-Mail-Versand auf „versendet“ zurückgesetzt hat (AUDIT.md #142). **Ohne `--apply` wird nur aufgelistet**, vorher sichern | **hoch** — eine bestellte Bestellung, die danach verschickt wurde, fehlt sonst in Wareneingang und Produktionsplan; eine bezahlte Rechnung steht wieder im Mahnwesen |
| `repair_bestellstatus` | Angebote, die schon beim Bestellentwurf „Bestellt“ wurden, zurück auf „Freigegeben“ (und umgekehrt das Schatten-Angebot der Schnellanlage); ABs zu bestellten Bestellungen auf „Bestätigt“ (CLAUDE.md §5.14). **Ohne `--apply` wird nur aufgelistet** | mittel — nur die Anzeige; die Sperren hängen nicht mehr am Status. Nach `repair_versandstatus` laufen lassen |
| `repair_standard_artikel` | Leere Artikel „Standard“ aus dem Produktstamm entfernen, die die Oberfläche bis 2026-10-12 zu jedem neuen Produkt anlegte (CLAUDE.md §5.1a). Nur ohne Nummer, ohne Spezifikation und ohne Verweis aus einem Beleg oder Stammsatz; alles andere wird mit Grund aufgelistet. **Ohne `--apply` wird nur aufgelistet** | niedrig — nur eine leere Zeile im Reiter „Artikel“ und im Artikel-Dropdown der Anfrage; eine Position ohne jede Angabe hängt sich sonst an diesen leeren Artikel |
| `repair_bestellsummen` | Nettobetrag (`total_amount`) aller Bestellungen über `bestellsumme` nachrechnen (CLAUDE.md §5.5g); bei Nachproduktionen aus dem Wareneingang (`BEST-…-n`) zuerst den Positionsbetrag aus Einkaufspreis × Menge statt aus dem VK je Stück. Positionen ohne Einkaufspreis werden nur gemeldet. **Ohne `--apply` wird nur aufgelistet** | mittel — Nachproduktionen zeigen sonst einen VK-basierten Betrag ohne Klischee in Liste und Detailseite; auf dem Bestell-PDF steht der Positionsbetrag |
| `migrate_rechnungsdaten` | Rechnungsdatum, Fälligkeit, `updated_at` und „Bestellt am“ der Rechnungen als echtes Datum statt als Text (CLAUDE.md §5.10, 2026-11-10). Unlesbare Werte bleiben stehen und werden gemeldet (Exit-Code 1). **Ohne `--apply` wird nur aufgelistet** | **hoch** — ohne sie fehlt jede automatische Rechnung aus dem Warenausgang in Mahnwesen, Mahnlauf und Dashboard-Kachel, auch wenn sie längst überfällig ist |
| `repair_klischee_bestellungen` | Klischee offener Bestellungen (Entwurf, offen) aus einem Angebot auf den **Einkauf** setzen statt den Kundenbetrag des Angebots, `total_amount` neu (CLAUDE.md §5.4, 2026-11-11). Ohne bekannten Einkauf bleibt der Betrag und die Position bekommt den Hinweis „Klischee EK prüfen“; abgeschickte Bestellungen werden nur aufgelistet. **Ohne `--apply` wird nur aufgelistet** | mittel — offene Bestellungen gehen sonst mit dem aufgerundeten Kundenbetrag als Klischeezeile an den Lieferanten |
| `migrate_projektnummern` | Projektnummer an Einkaufsanfragen, Angeboten, Bestellungen und ABs nachtragen, die bis 2026-10-13 ohne entstanden (direkte Einkaufsanfrage, Schnellanlage, Nachbestellen; CLAUDE.md §5.3). Aus dem verknüpften Beleg, sonst eine neue Nummer; eine AB ohne Bestellung und Angebot wird nur gemeldet. **Ohne `--apply` wird nur aufgelistet** | mittel — ohne sie fehlt der Vorgangsstand an alten Einkaufsbelegen, die Statuspille zeigt dort nur den Belegstatus |
| `migrate_kunden_artikelnummern` | Gemerkte Kunden-Artikelnummern (CLAUDE.md §5.15, 2026-11-11) aus bestehenden Angeboten und ABs vorbefüllen: je Kunde und Artikel (nur mit Variante) die Nummer des jüngsten Belegs; widersprüchliche Nummern werden gemeldet, schon gemerkte bleiben, Positionen ohne Produkt oder Variante werden nur gezählt („nicht übernommen“). **Ohne `--apply` wird nur aufgelistet** | niedrig — ohne sie füllt sich der Speicher erst beim nächsten Speichern eines Angebots oder einer AB mit Nummer |
| `migrate_stammdaten_dates` | `created_at`/`updated_at` der Kunden und Lieferanten als echtes Datum statt als Text (CLAUDE.md §5.10, 2026-11-24). Unlesbare Werte bleiben stehen und werden gemeldet (Exit-Code 1). **Ohne `--apply` wird nur aufgelistet** | mittel — ohne sie stehen per „Als Interessent anlegen“ erfasste Kunden in der Kundenliste hinter allen anderen und fallen ab 2.000 Kunden aus der Liste |
| `migrate_kw_verschiebung_notizen` | Vermerke einer KW-Verschiebung aus dem Wareneingang („[TT.MM.JJJJ] Verschoben von KW … nach KW …“) aus den Notizen der Bestellung in die **internen** Notizen verschieben (CLAUDE.md §5.1d, 2026-11-25). Nur Zeilen im exakten Format; der übrige Text bleibt unverändert, abweichende Texte werden gemeldet. **Ohne `--apply` wird nur aufgelistet** | mittel — sonst stehen alte Verschiebungen samt Grund weiter auf Bestell-PDF und -Mail an den Lieferanten |
| `pruefe_artikelverknuepfung` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.1b, §5.5d, 2026-11-12): listet Belegpositionen, deren Artikel nicht (mehr) zu ihrer Spezifikation passt, Verpackungspositionen mit anderem Artikel als ihre Bestellposition und **gemischte Lagerzeilen**. Exit-Code 1, wenn etwas auffällt | mittel — vor dem Update konnte Ware unter dem Artikel einer alten Spezifikation ins Lager laufen; die Lagerzeilen im Regal prüfen |
| `pruefe_produktgroessen` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.10, 2026-11-25): Zahl der Produkte und Artikel, Gesamtgröße, die 20 größten Produkte (Artikelzahl, MB je Datensatz). Exit-Code 1 bei einer Warnung | niedrig — nach einem Import aus dem Altsystem laufen lassen; ein Produkt nahe 16 MB lässt sich irgendwann nicht mehr speichern |
| `pruefe_bestellbetraege` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.5g, 2026-11-25): listet Bestellpositionen, deren Betrag nicht Menge × EK ist. Gruppe „A ohne EK, mit Betrag“ ist der Verdachtsfall: bis 2026-11-25 gab „Bestellung erzeugen“ einer Position ohne EK den **Kundenbetrag** mit, der dann als „Betrag“ auf dem Bestell-PDF stand; „B EK da, Betrag weicht ab“ der Rest. Je Zeile Bestellung, Status, Lieferant, Position, Menge, EK, gespeicherter und erwarteter Betrag; „=Angebot“ heißt: genau der Betrag der Angebotsposition, „BEIM LIEFERANTEN“: bestellt, `sent_at` oder im Versandprotokoll. Quellen von Sammelbestellungen werden übersprungen (ihre Positionen prüft die Sammelbestellung), alte Nachproduktionen sind gekennzeichnet (`repair_bestellsummen`). Exit-Code 1 mit Fund | mittel – beantwortet, bei welchen Bestellungen ein Lieferant unseren Verkaufspreis gesehen hat; korrigieren lässt sich eine offene Bestellung über die Detailseite (EK eintragen) |
| `repair_muster_geloeschte` | Namen und Kennungen gelöschter oder gesperrter Kunden und Lieferanten vom Musterlager nehmen (CLAUDE.md §5.5b, 2026-12-09). Das Muster und sein Bestand bleiben. **Ohne `--apply` wird nur aufgelistet** (nur Kennungen, keine Namen), vorher sichern | niedrig — betrifft nur Kunden und Lieferanten, die vor diesem Update gelöscht wurden; neue Löschungen räumen das Muster selbst auf |
| `pruefe_ek_als_vk` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.5g, 2026-11-25): listet Angebotspositionen, deren VK genau dem Preis einer RPT-Angabe (Preis der letzten Bestellung, ein **Einkaufspreis**) gleicht. Bis 2026-11-25 wurde der RPT-Preis der Verkaufsanfrage beim Umwandeln zum Angebotspreis bzw. über die Einkaufsanfrage zum `sales_price_per_1000` des Angebots, den die Rechnung zuerst liest. Verglichen wird mit den RPT-Angaben der Angebotsposition und der Verkaufsanfrage-Position (über `inquiry_id` und Positionsnummer). Je Zeile Angebot, Status, Kundennummer und Firma, Position, Preis, die RPT-Angabe; dazu „versendet“, „freigegeben“, „AB …“ und „RG …“ (mit „zum EK“, wenn auch die Rechnung den Preis trägt). Ohne RPT-Angabe an Angebot und Anfrage erkennt es nichts; ein bewusst so gewählter VK erscheint trotzdem. Exit-Code 1 mit Fund | mittel – beantwortet, welchen Kunden zum Einkaufspreis angeboten oder berechnet wurde; korrigiert wird von Hand (offenes Angebot: Preis ändern, Rechnung: Storno/Gutschrift) |
| `pruefe_ea_angebote` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.1b, 2026-11-25): Angebote **aus einer Einkaufsanfrage** (`purchase_inquiry_id`). Gruppe „A“: Position ohne Varianten, deren Preis gleich dem Einkaufspreis ist – bis 2026-11-25 schrieb die Umwandlung den EK nach `price_per_1000`, nach der Freigabe standen Detailseite, Summen, AB und Rechnung zum Einkaufspreis. Gruppe „B“: Position mit Varianten (am Angebot und an seinen ABs), deren gespeicherter Betrag Menge × EK statt Menge × VK ist – das AB-PDF nannte bis 2026-11-25 einen zu kleinen Betrag und Gesamtbetrag. Gruppe „C“ (seit 2026-11-26, **alle Wege**): Angebote, die den Entwurf verlassen haben oder eine AB haben, und ABs mit einer Position ohne Verkaufspreis (nach der Freigabe zählt die gewählte Staffel; Lagerware und abgewählte Positionen nicht) – seitdem sperrt der Server Freigabe, Versand und AB. Je Zeile Beleg, Status, Kundennummer und Firma, Position, EK, Preis bzw. gespeicherter und erwarteter Betrag; dazu „versendet“, „freigegeben“, „AB …“, „RG …“ („zum EK“, wenn die Rechnung den EK trägt). Kopien und Sammelangebote ohne `purchase_inquiry_id` erkennt es nicht; ein bewusst zum EK angebotenes Angebot erscheint trotzdem. Belege an das eigene Lager zählen in Gruppe C nicht (seit 2026-12-03; eine Nachbestellung aufs Lager hat keinen Verkaufspreis). Exit-Code 1 mit Fund | mittel – beantwortet, welche Kunden ein Angebot, eine AB oder eine Rechnung zum Einkaufspreis bekommen haben; korrigiert wird von Hand (offenes Angebot: Verkaufspreis eintragen, Rechnung: Storno/Gutschrift) |
| `pruefe_frei_haus` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.6b, 2026-11-26): Angebote und ABs mit Fracht, bei denen alte und neue Frei-Haus-Regel verschieden entscheiden. Bis 2026-11-26 entfiel die Fracht nur, wenn die **gewählte** Transportkombination die Freigrenze erreichte; seitdem zählt der Warenwert des ganzen Auftrags. Das Angebot rechnet beim Lesen neu, **die AB nicht** – ihre gespeicherte Summe bleibt, bis jemand sie auf der Detailseite speichert, während Rechnungs-Vorbelegung und automatische Rechnung schon die neue Regel fragen. Je Fund Beleg, Status, Fracht, gespeicherte Nettosumme und die Rechnungen zur AB. Exit-Code 1 mit Fund | niedrig – beantwortet, welche ABs eine andere Summe zeigen als ihre Rechnung; korrigiert wird durch Speichern der AB auf der Detailseite |
| `pruefe_freigabe_zeilen` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.4, 2026-11-27): freigegebene Angebotspositionen mit Preiszeilen, bei denen die **alte** Auswahl eine andere Zeile traf als heute (`utils/preiszeilen.gewaehlte_zeile`). „Summe“: bis 2026-11-27 rechneten Angebots- und AB-Summe nach der Freigabe einer Material-Alternative mit der ersten Zeile der Menge (dem Hauptmaterial); „Preis/Bestellung“: bei gleichem Material mit anderer Stärke gingen auch AB-PDF, Rechnung und Bestellung (Lieferant, EK) an die Zeile des Hauptmaterials. Je Position Angebot, Status, Kundennummer und Firma, alte und neue Zeile (Material, Stärke, VK, EK, Lieferant); dazu je AB Nummer, gespeicherte Nettosumme, `total_price` der Position und erwarteter Betrag, je Bestellung Lieferant und EK („ABWEICHEND“, „BEIM LIEFERANTEN“, wenn bestellt, `sent_at` oder im Versandprotokoll) und je Rechnung der Preis je 1.000 gegen den erwarteten. Angebote selbst rechnen beim Lesen neu und stimmen sofort. Positionen aus „Preis je Kombination“ (Zeilen mit `key_version` 2 oder „nicht angeboten“, Freigabe mit `offered_spec`) übergeht es – über sie hat nie eine alte Regel entschieden. Exit-Code 1 mit Fund | mittel – beantwortet, welche AB eine falsche Summe gespeichert hat und wo Rechnung oder Bestellung mit der falschen Zeile entstanden; korrigiert wird von Hand (AB: Positionsbetrag auf der Detailseite berichtigen, Rechnung über Storno/Gutschrift, Bestellung beim Lieferanten klären) |
| `repair_preiszeilen_kalkulation` | Preiszeilen, die der Dialog „Alle kalkulieren“ bis 2026-11-27 verändert hat (CLAUDE.md §5.4), in Einkaufsanfragen, Angeboten und ABs richten: verschachtelte Kopien aller Zeilen (`_variants`) aus den Kalkulationen entfernen, Stärke, Menge, EK, VK und Lieferzeit als Zahl statt Text, Kalkulationsnamen („PE Reg.“, „Kraft Pap.“) in Material und Verbund über die Material-Zuordnung der Geschäftsregeln auf das Hauptmaterial oder eine Alternative der Position zurückführen – nur eindeutig, sonst gemeldet; der Kalkulationsname bleibt in den Kalkulationswerten der Zeile. Nicht angebotene bzw. nicht zugeordnete Zeilen und Zeilen mit `key_version` 2 führt es nie zurück, Optik und Druck ändert es nie; trägt eine freigegebene Position `offered_spec`, zählt deren Hauptmaterial als Kandidat. Bei freigegebenen Angeboten und ABs steht dabei, ob sich die geltende Zeile und die Summe ändern. Exit-Code 1 mit Meldungen. **Ohne `--apply` wird nur aufgelistet**, vorher sichern | **hoch** — ohne den Lauf stehen Kalkulationsnamen auf Angebots-PDFs, das Hauptmaterial ohne Preis, und die Freigabe trifft die falsche Zeile samt Lieferant und EK |
| `pruefe_abs_je_angebot` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.5e, 2026-11-26): Angebote mit **mehr als einer** Auftragsbestätigung. Bis 2026-11-26 legte „Bestellt“ je Bestellung eine AB an – ein Angebot mit zwei Lieferanten bekam zwei ABs, jede mit der vollen Fracht. Seitdem gibt es eine AB je Angebot; der Bestand bleibt unverändert und funktioniert weiter. Je Angebot Kundennummer und Firma, je AB Nummer, Status, Bestellung, Fracht am Beleg und die Rechnungen dazu mit Fracht. Exit-Code 1 mit Fund | niedrig – beantwortet, wo die Fracht womöglich mehrfach berechnet wurde; korrigiert wird von Hand (Gutschrift über die Fracht) |
| `pruefe_sammelbestellung_kunden` | **Liest nur**, kennt kein `--apply` (CLAUDE.md §5.1c, 2026-11-26): Sammelbestellungen mit **mehreren Quellkunden**. Bis 2026-11-26 bekam jede Verpackungsposition einer Sammelbestellung den Kunden der ersten Quelle – Ware weiterer Kunden lief unter ihm auf Pickliste, Lieferschein und Rechnung, eine Lager-Nachbestellung kam nie im Lagerbestand an. Je Verpackungsposition mit falschem Kunden: Sammelbestellung, Position, Kunde an der Position und richtiger Kunde, Status, Fracht, Lieferschein, Rechnung. Exit-Code 1 mit Fund | mittel – beantwortet, wo Ware dem falschen Kunden zugeordnet, geliefert oder berechnet wurde; korrigiert wird von Hand (noch offene Positionen in der Pickliste, berechnete über Storno/Gutschrift) |

> **Update auf „Preis je Kombination“ (2026-11-27, CLAUDE.md §5.4).** Keine
> Migration, aber zwei Dinge fallen nach dem Update auf:
>
> - **Einkaufsanfragen mit Druck-Alternative** bekommen beim nächsten
>   Bearbeiten neue, leere Preiszeilen (je Material × Druck × Menge). Vor
>   „Angebot erstellen“ dort EK, Lieferant und Lieferzeit eintragen oder den
>   Schalter „Anbieten“ der Zeile ausschalten.
> - **Beim Speichern alter Angebote und Anfragen** werden Zeilen, die zu keiner
>   Kombination der Position passen (entfernte Alternative, geänderte Stärke,
>   Kalkulationsnamen), zu „nicht zugeordneten“ Zeilen: sie bleiben sichtbar
>   und gespeichert, zählen aber nirgends (nicht angeboten). Deshalb
>   `repair_preiszeilen_kalkulation` gleich nach dem Update laufen lassen,
>   bevor alte Belege bearbeitet werden – es führt nicht angebotene Zeilen
>   nicht mehr zurück.
>
> Reihenfolge der Skripte unverändert: `repair_preiszeilen_kalkulation`, dann
> `pruefe_freigabe_zeilen`.

> `migrate_nutzer_ids` lässt Adressen, zu denen es **keinen Zugang mehr gibt**,
> ausdrücklich stehen und listet sie am Ende auf. Sie zu löschen wäre Sache des
> Betreibers — sie sind der einzige Hinweis darauf, wer gehandelt hat.

> `repair_versandstatus` kennt den früheren Status nicht — er ist nirgends
> gespeichert. Es setzt deshalb nur zurück, was der Beleg **selbst belegt**:
> eine AB oder Lieferung zur Bestellung, die Freigabe am Angebot, Zahlungen,
> Mahnung oder Storno an der Rechnung. Eine Bestellung ohne jede Spur geht auf
> Entwurf zurück, alles andere ohne Spur bleibt „versendet“. Zeilen mit `?`
> (etwa eine Rechnung, die per Haken als vollständig bezahlt gebucht wurde,
> obwohl der Betrag nicht reicht) ändert das Skript nicht — die bitte von Hand
> ansehen. Erst nach dem Update laufen lassen: vorher setzt der nächste Versand
> die Belege gleich wieder zurück.
>
> ```bash
> docker exec wawi_backend python -m scripts.repair_versandstatus
> docker exec wawi_backend python -m scripts.repair_versandstatus --apply
> ```

> `repair_bestellsummen` rechnet mit den Klischee-Faktoren der **heutigen**
> Produkteinstellungen, wie jedes Speichern einer Bestellung. Wurde ein Faktor
> seit dem Anlegen geändert, erscheint die Bestellung deshalb ebenfalls in der
> Liste. Zeilen mit `?` ändert das Skript nicht: eine Nachproduktion ohne
> Einkaufspreis (dort den Einkaufspreis an der Position nachtragen und
> speichern) und eine alte Nachproduktion mit Klischee – seit 2026-10-21 werden
> die Druckplatten bei einer Nachproduktion nicht erneut berechnet; ob es dort
> stehen bleibt, klärt der Einkauf mit dem Lieferanten.
>
> ```bash
> docker exec wawi_backend python -m scripts.repair_bestellsummen
> docker exec wawi_backend python -m scripts.repair_bestellsummen --apply
> ```

> `repair_klischee_bestellungen` ändert nur Bestellungen in Entwurf oder
> offen. Zeilen mit `~` setzt `--apply` auf den Einkauf (aus der
> Bestellposition, sonst aus der eindeutig passenden Angebotsposition). Zeilen
> mit `?` haben keinen bekannten Einkauf: der Betrag bleibt, die Position zeigt
> auf der Detailseite „Klischee EK prüfen“ – dort den Betrag des Lieferanten
> eintragen (0, wenn keine anfallen). Zeilen mit `!` sind schon abgeschickt
> und bleiben, wie sie beim Lieferanten liegen; die Liste mit dem Einkauf
> durchgehen. Erst nach dem Update laufen lassen.
>
> ```bash
> docker exec wawi_backend python -m scripts.repair_klischee_bestellungen
> docker exec wawi_backend python -m scripts.repair_klischee_bestellungen --apply
> ```

> `repair_preiszeilen_kalkulation` ändert nur Preiszeilen. Zeilen mit `~`
> setzt `--apply` um (verschachtelte Kalkulation weg, Zahlen statt Text,
> Kalkulationsname zurück auf das Material der Position). Zeilen mit `!`
> betreffen freigegebene Angebote oder ABs, bei denen sich dadurch die
> geltende Zeile und die Summe ändern – vor dem `--apply` mit dem Verkauf
> durchgehen. Zeilen mit `?` gehen nicht automatisch: kein oder mehr als ein
> passendes Material, eine Stärke, die zu keinem Material der Position passt,
> ein unlesbarer Wert, oder eine Freigabe mit Material-Alternative (dort steht
> das ursprüngliche Hauptmaterial nicht mehr an der Position, das Skript rät
> nicht). Die Zeile dann in der Einkaufsanfrage bzw. am Angebot von Hand
> prüfen. Erst nach dem Update laufen lassen – vorher schreibt der alte
> Dialog wieder Kalkulationsnamen in die Zeilen –, danach
> `pruefe_freigabe_zeilen`.
>
> ```bash
> docker exec wawi_backend python -m scripts.repair_preiszeilen_kalkulation
> docker exec wawi_backend python -m scripts.repair_preiszeilen_kalkulation --apply
> docker exec wawi_backend python -m scripts.pruefe_freigabe_zeilen
> ```

> **`migrate_rechnungsdaten` holt bisher unsichtbare Rechnungen ins
> Mahnwesen.** Jede automatische Rechnung aus dem Warenausgang trug ihre
> Fälligkeit als Text, und das Mahnwesen findet nur echte Daten. Nach dem Lauf
> stehen alle davon, die versendet bzw. überfällig und fällig sind, zum ersten
> Mal in der Überfälligenliste, im Mahnlauf und in der Dashboard-Kachel –
> unter Umständen viele auf einmal und mit hohen „Tagen überfällig“. Das
> Protokoll nennt sie am Ende mit Nummer, schon im Probelauf: die Liste vor
> dem `--apply` mit der Buchhaltung durchgehen (bezahlt, aber nicht gebucht?).
> Erst nach dem Update laufen lassen, sonst legt der nächste Warenausgang
> wieder Text an.
>
> ```bash
> docker exec wawi_backend python -m scripts.migrate_rechnungsdaten
> docker exec wawi_backend python -m scripts.migrate_rechnungsdaten --apply
> ```

> `migrate_stammdaten_dates` stellt nur den Typ um, nicht den Zeitpunkt: die
> Kundenliste sortiert danach wieder nach dem Alter, und Interessenten aus der
> Schnellanlage rücken an ihre richtige Stelle. Erst nach dem Update laufen
> lassen, sonst legt die nächste Schnellanlage wieder Text an.
>
> ```bash
> docker exec wawi_backend python -m scripts.migrate_stammdaten_dates
> docker exec wawi_backend python -m scripts.migrate_stammdaten_dates --apply
> ```

> **`pruefe_artikelverknuepfung` ändert nichts** – es gibt keinen Schreibmodus,
> und keine automatische Reparatur. Bis 2026-11-12 folgte der Artikel einer
> geänderten Spezifikation weder am Angebot noch an der Bestellung, und der
> Wareneingang kopiert den Artikel der Bestellposition ins Lager. Die Listen:
>
> * **Belege** (Angebote, ABs, Bestellungen): `passt_nicht` – die Position
>   trägt einen Artikel mit anderer Spezifikation; `variante_fehlt` – den
>   Artikel oder das Produkt gibt es nicht mehr. Bei Bestellungen steht dabei,
>   ob schon Ware hängt. Ein Speichern mit geänderter Spezifikation verknüpft
>   neu; an Positionen mit Ware geht das nicht mehr (409), dort entscheidet
>   der Einkauf.
> * **Verpackungspositionen** mit anderem Artikel als ihre Bestellposition,
>   oder aus einer Bestellposition, die nicht zu ihrem Artikel passt;
>   „IM LAGER“ heißt: liegt im Lagerbestand.
> * **Gemischte Lagerzeilen** – die wichtigste Liste: unter einer
>   Artikelnummer liegen Lose aus Bestellungen mit verschiedener
>   Spezifikation, oder die Ware passt nicht zum Artikel. Diese Zeilen **im
>   Regal prüfen** und den Bestand von Hand richtigstellen (Menge korrigieren,
>   neu einbuchen).
>
> ```bash
> docker exec wawi_backend python -m scripts.pruefe_artikelverknuepfung
> ```

> **`pruefe_produktgroessen` ändert nichts.** Ein Produkt trägt seine Artikel
> im selben Datensatz, und MongoDB fasst höchstens 16 MB je Datensatz. Eine
> Zeile mit `!` nennt ein Produkt ab 5.000 Artikeln oder 8 MB (Schwellen über
> `--warn-artikel` und `--warn-mb`), eine mit `!!` eines ab 12 MB – nahe an
> der Grenze. Gemessen bleiben Laden und Anlegen bis etwa 10.000 Artikel je
> Produkt unter 0,3 s; rund 25.000 Artikel sind die harte Grenze. Ein solches
> Produkt besser aufteilen, bevor neue Artikel daran scheitern.
>
> ```bash
> docker exec wawi_backend python -m scripts.pruefe_produktgroessen
> docker exec wawi_backend python -m scripts.pruefe_produktgroessen --warn-artikel 2000 --warn-mb 4
> ```

Auf einem **frisch aufgesetzten** Server mit leerer Datenbank gibt es nichts zu
migrieren. Nach einem `mongorestore` aus Schritt 7 ebenfalls nicht, sofern die
Skripte auf der Quelldatenbank schon gelaufen sind.

### 8c. Zurück, falls etwas schiefgeht

```bash
cd ~/wawi
git reset --hard <HASH-AUS-8a>
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

Nur wenn auch die Daten zurück müssen — **löscht alles seit dem Backup**:

Mit einer verschlüsselten Sicherung aus `backup.sh` geht das über
`sudo ./deploy/restore.sh --datei <sicherung> --ernstfall` (Abschnitt 10d).
Ein unverschlüsseltes Archiv von Hand:

```bash
(
  cd ~/wawi
  MONGO_CONTAINER=wawi_mongodb
  MONGO_PASSWORD="$(grep '^MONGO_PASSWORD=' deploy/server.env | cut -d= -f2-)"
  . deploy/mongo-zugang.sh
  mongo_werkzeug mongorestore --archive --gzip --drop
) < ~/backup-vor-update.archive
docker compose -f docker-compose.server.yml --env-file deploy/server.env restart backend
```

> **Kein `docker cp` mehr** (seit 2026-09-25, AUDIT.md #106): Der Mongo-Container
> ist schreibgeschützt, und `docker cp` lehnt dann mit „container rootfs is
> marked read-only" ab. Das Archiv fließt deshalb über stdin hinein, und das
> Passwort geht über `deploy/mongo-zugang.sh` statt als `--password` (#107).

---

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

### 8d. MongoDB von 7.0 auf 8.0

> **Auf einem frisch aufgesetzten Server ist dieser Abschnitt gegenstandslos.**
> Dort legt `mongo:8.0` das Datenverzeichnis selbst an und steht von Anfang an
> auf FCV 8.0 — nichts zu heben, nichts umzustellen. Was hier folgt, betrifft
> nur einen Server, der schon mit 7.0 lief.

MongoDB 7.0 läuft im **August 2026** aus dem Support. Das Image steht seit
2026-09-10 auf `mongo:8.0` — beim nächsten `up -d --build` startet also die
neue Version. Das ist gewollt, aber es gehört gewusst, was dabei passiert und
was nicht.

> **Vorher eine Sicherung ziehen und gegenlesen** (Abschnitt 10). Nicht als
> Formsache: ab einem bestimmten Punkt in diesem Ablauf ist die Sicherung der
> **einzige** Rückweg.

**Der Bildwechsel allein migriert nichts.** 8.0 startet auf dem vorhandenen
7.0-Datenverzeichnis und lässt die `featureCompatibilityVersion` (FCV) auf
7.0 stehen. In diesem Zustand läuft die Anwendung normal, und man kommt durch
Zurücksetzen des Tags noch zurück. Erst der letzte Schritt schließt die Tür.

**1 — Stand vorher festhalten:**

```bash
docker exec wawi_mongodb mongosh --quiet -u admin --authenticationDatabase admin \
  --eval 'print(db.version() + " | FCV " + db.adminCommand({getParameter:1,featureCompatibilityVersion:1}).featureCompatibilityVersion.version)'
```

Es muss `7.0.x | FCV 7.0` dastehen. Steht dort eine ältere FCV, **erst die**
auf 7.0 heben, bevor 8.0 überhaupt startet.

**2 — Umstellen** (holt das neue Image und tauscht den Container):

```bash
cd ~/wawi && git pull --ff-only origin main
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

**3 — Nachsehen.** Version neu, FCV noch alt, Daten vollzählig:

```bash
docker exec wawi_mongodb mongosh --quiet -u admin --authenticationDatabase admin \
  --eval 'print(db.version() + " | FCV " + db.adminCommand({getParameter:1,featureCompatibilityVersion:1}).featureCompatibilityVersion.version + " | Rechnungen " + db.getSiblingDB("business_central").invoices.countDocuments({}))'
```

**4 — Ein paar Tage normal arbeiten.** Anmelden, ein Angebot anlegen, eine
Rechnung als PDF öffnen, eine Datei hochladen. Solange die FCV auf 7.0 steht,
ist der Rückweg eine Zeile: im Compose `mongo:7.0` eintragen und
`up -d` — nachgewiesen am 2026-09-10, die Daten kommen unverändert zurück.

**5 — Erst dann die FCV heben.** MongoDB verlangt hier ausdrücklich eine
Bestätigung, und zwar mit dieser Begründung: *„Once you have upgraded to 8.0,
you will not be able to downgrade FCV and binary version without support
assistance."*

```bash
docker exec wawi_mongodb mongosh --quiet -u admin --authenticationDatabase admin \
  --eval 'db.adminCommand({setFeatureCompatibilityVersion: "8.0", confirm: true})'
```

> **Ab hier startet 7.0 nicht mehr.** Der Versuch endet mit `Exited (62)` und
> „Wrong mongod version" im Log — geprüft, nicht zitiert. Der einzige Weg
> zurück ist dann `restore.sh --ernstfall` auf einen 7.0-Stand.

**Was daran geprüft ist.** Der ganze Ablauf ist am 2026-09-10 einmal
durchgespielt worden: ein 7.0-Container mit echten Testdaten (37 Sammlungen,
1.039 Rechnungen), Binärtausch auf 8.0 bei erhaltener FCV, Rückweg auf 7.0
und wieder vor, FCV-Wechsel, und der gescheiterte Rückweg danach. Dazu die
**vollständige Testsuite gegen MongoDB 8.0**: dieselben Fehler-IDs wie gegen
7.0, null Unterschiede in beide Richtungen.

**Der Treiber musste mit.** `pymongo` 4.5 unterstützt MongoDB 8.0 nicht; die
Anwendung läuft deshalb seit demselben Tag auf `motor 3.7.1` / `pymongo
4.18.0`. Wer eine ältere Version des Codes ausrollt, bekommt einen Treiber,
der nicht zum Server passt — beim Rollback (Abschnitt 8c) also darauf achten,
nicht hinter diesen Stand zurückzugehen, solange die Datenbank auf 8.0 steht.

### 8e. Weitere Tools hinter diesem Caddy

Caddy hält 80 und 443. Ein zweites Tool mit eigener Domain hängt sich
deshalb hier ein, statt einen eigenen Proxy davorzustellen: eine Site-Datei
unter `deploy/sites/<name>.caddy`, sein Dienst im Netz `wawi-proxy`, dann
`caddy reload`. Anleitung und Regeln in **`deploy/sites/README.md`**.

Die Site-Dateien sind per `.gitignore` serverlokal. Ein Update mit `git pull`
fasst sie nicht an, `git status --porcelain` bleibt leer. Caddyfile und
Compose-Datei bleiben dafür unverändert; wer dort für ein anderes Tool
etwas ändert, handelt sich bei jedem Update einen Konflikt ein.

---

## 9. Nützliche Befehle

```bash
wawi logs -f backend          # Backend-Log mitlesen
wawi logs -f caddy            # Zertifikatsprobleme und das Zugriffslog
# Zugriffe auf einen Pfad (JSON je Zeile; Tokens stehen dort als ENTFERNT):
wawi logs caddy | grep '"uri":"/api/auth/login'
wawi restart backend
wawi down                     # alles stoppen (Daten bleiben)
wawi down -v                  # ACHTUNG: löscht auch Datenbank und Uploads
```

Sicherung von Hand anstoßen (läuft sonst nachts von selbst, siehe Abschnitt 10):

```bash
~/wawi/deploy/backup.sh
```

---

## 10. Sicherung und Wiederherstellung

Bis 2026-09-09 stand hier ein von Hand getipptes `mongodump` ins
Home-Verzeichnis: unverschlüsselt, ohne Rotation, ohne Kopie außerhalb des
Servers — und **ohne die Uploads**. Die Eingangsrechnungen und die
Frachtdokumente liegen in eigenen Volumes; ein Dump der Datenbank allein hätte
nach einem Ausfall Belege wiederhergestellt, deren Dateien fehlen
(AUDIT.md #37).

### 10a. Einmalig einrichten

**Passphrase anlegen.** Sie verschlüsselt jede Sicherung. Sie steht bewusst
**nicht** in `server.env` — dort steht auch das Datenbankpasswort, und wer
beides hat, hat Sicherung und Schlüssel in einem Griff:

```bash
sudo mkdir -p /etc/wawi
openssl rand -base64 48 | sudo tee /etc/wawi/backup.passphrase >/dev/null
sudo chmod 600 /etc/wawi/backup.passphrase
sudo cat /etc/wawi/backup.passphrase
```

> **Diese Passphrase gehört an einen zweiten Ort** — Passwortmanager, Tresor,
> ausgedruckt im Ordner. Ohne sie ist jede Sicherung wertloses Rauschen, auch
> für dich. Wer sie zusammen mit dem Server verliert, hat kein Backup.

**Einstellungen ergänzen** in `deploy/server.env` (Vorlage in
`server.env.example`): `BACKUP_DIR`, `BACKUP_KEEP_DAYS`,
`BACKUP_PASSPHRASE_FILE`, `BACKUP_VOLUMES`, `BACKUP_REMOTE` und
`BACKUP_MELDUNG_AN`.

**Meldung bei einem gescheiterten Lauf** (seit 2026-11-24). `BACKUP_MELDUNG_AN`
ist die Adresse, an die eine Mail geht; vorher stand ein Fehler nur im Journal.
Verschickt wird über Resend. `RESEND_API_KEY` darf dafür leer bleiben (die
Anwendung verschickt dann weiter nichts): `BACKUP_RESEND_API_KEY` und
`BACKUP_MELDUNG_VON` gelten nur für diese Meldung. Prüfen:

```bash
sudo ./deploy/backup-meldung.sh --test
```

> Steht der ganze Server, startet kein Lauf und es kommt auch keine Mail.

**`BACKUP_REMOTE` darf zunächst leer bleiben** — dann läuft alles außer der
Kopie außer Haus: sichern, verschlüsseln, gegenlesen, rotieren. Was fehlt, ist
allerdings genau die Eigenschaft, für die ein Backup da ist: **den Ausfall
dieser Maschine zu überleben.** Eine Sicherung neben dem Original übersteht die
Ausfälle, die das Original auch überstanden hätte. `backup.sh` sagt das bei
jedem Lauf.

> **Nachtragen ist eine Zeile**, nichts muss neu installiert werden — der
> nächste Lauf nimmt sie. Ein Hetzner-Storage-Box-Ziel sieht so aus:
> `BACKUP_REMOTE=u123456@u123456.your-storagebox.de:wawi`. Zwei Dinge gehören
> dazu: Der Lauf gehört root, also braucht **root** den SSH-Schlüssel
> (`sudo ssh-keygen -t ed25519`, dann
> `sudo ssh-copy-id -p 23 -s u123456@u123456.your-storagebox.de`). Und Hetzner
> bietet rsync auf **Port 23** an; er steht in `/root/.ssh/config`:
>
> ```
> Host *.your-storagebox.de
>     Port 23
> ```
>
> **Ohne eigenen Speicher** geht die Kopie auch nach Google Drive, siehe 10f.

**Probelauf**, er schreibt nichts. Liegt der Klon woanders als in Schritt 3 —
Groß- und Kleinschreibung zählt unter Linux —, dort hinein wechseln; die
Befehle ab hier gehen vom **aktuellen Verzeichnis** aus und kommen deshalb mit
jedem Pfad zurecht:

```bash
cd ~/wawi
./deploy/backup.sh --probelauf
```

> **Der echte Lauf braucht `sudo`**, der Probelauf nicht. Die Passphrase darf
> nur root lesen, `BACKUP_DIR` liegt unter `/var/backups`, und der
> Docker-Socket gehört root — der nächtliche Dienst läuft aus denselben
> Gründen mit `User=root`. Der Probelauf schreibt nichts und kommt deshalb
> ohne aus.
>
> ```bash
> sudo ./deploy/backup.sh
> ```

**Nächtlich einplanen.** Die Unit-Dateien tragen einen Vorgabepfad; `systemd`
kennt kein `~`, und ein absoluter Pfad im Repo stimmt immer nur für genau einen
Server. Deshalb wird beim Installieren der echte eingesetzt, statt die Dateien
zu kopieren und hinterher zu korrigieren:

```bash
cd ~/wawi
for unit in wawi-backup.service wawi-backup.timer wawi-backup-meldung.service; do
  sed "s|/home/aytekin/wawi|$PWD|g" "deploy/$unit" | sudo tee "/etc/systemd/system/$unit" >/dev/null
done
sudo systemctl daemon-reload
sudo systemctl enable --now wawi-backup.timer
systemctl list-timers wawi-backup.timer
```

Gegenprobe, dass der Pfad stimmt:

```bash
systemctl cat wawi-backup.service | grep -E 'WorkingDirectory|ExecStart'
```

### 10b. Was ein Lauf tut

1. `mongodump` der Datenbank
2. beide Upload-Volumes als `tar.gz`, dazu `server.env` und die Gast-Sites
   (`deploy/sites/*.caddy`, seit 2026-11-24)
3. Manifest (Datum, Host, Git-Stand, SHA-256 je Teil)
4. alles zusammen mit GnuPG/AES-256 verschlüsselt
5. **gegengelesen** — entschlüsseln, Inhalt prüfen
6. Kopie nach `BACKUP_REMOTE` und/oder Google Drive (10f); scheitert eine,
   gilt der Lauf als gescheitert und meldet sich
7. Sicherungen älter als `BACKUP_KEEP_DAYS` entfernen

> **Die Sicherung enthält damit auch die Zugangsdaten des Servers.** Sie ist
> verschlüsselt; wer sie **und** die Passphrase hat, hat alles. Deshalb gehört
> die Passphrase nicht an denselben Ort wie die Kopie außer Haus.

Schritt 5 ist kein Beiwerk. Ohne ihn fällt eine kaputte Passphrase, ein volles
Dateisystem oder ein abgebrochenes `gpg` erst am Tag des Ausfalls auf. Schritt
7 kommt bewusst **zuletzt** — andersherum räumte ein Lauf die alten weg und
scheiterte danach an der neuen.

Nachsehen, ob es lief:

```bash
systemctl status wawi-backup.service
journalctl -u wawi-backup.service --since '2 days ago'
ls -lh /var/backups/wawi/
```

### 10c. Den Ernstfall proben

**Eine Sicherung, die nie jemand eingespielt hat, ist eine Vermutung.** Der
Probelauf spielt die Datenbank unter einem anderen Namen ein und rührt weder
den laufenden Bestand noch die Uploads an:

Erst nachsehen, welche Sicherungen da sind — **als root**, denn
`/var/backups/wawi` hat Rechte 700:

```bash
sudo ls -t /var/backups/wawi/
```

Dann den Dateinamen einsetzen:

```bash
sudo ./deploy/restore.sh --datei /var/backups/wawi/wawi-2026-09-09-0320.tar.gz.gpg --probe
```

> **Kein `$(ls …)` im Aufruf.** Der Glob würde von *deiner* Shell aufgelöst,
> bevor `sudo` überhaupt anläuft — und dein Benutzer kommt nicht in das
> Verzeichnis. Übrig bliebe ein leerer Dateiname, `--datei` schluckte das
> nachfolgende `--probe` als Wert, und die Meldung lautete „--probe gibt es
> nicht". Das Skript fängt diesen Fall inzwischen ab und sagt, woran es liegt.

> Beim Zurückspielen braucht **jeder** Gang `sudo` — schon
> `--anschauen` muss die Sicherung entschlüsseln.

In jedem Gang vergleicht das Skript zuerst die Prüfsummen aus dem Manifest und
bricht bei einer Abweichung ab (seit 2026-11-24). Die Uploads liest die Probe
nur, sie spielt sie nicht ein; sie nennt je Volume die Zahl der Dateien.

Am Ende steht, wie viele Sammlungen und Rechnungen angekommen sind. Danach
entfernt das Skript die Probe-Datenbank wieder selbst, auch wenn das
Einspielen mittendrin scheitert (seit 2026-09-25, AUDIT.md #135). Vorher blieb
nach jeder Übung eine vollständige Kopie aller Echtdaten liegen.

Wer in der Probe selbst nachsehen will, hängt `--behalten` an und räumt danach
von Hand auf:

```bash
sudo ./deploy/restore.sh --datei <sicherung> --probe --behalten
docker exec -it wawi_mongodb mongosh -u admin --authenticationDatabase admin
# > db.getSiblingDB('business_central_probe').invoices.countDocuments({})
# > db.getSiblingDB('business_central_probe').dropDatabase()
```

> **Probe von früher noch da?** Eine Übung vor dem 2026-09-25 hat ihre Kopie
> stehen lassen. Einmal nachsehen, ob `business_central_probe` existiert, und
> sie mit dem `dropDatabase()` oben entfernen.

> **Einmal im Quartal reicht** — aber einmal muss sein, und zwar an einem
> ruhigen Vormittag, nicht am Tag des Ausfalls. Wer es tut, notiert Datum und
> Ergebnis; wer es nie tut, hat kein Backup, sondern eine Datei.

Nur hineinschauen, ohne etwas einzuspielen:

```bash
./deploy/restore.sh --datei <sicherung> --anschauen
```

### 10d. Ernstfall

```bash
./deploy/restore.sh --datei <sicherung> --ernstfall
```

Das Skript nennt, was überschrieben wird, und verlangt die Eingabe
`JA, WIEDERHERSTELLEN`. Es hält vorher das Backend an — sonst schriebe die
Anwendung während der Wiederherstellung weiter und man hätte am Ende zwei
Stände vermischt — spielt Datenbank **und** Uploads ein und startet es wieder.

Danach zwei Stichproben, die beide Hälften abdecken:

- eine Rechnung öffnen (Datenbank),
- eine Eingangsrechnungs-Datei herunterladen (Uploads).

### 10e. Wiederherstellung auf einem leeren Server

Der alte Server ist weg. Gebraucht werden drei Dinge: eine Sicherung (aus
`BACKUP_REMOTE`), die **Passphrase** vom zweiten Ort und Zugriff auf das
Repository. Sicherungen von vor dem 2026-11-24 enthalten keine Einstellungen;
dann `server.env` nach Schritt 4 neu anlegen und 4. unten überspringen.

1. Server vorbereiten und Code holen: Schritte 1 bis 3.
2. Passphrase eintragen. Der Befehl wartet auf die Eingabe: einfügen, Enter,
   dann Strg+D.

   ```bash
   sudo mkdir -p /etc/wawi
   sudo tee /etc/wawi/backup.passphrase >/dev/null
   sudo chmod 600 /etc/wawi/backup.passphrase
   ```

3. Die Sicherung auf den Server kopieren, hier nach `/root/sicherung.tar.gz.gpg`.
4. Einstellungen auspacken und an ihren Platz legen:

   ```bash
   cd ~/wawi
   sudo ./deploy/restore.sh --datei /root/sicherung.tar.gz.gpg --einstellungen /root/wawi-einstellungen
   sudo install -m 600 -o "$USER" /root/wawi-einstellungen/server.env deploy/server.env
   sudo find /root/wawi-einstellungen/sites -name '*.caddy' -exec install -m 644 -o "$USER" {} deploy/sites/ \;
   ```

   Das Manifest in der Ausgabe nennt unter `git_commit` den Programmstand der
   Sicherung. Auf genau den gehen, damit Code und Daten zusammenpassen:
   `git checkout <git_commit>`. Erst nach der Wiederherstellung wieder auf
   `main` und das Update nach 8a nachholen.
5. Starten. Den Datenbanknutzer der Anwendung enthält die Sicherung nicht, er
   wird aus `MONGO_APP_PASSWORD` neu angelegt:

   ```bash
   docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d mongodb
   ./deploy/mongo-app-nutzer.sh
   docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
   ```

6. Daten und Uploads einspielen:

   ```bash
   sudo ./deploy/restore.sh --datei /root/sicherung.tar.gz.gpg --ernstfall
   ```

7. Die beiden Stichproben aus 10d, dann die Domain auf den neuen Server zeigen
   lassen (Schritt 2).
8. Sicherung wieder einplanen: die Schleife aus 10a samt `systemctl enable
   --now wawi-backup.timer`, danach `sudo ./deploy/backup-meldung.sh --test`.
9. Aufräumen: `sudo rm -rf /root/wawi-einstellungen`.

### 10f. Kopie nach Google Drive

Ein Freigabelink genügt nicht: Zum Hochladen verlangt Google eine Anmeldung.
Deshalb nimmt ein kleines Skript in deinem Google-Konto
(`deploy/drive-empfang.gs`) die Sicherung an und legt sie in einem Ordner ab.
Der Server kann dort **nur ablegen**, nichts lesen, überschreiben oder löschen.
Geeignet bis 30 MB je Sicherung, ab 20 MB warnt der Lauf.

> **Die Passphrase nie in dasselbe Google-Konto legen.** Sicherung und
> Passphrase zusammen öffnen alles, auch die Zugangsdaten des Servers.

**In Google** (einmalig, mit dem Konto, in dessen Drive die Kopien liegen
sollen):

1. [script.google.com](https://script.google.com) → **Neues Projekt**, Name
   „Wawi-Sicherung“. Den vorhandenen Text löschen, den Inhalt von
   `deploy/drive-empfang.gs` einfügen, speichern.
2. Oben die Funktion **`einrichten`** auswählen, **Ausführen**. Google fragt
   nach der Berechtigung für Drive („nicht überprüfte App“ → *Erweitert* →
   *Zu Wawi-Sicherung wechseln*; es ist dein eigenes Skript). Im Protokoll
   stehen danach der Ordner und die Zeile `BACKUP_DRIVE_KENNWORT=…`.
3. **Bereitstellen → Neue Bereitstellung → Web-App**: *Ausführen als* „Ich“,
   *Zugriff* **„Jeder“** (nicht „Jeder mit Google-Konto“). **Bereitstellen** und
   die Web-App-URL kopieren, sie endet auf `/exec`.

> Bei einem **Firmenkonto** kann „Jeder“ fehlen oder gesperrt sein. Das
> erlaubt der Administrator (Admin-Konsole → Apps → Google Workspace → Drive
> und Docs → Freigabeeinstellungen: Freigabe außerhalb der Organisation).
> Andernfalls ein anderes Konto nehmen.
> Enthält die URL `/a/macros/<domain>/`, und der Lauf meldet „Google verlangt
> eine Anmeldung“: den Teil durch `/macros/` ersetzen.

**Auf dem Server** beide Zeilen in `deploy/server.env` eintragen:

```ini
BACKUP_DRIVE_URL=https://script.google.com/macros/s/…/exec
BACKUP_DRIVE_KENNWORT=…
```

Dann ein echter Lauf:

```bash
sudo ./deploy/backup.sh
```

Er muss mit „Kopie in Google Drive abgelegt“ enden; Google meldet die
Prüfsumme zurück, sonst gilt der Lauf als gescheitert.

Kopien bleiben 90 Tage, mindestens aber die 14 neuesten; ältere wandern in den
Papierkorb. Mehr als sechs Uploads in 24 Stunden nimmt das Skript nicht an.
Ändern: die Zahlen oben im Skript, danach **Bereitstellen → Bereitstellungen
verwalten → Bearbeiten → Neue Version** (die URL bleibt gleich). Kennwort
wechseln: in den Projekteinstellungen die Skripteigenschaft `KENNWORT` löschen,
`einrichten` erneut ausführen und `server.env` anpassen.

Zurückholen: die Datei in Drive herunterladen und nach 10c bzw. 10e verfahren.

---

## 11. Wenn etwas nicht läuft


| Symptom | Ursache / Lösung |
|---|---|
| Build bricht mit „heap out of memory" ab | Zu wenig RAM. Swap anlegen (Schritt 1c). |
| Kein Zertifikat, Caddy-Log zeigt ACME-Fehler | DNS zeigt nicht auf den Server, oder Port 80 ist zu. `dig +short <domain>` und `sudo ufw status` prüfen. |
| Caddy-Log zeigt `lookup ... on 127.0.0.53:53: connection refused` | DNS-Auflösung **im Container** ist kaputt, nicht die Domain. Ursache: der Host nutzt `systemd-resolved`, dessen Stub-Resolver `127.0.0.53` landet über `/etc/resolv.conf` im Container und zeigt dort ins Leere (eigener Netzwerk-Namespace). Fix: `/etc/docker/daemon.json` mit `{"dns": ["1.1.1.1", "8.8.8.8"]}` anlegen, `sudo systemctl restart docker`, danach betroffene Container mit `--force-recreate` neu erzeugen (ein reiner `restart` reicht nicht — die `resolv.conf` eines Containers wird nur beim Erstellen geschrieben). |
| Server-URL erreichbar, aber Login/jede Aktion schlägt fehl, `docker ps` zeigt Container mit alten Namen (`business_central_*` statt `wawi_*`) | Der alte Dev-Stack (`docker-compose.yml`, ohne Caddy) läuft noch parallel zum Server-Stack. Direkt auf `:3000` zugegriffen landet man im Frontend-Container, dessen eingebautes nginx `/api/` auf `127.0.0.1:8001` proxied — das ist der Frontend-Container selbst, dort läuft kein Backend. Fix: die Dev-Container **gezielt über ihren Namen** entfernen, `docker rm -f business_central_nginx business_central_frontend business_central_backend business_central_mongodb` (ohne `-v`, das Datenvolume bleibt), danach `docker-compose.server.yml` sauber hochziehen. Nie beide Stacks gleichzeitig laufen lassen. |
| Start bricht ab mit `error mounting ".../nginx/nginx.conf" ... not a directory` | Es wurde **ohne `-f docker-compose.server.yml`** gestartet, also der Dev-Stack. Dessen früherer `nginx`-Service band eine Datei ein, die es nie gab; Docker legt die fehlende Quelle als Verzeichnis an und scheitert. Der Service ist seit 2026-08-20 aus `docker-compose.yml` entfernt — tritt der Fehler trotzdem auf, ist der Server-Klon älter: `git pull`. Aufräumen: `rmdir nginx/nginx.conf nginx/ssl` (nur leere Verzeichnisse, deshalb `rmdir` statt `rm -rf`), dann Dev-Container wie in der Zeile darüber entfernen. |
| Nach dem Wechsel vom Dev- auf den Server-Stack: Backend wird `unhealthy`, Mongo-Auth schlägt fehl | Beide Compose-Dateien teilen sich denselben Projektnamen `wawi` und damit dasselbe Mongo-Datenvolume. Wurde es zuerst vom Dev-Stack mit dessen fest hinterlegtem Passwort (`business_central_2024`) initialisiert, gilt das weiter — ein abweichendes `MONGO_PASSWORD` in `deploy/server.env` wird beim Start **nicht** nachträglich übernommen (Mongo setzt das Root-Passwort nur beim allerersten Init eines leeren Datenordners). Bei noch leerer/nur Test-DB: `docker volume rm wawi_mongodb_data` und neu hochziehen. Mit echten Daten stattdessen das Passwort in der laufenden Mongo per `mongosh`/`changeUserPassword` auf den Wert aus `server.env` ändern. |
| Login schlägt fehl, obwohl Passwort stimmt | `JWT_SECRET` wurde nach der Anmeldung geändert. Im Browser abmelden / `localStorage` leeren. |
| „405 Method Not Allowed" auf einer neuen Route | Container läuft mit altem Code — hier gibt es kein `--reload`. `up -d --build backend`. |
| PDF-Download öffnet leeres Fenster | Popup-Blocker. Downloads laufen über Top-Level-Navigation (`downloadFile.js`). |

---

## Was dieses Setup bewusst *nicht* ist

Es ist ein Demo-/Vorführ-Deployment, kein Produktivbetrieb. Vor echtem
Wirkbetrieb fehlen mindestens:

- ~~**CORS steht im Code auf `*`.**~~ Erledigt am 2026-09-09: die API liest
  `CORS_ORIGINS`. Für dieses Deployment bleibt die Variable leer — Frontend und
  API laufen hinter Caddy auf derselben Domain, es gibt also keinen
  Cross-Origin-Zugriff.
- ~~**Kein automatisches Backup.**~~ Erledigt am 2026-09-09 (AUDIT.md #37):
  `deploy/backup.sh` mit systemd-Timer, verschlüsselt, rotierend, mit
  Off-Site-Kopie und Wiederherstellungs-Probe (Abschnitt 10). **Offen bleibt,
  was nur der Betreiber tun kann**: `BACKUP_REMOTE` auf ein echtes Ziel
  setzen, die Passphrase an einem zweiten Ort verwahren und den Probelauf
  einmal wirklich machen.
- **Kein Monitoring, kein Log-Versand.**
- ~~`mongodb/init/init-business-central.js` legt einen DB-Benutzer mit fest im
  Repo stehendem Passwort an.~~ Erledigt am 2026-09-09: der Benutzer wurde nie
  benutzt (die App verbindet sich als `admin`) und ist entfernt.
- ~~`docker-compose.prod.yml` ist nicht verwendbar.~~ Erledigt am 2026-09-09:
  die Datei ist gelöscht. Für den Server gilt allein `docker-compose.server.yml`,
  für die lokale Entwicklung `docker-compose.yml`.
