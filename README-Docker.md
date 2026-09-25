# Business Central ERP - Docker Setup

Vollständige Dokumentation für Docker-Deployment des Business Central ERP-Systems.

## Letzte Aktualisierung
- **Datum:** Januar 2025
- **Version:** 2.0
- **Neue Features:** Verkauf, Einkauf, Stammdaten-Hierarchie, Erweiterte Produktverwaltung, Unternehmenseinstellungen

## Systemanforderungen

- Docker Engine 20.10+
- Docker Compose 2.0+
- Mindestens 4GB RAM
- 10GB freier Festplattenspeicher

## Schnellstart

### 1. Entwicklungsumgebung

```bash
# Repository klonen oder Code kopieren
cd /app

# Umgebungsvariablen konfigurieren
cp .env.example .env
# .env Datei anpassen (siehe Konfiguration unten)

# Services starten
docker-compose up -d

# Logs ansehen
docker-compose logs -f

# Services stoppen
docker-compose down
```

### 2. Server / Demo

Dafuer gibt es einen eigenen Stack mit Caddy und automatischem HTTPS. Die
Anleitung steht in **`deploy/README-Server.md`**:

```bash
docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

> `docker-compose.prod.yml` gibt es nicht mehr (entfernt 2026-09-09). Sie
> verwies auf `Dockerfile.prod`, `nginx.prod.conf` und ein `./backup/`, die es
> alle nie im Repo gab - die Datei war nicht startbar.

## Umgebungsvariablen

`cp .env.example .env` und die beiden Pflichtwerte setzen. Ohne sie startet
der Stack nicht - das ist Absicht, vorher standen beide fest in
`docker-compose.yml` und damit im Repo.

```env
# Passwort des MongoDB-Root-Users. Wirkt nur beim ERSTEN Start, danach steckt
# es im Volume mongodb_data. Bestehender Stack: hier das bisherige Passwort
# eintragen (bis 2026-09-09 war es fest vergeben, siehe .env.example).
MONGO_PASSWORD=            # openssl rand -base64 24

# Signaturschluessel der Anmelde-Tokens. Ohne ihn startet das Backend nicht.
JWT_SECRET=                # openssl rand -hex 32

