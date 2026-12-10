# PRD — Änderungs- und Feature-Log

Jedes Feature und jeder Bugfix steht hier mit Datum, Ursache, Lösung,
betroffenen Dateien und Verifikation. **Vor größeren Änderungen den
passenden Eintrag lesen** — oft ist ein Problem dort schon analysiert
oder eine Entscheidung begründet.

Diese Datei ist das **Inhaltsverzeichnis**. Die Einträge selbst liegen
monatsweise unter `memory/prd/`; als eine Datei war das Log mit über
6000 Zeilen nicht mehr am Stück lesbar.

**So findet man einen Eintrag:** unten den Titel suchen, dann in der
Monatsdatei danach greppen und nur diesen Abschnitt lesen. August und
September sind mit rund 260 bzw. 190 KB immer noch zu groß, um sie
ganz zu lesen.

**Einen neuen Eintrag anlegen:** unten an die Datei des laufenden Monats
anhängen (`memory/prd/JJJJ-MM.md`, notfalls neu anlegen) und hier eine
Zeile ergänzen. Format unverändert lassen: Überschrift mit Titel und
Datum, dann Problem, Fix, betroffene Dateien, Verifikation.

| Datei | Einträge | Zeitraum |
|---|---|---|
| [2026-02.md](prd/2026-02.md) | 19 | Februar 2026 |
| [2026-03.md](prd/2026-03.md) | 12 | März 2026 |
| [2026-04.md](prd/2026-04.md) | 73 | April 2026 |
| [2026-08.md](prd/2026-08.md) | 68 | August 2026 |
| [2026-09.md](prd/2026-09.md) | 170 | September 2026 |
| [vorgeschichte.md](prd/vorgeschichte.md) | — | Rahmenkapitel, Altbestand |

> Die Reihenfolge folgt jetzt dem Datum. In der alten Fassung standen
> zwei Blöcke aus Februar 2026 **hinter** späteren Einträgen — beim
> Umzug nach Monat hat sich das von selbst erledigt.

---

## Dezember 2026

Datei: [`memory/prd/2026-12.md`](prd/2026-12.md)

- Status: eine Pille je Beleg – 2026-12-01
- Zwei Scrollbalken bei langen Produkt-Templates – 2026-12-01
- Suchlisten der Anfrage: nur eine offen – 2026-12-01
- Eigenes Postfach: Versand per SMTP – 2026-12-01
- Mail-Signaturen pflegbar – 2026-12-02
- Signaturen: eigenes HTML – 2026-12-02
- Ordner: mehrere Belege verschieben, Regel nach Status/Vorgang, ausblenden – 2026-12-02
- Seitenleiste auf schmalen Bildschirmen als Overlay – 2026-12-02
- Seiten auf schmalen Bildschirmen: Kopf, Reiter und Tabellen – 2026-12-03
- Kürzel-Kreis unsichtbar: App.css überschrieb Tailwind-Farbvariablen – 2026-12-03
- Dialoge auf schmalen Bildschirmen – 2026-12-03
- Overlays der Dialoge beginnen nicht mehr 24 px zu tief – 2026-12-03
- Dashboards je Bereich: Überblick, Verkauf, Einkauf, Buchhaltung, Lager & Logistik – 2026-12-02
- Demodaten: vorführbarer Bestand über Skript und DB-Reset, an main angeglichen (Preis je Kombination, Freigabe, Klischee-EK, AB je Angebot) – 2026-12-03
- Glocke im Kopf: dringende Aufgaben aus den Dashboards – 2026-12-03
- Prüfskripte: Lager-Belege ohne Fund, Frei Haus in der Anleitung – 2026-12-03
- Dashboards: Kennzahlen oben, Aufgaben als Leiste, mehr Kennzahlen je Bereich – 2026-12-03
- Kalkulation im Einkauf: Maße aus dem Dialog kommen bei Make an, der Dialog merkt sich die Anpassungen – 2026-12-04
- Statusfarben: jedes Wort mit eigenem Aussehen, Logistik im selben System – 2026-12-04
- Einkaufsanfrage-Mail: Template-Felder mit Feldnamen, übersetzbar, Zahlenfeld mit Einheit – 2026-12-04
- Einkaufsanfrage-Mail: Maßzeile nur mit Zahlen, Legende darunter – 2026-12-04
- Belege: Briefaufbau nach DIN 5008, Maße in einer Zeile, Bezeichnung abschaltbar auch im PDF, Kopfblock ohne Fax – 2026-12-09
- Versand-Dialoge: eine gemeinsame, größere Breite und höhere Vorschau – 2026-12-09
- Auswahlfelder: gewählter Wert wieder lesbar (Geschäftsregeln, Gewichtsformel, Vorlagen, Zahlungsbedingungen) – 2026-12-09
- Geschäftsregeln: Reiter „Einheiten“ entfernt (Einstellungen ohne Wirkung) – 2026-12-09
- Musterlager überarbeitet: Maße, Spalten, Sortierung, Filter, Bewegungen – 2026-12-09
- Rechnung aus einem Vorgang: ein Baustein statt fünf Kopien (Umbau ohne Verhaltensänderung) – 2026-12-09
- Automatische Rechnung beim Warenausgang: Skonto, Template-Werte, Lieferschein-Nr., „Bestellt am“, Bestellmenge – 2026-12-09
- Automatische Rechnung wie aus dem Lieferschein; Lieferort ohne „None None“; keine Schmückung auf Rechnungen – 2026-12-09
- Musterlager in Auskunft und Löschen (DSGVO): Muster in der Auskunft, Name geht beim Löschen, Skript für den Altbestand – 2026-12-09
- Angebot → Bestellung: die längste Funktion in benannte Schritte zerlegt (ohne Verhaltensänderung) – 2026-12-10
- Router aufgeteilt: Mahnwesen, Provisionen, Eingangsrechnungen und Produktionsplan in eigenen Dateien (reine Verschiebung) – 2026-12-10
- Demobestand-Tests: zwei Prüfungen rot in der Stunde nach Mitternacht (Kalendertag als Zeitpunkt gelesen) – 2026-12-10

## November 2026

Datei: [`memory/prd/2026-11.md`](prd/2026-11.md)

