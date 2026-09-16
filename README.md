# Business Central — Warenwirtschaft

Warenwirtschafts- und ERP-System für einen Verpackungs- und Folienhändler
(Beutel, Folien, Kartonagen). Es bildet die Kette von der Anfrage bis zur
Buchhaltung ab:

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

Dazu gehören ZUGFeRD-E-Rechnungen, ein DATEV-Export, ein eigenes Lager mit
Muster- und Lagerware-Verwaltung und ein dynamischer Formular-Builder für
Produkteigenschaften.

**Stack:** React 19 mit Tailwind und shadcn/ui · FastAPI auf Python 3.11 ·
MongoDB 8 · WeasyPrint für die Belege · Resend für den Versand.

## Schnellstart

```bash
cp .env.example .env     # MONGO_PASSWORD und JWT_SECRET setzen, beide Pflicht
docker-compose up -d --build
```

Oberfläche auf http://localhost:3000, API auf http://localhost:8001,
API-Dokumentation unter http://localhost:8001/docs. Den ersten Zugang legt
`python backend/scripts/create_admin.py` an — über die API geht es nicht, dafür
bräuchte man schon ein Administratorkonto.

## Wo was steht

| Datei | Inhalt |
|---|---|
| [CLAUDE.md](CLAUDE.md) | Systemüberblick und Arbeitsanweisungen. **Der Einstieg.** |
| [memory/PRD.md](memory/PRD.md) | Änderungs- und Feature-Log, Einträge monatsweise unter `memory/prd/` |
| [AUDIT.md](AUDIT.md) | Security- und Code-Review mit Umsetzungsstand |
| [README-Docker.md](README-Docker.md) | Docker-Handbuch für die lokale Entwicklung |
| [deploy/README-Server.md](deploy/README-Server.md) | Betrieb auf einem Linux-Server samt Sicherung |

Projektsprache ist **Deutsch** für Oberfläche, Feldlabels, Commits und
Dokumentation; Bezeichner im Code sind englisch.