# Backend URL für Frontend
REACT_APP_BACKEND_URL=http://localhost:8001
```

## Services-Übersicht

### MongoDB (Port 27017)
- Image: mongo:7.0
- Persistente Daten in Volume `mongodb_data`
- Health Check aktiviert
- Initialisierungs-Skripte in `mongodb/init/`

### Backend (Port 8001)
- FastAPI + Python 3.11
- WeasyPrint für PDF-Generierung (inkl. libpangoft2)
- Automatische API-Dokumentation: http://localhost:8001/docs
- Health-Endpoint: http://localhost:8001/health

### Frontend (Port 3000)
- React 18
- Nginx als Web-Server
- Optimierter Production-Build
- Zugriff: http://localhost:3000

## Neue Features (Version 2.0)

### 1. Hierarchische Navigation:
```
Dashboard
├── Verkauf
│   ├── Anfragen (in Entwicklung)
│   ├── Angebote (in Entwicklung)
│   └── Auftragsbestätigung (in Entwicklung)
├── Einkauf
│   ├── Anfragen (in Entwicklung)
│   ├── Bestellungen (in Entwicklung)
│   └── Produktionsplan (in Entwicklung)
├── Stammdaten
│   ├── Kunden (vollständig)
│   ├── Lieferanten (vollständig)
│   └── Artikel (vollständig)
├── Lagerbestand
├── Logistik
├── Buchhaltung
├── Provisionen
└── Einstellungen
```

### 2. Erweiterte Produktverwaltung:

**Artikel-Eigenschaften (ja/nein):**
- Material, Stanzung, Klebestreifen
- Bündelung, Druckverschluss, Druck
- Karton, Befüllung, Rolle, Inlay, Verpackungsart

**Varianten-System:**
- Beliebig viele Varianten pro Artikel
- Jede Variante mit spezifischen Werten
- Material-Details (Typ, Stärke in µ, Optik)
- Druck-Details (Seiten, Farben, Motiv)
- Verarbeitung & Verpackung mit konkreten Optionen
- Maße & Gewicht pro Variante
- Individuelle Preise pro Variante

**Preis-Management:**
- Einkaufspreis
- Verkaufspreis
- Preis für Rechnung
- Gewicht in kg

### 3. Unternehmenseinstellungen:
- Firmendaten für alle Drucksachen
- Logo, Bankverbindung, Handelsregister
- Steuerdaten (Steuernummer, USt-ID, Finanzamt)
- Automatische Integration in Rechnungen/PDFs

### 4. Mehrfach-Löschen:
- Löschen-Modus mit Checkboxen
- Bulk-Delete-Funktion
- "Alle auswählen" Option
- Admin-Berechtigung erforderlich

## Datenbank-Kollektionen

```javascript
business_central/
├── users              // Benutzer mit Rollen (admin, employee)
├── articles           // Erweiterte Produkte mit Eigenschaften
├── customers          // Detaillierte Kundendaten
├── suppliers          // Detaillierte Lieferantendaten
├── invoices           // Rechnungen
├── credit_notes       // Gutschriften
├── cost_centers       // Kostenstellen
├── dunning_processes  // Mahnwesen
├── commissions        // Provisionen
├── transport_providers // Logistik-Partner
├── shipments          // Sendungen
├── packing_lists      // Packlisten
├── stock              // Lagerbestand
├── stock_movements    // Lagerbewegungen
└── company_settings   // Unternehmenseinstellungen
```

## Nützliche Docker-Befehle

### Container-Management:
> Die folgenden Befehle lesen `$MONGO_PASSWORD` aus der `.env`. In einer
> neuen Shell zuerst `set -a; . ./.env; set +a` ausfuehren.

```bash
# Status aller Services
docker-compose ps

# Service-Logs
docker-compose logs -f backend
docker-compose logs -f frontend
docker-compose logs -f mongodb

# Service neu starten
docker-compose restart backend
docker-compose restart frontend

# In Container-Shell
docker-compose exec backend /bin/bash
docker-compose exec mongodb mongosh -u admin -p "$MONGO_PASSWORD"

# Resources prüfen
docker stats
```

### Build & Deploy:
```bash
# Neu bauen (ohne Cache)
docker-compose build --no-cache

# Nur Backend neu bauen
docker-compose build backend
docker-compose up -d --force-recreate backend

# Kompletter Neustart
docker-compose down
docker-compose up -d --build
```

### Datenbank-Operationen:
```bash
# MongoDB Shell öffnen
docker-compose exec mongodb mongosh -u admin -p "$MONGO_PASSWORD"

# Backup erstellen
docker-compose exec mongodb mongodump \
  --uri="mongodb://admin:$MONGO_PASSWORD@localhost:27017/business_central?authSource=admin" \
  --out=/data/backup

# Backup wiederherstellen
docker-compose exec mongodb mongorestore \
  --uri="mongodb://admin:$MONGO_PASSWORD@localhost:27017/business_central?authSource=admin" \
  /data/backup/business_central
```

## Fehlerbehebung

### 1. Backend startet nicht:
```bash
# Logs prüfen
docker-compose logs backend | tail -50