- Rechnungen: Daten als Datum, Kundenname an Storno und Schlussrechnung, Schlussrechnung mit Fracht, Klischee und Belegkopf – 2026-11-10
- Klischee in der Bestellung: Einkauf statt Kundenbetrag, Hinweis „Klischee EK prüfen“ – 2026-11-11
- Ersteller-Filter gemerkt für alle fünf Belegübersichten, Laufzettel-Knopf der Pickliste über den Logistik-Router – 2026-11-11
- Kunden-Artikelnummer je Kunde und Artikel gemerkt – 2026-11-11
- Angebot: der Artikel folgt der geänderten Spezifikation – 2026-11-12
- Bestellung und Einkaufsanfrage: der Artikel folgt der Spezifikation, Sperre bei Ware, Prüfskript – 2026-11-12
- Löschen abgesichert: AB nur ohne Folgebelege, Artikel und Produkt nur ohne Verweise, Produkt stilllegen – 2026-11-12
- Sicherung: Prüfsummen, Einstellungen, Meldung bei Fehlern, leerer Server – 2026-11-24
- Sicherung: Kopie nach Google Drive – 2026-11-24
- Kundenliste: E-Mail-Prüfung nur beim Speichern, Index auf `id`, Lager-Kunde gezielt, Datum der Interessenten, Lieferantenliste mit Kappung – 2026-11-24
- Kundenauswahl: schlanke, vollständige Liste, Kundennamen vom Server – 2026-11-24
- Kundenliste seitenweise: Tabelle, 50 je Seite, Suche und Namenssortierung am Server – 2026-11-24
- Produktauswahl und Artikelsuche ohne alle Artikel, Indizes auf Artikel-ID und -Nummer, neuer Artikel angehängt statt überschrieben – 2026-11-24
- Produktauswahl im Frontend: schlanke Liste, Artikel nur für das gewählte Produkt, Artikelsuche am Server – 2026-11-25
- Produktliste seitenweise: Tabelle, 50 je Seite, Suche am Server, Prüfskript für Produktgrößen – 2026-11-25
- Produkt speichern ohne Artikel, Artikel über die ID löschen – 2026-11-25
- Vertreter-Kürzel aus einer Funktion, Verkaufsanfragen zeigen „TOA“ statt „AE“ – 2026-11-25
- Interne Notizen an Verkaufs- und Einkaufsanfrage; Bestellung speichert interne Notizen; KW-Verschiebung nicht mehr auf dem Bestell-PDF – 2026-11-25
- Laufzettel „Betreuer“ mit demselben Kürzel wie die Spalte „Vertreter“ – 2026-11-25
- Mail der Einkaufsanfrage nennt die Verbundmaterialien – 2026-11-25
- Mail der Einkaufsanfrage: gemeinsame Zeilen einer Gruppe „Weitere Maße“ nur, wenn sie für alle gelten – 2026-11-25
- Einkaufsanfrage: Verbundmaterialien eingeben – 2026-11-25
- Mail der Einkaufsanfrage zeigt dem Lieferanten nie den Verkaufspreis; Bestellposition ohne EK nicht mit VK-Betrag – 2026-11-25
- Bestellimport in die Verkaufsanfrage: RPT-Preis nur aus dem Einkaufspreis – 2026-11-25
- Prüfskript für Bestellbeträge: `pruefe_bestellbetraege` – 2026-11-25
- Der Preis der letzten Bestellung wird nie zum Verkaufspreis – 2026-11-25
- Prüfskript: Angebote zum Einkaufspreis – `pruefe_ek_als_vk` – 2026-11-25
- Einkaufsanfrage → Angebot: Verkaufspreis statt Einkaufspreis, Sperre ohne VK, AB-PDF-Betrag – 2026-11-25
- Prüfskript: Angebote aus der Einkaufsanfrage zum Einkaufspreis – `pruefe_ea_angebote` – 2026-11-25
- Kein Angebot ohne Verkaufspreis – für jedes Angebot; Einkaufsanfrage springt ins neue Angebot – 2026-11-26
- Lagerware ohne Preis gesperrt wie jede Position; Verkaufsanfrage nach dem Bearbeiten auf die Anfrage – 2026-11-26
- Einkaufsanfrage: geänderter „Letzter Einkaufspreis“ bleibt und gilt für Mail und Bestellung – 2026-11-26
- Angebots-PDF: Liefertext frei oder unfrei nach den angebotenen Mengen – 2026-11-26
- Kundenreferenz an Verkaufsanfrage und Angebot; Interessent mit Anschrift – 2026-11-26
- Verkäufer am Angebot und an der AB (nicht mehr der Anleger) – 2026-11-26
- Angebots-PDF: Liefertext nach der Summe des Angebots – 2026-11-26
- Kundenreferenz auf Rechnung und Lieferschein ohne Laufzettel; Ansprechpartner in der Schnellanlage – 2026-11-26
- Absender der Mails: der versendende Mitarbeiter – 2026-11-26
- Fracht nach dem Warenwert des Auftrags: eine Regel für Angebot, AB und Rechnung – 2026-11-26
- Schlanke Mitarbeiterliste für alle Angemeldeten (`GET /users/lookup`) – 2026-11-26
- Laufzettel: „Betreuer“ ist der Verkäufer des Angebots – 2026-11-26
- Fracht nur auf der ersten Rechnung eines Auftrags – 2026-11-26
- Eine Auftragsbestätigung je Angebot – 2026-11-26
- Sammelbestellung: jede Position bekommt ihren Kunden – 2026-11-26
- Mehrfachauswahl: Klick auf den Text schaltet die eigene Position – 2026-11-26
- Meterware: Breite ohne Länge – 2026-11-26
- Alternativen in der Zeile der Hauptauswahl – 2026-11-27
- Freigabe einer Alternative: eine Regel für die Preiszeile – 2026-11-27
- Kalkulationsdialog: Kalkulationswerte getrennt von der Preiszeile – 2026-11-27
- Verkaufsanfrage: Kopfblock fünfspaltig mit Kundenreferenz – 2026-11-27
- Preis je Kombination: Material × Druck × Menge – 2026-11-27
- Preise: Preisbasis in der Überschrift, Schließen-Knopf der Kalkulation – 2026-11-27
- Firmenlogo und Firmenname in der App, Favicon – 2026-11-27
- Angebot: Kopfblock in einer Reihe mit Verkäufer und Kundenreferenz – 2026-11-27
- Notizvorlagen-Dialog: Schließen-Knopf rechts oben – 2026-11-27
- Schmücken in der Akzentfarbe – 2026-11-30
- Farbige Ränder: alte Randregeln aus App.css entfernt – 2026-11-30

## Oktober 2026

Datei: [`memory/prd/2026-10.md`](prd/2026-10.md)

