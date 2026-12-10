# CLAUDE.md — Business Central ERP (Lager-/Warenwirtschaftssystem)

Arbeitsanweisungen und Systemüberblick für Claude Code. Sprache im Projekt: **Deutsch**
(UI-Texte, Feldlabels, Commits, Doku). Code-Bezeichner sind Englisch.

---

## 1. Was ist das?

Ein vollständiges Warenwirtschafts-/ERP-System für einen deutschen Verpackungs-/Folienhändler
(Beutel, Folien, Kartonagen). Es bildet die komplette Kette ab:

```
Verkaufsanfrage → Angebot → Auftragsbestätigung
       ↓                ↓
Einkaufsanfrage → Bestellung → Produktionsplan (Lieferungen je KW)
                                     ↓
                            Wareneingang → Kommissionierung → Warenausgang
                                     ↓
                    Pickliste → Fracht → Lieferschein → Rechnung
                                     ↓
                    Buchhaltung (Zahlung, Gutschrift, Mahnwesen, Provision)
```

Interne Bezeichnung: *Business Central* / *Warenwirtschaft*. API-Version 2.1.

---

## 2. Tech-Stack

| Schicht      | Technologie |
|--------------|-------------|
| Frontend     | React 19, React Router 7, **Vite 8** (seit 2026-09-25, vorher CRA + CRACO), Tailwind CSS 3, **shadcn/ui** (Radix), lucide-react, axios, sonner (Toasts), DOMPurify |
| Backend      | **FastAPI** 0.141 / Starlette 1.7 (Python 3.11), Pydantic v2, uvicorn |
| Datenbank    | **MongoDB 8** via `motor` 3.7 / `pymongo` 4.18 (async) — kein ODM, rohe Collections |
| Auth         | JWT (PyJWT, **HS256**) + bcrypt (dafür kein `cryptography`); `cryptography` (Fernet) nur für das Passwort des eigenen Postfachs (§5.9a) |
| PDF          | **WeasyPrint** 70 (HTML→PDF **und** PDF/A-3 mit eingebetteter ZUGFeRD-XML) |
| E-Mail       | **Resend** API; eigenes HTML in Mail-Signaturen bereinigt **nh3** (Rust-„ammonia“, §5.9c) |
| E-Rechnung   | **ZUGFeRD 2.0 BASIC** (Factur-X 1.0) via `lxml` — XRechnung entfernt (reiner B2B-Betrieb; `EInvoiceFormat.XRECHNUNG` in `models/enums.py` ist ein toter Rest) |
| Deployment   | Lokal `docker-compose.yml` (mongodb, backend:8001, frontend:3000, alles auf `127.0.0.1`); Server `docker-compose.server.yml` mit **Caddy** als einzigem Einstieg (80/443). Kein nginx-Proxy mehr (§8) |
| Sonstiges    | Make.com-Webhooks für Transport- **und** Preiskalkulation, beide nur über das Backend |

Paketmanager Frontend: **yarn** (`packageManager: yarn@1.22.22`).

---

## 3. Verzeichnisstruktur

```
/
├── backend/
│   ├── server.py                 # FastAPI-App, Mongo-Setup, CORS, Start-Indizes, Background-Worker
│   ├── einvoice_generator.py     # ZUGFeRD: CII-XML + PDF/A-3-Hülle
│   ├── init_transport_providers.py  # einmaliger Seed der Transportdienstleister (Standalone-Skript)
│   ├── requirements.txt
│   ├── models/                   # Pydantic-Modelle (article, customer, sales, purchase,
│   │                             #   invoice, logistics, sample, stock_article, settings,
│   │                             #   product_template, supplier, user, common, enums)
│   ├── routes/                   # die Domain-Router (siehe unten) + main_router.py
│   │   └── helpers/              # Paket (31 Module): _state, auth, permissions, numbering,
│   │                             #   listen, versand, mail_result, loeschen, auskunft, nutzer,
│   │                             #   rate_limit, betraege, responses, attachments, datev,
│   │                             #   pricing, variants, logistics, inquiries, templates,
│   │                             #   confirmations, folders, merging, suche, updates, ids, …
│   ├── services/                 # pdf_service, pdf_security, email_service, template_renderer,
│   │                             #   logistics_service, sample_service, datev_service,
│   │                             #   customer_analytics, demo_seed/ (Demobestand, §5.16)
│   │   └── templates/            # HTML-Templates je Belegart (je ein render())
│   ├── utils/                    # weight, pricing, tax, address, attachments, uploads,
│   │                             #   mail_guard, format
│   ├── constants/price_calc.py   # Feste Kalkulations-Wertelisten
│   ├── scripts/                  # create_admin.py, seed_demo.py (§5.16), idempotente
│   │                             #   migrate_*.py, repair_*.py
│   └── tests/                    # ~160 pytest-Dateien, überwiegend Integrationstests gegen
│                                 #   laufende API; Testdaten ueber tests/_testdaten.py
├── frontend/src/
│   ├── App.js                    # Routing + Permission-Gates (ProtectedRoute)
│   ├── components/               # Seiten + Feature-Ordner (sales, purchase, logistics,
│   │                             #   warehouse, accounting, settings, samples, shared,
│   │                             #   ui = shadcn)
│   ├── hooks/                    # useConfirm (Sandbox-sicherer Confirm-Dialog), use-toast
│   └── utils/                    # apiClient (die einzige axios-Instanz), itemFingerprint,
│                                 #   downloadFile, propertyResolver, clicheCosts, taxRate,
│                                 #   sessionUser, isoWeek
├── memory/                       # ⭐ Änderungs- und Feature-Log
│   ├── PRD.md                    #   Inhaltsverzeichnis, eine Zeile je Eintrag
│   └── prd/                      #   die Einträge, monatsweise (2026-02 … 2026-09)
│                                 #   plus vorgeschichte.md mit dem Altbestand
├── AUDIT.md                      # Security-/Code-Review vom 2026-09-09 mit Umsetzungsstand
├── AGENTS.md                     # nur ein Verweis hierher (für Codex & Co.)
├── deploy/                       # Caddyfile, README-Server.md, backup.sh, restore.sh, Timer
├── mongodb/init/                 # Init-Skript für den Erststart (in beiden Compose-Dateien gemountet)
├── docker-compose.yml            # lokale Entwicklung
├── docker-compose.server.yml     # Server-Stack mit Caddy (§8)
└── uploads/, backend/uploads/    # Datei-Uploads, gitignored, entstehen zur Laufzeit
```

> **Die Emergent-Altlasten sind am 2026-09-16 entfernt worden** (241 Dateien):
> acht Testskripte im Wurzelverzeichnis mit hart codierter
> `preview.emergentagent.com`-Adresse, dazu `startup.sh`, `.emergent/`,
> `.screenshots/`, `.gitconfig`, `nginx/`, `DEPLOYMENT-CHECKLIST.md`,
> `test_result.md` und die 211 Dateien in `test_reports/`. Nicht wiederbeleben
> — sie zeigten alle auf eine Sandbox, die es nicht mehr gibt.
>
> **Den zweiten Testordner `tests/` im Wurzelverzeichnis gibt es seit
> 2026-09-25 nicht mehr.** Von seinen fünf Dateien aus derselben Zeit waren
> 22 von 91 Tests rot, gegen Endpunkte und Felder, die es nicht mehr gibt.
> Die Duplikaterkennung am Artikel-Endpunkt ist nach
> `backend/tests/test_variante_doppelt_api.py` überführt, der Rest war
> abgedeckt oder wertlos (feste Sandbox-IDs, reine „antwortet 200“-Aufrufe).
> **Tests gehören ausschließlich nach `backend/tests/`.**

> **Das Änderungs-Log ist die wichtigste Kontextquelle.** Dort steht jedes
> Feature und jeder Bugfix mit Datum, Ursache und betroffenen Dateien.
> `memory/PRD.md` ist seit 2026-09-16 nur noch das **Inhaltsverzeichnis** — es
> listet alle 225 Einträge mit Titel und Datum und verweist auf die Monatsdatei.
> **Nie eine Monatsdatei am Stück lesen**: den Titel im Index suchen, dann in
> `memory/prd/JJJJ-MM.md` danach greppen und nur diesen Abschnitt lesen. August
> und September sind mit 260 bzw. 190 KB weit jenseits dessen, was sich nebenbei
> laden lässt.

---

## 4. Backend-Architektur

### Router (`backend/routes/`, alle unter Prefix `/api`)

| Modul | Wächter (§5.8) | Inhalt |
|-------|----------------|--------|
| `auth.py` | keiner | Login/Register, User-CRUD, Passwortwechsel, Download-Token |
| `dashboard.py` | keiner (nur angemeldet) | Kennzahlen |
| `oeffentlich.py` | keiner, **ohne Anmeldung** | `GET /public/imprint`: Betreiber, Empfänger und Protokollfrist für Impressum und Datenschutzerklärung; `GET /public/branding`: Firmenname und Logo (§5.8) |
| `customers.py` | `master_data` | Kunden, Interessenten, Historie, Analytics (Sales/Products/Documents), DSGVO-Auskunft |
| `customer_files.py` | `master_data` | Kundendateien/Druckdaten, Auswahlliste `GET /print-files/…` (§5.9) |
| `suppliers.py` | `master_data` | Lieferanten |
| `articles.py` | `master_data` | Artikel + Varianten + Lagerbestand/Bewegungen |
| `samples.py` | `master_data` | **Musterlager** — Buchung aus dem Wareneingang, Bestand je Artikel/Variante, Bewegungshistorie |
| `stock_articles.py` | `stock` | **Lagerware** — Stammsätze mit Festpreis und Mindestbestand, Zugangsbuchung (§5.5c) |
| `warehouse.py` | `stock` | Wareneingang, Kommissionierung, Warenausgang, Toleranzprüfung, Abweichungs-Mails |
| `sales.py` | `sales` | Verkaufsanfragen, Angebote (inkl. Direktanlage, §5.1b), Auftragsbestätigungen, Laufzettel, Ordner, Konvertierungen, PDFs/E-Mails |
| `purchase.py` | `purchase` | Einkaufsanfragen, Bestellungen, `POST /price-calculations/webhook` |
| `production_plan.py` | `purchase` | **Produktionsplan + Lieferungen** samt Suche — alle Routen unter `/production-plan` stehen nur hier (seit 2026-09-25 an einer Stelle, bis 2026-12-10 in `purchase.py`) |
| `logistics.py` | `logistics` | Pickliste, Frachtgruppen, angemeldete Fracht, Lieferscheine, Lager-Pick, Transportdienstleister + Transport-Webhook |
| `invoices.py` | `accounting` | Ausgangsrechnungen, Gutschriften, Storno, Skonto, Vorkasse/Schlussrechnung, Kundenguthaben, E-Rechnung |
| `dunning.py` | `accounting` | **Mahnwesen** samt Mahnlauf je Kunde (§5.6c); bis 2026-12-10 in `invoices.py` |
| `commissions.py` | `commissions` | **Provisionen** und Handelsvertreter; bis 2026-12-10 in `invoices.py` |
| `incoming_invoices.py` | `accounting` | **Eingangsrechnungen** samt Datei-Upload; bis 2026-12-10 in `invoices.py` |
| `datev.py` | `accounting` | **DATEV-Export**: Buchungsstapel (Vorschau/Download), Debitorenliste |
| `settings.py` | `settings`; die Nachschlage-GETs (`lese_router`) nur angemeldet (§5.8) | Firmendaten, Notiz-Templates, E-Mail-Anlagen, Produkteinstellungen, Geschäftsregeln samt Auszug `/business-rules/forms`, Nummernkreise, DB-Reset |
| `product_templates.py` | `settings`; die vier Lese-GETs (`lese_router`) nur angemeldet (§5.8) | **Dynamischer Formular-Builder** + Feld-Bibliothek + Preis-Kalk-Mapping |

Der größte Router ist `sales` mit rund 3600 Zeilen, `purchase` hat 2900,
`invoices` 2500, `warehouse` knapp 2000 — die Fachlogik ist nur teilweise
nach `services/` ausgelagert. Zusammen rund 360 Endpunkte.

**`invoices.py` und `purchase.py` sind am 2026-12-10 aufgeteilt worden.**
Aus `invoices.py` (von 3851 auf 2531 Zeilen) kamen Mahnwesen, Provisionen und
Eingangsrechnungen in eigene Router, aus `purchase.py` (von 3607 auf 2916)
der Produktionsplan.

- **Eine reine Verschiebung:** jede Funktion wörtlich, jede Route mit
  demselben Pfad, demselben Wächter und derselben API-Beschreibung.
  Verglichen je Schritt, alt gegen neu: 363 Routen, die Auflösung von 367
  Beispielanfragen samt geprüftem Recht, und `openapi.json`.
- **`sales.py` ist bewusst nicht aufgeteilt:** Anfragen, Angebote und
  Auftragsbestätigungen sind dort ineinander verschränkt, rund 20
  Testdateien lesen die Datei über ihren Namen — der Gewinn stünde in keinem
  Verhältnis.
- Wer eine verschobene Funktion sucht: `routes/dunning.py`,
  `routes/commissions.py`, `routes/incoming_invoices.py`,
  `routes/production_plan.py`.
- **Wer einen Router neu schneidet**, bindet ihn in `main_router.py` mit dem
  Wächter und dem Tag seiner Herkunft ein und zeigt die Gleichheit wie oben.
  `tests/test_permissions.py` und `tests/test_produktionsplan_routen.py`
  zählen die Routen je Pfadanfang und prüfen ihr Modul.

Registrierung: `routes/main_router.py` → `api_router` → `server.py`. Kein
Sub-Router trägt einen eigenen Prefix, der vollständige Pfad steht am Dekorator.
DB-Injection über `set_database(db)` → `routes/helpers/_state.py` (`get_db()`).

### Services

- **`pdf_service.py`** — alle Belege-PDFs, einheitliches Branding aus `company_settings`.
- **`email_service.py`** — Versand via Resend, Sprachen DE/EN/TR.
- **`template_renderer.py`** — *Single Source of Truth* für die Darstellung von
  Template-Werten (Alternativen, select/multiselect, toggle, date, Bedingungen,
  `allow_multiple`). PDF- und E-Mail-Service delegieren hierhin — **nie duplizieren**.
- **`logistics_service.py`** — Packing-Item-Enrichment, Split, geplanter Versand,
  Lieferschein-Nummern, FIFO-Lager-Pick, Lager-Kunde, Warnstufen der Lagerware.
- **`sample_service.py`** — einzige Zubuchung ins Musterlager (§5.5b).
- **`datev_service.py`** — EXTF-Buchungsstapel und Debitorenliste, ohne DB (§5.7).
- **`pdf_security.py`** — WeasyPrint-`url_fetcher` nur für `data:` und die
  Escape-Helfer für Nutzertexte im PDF-HTML (AUDIT.md #5).
- **`customer_analytics.py`** — Umsatz-/Produkt-/Dokument-Aggregationen.
- **`templates/`** — je Belegart ein Modul mit `render()`, das das HTML für
  `pdf_service` liefert.

### Background-Worker

`server.py::_scheduled_packing_sends_worker` — läuft alle 60 s und schaltet
Packing-Items mit fälligem `scheduled_send_at` von `offen` auf `in_verpackung`.
Beim Herunterfahren bricht `shutdown_event` ihn ab und wartet auf ihn, **bevor**
der Mongo-Client zugeht (seit 2026-09-25, AUDIT.md #125).

---

## 5. Zentrale Konzepte

### 5.1 Produkt-Templates (wichtigstes Architekturkonzept)

Statt fester Produkteigenschaften-Felder gibt es **pro Artikel genau ein aktives,
dynamisches Formular-Template** (1:1-Bindung, Unique-Constraint).

- Admin-UI: `/settings/product-templates` (`ProductTemplatesPage.js`, 1441 Z.)
- Feldtypen: `text`, `number`, `textarea`, `select`, `multiselect`, `toggle`, `date`
- Optionen tragen Übersetzungen (`translations: {en, tr}`); interner Key wird
  serverseitig per `slugify(label)` erzeugt.
- **Feldname und Einheit** (seit 2026-12-04). Auch das Feld trägt
  `translations: {en, tr}`, hier für seinen **Namen**; ein Zahlenfeld dazu
  `unit` („Stück“) und `unit_translations`. Gepflegt im Template-Editor und in
  der Feld-Bibliothek (`settings/feldTexte.js` baut Entwurf und Payload für
  jeden Weg: anlegen, ändern, duplizieren, aus der Bibliothek übernehmen).
  - Gelesen wird nur über `template_renderer.field_label` und `field_unit`:
    in der Sprache des Belegs, ohne Eintrag deutsch. Vorher stand der Feldname
    in jeder Sprache deutsch da.
  - Die Einheit hängt am Wert („500 Stück“, auch an jeder Alternative), in
    Mail, PDF und in der App (`templateValueFormat.feldEinheit`; die App zeigt
    die deutsche). Nur am Zahlenfeld: der Server leert sie bei jedem anderen
    Typ (`product_templates._einheit_nur_an_zahlen`).
  - **Die Mail der Einkaufsanfrage zeigt je Feld eine Zeile mit Namen**
    (`template_renderer.build_template_lines`): „Karton: 500 Stück“. Bis
    2026-12-04 standen alle Werte ohne Namen in einer Zeile („Luftloch 5 / 500
    / Ja“); eine Zahl, ein Schalter oder ein Datum sagte dem Lieferanten
    nichts. Unterfelder stehen in der Zeile des Elternfelds („Stanzung:
    Luftloch, Durchmesser 5 mm“), mehrere Einträge mit „ / “, Alternativen
    mit „alternativ“. In einer Gruppe „Weitere Maße“ steht ein Feld einmal
    oben, wenn es für alle gilt, sonst bei seiner Position
    (`split_group_specs` je Feld). Vorschau und Mail nutzen dieselben Zeilen.
  - **Der Name ist je Feld abschaltbar** (im Editor „Bezeichnung zeigen“,
    Vorgabe an). Abgeschaltet bleibt die Zeile, nur der Name davor fällt weg
    („Euroloch“ statt „Stanzung: Euroloch“); ein Unterfeld entscheidet für
    sich („Luftloch, 5 mm“). Entschieden wird nur in
    `template_renderer.name_zeigen`. Ein **Ja/Nein-Feld zeigt den Namen
    immer** („Ja“ allein sagt nichts): der Editor bietet den Schalter dort
    nicht an, der Server setzt ihn zurück.
    - **Gilt für die Mail der Einkaufsanfrage und alle Beleg-PDFs** (seit
      2026-12-09; vom 2026-12-04 bis dahin nur für die Mail, der Kunde
      wollte ihn „komplett“). `build_template_specs` liefert dann `""` als
      Namen, `build_template_specs_html` nur den Wert; auch der
      Beschreibungstext der Rechnungsposition
      (`invoices.build_article_description`) folgt dem.
    - **Gespeichert als `show_label_in_mail`** – der Feldname stammt aus der
      Zeit, als es nur die Mail war, und bleibt, damit bestehende Templates
      ihre Einstellung behalten. Nicht umbenennen ohne Migration.
    - Die App zeigt den Namen immer (Formular und `TemplateValuesDisplay`).
    - Gruppen der Mail ordnen über den Feld-Schlüssel zu
      (`build_template_lines_keyed`), nicht über den Namen: zwei Felder ohne
      Namen fielen sonst zusammen.
  - **Ein ausgeschalteter Schalter fällt weg, in Mail und PDF** (im PDF seit
    2026-12-09, vorher stand dort „Nein“), außer an ihm hängt ein sichtbares
    Unterfeld. Nie angefasst stand er schon immer nicht da, „Nein“ kam nur
    nach An- und Ausschalten.
  - `tests/test_template_feldnamen.py`.
- **Versionierung**: Jede Feldänderung erhöht `version` + Snapshot in
  `product_template_versions`. Belege speichern `template_id` + `template_version`.
- **Alternativen** (`allow_alternatives`): Wert wird als `{primary, alternatives: []}`
  gespeichert. Werden bei der **Angebotsfreigabe** (`ApprovalModal`) auf einen Einzelwert
  aufgelöst und propagieren dann in AB/Bestellung/Produktionsplan/Rechnung.
- **Material- und Druck-Alternativen** (Kernfelder, `material_alternatives`/
  `print_alternatives`) wählt dieselbe Freigabe (seit 2026-11-27, Schritt D):
  bei einer Position mit Preiszeilen voller Identität als **Zelle der Maske**
  (Material × Druck × Menge), sonst über Auswahllisten wie bisher.
  `sales/quote/freigabeAuswahl.freigabePosition` schreibt die gewählte
  Spezifikation in die **Hauptfelder** (daran hängen AB, Bestellung,
  Rechnung, Laufzettel, Artikel und Klischee-Faktor, unverändert) und sichert
  die angebotene Hauptauswahl **einmalig** in `offered_spec`. Das Angebot
  zeigt danach weiter das Angebotene; AB und Bestellung tragen kein
  `offered_spec`. Regeln in §5.4 („Freigabe“).
- **Bedingte Felder** (`condition: {field_key, values[]}`): Feld nur sichtbar, wenn
  Elternfeld passenden Wert hat. Logik ist in Frontend (`shared/templateValueFormat.evaluateCondition`,
  von `DynamicFormRenderer` und `decorationFields` importiert)
  und Backend (`template_renderer.is_field_visible`) **gespiegelt** — beide Seiten
  immer synchron halten. Verglichen wird auf beiden Seiten als Text in derselben
  Schreibweise (`conditionText` ↔ `bedingungs_text`, seit 2026-09-25, AUDIT.md
  #124). Vorher zeigte die Maske bei einem Wert `2.0` oder einem als Zahl
  gespeicherten Auslöser ein Feld, das im PDF fehlte.
  `tests/test_bedingung_gespiegelt.py` ruft beide Seiten mit denselben Fällen
  auf, die JS-Seite über Node (`tests/_node.js_aufrufen`).
- **`allow_multiple`**: mehrere Instanzen eines Feldes mit eigenen Kind-Feldern.
  Storage: `template_values[key] = [{ [key]: <wert>, children: {…} }, …]`
- Werte laufen als `template_values` durch die gesamte Belegkette und werden in
  Anzeige (`TemplateValuesDisplay`), PDF und E-Mail gerendert.
- **„Schmücken"** (kundenspezifischer Zusatztext, Original bleibt stehen) funktioniert
  auch auf Template-Feldern. Speicher ist das flache `item.decorations`; Kernfelder
  nutzen ihren blanken Namen (`material`, `print_sides`), Template-Felder das Präfix
  **`tpl:<key>`** bzw. **`tpl:<key>#<instanz>`** (1-basiert über das *rohe*
  Instanz-Array). Konvention gespiegelt in `template_renderer.decoration_key` und
  `frontend/src/components/shared/decorationFields.js`.

### 5.1a Geteilte Frontend-Module fürs Template-System

Um die Spiegelungen nicht weiter zu vervielfachen, liegen sie je einmal in
`frontend/src/components/shared/`:

| Modul | Inhalt | genutzt von |
|-------|--------|-------------|
| `templateSchema.js` | Schema-Loader + Cache (`loadTemplateSchema`) | `TemplateValuesDisplay`, beide `DecorateArticleModal` |
| `templateValueFormat.js` | `formatTemplateValueText`, `evaluateCondition`, `getPrimary/getAlternatives` | `DynamicFormRenderer`, `decorationFields` |
| `decorationFields.js` | `buildDecoratableFields`, `decorationKey`, `pickApplicableDecorations` | beide `DecorateArticleModal`, `TemplateValuesDisplay` |
| `articleSearch.js` | `sucheProdukte` — Produktsuche über Name **und** Artikelnummer aus schlanker Auswahl und Artikelsuche am Server (§5.10); `matchArticles` (Suche über alle geladenen Artikel) ist seit 2026-11-25 entfernt | `InquiryPositionForm`, `logistics/stock/StockArticleModal`, `quote/AddPositionModal` |
| `useProduktAuswahl.js`, `useArtikelSuche.js` | Produktauswahl ohne Artikel (`GET /articles/lookup`, `mitArtikeln`, `ladeFuer`) und entprellte Artikelsuche am Server (§5.10) | alle Positionsformulare und Detailseiten; `useArtikelSuche` auch die Produktliste |
| `useSeitenListe.js` | Übersicht seitenweise vom Server: Seite und Suche in der URL, Suche entprellt, veraltete Antworten verworfen, Rückfall auf die letzte Seite, Auswahl nur für die sichtbare Seite (§5.10) | Kundenliste (`customers/useKundenliste`), Produktliste (`articles/useProduktliste`) |
| `contactLabels.js` | `CONTACT_FUNCTIONS`, `contactName`, `contactFunctionLabel`, `SALUTATIONS`/`salutationLabel` (Anrede, §5.9c) | `SupplierInfoCard`, `SupplierDetailPage`, `CustomerContactsSection`, `CustomerBasicFields` |
| `articleFields.js` | `zusatzmasse`, `hatMaterial`/`hatDruck`/`hatLaenge` (Meterware ohne Länge, `has_length`; eine eingetragene Länge hält das Feld), `templateVorbelegung`, `neuePosition`, `staffelnBereinigt` — welche Felder ein Produkt hat und wie daraus eine Angebotsposition wird, samt Staffelmengen | `AddPositionModal`, `QuoteItemCard`, `PositionSpecifications` |
| `masse.js` | `masseText`, `masszahl`, `massFehlt` — „400 x 300 mm“, ohne Länge „Breite 400 mm“, kein Strich als Ersatz; gespiegelt in `utils/format.masse_text` (§7), ohne Importe | alle Maßanzeigen der Positionen, Pickliste, Wareneingang, Produktionsplan, Produktliste, Reiter „Artikel“ |
| `useTableSort.js` | `useTableSort`, `<SortableTh>`, `creatorSortName` — klickbare Spaltenköpfe der Belegübersichten | Verkauf, Einkauf, Buchhaltung, Lager (Wareneingang) |
| `belegStatus.js`, `StatusBadge.jsx`, `BelegStatusFeld.jsx`, `useVorgaenge.js` | Wort und Farbe je Belegstatus und Vorgangsstufe, `<StatusBadge>` (nur Belegstatus), `<BelegStatus>` und `belegAnzeige` (eine Pille: eigener Status oder Vorgangsstand), `statusSortwert`, `anzeigeOptionen`, Vorgangsstand je Projekt (§5.14) | alle Belegseiten, Projektfenster, Produkthistorie, Kundenverlauf, Suche |
| `StaffelmengenFeld.jsx` | Staffelmengen einer Position: Eingabe in Tausend, gespeichert in Stück, erste Zeile = Menge (§5.1b) | `InquiryPositionForm` (Verkaufsanfrage), `purchase-inquiries/InquiryPositionCard` (Einkaufsanfrage) |
| `preiszeilenErzeugen.js` | `preiszeilenDerPosition` — **die einzige Erzeugung** der Preiszeilen (Material × Druck × Menge) samt Abgleich mit dem Bestand, `variantenLabel`, `staffelMengen`, Texte (`materialText`, `druckText`, `mengenText`); ohne React (§5.4) | `purchase/inquiry/VariantsTable.generateVariants` (Angebotsformular, VA-Vorschau), `variantenZuStaffeln`, Einkaufsanfrage-Karte und -Detailseite |
| `preiszeilenGruppen.js`, `PreiszeilenTabelle.jsx` | Maske der Preiszeilen: Block je Druck, Zeile je Material (+ Lieferant/Lieferzeit), Mengen als Spalten (`preiszeilenGruppen`), `fehlendeAngaben`/`keineAngeboten` (auch die Pflichtprüfung „Angebot erstellen“), `fehlendHinweis` (Hinweis je Tabellenzeile), Schalter „Anbieten“, Block „Nicht zugeordnete Preiszeilen“; Preisfeld als Prop, dazu Erweiterungen fürs Angebot (`zelleZusatz`, `zeileNachher`, `wochenZusatz`, `lieferantFelder`, `preisTestId`, `hinweisOptionen`, §5.4) | `purchase/inquiry/PurchaseInquiryItemCard` (Anzeige und Bearbeiten), `salesinquiry/SalesInquiryItemCard` (Vorschau, `vorschau`), `sales/quote/QuoteItemCard.QuoteVariantsSection` (Angebot, VK je Zelle) |
| `useCreatorFilters.js` | Ersteller-Filter der Belegübersichten, gemeinsam und je Benutzer gemerkt (siehe unten) | Verkaufsanfragen, Angebote, AB, Einkaufsanfragen, Bestellungen |
| `utils/vertreterKuerzel.js` (in `utils/`, weil es reine Nutzerlogik ohne Komponente ist, neben `sessionUser.js`) | `vertreterKuerzel(nutzer)`, `kuerzelZuNutzer(users, id)` (nimmt das fertige `kuerzel` der schlanken Liste, leer → „–“), `nutzerTitel`/`verkaeuferTitel` (der Name als `title`) — das Kürzel der Spalte „Vertreter“ (siehe unten) | Verkaufsanfragen, Angebote, AB, Einkaufsanfragen, Bestellungen, Profilseite |
| `useMitarbeiterAuswahl.js` | die schlanke Mitarbeiterliste `GET /users/lookup` (§5.11), einmal geladen, Ladefehler über `utils/ladefehler` | die fünf Belegübersichten (Kürzel, Ersteller-Filter), `VerkaeuferFeld` (`useMitarbeiter`) |

**Sortierung der Übersichten** (seit 2026-08-19): Die Seite meldet je Spalte
nur, **welchen Wert** sie sortiert (`accessors`), die Darstellung bleibt bei ihr —
„Ordner" zeigt ein Auswahlfeld, „Vertreter" ein Kürzel. Sortiert wird der
angezeigte Wert (beim Ordner also sein Name, nicht die ID); einzige Ausnahme ist
der Vertreter, wo `creatorSortName` nach dem Namen statt nach dem Kürzel
sortiert. Das Kürzel selbst bildet nur `utils/vertreterKuerzel` (seit
2026-11-25): zwei Buchstaben des Vornamens + einer des Nachnamens, groß
(„Torben Andreas“ → „TOA“), nur Vorname → drei Buchstaben, ohne Vornamen →
drei Zeichen vor dem „@“, unbekannter Nutzer → „–“. Vorher stand die Regel
sechsmal im Code, und die Verkaufsanfragen lasen `u.name` (gibt es nicht) und
zeigten „AE“ aus der Adresse; `tests/test_vertreter_kuerzel_einmal.py` sucht
nach eigenen Fassungen. **In Angebots- und AB-Liste ist der Vertreter der
Verkäufer** (seit 2026-11-26, §5.11): Kürzel, `title`, Sortierung und der
Filter „Meine“ (im Browser, `matchesCreatorFilter`) laufen über
`verkaeuferId(beleg)` = `seller_id`, sonst `created_by`. Die anderen
Übersichten bleiben beim Anleger – in der Verkaufsanfrage ist er der
Verkäufer. Im Backend steht dieselbe Regel als
`utils/format.vertreter_kuerzel` (Laufzettel „Betreuer“, §5.13), gespiegelt
(§7, `tests/test_vertreter_kuerzel_gespiegelt.py`). **Die Listen bekommen
das Kürzel seit 2026-11-26 fertig vom Server** (`GET /users/lookup`, §5.11)
und laden die Nutzer über `shared/useMitarbeiterAuswahl`, nicht mehr über
`GET /users` (nur Admins – für alle anderen stand „–“); `title` ist der
Name, nicht mehr die E-Mail-Adresse. `tests/test_keine_volle_mitarbeiterliste.py`
sucht nach `apiClient.get('/users')` (Ausnahme: Mitarbeiterverwaltung). **Leere Werte stehen immer unten**, in beide Richtungen — ein Beleg
ohne Ordner ist keine „kleinste" Sortierung, sondern eine fehlende Angabe.
Vorbelegung ist jeweils die fachlich sinnvolle Reihenfolge — Belege „Erstellt,
neueste zuerst", Rechnungen nach Rechnungsdatum, das Mahnwesen „am längsten
überfällig zuerst", der Wareneingang nach KW.

**Gruppierte Tabellen sortieren über die Gruppe, nicht über die Zeile:**

- `PurchaseOrdersPage` — die Gruppe der Teilbestellungen steht dort, wo ihre
  erste Bestellung in der Sortierung landet.
- `SalesQuotesPage` — dasselbe für die Quellen eines Sammelangebots (§5.1c).
- `WarenEingangTab` — sortiert wird die **Bestellgruppe**, damit sie zusammen
  bleibt. Klickbar sind deshalb nur Spalten mit Bedeutung auf Gruppenebene: KW,
  Bestellung und Kunde (stehen einmal je Gruppe), Soll- und Ist-Menge (Summe),
  „Logistik" (erledigt erst, wenn alle Positionen raus sind). „Produkt / Maße",
  „Toleranz" und „Muster" gehören zur einzelnen Position und bleiben
  absichtlich unsortierbar.

**Der Ersteller-Filter bleibt stehen** (seit 2026-11-11). Verkaufsanfragen,
Angebote, AB, Einkaufsanfragen und Bestellungen teilen sich **eine** Auswahl
(`shared/useCreatorFilters`, Rückgabe wie `useState`). Vorher setzte jede Liste
sie bei jedem Öffnen auf „nur meine“ zurück.
- Gemerkt im `localStorage` unter `wawi.erstellerFilter.<userId>` als
  JSON-Array von User-IDs; `[]` ist „Alle Ersteller“ und wird so gemerkt.
- Kein oder unlesbarer Eintrag: die Vorgabe wie bisher, nur der eigene
  (`getDefaultCreatorFilters`). Ohne Speicher läuft die Seite weiter, nur ohne
  Gedächtnis – es ist eine Bequemlichkeit, keine Einstellung.
- Ist die Nutzerliste geladen und nicht leer, fallen IDs heraus, die es nicht
  mehr gibt (gelöschter Zugang); bleibt nichts, gilt „Alle Ersteller“. Sonst
  filterte eine tote ID die Liste dauerhaft leer. Der Hook hängt dafür an den
  IDs als Text, nicht am Array.
- Tests: `shared/useCreatorFilters.test.js`.

**Nicht sortierbar sind die kartenbasierten Listen** — Eingangsrechnungen
(`IncomingInvoicesTab`), Warenausgang (`WarenAusgangTab`) und Kommissionierung
(`VerpackungTab`). Sie haben gar keine Kopfzeile zum Anklicken; die
Kommissionierung gruppiert zudem nach Kunde und Palette, eine flache Sortierung
würde die Gruppen auseinanderreißen.

**Kunden und Ansprechpartner haben kein Feld `name`.** Ein Kunde hat `company`
oder Vor-/Nachname, ein `ContactPerson` hat `first_name`/`last_name`/`function`
(Enum, kein `role`). Wer `c.name` liest, rendert stillschweigend nichts — das
war bis 2026-08-17 im Kunden-Dropdown der Einkaufsanfrage und bei den
Ansprechpartnern der Bestellung der Fall. Für Kontakte gibt es dafür
`shared/contactLabels`, für Kunden `customerLabel` in
`purchase-inquiries/usePurchaseInquiries.js`.

**Produktsuche:** `sucheProdukte(produkte, begriff, treffer)` liefert
`{ article, variants }`, wobei `variants` **nur die Treffer** über die
`article_number_7` enthält (Namen aus der schlanken Auswahl, Nummern vom
Server, §5.10). Bis 2026-11-24 rechnete das `matchArticles` im Browser über
alle geladenen Artikel; seit 2026-11-25 ist es entfernt. Die
Oberfläche zeigt sie als eigene, eingerückte Zeilen unter dem Produkt; ein Klick
darauf setzt Produkt **und** Artikel in einem Patch. Wer eine Nummer eintippt,
meint genau diesen Artikel und soll sie nicht im zweiten Feld erneut suchen.
Bis 2026-08-16 filterte `InquiryPositionForm` trotz des Platzhalters
„Name, Nummer" ausschließlich über den Produktnamen.

**Produktliste und Reiter „Artikel“** (seit 2026-10-12):
- Die Produktliste (`ArticlesPage`, Logik in `articles/useProduktliste`) ist
  seit 2026-11-25 eine **Tabelle zu 50 je Seite** wie die Kundenliste (§5.10):
  Spalten Produkt (Name, darunter die Beschreibung gekürzt), Artikel
  (`variant_count`, Tausenderpunkt) und Status („Aktiv“/„Stillgelegt“,
  `produkt-inaktiv-{id}`). Seite, Suche und „Stillgelegte anzeigen“ stehen in
  der URL (`?seite=&q=&stillgelegte=1`). Der Name wird am Server gesucht
  (`GET /articles/lookup?q=`), die Artikelnummer über `shared/useArtikelSuche`
  (ab 2 Zeichen). Artikel-Treffer stehen als eigener Block **über** der
  Tabelle, je Produkt eine Gruppe `produkt-artikeltreffer-{Produkt-ID}`, je
  Artikel eine Zeile `artikeltreffer-{Artikel-ID}` mit Nummer, Produktname und
  Kurzangaben (`articles/produktAnzeige.kurzangaben`). Ein Klick öffnet das
  Produkt mit `?artikel=<nummer>`: Reiter „Artikel“, Nummer im Suchfeld, ein
  einzelner Treffer aufgeklappt. Artikel stillgelegter Produkte erscheinen nur
  mit eingeschaltetem Schalter. Gelöscht wird nur im Löschmodus (eine Seite,
  `POST /articles/bulk-delete`); den Löschknopf je Zeile gibt es nicht mehr.
- Der Reiter „Artikel“ ist eine Tabelle, eine Zeile je Artikel, aufklappbar.
  Die Spalte „Merkmale“ zeigt die Template-Werte im Klartext, meist der
  einzige Unterschied zwischen zwei Artikeln mit gleichen Maßen (der
  Fingerprint hält sie auseinander, §5.2). Aufgeklappt stehen alle Maße,
  Material samt Optik und Verbund, Druck samt Motiv und `TemplateValuesDisplay`.
- Gesucht wird im Klartext über Nummer, Maße (auch „200x300“, „12,5“ und
  „12.5“), Material, Druck und Template-Werte. Jedes Wort muss vorkommen
  (`article-detail/artikelSuche.js`). Die Schemata lädt
  `article-detail/useArtikelSchemata` einmal je Template und Version. Der Hook
  hängt an den Schlüsseln als Text, nicht am Array; eine je Rendern neue Liste
  ließe ihn sonst ohne Ende neu rendern.
- **Ein neues Produkt hat keine Artikel.** Sie entstehen über
  `sales._auto_link_articles`, sobald das Produkt in Anfrage oder Angebot
  vorkommt. Bis 2026-10-12 legte die Oberfläche einen leeren „Standard“ an
  (ohne Nummer, ohne Spezifikation) — nicht wieder einführen.
- **Gelöscht wird ein Artikel über seine ID** (seit 2026-11-25):
  `DELETE /articles/{id}/variants/{variant_id}` (nur Admin, wie das Produkt;
  der Wächter verlangt `can_delete_master_data`), auch aus der gefilterten
  Liste. Vorher über die Stelle in `article.variants` und ein ganzes Array per
  `PUT` – dabei ging ein inzwischen angehängter Artikel verloren, und es reichte
  das Bearbeiten-Recht. Über `PUT` mit `variants` reicht es weiterhin; die
  Oberfläche geht diesen Weg nicht mehr. `filterArtikel` liefert weiter
  `{ variant, index }`, `index` ist nur noch Zeilenschlüssel für Artikel ohne ID.
- **Stammdaten speichern lässt die Artikel stehen** (seit 2026-11-25):
  `useArticleDetail.saveArticle` schickt alles außer `NICHT_STAMMDATEN`
  (`variants`, `id`, `created_at`, `updated_at`); ein `PUT` ohne `variants`
  schreibt die Artikel nicht (§5.10). Die Seite schreibt nie mehr die
  Artikelliste.
- **Reiter „Historie“:** Den Artikel wählt man über `article-detail/ArtikelAuswahl`,
  ein durchsuchbares Feld mit derselben Suche. Jede Option zeigt Nummer, Maße,
  Material, Druck und Merkmale. Pfeiltasten wählen vor, Enter übernimmt,
  Escape schließt. Welche Artikel es gibt, sagt weiter der Server
  (`daten.artikel`); die Angaben dazu kommen aus den Artikeln, die die
  Detailseite schon geladen hat.

**Artikel und Produkt löschen nur ohne Verweise** (seit 2026-11-12). Vorher
ließen sich beide löschen, obwohl Belege, Lagerbestand, Lagerware oder Muster
auf sie zeigten. **Jeder Verweis sperrt**, auch aus einem alten, abgelehnten
oder stornierten Beleg (Lieferschein, Gutschrift und Storno holen Artikel- und
Warennummer beim Drucken aus dem Produkt).
- **Die Fundstellen stehen einmal**, als Daten in
  `routes/helpers/artikel_verweise.FUNDSTELLEN`: die Positionen von
  Verkaufs-/Einkaufsanfrage, Angebot, AB, Bestellung, Rechnung, Gutschrift,
  Lieferschein und dem alten `production_plan`, dazu `packing_items`
  (Pickliste und Lagerbestand), `stock_articles`, `sample_articles`,
  `decorated_articles`. Rechnung und Gutschrift führen keine `variant_id` im
  Modell; dort zählt auch die Artikelnummer (`variant_number`,
  `article_number`). `verweise_auf_varianten` und `verweise_auf_produkte`
  fragen je Sammlung **einmal**. Die gemerkten Kunden-Artikelnummern (§5.15)
  sperren nicht, sie gehen mit (`gemerkte_nummern_entfernen`).
- **Artikel:** `DELETE /articles/{id}/variants/{variant_id}` und
  `PUT /articles/{id}` mit `variants` ohne eine gespeicherte Variante (über
  ihre `id`) geben **409**, wenn etwas auf sie zeigt – „Artikel 1234567 lässt
  sich nicht löschen – er kommt vor in: 3 Angeboten, 1 Bestellung,
  Pickliste/Lagerbestand (2 Positionen).“ Geschrieben wird dann nichts. Die
  Oberfläche (`useArticleDetail.deleteVariant`) zeigt die Meldung im Toast.
  Das `DELETE` entfernt per `$pull` über die ID, nur solange der Artikel die
  gelesene Nummer trägt (sonst 409); ein gleichzeitig angehängter Artikel
  bleibt. **Lücke:** verknüpft ein gleichzeitig gespeicherter Beleg genau
  diesen Artikel zwischen Prüfung und `$pull`, zeigt er danach ins Leere –
  wie beim Produkt, ohne Transaktion nicht zu schließen.
- **Doppelte Varianten** (gleicher Fingerprint) legt `PUT` weiter zusammen,
  aber es bleibt **die mit Verweisen** (vorher immer die erste); zeigen
  Verweise auf zwei, 409 („lassen sich nicht zusammenlegen“).
  `duplicate_variants_removed` bleibt.
- **Produkt:** `DELETE /articles/{id}` (Admin) nur ohne Verweise, sonst 409
  mit „stattdessen stilllegen“. `POST /articles/bulk-delete` löscht die
  freien und nennt die übrigen in `nicht_geloescht: [{id, name, grund}]`
  (additiv, `deleted_count` wie bisher); die Produktliste zeigt beides im
  Toast (`utils/produktAuswahl.mehrfachLoeschenText`).
- **Stilllegen** statt löschen: `Article.is_active`, Schalter „Aktiv“ im
  Reiter „Details“ (Bearbeiten-Modus, `article-active-toggle`). Die
  Produktliste blendet inaktive aus und zeigt sie mit dem Kennzeichen
  „Inaktiv“ nur über „Inaktive anzeigen“ (`articles-show-inactive`), auch für
  die Suche. Die Auswahlfelder für neue Positionen und Stammsätze filtern über
  `utils/produktAuswahl.waehlbareProdukte(articles, gewaehlteId)`, ein schon
  gewähltes bleibt sichtbar: `InquiryPositionForm` (Verkaufsanfrage,
  Angebot-Neuanlage), `AddPositionModal`, Einkaufsanfrage
  (`InquiryPositionCard`), Schnellanlage (`QuickPurchaseOrderModal`),
  Lagerware (`StockArticleModal`). **Kein Server-Riegel:** bestehende
  Vorgänge (Umwandlungen, Nachbestellen) laufen weiter, der Server lehnt ein
  inaktives Produkt nicht ab. Einzelne Artikel lassen sich nicht stilllegen.
- Tests: `tests/test_artikel_loeschen.py` (mit Sucher, siehe §6),
  `utils/produktAuswahl.test.js`, `ArticlesPage.test.js`,
  `article-detail/ArticleDetailsTab.test.jsx`,
  `purchase/purchase-inquiries/InquiryPositionCard.test.jsx`.

**Legacy-Warnung:** In `models/enums.py` existieren noch alte Enums
(`BoxType`, `InlayType`, `DieCutType`, `MaterialFinish` …). Die zugehörigen
statischen Item-Felder wurden **entfernt** — nicht wiederbeleben, alles Neue gehört
ins Template-System. Ausnahmen, die bewusst Kernfelder blieben: `material`,
`material_thickness`, `material_look`, `print_sides`, `color_count`, `print_motif`,
Maße (`width`, `length`, `bottom_*`, `header_size`, `side_pocket`, `folds`, `flap`),
`weight_per_1000`, `compound_materials`, `staffed_prices`.

### 5.1b Wie ein Angebot entsteht

Vier Wege führen zu einem `sales_quote` — drei Konvertierungen und seit
2026-08-14 die **Direktanlage**:

| Weg | Endpunkt |
|-----|----------|
| Verkaufsanfrage → Angebot | `POST /sales-inquiries/{id}/convert-to-quote` |
| Einkaufsanfrage → Angebot (Hauptweg, bringt Varianten + EK mit) | `POST /purchase-inquiries/{id}/convert-to-quote` |
| Schatten-Quote beim Quick-Create aus dem Produktionsplan | `purchase.py` |
| **Direkt, ohne Anfrage** | `POST /sales-quotes` (UI: Verkauf → Angebote → „Neues Angebot") |
| **Duplizieren eines bestehenden Angebots** | derselbe `POST /sales-quotes` (UI: Detailseite → „Duplizieren") |
| **Aus Lagerware** | derselbe `POST /sales-quotes`, Position mit `is_stock_item` (§5.5c) |
| **Mehrere Angebote zusammenführen** | `POST /sales-quotes/combine` (§5.1c) |

Das PDF des Angebots (Aufbau, Materialalternativen, Versandkosten je
Stückzahl, Preisgültigkeit 10 Tage) steht in §5.5i.

**Aus der Verkaufsanfrage kommt kein Einkaufspreis als VK** (seit
2026-11-25, §5.5g). Der Vorab-Dialog „Angebot erstellen“
(`QuotePreCheckModal`) lässt das Pflichtfeld „Verkaufspreis/1000“ leer; daneben steht
nur als Hinweis „Letzter Einkaufspreis: 123,45 €/1000 (BEST-…, TT.MM.JJJJ)“
aus der **jüngsten** RPT-Angabe mit Preis (`salesinquiry/letzterEinkauf`,
`data-testid="precheck-letzter-ek-{index}"`). Der eingegebene VK geht
ausdrücklich im Rumpf mit (`{"items": [{"position_number", "price_per_1000"}]}`,
eine unbekannte oder doppelte Nummer ist 422) und gilt immer. Ohne Rumpf nimmt
`convert-to-quote` den gespeicherten Positionspreis nur, wenn er keinem
RPT-Preis gleicht (`utils/rpt.ohne_ek_preis`), sonst 0. Vorher belegte der
Dialog das Feld mit dem RPT-Preis vor, und wer ihn nicht überschrieb, bot
zum Einkaufspreis an.

Die Preiszeilen der Einkaufsanfrage (je **Material × Druck × Menge**, mit
Lieferant, EK und „Anbieten“), die der Hauptweg ins Angebot mitbringt, folgen
beim Speichern der Spezifikation (`purchase/inquiry/variantenZuStaffeln` →
`shared/preiszeilenErzeugen`, seit 2026-10-13 den Staffeln, seit 2026-11-27
voll): gestrichene Mengen und entfernte Alternativen nehmen ihre Zeilen mit,
neue Mengen und Alternativen bekommen Zeilen ohne Preis (neue Mengen einer
Kombination mit Lieferant, Lieferzeit und „Anbieten“), die übrigen behalten
EK und Kalkulation. Regeln in §5.4 („Preis je Kombination“).

**Im Angebot gleichen Formular und Detailseite die Zeilen ab** (seit
2026-11-27, Schritt C). Das Neuanlage-Formular (`useQuoteForm`) baut neu, sobald
sich eine Kombination ändert – die Signatur kommt aus
`kombinationen(position)` und kennt Druck, Druck-Alternativen und Optik; die
Preise anderer Kombinationen hält der Orphan-Cache (Schlüssel
`zeilenSchluessel` + Lieferant). Die Detailseite gleicht beim Speichern jede
Position mit Zeilen ab (`quote/zeilenAbgleich.positionenAbgleichen` →
`preiszeilenDerPosition`). **Bekommt eine Position ihre ersten Mengen**, geht
die Zeile ohne Menge mit **allen** Werten (EK, VK, Kalkulation, Lieferant,
Lieferzeit, Transportzeiten, „Anbieten“, `id`) auf die Zeile der Basismenge;
weitere Mengen erben nur Lieferant, Lieferzeit und „Anbieten“ – dieselbe Regel
gilt in der Einkaufsanfrage. Ausgenommen sind Lagerware und **freigegebene
Positionen ohne `offered_spec`**: dort stehen in den Hauptfeldern schon die
gewählten Werte, ein Abgleich nähme die Zeilen des ursprünglichen
Hauptmaterials aus dem Angebot. Seit Schritt D schreibt die Freigabe
`offered_spec` (§5.4), danach wird wieder abgeglichen – gegen das Angebotene.

**Eine Position an ein bestehendes Angebot** hängt `POST /sales-quotes/{id}/items`
an (UI: Detailseite → „Position hinzufügen", seit 2026-10-07). Derselbe Weg wie
die Direktanlage: `build_quote_item` baut die Position, `_auto_link_articles`
verknüpft sie mit einem Artikel oder legt einen neuen an; Positionsnummer und
Summen kommen vom Server. Geschrieben wird nur, solange das Angebot so viele
Positionen hat wie gelesen. `ordered`, `converted`, `merged` und `cancelled`
nehmen keine Position mehr an (409). Vorher schickte der Dialog das ganze
Angebot per `PUT` — dort entsteht **kein** Artikel. Im Bearbeiten-Modus der
Detailseite ist der Knopf gesperrt, sonst verwürfe das Neuladen ungespeicherte
Änderungen bzw. das spätere Speichern die neue Position.
**Staffelmengen** gehen dort seit 2026-10-12 auch: die erste Zeile ist die
Menge, jede weitere eine Staffel mit eigenem VK. Ab zwei Mengen baut
`articleFields.neuePosition` `staffed_prices` und je Menge eine Variante
(Aufbau wie `generateVariants`, VK in `selected_vk_per_1000`, auch ohne
Material); EK und Lieferant kommen im Bearbeiten-Modus dazu. Eine Menge
bleibt eine einfache Position. Staffeln einer **bestehenden** Position
lassen sich weiter nicht ändern.

**Der Artikel folgt der Spezifikation** (seit 2026-11-12, mit dem Betreiber
abgestimmt). `PUT /sales-quotes/{id}` ruft `_artikel_folgt_spezifikation`.
Vorher speicherte das `PUT` Positionen, ohne zu verknüpfen: wer auf der
Detailseite Maße, Material, Druck oder Template-Werte änderte – oder in der
Freigabe eine Alternative wählte –, behielt den **alten** Artikel. Angebot,
AB, Lieferschein und Rechnung druckten dessen Nummer, Bestellung,
Wareneingang und Lager erbten dessen `variant_id`, die Produkthistorie
rechnete ihm den Vorgang zu, und die Kunden-Artikelnummer wurde für ihn
gemerkt.

1. **Nur geänderte Positionen.** Geändert heißt: der Fingerprint
   (`generate_variant_property_hash` über `ARTIKEL_SPEZ_FELDER`, dieselbe
   Liste wie `_auto_link_articles`) der gespeicherten Position (über die
   Positions-`id`) weicht vom mitgeschickten ab, oder das Produkt ist ein
   anderes. „89“ gegen 89.0, `""` gegen `None` oder eine Template-Alternative
   `{primary, alternatives}`, die zu ihrem `primary` aufgelöst wird, ist
   keine Änderung. Geänderte Positionen laufen durch `_auto_link_articles`
   (passender Artikel, sonst ein neuer). Eine neu mitgeschickte Position mit
   Produkt und ohne `variant_id` wird verknüpft wie bei `…/items`.
   **Unveränderte bleiben**, auch Altbestand, dessen Spezifikation schon
   nicht zum Artikel passt; schickt der Browser für sie eine andere
   `variant_id`, gilt die gespeicherte – eine bewusste Artikelwahl gibt es am
   Angebot nicht. **Lagerware nie**, Positionen ohne Produkt nie. Gilt in
   jedem Status, in dem das `PUT` Positionen speichert, auch `sent` und
   `approved`. `variants[]` und `selected_*` zählen nicht: die Position trägt
   ihr Material selbst, `convert-to-purchase-order` wählt danach die passende
   Variante für Preis und Lieferant.
2. **Erst nach allen Prüfungen** (`filter_update`, `validiere_gegen`,
   Status, Ordner, Anhänge), direkt vor dem Schreiben: ein abgelehntes `PUT`
   legt keinen Artikel an.
3. **Die Kunden-Artikelnummer folgt dem Artikel** (§5.15).

**Die Freigabe ist der häufigste Fall.** Das `ApprovalModal` schreibt die
gewählte Material-/Druck-Alternative und die aufgelösten Template-Alternativen
in die Positionsfelder und speichert per `PUT`; danach trägt die Position den
Artikel der gewählten Ausführung, und Bestellung und AB übernehmen ihn.
Wahl „Original“ bzw. `primary` ändert nichts. `approve` selbst fasst die
Positionen nicht an.

Die Detailseite meldet nach dem Speichern im Erfolgs-Toast „Position N:
Spezifikation geändert – Artikel jetzt 1234567.“ (`shared/artikelWechsel.js`,
Vergleich über die Positions-`id`) und lädt den Stand des Servers neu.
Nicht betroffen: `PUT /order-confirmations/{id}` – die AB ist das
Kundendokument und folgt dem Angebot.
Tests: `tests/test_angebot_artikel_folgt_spezifikation.py`,
`shared/artikelWechsel.test.js`, `SalesQuoteDetailPage.test.js`.

**Dieselben Bausteine an den übrigen Wegen** (seit 2026-11-12). Sie stehen in
`routes/helpers/artikel_verknuepfung.py` (`ARTIKEL_SPEZ_FELDER`,
`auto_link_articles`, `spez_geaendert`, `artikel_folgt_spezifikation`);
`sales.py` behält die alten Namen `_auto_link_articles` und
`_artikel_folgt_spezifikation`. Vorher blieb an diesen Wegen der Artikel
stehen, wo die Spezifikation sich geändert hatte – und der Wareneingang
kopiert die `variant_id` der Bestellposition ins Lager (§5.5a):

| Weg | was passiert |
|---|---|
| Einkaufsanfrage → Angebot (`convert-to-quote`) | alle Positionen durch `auto_link_articles`, vor `ergaenze_kunden_artikelnummern`. Vorher blieb eine Position aus einer direkten Einkaufsanfrage ohne gewählten Artikel für immer ohne (und ohne gemerkte Kunden-Artikelnummer, §5.15); eine in der Anfrage geänderte Spezifikation behielt die alte `variant_id`. Positionen ohne Produkt (`unknown`) bleiben ohne |
| Einkaufsanfrage → Bestellung aufs Lager (`convert-to-order`) | dito, nach allen Prüfungen und vor der Nummer. **Lagerware bleibt bei ihrem Artikel**: `is_stock_item` oder `(article_id, variant_id)` ist ein Lagerware-Stammsatz (`purchase._lagerware_positionen`) – die Einkaufsanfrage kennt `is_stock_item` nicht, und „Nachbestellen“ belegt etwa die Farbanzahl mit „0“ vor; ein neuer Artikel stünde im Lager neben der Lagerware |
| Angebot → Bestellung (`convert-to-purchase-order`) | ändern die Übernahmen aus `selected_*`/`selected_*_alt` die Spezifikation (die Oberfläche schreibt sie nicht mehr, per API geht es), bekommt die Bestellposition den passenden Artikel; sonst bleibt die `variant_id` des Angebots. Lagerware nie |
| `PUT /purchase-orders/{id}` | §5.5d, „Der Artikel folgt der Spezifikation“ |

Tests: `tests/test_bestellung_artikel_verknuepfung.py`.

Die Direktanlage geht, weil **kein** Folgeschritt auf `sales_inquiries` zugreift —
Freigabe, PDF, E-Mail, AB und Bestellung kommen ohne Anfrage aus. Zu beachten:

- **`sales.py::build_quote_item` ist die einzige Feldliste** für die
  Angebotsposition; `convert_inquiry_to_quote`, `POST /sales-quotes` und seit
  2026-11-25 auch „Einkaufsanfrage → Angebot“ nutzen sie gemeinsam. Sie normalisiert `unit_price`/`total_price`, zieht
  `supplier_delivery_time_*` aus dem Lieferantenstamm und **spiegelt die
  Basis-Variante auf Positionsebene** — `convert-to-purchase-order` fällt auf die
  Positionsfelder zurück und gruppiert über `item.supplier_id`.
- **`price_per_1000` ist der VK**, der Einkauf steht in
  `purchase_price_per_1000` – auf **jedem** Weg, auch „Einkaufsanfrage →
  Angebot“ (seit 2026-11-25). Bis dahin baute `convert_purchase_inquiry_to_sales_quote`
  eine eigene Fassung und schrieb den **EK** nach `price_per_1000` (Menge × EK
  nach `total_price`), den VK daneben nach `sales_price_per_1000`, das
  `QuoteItem` nicht kennt und die Freigabe abstreift. Eine Position ohne
  Varianten (eine Menge, ein Material – der Normalfall) stand damit auf
  Detailseite, in den Summen, auf AB und Rechnung zum Einkaufspreis; mit
  Varianten nannte das AB-PDF einen Betrag zum EK. Heute:
  - Preis = VK der Einkaufsposition (`sales_price_per_1000`, etwa aus der
    Kalkulation; nie ein RPT-Preis, §5.5g), sonst der VK der Basis-Variante,
    sonst **0** – nie der EK. Neue Positionen tragen kein
    `sales_price_per_1000` mehr.
  - Die Antwort nennt `positions_without_price`, die Einkaufsanfrage meldet
    sie per Toast und **springt ins neue Angebot** (seit 2026-11-26,
    `purchase/inquiry/ohneVerkaufspreis.zielNachUmwandlung`; der Toast bleibt
    beim Seitenwechsel stehen). Ohne Leserecht auf den Verkauf
    (`can_view_sales`) leitete `ProtectedRoute` aufs Dashboard um – dann
    bleibt man bei der Einkaufsanfrage. „Verkaufsanfrage → Angebot“ sprang
    schon immer ins Angebot. Den VK einer einfachen Position trägt man im
    Angebot ein („Verkaufspreis/1000“); die Einkaufsanfrage hat bewusst kein
    VK-Feld.
  - Altbestand: `python -m scripts.pruefe_ea_angebote` (liest nur).
    Tests: `test_ea_angebot_vk.py`, `test_pruefe_ea_angebote.py`, Vitest
    `quote/eaAngebotVk.test.jsx`.
- **Kein Angebot ohne Verkaufspreis** – für **jedes** Angebot, gleich auf
  welchem Weg es entstand (seit 2026-11-26; vom 2026-11-25 an zuerst nur aus
  der Einkaufsanfrage). Gratis-Positionen gibt es nicht; eine Position zu 0
  ist ein vergessener Preis und endete in einer Rechnung über 0.
  - **Gesperrt** (409 mit den Positionsnummern, `sales.assert_verkaufspreise`):
    Freigabe, Versand (erste Prüfung, vor Empfänger, Bremse und Rendern) und
    Angebot → AB. Bestellung, „Als Kopie neu bestellen“ und Sammelangebot
    laufen über die Freigabe.
  - **Regel** `utils/pricing.ohne_verkaufspreis` (gespiegelt in
    `sales/quote/verkaufspreis.js`): vor der Freigabe eine Position ganz ohne
    VK (keine Variante mit VK, kein `price_per_1000`/`sales_price_per_1000`);
    fehlt nur einzelnen Staffeln der Preis, warnt die Detailseite
    (`staffelnOhnePreis`). **Nach der Freigabe zählt die gewählte Staffel**:
    hat die Variante zu `selected_quantity` keinen VK, ist das gesperrt, auch
    wenn eine andere Staffel einen hat – vorher fiel die Rechnung dann auf den
    Preis der Basis-Staffel oder auf 0.
  - **Ausgenommen:** nur abgewählte Positionen (`approved: false`).
    **Lagerware zählt wie jede Position** (seit 2026-11-26): ihr Festpreis
    steht in `price_per_1000` (Varianten hat sie keine, §5.5c). Der
    Stammsatz kann ohne Preis sein (`stock_articles.price_per_1000` ist
    optional, die Migration legt Stammsätze ohne Preis an); Picker und
    Deep-Link belegen dann 0 vor, das Formular speichert die Position ohne
    Rückfrage, und erst die Freigabe sperrt. Der Preis bleibt im Angebot auch
    bei Lagerware bearbeitbar. Das Schatten-Angebot der Schnellanlage
    (`quick-create`) entsteht schon freigegeben und läuft an der Sperre vorbei.
  - Oberfläche: an der Position „Kein Verkaufspreis – Freigabe, Versand und
    AB gesperrt“ (`quote-kein-vk-{index}`, auf der AB nur „Kein
    Verkaufspreis“); der Freigabe-Dialog sperrt den Knopf für eine gewählte
    Staffel ohne VK (`approval-ohne-vk`).
  - Tests: `test_angebot_ohne_vk_gesperrt.py` (samt Spiegel über Node).
- **`prepare_inquiry_for_mongo` nie für Angebote**: es dedupliziert Positionen
  (`deduplicate_inquiry_items`). Im Angebot sind zwei Positionen mit gleicher
  Spezifikation, aber anderer Menge oder anderem Lieferanten legitim. Für die
  ID-Vergabe gibt es `helpers/inquiries.ensure_item_ids`.
- `_auto_link_articles` und `generate_project_number()` laufen bei der
  Direktanlage **im Endpunkt** — sonst gäbe es weder Artikel-Variante noch
  Projektnummer. Vor dem `insert_one` validiert der Endpunkt einmal gegen
  `SalesQuote`, weil ein unvollständiges Item sonst erst als 500 auf der
  Detailseite aufschlüge (`response_model`).
- Die Transportkalkulation läuft bei der Direktanlage **nicht** automatisch
  (Make.com-Webhook, und der VK steht dort oft erst nach der Variantenwahl fest).

Frontend: `sales/quote/form/` (`useQuoteForm` + `QuoteFormView` +
`QuotePositionForm`). **Die Menge wird nicht separat erfasst** — die erste
Staffelmenge *ist* die Menge (`useQuoteForm.positionQuantity`), genau wie in der
Anfrage (`useSalesInquiries.handleSubmit`), wo die erste Zeile mit „Menge:"
beschriftet ist. Der Preisblock zeigt sie nur an. Wiederverwendet werden
`InquiryPositionForm` (Prop `showOrderImport={false}` blendet den
RPT-/Bestellimport-Block aus) und
`QuoteVariantsSection` aus `QuoteItemCard` im **Adapter-Modus**
(`editing={true}`, `quote={{ status: 'draft' }}`, `editForm`/`setEditForm` =
Formular-State — deshalb ist der State ein Objekt
`{ items, subtotal, tax_amount, total_amount }`). Summenlogik einmalig in
`quote/quoteTotals.js`. Das Formular legt **nur an**; bestehende Angebote werden
weiter auf der Detailseite bearbeitet.

**Interessent aus der Kundensuche** (seit 2026-11-26): „+ … als Interessent
anlegen“ in Anfrageformular und „Neues Angebot“ öffnet den Dialog
`shared/InteressentSchnellanlage` – Firma Pflicht, Straße, PLZ, Ort, Land
optional. `POST /customers/quick-create` nimmt `InteressentSchnellanlage`
(`company`, optional `billing_address` über `DeliveryAddressCreate`: Straße,
PLZ, Ort nicht leer, sonst 422) und speichert die Anschrift als `Address`;
so steht sie gleich auf dem Angebot. Ohne Anschrift wie bisher nur der Name.
Optional dazu ein **Ansprechpartner** (Vorname, Nachname, E-Mail, Telefon,
Funktion aus `shared/contactLabels.CONTACT_FUNCTIONS`, Vorgabe „Einkäufer“):
er entsteht nur mit mindestens einem Namen, geprüft über
`ContactPersonCreate` (E-Mail über `EmailStr` wie im Kundenformular, 422 bei
Unsinn), als `is_primary`. Sein Name steht zusätzlich als Vor-/Nachname am
Kunden – daraus druckt das Angebot „z.Hd. Vorname Nachname“
(`pdf_service._format_customer`), wie bei einem im Kundenformular erfassten
Namen. Die INT-Nummer wird nach den Prüfungen gezogen (§5.3).

**Duplizieren** ist kein eigener Endpunkt, sondern dasselbe Formular mit
Vorbefüllung: „Duplizieren" navigiert auf `/sales/quotes?duplicate=<id>`,
`useQuoteForm.loadTemplateQuote` lädt das Angebot und mappt es über
`positionFromQuoteItem`. Die neue Nummer wird also erst beim Speichern gezogen —
ein Abbruch hinterlässt keinen Beleg und keine Lücke im Nummernkreis. Details:

- **Die Kopie ist eigenständig**: eigene Angebots- **und** Projektnummer, Status
  `draft`, `approved: false`. `copied_from_quote_id`/`-number` am Beleg sind
  reine Herkunftsangabe (Badge „Kopie von ANG-…" auf der Detailseite).
- **Nicht mitkopiert**: Freigabe (`approved`, `selected_quantity` und die
  `selected_*`-Auswahlen aus dem `ApprovalModal`), Teillieferungen,
  Transportkalkulation, Laufzettel, Anfrage-Verweise. Die Kopie durchläuft die
  Freigabe von vorn — würde man `selected_material` & Co. mitnehmen, überschriebe
  eine alte Auswahl in `convert-to-purchase-order` still die im Formular
  geänderte Spezifikation.
- **Die Kopie startet vom Angebotenen** (seit 2026-11-27): trägt die Position
  `offered_spec`, kommen dessen Werte zurück in die Hauptfelder, `offered_spec`
  und `selected_*` gehen nicht mit – beim Duplizieren
  (`useQuoteForm.positionFromQuoteItem`), bei der Kopie für eine neue
  Bestellung (`_kopierte_position` über `utils/preiszeilen.wie_angeboten`)
  und im Sammelangebot (§5.1c, nur bei einem freigegebenen und zurück auf
  Entwurf gesetzten Angebot von Belang). Preiszeilen kommen wie bisher mit
  neuen IDs mit.
- **Positions- und Varianten-IDs werden neu vergeben**, sonst trügen zwei Belege
  dieselben.
- **Kundenwechsel ist erlaubt.** Dann kopiert `adoptAttachmentsForCustomer` die
  Positionsanhänge über `POST /customer-files/{id}/copy` in die Ablage des neuen
  Kunden — ohne das hingen sie am Beleg, wären aber in dessen Druckdaten
  unsichtbar (gleiche Logik wie beim Bestellimport in `useSalesInquiries`).
- **Schon bestellt? Dann als Kopie neu bestellen** (seit 2026-10-12). Zu
  einem Angebot gibt es nur einen Bestellsatz (`convert-to-purchase-order` →
  409, AUDIT.md #12). „Weiterreichen → Bestellung" bietet stattdessen
  `POST /sales-quotes/{id}/copy-for-new-order` an: eine Kopie nach denselben
  Regeln wie oben, aber **am Server** gebaut (`KOPIE_OHNE`,
  `_kopierte_position`) und über `create_sales_quote` angelegt — also mit
  dessen Prüfungen (inaktiver Kunde, Nummer erst nach der Validierung). Die
  Kopie ist Entwurf ohne Freigabe; die Detailseite öffnet über
  `?freigeben=bestellen` den Freigabe-Dialog und bestellt danach über den
  normalen Weg (`ApprovalModal.onApproved`). `vorherige_bestellungen` an der
  Kopie und `_herkunft_der_bestellung` an deren Bestellung sind **nur
  interne** Hinweise, nicht auf PDF und Mail an den Lieferanten. Am Original
  ändert sich nichts; es zeigt seine Kopien über `GET /sales-quotes/{id}/copies`
  (beim Lesen ermittelt). Verlangt `can_create_sales`, gesperrt für
  zusammengeführte und stornierte Angebote und ohne bestehende Bestellung.
- **Die übernommenen Varianten dürfen nicht neu erzeugt werden**: `loadTemplateQuote`
  belegt `variantSigRef` und den Orphan-Cache vor, sonst liefe der
  Regenerierungs-Effekt einmal los und ersetzte die geladenen Varianten samt
  EK/VK durch frisch generierte.

**Angebot → Bestellung läuft in benannten Schritten** (seit 2026-12-10, ohne
Verhaltensänderung). `sales.convert_quote_to_purchase_order` war mit 394
Zeilen die längste Funktion des Systems; der Endpunkt ist jetzt die Abfolge
der Schritte (55 Zeilen), die Schritte stehen in
`routes/helpers/bestellung_aus_angebot.py`:

| Schritt | Funktion |
|---|---|
| 1 Prüfen (404, 400, 409) | `angebot_zum_bestellen` |
| 2 Lagerware: gedeckt wird nicht bestellt, die Fehlmenge schon | `freigegebene_positionen`, `lagerware_aufteilen` (`lager_deckung`), `assert_etwas_zu_bestellen` |
| 3 Positionen aufbereiten: gewählte Einzelwerte, freigegebene Zeile, Auswahl-Metadaten heraus | `positionen_aufbereiten` → `bestellposition` |
| 4 Durchnummerieren, `quote_position_number` bleibt | `durchnummerieren` |
| 5 Wunsch-KW aus dem Laufzettel | `wunsch_kw` |
| 6 Belegnummer ziehen, je Lieferant eine Bestellung | `bestellungen_bauen` (`nach_lieferant_gruppieren`) |
| 7 Antwort, Zusätze nur wenn es etwas zu melden gibt | `antwort_bauen` |

- **Die Belegnummer zieht weiter der Endpunkt, hinter allem, was ablehnen
  kann** (§5.3). Die Absagen stehen jetzt in den Schritten 1 und 2 —
  `test_nummer_nach_pruefung.py` sieht sie dort nicht. Dafür hält
  `tests/test_bestellung_aus_angebot.py` die Reihenfolge per `ast` fest: kein
  Schritt nach der Nummer kann mit 400/404/422 ablehnen, auch nicht über
  einen Umweg.
- **Nachweis:** altes und neues Backend an derselben Datenbank, 35 Angebote
  (ein und mehrere Lieferanten, Staffelmenge mit Einzelwerten, Lagerware voll
  und teilweise gedeckt, Klischee, Wunsch-KW, alle Absagen): Antwort und
  angelegte Bestellungen gleich.
- Wer eine Regel dieser Umwandlung ändert, tut es im Schritt; die Sucher
  (`test_bestellsumme_eine_quelle`, `test_klischee_ek_bestellung`,
  `test_bestellung_artikel_verknuepfung`, `test_preiszeilen_gespiegelt`)
  prüfen seitdem dort.

### 5.1c Sammelangebot (mehrere Angebote zusammenführen)

`POST /sales-quotes/combine` ist das Gegenstück zu `POST /purchase-orders/combine`
— mit **umgekehrtem gemeinsamem Nenner**: dort der Lieferant (eine
Sammelbestellung darf bewusst die Ware mehrerer Kunden bündeln), hier der
**Kunde**. Ein Angebot geht an genau eine Adresse; wären mehrere Kunden erlaubt,
hingen die Positionsanhänge (Druckdaten, §5.9) zudem an fremden Kundenablagen.

**Sammelbestellung: Kunde je Position** (seit 2026-11-26, Entscheidung des
Betreibers). Der Kopf einer Sammelbestellung trägt Kunde, Angebot und
Projektnummer der **ersten** Quelle (`combine_purchase_orders`). Bis dahin
lasen Wareneingang, „an die Logistik geben“, Muster, Abweichungs-Mail und
Nachproduktion daraus: die Ware aller Kunden lief unter dem ersten – auf
Pickliste, Lieferschein und Rechnung, mit dessen Etiketten, Palettentyp und
KW-Wunsch –, und eine Lager-Nachbestellung kam nie im Lagerbestand an.

- **Die eine Stelle:** `helpers/sammelbestellung.quelle_der_bestellposition(db,
  order, item, cache)` liefert Kunde, Angebot, Projektnummer und die
  Quellbestellung einer Position (über `source_order_number`); ohne
  Sammelbestellung den Kopf. Fehlt die Quellbestellung (Bestand), gilt
  `source_customer_id`/`_name` der Position, sonst der Kopf – nie ein Abbruch.
- **Genutzt von:** `warehouse.get_incoming_items` (Kunde, Kontakt und
  E-Mail der Abweichungs-Mail, KW-Wunsch je Zeile; der Gruppenkopf nennt alle
  Kunden der Bestellung), `warehouse.send_to_logistics` und
  `logistics.create_packing_items_from_order` (Kunde, Angebot, Laufzettel,
  neutrale Etiketten, Palettentyp, KW-Wunsch der Verpackungsposition – eine
  Position der Lager-Quelle steht damit im Lagerbestand, §5.5a), Muster aus
  dem Wareneingang (`samples.create_sample_from_incoming`; aus der
  Kommissionierung zählt der Kunde der Verpackungsposition),
  Abweichungs-Mail (§5.5) und Nachproduktion (`warehouse.create_reorder`:
  Kunde, Angebot und Projektnummer der Quelle, die Position ohne `source_*` –
  „Bestellt“ hängt sie an die AB ihres Angebots).
- **Unverändert:** Produktionsplan (eine Zeile je Sammelbestellung),
  Projektnummer und Kopf der Sammelbestellung.
- **Folge für die Bedienung:** „Palette gruppieren“ in Pickliste und
  Kommissionierung lässt nur Positionen **eines** Kunden zu (die Regel gab es
  schon, sie griff bei Sammelbestellungen bisher nie). Eine Fracht braucht keine
  Gruppe – einzelne Positionen lassen sich anmelden.
- **Gemischte Fracht: Hinweis, keine Sperre.** `POST /registered-freight`
  nimmt Positionen mehrerer Kunden an; die Fracht trägt dann
  `mixed_customers` (Klartextnamen, Lager-Kunde zählt mit; gespeichert und in
  der Antwort). Lieferschein und Rechnungen gehen an den Kunden der
  Fracht. „Fracht anmelden“ fragt vorher nach
  (`logistics/freight/gemischteKunden.gemischteFrachtFrage` über `useConfirm`);
  Frachtliste und Warenausgang zeigen „Mehrere Kunden“ (`GemischteKundenBadge`).
- **Bestand:** keine Reparatur. `python -m scripts.pruefe_sammelbestellung_kunden`
  (liest nur) nennt Verpackungspositionen mit falschem Kunden samt Fracht,
  Lieferschein und Rechnung.
- Tests: `tests/test_sammelbestellung_kunde_je_position.py`, Vitest
  `logistics/freight/gemischteKunden.test.js`.

| | Sammelbestellung | Sammelangebot |
|---|---|---|
| gemeinsamer Nenner | Lieferant | **Kunde** |
| erlaubte Status | alles außer ordered/delivered/completed/merged | **nur `draft` und `sent`** (`COMBINABLE_QUOTE_STATUS`) |
| Projektnummer | erbt die der ersten Quelle | **eigene, neue** |
| Positions-IDs | bleiben (Rückverfolgung in `resolve_confirmation_items`) | **neu vergeben** |
| Quellen danach | Status `merged` + `merged_into` | genauso |
| Sammelbeleg gelöscht | Quellen kommen in ihren alten Status zurück (§5.5d) | genauso; ohne gemerkten Status „Versendet" nur mit `sent_at`, sonst Entwurf |

- **Freigegebene Angebote bleiben außen vor.** Die Freigabe hält je Position die
  gewählte Staffelmenge und Spezifikation fest (`selected_*`); beim Kombinieren
  ginge sie verloren oder wanderte ungeprüft mit, und der Sammelbeleg müsste die
  Freigabe ohnehin neu durchlaufen.
- **Eigene Angebots- und Projektnummer:** der Sammelbeleg ist ein eigener
  Vorgang. Die Herkunft steht am Beleg (`merged_from`, Liste der Quellnummern)
  und an **jeder Position** (`source_quote_id`, `source_quote_number`,
  `source_position_number` — die Positionsnummer wird neu vergeben, ohne die
  alte fände man die Position im Quellangebot nicht wieder).
- **Positions- und Varianten-IDs werden neu vergeben** (anders als bei der
  Sammelbestellung): die Quellangebote bleiben als Dokumente bestehen, und zwei
  Belege dürfen nicht dieselben IDs tragen — dieselbe Regel wie beim
  Duplizieren (§5.1b). Die Rückverfolgung läuft über die `source_*`-Felder.
- **Nicht übernommen:** Transportkalkulation (gilt für die alte
  Zusammenstellung und wäre danach schlicht falsch), Freigabe (kommt in diesen
  Status nicht vor), die Verweise auf die Anfragen (der Sammelbeleg stammt aus
  mehreren) und der Laufzettel (hängt an `quote_id`).
- **Die Quellen sind danach aus dem Ablauf raus**, bis das Sammelangebot
  gelöscht wird. Status `merged`, `merged_into` zeigt auf den Sammelbeleg.
  Gesperrt sind deshalb `approve` **und** `convert-to-confirmation` — letzteres
  prüft keinen Status und käme sonst durch; `convert-to-purchase-order` fällt
  schon über den Status.
- **Ein gelöschtes Sammelangebot gibt seine Quellen frei** (seit 2026-10-12,
  `helpers/merging.loese_sammelbeleg_auf`, Antwortfeld `freigegeben`). Vorher
  blieben sie für immer `merged`, ihr `merged_into` zeigte ins Leere, und
  Freigabe, AB, erneutes Kombinieren und Löschen waren gesperrt — die
  Positionen waren verloren.
  - Jede Quelle kehrt in ihren Status von vor dem Zusammenführen zurück. Den
    merkt sich `reserviere_quellen` in `status_vor_zusammenfuehrung`, für
    Angebote und Bestellungen.
  - **Ohne gemerkten Status** (zusammengeführt vor 2026-10-12) gilt
    `ANGEBOT_RUECKFALL`: „Versendet" nur, wenn `sent_at` den Versand belegt,
    sonst Entwurf. Ein falsches „Versendet" verdeckte ein Angebot, das nie beim
    Kunden war; ein falsches „Entwurf" kostet höchstens einen zweiten Versand,
    und das Versandprotokoll zeigt den ersten.
  - **Erst löschen, dann freigeben**, wie bei der Sammelbestellung: scheitert
    die Freigabe, sind die Quellen nur blockiert. Andersherum stünden dieselben
    Positionen zugleich im Sammelangebot und in der Quelle im Ablauf.
  - Ist eine Quelle nicht mehr `merged` (früher über `PUT` oder den Versand
    möglich), behält sie ihren Status und verliert nur `merged_into`.
  - Verschachtelt (ein Sammelangebot als Quelle eines weiteren) löst es sich
    von außen nach innen auf.
- **Eine Quelle ist nicht löschbar** (409 mit dem Sammelangebot). Ihre
  Positionen stehen im Sammelangebot weiter; gelöscht fehlte sie, wenn das
  Sammelangebot später aufgelöst wird, und `merged_from` wie `source_quote_id`
  zeigten ins Leere. Gelöscht wird bedingt, nur solange Status und
  `merged_into` stehen wie geprüft.
- **Eine Quelle wechselt ihren Status nicht per `PUT`** (409), wie die
  Bestellung seit AUDIT.md #78. Vorher holte „Ablehnen" sie aus `merged`, und
  `merged_into` blieb stehen. Unverändert mitgeschickt bleibt erlaubt.
- **Altlasten:** `python -m scripts.repair_verwaiste_quellen` (Probelauf,
  `--apply` schreibt, idempotent) holt Quellen von Angeboten **und**
  Bestellungen zurück, deren `merged_into` auf einen gelöschten Sammelbeleg
  zeigt. Er überspringt einen Sammelbeleg, solange eine Quelle jünger als zehn
  Minuten ist — so sieht auch ein laufendes Zusammenführen aus.
- `merged_into`/`merged_from` **müssen im Modell stehen**: die Detailseite hängt
  an `response_model=SalesQuote` und stripte sie sonst weg.
- Frontend `SalesQuotesPage`: Modus „Angebote kombinieren" mit Auswahlspalte,
  der Kunde der ersten Auswahl sperrt alle übrigen Zeilen (wie der Lieferant bei
  der Bestellung). Die Quellen erscheinen eingeklappt unter dem Sammelbeleg —
  ist der gerade weggefiltert, bleiben sie als eigene Zeile stehen, sonst
  verschwänden sie ganz.

### 5.1d Notizen: was nach außen geht, was intern bleibt

Seit 2026-11-25. Jeder Beleg der Kette hat zwei Kopf-Notizen:

| Feld | wohin |
|---|---|
| `notes` | **nach außen**: Mail der Einkaufsanfrage an jeden angeschriebenen Lieferanten, „Bemerkungen“ auf Angebots- und AB-PDF für den Kunden, Bestell-PDF und -Mail für den Lieferanten |
| `internal_notes` | **nur intern**: steht in keiner Mail, auf keinem Beleg, in keiner Auskunft (§5.12) und geht beim Pseudonymisieren (§5.12a) |

Verkaufs- und Einkaufsanfrage hatten bis dahin nur `notes`; was dort stand,
landete über die Umwandlungen beim Lieferanten und beim Kunden. Heute tragen
beide `internal_notes` (Modell, Anlegen, Ändern). `PUT /sales-inquiries`
überschreibt es nur, wenn der Rumpf es mitschickt (`model_fields_set`);
`PUT /purchase-inquiries` filtert wie immer über `filter_update`, ein
Teilrumpf lässt es stehen.

**Intern läuft intern weiter – nie nach außen, nie verloren.** Die Regel steht
einmal, in `routes/helpers/notizen.interne_notiz(quelle, herkunft, ziel)`:

| Schritt | Zielfeld | Text |
|---|---|---|
| Verkaufsanfrage → Einkaufsanfrage | `internal_notes` | „Aus Verkaufsanfrage VA-…: <Text>“ |
| Verkaufsanfrage → Angebot | `internal_notes` | „Aus Verkaufsanfrage VA-…: <Text>“ |
| Einkaufsanfrage → Angebot | `internal_notes` | „Aus Einkaufsanfrage EA-…: <Text>“ |
| Einkaufsanfrage → Bestellung (Lager) | `internal_notes` | „Aus Einkaufsanfrage EA-…“ wie bisher, mit Text „…: <Text>“ |
| Angebot → Bestellung, Angebot → AB | `internal_notes` | „Aus Angebot: <Text>“ (Wortlaut wie bisher) |
| Bestellung → AB („Bestellt“) | `internal_notes` | unverändert übernommen |

- **Nicht doppelt einpacken:** ein Text, der schon mit „Aus Verkaufsanfrage/
  Einkaufsanfrage/Angebot/Bestellung“ beginnt, bleibt, wie er ist. An der AB
  steht also „Aus Verkaufsanfrage VA-1: …“, nicht „Aus Angebot: Aus
  Einkaufsanfrage EA-1: Aus Verkaufsanfrage VA-1: …“. Wo ohnehin immer ein
  Vermerk steht (Bestellung aus der Einkaufsanfrage), bleibt er als eigene
  Zeile davor.
- Leerer Text ergibt kein Feld mit bloßem Vorsatz; ein Ziel mit eigenem Text
  bekommt eine neue Zeile, nichts wird überschrieben.
- **Sammelangebot und Sammelbestellung** führen `internal_notes` wie `notes`
  zusammen, „[ANG-Nr] Text“ bzw. „[BEST-Nr] Text“, nur Quellen mit Text
  (`notizen.sammelnotiz`). Vorher verworfen – mit ihnen die Notiz der Anfrage.
  Beim Auflösen behalten die Quellen ihre eigenen Notizen; Duplizieren und
  „Als Kopie neu bestellen“ übernehmen sie wie bisher.
- **Die KW-Verschiebung im Wareneingang** schreibt ihren Vermerk („[TT.MM.JJJJ]
  Verschoben von KW … nach KW … - Grund“) seit 2026-11-25 in
  `internal_notes` der Bestellung, vorher in `notes` – also samt Grund auf
  Bestell-PDF und -Mail. Zu sehen ist er auf der Bestell-Detailseite in der
  Karte „Interne Notizen“; der Produktionsplan liefert `internal_notes` je
  Zeile mit, und seine Suche findet den Vermerk. Altbestand:
  `python -m scripts.migrate_kw_verschiebung_notizen` (Probelauf, `--apply`
  schreibt, idempotent; nur Zeilen im exakten Format).
- `PUT /purchase-orders/{id}` übernimmt `internal_notes` seit 2026-11-25 –
  vorher nahm das Modell es an und der Endpunkt verwarf es, das Feld auf der
  Detailseite speicherte nie (die Seite schickte es auch nicht).
- **Neue Ausgabe nach außen** (Vorlage, Mail, Webhook): nur `notes` lesen,
  nie den ganzen Beleg durchreichen. Heute liest kein Service `internal_notes`.
- Oberfläche: „Interne Notizen“ (amberfarben, „Nur intern – steht in keiner
  Mail und auf keinem Beleg.“) im Formular und auf der Detailseite beider
  Anfragen; das bisherige Feld heißt „Notizen (gehen an Lieferant und
  Angebot)“. Keine Migration der alten `notes` der Anfragen.
- Tests: `tests/test_interne_notizen_anfragen.py` (Kette mit einer Marke, die
  in keiner Mail-Vorschau, keinem PDF und keiner Auskunft stehen darf, mit
  Gegenprobe der normalen Notiz; Sammelbelege; Pseudonymisieren; KW-Vermerk;
  der Helfer), `tests/test_migrate_kw_verschiebung_notizen.py`.

### 5.2 Duplikat-Erkennung (Fingerprint)

`routes/helpers/variants.py::generate_variant_property_hash` (Backend) und
`frontend/src/utils/itemFingerprint.js` (Frontend) müssen **bit-identisch** normalisieren.
Gehasht werden Kern-Spezifikation, `compound_materials` und `template_values`
(nicht `template_id`/`template_version`). Falsy-Werte (`None`/`""`/`False`/`0`)
gelten als „abwesend".

**Seit 2026-09-25 (AUDIT.md #123) ist das wörtlich so.**
`generateItemFingerprint` liefert Zeichen für Zeichen denselben Text wie
`variants.variant_property_string`, aus dem das Backend seinen Hash bildet.
Vorher wichen beide ab:
- Das Frontend kannte `compound_materials` nicht.
- Leer und 0 waren im Browser verschieden, im Server gleich.
- Der Browser rundete 0,125 nicht auf 0,12.
- `"400,5"` las der Browser als 400, der Server als 0. Heute lesen beide
  400,5, siehe unten.

Beim Bestellimport in die Verkaufsanfrage verschluckte das Positionen mit
anderem Verbund. Von 1378 Fallpaaren entschieden beide Seiten 76-mal
verschieden.

- **Das Backend ist die Vorlage, nie umgekehrt.** Sein Hash steht dauerhaft in
  der Datenbank (`articles.variants[].property_hash`, `sample_articles` mit
  Unique-Index `sample_article_key`). Eine geänderte Normalisierung dort ließe
  das Musterlager bestehende Muster nicht mehr finden. Das Frontend bildet
  deshalb Pythons Verhalten nach: `float()` (kein Komma als Dezimalzeichen),
  `round(x, 2)` mit Gleichstand zur geraden Ziffer, `repr()` einer Kommazahl
  und die Sortierung nach Codepunkten.
- **Deutsches Dezimalkomma** (seit 2026-09-25, beidseitig): `"400,5"` und
  `"1.234,5"` gelten als Zahl (`variants._als_zahl`, im Browser
  `DEUTSCHE_ZAHL`). Vorher las der Server sie als 0, also wie „keine Angabe“.
  Nur solche Werte bekommen einen anderen Hash. Varianten und Muster speichern
  Maße als Zahl, dort kann kein Komma-Text stehen. Die Seed-Daten des
  DB-Resets sind nicht betroffen.
- `tests/test_fingerprint_gespiegelt.py` prüft:
  - die Hashes gegen Referenzwerte aus dem Code vor dem Umbau,
  - denselben Text in beiden Implementierungen für die festen Fälle und
    3000 Zufallspositionen, die JS-Seite über Node aus der echten Datei.
  Per Mutationsprobe ist nachgewiesen, dass er Rundung, Sortierung, Verbund,
  Komma und Leerwerte bemerkt.
- **Bekannte Grenze:** JSON unterscheidet `2` und `2.0` nicht. Eine Kommazahl
  in einem *Textfeld* (`color_count` …) schreibt Python als „2.0“, der
  Browser sieht 2. Zahlenfelder und Template-Werte betrifft das nicht.
- **Auch die Entscheidung ist gespiegelt:** `findDuplicatePosition` folgt
  genau `helpers/inquiries._is_same_item`, der Regel, nach der der Server
  beim Speichern zusammenlegt. Bis 2026-09-25 hatte der Browser eine eigene,
  großzügigere Regel: „beide ohne Variante“ oder zwei leere
  Variantennummern galten als Dublette, auch bei anderen Maßen. Eine fehlende
  Artikel-ID wurde trotzdem verglichen, und „Weitere Maße“ (`group_id`) kannte
  er nicht. Der Bestellimport verschluckte dadurch Positionen, die der Server
  behalten hätte.
  - `test_fingerprint_gespiegelt.py` vergleicht die Entscheidung an festen
    Fällen und 1500 Zufallsimporten mit dem Server.
  - Der Import übernimmt seitdem auch `compound_materials`, `material_look`
    und `print_motif` in die neue Position; vorher gingen sie verloren.

### 5.3 Nummernkreise

`routes/helpers/numbering.py` — Präfixe konfigurierbar über
`business_rules.number_sequences` (UI: Einstellungen → Geschäftsregeln), mit Defaults:

`VA` Verkaufsanfrage · `ANG` Angebot · `AB` Auftragsbestätigung · `EA` Einkaufsanfrage ·
`BEST` Bestellung · `AR`/`ER` Aus-/Eingangsrechnung · `GS` Gutschrift · `SR` Storno ·
`MH` Mahnung · `LS` Lieferschein · `PRJ` Projekt · `K`/`L`/`INT` Kunde/Lieferant/Interessent

Format: `PREFIX-JJJJ-NNNNN`. Cache wird bei Regeländerung invalidiert
(`invalidate_number_sequence_cache()`).

**`JJJJ` ist das deutsche Kalenderjahr** (`numbering.belegjahr`, seit
2026-09-25, AUDIT.md #126), nicht das des Containers — der läuft auf UTC, und
in der ersten Stunde des neuen Jahres bekamen Belege noch die Vorjahresnummer.
Berechnet als Jahr von UTC + 1 Stunde: zum Jahreswechsel gilt immer
Winterzeit, und die Sommerzeit verschiebt nie ein Jahr — so ohne `tzdata`.
Nie wieder `datetime.now().year` in der Nummernvergabe;
`tests/test_belegjahr.py` sucht danach.

**Die Nummer kommt aus einem persistenten Zähler**, seit 2026-08-17: Collection
`number_counters`, ein Dokument je Belegart und Jahr (`sales_quote:2026`),
hochgezählt per atomarem `$inc` in `_next_counter`. Unique-Index auf `key`
(angelegt in `server.py`), damit zwei gleichzeitige Erstzugriffe nicht beide
denselben Zähler anlegen.

- **Nie aus dem Bestand ableiten.** Vorher galt `count(docs) + 1` bzw.
  `max(Nummer) + 1`. Beides vergibt nach einer **Löschung** eine bereits
  verwendete Nummer erneut, und beides erzeugt bei gleichzeitigen Anfragen
  Duplikate (nachgewiesen: 10 parallele Anlagen). Zwei Belege mit derselben
  Nummer sind in einer Buchhaltung nicht reparierbar.
  **Der Lieferschein** war die letzte Ausnahme und zog bis 2026-09-24 noch
  „höchste + 1" (AUDIT.md #66); seitdem `numbering.generate_delivery_note_number`.
  `tests/test_nummern_aus_dem_zaehler.py` sucht im Quelltext nach beiden
  Mustern und schlägt an, sobald eines zurückkommt.
- **Löschen hinterlässt bewusst eine Lücke.** Das ist die gewollte Seite des
  Kompromisses — eine erklärbare Lücke ist harmlos, eine doppelte Belegnummer
  nicht.
- **Die Nummer wird erst nach allen Prüfungen gezogen** (seit 2026-09-25,
  AUDIT.md #122). Angebot → Bestellung, Einkaufsanfrage → Bestellung und das
  Sammelangebot zogen sie vorher ganz oben; jeder abgelehnte Klick verbrauchte
  eine Nummer, und diese Lücke ist *nicht* erklärbar.
  `tests/test_nummer_nach_pruefung.py` meldet jedes `generate_*_number()` vor
  einer 400/404/422-Absage; 409 bleibt erlaubt (verlorene Wettläufe bei
  Storno und Schlussrechnung).
  **Eine Absage in einer Hilfsfunktion sieht der Sucher nicht.** So zog
  `POST /customers` die K-/INT-Nummer bis 2026-09-28 vor der Prüfung des
  Handelsvertreters (`_vertreter_pruefen`); jetzt danach,
  `tests/test_kundennummer_nach_pruefung.py`.
- **Welcher Kreis, entscheidet die Kundenart** — und die ist nur „kunde“
  oder „interessent“ (`CustomerCreate`, seit 2026-09-28; Schreibweise egal,
  leer heißt „kunde“, sonst 422). Nummernvergabe, DATEV-Debitorenliste und
  die Umwandlung beim ersten Auftrag vergleichen exakt mit „interessent“.
  Das Lesemodell `Customer` bleibt `str`, damit Altbestand lesbar bleibt.
  `tests/test_kundenart_geprueft.py`.
- **Erstbefüllung:** Existiert der Zähler noch nicht, richtet ihn `_max_suffix`
  am höchsten vorhandenen Beleg aus (`seed`-Funktion je Generator). Ein
  bestehendes System fängt nach dem Update also **nicht** wieder bei 1 an. Die
  Funktion läuft nur genau einmal je Zähler.
- **Unternummern** wie `BEST-2026-00001-2` (ein Auftrag je Lieferant) ziehen
  **keinen** eigenen Zähler; sie entstehen im Aufrufer aus der Basisnummer. Die
  Regex `^PREFIX-JJJJ-\d+$` schließt sie deshalb aus.
- Der Zählerschlüssel enthält **kein Präfix**: wird es in den Geschäftsregeln
  geändert, läuft die Reihe weiter, statt bei 1 neu zu beginnen und alte
  Nummern zu spiegeln.

**Projektnummer im Einkauf** (seit 2026-10-13). Die `PRJ`-Nummer hält einen
Vorgang zusammen, der Vorgangsstand hängt an ihr (§5.14). Bis dahin vergab
sie nur der Verkauf; eine direkte Einkaufsanfrage und die Schnellanlage
blieben ohne, und alles daraus erbte das `None`. Heute:
- **`POST /purchase-inquiries`** nimmt `project_number` an, sonst die der
  Verkaufsanfrage (`sales_inquiry_id`), sonst eine neue.
  `convert-to-purchase` (Verkaufsanfrage → Einkaufsanfrage) übernimmt die
  Nummer der Verkaufsanfrage wie bisher.
- **`POST /purchase-orders/quick-create`** (Produktionsplan, „Nachbestellen“
  aus dem Lagerbestand) nimmt optional `project_number` (nur Text), sonst
  eine neue. Dieselbe Nummer steht an Bestellung, Schatten-Angebot und AB.
  Eine `purchase_inquiry_id` kennt der Rumpf nicht.
- **Einkaufsanfrage → Angebot bzw. → Bestellung** übernehmen die Nummer der
  Anfrage. Fehlt sie (Altbestand), zieht `helpers/projekt.projektnummer_der_anfrage`
  nach den Prüfungen eine und trägt sie **bedingt** an der Anfrage nach
  (nur solange dort keine steht; sonst gilt die inzwischen gesetzte).
- **Die Nachproduktion aus dem Wareneingang** (`POST /warehouse/incoming/reorder`,
  `BEST-…-n`) übernimmt die Nummer der Ursprungsbestellung; fehlt sie dort,
  gilt derselbe Helfer mit `sammlung="purchase_orders"`
  (`tests/test_nachproduktion_projektnummer.py`).
- Wie jede Nummer erst nach allen Prüfungen. Der Sucher in
  `test_nummer_nach_pruefung.py` sieht den Helfer nicht, nur direkte
  `generate_*_number`-Aufrufe.
- Altbestand: `python -m scripts.migrate_projektnummern` (Probelauf, `--apply`
  schreibt, idempotent). Nummer aus dem verknüpften Beleg, sonst neu; eine AB
  ohne Bestellung und Angebot wird nur gemeldet.
  `tests/test_projektnummer_einkauf.py`, `tests/test_migrate_projektnummern.py`.

**Die Artikelnummer** (`articles.variants[].article_number_7`) ist kein
Zähler, sie wird zufällig als 7 Ziffern vergeben. Seit 2026-10-07 lässt sie
sich im Produktstamm ändern (Reiter „Artikel“, Stift an der Nummer →
`PUT /articles/{id}/variants/{variant_id}/number`). Regeln in
`routes/helpers/artikelnummer.py`:
- **frei wählbar** (seit 2026-10-12, vorher genau 7 Ziffern): Buchstaben,
  Zeichen, Leerzeichen, höchstens `MAX_LAENGE` = 40 Zeichen, außen
  bereinigt; leer, zu lang oder mit Steuer-/unsichtbaren Zeichen gibt 422.
  Der Feldname `article_number_7` bleibt;
- über alle Produkte nur einmal, **ohne Rücksicht auf Groß-/Kleinschreibung**
  („AB-100“ = „ab-100“, gespeichert wie eingegeben): 409 mit dem Produkt,
  das sie trägt, geprüft vor und nach dem Schreiben. Gesucht wird per Regex
  mit maskierten Sonderzeichen (`re.escape`), entschieden über
  `artikelnummer.schluessel`;
- offene Belege ziehen nach (`OFFENE_BELEGE`: Verkaufsanfrage außer
  `converted`, Einkaufsanfrage `pending`/`sent`, Angebot `draft`/`sent`),
  ebenso die Stammkopien (`STAMM_KOPIEN`: Lagerware, Muster, Schmückungen);
  freigegebene, bestellte, bestätigte, gelieferte und berechnete Belege
  behalten die alte Nummer — so wurden sie verschickt;
- `POST`/`PUT /articles` und `add-variant` nehmen eine Nummer nur für einen
  **neuen** Artikel an und prüfen sie genauso; die Nummer eines bestehenden
  bleibt dort, wie gespeichert. Vorher ging über `add-variant` eine schon
  vergebene Nummer durch.

### 5.4 Gewichts- und Preisberechnung

- `utils/weight.py` — Formel-Parser mit **AST-basiertem Safe-Evaluator** (kein `eval`!),
  Variablen-Mapping DE→Feldname, Materialdichte aus Geschäftsregeln, µm→mm-Umrechnung.
  Die Logik ist in `InquiryFormHelpers.js::calculateWeight` gespiegelt.
- `utils/pricing.py` — `calculate_item_total`: vor Freigabe die Basiszeile,
  nach Freigabe die gewählte Preiszeile (nächster Punkt).
- **Welche Preiszeile gilt, steht in `utils/preiszeilen.gewaehlte_zeile`**
  (seit 2026-11-27, Spiegel `frontend/src/utils/preiszeilen.js`).
  Preiszeilen sind die `variants` einer Position (je Material und Menge).
  - Ohne Freigabe die Basiszeile (`is_base`, sonst die erste).
  - Mit Freigabe unter den Zeilen der Menge `selected_quantity` (als Zahl
    verglichen, `"20000"` = 20000) zuerst die mit dem `material_schluessel`
    der Position (Name, Stärke als Zahl, Verbund; ohne Optik), sonst die mit
    gleichem Materialnamen, sonst die erste der Menge. Darin zählt passender
    Druck vor anderem; eine Altzeile ohne Druckfelder passt immer, eine Zeile
    mit `key_version` 2 nur mit gleicher Optik und gleichem Druck
    (`zeile_passt`, unten). Keine Zeile der Menge: `None`.
    `gewaehlte_zeile_mit_stufe` nennt dazu die Stufe (`basis`, `genau`,
    `material`, `menge`).
  - Das geht, weil `ApprovalModal` die gewählte Alternative in die
    Hauptfelder der Position schreibt.
  - Daran hängen `calculate_item_total` (Rückfall wie bisher: ohne Zeile der
    Menge die erste), `selected_variant` (nur noch Name, damit AB-PDF,
    Rechnung, Laufzettel, `ohne_verkaufspreis`), die Zeile in
    `convert-to-purchase-order` (Lieferant, EK, Lieferzeit), `total_price`
    der AB-Position (`ab_anlage.ab_positionen` über `invoice_position_price`),
    `lieferzeit_der_variante` (nur der Schlüssel), im Browser
    `calcItemTotalFromVariants`, `gewaehlteVariante`, `getApprovedPrice` im
    Laufzettel-Dialog (ohne EK-Rückfall) und die grüne Markierung in
    `QuoteVariantsSection` (nur noch an dieser einen Zeile).
  - Frei-Haus-Warenwert und Transportkombinationen (`virtuelle_positionen`)
    nehmen seit Schritt C je Menge die Zeile der **Hauptauswahl**
    (`hauptzeile_je_menge`), nicht `gewaehlte_zeile` (siehe unten).
  - Anlass: nach Freigabe einer Material-Alternative rechneten Angebots- und
    AB-Summe mit der ersten Zeile der Menge (1.800 statt 1.400 €), bei
    gleichem Material mit anderer Stärke gingen auch Rechnung und Bestellung
    an Lieferant und EK der Hauptzeile. Altbestand (gespeicherte AB-Summen,
    Rechnungen, Bestellungen) listet `scripts/pruefe_freigabe_zeilen.py`.
  - Tests: `tests/test_preiszeilen_gespiegelt.py` (beide Seiten über Node),
    `tests/test_freigabe_preiszeile.py` (Kette über die API).
  - **Preis je Kombination** (2026-11-27, Schritte A–D). Es gibt je
    **Material × Druck × Menge** eine Zeile – aus Hauptauswahl und
    `material_alternatives` × Hauptdruck und `print_alternatives`;
    Template-Alternativen erzeugen keine. Eine Regel für alle
    (`utils/preiszeilen` ↔ `utils/preiszeilen.js`): Erzeugung und Maske in
    Einkaufsanfrage und Angebot (Schritt B/C), Summen, Frei Haus/Transport,
    Angebots-PDF (C), Freigabe bis Rechnung (D). Je Zeile der Maske ein
    Schalter „Anbieten“ (`is_offered`); nicht angebotene und **nicht
    zugeordnete** Zeilen (passen zu keiner Kombination mehr) bleiben
    gespeichert, zählen aber nirgends. Sperren: „Angebot erstellen“ braucht
    an jeder angebotenen Zeile EK, Lieferant und Lieferzeit; Freigabe,
    Versand und AB brauchen VK und Menge; die Freigabe dazu eine angebotene
    Zeile genau der gewählten Kombination. Die Punkte darunter:
    - Eine **Kombination** ist Material (Name, Stärke, Verbund, **Optik**) ×
      Druck (Seiten, Farbanzahl, Motiv), ohne Menge.
      `preiszeilen.kombinationen(position)` liefert sie in Anzeigereihenfolge
      (Hauptmaterial, dann Alternativen; je Material Hauptdruck zuerst), ohne
      Dubletten. Template-Alternativen erzeugen keine Kombination.
    - An der Zeile (`ItemVariant`): `material_look`, `print_motif`;
      `quantity` darf fehlen (`None` und 0 = „ohne Menge“); `is_offered`
      (nur `False` = nicht angeboten, zählt bei der Auswahl nicht);
      `key_version` – **2** heißt Optik und Druck sind verbindlich (leer =
      keine Optik / unbedruckt), **1** (Vorgabe, aller Altbestand) heißt
      Joker für Optik und Druck.
    - An der Angebotsposition `offered_spec`: die ursprüngliche Hauptauswahl,
      die die Freigabe vor dem Überschreiben sichert (Schritt D, unten).
      `angebotene_spezifikation` liest `offered_spec`, sonst die Hauptfelder.
    - Schlüssel (`optik_schluessel`, `druck_schluessel`, `kombi_schluessel`,
      `zeilen_schluessel`): Textteile getrimmt und klein, Druckseiten leer =
      „none“, Farbanzahl leer = „0“. `zeile_passt` vergleicht Material, bei
      `key_version` 2 auch Optik und Druck, und die Menge.
    - `gewaehlte_zeile` nutzt das schon, mit dem Ergebnis von vorher für
      Altbestand (Spiegeltest gegen die alte Fassung).
      `hauptzeile_je_menge` (Frei Haus/Transport) und `pricing.ohne_menge`
      (Spiegel `verkaufspreis.ohneMenge`) sind seit Schritt C angeschlossen.
    - Tests: `tests/test_preiszeilen_gespiegelt.py`,
      `tests/test_preiszeile_modell.py` (GET → PUT → GET).
  - **Preiszeilen in der Einkaufsanfrage** (Schritt B, 2026-11-27):
    - **Eine Erzeugung**: `shared/preiszeilenErzeugen.preiszeilenDerPosition`
      baut den Satz aus `kombinationen(position)` × Mengen (`quantity`, dann
      Staffeln). `generateVariants` (Angebotsformular, VA-Vorschau) und
      `variantenZuStaffeln` (Speichern) rufen nur sie; eigene Schlüssel aus
      Template-Texten meldet `tests/test_preiszeilen_erzeugen_sucher.py`.
    - **Wiedererkennen**: eine Bestandszeile gehört zu ihrer Kombination
      (`key_version` 2 über `kombi_schluessel`); eine **Altzeile** (Joker)
      zur Hauptauswahl für Optik und Druck ihres Materials. Behaltene Zeilen
      bleiben samt EK, Lieferant, Lieferzeit, VK, Kalkulation, `is_offered`
      und `id` und werden auf `key_version` 2 gehoben (Optik und Druck stehen
      dann an der Zeile). Mehrere Lieferanten je Kombination und Menge
      bleiben alle.
    - **Eine Zeile ohne passende Kombination** (entfernte Alternative,
      geänderte Stärke, Kalkulationsnamen aus Altdaten) bleibt als **nicht
      zugeordnete Zeile** stehen – unverändert (Identität, Preise,
      `key_version`, `id`) am Ende des Satzes, mit `is_offered: false` und
      `is_base: false`. Vorher fiel sie beim nächsten Speichern still weg,
      samt EK, VK und Lieferant. Die Maske zeigt sie in einem eigenen Block
      „Nicht zugeordnete Preiszeilen“ (nur lesbar, im Bearbeiten „Entfernen“
      und „Alle entfernen“); sie zählen nicht in „x von y angeboten“, nicht in
      `fehlendeAngaben`, nicht im Kalkulationsdialog und lassen sich nicht
      anbieten. Eine im selben Bearbeiten entfernte Alternative landet
      ebenfalls dort. Das Angebotsformular (`generateVariants`) lässt sie weg:
      sein Bestand ist ein Cache aller je gesehenen Zeilen.
    - **Volle Synchronisation**: neue Material- oder Druck-Alternativen
      bekommen Zeilen ohne Preis, **auch wenn schon Zeilen gespeichert sind**;
      entfernte verlieren ihre. Eine neue Menge übernimmt Lieferant,
      Lieferzeit und „Anbieten“ ihrer Kombination (die Maske führt sie je
      Zeile einmal), nie EK, VK oder Kalkulation.
    - **Ohne Menge**: je Kombination **eine** Zeile mit `quantity: null`; sie
      wird beim Speichern nicht mehr gelöscht. Kommen Mengen dazu, wird sie
      (seit Schritt C) mit **allen** Werten die Zeile der Basismenge
      (`quantity`, sonst die erste Staffel), die übrigen neuen Zeilen erben
      Lieferant, Lieferzeit und „Anbieten“; eine eigene Zeile ohne Menge gibt
      es danach nicht mehr. Die Menge der Kalkulation ist ein Kalkulationswert
      (`eingaben.menge`); die Zeile bleibt ohne Menge.
    - **Wann es Zeilen gibt**: ab zwei Kombinationen oder zwei Mengen, auch
      ohne Material. Eine einzelne Kombination ohne Staffeln bleibt flach;
      fällt eine Position mit gespeicherten Zeilen darauf zurück, bleibt die
      Zeile der verbliebenen Menge stehen (wie bisher beim Streichen der
      Staffeln), das Angebotsformular zeigt dann flache Felder.
    - `is_base` an Hauptmaterial × Hauptdruck × Basismenge, `label` über
      `variantenLabel` (Material, mit Optik wenn sie unterscheidet; Druck bei
      mehreren Drucken; Menge bei mehreren Mengen).
    - **Maske** (`shared/PreiszeilenTabelle`, Anzeige und Bearbeiten der
      Einkaufsanfrage): ein einklappbarer Block je Druck („Druck: …“, bei nur
      einem Druck „Preise“) mit Zähler „x von y angeboten · n Preise“, darin
      eine Zeile je Material (und je Lieferant/Lieferzeit, wenn Bestandsdaten
      abweichen), die Mengen als Spalten mit dem EK, dann Lieferant, Wochen
      und „Anbieten“. Lieferant, Lieferzeit und „Anbieten“ gelten für alle
      Mengen der Zeile. Nicht angeboten: grau, „–“, keine Pflicht, Werte
      bleiben. Fehlende Angaben markiert und unter dem Block genannt, je
      Tabellenzeile verdichtet (`preiszeilenGruppen.fehlendHinweis`: „10
      Angaben fehlen – ldpe 40 µ: EK (10.000, 25.000, 50.000), Lieferant,
      Lieferzeit · …“; gezählt wird jeder fehlende EK einzeln, Lieferant und
      Lieferzeit je Tabellenzeile einmal; ab vier Zeilen „… und n weitere
      Zeilen“). Knöpfe „Lieferant und Lieferzeit auf alle übernehmen“ und
      „Alle Blöcke einklappen“. Alle Blöcke einer Position teilen sich feste
      Spaltenbreiten (`table-layout: fixed`, eine `<colgroup>`: Material 26 %,
      Mengen teilen sich den Rest, Lieferant 20 %, Wochen 13 %, Anbieten 8 %),
      die Überschrift heißt „Preise“. Die Karte zeigt immer den
      **abgeglichenen** Satz; gespeichert wird mit der Anfrage.
    - **Pflicht vor dem Angebot**: jede **angebotene** Zeile braucht EK,
      Lieferant und Lieferzeit, nicht angebotene werden übersprungen (und
      gehen mit `is_offered: false` ins Angebot); eine Position mit Zeilen
      braucht eine angebotene. Die Oberfläche prüft den abgeglichenen Satz
      (`preiszeilenGruppen.fehlendeAngaben`), der Server
      (`utils/preiszeilen_pflicht`) die gespeicherten Zeilen und verlangt bei
      Alternativen zu **jeder Kombination** eine gespeicherte Zeile – er
      erzeugt keine eigene (keine zweite Fassung der Erzeugung). Die Mengen
      prüft er nicht. Nicht zugeordnete Zeilen übergeht er bei mehreren
      Kombinationen ganz (keine Abdeckung, nicht angeboten, keine Angaben);
      bei einer Kombination gilt die alte Prüfung über die Zeilen, eine von
      der Oberfläche gespeicherte nicht zugeordnete ist dort nicht angeboten.
    - **Kalkulation je Zeile mit ihrem Druck**: `calcUtils.zeilenDruck` setzt
      für eine Zeile mit anderem Druck als die Position `druck` (Druck-
      Zuordnung über die Farbanzahl), `druckkosten` (Vorgabe je
      Kalkulationsdruck) und `rpt_druck`; Altzeilen und Zeilen des
      Hauptdrucks rechnen mit den Werten der Position im Dialog. Nicht
      angebotene Zeilen erscheinen im Dialog nicht und werden unverändert
      mitgespeichert. `IDENTITAET` (`utils/kalkulationszeilen`) schützt auch
      Optik, Druck und `key_version`.
    - `lieferzeit_der_variante` (Einkaufsanfrage → Bestellung) nimmt die
      angebotene Zeile, die nach `zeile_passt` zur Position passt (mit Druck).
    - Tests (Schritt B): Vitest `shared/preiszeilenErzeugen.test.js`,
      `preiszeilenGruppen.test.js`, `PreiszeilenTabelle.test.jsx`,
      `purchase/inquiry/AllCalcModal.test.jsx`,
      `alternativenBeimBearbeiten.test.jsx`; `tests/test_preiszeilen_pflicht.py`,
      `tests/test_ea_preis_je_kombination.py` (API, Zeilen über Node aus der
      echten Erzeugung), `tests/test_preiszeilen_erzeugen_sucher.py`.
  - **Preiszeilen im Angebot und im PDF** (Schritt C, 2026-11-27):
    - **Maske**: `QuoteVariantsSection` (Detailseite, AB-Seite und – im
      Adapter-Modus – das Neuanlage-Formular) zeigt die Zeilen in
      `shared/PreiszeilenTabelle`: Block je Druck, Zeile je Material, Mengen
      als Spalten. Je Zelle der **VK** (`selected_vk_per_1000`) als
      Hauptwert, darunter klein der **EK** („EK 61,50“), der Knopf
      „Kalkulation“ (klappt die Kategorien darunter über die ganze Breite
      auf, Klick übernimmt den VK) und nach der Freigabe die Markierung
      „freigegeben“ an der **Zelle** der gewählten Zeile. Im
      Bearbeiten-Modus sind VK, EK, Lieferant, Lieferzeit und „Anbieten“
      Felder; ohne Bearbeiten übernimmt nur der Klick in der Kalkulation
      einen VK, sofort per `PUT`. Unter der Lieferzeit die Transportzeit des
      Lieferanten und die Gesamt-Lieferzeit. Der Hinweis unter dem Block
      nennt nur fehlende VK (`fehlendHinweis` mit `preisName: 'VK'`,
      `mitLieferant: false`). Nach einer Freigabe ohne `offered_spec` nimmt
      die Anzeige Material und Druck angebotener, sonst nicht zugeordneter
      Zeilen als Alternativen dazu (`zeilenAbgleich.maskenPosition`, nur
      Anzeige).
    - **Summe** (`calculate_item_total` ↔ `calcItemTotalFromVariants`): vor
      der Freigabe `preiszeilen.angebotsbasis` – unter den angebotenen die mit
      `is_base`, sonst Hauptauswahl × Basismenge, sonst die erste angebotene;
      danach `gewaehlte_zeile`. **Nicht angebotene Zeilen zählen nie**, ohne
      angebotene ist der Positionswert 0. Für Altbestand dieselbe Summe wie
      vorher (`tests/test_angebot_summe_angeboten.py`, Zufallsvergleich mit
      der alten Fassung).
    - `build_quote_item`: Basiszeile über `angebotsbasis`; eine Zeile ohne
      Menge setzt keine Menge, spiegelt EK, Lieferant, Lieferzeit und VK
      trotzdem; nicht angebotene Zeilen kommen mit (`is_offered: false`).
    - `ohne_verkaufspreis` ↔ `ohneVerkaufspreis`: eine nicht angebotene Zeile
      verlangt keinen VK und gibt auch keinen.
    - **Sperre ohne Menge**: Freigabe, Versand und `convert-to-confirmation`
      antworten 409 („… geht nicht: Position n hat keine Menge. Bitte im
      Angebot die Menge eintragen.“), `sales.assert_mengen` direkt hinter
      `assert_verkaufspreise`. Die Oberfläche sagt es vorher
      (`QuoteItemCard` „Keine Menge – Freigabe, Versand und AB gesperrt“,
      `ApprovalModal` sperrt „Freigeben“).
    - **Angebots-PDF** (`utils/angebotstabelle` ↔
      `pdfStaffeln.angebotsTabelle`): mit Zeilen voller Identität nur aus
      **angebotenen** Zeilen und der angebotenen Spezifikation – Druck- und
      Materialeigenschaften nennen nur Drucke und Materialien mit angebotener
      Zeile, eine Optik-Alternative ist eine eigene Materialzeile. Bei
      **mehr als einem angebotenen Druck** ein Block je Druck: Zeile „Druck:
      …“ über die ganze Breite (grau, Stil inline), je Material „Preis /
      1.000 <Material>:“ (ohne VK „–“), dann „Klischeekosten: <Grundbetrag>
      pro Farbe × n Klischee(s) = <Summe> (einmalig)“ mit dem Faktor der
      Farbanzahl **dieses** Drucks (unbedruckt oder ohne Grundbetrag keine
      Zeile; bei mehr als vier Mengen nur im ersten Spaltenblock);
      Stückzahl einmal darüber, Versandkosten einmal darunter, die
      Klischeezeile an den Druckeigenschaften entfällt. **Ein Druck** und
      **Altbestand** (keine Zeile mit `key_version` 2): Aufbau wie bisher,
      Altbestand Zeichen für Zeichen
      (`tests/test_angebot_pdf_druckbloecke.py` vergleicht den Hash).
      `staffelnOhnePreis` folgt derselben Tabelle und nennt bei mehreren
      Drucken den Druck. AB-, Bestell- und Rechnungs-PDF und die Mails sind
      unverändert.
    - Tests: `tests/test_angebot_pdf_druckbloecke.py`,
      `tests/test_angebot_summe_angeboten.py`,
      `tests/test_angebot_ohne_menge_gesperrt.py`; Vitest
      `QuoteItemCard.test.jsx`, `zeilenAbgleich.test.js`,
      `form/useQuoteForm.zeilen.test.jsx`, `pdfStaffeln.test.js`.
  - **Freigabe bis Rechnung** (Schritt D, 2026-11-27):
    - **Dialog** (`ApprovalModal`): Ausgangspunkt ist das Angebotene
      (`angebotene_spezifikation`), auch bei einer erneuten Freigabe; die
      bisherige Wahl ist vorbelegt. Eine Position mit Zeilen, **alle** mit
      `key_version` 2, wählt in der Maske (`PreiszeilenTabelle` mit
      `auswahl`): jede angebotene Zelle mit Menge und VK ist eine
      Schaltfläche (VK, darunter Menge × VK ÷ 1.000), die übrigen grau,
      die gewählte grün; vorbelegt die Basiszeile (`angebotsbasis`). Ohne
      Lieferant, Lieferzeit, EK und den Block nicht zugeordneter Zeilen –
      die zeigte der Dialog nie. Alle anderen Positionen (keine Zeilen,
      Altzeilen, Freigabe vor D mit Alternative ohne `offered_spec`) wählen
      wie bisher über Staffelmenge und Auswahllisten, „Original“ ist das
      Angebotene.
    - **Gespeichert** (`freigabeAuswahl.freigabePosition`, eine reine
      Funktion): gewählte Spezifikation (alle sieben Felder der Kombination)
      in die Hauptfelder, `selected_quantity`, `selected_material_alt`/
      `selected_print_alt` (Stelle der Alternative über die Schlüssel, -1 =
      Original) und einmalig `offered_spec`. Nicht geschrieben bei
      Altzeilen – ein späterer Abgleich legte für die gewählte Alternative
      Zeilen ohne Preis an, und die Summe fiele auf 0 – und bei einer
      Freigabe vor D mit Alternative (das Angebotene ist unbekannt). Eine
      abgewählte Position bekommt weder `offered_spec` noch überschriebene
      Hauptfelder.
    - **Server**: `PUT /sales-quotes` hält `offered_spec` fest
      (`helpers/updates.angebotene_spezifikation_bewahren`): steht eines an
      der gespeicherten Position (gleiche `id`), bleibt es, auch bei `null`
      oder fehlendem Schlüssel; sonst nur ein Objekt mit den sieben Feldern
      und deren Typen (`models.sales.AngeboteneSpezifikation`), sonst 422.
      `approve` prüft hinter VK und Menge
      (`sales.assert_kombination_angeboten`): bei Zeilen voller Identität muss
      `gewaehlte_zeile_mit_stufe` „genau“ liefern, sonst 409 „Position n: Für
      die gewählte Kombination (…) gibt es keine angebotene Preiszeile mit
      Verkaufspreis.“ Altzeilen (`key_version` 1) prüft sie nicht – dort
      genügt wie bisher eine Zeile der Menge mit VK.
    - **Folgebelege** tragen die gewählte Spezifikation und kein
      `offered_spec` (`preiszeilen.fuer_folgebeleg` in `ab_positionen` und
      `resolve_confirmation_items`, entfernt in `convert-to-purchase-order`);
      Preis, Lieferant und EK kommen aus `gewaehlte_zeile`, der
      Klischee-Faktor aus der gewählten Farbanzahl.
    - **Anzeige**: die Angebotsseite zeigt in der Produktspezifikation das
      Angebotene (Alternativen als „(Alt: …)“, keine Dublette mehr) und
      darunter „Freigegeben: <Material> · <Druck> · <Menge> Stk“
      (`quote-freigegeben-<i>`); Angebots-PDF auch auf dem bisherigen Weg
      ohne Zeilen über `offered_spec`. AB-Seite, AB-PDF, Bestellung,
      Rechnung und Laufzettel zeigen die gewählte. Die Angebots-Mail führt
      keine Positionen.
    - Tests: `tests/test_freigabe_kombination.py` (Kette über die API, Zeilen
      und Freigabe über Node aus den echten Dateien, PDF-Text),
      `tests/test_freigabe_preiszeile.py` (Altbestand),
      `tests/test_angebot_pdf_druckbloecke.py` (nach der Freigabe); Vitest
      `freigabeAuswahl.test.js`, `ApprovalModal.test.jsx`,
      `QuoteItemCard.freigabe.test.jsx`, `form/useQuoteForm.kopie.test.js`.
    - **Prüf- und Reparaturskripte**: `pruefe_freigabe_zeilen` übergeht
      Positionen der neuen Regel (`key_version` 2, `is_offered: false`,
      `offered_spec`); `repair_preiszeilen_kalkulation` führt nicht
      angebotene und volle Zeilen nie zurück und nimmt mit `offered_spec`
      das angebotene Hauptmaterial als Kandidaten.
- **Die Kalkulation ändert die Preiszeile nicht** (seit 2026-11-27).
  Material, Stärke, Optik, Verbund, Druck, `key_version` und Menge sind die
  Identität der Zeile.
  - Was der Dialog „Alle kalkulieren“ (`AllCalcModal`) je Zeile schickt
    (Kalkulationsmaterial wie „PE Reg.“, Stärke, Verbund, Menge, Quotation),
    steht in `price_calculation.eingaben` der Zeile; daneben die gemeinsamen
    Werte der Position und `result`. Die Quotation geht zusätzlich als Zahl
    in `purchase_price_per_1000`. Vorbelegung über die Material-Zuordnung
    der Geschäftsregeln (`calcUtils.zeilenEingaben`), beim erneuten Öffnen
    die gespeicherten Eingaben.
  - **Die Maße mit Haken sind die eine Quelle für `masse_…`** (seit
    2026-12-04, `calcUtils.MASS_OPTIONEN`): Seitentasche, Bodenfalte, Falten,
    Header, Breite unten und Klappe stehen im Dialog als Haken mit Zahl.
    **Make rechnet mit `masse_…`**; das Feld wird beim Senden aus Haken und
    Zahl gebildet (`massFelder`: mit Haken die Zahl, sonst „0“). Vorher kam
    `masse_…` beim Öffnen aus dem Produkt und änderte sich nie: Seitentasche
    80 abgewählt und Falten 40 ergänzt ging als Seitentasche 80 ohne Falten
    raus. Die Klappe hatte kein Feld. Ein neues Maß gehört in
    `MASS_OPTIONEN`, nie als zweites Feld ins Formular.
  - **Der Dialog merkt sich die Werte der Position** (seit 2026-12-04). Mit
    Preiszeilen speichert er nur die Zeilen; Folientyp, Stanzung, Maße und
    Haken stehen dabei in der Kalkulation jeder Zeile,
    `item.price_calculation` bleibt unberührt. Dialog und Ansicht lesen sie
    deshalb über `calcUtils.positionsKalkulation(position, zeilen)` (eine
    Zeile mit den Werten der Position, bevorzugt die Basiszeile), erst ohne
    kalkulierte Zeile aus `item.price_calculation`. Vorher standen nach jedem
    Lauf wieder die Vorgaben da, und ein zweiter Klick schickte das
    Unangepasste. `buildItemCalcDefaults` lässt ein gespeichertes „aus“
    (Haken) und geleerte Druckkosten gelten, statt sie aus dem Produkt bzw.
    den Geschäftsregeln zurückzuholen.
  - **Geschickt wird, was im Feld steht**: `zeilenPayload` fällt bei leerer
    Stärke oder Quotation nicht mehr still auf die Position zurück; eine
    Zeile ohne eigene Stärke zeigt die der Position als Vorbelegung.
    Vitest `calcUtils.test.js`, `AllCalcModal.test.jsx`;
    `tests/test_webhook_komma.py` über Node.
  - `save_item_variants` prüft gegen `ItemVariant` und speichert typisiert
    („12,5“ wird 12.5, Unlesbares 422), entfernt `_variants`/`_itemIndex`
    aus jeder Kalkulation und behält Material, Stärke, Verbund und Menge
    einer gespeicherten Zeile (über die `id`, sonst bei gleicher Zeilenzahl
    über die Stelle; `utils/kalkulationszeilen`). Einziger Aufrufer ist der
    Dialog.
  - Anlass: der Dialog schrieb Kalkulationsnamen und Text in die Zeile und
    legte mit jedem Lauf alle Zeilen in jede Kalkulation (Lauf 6 = 12 MB).
    Das Angebots-PDF zeigte das Hauptmaterial ohne Preis, die Freigabe traf
    die falsche Zeile samt Lieferant. Altbestand richtet
    `scripts/repair_preiszeilen_kalkulation.py`.
  - Tests: `frontend/…/inquiry/AllCalcModal.test.jsx`,
    `tests/test_preiszeilen_speichern.py`,
    `tests/test_repair_preiszeilen_kalkulation.py`.
- **`utils/pricing.effective_quantity` ist die einzige Wahrheit zur Menge**:
  `selected_quantity`, sonst `quantity`. Die Freigabe legt die gewählte
  Staffelmenge in `selected_quantity`; `quantity` bleibt die **angebotene**
  Basismenge. `convert-to-purchase-order`, `convert-to-confirmation`,
  `resolve_confirmation_items` und die Lagerdeckung ziehen dort ihre Menge.
  Im UI zeigt `QuoteItemCard` seit 2026-08-19 im Feld „Menge" die **wirksame**
  Menge (die angebotene klein darunter, wenn sie abweicht). **Markiert** wird
  die Freigabe genau an *einer* Stelle: grün bei den Staffelmengen-Chips bzw.
  in der Spalte „Menge" der Artikeltabelle (`QuoteVariantsSection`, Prop
  `selectedQuantity`, seit 2026-11-27 nur an der gewählten Zeile) — zweimal
  dasselbe Badge las sich wie zwei Aussagen.
  Ohne diese Markierung stand die Auswahl nirgends am Beleg, während Bestellung
  und AB längst mit der anderen Zahl rechneten.
- **Klischeekosten** (`cliche_costs` je Position) sind der Grundbetrag **je Klischee**.
  Klischees fallen je Farbe an: `resolve_cliche_multiplier` löst über die Farbanzahl
  (`color_count`) den **Klischee-Faktor** der Option aus Einstellungen → Produkt auf
  (`ProductPropertyOption.cliche_multiplier`, ohne Wert gilt 1). Effektiv gilt
  `cliche_costs × Faktor`; das steckt in `recalculate_totals` im **Nettobetrag**,
  bewusst **nicht** in `calculate_item_total` — das PDF rendert das Klischee als
  eigene Positionszeile und würde es sonst doppelt zählen. Die Faktoren lädt
  `routes/helpers/pricing.py::load_cliche_multipliers` einmal je Request
  (nicht je Beleg — Listen-Endpunkte!). Gespiegelt in `frontend/src/utils/clicheCosts.js`,
  Anzeige über `components/shared/ClicheCostsDisplay.jsx`. Im UI und auf den Belegen
  heißt der Grundbetrag seit 2026-08-15 **„Klischeekosten pro Farbe"**; die
  Belegzeile lautet „Klischeekosten pro Farbe zu &lt;Produkt&gt;" und steht wortgleich
  in `pdf_service._get_cliche_label`, `pdf_service` (Rechnungs-HTML) und
  `utils/pricing.document_lines` — PDF und ZUGFeRD-XML dürfen nicht auseinanderlaufen.
- **Klischee in der Bestellung ist der Einkauf** (seit 2026-11-11). Am Angebot
  ist `cliche_costs` der **Kundenbetrag**; Einkaufsanfrage → Angebot rundet den
  Betrag des Lieferanten nach `business_rules.cliche_cost_rounding` auf (80 →
  100) und legt ihn ungerundet als `cliche_costs_original` daneben.
  `convert-to-purchase-order` setzt je Position über
  `utils/pricing.klischee_fuer_bestellung` (vor `bestellsumme`, also auch je
  Teilbestellung):
  - `cliche_costs_original` > 0 → dieser Betrag (auch bei Kundenbetrag 0);
  - sonst Kundenbetrag > 0 → `cliche_costs` leer und `cliche_ek_pruefen: True`
    (Feld an `QuoteItem`, nur an Bestellpositionen). Die Antwort meldet sie in
    `cliche_ek_offen` (`{order_number, position_number, article_name}`), die
    Angebotsseite hängt es an die Erfolgsmeldung; `OrderItemCard` zeigt gelb
    „Klischee EK prüfen“ (`cliche-ek-pruefen-{index}`), eine Änderung am
    Klischeefeld setzt das Kennzeichen zurück (`utils/klischeeEk`), die
    Rückfrage zu „Bestellt“ nennt offene Positionen, gesperrt wird nicht;
  - sonst wie bisher.

  Vorher trug die Bestellung den Kundenbetrag: Detailseite, `total_amount`
  und Klischeezeile auf dem Bestell-PDF an den Lieferanten. **Kundenseite
  unverändert:** AB (`resolve_confirmation_items` nimmt die Angebotsposition),
  Rechnung und Gutschrift rechnen mit dem Kundenbetrag. Duplizieren und
  `copy-for-new-order` nehmen `cliche_costs_original` nicht mit
  (`build_quote_item`), dort greift der Hinweis; Sammelangebot und
  Sammelbestellung kopieren die Position samt Feldern. Die Nachproduktion
  setzt das Kennzeichen zurück (kein Klischee, §5.5). Altbestand:
  `python -m scripts.repair_klischee_bestellungen` (§5.5g).
  `tests/test_klischee_ek_bestellung.py`, `utils/klischeeEk.test.js`.
- `constants/price_calc.py` — feste Kalkulations-Wertelisten (Folientyp, Material,
  Klebverschluss, Stanzung, Druck, Inlay), gespiegelt in `purchase/inquiry/calcUtils.js`.

### 5.5 Toleranzprüfung Wareneingang

`routes/warehouse.py::check_tolerance`: < 20.000 Stk → −10 % / +20 %;
≥ 20.000 Stk → −10 % / +10 %. Bei Abweichung: Kunden-Mail, Nachproduktion,
KW-Verschiebung — die Aktionen liegen im **Produktionsplan**, der Wareneingang zeigt nur Status.
Grenze und Prozente stehen seit 2026-10-21 in `utils/mengentoleranz`
(`GRENZE`, `UNTER_GRENZE`, `AB_GRENZE`): dieselben Zahlen sagt die AB dem
Kunden als „Mengentoleranzen“ zu (§5.5h). Gespiegelt, nicht daran
angebunden, ist die Anzeige im Wareneingang (`WarenEingangTab.js`).

**Jeder Kunde seine Abweichungs-Mail** (seit 2026-11-26, §5.1c): die
Empfängerprüfung und das Protokoll nehmen den Kunden **der Position** – in
einer Sammelbestellung den ihrer Quelle, nicht den des Kopfes; die
Wareneingangsliste belegt Kontakt und E-Mail je Zeile damit vor.

**Die Kunden-Mail baut der Server** (seit 2026-09-24, AUDIT.md #73). Der
Dialog (`warehouse/deviation/DeviationEmailModal`) schickt nur Textteile —
`intro_text`, `table_rows`, `closing_text`, `sign_off`, `company_name` —, das
HTML entsteht in `warehouse.abweichungs_mail_html`: jeder Teil escaped,
Umbrüche als `<br>`, `**fett**` als `<strong>` (eingesetzt **nach** dem
Escapen). Die Vorschau holt das HTML über `POST
/warehouse/incoming/deviation-email-render` aus derselben Funktion. Vorher
baute der Dialog das HTML selbst, der Server escaped es seit #7 vollständig,
und beim Kunden kam `&lt;p&gt;Sehr geehrte…` an — während die Vorschau im
Dialog das gerenderte HTML zeigte. **Kein HTML im Client bauen**;
`tests/test_abweichungsmail_rumpf.py` sucht danach. `body` als reiner Text
nimmt der Versand-Endpunkt für ältere Aufrufer weiter an.

**Die Nachproduktion** (`POST /warehouse/incoming/reorder`, Unterbestellung
`BEST-…-n` mit `parent_order_number`, `source: "reorder_from_incoming"`)
kopiert die Ursprungsposition mit der Fehlmenge. Seit 2026-10-21:

- **Ohne Wareneingang**: die Kopie läuft durch `helpers.ohne_wareneingang`,
  das alle Felder aus `WARENEINGANG_FELDER` (`routes/helpers/updates.py`)
  weglässt – `deliveries`, `delivered_quantity`, `ready_for_incoming`,
  `received_quantity`, `sample_quantity`, `sent_to_logistics`,
  `deviation_email_sent(_at)`. Vorher kopierte sie Teillieferungen, Ist-Menge,
  Muster und das Logistik-Kennzeichen der Ursprungsposition mit: die
  Unterbestellung stand schon als erfasst und weitergegeben da, und
  `send-to-logistics` lehnte sie ab (bzw. hätte ohne das Kennzeichen die
  Ist-Menge der Ursprungsposition weitergegeben). Jetzt kommt sie wie eine
  frische Position in Produktionsplan und Wareneingang.
- **Druckplatten werden bei einer Nachproduktion nicht erneut berechnet**
  (Entscheidung des Betreibers): `cliche_costs` ist leer, auf Bestellung und
  PDF steht keine Klischeezeile.
- `total_price` = Menge × **Einkaufspreis** je 1.000 der Ursprungsposition
  (`utils/pricing.bestellposition_betrag`, ohne EK 0), `total_amount` über
  `bestellsumme` wie bei jedem Erzeuger (§5.5g). Vorher kam der
  Positionsbetrag aus `unit_price` – dem VK je Stück.

Altbestand: `python -m scripts.repair_bestellsummen` (§5.5g).

**Boxen je Lieferung** (seit 2026-10-21, mit dem Betreiber abgestimmt). Eine
Lieferung im Produktionsplan (`items[].deliveries[]` der Bestellung) hält
fest, wie die Ware ankommt: `boxes: [{count, per_box}]` – Anzahl Boxen ×
Stück je Box, optional, mehrere Zeilen. Die Pickliste und ihr PDF zeigen sie
(§7, „Pickliste-PDF“).

- **Endpunkte:** `POST /production-plan/{id}/items/{i}/deliveries` nimmt
  `boxes`; `PUT …/deliveries/{delivery_id}` ersetzt sie mit einem
  mitgeschickten `boxes`, `[]` (oder `null`) löscht sie, ohne den Schlüssel
  bleiben sie stehen. Geprüft in `utils/boxen.boxen_pruefen`: höchstens
  `MAX_ZEILEN` = 20 Zeilen, `count` und `per_box` ganze Zahlen von 1 bis
  `MAX_WERT` = 1.000.000 (Ziffern als Text gelten, wie bei der Liefermenge
  der Gutschrift); sonst 422 mit `loc` (`["boxes", 0, "count"]`). Gespeichert
  werden nur die beiden Felder; eine Lieferung ohne Boxen trägt den
  Schlüssel nicht.
- **Menge = Summe der Box-Zeilen.** Hat die Lieferung (nach dem Schreiben)
  Box-Zeilen, setzt der Server `quantity` auf Σ `count` × `per_box`
  (`production_plan._menge_aus_boxen`). Eine mitgeschickte Menge muss passen, sonst
  **422** mit `loc: ["quantity"]` – nicht still überschrieben (gleiche
  Haltung wie bei angenommenen, aber verworfenen Feldern, §5.6b). Fehlt sie
  (`null`/leer), rechnet der Server sie. Der Dialog schickt immer die Summe
  mit, also nie eine Abweichung. Ohne Box-Zeilen bleibt `quantity` frei wie
  bisher (> 0, sonst 400). `_sync_item_delivered` bleibt die einzige Stelle,
  die `delivered_quantity` rechnet.
- **Dialog** (`purchase/production/DeliveriesSection`, `DeliveryForm`):
  unter Menge und Notiz der Block „Boxen“ mit „+ Box-Zeile“ (höchstens 20)
  und je Zeile „Anzahl × Stück je Box“, entfernbar. Sind Zeilen da, ist das
  Mengenfeld schreibgeschützt und zeigt die Summe, darunter die Rechnung
  („10 × 1.000 + 1 × 300 = 10.300“); eine unvollständige Zeile lehnt der
  Dialog mit einem Hinweis ab, statt zu speichern. Die Lieferungsliste zeigt
  „10 × 1.000, 1 × 300“. Summe und Schreibweise in
  `frontend/src/utils/boxen.js`, wortgleich mit `backend/utils/boxen.py`.
  Neue `data-testid`s: `{prefix}-add-box-`, `-box-row-`, `-box-count-`,
  `-box-per-`, `-box-remove-`, `-box-sum-`, `-boxes-` (Präfix
  `delivery-new`/`delivery-edit`), `delivery-boxes-{i}-{n}` in der Liste.
- Die Boxen gehen mit `deliveries`: `PUT /purchase-orders/{id}` trägt sie im
  Positionsfeld `deliveries` (`List[Dict[str, Any]]`) unverändert mit, Kopien
  (`KOPIE_OHNE`, `ohne_wareneingang`) lassen sie mit den Lieferungen weg; der
  Altweg `…/delivered-quantity` ersetzt alle Lieferungen durch eine ohne
  Boxen.

Tests: `tests/test_pickliste_boxen.py`,
`purchase/production/DeliveriesSection.test.jsx`, `utils/boxen.test.js`.

### 5.5a Lagerbestand (eigenes Lager)

> Die **Lagerware-Stammsätze** (Festpreis, Mindestbestand, Warnungen, Verkauf
> aus dem Lager) stehen in **§5.5c**. Hier geht es nur um den Bestand selbst.

Es gibt **keine Bestands-Collection**. Der Lagerbestand sind die `packing_items`,
deren Kunde der systemweite **Lager-Kunde** ist (`customers.is_internal_warehouse`,
genau einer). Ware kommt hinein über den Restposten-Split mit Grund
„Lagerware" (Reroute auf den Lager-Kunden) oder über eine Bestellung, die direkt
auf den Lager-Kunden läuft; hinaus geht sie per FIFO über `perform_lager_pick`.

**Der Lager-Kunde legt sich selbst an** (seit 2026-08-12):
`services/logistics_service.ensure_warehouse_customer` ist die einzige Stelle,
die ihn erzeugt — idempotent, beim Start (`server.py`) und bei jedem Zugriff.
Ein vorhandener wird übernommen. Die frühere Checkbox „Eigenes Lager" im
Kundenformular gibt es nicht mehr; `is_internal_warehouse` ist über die API
weder setzbar noch löschbar (`routes/customers._protect_warehouse_flag`), und
der Datensatz lässt sich nicht löschen — daran hängt der gesamte Bestand.
Er bleibt aber ein **normaler, auswählbarer Kunde**: eine Anfrage oder
Bestellung darf direkt aufs Lager laufen. In der Kundenliste trägt er dafür das
Kennzeichen „Eigenes Lager".

**Wer den Lager-Kunden braucht, holt ihn über `GET /customers/internal-warehouse`**
(seit 2026-11-24), nicht aus `GET /customers`. Die Liste liefert höchstens
`STANDARD_LISTE` = 2.000 Kunden, neueste zuerst; bei einem großen Stamm fiel
der Lager-Kunde heraus, und „Nachbestellen“ ohne Lieferant
(`usePurchaseInquiries.loadStockArticleForReorder`) meldete „Kein
Lager-Kunde“. Ausfiltern oder beschriften über `is_internal_warehouse` bleibt
erlaubt. Vitest: `purchase-inquiries/usePurchaseInquiries.test.js`.

> **Testfallstrick:** `test_lager_pick.py` löschte früher in einer
> `autouse`-Fixture *alle* Positionen des Lager-Kunden. Auf einer Datenbank mit
> echtem Bestand ist das Datenverlust. Beide Lager-Suiten räumen jetzt nur noch
> Positionen mit Test-Artikel-ID (`art-…`) auf — echte Artikel tragen UUIDs.

**Zählweise:** `services/logistics_service.py::STOCK_STATUSES` ist die einzige
Quelle — `offen` (= eingelagert), `in_verpackung`, `fertig`. `versendet` ist
Historie und **kein** Bestand. Die Antwortschlüssel von
`GET /api/internal-warehouse-stock` heißen exakt wie die Status. Sowohl der
Logistik-Tab (`logistics/StockTab.js`) als auch die Dashboard-Kachel
(`routes/dashboard.py::warehouse_stock_quantity`) hängen daran — Zählweise nie
clientseitig nachbauen.

**Eine Bestandszeile je `(article_id, variant_id)`**, dieselbe Zuordnung wie
Stammsatz, Bewegungen und `perform_lager_pick`. Name und Artikelnummer sind
Anzeige, nicht Schlüssel. Im `$group` laufen beide Felder durch
`logistics_service.leer_als_null` (seit 2026-09-25): Für MongoDB sind
fehlendes Feld, `null` und `""` drei Gruppen. `split_off` übernimmt nur
gesetzte Felder, die ins Lager geschickte Position hat also gar kein
`variant_id`. Vorher stand dieselbe Ware in zwei Zeilen, jede Zeile mit einem
Teil des Bestands und einer scheinbar eindeutigen Herkunft. Welche Zeile oben
stand, war Zufall. Wer eine weitere Gruppierung über Lagerpositionen baut,
nimmt denselben Helfer.

**Teilmengen aus der Pickliste** laufen über je eine eigene Aktion an der
Position (Status `offen`, keine Frachtgruppe). Jede fragt Menge + Notiz ab, das
**Original bleibt bestehen und behält den Rest**:

| Button | Endpunkt | Ziel der Menge |
|--------|----------|----------------|
| Zum Lager schicken | `POST /packing-items/split-off` `target=lager` | neue Position beim Lager-Kunden, Status `offen` → Lagerbestand |
| Teilbestellung | `POST /packing-items/split-off` `target=teilbestellung` | neue Position beim selben Kunden, Status `in_verpackung` |
| Als Muster buchen | `POST /samples/from-packing-item` | Musterlager (siehe 5.5b) |

**Der Herkunftskunde bleibt erhalten** (seit 2026-08-19). „Zum Lager schicken"
ersetzt `customer_*` durch den Lager-Kunden — sonst zählte die Menge nicht zum
Bestand. Der ursprüngliche Kunde wandert deshalb als `origin_customer_*` mit
(gesetzt in `split_off`, Modellfelder an `PackingItem`; ohne die stripte
`response_model=PackingItem` sie wieder weg). Echte Lagerware — Zugangsbuchung
oder Bestellung aufs Lager — hat **keine** Herkunft.

- `GET /internal-warehouse-stock` liefert je Zeile `origin_customers` (je
  Herkunft eine Zeile mit Menge, `customer_id: null` für Lose ohne) und
  `origin_customer` — **nur gesetzt, wenn es genau eine gibt** und kein Los ohne
  Herkunft dazwischenliegt (`_origin_summary`). Bezugsgröße ist `offen`, denn
  nur diese Menge kann `perform_lager_pick` nehmen.
- **Warum nur bei Eindeutigkeit:** eine Bestandszeile fasst Produkt + Artikel
  zusammen und kann Lose verschiedener Kunden enthalten; die Entnahme läuft per
  FIFO über alle. Ein Vorschlag wäre dann falsch, sobald mehr als eine Herkunft
  im Spiel ist.
- **Der FIFO bleibt unberührt.** Die Herkunft ist Information und Vorbelegung,
  kein Filter — `perform_lager_pick` greift weiter auf das älteste Los.
- UI: `LagerPickModal` zeigt bei eindeutiger Herkunft den Kunden als Ziel und
  blendet das Dropdown hinter die Checkbox „Kunde ändern"; bei gemischtem
  Bestand listet es die Herkünfte auf und lässt normal auswählen. Die
  Bestandszeile trägt ein Badge („für &lt;Kunde&gt;" bzw. „Herkunft gemischt"),
  die Zugangszeile der Bewegungen nennt sie im Text, und `SplitOffModal` sagt
  beim Einlagern zu, dass der Kunde erhalten bleibt.

`POST /packing-items/send-to-warehouse` sendet immer die **komplette** offene
Menge — es gibt keinen Split-Parameter und kein Split-Modal mehr. Die neue
Position erbt `ALWAYS_INHERITED + SPLIT_OFF_INHERITED`; `freight_group_id` und
`pallet_group_id` bewusst **nicht**, sonst träte sie einer bereits kalkulierten
Palette bei.

**Picklisten-Sicht:** `GET /packing-items?for_packlist=true` blendet zwei Arten
von Positionen aus — Lagerware (gehört in den Lagerbestand-Tab) und erledigte
Positionen ohne offene Menge. Gefiltert wird **in der Mongo-Query**, damit das
`to_list(1000)`-Limit für die sichtbaren Positionen gilt. Ohne den Parameter
bleibt der Endpunkt allgemein (Tests hängen daran).

> **0-Mengen-Positionen nie löschen.** `send_to_logistics` erkennt über
> `purchase_order_id + position_number`, ob zu einer Bestellposition schon ein
> Packing-Item existiert. Fehlt es, legt der Wareneingang die **volle Menge
> erneut** an — obwohl sie längst abgespalten wurde. Die leere Position ist der
> Beleg „erledigt", deshalb wird sie nur ausgeblendet.
>
> Seit 2026-09-09 hängt der zweite Riegel an der **Bestellposition**
> (AUDIT.md #14): `send_to_logistics` lehnt eine Position mit
> `sent_to_logistics` ab, statt eine zweite Logistik-Position anzulegen oder
> die Menge der vorhandenen absolut auf die Ist-Menge zu setzen. Das Kennzeichen
> wird seit 2026-09-24 **vor** dem Insert bedingt gesetzt (AUDIT.md #87) —
> nur solange es noch nicht steht und Ist- und Mustermenge wie gelesen sind;
> scheitert der Insert, geht es zurück. Vorher stand zwischen Prüfung und
> Setzen der komplette Insert, und vier gleichzeitige Klicks legten vier
> Positionen an. Geschrieben wird es wie jede Positionsänderung im
> Wareneingang über seinen Feldpfad (`items.{i}.…`) — nie mehr das ganze
> `items`-Array, sonst löscht die zweite gleichzeitige Erfassung die Menge
> der ersten.
>
> **Die Felder des Wareneingangs stehen in keinem Modell** (`received_quantity`,
> `received_at` (seit 2026-12-03, §5.8),
> `sent_to_logistics`, `sample_quantity`, `delivered_quantity`,
> `quote_position_number` …). `PUT /purchase-orders/{id}` parst die Positionen
> aber als `QuoteItem`, und Pydantic verwirft Unbekanntes. Deshalb läuft das
> Array dort durch `helpers.bewahre_serverfelder`: was das Modell nicht kennt,
> kommt aus dem Bestand, zugeordnet über die ID, ohne ID über die eindeutige
> Positionsnummer. Bis 2026-09-24 löschte jedes Speichern — etwa beim Schmücken
> einer Position — die Ist-Menge (AUDIT.md #61). Wer einen weiteren Endpunkt
> baut, der ein ganzes Positions-Array ersetzt, nimmt denselben Helfer.

> **Lagerware wechselt ihren Status nicht über `PUT /packing-items/{id}`**
> (seit 2026-09-24, AUDIT.md #78) — nur über Auslagern, Korrektur und Planung
> aufheben (409 sonst; ebenso für eine für eine geplante Auslagerung
> reservierte Position). Vorher verschwand sie mit `"versendet"` ohne Bewegung
> aus dem Bestand, und `"offen"` holte versendete Ware zurück. Unverändert
> mitgeschickt (so speichert die Pickliste) bleibt erlaubt, Kundenpositionen
> ebenso. Die Status aller vier Update-Modelle sind `Literal`
> (`PackingItemStatus`, `FreightStatus`, `DeliveryNoteStatus` in
> `models/logistics.py`, `PurchaseOrderStatus` in `models/purchase.py`);
> `merged`/`cancelled` setzt und verlässt eine Bestellung nicht per `PUT`,
> und die AB prüft einen **Wechsel** gegen `sales.AB_STATUS`.

Weil Lagerware damit nicht mehr über die Pickliste erreichbar ist, gibt es im
Lagerbestand-Tab je Einzelposition **Menge korrigieren**
(`POST /packing-items/lager-correct`, absolute Menge wie bei der Muster-Korrektur)
und **Löschen** — sonst wäre eine Fehlbuchung dort nicht mehr zu heilen. Beide
hängen im Aufklappbereich an der **Zugangszeile** der Bewegungsliste (siehe
unten): die ist 1:1 die eingelagerte Position.

> **Die Korrektur schreibt nur auf den Stand, den der Dialog gezeigt hat**
> (seit 2026-09-24, AUDIT.md #69). Gerade weil die Menge absolut ist: stand
> im Dialog 10.000, wurden dazwischen 8.000 ausgelagert und dann 9.500
> eingegeben, behauptete der Bestand vorher 9.500 bei 1.500 im Regal. Das
> Frontend schickt deshalb `quantity_before` mit; weicht der Bestand davon ab,
> kommt 409 mit der aktuellen Menge. Geschrieben wird zusätzlich nur, solange
> Menge, Status und Lager-Kunde so stehen wie gelesen. Eine **reservierte**
> Position (`planned_customer_id`) ist nicht korrigierbar (400) — erst die
> Planung aufheben. Ohne `quantity_before` gilt der alte Vertrag, nur die
> Lücke innerhalb des Aufrufs ist geschlossen.

**Bewegungen** (`movements` je Zeile, seit 2026-08-18): Zugang, Abgang und
Korrektur mit Vorzeichen, neueste zuerst. Im Aufklappbereich stehen sie — wie
die Historie — in einem **standardmäßig zugeklappten** Abschnitt
(`StockGroupDetails.CollapsibleBlock`): beide wachsen mit jeder Buchung und
schoben sonst Funktionen und Produkt-Infos aus dem Blick.

- Geschrieben werden nur **Veränderungen** an einer bestehenden Position, als
  `stock_movements` am Packing-Item (`logistics_service.stock_movement`):
  `perform_lager_pick` → `out`, `correct_stock_quantity` → `correction`
  (Differenz). Vorher hinterließ die Entnahme an der Quellposition **gar keine
  Spur** — die Menge sank still, die Notiz landete am neuen Item beim
  Zielkunden und damit außerhalb des Lagerbestands.
- **Der Zugang wird zurückgerechnet**, nicht mitgeschrieben
  (`_build_stock_movements`: heutige Menge minus aller Veränderungen). Nur so
  erscheint *jeder* Weg ins Lager — Bestellung, Restposten-Split, manuelle
  Zugangsbuchung — ohne dass die erzeugende Stelle davon wissen muss. Altlose,
  die vor der Einführung entnommen wurden, zeigen ihren Zugang in Höhe des
  Restbestands.
- Die Bewegungsabfrage läuft über **alle** Positionen des Lager-Kunden, auch
  die auf `versendet` gefallenen — die Bestands-Aggregation blendet die aus,
  und dort verschwände ausgerechnet die Entnahme, die ein Los aufgebraucht hat.
  Reservierte Positionen bleiben außen vor: sie sind kein eigener Zugang, ihr
  Abgang steht am Quell-Los.
- **Eine Entnahme, eine Zeile** (seit 2026-10-13): alle Abgänge eines
  `perform_lager_pick` tragen dieselbe `entnahme_id` (= ID der neuen
  Zielposition), die Bewegungsliste dazu je Abgang `lot_created_at` und
  `lot_order_number`. Gebucht wird weiter je Los; der Tab fasst über
  `stock/bewegungenGruppiert.js` zu einer Zeile mit Summe zusammen, aufklappbar
  in die Anteile (Altbestand ohne Kennung: Abgänge mit gleichem Zeitstempel und
  Text).

**Auslagern, sofort oder geplant** (`POST /packing-items/lager-pick`): Der Bestand
wird in beiden Fällen **sofort** entnommen — die Menge ist damit reserviert und
nicht doppelt verplanbar. Das UI fragt **KW + Jahr** ab und rechnet auf Montag
08:00 lokal um (`mondayOfIsoWeek` im `LagerPickModal`).

| | ohne `scheduled_at` | mit `scheduled_at` |
|---|---|---|
| Kunde der neuen Position | Zielkunde | **Lager-Kunde**, Ziel steht in `planned_customer_*` |
| Status | `in_verpackung` | `offen` |
| sichtbar in | Pickliste | **Lagerbestand**, als eigene geplante Zeile |

Eine geplante Auslagerung durchläuft damit **zwei Schwellen auf demselben
`scheduled_send_at`**:

1. **T − `PLANNED_HANDOVER_LEAD_DAYS`** (7 Tage): `handover_planned_lager_picks`
   schreibt `customer_*` auf den geplanten Kunden um und leert `planned_*`. Ab
   jetzt steht die Position in der Pickliste.
2. **T**: `process_scheduled_sends` schaltet auf `in_verpackung` (wie bei
   „Geplant senden").

Beide Durchgänge laufen in dieser Reihenfolge in `_process_scheduled_sends_internal`.

**Die Übergabe schreibt nur, solange die Planung steht wie gelesen** (seit
2026-09-25, AUDIT.md #129): Filter auf `planned_customer_id`,
`scheduled_send_at` und `offen`. Vorher reichte die ID — eine zwischen Lesen und
Schreiben aufgehobene Planung ging trotzdem an den Kunden, statt im Bestand zu
bleiben. Ein Fehler an einer Position wird geloggt und übersprungen, statt den
Durchlauf abzubrechen; `handed_over` zählt nur tatsächlich übergebene.

**Folgen, die man leicht übersieht:**
- **Der FIFO sortiert in Python** (`logistics_service.fifo_order`), nicht über
  `.sort("created_at", 1)`. `created_at` lag je nach Erzeuger als ISO-String
  oder als BSON-Date vor, und MongoDB sortiert erst nach BSON-Typ und dann nach
  Wert — String steht vor Date. Damit lief jedes vom Wareneingang angelegte Los
  grundsätzlich vor jedem per Split oder Zugangsbuchung entstandenen,
  unabhängig vom Alter (aufgefallen an BEST-2026-00106: 20.000 aus dem
  jüngeren, danach 10.000 aus dem älteren Los). `routes/warehouse.py` schreibt
  seit 2026-08-19 ein datetime, Altbestand richtet
  `python -m backend.scripts.migrate_packing_item_dates` (idempotent). Die
  Python-Sortierung bleibt trotzdem — **ein einziger String-Schreiber genügt**,
  um die Reihenfolge wieder zu kippen.
- Eine Entnahme über **mehrere Lose** ist normal: reicht ein Los nicht, greift
  der FIFO weiter. Beim Kunden entsteht trotzdem *eine* Position über die volle
  Menge; die mehreren Zeilen stehen nur im Lagerbestand, als Abgang je Quell-Los.
- Der FIFO in `perform_lager_pick` **überspringt** Positionen mit
  `planned_customer_id` — sonst zehrte eine neue Auslagerung eine bereits
  zugesagte Menge auf.
- **Scheitert die Auslagerung nach der Entnahme, kommt der Bestand zurück**
  (seit 2026-09-25, AUDIT.md #128). `_consume_from_lot` liefert je Los einen
  Rückbauschein; bricht die Schleife oder das Anlegen der Zielposition ab,
  bucht `_auslagerung_gescheitert` relativ per `$inc` zurück, entfernt die
  Abgangsbewegung über ihre `id` und holt ein geleertes Los von `versendet`
  auf `offen`. Vorher waren die Stücke weder im Lager noch beim Kunden.
- `get_internal_warehouse_stock` liefert reservierte Positionen getrennt in
  `planned`; sie zählen **nicht** in die Artikel-Summen (`items`), sonst wäre
  nicht erkennbar, dass die Menge schon verplant ist. Summe in `totals.geplant`.
- `POST /packing-items/cancel-lager-plan` gibt eine Reservierung als freien
  Bestand zurück. Nach der Übergabe (Schritt 1) ist die Position beim Kunden —
  „Planung aufheben" in der Pickliste macht daraus eine normale offene Position,
  sie wandert **nicht** ins Lager zurück.
- **Eine geplante Auslagerung lässt sich nicht löschen**, nur aufheben
  (`PlannedDetails` zeigt allein „Planung aufheben"). Ein „Löschen" hätte die
  reservierte Menge ersatzlos entfernt, ohne sie ins Lager zurückzubuchen — ein
  Warenverlust per Mausklick, direkt neben dem harmlosen Knopf. Nach dem
  Aufheben liegt die Menge wieder frei im Bestand und lässt sich dort ganz
  normal korrigieren oder löschen.

### 5.5b Musterlager (Stammdaten → Muster)

Zugänge laufen ausschließlich über `services/sample_service.py::book_sample_in`
— Gruppierung je Artikel/Variante über `property_hash`, jede Buchung als
`SampleMovement`. Zwei Endpunkte führen dorthin, beide mit demselben Modal
(`warehouse/SampleBookingModal.jsx`):

1. **Wareneingang** — `POST /samples/from-incoming`. Menge zurückbehalten, bevor
   die Position an die Logistik geht. Die Ist-Menge bleibt unverändert, die
   Mustermenge läuft als `sample_quantity` auf der Bestellposition mit und wird
   erst beim Versand abgezogen (`net_qty = received - sample_qty`).
2. **Pickliste** — `POST /samples/from-packing-item` (Button „Muster entnehmen"
   neben „An Kommissionierung senden"). Bucht **nicht** sofort: die Ware liegt im
   Lager und muss erst aus dem Stapel gezogen werden. Der Aufruf hinterlegt
   deshalb nur einen Auftrag als `sample_request` am Packing-Item; nur für
   Positionen im Status `offen`, ein erneuter Aufruf ersetzt einen offenen
   Auftrag.

   **Erledigt wird er in Lager → Kommissionierung** über
   `POST /samples/packing-request/{id}/confirm` — erst dort sinken
   `quantity_production` und `quantity_packed`, und erst dort entsteht der
   Musterbestand. Vorher wäre die Menge doppelt gezählt (im Stapel und im
   Musterlager). Die Bestätigung prüft bewusst **keinen** Status: beauftragt
   wird in der Pickliste (`offen`), erledigt in der Kommissionierung
   (`in_verpackung`). `DELETE /samples/packing-request/{id}` verwirft.

   Wurde für die Bestellposition schon im **Wareneingang** ein Muster
   zurückbehalten, lehnt die Beauftragung ab und die Pickliste blendet die
   Aktion aus — die Menge ist dort längst abgezogen. Dafür reichert
   `logistics_service.enrich_packing_items_with_shipping_info` jede Position mit
   `incoming_sample_quantity` aus der Bestellposition an (ein Batch-Query je
   Bestellung, keine Auflösung pro Position).

**Gebucht wird genau einmal** (seit 2026-09-24, AUDIT.md #86):

- **Bestätigen belastet zuerst die Position, dann wird gebucht.** Ein bedingtes
  Update hält den gelesenen Auftrag fest (`sample_request.quantity` und
  `requested_at`) und verlangt genug Menge; `quantity_packed` sinkt per
  Pipeline-Update mit, nie unter 0. Ein zweiter Klick bekommt 409. Scheitert
  die Buchung, gehen Menge und Auftrag zurück. Vorher lief es andersherum und
  schrieb die Menge absolut: vier Klicks, vier Buchungen.
- **`book_sample_in` zählt per `$inc`** und legt ein neues Muster nur einmal
  an — Unique-Index `sample_article_key` auf `(article_id, property_hash)`
  (`server.py`, bei Dubletten nur eine Warnung wie bei `stock_article_key`).
  Die zweite gleichzeitige Erstbuchung fängt den `DuplicateKeyError` und bucht
  auf das eben entstandene Muster.
- **Wareneingang** (`from-incoming`): die Mustermenge an der Bestellposition
  wird zuerst bedingt hochgezählt, dann gebucht. Die Bedingung läuft über
  `$expr` und `$arrayElemAt`, **nicht** über `items.<i>.feld: null` — so ein
  Filter prüft auch ein Feld `"0"` in jedem Element, das immer fehlt, und
  `null` passt dann auch auf eine längst gesetzte Menge.

**Löschen ist zweistufig** (`DELETE /samples/{id}`): Mit Bestand bucht der Aufruf
nur den Rest aus (Bewegung `out`, Notiz „Als aufgebraucht markiert") — das Muster
gilt danach als *aufgebraucht*, was im Musterlager nichts anderes ist als
`quantity == 0` und schon immer als eigener Filter existierte. Weil das über eine
normale Zubuchung umkehrbar ist, darf es **jeder Mitarbeiter**. Erst der Aufruf
auf einem aufgebrauchten Muster entfernt Eintrag und Historie endgültig, und das
nur als **Admin**. Wer in Tests aufräumt, muss also **zweimal** löschen — die
Fixtures in `test_samples.py` und `test_sample_from_packing_item.py` tun das.

**Filter nach Bestellung:** Die Bestellnummer steht an den Bewegungen
(`source_order_number`). Fürs Filtern führt der Musterartikel sie zusätzlich als
Liste `source_order_numbers` mit — ein Muster kann über mehrere Wareneingänge
zusammenwachsen, `book_sample_in` pflegt sie per `$addToSet`. Bestand alter
Muster nachziehen: `python -m backend.scripts.migrate_sample_source_orders`
(idempotent).

**Was die Musterliste zeigt, wird beim Lesen abgeleitet** (seit 2026-12-09,
`sample_service.fuer_anzeige`, Lesemodelle `SampleArticleRead` und
`SampleMovementRead`). Gespeichert wird davon nichts; `SampleArticle` und
`SampleMovement` gehen als `dict()` in die Datenbank und kennen die Felder
nicht.

- **Maße** nach der Regel der Belege (`utils/format.masszeile`,
  `masslegende`): `dimensions` und `dimensions_legend` entstehen aus den
  Zahlen des Musters. Der beim Buchen gespeicherte Text ist nur noch Rückfall
  für ein Muster ohne Maße. Vorher eine eigene Fassung mit Kürzeln
  („200.0 x 300.0 mm + BF 30“), in der Falten und Klappe fehlten.
- **Kunden und Lieferanten aller Buchungen:** `customer_ids`/`supplier_ids`
  am Muster, per `$addToSet` wie die Bestellnummern. **Nur IDs**: die Namen
  kommen beim Lesen aus dem Stamm (`customers`, `suppliers` als
  `[{id, name}]`, die der ersten Buchung zuerst). `customer_id`/`-name`
  bleiben die der ersten Buchung. Muster von vor dem 2026-12-09 haben die
  Listen nicht und zeigen weiter nur die erste Buchung; eine Migration gibt
  es bewusst nicht (Entscheidung des Nutzers).
- **`print_motif` und `material_look`** stehen seit demselben Tag am Muster.
  Beide zählen zum Fingerprint (§5.2); zwei Muster, die sich nur darin
  unterscheiden, sahen in der Liste gleich aus. Ältere Muster haben sie nicht.
- **Wer gebucht hat:** `created_by_name` an der Bewegung über `mit_namen`
  (§5.11). Die Oberfläche las `created_by_email`, das seit AUDIT.md #35
  niemand mehr schreibt.
- **Die Liste läuft über `helpers.listen.uebersicht`** (§5.10) mit
  `MAX_LISTE`; vorher `to_list(1000)` ohne Hinweis.

Frontend (`components/samples/`):
- `musterAnzeige.js` ist die eine Stelle für das, was Tabelle, Filter und
  Suche zeigen (Material, Druck, Farben, Kunden, Bestellungen).
  **Die Farbanzahl ist ein Optionswert** (§5.6b): `farbenText` löst sie über
  die Produkteinstellungen auf; bis dahin fiel ein Kürzel über `parseInt`
  still weg.
- `SampleTable` sortiert über `shared/useTableSort` (§5.1a); ohne Klick
  bleibt die Serverreihenfolge, zuletzt gebucht zuerst. Die Spalte
  „Produktart“ gibt es nicht mehr: sie zeigte den Namen des Templates, also
  den des Produkts. Kunde und Lagerplatz geben über `max-w-0` mit Breite in
  Prozent nach; die Zellen tragen `!px-2.5`, weil `.table td` aus `App.css`
  gegen eine einfache Utility gewinnt (§7).
- `SampleFilterBar`: das Suchfeld steht immer da, die Auswahlfelder liegen
  hinter dem Knopf „Filter“, der die gesetzten zählt. Jeder Eintrag in
  `SELECTS` liefert über `werte(muster)` alle Auswahlwerte eines Musters; ein
  Muster passt, sobald einer gewählt ist. So findet der Filter es bei jedem
  seiner Kunden. Die Suche verlangt jedes Wort, wie die Artikelsuche.

**Das Musterlager in Auskunft und Löschen** (seit 2026-12-09). Bis dahin
kannten beide es nicht: die Auskunft für Kunde und Lieferant nannte ihre
Muster nicht, und ein gelöschter Kunde stand am Muster weiter mit Namen.

- **Auskunft:** `sample_articles` und `sample_movements` stehen in
  `auskunft.KUNDE` und `LIEFERANT`, gefunden über `customer_id`/`customer_ids`
  bzw. `supplier_id`/`supplier_ids`, an den Bewegungen über `customer_id`
  (Entnahme an ihn) und `origin_customer_id` (Zubuchung aus seiner Ware; das
  Feld schreibt `book_sample_in` seit demselben Tag, ältere Zubuchungen haben
  es nicht).
- **Positivliste statt Ausschluss:** `MUSTER_IN_DER_AUSKUNFT` und
  `MUSTERBEWEGUNG_IN_DER_AUSKUNFT` (`Fundstelle.nur`). Ein Muster wächst über
  die Ware mehrerer Kunden zusammen; `customer_name` ist der der ersten
  Buchung und damit oft der eines **anderen**. Hinaus gehen die Ware und die
  Buchungen, nie Namen, Lagerplatz oder Notiz. Ein neues Feld am Muster gerät
  so nicht von selbst in die Auskunft.
- **Löschen:** `sample_service.herkunft_entfernen`, aufgerufen in
  `loeschen.loesche_geschaeftspartner` für Kunden und Lieferanten, in
  **beiden** Ausgängen. Name und Kennung gehen vom Muster und aus den
  Bewegungen, **das Muster und sein Bestand bleiben** (Entscheidung des
  Nutzers: es liegt im Regal, und ein Muster ist kein Buchhaltungsbeleg).
  Die Antwort nennt es unter `muster`.
- **Ein Muster hält niemanden fest:** beide Fundstellen tragen `verweis=True`
  (§5.12a). Ein Kunde, an dem nur ein Muster hängt, wird wirklich gelöscht.
- **Altbestand:** `python -m scripts.repair_muster_geloeschte` (Probelauf,
  `--apply` schreibt, idempotent) nimmt Kunden und Lieferanten vom Musterlager,
  die es nicht mehr gibt oder die gesperrt sind. Das Protokoll nennt nur
  Kennungen.
- Nicht erfasst: Namen in Freitexten (Notiz am Muster, Notiz einer Bewegung)
  und sehr alte Muster mit Namen ohne Kennung.
- `tests/test_muster_dsgvo.py` (Wegwerf-Datenbank) und drei Tests in
  `tests/test_samples.py` (API).

**Fallstrick:** Ein Packing-Item trägt **nicht** die volle Spezifikation (kein
Material, kein Druck, keine `template_values`) — `generate_variant_property_hash`
darauf ergäbe einen Hash über eine fast leere Spec und alle Muster eines Artikels
fielen in denselben Topf. Deshalb löst
`logistics_service.resolve_source_order_item` über `purchase_order_id` +
`position_number` erst die Bestellposition auf; ohne sie wird die Buchung mit 400
abgelehnt statt falsch zu gruppieren.

### 5.5c Lagerware (Stammsätze, Warnungen, Verkauf aus dem Lager)

Eine **Lagerware** ist ein Produkt, das dauerhaft vorgehalten, regelmäßig
nachbestellt und oft direkt vom Lager zum Kunden geschickt wird. Seit
2026-08-16 hat sie einen eigenen Stammsatz in `stock_articles`
(`models/stock_article.py`, Endpunkte in `routes/stock_articles.py`).

> **Der Stammsatz führt niemals eine Menge.** Der Bestand sind und bleiben die
> `packing_items` (§5.5a). Im Stammsatz steht nur, was sich daraus *nicht*
> ableiten lässt: `price_per_1000` (VK-Festpreis), `purchase_price_per_1000`
> (EK, optional), `min_stock`, Lieferant für die Nachbestellung, `is_active`.
> Seine bloße Existenz ist der zweite Zweck — ohne ihn verschwände eine
> aufgebrauchte Ware mitsamt Zeile und niemand erführe, dass sie leer ist.

- **Schlüssel** ist `(article_id, variant_id)`, nach dem Anlegen unveränderlich
  — daran hängt der bereits gebuchte Bestand. `""` und `None` sind dieselbe
  Aussage; `normalize_variant_id` (+ Validator im Modell) erzwingt das, weil
  ein Unique-Index beides unterscheidet, der Join und `perform_lager_pick`
  aber nicht.
- **Zugang ohne Bestellung:** `POST /stock-articles/{id}/booking` →
  `logistics_service.book_stock_in`. Legt **immer eine neue** Lagerposition an
  (Status `offen`) und schreibt bewusst **keine** `purchase_order_id`: der
  Wareneingang erkennt über `purchase_order_id + position_number`, ob zu einer
  Bestellposition schon ein Item existiert. Der zweite Weg ins Lager bleibt die
  Bestellung auf den Lager-Kunden (§5.5a) — dafür gibt es „Nachbestellen".
- **Nachbestellen verzweigt nach Datenlage.** Steht am Lagerartikel ein
  **Lieferant**, entsteht über `POST /purchase-orders/quick-create` direkt eine
  **Bestellung als Entwurf** auf den Lager-Kunden (Dialog fragt Menge und
  Liefer-KW; Vorschlag ist die Fehlmenge zum Mindestbestand). Fehlt der
  Lieferant, führt der Knopf wie zuvor in die Einkaufsanfrage
  (`/purchase/inquiries?stock_article=<id>`) — dort fragt man Preise an und
  trägt den Lieferanten danach nach. Ein Angebot entsteht in **keinem** Fall:
  eine Zusage an den eigenen Bestand gibt es nicht.
  Die Einkaufsanfrage hat seit 2026-10-13 eigene **Staffelmengen** (die erste
  ist die Menge, `positionenZumSpeichern`) und ist auch ohne Verkaufsanfrage
  bearbeitbar: die Detailseite baut ihre Positionen aus der Einkaufsanfrage,
  die Verkaufsanfrage ergänzt nur (`inquiry/bearbeitungsPositionen`).
  **Verbundmaterialien** lassen sich seit 2026-11-25 im Formular der
  Einkaufsanfrage (Nachbestellen, Bearbeiten über `?edit=`) und auf ihrer
  Detailseite eingeben – dieselbe Komponente wie in der Verkaufsanfrage
  (`shared/VerbundMaterialien.jsx`). Gespeichert wie dort (Stärke als Zahl,
  nur vollständige Einträge, `positionenZumSpeichern.verbundBereinigt`), ein
  übernommener Artikel füllt sie vor, ein anderes Produkt leert sie.
  - `status_target` ist zwingend **`draft`**: bei `"ordered"` legt der Endpunkt
    zusätzlich eine **Auftragsbestätigung** an — an das eigene Lager sinnlos.
  - Kein `create_sales_quote`: der Wareneingang liest das Angebot nur optional
    (Wunsch-KW aus dem Laufzettel), eine Kundenrechnung gibt es nicht.
  - Die Position trägt `is_stock_item` + `variant_id`, damit
    `_auto_link_articles` sie überspringt und keine Geistervariante anlegt.
- **`DELETE /stock-articles/{id}` entfernt nur den Stammsatz.** Die Positionen
  bleiben stehen — sie sind der echte Bestand, den zu löschen wäre ein
  Warenverlust per Mausklick. Die Ware fällt auf `unmanaged` zurück.
- **Warnstufe:** `logistics_service.stock_level(available_qty, master)` ist die
  **einzige** Stelle der Einstufung — Lagerbestand-Tab und Dashboard-Kachel
  hängen beide daran, nie clientseitig nachbauen.

  | Stufe | Bedeutung |
  |---|---|
  | `unmanaged` | kein **oder inaktiver** Stammsatz — Restposten sind keine Lagerware, stillgelegte auch nicht |
  | `empty` | Lagerware ohne verfügbare Menge (rot „leer") |
  | `low` | unter `min_stock` (gelb „fast leer"); `min_stock = 0` heißt „nur bei 0 warnen" |
  | `ok` | alles in Ordnung |

  Bezugsgröße ist **`offen`**, nicht die Summe über `STOCK_STATUSES`: nur diese
  Menge kann `perform_lager_pick` entnehmen. Über die Gesamtsumme zu warnen
  käme zu spät — der Bestand sähe voll aus, während nichts mehr lieferbar ist.
- **`GET /internal-warehouse-stock` wurde rein additiv erweitert** (§5.5a: die
  Antwortschlüssel sind Vertrag). Neu je Zeile `stock_article` und
  `stock_level`, in `totals` die Zähler `kritisch` und `lagerartikel`, dazu
  `movements`/`movement_count` (§5.5a). Lagerwaren **ohne** Bestand kommen als
  eigene Zeilen mit Mengen 0 mit — samt Bewegungen, denn gerade dort steht,
  wohin der letzte Bestand gegangen ist.
- **Zulauf** (seit 2026-10-12): je Zeile `zulauf` (Bestellung, Lieferant,
  Position, Menge, KW, `im_wareneingang`) und `zulauf_menge`, in `totals` die
  Summe `zulauf` (`logistics_service.zulauf_je_artikel`).
  - **Quelle:** Bestellungen auf den Lager-Kunden in `ordered`/`delivered`,
    ohne `merged_into`. Ein Entwurf ist keine Zusage und zählt nicht.
  - **Grenze ist `sent_to_logistics`** an der Bestellposition: ab dann ist die
    Ware `offen`, nie beides zugleich. Erfasst, aber nicht weitergegeben, steht
    sie mit `im_wareneingang: true` noch im Zulauf.
  - **KW** aus `utils/kalenderwoche.liefer_kw`, derselben Regel wie im
    Produktionsplan (Versanddatum vor Bestellkopf), aber ohne dessen Rückfall
    auf die laufende Woche; ohne Angabe `null`, sortiert zuletzt.
  - Ware nur im Zulauf bekommt eine eigene Zeile mit Mengen 0 (`unmanaged`).
  - **Kein Bestand:** `offen`, `stock_level` und die Dashboard-Kachel bleiben
    unberührt — eine Lieferung kann sich verschieben, die Warnung bleibt.
    `tests/test_lagerbestand_zulauf.py`.
- **Migration:** `python -m backend.scripts.migrate_stock_articles` (idempotent)
  legt den Unique-Index an und erzeugt aus vorhandenem Lagerbestand Stammsätze
  — **inaktiv und ohne Preis**, weil beides eine kaufmännische Entscheidung ist.

**Verkauf aus dem Lager.** Eine Angebotsposition mit `is_stock_item` wird
**nicht bestellt**, sondern nach der Freigabe über die Auftragsbestätigung aus
dem Bestand entnommen:

| Schritt | Stelle |
|---|---|
| Auswahl im Angebot | `sales/quote/form/StockArticlePicker.jsx`, oder Deep-Link `/sales/quotes?stock_article=<id>` |
| Bestellung | `convert-to-purchase-order` **überspringt** Lagerware und meldet sie in `skipped_stock_items` |
| Auslagern | Button auf der AB → `POST /order-confirmations/{id}/pick-stock` |

**„Vorab-Lieferung" (`advance_delivery`) ist eine Erlaubnis, keine Automatik.**
Gesetzt darf `pick-stock` eine **Teilmenge** entnehmen; ohne den Haken wartet
die Position, bis die ganze offene Menge im Lager liegt. Auf die Bestellung
wirkt das Kennzeichen **nicht** — die Fehlmenge geht so oder so mit.

Die einzige Stelle, an der es wirkt, ist der Mengenvorschlag und die Sperre im
Auslager-Dialog (`StockPickModal`), gespiegelt in `routes/sales.py::pick-stock`:

| Bestand vs. offene Menge | mit Vorab-Lieferung | ohne |
|---|---|---|
| reicht | volle Menge | volle Menge |
| reicht teilweise | Teilmenge geht raus, Rest bleibt offen | **0** — die Position wartet |
| leer | 0 | 0 |

Die Frage dahinter ist kaufmännisch, nicht technisch: **Nimmt der Kunde eine
Teillieferung an?** Wenn ja, geht der Lagerbestand sofort raus und die Fehlmenge
folgt aus der Bestellung; wenn nein, geht alles zusammen. Deshalb steht der
Haken im **Angebot** — dort wird es mit dem Kunden vereinbart — und nicht erst
beim Auslagern.

> Gesetzt wird er ausschließlich im **Neuanlage-Formular**
> (`quote/form/QuotePositionForm`). Weder die Angebots-Detailseite noch die AB
> bieten ihn an; wer ihn nachträglich braucht, muss die Position neu anlegen.

Damit die Entnahme nicht vergessen wird, hängt die Umwandlung bei einem Angebot
mit Lagerware `?auslagern=1` an die AB-URL, und die Detailseite öffnet den
Auslager-Dialog von selbst (Mengen sind dort bereits vorbelegt). **Gebucht wird
trotzdem erst auf Klick**: eine Entnahme ist eine Bestandsbewegung und nur über
„Menge korrigieren" wieder geradezuziehen. Das Flag wird sofort per `replace`
aus der URL genommen, sonst käme der Dialog bei jedem Reload wieder.

- **`build_quote_item` setzt `is_stock_item` explizit über `bool(...)`** und
  **nicht** über `_QUOTE_ITEM_COPIED_FIELDS` — dort lieferte `src.get()` bei
  jedem normalen Angebot `None`, und die Vorabvalidierung `SalesQuote(**quote)`
  scheiterte damit mit 422. Deshalb ist das Feld zusätzlich `Optional[bool]`.
- **Lagerware bekommt keine Varianten** (`build_quote_item` leert sie) und wird
  von `_auto_link_articles` **übersprungen**: die Variante existiert bereits,
  und die Position trägt nicht die volle Spezifikation — der Fingerprint träfe
  nie und es entstünde bei jedem Angebot eine Geistervariante.
- **Ohne den Lagerware-Filter in `convert-to-purchase-order`** fiele die
  Position in die `_no_supplier`-Gruppe und erzeugte eine Bestellung ohne
  Empfänger. Ein Angebot **nur** aus Lagerware liefert 400; der Status bleibt
  `approved`, denn `ordered` behauptete eine Bestellung.
- **Im Formular** überspringt der Varianten-Regenerierungs-Effekt
  `is_stock_item` und `variantSigRef` wird vorbelegt — sonst baute eine zweite
  Staffelmenge eine Variantentabelle und verdrängte das VK-Feld mit dem
  Festpreis (dieselbe Falle wie beim Duplizieren, §5.1b).
- **Überdeckung wird gewarnt, nicht blockiert** — weder im Angebot noch beim
  Auslagern. Ein Angebot reserviert nichts; `pick-stock` entnimmt bei
  Unterdeckung anteilig und meldet den Rest, statt abzubrechen.
- **`pick-stock` ist wiederholbar:** `item.picked_quantity` wächst kumulativ,
  ein zweiter Aufruf zieht nur den Rest. Es gibt **keine Mongo-Transaktion**,
  deshalb wird ausschließlich die tatsächlich entnommene `consumed_qty`
  fortgeschrieben — nie die angeforderte.
- **`picked_quantity` und `stock_picks` schreibt nur `pick-stock`** (seit
  2026-09-24, AUDIT.md #62). `PUT /order-confirmations/{id}` übernimmt sie je
  Positions-ID aus dem Bestand (`helpers.bewahre_entnahmen`); vorher ließ sich
  `picked_quantity` auf 0 setzen, und dieselbe Ware ging ein zweites Mal aus
  dem Lager — auch unabsichtlich, wenn die Detailseite einen Stand von vor dem
  Auslagern speicherte. Eine **ausgelagerte Position lässt sich nicht mehr
  entfernen** (409): neu angelegt gälte sie mit neuer ID als nicht entnommen.
  Und das Positions-Array wird nur geschrieben, solange die Entnahmen noch so
  stehen wie gelesen (`helpers.entnahme_bedingung`) — sonst 409 statt eine
  gleichzeitige Auslagerung zu überschreiben.
- **Die Produktspezifikation einer Lagerware ist im Angebot nur lesbar**
  (`InquiryPositionForm`, Prop `specsLocked`; `QuoteItemCard` fällt bei
  `is_stock_item` auch im Bearbeiten-Modus in die Anzeige-Darstellung). Die Ware
  liegt fertig im Lager — eine hier geänderte Materialstärke gäbe es dort nicht,
  und der Beleg behauptete etwas, das niemand liefern kann. Menge, Staffeln,
  Preis und Anhänge bleiben bearbeitbar: die gehören zum Kundenauftrag, nicht
  zum Produkt. Gepflegt wird die Spezifikation über den Artikel
  (Stammdaten → Produkte) bzw. den Lagerware-Stammsatz.
- **Lagerware ohne Preis ist gesperrt wie jede Position** (seit 2026-11-26,
  §5.1b „Kein Angebot ohne Verkaufspreis“): Freigabe, Versand und AB
  antworten mit 409, bis der Preis im Angebot steht. Weil `pick-stock` erst an
  der AB hängt und `convert-to-purchase-order` Lagerware überspringt, kommt
  eine Lagerware-Position zu 0 auf keinem regulären Weg mehr bis zur
  Rechnung.
- **An der Bestellung ebenso** (seit 2026-11-12): eine Position mit
  `is_stock_item` oder `is_stock_shortfall` zeigt auf der Bestell-Detailseite
  (`OrderItemCard`) die Spezifikation auch im Bearbeiten-Modus nur an, mit dem
  Hinweis „Lagerware: Spezifikation wird am Artikel gepflegt.“; der Server
  lehnt eine geänderte Spezifikation mit 409 ab (§5.5d).

### 5.5d Bestellung abschicken: „Bestellt" vor dem PDF

Auf der Bestell-Detailseite steht **„Bestellt"** (`PUT /purchase-orders/{id}`
mit `status: "ordered"`); **„Bestellung PDF" erscheint erst danach**. Das PDF ist
der Beleg der *abgeschickten* Bestellung — solange sie Entwurf ist, gäbe es
sonst ein Dokument zu einer Bestellung, die es im System noch nicht gibt.
Aufbau, Sprache und Inhalt des PDFs: §5.5g.

- Bei `merged` (in einer Sammelbestellung aufgegangen) und `cancelled` gibt es
  keinen der beiden Knöpfe.
- Der Statuswechsel legt zusätzlich die **Auftragsbestätigung** an – oder
  hängt die Bestellung an die vorhandene AB des Angebots (eine AB je Angebot,
  seit 2026-11-26, §5.5e); die Rückfrage im UI sagt beides, sonst käme sie
  unangekündigt. Er setzt außerdem das Angebot auf „Bestellt" und die AB auf
  „Bestätigt" (§5.14) — beim Anlegen des Bestellentwurfs bleibt das Angebot
  „Freigegeben".
- Er rechnet außerdem **Versanddatum und Liefertermin** mit dem jetzigen
  Zeitpunkt neu, soweit sie noch automatisch sind (§5.5f).
- **Die Vorbedingung „Angebot muss freigegeben sein" wird vor dem Schreiben
  geprüft.** Vorher lief `update_one` zuerst und der `raise` danach: die
  Bestellung stand nach dem 400 auf „bestellt", ohne dass es eine AB gab, und
  ein zweiter Versuch nach der Freigabe tat gar nichts mehr, weil der Status
  schon passte.

**Gelöscht wird nur ein Entwurf** (seit 2026-10-12). `DELETE
/purchase-orders/{id}` (nur Admin) löscht eine Bestellung, solange sie `draft`
oder `pending` ist (`purchase.LOESCHBARE_BESTELLSTATUS`) und nichts an ihr
hängt; sonst 409 mit den Folgebelegen. Vorher löschte der Endpunkt
bedingungslos: die AB zeigte danach ins Leere, die Verpackungspositionen
verloren ihre Bestellung, `find_confirmation_for_order` und
`resolve_confirmation_items` liefen ins Leere, und das Angebot blieb
„Bestellt". Vorbild ist `delete_sales_quote`.

| Folgebeleg | woran erkannt |
|---|---|
| AB | `order_confirmations.purchase_order_id` oder `purchase_order_ids` (`bestellung_der_ab_filter`) |
| Verpackungspositionen | `packing_items.purchase_order_id` |
| Lieferschein | `delivery_notes.purchase_order_id` |
| Lieferungen im Produktionsplan | `items[].deliveries`, `delivered_quantity`, `total_delivered` |
| Wareneingang | `received_quantity`, `sent_to_logistics`, `total_received`; dazu `sample_quantity` |

- **Die AB nur über den Bestellbezug** (`purchase_order_id` oder, seit
  2026-11-26, `purchase_order_ids`), nicht über
  `find_confirmation_for_order`: dessen Rückfall findet eine AB des
  Angebots. Die hängt am Angebot, bleibt gültig und nimmt das nächste
  „Bestellt" auf. Ein Entwurf hängt nie an einer AB (angehängt wird erst bei
  „Bestellt“) und bleibt löschbar; zurück auf „Entwurf“ gesetzt, sperrt die
  AB.
- **Der Status allein genügt nicht.** `PUT` lässt „Bestellt" zurück auf
  „Entwurf" zu; die AB und alles danach bleiben dabei stehen.
- **Bedingt gelöscht** (`purchase._loeschfilter`): nur solange Status und
  Positionen stehen wie geprüft, sonst 409. Die Positionsbedingung
  (`_POSITION_MIT_WARE`) und die Meldung (`_ware_an_der_bestellung`) lesen
  dieselben Felder; `tests/test_bestellung_loeschen.py` hält beide aneinander.
- **Ein gelöschter Entwurf gibt das Angebot frei.** Die Sperren für Freigabe
  und neue Positionen fragen die Bestellungen (`vorgang.hat_bestellung`,
  §5.14), also ist das Angebot danach wieder bestellbar.
- **Eine Quelle einer Sammelbestellung** (`merged_into`) ist nicht löschbar
  (409 mit der Sammelbestellung).
- **Eine Sammelbestellung gibt beim Löschen ihre Quellen frei**
  (`_quellen_freigeben`, Antwort `freigegeben`). Jede kehrt in ihren Status
  von vor dem Zusammenführen zurück. Den merkt sich `reserviere_quellen` seit
  2026-10-12 in `status_vor_zusammenfuehrung`; ältere Quellen werden Entwurf,
  denn bestellt war keine (`NICHT_KOMBINIERBARE_BESTELLSTATUS`). Die Regel
  steht einmal, für Sammelangebot und Sammelbestellung:
  `helpers/merging.loese_sammelbeleg_auf` (§5.1c). Erst löschen,
  dann freigeben: scheitert die Freigabe, sind die Quellen nur blockiert.
  Andersherum stünde dieselbe Ware in Sammelbestellung und Quelle zugleich im
  Ablauf. Vorher blieben die Quellen für immer `merged`, ihr `merged_into`
  zeigte ins Leere, und ihr Angebot blieb über `hat_bestellung` gesperrt.
- **Tests:** Was die API nicht mehr löscht, räumt
  `tests/_testdaten.bestellungen_direkt_entfernen` über die Datenbank ab, samt
  AB, Verpackungspositionen und Lieferscheinen. `Testdaten.aufraeumen` ruft es
  für jede abgelehnte Bestellung auf. Eigene Teardowns rufen es nach dem
  API-Löschen auf (§8).

**Der Artikel folgt der Spezifikation** (seit 2026-11-12, mit dem Betreiber
abgestimmt). `PUT /purchase-orders/{id}` verknüpfte bis dahin nie neu: eine
auf der Detailseite geänderte Breite behielt die Artikelnummer der alten,
das Bestell-PDF druckte sie (die Lieferanten ordnen darüber zu), und der
Wareneingang buchte die Ware unter dem alten Artikel ins Lager (§5.5a).
Jetzt (`purchase._spezifikation_der_bestellung`, Regel wie am Angebot, §5.1b):

- **Nur Positionen, deren Spezifikation dieses Speichern geändert hat**
  (`spez_geaendert`, Fingerprint). Zugeordnet wird die gespeicherte Position
  wie in `bewahre_serverfelder` – über die `id`, ohne ID über die eindeutige
  Positionsnummer; die Funktion liefert die Zuordnung dafür über
  `zuordnung=`. Unveränderte Positionen behalten die **gespeicherte**
  `variant_id`/`variant_number`, ein veralteter Stand aus dem Browser zählt
  nicht – eine bewusste Artikelwahl gibt es an der Bestellung nicht. Eine neu
  mitgeschickte Position mit Produkt, ohne `variant_id` und keine Lagerware
  wird verknüpft.
- **409, nichts geschrieben, kein Artikel angelegt**, wenn die Spezifikation
  geändert ist und …

  | Fall | Meldung (Beispiel) |
  |---|---|
  | an der Position hängt Ware: ein Feld aus `_POSITION_MIT_WARE` an der gespeicherten Position (`_ware_an_der_position`, dieselbe Benennung wie `_ware_an_der_bestellung`) oder eine Verpackungsposition mit `purchase_order_id` + `position_number` (ein Zugriff) | „Position 2: Die Spezifikation lässt sich nicht mehr ändern – zu dieser Position ist bereits Ware erfasst (Wareneingang). Mengen, Preise und Notizen bleiben änderbar.“ |
  | Lagerware (`is_stock_item` oder `is_stock_shortfall`, gespeichert oder mitgeschickt) | „Position N: Lagerware – die Spezifikation wird am Artikel gepflegt (Stammdaten → Produkte).“ |
  | die Bestellung ist in einer Sammelbestellung aufgegangen (`merged`/`merged_into`) | „… – die Bestellung ist in der Sammelbestellung BEST-… aufgegangen.“ |

  Mengen, Preise, Klischee, Lieferzeit und Notizen bleiben an solchen
  Positionen änderbar. Sonst wird neu verknüpft, **auch im Status
  „Bestellt“**, solange keine Ware hängt.
- **Erst geprüft, dann verknüpft:** die Prüfung steht nach
  `bewahre_serverfelder`, `auto_link_articles` direkt vor dem Schreiben,
  innerhalb der AB-Sperre – ein abgelehntes `PUT` legt keinen Artikel an.
  Der Nettobetrag hängt nicht am Artikel.
- **Die AB wird nicht angefasst**, `PUT /order-confirmations` bleibt
  unverändert: sie ist das Kundendokument und folgt dem Angebot. AB und
  Bestellung können danach verschiedene Artikel tragen (die Bestellung den
  der geänderten Ausführung).
- Die Kunden-Artikelnummer spielt an der Bestellung keine Rolle.
- **Oberfläche** (`purchase-order-detail/OrderItemCard`): an einer Position
  mit Ware (`received_quantity`, `sent_to_logistics`, `delivered_quantity`,
  `deliveries`, `sample_quantity`) ist die Spezifikation im Bearbeiten-Modus
  nur lesbar, mit „Spezifikation gesperrt: zu dieser Position ist bereits
  Ware erfasst.“ (`spez-gesperrt-{index}`); Lagerware siehe §5.5c
  (`spez-lagerware-{index}`). Das Gewicht (`weight_per_1000`) steht nicht im Fingerprint und bleibt in beiden Fällen änderbar. Der Server bleibt maßgeblich (er kennt auch die
  Verpackungspositionen), seine Meldung steht im Fehler-Toast. Nach dem
  Speichern übernimmt die Seite den Stand des Servers und meldet wie das
  Angebot „Position N: Spezifikation geändert – Artikel jetzt 1234567.“
  (`shared/artikelWechsel.artikelWechselBestellung`), ab „Bestellt“ dazu
  „Bitte die Bestellung erneut an den Lieferanten senden.“
- **Altbestand prüfen:** `python -m scripts.pruefe_artikelverknuepfung`
  (liest nur, deploy/README-Server.md 8b).

Tests: `tests/test_bestellung_artikel_verknuepfung.py`,
`purchase-order-detail/OrderItemCard.test.jsx`, `shared/artikelWechsel.test.js`.

### 5.5e Woran die Auftragsbestätigung hängt

Die AB entstand ursprünglich **nur** aus der Bestellung — das Modell führte
`purchase_order_id` als Pflichtfeld und kannte gar kein Angebotsfeld. Seit es
„Angebot → Auftragsbestätigung" gibt, stimmt das nicht mehr. Merksatz:

> **Die Verknüpfung hängt an der Bestellung, der Inhalt kommt aus dem Angebot.**
>
> **Eine AB je Angebot** (seit 2026-11-26, Entscheidung des Betreibers): aus
> einem Angebot entsteht für den Kunden genau eine AB, gleich auf wie viele
> Lieferanten und Bestellungen es sich verteilt und über welchen Weg.

Drei Stellen schreiben nach `order_confirmations`:

| Weg | `purchase_order_id` | `purchase_order_ids` | `sales_quote_id` | Status |
|---|---|---|---|---|
| Bestellung mit Angebot → „Bestellt" (`purchase._abs_bei_bestellt`) | die erste Bestellung (bei einer Sammelbestellung die Quellbestellung dieses Angebots) | alle Bestellungen des Angebots | gesetzt | `confirmed` |
| Bestellung ohne Angebot → „Bestellt" (`purchase._ab_aus_bestellung`) | gesetzt | `[diese]` | leer | `confirmed` |
| Quick-Create mit `status_target: ordered` | gesetzt | – (unverändert) | nur mit Schatten-Angebot | `confirmed` |
| Angebot → AB (`sales.py::convert-to-confirmation`) | **leer**, bis „Bestellt“ | `[]` | gesetzt | `draft` |

**Anlegen oder anhängen** (`routes/helpers/ab_anlage.py`):

- **Anlegen** – `ab_aus_angebot`, die **eine** Fassung für „Angebot → AB“ und
  „Bestellt“: alle **freigegebenen** Positionen des Angebots (`approved` nicht
  `False`, Lagerware eingeschlossen) mit `effective_quantity`,
  `quote_position_number` und der Positionsnummer des Angebots; Summen samt
  Fracht nach dem Warenwert (`belegfracht(…, bestaetigt=True)`, §5.6b);
  Lieferadresse, Zahlungs- und Lieferbedingungen aus Angebot bzw.
  Kundenstamm; Notizen des Angebots, interne mit „Aus Angebot: …“; Verkäufer
  (`verkaeufer_fuer_ab`); die Nummer zieht sie, der Aufrufer prüft vorher.
  Vorher trug die AB aus „Bestellt“ nur die Positionen dieser Bestellung,
  die Notizen **der Bestellung** und keine Kundendaten; die aus „Angebot →
  AB“ auch abgewählte Positionen.
- **Anhängen** – `ab_anhaengen`: `vorhandene_ab_des_angebots` liefert
  `(ab, art)`, und „Bestellt“ behandelt jede Art ausdrücklich:
  `eigene` (die Bestellung hängt schon an ihr), `herrenlos` (die AB aus
  „Angebot → AB“, **ohne Deckungsprüfung** übernommen – sie trägt das ganze
  Angebot), `deckend` (unter allen ABs des Angebots die älteste, die die
  Angebotspositionen dieser Bestellung trägt, `ab_mit_den_positionen`) –
  angehängt; `keine_deckt` (Bestand, nur Teil-ABs anderer Bestellungen) –
  die Bestellung bekommt ihre eigene (`_ab_aus_bestellung`); keine AB –
  anlegen. Angehängt heißt: die Bestellung kommt in
  `purchase_order_ids`/`order_numbers`, eine herrenlose AB bekommt sie
  zusätzlich als `purchase_order_id` (bedingt). Danach „Bestätigt“
  (`ab_bestaetigen`).
- **Die AB nennt Positionen, deren Bestellung noch Entwurf ist** (auf dem Weg
  „Angebot → AB“ war das schon immer so): sie bestätigt dem Kunden den
  Auftrag, nicht die einzelne Bestellung.
- **Gleichzeitig:** unter `ab_anlage_sperre` je Angebot; vier gleichzeitige
  „Bestellt“ – auch verschiedener Bestellungen desselben Angebots – ergeben
  eine AB (`tests/test_eine_ab_je_angebot.py`).
- **Sammelbestellung** (§5.1c): jeder Kunde behält seine eigene AB aus seinem
  Angebot. „Bestellt“ sorgt je Angebot dahinter (`angebote_der_bestellung`)
  für dessen AB und hängt die Sammelbestellung an jede;
  `purchase_order_id` ist dort die Quellbestellung des Angebots (der
  Unique-Index lässt je Bestellung nur eine AB zu). Wareneingang und „an die
  Logistik geben“ ordnen jede Position der AB **ihrer Quelle** zu
  (`helpers.ab_zur_bestellposition`: über `source_order_number` die AB, die
  die Quellbestellung in `purchase_order_id`/`purchase_order_ids` trägt;
  ohne sie nur eine AB direkt an der Sammelbestellung, Bestand – nie die
  eines anderen Angebots). Eine **Quelle ohne Angebot** (etwa eine
  Nachbestellung fürs Lager neben einer Kundenbestellung) bekommt ihre eigene
  AB aus ihren Positionen, mit ihrem Kunden, an die Quellbestellung gebunden,
  die Sammelbestellung in den Listen (`_ab_aus_bestellung` mit
  Teilpositionen). **Mehrere Quellen desselben Angebots** (zwei
  Nachproduktionen, zusammengeführt) hängen alle an der einen AB – sonst
  fände der Wareneingang für die zweite keine. Eine Sammelbestellung **nur** aus Quellen ohne Angebot:
  eine AB an der Sammelbestellung, wie bisher. Vorher entstand **eine** AB
  über das erste Angebot mit den Positionen aller Kunden.
  **Jede Position bekommt ihren Kunden** (seit 2026-11-26, Entscheidung des
  Betreibers): siehe §5.1c „Sammelbestellung: Kunde je Position“.
- **Bestand** bleibt: Angebote, die schon zwei ABs haben (je Bestellung eine),
  werden nicht zusammengeführt – verschickte Belege ändern sich nicht. Jede
  Bestellung findet ihre alte AB zuerst; ein weiteres „Bestellt“ (etwa eine
  Nachproduktion) hängt sich an die AB, die seine Angebotspositionen trägt
  (`ab_deckt_bestellung`, bei mehreren die älteste) – keine dritte AB. Trägt
  keine sie, erhält die Bestellung wie damals ihre eigene
  (`_ab_aus_bestellung`), sonst stünden ihre Positionen ohne AB da.
  `find_confirmation_for_order` liest denselben Fall genauso
  (`ab_mit_den_positionen`), damit der Wareneingang der Nachproduktion ihre
  AB findet.
  `python -m scripts.pruefe_abs_je_angebot` (liest nur) nennt Angebote mit
  mehreren ABs samt Rechnungen mit Fracht.

- **Mindestens einer der beiden Bezüge ist gesetzt, nie zwingend beide.** Im
  Modell sind deshalb `purchase_order_id`/`order_number` **optional**, und
  `sales_quote_id`/`quote_number` sind überhaupt erst Felder. Vorher schrieb der
  Angebots-Weg `None` in zwei Pflichtfelder — das fiel nur nicht auf, weil
  `OrderConfirmation` nirgends als `response_model` hängt und ABs als rohe Dicts
  durchlaufen.
- **Wer eine AB zu einer Bestellung sucht, nimmt
  `helpers.find_confirmation_for_order(db, order)`** — nie `purchase_order_id`
  allein: erst `purchase_order_id`, dann `purchase_order_ids` (bei einer
  Sammelbestellung die AB des Angebots im Kopf), dann die herrenlose AB des
  Angebots, dann – nur wenn es genau eine gibt – die eine AB des Angebots
  (Bestand: die zweite Bestellung von „Angebot → AB, dann Bestellt“ fand ihre
  AB bis 2026-11-26 nie; ihre Verpackungspositionen trugen keine AB, die
  Rechnung aus ihrem Lieferschein kam ohne Preis). Für **eine Position**
  `helpers.ab_zur_bestellposition` (Sammelbestellung), für „alle ABs dieser
  Bestellung“ `helpers.bestellung_der_ab_filter`. Ein Sucher in
  `tests/test_eine_ab_je_angebot.py` meldet direkte Filter auf
  `purchase_order_id` außerhalb der Helfer (Ausnahme: `_ab_aus_bestellung`).
- **Der Inhalt kommt in jedem Fall aus dem Angebot** (`ab_aus_angebot`). Nur
  ohne Angebot(sdokument) baut `_ab_aus_bestellung` die AB wie bisher aus
  der Bestellung: `purchase.resolve_confirmation_items` löst Positionen, wo
  möglich, über `sales_quote_id` + `quote_position_number` ins Angebot auf.

**Doppelschutz** (seit 2026-08-19 hart, vorher nur eine Rückfrage im UI):

- `convert-to-confirmation` **lehnt ab (400)**, wenn es zum Angebot schon eine AB
  gibt, und nennt deren Nummer. Dieser Weg legt die AB über das *ganze* Angebot
  an; eine zweite bestätigte dem Kunden denselben Auftrag erneut und ließe
  `pick-stock` die Lagerware ein zweites Mal entnehmen.
- Die Gegenrichtung legt deshalb auch keine zweite an: „Bestellt" **hängt**
  die Bestellung an die AB des Angebots (`ab_anhaengen`, siehe oben). Die
  Positionen bleiben unberührt. `adopt_orphan_confirmation` und
  `order_positions_already_confirmed` (bis 2026-11-26 der Schutz für den
  zweiten Lieferanten) nutzt keine Route mehr; das zweite liest noch
  `scripts/repair_versandstatus.py`.
- **Gleichzeitig hält der Schutz auch** (seit 2026-09-24, AUDIT.md #87).
  Beide Wege prüfen und legen unter `helpers.ab_anlage_sperre(db, quote_id)`
  an: eine kurze Sperre am Angebot (`ab_anlage_sperre` mit Token, 30 s
  Verfall), auf die ein zweiter Aufruf bis zu 5 s wartet, bevor er mit 409
  aufgibt. „Bestellt" nimmt sie **vor** dem Statuswechsel. Dazu ein partieller
  Unique-Index `confirmation_purchase_order` (je Bestellung eine AB, herrenlose
  ausgenommen) als Netz, vor allem für Bestellungen ohne Angebot. Vorher
  ergaben vier gleichzeitige „Bestellt" vier ABs mit eigener Nummer.

**Gelöscht wird nur eine AB ohne Folgebelege** (seit 2026-11-12).
`DELETE /order-confirmations/{id}` verlangt einen **Admin** (403 sonst, wie
die Bestellung) und lehnt mit **409** ab, solange etwas an der AB hängt; die
Meldung nennt es (`sales._folgebelege_der_ab`, Nummern je Art höchstens drei,
dann „und N weitere“). Vorher löschte der Endpunkt ohne jede Prüfung mit dem
Recht „Verkauf löschen“: Verpackungspositionen, Lieferscheine und Rechnungen
zeigten ins Leere, die Entnahmen aus dem Lager waren weg (dieselbe Ware ließ
sich nach einer neuen AB erneut entnehmen), und eine bestellte Bestellung
hatte keine AB mehr.

| sperrt | woran erkannt |
|---|---|
| bestellte Bestellung | **eine** ihrer Bestellungen (`purchase_order_id` und `purchase_order_ids`, seit 2026-11-26) mit Status in `vorgang.BESTELLT`, eine Quelle über den Status ihrer Sammelbestellung (wie `angebot_ist_bestellt`); Entwurf, storniert oder gelöscht sperrt nicht |
| Verpackungspositionen | `packing_items.order_confirmation_id` (Wareneingang, `pick-stock`) |
| Lieferschein | `delivery_notes.order_confirmation_id` oder seine `packing_item_ids` (der aus der Fracht trägt keine AB) |
| Rechnung | `invoices.order_confirmation_id`; eine Gutschrift hängt an ihrer Rechnung |
| Fracht | `registered_freight.order_confirmation_id`, nur Altbestand |
| Entnahme aus dem Lager | eine Position mit `picked_quantity` > 0 oder `stock_picks` |

- **Unkritisch** bleiben: das Versandprotokoll (`sent_emails`, Historie), die
  Ordnerzuordnung (steht an der AB), Laufzettel und AB-Anlage-Sperre (hängen
  am Angebot), der Vorgangsstand (berechnet beim Lesen).
- **Bedingt gelöscht** (`sales._ab_loeschfilter`): nur solange
  `purchase_order_id` und `purchase_order_ids` stehen wie gelesen und keine Position eine Entnahme trägt
  (`_AB_POSITION_MIT_ENTNAHME`); Prüfen und Löschen laufen unter der
  `ab_anlage_sperre` des Angebots, damit „Bestellt“ die AB nicht in derselben
  Zeit übernimmt.
- **Am Angebot ändert sich nichts:** `convert-to-confirmation` setzt dort
  weder Status noch Verweis; danach lässt der Doppelschutz wieder eine AB zu.
  Die Umwandlung eines Interessenten zum Kunden (K-Nummer) bleibt bestehen.
- Oberfläche: der Löschknopf der AB-Detailseite steht nur für Admins da, die
  409-Meldung steht im Fehler-Toast. Tests: `tests/test_ab_loeschen.py`,
  `sales/OrderConfirmationDetailPage.test.jsx`.

### 5.5f Versanddatum und Liefertermin der Bestellung

Seit 2026-10-13. `convert-to-purchase-order` (Angebot) und
`POST /purchase-inquiries/{id}/convert-to-order` (Einkaufsanfrage aufs eigene
Lager) setzen `shipping_date` und `delivery_date` der Bestellung aus der
Lieferzeit der Positionen; vorher blieben beide leer, und die Liefer-KW kam
beim Angebot allein aus der Wunsch-KW des Laufzettels. Die Regel steht einmal,
in `backend/utils/liefertermine.py` (reine Funktionen, ohne DB); die
Kopffelder beider Wege baut `kopffelder_der_termine`:

- **Gesamt-Lieferzeit einer Position** = `delivery_time_max +
  supplier_delivery_time_max` in Wochen; fehlt ein `*_max`, gilt das `*_min`
  daneben, fehlt ein Teil ganz, zählt der andere allein. 0 und leer sind
  „keine Angabe“ (wie `QuoteItemCard.getCombinedDelivery`), eine angebrochene
  Woche zählt voll. Gelesen wird an der **Bestellposition**: dort liegen schon
  die Werte der freigegebenen Variante (`selected_quantity`, §5.4), sonst die
  der Angebotsposition.
- **Aus der Einkaufsanfrage** (`convert-to-order`): die Einkaufsposition
  trägt nur ihre eigene `delivery_time_*`. Die Lieferzeit des Lieferanten
  kommt aus dem Stamm (`suppliers.delivery_time_*`, einmal je
  Lieferantengruppe geladen wie in `convert-to-quote`) und steht danach als
  `supplier_delivery_time_*` an jeder Bestellposition, damit „Bestellt“ damit
  rechnen kann. Hat die Position `variants`, gilt die Lieferzeit der
  angebotenen Zeile, die nach `utils/preiszeilen.zeile_passt` zur Position
  passt – Material, Stärke, Verbund und (bei `key_version` 2) Optik und Druck
  der Position, ihr Lieferant, die bestellte Menge
  (`lieferzeit_der_variante`); ohne passende Variante die der Position. Die
  Varianten selbst gehen nicht in die Bestellung. Eine Wunsch-KW gibt es
  hier nicht: ohne Lieferzeit bleiben Termine und KW leer.
- **Je Bestellung die längste** Lieferzeit ihrer Positionen; bei mehreren
  Lieferanten also je Teilbestellung eine eigene.
- **Startmontag** nach deutscher Zeit (`zoneinfo` Europe/Berlin; ohne
  Zeitzonendatenbank, etwa nativ unter Windows ohne `tzdata`, rechnet
  `_nach_eu_regel` dieselbe Zeit): Montag oder Dienstag **vor** 12:00 →
  Montag der laufenden Woche, Dienstag ab 12:00 bis Sonntag → Montag der
  nächsten.
- **Versanddatum** = Startmontag + N Wochen (immer ein Montag).
  **Liefertermin** = Freitag der Woche nach dem Versanddatum (beim Montag
  + 11 Tage). **Liefer-KW** = ISO-Woche des Versanddatums (`kw_aus_datum`,
  auch im `PUT`). Die Wunsch-KW des Laufzettels gilt nur noch ohne Lieferzeit.
- Gespeichert als `datetime` um 00:00 UTC, wie ein Datum aus dem Formular.

| Bestellt (deutsche Zeit) | Lieferzeit | Versand | KW | Liefertermin |
|---|---|---|---|---|
| Di 13.10.2026 10:00 | 6 Wo. | Mo 23.11.2026 | 48 | Fr 04.12.2026 |
| Di 13.10.2026 14:00 | 6 Wo. | Mo 30.11.2026 | 49 | Fr 11.12.2026 |
| Fr 16.10.2026 | 6 Wo. | Mo 30.11.2026 | 49 | Fr 11.12.2026 |
| Mo 19.10.2026 16:00 | 6 Wo. | Mo 30.11.2026 | 49 | Fr 11.12.2026 |
| Di 15.12.2026 10:00 | 2 Wo. | Mo 28.12.2026 | 53/2026 | Fr 08.01.2027 |

**Kennzeichen** `shipping_date_auto`/`delivery_date_auto` am Bestellkopf (im
Modell `PurchaseOrder`, **nicht** in `PurchaseOrderUpdate` — nur der Server
setzt sie; fehlt das Feld, gilt der Termin als von Hand).

- **Beim Anlegen** beide `True`, auch **ohne** Lieferzeit: von Hand ist dann
  nichts gesetzt, und trägt eine Position bis „Bestellt" doch eine (etwa nach
  einem Lieferantenwechsel), rechnet „Bestellt" die Termine aus.
- **`PUT` von Hand** (`termine_aus_formular`): weicht das Versanddatum vom
  gespeicherten ab → `shipping_date_auto = False`, die KW folgt, ein noch
  automatischer Liefertermin folgt (Freitag der Folgewoche). Weicht der
  Liefertermin ab → `delivery_date_auto = False` — außer er ist genau der
  Wert, den die Automatik zum neuen Versanddatum ergäbe (den schlägt die
  Detailseite vor). Unverändert mitgeschickt ändert nichts; die Detailseite
  schickt beim Speichern immer beide.
- **„Bestellt"** (`termine_bei_bestellt`): nur beim Wechsel aus `draft`/
  `pending` auf `ordered` (`TERMINE_NEU_BEI_BESTELLT_AUS`). Ein Speichern
  einer schon bestellten Bestellung schickt `ordered` unverändert mit und
  verschiebt nichts. Neu gerechnet wird nur, was noch `_auto` ist: das
  Versanddatum aus jetzt + Lieferzeit (ohne Lieferzeit bleibt es stehen),
  danach ein automatischer Liefertermin aus dem gültigen Versanddatum.
- **Nicht betroffen:** `quick-create` (Schnellanlage, Nachbestellen) – dort
  fragt der Dialog die Liefer-KW selbst ab.

**Gespiegelt** ist nur der Liefertermin: `frontend/src/utils/liefertermine.js`
schlägt ihn in `purchase-order-detail/DeliveryDetailsCard` beim Ändern des
Versanddatums vor, solange `delivery_date_auto` gilt und der Nutzer ihn in
dieser Bearbeitung nicht selbst angefasst hat. Darunter steht grau
„automatisch aus der Lieferzeit berechnet“ bzw. „von Hand gesetzt“.
`tests/test_liefertermine.py` vergleicht beide Seiten über Node;
`tests/test_bestellung_liefertermine.py` geht den Weg durch die API.

**Die KW-Verschiebung zieht das Versanddatum mit**
(`termine_bei_kw_verschiebung`): `PUT /warehouse/incoming/shift-item` und
`PUT /production-plan/{id}` setzen das Versanddatum auf den Montag der neuen
ISO-Woche, `shipping_date_auto = False` (eine Entscheidung von Hand), die KW wie
bisher, und ein automatischer Liefertermin folgt; einer von Hand bleibt. Grund:
Produktionsplan und Zulauf lesen zuerst `shipping_date`
(`utils/kalenderwoche.liefer_kw`), eine Verschiebung nur der KW sähe man dort
nicht. Eine KW, die es im Jahr nicht gibt (KW 53/2027), ist ein 422. Der
Produktionsplan schickt beim Speichern das ganze Formular; nur eine KW, die von
der angezeigten der Zeile abweicht (`_kw_der_zeile`: Suffix der Lieferzeile,
sonst `liefer_kw` mit Rückfall auf die laufende Woche), ist eine Verschiebung.
Fehlt das Jahr, gilt das bisherige.

### 5.5g Bestell-PDF

Seit 2026-10-21. `GET /api/purchase-orders/{id}/pdf` und der Anhang von
`POST /purchase-orders/{id}/send-email` entstehen über **einen** Helfer,
`routes/purchase.bestell_pdf_html(db, order)`; Vorlage
`services/templates/purchase_order.py`, gebaut von
`PDFService.generate_purchase_order_html(order, lieferant, language,
laufzettel_hinweise, kontext)`. Inhaltlich vollständig gegenüber dem alten
Bestellmuster der Betreiberin, im Aufbau wie Lieferschein, Gutschrift und
Storno, der Kopf seit 2026-10-25 wie das Angebot (§5.5i). Vorher: eigenes
Layout mit farbigem Tabellenkopf, ohne Kundennummer, Projekt, RPT und
Positionsnotiz, immer 19 %.

**Aufbau:**

- Logo rechts oben (Running Element, auf jeder Seite), unterstrichene
  Absenderzeile (Firmenname in der Markenfarbe, „Straße • PLZ Ort“), die
  Anschrift des Lieferanten: Name, Straße, PLZ Ort, Land und
  „Ansprechpartner: Vorname Nachname“. Ansprechpartner ist der Kontakt mit
  `is_primary`, sonst der mit der Adresse aus `email_orders`, sonst der
  einzige; bei mehreren ohne solche Angabe keiner (`PDFService._ansprechpartner`).
- Rechts neben der Anschrift der **Kopfblock wie im Angebot** (seit
  2026-10-25, Entscheidung des Betreibers; Baustein und Helfer in §5.5i,
  „Kopfblock“): Anschrift 58 %, Block 42 % mit senkrechter Linie.

  | Zeile (de / en / tr) | Quelle |
  |---|---|
  | Bestell-Nr. / Order No. / Sipariş No | `order_number`, Markenfarbe, fett |
  | Bestelldatum / Order date / Sipariş tarihi | `order_date`, sonst `created_at` (TT.MM.JJJJ) |
  | Tel. / Phone / Tel. | Firmentelefon (Zentrale) |
  | E-Mail / Email / E-posta | Adresse der Firma |

  **Seit 2026-12-09 ohne Bearbeiter und ohne Fax** (§7 „Kopfblock ohne Fax“):
  bis dahin standen dort Name, Durchwahl und Adresse des Anlegers.

  Beschriftungen in `purchase_order.LANG[…]["kopf"]`. Ein pseudonymisierter
  Anleger, „system“ oder kein Treffer: Bearbeiter leer, Telefon und E-Mail
  der Firma.
- „BESTELLUNG“ („PURCHASE ORDER“, „SİPARİŞ“) und drei Kästen (`kaesten.py`).
  Bestell-Nr. und Datum stehen seit 2026-10-25 nur noch im Kopfblock, nicht
  doppelt:

  | Kasten | Zeilen | Quelle |
  |---|---|---|
  | 1 | Unsere Kundennummer, Projekt-Nr. | `supplier.customer_number_at_supplier`; `project_number` |
  | 2 | Liefertermin, Versanddatum | `delivery_date`, `shipping_date` |
  | 3 | Lieferart, Zahlungsfrist | `delivery_method`, `payment_terms` |

  Leer bleibt leer, die Zeile bleibt stehen. Ausnahme wie bisher und wie die
  Detailseite (`DeliveryDetailsCard`): Liefertermin „Nach Vereinbarung“,
  Lieferart „Standard“, Zahlungsfrist „30 Tage netto“, jeweils übersetzt;
  eine Zahl als Zahlungsfrist wird „N Tage netto“.
- Tabelle Pos. / Menge / Artikelbezeichnung / Preis/1.000 / Gesamtpreis im
  `thead` (wiederholt sich je Seite). Menge in Stück wie auf allen Belegen
  (nicht in Tausend wie im Muster), Preis `purchase_price_per_1000`, Gesamt
  `total_price`. Die Bezeichnung: Produktname (übersetzt, fett), darunter die Zeile
  „Art.-Nr. …“ („Item No.“, „Ürün No“) mit der `variant_number` (seit
  2026-10-22 statt einer eigenen Spalte, §7), Spezifikation
  (`_build_item_specs` in der Lieferantensprache, ohne Alternativen), die
  RPT-Zeilen, die Positionsnotiz. Klischee als eigene Zeile (Menge = Faktor,
  Preis je Platte), ohne Artikelnummer.
- Nettobetrag, MwSt., Gesamtbetrag mit Doppellinie. Darunter „Bemerkungen“:
  die Laufzettel-Hinweise vor `order.notes` (§5.13).
- **Fußzeile wie die Rechnung** (seit 2026-10-26, Entscheidung des
  Betreibers): `invoice.fusszeile`, dreispaltig (Firma, Anschrift, Tel., Fax,
  Web, Email | Bank, IBAN, BIC/Swift | Geschäftsführer, Handelsregister,
  USt-ID-Nr), als Running Element (`position: running(fuss)`,
  `@bottom-left`) auf jeder Seite, Seitenränder 36 mm oben und unten wie die
  Rechnung. Die Beschriftungen in der Sprache des Lieferanten über
  `fusszeile(…, sprache=…)` (`invoice.FUSS_TEXTE`: en „Phone, Fax, Web,
  Email, Managing Director, Commercial register, VAT ID“, tr „Tel., Faks,
  Web, E-posta, Genel Müdür, Ticaret sicili, KDV No“). Vorher drei
  zentrierte Zeilen aus `purchase_order.fusszeile`; die Funktion und ihre
  Schlüssel in `LANG` sind weg.
- **Nicht** darauf: Kunden-Artikelnummer, Endkunde, interne Notizen,
  Herkunft einer Kopie.

**Immer in der Sprache des Lieferanten** (`sprache_des_lieferanten`,
de/en/tr), beim Knopf und im Mailanhang. Die Sprachwahl des Versand-Dialogs
gilt nur für den Mailtext. Bis 2026-10-21 war das PDF beim Knopf deutsch und
im Mailanhang in der Mailsprache. Beschriftungen in `purchase_order.LANG`,
Beträge über `betrag(wert, sprache)`, Produktnamen aus
`articles.translations` (der Helfer lädt sie für en/tr), Optionen aus den
Produkteinstellungen, Daten als TT.MM.JJJJ. Die Bezeichnungen der weiteren
Maße (`pdf_service.EXTRA_DIM_FIELDS`: Bodenfalte, Header, Seitentasche …)
stehen seit 2026-10-22 je Sprache dort (en „Bottom gusset“, tr „Taban
körüğü“); `_build_extra_dims(item, sprache)` nimmt die Belegsprache, auf AB,
Bestellung und Angebot. `tests/test_masse_uebersetzt.py`.

**MwSt.:** 19 %; 0 % mit der Zeile „steuerfrei“ („VAT exempt“, „KDV'den
muaf“), wenn der **Lieferant** `is_vat_free` trägt (Entscheidung des
Betreibers; vorher galten immer 19 %). Gerechnet über
`utils/pricing.bestellsummen(items, faktoren, steuerfrei)`: netto = Σ
`total_price` + Klischee mit Faktor (`bestellsumme`) – dieselbe Rechnung, mit
der alle Erzeuger `total_amount` schreiben. **Nicht** `recalculate_totals`:
das rechnet mit dem VK.

> **`total_amount` der Bestellung ist der Nettobetrag, und die Oberfläche
> nennt ihn so** (seit 2026-10-21; vorher „Gesamtbetrag“, auf dem PDF ist das
> aber Netto plus MwSt). Liste (`PurchaseOrdersPage`, Spalte „Nettobetrag“,
> auch die Summen der Gruppen) und Detailseite (`OrderDetailsCard`).
> **MwSt und Brutto berechnet der Server beim Lesen**, gespeichert wird
> nichts: `GET /purchase-orders/{id}` und die Antwort von `PUT` tragen
> zusätzlich `net_total`, `tax_rate`, `tax_total`, `gross_total`,
> `tax_exempt` aus `bestellsummen` (`purchase.mit_bestellsummen`, dieselbe
> Rechnung wie das PDF). Beide Endpunkte hängen an keinem `response_model`,
> die Felder stehen deshalb nicht im Modell. Die Detailseite zeigt
> Nettobetrag, „MwSt. (19 %)“ bzw. „MwSt. (0 %) – steuerfrei“ und
> Gesamtbetrag; beim Bearbeiten nur den laufenden Nettobetrag (MwSt und
> Brutto stünden auf dem alten Stand). Die Liste bleibt beim Nettobetrag.

**Eine Quelle für `total_amount`** (seit 2026-10-21): jeder Erzeuger ruft
`utils/pricing.bestellsumme` – Angebot → Bestellung (auch je Lieferant),
Einkaufsanfrage → Bestellung, Schnellanlage, Sammelbestellung,
Nachproduktion (§5.5), `PUT` mit Positionen oder Lieferantenwechsel, der
Rückfall der Liste für Altbestand ohne Betrag und die AB aus einer Bestellung
ohne Angebot. Vorher rechneten sie dieselbe Formel je für sich (mit und ohne
Rundung), die Nachproduktion eine eigene. `tests/test_bestellsumme_eine_quelle.py`
verlangt den Aufruf in jedem Erzeuger, meldet jede eigene
`sum(…total_price…)`-Formel dort (ausgenommen die Summe des
Schatten-Angebots der Schnellanlage, `q_subtotal`: VK) und jeden neuen
`purchase_orders.insert_one` ohne Eintrag. Ein `PUT` nur mit `total_amount`
(ohne Positionen) übernimmt weiter den Wert des Clients.
`python -m scripts.repair_bestellsummen` (Probelauf, `--apply`, idempotent)
rechnet `total_amount` aller Bestellungen nach und schreibt nur bei einer
Abweichung ab einem Cent; bei Nachproduktionen (`source`, sonst
`parent_order_number` auf eine **bestehende** Bestellung und eigene Nummer
`<parent>-…`; Teilbestellungen je Lieferant zählen nicht, ihre Basisnummer
ist keine Bestellung) zuerst `total_price` aus EK × Menge, nur mit EK – ohne
wird die Position gemeldet. Ein Klischee an einer alten Nachproduktion bleibt
stehen (und zählt in ihrer Summe) und wird nur gemeldet. Geschrieben wird je
Feld und nur, solange der Wert steht wie gelesen. Ablauf in
`deploy/README-Server.md`, Abschnitt 8b.

**Das Klischee der Bestellposition ist seit 2026-11-11 der Einkauf** (§5.4,
`klischee_fuer_bestellung`), `bestellsumme` rechnet also mit dem Betrag des
Lieferanten. Altbestand: `python -m scripts.repair_klischee_bestellungen`
(Probelauf, `--apply`, `--nur <Nummer>`, idempotent) betrachtet Bestellungen
in `draft`/`pending` aus einem Angebot ohne `merged_into`. Einkauf ist
`cliche_costs_original` der Position, sonst der eindeutig passenden
Angebotsposition; weicht `cliche_costs` ab, wird er gesetzt und
`total_amount` neu gerechnet. Ohne bekannten Einkauf bleibt der Betrag und
die Position bekommt `cliche_ek_pruefen`. Abgeschickte Bestellungen werden nur
gelistet. Geschrieben wird je Feld und nur, solange der Betrag steht wie
gelesen.

**RPT je Position:** „RPT: {Bestell-Nr.} – {Datum} – {Menge} – {Preis}/1000“.
Teile, Reihenfolge und Datum stehen einmal in `utils/rpt.rpt_teile`, gemeinsam
mit der Einkaufsanfrage-Mail (`email_service._rpt_zeile_mail`); den Preis
schreibt das PDF in der Belegsprache, die Mail wie bisher „30.00 €/1000“.
Gedruckt werden die Angaben des bestellten Lieferanten und die ohne
`supplier_id` (`utils/rpt.rpt_fuer_lieferant`), nie die eines anderen.
Die Mail der Einkaufsanfrage baut die Zeile ebenso nur aus RPT-Angaben,
nie aus `date`/`quantity`/`sales_price_per_1000` der Position (§5.9c).
**Der RPT-Preis ist immer ein Einkaufspreis, nie ein VK** (seit 2026-11-25).
Der Bestellimport der Verkaufsanfrage nimmt nur `purchase_price_per_1000` der
alten Bestellposition (`InquiryFormHelpers.rptPreisAusBestellung`); fehlt er,
bleibt der Preis leer (gespeichert 0, die Zeile nennt dann nur Nummer, Datum
und Menge). Vorher fiel er auf `price_per_1000` zurück – an jeder Bestellung
der VK. Altbestand mit Kundenbetrag an der Bestellposition findet
`python -m scripts.pruefe_bestellbetraege` (liest nur).
„RPT“ bleibt in allen Sprachen.

**Der RPT-Preis wird auch nie zum Kundenpreis** (seit 2026-11-25). Die
Verkaufsanfrage hat kein VK-Feld. Bis dahin spiegelte ihr Formular den Preis
der ersten RPT-Angabe in `price_per_1000` der Position (`updateRptInfo`,
Speichern; der Bestellimport setzte EK oder VK der alten Bestellung). Daraus
wurde der VK des Angebots (`convert-to-quote`, der Vorab-Dialog belegte sein
Pflichtfeld damit vor) und der `sales_price_per_1000` der Einkaufsanfrage
(`convert-to-purchase`). Von dort ging er über „Einkaufsanfrage → Angebot“
an die Angebotsposition und, weil `invoice_position_price` dieses Feld vor
`price_per_1000` liest, auf die Rechnung (API-Nachweis:
`test_ek_nicht_als_vk.py::test_kette_…`).
- **Regel** `utils/rpt.ohne_ek_preis` (gespiegelt in
  `frontend/src/utils/rptPreis.js`): ein Preis, der auf den Cent dem einer
  RPT-Angabe der Position gleicht, ist kein VK (0). Altformat ohne
  `rpt_infos`, aber mit `order_number` an der Position: dort *ist*
  `price_per_1000` der RPT-Preis. Angewandt in `convert-to-quote` (ohne
  ausdrücklichen Preis), `convert-to-purchase` und „Einkaufsanfrage →
  Angebot“ (gegen die Angaben der Einkaufs- **und** der Verkaufsposition),
  im Browser in `bearbeitungsPositionen` (VK der Einkaufsanfrage) und beim
  Laden einer Verkaufsanfrage zum Bearbeiten.
- **Eng, damit nichts verloren geht:** Ein Preis, der von jedem RPT-Preis
  abweicht, bleibt VK – vor allem der, den der Vorab-Dialog an der Anfrage
  ablegt. Fällt ein echter VK zufällig auf den Cent auf einen RPT-Preis, gilt
  er nur noch, wo er ausdrücklich mitkommt (Rumpf von `convert-to-quote`).
- **Das Formular** schreibt den RPT-Preis nicht mehr in die Position; der
  Bestellimport setzt keinen Positionspreis. Das Preisfeld heißt „Letzter
  Einkaufspreis/1000 (€)“ mit dem Hinweis „Geht an den Lieferanten, nicht ins
  Angebot.“ (Formular, Detailseite, Einkaufsanfrage).
- „Einkaufsanfrage → Bestellung“ (`convert-to-order`) ist unverändert: der Weg
  gilt nur fürs eigene Lager, ein Kundenpreis entsteht dort nicht.
- Altbestand: `python -m scripts.pruefe_ek_als_vk` (liest nur) listet Angebote,
  deren VK einem RPT-Preis gleicht, mit AB, Rechnung und Versand. Tests:
  `test_ek_nicht_als_vk.py` (samt Spiegel über Node),
  `test_pruefe_ek_als_vk.py`, Vitest `salesinquiry/ekNichtAlsVk.test.jsx`.

- **Weg:** `rpt_infos: List[RptInfo]` an `QuoteItem` (und an
  `SalesQuoteItemCreate`, damit Duplizieren und die Kopie für eine neue
  Bestellung sie mitnehmen). `build_quote_item` übernimmt sie aus der
  Verkaufsanfrage (`convert-to-quote`). Einkaufsanfrage → Angebot nimmt die
  der Einkaufsposition, sonst die der Verkaufsanfrage.
  `convert-to-purchase-order` kopiert die Angebotsposition ganz,
  `convert-to-order` (Lager) die Einkaufsposition.
- **Die Einkaufsanfrage trägt ihre eigene Kopie** (seit 2026-11-26):
  `rpt_infos: List[RptInfo]` an `PurchaseInquiryItem`; `convert-to-purchase`
  kopiert die Angaben der Verkaufsanfrage, Anlegen, Lesen und Bearbeiten
  behalten sie (`PRESERVED_ITEM_SPEC_FIELDS`: ein Speichern ohne sie löscht
  sie nicht). Den „Letzten Einkaufspreis/1000“ ändert man auf der
  Detailseite der Einkaufsanfrage; er steht in `price_per_1000` der Angabe
  dieser Kopie (leer = Angabe ohne Preis).
  - **Vorrang:** die eigene Kopie, ohne sie (Altbestand) die Verkaufsanfrage –
    in Mail samt Vorschau und Positionsauswahl, Einkaufsanfrage → Angebot,
    `convert-to-order` und `_rpt_aus_der_anfrage` (Einkaufsanfrage vor
    Verkaufsanfrage); im Browser `bearbeitungsPositionen` und der
    Versand-Dialog (gleiche Reihenfolge, sonst träfe die Auswahl je Index
    eine andere Angabe). **Nichts läuft nach**: eine spätere Änderung an der
    Verkaufsanfrage erreicht eine Einkaufsanfrage mit eigener Kopie nicht, und
    nichts geht zurück (`SYNC_PURCHASE_TO_SALES_FIELDS` kennt `rpt_infos`
    nicht). So wird ein an der Einkaufsanfrage geänderter Preis nie still
    überschrieben.
  - Vorher kannte `PurchaseInquiryItem` die Angaben nicht: Anlegen verwarf
    sie, `GET` blendete sie aus, die Detailseite schrieb einen geänderten
    Preis in die parallele Liste `rpt_purchase_prices`, die niemand las, und
    die Mail ersetzte die Angaben immer durch die der Verkaufsanfrage.
    **Altbestand:** ein Wert in `rpt_purchase_prices` wird beim Lesen in die
    Angabe mit demselben Index übernommen (`utils/rpt.rpt_der_einkaufsposition`,
    Modell-Validator); `None` hieß „nicht geändert“.
  - `ohne_ek_preis` kennt die Preise der Kopie **und** der
    Verkaufsposition – nach einer Änderung weichen sie ab, beide sind
    Einkaufspreise.
  - Aus der Kundenauskunft gehen `rpt_infos` nicht mehr mit
    (`INTERN_IM_KUNDENEXPORT`, wie vorher `rpt_purchase_prices`).
  - Tests: `test_ea_letzter_einkaufspreis.py`, Vitest
    `purchase/inquiry/letzterEinkaufspreis.test.jsx`.
- **Altbestand** (Bestellposition ohne `rpt_infos`):
  `purchase._rpt_aus_der_anfrage` holt sie beim Rendern aus der
  Verkaufsanfrage – über das Angebot (`inquiry_id`, sonst
  `sales_inquiry_id`), sonst über die Einkaufsanfrage (`sales_inquiry_id`).
  Die Anfrageposition über `quote_position_number` (älter
  `position_number`), passend zum Produkt, sonst die einzige Position
  desselben Produkts (`_anfrageposition`). Geraten wird nicht; Positionen
  einer Sammelbestellung (`source_order_number`) bleiben ohne.
- Nicht auf AB, Rechnung, Lieferschein und Angebot. Aus der
  Lieferantenauskunft entfernt (`INTERN_IM_LIEFERANTENEXPORT`, §5.12): die
  Angaben nennen auch frühere Bestellungen bei anderen Lieferanten.

**Positionsnotiz** („Notiz für den Lieferanten“, `notes` an `QuoteItem`):
höchstens 2000 Zeichen, außen bereinigt, leer → `None`
(`models/sales.positionsnotiz`). Geprüft in `InquiryItem` und
`SalesQuoteItemCreate`, beim `PUT` von Angebot und Bestellung über
`helpers.positionsnotizen_pruefen` (422 mit `loc`; eine unverändert
mitgeschickte längere Notiz wird nicht beanstandet). Das Lesemodell prüft
nicht.

- **Weg:** `InquiryItem.notes` (neu; die Anfrage-Oberfläche hat kein Feld)
  → `build_quote_item` → Bestellung. Verkaufsanfrage → Einkaufsanfrage
  übernimmt sie (vorher fest `None`), Einkaufsanfrage → Angebot ebenso (die
  Einkaufsposition hatte `notes` schon; die alte Kopie in `description`
  bleibt).
- **Bearbeitbar** auf der Bestell-Detailseite (`OrderItemCard`,
  Bearbeiten-Modus) und auf der Angebots-Detailseite (`QuoteItemCard` mit
  `lieferantenNotiz`; nicht auf der AB-Seite, die dieselbe Karte nutzt –
  dort ginge eine Änderung in keine Bestellung mehr). Beim Duplizieren geht
  sie mit (`useQuoteForm`). `PUT /purchase-orders/{id}` nimmt sie aus dem
  Rumpf: das Feld steht im Modell, `bewahre_serverfelder` bewahrt nur
  Unbekanntes.
- Auf dem PDF unter Spezifikation und RPT, escaped, Umbrüche als `<br>`.

**Unsere Kundennummer beim Lieferanten** (`customer_number_at_supplier` an
`Supplier`/`SupplierCreate`): freier Text, höchstens 40 Zeichen, außen
bereinigt, leer → `None`, eine Zahl gilt als Text, sonst 422
(`models/supplier.kundennummer_beim_lieferanten`, Validator nur an
`SupplierCreate`). Pflege in Stammdaten → Lieferanten → Grundinformationen.
Die Auskunft gibt den ganzen Stammsatz heraus (§5.12); beim Pseudonymisieren
bleibt sie stehen – es ist unsere Nummer bei ihm (`loeschen.lieferant_pseudonym`).
`PUT /suppliers/{id}` setzt das ganze Objekt; wer die API direkt ruft,
schickt das Feld mit.

Tests: `tests/test_kopfblock.py` (Kopfblock, siehe §5.5i),
`tests/test_bestellung_pdf.py` (Beschriftungen je Sprache, Kästen,
leere Zeilen, Vorgaben, Anschrift und Ansprechpartner, Reihenfolge in der
Position, RPT-Filter, Altbestand über den Kontext, Klischee, Summen und
steuerfrei, Bemerkungen, Mehrseitigkeit, Fußzeile der Rechnung je Sprache
samt Running Element und PDF-Text auf jeder Seite, Escaping; RPT-Helfer und
die unveränderte Mailzeile; Modelle und Prüfungen; `build_quote_item`,
`_anfrageposition`, `_rpt_aus_der_anfrage`; Sucher für Knopf und Mailanhang,
AB/Rechnung/Angebot ohne RPT und Notiz, Auskunft; API: Lieferantenfeld,
Verkaufsanfrage → Angebot → Bestellung mit RPT und Notiz, PDF auf Türkisch
mit 0 %, Notiz per `PUT`, Altbestand, Einkaufsanfrage → Angebot),
`test_betrag_eine_quelle`, `test_pdf_escaping::test_bestellung`,
`SupplierDetailPage.test.jsx`, `purchase-order-detail/OrderItemCard.test.jsx`,
`purchase-order-detail/OrderDetailsCard.test.jsx`, `PurchaseOrdersPage.test.jsx`,
`sales/quote/QuoteItemCard.test.jsx`.

### 5.5h AB-PDF

Seit 2026-10-21 folgt `GET /api/order-confirmations/{id}/pdf` dem Muster der
Betreiberin („AB 269226 KD 7186“) und sieht aus wie Lieferschein (§5.15),
Gutschrift (§5.6d) und Storno (§5.6e). Vorher war die AB eine Kopie des
Angebotslayouts (Kopfband in der Markenfarbe, Angebots-Nr., Staffelmengen,
nur deutsch). Vorlage `services/templates/order_confirmation.py`, gebaut von
`PDFService.generate_order_confirmation_html(ab, kunde, language,
business_rules, kontext)`; den Kontext lädt
`routes/helpers/ab_pdf.ab_pdf_kontext`. **Abruf und Mailanhang** bauen das HTML
über denselben Helfer `sales.ab_pdf_html` (samt Fracht-Nachtrag aus dem
Angebot, den vorher nur der Abruf kannte); `tests/test_ab_pdf.py` sucht nach
jedem anderen Aufruf des Renderers.

**Kopf:** Logo rechts oben (Running Element, auf jeder Seite), unterstrichene
Absenderzeile, links die Rechnungsanschrift (`_format_customer`), rechts
daneben „Lieferanschrift:“ mit `ab.delivery_address`, sonst der ersten
Lieferadresse des Kunden (`postal_code`, `zip` nur für Altbestand; **kein**
Rückfall auf die Rechnungsanschrift; Land außer Deutschland). Dann
„AUFTRAGSBESTÄTIGUNG“ und drei Kästen (`templates/kaesten.py`):

| Kasten | Inhalt |
|---|---|
| 1 | AB-Nr., AB-Datum (`confirmation_date`, sonst `created_at`) |
| 2 | Bestellt von (`rechnungsangaben`: Laufzettel `ordered_by`, sonst `contact_person`), Bestellt am (= AB-Datum, wie beim Lieferschein), Referenz (Laufzettel `customer_reference`) |
| 3 | Kunden-Nr. (`customer_number`), USt-Nr. (`vat_id`, sonst `tax_number`) |

Laufzettel über `helpers/laufzettel.laufzettel_zu_beleg` (§5.13). Leere Werte
bleiben leer, die Zeile bleibt stehen. Die Angebots-Nr. und die
Kontaktzeilen des alten Kopfs stehen nicht mehr da (Fußzeile).

**Tabelle** Pos. / Menge / Artikelbezeichnung / Preis/1.000 / Gesamtpreis im
`thead` (wiederholt sich je Seite). Menge und „Bestellmenge“ sind die
**freigegebene** Menge (`effective_quantity`), keine Staffeln mehr in der
Mengenspalte. Die Bezeichnung: Produktname (fett; übersetzt, wenn das Produkt
eine Übersetzung hat), darunter die Zeile „Art.-Nr. …“ („Item No.“, „Ürün No“) mit
`variant_number`, sonst `article_number` (seit 2026-10-22 statt einer eigenen
Spalte, §7), Spezifikation
(`_build_item_specs`, mit Template-Werten, `include_weight=False`),
„Bestellmenge: N Stück“, abgesetzt „Lagerware“ bei `is_stock_item`, abgesetzt
„Nettogewicht/1.000 Stück: X kg“ (`weight_per_1000`, `masszahl`) und
„Warennummer: …“ (`customs_tariff_number` des Produkts, ein `$in`). **Keine**
Liefermenge und keine Kunden-Artikelnummer (§5.15). Klischeezeile wie bisher
(Menge = Klischee-Faktor, Preis je Klischee). Fracht als eigene Zeile ohne
Artikelnummer (das „FKD“ der alten Spalte ist mit ihr entfallen), Bezeichnung
wie auf dem Lieferschein (`frachtbezeichnung`, ohne Verpackungspositionen immer
„Frachtkosten per Spedition / auf Palette“), der Spediteur
(`transport_provider`) darunter. Bei Frei Haus keine Frachtzeile, der Hinweis
„Transportkosten 0,00 € (Frei Haus)“ bleibt bei den Summen (`ist_frei_haus`).

**Beträge wie bisher, nichts neu gerechnet:** Zeilen aus `total_price`,
Preis je 1.000 über `approved_price_per_1000`, Klischee über `_cliche_for`,
Fracht über `frachtbetrag`, Steuer aus `utils.tax.resolve_tax_case` (Steuerfall
des Kunden), Schreibweise über `betrag(wert, sprache)`. Steuerzeile deutsch
„zzgl. MwSt (19%)“, steuerfrei der Befreiungsgrund aus `utils/tax` (auf EN/TR
das neutrale Wort, wie im Angebot).

**Zweite Hälfte** (`.ende`, umbruchfest – passt sie nicht mehr auf die Seite,
steht sie wie im Muster auf der nächsten): die drei Hinweise mit „!“
(kursiv, wortgleich aus dem Muster), dann

| Zeile | Quelle |
|---|---|
| Lieferung | `ab.delivery_terms`, sonst `rechnungsangaben` (Laufzettel, sonst Kundenstamm) |
| Liefertermin | „Versandstart in ca. KW n“: Wunsch-KW des Laufzettels (`calendar_week_request`), sonst `utils/kalenderwoche.liefer_kw` der Bestellung der AB (`purchase_order_id`), sonst leer; nicht rot (`ab_pdf.versand_kw`) |
| Zahlungsart | `helpers/business.zahlungsart_text` aus `ab.payment_terms`, sonst `customer.payment_terms`: Ziel aus `ZAHLUNGSZIEL_TAGE`, Skonto aus `get_skonto_config` – dieselben Quellen wie Fälligkeit und Skontofrist der Rechnung („14 Tage 2,0% Skonto, 30 Tage ohne Abzug“, ohne Skonto „14 Tage ohne Abzug“, sofort „sofort ohne Abzug“). **Vorkasse** – das Zahlungsziel `prepayment` (`PaymentTerms.PREPAYMENT`, seit 2026-10-21), `ab.is_vorkasse` oder ein Altwert aus `VORKASSE_SCHLUESSEL` („prepaid“, „vorkasse“) – heißt „Vorkasse“ / „Payment in advance“ / „Peşin ödeme“, ohne Skonto-Text, auch wenn der Kunde ein Zahlungsziel mit Skonto hat. Ein sonstiger freier Text eines Altbelegs bleibt stehen |
| Mengentoleranzen | drei Zeilen, Grenze und Prozente aus `utils/mengentoleranz` (`GRENZE`, `UNTER_GRENZE`, `AB_GRENZE`) – dieselbe Regel, gegen die `warehouse.check_tolerance` prüft (§5.5) |
| Lagerung/Verarbeitung | die zwei Zeilen aus dem Muster |

Darunter AGB-Satz und Eigentumsvorbehalt, rechts Nettobetrag, Steuerzeile und
Endbetrag mit Doppellinie. Die Bemerkungen der AB (`notes`) danach als Absatz
wie bisher. Fußzeile `invoice.fusszeile` (deutsch, keine zweite Variante).
Alles escaped.

**Sprachen.** `LANG` in der Vorlage trägt alle Texte in de/en/tr, die
deutschen wortgleich aus dem Muster, Englisch und Türkisch vom Entwickler
übersetzt (der Betreiberin zur Prüfung vorgelegt). **Nicht ohne Rücksprache
umformulieren.** Die Sprache: im Mailversand die des Dialogs, beim Knopf
`?language=` (de/en/tr), sonst `customer.language`, sonst Deutsch
(`ab_pdf.belegsprache`). Das **Angebots-PDF** beim Knopf
(`GET /sales-quotes/{id}/pdf`) folgt derselben Regel (seit 2026-10-21, vorher
immer Deutsch; die Produktübersetzungen lädt es dann mit), sein Mailanhang
nimmt weiter die Sprache der Mail. Knopf und Mailanhang des Angebots bauen
über einen Helfer, `sales.angebots_pdf_html` (Produkteinstellungen,
Übersetzungen, Templates, Klischee-Faktoren, Geschäftsregeln); vorher lud der
Mailanhang auf Deutsch keine Produkteinstellungen und keine Frei-Haus-Grenze.
Datum en `DD/MM/YYYY`, Mengen en mit Komma, Maße und Gewichte über
`masszahl` (deutsch, wie in allen Belegen).

Tests: `tests/test_ab_pdf.py` (Titel und Kästen je Sprache, Lieferanschrift,
Bezeichnung in Reihenfolge, Artikelnummer unter dem Namen je Sprache,
freigegebene Menge, Fracht ohne Artikelnummer und Frei Haus,
Klischee, Hinweise wortgleich, Angaben je Sprache, Summen nach Steuerfall,
Bemerkung, leere Felder, Escaping, Fußzeile; Helfer Zahlungsart, Sprache,
Lieferanschrift, KW; Toleranz-Konstante gegen `check_tolerance`; Sucher über
Abruf und Mailanhang; API: PDF in de/en/tr mit PDF-Text über PyPDF2, Sprache
aus dem Kunden, KW aus Laufzettel und Bestellung, Warennummer mit
Buchstaben), `test_ab_preis_je_1000`, `test_betrag_eine_quelle`,
`test_frachtkosten`, `test_fracht_uebersetzt`, `test_pdf_escaping`.

### 5.5i Angebots-PDF

Seit 2026-10-21 folgt `GET /api/sales-quotes/{id}/pdf` dem Muster der
Betreiberin; alle Entscheidungen sind mit dem Betreiber abgestimmt. Vorher:
Positionstabelle mit Gesamtpreisen, Variantentabelle, Klischee- und
Frachtzeile, Kombinationstabelle des Transportrechners, Summen. Vorlage
`services/templates/sales_quote.py`, gebaut von
`PDFService.generate_sales_quote_html(quote, kunde, language,
business_rules, kontext)`; den Kontext lädt
`routes/helpers/angebot_pdf.angebot_pdf_kontext`. Abruf und Mailanhang
bauen über denselben Helfer `sales.angebots_pdf_html` (§5.5h, Sprache über
`belegsprache`, Mailanhang in der Mailsprache), weiter über
`generate_pdf_bytes` und `inline_pdf`.

**Aufbau** (A4 hoch, de/en/tr; alle festen Texte einmal in
`sales_quote.LANG`, deutsch wörtlich wie abgestimmt, EN/TR vom Entwickler
übersetzt – nicht ohne Rücksprache umformulieren):

1. **Kopf** wie die AB: Logo rechts oben (Running Element, auf jeder Seite),
   unterstrichene Absenderzeile, Rechnungsanschrift (`_format_customer`).
   Rechts daneben mit senkrechter Linie „Bearbeiter“, „Angebots-Nr.“
   (Markenfarbe, fett), „Angebotsdatum“, dann „Tel.“ (Durchwahl des
   Verkäufers, sonst Firmentelefon) und „E-Mail“ (des Verkäufers, sonst der
   Firma); das Fax steht seit 2026-12-09 nicht mehr da. **Bearbeiter ist seit 2026-11-26 der
   wirksame Verkäufer** (`seller_id`, §5.11 „Verkäufer“), nicht mehr der
   Anleger – nach „Einkaufsanfrage → Angebot“ stand dort der Einkäufer. Dieselbe
   Person unterschreibt auf Seite 2. Aufgelöst über
   `bearbeiter_des_belegs` (ID, Altbestand über die E-Mail-Adresse, wie die
   Unterschrift im Mahnbrief §5.6c); ein pseudonymisierter Zugang zählt nicht
   (dann stehen die Firmendaten). Bestellung und Rechnung zeigen weiter ihren
   Anleger.

   **Kopfblock, gemeinsam mit Bestellung (§5.5g) und Rechnung (§5.6f)**,
   seit 2026-10-25 (Entscheidung des Betreibers):
   - **Laden:** `routes/helpers/bearbeiter.bearbeiter_des_belegs(db,
     created_by)` – über die ID, sonst über die E-Mail-Adresse (Altbestand),
     `None` für einen pseudonymisierten Zugang (`geloescht_am`), „system“,
     keinen Treffer und alles, was kein Text ist (kein Operator in die
     Query). Projektion `BEARBEITER_FELDER`: nur Name, `phone`, `email`,
     `job_title`. Aufgerufen von `angebot_pdf.angebot_pdf_kontext`,
     `purchase.bestell_pdf_html` und `invoices._rechnungs_kontext`; die
     eigene Fassung des Angebots (`bearbeiter_des_angebots`) ist entfallen.
   - **Darstellen:** `services/templates/kopfblock.py` – `kopfwerte(bearbeiter,
     firma)` (escaped; Durchwahl sonst Firmentelefon, Adresse sonst die der
     Firma; ohne Bearbeiter die Firmendaten), `anschriften(empfaenger_html, beschriftungen=…,
     nummer=…, datum=…, kopf=…)` (die Zeile aus Anschrift und Block) und
     `kopfblock_css(primary)`. Angebot, Bestellung und Rechnung setzen ihren
     Kopf nur darüber; keine Vorlage baut `class="info"` selbst. Der
     Abstand vor „Tel.“ hängt an `tr.kontakt` (vorher `abstand`, das in
     Rechnung und Bestellung schon den Abstand der Bezeichnungsblöcke trägt).
   - Gutschrift, Storno, AB, Lieferschein und Mahnbrief bleiben unverändert.
   - Tests: `tests/test_kopfblock.py`.
2. **Brief:** „{Anrede},“ und „vielen Dank für Ihre Anfrage. Wir unterbreiten
   Ihnen gemäß unserer AGB’s (siehe {AGB-Adresse}) folgendes freibleibendes
   Angebot:“. Ohne AGB-Adresse entfällt der Klammerzusatz. Die Anrede hat die
   Formen der Kundenmail (§5.9c) über `email_service.anrede_fuer(person)`:
   persönlich bei Anrede Frau/Herr und Nachnamen, sonst „Sehr geehrte Damen
   und Herren“. Angesprochen ist ein am Angebot eindeutig auflösbarer
   Ansprechpartner (nur Altbestand: `contact_person_id`, sonst
   `contact_person` als Name), sonst der Kunde
   (`angebot_pdf.angesprochene_person`). Das PDF kennt keinen Empfänger,
   Knopf und Mailanhang sprechen deshalb gleich an.
3. **Referenzzeile:** „Ihre KD-Nr“ (`customer_number`) und „Ihre Anfrage“:
   `customer_reference` am Angebot, sonst die Referenz des Laufzettels zum
   Angebot (§5.13), sonst „–“. Seit 2026-11-26 hat das Angebot das Feld samt
   Eingabe („Kundenreferenz“, §5.13).
4. **Je Position ein Block** „Angebot für {Produktname}“ (grauer Titel, Name
   übersetzt wie bisher), darunter die Tabelle mit grauer Beschriftungsspalte;
   Titel und Block bleiben zusammen auf einer Seite (`page-break-inside:
   avoid`). Zeilen:
   - „Pos. n“ | „{Produktname}“ (fett), darunter die Zeile „Art.-Nr.
     {variant_number}“ („Item No.“, „Ürün No“) wie auf allen Belegen (§7;
     bis 2026-10-22 „{Produktname} · Artikel {variant_number}“ in einer
     Zeile).
   - **Druckeigenschaften:** Seiten / Farbanzahl / „Motiv: …“ wie
     `_build_item_specs` (Beschriftungen aus den Produkteinstellungen), die
     Schmückung `decorations.print_sides` hinter dem Hauptwert; ohne Druck
     „unbedruckt“. `print_alternatives` als Text: eine inline „… alternativ
     …“, mehrere je in einer eigenen Zeile. Mit Klischee (`_cliche_for`) eine
     zweite Zeile „Klischeekosten pro Farbe: {je Platte} × {n} Klischee(s) =
     **{Gesamt}** (einmalig)“.
   - **Beuteleigenschaften:** alle Template-Werte als „**Label:** Wert“, mit
     „ · “ verbunden (`template_renderer`, Bedingungen und Instanzen wie
     bisher). Template-Alternativen als „Wert alternativ a, b“: der Renderer
     nimmt dafür `alternativen=` (`format_template_value`,
     `build_template_specs(_html)`); ohne den Parameter bleibt es für alle
     anderen Aufrufer „(Alt: …)“. Leer „–“.
   - **Materialeigenschaften:** Hauptmaterial wie `_build_item_specs`
     (Material, Stärke µ, Optik, Verbund „+ PET 12 µ“ in derselben Zeile),
     Schmückung `decorations.material` dahinter.
   - **Format:** „**{Breite} x {Länge} mm**“ · weitere Maße
     (`_build_extra_dims`), darunter klein „Breite x Länge“.
   - **Stückzahl:** Spalten = Vereinigung aus `quantity`,
     `staffed_prices[].quantity` und `variants[].quantity`, aufsteigend; mehr
     als vier stehen in einem weiteren Spaltenblock darunter (Stückzahl,
     Preise und Versand wiederholt, `SPALTEN_JE_BLOCK`).
   - **Preis / 1.000** (eine oder mehrere Zeilen, siehe Regel unten),
     fehlender Preis „–“.
   - **Versandkosten** je Stückzahl (siehe unten).
   - „Ihre Art.-Nr.: {customer_article_number}“, nur wenn gesetzt.
5. **Keine Summen** (kein Netto, keine MwSt, kein Gesamtbetrag). Darunter
   mittig fett „Alle aufgeführten Preise verstehen sich zzgl. der gesetzlichen
   Mehrwertsteuer!“; beim steuerfreien Kunden (`utils/tax.resolve_tax_case`)
   „Alle aufgeführten Preise sind Nettopreise; {Befreiungsgrund}.“ (auf
   EN/TR der neutrale Satz, `sales_quote.steuerhinweis`). Dann „Bemerkungen“
   aus `notes` (escaped, Umbrüche).
6. **Seite 2** (`page-break-before`), „Liefer- und Zahlungsbedingungen“:

   | Zeile | Quelle |
   |---|---|
   | Lieferung | frei: „**Frei** Haus {Land} ab {Grenze} netto Warenwert.“, sonst „**Unfrei** – Frei Haus {Land} ab {Grenze} netto Warenwert.“ (Regel unten); Land der Rechnungsanschrift wie eingetragen, Deutschland (auch „DE“ oder leer) im Wortlaut der Sprache; Grenze `utils/pricing.frei_haus_schwelle` (die Regel von `load_frei_haus_schwelle`), Betrag über `betrag(…)` |
   | Lieferzeit | „ca. {von}–{bis} Wochen nach Auftragserhalt“ über `utils/liefertermine.lieferzeit_spanne` (Positionen); nur ein Wert „ca. n Wochen …“, ohne Angabe „nach Vereinbarung“ |
   | Preisgültigkeit | „aktuell {N} Tage (bis {Datum})“, siehe unten |
   | Zahlungsbedingung | `helpers/business.zahlungsart_text` aus `payment_terms` des Angebots, sonst des Kunden (die Regel der AB), leer „–“ |

   Dann „**Wir liefern gemäß folgender Mengentoleranzregelungen:**“ mit drei
   Punkten aus `utils/mengentoleranz` (Grenze und Prozente wie AB und
   Wareneingang) und dem Satz zur Unterlieferung, Trennlinie, „Bei Fragen und
   Wünschen …“, „mit freundlichen Grüßen“, fett der Firmenname
   (`company_info["name"]`, mit Rechtsform wie im Mahnbrief), darunter
   „{Anleger} – {Funktion}“ (ohne Funktion nur der Name, ohne Anleger nur die
   Firma).
7. **Fußzeile** `invoice.fusszeile` als Running Element, wie die AB.

**Regel für Materialalternativen** (abgestimmt, `PDFService._angebot_materialien`):

> Ein Material (Schlüssel Material + Stärke + Verbund, wie `variantenLabel` in
> `purchase/inquiry/VariantsTable.js`) bekommt eine eigene Preiszeile, sobald
> in `variants` mindestens eine Variante dieses Materials einen
> `selected_vk_per_1000` trägt; solche Materialien stehen in der Materialzeile
> je in eigener Zeile. Eine `material_alternatives`-Alternative ohne jeden VK
> steht als Text „alternativ {Material Stärke µ, Optik, Verbund}“ (eine
> inline, mehrere je Zeile). Druck-, Optik- und Template-Alternativen sind
> immer Text.

- Trägt keine Variante einen VK: eine Zeile „Preis / 1.000:“ aus
  `staffed_prices[].price_per_1000`, für die Basismenge der Preis der
  Position (`approved_price_per_1000` ohne Varianten, also
  `sales_price_per_1000` vor `price_per_1000` – bei alten Angeboten aus der
  Einkaufsanfrage stand dort der EK, §5.1b).
- Sonst je bepreistem Material „Preis / 1.000 {Material}:“ mit dem VK der
  Variante je Menge (bei mehreren Varianten desselben Materials und derselben
  Menge – je Lieferant eine – die erste mit VK). Das **Hauptmaterial** steht
  dann immer zuerst; trägt es selbst keinen VK, kommen seine Preise aus
  Staffeln und Basispreis. Bepreiste Materialien, die nur noch in den
  Varianten stehen, kommen danach.
- Eine Alternative mit demselben Schlüssel wie ein schon gezeigtes Material
  (nur andere Optik) ist Text. Ohne Materialnamen (Varianten ohne Material aus
  „Position hinzufügen“, §5.1b) lautet die Zeile „Preis / 1.000:“.

**Versandkosten je Stückzahl** (`PDFService._angebot_versand`): die
Kombination des Transportrechners für genau diese Position und Menge,
gefunden über ihre Beschriftung aus
`transport_kombinationen.einzel_label_der_menge` (dieselbe, mit der
`kombinationen` sie bildet und unter der der Dialog die Ergebnisse
speichert; nicht als Text nachgebaut).

| Fall | Zelle |
|---|---|
| **der Liefertext sagt „Frei“** (seit 2026-11-26, `angebot_frei_haus`) | „frei Haus“ in **jeder** Zelle, auch ohne Kombination |
| keine Rechnerdaten, keine Kombination oder nicht in `selected_for_quote` | „–“ |
| `wert_eur` dieser Kombination ≥ Frei-Haus-Grenze | „frei Haus“ (grün, fett) |
| `combo_selections[label].finalPrice` > 0 | „{baseName}: {Betrag}“, davor „n Paletten“ bei `palette` > 0 (Anzahl aus `paletteKey` „…-2xeuropalette“, sonst 1) |
| Paketversand (`parcel_shipping.enabled` nicht `false`, 0 < `gewicht_kg` ≤ `max_total_weight`, je Anbieter aus `providers` mit Preis in `results[titel==label].daten[0][key]`) | „n Paket(e)“, je Anbieter „{Name}: {n × Einzelpreis}“, n = Gewicht / `max_per_parcel` aufgerundet (wie `TransportResultCard`); bei verschiedener Anzahl je Anbieter „{Name}: {Betrag} (n Pakete)“ |
| sonst der günstigste Spediteur fürs Land (`_find_cheapest_transport`, Länderschlüssel aus dem Rechner, sonst der Rechnungsanschrift, auch als ISO-Code) | „ab {Betrag}“ |
| sonst | „auf Anfrage“ |

- Ohne gepflegte `parcel_shipping` gilt die Vorgabe des Dialogs
  (`transport_kombinationen.PAKETVERSAND_VORGABE`, gespiegelt aus
  `DEFAULT_PARCEL_RULES` in `transportConstants.js`).
- Die Daten sind ungeprüft (AUDIT.md #74): Texte escaped, Beträge über
  `_preis` wie `pp` im Browser, kaputte Listen werden übersprungen.
- Beträge in den Spalten über `betrag(wert, sprache)` in einem `<span
  class="geld">` ohne Umbruch.
- `transport_costs` am Angebot und die Summen am Beleg (`recalculate_totals`,
  Fracht, Klischee) bleiben unverändert und laufen in die Folgebelege; nur
  das Angebots-PDF zeigt sie nicht mehr.

**Liefertext: frei oder unfrei** (seit 2026-11-26,
`pdf_service.angebot_frei_haus` → `utils/pricing.auftrag_frei_haus`, **die**
Frei-Haus-Regel, §5.6b). Die Zeile „Lieferung“ auf Seite 2 sagt, ob
das Angebot frei Haus geht. Es zählt der **Warenwert des ganzen Angebots**
(Nachtrag des Betreibers, 2026-11-26; die erste Fassung prüfte jede Menge
für sich). Verglichen wird über `utils/pricing.frei_haus(wert, schwelle)`
(Wert ≥ Grenze), wie in der Zelle; der Warenwert je Position und Menge ist
derselbe (`wert_eur` der Einzelkombination unter `einzel_label_der_menge`,
sonst VK × Menge).

| Fall | Satz |
|---|---|
| Summe über alle Positionen erreicht die Grenze | frei |
| Summe darunter | unfrei |
| Staffeln vor der Freigabe | je Position die **kleinste** angebotene Menge (der ungünstigste Fall) |
| nach der Freigabe (`selected_quantity`) | die freigegebene Menge |
| ohne Transportkalkulation | Warenwert aus den Positionen (`transport_kombinationen.virtuelle_positionen`, VK × Menge) |
| Position abgewählt (`approved: false`) | zählt nicht mit |
| Lagerware | zählt wie jede Position |
| eine Position ohne VK/Wert, keine Position oder keine Menge | unfrei |

> **Satz, Zelle und Berechnung sagen dasselbe** (Entscheidung des
> Betreibers, 2026-11-26). Vorher zeigten drei Positionen zu je 400 € mit
> gewählten Einzelkombinationen den Satz „Frei Haus“, je Zelle „Spedition:
> 85,00 €“, und die AB berechnete 255 €. Heute: Satz frei → jede Zelle „frei
> Haus“ → keine Fracht auf Angebot, AB und Rechnung (§5.6b). Sagt der Satz
> „Unfrei“, bleibt die Zelle je Menge: eine einzelne Staffel ab der Grenze
> zeigt dort weiter „frei Haus“ – das ist nie falsch, denn wird sie
> freigegeben, erreicht der Auftrag die Grenze. Umgekehrt kann eine Zelle mit
> Preis am Ende frei sein, wenn andere Positionen mit größerer Menge
> freigegeben werden (`test_fracht_nach_summe.test_html_unfrei_grosse_staffel_zeigt_frei`).

- Das Kundenkennzeichen `frei_haus` zählt nicht (wie bei `frachtbetrag`,
  §5.6b).
- Fett ist je das Wort, das den Fall sagt: de „**Frei** Haus …“ /
  „**Unfrei** – Frei Haus …“, en „**Free** delivery to …“ / „**Carriage
  forward** – free delivery to …“, tr „… adresine **ücretsiz teslimat**.“ /
  „**Navlun alıcıya ait** – … ücretsiz teslimat.“ (`sales_quote.T`).
- Die „Lieferung:“-Zeile der AB (`delivery_terms`) ist davon unberührt.
- `quoteTotals.istFreiHaus` im Browser fragt seit 2026-11-26 dieselbe Regel
  (`transportKombinationen.auftragFreiHaus`, gespiegelt, §7).

**Preisgültigkeit 10 Tage** (`utils/preisgueltigkeit`, Konstante `TAGE`):
ohne `valid_until` am Angebot gilt Angebotsdatum + 10 Tage; ein gesetztes
`valid_until` (`PUT /sales-quotes/{id}`) geht vor. Vorher 30 Tage, gerechnet
ab dem **Abruf** des PDFs – jedes erneute Öffnen verschob die Frist. Keine
Anlage (Formular, Konvertierungen, Schnellanlage, Kopie) schreibt
`valid_until`; die Frist steht deshalb nur an dieser einen Stelle.

**Neue Felder:**

| Feld | wo | Regel |
|---|---|---|
| `phone` „Telefon (Durchwahl)“ | `User`, Profilseite | Text ≤ 40 (`auth.MAX_DURCHWAHL`), außen bereinigt, leer → `None`, sonst 422 |
| `job_title` „Funktion“ | `User`, Profilseite | Text ≤ 60 (`auth.MAX_FUNKTION`), wie oben |
| `terms_url` „AGB-Adresse“ | `CompanySettings`/`CompanySettingsCreate`, Einstellungen → Unternehmen → Kontaktdaten | Text ≤ 200, `https://…` oder nackte Domain mit Pfad, außen bereinigt, leer → `None` (`models/settings.pruefe_agb_adresse`); nicht in `oeffentlich.OEFFENTLICHE_FELDER` |

- Durchwahl und Funktion setzt **nur** der Nutzer selbst über `PATCH
  /users/me` (`auth._profiltext_eingabe`), wie Anrede und Signatur – nicht
  `UserUpdate`, nicht das Mitarbeiterformular. `loeschen.mitarbeiter_pseudonym`
  leert beide; die Auskunft gibt `users` ganz heraus.
- `set_company_info` führt `terms_url` escaped mit.

**Oberfläche:** Auf der Angebots-Detailseite (`QuoteItemCard` mit
`pdfHinweis`, nicht auf der AB) steht unter Staffeln und Artikeln
„Staffel 30.000 Stk (Material) ohne VK – erscheint im PDF mit Strich“, wenn
eine Stückzahl im PDF ohne Preis stünde (`sales/quote/pdfStaffeln.js`, Spiegel
der Regel oben nur für den Hinweis; beim Bearbeiten aus dem Formular).

**Entfallen:** `_render_position_row`, `_render_cliche_row`,
`_render_transport_row`, `_build_staffed_qty_html`, `_render_variants_table`,
`_build_variant_material_desc`, `_build_transport_table_html`,
`_append_delivery_time_spec` samt Parameter `include_delivery_time`, die
eigene Fußzeile des Angebots und die Wörter der Kombinationstabelle in
`FRACHT_TEXTE`.

Tests: `tests/test_angebot_pdf.py` (Aufbau und Reihenfolge, keine Summen,
Beschriftungen je Sprache, Druck mit Schmückung und Alternativen, Klischee
mit Faktor, Template-Alternativen und der unveränderte Renderer, Format,
Kunden-Artikelnummer, die Materialregel in allen Fällen, Preiszeilen und
Striche, mehr als vier Stückzahlen, jede Versandzelle samt Paketvorgabe und
Land, Kombinationen wie der Rechner, Steuerfall, Bedingungen,
Preisgültigkeit, Bearbeiter mit und ohne Durchwahl/Funktion, AGB-Adresse,
Anrede, Escaping aller Nutzerwerte samt `transport_calculation_data`;
Modelle, Prüfungen, Pseudonym, `frei_haus_schwelle`; Sucher; API:
`PATCH /users/me`, AGB-Adresse, PDF-Text über PyPDF2 in de/en),
`test_belegbetraege`, `test_betrag_eine_quelle`, `test_fracht_uebersetzt`,
`test_transport_frei_haus`, `test_pdf_escaping`, `test_pdf_transport`;
Frontend `sales/quote/pdfStaffeln.test.js`, `QuoteItemCard.test.jsx`,
`settings/ProfilePage.test.jsx`, `company-settings/ContactSection.test.jsx`.

### 5.6 Umsatzsteuer, Rechnungs-PDF und E-Rechnung

**Ein Weg, ein Dokument:** `GET /api/invoices/{id}/pdf` liefert das Rechnungs-PDF
und ist zugleich die E-Rechnung — **ZUGFeRD 2.0 BASIC**, also PDF/A-3b mit
eingebetteter `factur-x.xml`. Der E-Mail-Versand hängt dasselbe PDF an. XRechnung
(B2G) gibt es seit 2026-08-12 nicht mehr.

- **PDF/A-3 ohne Zusatzbibliothek:** WeasyPrint (seit 66) kann `pdf_variant='pdf/a-3b'`
  und setzt über `Attachment(relationship='Data')` sowohl `/AFRelationship` als
  auch den `/AF`-Eintrag im Katalog. Das von Factur-X geforderte
  XMP-Extension-Schema hängt `einvoice_generator._wrap_rdf_generator` an — der
  XMP-Generator ist in `DocumentMetadata.generate_rdf_metadata` austauschbar.
  Ein `finisher` entdoppelt danach das `/AF`-Array (WeasyPrint trägt jeden Anhang
  zweimal ein).
- **WeasyPrint 68** (seit 2026-09-25, AUDIT.md #51). Der XMP-Generator ist dort eine
  Methode, `_wrap_rdf_generator` reicht deshalb die Argumente unverändert durch.
  `restricted_url_fetcher` nutzt `URLFetcher(allowed_protocols={"data"},
  allow_redirects=False)`. `default_url_fetcher` ist veraltet, fällt mit 69 weg und war
  der Weg der SSRF über Weiterleitungen.
- **WeasyPrint 70** (seit 2026-09-28, Paket-Updates nach `pip-audit`). An der
  Schnittstelle hat sich für uns nichts geändert. Zwei Begleiter gehören dazu:
  - **`libharfbuzz-subset0`** im Image und in der CI (ohne warnt WeasyPrint,
    künftige Versionen verlangen es);
  - **cssselect2 ab 0.9**, obwohl WeasyPrint 0.8 zulässt, sonst stehen bei
    jedem Start und PDF drei Warnungen „Invalid or unsupported selector“ im
    Log.

  `tests/test_weasyprint_bibliotheken.py` hält beides fest.
- **Der URL-Abrufer ist eine `URLFetcher`-Unterklasse**
  (`pdf_security.NurDatenAbrufer`, seit 2026-09-28), keine Funktion.
  WeasyPrint 70 liest nach jeder Ablehnung `url_fetcher._fail_on_errors`;
  mit der alten Funktion endete jedes Beleg-PDF mit einem Logo als
  Web-Adresse (`logo_url`) in einem 500. Aufgefallen erst auf dem Server:
  die lokale venv hatte noch 68.1, und kein Test renderte ein blockiertes
  Bild. `fail_on_errors` bleibt aus — ein blockiertes Bild fehlt im PDF,
  der Beleg entsteht. `tests/test_pdf_escaping.py` rendert genau diesen Fall.
- **Beim nächsten Versionssprung** zuerst `tests/test_zugferd.py` laufen lassen,
  im gebauten Image (unter Windows rendert WeasyPrint mit der alten GTK-Runtime
  nicht). Veraltungswarnungen als Fehler mit
  `-o filterwarnings=error::DeprecationWarning:weasyprint`. **Nicht** mit
  `-W error::DeprecationWarning:weasyprint`: `-W` nimmt den Modulnamen wörtlich
  und übersieht jede Warnung aus einem Untermodul wie `weasyprint.text.ffi`.
- **Beträge kommen aus einer Stelle:** `utils/pricing.document_lines` erzeugt die
  Belegzeilen (Position + ggf. Klischeezeile), `utils/tax.document_totals` die
  Summen je Steuersatz. PDF, XML, Rechnungsliste und DATEV benutzen genau das —
  vorher rechnete jede Stelle eigenständig und die eingebettete XML wich vom
  sichtbaren PDF ab.
- **Preisbasis statt Stückpreis:** In der XML steht der Preis je 1.000 Stück mit
  `ram:BasisQuantity` = 1000. Als Stückpreis (0,088 €) gerundet würde die
  EN-16931-Rechenregel „Positionsbetrag = Menge × Einzelpreis" brechen.
- **Steuerfälle** (`utils/tax.py`, einzige Wahrheit für PDF, XML und DATEV):
  `is_vat_free` am Kunden entscheidet **ob** steuerfrei, das Land der
  Rechnungsanschrift **welche** Befreiung — EU-Ausland `K` (innergemeinschaftlich),
  Drittland `G` (Ausfuhr), sonst `E`. Ohne `is_vat_free` gilt der Steuersatz der
  Position (19/7/0). Ein unbekanntes Land wird **nicht** zu „DE" geraten, sondern
  als Validierungsfehler gemeldet. `tax_hints` meldet Auffälligkeiten
  (EU-Kunde mit USt-ID, aber nicht steuerfrei) ohne die Beträge anzufassen.
- **Fehlt etwas**, kommt beim Download das gewohnte PDF **ohne** XML (Header
  `X-EInvoice-Status: plain`), der **E-Mail-Versand bricht dagegen mit 422 ab** —
  eine Rechnung soll nicht unbemerkt ohne E-Rechnung beim Kunden landen. Die
  Rechnungsliste liefert `einvoice_ready` + `einvoice_errors` je Rechnung
  (ein Batch-Query, keine N+1) und zeigt ein Warn-Badge.
- Gutschriften laufen über denselben Weg (`TypeCode` 381), Storno über 384.
- **Ein fremder Validator prüft das Ergebnis** (seit 2026-10-21).
  `einvoice_generator.validate` prüft nur die eigene Plausibilität (Nummer,
  Datum, IBAN, Anschrift). `tests/test_erechnung_validator.py` legt über die
  API eine Rechnung (Klischee mit Faktor, Fracht, 19 und 7 %), eine
  Gutschrift, einen Storno und eine Rechnung an einen steuerfreien EU-Kunden
  (innergemeinschaftliche Lieferung) an und gibt die PDFs an den
  **Mustang-Validator** (Mustangproject, Apache-2.0, `Mustang-CLI` 2.26.0):
  veraPDF für PDF/A-3, XSD des Profils BASIC, Schematron für Factur-X und
  EN 16931 samt Rechenprüfung. Fehler (`<error>`) machen den Test rot, mit
  Regel-ID; Warnungen gehen ins Testprotokoll; die sechs Hinweise
  (`<notice>`: PEPPOL-EN16931-R001/R010/R020, BR-DE-2/15/21) sind
  XRechnung-Regeln und gelten für B2B nicht. Läuft in der CI, lokal siehe §8.
  Beim ersten Lauf waren alle drei Belege ungültig:

  | Befund | Ursache, behoben |
  |---|---|
  | „Unsupported profile type“, FX-SCH-A-000493 | `PROFILE_URN` war `urn:factur-x.eu:1p0:basic`; BASIC heißt `urn:cen.eu:en16931:2017#compliant#urn:factur-x.eu:1p0:basic` (BT-24) |
  | „Not a PDF/A-3“, XMP nicht lesbar | `_wrap_rdf_generator` schrieb eine XML-Deklaration mitten ins XMP-Paket; veraPDF fand die PDF/A-Kennung nicht und prüfte als PDF/A-1b |
  | Schemafehler (`AccountName`) | BASIC kennt weder Kontoname (BT-85, dort stand zudem die Bank statt des Kontoinhabers) noch BIC (BT-86), Produktbeschreibung (BT-154) und Lieferscheinnummer (BT-16). Alle vier fehlen jetzt in der XML, sie stehen im PDF |
  | BR-27 (5× am Storno) | negativer Einzelpreis, siehe unten und §5.6e |
  | BR-IC-12 (steuerfreier EU-Kunde, gefunden an einer erzeugten XML) | kein Lieferland, siehe unten |

- **Kein negativer Einzelpreis** (EN 16931 BR-27 für den Nettopreis BT-146,
  BR-28 für den Bruttopreis BT-148, den die XML nicht führt). Negativ dürfen
  Menge, Zeilen- und Endbetrag sein. `pricing.document_lines` setzt das
  Minus einer Zeile deshalb an die Menge (`_minus_an_die_menge`): am Storno
  Ware mit negativer `BilledQuantity` und positivem Preis je 1.000
  (`BasisQuantity` 1000), Klischee- und Frachtzeile mit Menge −1 und
  positivem Preis, `LineTotalAmount` und alle Summen negativ. Der
  Zeilenbetrag `net` bleibt dabei unberührt, Summen, Steuergruppen und DATEV
  ändern sich nicht. Ein Storno von vor 2026-10-21 (Preis negativ
  gespeichert) ergibt dieselbe XML. `validate` nimmt eine negative Menge nur
  am Storno an.
- **Lieferanschrift mit Lieferland** (BG-13/BG-15, BT-80, seit 2026-10-21,
  Entscheidung des Betreibers). Vorher fehlte sie, und jede Rechnung an einen
  steuerfreien EU-Kunden (Kategorie K) scheiterte an BR-IC-12 („Deliver to
  country code shall not be blank“). Jetzt steht `ShipToTradeParty` in
  **jeder** XML (`einvoice_generator._lieferanschrift`), aus der
  Lieferadresse der Rechnung (`delivery_address_*`), sonst der ersten
  Lieferadresse des Kunden, sonst der Rechnungsanschrift – dieselbe
  Reihenfolge wie Laufzettel und Rechnung (§5.13). Eine Quelle zählt, wenn
  sie ein Land trägt. Geschrieben werden Name, PLZ, Straße, Ort (das kennt
  das Schema von BASIC an der Partei) und das Land über `utils/tax.country_code`;
  die Lieferadresse der Rechnung führt PLZ und Ort in einem Feld, es steht
  unverändert als Ort da. **Geraten wird nicht:** ist das Land der gewählten
  Quelle unbekannt, fehlt die Lieferanschrift. Bei Kategorie K meldet
  `validate` das dann als Fehler (PDF ohne XML, Mailversand 422); ohne
  auflösbares Land der Rechnungsanschrift gibt es den Fall K gar nicht
  (`resolve_tax_case`), dort greift schon der Fehler zur Rechnungsanschrift.
  Der Validator-Test prüft dafür eine Rechnung an einen Kunden in Österreich
  mit USt-IdNr. und Lieferadresse in Graz.

### 5.6a Eine gebuchte Rechnung ist unveränderlich

Seit 2026-09-09 (AUDIT.md #13) hat die Rechnung eine Richtung. Drei Wächter in
`routes/invoices.py`, aufgerufen an den Endpunkten:

| Weg | nach `paid`/`storniert` oder DATEV-Export |
|---|---|
| `PUT /invoices/{id}`, `DELETE` | **409** (`assert_aenderbar`) |
| `PUT /invoices/{id}/status` | nur noch *in* einen Endstand hinein, nie heraus |
| Storno, Gutschrift | **erlaubt**, aber nie beide zur selben Rechnung |

> **Der DATEV-Export sperrt den Inhalt, nicht den Zahlungsweg.** Eine
> exportierte Rechnung wird später bezahlt, und Storno bzw. Gutschrift sind
> gerade die richtigen Wege, einen gebuchten Beleg zu korrigieren. Ein
> pauschales „exportiert ⇒ nichts geht mehr" hätte genau die zwei Wege
> blockiert, die eine falsche Rechnung heilen.

- `FINALE_STATUS = ("paid", "storniert")` — `cancelled` steht bewusst nicht
  drin: der Status ist über die Oberfläche gar nicht erreichbar, und ein
  Endstand, aus dem man nicht mehr herauskommt, wäre dort eine Falle.
- **Gelöscht wird nur ohne Folgebelege** (`folgebelege_der_rechnung`:
  Gutschrift, Storno, Schlussrechnung, Mahnung und seit 2026-09-18 die
  **Provision** — `Commission.invoice_id` ist Pflichtfeld, die Abrechnung zeigt
  für eine fehlende Rechnung „Unknown"). Das Storno-Dokument selbst
  bleibt löschbar — es ist der Kindbeleg, sein Original steht ohnehin auf
  `storniert`.
- **Das Löschen räumt die Verweise auf die Rechnung ab** (seit 2026-09-18),
  und zwar **vor** dem Löschen: ohne Mongo-Transaktion kann ein Schritt allein
  scheitern, und von den beiden Halbzuständen ist „Verweis weg, Rechnung noch
  da" der harmlose. Geräumt wird über die **ID**, nie über die Nummer (§5.3).

  | Verweis | Behandlung |
  |---|---|
  | `registered_freight.invoice_id/-number` | geleert — die Fracht ist ohne Rechnung gültig |
  | `storno_invoice_id/-number` am Original | geleert, **Status bleibt `storniert`** |

  Beim Storno ist das kein Schönheitsfehler: das Original steht in einem
  Endstand, `assert_aenderbar` lehnt dort jede Änderung ab — ein Verweis auf
  ein gelöschtes Dokument wäre nie wieder zu heilen. Der Status bleibt, weil
  gelöscht das *Dokument* wurde und nicht die Stornierung; nebenbei verhindert
  das ein zweites Storno (`create_storno` filtert auf den Status).
- `mark-vorkasse` setzt `paid` **nur, wenn die Vorauszahlung den Beleg deckt**,
  und lehnt eine zweite Vorkasse sowie eine Rechnung mit bereits erfassten
  Zahlungen ab. `create-final-invoice` gibt es je Vorkasse genau einmal.
- **Die Schlussrechnung trägt den ganzen Beleg** (seit 2026-11-10). Positionen
  und Summen baut `invoices._schlussrechnung_entwurf` – für das Anlegen
  **und** die Vorschau `POST /invoices/{id}/final-invoice-preview` (Rumpf
  `{final_items?}`, schreibt nichts, zieht keine Nummer, dieselben 404/400/409;
  Antwort `net_total`, `tax_total`, `gross_total`, `goods_total`,
  `cliche_total`, `transport_costs`, `vorkasse_amount`, `difference`,
  `difference_label`).
  - **Positionen über `id`:** eine mitgeschickte Position mit der `id` einer
    Position der Vorkasse ist diese Position, geändert werden nur Menge,
    Preis/1.000, Betrag, Steuersatz, Name, Nummer, Beschreibung
    (`SCHLUSS_AENDERBAR`). Ohne oder mit unbekannter `id` gilt sie wie
    geschickt (ältere Aufrufer). Vorher baute der Server jede Position aus
    diesen sieben Feldern neu: Klischee, Spezifikation, `quote_position_number`
    und Kunden-Artikelnummer gingen verloren, die Schlussrechnung war um das
    Klischee zu niedrig. Negative Beträge: 422.
  - **Neue Positions-IDs**, auch ohne `final_items` (vorher die der Vorkasse).
  - **Fracht und Spediteur** von der Vorkasse, unverändert; vorher fehlten
    sie in Schlussrechnung, PDF, XML und Differenz.
  - **Belegkopf** über `BELEGKOPF` wie beim Storno (§5.6e): Kundenname,
    Vorgangsbezug, Referenz, Lieferschein-Nr., „Bestellt von/am“, USt-Nr.,
    Lieferung, Zahlungsart, Lieferanschrift, Foliengewicht. Nicht
    `freight_id`/`delivery_note_id`.
  - **Der Dialog rechnet nicht mehr selbst** (`FinalInvoiceModal`): er fragt
    die Vorschau beim Öffnen und 300 ms nach jeder Änderung, verwirft
    veraltete Antworten und zeigt Warenwert, Klischee, Fracht (nur > 0), MwSt,
    „Rechnungsbetrag brutto“, Vorkasse und Differenz. Vorher: Satz 0 wurde 19,
    ohne Klischee, Fracht und Steuerbefreiung.
  - Tests: `tests/test_schlussrechnung_vollstaendig.py`,
    `accounting/modals/FinalInvoiceModal.test.jsx`.
- **`is_vorkasse` und `vorkasse_amount` setzt ausschließlich `mark-vorkasse`**
  (seit 2026-09-24, AUDIT.md #60). Beide stehen in `INVOICE_GESPERRT`.
  `create-final-invoice` liest `vorkasse_amount` als **bereits gezahlten**
  Betrag — über `PUT /invoices/{id}` gesetzt, entstand vorher eine
  Schlussrechnung mit einer Zahlung, die nie eingegangen war. Beide Felder,
  weil eine Rechnung mit Teil-Vorkasse bearbeitbar bleibt.
- **Zahlungen** (`confirm-payment`, seit 2026-09-24, AUDIT.md #68):
  - Eine `storniert`e Rechnung und ein Storno-Beleg (`is_storno`) nehmen keine
    mehr an (409). Vorher stand die stornierte Rechnung danach auf `paid`.
  - **`is_full_payment` ist im Zweifel `False`.** Die Oberfläche schickt es
    immer mit; wer die API ohne das Feld ruft, erfasst eine Teilzahlung.
  - Die Zahlungsliste wird nur geschrieben, solange sie so lang ist wie
    gelesen. Sonst liest der Endpunkt neu und rechnet neu (bis zu fünfmal).
    Vorher blieb von vier gleichzeitigen Teilzahlungen eine übrig.
  - **Gutschriften erst verrechnen, dann anrechnen.** Jede wird bedingt von
    `offen` auf `verrechnet` gesetzt; greift das bei einer nicht, kommt 409,
    und die schon verrechneten gehen auf ihren alten Stand zurück. Dasselbe
    gilt, wenn die Zahlung danach scheitert. `PUT /credit-notes/{id}/settle`
    schreibt ebenfalls nur noch auf eine offene Gutschrift.
  - **Nur ein Guthaben desselben Kunden** tilgt die Rechnung (seit
    2026-09-24, AUDIT.md #89) — `None` und `""` gelten als derselbe
    „kein Kunde". Sonst 409.
- **„Gutschrift verrechnen" ist eine Zahlung.** `PUT /credit-notes/{id}/settle`
  mit `verrechnung` läuft seit 2026-09-24 (AUDIT.md #89) über denselben Weg wie
  `confirm-payment` (`_gutschriften_reservieren` + `_zahlung_buchen`): Eintrag in
  `payments` mit `amount: 0` und dem Gutschriftbetrag in `credit_amount`,
  `paid_amount` neu gerechnet, `paid`, sobald gedeckt. Vorher stand die
  Verrechnung nur an der Gutschrift — die Rechnung blieb offen und wurde
  gemahnt. Skonto und Zahlungsnotiz am Rechnungskopf bleiben dabei stehen.
  **Altbestand** aus der Zeit davor hat keinen Zahlungseintrag; er taucht im
  Dialog unter „Verrechnete Gutschriften" auf, tilgt aber nicht.
- **Der Restbetrag in `payment-info`** rechnet wie `paid_amount`: Zahlung +
  verrechnete Gutschrift + gewährter Skonto (`_getilgt`). Vorher zählte nur der
  Barbetrag, und der Dialog schlug nach einer Verrechnung den vollen Betrag
  als Zahlung vor.
- **Folge für Tests:** Belege in einem Endzustand lassen sich nicht mehr über
  die API aufräumen. `test_invoice_status_guards.py` räumt deshalb direkt über
  die Datenbank auf, gefiltert über eine eigene Laufmarke in `notes`.

### 5.6b Woher der Rechnungsbetrag kommt

Drei Stellen bauen eine Rechnung aus einem Vorgangsbeleg. Sie holen den Preis
**alle über dieselbe Funktion** — `utils/pricing.invoice_position_price(position,
menge)` (seit 2026-09-18):

| Weg | Stelle | Menge |
|---|---|---|
| Buchhaltung → „Aus Auftragsbestätigung" | `invoices.py::prefill_invoice_from_order_confirmation` | freigegebene (`effective_quantity`) |
| Buchhaltung → „Aus Lieferschein" | `invoices.py::prefill_invoice_from_delivery_note` | **versandte** (`quantity_packed`) |
| automatisch beim Warenausgang | `warehouse.py::_auto_create_outgoing_invoice` | **versandte** |

> **Welche AB-Position gilt, entscheidet die Angebots-Positionsnummer** (seit
> 2026-09-24, AUDIT.md #67), nicht die `article_id`. Die ist das **Produkt**:
> zwei Positionen desselben Produkts in verschiedenen Größen bekamen vorher
> Preis und Maße der zuletzt eingetragenen. Beide Wege aus versandter Ware
> („Aus Lieferschein" und die Auto-Rechnung) nehmen
> `helpers/confirmations.ab_position_zur_verpackung`: aus dem Wareneingang
> über `purchase_order_id` + Bestell-Positionsnummer zur Angebotsnummer, aus
> einer Lagerentnahme über die AB-Positionsnummer; Artikel- und Produkt-ID
> nur als Rückfall und **nur eindeutig** — sonst bleibt die Zeile ohne Preis
> und `positions_without_price` meldet sie. Die Menge kommt aus
> `versandte_menge` (`quantity_packed`, sonst `quantity_production`); eine
> Verpackungsposition hat kein Feld `quantity`, und Lagerware aus
> `pick-stock` stand darüber mit Menge 0 auf der Rechnung.
>
> **Je Fracht entsteht automatisch höchstens eine Rechnung** (seit 2026-09-24,
> AUDIT.md #63). Der Warenausgang hat einen Zurück-Knopf, auch von „Abgeholt"
> zurück auf „Bereit" — das ist gewollt und bleibt erlaubt. Vorher legte aber
> jeder erneute Wechsel auf `picked_up` eine weitere Rechnung an, und vier
> gleichzeitige Klicks ergaben vier. `warehouse.py::_rechnung_zur_fracht`
> reserviert die Fracht deshalb bedingt über `invoice_pending_since` (Sperre
> läuft nach fünf Minuten ab), prüft `invoice_id` an der Fracht und sucht eine
> verwaiste Rechnung mit derselben `freight_id`. **Wer eine falsche
> Auto-Rechnung ersetzen will, löscht sie:** `delete_invoice` leert den
> Verweis an der Fracht, beim nächsten „Abgeholt" entsteht eine neue. Die
> Antwort meldet eine bestehende Rechnung als `invoice_existing`, nie als
> `invoice_number` — sonst zeigte die Oberfläche „Rechnung erstellt".

> **Dieselbe Ware steht nur in einer Fracht** (seit 2026-09-24, AUDIT.md #64).
> `POST /registered-freight` reserviert jede Position einzeln und bedingt
> (`status != versendet`); bei einem Konflikt — auch einem gleichzeitigen
> zweiten Aufruf — kommt 409 mit dem Namen der Position, und schon reservierte
> Positionen gehen zurück. Vorher setzte ein `update_many` ohne Filter alles
> auf `versendet`: eine zweite Fracht über dieselbe Ware bekam einen zweiten
> Lieferschein. Scheitert nach der Reservierung Lieferschein oder Fracht,
> werden Status und Lieferschein-Verweis der Positionen zurückgesetzt und ein
> schon angelegter Lieferschein entfernt. **Nur `versendet` ist gesperrt** —
> die Oberfläche bietet ohnehin nur `fertig` an; das auch serverseitig zur
> Pflicht zu machen, wäre eine eigene Entscheidung.

```
freigegebene Variante (selected_quantity → selected_vk_per_1000)
  → sales_price_per_1000
  → price_per_1000
  → aus total_price zurückgerechnet
```

- **Erst rechnen, dann der hinterlegte Betrag** — dieselbe Reihenfolge wie in
  `calculate_item_total`. Andersherum trüge die Rechnung ein veraltetes
  `total_price` weiter, das eine spätere Mengen- oder Preisänderung längst
  überholt hat. Im Bestand betrifft das die **Mehrheit** der Belege, nicht den
  Sonderfall.
- **Das flache `price_per_1000` ist die Basisvariante**, nicht der verkaufte
  Preis. Die Freigabe legt nur `selected_quantity` fest (`ApprovalModal`) und
  schreibt den gewählten Preis nirgends zurück — absichtlich, sonst wäre der
  abgeleitete Wert eine Kopie, die veraltet. Wer den Preis liest, muss deshalb
  über die Variante gehen.
- **`sales_price_per_1000` steht vor `price_per_1000`.** Der EA-Pfad
  (`convert_purchase_inquiry_to_sales_quote`) schrieb bis 2026-11-25 den
  **Einkaufspreis** ins flache Feld und legte den VK daneben (§5.1b). Neue
  Positionen tragen den VK im flachen Feld; für alte Belege, die beide Felder
  noch tragen, muss die Reihenfolge bleiben, sonst stünde der Einkaufspreis
  auf der Kundenrechnung.
- **Das AB-PDF rechnet den Zeilenbetrag aus derselben Quelle wie den Preis**
  (`invoice_position_price`, seit 2026-11-25), nicht aus dem gespeicherten
  `total_price`. Bei Angeboten aus der Einkaufsanfrage mit Varianten stand
  dort Menge × EK; das PDF nannte bei 110 €/1000 einen Betrag zum EK und einen
  zu kleinen Gesamtbetrag. Eine abgewählte Position (`approved: false`) zählt
  wie in `calculate_item_total` nicht. Die gespeicherte AB-Summe rechnete
  schon immer über die Variante; PDF und Summe stimmen jetzt überein.
- **`unit_price` ist keine Preisquelle.** Das ist der Preis je **Stück**; als
  Rückfall hinter `price_per_1000` war er ein Faktor 1.000, und eine Rechnung
  über ein Tausendstel fällt vor dem Versand niemandem auf.
- **Preis und Betrag kommen zusammen zurück**, damit keine Aufrufstelle den
  einen aus dem anderen neu rechnet. Genau daraus entstanden die drei
  auseinandergelaufenen Formeln.
- **Die Klischeekosten müssen ins Formular durchgereicht werden**
  (`OutgoingInvoicesTab.POSITIONSFELDER`, mit `color_count` für den Faktor).
  Sie sind Teil des Nettobetrags (§5.4) und stehen auf dem PDF als eigene
  Zeile; fehlen sie an der Rechnungsposition, ist die Rechnung still um genau
  diesen Betrag niedriger als die Auftragsbestätigung. Dieselbe Feldliste gilt
  fürs Bearbeiten und für die Gutschrift.
- **Eine Position ohne Preis wird gemeldet, nicht verschwiegen.** Die
  Vorbelegung bricht nicht ab — der Preis lässt sich im Formular nachtragen.
  Der Server liefert `positions_without_price` und je Position `price_missing`;
  gebucht ist eine Rechnung nicht mehr änderbar (§5.6a), es muss also vorher
  auffallen.

> `tests/test_rechnungsbetrag.py` hält das mit einem **Sucher** fest: die
> Bausteine müssen `invoice_position_price` rufen, und keiner der drei Wege
> darf den Preis daneben holen oder eine eigene `÷ 1000 ×`-Formel enthalten.

**Die Rechnungsposition steht einmal** (seit 2026-12-09):
`routes/helpers/rechnungsentwurf.py`. Bis dahin schrieb jeder der drei Wege
seine Position von Hand, mit den Rückfällen zusammen fünfmal dieselbe
Feldliste. Die Kopien liefen auseinander.

| Baustein | benutzt von |
|---|---|
| `position_aus_ab` (freigegebene Menge) | Vorbelegung aus der AB; Rückfall der Vorbelegung aus dem Lieferschein |
| `position_aus_versand` (versandte Menge) | Vorbelegung aus dem Lieferschein **und** automatische Rechnung |
| `position_aus_lieferschein` | letzter Rückfall ohne Verpackungsposition und ohne AB |
| `kopfangaben` | beide Vorbelegungen: Laufzettel-Angaben, Referenz, Vorgangsbezug, Frachtvorschlag, Zahlungsziel |
| `lieferadresse_des_lieferscheins`, `lieferadresse_des_kunden` | Lieferadresse der Rechnung (siehe unten) |
| `skonto_angaben`, `bestellt_am` | automatische Rechnung |

- **Wer ein Feld der Ware ergänzt, trägt es in `SPEZIFIKATION` ein**, nirgends
  sonst. `tests/test_rechnungsentwurf.py` meldet jedes dieser Felder, das
  wieder wörtlich in einem der drei Wege steht.
- **Der Umbau hat kein Verhalten geändert.** Verglichen an derselben
  Datenbank, altes und neues Backend nebeneinander: jede Vorbelegung aus AB
  und Lieferschein und jede automatische Rechnung Feld für Feld gleich.
- **Die automatische Rechnung trägt, was die aus dem Lieferschein trägt**
  (seit 2026-12-09, zweiter Schritt). Bis dahin fehlten auf ihr und ihrem PDF
  fünf Angaben; sie baute eine kürzere Position und schreibt ihr Dokument
  selbst, am Weg des Formulars (`create_invoice`) vorbei:

  | fehlte | jetzt |
  |---|---|
  | Template-Werte der Position (Stanzung, Bündelung …) | über `position_aus_versand`, aus der AB-Position |
  | Skonto aus dem Zahlungsziel | `rechnungsentwurf.skonto_angaben`, dieselbe Regel wie `create_invoice` (`get_skonto_config`) |
  | Lieferschein-Nr. | aus dem Lieferschein der Fracht |
  | „Bestellt am“ | `rechnungsentwurf.bestellt_am`, das Datum der AB |
  | Zeile „Bestellmenge“ | jede Position bekommt eine ID; `bestellmengen_der_rechnung` ordnet darüber zu |

  **Ohne Skonto-Felder bot auch der Zahlungsdialog kein Skonto an**
  (`skonto_gilt` liest sie). Wer an dieser Rechnung ein weiteres Kopffeld
  braucht, das `create_invoice` setzt, muss es hier ebenfalls setzen — das
  Dokument entsteht ohne das Modell `Invoice`.
  `tests/test_auto_rechnung_vollstaendig.py` führt einen Vorgang über beide
  Wege und vergleicht.
- **Die automatische Rechnung entsteht genau wie die Vorbelegung aus dem
  Lieferschein** (seit 2026-12-09, dritter Schritt, Entscheidung des
  Nutzers): `position_aus_versand`, sonst `position_aus_ab`, danach
  `invoices.positionen_abschliessen` (Beschreibung, Artikelnummer). Ihre
  eigene Form gibt es nicht mehr — die Spezifikation kam zuerst aus der
  Angebotsposition, Artikelnummer und Name nach eigener Regel, dazu `unit`
  und `unit_price`. Maßgeblich ist die **AB-Position**; auch die
  Kunden-Artikelnummer kommt nur noch von dort, nicht mehr ersatzweise aus
  dem Angebot. `test_automatische_rechnung_hat_keine_eigene_form_mehr` meldet
  eine Rückkehr.
- **Schmückungen stehen auf keiner Rechnung** (Entscheidung des Nutzers,
  2026-12-09). Das Formular kannte `decorations` nie; nur die automatische
  Rechnung übernahm sie von der Angebotsposition.
- **Die Lieferadresse der Rechnung** folgt der Regel des Lieferschein-PDFs
  (`logistics._lieferschein_empfaenger`): die Anschrift des Lieferscheins;
  trägt er keine (eine Fracht ohne Lieferadresse), die erste Lieferadresse
  des Kunden, sonst seine Rechnungsanschrift. Gilt für die Vorbelegung aus
  dem Lieferschein und die automatische Rechnung. Vorher schrieb die
  Vorbelegung dann wörtlich „None None“ als Lieferort, und die automatische
  Rechnung setzte die Felder nicht (das PDF lud die Adresse nach).
- **Rechnungen von vor dem 2026-12-09 bleiben, wie sie sind.** Eine
  Migration gibt es nicht; ein gebuchter Beleg ist ohnehin unveränderlich
  (§5.6a).
- Beschreibung und Artikelnummer je Position setzt
  `invoices.positionen_abschliessen` für alle drei Wege.

**Der Vorgangsbezug muss mit** (seit 2026-09-18). `order_confirmation_id`,
`order_confirmation_number`, `sales_quote_id`, `quote_number`, `order_number`,
`customer_name` und `freight_id` gehören an die Rechnung — im Formular als
**eine** Liste (`OutgoingInvoicesTab.VORGANGSBEZUG`), die Vorbelegung **und**
Bearbeiten durchläuft. Ein Feld, das nur die Vorbelegung setzt, ist beim ersten
Speichern wieder weg.

- **Ohne `sales_quote_id` gibt es keinen Laufzettel** (§5.13) — er wird
  ausschließlich darüber gefunden. Das war bis 2026-09-18 auf jeder über das
  Formular angelegten Rechnung der Fall.
- **`customer_name` ist kein Zierfeld:** die Übersicht sucht darüber
  (`such_filter`). PDF und DATEV laden den Kunden über die ID und brauchen es
  nicht — die Suche schon.
- **`InvoiceCreate` nahm diese Felder an und `create_invoice` speicherte sie
  nicht.** Ein Schema, das etwas entgegennimmt und still verwirft, ist
  schlimmer als eines, das es ablehnt. `tests/test_rechnung_vorgangsbezug.py`
  hält jedes angenommene Feld gegen den Konstruktoraufruf.
- **`payment_terms` kommt aus dem Kundenstamm**, nicht aus der Vorgabe des
  Formulars. Daraus rechnen sich Fälligkeit **und** Skontofrist; vorher galt
  immer `net_30`. Die automatische Rechnung schreibt `payment_terms` **und**
  `payment_terms_days` — stünde nur der zweite im Dokument, gäbe das Modell
  beim Lesen wieder `net_30` zurück.
  **Die Tage stehen einmal**, in `helpers/business.ZAHLUNGSZIEL_TAGE`
  (`calculate_due_date`, die automatische Rechnung über `zahlungsziel_tage`,
  die AB über `zahlungsart_text`), der Skonto in `get_skonto_config`.
  **Vorkasse** ist seit 2026-10-21 ein eigenes Zahlungsziel
  (`PaymentTerms.PREPAYMENT` = `"prepayment"`, Anzeige „Vorkasse“): 0 Tage,
  fällig mit dem Rechnungsdatum, kein Skonto und keine Skontofrist. Wählbar
  im Kundenstamm (`CustomerSettingsSection`), beim Lieferanten, auf der
  Detailseite von Angebot und AB (`shared/DeliveryAddressBlock`) und im
  Rechnungsformular (`InvoiceFormModal.paymentTermsOptions`); der Laufzettel
  belegt daraus „Vorkasse“ vor. DATEV-Debitorenliste und ZUGFeRD-XML führen
  den Schlüssel wie die übrigen roh.

> **Der Klartextname eines Kunden steht in `utils/format.kunden_anzeige`.**
> Ein Kunde hat kein Feld `name` (§5.1a). `routes/datev._customer_label` ruft
> denselben Helfer, nur nie leer — im Buchungsstapel muss dort etwas stehen.
> Und auch kein `company_name` — das hat nur die eigene Firma
> (`company_settings`). Überfälligenliste, Mahnung und Provisionsabrechnung
> lasen es bis 2026-09-24 trotzdem (AUDIT.md #130) und zeigten beim
> Firmenkunden die Ansprechperson statt der Firma; die Mahnung ging so an eine
> Privatperson. `tests/test_firmenkunde_mit_namen.py` sucht in allen Routen
> nach `customer….get("company_name")`.

**Die Frachtkosten werden berechnet** (seit 2026-09-18). `transport_costs` ist
ein **Belegfeld**, keine Position — es gehört zur Lieferung, nicht zu einer
einzelnen Ware. Deshalb steht es als Parameter an `document_lines` und
`document_totals` und nicht in `items`.

- **Fracht ist eine Nebenleistung** und teilt umsatzsteuerlich das Schicksal der
  Hauptleistung. Tragen die Positionen verschiedene Sätze, teilt
  `pricing.transport_lines` den Betrag im **Verhältnis der Nettobeträge** auf —
  eine Zeile je Satz. Der Rundungsrest landet bei der größten Gruppe, damit die
  Zeilensumme den Belegbetrag cent-genau trifft; sonst wäre die ZUGFeRD-XML
  nicht mehr rechenbar. Negative Fracht gibt es nur am Storno, gespiegelt
  aufgeteilt (§5.6e).
- **Als Belegzeile, nicht als Kopfbetrag.** Über `document_lines` läuft sie
  automatisch in Summen, Rechnungsliste, ZUGFeRD-XML und DATEV. Das PDF baut
  seine Zeilen selbst und ruft denselben Helfer — beide müssen auf den Cent
  dieselben Zahlen zeigen (§5.6).
- **Sie kommt aus der Auftragsbestätigung, nicht aus dem Frachtsatz.** Am
  Frachtsatz steht, was der Spediteur kostet; berechnet wird, was mit dem Kunden
  vereinbart wurde.
- **Die Gutschrift führt sie ebenfalls** (`CreditNote`, `CreditNoteCreate`) —
  sonst schriebe eine Vollgutschrift weniger gut, als die Rechnung gefordert
  hat, und die Differenz bliebe als Restforderung.

- **Angebot und Auftragsbestätigung rechnen sie mit** (seit 2026-09-18).
  `recalculate_totals` nimmt sie als Parameter, alle zehn Aufrufer in
  `sales.py`/`purchase.py` reichen sie durch. Auf dem AB-PDF steht sie als
  **Position in der Artikeltabelle**, nicht neben der Summe; vorher stand sie
  dort zwischen Steuer und Gesamtbetrag, ohne addiert zu werden — der
  gedruckte Beleg ging sichtbar nicht auf. Das **Angebots-PDF** führt seit
  2026-10-21 weder Frachtzeile noch Summen, sondern Versandkosten je
  Stückzahl aus dem Transportrechner (§5.5i); der Betrag am Beleg bleibt.
  **Die Rechnerdaten sind ungeprüft** — `transport_calculation_data` ist ein
  freies dict und über `PUT /sales-quotes/{id}` beschreibbar. Das Angebots-PDF
  escaped deshalb jeden Text und liest Beträge tolerant (`pdf_service._preis`,
  seit 2026-09-25, AUDIT.md #74). Vorher ließ ein `<style>` im
  Kombinationsnamen die ganze Positionstabelle aus dem PDF verschwinden, und
  ein Text als Warenwert war ein 500.
- **Die AB rechnet beim Lesen nicht nach**, anders als das Angebot: ihr
  gespeicherter Betrag ist der angezeigte. Wer auf der Detailseite Positionen
  ändert, muss die Fracht deshalb mitführen — `OrderConfirmationDetailPage`
  bündelt seine drei Rechenstellen dafür in einer Funktion.

> **Frei Haus: `transport_costs` ist nicht der berechenbare Betrag.** Erreicht
> der **Warenwert des Auftrags** die Freigrenze
> (`business_rules.parcel_shipping.free_shipping_threshold`, Vorgabe 900 €),
> liefert das Haus frei — das Feld bleibt trotzdem gesetzt, denn es ist, was der
> Spediteur nimmt. Gefragt wird **immer** `utils/pricing.frachtbetrag` bzw.
> `helpers.belegfracht` (lädt die Grenze dazu). Die Regel stand bis 2026-09-18
> als einzige Fassung im AB-Template und wirkte damit nur auf die Anzeige eines
> einzigen Dokuments.
>
> **Eine Regel für alles** (seit 2026-11-26, Entscheidung des Betreibers):
> `utils/pricing.auftrag_warenwert` / `auftrag_frei_haus`. Dieselbe Regel
> sagt den Liefertext und die Zellen „Versandkosten“ des Angebots-PDFs
> (§5.5i) und den berechneten Betrag. Vorher prüfte die Berechnung nur die
> **gewählte** Transportkombination: 3 × 400 € mit einzeln gewählten
> Kombinationen hießen im Angebot „Frei Haus“, AB und Rechnung berechneten
> 255 €. Die alte Kombinationsregel gibt es nicht mehr, auch nicht als
> Rückfall – sie widerspräche dem Satz im Angebot.
>
> - **Warenwert:** Summe über alle Positionen, abgewählte (`approved: false`)
>   nicht, Lagerware schon. Je Position eine Menge, ihr Wert aus der
>   Einzelkombination des Rechners (`wert_eur`), sonst VK × Menge
>   (`transport_kombinationen.virtuelle_positionen`). Ein Wert ≤ 0 oder nicht
>   bestimmbar, keine Position, keine Menge: unfrei.
>   Mit Preiszeilen gilt je Menge die Zeile der **Hauptauswahl**
>   (`preiszeilen.hauptzeile_je_menge`: nur angebotene, die zur angebotenen
>   Spezifikation passende, sonst die erste angebotene der Menge; seit
>   2026-11-27). Vorher die erste Zeile der Menge – für Altbestand
>   dieselbe, außer nach der Freigabe einer Material-Alternative: dann
>   zählt jetzt deren VK, wie in Summe und Rechnung.
> - **Welche Menge:**
>
>   | Beleg | Menge je Position |
>   |---|---|
>   | Angebot vor der Freigabe | die **kleinste** angebotene (Menge, Staffeln, Varianten) |
>   | Angebot nach der Freigabe | `selected_quantity` |
>   | AB (`bestaetigt=True`) | ihre `quantity` (= freigegebene Menge, §5.5e) |
>   | Rechnung | **die der AB** – der Wert des Auftrags, nicht der gelieferten Teilmenge |
>
> - **Die Rechnung rechnet nicht selbst**: beide Vorbelegungen und die
>   automatische Rechnung schreiben `transport_costs` aus
>   `helpers/pricing.rechnungsfracht(db, ab)` (= `belegfracht(…,
>   bestaetigt=True)`, siehe unten); Summen, PDF, ZUGFeRD, DATEV,
>   Rechnungsliste und Gutschrift lesen danach den gespeicherten Betrag. Eine
>   frei angelegte Rechnung ohne AB behält den eingetippten Betrag (wie
>   bisher).
> - **Fracht nur einmal je Auftrag** (seit 2026-11-26, Entscheidung des
>   Betreibers). Wird ein Auftrag in mehreren Lieferungen berechnet, steht
>   die Fracht nur auf der **ersten** Rechnung; vorher trug jede sie
>   (600 € in zwei Lieferungen → zweimal 85 €). `rechnungsfracht` gibt
>   `(betrag, schon_berechnet)`:
>   - **derselbe Auftrag:** dieselbe AB (`order_confirmation_id`); eine
>     Rechnung ganz **ohne** AB-Bezug zählt über dasselbe Angebot
>     (`sales_quote_id`). Seit 2026-11-26 gibt es eine AB je Angebot (§5.5e)
>     – mehrere Lieferanten sind ein Auftrag, Frei Haus entscheidet die
>     Summe des Angebots, `transport_costs` steht einmal. Nur Bestand mit
>     zwei ABs je Angebot bleibt zwei Aufträge (`pruefe_abs_je_angebot`).
>   - **schon berechnet** (`fracht_schon_berechnet`): eine andere
>     Ausgangsrechnung mit `transport_costs > 0`, **auch ein Entwurf**. Nicht
>     zählen `status: storniert` und der Stornobeleg (`is_storno`) – nach
>     einem Storno trägt die nächste Rechnung die Fracht wieder. Eine
>     Gutschrift (`credit_notes`) ändert nichts (eine Gutschrift über die
>     Fracht ist ein Erlass). Vorkasse und Schlussrechnung: die
>     Schlussrechnung übernimmt die Fracht der Vorkasse-Rechnung unverändert
>     und zieht die Vorauszahlung ab (§5.6a) – das ist dieselbe Fracht, kein
>     zweites Mal; eine spätere Lieferungsrechnung sieht die Vorkasse-Rechnung
>     als „schon berechnet“.
>   - **Vorbelegung** (beide Wege): ein Vorschlag – dann `transport_costs: 0`
>     und `fracht_bereits_berechnet: {invoice_id, invoice_number, betrag}`;
>     das Formular (`InvoiceFormModal`) zeigt „Fracht wurde bereits auf AR-…
>     berechnet (… €).“, schickt den Hinweis aber nicht mit.
>   - **Automatische Rechnung** (`warehouse._auto_create_outgoing_invoice`):
>     schreibt 0. Prüfen und Anlegen laufen unter `fracht_sperre` je AB
>     (`order_confirmations.fracht_rechnung_sperre`, kein Modellfeld, 30 s
>     Verfall, wie `ab_anlage_sperre`); wer sie nach 5 s nicht bekommt,
>     schreibt **keine** Fracht – lieber einmal zu wenig (der Entwurf lässt
>     sich ergänzen) als zweimal beim Kunden. Zwei gleichzeitige
>     Vorbelegungen sperren nicht: sie sind Vorschläge, das Anlegen
>     (`POST /invoices`) prüft nichts.
>   - `tests/test_fracht_einmal_je_auftrag.py` (zwei Lieferungen,
>     gleichzeitig abgeholt, beide Vorbelegungen, Storno, über der Grenze,
>     Rechnung ohne Auftragsbezug), Vitest `accounting/frachtHinweis.test.jsx`.
> - **Leser** (alle über `frachtbetrag`): `recalculate_totals` an Anlage,
>   Liste, Detail, neuer Position und Freigabe des Angebots (`sales.py`),
>   Angebot → AB (`convert-to-confirmation`, über die Positionen der AB),
>   „Bestellt“ → AB (`purchase.py`, über die Positionen der AB), AB-PDF
>   (Frachtzeile und Hinweis „Frei Haus“), Lieferschein-PDF
>   (`logistics.py`), Laufzettel (`laufzettel_pdf`), beide
>   Rechnungs-Vorbelegungen (`invoices.py`), automatische Rechnung
>   (`warehouse.py`). Im Browser `quoteTotals.frachtbetrag` (Detailseite,
>   `QuoteItemCard`, Freigabe-Dialog, AB-Detailseite mit `{ bestaetigt: true }`)
>   – immer **mit den geänderten Positionen**, und der Transportrechner
>   zeigt bei freiem Auftrag „Frei Haus“ an jeder Kombination.
> - **Bestand:** keine Migration. Das Angebot rechnet beim Lesen neu; die
>   **AB nicht** – ihre gespeicherte Summe gilt, bis sie gespeichert wird,
>   während neue Rechnungen zu ihr schon nach der neuen Regel entstehen.
>   `python -m scripts.pruefe_frei_haus` (liest nur) nennt die Belege, bei
>   denen alte und neue Regel verschieden entscheiden.
> - `tests/test_fracht_nach_summe.py` (Regel, Spiegel über Node, HTML, API
>   samt AB-PDF, Vorbelegungen, automatischer Rechnung und ZUGFeRD).
>
> **Das Kundenkennzeichen `frei_haus` zählt hier nicht.** Es ist ein Hinweis
> fürs Lager (Laufzettel, Fracht-Badge) und war noch nie eine Preisregel.

> **Der Steuersatz der Rechnungsposition ist hartcodiert 19,0** — seit
> 2026-12-09 an einer Stelle (`rechnungsentwurf.STEUERSATZ`), vorher an sechs
> in `invoices.py` und `warehouse.py`. Das Angebot führt `tax_rate` nur
> auf **Belegebene** (`QuoteItem` hat kein solches Feld); ein Beleg mit 7 % käme
> auf der Rechnung trotzdem mit 19 % an. Die Frachtaufteilung ist auf gemischte
> Sätze vorbereitet, der Fall entsteht heute nur nicht.

> **`color_count` ist ein Optionswert, keine Zahl** — in allen Modellen
> `Optional[str]`. Die Farbanzahl kommt aus Einstellungen → Produkt und darf
> ein Kürzel sein („fz", „fz2"); `resolve_cliche_multiplier` schlägt über
> `str(color_count)` nach. `models/invoice.py` führte sie bis 2026-09-18 als
> `int`, und weil die Rechnungsliste an einem `response_model` hängt, fiel
> jeder Beleg mit einem Kürzel **stumm** aus der Antwort — angelegt, aber
> unsichtbar. `tests/test_farbanzahl_typ.py` geht alle Modelle durch.
>
> **Was die Liste nicht lesen kann, meldet sie.** `X-Unreadable-Count` und
> `X-Unreadable` stehen im Kopf der Antwort (und in `expose_headers`), die
> Oberfläche sagt es weiter. Ein Platzhalter in der Liste geht nicht — das
> `response_model` ließe die *ganze* Liste mit 500 scheitern —, aber ein
> lautloser Ausfall ist keine Lösung: gesucht wird sonst nichts, weil niemand
> den fehlenden Beleg vermisst (AUDIT.md #33).

### 5.6c Mahnlauf je Kunde

Seit 2026-10-20. Gemahnt wird je Kunde: **ein Brief** über alle Rechnungen,
die gemahnt werden, nach den Mustern der Betreiberin („Zahlungserinnerung KD
6507“, „Mahnung KD 7106“). Vorher war eine Mahnung ein Brief je Rechnung, mit
Mahngebühr und Verzugszinsen.

**Lauf und Mahnung.** Der Lauf (`dunning_runs`: `customer_id`,
`customer_name`, `dunning_ids`, `invoice_ids`, `run_date`, `payment_deadline`,
`level`, `created_by`, `created_at`) bündelt; je Rechnung entsteht weiter eine
Mahnung (`dunning_processes`) mit eigener Stufe und MH-Nummer, verknüpft über
`dunning_run_id`. Der Lauf hat **keine eigene Belegnummer** (die Muster tragen
keine).

| Endpunkt | |
|---|---|
| `POST /dunning-runs` | Rumpf `{customer_id, invoice_ids?}`; legt den Lauf an |
| `GET /dunning-runs` | Liste, neueste zuerst, `?customer_id=`, Kappung wie §5.10; je Lauf `invoice_numbers` |
| `GET /dunning-runs/{id}` | Lauf samt `dunnings` |
| `GET /dunning-runs/{id}/pdf` | der Brief, `inline` |
| `GET /dunning-processes/{id}/pdf` | gehört die Mahnung zu einem Lauf, **dessen** Brief; sonst derselbe Brief mit genau dieser Rechnung (Altbestand, Einzel-Endpunkt) |

Alle am Router `dunning.py` (bis 2026-12-10 `invoices.py`), Modul
`accounting`.

**Was `POST /dunning-runs` mahnt** (`dunning.create_dunning_run`):
- Ohne `invoice_ids` alle Rechnungen des Kunden aus `_ueberfaellig_filter`
  (`sent`/`overdue`, fällig vor jetzt, kein Storno-Beleg – dieselbe Regel wie
  Arbeitsliste und Zusammenfassung) mit offenem Betrag und einer nächsten
  Stufe. Ein Endstand (§5.6a) kommt nie hinein.
- Mit `invoice_ids` genau diese; ist eine nicht mahnbar (bezahlt, nicht
  überfällig, alle Stufen durch, anderer Kunde), **400 mit ihrer Nummer** statt
  sie still wegzulassen. `[]` ist ein 400, kein Kunde 404, keine mahnbare
  Rechnung 400. IDs über `as_id`/`as_ids`.
- Je Rechnung die nächste Stufe über `_naechste_stufe` (= `_get_next_dunning_level`,
  dazu Ende bei „Rechtliche Schritte“, die nur der Einzel-Endpunkt setzt). Die
  Arbeitsliste nutzt dieselbe Funktion, sonst böte der Dialog an, was der Lauf
  ablehnt.
- **Kein 6-Tage-Intervall** wie beim Einzel-Endpunkt: der Lauf entscheidet der
  Mensch. Der Dialog fragt nach, wenn die Frist der letzten Mahnung noch läuft
  (`can_create_dunning` falsch). **Wiederholungsschutz:** wurde eine der
  Rechnungen vor weniger als 60 s gemahnt (`MAHNLAUF_WIEDERHOLSCHUTZ`), 409 –
  ein Doppelklick legte sonst sofort Stufe 2 an. Je Kunde läuft ein Lauf zur
  Zeit (`asyncio.Lock` im Prozess, `--workers 1` wie §5.8).
- Mahnung mit `dunning_fee = 0`, `interest_amount = 0`, `days_overdue` = Tage
  seit dem **Rechnungsdatum** zum Datum des Laufs (deutsche Kalendertage; so
  zählen die Muster des Betreibers „Tage offen“; die Arbeitsliste nennt das
  `days_open` und `days_overdue` dort ab Fälligkeit), `due_amount` =
  Brutto (`invoice_gross`) minus `paid_amount`, dazu `paid_amount` als Stand
  beim Anlegen, `payment_deadline` und `created_by` (ID). Die Rechnung geht von
  `sent` auf `overdue`, bedingt (eine zwischendurch gebuchte Zahlung bleibt).
- **MH-Nummern erst nach allen Prüfungen** (§5.3); erst die Mahnungen, dann
  der Lauf – scheitert der letzte Schritt, fällt das PDF der Mahnungen auf den
  Einzelbrief zurück.

**Stufen als Zahl** (`models/enums.DUNNING_LEVEL_NUMBER`, einmal):
Zahlungserinnerung 1, 1. Mahnung 2, 2. Mahnung 3, Letzte Mahnung 4,
Rechtliche Schritte 5. `level` am Lauf ist die höchste Stufe darin. Die
Oberfläche zeigt weiter die Beschriftungen (`accounting/dunning/mahnlauf.LEVEL_LABELS`).

**Frist** = `run_date` + `DUNNING_INTERVAL_DAYS` (6), beim Anlegen am Lauf und
an jeder Mahnung gespeichert. `run_date` ist der deutsche Kalendertag,
gespeichert 00:00 UTC (`utils/liefertermine.als_speicherdatum`). Die
Arbeitsliste liefert je Zeile `run_payment_deadline` für den Hinweis im
Dialog – die Regel steht nicht im Browser.

**Der Brief** (`services/templates/dunning.py`, die einzige Vorlage;
`PDFService.generate_dunning_html(kontext)`, Kontext aus
`dunning._mahnbrief_kontext`):
- Logo rechts oben, unterstrichene Absenderzeile „Firmenname / Straße • PLZ
  Ort“ (Firmenname in der Markenfarbe), Rechnungsanschrift des Kunden (Land
  nur außerhalb Deutschlands, `utils/tax.country_code`), rechts „Ort, Datum“,
  Titel, Brieftext, „**Kontoauszug** Konto : Kundennummer“, Tabelle,
  Zahlungsaufforderung (fett), Gruß, Unterschrift, Fußzeile.
- **Die Texte stehen einmal**, in `TEXTE` je Stufe; Stufe 1 und 2 wörtlich aus
  den Mustern, Stufe 3 = Stufe 2, Stufe 4 „LETZTE MAHNUNG“ und 5 „MAHNUNG –
  RECHTLICHE SCHRITTE“ mit dem Aufbau von 2 und je einem Satz nach der
  Zahlungsaufforderung (der Betreiberin zur Prüfung vorgelegt). Nicht ohne
  Rücksprache umformulieren.
- Stufe 1: Spalten Datum, Beleg-Nr., Netto, MwSt, Brutto, Tage offen,
  Mahnstufe; ab Stufe 2 ohne Netto und MwSt. Bei gemischten Stufen gelten
  Titel, Text und Tabellenform der **höchsten**, die Spalte „Mahnstufe“ zeigt je
  Zeile ihre eigene.
- Netto/MwSt/Brutto je Rechnung aus `helpers/betraege.invoice_totals`, nie
  selbst gerechnet (§7). „Tage offen“ und „bereits gezahlt“ von der Mahnung
  (Stand beim Anlegen; Altbestand ohne `paid_amount` nimmt den der Rechnung):
  der Brief ändert sich beim erneuten Öffnen nicht. Summenzeile fett; bei einer
  Teilzahlung dazu „abzüglich bereits gezahlt“ und „Offener Betrag“.
- Beträge deutsch **ohne Währungszeichen** (`number_de`, „10.361,37“).
- **Keine Mahngebühr, keine Verzugszinsen.** `DUNNING_FEE_MAP` und die
  Zinsrechnung bleiben am Einzel-Endpunkt `POST /dunning-processes` für
  Altaufrufer; die Oberfläche benutzt ihn nicht mehr und zeigt keine Gebühr.
- **Unterschrift:** fett „Firmenname Rechtsform“ (`company_info["name"]`),
  darunter der anlegende Zugang als „Frau N. Okuslu“
  (`dunning.unterzeichner_text`: Anrede, Initial, Nachname; ohne Anrede „Vorname
  Nachname“). Aufgelöst beim Lesen über `created_by` (§5.11), Altbestand auch
  über die E-Mail-Adresse.
- **Fußzeile** dreispaltig, nur gesetzte Zeilen: Geschäftsführer, E Mail,
  Handelsregister | Tel., Fax, IBAN, BIC/Swift | Bankverbindung, USt-Id-Nr.
  (`vat_id`, sonst `tax_number`). Keine Kundenbetreuung, kein KTO/BLZ. Als
  Running Element im Seitenrand (`position: running(fuss)`).
- Alles escaped (Kunde, Anschrift, Belegnummer, Unterzeichner in der Vorlage,
  Firmendaten in `set_company_info`). Notizen stehen nicht im Brief.

**Anrede am Zugang.** `User.salutation` (`models/common.Anrede`: frau, herr,
keine), gesetzt **nur** über `PATCH /users/me` (`auth._anrede_eingabe`: Groß/
klein egal, leer → `None`, sonst 422) – nicht in `UserUpdate`, nicht im
Mitarbeiterformular. Profilseite: Auswahl „Anrede“ (– / Frau / Herr) über der
E-Mail-Signatur. `loeschen.mitarbeiter_pseudonym` leert sie, die Auskunft gibt
`users` ohnehin ganz heraus.

**Daten.** `dunning_runs` steht in `auskunft.KUNDE` (`customer_id`) und
`MITARBEITER` (`created_by`, nur Belegkopf) und in `collections_to_clear`.
Eine Rechnung mit Lauf ist nicht löschbar, weil schon ihre Mahnung
`folgebelege_der_rechnung` sperrt. Kein Mailversand der Mahnung – es gibt
keinen.

**Oberfläche** (Buchhaltung → Mahnwesen, `accounting/DunningTab.js`): die
überfälligen Rechnungen nach Kunde gruppiert (`dunning/mahnlauf.gruppiereNachKunde`,
die Gruppe steht dort, wo ihre erste Rechnung in der Sortierung landet, §5.1a),
je Kunde „Mahnlauf starten“. Der Dialog (`dunning/DunningRunModal.jsx`) hakt
alle mahnbaren Rechnungen vor (Nummer, Datum, Brutto, Tage offen, nächste
Stufe, Frist als Hinweis), fragt per `useConfirm`, wenn eine letzte Frist noch
läuft, und öffnet nach dem Anlegen den Brief im neuen Tab. Der Knopf an einer
Zeile (`create-dunning-btn-<id>`) öffnet denselben Dialog mit nur dieser
Rechnung; der alte Einzeldialog mit Stufe und Gebühr ist weg. Darunter die
Mahnläufe je Kunde (`dunning/DunningRunsList.jsx`: Datum, Stufe, Rechnungen,
PDF).

Tests: `tests/test_mahnlauf.py` (Vorlage je Stufe, Texte, Spalten, Summen,
Teilzahlung, Signatur, Fußzeile, Escaping; API: Anlage, Frist, PDF, Stufe 2,
Wiederholungsschutz, bezahlte Rechnung, Absagen, Altbestand, Anrede im
Profil), `test_pdf_escaping::test_mahnung`, `test_belegbetraege`,
`accounting/DunningTab.test.jsx`, `accounting/dunning/*.test.*`,
`settings/ProfilePage.test.jsx`.

### 5.6d Gutschrift-PDF „Rechnungskorrektur“

Seit 2026-10-20 folgt `GET /api/credit-notes/{id}/pdf` dem Muster der
Betreiberin („RG 475995 KD 7050“). Vorher war die Gutschrift ein eigenes
grünes Layout ohne Spezifikation, mit dem rohen Schlüssel „cancellation“ als
Grund und positiven Beträgen. Vorlage `services/templates/credit_note.py`,
gebaut von `PDFService.generate_credit_note_html(credit_note, kunde, kontext)`;
den Kontext lädt `routes/invoices._gutschrift_kontext` (die Rechnung der
Gutschrift und die Produkte der Positionen in einem `$in`). Die ZUGFeRD-Hülle
(TypeCode 381, §5.6) ist unverändert, nur das HTML ist neu. Einen Mailversand
der Gutschrift gibt es nicht.

**Aufbau wie die Rechnung:** Logo rechts oben (Running Element, auf jeder
Seite), unterstrichene Absenderzeile „Firma / Straße • PLZ Ort“ (Firmenname
in der Markenfarbe), Rechnungsanschrift des Kunden (`_format_customer` wie die
Rechnung), „RECHNUNGSKORREKTUR“ und drei umrandete Kästen
(`services/templates/kaesten.py`, gemeinsam mit dem Lieferschein):

| Kasten | Inhalt |
|---|---|
| 1 | Gutschrifts-Nr., Gutschrift-Datum (`credit_date`, sonst `created_at`) |
| 2 | mittig „zu unserer Rechnung“, darunter „{Rechnungsnummer} v. {Rechnungsdatum}“ |
| 3 | Kunden-Nr. (`customer_number`), USt-Nr. (`vat_id`, sonst `tax_number` des Kunden) |

Tabelle Pos. / Menge / Artikelbezeichnung / Preis/1.000 / Gesamtpreis im
`thead` (wiederholt sich je Seite). Die Bezeichnung je Position:

1. „Gutschrift zu unserer Rechnung {Nr} v. {Datum}“
2. Produktname (fett), darunter die Zeile „Art.-Nr. …“ (`article_number`, für
   Altbestand von der Rechnungsposition; seit 2026-10-22 statt einer eigenen
   Spalte, §7), die Spezifikation **wie auf der Rechnung** (`_build_item_specs`,
   deutsch, mit Template-Werten, `include_weight=False`) und „Bestellmenge:
   N Stück“ aus der AB-Position (siehe unten) – nicht die Menge der
   Rechnungsposition, die ist bei Rechnungen aus Lieferschein und Warenausgang
   die gelieferte
3. „Liefermenge laut Rechnung“ und „tatsächliche Liefermenge“ – nur wenn
   beide gesetzt sind
4. „Ihre Art.-Nr.: {Kunden-Artikelnummer}“ – nur wenn gesetzt (bis 2026-10-22
   „Art.Nr.: …“; daneben steht seitdem unsere Nummer „Art.-Nr. …“ unter dem
   Namen, §7)
5. „Nettogewicht/1.000 Stück“ (`weight_per_1000`, `masszahl`) und
   „Warennummer“ (`customs_tariff_number` des Produkts)

Keine Chargennummer. Klischee- und Frachtzeile wie bisher als eigene
Positionen. Darunter die freie Begründung (`reason_description`), dann das
Seitenende: „Das Leistungsdatum entspricht dem Rechnungsdatum.“, „Lieferung:“
(`delivery_terms` der Rechnung, leer „------------“), „Zahlungsart:“ aus
`settlement_type` („Zur Verrechnung“ / „Auszahlung“, leer ebenfalls der
Strich), AGB-Satz und Eigentumsvorbehalt, rechts Nettobetrag, die
Steuergruppen wie auf der Rechnung (samt Befreiungshinweis) und „Endbetrag“
fett mit Doppellinie. Fußzeile: die der Rechnung
(`services/templates/invoice.fusszeile`, keine zweite Variante), als Running
Element im Seitenrand. Sie ist die gemeinsame Fußzeile von Rechnung,
Gutschrift, Storno, AB, Angebot und seit 2026-10-26 der Bestellung; nur die
Bestellung übergibt `sprache` (§5.5g), ohne den Parameter bleibt die Ausgabe
zeichengleich deutsch (`tests/test_fusszeile_sprache.py`). Alles escaped.

- **Kein Grund auf dem PDF.** `reason` (cancellation, return …) steht nur in
  der Oberfläche, in Worten (`CreditNotesTab.reasonLabels`).
- **Negativ nur in der Anzeige.** Gespeichert bleiben Mengen und Beträge
  positiv – die ZUGFeRD-Gutschrift führt sie so. Erst die Vorlage setzt das
  Minus (`credit_note.minus_betrag`, `minus_menge`): Menge („-200“, in Stück),
  Gesamtpreis, Nettobetrag, MwSt und Endbetrag; der Preis je 1.000 bleibt
  positiv. Beträge mit „EUR“ wie auf der Rechnung (`money_de`), null ohne
  Vorzeichen. Zeilen über `invoice_line_amounts`/`transport_lines`, Summen
  über `utils/tax` – dieselben Stellen wie die XML, nie selbst gerechnet.
- **Bestellmenge aus der AB.** Die Gutschriftsposition trägt die
  gutgeschriebene Menge; ihre Rechnungsposition findet das PDF über
  `invoice_item_id`, den der Dialog setzt (zeigt er ins Leere: keine
  Bestellmenge). Altbestand ohne Verweis: nur eine eindeutige Position mit
  gleichem Produktnamen und gleicher Artikelnummer. Die Beschreibung darf
  dort Spezifikation, Gewicht und Kunden-Artikelnummer nachschlagen (der alte
  Dialog kopierte nur Name, Menge und Preis), die Beträge nie.
  Die Menge selbst liefert `helpers/confirmations.bestellmengen_der_rechnung(db,
  rechnung)` → ``{invoice_item_id: Menge}`` (im Kontext als `bestellmengen`):
  AB der Rechnung (`order_confirmation_id`), ohne sie das Angebot
  (`sales_quote_id`); je Rechnungsposition die Vorgangsposition über
  `quote_position_number`, sonst `position_number`, sonst die `article_id`,
  jeweils nur eindeutig; Menge über `effective_quantity` (freigegebene
  Staffel). Keine Zuordnung → keine Zeile, **kein** Rückfall auf die
  Rechnungsmenge. Seit 2026-10-20 tragen Rechnungspositionen
  `quote_position_number` (§5.6e); Rechnungen von davor nicht, dort greift
  die `article_id`, und zwei Positionen desselben Produkts bekommen keine
  Bestellmenge. Der Helfer dient auch der Storno-Rechnung (§5.6e), deshalb
  nicht im `pdf_service`.

**Positionsmodell der Gutschrift** `CreditNoteItem(InvoiceItem)` bzw.
`CreditNoteItemCreate(InvoiceItemCreate)` in `models/invoice.py` – die Rechnung
bekommt die Felder nicht:

| Feld | Regel |
|---|---|
| `invoiced_quantity` „Liefermenge laut Rechnung“ | ganze Zahl ≥ 0, optional (`liefermenge`): leer → `None`, Ziffern als Text gelten, Kommazahl, negativ, Wahrheitswert oder sonstiger Text → 422 |
| `actual_quantity` „tatsächliche Liefermenge“ | dito |
| `invoice_item_id` | Verweis auf die Rechnungsposition, nur gespeichert |

**Dialog** (`accounting/modals/CreditNoteModal.js`): die Positionen baut
`modals/gutschriftPositionen.gutschriftPosition` aus der Rechnung über
`OutgoingInvoicesTab.POSITIONSFELDER` (dieselbe Liste wie das
Rechnungsformular, samt Spezifikation, Template-Werten, Produkt und
Kunden-Artikelnummer) plus Verweis. Je Position „Liefermenge laut Rechnung“
(vorbelegt mit der Menge der Rechnungsposition, wenn sie ganzzahlig ist) und
„tatsächliche Liefermenge“ (leer). Sind beide gefüllt, schlägt der Dialog die
Differenz als Menge vor (nie negativ, höchstens die Menge der
Rechnungsposition); änderbar bleibt sie. Leere Felder gehen als `null`
(`gutschriftNutzlast`). Die Höchstmenge je Zeile hängt am Verweis, nicht mehr
an der Stelle in der Liste – nach dem Entfernen einer Zeile verrutschte sie.

**Kunden-Artikelnummer bis zur Rechnungsposition** (§5.15):
`customer_article_number` steht an `InvoiceItem`/`InvoiceItemCreate` (Prüfung
wie an der Angebotsposition, `models/sales.kunden_artikelnummer`). Die beiden
Vorbelegungen übernehmen sie aus der AB-Position, die automatische Rechnung
(`warehouse._kunden_artikelnummer`) aus der AB-Position vor der
Angebotsposition (auf der AB nachtragbar). Das Rechnungsformular führt sie in
`POSITIONSFELDER` und beim Bearbeiten. **Nicht** auf dem Rechnungs-PDF.
`PUT /invoices/{id}` (freier Rumpf) bereinigt sie je Position wie die `PUT`s
von Angebot und AB (`helpers.kunden_artikelnummern_pruefen`, vorher
`sales._kunden_artikelnummern`; zu lang oder kein Text → 422 mit `loc`).
Bekannte Lücke: `handleEdit` des Rechnungsformulars übernimmt weiter nur einen
Teil der Positionsfelder (keine Template-Werte, keine Optik); eine bearbeitete
Rechnung verliert sie, und die Gutschrift sieht sie dann nicht.

Tests: `tests/test_gutschrift_pdf.py` (Vorlage, Reihenfolge, Bestellmenge aus der AB, Liefermengen,
negative Anzeige, Summen aus `utils/tax`, Steuerbefreiung, Klischee und
Fracht, Zahlungsart, Begründung, Escaping, Altbestand; Modelle; die Wege der
Kunden-Artikelnummer; XML und PDF/A positiv; API mit PDF-Text über PyPDF2),
`test_belegbetraege`, `accounting/modals/gutschriftPositionen.test.js`,
`accounting/modals/CreditNoteModal.test.jsx`.

### 5.6e Storno-Rechnung

Seit 2026-10-20 folgt `GET /api/invoices/{id}/pdf` einer Storno-Rechnung
(`is_storno`) dem Muster der Betreiberin („STORNO RG 475875 KD 5555“).
Vorher war sie die Rechnungsvorlage mit Titel „STORNORECHNUNG“ und einer
Zeile „Storno zu Rechnung“. `PDFService.generate_invoice_html` verzweigt über
`is_storno` in `generate_storno_invoice_html` (Vorlage
`services/templates/storno_invoice.py`); den Kontext lädt
`routes/invoices._storno_kontext`. Abruf und Mailanhang bauen das HTML über
denselben Helfer `invoices.rechnungs_html`, der Mailversand hängt also
dasselbe PDF an. Die ZUGFeRD-XML (TypeCode 384, §5.6) ist unverändert.

**Rechnung und Storno-Rechnung sind getrennte Vorlagen.** Bis 2026-10-21
blieb die normale Rechnung zeichengleich; seit 2026-10-22 hat sie den Aufbau
nach dem Muster (§5.6f, `services/templates/invoice.py`, eigener Kontext
`_rechnungs_kontext`). Die Storno-Vorlage ist davon unberührt:
`generate_invoice_html` gibt `is_storno` unverändert an
`generate_storno_invoice_html` ab (`test_storno_pdf.py`, Teil 2).

**Aufbau:** Kopf wie die Gutschrift (§5.6d): Logo rechts oben (Running
Element, auf jeder Seite), unterstrichene Absenderzeile, Rechnungsanschrift
(`_format_customer`), „STORNO-RECHNUNG“ und drei Kästen
(`services/templates/kaesten.py`):

| Kasten | Inhalt |
|---|---|
| 1 | Storno-Nr. (`invoice_number`), Datum (`invoice_date`, sonst `created_at`) |
| 2 | mittig „zu unserer Rechnung“, darunter „{Nummer} v. {Rechnungsdatum}“ der stornierten Rechnung (über `storno_of_invoice_id`; ohne sie nur `storno_of_invoice_number`) |
| 3 | Kunden-Nr. (`customer_number`), USt-Nr. (`vat_id`, sonst `tax_number` des Kunden) |

Tabelle wie die Rechnung (Pos. / Menge / Artikelbezeichnung / Preis/1.000 /
Gesamtpreis im `thead`, Beträge mit „EUR“ über `money_de`). Die Bezeichnung je
Position: Produktname (fett), darunter die Zeile „Art.-Nr. …“ (`article_number`, seit
2026-10-22 statt einer eigenen Spalte, §7), Spezifikation (`_build_item_specs`,
deutsch, mit Template-Werten, `include_weight=False`), „Bestellmenge: N Stück“
(siehe unten), „Liefermenge: N Stück“ (die Menge der Rechnungsposition,
positiv), abgesetzt „Nettogewicht/1.000 Stk.: X kg“ (`weight_per_1000`,
`masszahl`) und „Warennummer“ (`customs_tariff_number` des Produkts, ein
`$in`). **Keine** Kunden-Artikelnummer und keine Notiz (`notes` lautet
„Storno zu Rechnung …“, das steht im Kasten). Klischee- und Frachtzeile als
eigene Positionen wie auf der Rechnung, negativ (siehe unten). Seitenende: „Das Leistungsdatum
entspricht dem Rechnungsdatum.“, „Lieferung:“ (`delivery_terms`),
„Zahlungsart:“ (`payment_method_text`), leer je „------------“, AGB-Satz und
Eigentumsvorbehalt, rechts Nettobetrag, Steuergruppen (samt
Befreiungshinweis) und Endbetrag mit Doppellinie. Fußzeile
`invoice.fusszeile`, mehrseitig wie die Gutschrift. Alles escaped.

- **Menge negativ, Preis positiv** (seit 2026-10-21, EN 16931 BR-27,
  §5.6). `create_storno` legt `quantity` und `total_price` negativ ab,
  `price_per_1000` positiv; `cliche_costs` und `transport_costs` bleiben
  negativ gespeichert. Sie haben kein Mengenfeld; ihr Vorzeichen aus der
  Ware abzuleiten, hätte die Bedeutung eines positiven Betrags an jeder
  Rechnung geändert. `invoice_line_amounts` und `transport_lines` lassen das
  Minus wie bisher nur neben nicht positiver Ware zu, erst `document_lines`
  macht daraus Menge −1 mit positivem Preis.
  Vorher standen Preis und Gesamtpreis negativ, die Menge positiv – der
  Mustang-Validator wies jede Storno-E-Rechnung mit BR-27 zurück.
  **Altbestand bleibt so gespeichert** und ergibt dasselbe: dieselben
  Beträge (Menge × Preis hat dasselbe Vorzeichen), dasselbe PDF und dieselbe
  XML (`document_lines` setzt das Minus an die Menge). Die Vorlage zeigt
  Menge („-30.000“, in Stück) und Gesamtpreis negativ, den Preis je 1.000
  positiv (`storno_invoice.menge` = `-abs`, `preis` = `abs`, `betrag`);
  Klischee- und Frachtzeile ebenso mit Menge „-1“
  (`storno_invoice.zusatzmenge`), Preis positiv, Betrag negativ. Zeilen über
  `invoice_line_amounts`/`transport_lines`, Summen über `utils/tax`, beim
  Storno negativ; null ohne Vorzeichen. Nichts wird selbst gerechnet. Die
  Produkthistorie (`services/article_history`) zeigt die Storno-Zeile seitdem
  mit negativer Menge und positivem Preis; sie zählt dort wie bisher nicht.
- **Der Storno hebt die Rechnung vollständig auf** (seit 2026-10-20,
  Entscheidung des Betreibers). Vorher fehlten Klischee und Fracht, der
  Endbetrag des Stornos war bei solchen Rechnungen kleiner als der der
  Rechnung. `create_storno` übernimmt je Position `cliche_costs` mit Minus
  (nur ein positiver Betrag, der auf der Rechnung zählt) samt `color_count`
  (Klischeefaktor) und am Beleg `transport_costs` mit Minus samt
  `transport_provider` (nur eine positive Fracht). Damit gilt
  `invoice_gross(storno) == -invoice_gross(rechnung)`, Gruppe für Gruppe.
  Dafür lassen die Rechenstellen negative Beträge **nur am Storno** zu:

  | Stelle | Regel |
  |---|---|
  | `pricing.invoice_line_amounts` | ein negativer Klischeebetrag zählt nur an einer Position mit nicht positivem Warenwert; an einer normalen Position bleibt er wie bisher 0 |
  | `pricing.document_lines` | Klischeezeile bei jedem Betrag ≠ 0 (vorher nur > 0) |
  | `pricing.transport_lines` | negative Fracht nur neben nicht positiver Ware; **gespiegelt** aufgeteilt – jede Zeile ist das Negativ der Rechnungszeile (gleiche Sätze, gleicher Rundungsrest). Neben positiver Ware wie bisher keine Zeile |

  Was die vier Stellen daraus machen, alle aus `document_lines`/
  `document_totals`: das **Storno-PDF** zeigt Klischee- und Frachtzeile(n)
  negativ und denselben Endbetrag; die **Rechnungsliste** und
  `GET /invoices/{id}` (`gross_total`) sowie `helpers.invoice_gross` liefern
  das Negativ; die **ZUGFeRD-XML** (TypeCode 384) trägt beide als eigene
  Zeilen mit negativem `ChargeAmount` und `LineTotalAmount` (wie die
  Warenzeilen des Stornos schon vorher), alle Summen negiert; **DATEV** bucht
  je Steuerfall den Betrag positiv auf Haben (`datev_service._amount` nimmt
  den Betrag), also spiegelbildlich zur Rechnung. Die normale Rechnung und
  die Gutschrift ändern sich nicht (dort sind beide Beträge positiv). Die
  Modellprüfungen (`Betrag`, `assert_keine_negativen_betraege`) greifen
  nicht: `create_storno` baut `InvoiceItem`/`Invoice` (Lesemodelle), und
  `PUT /invoices` nimmt Storno-Belege von der Prüfung aus.
- **Bestellmenge über `quote_position_number`.** Neues Feld an
  `InvoiceItem`/`InvoiceItemCreate`: die Angebots-Positionsnummer der
  AB-Position (`helpers.angebotsposition`). Gesetzt in allen drei
  Rechnungswegen (§5.6b: beide Vorbelegungen, `_auto_create_outgoing_invoice`),
  geführt im Formular (`OutgoingInvoicesTab.POSITIONSFELDER` und
  `handleEdit`), von `create_storno` kopiert. `_storno_kontext` ruft
  `bestellmengen_der_rechnung` mit den Storno-Positionen und der AB bzw. dem
  Angebot – vom Storno, sonst von der Originalrechnung (`create_storno`
  kopiert die AB, nicht das Angebot). Zwei Positionen desselben Produkts
  bekommen so je ihre Bestellmenge. Das Lesemodell nimmt einen unlesbaren
  Wert als `None` (`models/invoice.positionsnummer_lesen`; die automatische
  Rechnung schreibt rohe dicts, AUDIT.md #33), das Eingabemodell prüft
  (422). Ohne Nummer (Altbestand) bleibt der Rückfall auf die eindeutige
  `article_id`.
- **`create_storno` kopiert die ganze Spezifikation**: Template-Werte, Optik,
  Motiv, weitere Maße, Schmückungen und `quote_position_number`. Altbestand
  (Stornos von davor) nimmt fehlende Spezifikation von der eindeutig
  passenden Position der Originalrechnung (gleicher Name und gleiche
  Artikelnummer, `pdf_service._rechnungsposition` wie bei der Gutschrift),
  die Beträge nie. Stornos von davor tragen weiter kein Klischee und keine
  Fracht; nachgezogen wird nichts.
- **Kundenname und Vorgangsbezug** (seit 2026-11-10): der Storno übernimmt den
  Belegkopf der Rechnung über `invoices.BELEGKOPF`/`belegkopf_der_rechnung`
  (dieselbe Liste wie die Schlussrechnung, §5.6a), darunter `customer_name`
  (fehlt er am Original: `kunden_anzeige` aus dem Stamm),
  `order_confirmation_number`, `sales_quote_id`, `quote_number`,
  `order_number`. Vorher fehlte `customer_name`, und die Suche der Übersicht
  (`such_filter`) fand keinen Storno. **Nicht** `freight_id`: über sie sucht
  `warehouse._rechnung_zur_fracht` die Rechnung zur Fracht. `sales_quote_id`
  am Storno ist unbedenklich: an Rechnungen lesen es nur der Vorgangsstand
  (§5.14, nimmt Storno-Belege aus), der Laufzettel (derselbe wie am Original)
  und `bestellmengen_der_rechnung` (AB zuerst).
- **E-Rechnung:** In der ZUGFeRD-XML (TypeCode 384) trägt jede Zeile des
  Stornos eine negative `BilledQuantity` (Ware, Klischee und Fracht −1),
  einen positiven `ChargeAmount` und einen negativen `LineTotalAmount`; der
  Mustang-Validator nimmt Rechnung, Gutschrift und Storno ohne Fehler an
  (`tests/test_erechnung_validator.py`, §5.6).

Tests: `tests/test_storno_pdf.py` (Vorlage: Titel, Kästen, Originaldatum,
Reihenfolge, Bestellmenge je Position, negative Beträge, Summen aus
`utils/tax`, Steuerbefreiung ohne „-0,00“, Striche, Klischee und Fracht,
Altbestand, Escaping; Rechnung und Storno getrennte Vorlagen; die Positionsnummer in
Modellen, Rechnungswegen, Storno und Formular; XML und PDF/A; API mit zwei
Positionen desselben Produkts und PDF-Text über PyPDF2; voller Storno:
Summen und Zeilen als Negativ, Klischee mit Faktor, Fracht auf 19 und 7 %
gespiegelt, XML, DATEV, Rechnungsliste und `invoice_gross` über die API;
BR-27: Belegzeilen und XML ohne negativen Preis, Altbestand und neue Form
ergeben dasselbe PDF und dieselbe XML, `validate` mit negativer Menge nur am
Storno), `test_storno_invoice`, `test_zugferd`, `test_frachtkosten`,
`test_belegbetraege`, `test_erechnung_validator`.

### 5.6f Rechnungs-PDF

Seit 2026-10-22 folgt `GET /api/invoices/{id}/pdf` einer Rechnung dem Muster
der Betreiberin („RG 474846 KD 5844“) und sieht aus wie Gutschrift (§5.6d)
und Storno (§5.6e) – bis auf den Kopfblock neben der Anschrift (seit
2026-10-25, wie das Angebot). Vorher: großer Firmenname links oben, Kopf
ohne Kästen, Bezeichnung aus der gespeicherten `description`, Fußzeile als
`position: fixed`. Vorlage `services/templates/invoice.py` (`render`;
`fusszeile` bleibt dort die gemeinsame Fußzeile von Rechnung, Gutschrift,
Storno, AB, Angebot und Bestellung), gebaut von `PDFService.generate_invoice_html(invoice,
kunde, kontext)`; den Kontext lädt `routes/invoices._rechnungs_kontext`.
**Abruf und Mailanhang** bauen das HTML über `invoices.rechnungs_html`;
Firmendaten, Produkteinstellungen (Beschriftungen), Templates und
Klischee-Faktoren setzt vorher `_prepare_pdf_service`. Nur Deutsch, wie
bisher. Die ZUGFeRD-XML (TypeCode 380, §5.6) ist unverändert, das PDF bleibt
PDF/A-3 mit eingebetteter `factur-x.xml`.

**Kopf:** Logo rechts oben (Running Element, auf jeder Seite), unterstrichene
Absenderzeile („Firma / Straße • PLZ Ort“, Firmenname in der Markenfarbe),
Rechnungsanschrift (`_format_customer`), rechts daneben der **Kopfblock wie
im Angebot** (seit 2026-10-25, Entscheidung des Betreibers; Baustein und
Helfer in §5.5i, „Kopfblock“), nur Deutsch:

| Zeile | Quelle |
|---|---|
| Bearbeiter | Vor- und Nachname des Anlegers (`created_by`, über `_rechnungs_kontext`) |
| Rechnungs-Nr. | `invoice_number`, Markenfarbe, fett |
| Rechnungsdatum | `invoice_date`, sonst `created_at` |
| Tel. | Durchwahl des Anlegers (Profilfeld `phone`), sonst Firmentelefon |
| E-Mail | Adresse des Anlegers, sonst die der Firma |

Das Fax steht seit 2026-12-09 in keinem Kopfblock mehr.

Anleger einer Rechnung aus dem Formular ist, wer sie angelegt hat; bei der
**automatischen Rechnung beim Warenausgang**, wer „Abgeholt“ gesetzt hat
(`_auto_create_outgoing_invoice` schreibt `created_by: current_user.id`).
Ältere automatische Rechnungen tragen die ID seit AUDIT.md #35, davor die
E-Mail-Adresse – beides löst der Helfer auf, nachgezogen wird nichts.
Ein pseudonymisierter Anleger zählt nicht: Bearbeiter leer, Telefon und
E-Mail der Firma.

Darunter „RECHNUNG“ und drei Kästen (`templates/kaesten.py`); Nummer und
Datum stehen seit 2026-10-25 nur im Kopfblock, nicht doppelt:

| Kasten | Zeile | Quelle |
|---|---|---|
| 1 | Lieferschein-Nr., Referenz | `delivery_note_number`; `internal_reference` |
| 2 | Bestellt von, Bestellt am | `ordered_by`; `ordered_date` als TT.MM.JJJJ (datetime wie ISO-Text, ein anderer Text bleibt stehen, `pdf_service._datum_oder_text`) |
| 3 | Kunden-Nr., USt-Nr. | `customers.customer_number` (Kunde über `customer_id`); `customer_vat_id`, sonst `vat_id`, sonst `tax_number` des Kunden |

Beschriftungen mit Punkt wie auf Gutschrift und Storno. Leere Werte bleiben
leer, die Zeile bleibt stehen.

**Tabelle** Pos. / Menge / Artikelbezeichnung / Preis/1.000 / Gesamtpreis im
`thead` (wiederholt sich je Seite), Beträge „1.234,50 EUR“ über `money_de`.
Die Bezeichnung je Position **aus den Feldern**, wie beim Storno:

1. Produktname (fett), darunter die Zeile „Art.-Nr. …“ (`article_number`, seit
   2026-10-22 statt einer eigenen Spalte, §7), Spezifikation
   (`_build_item_specs`, deutsch, mit
   Template-Werten und Schmückungen, ohne Alternativen,
   `include_weight=False`; Beschriftungen aus den Produkteinstellungen)
2. „neutrale Etiketten“, wenn der Laufzettel zur Rechnung (`laufzettel_zu_beleg`)
   `neutral_labels` trägt – Wortlaut `utils/laufzettel.NEUTRALE_ETIKETTEN`
3. „Bestellmenge: N Stück“ (`bestellmengen_der_rechnung`; ohne Zuordnung keine
   Zeile), „Liefermenge: N Stück“ (Menge der Rechnungsposition)
4. abgesetzt „Nettogewicht/1.000 Stk.: X kg“ (`weight_per_1000`, `masszahl`)
   und „Warennummer: …“ (`customs_tariff_number` des Produkts, ein `$in`)

**Keine** Kunden-Artikelnummer (Entscheidung des Betreibers, §5.15), keine
Positionsnotiz (§5.5g), kein „(Außenmaß)“. Die gespeicherte `description`
nur noch als Rückfall für Altbestand ohne Spezifikationsfelder.
Klischeezeile (Menge 1, Betrag mit Faktor) und Frachtzeile(n) mit dem
Spediteur darunter wie bisher aus `invoice_line_amounts`/`transport_lines`,
Steuerzeilen und Summen aus `utils/tax` – nichts selbst gerechnet.

**Seitenende:** „Das Rechnungsdatum entspricht dem Leistungsdatum.“,
darunter die Angaben:

| Zeile | Quelle |
|---|---|
| Lieferung | `delivery_terms`, leer „------------“ wie Gutschrift und Storno |
| Zahlungsart | `payment_method_text`, sonst `helpers/business.zahlungsart_text(payment_terms)` (im Kontext), leer „------------“ |
| darunter die Fristen | mit Skonto (`utils/pricing.skonto_gilt`: `skonto_days`, `skonto_percentage` **und** `skonto_deadline`) „mit Skonto zahlbar bis zum {Skontofrist} // **Skontobetrag: … EUR**“ und „netto zahlbar bis zum {due_date}“; ohne Skonto „zahlbar bis zum {due_date}“; ohne Fälligkeit keine Zeile |
| Foliengewicht | von Hand eingetragenes `foil_weight`, sonst aus den Positionen gerechnet wie der Lieferschein („X kg netto“); ohne bekanntes Gewicht keine Zeile |
| Lieferung an | `delivery_address_*` der Rechnung, sonst die erste Lieferadresse des Kunden (die Reihenfolge von `einvoice_generator._lieferanschrift`, **ohne** Rückfall auf die Rechnungsanschrift – die steht oben), je Teil eine Zeile, Land außer Deutschland (`_lieferanschrift_html` wie auf der AB) |

Darunter links AGB-Satz und Eigentumsvorbehalt, rechts daneben
Nettobetrag, Steuerzeilen samt Befreiungshinweis und „Endbetrag“ fett mit
Doppellinie (`.abschluss`, eine Tabellenzeile wie auf Gutschrift und
Storno), danach die Bemerkungen (`notes`). Fußzeile `invoice.fusszeile` als
Running Element (`position: running(fuss)`, `@bottom-left`), mehrseitig
sauber. Alles escaped.

**Umbruch** (seit 2026-10-22, Nachtrag): Zusammen bleiben nur die Summen bis
zum Endbetrag und die zwei AGB-Sätze – `.abschluss` ist unteilbar
(`page-break-inside: avoid`). Leistungsdatum und Angaben dürfen sich davon
und von der Positionstabelle trennen: der Umbruch darf zwischen zwei
Angaben-Zeilen fallen (`.angaben tr` je Zeile unteilbar, das Leistungsdatum
bleibt mit `page-break-after: avoid` bei der ersten), und die Tabelle darf
davor enden (ihre Zeilen sind unteilbar). Bei Platz steht so alles auf der
Seite der Positionen; reicht er nicht, bleiben Leistungsdatum und Angaben
dort, und nur Summen mit AGB gehen geschlossen auf die nächste Seite. In der
ersten Fassung desselben Tages war der ganze Schlussblock (`.ende`)
unteilbar und rutschte geschlossen auf Seite 2, obwohl Seite 1 noch ein
Viertel frei hatte; die Summen standen dort rechts neben den Angaben.

**Interne Notiz der automatischen Rechnung:** beginnt die Notiz mit
`warehouse.AUTO_RECHNUNGS_NOTIZ` („Automatisch erstellt bei Warenausgang
(Fracht: …)“, so schreibt sie `_auto_create_outgoing_invoice`), steht sie
nicht als Bemerkung auf dem PDF – wie `logistics_service.AUTO_NOTIZ` am
Lieferschein. Erkannt wird nur dieser Anfang (`_rechnungs_kontext`,
`notiz_ist_intern`); jede andere Notiz bleibt. An der Rechnung selbst bleibt
sie stehen (Übersicht, Formular).

- **Der Skontobetrag steht einmal:** `utils/pricing.skontobetrag(brutto,
  prozent)`, Brutto mal Prozent, auf den Cent gerundet. Dieselbe Funktion und
  dieselbe Bedingung (`skonto_gilt`) rechnen `skonto_amount` in
  `GET /invoices/{id}/payment-info`. Brutto ist im PDF der gedruckte
  Endbetrag aus `utils/tax`, in payment-info `invoice_gross` – dieselbe
  Rechnung. Deshalb steht der Betrag nicht im Kontext.
- **Das Foliengewicht wird nicht vorbelegt** (Entscheidung des Betreibers,
  2026-10-22). Beide Vorbelegungen liefern `foil_weight: ""`, die
  automatische Rechnung setzt es nicht; das PDF rechnet es aus den Positionen
  der Rechnung über `pdf_service.foliengewicht(zeilen)` (je Position Gewicht
  je 1.000 und Menge), denselben Rechenweg wie der Lieferschein (§5.15). Ein
  von Hand eingetragener Wert geht weiter vor. Bis 2026-10-22 rechnete die
  AB-Vorbelegung selbst und las `weight_per_1000` als **Gramm**: 25 kg
  standen als „0,025 kg“ im Formular und, weil ein gesetztes `foil_weight`
  vor dem gerechneten gilt, auf der Rechnung; nach einer Mengenänderung im
  Formular wäre auch ein richtiger Wert veraltet. Rechnungen von davor
  tragen den alten Wert weiter.
- **Referenz = Kundenreferenz des Laufzettels.** `rechnungsangaben` (§5.13)
  liefert seit 2026-10-22 auch `internal_reference` (= `customer_reference`,
  ohne Laufzettel leer). Beide Vorbelegungen nehmen sie, die automatische
  Rechnung beim Warenausgang über ihren Spread. Vorher stand dort die
  Projektnummer (bzw. die AB-Nummer), die automatische Rechnung hatte keine.
  Das Feld „Referenz“ im Rechnungsformular bleibt änderbar, bestehende
  Rechnungen bleiben, wie sie sind.

**Drei behobene Fehler:**

- „Kunden-Nr.“ zeigte die ersten acht Zeichen der Kunden-**ID**.
- „Bestellt am“ zeigte den rohen Zeitstempel „2026-10-13 00:00:00“: die
  Vorlage escapte den Wert, bevor sie ihn als Datum erkennen konnte.
- Die Spezifikation stand mit Rohschlüsseln da („two_sided / 2“). Gedruckt
  wurde die beim Anlegen gespeicherte `description`; ihr Baustein
  (`invoices.build_article_description`) gibt für eine Option ohne Eintrag in
  den Produkteinstellungen den Schlüssel zurück statt der Vorgabe („2-seitig“,
  „2 Farben“). Die Produkteinstellungen lud der Rechnungsweg schon
  (`_prepare_pdf_service`); jetzt druckt das PDF aus den Feldern. Die
  gespeicherte Beschreibung selbst ist unverändert.

**Bekannte Grenze:** Die automatische Rechnung beim Warenausgang trägt kein
Skonto (`skonto_*` setzt nur `POST /invoices`), ihr PDF zeigt deshalb nur
„zahlbar bis zum …“.

Tests: `tests/test_kopfblock.py` (Kopfblock samt automatischer Rechnung
und pseudonymisiertem Anleger über die API), `tests/test_rechnung_pdf.py`
(Kopf und Kästen, Kunden-Nr aus dem Kunden, „Bestellt am“ mit
datetime/ISO/leer/Text, USt-Nr-Rückfall,
Bezeichnung in Reihenfolge, Beschriftungen aus den Produkteinstellungen und
Vorgaben statt Schlüsseln, Beschreibung nur für Altbestand, keine
Kunden-Artikelnummer, neutrale Etiketten mit/ohne, Bestellmenge je Position,
Zahlungsart, Skonto-Block mit/ohne, Skontobetrag und Sucher gegen
payment-info, Foliengewicht gesetzt/gerechnet/unbekannt und ein Rechenweg,
Lieferung an aus Rechnung/Kunde/keine, Steuerbefreiung, Klischee und
Fracht, Summen aus `utils/tax`, Seitenende, Umbruchregeln (CSS und
gerendert mit wachsender Positionszahl), interne Notiz, gemeinsame Fußzeile,
Storno-Vorlage unberührt, Escaping; Kontext mit Attrappe samt interner Notiz;
Referenz in beiden Vorbelegungen und der automatischen Rechnung;
ZUGFeRD-PDF/A-3 mit der neuen Vorlage, Mehrseitigkeit mit Kopf und Fuß je
Seite; API: Kette mit Laufzettel bis zum PDF-Text über PyPDF2, Skontobetrag
gleich payment-info, automatische Rechnung ohne interne Notiz auf dem PDF),
`test_storno_pdf` (Teil 2), `test_pdf_escaping::test_rechnung`,
`test_rechnung_laufzettel_spaet` (Referenz), `test_invoice_prefill`,
`test_invoice_prefill_delivery_note` (Foliengewicht nicht vorbelegt),
`test_frachtkosten`, `test_zugferd`, `test_erechnung_validator` (CI).

### 5.7 DATEV-Export

Buchhaltung → **DATEV-Export**: Zeitraum wählen, Vorschau prüfen, herunterladen.

- **Buchungsstapel** im DATEV-Format 700 (`EXTF`, Kategorie 21, Formatversion 13,
  **125 Spalten**, Semikolon, CRLF, **Windows-1252**). Erzeugung in
  `services/datev_service.py` (ohne DB, dadurch testbar), Zuordnung Beleg →
  Buchung in `routes/datev.py`.
- **Gebucht wird brutto je Steuerfall:** eine Rechnung mit 19 % und 7 % ergibt
  zwei Zeilen, weil jeder Steuerfall ein eigenes Erlöskonto hat.

  | Beleg | S/H | Konto | Gegenkonto |
  |---|---|---|---|
  | Ausgangsrechnung | S | Debitor | Erlöskonto |
  | Storno / Gutschrift | H | Debitor | Erlöskonto |
  | Eingangsrechnung | S | Wareneingangskonto | Kreditor |

- **Konten** stehen als `datev_debitor_account` am Kunden bzw.
  `datev_kreditor_account` am Lieferanten. `routes/helpers/datev.ensure_accounts`
  vergibt fehlende beim Export **und speichert sie** — der Steuerberater führt
  die offenen Posten je Konto, eine wechselnde Nummer wäre wertlos. Vorab
  vergeben: `python -m backend.scripts.migrate_datev_accounts`.
- **Konfiguration** unter `business_rules.datev` (Einstellungen → Geschäftsregeln
  → DATEV): Berater-/Mandantennummer, Wirtschaftsjahr, Sachkontenlänge,
  Kontenrahmen (SKR03/SKR04) und alle Konten. Vorbelegung in
  `routes/helpers/datev.py` — **gespiegelt** im Formular
  (`settings/BusinessRulesPage.js`), beide Seiten synchron halten.
- **Doppelbuchungs-Schutz:** Jeder exportierte Beleg bekommt `datev_exported_at`;
  Standardfilter der Vorschau ist „nur noch nicht exportierte".
- **Zeitraum nur innerhalb eines Kalenderjahres** — das DATEV-Belegdatum ist
  `TTMM`, das Jahr steht nur im Kopf der Datei.
- Die **Debitorenliste** ist bewusst *kein* EXTF-Stammdatenstapel (dessen 243
  Spalten müssten exakt getroffen werden), sondern eine sprechende CSV zum
  Anlegen/Abgleichen der Konten.
- Die Spaltenliste `BOOKING_COLUMNS` sollte beim **ersten Import** einmal gegen
  die Vorgabe des Steuerberaters gehalten werden; sie steht an genau einer Stelle.

### 5.8 Auth & Berechtigungen

JWT im `localStorage`, Bearer-Header via axios-Interceptor (`utils/apiClient.js`,
die **einzige** axios-Instanz; ein 401 meldet ab und führt auf `/login`).
Nach jeder Antwort schwärzt `apiClient.schwaerzeToken` den Token im
Config-Objekt (seit 2026-09-25, AUDIT.md #114). Sonst stand er in jedem
`console.error(err)` im Klartext.
Eine **Validierungsliste** (422 mit `detail` als `[{loc, msg, …}]`) macht
der Fehlerzweig zu Text: je Eintrag `msg` ohne „Value error, ", mit Komma
getrennt (seit 2026-09-25). Die Originalliste steht daneben in
`data.detail_liste`; wer den Feldnamen zeigen will, ruft
`validierungstext(liste, { mitFeld: true })`. `detail` als Objekt (E-Rechnung:
`{message, errors}`) bleibt unberührt. **Keine eigene Umwandlung mehr an der
Aufrufstelle** — `tests/test_validierungsliste_als_text.py` sucht danach.
Für PDFs und Downloads, die per `window.open` laufen und keinen Header setzen
können, gibt es seit 2026-09-09 (AUDIT.md #9) ein **Download-Token**:
`POST /auth/download-token` mit dem Zielpfad liefert ein Token, das zwei Minuten
gilt und genau an diesen Pfad gebunden ist; `get_current_user` nimmt es als
`?token=` an. Das Anmelde-Token selbst gehört **nie** in eine URL (siehe 7.).
Seit 2026-09-25 (AUDIT.md #97) gilt es nur für **GET/HEAD** (`method` im
Token), und für Pfade unter `/api/auth/` wird keines ausgestellt. Vorher stellte
ein Token für `/api/auth/download-token` per POST das nächste aus, eine Kette
ohne Ablauf.
Rollen: `admin` | `employee`; feingranulare `can_*`-Permissions
(`models/user.py::UserPermissions`, 28 Flags), im Frontend über `ProtectedRoute`
in `App.js`. Dort fehlt der Wächter nur an `/purchase/production-plan`; das
Backend prüft trotzdem.

**Die Rechte werden seit 2026-09-09 serverseitig geprüft** — vorher las sie
*kein einziger* Endpunkt (AUDIT.md #3). Der Schutz hängt **am Router**, nicht an
den rund 320 Einzelrouten (`routes/main_router.py` → `helpers/permissions.py`):

| Methode | Handlung | Flag |
|---|---|---|
| GET/HEAD | view | `can_view_<modul>` |
| POST auf eine Sammlung (`/sales-quotes`) | create | `can_create_<modul>` |
| POST auf eine Ressource (`/sales-quotes/{id}/approve`) | edit | `can_edit_<modul>` |
| POST mit letztem Abschnitt `delete`/`…-delete` (`/customers/bulk-delete`) | delete | `can_delete_<modul>` (seit 2026-09-25, AUDIT.md #100) |
| PUT/PATCH | edit | `can_edit_<modul>` |
| DELETE | delete | `can_delete_<modul>` |

- **Am Router, damit eine neue Route automatisch geschützt ist.** Wer einen
  Endpunkt ergänzt, muss an nichts denken; `test_permissions.py` prüft das nach.
- **Seit FastAPI 0.141 bleiben eingebundene Router verschachtelt**
  (2026-09-24, AUDIT.md #96). `app.routes` enthält dann nur noch sechs
  Einträge statt aller 332 Endpunkte. Wer Routen durchsucht, nimmt
  `tests/_routen.api_routen(app)` — es löst über
  `fastapi.routing.iter_route_contexts` flach auf, und `dependant` enthält
  dort weiterhin den Modul-Wächter. Vorher liefen zwei Sucher über
  `app.routes` und waren mit den neuen Versionen **still grün**, weil sie
  null Routen prüften; `api_routen` bricht deshalb unterhalb von 300 Routen ab.
  Zur Laufzeit setzt FastAPI `scope["route"]` weiter auf die eigentliche
  `APIRoute`, die Ableitung anlegen/bearbeiten in `_template_path` ist davon
  unberührt.
- **Jede Route gibt es genau einmal** (seit 2026-09-25). Zwei Router mit
  demselben Pfad und derselben Methode sind kein Fehler für FastAPI. Es
  gewinnt der zuerst eingebundene, der zweite ist stiller toter Code, und
  zwar unter einem **anderen** Wächter. So hing die Produktionsplan-Suche
  allein in `settings.py` am Recht „Einstellungen“, drei Kopien daneben waren
  nie erreichbar.
  `tests/test_produktionsplan_routen.py` vergleicht alle Routen nach Methode
  und Muster; Platzhalternamen zählen dabei nicht.
- **Start und Ende laufen über `lifespan`** (seit 2026-09-25). `server.lifespan`
  ruft `startup_event` und am Ende `shutdown_event` — auch wenn der Start
  scheitert. `@app.on_event` war seit FastAPI 0.93 veraltet und warnte bei
  jedem Start. `tests/test_lifespan.py` startet die echte App gegen eine
  Wegwerf-Datenbank.
- **`stock` und `settings` kennen nur view und edit** — alles Schreibende fällt
  dort auf `can_edit_*` zusammen (`MODULE_ACTIONS`).
- **Buchhaltung und Provisionen sind zwei Module mit eigenen Routern** (seit
  2026-12-10): `commissions.py` hängt am Modul `commissions`, `invoices.py`,
  `dunning.py` und `incoming_invoices.py` an `accounting`. Vorher stand alles
  in `invoices.py`, und `commission_resolver` schickte `/commission…` auf
  `commissions`; den Resolver bindet `main_router` nicht mehr ein.
  `tests/test_permissions.py` zählt je Pfadanfang die Routen und prüft ihr
  Modul, auch gegen die laufende API.
- **Ohne Wächter bleiben** `auth` (Login muss öffentlich sein, Registrierung und
  Nutzerverwaltung prüfen selbst auf Admin), `oeffentlich` und `dashboard`
  (modulübergreifende Kennzahlen).
- **Nachschlagedaten lesen darf jeder Angemeldete** (seit 2026-10-12). Das
  sind die Daten, die Arbeitsseiten zum Anzeigen brauchen. Sie hängen an je
  einem `lese_router` ohne Modul-Wächter:
  - aus `product_templates.py`: `/product-templates`, `/product-templates/{id}`,
    `/product-templates/{id}/versions/{v}` und `/articles/{id}/template`;
  - aus `settings.py`: `/product-settings`, `/note-templates`,
    `/note-templates/all`, `/email-attachments/list` und `/business-rules/forms`;
  - aus `auth.py` (dort ohnehin kein Modul-Wächter, seit 2026-11-26):
    **`GET /users/lookup`**, die schlanke Mitarbeiterliste – je Zugang genau
    `id`, `first_name`, `last_name`, `is_active`, `kuerzel`; keine Adresse,
    Rolle oder Rechte; pseudonymisierte fehlen (§5.11). Steht **vor**
    `/users/{user_id}` (`tests/test_mitarbeiter_lookup.py`). `GET /users`
    bleibt Admins.

  **Warum:** Am Beleg und am Artikel stehen nur Schlüssel
  (`stanzung: "euroloch_rund"`, `material: "ldpe"`). Feldnamen und Optionen
  kommen aus diesen Daten. Unter dem Wächter `settings` bekam ein Mitarbeiter
  ohne „Einstellungen ansehen“ (im Mitarbeiterformular standardmäßig aus) ein
  403. Belege zeigten ihm Rohschlüssel, die Anfrage-Formulare hatten keine
  Template-Felder. Mehrere Seiten luden **gar nichts**: Die Verkaufsanfragen
  standen leer da (im Browser nachgestellt), und die Detailseite einer Anfrage
  sprang zurück auf die Liste.

  - **Die ganzen Geschäftsregeln bleiben zu.** Darin stehen DATEV-Berater- und
    Mandantennummer, Nummernkreise und Druckkosten. Die Arbeitsseiten lesen
    den Auszug `/business-rules/forms`. `settings.FORMULAR_REGELN` legt je
    Block das Leserecht fest:
    - Gewichtsberechnung und Folientyp-Zuordnung für alle,
    - Paketversand für Verkauf,
    - Druckkosten und Kalkulations-Zuordnungen für Einkauf.

    Liest eine Seite außerhalb der Einstellungen einen weiteren Block, gehört
    er dort hinein, sonst fehlt er still.
  - **Firmendaten bleiben zu** (Bankverbindung, Steuernummer, Logo).
    Lieferschein und Fracht holen den Absender aus `/public/imprint`. Dabei
    fiel auf: Der Lieferschein las `zip_code`, das Feld heißt `postal_code`,
    die Absender-PLZ blieb also immer leer.
  - Ändern bleibt beim Wächter `settings` bzw. beim Admin, ebenso die
    Verwaltung (Feld-Bibliothek, Feldverwendung, Kalk-Werte, Anlagen mit
    Inhalt).
  - **Reihenfolge:** Die `lese_router` stehen in `main_router` **vor** den
    Routern mit Wächter. Sonst fängt `/email-attachments/{attachment_id}` den
    Pfad `/email-attachments/list` ab.
  - Tests: `tests/test_vorlagen_lesen.py` und
    `tests/test_nachschlagedaten_lesen.py` halten beide Listen fest und prüfen
    mit einem Mitarbeiter ohne Einstellungsrecht beide Richtungen.
- **Impressum und Datenschutzerklärung kommen vom Server** (seit 2026-09-25,
  AUDIT.md #121). `GET /api/public/imprint` antwortet ohne Anmeldung, wie
  sonst nur der Login und `/public/branding` (unten). Er liefert:
  - den Betreiber aus den Firmendaten, **nur** die Felder aus
    `oeffentlich.OEFFENTLICHE_FELDER` (keine Bankverbindung, keine
    Steuernummer, kein Logo),
  - die eingerichteten Empfänger aus `auskunft.EMPFAENGER` (erkannt über
    `EMPFAENGER_SCHALTER`),
  - die Frist des Versandprotokolls (#120).

  Das Frontend liest das über `components/legal/useBetreiber`; auch die
  Kontaktspalte der Startseite. Vorher stand in allen drei der Entwickler.
  **Wer ein Feld öffentlich machen will, trägt es in die Positivliste ein**;
  `tests/test_oeffentliche_angaben.py` hält Frontend und Liste aneinander.
  Den Wortlaut der Erklärung prüft der Betreiber.
  **Firmenname und Logo** liefert seit 2026-11-27 `GET /api/public/branding`
  ohne Anmeldung (`company_name`, `logo_data` nur als `data:image/…`, nie
  `logo_url`); Seitenleiste, Anmeldung und Startseite zeigen sie über
  `shared/firmenauftritt` (sonst das Zeichen „Folienlagen“ und „Business
  Central“). Das Logo geht als data-URL im JSON statt als eigene
  Bild-Antwort: ein SVG unter einer Adresse in unserem Origin könnte beim
  direkten Aufruf Skript ausführen, in `<img src="data:…">` nicht. Die
  Positivliste des Impressums bleibt ohne Logo (`tests/test_firmenauftritt.py`).
  Favicon, App-Symbole, `site.webmanifest` und `og-image.png` liegen fest in
  `frontend/public/`.

- **Das Dashboard prüft je Kennzahl selbst** (seit 2026-09-25,
  AUDIT.md #131): `dashboard.KENNZAHLEN` ordnet jedem Feld ein Leserecht zu
  (Stammdaten, Buchhaltung, Provisionen, Logistik). Ohne das Recht wird die Zahl
  nicht ausgerechnet und fehlt in der Antwort (`response_model_exclude_none`),
  `Dashboard.js` zeigt nur gelieferte Kacheln. Scheitert das Laden, meldet es das per Toast und
  mit einem Hinweis samt „Erneut laden“; ohne jede Kennzahl sagt es das
  eigens. Vorher sahen beide Fälle gleich aus: eine leere Seite
  (`tests/test_dashboard_ladefehler.py`). Vorher sah ein Mitarbeiter ohne
  jedes Recht Rechnungszahlen, Überfällige und die Provisionssumme.
  **Dashboards je Bereich** (seit 2026-12-02, `services/dashboard_bereiche.py`):
  `GET /dashboard/bereiche` nennt die erlaubten Reiter (`ueberblick` nur
  Admin, `verkauf`, `einkauf`, `buchhaltung`, `lager` mit Lager **oder**
  Logistik), `GET /dashboard/bereich/{name}` liefert „Zu erledigen“ und
  Kennzahlen (404 unbekannt, 403 ohne Recht, beides vor dem Rechnen).
  - Jede Zahl steht in `BEREICHE` mit ihren Rechten (eines genügt) und fehlt
    ohne; im Lager trennt das den Lager- vom Logistikblock, Provisionen
    brauchen zusätzlich `can_view_commissions`. `GET /dashboard` bleibt.
  - Eine Zahl, die scheitert, wird protokolliert und fehlt, der Rest kommt.
  - Datumsgrenzen nach deutscher Zeit über `zeitrahmen`
    (`utils.liefertermine.deutsche_zeit`, ohne `tzdata`; „UTC + 1 h“ wie bei
    `belegjahr` läge am Monatswechsel im Sommer daneben). Gespeicherte Daten
    werden in Python verglichen (`deutsches_datum`), nie in MongoDB.
  - Umsatz wie DATEV (Storno und Gutschrift mindern), offene Posten brutto.
    Die Abbildung je Schlüssel steht im Docstring der Funktion.
  - „Nur meine“ (`nur_meine`, nur Verkauf) ist der **wirksame Verkäufer** wie
    in der Spalte „Vertreter“ (§5.11), nicht der Anleger: Angebote über
    `verkaeufer.wirksame_verkaeufer`, ABs über `wirksame_ab_verkaeufer`, je
    einmal für alle Belege; Verkaufsanfragen über `created_by`. Ein Angebot,
    das der Einkauf aus der Einkaufsanfrage umwandelt, zählt also beim
    Verkäufer der Verkaufsanfrage.
  - „Bestellt“ schreibt dafür `ordered_at` an die Bestellung; ohne das Feld
    zählt das Bestellvolumen nach `created_at`.
  - `tests/test_dashboard_bereiche.py`.
  - **Aufbau und Umfang seit 2026-12-03:** oben die Kennzahlen als Karten,
    ohne Überschrift; darunter „Zu erledigen“ als **Leiste**
    (`dashboard/Leiste.jsx`): je Aufgabe mit Anzahl > 0 ein Feld mit Link,
    Hinweis und Betrag stehen beim Überfahren (`title`). Erledigte Punkte
    (0) stehen nicht mehr da, ohne offene Aufgabe „Nichts zu erledigen“. Der
    Überblick zeigt dieselbe Leiste je Bereich.
    - Eine Kennzahl trägt neben `wert`, `vorjahr` und `hinweis` eine
      Zusatzzeile `zusatz` (fertiger Text, bei Monatswerten „Jahr: …“).
      Neue Einheit `tage`; die Einheiten stehen in
      `dashboard_bereiche.EINHEITEN` und `dashboard/format.js`, ein Test hält
      beide aneinander.
    - Je Bereich acht bis zwölf Kennzahlen (`BEREICHE`), dazu Verlauf über
      zwölf Monate und Rangliste: Überblick Umsatz und Top-Kunden, Verkauf
      Auftragseingang und Top-Kunden nach Auftragseingang, Einkauf
      Bestellvolumen und Top-Lieferanten. Die Oberfläche kennt nur die
      Feldnamen (`BereichAnsicht.VERLAEUFE`, `RANGLISTEN`).
    - **Die Marge** ist Rohertrag durch den VK **derselben** Positionen
      (`rohertrag_teile`), nicht durch den ganzen Auftragseingang: eine
      Position ohne EK drückte sie sonst.
    - **Der Auftragsbestand** ist je Vorgang (Angebot) AB-Netto minus Netto
      seiner Rechnungen, nie unter 0 (`auftragsbestand`). Ein Entwurf zählt
      als Rechnung, Storno-Beleg und stornierte Rechnung nicht.
    - **Wareneingänge, Liefertreue, Lieferzeit und Toleranzabweichungen
      brauchen `received_at`** an der Bestellposition. Das schreibt
      `PUT /warehouse/incoming/receive` bei der **ersten** Erfassung mit
      Menge > 0 (bedingt über `$expr`, eine Korrektur verschiebt es nicht);
      es steht in `WARENEINGANG_FELDER`. Ältere Wareneingänge haben keines
      und zählen nicht; gibt es noch gar keines, fehlt der Wert mit dem
      Hinweis „noch kein Wareneingang mit Datum“ statt einer 0.
    - **Toleranzabweichungen im Einkauf rechnen gegen die Bestellmenge**
      (`quantity`), nicht wie die Spalte „Toleranz“ im Wareneingang gegen
      die vom Lieferanten gemeldete Menge (`delivered_quantity`, §5.5). Dort
      geht es um die Zählung, hier um den Lieferanten: 40.000 geliefert und
      gezählt bei 50.000 bestellt ist im Wareneingang in Ordnung und im
      Dashboard eine Abweichung. Die Grenzen sind dieselben
      (`check_tolerance`).
    - Der Demobestand datiert `received_at` mit zurück
      (`demo_seed/bausteine.eingang`).
  - **Die Glocke im Kopf** (seit 2026-12-03) zeigt die dringenden Aufgaben:
    `GET /dashboard/glocke?nur_meine=` rechnet die Schlüssel aus `GLOCKE`
    über dieselben Einträge, Rechte und Bereichsgrenzen wie das Dashboard,
    nur Anzahlen > 0, ohne Rechte leer statt 403. Die Oberfläche
    (`dashboard/AufgabenGlocke.jsx`) lädt beim Seitenwechsel (höchstens alle
    30 s), alle 5 Minuten, nie im verborgenen Tab, „Nur meine“ teilt sie mit
    dem Dashboard (`dashboard/speicher.js`). `tests/test_dashboard_glocke.py`.
- **Kundenumsatz verlangt Buchhaltung** (seit 2026-10-07):
  `GET /customers/{id}/sales` und `/products` prüfen zusätzlich
  `can_view_accounting` (`customers.UMSATZ_RECHT`). Der Kunden-Router hängt am
  Modul `master_data`; ohne die Prüfung sah jeder, der Kunden pflegt, Umsatz,
  offene Posten und Preise — dieselbe Lücke wie beim Dashboard (#131). Die
  Oberfläche blendet den Reiter „Umsätze“ ohne das Recht aus.
- **Produkthistorie je Belegart** (seit 2026-10-07): `GET
  /articles/{id}/history` (Reiter „Historie“ am Produkt) lädt Angebot und AB
  nur mit `can_view_sales`, Bestellungen (Einkaufspreis) nur mit
  `can_view_purchase`, Rechnungen und Umsatz nur mit `can_view_accounting`
  (`services/article_history.BELEGARTEN`). Ohne Recht fehlt die Belegart, ihre
  Kennzahlen stehen auf `None`. Der Verlauf wird bei jedem Aufruf aus den
  Belegen abgeleitet; am Produkt gibt es kein Änderungsprotokoll.
- Fehlt das Rechteobjekt ganz, gilt dieselbe Regel wie im Frontend: lesen ja,
  schreiben nein.

> **Der Testzugang steht in der Umgebung, nicht im Quelltext** (seit
> 2026-09-17). Alle Dateien unter `backend/tests/` lesen ihn
> über `os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")` bzw.
> `os.environ.get("TEST_ADMIN_PASSWORD", "admin123")`. Weicht das Passwort der
> Datenbank von der Vorgabe ab, genügt **eine** Variable:
>
> ```bash
> export TEST_ADMIN_PASSWORD='…'
> ```
>
> Vorher verdrahteten 80 Dateien `admin123` fest; ein geändertes Passwort ließ
> sie ausnahmslos an der Login-Zusicherung scheitern, und zwei Konventionen
> standen nebeneinander. **Neue Tests nie wieder mit blankem Literal** — die
> Vorgabe im `os.environ.get` genügt.
>
> Auf einer **frischen** Datenbank lässt sich ein Konto mit der alten Vorgabe
> seit der 12-Zeichen-Regel nicht mehr über die API anlegen; dann entweder den
> Hash direkt setzen oder `backend/scripts/create_admin.py` mit einem längeren
> Passwort benutzen und dieses in `TEST_ADMIN_PASSWORD` legen. Ein bestehender
> Zugang bleibt unberührt — Anmeldungen werden nicht auf Länge geprüft.

> **Bei der Umstellung Pflicht:**
> `python -m backend.scripts.migrate_user_permissions --apply`. Die alte
> Registrierung vergab nur `can_view_*`; ohne den Lauf wären alle Mitarbeiter
> schlagartig Nur-Lese-Nutzer. Das Skript stellt den bisherigen *tatsächlichen*
> Zugriff her — wer ein Modul sehen darf, darf darin auch arbeiten. Einschränken
> danach in Einstellungen → Mitarbeiter.

Passwörter: `POST /auth/change-password` (selbst, mit aktuellem Passwort) und
`POST /users/{id}/set-password` (Admin). Beide gab es vorher nicht — die
Profilseite zeigte nur einen Erfolgs-Toast, ohne etwas zu senden.
`JWT_SECRET` hat **keinen** Fallback — fehlt es, startet der Dienst nicht (Absicht).
Er sollte mindestens 32 Byte lang sein (`openssl rand -hex 32`): PyJWT warnt seit
2.10 bei kürzeren HMAC-Schlüsseln. Die Warnungen im Testlauf kommen von den
absichtlich kurzen Test-Schlüsseln. Seit 2026-09-25 gilt PyJWT 2.15, das Tokens mit
unbekanntem `crit`-Eintrag ablehnt (AUDIT.md #53, CVE-2026-32597).

**Registrierung ist Admins vorbehalten** (seit 2026-09-09): `POST /auth/register`
verlangt einen Admin-Token, Passwörter mindestens `MIN_PASSWORD_LENGTH` = 12
Zeichen. Den ersten Admin legt `backend/scripts/create_admin.py` an — über die
API ginge es nicht, dafür bräuchte man schon einen.

**Höchstens 72 Byte** (seit 2026-09-25, AUDIT.md #102): bcrypt liest nur die
ersten 72 Byte und kürzte den Rest still. Ein Passwort mit 84 Zeichen galt so
schon mit den ersten 72 als richtig. Ein neues Passwort prüft
`routes/auth.passwort_fehler` in Registrierung, `change-password`,
`set-password` und `create_admin.py`. Umlaute zählen doppelt. Die Anmeldung
prüft die Grenze nicht: `verify_password` kürzt ausdrücklich auf 72 Byte, so
wie bcrypt 4 bestehende lange Passwörter gehasht hat. bcrypt 5 würde sonst
beim Login einen Fehler werfen.

**Je E-Mail-Adresse ein Zugang, ohne Groß-/Kleinschreibung** (seit
2026-09-25, AUDIT.md #101): `helpers.nutzer.assert_email_frei` in Registrierung
(400 wie bisher) und `PUT /users/{id}` (409, der Zugang selbst zählt nicht),
dahinter der Unique-Index `user_email` mit `EMAIL_KOLLATION` (Stärke 2) aus
`server.py`. Vorher gab `PUT` einem Zugang ungeprüft die Adresse eines
anderen, und der Login nahm das erstbeste Konto — der andere kam mit seinem
Passwort nicht mehr hinein. Bestehende Dubletten verhindern den Start nicht
(nur eine Warnung im Log), dann gilt allein die Prüfung. Der Login selbst
vergleicht weiter exakt.

**Der Login ist gebremst** (`routes/helpers/rate_limit.py`), Fenster 15 Minuten,
darüber 429 mit `Retry-After`:

| Zähler | Schlüssel | Grenze | Variable |
|---|---|---|---|
| Konto **und** Herkunft (die eigentliche Sperre) | `konto_herkunft(email, ip)` | 10 | `LOGIN_MAX_FAILURES_ACCOUNT` |
| Herkunft allein | IP | 50 | `LOGIN_MAX_FAILURES_IP` |
| Konto allein (verteiltes Raten) | E-Mail | 100 | `LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL` |

Nur Fehlversuche zählen, eine erfolgreiche Anmeldung räumt die Zähler ab,
**der Admin-Reset** (`set-password`) die des Kontos ebenfalls
(`login_sperren_aufheben`).

> **Die Kontosperre hängt am Paar aus Konto und Herkunft** (seit 2026-09-24,
> AUDIT.md #82). Vorher hing sie allein an der E-Mail-Adresse: zehn falsche
> Passwörter von irgendwoher sperrten das Konto für alle, und nur eine
> erfolgreiche Anmeldung räumte die Sperre — genau die ließ sie nicht zu.
> Wer die Adresse des Admins kannte, hielt ihn mit einem Skript draußen,
> ohne jedes Zugangsdatum. Die Grenze je Konto allein liegt bewusst **weit**
> darüber (mindestens das Fünffache, `test_login_rate_limit` hält das fest) —
> sonst wäre sie wieder dasselbe Werkzeug.

> **Die IP-Grenze muss deutlich höher liegen als die Kontogrenze.** Hinter einer
> Adresse sitzt in der Regel ein ganzes Büro (NAT). Mit gleichen Werten sperrten
> zehn Vertipper quer durch die Belegschaft *alle* Mitarbeiter aus — auch die
> mit richtigem Passwort, denn geräumt wird der Zähler erst bei einer
> erfolgreichen Anmeldung, und genau die lässt die Sperre nicht mehr durch.
> Im Integrationslauf am 2026-09-09 sind so 305 Anfragen in ein 429 gelaufen.
> Die Kontogrenze ist die eigentliche Verteidigung, die IP-Grenze nur der
> Auffangschutz gegen einen Angreifer, der viele Konten durchprobiert.

Zwei Dinge hängen daran:

- **Die Zähler leben im Prozess.** Deshalb `--workers 1` im `Dockerfile` — mit
  mehreren Workern hätte jeder seinen eigenen und das Limit vervielfachte sich.
  Für mehrere Prozesse bräuchte es einen gemeinsamen Speicher (Redis).
- **Hinter Caddy steht in `request.client` der Proxy.** Ohne Korrektur zählten
  alle Nutzer in einen Topf und ein einziger Angreifer sperrte das ganze Haus
  aus. Dagegen läuft uvicorn mit `--proxy-headers --forwarded-allow-ips=*`;
  das ist nur richtig, solange das Backend keinen veröffentlichten Port hat
  und ausschließlich über Caddy erreichbar ist. `rate_limit.client_ip` liest
  deshalb nur `request.client`. Den Header selbst wertet es seit 2026-09-25
  nur mit `TRUST_FORWARDED_FOR=1` aus (AUDIT.md #98). Vorher las es ihn immer
  und zuerst: Wer das Backend direkt erreichte, bekam mit jeder erfundenen
  Adresse einen frischen Zähler. Integrationstests gegen einen lokal
  gestarteten uvicorn funktionieren weiter, weil uvicorn `127.0.0.1`
  standardmäßig als Proxy vertraut.

`is_active` wird an **beiden** Stellen geprüft: beim Login und in
`get_current_user`. Nur am Login zu prüfen genügte nicht — ein deaktivierter
Mitarbeiter arbeitete sonst bis zum Ablauf seines Tokens weiter, und
„Mitarbeiter deaktivieren" wäre eine Schaltfläche ohne Wirkung. Bei unbekannter
E-Mail läuft bcrypt gegen einen Dummy-Hash weiter, sonst verriete die
Antwortzeit (≈191 ms gegen ≈0 ms), welche Adressen es gibt.

**Anmeldungen stehen im Log** (seit 2026-09-25, AUDIT.md #79), Logger
`wawi.anmeldung`, also `docker compose … logs backend`:

| Ereignis | Zeile |
|---|---|
| Erfolg | `Anmeldung erfolgreich nutzer=<id>` — ohne IP |
| Fehlversuch | `Anmeldung fehlgeschlagen grund=unbekannt\|passwort\|deaktiviert ip=… konto=<id oder h:fingerabdruck>` |
| Sperre | `Anmeldung gesperrt sperre=herkunft\|konto+herkunft\|konto ip=… konto=h:…` |
| Passwort | `Passwort geaendert nutzer=…`, `Passwort gesetzt nutzer=… durch=…`, Wechsel abgelehnt/gesperrt |

**Nie eine E-Mail-Adresse:** eine unbekannte erscheint nur als Fingerabdruck
(`h:` + 12 Zeichen SHA-256) — im Adressfeld landet gelegentlich das Passwort.
Die Aufbewahrungsfrist ist Betreibersache (AUDIT.md Abschnitt C).
`tests/test_anmeldeprotokoll.py` prüft Zeilen und Datensparsamkeit.

**Caddy schreibt ein Zugriffslog** (seit 2026-09-25, AUDIT.md #79) nach stdout,
also `docker compose … logs caddy`. Ein Filter ersetzt `?token=` durch
`ENTFERNT` und wirft Authorization- und Cookie-Kopf raus; die IP bleibt. Die
Menge begrenzt `logging` in der Compose-Datei (10 MB × 3). Geprüft mit dem
echten `caddy:2-alpine` (v2.11.4) in `tests/test_caddy.py`: `caddy validate`,
dann eine Anfrage mit Token, Kopf und Cookie gegen einen gehärteten Caddy —
im Log steht die Anfrage, kein Geheimnis. **Wer die Caddyfile ändert, lässt
den Test mit vorhandenem Image laufen**; ohne Image überspringt er.

**bcrypt läuft im Threadpool** (seit 2026-09-25, AUDIT.md #99):
`helpers.verify_password_async`/`hash_password_async`. Direkt im async-Endpunkt
aufgerufen, hielt jede Anmeldung die Ereignisschleife des einzigen Prozesses an
— zehn gleichzeitige Anmeldungen ließen `/health` 1,5 s warten.
`tests/test_bcrypt_im_threadpool.py` sucht in jeder `async def` unter `routes/`
nach einem direkten Aufruf.

**Ein Passwortwechsel beendet alle Sitzungen** (seit 2026-09-24, AUDIT.md #80).
Jedes Token trägt `tv`, die `token_version` des Nutzers bei der Ausstellung;
`change-password` und `set-password` zählen sie hoch (`auth._passwort_setzen`),
`get_current_user` lehnt jede andere Version mit 401 ab — Anmelde- **und**
Download-Token. Vorher blieb ein abgegriffenes Token nach einem Admin-Reset
bis zu 24 Stunden gültig.

- **Versionsnummer, kein Zeitvergleich.** Der Vorschlag aus dem Audit
  verglich `iat` mit `password_changed_at`; `iat` hat nur Sekunden, und eine
  Anmeldung in derselben Sekunde nach dem Wechsel wäre abgelehnt worden.
- **Kein Massen-Logout beim Deploy:** fehlt `tv` im Token und `token_version`
  am Nutzer, gilt beides als 0.
- **Wer sein eigenes Passwort ändert, bleibt angemeldet:** `change-password`
  liefert ein neues `access_token`, die Profilseite legt es in `localStorage`.
  Dasselbe bei `set-password` auf den eigenen Zugang. Alle anderen Geräte
  sind abgemeldet.
- `token_version` steht in keinem Modell und lässt sich über
  `PUT /users/{id}` nicht setzen (`UserUpdate` kennt es nicht).

**„Passwort ändern" ist gebremst wie der Login** (seit 2026-09-24, AUDIT.md
#81): `rate_limit.password_change_limiter`, je Nutzer-ID, Grenze und Fenster
des Kontos (10 in 15 Minuten), darüber 429 mit `Retry-After`. Geprüft wird
**vor** bcrypt; ein Erfolg räumt den Zähler. Vorher ließ sich das aktuelle
Passwort mit einem Sitzungstoken ungebremst raten und danach ein eigenes
setzen. **Bewusst ein eigener Zähler, nicht der des Logins** — sonst sperrte
wer mit einem gestohlenen Token rät, den echten Nutzer aus der Anmeldung aus.

### 5.9 Druckdaten am E-Mail-Versand

Die Positionsanhänge (`item.attachments[]`, Referenzen auf `customer_files`)
lassen sich beim Versand **einzeln an- und abwählen**. Vier Belege können sie
mitschicken: Einkaufsanfrage, Angebot, Auftragsbestätigung, Bestellung. Die
**Rechnung nicht** — ihr Positionsmodell kennt gar keine `attachments`.

- **Auswahlliste:** `GET /api/print-files/{document_type}/{document_id}`
  (`routes/customer_files.py` → `helpers/attachments.collect_print_files`).
  Ein Eintrag je Datei, dedupliziert über `file_id`, mit allen Fundstellen in
  `positions[]` und den Lieferanten in `supplier_ids[]`.
- **Vorbeleg-Kette:** `PRINT_FILE_SOURCES` läuft die Eltern transitiv ab
  (AB → Bestellung → Angebot → Einkaufs-/Verkaufsanfrage, max.
  `MAX_PRINT_FILE_DEPTH`, mit Zyklusschutz). Ohne das fehlten genau die
  Dateien, die am Anfang der Kette hochgeladen und nie an den Folgebeleg
  kopiert wurden.
- **Versand:** Alle vier Endpunkte nehmen `selected_file_ids`.
  `resolve_selected_print_files` macht daraus Anhänge — **leere oder fehlende
  Auswahl ⇒ keine Druckdaten**. Einzige Ausnahme ist die Einkaufsanfrage: fehlt
  `selected_file_ids` ganz, greift dort weiter der alte Schalter
  `include_attachments` (ältere Aufrufer und `test_email_modal.py`).
- **Vorauswahl im UI:** Einkaufsanfrage **alles an** (sie hat Druckdaten schon
  immer mitgeschickt), Angebot/AB/Bestellung **alles aus** — dort gingen nie
  welche mit, und ein Versand soll das nicht unbemerkt ändern.
- **Je Empfänger:** Die Einkaufsanfrage geht an mehrere Lieferanten. Die
  Auswahl liegt deshalb als `{ email: [file_id] }` im Modal.
- **Sichtbar sind immer alle Dateien** — die Lieferantenzuordnung steuert nur
  Vorauswahl und Gruppierung, nie die Sichtbarkeit. `groupFilesBySupplier`
  liefert `own` / `unassigned` / `foreign`, `preselectedFileIds` hakt `own` +
  `unassigned` an. Fremde Dateien stehen ungehakt darunter („Zugeordnet zu
  &lt;Lieferant&gt;") und lassen sich zuwählen: mal geht eine Nachproduktion an
  einen zweiten Lieferanten, und wer die Datei nicht sieht, kann sie auch
  nicht mitschicken. Frühere Versionen filterten die Liste — dabei
  verschwanden Dateien wortlos, und bei einer frei eingetippten Adresse
  (kein `supplierId`) war sie sogar komplett leer.
- **Mehrere Postfächer je Lieferant:** Der Stamm kennt `email_inquiries`,
  `email_orders`, `email_print_data` (Druckdatenbearbeitung) und die
  `contacts[]`. `supplierEmailOptions` bietet alle im Dropdown an, gruppiert je
  Lieferant; der Wert ist `"<supplierId>|<email>"`. Jede behält damit die
  Lieferantenzuordnung — vorher ging nur `email_inquiries`, jede weitere Adresse
  musste getippt werden und verlor die Zuordnung samt richtiger Vorauswahl.
  Ein Suchfeld darüber filtert nach Name, Adresse und Postfach-Bezeichnung
  („druck" findet die Druckdaten-Postfächer aller Lieferanten). Trifft der
  **Name**, bleiben alle Postfächer stehen — sonst müsste man erst den
  Lieferanten und dann nochmal die Adresse suchen.
- **`shared/SearchField.jsx`** ist das Suchfeld über allen drei
  Empfänger-Dropdowns (Einkaufsanfrage, Bestellung, Angebot/AB). Es kapselt nur
  Eingabefeld und Trefferanzeige — **gefiltert wird beim Aufrufer**, weil die
  Trefferregeln sich unterscheiden: beim Lieferanten zählt die
  Postfach-Bezeichnung, beim Kunden die Kundennummer. Bezugsgröße der Anzeige
  („3 von 12") sind jeweils nur die Einträge mit Adresse; wer keine hat, steht
  ohnehin nie zur Wahl.
- **Die Zeile „Anhänge: …" im Mailtext folgt der Auswahl.** Versand und Text
  benutzen dieselbe Funktion `utils/attachments.filter_attachments_by_file_ids`
  (deshalb liegt sie in `utils/`, nicht in `routes/helpers/` — `services/` darf
  nicht auf `routes/` zeigen). Läuft beides auseinander, nennt die Mail eine
  Datei, die nie ankam.
- Frontend: `shared/usePrintFiles.js` (Laden, Auswahl, Lieferantenfilter) und
  `shared/PrintDataSelector.jsx` (Liste), eingebunden in
  `purchase/inquiry/PurchaseInquiryEmailModal.js`, `sales/quote/EmailModal.js`
  (Angebot **und** AB) sowie `purchase/purchase-order-detail/EmailModal.js`.

> **Zum Testen nie `send-email` aufrufen** — Resend verschickt mit gültigem Key
> echte Mails. `tests/test_print_file_selection.py` prüft deshalb nur den
> Auswahl-Endpunkt und die Filterfunktion.

### 5.9a Wer bekommt Post, und was davon bleibt

Zwei Regeln in `routes/helpers/versand.py`, seit 2026-09-10 (AUDIT.md #7).
Vorher war der Empfänger ein freies Textfeld, und ein versendeter Beleg
hinterließ **im System keine Spur** — die einzige Kopie lag bei Resend.

```python
herkunft = await pruefe_empfaenger(db, recipient_email, current_user,
                                   kunden_ids=(quote.get("customer_id"),))
...
assert_mail_versendet(result, "Das Angebot")   # aus helpers/mail_result.py
await protokolliere(db, belegart="sales_quote", beleg_id=quote_id, ...)
```

`pruefe_empfaenger` und `protokolliere` liegen in `routes/helpers/versand.py`,
`assert_mail_versendet` in `routes/helpers/mail_result.py` (AUDIT.md #16).

**Der Empfänger muss zum Beleg gehören.** `herkunft_von` stuft ein:

| Herkunft | Bedeutung |
|---|---|
| `stamm` | genau diese Adresse steht beim Kunden/Lieferanten des Belegs (Stammfeld **oder** Ansprechpartner) |
| `domain` | dieselbe Domain wie eine Stammadresse |
| `intern` | ein **aktiver** Mitarbeiter oder die Firma selbst — deaktivierte und pseudonymisierte zählen seit 2026-09-24 nicht mehr (AUDIT.md #93), sonst blieb ein Ausgeschiedener samt seiner Domain Empfänger jedes Belegs |
| `frei` | keins davon — für einen Mitarbeiter ein **403** |

- **Die Domain ist Absicht, keine Nachlässigkeit.** „Schicken Sie das auch an
  meinen Kollegen in der Disposition" ist Alltag; eine harte Positivliste
  machte daraus einen Stammdaten-Vorgang, und der Beleg ginge stattdessen über
  Outlook raus — wo gar nichts mehr nachvollziehbar ist.
- **Freemail öffnet die Nachbarschaft nicht** (`FREEMAIL`). Ein Kunde mit einer
  `@gmail.com`-Adresse ist normal; zählte seine Domain, wäre jede
  Privatadresse der Welt wieder erlaubt. Exakt gilt sie weiter. `qq.com` und
  `163.com` stehen mit drin — die Lieferanten sitzen in Ostasien.
- **Die Einkaufsanfrage kennt alle Lieferanten** (`alle_lieferanten=True`): ihr
  Versand-Dialog bietet sie bewusst alle an (§5.9), eine Nachproduktion geht
  regelmäßig an ein zweites Haus. **Beim Angebot gilt das nicht** — dort bleibt
  es beim Kunden des Belegs, sonst wäre die Regel wertlos.
- **Administratoren dürfen darüber hinaus.** Den Fall gibt es (Steuerberater,
  Spediteur, Handelsvertreter); der einzige andere Ausweg wäre, dafür
  Ansprechpartner zu erfinden — und damit die Stammdaten zu verderben, auf
  denen die Regel steht. Der Versand steht dann als `frei` im Protokoll.
- **Die Abweichungs-Mail geht nur an den Kunden** (§5.5) — der Lieferant steht
  nicht in ihrer Positivliste.
- **Nicht ins Frontend spiegeln.** Die Regel läuft ausschließlich serverseitig;
  eine Vorprüfung im Browser wäre die nächste Spiegelung (§7), die
  auseinanderläuft. Die Absage sagt stattdessen, wie es doch geht.

> **Der Freitext einer Mail ist Text, kein Markup.** Er läuft durch
> `utils/mail_guard.clean_text_block` — bei Angebot, AB, Rechnung, Bestellung
> und Einkaufsanfrage in `services/email_service.py` (die Rechnung baute ihre
> Mail bis 2026-10-13 in `routes/invoices.rechnungs_mail_html`, escaped seit
> 2026-09-24, AUDIT.md #65; vorher stand der Freitext dort roh im HTML, samt
> Kundennamen; §5.9c). Wer eine Mail außerhalb von
> `email_service` baut, escaped jeden eingesetzten Wert.
> `tests/test_rechnungs_mail_escaped.py` sucht in jedem Versender unter
> `routes/` nach einem Request-Wert, der unverändert in einem f-String steht.
>
> **Gespeicherte Werte ebenso** (seit 2026-09-25, AUDIT.md #72). In
> `email_service` läuft jeder Wert aus der Datenbank durch `_e()` —
> Produktname, Artikelnummer, Konditionen, Optionslabels aus den
> Produkteinstellungen (`_tr_setting`), Schmückungen (`_decorate`),
> RPT-Angaben, Anhangsnamen, der eigene Firmenname —, Notizen durch
> `clean_text_block`. Template-Werte escaped `template_renderer` selbst; dort
> nicht doppelt. **Der Absender im From-Kopf bleibt roh**: er ist kein HTML.
> `tests/test_mail_stammdaten_escaped.py` füllt jedes Textfeld mit Markup und
> verlangt es in keiner Vorlage roh.

**Absender: der versendende Mitarbeiter** (seit 2026-11-26,
`services/absender.py`, Helfer `helpers/versand.absender_des_nutzers`).
Vorher stand in jeder Mail „{Firmenname} <SENDER_EMAIL>“ ohne Reply-To, und
der Firmenname war ein Zustand am Singleton (`EmailService.set_company_name`,
von der Abweichungs-Mail nie gesetzt).

| Fall | `from` | `reply_to` |
|---|---|---|
| Weg A (Vorgabe) | `"Vorname Nachname – Firma" <SENDER_EMAIL>` | Adresse des Mitarbeiters |
| Weg B: Domain der Adresse in `MAIL_FROM_DOMAINS` | `"Vorname Nachname – Firma" <adresse.des.mitarbeiters>` | dieselbe |
| ohne Namen | `"Firma" <…>` | wie oben |
| ohne gültige Adresse | Weg A | keins |

- **Kein Singleton-Zustand:** `send_email(…, absender=…)` bekommt den
  Absender je Aufruf; der Firmenname kommt je Aufruf aus `company_settings`.
  Alle sechs Versender rufen `absender_des_nutzers(db, current_user)` und
  geben ihn an `send_email` und das Protokoll – `tests/test_mail_absender.py`
  hält das per Sucher fest. `set_company_name` setzt keine Route mehr; die
  Methode bleibt für `_format_sender` (Rückfall ohne `absender`) und das
  ungenutzte `text_to_html_email`.
- **Kopf-Sicherheit:** Steuerzeichen (auch Zeilenumbrüche) und `" \ < >`
  fallen aus dem Anzeigenamen, der Rest steht in Anführungszeichen, höchstens
  120 Zeichen – immer genau eine Adresse, kein zweiter Kopf. Kein HTML: `&`
  bleibt `&`.
- **Weg B nur mit bei Resend bestätigter Domain** – sonst lehnt Resend jede
  Mail dieser Mitarbeiter ab. Vergleich ohne Groß-/Kleinschreibung, exakte
  Domain (keine Subdomains).
- **Protokoll:** `sender_address` (tatsächliche Absenderadresse) und
  `reply_to` stehen am Eintrag; `shared/Versandprotokoll` zeigt „Antwort an …“
  (nur eine Adresse mit „@“). Auskunft: beide in `MITARBEITERANGABEN` (nicht
  in Kunden-/Lieferantenauskunft) und in der Mitarbeiterauskunft; beim
  Löschen des Mitarbeiters ersetzt `adressen_durch_kennung` seine Adresse dort
  durch seine Kennung, wie bei `sent_by`.
- **Vorschau:** jede `*/email-preview` (und die Abweichungs-Vorschau) liefert
  `absender: {from, reply_to}`; `shared/EmailPreviewPanel` (Angebot, AB,
  Bestellung, Einkaufsanfrage, Rechnung) zeigt „Von: … · Antwort an: …“. Der
  Abweichungs-Dialog zeigt es noch nicht.
- **Die Signatur hängt nicht am Absender**: unter jeder der fünf Belegmails
  steht eine der drei pflegbaren Firmensignaturen (Einkauf, Verkauf,
  Buchhaltung, §5.9c „Mail-Signaturen“), darüber je nach Einstellung der
  persönliche Teil des Absenders. Absender (Mitarbeiter) und Firmenblock
  (Abteilung/Firma) liegen damit bewusst auseinander.

**Eigenes Postfach (SMTP)** (seit 2026-12-01, `services/smtp_versand.py`,
`routes/helpers/postfach.py`, Endpunkte `/auth/smtp` in `routes/auth.py`).
Ein Mitarbeiter hinterlegt im Profil die Zugangsdaten seines Postfachs; dann
gehen **alle** seine Belegmails (die sechs Versender) per SMTP von dort statt
über Resend.

- **Drei Teile müssen zusammenkommen**, sonst gilt Weg A/B wie bisher:
  Schlüssel `SMTP_SECRET_KEY` (§8), Mailserver in den Firmendaten
  (`smtp_host`, `smtp_port`, setzt der Admin unter Einstellungen → E-Mail →
  Mailserver) und vollständige Zugangsdaten am
  Nutzer. Entschieden wird allein in `versand.absender_des_nutzers`: dann
  `weg = "SMTP"`, `from` und `reply_to` = Absenderadresse des Postfachs,
  Anzeigename wie bei Weg A/B, `absender.smtp` trägt den Zugang
  (`services.absender.SmtpZugang`, Passwortfeld ohne `repr`).
- **Port nur 465 (SSL/TLS) oder 587 (STARTTLS, Pflicht)**, Vorgabe 587;
  Host nur als Hostname (`models/settings.pruefe_smtp_host`). Zertifikat wird
  geprüft, 30 s Zeitlimit.
- **Der Admin pflegt den Server unter Einstellungen → E-Mail → Mailserver**
  (seit 2026-12-02, vorher im Formular „Unternehmen“), gespeichert über den
  eigenen Endpunkt `PUT /company-settings/mail-server` (Rumpf
  `{smtp_host, smtp_port}`, Antwort dasselbe; nur Admin, sonst 403; 422 bei
  ungültigem Host/Port; 409, solange es noch keine Firmendaten gibt). Er
  schreibt nur `smtp_host`, `smtp_port`, `updated_at`; die Regeln stehen
  einmal in `models/settings.MailServerEingabe`, von der
  `CompanySettingsCreate` erbt. `PUT /company-settings` nimmt `smtp_*` weiter
  an, lässt den Mailserver aber stehen, wenn `smtp_host` im Rumpf fehlt – und
  das Firmendaten-Formular schickt ihn **nicht** mehr mit
  (`useCompanySettings.speicherRumpf`), sonst überschriebe es einen
  inzwischen im E-Mail-Reiter geänderten Server mit dem beim Laden gelesenen.
- **Am Nutzer unter `smtp`**: `username`, `password_enc` (Fernet,
  `utils/geheimnis.py`, Schlüssel = SHA-256 aus `SMTP_SECRET_KEY`),
  `from_address` (leer = Adresse des Zugangs), `bcc_self`, `updated_at`,
  `verified_at`. **In keinem Modell** (`User`, `UserUpdate`): kein
  `response_model` gibt es aus, `PUT /users/{id}` setzt es nicht. Auskunft
  ohne `password_enc` (`IMMER_OHNE`, Projektion am Zugang), Pseudonymisieren
  entfernt `smtp` ganz.
- **Endpunkte, nur der eigene Zugang:** `GET /auth/smtp` (Stand, nie ein
  Passwort), `PUT /auth/smtp` (Passwort beim ersten Mal Pflicht, danach leer =
  unverändert; Änderung an Benutzer, Passwort oder Absender leert
  `verified_at`; 503 ohne Schlüssel oder Mailserver), `DELETE /auth/smtp`,
  `POST /auth/smtp/test` (eine Testmail **nur an die eigene Absenderadresse**,
  setzt `verified_at`; 502 mit Meldung; 5 Versuche in 10 Minuten,
  `rate_limit.smtp_test_limiter`).
- **Kein Rückfall auf Resend**, wenn SMTP scheitert: die Meldung
  (`smtp_versand.meldung_fuer`, z. B. „Anmeldung abgelehnt … App-Passwort“)
  kommt über `assert_mail_versendet` als 502 beim Nutzer an.
  `Versandschutz` lässt einen SMTP-Nutzer ohne `RESEND_API_KEY` durch, die
  Bremse je Nutzer gilt für beide Wege.
- **Teilablehnung = keine Mail**: Umschlag einzeln (`MAIL FROM`/`RCPT TO`),
  lehnt der Server einen Empfänger ab, folgt `RSET` statt `DATA`. Bcc und
  „Kopie an mich“ nur im Umschlag, nie im Kopf.
- **Protokoll:** `versandweg` (`"smtp"`/`"resend"`) am Eintrag, vom Zugang
  sonst nur die Adresse (`sender_address`). Ins Log nie Passwort, nie volle
  Adressen.
- **Schlüssel weg oder gewechselt** ⇒ gespeicherte Passwörter unlesbar;
  `GET` meldet `passwort_lesbar: false`, Versand und Test sagen „Passwort im
  Profil neu eintragen“. Kein 500.
- Tests: `tests/test_eigenes_postfach.py` (smtplib und Resend als Attrappe,
  Endpunkte in-process und gegen die API, keine Verbindung).
- Frontend: `settings/EigenesPostfachKarte.jsx` (Profil; Abschnitt
  „Postfach“ unter dem Abschnitt „E-Mail-Signatur“, der über die Prop
  `signatur` hineinkommt und selbst speichert, §5.9c „Eigenes HTML“), `settings/mail-server/`
  (`MailServerReiter` + `useMailServer` + `MailServerSection`, Reiter
  „Mailserver“ in `settings/EmailEinstellungenPage.js`, `?tab=mailserver`;
  Nicht-Admins sehen die Werte schreibgeschützt), Markierung „über eigenes
  Postfach“ in `shared/Versandprotokoll.jsx`.

**Jeder gelungene Versand steht in `sent_emails`** — Empfänger, Herkunft,
Betreff, Anhangs**namen**, Beleg und `sent_by` (die Nutzer-ID, §5.11).

- **Geschrieben wird erst nach `assert_mail_versendet`**: ein Eintrag heißt
  „ist rausgegangen", nicht „wurde versucht" (§AUDIT #16).
- **Eine eigene Sammlung, kein Feld am Beleg.** Ein Protokoll im Beleg
  verschwindet mit ihm und lässt sich nicht quer abfragen — „welche Belege
  gingen an eine fremde Domain?" ist die Frage des Ernstfalls.
- **Die Einkaufsseite schreibt keinen `customer_id`.** Sonst stünde die
  Lieferantenadresse in der Kundenauskunft — genau die Bezugsquelle, die
  `INTERN_IM_KUNDENEXPORT` sonst herausnimmt (§5.12). Die Mitarbeiterauskunft
  gibt den Eintrag ohne `recipient`: **wer** die Mail bekam, ist die Angabe
  über eine andere Person.
- Gelesen wird je Beleg über `GET /<beleg>/{id}/mails`. Die Endpunkte liegen
  **in ihrem Fachrouter**, damit der Modul-Wächter (§5.8) greift; ein
  Sammel-Endpunkt bräuchte ein Modul, das es nicht gibt.
- Frontend: `shared/Versandprotokoll.jsx`, auf der Detailseite von Angebot, AB,
  Bestellung und Einkaufsanfrage. Die Rechnung hat keine Detailseite — dort
  steht es im Versand-Dialog.
- **Bremse und Wiederholungsschutz** (seit 2026-09-25, AUDIT.md #94):
  jeder der sechs Versender hängt an `Depends(versandschutz)`
  (`helpers/versandschutz.py`) und ruft `schutz.pruefen(…)` **nach** der
  Empfängerprüfung und **vor** dem Rendern. Ohne `RESEND_API_KEY` kommt das
  503 jetzt, bevor ein PDF samt ZUGFeRD entsteht; je Nutzer höchstens
  `MAIL_MAX_PER_USER` (30) Vorgänge in `MAIL_WINDOW_SECONDS` (600), sonst 429
  mit `Retry-After`; derselbe Beleg an dieselbe Adresse, während der erste
  Aufruf noch läuft (Doppelklick) oder innerhalb von 60 s nach einem
  Protokolleintrag, ist ein 409. Die Abweichungs-Mail sperrt je **Position**
  und ohne Protokollabgleich. Zähler im Prozess wie beim Login (`--workers 1`).
  `tests/test_versandschutz.py` hält die Reihenfolge in allen sechs fest.
- **Ins Container-Log gehen keine Adressen** (seit 2026-09-25, AUDIT.md
  #113). Ein gescheiterter Versand loggt `utils/mail_guard.nur_domain`
  (`…@firma.de`) und die ebenso gekürzte Fehlermeldung, ohne Traceback. Der
  Transport-Webhook loggt nur Status und Länge seiner Antwort, nie die Antwort
  selbst. `tests/test_log_ohne_adressen.py` sucht nach Log-Aufrufen mit
  `<antwort>.text`.
- **Die Löschfrist legt der Betreiber fest** (seit 2026-09-25, AUDIT.md #120):
  `SENT_EMAILS_AUFBEWAHRUNG_TAGE` in `server.env`, in Tagen. Beim Start setzt
  `versand.versandprotokoll_frist` daraus den ablaufenden Index
  `sent_email_frist` auf `sent_at`; MongoDB löscht ältere Einträge dann etwa
  minütlich selbst. **Leer heißt unbegrenzt**, wie vorher; wer die Variable
  leert, entfernt den Index wieder. Ein unlesbarer Wert („6 Jahre", 0) hält
  den Start an. Geändert wird über Entfernen und Neuanlegen, nicht über
  `collMod` — das darf `wawi_app` (§8) nicht. Welche Zahl gilt, ist eine
  Frage an den Steuerberater (sechs Jahre nach § 257 HGB sind üblich);
  `tests/test_versandprotokoll_frist.py` wartet auf das echte Löschen.

> Ein `pytest` darf `send-email` weiterhin **nicht** aufrufen (§5.9). Dass jeder
> Versender geprüft wird und protokolliert, hält `tests/test_versandprotokoll.py`
> deshalb mit einem **Sucher** über alle Funktionen unter `routes/` fest, die
> `send_email` rufen — Reihenfolge eingeschlossen.

### 5.9b Mehrere Empfänger in einer Mail

Seit 2026-09-17 gehen mehrere Adressen **desselben Hauses** in einer einzigen
Mail raus und stehen dort gemeinsam im `To`. Vorher schickte die Oberfläche je
Adresse einen eigenen Aufruf und damit eine eigene Mail — der Einkauf und die
Druckdatenabteilung desselben Lieferanten wussten nichts voneinander, und eine
Antwort ging nur an einen von beiden.

> **Gebündelt wird je Firma, niemals darüber hinaus.** Der Versand-Dialog der
> Einkaufsanfrage bietet bewusst **alle** Lieferanten an (§5.9). Eine
> gemeinsame Mail zeigte Lieferant A, dass dieselbe Anfrage beim Wettbewerber
> liegt. Das ist der eigentliche Grund, warum die Gruppierung existiert — nicht
> die Zahl der Mails.
>
> **Der Server prüft das auch** (seit 2026-09-24, AUDIT.md #140) — vorher
> stand es allein in der Oberfläche. Der Versand der Einkaufsanfrage ruft
> `pruefe_empfaenger_liste(…, nur_ein_haus=True, fuer_lieferant=filter_supplier_id)`:
> alle externen Adressen eines Aufrufs müssen einem gemeinsamen Lieferanten
> zugeordnet sein (Stammadresse oder dessen Domain), sonst 422; steht
> `filter_supplier_id`, muss es genau dieser sein — der Inhalt ist auf ihn
> zugeschnitten. Interne Adressen und die eigene Domain zählen nicht mit;
> eine freie Adresse (nur Admins) lässt sich keinem Haus zuordnen und geht
> nur allein.

| Beleg | Bündelung |
|---|---|
| Angebot, Auftragsbestätigung | eine Mail — der Beleg gehört zu **einem** Kunden |
| Bestellung | eine Mail — sie geht an **einen** Lieferanten |
| Einkaufsanfrage | **je Lieferant eine**, über `groupRecipientsBySupplier` |
| frei eingetippte Adresse | je eine eigene — die Firma ist unbekannt, und Raten wäre genau der Fehler |

- **Die Endpunkte nehmen `recipient_emails` als Liste.** `recipient_email`
  (Einzahl) bleibt als Rückfallweg gültig; ältere Aufrufer und ein Teil der
  Tests schicken nur den. Beides löst `helpers/versand.empfaenger_liste` auf,
  das zugleich entdupliziert — dieselbe Adresse zweimal im `To` ist für den
  Empfänger ein Fehler, keine Betonung.
- **`pruefe_empfaenger_liste` prüft jede Adresse**, nicht nur die erste. Sonst
  schützte eine erlaubte Adresse vorn eine fremde dahinter, und die Regel aus
  §5.9a wäre über einen einzigen Aufruf umgangen. Die erlaubten Adressen lädt
  es **einmal** und nicht je Empfänger — bei der Einkaufsanfrage
  (`alle_lieferanten`) liefe sonst der ganze Lieferantenstamm mehrfach durch
  die Datenbank.
- **Die Druckdaten einer gemeinsamen Mail sind die Vereinigungsmenge.** Die
  Auswahl liegt im Dialog weiter je Adresse (`{ email: [file_id] }`); wer eine
  Datei für eines der Postfächer angehakt hat, will sie beim Lieferanten haben.
  Eine gemeinsame Mail kann nur *eine* Auswahl tragen.
- **Ein Protokolleintrag je Empfänger, nicht je Mail** (`protokolliere_viele`).
  Die Frage des Ernstfalls lautet „welcher Beleg ging an welche Adresse", und
  die ist nur zu beantworten, wenn jede Adresse einzeln auffindbar bleibt. Dass
  mehrere Einträge **eine** Mail waren, hält `dispatch_id` fest; `co_recipients`
  nennt die übrigen Adressen derselben Mail. Die Herkunft steht je Adresse
  einzeln — eine kann im Stammsatz stehen, die zweite nur auf derselben Domain.
- **Die Anzeige bündelt wieder** (`shared/Versandprotokoll.jsx`,
  `gruppiereNachVersand`): eine Zeile je Mail, die Empfänger darin
  untereinander, jeder mit seiner eigenen Herkunft. Die Überschrift zählt
  Mails und nennt die Empfängerzahl nur, wenn sie abweicht; die Warnung über
  fremde Adressen zählt dagegen **Empfänger** — eine fremde Adresse bleibt
  eine, auch neben zwei erlaubten in derselben Mail. Alle sechs Einbindungen
  hängen an dieser einen Komponente.

  > **Altbestand hat keine `dispatch_id`.** Alle davon unter `undefined`
  > zusammenzufassen machte aus der gesamten bisherigen Historie eine einzige
  > Mail — jeder solche Eintrag bekommt deshalb seinen eigenen Schlüssel.
- `services/email_service.send_email` nimmt `to` als Adresse **oder** Liste;
  Resend erwartet ohnehin ein Array.

> `tests/test_versandprotokoll.py` prüft die **Absicht**, nicht den
> Funktionsnamen: der Sucher akzeptiert `pruefe_empfaenger(` und
> `pruefe_empfaenger_liste(`, ebenso beide Protokollformen. Ohne das hätte die
> Umstellung auf Listen ihn stillschweigend entschärft — und genau das soll er
> verhindern.

**Was der Versand am Beleg ändert** (seit 2026-10-12, AUDIT.md #142): Er
setzt `sent_at` und hebt **nur einen Entwurf** auf `sent`
(`versand.markiere_versendet`, Regel in `VERSAND_HEBT`). Jeder andere Status
bleibt stehen.

| Beleg | wird `sent` aus | bleibt z. B. |
|---|---|---|
| Angebot | `draft` | `approved`, `ordered`, `merged` |
| AB | `draft`, `pending` | `confirmed`, `cancelled` |
| Einkaufsanfrage | `draft`, `pending` | `quoted`, `ordered` |
| Rechnung | `draft` | `paid`, `overdue`, `storniert` |
| Bestellung | — (kennt `sent` nicht) | alles |

Vorher schrieb jeder Versender `status: "sent"` ohne Bedingung. Eine Mail ist
aber ein Ereignis, kein Schritt im Ablauf — und ein Beleg wird oft ein zweites
Mal verschickt, als Kopie oder mit geänderter Adresse:

- eine **bezahlte** Rechnung stand danach wieder offen im **Mahnwesen** (es
  liest `sent`/`overdue`) und war wieder änderbar (§5.6a);
- eine **bestellte** Bestellung fiel aus **Wareneingang und Produktionsplan**,
  die nur `ordered`/`delivered` lesen — `sent` steht nicht einmal in
  `PurchaseOrderStatus` (#78), das Bearbeiten scheiterte danach mit 422;
- ein **freigegebenes** Angebot fiel zurück, „Bestellung erzeugen" und
  „Bestellt" lehnten danach mit „muss zuerst freigegeben werden" ab.

Die Bedingung steht **im Filter** des Updates, nicht in einem vorherigen
Lesen: sonst überschriebe ein Versand eine Zahlung, die zwischen Lesen und
Schreiben gebucht wurde. Neue Versender rufen `markiere_versendet` **nach**
`assert_mail_versendet`; `tests/test_versandstatus.py` hält das per Sucher
fest und meldet jedes andere `"status": "sent"` unter `routes/`.

> **Altbestand:** `python -m scripts.repair_versandstatus` (im Container,
> erst ohne `--apply`) holt Belege zurück, die der alte Versand verschoben
> hat — aber nur, wo der Beleg selbst belegt, wie weit er war (Lieferung, AB,
> Freigabe, Zahlung, Mahnung, Storno, Folgebeleg). Ohne Spur bleibt `sent`
> stehen. Ablauf in `deploy/README-Server.md`, Abschnitt 8b.

### 5.9c Angebots-, AB- und Rechnungs-Mail an den Kunden, Einkaufsanfrage und Bestellung an den Lieferanten

Seit 2026-10-13 sind die Mails zu **Angebot**, **Auftragsbestätigung** und
**Rechnung** reine Anschreiben, mit dem Betreiber abgestimmt. Alles
Fachliche steht im angehängten PDF. Die Rechnung hat eigene Texte (unten,
„Rechnung“). Unterschrieben wird mit einer der drei Firmensignaturen (unten,
„Mail-Signaturen“): Angebot und AB mit „Verkauf“, die Rechnung mit
„Buchhaltung“.

```
{Anrede},
<Einleitung je Belegart>
<Freitext aus dem Versand-Dialog, falls vorhanden>
<Schlusssatz je Belegart>
<Grußformel>
<Signatur: persönlicher Teil (je nach Einstellung) + Firmenblock mit Logo>
```

- **Weggefallen:** der graue Kasten mit Nummer, Datum, Gültigkeit und
  Konditionen, die Positionsliste, die Nettosumme, die Beleg-Anmerkungen
  (`notes`) und „Dies ist eine automatisch generierte Nachricht“. Alles stand
  doppelt, im PDF und in der Mail, und die Mail rechnete Preis je 1.000 und
  Menge selbst (`unit_price` × 1000, `quantity`) statt über die Helfer
  des PDFs (§5.4, §5.6b).
- **Unverändert:** Anhänge (Beleg-PDF, Druckdaten §5.9, gespeicherte und
  einmalige Anlagen), Empfängerprüfung (§5.9a), Bündelung (§5.9b),
  Versandschutz, Protokoll und `markiere_versendet`.
- **Nicht betroffen:** die Abweichungsmail behält ihren Aufbau.
  Einkaufsanfrage und Bestellung haben seit demselben Tag eigene Texte
  (unten, „Einkaufsanfrage und Bestellung“).
- **Die Texte stehen einmal**, in `services/email_service.KUNDENMAIL`, je
  Belegart (`quote`, `confirmation`, `invoice`) und Sprache (de/en/tr), wörtlich wie
  abgestimmt. Nicht ohne Rücksprache umformulieren. Gebaut wird über
  `EmailService.generate_customer_email_html`. Schlichtes HTML (Arial, 10pt,
  max. 600 px), ein Absatz je Teil, keine Kästen.
- **Der Freitext** läuft wie bisher durch `clean_text_block`, steht jetzt
  aber als normaler Absatz da, nicht mehr gelb hinterlegt.

**Anrede** (`email_service.anrede(kunde, empfaenger, sprache, interne=…)`,
reine Funktion). Persönlich nur bei **genau einem** externen Empfänger:

| Adresse des Empfängers (Groß/Klein egal) | Anrede |
|---|---|
| gehört genau einem Ansprechpartner mit `salutation` frau/herr und Nachnamen | dessen Nachname |
| gehört keinem Ansprechpartner, aber einer Stammadresse des Kunden (`email`, `email_order_confirmation`, `email_invoices`), Kunde mit `salutation` und `last_name` | der Kunde |
| sonst (mehrere Empfänger, „keine“ oder keine Anrede, fremde Adresse, Sammeladresse mehrerer Ansprechpartner) | neutral |

| | Frau | Herr | neutral |
|---|---|---|---|
| de | Sehr geehrte Frau X | Sehr geehrter Herr X | Sehr geehrte Damen und Herren |
| en | Dear Ms X | Dear Mr X | Dear Sir or Madam |
| tr | Sayın X Hanım | Sayın X Bey | Sayın Yetkili |

- Interne Adressen (aktive Mitarbeiter, Firmenadresse) zählen nicht mit:
  wer sich selbst in die Mail nimmt, macht aus „Sehr geehrte Frau X“ keine
  Sammelanrede. `render_quote_email` holt sie über
  `versand.erlaubte_adressen`, nur bei mehr als einem Empfänger.
- Passt die Adresse zu einem Ansprechpartner **ohne** Anrede, gilt die
  neutrale Form, auch wenn der Kunde selbst eine hat: die Adresse gehört dem
  Ansprechpartner.
- Der Nachname wird escaped (`_e`).
- **Das Angebots-PDF** (§5.5i) spricht mit denselben Formen an, über
  `anrede_fuer(person, sprache)` ohne Empfänger: den Kunden, oder einen am
  Angebot eindeutig auflösbaren Ansprechpartner.
- **Gespeichert** als `salutation` an `ContactPerson`/`ContactPersonCreate`
  (`models/common.Anrede`, auch beim Lieferanten vorhanden, dort ohne
  Oberfläche) und an `Customer`/`CustomerCreate` (`PUT /customers/{id}`
  nimmt `CustomerCreate`, ein eigenes Update-Modell gibt es nicht).
  Schlüssel `frau`, `herr`, `keine`; leer wird `None`, Großschreibung wird
  klein, alles andere 422.
- **Oberfläche:** Auswahl „Anrede“ (– / Frau / Herr) im
  Ansprechpartner-Formular (`CustomerContactsSection`) und bei den
  Grunddaten des Kunden (`CustomerBasicFields`). Wort über
  `shared/contactLabels.salutationLabel`; die Kontaktliste zeigt „Frau Erika
  Muster“.
- Beim Pseudonymisieren geht `salutation` mit (`loeschen.kunde_pseudonym`).

**Signatur:** die Firmensignatur „Verkauf“ (unten, „Mail-Signaturen“).
Persönlicher Teil darüber aus dem Profil des Absenders:

- `User.email_signature`, gesetzt nur vom Nutzer selbst über
  `PATCH /users/me` (Profilseite, Feld „E-Mail-Signatur“). Höchstens
  `auth.MAX_SIGNATUR` = 2000 Zeichen (sonst 422), außen bereinigt, leer oder
  `null` löscht sie. Nicht im Mitarbeiterformular und nicht in `UserUpdate`.
- Wird **nicht übersetzt**. Jede Zeile escaped, Umbrüche als `<br>`
  (`clean_text_block`).
- `email_service.signatur(user, company_settings)` (eigene Signatur, sonst
  Name + Firmenname/Telefon/E-Mail/Website) gilt nur noch, wenn die
  Firmensignatur abgeschaltet ist.
- Die Auskunft (§5.12) gibt sie mit dem Zugang heraus (`users` ganz, ohne
  Passwort); beim Pseudonymisieren geht sie (`loeschen.mitarbeiter_pseudonym`).

**Vorschau = Versand.** `routes/sales.render_quote_email` bekommt `belegart`,
`current_user` (Signatur) und `empfaenger` (Anrede), alle drei als
Pflicht-Schlüsselwörter, und liefert das Signatur-Logo als vierten Wert
(Versand: `inline_attachments`, Vorschau: `data:`). Der Versand gibt `recipient_emails` weiter, die
Vorschau (`POST /sales-quotes/{id}/email-preview`,
`/order-confirmations/{id}/email-preview`) nimmt dafür `recipient_emails`
(Liste) im Rumpf, ungeprüft und ohne Pflicht — sie verschickt nichts. Der
Dialog `sales/quote/EmailModal.js` schickt die Empfängerliste mit.
`tests/test_kundenmail.py` prüft Anrede, Signatur, Texte, die weggefallenen
Teile, die vier Aufrufe von `render_quote_email` (Sucher) und den Weg über
die API; `tests/test_mail_stammdaten_escaped.py` das Escaping.

> Die Vorlage der Verkaufsanfrage (`generate_inquiry_email_html`) ist am
> selben Tag entfallen: sie wurde nur noch von einem Test aufgerufen.

**Rechnung** (`POST /invoices/{id}/send-email`). Die eigene Vorlage
`routes/invoices.rechnungs_mail_html` (Kopf in der Markenfarbe mit Firmenname,
„Sehr geehrte Damen und Herren, &lt;Kunde&gt;“) gibt es nicht mehr; Versand und
Vorschau bauen über `routes/invoices.render_invoice_email` →
`generate_customer_email_html("invoice", …, felder=…)`.

```
{Anrede},
herzlichen Dank für Ihre Bestellung bei {Markenname}!
Anbei erhalten Sie Ihre Rechnung {Rechnungsnummer} vom {Datum}.
<Freitext aus dem Dialog, falls vorhanden>
Bei Rückfragen stehen wir Ihnen gerne unter {Rechnungsmail} oder unter {Telefon} zur Verfügung.
Mit freundlichen Grüßen
<Signatur „Buchhaltung“: Firmenblock mit Logo, ohne Person (Vorgabe)>
```

| Platzhalter | Quelle (`email_service.rechnungsfelder`) |
|---|---|
| Markenname | `company_settings.brand_name`, leer: `company_name` |
| Rechnungsnummer | `invoice_number` |
| Datum | `invoice_date`, sonst `created_at`; de/tr `TT.MM.JJJJ`, en `DD/MM/YYYY` (`belegdatum`, ohne Zeitzonenrechnung wie das PDF) |
| Rechnungsmail | `company_settings.invoice_email`, leer: `email` |
| Telefon | `company_settings.phone` |

- EN und TR wörtlich in `KUNDENMAIL["invoice"]`. Der Rückfrage-Satz hat
  drei Formen (`schluss`: `beide`, `mail`, `telefon`): fehlt einer der Wege,
  steht nur der andere da, ohne „oder“; fehlen beide, entfällt der Satz.
- Jeder Platzhalter wird escaped (`_e`); die Vorlage selbst ist Text. Ein
  fehlender Platzhalter bleibt leer statt eines Fehlers.
- **Die Signatur ist die Firma**: die Firmensignatur „Buchhaltung“ (unten,
  „Mail-Signaturen“), in der Vorgabe ohne persönlichen Teil. Bis 2026-12-02
  standen hier Firmenname, Straße, PLZ und Ort als Textzeilen
  (`email_service.firmensignatur`, entfallen).
- **Anrede** wie oben über `anrede()`; der Dialog hat nur einen Empfänger,
  `interne` greift erst bei mehreren.
- **Sprache nur im Mailtext.** Der Versand nimmt `language` (Vorgabe „de“),
  der Dialog (`accounting/modals/EmailModal.js`) belegt sie aus der
  Kundensprache vor (`OutgoingInvoicesTab.MAILSPRACHE`). Das Rechnungs-PDF
  kennt keine Sprache (`pdf_service.generate_invoice_html`) und bleibt
  deutsch.
- **Vorschau:** `POST /invoices/{id}/email-preview`, Rumpf `{language,
  message, recipient_emails}` (ohne Pflicht, ungeprüft, wie bei Angebot und
  AB), Antwort `{subject, html, language, attachment_name}`. Der Dialog
  bindet `shared/EmailPreviewPanel` ein und schickt den Empfänger mit.
- Betreff bleibt „Rechnung {Nummer}“ aus dem Dialog; Anhang, Empfängerprüfung,
  Versandschutz, Protokoll und `markiere_versendet` unverändert.
- **Firmendaten:** `brand_name` („Markenname“, Einstellungen → Unternehmen →
  Grunddaten) und `invoice_email` („E-Mail für Rechnungsrückfragen“,
  Kontaktdaten) an `CompanySettings`/`CompanySettingsCreate`; leer wird
  `None`. Beide stehen **nicht** in `oeffentlich.OEFFENTLICHE_FELDER`, also
  nicht im Impressum.
- Tests: `tests/test_kundenmail.py` (Teil 3 und 4: Texte, Datum, Rückfrage,
  Rückfälle, Signatur „Buchhaltung“, Escaping, Vorschau über die API),
  `tests/test_rechnungs_mail_escaped.py` (Escaping über den gemeinsamen Weg,
  der Sucher über alle Versender und dass `routes/invoices.py` keine eigene
  Vorlage mehr baut), `accounting/modals/EmailModal.test.jsx`.

**Einkaufsanfrage und Bestellung** (seit 2026-10-13, mit dem Betreiber
abgestimmt): eigene Texte in DE/EN/TR, eine persönliche Anrede aus den
Ansprechpartnern des Lieferanten und die Firmensignatur „Einkauf“ mit Logo
(unten, „Mail-Signaturen“).

```
{Anrede}
<Einleitung>                       Bestellung: mit Nummer, ggf. Versanddatum
<Positionsliste der Anfrage>        bzw. <Hinweisblock der Bestellung>
<Freitext aus dem Versand-Dialog, falls vorhanden>
<Schluss>
<Gruß>
<Signatur „Einkauf“: persönlicher Teil + Firmenblock (Tabelle mit Logo)>

```

| | Einkaufsanfrage | Bestellung |
|---|---|---|
| de | „für die folgenden Beutel bitte ich um Ihr Preisangebot und den Versandtermin:“ | „anbei unsere Bestellung {Nummer}. Bitte nehmen Sie sie so in die Produktion, dass sie am {Versanddatum} bei Ihnen versandt wird.“ |
| en | „please quote your price and shipping date for the following bags:“ | „please find attached our order {Nummer}. Please schedule production so that it ships from your site on {Versanddatum}.“ |
| tr | „aşağıdaki torbalar için fiyat teklifinizi ve sevk tarihini belirtmenizi rica ediyorum.“ | „{Nummer} numaralı siparişimiz ektedir. {Versanddatum} tarihinde sizden sevk edilecek şekilde üretime alınmasını rica ediyorum.“ |

Schluss und Gruß für beide: „Vielen Dank im Voraus.“ / „Mit freundlichen
Grüßen“, „Thank you in advance.“ / „Kind regards“, „Şimdiden teşekkür
ederiz.“ / „İyi çalışmalar“.

- **Die Texte stehen einmal**, in `services/email_service.LIEFERANTENMAIL`
  (`inquiry`, `order`), wörtlich wie abgestimmt; gebaut über
  `EmailService.generate_supplier_email_html` (Mitte als fertiges HTML).
  Nicht ohne Rücksprache umformulieren.
- **Versanddatum** = `order.shipping_date` über `belegdatum` (de/tr
  `TT.MM.JJJJ`, en `DD/MM/YYYY`). **Ohne Versanddatum entfällt der zweite
  Satz** (`termin`), die Nummer bleibt.
- **Bestellung – weggefallen:** grauer Kasten (Nummer, Datum, Lieferart,
  Termine, Zahlungsfrist), Positionsliste, Nettobetrag, „automatisch
  generierte Nachricht“. Alles Fachliche steht im PDF. **Geblieben** ist der
  Hinweisblock „Anmerkungen“/„Notes“/„Notlar“: Laufzettel-Hinweise vor den
  Bemerkungen der Bestellung (§5.13).
- **Einkaufsanfrage – geblieben:** die Positionsliste mit RPT-Zeilen, Staffeln,
  Druckdaten-Namen (nur die mitgeschickten), Positionsnotizen und den
  Anmerkungen der Anfrage, unverändert. Nur Rahmen, Texte und Signatur sind neu.
- **Die RPT-Zeile entsteht nur aus RPT-Angaben** (seit 2026-11-25): aus
  `rpt_infos`, ohne sie nur aus den `rpt_`-Einzelfeldern des Altbestands
  (`email_service._rpt_altfelder`), nie aus Feldern der Kundenseite. Vorher
  las der Rückfall `order_number`, `date`, `quantity` und
  `sales_price_per_1000` der Position – Tagesdatum, Anfragemenge und
  **Verkaufspreis** –, und jede Anfrage ohne RPT-Angabe (Nachbestellen mit
  Festpreis, Verkaufsanfrage ohne RPT) zeigte dem Lieferanten „25.11.2026 –
  10.000 – 100.00 €/1000“. Ebenso trägt eine Bestellposition ohne EK den
  Betrag 0, nie VK × Menge (`convert-to-purchase-order` über
  `bestellposition_betrag`). `tests/test_lieferantenmail_ohne_vk.py`.
- **Die Materialzeile nennt den Verbund** (seit 2026-11-25): „LDPE 50 µ,
  glänzend + PET 12 µ“ in Hauptzeile und jeder Alternative, dieselbe
  Reihenfolge wie die PDFs (`pdf_service._material_text`: Optik am
  Grundmaterial, Verbund dahinter, nur Einträge mit Material **und** Stärke,
  Name übersetzt in der Mailsprache); eine Schmückung bleibt am Grundmaterial.
  Vorher fehlte `compound_materials` in `_format_material_chunk`, und der
  Lieferant kalkulierte das falsche Material. `tests/test_lieferantenmail_verbund.py`.
- **Gruppen „Weitere Maße“ (`group_id`): eine gemeinsame Zeile nur, wenn sie
  für alle Positionen gilt** (seit 2026-11-25, `email_service._gruppen_zeile`,
  Mail und Positionsauswahl gleich). Das betrifft Produkt und Artikelnummer,
  Material, Druck, die kompakten Template-Werte, Positionsnotiz und die Namen
  der Druckdaten: ist eine Angabe überall gleich, steht sie einmal oben wie
  bisher (die Mail ist dann Zeichen für Zeichen die alte); sonst steht sie an
  jeder Position. Maße, Staffeln und RPT standen schon immer je Position.
  Unterscheiden sich die Template-Werte, entfällt die beschriftete Aufteilung
  (`split_group_specs`), weil sie keine Alternativen kennt. Vorher kam alles
  aus der **ersten** Position. `tests/test_lieferantenmail_gruppe.py`.
- **Freitext statt bearbeitbarer Einleitung (Nebenbefund).** Der Dialog der
  Einkaufsanfrage hatte zwei Textfelder „Einleitung“ und „Schluss“, vorbelegt
  mit den alten Texten und als `custom_text` mit einer Markierung „Position 1“
  geschickt; der Server zerlegte ihn per Regex. Ein umformulierter Schluss
  ohne die erwarteten Signalwörter ging dabei still verloren, und mit den
  neuen, festen Texten und der Anrede je Mail passen die Felder nicht mehr
  zusammen. Jetzt hat der Dialog wie die Bestellung ein Feld „Nachricht
  (optional)“ (`message`), der Freitext steht als Absatz **nach** der
  Positionsliste (`clean_text_block`). `custom_text` wird nicht mehr gelesen;
  `custom_intro`/`custom_closing` gibt es nicht mehr.

**Anrede** (`email_service.anrede_lieferant`, dieselbe Kernlogik wie
`anrede()`, `_angesprochene_person` + `_anrede_aus`). Persönlich nur bei
**genau einem** externen Empfänger, dessen Adresse genau einem
Ansprechpartner (`suppliers.contacts[]`) mit `salutation` frau/herr gehört.
Stammadressen des Lieferanten (`email_inquiries`, `email_orders`,
`email_print_data`, `email`) sind Sammelpostfächer → neutral; steht dieselbe
Adresse an genau einem Ansprechpartner, gilt er (wie beim Kunden).

| | Frau | Herr | neutral |
|---|---|---|---|
| de | Guten Tag Frau {Nachname}, | Guten Tag Herr {Nachname}, | Guten Tag, |
| en | Dear Ms {Nachname}, | Dear Mr {Nachname}, | Hello, |
| tr | {Vorname} Hanım, merhaba, | {Vorname} Bey, merhaba, | Merhaba, |

- Das Komma gehört zur Form (`LIEFERANTEN_ANREDEN`); Türkisch spricht mit
  dem **Vornamen** an. Fehlt der Name, den die Form braucht, gilt die
  neutrale. Namen escaped.
- **Welcher Lieferant:** bei der Einkaufsanfrage der der Mail
  (`filter_supplier_id`, der Dialog schickt je Lieferant eine eigene Mail,
  §5.9b), sonst der der Anfrage, sonst neutral; bei der Bestellung ihr
  Lieferant. Interne Adressen zählen nicht mit (`versand.erlaubte_adressen`,
  nur bei mehr als einem Empfänger).
- **Oberfläche:** Auswahl „Anrede“ (– / Frau / Herr) im
  Ansprechpartner-Formular der Lieferanten-Detailseite (`SupplierDetailPage`),
  die Kontaktliste zeigt „Frau Ayşe Demir“. Gespeichert wie beim Kunden in
  `ContactPerson.salutation`. Beim Pseudonymisieren gehen die Ansprechpartner
  ganz (`loeschen.lieferant_pseudonym`, `contacts: []`) und mit ihnen die Anrede.

**Signatur mit Inline-Logo:** die Firmensignatur „Einkauf“ (unten,
„Mail-Signaturen“). Bis 2026-12-02 eine feste Vorlage im Repo
(`templates/signaturen/einkauf.html`, entfallen); ihre Werte sind heute die
Vorgaben der Signatur „Einkauf“, das Logo `einkauf-logo.png` deren
Logo-Rückfall.

**Vorschau = Versand.** `routes/purchase.render_purchase_order_email` und
`render_purchase_inquiry_email` nehmen `empfaenger` und `current_user` (für
den persönlichen Teil der Signatur) als Pflicht-Schlüsselwörter und liefern
das Signatur-Logo als letzten Wert mit; Versand und Vorschau rendern darüber.
Die Vorschau-Rümpfe nehmen
`recipient_emails` (`versand.vorschau_empfaenger`, ohne Pflicht, ungeprüft;
dieselbe Funktion nutzt jetzt auch `sales.py`). Die Anfrage-Vorschau nimmt
dazu `message`, `filter_supplier_id`, `selected_item_ids`, `rpt_selections`
und `selected_file_ids` wie der Versand. Beide Dialoge (`purchase/inquiry/
PurchaseInquiryEmailModal.js`, `purchase/purchase-order-detail/EmailModal.js`)
schicken die Empfänger mit; der Anfrage-Dialog zeigt über
`shared/EmailPreviewPanel` die **erste** Mail (bei mehreren Lieferanten mit
Hinweis darunter) und behält die Positionsliste zur Auswahl.

Tests: `tests/test_lieferantenmail.py` (Anrede je Sprache und Fall, Texte und
Reihenfolge, Versanddatum mit/ohne, Positionsliste und Freitext der Anfrage,
Signatur, `cid:`/`data:`, Inline-Anhang in `send_email`, Vorschau über die API,
Versand in-process mit `send_email` als Attrappe samt Protokoll ohne Logo),
`tests/test_mail_stammdaten_escaped.py`, `PurchaseInquiryEmailModal.test.jsx`,
`purchase-order-detail/EmailModal.test.jsx`, `utils/mailPreview.test.js`.

**Mail-Signaturen** (seit 2026-12-02; `services/mail_signatur.py` rendert
ohne Datenbank, `routes/helpers/signaturen.signatur_fuer_mail` lädt
Dokument, Firmendaten und Nutzer; Eingabe `models/mail_signatur.py`). Die
eine Stelle für die Signatur aller fünf Belegmails; die Abweichungs-Mail
(§5.5) und alle PDFs sind nicht betroffen.

| Signatur (`key`) | Belege | Vorgabe ohne Dokument |
|---|---|---|
| `einkauf` | Einkaufsanfrage, Bestellung | aktiv, mit Person; Firma, Telefon, E-Mail, Website, Anschrift und Abteilung (de „Einkaufsabteilung“, en „Purchasing department“, tr „Satın alma departmanı“) aus der früheren festen Vorlage; Logo-Rückfall `templates/signaturen/einkauf-logo.png` |
| `verkauf` | Angebot, AB | aktiv, mit Person; Felder leer = Firmendaten; Logo-Rückfall Firmenlogo |
| `buchhaltung` | Rechnung | aktiv, **ohne** Person; sonst wie `verkauf` |

- **Sammlung `mail_signaturen`**, ein Dokument je `key` (Unique-Index
  `mail_signatur_key`, `server.py`), eigenes `id`. Felder: `aktiv`,
  `mit_person`, `bezeichnung: {de, en, tr}`, `firma`, `telefon`, `email`,
  `website`, `anschrift`, `zusatz`, `logo_data`, `updated_at` – **kein**
  `updated_by`, die Sammlung bleibt ohne Personenbezug. Es wird nichts
  geseedet: ein fehlendes Dokument (oder Feld) gilt als Vorgabe
  (`mail_signatur.VORGABEN`/`eintrag`), das erste `PUT` legt es an. Überlebt
  den DB-Reset wie die Firmendaten.
- **Regel** (`mail_signatur.signatur_html(art, eintrag=…, firma=…, nutzer=…,
  sprache=…) → (html, inline_anhaenge)`):
  - `aktiv` → [persönlicher Teil, wenn `mit_person`] + Firmenblock;
  - nicht `aktiv` → nur `email_service.signatur(nutzer, firmendaten)` wie
    vor 2026-12-02 (eigene Signatur oder Name + Firmenname/Telefon/E-Mail/
    Website) – eine Mail ohne jede Signatur gibt es nicht.
- **Persönlicher Teil** bei aktivem Block: `User.email_signature`
  (`clean_text_block`), sonst Vor- und Nachname, `job_title` und `phone` des
  Absenders, nur gesetzte Zeilen. Firmenangaben stehen dann nur im Block.
- **Firmenblock:** Tabelle 480 px, Logo links (78 px breit, `height:auto`),
  Trennstrich `#ddaec1`, rechts Bezeichnung (fett, 18 px), Firma (grau),
  Telefon/E-Mail/Website, Anschrift; `zusatz` (mehrzeilig) unter dem Block.
  Ohne Bezeichnung rückt die Firma in die Titelzeile, ohne Logo fällt die
  Bildspalte samt Strich weg, ohne Text und Logo gibt es keinen Block.
  - Leere Felder = Firmendaten, beim Rendern aufgelöst, nie gespeichert:
    `company_name`, `phone`, `email`, `website`, Anschrift „Straße, PLZ Ort“.
  - Bezeichnung in der Mailsprache, sonst Deutsch, sonst keine.
  - **Jeder Wert escaped.** Links: `tel:` nur aus Ziffern und führendem `+`,
    `mailto:` nur für eine Adresse nach `absender.gueltige_adresse`, Website
    nur als `http(s)`-Link für einen sauberen Host mit Pfad (ohne Schema
    `https://`). Sonst Text in einem `span`, nie `javascript:`/`data:`.
- **Logo:** eigenes `logo_data` → (nur `einkauf`) mitgeliefertes PNG →
  Firmenlogo, nur wenn PNG/JPEG/GIF bis 500 KB → keins. `logo_url` wird nie
  verwendet (kein Abruf fremder Adressen). Im HTML `cid:signatur-logo-<key>`,
  dazu ein Inline-Anhang `{filename, content (Base64), content_type,
  content_id}` an `send_email(inline_attachments=…)` – für Resend **und**
  SMTP. **Nie im Versandprotokoll**, es ist kein gewählter Anhang.
- **Vorschau:** `email_service.vorschau_mit_logo(html, inline_anhaenge)`
  ersetzt jedes `cid:` der Anhänge durch `data:<typ>;base64,…` – nur in der
  Vorschau-Antwort. DOMPurify lässt `data:` an `<img>` stehen, die CSP
  erlaubt `img-src data:`.
- **Einbau:** `render_quote_email`, `render_invoice_email`,
  `render_purchase_order_email` und `render_purchase_inquiry_email` holen die
  Signatur über `signatur_fuer_mail(db, belegart, current_user, sprache)` in
  der Mailsprache; Versand und Vorschau gehen denselben Weg. Die Signatur ist
  ein Block und steht ungeklammert (kein `<p>`) am Ende der Mail.
- **Logo-Prüfung** (`models/settings.pruefe_signatur_logo`): nur
  `data:image/png|jpeg|gif;base64` (kein SVG, kein WebP – viele
  Mailprogramme zeigen sie nicht), höchstens `MAX_SIGNATUR_LOGO_BYTES` =
  500 KB, die ersten Bytes passen zum Typ. `logo_data` steht in
  `strenges_json.DATEI_FELDER`; die 4-MB-Grenze im Caddyfile reicht.

**API** (`routes/settings.py`, Modul-Wächter `settings`):

| Endpunkt | Recht | Rumpf / Antwort |
|---|---|---|
| `GET /api/mail-signatures` | `can_view_settings` | Liste der drei, je `{key, titel, belege, aktiv, mit_person, bezeichnung:{de,en,tr}, firma, telefon, email, website, anschrift, zusatz, logo_data, logo_quelle, vorgaben, updated_at}`; `logo_data` nur das eigene, `logo_quelle` `eigen`/`vorgabe`/`firma`/`kein`, `vorgaben` = Firmendaten für leere Felder |
| `PUT /api/mail-signatures/{key}` | nur **Admin** (wie `PUT /company-settings`), sonst 403 | dieselben Felder, alle optional; weggelassen = unverändert, die Bezeichnung je genannter Sprache, `logo_data: null`/`""` entfernt das eigene Logo; Antwort wie ein Listeneintrag |
| `POST /api/mail-signatures/{key}/preview` | `can_edit_settings` | ungespeicherter Stand wie beim `PUT` plus `language` (`de`/`en`/`tr`); Antwort `{html}`: kleines HTML-Dokument mit Grußzeile und Signatur, Logo als `data:`, persönlicher Teil mit dem aufrufenden Nutzer; schreibt nichts |

- Unbekannter `key` → 404. Längen (422): Bezeichnung je 120, Firma 200,
  Telefon 60, E-Mail 320 (und gültig oder leer), Website 200, Anschrift 300,
  Zusatz 1000; keine Steuer- oder unsichtbaren Zeichen, im Zusatz nur der
  Zeilenumbruch. Unbekannte Schlüssel im Rumpf werden ignoriert.
- Frontend: Einstellungen → E-Mail → Signaturen (`/settings/email?tab=signaturen`,
  Modul `settings` wie „Unternehmen“). Die Seite `settings/EmailEinstellungenPage.js`
  trägt die Reiter „Anlagen“ und „Signaturen“; ein besuchter Reiter bleibt
  eingehängt (nur `hidden`), damit ungespeicherte Änderungen den Wechsel
  überleben. Die alten Adressen `/settings/email-attachments` und
  `/settings/mail-signatures` leiten um. Signaturen: Shell
  `settings/MailSignaturenPage.js` (mit `eingebettet` ohne eigene Überschrift),
  Hook und Teile in `settings/mail-signaturen/`; `logo_data` geht nur bei
  geändertem Logo mit, Vorschau entprellt im `<iframe sandbox>`, Speichern
  nur für Admins. Tests `settings/MailSignaturenPage.test.jsx`,
  `settings/EmailEinstellungenPage.test.jsx`.
- Tests: `tests/test_mail_signaturen.py` (Regel, Vorgaben, Rückfälle,
  Logo-Kette, Links, Escaping, Eingabe; API mit Sicherung und Wiederherstellung
  der Sammlung, Rechte, Vorschauen aller fünf Belege),
  `tests/test_mail_stammdaten_escaped.py` (jedes Signaturfeld mit Markup),
  `tests/test_kundenmail.py`, `tests/test_lieferantenmail.py`,
  `tests/test_rechnungs_mail_escaped.py`.

**Eigenes HTML** (seit 2026-12-02). Statt der festen Felder kann jede der
drei Signaturen eigenes HTML tragen, typischerweise aus einem
Signatur-Generator eingefügt; ebenso – nur wenn der Admin es freigibt – ein
Mitarbeiter im Profil. Das HTML ist fremder Inhalt und geht an Kunden und
Lieferanten.

- **Abteilung:** Felder `modus` (`"felder"`, Vorgabe, oder `"html"`) und
  `html` (Vorgabe `""`) im Dokument. Regel in `signatur_html`: `aktiv` und
  `modus == "html"` und `html` nicht leer → [persönlicher Teil, wenn
  `mit_person`] + gerendertes HTML statt des Firmenblocks. Leeres `html` →
  wie `felder`; ein gespeichertes HTML bleibt im Modus `felder` liegen.
  Nicht `aktiv` → wie oben.
- **Bereinigung an einer Stelle:** `services/signatur_html.py` (ohne DB),
  Bibliothek `nh3`, beim Speichern **und** beim Rendern.
  - Tags (`ERLAUBTE_TAGS`): `table thead tbody tfoot tr td th p br div span
    a img b strong i em u s small sup sub hr h1 h2 h3 h4 ul ol li font
    center blockquote`; alle anderen fallen weg, der Text bleibt.
  - Attribute: überall `style title align valign width height`; `table`
    `border cellpadding cellspacing bgcolor role`; `td`/`th` `colspan
    rowspan bgcolor nowrap`; `a` `href`; `img` `src alt`; `font` `color face
    size`. Kein `on*`, kein `class`, kein `id`. An Links setzt nh3
    `rel="noopener noreferrer"`.
  - CSS (`ERLAUBTE_STILE`): `color background-color font font-family
    font-size font-weight font-style line-height letter-spacing text-align
    text-decoration text-transform vertical-align white-space`, `padding*`,
    `margin*`, `border border-top/-right/-bottom/-left border-color
    border-style border-width border-radius border-collapse border-spacing`,
    `width height max-width min-width max-height display`. Kein
    `background`, kein `position`; eine Deklaration mit `url(`,
    `expression(`, `javascript:`, `@import`, `\`, `<`, `>` oder `/*` fällt
    auch bei erlaubter Eigenschaft weg.
  - Links nur `https:`, `http:`, `mailto:`, `tel:` (Groß-/Kleinschreibung,
    Leerraum und Tabs davor helfen nicht); relativ, `javascript:`, `data:`,
    `cid:` fallen weg.
  - **Bilder nur `cid:`**, also nur `{{logo}}`. Externe Bilder blockieren
    viele Mailprogramme, und jedes Laden verrät dem Absender, wer wann
    öffnet; `data:` zeigen viele nicht an. Ein `img` ohne erlaubte Quelle
    fällt ganz weg.
  - Kommentare (auch `<!--[if mso]>`) fallen weg; `script style form iframe
    object embed applet svg math link meta base title noscript template
    textarea select button audio video canvas frame frameset noframes`
    samt Inhalt (`MIT_INHALT_WEG`). `html`/`head`/`body` fallen still weg.
  - Eingabe höchstens 20.000 Zeichen (422), wie `MAX_TEXT` der Rumpfgrenzen.
  - `bereinigen(html) → (sauber, entfernt)`; `entfernt` ist eine kurze Liste
    wie `["script (1)", "Attribut onclick (2)", "externes Bild (1)",
    "Stil position (1)", "unsicherer Link (1)", "Kommentar (1)"]`, ermittelt
    über `html.parser` (grob, nennt das Typische).
- **Platzhalter** (`{{name}}`, Kleinbuchstaben, Leerzeichen innen erlaubt),
  Werte aus `mail_signatur.platzhalter`: `name`, `vorname`, `nachname`,
  `funktion` (`job_title`), `durchwahl` (`phone`), `email`, `bezeichnung`
  (Abteilungszeile in der Mailsprache), `firma`, `telefon`, `website`,
  `anschrift` (wirksame Felder der Signatur, leer = Firmendaten), `logo`.
  Unbekannte bleiben als Text stehen.
  - `{{email}}` ist die **Antwortadresse** des Absenders
    (`versand.absender_des_nutzers(...).reply_to`): beim eigenen Postfach
    dessen Absenderadresse, sonst die Login-Adresse. Ermittelt nur, wenn
    `{{email}}` vorkommt (`signaturen.render_kontext`). Die Adresse der
    Abteilung (Feld `email`) hat keinen Platzhalter.
  - Ist ein Platzhalter das **ganze** `href` (`href="{{website}}"`), kommt
    die Linkform wie im Firmenblock: `website` → `https://…`, `email` →
    `mailto:…`, `telefon`/`durchwahl` → `tel:…`. Sonst der escapte Wert.
- **Reihenfolge beim Rendern** (`signatur_html.rendern`): gespeichertes
  (bereinigtes) HTML → Platzhalter durch **escapte** Werte ersetzen
  (`{{logo}}` als `img src` durch `cid:signatur-logo-<art>`) → **noch
  einmal bereinigen**, diesmal ohne Platzhalter als Ziel. So fällt ein
  `href="{{website}}"` mit dem Wert `javascript:…` heraus, und auch ein an
  der Prüfung vorbei gespeichertes HTML wird sauber. Beim Speichern dürfen
  Platzhalter als ganzes Link- bzw. Bildziel stehen bleiben.
- **`{{logo}}`** bekommt das Logo dieser Signatur (`logo_wahl`). Der
  Inline-Anhang geht nur mit, wenn danach `cid:` im HTML steht; ohne Logo
  fällt das `img` weg. Profil und Block teilen sich einen Anhang.
- **Profil-HTML:** am Nutzer `email_signature_html` (bereinigt) und
  `email_signature_modus` (`"text"`/`"html"`, Vorgabe `"text"`), gesetzt nur
  über `PATCH /users/me`, **nicht** über `PUT /users/{id}` (`UserUpdate`
  kennt sie nicht). Gilt als persönlicher Teil – bei aktivem Block mit
  `mit_person` **und** im Rückfall bei inaktivem Block –, wenn der Schalter
  an ist **und** `modus == "html"` **und** das HTML nicht leer ist
  (`mail_signatur.profil_html`); sonst Text bzw. Name/Funktion/Durchwahl.
  Bei ausgeschaltetem Schalter bleibt es liegen. `{{logo}}` nimmt das Logo
  der Abteilungssignatur der jeweiligen Mail.
- **Schalter** „Mitarbeiter dürfen eigene HTML-Signaturen verwenden“: Dokument
  `{key: "optionen", mitarbeiter_html}` in `mail_signaturen`, Vorgabe aus.
  `GET /mail-signatures` liefert weiter nur die drei.
- **Pseudonymisieren** leert `email_signature_html` und setzt den Modus auf
  `text`; die Auskunft gibt beides mit dem Zugang aus.

| Endpunkt | Recht | Rumpf / Antwort |
|---|---|---|
| `GET /api/mail-signatures`, `PUT /api/mail-signatures/{key}` | wie oben | zusätzlich `modus`, `html`; `PUT` nimmt beide (weggelassen = unverändert, `modus: null` ebenso, `html: null` leert), 422 bei unbekanntem Modus oder `html` über 20.000 Zeichen. Die `PUT`-Antwort trägt zusätzlich `html_entfernt: [...]` (nur aus diesem Speichern, nicht gespeichert; ohne `html` im Rumpf `[]`) |
| `POST /api/mail-signatures/{key}/preview` | wie oben | dieselben Felder; Antwort `{html, entfernt}` – das Profil-HTML des Aufrufenden gilt wie im Versand |
| `GET /api/mail-signature-options` | `can_view_settings` | `{mitarbeiter_html: bool}` |
| `PUT /api/mail-signature-options` | nur **Admin**, sonst 403 | `{mitarbeiter_html: true\|false}` (nur echte Booleans, sonst 422); Antwort wie `GET` |
| `PATCH /api/users/me` | angemeldet | zusätzlich `email_signature_html` (Text oder `null`/leer = löschen; 422 über 20.000 Zeichen) und `email_signature_modus` (`text`/`html`, `null`/leer = `text`). Schalter aus: `modus: "html"` oder nicht-leeres HTML → **409** „Eigene HTML-Signaturen sind nicht freigegeben – bitte den Administrator fragen.“ Antwort `ProfilAntwort`: der Zugang samt `email_signature_html`, `email_signature_modus`, `signatur_html_erlaubt` und `email_signature_html_entfernt` (nur mit `email_signature_html` im Rumpf, sonst `null`) |
| `GET /api/users/{id}` | Admin oder selbst | `ProfilAntwort`; `signatur_html_erlaubt` nur für den eigenen Zugang, sonst `null` |

- Frontend: Reiter „Signaturen“ mit Umschalter „Gestaltung“ (Felder / Eigenes HTML)
  in `settings/mail-signaturen/SignaturFormular.jsx`; im HTML-Modus Textarea,
  Platzhalter-Liste (Klick fügt an der Cursorposition ein, `{{logo}}` als
  `<img src="{{logo}}">`) und Hinweis „Beim Bereinigen entfernt“ aus
  `settings/mail-signaturen/HtmlSignaturFeld.jsx` (auch fürs Profil); die
  Felder bleiben eingeklappt als „Werte für die Platzhalter“. Nach dem
  Speichern steht das bereinigte HTML aus der Antwort in der Textarea; die
  Meldung des Speicherns bleibt bis zur nächsten Änderung. Schalter für
  Mitarbeiter-HTML `settings/mail-signaturen/SignaturOptionen.jsx` (speichert
  sofort, springt bei Fehler zurück, nur Admin). Profil:
  `settings/ProfilSignatur.jsx` (`useProfilSignatur`, `ProfilSignaturAbschnitt`)
  steht seit 2026-12-02 als Abschnitt „E-Mail-Signatur“ oben in der Karte
  „Eigener Mailversand“, immer sichtbar, mit eigenem Knopf „Signatur
  speichern“ (`PATCH /users/me` nur mit den Signaturfeldern; die Daten reicht
  die Profilseite aus ihrem `GET /users/{id}` herunter). „Profil speichern“
  schickt die Signatur nicht mehr mit – sonst überschriebe der beim Laden
  gelesene Stand eine inzwischen gespeicherte. Umschalter Text/HTML
  nur mit `signatur_html_erlaubt`, Modus und HTML gehen nur dann in den
  PATCH; Vorschau des **gespeicherten** Stands über
  `POST /mail-signatures/verkauf/preview` nur für Admins bzw. mit
  `can_edit_settings` (die Vorschau ist ein POST im Modul `settings`), sonst
  ein Hinweis. Tests `settings/MailSignaturenPage.test.jsx`,
  `settings/ProfilePage.test.jsx`.
- Tests: `tests/test_signatur_html.py` (XSS-Sammlung durch Speichern und
  Rendern, Generator-Signatur, Bericht, Platzhalter samt bösartiger Werte,
  `{{logo}}` mit/ohne Logo, Regel, Profil-HTML mit/ohne Schalter, API samt
  Rechten, 409, Admin-`PUT`, Belegvorschauen; stellt Sammlung, Schalter und
  die Signaturfelder des Admins wieder her).

---


### 5.10 Belegübersichten: Seitengrenze und Filter

Jede Übersicht läuft über `routes/helpers/listen.py` (seit 2026-09-09,
AUDIT.md #41) — vorher stand dort `to_list(1000)` ohne Hinweis, und ab dem
1.001. Beleg fehlten die ältesten wortlos.

```python
filter_ = uebersicht_filter(
    such_filter(q, ("invoice_number", "customer_name")),
    jahr_filter(jahr, "invoice_number"),
)
invoices = await uebersicht(db, "invoices", filter_, antwort=antwort,
                            skip=skip, limit=limit)
```

- `?skip=`/`?limit=` (gedeckelt auf `MAX_LISTE`), `?q=` und `?jahr=`;
  `X-Total-Count` steht **immer** in der Antwort, `X-Truncated` nur bei einer
  echten Kappung. Beide sind in `expose_headers` (§7).
- **Der Jahresfilter läuft über die Belegnummer**, nicht über `created_at`:
  das Feld liegt je nach Erzeuger als Zeichenkette oder als Date vor (§5.5a),
  ein Datumsvergleich wäre unzuverlässig. `jahr` geht durch `int()`.
- **`created_at` am Beleg ist ein datetime** (seit 2026-09-25, AUDIT.md #88).
  Dreizehn Erzeuger schrieben es als ISO-Text (Angebot direkt, Sammelangebot,
  Angebot aus Anfrage, Angebot → Bestellung/AB, Nachbestellung,
  Sammelbestellung, Auto-Rechnung, Eingangsrechnung …), der Rest als Datum.
  MongoDB sortiert erst nach Typ, ein Datum steht über jedem Text: ein Beleg
  aus der Schnellanlage stand dauerhaft über allen neueren. Altbestand:
  `python -m backend.scripts.migrate_beleg_dates` (idempotent, `--dry-run`).
  `tests/test_beleg_datum.py` sucht an jeder `insert_one` der Belegsammlungen
  nach einem Text-Datum. Verschachtelte Einträge (Zahlungen, Teillieferungen)
  bleiben Text — über sie sortiert niemand in MongoDB. Nebenwirkung, die
  schon für alle Modell-Belege galt: Mongo liefert das Datum ohne Zeitzone
  zurück, die Antwort trägt dann kein `+00:00`.
- **Auch Kunden und Lieferanten tragen ein Datum** (seit 2026-11-24).
  `POST /customers/quick-create` („Als Interessent anlegen“) schrieb
  `created_at`/`updated_at` als Text; die Kundenliste sortiert absteigend
  danach, der neue Interessent stand hinter allen anderen und fiel ab 2.000
  Kunden heraus. Ebenso der Seed des DB-Resets und die Umwandlung zum Kunden
  (`updated_at`, `sales.py`/`purchase.py`). Die Antwort von `quick-create`
  trägt das Datum weiter als ISO-Text. Der Sucher in `test_beleg_datum.py`
  (`test_stammdaten_entstehen_ohne_text_datum`) prüft `customers`/`suppliers`
  in `routes/` **und** `services/`, auch `insert_many`, das `$set` von
  `update_*` und lokale Namen (`now = ….isoformat()`). Altbestand: `python -m
  scripts.migrate_stammdaten_dates` (Probelauf, `--apply`, idempotent).
  `tests/test_stammdaten_datum.py`.
- **E-Mail-Adressen der Stammdaten prüft nur der Eingang** (seit
  2026-11-24). `Customer`, `Supplier` und `ContactPerson` (Lesemodelle) führen
  `Optional[str]`, `CustomerCreate`, `SupplierCreate` und
  `ContactPersonCreate` weiter `EmailStr`. Vorher lief beim Lesen jede
  Adresse durch email-validator, bei 2.500 Kunden mit je drei Adressen
  gemessen 0,42 s statt 0,05 s für `GET /customers` (Wegwerf-Stack, je drei
  Läufe; im einzigen Arbeitsprozess warten in der Zeit alle). Eine kaputte
  Altadresse (Import) ist dadurch lesbar, Speichern damit gibt 422 mit dem
  Feld. Alle Schreibwege laufen über die Eingabemodelle oder schreiben keine
  Adresse; wer einen neuen baut, prüft am Eingang.
  `tests/test_stammdaten_email_lesen.py` hält die Modelle fest.
- **Die Lieferantenliste meldet ihre Kappung** (seit 2026-11-24): `GET
  /suppliers` über `uebersicht` und `lesbare` wie oben (vorher `to_list(1000)`
  ohne Hinweis). `tests/test_lieferantenliste_kappung.py`.
- **Keine Seite lädt den vollen Kundenstamm für eine Auswahl** (seit
  2026-11-24). Vorher luden zehn Stellen `GET /customers` – höchstens 2.000
  volle Sätze, neueste zuerst – und filterten im Browser; mit über 2.200
  Altkunden fehlten die ältesten in jeder Auswahl, und Buchhaltung und
  Provisionen suchten Namen in dieser Liste (dazu über `company_name`, §5.6b).
  Heute:
  - **`GET /customers/lookup`** liefert alle Kunden außer pseudonymisierten
    (inaktive und der Lager-Kunde bleiben drin), je Kunde nur `id`,
    `customer_number`, `name` (`kunden_anzeige`), `company`, `first_name`,
    `last_name`, `city`/`postal_code` (Rechnungsanschrift), `customer_type`,
    `is_active`, `is_internal_warehouse`, `is_vat_free`, `language` und
    `has_email` – keine Adressen, Ansprechpartner, Notizen. Sortiert nach
    Anzeigename, deutsch, ohne Groß-/Kleinschreibung
    (`helpers/kunden.sortierschluessel`); `q`, `limit` (Vorgabe und Deckel
    `MAX_LISTE`), `X-Total-Count`/`X-Truncated` wie oben. Ohne Modell je Zeile.
  - Im Frontend lädt **`shared/useKundenAuswahl`** die Liste (Ladefehler über
    `ladefehler`, `{ aktiv: show }` für Dialoge), `utils/kundenAuswahl.kundenName`
    ist der Anzeigename, `kundeTrifft` die Suche (Name, Nummer, Ort, PLZ),
    `waehlbareKunden` blendet Inaktive aus. Wer mehr braucht (Mailadresse,
    USt-ID), lädt **den gewählten** Kunden mit `ladeKunde` (`GET /customers/{id}`).
  - **Kundennamen an Belegen kommen vom Server**:
    `helpers/kunden.mit_kundennamen` legt `customer_name` beim Lesen an
    Dokumente ohne Namen (wie `mit_namen`, §5.11: ein Zugriff, nie gespeichert,
    ein gespeicherter Name bleibt, Pseudonymisierte werden aufgelöst) – an
    Gutschrift, Provision, AB-Liste und Lieferscheinliste; die Rechnungsliste
    tut dasselbe mit den schon geladenen Kunden. `CreditNote` und `Commission`
    führen das Feld nur für die Antwort, angelegt wird ohne.
  - `tests/test_kundenauswahl.py` (Felder, Sortierung, Kappung, Namen, nichts
    in der DB); `tests/test_keine_volle_kundenliste.py` meldet jedes
    `apiClient.get('/customers')` ohne Parameter unter `frontend/src`, ohne
    Ausnahme (die Kundenliste blättert, siehe unten).
- **Produktauswahl und Artikelsuche ohne die Artikel aller Produkte** (seit
  2026-11-24, Server und Frontend). Die Artikel stecken
  eingebettet im Produkt (`variants`), und `GET /articles` liefert jedes
  Produkt samt allen – bei 1.000 Produkten mit 100.000 Artikeln 68 MB und
  2–3 s; 14 Stellen im Frontend luden das. Drei Endpunkte in
  `routes/articles.py` (Bausteine in `helpers/produkte.py`), alle vor
  `/articles/{article_id}` und am Wächter `master_data`:
  - **`GET /articles/lookup`**: alle Produkte, inaktive eingeschlossen, je
    Produkt `id`, `name`, `is_active`, `variant_count` (`$size` in MongoDB, die
    Artikel gehen nicht über die Leitung) und die Kennzeichen der
    Positionsformulare `has_material`, `has_printing`, `has_bottom_width`,
    `has_bottom_fold`, `has_header`, `has_side_pocket`, `has_folds`, `has_flap`
    (Vorgaben wie im Modell). Sortiert wie die Kundenauswahl
    (`helpers/suche.sortierschluessel`, dorthin gezogen; bei gleichem Namen
    die ID, also stabil); `q` im Namen, `limit`, `X-Total-Count`/`X-Truncated`
    wie oben. Für die Produktliste (seit 2026-11-25, ohne die bisherigen
    Antworten zu ändern): `skip` (kleiner 0 gilt als 0; `X-Truncated`, wenn
    hinter `skip + limit` noch etwas liegt), `beschreibung=true` (je Zeile
    zusätzlich `description`, Text oder leer) und `aktiv=true|false` (nur
    aktive, Altbestand ohne Feld zählt als aktiv, bzw. nur stillgelegte;
    `helpers/produkte.auswahl_filter`).
  - **`GET /articles/variant-search?q=`**: die Nummernsuche von
    `matchArticles` am Server – Artikel, deren `article_number_7` oder `name`
    den Begriff enthält (Teilstring, ohne Groß-/Kleinschreibung, Sonderzeichen
    als Text). Antwort `[{article: {id, name, is_active}, variants: [{id,
    article_number_7, name, material, material_thickness, width, length}]}]`,
    je Produkt nur die treffenden, nach Produktname und Nummer; `limit` zählt
    Artikel (20, höchstens 100), `X-Total-Count` alle Treffer. Treffer im
    Produkt**namen** bildet das Frontend aus dem Lookup.
  - **`GET /articles/variants/{id}`**: `{article: <Zeile wie oben>, variant:
    <voller Artikel>}`, 404 sonst.
  - **Indizes** `articles_variants_id` und `articles_variants_article_number_7`
    (nicht eindeutig, `helpers/indizes.FELD_INDIZES`, beim Start wie die
    `id`-Indizes). Die Zufallsnummer und `vergeben_an` mit einer Nummer ohne
    Buchstaben treffen sie gezielt (~1 ms); eine Nummer mit Buchstaben läuft
    als Regex ohne Groß-/Kleinschreibung durch alle Schlüssel (~90 ms bei
    100.000 Artikeln). Die Artikelsuche liest wegen `variants.name` ohne Index
    die Sammlung (~75 ms) – ein Index auf den Namen machte sie langsamer.
  - **Ein neuer Artikel wird angehängt, nicht das Array überschrieben**
    (`artikel_verknuepfung.artikel_anhaengen`, für `auto_link_articles` und
    `add-variant`): `$push` nur, solange kein Artikel den Fingerprint trägt
    (`variants.property_hash: {$ne: …}`); sonst neu lesen und auf die
    Dublette verknüpfen (Neuberechnung über `find_duplicate_variant`). Vorher
    blieben von 12 gleichzeitigen Anlagen zum selben Produkt 2 übrig, und
    Positionen zeigten auf Artikel, die es nicht gab. Eine mitgebrachte Nummer
    prüft `add-variant` jetzt auch nach dem Schreiben.
  - **`PUT /articles/{id}` ohne `variants`** lässt die Artikel unberührt (seit
    2026-11-25; so speichert die Detailseite). **Mit `variants`** (auch `[]`)
    wie bisher, aber nur auf den gelesenen Stand, sonst 409 „Das Produkt wurde
    inzwischen geändert …“ ohne zu schreiben: ein mitgeschicktes `updated_at`
    muss dem gespeicherten entsprechen (`add-variant`, Nummer ändern, Artikel
    löschen und `PUT` setzen es; `auto_link_articles` nicht – dessen Artikel
    sperrt die Verweisprüfung, sobald der Beleg steht), und das Update trägt
    das ganze gelesene Array im Filter. `migrate-article-numbers` schreibt
    weiter das ganze Array.
  - **Gemessen** (1.000 × 100 Artikel): Lookup 35–47 ms, 274 KB; Suche
    ~75 ms, ein einzelnes Zeichen („2“, 102.000 Treffer) ~0,5 s; Artikel per
    ID 4–8 ms. Je Produkt bleiben Laden und Anlegen bis etwa 10.000 Artikel
    unter 0,3 s (5.000: ~0,1 s; 20.000: 0,3–0,5 s; Grenze ist die
    Dokumentgröße von 16 MB bei rund 25.000 Artikeln).
  - Die Rechnungs-PDF lädt für die Übersetzung nur noch `id`/`translations`
    der Produkte des Belegs (vorher bis zu 1.000 volle Produkte).
  - `tests/test_produktauswahl.py` (Felder, Sortierung, Kappung, Routen,
    Suche, Indizes, Rechte, gleichzeitige Anlagen über `add-variant` und
    Angebot), `tests/test_id_index.py` (Indexliste).
  - **Im Frontend lädt keine Seite mehr `GET /articles`** (die Produktliste
    seit 2026-11-25, siehe unten). Bausteine:
    - **`shared/useProduktAuswahl(apiClient, toast, { aktiv })`** lädt den
      Lookup (Ladefehler über `ladefehler`, `aktiv: show` für Dialoge) und
      liefert `{ produkte, laedt, neuLaden, mitArtikeln, ladeFuer,
      laedtArtikel }`. `mitArtikeln(id)` lädt das **gewählte** Produkt einmal
      (`GET /articles/{id}`, gleichzeitige Aufrufe teilen sich den Abruf) und
      legt es an seine Stelle in `produkte` – wer `articles.find(...).variants`
      liest, findet die Artikel eines gewählten Produkts also wie früher; ein
      ungewähltes trägt nur `variant_count`. `ladeFuer(ids)` tut das für
      mehrere, entdoppelt. Ein 404 (gelöschtes Produkt) bleibt still und wird
      nicht erneut gefragt, andere Fehler melden sich und dürfen später neu
      laden. `laedtArtikel(id)` treibt den Ladezustand im Artikel-Feld
      („Artikel werden geladen…“ statt „Keine Artikel“). `neuLaden` holt auch
      die schon geladenen Produkte neu (nach „Position hinzufügen“).
    - Die Positionsformulare (`InquiryPositionForm`,
      `purchase-inquiries/InquiryPositionCard`) rufen `mitArtikeln` selbst in
      einem Effekt auf `position.article_id` – beim Wählen, beim Öffnen eines
      bestehenden Belegs, nach Duplizieren und Import. Das ändert nur
      `articles`, nie eine Position; der Varianten-Effekt in `useQuoteForm`
      (§5.1b) bleibt still.
    - **`shared/useArtikelSuche(apiClient, begriff, { toast })`** fragt
      `GET /articles/variant-search` **ab 2 Zeichen**, entprellt (275 ms),
      verwirft veraltete Antworten, ist beim Leeren sofort leer und meldet
      die Kappung als `gekappt` (das Feld sagt „Weitere Artikel gefunden“;
      `seitenweise: true` hält den allgemeinen Hinweis von `apiClient` fern).
      Gefragt wird nur, solange die Vorschlagsliste offen ist.
    - **`shared/articleSearch.sucheProdukte(produkte, begriff, treffer)`**
      verbindet Namenstreffer aus der Auswahl mit den Artikeltreffern des
      Servers zu `[{ article, variants }]`; ein Treffer eines Produkts, das
      nicht in der (per `waehlbareProdukte` gefilterten) Auswahl steht,
      fällt heraus. `matchArticles` gibt es seit 2026-11-25 nicht mehr.
    - Ein Klick auf einen Artikeltreffer lädt den vollen Artikel über
      `utils/produktAuswahl.ladeArtikel` (`GET /articles/variants/{id}`,
      `{ article, variant }`, 404 → `null`) und setzt Produkt und Artikel
      samt Spezifikation in einem Patch. Ebenso über `ladeArtikel`:
      Lagerware im Angebot (`?stock_article=`, Picker), Nachbestellen
      (Einkaufsanfrage und Lagerbestand), die Artikelnummern im Bestellimport
      der Verkaufsanfrage (je `variant_id` einmal, parallel).
    - Detailseiten (Angebot, AB, Einkaufsanfrage) und die Einstellungen
      (Produkt-Templates, Geschäftsregeln) brauchen nur Namen und Kennzeichen
      und nehmen die schlanke Liste; Buchhaltung und Bestell-Detailseite
      luden die Produkte, ohne sie zu lesen – gestrichen.
    - `tests/test_keine_volle_produktliste.py` meldet jedes
      `apiClient.get('/articles')` ohne Parameter unter `frontend/src`,
      **ohne Ausnahme** (seit 2026-11-25). Vitest neben dem Code
      (`useProduktAuswahl`, `useArtikelSuche`, `articleSearch`,
      `produktAuswahl`, die Formulare und Dialoge) und
      `components/produktauswahlSeiten.test.jsx` (je Seite: Lookup, nie
      `/articles`).
    - Gemessen im Browser mit 1.000 × 100 Artikeln: größte Antwort der
      Formulare ist der Lookup (270 KB, ~30 ms), ein gewähltes Produkt mit
      100 Artikeln 53 KB, eine Suche ~3 KB; die volle Liste waren 53 MB.
  - **Die Produktliste blättert** (seit 2026-11-25, §5.1a). Vorher lud
    Stammdaten → Produkte `GET /articles` – alle Produkte samt aller Artikel
    (gemessen 66 MB, 2,5 s) – und suchte im Browser. Jetzt je Seite 50
    Zeilen über `GET /articles/lookup?skip=&limit=50&beschreibung=true&aktiv=true`
    (~22 KB, 30–40 ms, auch die letzte Seite; Suche ~15 ms) und die
    Nummernsuche über `variant-search`. Blättern, URL, Entprellung, veraltete
    Antworten und Auswahl teilen sich Kunden- und Produktliste in
    **`shared/useSeitenListe`** (`useKundenliste` liegt seitdem darauf, ihre
    Tests unverändert). Tests: `tests/test_produktliste.py` (Seiten ohne
    Überlappung auch bei gleichen Namen, Kopfzeilen mit `skip`, negativer
    `skip`, `beschreibung`, `aktiv`), `ArticlesPage.test.js`,
    `shared/useSeitenListe.test.jsx`.
  - **Wie groß sind die Produkte?** `python -m scripts.pruefe_produktgroessen`
    (liest nur): Zahl der Produkte und Artikel, Gesamtgröße, die 20 größten
    (`$bsonSize`, in MongoDB gerechnet), Warnzeilen mit `!` ab
    `--warn-artikel` (5.000) Artikeln oder `--warn-mb` (8) MB je Produkt, ab
    12 MB eine Zeile mit `!!` (nahe an den 16 MB je Datensatz). Exit-Code 1
    mit Warnung. `tests/test_pruefe_produktgroessen.py`; Ablauf in
    `deploy/README-Server.md`, Abschnitt 8b.
- **Rechnungsdatum und Fälligkeit sind ebenfalls Daten** (seit 2026-11-10).
  Mahnwesen (Arbeitsliste, Zusammenfassung, Mahnlauf) und die Dashboard-Kachel
  filtern `due_date` per `$lt` gegen ein datetime; MongoDB vergleicht Text nie
  mit einem Datum. Die automatische Rechnung beim Warenausgang schrieb
  `invoice_date`, `due_date` und `updated_at` als Text und erschien deshalb
  **nie** im Mahnwesen. Sie schreibt jetzt datetime; `PUT /invoices/{id}`
  speichert `invoice_date`, `due_date` und `ordered_date` aus dem Rumpf als
  datetime in UTC (`invoices.rechnungsdaten_als_datum`, dieselbe Lesart wie das
  Modell; Unlesbares ist schon in `validiere_gegen` ein 422, ein leeres
  `ordered_date` wird `None`). `POST /invoices` liest ein leeres
  `ordered_date`/`due_date` ebenfalls als `None` (`InvoiceCreate._leeres_datum`;
  vorher 422 für jede neue Rechnung ohne „Bestellt am“, das Formular schickte
  `""`). Die Zahlungs-, Storno-, Vorkasse- und
  Schlussrechnungswege schreiben `updated_at` ebenfalls als datetime. Der
  Sucher in `test_beleg_datum.py` prüft `invoice_date`/`due_date`/`updated_at`
  an jeder `db.invoices.insert_one`. Altbestand: `python -m
  scripts.migrate_rechnungsdaten` (Probelauf, `--apply`, idempotent, je Feld
  nur solange derselbe Text steht); das Protokoll nennt die Rechnungen, die
  danach **zum ersten Mal im Mahnwesen** stehen. `tests/test_rechnungsdaten.py`.
  Die Dashboard-Kachel „Überfällig“ zählt über denselben
  `dunning._ueberfaellig_filter` wie das Mahnwesen (vorher nur `sent`: eine
  gemahnte Rechnung fehlte, der Storno-Beleg zählte mit).
- **Ein kaputter Beleg reißt keine Übersicht mehr mit** (seit 2026-09-25,
  AUDIT.md #76). Die Listen von Verkaufs- und Einkaufsanfragen bauen ihre
  Modelle über `helpers.lesbare(…)`: ein unlesbares Dokument fällt heraus und
  steht in `X-Unreadable-Count`/`X-Unreadable` (wie die Rechnungsliste, §5.6b);
  die Oberfläche meldet es über `utils/unreadableNotice.meldeUnlesbare`.
  Gegen das Entstehen prüft `helpers.validiere_gegen(model, bestand, daten)` in
  `PUT` von Einkaufsanfrage, Angebot und Rechnung die **Werte** gegen das
  Lesemodell — 422 sofort statt 500 später. Gemeldet werden nur Fehler an
  Feldern, die der Aufruf ändert; ein Altbeleg bleibt so speicherbar. Die
  Einkaufsanfrage filtert seitdem wie alle anderen über `filter_update`
  (`INQUIRY_GESPERRT`) — vorher gingen alle Schlüssel außer vieren durch, auch
  Punkt-Pfade. Die AB hängt an keinem `response_model` und bleibt ohne.
- **Teilfilter immer über `uebersicht_filter` verbinden.** `such_filter`
  bringt ein `$or` mit; ein flaches `dict`-Update verlöre ein zweites.
- **Was gezählt oder summiert wird, darf nie gekappt werden** — dafür gibt es
  `alle_dokumente(db, sammlung, filter, zweck=…)`. Es liest vollständig und
  bricht oberhalb von `MAX_VOLLSTAENDIG` mit einem Fehler ab, statt eine zu
  kleine Zahl zu liefern. Das gilt für Kundenguthaben, Mahnwesen,
  Provisionsabrechnung, Produktionsplan, Wareneingang, Warenausgang und die
  gedruckte Pickliste.
- Frontend: `shared/JahrFilter.jsx` schickt das Jahr an den **Server**. Ein
  Filter über die geladene Liste hülfe genau dort nicht, wo er gebraucht wird.
- **Die Kundenliste blättert** (seit 2026-11-24). Vorher lud sie
  `GET /customers` ganz (höchstens 2.000, neueste zuerst), zeigte Karten und
  suchte im Browser; ab dem 2.001. Kunden fehlten die ältesten, und die Karten
  lasen Felder, die es am Kunden nicht gibt (`city`, `email`, `phone`, §5.1a).
  Jetzt eine Tabelle zu 50 je Seite (`components/customers/`:
  `useKundenliste`, `KundenTabelle`, `kundenAnzeige`), Seite und Suche in der
  URL (`?seite=3&q=…`, per `replace`; ein Begriff, der von außen in die URL
  kommt, etwa über „Kunden“ in der Navigation, geht ins Suchfeld), Suche
  300 ms entprellt, veraltete
  Antworten verworfen, eine Seite hinter dem Ende fällt auf die letzte zurück,
  die Löschauswahl gilt nur für die sichtbare Seite. `GET /customers` hat
  dafür:
  - `sortierung=name`: Anzeigename A–Z (Firma, sonst „Nachname Vorname“;
    eine Firma aus Leerzeichen zählt als leer), in einer Aggregation mit
    `NAMENS_KOLLATION` (`de`, Stärke 1: „Ärmel“ bei A, ohne Groß/Klein),
    ohne Namen unten, Gleichstand über Kundennummer und `id`. Die Kollation
    braucht kein Recht über `readWrite` (`wawi_app`, §8). Vorgabe bleibt
    `neueste`, jetzt mit `id` als Gleichstandsbrecher; anderes 422.
  - `q` über `KUNDENSUCHE_FELDER` (Nummer, Namen, PLZ und Ort der
    Rechnungsanschrift, beide Stammadressen, `contacts.email`); jedes Wort
    muss vorkommen („müller dortmund“), jedes einzeln durch `suchmuster`.
  - `skip < 0` gilt als 0, auch für `X-Truncated`.

  **Kein Kappungshinweis für eine Seite:** der Server sendet `X-Truncated`
  weiter (es liegt ja noch etwas dahinter); die Liste ruft mit
  `seitenweise: true` im axios-Config, und `apiClient.meldeKappung`
  übergeht solche Antworten, ohne den Pfad als gemeldet zu verbuchen.
  Gemessen mit 10.000 Kunden: eine Seite nach Name 65–150 ms, eine Suche
  90–140 ms. Tests: `tests/test_kundenliste.py`,
  `CustomersPage.test.jsx`, `utils/apiClient.test.js`.

### 5.11 Nutzerbezug an Belegen

**Gespeichert wird die Nutzer-ID, nie die E-Mail-Adresse** (seit 2026-09-09,
AUDIT.md #35). Die Regeln stehen in `routes/helpers/nutzer.py`:

| | |
|---|---|
| am Beleg (`created_by`, `updated_by`, `uploaded_by`, `audit_log[].user_id` …) | `current_user.id` |
| in der Anzeige | der Name, aufgelöst beim Lesen über `mit_namen(db, dokumente)` |
| in einem **Freitext** („abgespalten durch …") | `nutzer_label(current_user)`, also der Name |

- **Verkäufer ≠ Anleger** (seit 2026-11-26, `routes/helpers/verkaeufer.py`).
  `created_by` bleibt der Anleger (Historie, Auskunft, `mit_namen`); wer
  verkauft, steht in `seller_id` an `sales_quotes` und `order_confirmations`,
  der Name kommt beim Lesen als `seller_name` daneben (nie gespeichert,
  gesperrt im `PUT`).

  | Weg | Verkäufer |
  |---|---|
  | Verkaufsanfrage → Angebot | Anleger der Verkaufsanfrage |
  | Einkaufsanfrage → Angebot | Anleger der Verkaufsanfrage dahinter (`sales_inquiry_id`), ohne sie der Umwandelnde |
  | Direktanlage `POST /sales-quotes` | `seller_id` aus dem Rumpf (geprüft), sonst der Anlegende |
  | Duplizieren, „Als Kopie neu bestellen“ | der Kopierende (das Formular belegt den angemeldeten Nutzer vor) |
  | Sammelangebot | gemeinsamer Verkäufer der Quellen, sonst der Zusammenführende |
  | Schatten-Angebot der Schnellanlage | der Anlegende |
  | AB (alle drei Wege) | Verkäufer des Angebots, ohne Angebot der Anlegende |

  - **Bestand ohne Feld wird nicht migriert.** Beim Lesen gilt dieselbe
    Regel rückwärts: Feld, sonst Anleger der Verkaufsanfrage (`inquiry_id`
    roh in der DB bzw. `purchase_inquiry_id → sales_inquiry_id`), sonst
    `created_by`; bei der AB über `sales_quote_id`. `mit_verkaeufer` füllt
    Liste und Detail in festen Zugriffen (EA, VA, Namen; bei der AB dazu die
    Angebote), nicht je Beleg. Erst ein bewusstes Ändern schreibt:
    `verkaeufer_im_update` lässt einen unveränderten (auch nur abgeleiteten)
    Wert aus dem `PUT` fallen.
  - **Ändern:** am Angebot (Detailseite, `can_edit_sales`); ein neuer Wert
    muss ein vorhandener, aktiver, nicht pseudonymisierter Nutzer sein
    (`pruefe_verkaeufer`, sonst 422, ID über `optional_id`). An der AB nur
    Anzeige (`seller_id` gesperrt). Die Auswahl lädt seit 2026-11-26 die
    schlanke Liste `GET /users/lookup` (siehe unten) – jeder mit
    Bearbeitungsrecht sieht alle aktiven Kollegen; vorher `GET /users`
    (Admin), ohne Liste nur der bisherige und der angemeldete Nutzer.
  - **Die schlanke Mitarbeiterliste** `GET /users/lookup` (seit 2026-11-26,
    `auth.mitarbeiter_nachschlagen`, jeder Angemeldete): je Zugang `id`,
    `first_name`, `last_name`, `is_active` und `kuerzel` nach
    `utils/format.vertreter_kuerzel`.
    - **Keine E-Mail-Adresse.** Ohne Vornamen fällt die Regel weiter auf die
      ersten drei Zeichen vor dem „@“ zurück – der Server bildet das Kürzel
      und gibt nur das Kürzel heraus. Diese drei Zeichen standen schon immer
      auf dem gedruckten Laufzettel und in der Liste der Admins; ein Kürzel
      ohne Namen ist sonst „–“ für alle außer dem Admin.
    - Deaktivierte stehen drin (`is_active: false`, Kürzel ja – sie stehen
      an alten Belegen), als Verkäufer wählbar sind sie nicht.
    - **Pseudonymisierte fehlen** (§5.12a): ihr Name ist nur noch
      „Geloeschter Nutzer“, im Ersteller-Filter stand er dutzendfach. Am alten
      Beleg steht „–“; den Platzhalter liefert dort weiter `mit_namen`.
    - Frontend: `shared/useMitarbeiterAuswahl` (alle fünf Übersichten,
      `VerkaeuferFeld.useMitarbeiter`). Mitarbeiterverwaltung und Profilseite
      bleiben bei `GET /users` bzw. `GET /users/{id}`.
  - Am Beleg steht die gefundene ID auch dann, wenn die Person inzwischen
    deaktiviert ist – das ist, wer verkauft hat. Das PDF fällt nur bei einem
    pseudonymisierten Zugang auf die Firmendaten zurück.
  - Auskunft: `seller_id` in `auskunft.MITARBEITER` (Angebote, ABs) und in
    `NUR_BELEGKOPF`; beim Pseudonymisieren bleibt die ID wie `created_by`.
  - `tests/test_verkaeufer_am_angebot.py`, Vitest `sales/verkaeufer.test.jsx`.
- **Auch im Lager** (seit 2026-09-25, AUDIT.md #141): `packing_items.created_by`,
  `stock_movements[].user` und `order_confirmations.items[].stock_picks[].picked_by`
  tragen die ID. Bis dahin schrieben Abspalten, Auslagern, Zugangsbuchung und
  Korrektur dort `nutzer_label`, also den Namen, und Auskunft wie Löschen fanden
  ihn nie. Die Dienste in `logistics_service` nehmen dafür `user_id` neben
  `user_label` (Freitext); `tests/test_nutzer_id_an_lagerpositionen.py` verlangt
  es an jedem Aufruf aus den Routen. Die Bewegungsliste bekommt den Namen als
  `user_name` beim Lesen. Altbestand: `python -m backend.scripts.migrate_nutzer_namen`
  (`--dry-run`, idempotent, nur eindeutige Namen).
- **Auch an Kundendateien** (seit 2026-09-25): `store_customer_file` schrieb
  als letzte Stelle neben `uploaded_by` den Klarnamen `uploaded_by_name`.
  Jetzt legt ihn `mit_namen` in allen vier Lesewegen daneben (Upload, Kopie,
  Einzelabruf, Liste). Altbestand: `python -m backend.scripts.migrate_kundendatei_namen`
  (`--dry-run`, idempotent; ohne ID nur eindeutige Namen).
  `tests/test_kundendatei_ohne_klarnamen.py` sucht nach jedem Schreiben des Feldes.
- `mit_namen` ist **additiv**: es legt `created_by_name` neben `created_by`
  und fasst das Originalfeld nicht an — mehrere Übersichten filtern und
  sortieren darüber (§5.1a). Ein Zugriff für alle Belege, nicht einer je Beleg.
- Eingebettete Verläufe stehen in `nutzer.VERLAEUFE` mit ihrem Zielfeld:
  aus `audit_log[].user_id` wird `user_name`, aus
  `outgoing_status_history[].changed_by` wird `changed_by_name`.
- **Altbestand bleibt lesbar**: `anzeigename` gibt einen Wert, den es nicht als
  ID gibt, unverändert zurück. Aufräumen mit
  `python -m backend.scripts.migrate_nutzer_ids` (idempotent); unbekannte
  Adressen bleiben bewusst stehen.
- `User.full_name` gibt Vor- und Nachnamen und fällt nur ganz ohne Namen auf
  die Adresse zurück. **Nicht** wieder `getattr(user, "full_name", None)`
  schreiben — vor 2026-09-09 gab es die Property nicht, das `getattr` lieferte
  immer `None` und der `or`-Zweig speicherte die Adresse.
- Im Browser liegt nur `id`, `role`, `first_name`, `last_name`, `permissions`
  (`frontend/src/utils/sessionUser.js`). Wer die E-Mail-Adresse braucht, holt
  sie über `GET /users/{id}` — so macht es die Profilseite.

### 5.12a Löschen heißt pseudonymisieren

Die Gegenrichtung zu §5.12, seit 2026-09-10 (AUDIT.md #18). Vorher war jede
Löschung ein `delete_one` auf eine Sammlung — der Stammsatz verschwand, die
Belege behielten Name, Anschrift und Ansprechpartner. Genau verkehrt herum.

Die Regeln stehen in `routes/helpers/loeschen.py`:

| | |
|---|---|
| kein Beleg hängt daran | der Satz wird **wirklich gelöscht** |
| ein Beleg hängt daran | er bleibt **gesperrt** stehen (`is_active: false`, `geloescht_am`) |
| Mitarbeiter | **immer** pseudonymisiert, nie gelöscht |

**Handelsvertreter gehen denselben Weg wie Kunde und Lieferant** (seit
2026-09-25, AUDIT.md #85). Vorher war `DELETE /commission-partners/{id}` ein
blankes `delete_one`, und `commissions.partner_id` zeigte danach ins Leere.
Mit Provision bleiben Name, Firma, Anschrift und USt-ID als Empfänger der
Abrechnung stehen, E-Mail und Telefon gehen (`loeschen.partner_pseudonym`).
`GET /commission-partners` blendet gesperrte aus; die Provisionsseite lädt
sie mit `?geloescht=true`, damit alte Provisionen ihren Namen behalten.
**Am Kunden steht der Vertreter als ID** (seit 2026-09-25):
- `customers.sales_representative` trägt die Partner-ID oder „ICH“. Den Namen
  legt `customers.mit_vertreternamen` beim Lesen als
  `sales_representative_name` daneben; gespeichert wird er nie.
- Vorher stand dort der Name. Eine Umbenennung zog nicht nach, und nach dem
  Löschen blieb er stehen.
- Anlegen und Ändern nehmen nur „ICH“, nichts, eine bestehende Partner-ID oder
  den unveränderten bisherigen Wert (422 sonst). Ein gesperrter Partner gibt
  409.
- Das Löschen eines Partners leert den Eintrag bei allen Kunden, **bevor** der
  Satz geht (`kunden_ohne_vertreter` in der Antwort).
- Altbestand: `python -m backend.scripts.migrate_vertreter_ids` (`--dry-run`,
  idempotent, nur eindeutige Namen). Was sich nicht zuordnen lässt, bleibt als
  Text stehen und wird so angezeigt.
- Die Kundenauskunft nennt weder ID noch Namen (`MITARBEITERANGABEN`).
- **Die Auskunft über den Partner nennt seine betreuten Kunden**: Fundstelle
  `customers` in `auskunft.PARTNER`, nur Kundennummer und Firma (Name und
  Anschrift eines Privatkunden sind Daten Dritter). Sie trägt
  `Fundstelle.verweis`: `loeschen.referenzen` und `belege_bereinigen`
  überspringen sie. Ein betreuter Kunde sperrt den Partner also nicht und
  verliert beim Löschen keine Ansprechpartner.

- **Gesucht wird mit derselben Tabelle wie die Auskunft** —
  `auskunft.KUNDE` / `LIEFERANT` samt ihrem `_filter`. Eine zweite
  Fundstellen-Liste wäre die nächste, die veraltet, und dann gäbe die Auskunft
  Daten heraus, die das Löschen nicht findet.
- **Der Rechnungsempfänger bleibt**: Firmenname und Rechnungsanschrift sind
  Pflichtangabe (§ 14 UStG), Art. 17 Abs. 3 Buchst. b nimmt den Fall aus.
  Der **Personenname** geht nur, wenn eine `company` daneben steht — sonst
  *ist* er der Rechnungsempfänger (`customer_name = company or "Vor Nach"`).
- **Am Beleg** gehen `contact_person`, `contacts`, `internal_notes`. **Nicht**
  `notes`: der wird gedruckt und ist Teil des Belegs (§5.6a).
- **Schmückungen gehen mit dem Kunden** (`GANZ_WEG`, seit 2026-09-25,
  AUDIT.md #117). `decorated_articles` sind seine Vorlagen für Zusatztexte;
  jeder Beleg trägt seine Schmückung selbst in `item.decorations`. Der alte
  `production_plan` zählt dagegen als Beleg, er hält den Kunden
  pseudonymisiert. Beide stehen seitdem in `auskunft.KUNDE`, die Schmückungen
  auch in `MITARBEITER`. Eine Schmückung speichert nur noch die ID des
  Anlegenden, nie den Klarnamen, und den Anleger kann der Browser weder beim
  Anlegen noch beim Bearbeiten setzen.
- **Adressen in Protokoll und Laufzettel** (seit 2026-09-25, AUDIT.md #83):
  - Im Versandprotokoll wird `recipient` samt `co_recipients` auf die Domain
    gekürzt (`…@firma.de`, `loeschen.AUF_DOMAIN`). Die Frage „ging ein Beleg an
    eine fremde Domain?“ bleibt so beantwortbar.
  - Am Laufzettel gehen `order_confirmation_email` und `invoice_email`
    (`BELEG_GEHT_JE_SAMMLUNG`).
  - Vorher blieben beide Adressen im Klartext stehen, obwohl sie am Stammsatz
    gelöscht waren.
- **Altbelege des Mitarbeiters werden mitgezogen** (seit 2026-09-25, AUDIT.md
  #90). `loeschen.adressen_durch_kennung` läuft über `auskunft.MITARBEITER`
  und ersetzt seine Adresse überall durch die ID (`audit_log[].user_email`
  wird zu `user_id`, `created_by_email` fällt weg). Die Klarnamen neben der
  Kennung (`NAME_NEBEN_KENNUNG`: `customer_files.uploaded_by_name`, alte
  `decorated_articles.created_by_name`) gehen. Die Auskunft sucht dafür jetzt
  auch `audit_log.user_id` und `outgoing_status_history.changed_by`; beide
  schreibt der Code seit #35 und fehlten dort.
- **Auch der Name im Freitext geht** (seit 2026-09-25). Lager und Logistik
  schreiben „… durch <Name>“ in `packing_items.warehouse_notes`: Abspalten,
  Auslagern, Zugang, Korrektur, Muster, Planung aufheben, zurück in die
  Pickliste.
  - `loeschen.namen_im_freitext` ersetzt das durch „durch Geloeschter
    Nutzer“, mit Wortgrenze, damit „Max Muster“ nicht „Max Mustermann“
    trifft.
  - Ersetzt werden Name und Adresse (`nutzer.label` fällt ohne Namen auf sie
    zurück).
  - Ein Name, unter dem er früher hieß, wird nicht gefunden.
  - Die Felder stehen in `FREITEXT_MIT_NAMEN`; `tests/test_mitarbeiter_freitext.py`
    sucht jede Funktion mit „durch {…}“ und verlangt, dass sie in eines davon
    schreibt.
- **Der Mitarbeitersatz bleibt**, weil er `created_by` auflöst (§5.11). Seine
  Ersatzadresse muss durch `EmailStr` kommen — `@geloescht.invalid` lehnt
  `email-validator` ab und riss die **ganze** Mitarbeiterliste in einen 500;
  deshalb `@example.com` (RFC 2606).
- **Ein gesperrter Satz ist nicht mehr änderbar** (409,
  `assert_nicht_pseudonymisiert`), auch nicht über `set-password` (seit
  2026-09-25, AUDIT.md #118). Ohne den Riegel bliebe „Speichern" ein
  Wiederbelebungsknopf: die Formularmodelle tragen `is_active: True`.
- Die Listen filtern gesperrte Sätze heraus; `?geloescht=true` zeigt sie.
  Gefiltert wird auf **`{"geloescht_am": None}`**, nicht `$exists: False` —
  das Feld steht im Modell und wird beim Anlegen als `None` mitgeschrieben.

> `geloescht_am` **muss im Modell stehen**, sonst strippt das `response_model`
> es weg — dieselbe Falle wie bei `merged_into` (§5.1c).

**„Kunde inaktiv" ist die umkehrbare Sperre** (seit 2026-09-25, AUDIT.md #95).
Vorher las niemand `is_active`, und für Art. 18/21 DSGVO blieb nur die
Pseudonymisierung. `loeschen.assert_kunde_aktiv` antwortet mit 409:

| gesperrt | Stelle |
|---|---|
| Neuanlage mit frei gewähltem Kunden | Verkaufs-/Einkaufsanfrage, Angebot direkt und als Sammelangebot, Schnellbestellung, Rechnung, Auslagern an einen Kunden — immer **vor** der Belegnummer (§5.3) |
| Mail an den Kunden | `versand.erlaubte_adressen` (Angebot, AB, Rechnung, Abweichung) |

- **Bestehende Vorgänge laufen weiter**: Anfrage → Angebot → AB, `pick-stock`.
  Gesperrt ist, was eine *neue* Beziehung zum Kunden aufmacht.
- **`GET /customers` bleibt vollständig** — Buchhaltung, Provisionen und
  Anfragen lösen darüber die Namen alter Belege auf. Die Auswahlfelder filtern
  über `utils/kundenAuswahl.waehlbareKunden`, ein schon gewählter bleibt
  sichtbar. Die Kundenliste zeigt das Kennzeichen „Inaktiv".
- Aufheben: Kunde wieder auf aktiv. `tests/test_kunde_inaktiv_gesperrt.py`
  prüft jede Neuanlage per Sucher (samt Reihenfolge vor der Nummer).

---

### 5.12 Auskunft nach Art. 15 DSGVO

`GET /{customers,suppliers,commission-partners,users}/{id}/export` liefert
alles, was die Anwendung zu einer Person führt, als JSON-Datei. Die
Fundstellen stehen **einmal als Daten** in `routes/helpers/auskunft.py`
(`KUNDE`, `LIEFERANT`, `PARTNER`, `MITARBEITER`), nicht als Code an vier
Stellen; `tests/test_auskunft.py` hält sie gegen alle Sammlungen, die der
Code anspricht.

- **Admin-only**, Ausnahme ist die Selbstauskunft eines Mitarbeiters
  (`/users/{id}/export` für die eigene ID) — Art. 15 ist sein Recht. Der
  Modul-Wächter (§5.8) ließe einen GET schon bei `can_view_master_data`
  durch; ein vollständiges Dossier auf einen Klick ist etwas anderes als die
  Kundenmaske, deshalb prüft der Endpunkt zusätzlich selbst.
- **Die Auskunft ist zum Herausgeben da.** Was einem anderen gehört, bleibt
  draußen: `INTERN_IM_KUNDENEXPORT` nimmt Einkaufspreis und Lieferant heraus
  (sonst legte die Datei Marge und Bezugsquelle offen),
  `INTERN_IM_LIEFERANTENEXPORT` spiegelbildlich den Endkunden und die
  Verkaufspreise.
  - Seit 2026-09-25 geht aus Kunden- **und** Lieferantenauskunft auch nichts
    mehr über eigene Mitarbeiter hinaus: `MITARBEITERANGABEN` =
    `user_email` (Alt-Einträge der Änderungshistorie), `sales_representative`
    (AUDIT.md #116).
  - Aus der Kundenauskunft geht außerdem nichts mehr über die Provision:
    Satz, Betrag und Handelsvertreter (`INTERN_PROVISION_IM_KUNDENEXPORT`,
    AUDIT.md #115).
  - `_ohne_mitarbeiter` hängt die Mitarbeiterfelder an jede Fundstelle beider
    Tabellen, auch an künftige. Die Mitarbeiterauskunft gibt nur Belegköpfe
  (`NUR_BELEGKOPF`) — „hat Beleg X am Tag Y angelegt" ist die Angabe über die
  Person, nicht der Inhalt des Belegs.
- **`ohne_blobs` räumt rekursiv auf**, nicht per Projektion: Base64 steckt
  auch in `items[].attachments[].file_data` von Altbelegen (§5.9).
- Die Mitarbeitersuche läuft über ID **und** E-Mail-Adresse, solange
  `created_by` & Co. mal das eine und mal das andere tragen (AUDIT.md #35).
- Frontend: `shared/AuskunftButton.jsx`, eingebunden auf der Kunden- und
  Lieferantendetailseite, in Einstellungen → Mitarbeiter und als „Meine Daten
  herunterladen" auf der Profilseite.

---

### 5.13 Der Laufzettel begleitet den Vorgang

Der Laufzettel (`running_sheets`) ist das interne Blatt zum **Angebot**: dort
steht, was mit dem Kunden vereinbart wurde, sobald er freigegeben hat. Seit
2026-09-17 ist er auf den Folgebelegen sichtbar, und ein Teil davon geht
automatisch an den Lieferanten.

> **Abgeleitet, nicht kopiert — es gibt keinen Auslöser.** Kein Beleg speichert
> etwas aus dem Laufzettel. Jeder liest ihn, wenn er angezeigt oder gedruckt
> wird. Damit gibt es keinen Zeitpunkt, an dem etwas einfriert, und keine
> Reihenfolge, die einzuhalten wäre: der Laufzettel darf **vor oder nach** der
> Bestellung entstehen, und eine spätere Änderung wirkt sofort überall. Der
> Laufzettel muss dafür weder gedruckt noch versendet werden — er ist ein
> internes Blatt, und daran hängt bewusst nichts.

**Gefunden wird er über das Angebot.** Jeder Folgebeleg trägt die Angebots-ID:
die Bestellung als `sales_quote_id` (Pflichtfeld), AB und Rechnung optional.
`helpers/laufzettel.laufzettel_zu_beleg(db, beleg)` löst das auf; `None` ist
ein gültiges Ergebnis und kein Fehler.

> **Auch die Rechnungs-Vorbelegung aus dem Lieferschein leitet ihn so ab**
> (seit 2026-09-28). Vorher las sie nur die `running_sheet_id`, die beim
> Schritt „an die Logistik geben“ an die Verpackungsposition kopiert wird. Ein
> später angelegter Laufzettel fehlte ihr, und mit ihm Lieferbedingung,
> Zahlungstext und „Bestellt von“ auf der Rechnung. Die kopierte ID ist nur
> noch Rückfall für Altbestand ohne Angebotsbezug.
> `tests/test_rechnung_laufzettel_spaet.py`.
>
> **Welche Angaben eine Rechnung aus dem Laufzettel bekommt, steht einmal**:
> `helpers/laufzettel.rechnungsangaben(laufzettel, kunde)` – Lieferbedingung,
> Zahlungstext, „Bestellt von“ (`contact_person`), **Laufzettel vor
> Kundenstamm**. Beide Vorbelegungen und die **automatische Rechnung beim
> Warenausgang** nutzen ihn (seit 2026-09-28; die automatische setzte die
> Felder vorher gar nicht, und die AB-Vorbelegung nahm den Kundenstamm zuerst).
> Dazu kommt `customer_vat_id` (USt-ID, sonst Steuernummer des Kunden): die
> Rechnungs-PDF druckt „USt-Nr.“ nur aus diesem Feld, und auf der
> automatischen Rechnung blieb es bis 2026-09-28 leer
> (`tests/test_rechnung_ustid.py`). Seit 2026-10-22 auch die **Referenz**
> (`internal_reference` = `customer_reference` des Laufzettels, ohne ihn
> leer; vorher die Projektnummer, §5.6f).

| Stelle | was sie zeigt |
|---|---|
| `GET /purchase-orders/{id}/running-sheet` | den Laufzettel, im Modul `purchase` |
| `GET /order-confirmations/{id}/running-sheet` | dito, Modul `sales` |
| `GET /invoices/{id}/running-sheet` | dito, Modul `accounting` |
| `shared/LaufzettelKarte.jsx` | die aufklappbare Karte auf allen dreien |
| `GET /packing-items/{id}/running-sheet/pdf` | das **PDF** zur Picklisten-Position, Modul `logistics` (seit 2026-11-11) |

> **Je Fachrouter ein eigener Endpunkt**, nicht der vorhandene unter
> `/running-sheets/`. Der hängt am Modul `sales`; wer nur Einkauf darf, sähe auf
> der Bestellseite sonst ein 403 statt des Laufzettels. Dieselbe Überlegung wie
> beim Versandprotokoll (§5.9a). Die Karte hat aus demselben Grund **keinen
> PDF-Knopf** — der Laufzettel-Druck liegt in `sales`.
>
> **Die Pickliste druckt ihn selbst** (seit 2026-11-11). Ihr Knopf
> „Laufzettel“ öffnete vorher `/running-sheets/…/pdf` aus `sales`: ohne
> Laufzettel zum Angebot stand im neuen Tab rohes JSON („Running sheet not
> found for this quote“), und wer nur Logistik darf, bekam ein 403.
> - `GET /packing-items` trägt je Position `has_running_sheet`, beim Lesen
>   abgeleitet: zuerst über das Angebot (`quote_id`), sonst über eine
>   `running_sheet_id`, die es noch gibt. Ein später angelegter Laufzettel
>   zählt sofort. Regel einmal in `helpers/laufzettel` (`laufzettel_der_positionen`
>   für alle Positionen in zwei Zugriffen, `laufzettel_der_position` für den
>   Abruf).
> - `GET /packing-items/{id}/running-sheet/pdf` (Router `logistics`) baut das
>   PDF über `helpers/laufzettel_pdf.laufzettel_pdf_html` – denselben Weg wie
>   `sales.py`, der Helfer liegt deshalb dort statt in `sales.py` – und
>   antwortet `inline`; ohne Laufzettel 404 „Zu dieser Position gibt es keinen
>   Laufzettel.“
> - `logistics/PacklistTab`: mit Laufzettel der Knopf wie bisher
>   (`laufzettel-btn-{id}`), ohne ihn ausgegraut „Kein Laufzettel“
>   (`laufzettel-fehlt-{id}`); ohne Vorgang kein Knopf. Fehlt das Feld (ältere
>   Antwort), gilt er als aktiv.
> - Tests: `tests/test_pickliste_laufzettel.py`, `logistics/PacklistTab.test.jsx`.

**Neutrale Etiketten sind ein Kennzeichen, kein Text.** `neutral_labels` am
Laufzettel trägt die Aussage, das Freitextfeld `labels` bleibt für alles
daneben (im Formular „Sonstiges").

- **Warum kein Freitext.** Übersetzen lässt sich nur eine Aussage, die als
  Ja/Nein vorliegt. Aus „neutrale Etiketten, Frei Haus" ließe sie sich nur
  zurückraten, und bei der ersten abweichenden Formulierung stünde auf einer
  Bestellung nach Ostasien **keine** Etikettenanweisung mehr — bemerkt hätte es
  niemand bis zur Anlieferung.
- **Die Vorbelegung kommt aus `customer.neutral_labels`**, aber nur als
  Vorschlag. Im Formular gilt `sheet.neutral_labels ?? customer.neutral_labels`
  — **`??`, nicht `||`**: ein am Laufzettel bewusst *abgewähltes* Kennzeichen
  darf der Kunde nicht wieder anhaken. Genau so entstünde sonst still eine
  falsche Anweisung.
- **Der Prefill schreibt „neutrale Etiketten" nicht mehr in den Freitext.**
  Sonst stünde dieselbe Aussage zweimal im Laufzettel und zweimal im Ausdruck.
- **Altbestand:** `python -m backend.scripts.migrate_running_sheet_neutral_labels
  --apply` (idempotent) setzt das Kennzeichen aus dem alten Text. Ohne den Lauf
  zeigte ein Laufzettel, dessen Text die Etiketten nennt, ein leeres Kästchen —
  ein sichtbarer Widerspruch, und auf der Bestellung fehlte der Hinweis.
  Abgeleitet wird aus dem **Text**, nicht aus dem Kunden: der Text ist, was
  damals entschieden wurde, und `running_sheets` führt gar keine `customer_id`.

**Die Formulierungen stehen einmal** in `utils/laufzettel.py` (`HINWEISE`), je
Kennzeichen als ganzer Satz in DE/EN/TR. PDF und E-Mail der Bestellung ziehen
beide von dort — liefen sie auseinander, stünde im Anhang etwas anderes als in
der Mail.

- **Die Sprache kommt aus dem Lieferantenstamm** (`supplier.language`), nicht
  aus der Sprachwahl des Versand-Dialogs: der Hinweis gehört zum Beleg und soll
  auch im PDF richtig stehen, das niemand per Mail verschickt.
- **Das ganze Bestell-PDF steht seit 2026-10-21 in der Sprache des
  Lieferanten** (§5.5g), nicht nur der Hinweis – Abruf und Mailanhang gleich
  (`purchase.bestell_pdf_html`). Bis dahin blieb das Dokument deutsch, und im
  Mailanhang galt die Mailsprache.
- Die Sätze stehen **im selben Block wie die Bemerkungen** der Bestellung und
  vor ihnen — für den Lieferanten ist beides dasselbe: was er beachten muss.
  In der Mail ist das seit 2026-10-13 der Block „Anmerkungen“ direkt nach der
  Einleitung; grauer Kasten und Positionsliste sind dort weg (§5.9c).
- Übergeben werden sie als **Parameter** (`laufzettel_hinweise`), nicht über das
  `order`-dict: ein Feld im Beleg lüde dazu ein, sie versehentlich
  mitzuschreiben, und damit wäre die Ableitung wieder eine Kopie.

**Kundenreferenz** (seit 2026-11-26). Die Bestell- oder Vorgangsnummer des
Kunden stand vorher nur am Laufzettel, der erst nach der Freigabe entsteht;
„Ihre Anfrage“ im Angebots-PDF blieb fast immer „–“. Heute trägt sie schon
die Anfrage:

| Schritt | Verhalten |
|---|---|
| Verkaufsanfrage, Angebot | Feld `customer_reference` (`models/sales.Kundenreferenz`: gekürzt, höchstens 200 Zeichen, leer = `None`); Eingabe „Kundenreferenz“ (`shared/KundenreferenzFeld`, `data-testid` `inquiry-customer-reference` / `quote-customer-reference`) im Anfrageformular, in „Neues Angebot“ und im Bearbeiten der Angebots-Detailseite; die Anfrage-Detailseite zeigt sie, geändert wird über „Bearbeiten“ (Formular) |
| `PUT` | ein Rumpf ohne das Feld lässt es stehen (VA über `model_fields_set`, Angebot über `filter_update`), `""` entfernt es |
| VA → Angebot | übernommen |
| VA → EA → Angebot | die EA trägt sie nicht; `convert-to-quote` liest sie aus der Verkaufsanfrage. Nie in Mail oder PDF an den Lieferanten |
| Duplizieren, „Als Kopie neu bestellen“ | **nicht** übernommen – neuer Vorgang |
| Sammelangebot | die Referenzen der Quellen, jede einmal, mit „ / “ (`sales._sammelreferenz`) |
| Angebots-PDF | Angebot vor Laufzettel (`angebot_pdf.angebot_pdf_kontext`) |
| Laufzettel | Vorbelegung aus dem Angebot, nur in ein leeres Feld – im Dialog und in `POST /running-sheets` |
| AB-PDF „Referenz“ | Laufzettel vor Angebot (`helpers/ab_pdf._referenz_des_angebots`) |
| Rechnung (beide Vorbelegungen, automatische Rechnung), Lieferschein | Laufzettel, sonst Angebot (seit 2026-11-26) – `helpers/laufzettel.kundenreferenz(db, laufzettel, *belege)`, die eine Stelle, auch für das AB-PDF; die Rechnung speichert den Wert als `internal_reference` (über `rechnungsangaben(…, referenz=…)`) |
| Suche | Übersichten von Anfragen und Angeboten suchen auch darin |
| Auskunft / Löschen | steht in der Kundenauskunft; das Pseudonymisieren lässt sie am Beleg wie `notes` – sie ist gedruckter Belegtext |

`tests/test_kundenreferenz.py`, `frontend/src/components/sales/kundenreferenz.test.jsx`.

**Was der Laufzettel aus dem Kundenstamm zieht** (Vorbelegung, nur in leere
Felder — gefüllte bleiben stehen):

| Laufzettel | Quelle |
|---|---|
| Lieferadresse und Land | **erste `delivery_addresses`**, sonst `billing_address` |
| Anlieferzeiten | `delivery_times` („Mo-Fr 8:00-16:00") |
| Versand | `has_loading_dock` → „Mit Hebebühne" |
| Etiketten (Kennzeichen) | `neutral_labels` |
| Sonstiges | `frei_haus` → „Frei Haus" |
| Lieferbedingungen | `pallet_type` |
| Max. Palettenhöhe | `max_pallet_height` |
| Zahlungsziel, AB- und RG-Mail, Kundennummer, Land, Ansprechpartner | gleichnamige Felder |

- **Die Lieferadresse hat Vorrang vor der Rechnungsanschrift.** Bis 2026-09-17
  stand immer die Rechnungsanschrift im Laufzettel — bei jedem Kunden, dessen
  Ware woandershin geht, also die falsche. Genommen wird die **erste**
  Lieferadresse; dieselbe Regel benutzt `routes/invoices.py` seit jeher.
- **„Anlieferzeiten", nicht „Lieferzeit".** Das Feld heißt technisch
  `delivery_time`, meint aber das Zeitfenster des Kunden und **nicht** die
  Produktionsdauer. Die steckt an der Angebotsposition
  (`supplier_delivery_time_min/max`, in Wochen) und hat mit dem Laufzettel
  nichts zu tun. Die Anzeigetexte sind an allen fünf Stellen umbenannt, der
  Feldname bleibt (§11).
- **Die Hebebühne steht zweimal.** Als Text im Versandfeld des Laufzettels
  *und* als eigene Zeile im Fracht-Badge, die direkt aus dem Kunden kommt.
  Die Zeile ist die verlässliche; der Text ist eine Momentaufnahme.

> **Der Wareneingang bekommt die Etiketten als *Text*.** `shipping_info.labels`
> ist eine Zeichenkette, kein Kennzeichen. Seit `neutral_labels` eigenständig
> ist, muss `utils/laufzettel.etiketten_text(kennzeichen, freitext)` beides
> zusammenführen — sonst verschwindet die Angabe lautlos aus dem Fracht-Badge,
> obwohl sie am Laufzettel angehakt ist. Genau das ist am 2026-09-17 kurzzeitig
> passiert; beide Zweige in `warehouse.py` gehen jetzt über den Helfer.

> Was das **nicht** kann: den Hinweis für einen einzelnen Lieferanten anders
> formulieren. Führt ein Angebot zu zwei Bestellungen bei zwei Lieferanten,
> bekommen beide denselben Satz in ihrer Sprache. Wer dort etwas anderes
> braucht, schreibt es in die Notizen der Bestellung.

**Laufzettel-PDF** (seit 2026-10-21, Entscheidung des Betreibers).
`GET /running-sheets/{id}/pdf` und `/running-sheets/by-quote/{quote_id}/pdf`
folgen der Word-Vorlage „Laufzettel Kundenauftrag“: **A4 hoch,
schwarz-weiß, ohne Logo, ohne Fußzeile**, Raster, Linien (dünn 0,5 pt,
dick 2,25 pt unter Kopf, Artikeln, Klischee, Faktura und Sonstigem),
Grautöne (#f2f2f2: Kunde, Referenz, Lieferzeit-Zeile, Zahlungsbedingungen)
und Reihenfolge wie dort. Vorher ein Querformat mit vier Kästen in der
Markenfarbe, Firmenkopf und Fußzeile. Beide Wege bauen über
`sales.laufzettel_pdf_html`; den Kontext sucht
`helpers/laufzettel_pdf.laufzettel_pdf_kontext(db, sheet)` beim Lesen
zusammen, gespeichert wird nichts. Vorlage `services/templates/running_sheet.py`
(Spaltenbreiten in mm als Konstanten), Renderer
`PDFService.generate_running_sheet_html(sheet, kontext)` – er formatiert und
escaped nur.

| Feld | Quelle |
|---|---|
| Betreuer | Kürzel des **wirksamen Verkäufers des Angebots** (seit 2026-11-26, `helpers/verkaeufer.verkaeufer_des_angebots`, §5.11 – dieselbe Leseregel wie Liste und Angebots-PDF), abgeleitet beim Drucken, nichts am Laufzettel gespeichert; ohne auflösbares Angebot oder Verkäufer (Altbestand, pseudonymisierter Zugang) wie bisher des Anlegenden (`created_by` → `users`; Altbestand über die E-Mail-Adresse). Beide Druckwege (Verkauf, Pickliste) gehen über `laufzettel_pdf_kontext`. Regel wie die Spalte „Vertreter“ (`utils/format.vertreter_kuerzel`, §5.1a): „Torben Andreas“ → „TOA“, nur Vorname → drei Buchstaben, ohne Vornamen drei Zeichen vor dem „@“, sonst leer. Bis 2026-11-25 „TA“ aus je einem Buchstaben |
| Kunde, Land, Ansprechpartner, Referenz Kunde | `customer_name`, `country`, `contact_person`, `customer_reference` |
| Datum | `date` des Laufzettels als deutscher Kalendertag, `TT.MM.JJ` |
| Kunden-Nr | Laufzettel, sonst Kunde; Umbruch nach dem Bindestrich |
| NK (unter der Kunden-Nr) | Interessent, **oder** keine AB des Kunden zu einem anderen Angebot, angelegt vor dem Laufzettel und nicht storniert (`ist_neukunde`; Datum oder Text, in Python verglichen; AB ohne Datum zählt als früher) |
| Angebots-Nr | Laufzettel, sonst Angebot |
| SIP/Charge | je Lieferant der Bestellungen zum Angebot (`sales_quote_id`) „( ) Lieferant Nummer, Nummer“; stornierte nicht, eine zusammengeführte unter der Nummer ihrer Sammelbestellung; ohne Bestellung drei leere Ankreuzzeilen |
| Artikeltabelle | **immer mindestens sechs Zeilen**; je Laufzettel-Artikel Name, `info`, `material`, „{n} T Stk“ (`quantity`/1000, Dezimalkomma), „€ {Preis}“ je 1.000 (`number_de`, Euro vorn wie die Vorlage) |
| Maße, Art.nr. | aus der zugeordneten Angebotsposition (`zuordnen`, siehe unten): „350 x 600 mm“ und die Zusatzmaße wie in `_build_item_specs` („Seitentasche: 100 mm“), `variant_number` als „Art.nr.“ über `info` |
| Lieferzeit | `utils/liefertermine.lieferzeit_spanne` über die freigegebenen Positionen mit den Werten der freigegebenen Variante, „5-6 Wochen“ / „ab 5“ / „bis 6“ – **nicht** `delivery_time` des Laufzettels (das sind die Anlieferzeiten) |
| KW-Wunsch | `calendar_week_request` als „KW 46“ |
| Druckfreigabe | `print_approval`, in der Kopfzeile hinter der Beschriftung |
| Anzahl Klischees / Klischeekosten | Summe der Klischee-Faktoren (`resolve_cliche_multiplier`) bzw. `sum_cliche` über die freigegebenen Positionen mit Klischeekosten (§5.4); ohne leer |
| Lieferadresse, Land | `delivery_address` (mehrzeilig), `delivery_country` unten in der Zelle |
| Etiketten | `utils/laufzettel.etiketten_text(neutral_labels, labels)` |
| Versandbedingungen | `shipping_conditions`, „WA: {Anlieferzeiten}“ (`delivery_time` des Laufzettels, sonst `customers.delivery_times`), „Muster ENOL: {sample_enol}“, „Max. Pal.-Höhe: … cm“ nur wenn gesetzt |
| Lieferbedingungen | „{delivery_terms} //“, darunter „Frei Haus“ (Kundenkennzeichen `frei_haus`) oder „Unfrei/ Frachtdifferenz:“ mit „{Betrag} €“ aus `belegfracht` des Angebots (§5.6b); bei Frei Haus kein Betrag |
| Faktura | „AB per Mail an:“ `order_confirmation_email`, „RG per Mail an:“ `invoice_email`; Zahlungsbedingungen: Text des Laufzettels, sonst `zahlungsart_text` der Bedingung des Kunden |
| Sonstiges | `miscellaneous`: erste Zeile in der ersten Linie, der Rest in der zweiten |

- **Stempelfelder bleiben leer**: „PRODUKTIONS-PLAN“, „VERKAUFS-LISTE“
  (unter Datum und Kunden-Nr), „DRUCK-FREIGABE“ (unter dem Preis),
  „BEZAHLT!“ (über den Zahlungsbedingungen), grau und dünn umrandet – sie
  werden auf Papier abgehakt. Ebenso die sechs Kästchen im Kopf und die
  Kästchen „Klischee-AB“/„Klischee-RG“.
- **Zuordnung Artikel → Angebotsposition**: der Laufzettel führt keinen
  Verweis. Die Vorbelegung (`RunningSheetModal`) legt die Artikel in der
  Reihenfolge der freigegebenen Positionen an (`approved !== false`); es gilt
  die Position an derselben Stelle, solange der Name passt, sonst die
  einzige mit genau diesem Namen. Geraten wird nicht – ohne Zuordnung keine
  Maße und keine Art.nr. Die Maße, die die Vorbelegung an den Namen hängt
  („Beutel (350 x 600 mm)“), werden bei einer Zuordnung abgeschnitten
  (`utils/laufzettel.name_ohne_masse`), sie stehen darunter.
- **`price` des Laufzettels ist kein Frachtbetrag**: die Vorbelegung setzt
  dort die Angebotssumme (`quote.total_amount`), ein Formularfeld gibt es
  nicht. Das PDF liest es deshalb nicht.
- Schrift im Image ist DejaVu Sans (breiter als Arial): Angebots-Nr. 9,5 pt
  fett in einer Zeile, „Kunden-Nr:“ 9,5 pt.

Tests: `tests/test_laufzettel_pdf.py` (Vorlage: Reihenfolge, A4 hoch ohne
Markenfarbe/Logo/Firmendaten, sechs Zeilen, T Stk, Euro vorn, Maße und
Art.nr., Betreuer, NK, SIP mit und ohne Bestellung, Klischee, Frei
Haus/Unfrei, WA, leere Felder, Escaping; Helfer mit einer Attrappe der
Datenbank: `lieferzeit_spanne`, `zuordnen`, `ist_neukunde`,
`bestellungen_zum_angebot`, Kontext; Sucher für beide Routen; API: beide
Wege `inline`, PDF-Text über PyPDF2 mit Betreuer, Kunde, T Stk, Lieferant
und Bestellnummer, NK beim Neukunden und Interessenten, keins nach einem
früheren Auftrag), `test_pdf_escaping::test_laufzettel`.

### 5.14 Belegstatus: Wort, Farbe und Vorgangsstand

Seit 2026-10-12. Vorher legte jeder Bildschirm Wort und Farbe eines Status
selbst fest, an über einem Dutzend Stellen — Blau hieß im Verkauf
„Versendet" und im Einkauf „Bestellt", die Liste der Einkaufsanfragen färbte
jeden unbekannten Status **rot** (auch „Angeboten"), und Kunden-Belegverlauf
und Suche zeigten den internen Schlüssel („ordered").

**Wort und Farbe stehen nur in `frontend/src/components/shared/belegStatus.js`.**
Angezeigt wird über `shared/StatusBadge.jsx` (`<StatusBadge status form="liste|detail">`).
**Gleiches Wort, gleiches Aussehen, auf jeder Seite – und jedes Wort sieht
anders aus** (seit 2026-12-04). Bis dahin teilten sich 20 Wörter neun Farben:
„Versendet“, „Angeboten“, „Im Angebot“ und „Berechnet“ waren alle blau und in
der Liste der Einkaufsanfragen nicht zu unterscheiden. In der hellen
Pillenform lassen sich aber nur etwa neun Farbtöne sicher auseinanderhalten,
deshalb zwei Achsen: **der Farbton ist das Thema, die Füllung die Stufe.**

| Farbton | Thema | Rahmen | hell | mittel | kräftig |
|---|---|---|---|---|---|
| grau | noch nichts / abgelegt | | Entwurf (`draft`, `pending`) | | Geschlossen |
| gelb | wartet bei uns | | Im Einkauf, In Prüfung | | |
| blau | liegt bei anderen | | Versendet | Berechnet | |
| pink | Angebot | | Angeboten | Im Angebot | |
| grün | zugesagt, Geld da | | Freigegeben, Bestätigt, Angenommen | | Bezahlt |
| petrol | Bestellung | | Bestellt, In Bestellung | | Abgeschlossen |
| lila | Ware | Teilgeliefert | Angeliefert (Bestellung `delivered`) | | Geliefert |
| orange | in anderem Beleg aufgegangen | | Zusammengeführt | | Konvertiert |
| rot | Problem | Storniert | Abgelehnt | | Überfällig |

- **Rahmen** = teilweise oder aufgehoben, **hell** = läuft, **mittel** = läuft,
  einen Schritt weiter, **kräftig** = Endstand. **Kräftig sind nur echte
  Endstände** (mit dem Nutzer abgestimmt); „Im Angebot“ und „Berechnet“ haben
  deshalb die mittlere Stufe.
- Die Töne heißen nach ihrem Aussehen (`TON.blau`, `TON.blau_mittel`,
  `TON.lila_rahmen`, `TON.gruen_voll` …). Der Rahmen ist ein `ring` nach innen,
  kein `border` – die Pille bleibt so groß wie die anderen.
- **Ein neues Wort bekommt einen Platz in dieser Tabelle, keinen zehnten
  Farbton.** Gleich aussehen dürfen nur Wörter mit derselben Aussage
  (Freigegeben/Bestätigt/Angenommen, Bestellt/In Bestellung, Im Einkauf/In
  Prüfung); `belegStatus.test.js` prüft, dass sonst kein Aussehen doppelt
  vergeben ist.
- **Lager und Logistik nutzen dieselben Töne** über
  `shared/logistikStatus.js` (Pickliste, Warenausgang, Fracht, Lieferschein;
  eigene Schlüssel, deshalb eine eigene Datei): Gelb wartet bei uns (Offen,
  Kommissioniert; mittel: Wird verpackt, Palettenschein beklebt), Grün ist
  fertig (Fertig, Bereit zur Abholung, Erstellt), Blau liegt bei anderen
  (Angemeldet, Versendet – dasselbe Wort wie am Beleg), Lila ist Ware
  unterwegs (Abgeholt, kräftig: Zugestellt wie „Geliefert“), Grau kräftig ist
  abgelegt (Gedruckt). Vorher war „Abgeholt“ im Warenausgang grün und in der
  Fracht blau, und Fracht und Lieferschein zeigten den Schlüssel
  („angemeldet“) statt des Worts. Die Filterkacheln über den Listen nehmen
  ihren Farbton aus `logistikKachel`.

Ein **unbekannter** Status steht grau mit seinem Schlüssel da, nie rot.
`tests/test_vorgang.py` sucht in allen Komponenten nach einer eigenen
Zuordnung (`draft: 'bg-…'`, `=== 'draft' ? 'bg-…'`, `case 'draft': return …`,
auch reine Wortlisten). Ausgenommen sind die Provisionen — dort heißt `paid`
„Ausgezahlt", ein eigener Statussatz — und die Knopfbeschriftung der
Schnellanlage. Die Logistik-Status (`offen`, `in_verpackung`, `versendet` der
Verpackungspositionen, Fracht, Lieferschein) haben eigene Schlüssel und stehen
in `shared/logistikStatus.js`; die Verrechnung der Gutschrift ist ein eigener
Statussatz und **nicht** Teil davon.

**Eine Pille je Beleg** (seit 2026-12-01) in jeder Liste und auf jeder
Detailseite von Verkaufsanfrage, Einkaufsanfrage, Angebot, Bestellung und AB
(`shared/BelegStatusFeld.jsx`, keine Zeile mehr darunter). Der **vorderste**
Beleg eines Vorgangs zeigt seinen eigenen Status, die Belege davor zeigen,
wohin der Vorgang weitergegangen ist. Gespeicherte Status und Statuswechsel
ändern sich dadurch nicht, nur die Anzeige:

| Beleg | solange er der vorderste ist | sobald es weitergeht |
|---|---|---|
| Verkaufsanfrage | Entwurf | Im Einkauf → Im Angebot → In Bestellung → … |
| Einkaufsanfrage | Entwurf, Versendet | Im Angebot → In Bestellung → … |
| Angebot | Entwurf, Versendet, Freigegeben | In Bestellung → … |
| Bestellung | Entwurf, Bestellt | Teilgeliefert/Geliefert → … |
| AB | Entwurf, Versendet, Bestätigt | Teilgeliefert/Geliefert → … |

„…“ = Teilgeliefert/Geliefert → Berechnet/Überfällig → Bezahlt. Die Stufen
(`vorgang.STUFEN`, Reihenfolge = Treppe): `angefragt` („Entwurf“, grau) →
`im_einkauf` (gelb) → `im_angebot` (blau) → `in_bestellung` (petrol) →
teilgeliefert/geliefert → berechnet/überfällig → bezahlt, dazu abgelehnt und
zusammengeführt.

- **Die Regel steht einmal:** `belegStatus.belegAnzeige(belegart, status, stufe)`.
  Ein eigener Endstand (abgelehnt, storniert, zusammengeführt) gewinnt immer.
  Sonst zeigt die Pille die Stufe, wenn deren Ebene (`STUFEN_EBENE`) über dem
  Rang der Belegart liegt (`BELEGART_RANG`: Anfrage 0, Einkaufsanfrage 1,
  Angebot 2, Bestellung und AB 3), sonst den eigenen Status. Ohne Status
  (Projektfenster) die Stufe. Zeigt sie die Stufe, nennt der Tooltip den
  eigenen Status.
- **`pending` heißt überall „Entwurf“** (grau, `STATUS.pending`): es kommt
  nur bei Einkaufsanfrage, Bestellung und AB vor und heißt dort „angelegt,
  noch nicht raus“ – dasselbe wie `draft`. Pille, Auswahlfelder, Suche,
  Kundenverlauf und Produkthistorie sagen dasselbe Wort.
- **Bestellstatus `delivered` heißt „Angeliefert“**: die Ware ist vom
  Lieferanten bei uns (`production_plan._persist_items`). „Geliefert“ ist nur noch
  die Vorgangsstufe `geliefert` – die Ware ist beim Kunden.
- Die Status-Auswahlfelder von Einkaufsanfrage und Bestellung ziehen ihre
  Wörter über `statusOptionen(...)` aus `belegStatus.js`.
- **Ab wann eine Stufe gilt:** `in_bestellung`, sobald es eine Bestellung gibt,
  die nicht storniert ist, **auch ein Entwurf** (eine zusammengeführte mit dem
  Status ihrer Sammelbestellung). `im_angebot`, sobald es ein aktives Angebot
  (auch ein Entwurf) oder eine AB gibt. Sind alle Angebote raus, bleibt es
  „abgelehnt“/„zusammengeführt“, auch neben einer laufenden Einkaufsanfrage.
  `im_einkauf`, sobald es eine nicht stornierte Einkaufsanfrage gibt, **auch
  `draft`/`pending`**. Sonst `angefragt`.
- **Filter und Sortierung gehen über das Wort der Pille.** Die Statusfilter der
  fünf Übersichten bieten „Alle“ plus die Wörter an, die in der geladenen
  Liste vorkommen (`anzeigeOptionen`); ein gewählter Wert, der nach dem
  Neuladen fehlt, bleibt als Option stehen. `statusSortwert(vorgaenge, beleg,
  belegart)` sortiert erst die eigenen Status (Reihenfolge von `STATUS`), dann
  die Stufen (Treppe), am Ende die Endstände; ohne Pille unten.
  Die Vorgänge holt je Übersicht **ein** `useVorgaenge` für die ungefilterte
  Liste (bei den Einkaufsanfragen in `usePurchaseInquiries`).

- **Berechnet, nie gespeichert** (`routes/helpers/vorgang.vorgangsstand`,
  `GET /api/vorgaenge?projekte=…`). Den Stand in jeden Beleg zu schreiben hieße,
  dass jeder spätere Schritt alle Belege davor kennen und anfassen muss — die
  Verkettung, die beim Versand (AUDIT.md #142) Belege falsch zurückgesetzt hat.
- **Eine Abfrage je Sammlung für viele Projekte** (`vorgangsstaende`), nicht
  eine je Zeile; das Frontend fragt über `shared/useVorgaenge.js` einmal je
  Übersicht, höchstens 500 Projekte je Aufruf.
- **Auch der Einkauf trägt eine Nummer** (seit 2026-10-13): direkte
  Einkaufsanfrage und Schnellanlage samt Nachbestellen vergeben sie selbst
  (§5.3, „Projektnummer im Einkauf“). Vorher fehlte dort der Vorgangsstand,
  und die Statuspille zeigte nur den Belegstatus.
- **Woraus:** Anfragen, Angebote, Bestellungen und AB über `project_number`
  (eine zusammengeführte Bestellung zählt mit dem Status ihrer
  Sammelbestellung); geliefert über die
  Verpackungspositionen der AB und Bestellungen — Lagerware und leere Hüllen
  eines Splits zählen nicht; Rechnungen über `sales_quote_id`/`order_confirmation_id`,
  ohne Entwurf, Storno und Stornobeleg.
- **Rechte:** Der Endpunkt hängt am Dashboard-Router (modulübergreifend) und
  prüft selbst: ohne Leserecht auf Verkauf **oder** Einkauf 403; berechnet,
  überfällig und bezahlt nur mit Leserecht auf die Buchhaltung — sonst endet
  der Stand vorher, dieselbe Grenze wie beim Reiter „Umsätze".
- Stufen und Wörter gespiegelt in `vorgang.STUFEN` ↔ `belegStatus.VORGANG`;
  `tests/test_vorgang.py` hält beide aneinander.

**Wann ein Schritt den Vorgänger mitnimmt** — nur wo der Vorgänger sonst etwas
Falsches behauptet:

- **Das Angebot wird erst „Bestellt", wenn eine seiner Bestellungen bestellt
  ist** (`vorgang.angebot_bestellt`, aufgerufen bei „Bestellt", bei einer
  Sammelbestellung für jedes Angebot dahinter über `angebote_der_bestellung`).
  Vorher setzte schon `convert-to-purchase-order` — also der
  **Bestellentwurf** — den Status. Freigabe und neue Positionen bleiben trotzdem
  gesperrt, sobald es irgendeine Bestellung gibt: die Sperre fragt die
  Bestellungen (`vorgang.hat_bestellung`), nicht mehr den Status.
- **Eine AB zu einer bestellten Bestellung ist „Bestätigt"**
  (`vorgang.ab_bestaetigen`), auch eine, an die „Bestellt" die Bestellung
  hängt (`ab_anhaengen`, §5.5e) — die blieb vorher „Entwurf" — und die der
  Schnellanlage, die „pending" anlegte. Aus `sent` heraus ebenfalls:
  „Bestätigt" ist der weitere Stand (§5.9a). Seit 2026-11-26 eine AB je
  Angebot: „Bestätigt“, sobald die **erste** ihrer Bestellungen bestellt ist.
  Der Vorgangsstand (je Projektnummer) und die Sperren (`hat_bestellung`)
  fragen weiter die Bestellungen und bleiben unberührt.
- Altbestand: `python -m scripts.repair_bestellstatus` (Probelauf ohne `--apply`).

### 5.15 Lieferschein-PDF

Seit 2026-10-20 folgt `GET /api/delivery-notes/{id}/pdf` dem Muster der
Betreiberin. Vorher baute die Route ein eigenes HTML (Absender und Notiz
unescaped) mit Produktname, Artikelnummer, Menge und Einheit, ohne Logo,
Spezifikation und Fußzeile. Vorlage `services/templates/delivery_note.py`,
gebaut von `PDFService.generate_delivery_note_html(note, kontext)`; den
Kontext lädt `routes/logistics._lieferschein_kontext`. Ausgeliefert über
`inline_pdf`, der Abruf setzt den Lieferschein wie bisher auf „gedruckt“.

**Aufbau** (von oben):

- Logo rechts oben (`company_settings.logo_data`/`logo_url`, ohne Logo der
  Firmenname wie auf der AB), links die kleine unterstrichene Absenderzeile
  „Firma / Straße • PLZ Ort“ und darunter die Empfängeranschrift mit Land.
- „LIEFERSCHEIN“ und drei umrandete Kästen:

  | Kasten | Zeile | Quelle |
  |---|---|---|
  | 1 | Lieferschein-Nr., Lieferschein-Datum | `delivery_note_number`; `delivery_date`, sonst `created_at` |
  | 2 | Bestellt von | Laufzettel über `rechnungsangaben` (`ordered_by`, sonst `contact_person`) |
  | 2 | Bestellt am | Datum der AB (`confirmation_date`, sonst `created_at`) |
  | 2 | Referenz | Laufzettel `customer_reference` |
  | 3 | Kunden-Nr | `customers.customer_number` |
  | 3 | Ust-Nr | `rechnungsangaben` (`vat_id`, sonst `tax_number`) – dieselbe Regel wie „USt-Nr.“ auf der Rechnung |

  Leere Werte bleiben leer, die Zeile bleibt stehen.
- Tabelle „Pos. / Menge / Artikelbezeichnung“ und je Zeile ein leeres
  Kästchen „OK“. Menge mit Tausenderpunkt (Lieferscheinzeile, sonst
  `quantity_packed`/`quantity_production`).
- Die Bezeichnung: Produktname (fett), darunter die Zeile „Art.-Nr. …“ mit unserer
  Artikelnummer: Zeile, Verpackungsposition, AB-Position, sonst
  `article_number_7` der Variante im Produkt (seit 2026-10-22 statt einer
  eigenen Spalte, §7). Dann die Spezifikation **wie auf der AB**
  (`_build_item_specs`, deutsch, `show_alternatives=False`, mit Schmückungen
  und Template-Werten), aber **ohne die Gewichtszeile** (`include_weight=False`
  – sonst stünde das Gewicht zweimal). Dann „Bestellmenge“ (AB-Position,
  `effective_quantity`), „Liefermenge“, abgesetzt „art. &lt;Kunden-Artikelnummer&gt;“
  (nur wenn gesetzt), abgesetzt „Nettogewicht/1.000 Stück: X kg“
  (`weight_per_1000` der AB-Position, sonst der Verpackungsposition,
  `masszahl`) und „Warennummer“ (nur wenn gesetzt). Die Notiz der
  Lieferscheinzeile steht darunter.
- **Fracht** als letzte Position, wenn eine der beteiligten ABs Fracht
  berechnet (`belegfracht`, Frei-Haus-Grenze eingerechnet wie Rechnung und AB,
  §5.6b): Menge 1, ohne Artikelnummer (bis 2026-10-22 „FKD“ in der Spalte),
  „Frachtkosten per Spedition / auf Palette“,
  bei reinen Paketen „Frachtkosten per Paketdienst“
  (`pdf_service.frachtbezeichnung`). **Keine Beträge** – der Lieferschein
  nennt keinen Preis.
- Unter der Tabelle der feste Eigentumsvorbehalt, dann „Foliengewicht“
  (Σ `weight_per_1000` × Liefermenge / 1000, „X kg netto“; ohne bekanntes
  Gewicht leer statt „0 kg“; seit 2026-10-22 über `pdf_service.foliengewicht`,
  denselben Rechenweg wie das Rechnungs-PDF, §5.6f) und „Versandeinheiten“ (`pdf_service.versandeinheiten`:
  eine Einheit je `pallet_group_id`, sonst je Position; `palette_type`
  euro/einweg → „Europalette“/„Einwegpalette“, `pack_type` paket → „Paket“,
  ohne Angabe „Palette“ wie in Pickliste und Fracht-Formular), danach die
  Notiz des Lieferscheins als „Bemerkung“ – außer dem internen Hinweis
  „Automatisch erstellt aus Fracht …“ (`logistics_service.AUTO_NOTIZ`).
- Fußzeile wie auf AB und Angebot (Firma, Anschrift, Kontakt;
  Geschäftsführer, Register, USt-IdNr.; Bank).

**Datenweg je Zeile.** Die Zeilen sind die des Lieferscheins (`items`).
- **Verpackungsposition:** über `DeliveryNoteItem.packing_item_id`, das
  `auto_create_delivery_note` seit 2026-10-20 setzt. Altbestand ohne das Feld
  ordnet `logistics_service.lieferschein_zuordnung` unter den
  `packing_item_ids` des Lieferscheins nach Positionsnummer, Produktname und
  Artikelnummer zu, jeweils nur eindeutig. Die Positionsnummer allein ist die
  der Bestellung und zwischen zwei Bestellungen nicht eindeutig; geraten wird
  nicht.
- **AB:** die eigene der Verpackungsposition (`order_confirmation_id`), sonst
  die des Lieferscheins, sonst die der Bestellung (`find_confirmation_for_order`).
- **AB-Position:** `ab_position_zur_verpackung` (AUDIT.md #67), dieselbe
  Zuordnung wie die Rechnung. Ein Lieferschein ohne Verpackungspositionen,
  aus einer AB angelegt, findet seine AB-Positionen über die Positionsnummer.
- **Laufzettel** über das Angebot der AB (`laufzettel_zu_beleg`, §5.13),
  sonst über die Verpackungsposition, sonst `running_sheet_id`.
- **Produkte** (Warennummer, Artikelnummern) in einem `$in`-Zugriff.
- Ohne Verpackung und AB (Fracht mit `content_description`) bleibt die Zeile
  schlicht: Text und Menge.

**Absender.** Beide Erzeuger (`POST /delivery-notes`,
`auto_create_delivery_note`) lasen bis 2026-10-20 `db.settings` mit
`{"type": "company"}` – die Sammlung gibt es nicht, der gespeicherte Absender
blieb immer leer. Jetzt `logistics_service.absender_aus_firmendaten`
(`company_settings`: Firmenname mit Rechtsform, Straße, PLZ, Ort, Land).
Das PDF liest den Absender ohnehin **live** aus den Firmendaten (nur der
Firmenname, wie auf der AB); die gespeicherten `sender_*` gelten nur, wenn
es keine Firmendaten gibt. Die Empfängeranschrift ist die des Lieferscheins;
fehlt sie ganz, die erste Lieferadresse des Kunden, sonst seine
Rechnungsanschrift.

**Anonym** (`is_anonymous`): kein Logo, keine Firmen-Fußzeile, die
Absenderzeile allein aus `anonymous_sender_*` – fehlen die, bleibt sie leer,
ein Rückfall auf unser Haus wäre genau, was verborgen werden soll. Das rote
„ANONYMISIERT“ steht **nicht** mehr auf dem PDF (es geht an den Endkunden);
die Lieferscheinliste (`DeliveryNoteTab`) zeigt es weiter.

**Zwei neue Felder**, beide nur auf dem Lieferschein:

| Feld | wo | Regel |
|---|---|---|
| `customs_tariff_number` „Warennummer (Zolltarif, z. B. PE 3923 21 00)“ | `Article`/`ArticleCreate`, Stammdaten → Produkte, Reiter „Details“ | freier Text seit 2026-10-21 (Kürzel wie „PE 3923 21 00“, „Kraft 4819 30 00“; vorher nur Ziffern und Leerzeichen bis 20 Zeichen): außen bereinigt, höchstens 40 Zeichen, keine Steuer- oder unsichtbaren Zeichen (Regel der Artikelnummer), leer → `None`, sonst 422 (`models/article.warennummer`, Validator nur an `ArticleCreate`). Steht auch auf AB (§5.5h), Gutschrift und Storno |
| `customer_article_number` „Kunden-Artikelnummer“ | Angebotsposition (`QuoteItem`, `SalesQuoteItemCreate`) | freier Text, höchstens 60 Zeichen, außen bereinigt, leer → `None` (`models/sales.kunden_artikelnummer`) |

- `PUT /articles/{id}` setzt das ganze Produkt: die Oberfläche schickt das
  geladene Produkt samt Feld mit (`useArticleDetail`, ohne die Artikel), wer
  die API direkt ruft, ebenfalls – sonst ist die Warennummer danach leer. Nur
  ein fehlendes `variants` heißt „Artikel unberührt“ (§5.10).
- Die Kunden-Artikelnummer läuft mit der Position durch:
  `build_quote_item` (`_QUOTE_ITEM_COPIED_FIELDS`), `convert-to-confirmation`
  und `resolve_confirmation_items` kopieren die Angebotsposition ganz,
  Duplizieren, Kopie für eine neue Bestellung und Sammelangebot ebenso. Die
  `PUT`s von Angebot und AB (freier `dict`-Rumpf) bereinigen sie über
  `helpers.kunden_artikelnummern_pruefen` (422 bei zu lang; seit 2026-10-20
  auch `PUT /invoices`, §5.6d). Eingabe im
  Neuanlage-Formular (`quote/form/QuotePositionForm`) und im
  Bearbeiten-Modus von `QuoteItemCard` – damit auch auf der AB-Detailseite,
  die dieselbe Karte nutzt; so lässt sie sich nach dem Anlegen der AB
  nachtragen. Auch bei Lagerware: sie gehört zum Kundenauftrag.
- **Nicht** auf AB-, Rechnungs- und Bestell-PDF (eigene Entscheidung): keine
  dieser Vorlagen liest das Feld. `tests/test_lieferschein_pdf.py` prüft AB und
  Rechnung; für das Rechnungs-PDF nach dem Muster (§5.6f) vom Betreiber am
  2026-10-22 bestätigt, `tests/test_rechnung_pdf.py` prüft es dort noch einmal.
  Seit 2026-10-20 läuft sie aber bis zur **Rechnungsposition** mit
  (beide Vorbelegungen und die automatische Rechnung), denn die Gutschrift
  druckt sie als „Ihre Art.-Nr.“ (§5.6d).

**Gemerkt je Kunde und Artikel** (seit 2026-11-11, mit dem Betreiber
abgestimmt). Vorher stand die Nummer nur an der einzelnen Position und war bei
jedem neuen Angebot desselben Kunden neu einzutippen; auf dem Hauptweg
(Einkaufsanfrage → Angebot) gab es beim Anlegen nicht einmal ein Feld. Jetzt
merkt sich das System die zuletzt gespeicherte Nummer je
`(customer_id, article_id, variant_id)` in `customer_article_numbers` – ohne
Pflegemaske, ohne eigenen Endpunkt. Regeln einmal in
`routes/helpers/kundenartikel.py`:

- **Ergänzt** (`ergaenze_kunden_artikelnummern`) wird nur beim **Entstehen**
  einer Angebotsposition, in Positionen ohne Nummer, ein Zugriff für alle:
  `POST /sales-quotes` (Direktanlage, Duplizieren, Lagerware,
  `copy-for-new-order`), `POST /sales-quotes/{id}/items`, Verkaufsanfrage →
  Angebot, Einkaufsanfrage → Angebot, Sammelangebot (mitgebrachte Nummern
  bleiben) und das Schatten-Angebot der Schnellanlage (`quick-create` mit
  `create_sales_quote`; dann tragen Angebot, AB und Bestellung die Nummer).
  Wo `_auto_link_articles` läuft, danach – erst dann steht die Variante.
  **Nicht beim `PUT`**: wer die Nummer dort leert, will sie an diesem Beleg
  nicht. **Einzige Ausnahme** (seit 2026-11-12,
  `nummern_nach_artikelwechsel`): wechselt eine Position im `PUT` des
  Angebots ihren Artikel, weil ihre Spezifikation geändert wurde (§5.1b),
  gehört eine unverändert mitgeschickte Nummer zum alten Artikel – sie wird
  durch die für den neuen gemerkte ersetzt, sonst geleert; eine im selben
  Speichern geänderte gilt. Danach wird gemerkt, also für den neuen Artikel.
- **Gemerkt** (`merke_kunden_artikelnummern`) wird auf denselben Wegen nach dem
  Ergänzen und bei `PUT /sales-quotes/{id}` und `PUT /order-confirmations/{id}`
  (dort wird sie oft nachgetragen; Kunde der AB, ohne `customer_id` der ihres
  Angebots). Der letzte Stand gewinnt, geschrieben wird nur bei einer anderen
  Nummer, eine leere löscht nichts. Nicht aus Rechnung, Gutschrift, Bestellung,
  Anfrage. Fehler werden protokolliert, das Speichern des Belegs scheitert nie.
- **Nur mit Variante** (Entscheidung des Betreibers): die Nummer gilt je
  Artikel mit eigener Artikelnummer. Nie gemerkt oder ergänzt werden
  Positionen ohne Variante (`variant_id` leer oder `None`), ohne echtes
  Produkt (`article_id` leer oder `"unknown"`) und Belege ohne Kunden.
  **Grund:** ohne Variante teilten sich alle Größen eines Produkts beim selben
  Kunden eine Nummer, ein Beutel in anderer Größe bekäme still die Nummer des
  ersten, und die stünde falsch auf Lieferschein und Gutschrift. Keine Nummer
  ist der harmlose Fall, eine falsche nicht. Unique-Index
  `customer_article_number_key` (`server.py`), eine gleichzeitige Erstanlage
  wird zum Update. `updated_by` ist die Nutzer-ID (§5.11).
- **Einkaufsanfrage → Angebot** verknüpft seit 2026-11-12 jede Position mit
  dem Artikel ihrer Spezifikation (`auto_link_articles`, §5.1b), **vor** dem
  Ergänzen. Auch eine Position aus einer direkten Einkaufsanfrage ohne
  gewählten Artikel bekommt so einen, die gemerkte Nummer wird ergänzt und
  eine dort nachgetragene gemerkt. Vorher blieb sie ohne Variante und damit
  ohne Nummer. Ohne Variante bleiben nur Positionen ohne Produkt.
- **Duplizieren mit Kundenwechsel** (`quote/form/kundenArtikelnummer.js`):
  `positionFromQuoteItem` merkt sich die übernommene Nummer, beim Wechsel auf
  einen anderen Kunden (`selectCustomer`, Schnellanlage eines Interessenten)
  leert `ohneVorlagenNummern` die noch unveränderten; geänderte und danach
  eingetippte bleiben. `handleSubmit` wendet dieselbe Regel noch einmal an.
  Sonst merkte der Server die Nummer des alten Kunden für den neuen.
- Im Formular steht unter dem Feld der Hinweis „Leer lassen: die zuletzt für
  diesen Kunden und Artikel verwendete Nummer wird eingesetzt.“
- Auskunft (`auskunft.KUNDE` über `customer_id`, `MITARBEITER` über
  `updated_by`, nur Kopf), geht mit dem Kunden (`loeschen.GANZ_WEG`), Reset
  leert sie. Ein gelöschtes Produkt lässt seine Einträge stehen (wie
  Lagerware-Stammsätze), sie treffen dann nichts mehr.
- Altbestand: `python -m scripts.migrate_kunden_artikelnummern` (Probelauf,
  `--apply`, idempotent) füllt den Speicher aus Angeboten und ABs vor, je
  Tripel die Nummer des jüngsten Belegs; Widersprüche werden gemeldet, ein
  bestehender Eintrag bleibt. Positionen mit Nummer, aber ohne Produkt oder
  Variante übernimmt es nicht und zählt sie am Ende.

Tests: `tests/test_kunden_artikelnummer_merken.py` (Helfer gegen Attrappe und
Wegwerf-Datenbank samt Wettlauf, ohne Variante weder Lesen noch Schreiben,
alle Wege über die API samt Einkaufsanfrage ohne gewählten Artikel, Auskunft und
Löschen, Sucher über die Wege), `tests/test_migrate_kunden_artikelnummern.py`,
`sales/quote/form/kundenArtikelnummer.test.jsx`,
`sales/quote/form/QuotePositionForm.test.jsx`.

Tests: `tests/test_lieferschein_pdf.py` (Aufbau und Reihenfolge, Escaping,
anonym, Fracht, Foliengewicht, Versandeinheiten, Zuordnung, Absender, beide
Felder, Weg durch die API mit PDF-Text über PyPDF2),
`tests/test_pdf_escaping.py::test_lieferschein`,
`article-detail/ArticleDetailsTab.test.jsx`,
`sales/quote/form/QuotePositionForm.test.jsx`,
`sales/quote/QuoteItemCard.test.jsx`.

### 5.16 Demodaten

Seit 2026-12-03 (gebaut ab 2026-11-10). Ein vorführbarer Bestand „einmal für das ganze Programm“:
Demo-Firma (nur wenn die Firmendaten fehlen), 12 Kunden (ein Interessent,
ein inaktiver), 6 Lieferanten (de/en/tr), 8 Produkte mit Templates, drei
Lagerwaren, zwei Handelsvertreter, vier Demo-Mitarbeiter und 32 Vorgänge
über die letzten rund drei Monate – Anfrage bis Mahnlauf, jede Belegart in
ihren wesentlichen Status, jede Stufe des Vorgangsstands (§5.14). Code in
`backend/services/demo_seed/`.

**Zwei Auslöser, eine Funktion** (`seed_demo(db, passwort=…, admin_id=…)`):

| Weg | Passwort der Demo-Zugänge |
|---|---|
| `python -m scripts.seed_demo` (Probelauf), `--apply` schreibt | `DEMO_PASSWORD` aus der Umgebung, Pflicht (Exit 2 ohne) |
| DB-Reset, Option „Vollständiger Demobestand“ (`seed_mode: "demo"`) | `DEMO_PASSWORD` des Backend-Dienstes, optional |

- **Nur in eine leere Datenbank.** `pruefen` zählt die Geschäftsdaten
  (`GESCHAEFTSDATEN`: Kunden außer dem Lager-Kunden, Lieferanten, Produkte,
  jeder Beleg, eine frühere Marke) und verlangt einen aktiven Admin; sonst
  `DemoAbbruch` mit den Gründen, **bevor** etwas geschrieben ist. Ein Server
  mit Bestand wird also vorher bewusst zurückgesetzt (der Reset-Weg tut beides
  in einem Aufruf).
- **Echte Endpunkte, in-process** (`motor.Motor`): ein `httpx`-Client mit
  `ASGITransport` gegen eine App aus `routes.api_router` (`baue_app`), mit dem
  Token des Zugangs, der den Schritt im Betrieb ausführt. Wächter, Modelle,
  Nummernkreise und Summen laufen mit. **Nie** aufgerufen werden `send-email`
  und die Make-Webhooks (`AUSSENWIRKUNG`, harte Sperre);
  `purchase-inquiries/{id}/convert-to-quote` läuft mit einer Attrappe der
  Transportkalkulation (`ENTSCHAERFT`).
- **Direkt geschrieben** wird nur, wofür es im Betrieb ein äußeres Ereignis
  gibt: die Rückdatierung (`Motor.datieren`, Feldlisten `KOPFDATEN`, eine
  Differenz je Beleg, Datentyp bleibt), der Versand (`markiere_versendet` +
  `protokolliere`, nur an `example.com`/`.example`), die Tokens, die
  `days_overdue` eines zurückliegenden Mahnlaufs und die Auszahlung einer
  Provision.
- **Marke** `demo_seed` (ein Dokument, ohne Personenbezug): `begonnen`, nach
  dem Lauf `fertig` mit den Mengen. Scheitert ein Schritt (`SeedFehler`),
  bleibt sie auf `begonnen` und die Datenbank halb gefüllt; aufgeräumt wird
  über den Reset. Der Reset leert die Sammlung mit.
- **Demo-Zugänge** (Verkauf, Einkauf, Lager, Buchhaltung, je mit passenden
  Rechten und Profil): mit Passwort aktiv, ohne (nur der Reset-Weg) mit
  zufälligem Passwort angelegt und am Ende **deaktiviert** – Angebot, Bestellung
  und Rechnung zeigen ihren Bearbeiter, deshalb fehlen sie nicht. Vorhandene
  Zugänge werden übernommen und behalten Passwort und Zustand. Freischalten
  unter Einstellungen → Mitarbeiter.
- **Der Reset** (`routes/settings.reset_database`): `seed_mode` `none` |
  `basic` | `demo`, ohne `seed_mode` gilt `seed_data` (wahr → basic), sonst
  422. Bei `demo` prüft er Passwort und Admin **vor** dem Leeren (409, nichts
  gelöscht), leert wie immer und ruft dann `seed_demo`. Antwort zusätzlich
  `demo: {mengen, schritte, zugaenge_aktiv}`; `DemoAbbruch` nach dem Leeren
  → 409, gescheiterter Schritt → 500 „teilweise gefüllt, Reset wiederholen“,
  im Log nur Domains. Nach einem Demobestand stehen gebuchte Rechnungen, jeder
  weitere Reset läuft über `RESET-INCLUDING-INVOICES` (§6). Oberfläche:
  `settings/DatabaseSettingsPage.js`, Dreierauswahl „Nach dem Zurücksetzen“
  (`reset-mode-none|basic|demo`, Vorauswahl basic). Der Lauf dauert rund 10 s;
  Caddy und nginx lassen 120 s, `apiClient` hat kein Timeout.
- **Wie die Oberfläche heute** (seit 2026-12-03, Abgleich mit main). Was der
  Browser baut und der Server nicht, baut die Demo nach – mit Spiegeltest
  über Node gegen die echte Datei:
  - **Preiszeilen der Einkaufsanfrage** (§5.4): `bausteine.preiszeilen_der_position`
    = `shared/preiszeilenErzeugen.preiszeilenDerPosition(position, [])`,
    Material × Druck × Menge mit voller Identität, Beschriftung über
    `bausteine.beschriftung` (wie `utils/propertyResolver`). Der Hauptweg
    (Kontor) hat 12 Zeilen; OPP 1-farbig kam ohne Preis und ist nicht
    angeboten.
  - **Freigabe** (`bausteine.freigabe_position` =
    `quote/freigabeAuswahl.freigabePosition`, Auswahllisten): `offered_spec`,
    `selected_*`, Template-Alternativen aufgelöst.
  - **„Bestellt“** trägt vorher den Klischee-EK ein, wo die Bestellung
    „Klischee EK prüfen“ zeigt (`klischee_ek_eintragen`, rund 80 % des
    Kundenbetrags, §5.4), und datiert jede AB zurück, die der Schritt anlegt
    (eine AB je Angebot, die Sammelbestellung bekommt zwei, §5.5e).
- **Einen Vorgang ergänzen:** in `verkauf`, `auftraege`, `lager` oder
  `buchhaltung` eine Funktion `vorgang(m, alle) -> dict`, die ihre Schritte
  mit `m.schritt(m.tag(-n), "Name", aufruf)` beim Zeitplan anmeldet (alle
  Schritte laufen nach Datum sortiert, so steigen Nummern und Daten
  gemeinsam), aus den Bausteinen in `bausteine` (je Endpunkt in der Rolle,
  die ihn im Betrieb ausführt), dazu eine Zeile in `UEBERSICHT` des Moduls.
  Neue Stammdaten in `stammdaten` nur mit Demo-Adressen.

Tests: `tests/test_demo_seed.py` (Rückdatierung, Sperre, Adressen, Rechte,
Preiszeilen und Freigabe gegen die JS-Dateien; gegen eine eigene
Wegwerf-Datenbank Skript-Abbrüche, ein voller Lauf mit Attrappen für Mail
und Netzwerk, Mengen, Status, Vorgangsstand, Listen, PDFs, Nummern, Daten).
**Die vollen Läufe nehmen den echten Zeitpunkt als Laufdatum** (`LAUF`), wie
Reset und Skript: die Endpunkte vergleichen mit der echten Uhr (geplante
Auslagerung „in der Zukunft“, Mahnlauf „fällig vor jetzt“). Mit dem festen
Datum des Baus (10.11.) scheiterte der Lauf ab dem Tag danach; das feste
`LAUFDATUM` gilt nur noch für die Tests ohne Datenbank.
**`run_date` des Mahnlaufs ist ein Kalendertag, kein Zeitpunkt** (deutscher
Tag um 00:00 UTC, §5.6c): in der Stunde nach Mitternacht deutscher Zeit liegt
der heutige Tag, als Zeitpunkt gelesen, nach „jetzt“, und der UTC-Tag von
`dunning_date` ist der Vortag. Die Prüfungen vergleichen deshalb den
deutschen Tag (`KALENDERTAGE`, `_nach_dem_lauf`, `_mahnlauf_passt`); bis
2026-12-10 waren zwei davon bei einem Start zwischen 23:15 und 0:30 UTC rot.
`test_mahnlaeufe_zu_jeder_uhrzeit_stimmig` stellt diese Stunde mit fester
Uhr nach, ohne Datenbank. Ein weiteres Feld dieser Art gehört in
`KALENDERTAGE`.
`tests/test_reset_demobestand.py` (`seed_mode`,
Prüfung vor dem Leeren, Demo über den Reset mit und ohne Passwort, starke
Bestätigung danach, 500 bei gescheitertem Schritt),
`settings/DatabaseSettingsPage.test.jsx`.

---

## 6. MongoDB-Collections

`users` · `customers` (inkl. Interessenten) · `suppliers` · `articles` ·
`stock_articles` (Lagerware-Stammsätze, §5.5c) ·
`number_counters` (laufende Belegnummern, §5.3) ·
`sample_articles` · `sample_movements` ·
`sales_inquiries` · `sales_quotes` · `order_confirmations` (eine je Angebot, Bestellungen in `purchase_order_ids`/`order_numbers`, §5.5e) ·
`purchase_inquiries` · `purchase_orders` · `production_plan` · `running_sheets` ·
`decorated_articles` · `customer_article_numbers` (gemerkte Kunden-Artikelnummern, §5.15) ·
`packing_items` · `registered_freight` · `delivery_notes` ·
`invoices` · `incoming_invoices` · `credit_notes` · `dunning_processes` ·
`dunning_runs` (Mahnlauf je Kunde, §5.6c) ·
`commissions` · `commission_partners` · `sent_emails` (Versandprotokoll, §5.9a) ·
`product_templates` ·
`product_template_versions` · `field_library` · `product_settings` ·
`company_settings` · `business_rules` · `note_templates` · `email_attachments` ·
`mail_signaturen` (drei Firmensignaturen der Belegmails, §5.9c; ohne
Personenbezug, überlebt den Reset) ·
`transport_providers` · `customer_history` ·
`demo_seed` (Marke des Demobestands, §5.16; der Reset leert sie mit) ·

Ordner: `sales_folders`, `quote_folders`, `confirmation_folders`, `purchase_folders`, `order_folders`

Ordner sind **user-privat**, sofern nicht `is_public: true`. Umbenennen und
Löschen darf der Ersteller oder ein Admin (sonst 403, AUDIT.md #30).

**Die Ordnerverwaltung gibt es einmal** (seit 2026-09-25):
- `helpers/folders.ordner_routen(router, Ordnerart(...))` hängt Anlegen,
  Auflisten, Ändern und Löschen je Art an den Fachrouter, fünfmal aufgerufen
  in `sales.py` und `purchase.py`.
- Die Modelle erben von `OrdnerBasis`/`OrdnerAnlegen`/`OrdnerAendern`
  (`models/common.py`). Die Klassennamen je Art bleiben als Schemas der
  API-Doku.
- Die zwei Eigenheiten sind Parameter:
  - `neueste_zuerst` (nur die Bestellordner),
  - `name_am_beleg=False` (Angebote führen kein `folder_name`).
- **Neue Ordnerart = ein weiterer Aufruf**, nie wieder vier Endpunkte von
  Hand. `tests/test_ordner_verwaltung.py` prüft Verhalten und Wächter für
  alle fünf und sucht nach handgeschriebenen Ordnerrouten.

**Regel, Ausblenden und Sammelzuordnung** (seit 2026-12-02):
- **Regel:** `regel_art` (`"status"` = Belegstatus, `"vorgang"` = Vorgangsstand,
  §5.14) und `regel_werte` sagen, welche Belege der Ordner von selbst zeigt.
  Ausgewertet wird **im Frontend beim Anzeigen**; von Hand gewählt
  (`folder_id`) geht vor. Der Server speichert nur und prüft in
  `folders.regel_normalisieren`: entdoppelt, höchstens 20 Werte, eine
  Vorgangsstufe muss in `vorgang.STUFEN` stehen, ein Status ein schlichter
  Schlüssel sein (sonst 422). Ohne Art oder ohne Werte gibt es keine Regel.
- **Buchhaltungsstufen** (`vorgang.NUR_BUCHHALTUNG`) setzt nur, wer
  `can_view_accounting` hat (sonst 403). Stehen sie schon am Ordner, darf
  sie jeder Verwalter unverändert mitschicken.
- **`ausblenden`** nimmt die Belege des Ordners aus der Hauptliste, ebenfalls
  nur im Frontend.
- Beim Ändern zählt für diese drei Felder „mitgeschickt“, auch `null`: so
  lässt sich eine Regel entfernen. Die alten Felder übernehmen weiter nur
  Werte ungleich `null`.
- **Sammelzuordnung** `PUT /<ordner>/zuordnung` mit
  `{beleg_ids: [1–500], folder_id | null}`, Antwort
  `{verschoben, nicht_gefunden}`. Sichtbarer Ordner oder 404 wie bei der
  Einzelzuordnung, `folder_name` nur wo die Art ihn führt. Die Route steht
  **vor** `PUT /<ordner>/{folder_id}`; `tests/test_ordner_regel.py`.

> **Wer eine Sammlung ergänzt, trägt sie an zwei Stellen ein.** Erstens in
> `routes/helpers/auskunft.py` (Personenbezug, siehe unten), zweitens in
> `routes/settings.py::reset_database` — entweder in `collections_to_clear`
> oder, wenn sie einen Reset überleben soll, in `BLEIBT_STEHEN` in
> `tests/test_reset_und_header.py`. Beide Listen hält je ein Sucher-Test
> gegen alle `db.<name>.` im Code. Ohne den zweiten blieb bis 2026-09-10
> `customer_files`, `stock_articles` und `sent_emails` nach einem Reset stehen
> und zeigte auf Datensätze, die es nicht mehr gab.

> **Der Reset schont gebuchte Belege** (AUDIT.md #18): liegen Rechnungen,
> Gutschriften oder Eingangsrechnungen in der Datenbank, die nicht mehr
> Entwurf oder bereits an DATEV übergeben sind, antwortet
> `POST /settings/reset-database` mit **409** und verlangt
> `{"confirm": "RESET-INCLUDING-INVOICES"}`. Geprüft wird **vor** dem ersten
> Löschen. Was danach entsteht, sagt `seed_mode` (`none`, `basic`, `demo` –
> der Demobestand, §5.16). Woran ein Beleg als gebucht gilt, steht je Sammlung in
> `_gebucht_filter` — bei der **Gutschrift** über `settlement_status`, nicht
> über `status`: der bleibt in der Praxis auf `draft` stehen (40 von 40 im
> echten Bestand).

> **Wer eine Sammlung ergänzt, trägt sie in `routes/helpers/auskunft.py` ein** —
> entweder in eine der vier Fundstellen-Tabellen (`KUNDE`, `LIEFERANT`,
> `PARTNER`, `MITARBEITER`) oder, wenn sie keinen Personenbezug hat, in
> `OHNE_PERSONENBEZUG` in `tests/test_auskunft.py`. Der Test dort geht alle
> `db.<name>.` im Code durch und schlägt sonst fehl. Ohne das wäre die
> DSGVO-Auskunft (§5.12) genau so lange vollständig, bis jemand die nächste
> Sammlung anlegt.

> **Und in `routes/helpers/artikel_verweise.FUNDSTELLEN`**, wenn sie
> `article_id`/`variant_id` trägt (am Dokument oder an Positionen) – sonst
> lässt sich ein Artikel löschen, auf den sie zeigt (§5.1a). Ohne
> Artikelbezug steht sie mit Grund in `OHNE_ARTIKELBEZUG` in
> `tests/test_artikel_loeschen.py`; der Sucher dort geht alle Sammlungen im
> Code durch (seit 2026-11-12).

Alle Dokumente nutzen ein eigenes `id`-Feld (UUID-String), **nicht** `_id`.

---

## 7. Bekannte Fallstricke

- **Kein `window.confirm` / `window.alert`** — die App lief in einer Sandbox-Iframe-Umgebung,
  wo native Dialoge blockieren. Stattdessen `hooks/useConfirm.jsx` verwenden.
- **Keine Blob-Downloads** — Chrome blockiert `blob:`-URLs im Iframe. Downloads laufen über
  `utils/downloadFile.js::downloadViaServerUrl(path)`: Fenster synchron aus der
  Klick-Geste öffnen, dann per `POST /auth/download-token` ein kurzlebiges,
  pfadgebundenes Token holen und das Fenster dorthin umleiten (§5.8). Das
  Anmelde-Token hängt seit 2026-09-09 **nicht** mehr an der URL (AUDIT.md #9).
- **Beleg-PDFs werden angezeigt, nicht heruntergeladen** (seit 2026-08-19):
  `utils/downloadFile.js::openPdfInNewTab(path)` öffnet die Server-URL in einem
  neuen Tab. **`window.open` dabei ohne `noopener`**: mit dem Feature gibt der
  Aufruf laut Spezifikation *immer* `null` zurück, auch bei Erfolg — als
  „Popup-Blocker" gelesen meldete das bei jedem geöffneten PDF einen Fehler.
  Die Trennung zum eigenen Fenster kappt `openTab` danach über `win.opener`. Serverseitig gehört dazu `Content-Disposition: inline` — mit
  `attachment` landete die Datei trotz neuem Tab im Download-Ordner und der Tab
  bliebe leer. Dafür gibt es `routes/helpers/responses.inline_pdf(inhalt, filename)`
  statt `FileResponse(filename=…)`, das immer `attachment` setzt.
  **Beleg-PDFs entstehen nur im Speicher** (`pdf_service.generate_pdf_bytes`,
  seit 2026-09-25, AUDIT.md #103). Vorher lagen sie unter
  `/tmp/<art>/<belegnummer>.pdf`: zwei gleichzeitige Abrufe desselben Belegs
  schrieben dieselbe Datei, und bei einem Verbindungsabbruch blieb das PDF
  liegen. `generate_pdf` gibt es nicht mehr; `tests/test_pdf_aufraeumen.py`
  sucht nach jeder Datei-Variante.
  Betroffen sind Angebot (Aufbau seit 2026-10-21 nach dem Muster, §5.5i),
  AB, Bestellung, Laufzettel, Rechnung, Gutschrift,
  Mahnung (der Brief des Mahnlaufs, §5.6c), Lieferschein und die Pickliste.
  Der Lieferschein baute sein HTML
  bis 2026-10-20 als einziger Beleg selbst in der Route und rief `weasyprint`
  direkt; seitdem wie die anderen über `pdf_service` und `inline_pdf`
  (§5.15). Die Pickliste ebenso seit 2026-10-21 (siehe „Pickliste-PDF“
  unten). Die Gutschrift hat seit demselben Tag den Aufbau der Rechnung,
  mit Minus nur in der Anzeige (§5.6d), die Storno-Rechnung ihren Kopf mit
  den gespeicherten negativen Beträgen in eigener Vorlage
  (`templates/storno_invoice.py`, §5.6e). Die Rechnung selbst folgt seit
  2026-10-22 demselben Kopf mit drei Kästen, Bezeichnung aus den Feldern,
  Skonto-Block und Fußzeile im Seitenrand (§5.6f). Die AB folgt seit 2026-10-21 demselben
  Kopf, in de/en/tr, und Abruf wie Mailanhang bauen über `sales.ab_pdf_html`
  (§5.5h). Der Laufzettel folgt seit demselben Tag der Word-Vorlage des
  Betreibers, A4 hoch, schwarz-weiß, ohne Logo und Fußzeile (§5.13,
  „Laufzettel-PDF“). **Echte Dateidownloads bleiben
  `attachment`**: DATEV-Stapel, Eingangsrechnungs-Dateien und Frachtdokumente
  — die will niemand im Browser ansehen. **Kundendateien** (Druckdaten,
  Positionsanhänge) gehen seit 2026-10-13 für PDF und Bilder `inline` hinaus
  (`customer_files.IM_BROWSER_ANZEIGBAR`), alles andere weiter `attachment`:
  Druckdaten werden angesehen, nicht abgelegt. Die Oberfläche öffnet sie über
  `utils/downloadAttachment.oeffneAnhang` im neuen Tab.
- **Pickliste-PDF** (`GET /packing-items/pdf/export`, Knopf „PDF“ in Logistik
  → Pickliste, seit 2026-10-21 mit dem Betreiber abgestimmt). Vorlage
  `services/templates/packing_list.py` (vorher die Vorlage einer alten
  „Packing List“, die niemand mehr aufrief; die Route baute ihr HTML selbst
  und rief `weasyprint` direkt), gebaut von
  `PDFService.generate_picklist_html(items, kontext)`; den Kontext lädt
  `routes/logistics._pickliste_kontext`. Über `generate_pdf_bytes` und
  `inline_pdf`. Auswahl unverändert: **alle** Positionen in `offen`,
  `in_verpackung` und `fertig` (`alle_dokumente`, AUDIT.md #41), in der
  Reihenfolge der Datenbank.
  - **Aufbau:** A4 quer (neun Spalten mit Beschreibungszeilen passen hochkant
    nur gedrängt). Kopf „Pickliste – TT.MM.JJJJ“ (deutsche Zeit,
    `utils/liefertermine.deutsche_zeit`) links und Logo rechts und der
    Tabellenkopf auf jeder Seite. **Keine Fußzeile** (Entscheidung des
    Betreibers): die Pickliste ist ein internes Arbeitsblatt.
  - **Spalten:** Nr. (laufende Nummer der gedruckten Zeile, keine Kennung –
    bei 100 Positionen soll die 18. auf Anhieb zu finden sein) · Kd-Nr. /
    Kunde (zwei Zeilen) · Bestellung · Artikel
    (Artikelnummer, Produktname, darunter je eine Zeile **Maße**, **Material
    mit Stärke**, **Druck mit Farben und Motiv**) · KW (Kundenwunsch, sonst
    AB) · Boxen (je Box-Zeile „10 × 1.000“, darunter „11 Boxen“) · Menge
    (`quantity_production`) · Verpackt (`quantity_packed`) · Packart ·
    Status (Wort und Farbe wie im alten PDF). Mengen mit Tausenderpunkt,
    leere Werte bleiben leer. Am Ende eine Summenzeile: **Boxen gesamt** und
    **Gesamtmenge** (Σ `quantity_production`, „… Stück“).
  - **Beschreibung aus der Bestellposition:** über `purchase_order_id` +
    `position_number` (`helpers.lade_bestellpositionen` mit `felder`, ein
    Zugriff für alle). `PDFService._pickliste_specs` gibt
    `_build_item_specs` nur die Felder dieser drei Zeilen (`PICKLISTE_SPEC_FELDER`)
    – dieselbe Schreibweise wie AB und Lieferschein, ohne Optik, Verbund,
    weitere Maße, Template-Werte, Gewicht und Schmückungen. Lagerware ohne
    Bestellposition: die Maße der Picklisten-Position.
  - **Boxen abgeleitet, nichts kopiert:** `logistics_service.boxen_der_positionen(db, items)`
    liest die `deliveries[].boxes` der Bestellposition (§5.5, „Boxen je
    Lieferung“), alle Lieferungen zusammen (`utils/boxen.boxen_der_lieferungen`;
    gleiche Stückzahl je Box wird zusammengezählt, 5 × 1.000 + 5 × 1.000 =
    10 × 1.000). Zwei Zugriffe für alle Positionen.
  - **Geteilte Positionen:** die Boxen stehen nur an der **ursprünglichen**
    Picklisten-Position. Eine abgespaltene (`split_off_quantity`,
    Teilbestellung oder Lager) erbt `purchase_order_id` und
    `position_number` und trägt kein eigenes Kennzeichen; ursprünglich ist
    deshalb die **älteste** Position je Bestellposition (`created_at`,
    sortiert über `fifo_order` – Text- und Date-Werte gemischt). Gesucht
    wird über alle Positionen der Bestellung, nicht nur die gedruckten bzw.
    angezeigten: ist das Original ausgeblendet (keine offene Menge),
    versendet oder gelöscht, bekommt eine Kopie die Boxen **nicht** (bzw.
    nach dem Löschen die nächstälteste) – sonst zählte die Summe doppelt.
    Lagerware ohne `purchase_order_id` (Lager-Pick, Zugangsbuchung) bleibt leer.
  - **Dieselbe Funktion für die Oberfläche:** `GET /packing-items` trägt je
    Position additiv `boxes` und `box_count`; `logistics/PacklistTab` zeigt
    sie unter der Zeile („10 × 1.000, 1 × 300 · 11 Boxen“,
    `packlist-boxes-{id}`).
  - **Laufzettel je Position:** `GET /packing-items` trägt dazu
    `has_running_sheet`; der Knopf „Laufzettel“ öffnet
    `/packing-items/{id}/running-sheet/pdf` im Logistik-Router oder steht
    ausgegraut da (§5.13, seit 2026-11-11).
  - Tests: `tests/test_pickliste_boxen.py` (Prüfung, Zuordnung gegen eine
    Attrappe, Vorlage, Sucher, API bis zum PDF-Text über PyPDF2),
    `tests/test_pdf_escaping.py::test_packliste`, `logistics/PacklistTab.test.jsx`.
- **`dangerouslySetInnerHTML` immer mit `DOMPurify.sanitize(...)`.** Für
  Mail-HTML inline im App-DOM gilt die strengere
  `utils/mailPreview.sanitizeMailPreview` (seit 2026-09-25, AUDIT.md #72):
  ohne `<style>`, Formulare, SVG und ohne Positionierung im `style` — sonst
  kann ein Element den Dialog überlagern. In einem `<iframe sandbox>`
  (`shared/EmailPreviewPanel`) genügt die Standardeinstellung.
- **Keine Index-as-Key** in React-Listen — es wurde bereits systematisch bereinigt
  (composite Keys / `crypto.randomUUID()`-`_uid`).
- **`<main>` ist positioniert** (seit 2026-12-01). Radix legt zu Checkbox,
  Switch und Select ein unsichtbares Hilfsfeld mit `position: absolute` an.
  Ohne positionierten Vorfahren hängt es an der ganzen Seite, verlängert sie,
  und es stehen zwei Scrollbalken da (Seite und `<main>`); bei einem langen
  Produkt-Template scrollten Menü und Kopfzeile mit. Deshalb trägt `<main>` im
  Seitenrahmen (`components/AppLayout.jsx`, bis 2026-12-02 in `App.js`) und der
  Wurzel-Container von `DynamicFormRenderer` `relative`. **Wer
  einen eigenen Scroll-Kasten mit solchen Feldern baut (Dialog), macht ihn
  `relative`.** Keine globale Regel auf `.overflow-y-auto`: die verschöbe die
  `absolute` positionierten Auswahllisten. `components/AppLayout.test.jsx`,
  `shared/DynamicFormRenderer.test.jsx`.
- **Schmale Bildschirme** (seit 2026-12-02). Unter 768 px (Tailwinds `md`)
  ist die Seitenleiste ein Overlay: beim Start geschlossen, geöffnet über den
  Menüknopf links im Kopf (`menue-knopf`), geschlossen über X
  (`sidebar-schliessen`), Escape, einen Klick daneben, einen Link oder jeden
  Seitenwechsel. Der Kopf stellt dort das Suchfeld über die ganze Breite in
  eine zweite Zeile, `<main>` hat `p-4` statt `p-6`. Ab 768 px bleibt alles
  wie vorher, samt Einklappen. Vorher blieb die Leiste auf einem Handy offen
  und belegte 256 von 390 px.
  - **Eine Stelle entscheidet:** `hooks/useIstDesktop` (`matchMedia('(min-width:
    768px)')`, ohne `matchMedia` Desktop). Der Seitenrahmen
    (`components/AppLayout.jsx`) hält den Zustand und gibt `mobil` an
    `Sidebar` und `Header` weiter.
  - **Bewusst über JavaScript, nicht `hidden md:flex`:** App.css steht hinter
    Tailwind (siehe unten) und überschreibt `.hidden`, `.flex`, `.p-4` …; eine
    Variante wie `md:flex` verlöre gegen `.hidden`. Wer im Rahmen trotzdem
    eine Breakpoint-Klasse setzt, nimmt als Grundwert keine Klasse aus App.css.
  - Ein auf dem Desktop eingeklapptes Menü zeigt im Overlay trotzdem die Namen.
    Nach X, Escape oder Klick daneben geht der Fokus zurück an den Menüknopf.
  - **Die Seiten** (seit 2026-12-03): `<main>` schneidet seitlich ab
    (`overflow-x-hidden`), deshalb folgen alle Übersichten und Detailseiten
    einem Muster. Die Bausteine stehen einmal in `index.css`
    (`@layer components`):
    - `seitenkopf` – Kopfzeile aus Titel und Knöpfen. Schmal bricht sie um,
      jeder Teil darf schrumpfen, lange Wörter im Titel brechen; der
      Titelblock einer Detailseite (neben „Zurück“) trägt `min-w-0`.
    - `knopfleiste` – Knopfgruppe oder Filterzeile, schmal umbrechend. Die
      Ausrichtung steht am Element (`knopfleiste items-center`). Ein Suchfeld
      mit `flex-1` bekommt `max-md:min-w-[14rem]`, sonst schrumpft es auf
      das Symbol.
    - `reiterleiste` – Reiter wischbar (`overflow-x-auto`, Reiter
      `shrink-0 whitespace-nowrap`), auch ab 768 px.
    - **Jede Tabelle** in einem eigenen `overflow-x-auto`-Kasten (am
      `card-body p-0` oder statt `overflow-hidden` am gerahmten Kasten).
      Listen aus festen Spaltenrastern (Pickliste, Kommissionierung,
      Warenausgang, Lagerbestand) wischen schmal als Ganzes:
      `max-md:overflow-x-auto` mit `max-md:min-w-[60rem]`, ohne Zeilen keine
      Mindestbreite (sonst stünde der Leerhinweis außerhalb des Bildes).
    - Feste Raster der Detailseiten schmal einspaltig (Bestellung:
      `grid-cols-1 md:grid-cols-3`).
  - **Ab 768 px ändert sich nichts.** Umbruch, Schrumpfen und Mindestbreiten
    hängen an `max-md:`, derselben Grenze wie die Overlay-Seitenleiste.
    Belegt mit einem Pixelvergleich von 40 Seiten bei 1440×900 gegen den
    Stand davor. Ohne die Grenze rutschten im Angebot- und AB-Detail die
    Knöpfe in eine zweite Zeile (langer Kundenname), und der Scroll-Kasten
    des Lagerbestands schnitt die Zeilenschatten ab. Zwischen 768 und etwa
    1280 px (Tablet, schmales Fenster mit Seitenleiste) kann ein voller Kopf
    deshalb weiter gequetscht werden wie vorher; Tabellen und Reiter wischen
    dort schon.
  - **Die Dialoge** (seit 2026-12-03, 22 Zustände bei 390 px gemessen):
    dasselbe Muster. Tabellen im eigenen `overflow-x-auto`-Kasten, schmal
    mit Mindestbreite (`max-md:min-w-[36rem]` … `[44rem]`), damit die
    Spalten so breit stehen wie am Desktop – Gutschrift, Schlussrechnung,
    Mahnlauf, Transportrechner, Laufzettel. Mehrspaltige Raster schmal
    ein- oder zweispaltig (Laufzettel `grid-cols-3 max-md:grid-cols-1`,
    Rechnungsformular `grid-cols-5 max-md:grid-cols-2`), Kopfzeilen
    `max-md:flex-wrap`. **Ein Dialog als Flex-Kind des Overlays** wird von
    breitem Inhalt über seinen Rand gedrückt (`min-width: auto`): dann
    `max-md:min-w-0` am Dialog (Mahnlauf). Bündige Dialoge ohne Seitenrand
    (Schlussrechnung, Zahlung, Fracht, Lager-Pick) sind gewollt so
    geblieben.
  - **Overlays erben keinen Abstand** (seit 2026-12-03, auf jeder Breite).
    Ein eigener Dialog (`fixed inset-0` oder `.modal-overlay`) steht meist
    direkt in einer Seite mit `space-y-6`; Tailwinds
    `.space-y-6 > :not([hidden]) ~ :not([hidden])` (Spezifität 0,3,0) gab ihm
    `margin-top`: das Overlay begann 24 px (unter `space-y-4` 16 px) unter
    der Oberkante, der Kopf blieb hell, das Fenster saß 12 px zu tief – 38
    von 40 gemessenen Dialogzuständen. Eine Regel in `index.css` setzt
    Overlays direkt unter `space-y-*`/`space-x-*` auf `margin: 0`, mit
    Spezifität (0,4,0) – eins über den space-Regeln. Gleich hoch reichte
    nicht: die **Varianten** (`sm:space-x-4` …) setzt Tailwind ans Ende des
    Stylesheets, hinter jede Regel in `index.css`. Ein `margin: 0` an
    `.fixed.inset-0` (0,2,0) allein verliert. **Neue Overlays** als
    `fixed inset-0` oder `.modal-overlay`, nicht
    `fixed top-0 left-0 w-full h-full`; `test_overlay_ohne_abstand.py`
    hält Regel und Muster fest.
  - **Neue Seiten und Dialoge:** Kopf mit `seitenkopf`, Tabellen im Kasten.
    `backend/tests/test_schmale_seiten.py` meldet eine `<h1>` unter einem
    eigenen `justify-between` und jede Tabelle ohne Kasten, auch in
    Dialogen; `DIALOGE_SCHMAL` hält die tragenden Klassen der gerichteten
    Dialoge fest.
  - Tests: `components/AppLayout.test.jsx`, `hooks/useIstDesktop.test.js`,
    `backend/tests/test_schmale_seiten.py`,
    `backend/tests/test_overlay_ohne_abstand.py`.
- **Frontend/Backend-Spiegelungen**: Fingerprint, Conditional-Field-Auswertung,
  Gewichtsformel, Preis-Kalk-Listen, der Klischee-Faktor
  (`utils/pricing.py` ↔ `frontend/src/utils/clicheCosts.js`), der Steuersatz
  (`utils/tax.resolve_tax_case` ↔ `frontend/src/utils/taxRate.js`) und die
  DATEV-Kontenvorbelegung (`routes/helpers/datev.py` ↔ `settings/BusinessRulesPage.js`)
  und die Transportkombinationen (`utils/transport_kombinationen.py` ↔
  `sales/quote/transportKombinationen.js`, hier ist das **JS die Vorlage**;
  bis 2026-11-26 unter `services/` – die Frei-Haus-Regel in `utils/pricing`
  braucht das Modul, und ein Import aus `services/` zöge WeasyPrint nach)
  und der Liefertermin der Bestellung (`utils/liefertermine.liefertermin` ↔
  `frontend/src/utils/liefertermine.js`, §5.5f)
  und das Mitarbeiter-Kürzel (`utils/format.vertreter_kuerzel` ↔
  `frontend/src/utils/vertreterKuerzel.js`, §5.1a, §5.13; hier ist das **JS
  die Vorlage**, `tests/test_vertreter_kuerzel_gespiegelt.py` über Node)
  und die Frei-Haus-Regel nach dem Warenwert des Auftrags
  (`utils/pricing.auftrag_warenwert`/`auftrag_frei_haus`, `rechnerbetrag`,
  `stueckzahl`, `angebotsmengen` ↔ `sales/quote/transportKombinationen.js`
  `auftragWarenwert`/`auftragFreiHaus` …, §5.6b; hier ist **Python die
  Vorlage**, `tests/test_fracht_nach_summe.py` über Node)
  und die Regeln der Preiszeilen – Schlüssel, `zeile_passt`, Kombinationen,
  angebotene Spezifikation, Wahl samt Stufe, Angebotsbasis, Hauptzeile je
  Menge (`utils/preiszeilen.py` ↔ `frontend/src/utils/preiszeilen.js`, §5.4;
  **Python die Vorlage**, `tests/test_preiszeilen_gespiegelt.py` über Node),
  die Angebotstabelle (`utils/angebotstabelle.py` ↔
  `pdfStaffeln.angebotsTabelle`) und die Sperren ohne VK/ohne Menge
  (`utils/pricing` ↔ `sales/quote/verkaufspreis.js`)
  existieren doppelt. Änderungen immer beidseitig.
- **Zahlen an die Make-Webhooks gehen als Text mit Komma** (seit
  2026-09-28): „12,5“ statt 12.5. Preiskalkulation über
  `calcUtils.kommaText` (jede Zahl im Payload bis auf `position_number`,
  leer „0“; auch im Varianten-Zweig von `AllCalcModal`), Transport im
  Dialog über `formatComma` und in der automatischen Kalkulation im Backend
  über `utils/format.komma_text` (zwei Nachkommastellen). Vorher gingen nur
  `druckkosten`, `extra_beutel_wert` und das Gewicht aus dem Dialog so raus.
  Eingabe und Speicherung sind unberührt. `tests/test_webhook_komma.py`.
- **Die automatische Transportkalkulation schickt, was der Dialog schickt**
  (seit 2026-10-07). Nach „Einkaufsanfrage → Angebot“ ruft
  `purchase._auto_calculate_transport` den Webhook mit denselben
  Kombinationen, Labels und Feldern (`gewicht_kg`, `warenwert_eur`) wie
  `useTransportCalculator`; die Regel steht in
  `sales/quote/transportKombinationen.js`, gespiegelt in
  `utils/transport_kombinationen.py`. Vorher war das Gewicht 1.000-fach
  zu klein (`weight_per_1000` als Gramm gelesen), jede Position kam nur mit
  einer Menge, und der Dialog fand die Ergebnisse über `titel == label` nie
  wieder. Auch Kombinationen ab der Frei-Haus-Grenze gehen an Make (seit
  2026-10-12, wie im Dialog); frei Haus markiert erst die Anzeige über den
  Warenwert. Das Kundenkennzeichen `frei_haus` spielt hier keine Rolle.
  Je Menge zählt die Zeile der Hauptauswahl (`hauptzeileJeMenge`, seit
  2026-11-27, §5.6b); nicht angebotene Zeilen zählen nicht.
  `tests/test_transport_kombinationen.py` (beide
  Seiten über Node), `tests/test_transport_automatik.py` (Make als Attrappe).
- **Maße, Stärken und Gewichte im Beleg über `utils/format.masszahl`**
  (seit 2026-09-28): „89“ statt „89.0“, „12,5“ statt „12.5“. Das Modell führt
  Maße als Kommazahl; roh eingesetzt stand „89.0 x 67.0 mm / HDPE 78.0 µ“ auf
  Rechnung, Angebot, AB und Bestellung. Die Mails behalten
  `email_service._fmt_dim` (auch EN/TR, dort wäre das Komma falsch).
  `tests/test_masszahlen.py`.
- **Alle Maße einer Position stehen in einer Zeile, „mm“ einmal am Ende**
  (seit 2026-12-09, Rückmeldung des Kunden): „160 x 250 + 50 mm“,
  „200 x 300 + 35 + 42 mm“. **Eine Regel für die Einkaufsanfrage-Mail und
  alle Beleg-PDFs**: `utils/format.masszeile` und `masslegende`, die Liste
  der weiteren Maße samt Wörtern in `utils/format.WEITERE_MASSE`
  (Reihenfolge des Formulars). Was die Zahlen bedeuten, steht klein darunter:
  „Breite x Länge + Falten + Klappe“, in der Belegsprache.
  - **Genau ein** weiteres Maß neben Breite und Länge: keine Legende. Nur
    das Angebot zeigt sie auch dann (`immer=True`) – unter dem Format stand
    dort schon immer „Breite x Länge“.
  - Ohne Länge (Rollenware) „400 + 30 mm“ mit „Breite + Bodenfalte“, schon ab
    einem weiteren Maß; ohne weiteres Maß wie bisher „Breite 400 mm“. Nur
    weitere Maße: „30 + 40 mm“ mit Legende.
  - Gruppe „Weitere Maße“ der Mail: die Legende einmal über der Liste, wenn
    sie für alle Größen gilt, sonst unter jeder Größe.
  - Aufrufer: `email_service._format_dimensions_full` (Zahlen über
    `_fmt_dim`), `pdf_service._masse_specs` (in `_build_item_specs`, also
    AB, Bestellung, Rechnung, Storno, Gutschrift, Lieferschein, Pickliste),
    `_angebot_format`, die Laufzettel-Zeile und der Beschreibungstext der
    Rechnungsposition (`invoices.build_article_description`, Legende in
    Klammern).
  - **Vorher drei Schreibweisen:** im PDF „160 x 250 mm“ und darunter
    „Klappe: 50 mm“; in der Mail seit 2026-12-04 „160 x 250 mm + 50 mm“
    (jedes Maß mit eigenem „mm“), davor Kürzel („+ K 50“), nirgends erklärt
    und je Sprache anders. **Keine Kürzel, kein zweites „mm“, keine eigene
    Zeile je Maß wieder einführen.** `tests/test_mail_masszeile.py`.
- **Briefaufbau nach DIN 5008 (Form B)** für alle Belege, die verschickt
  werden (seit 2026-12-09, Rückmeldung des Kunden: gefaltet stand die
  Anschrift nicht im Fenster des Umschlags). `services/templates/brief.py`
  legt die Geometrie einmal fest, die acht Vorlagen (Angebot, AB, Bestellung,
  Rechnung, Storno, Gutschrift, Mahnung, Lieferschein) binden `brief_css(…)`
  und `FALZMARKEN_HTML` ein:
  - Fenster des Umschlags DIN lang: 20–110 mm von links, 45–90 mm von oben.
    Absenderzeile ab 46 mm, darunter die Anschrift (Klasse `fenster`), beide
    ab 25 mm von links und höchstens 80 mm breit. Bis 90 mm bleibt der Platz
    frei.
  - **Linker Seitenrand 25 mm** auf allen acht (vorher 15, 20 oder 22 mm).
  - Falzmarken bei 105 und 210 mm am linken Papierrand, nur auf Seite 1.
    Keine Lochmarke.
  - Jede Vorlage nennt nur, was über der Absenderzeile schon steht:
    `rand_oben` und, wenn das Logo als Block im Fluss steht (Mahnung,
    Lieferschein), dessen Höhe als `davor`.
  - Die erste Seite hat dadurch rund 25 mm weniger Platz; ein Beleg, der
    vorher gerade auf eine Seite passte, bricht um.
  - Laufzettel und Pickliste sind interne Blätter und folgen dem nicht.
  - **Wer eine Briefvorlage ergänzt, bindet `brief.py` ein.**
    `tests/test_briefaufbau.py` prüft die Vorlagen per Sucher und misst im
    gesetzten Dokument nach (Lage von Absenderzeile, Anschrift und Marken).
- **Kopfblock ohne Fax, Bestellung ohne Bearbeiter** (seit 2026-12-09,
  `templates/kopfblock.py`). Das Fax steht in keinem Kopfblock mehr (in der
  Fußzeile nur, solange es in den Firmendaten eingetragen ist). Die
  **Bestellung** nennt keinen Bearbeiter, sondern Zentrale und allgemeine
  Adresse aus den Firmendaten (`kopfwerte(None, firma)`,
  `anschriften(…, mit_bearbeiter=False)`): der Anleger war für den
  Lieferanten oft der falsche Name. Angebot und Rechnung zeigen den
  Bearbeiter weiter.
- **Breite und Länge über `utils/format.masse_text` ↔ `shared/masse.js`**
  (seit 2026-11-26): „400 x 300 mm“, ohne Länge (Meterware) „Breite 400 mm“,
  ohne Breite „Länge 300 mm“ — **kein Strich als Ersatz** („400 x - mm“).
  Mails geben `_fmt_dim` als `zahl` mit, EN/TR heißen die Wörter Width/Length
  bzw. En/Boy. `tests/test_masse_text.py` vergleicht beide Seiten über Node
  und sucht unter `services/` und `routes/` nach `'-'} x {`.
- **Die Artikelnummer steht unter dem Produktnamen, nicht in einer Spalte**
  (seit 2026-10-22, Entscheidung des Betreibers). Rechnung, Gutschrift,
  Storno, Lieferschein, AB, Bestellung und Angebot haben keine Spalte
  „Art.-Nr.“ mehr; die Artikelbezeichnung hat ihre Breite. Jede Bezeichnung
  beginnt gleich: der Produktname fett, die Nummer als eigene Zeile direkt
  darunter, fett, 85 % der Schrift (`0.85em`), dunkelgrau, mit Vorsatz
  „Art.-Nr.“ / „Item No.“ / „Ürün No“; die Spezifikation darunter normal.
  Ohne Nummer (Altbestand, Freitextposition) und an Klischee- und
  Frachtzeilen keine Nummernzeile. Das Angebot trug die Nummer vorher in der
  Kopfzeile („{Name} · Artikel {Nummer}“), AB und Lieferschein in der
  Frachtzeile „FKD“ – beides ist weg. Vorher war der Name nur im Angebot fett.
  - **Eine Stelle:** `services/templates/artikelnummer.py` – Vorsatz je Sprache
    (`VORSATZ`), Escaping der Nummer und das CSS beider Zeilen
    (`ARTIKELNUMMER_CSS` mit `.produktname` und `.artikelnummer`, das jede der
    sieben Vorlagen in ihren Stil setzt). `PDFService` baut den Anfang der
    Bezeichnung auf allen sieben über `name_mit_nummer(name, nummer, sprache)`
    (Name schon escaped, Nummer roh); `_gutschrift_zeile` hat fünf Zellen.
    Kein Vorsatz und keine Spalte in einer Vorlage.
  - Die Nummer kommt aus derselben Quelle wie vorher die Spalte
    (`variant_number`, `article_number`, die Zuordnung des Lieferscheins).
  - Pickliste und Laufzettel bleiben, wie sie sind.
  - `tests/test_artikelnummer_unter_name.py` (Baustein und Sucher), dazu je
    Beleg die eigene Suite (Kopf ohne Spalte, Zeile unter dem Namen, ohne
    Nummer keine Zeile, Escaping, Sprachen, PDF-Text über PyPDF2).
- **Beträge im Beleg über `utils/format.betrag(wert, sprache)`** (seit
  2026-09-28): Deutsch und Türkisch „1.234,50 €“, Englisch „1,234.50 €“ – die
  PDFs zum Mailversand entstehen in der Mailsprache, das Bestell-PDF immer in
  der Sprache des Lieferanten (§5.5g). Vorher schrieben Angebot
  (samt Varianten-VK), AB, Bestellung, Gutschrift und Laufzettel
  `{wert:.2f} €` („1234.50 €“) und die Mahnung „1,234.50 EUR“; nur die
  Rechnung war deutsch (`money_de`). Klischee- und Frachtzeile nehmen dafür
  `sprache`. Das Angebot (§5.5i) schreibt Preise, Klischee und Versandkosten
  über `pdf_service._geld` (`betrag` ohne Umbruch). Die Gutschrift schreibt seit 2026-10-20 wie die Rechnung
  „1.234,50 EUR“ (`money_de`, mit Minus über `credit_note.minus_betrag`, §5.6d). `tests/test_belegbetraege.py` sucht nach jedem neuen
  `:.2f}` vor €, dem Escape `\u20ac` oder „EUR“ in den Belegvorlagen.
- **Versandkosten des Angebots und Frachtzeile der AB sind übersetzt**
  (seit 2026-09-28). Das Angebot (§5.5i) führt seit 2026-10-21 statt
  Frachtzeile und Transporttabelle Versandkosten je Stückzahl, Wörter in
  `templates/sales_quote.LANG`. Die AB gibt es seit 2026-10-21 ebenfalls in
  de/en/tr (§5.5h); ihre Frachtzeile nennt die Fracht wie der Lieferschein,
  übersetzt über `frachtbezeichnung(…, sprache)` (Texte in
  `pdf_service.FRACHT_TEXTE`). Beide PDFs nehmen beim Knopf seit 2026-10-21
  die Kundensprache, überschreibbar per `?language=`
  (`ab_pdf.belegsprache`), der Mailanhang die Sprache der Mail.
  `tests/test_fracht_uebersetzt.py`, `tests/test_ab_pdf.py`,
  `tests/test_angebot_pdf.py`.
- **Die AB zeigt „Preis/1.000“ wie Angebot und Rechnung** (seit 2026-09-28),
  über `utils/pricing.approved_price_per_1000` — dieselbe Quelle wie die
  Rechnung (§5.6b). Vorher der Stückpreis auf Cent gerundet: 98,76 € je
  1.000 standen als „0,10 €“ da, und Menge × Preis ging nicht auf.
  `tests/test_ab_preis_je_1000.py`.
- **Beträge nie neu ausrechnen**: Rechnungssummen kommen aus
  `utils/tax.document_totals` (inkl. Klischee, mit Steuerfall) — im Backend über
  `routes/helpers/betraege.invoice_totals`/`invoice_gross`, die den Kunden
  nachladen. Angebot und AB rechnen über
  `utils/pricing.recalculate_totals(..., customer=…)`; **ohne** `customer` gilt
  dort der Regelsatz von 19 %, was nur für Belege ohne Kundenbezug richtig ist.
  Die Bestellung rechnet nicht darüber (dort zählt der EK): ihr PDF nimmt
  `utils/pricing.bestellsummen`, 0 % bei steuerfreiem **Lieferanten** (§5.5g).
  Die Rechnungsliste im Frontend
  zeigt `gross_total` vom Server; die Formel in `InvoiceFormModal` dient nur
  noch dem Eingabeformular und kennt weder Klischee noch Steuerbefreiung.
  `Invoice.gross_total` (Pydantic-Property) ist **keine** gültige Betragsquelle:
  eine Property kann den Kunden nicht laden und damit den Steuerfall nicht
  kennen (AUDIT.md #17).
- **IDs aus einem `dict`-Rumpf gehen nie roh in eine Query** (AUDIT.md #26,
  #75). MongoDB nimmt dort auch einen Operator: `{"$ne": null}` trifft den
  erstbesten Beleg, in einem `update_many` **alle**. Dafür gibt es in
  `routes/helpers/ids.py` `as_id` (Pflicht), `optional_id` (darf fehlen) und
  `as_ids` (Liste für ein `$in`). `tests/test_id_aus_dem_rumpf.py` verfolgt
  jeden Rumpfwert durch Zuweisungen und Schleifen bis in den Filter; ein
  Selbsttest hält fest, dass er die Umwege sieht. Umschalter aus dem Rumpf
  (`is_urgent` …) gehen durch `bool()`.
- **Index auf `id`** (seit 2026-11-24). Gelesen wird fast überall über das
  Feld `id`, einen Index darauf gab es in keiner Sammlung. Beim Start legt
  `routes/helpers/indizes.id_indizes_anlegen` je Sammlung aus
  `ID_INDEX_SAMMLUNGEN` (Stammdaten, Belege, Logistik) einen **nicht
  eindeutigen** Index `<sammlung>_id` an — ein eindeutiger scheiterte an
  Dubletten im Altbestand. Ein Fehler ist nur eine Warnung im Log.
  **Wer eine Sammlung über `id` liest, trägt sie dort ein** oder begründet
  sie in `OHNE_ID_INDEX` (`tests/test_id_index.py`, Sucher über alle
  `db.<sammlung>.…({"id": …})`).
- **Was in einen Satz mit `response_model` geschrieben wird, läuft durch ein
  Modell.** `POST /customers/{id}/delivery-addresses` nahm bis 2026-09-25 ein
  freies `dict` (AUDIT.md #127). Ein `null` in der Straße landete im
  Kundensatz, und die Detailseite des Kunden blieb danach dauerhaft bei 500.
  Heute prüft `DeliveryAddressCreate` die Eingabe, gespeichert wird über
  `Address`.
- **Zahlen im Rumpf** (seit 2026-09-24, AUDIT.md #77): `NaN`/`Infinity` lehnt
  `utils/strenges_json.StrengesJson` (ASGI-Middleware, vor CORS eingehängt)
  für **jeden** JSON-Rumpf mit 422 ab — RFC 8259 kennt sie nicht, Pythons
  Parser schon. Negative Beträge und Mengen verbieten die **Eingabemodelle**
  (`Betrag`, `Steuersatz` in `models/invoice.py`) und für `dict`-Endpunkte
  `helpers.assert_keine_negativen_betraege` (Schlüssel in `zahlen.NICHT_NEGATIV`,
  Prozentsätze 0–100). **Nicht** an den Lesemodellen: ein Altbeleg mit
  negativem Wert risse sonst die Übersicht mit, und Storno-Positionen sind
  negativ (`PUT /invoices` nimmt Storno-Belege aus). Wer einen neuen
  Schreib-Endpunkt mit Beträgen baut, ruft den Helfer.
- **Länge und Tiefe im Rumpf** (seit 2026-09-25, AUDIT.md #92): Dieselbe
  Middleware lehnt jeden Text über `MAX_TEXT` (20.000 Zeichen) und jede
  Verschachtelung über `MAX_TIEFE` (32) mit 422 ab und nennt den Feldpfad
  (`items.0.notes`). Ausgenommen sind Base64-Dateien unter `DATEI_FELDER`
  (`file_data`, `data`, `logo_data`, `content`), die ihre eigenen Grenzen
  haben. **Absichtlich zentral, nicht als `max_length` an den Modellen**: viele
  Schreib-Endpunkte nehmen ein freies `dict`. Wer ein Feld mit einer weiteren
  Datei im JSON einführt, trägt den Schlüssel dort ein;
  `tests/test_rumpf_grenzen.py` hält die Liste fest.
- **Uploads und Rumpfgrößen** (seit 2026-09-25, AUDIT.md #91, #92): Multipart-
  Uploads liest `utils/uploads.lese_begrenzt(file)` blockweise und bricht bei
  25 MB mit 413 ab — **nie** `await file.read()`, das lud bis zu den 100 MB von
  Caddy in den einzigen Arbeitsprozess. `pruefe_upload` prüft neben Endung und
  Größe den **Inhalt** (`SIGNATUREN`: `%PDF-`, PNG, JPEG, ZIP …); eine HTML-Datei
  namens `x.pdf` ist ein 422. Caddy begrenzt je Pfadgruppe: Multipart 30 MB,
  Dateien als Base64 im JSON 20 MB, alles andere 4 MB. **Wer einen Endpunkt
  ergänzt, der Dateien annimmt, trägt ihn im `deploy/Caddyfile` ein**;
  `tests/test_upload_begrenzt.py` prüft die Multipart-Endpunkte dagegen.
  **Dateien als Base64 im Dokument** wie die E-Mail-Anlagen haben eine
  eigene, kleinere Grenze: `settings.MAX_ANLAGE_BYTES` = 10 MB, geprüft vor
  dem Dekodieren (seit 2026-09-25, AUDIT.md #112). Ein MongoDB-Dokument fasst
  16 MB. Mit den 25 MB der Uploads endeten 12 bis 25 MB große Anlagen in
  einem 500. `file_size` rechnet der Server selbst.
- **Das Firmenlogo prüft der Server** (seit 2026-09-25, AUDIT.md #111).
  `models/settings.pruefe_logo_data`:
  - nur `data:image/…;base64`,
  - höchstens 2 MB,
  - die ersten Bytes müssen zum Typ passen (PNG, JPEG, GIF, WebP, BMP, TIFF,
    AVIF, SVG).

  `pruefe_logo_url` nimmt nur `http(s)` ohne Anführungszeichen. Beide Werte
  stehen unescaped im `src="…"` des PDF-Kopfs, und das Bild liest Pillow bei
  jedem Beleg. Vorher gab es das 2-MB-Limit nur im Browser. Pillow ist seit
  demselben Tag 12.3 (AUDIT.md #52).
- **Der Typ einer Kundendatei kommt aus der Endung** (seit 2026-09-25,
  AUDIT.md #109). `helpers/attachments.store_customer_file` setzt `file_type`
  über `utils/uploads.content_type_for_name`, der Parameter `file_type` wird
  ignoriert. Der Download leitet den Typ ebenfalls aus der Endung ab, das deckt
  Altbestand ab, und sendet `nosniff`. Was nicht in `UPLOAD_MIME` steht (`.svg`,
  `.ai`, `.zip` …), geht als `application/octet-stream` hinaus.
- **Gespeicherte Dateien nur über die Ablage** (seit 2026-09-25, AUDIT.md
  #84, #110). Ausgeliefert und gelöscht wird über `file_path` aus der
  Datenbank, deshalb immer durch `utils/uploads.pfad_im_verzeichnis` bzw.
  `datei_entfernen` (Ablagen `FREIGHT_DOC_DIR`, `INCOMING_INVOICE_DIR`). Nie
  direkt `os.remove` und nie ein `FileResponse` auf den rohen Pfad;
  `tests/test_frachtdokumente_aufraeumen.py` sucht danach. Eine gelöschte
  Fracht nimmt ihre Dokumente mit. Altbestand räumt
  `python -m scripts.cleanup_freight_docs --apply` ab.
- **Kein stiller Fehler** (seit 2026-09-25, AUDIT.md #137). Unter `routes/`,
  `services/` und `utils/` gibt es kein nacktes `except:` und kein
  `except Exception: pass`. Wer einen Fehler bewusst übergeht, fängt ihn genau
  (`except ValueError`) oder protokolliert ihn.
  `helpers/templates.load_templates_for_items` schluckte vorher jeden
  Ladefehler; PDF und Mail entstanden dann ohne Feldbeschriftungen, ohne jede
  Spur. `tests/test_keine_stillen_fehler.py` sucht danach.
- **`db or get_db()` geht nicht**: Motor-`Database`-Objekte werfen bei
  Wahrheitstests (`NotImplementedError`). Immer `get_db() if db is None else db`.
- **Legacy-Pfad `/app/…`**: Testdateien und PRD-Einträge referenzieren die alte
  Emergent-Sandbox (`/app/backend/…`). Lokal entspricht das dem Repo-Root.
- **Wer einen Endpunkt entfernt, entfernt auch seine Aufrufer.**
  `tests/test_frontend_api_pfade.py` prüft jedes `apiClient.<methode>('/…')`
  mit festem Pfad gegen die Routen des Backends. Anlass: die
  Einkaufsanfrage-Detailseite fragte bis 2026-10-12 zwei Endpunkte ab, die
  seit Februar 2026 nicht mehr existierten — der 404 wurde abgefangen und fiel
  nur als rote Zeile in der Browser-Konsole auf.
- **Sicherheits-Header gibt es auch ohne Caddy** (seit 2026-09-25, AUDIT.md #108).
  `utils/sicherheits_header.SicherheitsHeader` (Backend) und `frontend/nginx.conf`
  setzen dieselben Werte wie der `header`-Block im Caddyfile. Einzige Abweichung:
  nginx erlaubt in `connect-src` zusätzlich die Backend-Adresse, im Dev-Stack
  `http://localhost:8001`, eingesetzt beim Bauen aus `REACT_APP_BACKEND_URL`
  (Platzhalter `__API_ORIGIN__`). Hinter Caddy ersetzt Caddy die Werte.
  **Wer die Inhaltsregeln ändert, ändert alle drei**;
  `tests/test_sicherheits_header.py` hält sie gegeneinander.
- **CORS kommt aus `CORS_ORIGINS`** (`server.py`, seit 2026-09-09). Vorher stand
  dort `allow_origins=["*"]` fest im Code und die Variable wurde ignoriert.
  Ohne gesetzte Variable gilt `http://localhost:3000`; im Server-Stack teilen
  sich Frontend und API einen Origin, dort entsteht gar kein Preflight.
  Erlaubt sind nur die benutzten Methoden und die Header `Authorization` und
  `Content-Type`.
- **`Button` und `Input` sind Eigenbau, nicht das shadcn-Original.**
  `components/ui/button.js` trägt die Markenfarbe `#86154B` fest im Code und
  kennt **kein `asChild`** und **keine Größe `icon`**; dasselbe gilt sinngemäß
  für `input.js`. Bis 2026-09-16 lagen daneben die Originale als `button.jsx`
  und `input.jsx` — toter Code, weil der Build bei einem Import ohne Endung `.js`
  zuerst auflöst (CRA damals, Vite heute genauso). Sie sind entfernt. Wer `asChild` braucht, baut es in die
  `.js`-Datei ein, statt die `.jsx` wiederzubeleben. (`asChild` an einem
  Radix-Trigger wie `DropdownMenuTrigger` ist etwas anderes und funktioniert.)
- **`App.css` steht hinter Tailwind.** Eine Regel dort mit dem Namen einer
  Tailwind-Klasse gewinnt gegen jede gleichrangige Tailwind-Klasse. Bis
  2026-11-30 setzten `.border`, `.border-t` und `.border-b` dort jeden Rand auf
  1 px, durchgezogen, hellgrau: rund 160 farbige Ränder waren grau,
  `border-dashed` durchgezogen und der Streifen der Frachtgruppe in der
  Pickliste (`border-l-4`) unsichtbar. Die drei Regeln sind entfernt. **Der
  übrige Block alter Hilfsklassen** (`.flex`, `.hidden`, `.p-4`, `.w-full`,
  `.text-sm` …) steht noch und überschreibt ebenso, z. B. Varianten wie
  `md:p-6`; keine weiteren Tailwind-Namen dort ergänzen.
  **Dasselbe gilt für CSS-Variablen** (seit 2026-12-03). `tailwind.config.js`
  liest die Themenfarben als `hsl(var(--primary))`, `index.css` setzt dafür
  HSL-Tripel. `App.css` setzte `--primary`, `--secondary` und `--accent` als
  Hex-Wert und gewann; `hsl(#86154B)` ist ungültig, also war jede Klasse wie
  `bg-primary`, `bg-secondary`, `focus:bg-accent` durchsichtig (Kürzel-Kreis
  in Kopf und Seitenleiste, gesetzte Schalter und Checkboxen ohne eigenes
  `bg-[#86154B]`, Hervorhebung in Select und Dropdown). Die eigenen Farben von
  `App.css` heißen jetzt `--brand`, `--brand-dark`, `--brand-light`; die
  Markenfarbe für Tailwind steht als `--primary` in `index.css`
  (`331.3 72.9% 30.4%` = `#86154B`). **Keine Variable aus `index.css` in
  `App.css` setzen** und an diesen Farben kein `bg-opacity-*`, sondern
  `bg-primary/10` – `hsl(var(…))` kennt `--tw-bg-opacity` nicht.
  `src/farbvariablen.test.js` prüft beides.
- **Kein leerer `catch` im Frontend** (seit 2026-09-25, AUDIT.md #138). Wer eine
  Liste lädt, meldet den Fehler mit `.catch(ladefehler(toast, 'Lieferanten'))`
  (`utils/ladefehler.js`). Ein bewusster Rückfall schreibt seinen Grund als
  Kommentar in den Block (`catch { /* optional */ }`).
  `tests/test_ladefehler.py` sucht nach `.catch(() => {})` und leerem `catch {}`.
- **Ein Nachschlageabruf im `Promise.all` trägt sein eigenes `.catch`**
  (seit 2026-10-12): `.catch(ladefehler(toast, 'Produkteinstellungen', { data: null }))`,
  der dritte Parameter ist der Ersatzwert. Ohne ihn reißt ein einzelner
  Fehler das Laden der ganzen Seite mit. So standen die Verkaufsanfragen
  leer da, sobald die Produkteinstellungen fehlten (§5.8). Die Hauptdaten der
  Seite dürfen weiter scheitern. `tests/test_nachschlagedaten_lesen.py` sucht
  nach Nachschlagepfaden ohne `.catch` in einem `Promise.all`.
- **Versand-Dialoge haben eine gemeinsame Breite** (seit 2026-12-09): die
  Klasse `versand-dialog` aus `App.css`, 72rem (1152 px), an allen fünf
  Dialogen, die eine Mail verschicken – Einkaufsanfrage, Angebot/AB,
  Bestellung, Rechnung, Abweichung. Vorher 550 bis 896 px, je Dialog anders.
  Die Mailvorschau (`shared/EmailPreviewPanel`) nutzt `versand-vorschau`:
  `min(36rem, 60vh)` statt 288 px. Auf schmalen Fenstern gilt weiter die
  Breite von `.modal` (90 %, am Handy mit Rand). **Ein neuer Versand-Dialog
  bekommt die Klasse**; `shared/versandDialoge.test.js` sucht jede Komponente
  mit eigenem Overlay und `send-email`-Aufruf und meldet eine ohne.
- **Ein Auswahlfeld mit `form-input` trägt keine feste Höhe** – oder die
  Klasse `form-input-flach` (seit 2026-12-09). `.form-input` gibt 12 px
  Innenabstand oben und unten; mit `h-8`/`h-9` (32/36 px) blieben für den
  Text 6 bis 10 px, der Browser schnitt ihn ab und der gewählte Wert war
  nicht zu lesen. Das stand an zwölf Auswahlfeldern (Geschäftsregeln: der
  inzwischen entfernte Reiter „Einheiten“, Gewichtsformel-Zuordnung,
  Längenzuschläge; Gewichtsformel am
  Produkt; Kategorie der Notiz- und Bestellvorlagen; Zahlungsbedingungen am
  Beleg). `form-input-flach` nimmt den Innenabstand oben und unten weg und
  ist für eine Zeile mit flachen Eingabefeldern gedacht. **Ein `py-…` hilft
  nicht:** `App.css` wird nach Tailwind geladen, `.form-input` gewinnt.
  `shared/auswahlfelder.test.js` sucht jedes `<select>` danach ab.
- **Die Einheiten sind fest: Gewicht je 1.000 Stück in kg, Maße in mm.**
  Den Reiter „Einheiten“ der Geschäftsregeln gibt es seit 2026-12-09 nicht
  mehr. Seine drei Einstellungen (`unit_settings`: Gewicht Speicherung und
  Anzeige, Abmessungen) wurden gespeichert, aber von keiner Stelle gelesen;
  die Seite behauptete das Gegenteil. Der Server nimmt den Block weiter an
  (`settings.BUSINESS_RULE_BLOCKS`) und behält, was gespeichert ist – das
  Frontend schickt ihn nur nicht mehr. **Wer Einheiten einstellbar macht,
  baut zuerst die Leser** (Gewichtsformel, Formulare, PDFs, Mails) und erst
  dann eine Einstellung. `settings/einheitenReiter.test.js`.
- **Kein natives `alert()`** — Rückmeldungen laufen über `hooks/use-toast`,
  genau wie Rückfragen über `useConfirm`. Die letzten rund 20 Aufrufe sind am
  2026-09-16 ersetzt worden, und `alert` steht seitdem **nicht** mehr in der
  Globals-Liste von `eslint.undefcheck.mjs`: ein neuer Aufruf fällt dort als
  `no-undef` auf.
- **Übersetzungen einer Verkaufsanfrage gibt es nicht** (entfernt
  2026-09-25). Das Backend hatte vier Endpunkte unter
  `/sales-inquiries/{id}/translations` und die Sammlung `inquiry_translations`,
  aber **niemand las die Daten**, weder PDF noch E-Mail. Die leere
  `TranslationModal.js` im Frontend ging schon am 2026-09-16. Endpunkte und
  Modelle sind weg; der DB-Reset leert die Sammlung weiter, falls dort
  Altbestand liegt. **Wer die Funktion baut, fängt neu an**, mit einem Leser
  in PDF oder Mail, einem Eintrag in `auskunft.py` (`notes` ist Freitext) und
  dem Mitlöschen mit der Anfrage. `tests/test_uebersetzungen_entfernt.py`
  schlägt an, sobald die alten Endpunkte zurückkommen.

---

## 8. Entwicklung

### Lokal mit Docker

```bash
cp .env.example .env                  # MONGO_PASSWORD + JWT_SECRET setzen (Pflicht)
docker-compose up -d --build          # mongodb + backend:8001 + frontend:3000
docker-compose logs -f backend
curl http://localhost:8001/health
# API-Doku: http://localhost:8001/docs (nur mit API_DOCS=1, der Dev-Stack setzt es)
```

Das Backend läuft im Dev-Compose mit **`--reload`** (`command:` in `docker-compose.yml`),
Änderungen unter `./backend` sind nach ~3–4 s aktiv. Ein anonymes Volume überdeckt
`/app/.venv` — ohne das würde der Watcher über 18.000 venv-Dateien laufen und
zweistellige Sekunden brauchen. Der Server-Stack bleibt beim CMD aus dem
Dockerfile, dort gibt es **kein** Reload.

> **Ohne `.env` startet nichts** (seit 2026-09-09, AUDIT.md #21): `MONGO_PASSWORD`
> und `JWT_SECRET` sind Pflichtvariablen (`${VAR:?...}`). Vorher standen beide
> fest in `docker-compose.yml` — ein bekanntes JWT-Secret heißt, dass sich jeder
> mit Zugang zur API einen Token für einen beliebigen Nutzer ausstellen kann.
> Alle Ports hängen jetzt an `127.0.0.1`; Mongo und Backend lauschten vorher auf
> allen Schnittstellen. **Bestehendes Volume:** das Mongo-Passwort steckt seit
> dem ersten Start in `mongodb_data` und ändert sich durch die Variable nicht —
> dort das bisherige eintragen oder das Volume neu aufsetzen (siehe
> `.env.example`).

> **Der Dev-Stack verschickt keine echte Post** (seit 2026-09-24, AUDIT.md #71).
> `docker-compose.yml` setzt `RESEND_API_KEY` und `SENDER_EMAIL` leer, wie der
> Server-Stack. Vorher fehlten beide Zeilen, und weil `./backend` gemountet
> ist und `server.py` `backend/.env` mit `override=False` lädt, kam der
> Resend-Schlüssel aus der lokalen Datei — ein Klick auf „Senden" ging an die
> echte Kundenadresse. Wer lokal wirklich versenden will, trägt den Schlüssel
> bewusst in die `.env` im Repo-Root. Der Container übernimmt die Änderung erst
> nach `docker-compose up -d` (neu erstellen, nicht nur `restart`).
> **Der native Start ohne Docker** liest `backend/.env` weiterhin direkt — dort
> gilt die alte Vorsicht (§5.9).

> Läuft der Container doch mal mit altem Code, meldet sich das gern als
> **„405 Method Not Allowed"**: Der POST auf eine noch unbekannte Route fällt auf
> ein Platzhalter-Muster wie `/samples/{sample_id}` durch, das es zwar gibt, aber
> nicht mit `POST`. Gegenprobe: `curl -s localhost:8001/openapi.json` nach dem
> Pfad durchsuchen, dann `docker-compose restart backend`.

### Auf einem Server (Demo/Präsentation)

`docker-compose.server.yml` + `deploy/` — Anleitung in **`deploy/README-Server.md`**.
Caddy als Einstiegspunkt (Auto-HTTPS), Mongo ohne veröffentlichten Port, Uploads
und DB in benannten Volumes. Update-Zyklus, Migrationen und Rollback stehen in
Schritt 8 der Anleitung.

> **Auf dem Server gehört zu *jedem* Compose-Aufruf `-f docker-compose.server.yml
> --env-file deploy/server.env`.** Ohne `-f` greift `docker-compose.yml`, also
> der Dev-Stack. Beide Dateien landen auf demselben Projektnamen `wawi` — der
> Server-Stack setzt ihn per `name:`, der Dev-Stack erbt ihn vom Ordnernamen —
> und teilen sich damit das Mongo-Volume. Ein `docker compose down` **ohne**
> `-f` kann deshalb die Container des Server-Stacks mitreißen; Dev-Container
> stattdessen gezielt über `docker rm -f business_central_*` entfernen.

> **Weitere Tools mit eigener Domain hängen hinter dem Wawi-Caddy** (seit
> 2026-10-22): eine serverlokale Site-Datei `deploy/sites/<name>.caddy`
> (gitignored, importiert am Ende des Caddyfile), der Dienst des Gastes im
> Netz `wawi-proxy` (`PROXY_NETZ`; nicht external, nur Caddy darin), dann
> `docker exec wawi_caddy caddy reload --config /etc/caddy/Caddyfile`.
> Anleitung in `deploy/sites/README.md`. **Nie Caddyfile oder Compose-Datei
> für einen Gast auf dem Server ändern** – das war bis dahin ein lokaler
> Commit, und ein halb gelaufener Rebase ließ den Server-Klon wochenlang mit
> losgelöstem HEAD stehen. `tests/test_caddy_gastseiten.py`.

> **MongoDB 8.0** seit 2026-09-10 (AUDIT.md #59). Der Bildwechsel allein
> migriert nichts: 8.0 startet auf einem 7.0-Datenverzeichnis und laesst die
> `featureCompatibilityVersion` auf 7.0 — bis dahin kommt man durch
> Zuruecksetzen des Tags zurueck. Erst
> `setFeatureCompatibilityVersion: "8.0", confirm: true` schliesst die Tuer:
> **danach startet 7.0 nicht mehr** (`Exited (62)`, „Wrong mongod version"),
> und der einzige Rueckweg ist `restore.sh --ernstfall`. Ablauf in
> `deploy/README-Server.md`, Abschnitt 8d.
>
> **Treiber und Server gehoeren zusammen**: `pymongo` 4.5 stuetzt 8.0 nicht,
> deshalb `motor 3.7.1` / `pymongo 4.18.0`. Ein Rollback des Codes hinter
> diesen Stand faehrt einen Treiber, der nicht zum Server passt;
> `tests/test_sicherung.py` haelt Image und Treiberversion aneinander.

> **Sicherung** (seit 2026-09-09, AUDIT.md #37): `deploy/backup.sh` sichert
> Datenbank **und** beide Upload-Volumes verschlüsselt, liest das Ergebnis
> gegen, kopiert es nach `BACKUP_REMOTE` und rotiert; `deploy/restore.sh` ist
> die andere Hälfte und lässt sich mit `--probe` gefahrlos üben.
> `deploy/wawi-backup.timer` plant es nächtlich ein. Der Handbetrieb aus der
> alten Anleitung sicherte die Uploads **nicht** mit — nicht wiederbeleben.
> Beide Skripte lesen `server.env` als `KEY=VALUE` und führen sie **nicht**
> aus: dort stehen Zugangsdaten, und ein Wert mit Leerzeichen liefe sonst als
> Befehl.
>
> **Das Datenbankpasswort steht in keiner Prozessliste** (seit 2026-09-25,
> AUDIT.md #107). Beide Skripte binden `deploy/mongo-zugang.sh` ein:
> `mongo_werkzeug` gibt es `mongodump`/`mongorestore` über `--config` (eine
> 0600-Datei im Container, danach gelöscht), `mongo_js` baut die
> `mongosh`-Verbindung aus `process.env`. Auf dem Wirt steht es nur in der
> Umgebung des `docker`-Aufrufs. Vorher lief es als `--password` durch
> `docker exec`, jede Nacht für jeden Benutzer mit `ps` lesbar.
> **Nie wieder `--password` in einem Skript**; `tests/test_sicherung_passwort.py`
> sucht danach und prüft den Weg gegen einen Wegwerf-Container `mongo:8.0`.
>
> **Nachgebessert** (seit 2026-11-24): Die Sicherung enthält auch `server.env`
> und `deploy/sites/*.caddy` (`einstellungen.tar.gz`), nie die Passphrase.
> `restore.sh` vergleicht in jedem Gang zuerst die Prüfsummen des Manifests,
> die Probe liest zusätzlich die Uploads, `--einstellungen <neuer-ordner>` holt
> die Einstellungen ohne vorhandene `server.env` (leerer Server, README 10e).
> Scheitert der nächtliche Lauf, ruft `wawi-backup.service` per `OnFailure=`
> `deploy/backup-meldung.sh` (Mail über Resend, Empfänger `BACKUP_MELDUNG_AN`;
> eigener Schlüssel `BACKUP_RESEND_API_KEY`, damit die Anwendung stumm bleiben
> kann). `tests/test_sicherung_pruefsummen_und_meldung.py`.
> **Kopie nach Google Drive** (`deploy/drive-kopie.sh` → Apps-Script-Web-App
> `deploy/drive-empfang.gs`, README 10f): der Server kann dort nur ablegen, die
> zurückgemeldete Prüfsumme entscheidet über Erfolg. Höchstens 30 MB.
> `tests/test_sicherung_drive.py` fährt das Google-Skript in Node.
>
> **Die Anwendung ist nicht Mongo-Administrator** (seit 2026-09-25, AUDIT.md
> #119). Im Server-Stack meldet sich das Backend als `wawi_app` an, mit
> `readWrite` auf `DB_NAME` und sonst nichts (`MONGO_APP_PASSWORD` in
> `server.env`, Pflicht). Angelegt oder umgestellt wird er mit
> `deploy/mongo-app-nutzer.sh` — idempotent, Passwort nur über die Umgebung
> (`MONGO_JS_UMGEBUNG` in `mongo-zugang.sh`). `backup.sh`/`restore.sh`
> bleiben beim Administrator. Der Dev-Stack verbindet sich weiter als admin.
> `tests/test_mongo_app_nutzer.py` startet das echte Backend als `wawi_app`
> gegen einen Wegwerf-Container.
>
> **Die Probe räumt hinter sich auf** (seit 2026-09-25, AUDIT.md #135).
> `restore.sh --probe` entfernt `<DB_NAME>_probe` am Ende per Falle, auch wenn
> das Einspielen scheitert; `--behalten` lässt sie zum Nachsehen stehen.
> Zeigt `RESTORE_PROBE_DB` auf die echte Datenbank, bricht das Skript ab.
> `tests/test_restore_probe_raeumt_auf.py` fährt das echte Skript gegen einen
> Wegwerf-Container (mit einer `id`-Attrappe für die root-Prüfung).

> **Die Container sind gehärtet** (seit 2026-09-25, AUDIT.md #106). Das
> Backend-Image baut zweistufig: `build-essential` nur in der Baustufe `bau`,
> die venv liegt unter `/opt/venv`, im laufenden Image gibt es weder Compiler
> noch `curl` (Healthcheck über Python, auch im Dev-Stack), 441 statt 906 MB.
> Im Server-Stack tragen alle Dienste `no-new-privileges` und `cap_drop: ALL`
> mit nur den nötigen Capabilities zurück (Mongo: CHOWN/SETUID/SETGID/
> DAC_OVERRIDE, nginx: CHOWN/SETUID/SETGID, Caddy: NET_BIND_SERVICE); alle
> sind `read_only` mit `tmpfs` für `/tmp` (nginx dazu Cache und PID; Caddy
> seit dem Test mit dem echten Image, `tests/test_caddy.py`). **Folge:** `docker cp` in einen dieser Container geht nicht mehr —
> Archive über stdin einspielen (README-Server 7 und 8c).
> `tests/test_container_haertung.py` liest die Compose-Dateien über
> `docker compose config` und hält Dienste und Capabilities fest.

> `docker-compose.prod.yml` ist am 2026-09-09 **gelöscht** worden — sie verwies
> auf `Dockerfile.prod` (backend/frontend), `nginx/nginx.prod.conf` und
> `./backup/`, die es alle nie gab; die Datei war nicht startbar. Für den Server
> gilt allein `docker-compose.server.yml`. Der frühere `nginx`-Service in `docker-compose.yml`
> ist am 2026-08-20 entfernt worden: die von ihm eingebundene
> `./nginx/nginx.conf` existierte nie (nur `nginx.conf.docker-compose-only`),
> Docker legte die fehlende Quelle als Verzeichnis an und brach mit „not a
> directory" ab. Nicht wieder aufnehmen — HTTPS macht Caddy im Server-Stack.

### Ohne Docker

```bash
# Backend
cd backend && pip install -r requirements.txt
uvicorn server:app --host 0.0.0.0 --port 8001 --reload

# Frontend
cd frontend && yarn install && yarn start   # Vite-Dev-Server, Port 3000
```

### Erforderliche Umgebungsvariablen

| Variable | Ort | Zweck |
|----------|-----|-------|
| `MONGO_URL` | backend | Pflicht, sonst Startabbruch |
| `DB_NAME` | backend | Default `business_central` |
| `JWT_SECRET` | backend | Pflicht, kein Fallback |
| `RESEND_API_KEY`, `SENDER_EMAIL` | backend | E-Mail-Versand |
| `MAIL_FROM_DOMAINS` | backend | Weg B des Absenders (§5.9a): kommagetrennte Domains, deren Mitarbeiter mit eigener Adresse versenden; muss bei Resend bestätigt sein; leer = aus (alle Mails von `SENDER_EMAIL`, Antwort an den Mitarbeiter). Dev-Stack leer |
| `MAKE_TRANSPORT_WEBHOOK_URL` | backend | Make.com-Webhook der Transportkalkulation. **Kein Default mehr** — ohne ihn meldet der Endpunkt 503 |
| `MAKE_PRICECALC_WEBHOOK_URL` | backend | Make.com-Webhook der Preiskalkulation. Lief bis 2026-09-09 direkt aus dem Browser, jetzt über `POST /price-calculations/webhook` |
| `CORS_ORIGINS` | backend | kommagetrennt; leer ⇒ `localhost:3000` + `127.0.0.1:3000` (§7) |
| `LOGIN_MAX_FAILURES_ACCOUNT`, `LOGIN_MAX_FAILURES_IP`, `LOGIN_MAX_FAILURES_ACCOUNT_GLOBAL`, `LOGIN_FAILURE_WINDOW_SECONDS` | backend | Login-Bremse, Defaults 10 (Konto+IP) / 50 (IP) / 100 (Konto) / 900 (§5.8) |
| `MAIL_MAX_PER_USER`, `MAIL_WINDOW_SECONDS` | backend | Versandbremse je Nutzer, Defaults 30 / 600 (§5.9a) |
| `SENT_EMAILS_AUFBEWAHRUNG_TAGE` | backend | Aufbewahrung des Versandprotokolls in Tagen; leer = unbegrenzt (§5.9a) |
| `SMTP_SECRET_KEY` | backend | Schlüssel für die Passwörter des eigenen Postfachs (§5.9a), mindestens 32 Zeichen (`openssl rand -hex 32`); leer = Versand über das eigene Postfach aus. Gewechselt oder verloren: alle tragen ihr Postfach-Passwort neu ein |
| `DEMO_PASSWORD` | backend | Passwort der vier Demo-Zugänge, für `scripts.seed_demo` Pflicht, für den Reset mit Demobestand optional (leer = Zugänge deaktiviert, §5.16) |
| `API_DOCS` | backend | `1` schaltet `/docs`, `/redoc`, `/openapi.json` ein; ohne sind sie aus (AUDIT.md #105). Der Dev-Stack setzt es, der Server-Stack nicht, ein nativer Start braucht es selbst |
| `TRUST_FORWARDED_FOR` | backend | nur für einen Proxy vor einem uvicorn **ohne** `--proxy-headers`; sonst leer lassen (§5.8) |
| `REACT_APP_BACKEND_URL` | frontend (Build-Arg) | leer ⇒ relatives `/api`; nur in `utils/apiClient.js` und `utils/downloadFile.js` gelesen |
| `TEST_ADMIN_EMAIL`, `TEST_ADMIN_PASSWORD` | tests | Test-Login |

`.env`-Dateien sind gitignored und liegen dem Repo nicht bei. `.env.example`
dokumentiert nur `MONGO_PASSWORD`, `JWT_SECRET` und die beiden Webhooks,
`deploy/server.env.example` zusätzlich Resend, CORS und die Sicherung.

### Tests

```bash
cd backend && python -m pytest tests/ -v          # benötigt laufendes Backend + DB
python -m pytest tests/test_template_fingerprint.py -v
cd frontend && yarn build                         # muss "✓ built in …" melden, Ausgabe nach build/

# Undefinierte Bezeichner (z. B. vergessene Props) — der Build fängt die NICHT:
cd frontend && npx eslint --config eslint.undefcheck.mjs "src/**/*.js" "src/**/*.jsx"
```

Die Tests in `backend/tests/` sind überwiegend **Integrationstests**, die per `requests`
gegen die laufende API sprechen — kein reines Unit-Setup, keine `pytest.ini`.
Etwa 35 der ~160 Dateien sind reine Unit- oder
Quelltextprüfungen (Sucher wie `test_permissions`, `test_auskunft`,
`test_versandprotokoll`).

**Frontend-Tests laufen mit Vitest** (seit 2026-09-25): `cd frontend && yarn test`
(einmal) bzw. `yarn test:watch`.
- Die Tests liegen als `*.test.js` neben dem Code, die Konfiguration steht
  unter `test` in `vite.config.mjs`.
- Als DOM dient **happy-dom**, nicht jsdom. jsdom zieht undici nach, das
  Node ≥ 22.19 verlangt, und das Build-Image war älter. Dazu kommen Testing
  Library und die jest-dom-Matcher aus `src/test/setup.js`.
- Die ersten Tests decken ab:
  - `apiClient` (Token, 401/403, 422-Text, Kappung),
  - `quoteTotals`, `kundenAuswahl`, `useTableSort`,
  - `Dashboard` (Kacheln nach Rechten, Ladefehler).
- Eine Gegenprobe mit vier absichtlich eingebauten Fehlern hat jeden davon
  gefunden.
- Die Spiegeltests Python ↔ JavaScript bleiben in `backend/tests/`, weil sie
  gegen das Backend vergleichen.
- **Wer eine Frontend-Datei mit Logik ändert, schreibt oder erweitert den
  Test daneben.**

**CI mit GitHub Actions** (seit 2026-09-25): `.github/workflows/ci.yml`, bei
jedem Pull Request und jedem Push auf `main`.

| Job | was |
|---|---|
| `backend` | die **komplette** `backend/tests`-Suite gegen ein frisch gestartetes Backend, eine leere MongoDB 8.0 (Service) und einen per `create_admin.py` angelegten Zugang. Dazu die Container-Tests mit echtem `caddy:2-alpine` und `mongo:8.0`, die Spiegeltests über Node und der **Mustang-Validator** gegen Rechnung, Gutschrift und Storno (Java 21 über `actions/setup-java`, `Mustang-CLI` 2.26.0 von Maven Central mit fester SHA-256, im Actions-Cache; siehe unten). **Läuft auf `ubuntu-22.04`** (seit 2026-10-21): MongoDB 8 verweigert auf Linux-Kernel 6.19 bis 7.0.13 den Start (TCMalloc gegen `rseq`, [SERVER-121912](https://jira.mongodb.org/browse/SERVER-121912)), und das `ubuntu-24.04`-Image trägt seit dem 18.10. Kernel 7.0.0. Das gilt genauso für jeden Server: vor einem Kernel-Update auf dem Demoserver `uname -r` prüfen, ab 7.0.14 ist es wieder frei. Ubuntu 22.04 hat in keinem Paket `libharfbuzz-subset`; der Job installiert vorab harfbuzz 6.0 aus Debian bookworm (zwei `.deb` mit SHA-256, derselbe Stand wie im Image), die apt-Liste danach bleibt die des Dockerfiles |
| `frontend` | `no-undef`-Lint, Vitest, Produktionsbuild, Prüfung auf Source Maps |
| `abhaengigkeiten` | `yarn audit` und `pip-audit`, **nur zur Information**: Funde erscheinen als Warnung und in der Lauf-Zusammenfassung, der Job bleibt grün. Eine neu veröffentlichte Meldung soll einen fremden PR nicht rot machen |

- **`RESEND_API_KEY` ist leer**, verschickt wird nichts (§5.9). Zugangsdaten
  im Workflow sind Wegwerfwerte für die Datenbank eines Laufs.
- **E-Rechnung gegen den Mustang-Validator** (seit 2026-10-21, §5.6):
  `tests/test_erechnung_validator.py` überspringt sich ohne
  `MUSTANG_CLI_JAR` (Pfad zum Jar) oder ohne Java. Java kommt aus dem
  `PATH`; fehlt es, läuft der Validator mit `MUSTANG_DOCKER_IMAGE` (etwa
  `eclipse-temurin:21-jre`) in einem Wegwerf-Container, Jar und PDFs als
  Volumes – so unter Windows ohne Java-Installation. Das Jar (59 MB) gehört
  **nicht** ins Repo:

  ```bash
  # einmal laden und pruefen (dieselbe Version und Summe wie in ci.yml)
  curl -sSfLO https://repo1.maven.org/maven2/org/mustangproject/Mustang-CLI/2.26.0/Mustang-CLI-2.26.0.jar
  sha256sum Mustang-CLI-2.26.0.jar   # 42d7868c…66758bb9736
  export MUSTANG_CLI_JAR=$PWD/Mustang-CLI-2.26.0.jar
  export MUSTANG_DOCKER_IMAGE=eclipse-temurin:21-jre   # nur ohne Java im PATH
  cd backend && python -m pytest tests/test_erechnung_validator.py -rfEs

  # ein einzelnes PDF von Hand (Bericht als XML auf stdout, Exit-Code != 0 bei Fehlern;
  # in Git Bash unter Windows MSYS_NO_PATHCONV=1 voranstellen)
  docker run --rm -v "$PWD:/d" -w /d eclipse-temurin:21-jre \
    java -Xmx1G -Dfile.encoding=UTF-8 -jar Mustang-CLI-2.26.0.jar \
    --disable-file-logging --action validate --source Rechnung.pdf
  ```

  Der Test braucht wie alle API-Tests ein laufendes Backend; fehlen in den
  Firmendaten USt-IdNr./Steuernummer oder IBAN, setzt er Platzhalter und
  stellt danach den alten Stand her. Läuft pytest in einem Backend-Container
  ohne Java, geht der Docker-Weg nicht (kein `docker` im Container): dann
  den JRE aus `eclipse-temurin:21-jre` in den Container kopieren
  (`docker create --name jre eclipse-temurin:21-jre`, dann
  `docker cp jre:/opt/java/openjdk - | docker exec -i -u root <backend> sh -c
  'mkdir -p /opt/java && tar -x -C /opt/java && ln -sf
  /opt/java/openjdk/bin/java /usr/local/bin/java'`) oder pytest auf dem Wirt
  laufen lassen.
  Ausgewertet wird der XML-Bericht, nicht der Exit-Code; die Fehlermeldung
  nennt jede Regel-ID und bei PDF/A-Fehlern die verletzten veraPDF-Regeln.
- **Jeder Test bringt seine Daten selbst mit** (seit 2026-09-28). Die CI
  läuft gegen eine leere Datenbank; wer vorhandene Kunden, feste IDs oder
  „mindestens einen Lieferanten“ voraussetzt, ist dort rot. Dafür gibt es
  `backend/tests/_testdaten.py`:
  - `Testdaten(sitzung(), "TEST_Marke")` mit `kunde()`, `interessent()`,
    `lieferant()`, `artikel()`, `position()`, `angebot()`,
    `verkaufsanfrage()`, `einkaufsanfrage()`, `varianten()`, `freigeben()`,
    `bestellen()` (Bestellung im Entwurf),
  - `bestellt()` bis „Bestellt“ samt AB (seit 2026-10-12; nimmt auch ein
    vorbereitetes Angebot, etwa mit Notizen oder Fracht) und
    `auftragsbestaetigung(angebot_id)` für eine AB direkt aus dem Angebot,
    ohne Bestellung — der kürzeste Weg zu einer AB,
  - `lieferkette()` für die ganze Kette bis zum Lieferschein (AB,
    Wareneingang, Fracht), optional mit Laufzettel,
  - `merken(pfad)` und `aufraeumen()`: abgeräumt wird in umgekehrter
    Reihenfolge über die API. Was die API absichtlich nicht löscht (ein
    bestelltes Angebot, eine bezahlte Rechnung), bleibt mit der Marke stehen.
  - Ausnahme Bestellungen (seit 2026-10-12): eine, die die API ablehnt
    (bestellt, zusammengeführt, mit Folgebelegen, §5.5d), geht samt AB,
    Verpackungspositionen und Lieferscheinen über die Datenbank
    (`bestellungen_direkt_entfernen`, braucht `MONGO_URL`/`DB_NAME` wie das
    Backend). **Wer ohne `Testdaten` bestellt, ruft es im eigenen Teardown
    nach dem API-Löschen auf.**

  Bis 2026-09-28 wählte die CI 205 solcher Altlasten aus der Emergent-Zeit
  über eine Liste ab. Sie sind umgebaut oder, wo abgedeckt, entfernt; die
  Liste gibt es nicht mehr. **Ein roter Test wird repariert, nicht
  abgewählt.**
- **Kein Test nimmt „irgendeinen“ Beleg aus der Datenbank** (seit
  2026-10-12). Rund 30 Alt-Tests suchten die erstbeste AB, Bestellung oder
  Zeile im Produktionsplan und sprangen ohne sie aus. In der CI liefen sie nur,
  weil ein anderer Test seine bestellte Bestellung nie abräumte. Einige
  schrieben dabei in den fremden Beleg (Wareneingang, Notizen, Ordner,
  Lieferadresse), einer löschte ihn danach sogar über seine Marke. Ein
  `pytest.skip("No … found")` ist deshalb kein Ausweg, sondern derselbe
  Fehler: der Test legt an, was er prüft.
- **Kein Test ruft `send-email` mit Empfänger auf** (§5.9):
  `tests/test_tests_versenden_nicht.py` sucht per AST danach. Ohne
  Empfänger antwortet der Endpunkt mit 400, bevor er etwas rendert - so
  lässt sich prüfen, dass es ihn gibt.
- Eine CI-nahe Umgebung lokal: leere Datenbank, Backend starten,
  `python -m scripts.create_admin`, dann `pytest tests/` mit
  `REACT_APP_BACKEND_URL`, `MONGO_URL`/`DB_NAME` (für die wenigen Tests mit
  Datenbankzugriff) und `TEST_ADMIN_*` laufen lassen.

Frontend-Werkzeuge: kein `eslintConfig` und kein Lint-Script in `package.json`,
die einzige ESLint-Konfiguration ist `eslint.undefcheck.mjs` (nur `no-undef`);
kein Prettier. Einziges Lockfile ist `yarn.lock`; das tote `package-lock.json`
ist mit dem Wechsel auf Vite entfallen.

> **Das Frontend baut mit Vite 8** (seit 2026-09-25, AUDIT.md #58). Vorher
> Create React App (`react-scripts` 5, abgekündigt), an dem 36 der 38
> npm-Meldungen hingen. Was man wissen muss, steht in `frontend/vite.config.mjs`:
> - **JSX in `.js`-Dateien** (182 Stück) wandelt das eigene Plugin `jsxInJs`
>   vorab um. Vite 8 selbst entscheidet die Sprache nach der Endung, eine
>   `lang`-Einstellung wirkt nicht. Neue Komponenten dürfen `.jsx` heißen.
> - **`REACT_APP_BACKEND_URL` heißt weiter so** und wird per `define` als
>   `process.env.REACT_APP_BACKEND_URL` eingesetzt. **Nicht auf
>   `import.meta.env` umstellen**: die Node-Tests laden `apiClient.js` direkt.
> - Ausgabe nach `build/`, Assets unter `static/`, **keine Source Maps**
>   (`build.sourcemap: false`; `GENERATE_SOURCEMAP` wirkt nicht mehr).
> - `index.html` liegt in `frontend/`, nicht mehr in `public/`.
>
> `tests/test_frontend_vite.py` hält diese Punkte fest.

> **Unit-Tests, die Backend-Module importieren, brauchen `JWT_SECRET` im
> Environment** (`test_attachment_helpers`, `test_confirmation_linking` …). Der
> Import zieht `routes/__init__.py` und damit die ganze App nach sich, und
> `helpers/auth.py` besteht beim Import auf der Variablen — bewusst ohne Fallback
> (§5.8). Fehlt sie, bricht schon das Einsammeln der Tests ab. Der Wert ist im
> Testprozess beliebig.

**Abhängigkeiten sind in zwei Dateien getrennt** (seit 2026-09-16):
`backend/requirements.txt` trägt allein die **Laufzeit** — die aufgelöste Kette
von 15 direkt benutzten Paketen, 43 Einträge, alle fest gepinnt. Werkzeuge für
Entwicklung und Tests (`pytest`, `PyPDF2`, `black`, `flake8`, `mypy`, `isort`)
stehen in `backend/requirements-dev.txt` und gehören **nicht** ins Image; das
`Dockerfile` installiert nur die erste Datei.

```bash
cd backend && pip install -r requirements.txt -r requirements-dev.txt
```

> Eine neue Abhängigkeit kommt **mit ihren transitiven Paketen** in die
> Laufzeitdatei. Sie ist kein `pip freeze` mehr: aus einem solchen stammten
> die 38 Pakete, die am 2026-09-16 entfallen sind (pandas, numpy, boto3, zeep,
> reportlab, qrcode, passlib, python-jose, cryptography …) — keines davon wurde
> importiert.
>
> **`nh3`** (seit 2026-12-02, `nh3==0.3.8`) bereinigt das eigene HTML der
> Mail-Signaturen (§5.9c, „Eigenes HTML“). Eine Rust-Bindung ohne
> Python-Abhängigkeiten, also ein einziger Eintrag. Die Parameter
> (`attribute_filter`, `filter_style_properties`, `url_relative` als
> Funktion) sind die der 0.3.x; bei einem Versionssprung zuerst
> `tests/test_signatur_html.py` laufen lassen.

> **Eine behobene Lücke kommt nicht zurück** (seit 2026-09-28). Am
> 2026-09-25 meldete `pip-audit` 13 Einträge in sieben Paketen; seit den
> Updates vom 2026-09-28 meldet es keinen. `tests/test_abhaengigkeiten_sicher.py`
> führt je Paket die Mindestversion samt Meldung (`MINDESTENS`). Wer ein
> Paket aktualisiert, weil `pip-audit` anschlägt, trägt es dort ein. Die
> Mindestversionen werden nur angehoben, nie gesenkt.
>
> Zwei der Updates haben eigene Verhaltenstests. Sie sind gegen die alte Version
> rot:
> - `test_domainpruefung_schnell.py`: idna 3.10 brauchte für einen langen
>   Domainnamen 10 s, über `EmailStr` bis 0,17 s je Anfrage.
> - `test_brotli_bombe.py`: urllib3 entpackte mit brotli 1.1 eine Antwort
>   ohne Obergrenze.
>
> Dazu `test_uvicorn_startbefehl.py`: click ist die Kommandozeile von
> uvicorn. Der Test liest die Startbefehle aus Dockerfile und Compose und
> prüft, was bei `uvicorn.run` ankommt (`--no-access-log`, `--workers 1`,
> `--proxy-headers`).

---

## 9. Arbeitsweise in diesem Repo

1. **Vor Änderungen**: passenden Eintrag im Änderungs-Log lesen — oft ist ein
   Problem dort schon analysiert oder eine Designentscheidung dokumentiert.
   Titel im Inhaltsverzeichnis `memory/PRD.md` suchen, dann in der genannten
   Monatsdatei unter `memory/prd/` danach greppen (§3).
2. **Refactoring-Konvention**: Große Dateien werden in einen Unterordner mit
   `useXyz.js`-Hook + Sub-Komponenten zerlegt, die Seite bleibt als dünne Shell
   (Beispiele: `company-settings/`, `commissions/`, `logistics/freight/`,
   `purchase/production/`). Bei neuen großen Komponenten dieses Muster fortsetzen.
3. **`data-testid`-Attribute** sind Teil des Vertrags mit den E2E-Tests — beim
   Umbau von Komponenten unverändert übernehmen.
4. **Nach Abschluss**: Eintrag **unten** an die Datei des laufenden Monats
   anhängen (`memory/prd/JJJJ-MM.md`, notfalls neu anlegen) und eine Zeile im
   Inhaltsverzeichnis `memory/PRD.md` ergänzen. Format beibehalten: Überschrift
   mit Titel und Datum, dann Problem, Fix, betroffene Dateien, Verifikation.
5. Migrationen für Datenmodell-Änderungen in `backend/scripts/` ablegen und
   **idempotent** schreiben.

---

## 10. Offene Punkte (Backlog aus PRD)

- **P2** PDF-Vorschau vor dem Senden (Modal mit gerendertem PDF) — die
  **E-Mail**-Vorschau gibt es seit 2026-08-10 für Angebot, AB und Bestellung
  (`POST /<beleg>/email-preview`, Frontend `shared/EmailPreviewPanel.jsx`)
- **P2** Export/Import (CSV, XML, EDIFACT) — DATEV ist erledigt (§5.7), der Rest offen
- **P2** Component Library / Style Guide
- **P3** Pagination für Kunden-Historie, Gutschriften, Picklisten — die
  Belegübersichten haben sie seit 2026-09-09 (§5.10)
- Übersprungene Tests in der CI durchsehen (zuletzt 69, Stand 2026-10-12;
  lokal unter Windows 80, dort kommen die PDF-Tests ohne Pango dazu). Die
  rund 35 Tests, die von der nie abgeräumten Bestellung der Konvertierung
  lebten, sind umgebaut oder, wo abgedeckt, entfernt (§8, „Kein Test nimmt
  ‚irgendeinen‘ Beleg“). Übrig sind vor allem:
  - feste Belegnummern der Sandbox (`EA-2026-00002`, `BEST-2026-00007`,
    `AR-2026-00002`, `VA-2026-00027`),
  - „irgendein“ Beleg, den es auf einer leeren Datenbank nie gibt, weil der
    Test alphabetisch vor allen anderen läuft (`test_ab_pdf_frei_haus`,
    „kein Lieferant vorhanden“ in `test_auskunft`, `test_confirmation_linking`,
    `test_purchase_order_mark_ordered`),
  - leere Lagerlisten: `test_freight_to_warehouse`, `test_warehouse_outgoing`,
    `test_warehouse_incoming*`, `test_print_file_selection`.

  Mit `_testdaten` umbauen wie die Altlasten (§8).
- Playwright-E2E für wenige Kernabläufe (Anmelden, Angebot anlegen und
  freigeben, PDF)

---

## 11. UI-Referenz

**Navigation (Sidebar):** Dashboard · Verkauf (Anfragen/Angebote/Auftragsbestätigungen) ·
Einkauf (Anfragen/Bestellungen) · Produktionsplan · Stammdaten (Kunden/Lieferanten/Produkte/Muster) ·
Lager · Logistik · Buchhaltung (Rechnungen/Provisionsliste) · Einstellungen

**Tabs:**
- Lager: Wareneingang · Kommissionierung · Warenausgang
- Logistik: Pickliste · Lagerbestand · Fracht · Lieferschein
- Buchhaltung: Ausgangsrechnungen · Eingangsrechnungen · Rechnungskorrekturen · Mahnwesen · DATEV-Export
- Geschäftsregeln: Preiskalkulation · Gewichtsberechnung · Einkauf · Transport ·
  Nummernkreise · DATEV
- Einstellungen: Profil · Unternehmen · Produkt · E-Mail (Anlagen · Signaturen · Mailserver) · Geschäftsregeln ·
  Mitarbeiter* · Datenbank* · Produkt-Templates* (*= admin-only)

**Markenfarbe:** `#86154B` (Bordeaux/Violett) — für aktive Nav-Zustände und Akzente.
In Tailwind `primary` (`bg-primary`, `text-primary`, `bg-primary/10`), in
`App.css` `var(--brand)` (§7, „`App.css` steht hinter Tailwind“).

**Vokabular UI ↔ Code** (Stand 2026-08-15). Die UI-Begriffe sind bewusst andere als
die Bezeichner im Code; beim Ändern von Anzeigetexten nie den technischen Wert
mitziehen:

| UI-Begriff | im Code |
|---|---|
| Produkt | `articles` / `article_name` |
| Artikel | Variante: `variants`, `variant_number`, `variant_id` |
| Pickliste | `packing_items`, `for_packlist`, `PacklistTab.js` |
| Kommissionierung | Status `in_verpackung`, Tab-Key `packing`, `VerpackungTab.js` |
| Kommissioniert (Warenausgang) | Status `packed` |
| Druckdaten (Kunden-Tab) | `documents` / `customer_files` |
| Klischeekosten pro Farbe | `cliche_costs` (× `cliche_multiplier`) |
| Lagerware | `stock_articles` (Stammsatz) bzw. `is_stock_item` (Angebotsposition) |
| Festpreis | `price_per_1000` am Lagerartikel — VK, im Angebot überschreibbar |

Verbformen im Lager-/Logistikprozess bleiben bewusst beim alten Wort: Status
„Wird verpackt", Spalte „Verpackt/Prod.", Badge „JETZT VERPACKEN", „Stk. verpackt".
Ebenso „Verpackungstyp" — das meint das Packmittel, nicht den Arbeitsschritt.
