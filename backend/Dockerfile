# Backend Dockerfile für Business Central ERP
#
# Zwei Stufen (AUDIT.md #106): Compiler und Build-Werkzeuge braucht nur die
# Installation der Python-Pakete. Im laufenden Image trug das Backend bis
# 2026-09-25 `build-essential` und `curl` mit sich - ein Angreifer mit
# Codeausführung hätte dort einen Compiler und ein Download-Werkzeug
# vorgefunden. Jetzt entsteht die virtuelle Umgebung in der Baustufe und wird
# nur als fertiges Verzeichnis übernommen.

# ---------------------------------------------------------------------------
# Baustufe
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS bau

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH

COPY requirements.txt .
RUN pip install --upgrade pip \
    && pip install -r requirements.txt

# ---------------------------------------------------------------------------
# Laufzeit
# ---------------------------------------------------------------------------
FROM python:3.11-slim

# XDG_CACHE_HOME: fontconfig legt seinen Cache unter $HOME/.cache an. Im
# Server-Stack ist das Dateisystem schreibgeschützt (`read_only`), nur /tmp ist
# beschreibbar.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app \
    PATH=/opt/venv/bin:$PATH \
    XDG_CACHE_HOME=/tmp/cache

WORKDIR /app

# Laufzeitbibliotheken für WeasyPrint (PDF). Kein Compiler, kein curl.
# Hinweis: python:3.11-slim zeigt inzwischen auf Debian 13 (trixie). Dort wurde das
# Übergangspaket libgdk-pixbuf2.0-0 entfernt – der echte Paketname ist
# libgdk-pixbuf-2.0-0 und existiert auch in bookworm.
# libharfbuzz-subset0: seit WeasyPrint 70 der vorgesehene Weg, Schriften fuers
# PDF zu verkleinern; ohne warnt es, kuenftige Versionen verlangen es.
# Dieselbe Liste steht in .github/workflows/ci.yml
# (tests/test_weasyprint_bibliotheken.py haelt beide gleich).
RUN apt-get update && apt-get install -y \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libharfbuzz-subset0 \
    libfontconfig1 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

COPY --from=bau /opt/venv /opt/venv

# Copy application code
COPY . .

# Upload-Verzeichnisse schon im Image anlegen. Beide Pfade sind im Code
# hartcodiert (routes/invoices.py, routes/logistics.py) und werden beim Import
# per os.makedirs erzeugt – das laeuft aber als appuser. Haengt man dort ein
# benanntes Volume ein, ohne dass das Verzeichnis im Image existiert, gehoert
# der Mountpoint root und der Import scheitert mit PermissionError. Existiert es
# dagegen, uebernimmt Docker Inhalt und Eigentuemer ins frische Volume.
# (/tmp/einvoices und /tmp/pdfs gibt es nicht mehr: Beleg-PDFs entstehen seit
# AUDIT.md #103 nur im Speicher.)
RUN mkdir -p /app/uploads/incoming_invoices /app/backend/uploads/freight_docs

# Create non-root user for security
RUN adduser --disabled-password --gecos '' --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

# Health check - ohne curl, mit dem Python, das ohnehin da ist.
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8001/health', timeout=5)"]

# Expose port
EXPOSE 8001

# Run the application
#
# --proxy-headers + --forwarded-allow-ips: hinter Caddy steht in request.client
# sonst die IP des Proxys. Die Login-Sperre (routes/helpers/rate_limit.py)
# zaehlte dann alle Nutzer in einen Topf - ein einziger Angreifer haette damit
# das ganze Haus ausgesperrt. Mit den Schaltern setzt uvicorn request.client
# aus X-Forwarded-For.
#
# Das "*" heisst: dem vorgelagerten Proxy wird vertraut. Das ist hier richtig,
# weil das Backend im Server-Stack keinen veroeffentlichten Port hat und nur
# ueber Caddy erreichbar ist (docker-compose.server.yml). Wer es direkt ins
# Netz haengt, muss hier die IP des Proxys eintragen - sonst kann sich jeder
# per gefaelschtem Header einen eigenen Zaehler verschaffen.
#
# --workers 1: der Zaehler der Login-Sperre lebt im Prozess. Mehrere Worker
# haetten je einen eigenen und das Limit vervielfachte sich.
# --no-access-log: uvicorn protokolliert sonst die volle Request-Zeile
# **inklusive Query-String**. Solange dort ein Token stand, lag es damit im
# Klartext in `docker logs` (AUDIT.md #9). Die Download-Token sind zwar nur
# noch zwei Minuten gueltig und an einen Pfad gebunden - im Log haben sie
# trotzdem nichts zu suchen. Wer Zugriffe mitschreiben will, macht das in
# Caddy, wo sich die Felder auswaehlen lassen.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8001", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