# Häufige Ursachen:
# - MongoDB nicht bereit → warten oder restart
# - Fehlende Umgebungsvariablen → .env prüfen
# - Port bereits belegt → docker-compose down; docker-compose up -d
```

### 2. Frontend zeigt Fehler:
```bash
# Browser-Konsole prüfen
# Häufige Ursachen:
# - Backend nicht erreichbar → REACT_APP_BACKEND_URL prüfen
# - Build-Fehler → docker-compose logs frontend
```

### 3. PDF-Generierung schlägt fehl:
```bash
# libpangoft2 ist im Dockerfile bereits enthalten
# Falls Probleme:
docker-compose build --no-cache backend
docker-compose up -d --force-recreate backend
```

### 4. Löschen funktioniert nicht:

Löschen braucht das Recht „Löschen“ im jeweiligen Modul, Sammellöschungen und
Mitarbeiter zusätzlich die Rolle Admin (CLAUDE.md §5.8). Rechte vergibt ein
Admin unter **Einstellungen → Mitarbeiter**; danach neu anmelden.

Gibt es noch gar keinen Admin, legt ihn das Skript an (es tut nichts, sobald
einer existiert):

```bash
docker-compose exec backend python -m scripts.create_admin --email admin@firma.de
```

> **Nie Rollen direkt in der Datenbank setzen.** Früher stand hier ein
> `updateMany`, der *allen* Nutzern Adminrechte gab – ein Einzeiler, der das
> gesamte Rechtekonzept aushebelt und nirgends eine Spur hinterlässt
> (AUDIT.md #134).

### 5. MongoDB Authentifizierung schlägt fehl:
```bash
# Volumes löschen und neu starten (ACHTUNG: Daten gehen verloren!)
docker-compose down -v
docker-compose up -d
```

## Server-Deployment

Die vollstaendige Anleitung steht in **`deploy/README-Server.md`** - inklusive
Erstinstallation, Update-Zyklus, Migrationen und Rollback. Kurzfassung:

```bash
cp deploy/server.env.example deploy/server.env
nano deploy/server.env          # SITE_ADDRESS, MONGO_PASSWORD, JWT_SECRET
chmod 600 deploy/server.env

docker compose -f docker-compose.server.yml --env-file deploy/server.env up -d --build
```

Um HTTPS kuemmert sich Caddy selbst (Let's Encrypt), sobald `SITE_ADDRESS`
eine Domain ist. Es braucht weder eigene Zertifikate noch eine nginx-Konfiguration.

> **Auf dem Server gehoert zu jedem Compose-Aufruf `-f docker-compose.server.yml
> --env-file deploy/server.env`.** Ohne `-f` greift `docker-compose.yml`, also
> der Entwicklungs-Stack - und beide teilen sich den Projektnamen und damit das
> Mongo-Volume.

## Monitoring

### Health Checks:
```bash
# Backend Health
curl http://localhost:8001/health

# Frontend Health
curl http://localhost:3000

# MongoDB Health
docker-compose exec mongodb mongosh --eval "db.adminCommand('ping')"
```

### Resource Monitoring:
```bash
# Live-Überwachung
docker stats

# Disk Usage
docker system df
```

## Backup-Strategie

### Empfohlener Backup-Plan:
1. **Täglich:** MongoDB automatisches Backup
2. **Wöchentlich:** Full-System-Backup inkl. Volumes
3. **Vor Updates:** Komplettes Backup

### Automatisches Backup-Script:
```bash
#!/bin/bash
BACKUP_DIR="/backups/$(date +%Y%m%d_%H%M%S)"
mkdir -p $BACKUP_DIR

# MongoDB Backup
docker-compose exec -T mongodb mongodump \
  --uri="mongodb://admin:$MONGO_PASSWORD@localhost:27017/business_central?authSource=admin" \
  --out=$BACKUP_DIR/mongodb

# Retention (30 Tage behalten)
find /backups -mtime +30 -type d -exec rm -rf {} +
```

## Updates und Wartung

### Update-Prozess:
```bash
# 1. Backup erstellen
./backup.sh

# 2. Code aktualisieren
git pull  # oder Code kopieren

# 3. Neu bauen
docker-compose build

# 4. Services neu starten
docker-compose down
docker-compose up -d

# 5. Health Checks
curl http://localhost:8001/health
curl http://localhost:3000
```

## Lizenz & Support

Business Central ERP - Warenwirtschaftssystem für deutsche Unternehmen

Bei Fragen oder Problemen:
- API-Dokumentation: http://localhost:8001/docs
- System-Logs: `docker-compose logs`