- Einkaufsanfrage ohne Verkaufsanfrage: Staffelmengen und Bearbeiten – 2026-10-13
- Projektnummer auch für Einkaufsanfrage und Nachbestellung – 2026-10-13
- Vorgang als Statuspille, feinere Treppe vorne – 2026-10-13
- Produkthistorie: Artikel durchsuchbar wählen – 2026-10-12
- Arbeitsseiten ohne Einstellungsrecht: Nachschlagedaten lesbar, Seiten reißen nicht mehr ab – 2026-10-12
- Reiter „Artikel“ mit Suche und Template-Werten, Template lesbar für alle – 2026-10-12
- „Position hinzufügen“ mit Staffelmengen – 2026-10-12
- Schon bestellt: Angebot als Kopie neu bestellen – 2026-10-12
- Sammelangebot löschen gibt die Quellangebote frei – 2026-10-12
- Alt-Tests bringen AB, Bestellung und Produktionsplan selbst mit – 2026-10-12
- Bestellung nur als Entwurf löschbar, Sammelbestellung gibt ihre Quellen frei – 2026-10-12
- Einkaufsanfrage fragte zwei entfernte Endpunkte ab – 2026-10-12
- Angebot und AB folgen dem echten Bestellen – 2026-10-12
- Vorgangsstand neben jedem Beleg – 2026-10-12
- Gleicher Status, gleiche Farbe, gleiches Wort – 2026-10-12
- Ein Versand setzt den Beleg nicht mehr auf „versendet“ zurück (Audit-Befund #142) – 2026-10-12
- Transport-Automatik schickt auch Frei-Haus-Kombinationen – 2026-10-12
- Automatische Transportkalkulation rechnet wie der Dialog – 2026-10-07
- Transportkombinationen als gemeinsames Modul (JS ↔ Python) – 2026-10-07
- Produkt: Knopf „Neuen Artikel erstellen“ samt Dialog entfernt – 2026-10-12
- Artikelnummer frei wählbar, Doppelprüfung ohne Groß-/Kleinschreibung – 2026-10-12
- Neues Produkt ohne leeren „Standard“-Artikel – 2026-10-12
- Lagerbestand zeigt den Zulauf aus Nachbestellungen – 2026-10-12
- Produkthistorie: Reiter „Historie“ am Produkt – 2026-10-07
- Produkthistorie: Belegverlauf und Kennzahlen (Backend) – 2026-10-07
- Gutschrift auf eine nicht gezählte Rechnung zieht nichts ab – 2026-10-07
- Belegverlauf am Kunden mit echten Beträgen – 2026-10-07
- Reiter „Umsätze“ am Kunden neu – 2026-10-07
- Kundenumsatz nur mit Buchhaltungsrecht – 2026-10-07
- Kundenumsatz rechnet mit den echten Rechnungsbeträgen – 2026-10-07
- Gewicht schon bei der Auswahl im Dialog „Position hinzufügen“ – 2026-10-07
- Nach dem Löschen eines Artikels stand „Keine Artikel“ – 2026-10-07
- Artikelnummer im Produktstamm änderbar, nie doppelt – 2026-10-07
- „Position hinzufügen“ legt den Artikel an (eigener Endpunkt) – 2026-10-07
- Gewicht/1000 auch bei „Position hinzufügen“ und beim Bearbeiten – 2026-10-07
- „Position hinzufügen“ am Angebot mit Produkt-Template und Produktmaßen – 2026-10-07
- Lagerware: „Kein fester Lieferant“ statt leerer Option – 2026-10-13
- Nachproduktion übernimmt die Projektnummer – 2026-10-13
- Varianten der Einkaufsanfrage folgen geänderten Staffeln – 2026-10-13
- Lagerbestand: eine Bewegungszeile je Entnahme – 2026-10-13
- Vorgangsstufen „Angefragt“ und „Angebot in Arbeit“ heißen „Entwurf“ – 2026-10-13
- Kundendateien öffnen sich im neuen Tab – 2026-10-13
- Bestellung: Versanddatum und Liefertermin aus der Lieferzeit – 2026-10-13
- Bestellposition: „&check;“ statt Haken am Schmücken-Knopf – 2026-10-13
- Angebots- und AB-Mail: reines Anschreiben mit Anrede und Signatur – 2026-10-13
- Rechnungs-Mail: Anschreiben mit Markenname, Rückfrage-Satz und Firmen-Signatur – 2026-10-13
- Einkaufsanfrage und Bestellung: neue Texte, Anrede des Lieferanten, Einkaufssignatur mit Logo – 2026-10-13
- Lieferschein-PDF nach dem Muster: Kopfkästen, Spezifikation wie auf der AB, Kunden-Artikelnummer und Warennummer – 2026-10-20
- Mahnlauf je Kunde: ein Brief über alle überfälligen Rechnungen, ohne Mahngebühr – 2026-10-20
- Gutschrift-PDF nach dem Muster: Aufbau der Rechnung, drei Kästen, Liefermengen, Minus nur in der Anzeige – 2026-10-20
- Storno-Rechnung nach dem Muster: Kopf der Gutschrift, Bestellmenge je Position, hebt die Rechnung vollständig auf – 2026-10-20
- E-Rechnung gegen den Mustang-Validator: Profilkennung, XMP, BASIC-Schema, Storno ohne negativen Einzelpreis – 2026-10-21
- Rechnungs-Vorbelegung aus der AB: Postleitzahl der Lieferadresse fehlte – 2026-10-21
- Bestell-PDF: Kopf mit drei Kästen, Sprache des Lieferanten, RPT, Positionsnotiz, Kundennummer beim Lieferanten – 2026-10-21
- AB-PDF nach dem Muster: Lieferanschrift, drei Kästen, Hinweise und Konditionen, de/en/tr; Warennummer als Freitext – 2026-10-21
- Nettobetrag der Bestellung aus einer Stelle, Nachproduktion rechnet mit dem EK – 2026-10-21
- Laufzettel-PDF nach der Word-Vorlage: A4 hoch, schwarz-weiß, Betreuer, NK, SIP aus den Bestellungen – 2026-10-21
- Boxen je Lieferung im Produktionsplan, Pickliste-PDF nach dem Aufbau der Belege – 2026-10-21
- Angebots-PDF nach dem Muster: Bearbeiter, Brief, Block je Position mit Materialalternativen und Versandkosten je Stückzahl, keine Summen, Bedingungen auf Seite 2 – 2026-10-21
- Rechnungs-PDF nach dem Muster: drei Kästen, Bezeichnung aus den Feldern, Skonto-Block, Foliengewicht, Lieferanschrift; Referenz aus dem Laufzettel – 2026-10-22
- Artikelnummer unter dem Produktnamen statt in eigener Spalte, auf allen sieben Belegen – 2026-10-22
- Weitere Maße (Bodenfalte, Header, Seitentasche …) auf EN/TR-Belegen übersetzt – 2026-10-22
- Weitere Tools hinter dem Wawi-Caddy: Gast-Sites aus deploy/sites/, Netz wawi-proxy – 2026-10-22
- Kopfblock wie im Angebot auf Bestellung und Rechnung: Bearbeiter, Nummer, Datum, Durchwahl; keine Dopplung in den Kästen – 2026-10-25

---

## September 2026

Datei: [`memory/prd/2026-09.md`](prd/2026-09.md)

- Zahlen an die Make-Webhooks mit Komma – 2026-09-28
- PDF-Absturz bei Logo als Web-Adresse (WeasyPrint 70) – 2026-09-28
- Fünf Beobachtungen aus den vier Befunden behoben – 2026-09-28
- Vier Befunde aus dem Testumbau behoben – 2026-09-28
- Die 205 Altlasten der Testsuite abgebaut – 2026-09-28
- Backend-Pakete mit bekannten Lücken aktualisiert – 2026-09-28
- CI mit GitHub Actions – 2026-09-25
- Frontend-Tests mit Vitest – 2026-09-25
- Palettentest schrieb in eine fest verdrahtete Mongo – 2026-09-25
- Sucher gegen ungeschütztes `$regex` wieder grün (Nachtrag zu `c07af1d6`) – 2026-09-25
- Frontend baut mit Vite statt Create React App (Audit-Befund #58) – 2026-09-25
- Zweiter Testordner `tests/` im Wurzelverzeichnis aufgelöst – 2026-09-25
- Produktionsplan-Routen nur noch im Einkauf, Suche für Einkäufer freigegeben – 2026-09-25
- Die fünf Ordnerverwaltungen zusammengelegt (Backlog) – 2026-09-25
- Dashboard meldet einen Ladefehler – 2026-09-25
- Mitarbeiter löschen erfasst den Namen im Freitext – 2026-09-25
- Auskunft über Handelsvertreter nennt die betreuten Kunden – 2026-09-25
- Kundendateien speichern nur noch die Nutzer-ID (Rest aus Audit-Befund #90) – 2026-09-25
- AUDIT.md nachgeführt und versioniert – 2026-09-25
- Halbfertige Übersetzung der Verkaufsanfrage entfernt (Backlog) – 2026-09-25
- Handelsvertreter am Kunden als ID statt als Name (Rest aus Audit-Befund #85) – 2026-09-25
- Impressum und Datenschutzerklärung nennen den Betreiber (Audit-Befund #121) – 2026-09-25
- Versandprotokoll bekommt eine einstellbare Löschfrist (Audit-Befund #120) – 2026-09-25
- Caddy-Zugriffslog ohne Token, Caddy schreibgeschützt (Audit-Befunde #79 und #106, Rest) – 2026-09-25
- Start und Ende über `lifespan` statt `@app.on_event` – 2026-09-25
- Anleitungen empfehlen kein Passwort mehr auf der Kommandozeile (Audit-Befund #107, Nachtrag) – 2026-09-25
- Backend meldet sich nicht mehr als Mongo-Administrator an (Audit-Befund #119) – 2026-09-25
- Container gehärtet, Backend-Image ohne Compiler und curl (Audit-Befund #106) – 2026-09-25
- Längen- und Tiefengrenze für jeden JSON-Rumpf (Audit-Befund #92, Rest) – 2026-09-25
- „Kunde inaktiv“ sperrt Neuanlage und Mailversand (Audit-Befund #95) – 2026-09-25
- Dashboard zeigt Kennzahlen nur mit Leserecht (Audit-Befund #131) – 2026-09-25
- Lagerpositionen trugen den Namen statt der Nutzer-ID (Audit-Befund #141) – 2026-09-25
- Tote Felder aus der Dashboard-Antwort entfernt (Audit-Befund #132) – 2026-09-25
- Wiederherstellungsprobe räumt ihre Kopie ab (Audit-Befund #135) – 2026-09-25
- Datenbankpasswort nicht mehr in der Prozessliste (Audit-Befund #107) – 2026-09-25
- Mitarbeiter-Löschung erfasst Altbelege (Audit-Befund #90) – 2026-09-25
- Handelsvertreter werden nicht mehr hart gelöscht (Audit-Befund #85) – 2026-09-25
- Validierungsfehler kommen als lesbarer Text im Toast an – 2026-09-25
- Alte Fehlermeldungs-Tests an die Log-Regel von #113 angepasst (Audit-Befund #113, Nachtrag) – 2026-09-25
- Keine Adminrechte per Datenbank-Einzeiler mehr in der Doku (Audit-Befund #134) – 2026-09-25
- Ladefehler von Auswahllisten werden gemeldet (Audit-Befund #138) – 2026-09-25
- Kein Token und keine Stammdaten mehr in der Browser-Konsole (Audit-Befund #114) – 2026-09-25
- API-Doku nur mit API_DOCS=1 (Audit-Befund #105) – 2026-09-25
- Sicherheits-Header auch ohne Caddy (Audit-Befund #108) – 2026-09-25
- Kein Passwort für einen gelöschten Zugang (Audit-Befund #118) – 2026-09-25
- WeasyPrint 66 → 68.1, Ressourcen nur noch über URLFetcher (Audit-Befund #51) – 2026-09-25
- lxml 6.1.3, urllib3 2.8.0, requests 2.34.2 (Audit-Befunde #55, #56) – 2026-09-25
- Firmenlogo serverseitig geprüft, Pillow 12.3 (Audit-Befunde #111, #52) – 2026-09-25
- PyJWT 2.10.1 → 2.15.0 (Audit-Befund #53) – 2026-09-25
- Typ einer Kundendatei aus der Endung, nicht vom Browser (Audit-Befund #109) – 2026-09-25
- Keine stillen Fehler beim Laden der Templates (Audit-Befund #137) – 2026-09-25
- Keine Empfängeradressen und Webhook-Antworten im Log (Audit-Befund #113) – 2026-09-25
- Schmückungen und Alt-Produktionsplan in Auskunft und Löschen (Audit-Befund #117) – 2026-09-25
- Auskunft ohne Daten Dritter: Mitarbeiter und Provision (Audit-Befunde #115, #116) – 2026-09-25
- Duplikaterkennung: Regel wie im Server, Import vollständig, Dezimalkomma (Audit-Befund #123, Nachtrag) – 2026-09-25
- Duplikaterkennung: Browser und Server rechnen Zeichen für Zeichen gleich (Audit-Befund #123) – 2026-09-25
- E-Mail-Anlagen: klare Absage statt Serverfehler (Audit-Befund #112) – 2026-09-25
- Bedingte Felder: Maske und PDF entscheiden gleich (Audit-Befund #124) – 2026-09-25
- Empfängeradressen überleben die Löschung nicht mehr (Audit-Befund #83) – 2026-09-25
- Frachtdokumente gehen mit der Fracht, Dateien nur aus der Ablage (Audit-Befunde #84, #110) – 2026-09-25
- Neue Lieferadresse läuft durch das Adressmodell (Audit-Befund #127) – 2026-09-25
- Hintergrund-Worker endet vor der Datenbankverbindung (Audit-Befund #125) – 2026-09-25
- Neue Passwörter höchstens 72 Byte (Audit-Befund #102) – 2026-09-25
- Sammellöschung läuft unter dem Recht „Löschen“ (Audit-Befund #100) – 2026-09-25
- Login-Bremse glaubt X-Forwarded-For nicht mehr blind (Audit-Befund #98) – 2026-09-25
- Download-Token gilt nur noch zum Abrufen (Audit-Befund #97) – 2026-09-25
- Lagerbestand zeigte dieselbe Ware in zwei Zeilen – 2026-09-25
- Übergabe geplanter Auslagerungen respektiert eine aufgehobene Planung (Audit-Befund #129) – 2026-09-25
- Belegnummern tragen das deutsche Kalenderjahr (Audit-Befund #126) – 2026-09-25
- Abgelehnte Versuche verbrauchen keine Belegnummer mehr (Audit-Befund #122) – 2026-09-25
- Anmeldeprotokoll (Audit-Befund #79) – 2026-09-25
- bcrypt im Threadpool, Anmeldungen halten den Server nicht mehr an (Audit-Befund #99) – 2026-09-25
- Uploads begrenzt gelesen und am Inhalt erkannt, Rumpfgrößen je Pfad (Audit-Befunde #91, #92) – 2026-09-25
- Werte vor dem Schreiben geprüft, Anfragen-Übersichten fallen nicht mehr aus (Audit-Befund #76) – 2026-09-25
- Beleg-PDFs nur noch im Speicher (Audit-Befund #103) – 2026-09-25
- Belege führen `created_at` als Datum, Übersichten sortieren richtig (Audit-Befund #88) – 2026-09-25
- Je E-Mail-Adresse genau ein Zugang (Audit-Befund #101) – 2026-09-25
- Versandbremse und Schutz vor Doppelversand (Audit-Befund #94) – 2026-09-25
- Transporttabelle im Angebots-PDF escaped (Audit-Befund #74) – 2026-09-25
- Gespeicherte Stammdaten escaped im Mail-HTML (Audit-Befund #72) – 2026-09-25
- Gescheiterte Auslagerung bucht den Bestand zurück (Audit-Befund #128) – 2026-09-25
- Firmenkunden in Mahnwesen und Provision mit Firmennamen (Audit-Befund #130) – 2026-09-24
- NaN, Infinity und negative Beträge abgewiesen (Audit-Befund #77) – 2026-09-24
- Ausgeschiedene Mitarbeiter keine internen Empfänger mehr (Audit-Befund #93) – 2026-09-24
- Einkaufsanfrage-Mail nur an einen Lieferanten, serverseitig (Audit-Befund #140) – 2026-09-24
- Status als feste Werte, Lagerware nicht per PUT verschiebbar (Audit-Befund #78) – 2026-09-24
- Keine zweite AB und keine zweite Logistikposition bei gleichzeitigen Klicks (Audit-Befund #87) – 2026-09-24
- Mongo-Operatoren über Umwege abgefangen, Sucher verfolgt den Datenfluss (Audit-Befund #75) – 2026-09-24
- Keine Source Maps im Frontend-Image (Audit-Befund #70) – 2026-09-24
- Kontosperre je Herkunft, kein Aussperr-Werkzeug mehr (Audit-Befund #82) – 2026-09-24
- Passwortwechsel gebremst wie der Login (Audit-Befund #81) – 2026-09-24
- Dev-Stack verschickt keine echte Post (Audit-Befund #71) – 2026-09-24
- Auto-Rechnung zu einer Fracht ohne Kunde (Audit-Befund #139) – 2026-09-24
- Passwortwechsel beendet alle Sitzungen (Audit-Befund #80) – 2026-09-24
- Abweichungs-Mail baut der Server, kein Quelltext mehr beim Kunden (Audit-Befund #73) – 2026-09-24
- Muster werden genau einmal gebucht (Audit-Befund #86) – 2026-09-24
- Gutschrift verrechnen tilgt die Rechnung, nur beim eigenen Kunden (Audit-Befund #89) – 2026-09-24
- Bestandskorrektur nur auf den gesehenen Stand (Audit-Befund #69) – 2026-09-24
- Zahlungen nur auf zahlbare Rechnungen und nur einmal (Audit-Befund #68) – 2026-09-24
- Rechnungs-Mail escaped Freitext und Kundennamen (Audit-Befund #65) – 2026-09-24
- Lagerware aus der AB geht nur einmal aus dem Lager (Audit-Befund #62) – 2026-09-24
- Dieselbe Ware nur in einer Fracht (Audit-Befund #64) – 2026-09-24
- Rechnungen aus versandter Ware bepreisen je Position (Audit-Befund #67) – 2026-09-24
- FastAPI, Starlette und python-multipart gehoben (Audit-Befund #96, erreichbarer Teil) – 2026-09-24
- Lieferscheinnummer aus dem Zähler (Audit-Befund #66) – 2026-09-24
- Vorkasse nur noch über den eigenen Weg (Audit-Befund #60) – 2026-09-24
- Je Fracht höchstens eine Ausgangsrechnung (Audit-Befund #63) – 2026-09-24
- Bestellung speichern löscht den Wareneingang nicht mehr (Audit-Befund #61) – 2026-09-24
- Angebot und Auftragsbestätigung rechnen die Fracht mit – 2026-09-18
- Die Frachtkosten werden berechnet – 2026-09-18
- Die Rechnung behält den Bezug zum Vorgang – 2026-09-18
- Löschen räumt die Verweise auf die Rechnung ab – 2026-09-18
- Die Rechnung aus dem Warenausgang war da — nur nicht zu sehen – 2026-09-18
- Der Rechnungsbetrag kam nicht aus dem Vorgang – 2026-09-18
- Laufzettel zieht mehr aus dem Kundenstamm – 2026-09-17
- Der Laufzettel begleitet den Vorgang – 2026-09-17
- Versandprotokoll zeigt eine Zeile je Mail – 2026-09-17
- Mehrere Empfänger in einer Mail, gruppiert je Firma – 2026-09-17
- Testzugang kommt aus der Umgebung – 2026-09-17
- Aufräumen: tote Dateien, native Dialoge, Abhängigkeiten – 2026-09-16
- PRD nach Monaten aufgeteilt – 2026-09-16
- CLAUDE.md gegen den Code-Stand abgeglichen – 2026-09-16
- Empfänger und Versandprotokoll (Audit-Befund #7, zweite Hälfte) – 2026-09-10
- Die Server-Anleitung führte in die Irre (Nacharbeit zu #37 und #35) – 2026-09-10
- Der Reset schont gebuchte Belege und räumt vollständig auf (Audit-Befund #18, Teil) – 2026-09-10
- Löschen heißt pseudonymisieren (Audit-Befund #18, Kern) – 2026-09-10
- ESLint gehoben und Build-Stage auf Node 22 (Audit-Befunde #58 teilweise, #59) – 2026-09-10
- MongoDB 8.0 und der passende Treiber (Audit-Befund #59) – 2026-09-10
- Secrets aus Historie und Arbeitsbaum (Audit-Befund #2) – 2026-09-10
- Registrierung nur noch durch Admins (Audit-Befund #1) – 2026-09-09
- PostHog und Google Fonts raus (Audit-Befund #19) – 2026-09-09
- Dev-Compose entschärft, tote Prod-Datei entfernt (Audit-Befund #21) – 2026-09-09
- CORS kommt aus der Umgebung statt aus dem Code (Audit-Befund #24) – 2026-09-09
- Login gebremst, Zeitorakel geschlossen (Audit-Befund #23) – 2026-09-09
- Rechte werden serverseitig geprüft (Audit-Befund #3) – 2026-09-09
- Integrationslauf gegen Docker: IP-Sperre entschärft (Nachtrag zu #23) – 2026-09-09
- Feldfilter für die PUT-Endpunkte (Audit-Befund #4) – 2026-09-09
- PDFs holen keine Ressourcen mehr, Nutzertexte werden escaped (Audit-Befund #5) – 2026-09-09
- Lagerentnahme wird atomar (Audit-Befund #6) – 2026-09-09
- E-Mail-Versand abgesichert (Audit-Befund #7, teilweise) – 2026-09-09
- Datei-Uploads geprüft (Audit-Befund #8) – 2026-09-09
- Downloads mit kurzlebigem Token statt Anmelde-Token in der URL (Audit-Befund #9) – 2026-09-09
- Webhook-URLs aus Code und Bundle entfernt (Audit-Befund #2, Codeseite) – 2026-09-09
- Konfiguration nur noch für Admins, mit Prüfung (Audit-Befund #11) – 2026-09-09
- Statuswächter im Verkauf (Audit-Befund #12) – 2026-09-09
- Statuswächter bei den Rechnungen (Audit-Befund #13) – 2026-09-09
- Wareneingang schreibt positionsweise (Audit-Befund #14) – 2026-09-09
- Sammelbelege reservieren ihre Quellen (Audit-Befund #15) – 2026-09-09
- Ein gescheiterter Mailversand ist ein Fehler (Audit-Befund #16) – 2026-09-09
- Destruktive Endpunkte haengen an einem Recht (Audit-Befund #10) – 2026-09-09
- Der letzte Admin laesst sich nicht entfernen (Audit-Befund #22) – 2026-09-09
- Security-Header am Reverse Proxy (Audit-Befund #25) – 2026-09-09
- Suchbegriffe sind Text, kein Regex (Audit-Befund #27) – 2026-09-09
- Dateinamen aus Belegnummern (Audit-Befund #28) – 2026-09-09
- Der Formel-Evaluator hat Grenzen (Audit-Befund #29) – 2026-09-09
- Ordner sind privat, auch beim Zuordnen (Audit-Befund #30) – 2026-09-09
- Skonto gehört zur Zahlung, nicht zur Rechnung (Audit-Befund #31) – 2026-09-09
- Der Zähler-Index ist eine Startbedingung (Audit-Befund #40) – 2026-09-09
- Der Hintergrund-Worker wird festgehalten (Audit-Befund #44) – 2026-09-09
- Content-Disposition und die falsche Reset-Sammlung (Audit-Befunde #45, #47) – 2026-09-09
- Nummer erst nach der Prüfung, keine 500er auf leeren Feldern (Audit-Befunde #42, #43) – 2026-09-09
- Fehlermeldungen und das Vertreterfeld (Audit-Befunde #46, #48) – 2026-09-09
- Erzeugte PDFs bleiben nicht liegen (Audit-Befund #34) – 2026-09-09
- Ein abgelaufener Token meldet ab (Audit-Befund #36) – 2026-09-09
- Der Ordner-Klick schickt nur den Ordner (Audit-Befund #38) – 2026-09-09
- Fehler werden nicht mehr verschluckt (Audit-Befund #33) – 2026-09-09
- Erst markieren, dann anlegen (Audit-Befund #32) – 2026-09-09
- IDs aus einem dict-Rumpf sind Text, kein Suchausdruck (Audit-Befund #26) – 2026-09-09
- Eine gekappte Liste ist nicht mehr still (Audit-Befund #20) – 2026-09-09
- Ein Betrag je Beleg (Audit-Befund #17) – 2026-09-09
- Auskunft nach Art. 15 DSGVO (Audit-Befund #39) – 2026-09-09
- Am Beleg steht die Nutzer-ID (Audit-Befund #35) – 2026-09-09
- Gekappte Übersichten (Audit-Befund #41) – 2026-09-09
- Sicherung von Datenbank und Uploads (Audit-Befund #37) – 2026-09-09

## August 2026

Datei: [`memory/prd/2026-08.md`](prd/2026-08.md)

- Sortierbare Tabellen in Buchhaltung und Lager – 2026-08-20
- Toter nginx-Service entfernt, Server-Anleitung um Update und Migrationen ergänzt – 2026-08-20
- Sortierbare Übersichten, „Bestellt"-Knopf, FIFO-Reihenfolge, freigegebene Menge – 2026-08-19
- PDFs im neuen Tab, aufklappbare Lager-Bewegungen, Feinschliff – 2026-08-19
- Auftragsbestätigung: Bindung an Bestellung *und* Angebot – 2026-08-19
- Sammelangebot: mehrere Angebote zusammenführen – 2026-08-19
- Herkunftskunde der Lagerware – 2026-08-19
- Lagerware in gemischten Angeboten: AB-Lücke und Fehlmenge – 2026-08-18
- Freigegebene Menge, Positionsnummern und Artikelnummer – FIX 2026-08-18
- Artikelnummer im UI, Lagerware-Badge, Auslager-Dialog und Lager-Bewegungen – 2026-08-18
- Einkaufsanfrage ließ sich nie speichern (color_count als Zahl) – FIX 2026-08-17
- Einkaufsanfrage-Nummern: `EINK-…` an `numbering.py` vorbei – FIX 2026-08-17
- Ansprechpartner: Name und Funktion waren unsichtbar – FIX 2026-08-17
- Belegnummern: keine Wiederverwendung nach dem Löschen – 2026-08-17
- Auslagern schlug mit 500 fehl, nachdem der Bestand entnommen war – FIX 2026-08-17
- Auslagern: Grenze der bestellten Menge abgesichert – 2026-08-17
- Auslagern: Beleg-Bezug zuerst, Buchung je Entnahme – 2026-08-17
- Auslager-Knopf sperrt sich, wenn nichts mehr offen ist – 2026-08-17
- Nachbestellen erzeugt direkt eine Bestellung – 2026-08-17
- Bestellung aus „Nachbestellen" ließ sich nicht speichern (422) – FIX 2026-08-17
- Einkaufsanfrage fürs Lager direkt bestellbar – 2026-08-17
- Lagerware: Stammsätze, Warnungen und Verkauf aus dem Lager – 2026-08-16
- Wording-Anpassung: fünf Begriffe im UI und auf den Belegen – COMPLETED 2026-08-15
- Eingangsrechnung: Artikelnummer und Bestellnummer in der Positionstabelle – COMPLETED 2026-08-15
- Druckdaten beim E-Mail-Versand einzeln auswählbar – COMPLETED 2026-08-15
- Druckdaten-Auswahl: freie E-Mail-Adresse zeigte keine Dateien – FIX 2026-08-15
- Druckdaten-Auswahl: immer alle Dateien sichtbar, mehrere Postfächer je Lieferant – 2026-08-15
- Suchfeld für die Lieferantenauswahl im Versand-Dialog – 2026-08-15
- Suchfeld auch in Bestell- und Angebots-/AB-Versand – 2026-08-15
- Angebot direkt anlegen, ohne vorherige Anfrage – COMPLETED 2026-08-14
- Angebot duplizieren – COMPLETED 2026-08-14
- Muster: Löschen wird zweistufig, Filter nach Bestellung – COMPLETED 2026-08-14
- Bugfix: Druck stand im Produktionsplan als „Beidseitig", obwohl falsch – COMPLETED 2026-08-12
- Nachtrag: Farbanzahl in PDF und Rechnung an die Einstellungen angeglichen – COMPLETED 2026-08-12
- Geplante Auslagerungen bleiben bis kurz vor dem Termin im Lagerbestand – COMPLETED 2026-08-12
- Eingangsrechnung: Klischeekosten in den Positionen, Positionsabgleich entfernt – COMPLETED 2026-08-12
- E-Rechnung auf ZUGFeRD reduziert + DATEV-Export – COMPLETED 2026-08-12
- Das eigene Lager ist von Anfang an da – Checkbox entfernt – COMPLETED 2026-08-12
- Server-Deployment für die Kundenpräsentation – COMPLETED 2026-08-12
- Erstes Server-Deployment: drei Fallstricke live behoben – COMPLETED 2026-08-12
- Lagerbestand: Zählweise vereinheitlicht, Tab auf den Aggregations-Endpunkt umgestellt, tote Bestands-Collections entfernt – COMPLETED 2026-08-11
- Packlisten-Split mit Grund „Muster" bucht jetzt ins Musterlager – COMPLETED 2026-08-11 · ⚠️ SUPERSEDED am selben Tag (siehe nächster Eintrag: „Muster" ist kein Split-Grund mehr, sondern eine eigene Aktion)
- Musterbuchung aus der Packliste als eigene Aktion statt Split-Grund – COMPLETED 2026-08-11
- Dev-Backend im Container lädt Änderungen selbst nach (--reload) – COMPLETED 2026-08-11
- Musterbuchung ließ „Stk. verpackt" stehen – verpackte Menge überstieg die Gesamtmenge – COMPLETED 2026-08-11
- Packliste: Teilmengen über eigene Buttons statt über das Split-Modal – COMPLETED 2026-08-11
- Lagerware und erledigte Positionen aus der Packliste ausblenden + Bestandskorrektur – COMPLETED 2026-08-11
- Lagerbestand: Auslagerung zur KW planen – COMPLETED 2026-08-11
- Bugfix: „Schmückung zurücksetzen" reagierte nicht (z-index) – COMPLETED 2026-08-10
- Feature: Echte E-Mail-Vorschau für Angebot, AB und Bestellung – COMPLETED 2026-08-10
- Feature: Klischee-Faktor je Farbanzahl – COMPLETED 2026-08-10
- Bugfix: Klischee-Faktor griff nicht — Anfrage-Ansichten – COMPLETED 2026-08-10
- Bugfix: Farbanzahl-Änderung in Einkauf/Anfragen wurde nicht übernommen – COMPLETED 2026-08-10
- Feature: Positions-Dateien mit Anzeigenamen in zentraler Kundenablage – COMPLETED 2026-08-10
- Bugfix: Druckmotiv und Materialoptik gingen bei Einkaufsanfrage → Angebot verloren – COMPLETED 2026-08-10
- Bugfix: Auftragsbestätigung zeigte Einkaufs- statt Angebotspreis – COMPLETED 2026-08-10
- Feature: Anhänge beim RPT-Import aus Bestellungen übernehmen – COMPLETED 2026-08-10
- Bugfix: Positions-Anhänge verloren beim Speichern der Verkaufsanfrage ihre Datei-Referenz – COMPLETED 2026-08-10
- Feature: Musterlager unter Stammdaten → Muster – COMPLETED 2026-08-09
- Feature: Gewichtsformel & Längenzuschläge direkt in der Produktmaske wählen – COMPLETED 2026-08-09
- Bugfix: Transportrechner rechnete nicht – fehlende Abhängigkeit httpx – COMPLETED 2026-08-09
- Feature: „Schmücken" auch für Produkt-Template-Felder – COMPLETED 2026-08-09
- Feature: Mehrfachauswahl im Ersteller-Filter (5 Listen) – COMPLETED 2026-08-06
- Bugfix: Produktionsplan zeigt neue Lieferung erst nach manuellem Aktualisieren – COMPLETED 2026-08-06
- Feature: Lieferungs-Notiz für das Lager + Aufräumen der Aktionen-Spalte – COMPLETED 2026-08-06
- Bugfix: Teillieferung ließ die Bestellung doppelt im Produktionsplan erscheinen – COMPLETED 2026-08-06
- Infrastruktur: Docker-Setup wieder lauffähig – COMPLETED 2026-08-06
- Bugfix: Datenbank-Reset schlug fehl (obsolete Unique-Indizes) – COMPLETED 2026-08-06

## April 2026

Datei: [`memory/prd/2026-04.md`](prd/2026-04.md)

- Bugfix: Template-Inhalte beim PO-Import in Verkaufsanfrage übernehmen – COMPLETED 2026-04-25
- UX: Material/Druck immer aktiv & Eigenschaften-Subsection ausgeblendet – COMPLETED 2026-04-25
- Major: Komplette Bereinigung Legacy-Produkteigenschaften (Option a) – COMPLETED 2026-04-25
- UX: Drei kleine UI-Anpassungen – COMPLETED 2026-04-25
- UX: Produkt-Templates – „Deaktivieren"-Button entfernt – COMPLETED 2026-04-25
- UX: Tooltip am Auto-Gewicht-Feld – COMPLETED 2026-04-25
- Bugfix: Gewichtsberechnung in Verkaufsanfrage – COMPLETED 2026-04-25
- 131. Code-Quality-Review Fixes (Critical Security) - DONE 2026-04-24
- 132. Index-as-Key Cleanup (Data Integrity) - DONE 2026-04-24
- 133. Komponenten-Splits P2 (Maintainability) - DONE 2026-04-24
- 134. E-Rechnung (XRechnung + ZUGFeRD 2.0 Basic) - DONE 2026-04-24 [P1]
- 135. Download-Fix für Emergent Sandbox-Iframe - DONE 2026-04-24
- Bugfix: Produkt-Templates FieldEditor Crash – COMPLETED 2026-04-24
- 121. Produktionsplan: Template-Werte sichtbar in Position - DONE 2026-04-23
- 122. Angebots-Freigabe: Template-Alternativen-Auflösung - DONE 2026-04-23
- 123. Wareneingang + Produktionsplan: Template-Werte + Alternativen ausblenden - DONE 2026-04-23
- 124. Rest-Stellen: Rechnung / Laufzettel / Bestellung-AB PDFs / Template-Werte - DONE 2026-04-23
- 125. Maße/Gewicht-Block immer sichtbar auf Detailseiten - DONE 2026-04-23
- 126. Edit-Modus Bestellung + AB: DynamicFormRenderer für Template - DONE 2026-04-23
- 127. Änderungs-Historie (Audit-Log) für AB + Bestellungen - DONE 2026-04-23
- 128. Produkt-Template: Übersetzungen (EN/TR) für Dropdown-Optionen - DONE 2026-04-23
- 129. Produkt-Template: Interner Wert automatisch aus Label - DONE 2026-04-23
- 130. Emails auf dynamische Template-Values umgestellt - DONE 2026-04-23
- 118. Edit-Modus Einkaufsanfrage: Template-Werte editierbar - DONE 2026-04-22
- 119. PDF-Generierung: Template-Werte in Angebot/AB/Bestellung - DONE 2026-04-22
- 120. "Template duplizieren"-Button im Admin-UI - DONE 2026-04-22
- 113. Dynamischer Formular-Builder für Produkt-Templates - DONE 2026-04-19
- 114. Template-Propagation durch Quote/Order/Confirmation - DONE 2026-04-19
- 115. Template-Select Bug (leerer State) - DONE 2026-04-19
- 117. Produkt-Templates: Artikel-1:1-Bindung + Template-first Anfragen - DONE 2026-04-19
- 98. Bugfixes: Anhänge EA + Calculator Modal + EK in Bestellungen - DONE 2026-04-06
- 99. Bugfix: Gewichtsberechnung Logistik/Fracht (Gramm vs. Kilogramm) - DONE 2026-04-06
- 100. Einstellungsseite: Einheiten-Standards & Nummernkreise - DONE 2026-04-06
- 101. UI-Verbesserung: Rechnungen Aktionen-Spalte aufgeräumt - DONE 2026-04-06
- 102. Eingangsrechnungen: Auto-Positionsübernahme - DONE 2026-04-06
- 103. Bugfix: Bestellungs-Gesamtbetrag (EK statt VK) - DONE 2026-04-06
- 104. Bugfix: Angebots-Varianten-Gesamtberechnung - DONE 2026-04-06
- 105. Bugfix: Ausgangsrechnung aus Warenausgang - fehlende Daten - DONE 2026-04-06
- 106. Rename: variant_name → variant_number + Artikelnummer in Rechnung - DONE 2026-04-06
- 107. Gutschrift-Verrechnung im Zahlungsmodal - DONE 2026-04-06
- 108. Zahlungsverlauf-Aktion im 3-Punkte-Dropdown - DONE 2026-04-06
- 109. Zahlungsart-Dropdown im Zahlungsmodal - DONE 2026-04-06
- 110. Deployment-Analyse - DONE 2026-04-06
- 111. Rechnungskorrektur: Editierbare Positionen (Teilgutschrift) - DONE 2026-04-06
- 112. Schlussrechnung: Modal mit editierbaren Positionen - DONE 2026-04-06
- 80. Packliste: Automatische Badges für Liefer-KW - DONE 2026-04-05
- 81. Refactoring: Pricing & Address Utils konsolidiert - DONE 2026-04-05
- 82. Packliste: KW-Anpassung in aufgeklappter Position - DONE 2026-04-05
- 83. Frachtgruppe: Nur gleiche Kunden - DONE 2026-04-05
- 84. Palettengruppe: "Palette fertig" Button entfernt - DONE 2026-04-05
- 85. Hebebühne-Anzeige in Lager & Logistik - DONE 2026-04-05
- 86. Palettenhöhe-Berechnung in Palettengruppe gefixt - DONE 2026-04-05
- 87. Liefer-KW Update in Packliste gefixt - DONE 2026-04-05
- 88. HB-Badges aufgeräumt - DONE 2026-04-05
- 89. Fracht-Gewicht korrekt vorbefüllt + in Positionen angezeigt - DONE 2026-04-05
- 90. Neuer Workflow: Produktionsplan → Wareneingang - DONE 2026-04-05
- 91. Phase 1 Buchhaltung: Storno-Rechnung - DONE 2026-04-05
- 92. Phase 2 Buchhaltung: Gutschrift / Rechnungskorrektur - DONE 2026-04-05
- 93. Phase 3 Buchhaltung: Skonto & Zahlungsbestätigung - DONE 2026-04-05
- 94. Phase 4 Buchhaltung: Vorkasse & Schlussrechnung - DONE 2026-04-05
- 95. Phase 5 Buchhaltung: Mahnwesen - DONE 2026-04-05
- 96. Phase 6 Buchhaltung: Eingangsrechnungen - Positionsabgleich - DONE 2026-04-05
- 97. Refactoring: OutgoingInvoicesTab.js Modals ausgelagert - DONE 2026-04-05
- 69. Automatische Ausgangs-Rechnung nach Warenausgang - COMPLETED 2026-04-01
- 71. Seed-Daten: Material-Typen & Produkt-Übersetzungen - COMPLETED 2026-04-01
- 72. Gesamtbetrag-Berechnung bei Varianten - BUGFIX 2026-04-01
- 73. Palettentyp aus Kundenstamm in Laufzettel und Verpackung - COMPLETED 2026-04-01
- 74. Shipping-Info Fallback ohne Laufzettel - COMPLETED 2026-04-01
- 75. Gesamtbetrag nach Freigabe - BUGFIX 2026-04-01
- 76. Rechnungs-Status & Auto-Rechnung & Provision - BUGFIX 2026-04-01
- 77. Verifizierung Kundeninfo-Fallback & AB-Transportkosten - VERIFIED 2026-04-01
- 78. Schmückung speichern - BUGFIX 2026-04-01
- 79. Transportrechner Gewicht 0 - BUGFIX 2026-04-01

## Maerz 2026

Datei: [`memory/prd/2026-03.md`](prd/2026-03.md)

- 67. Max. Palettenhoehe & Versand/Lager-Info global - COMPLETED 2026-03-31
- 56. Refactoring TransportCalculatorModal.js - COMPLETED 2026-03-30
- 57. Refactoring CustomerDetailPage.js - COMPLETED 2026-03-30
- 58. Refactoring ArticleDetailPage.js - COMPLETED 2026-03-30
- 59. Refactoring PurchaseInquiriesPage.js - COMPLETED 2026-03-30
- 60. Refactoring ProductSettingsPage.js - COMPLETED 2026-03-30
- 61. Refactoring SalesInquiriesPage.js - COMPLETED 2026-03-30
- 62. "Jetzt verpacken"-Badge in Packliste - COMPLETED 2026-03-30
- 63. Frachtgruppe/Paletten-Gruppe Umbau - COMPLETED 2026-03-30
- 64. Wareneingang: Ausklappbare Positionen - COMPLETED 2026-03-30
- 65. Anhaenge in Bestellungen/Produktionsplan/Wareneingang - COMPLETED 2026-03-30
- 66. Kundeninfos-Block in Angebot und AB - COMPLETED 2026-03-30

## Februar 2026

Datei: [`memory/prd/2026-02.md`](prd/2026-02.md)

- 62. Refactoring email_service + pdf_service (DRY via template_renderer) - COMPLETED 2026-02
- 63. Ausmistung Produkt-Einstellungen: 11 Legacy-Felder entfernt - COMPLETED 2026-02
- Feature: Bedingte Felder (Conditional Fields) in Produkt-Templates – COMPLETED 2026-02
- Refactoring: helpers.py & customers.py Code-Quality – COMPLETED 2026-02
- Feature: „Weitere hinzufügen erlauben" (allow_multiple) – COMPLETED 2026-02
- Feature: Conversion-Mapping für `material_look` & `print_motif` – COMPLETED 2026-02
- Feature: Approval-Modal mit Material- & Druck-Alternativen-Auswahl – COMPLETED 2026-02
- Feature: Packliste – Klick-Sortierung & "Geplant senden" – COMPLETED 2026-02
- Refactoring: Logistics Routes → Service Layer – COMPLETED 2026-02
- Bugfix: Preiskategorie-Auswahl bei Angeboten ohne Varianten – COMPLETED 2026-02
- Feature: Ordner für Auftragsbestätigungen + user-private Ordner-Sichtbarkeit – COMPLETED 2026-02
- Bugfix: DynamicFormRenderer Select-Clear Button – COMPLETED 2026-02
- Bugfix: React Rules of Hooks in DynamicFormRenderer – COMPLETED 2026-02
- Bugfix: Wareneingang Soll-Menge = Produktionsplan-Geliefert – COMPLETED 2026-02
- Feature: Lieferantenwechsel bei Einkaufsbestellungen – COMPLETED 2026-02
- Bugfix + Ausbau: Lieferantenwechsel bei draft-Bestellungen & Mixed-Supplier UX – COMPLETED 2026-02
- Feature: Produktionsplan als Top-Level-Reiter + Teillieferungen – COMPLETED 2026-02
- Feature: Toleranz-Aktionen in Produktionsplan verschieben (Etappe 3) – COMPLETED 2026-02
- Feature: Produktionsplan-Refactor (KW-Split + Wording + Rest-Modal) – COMPLETED 2026-02
