# Backend Dockerfile für Business Central ERP
FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Set work directory
WORKDIR /app

# Install system dependencies für WeasyPrint und PDF generation
# Hinweis: python:3.11-slim zeigt inzwischen auf Debian 13 (trixie). Dort wurde das
# Übergangspaket libgdk-pixbuf2.0-0 entfernt – der echte Paketname ist
# libgdk-pixbuf-2.0-0 und existiert auch in bookworm.
RUN apt-get update && apt-get install -y \
    build-essential \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libfontconfig1 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    shared-mime-info \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

# Create directories for temporary files
RUN mkdir -p /tmp/einvoices /tmp/pdfs \
    && chmod 755 /tmp/einvoices /tmp/pdfs

# Upload-Verzeichnisse schon im Image anlegen. Beide Pfade sind im Code
# hartcodiert (routes/invoices.py, routes/logistics.py) und werden beim Import
# per os.makedirs erzeugt – das laeuft aber als appuser. Haengt man dort ein
# benanntes Volume ein, ohne dass das Verzeichnis im Image existiert, gehoert
# der Mountpoint root und der Import scheitert mit PermissionError. Existiert es
# dagegen, uebernimmt Docker Inhalt und Eigentuemer ins frische Volume.
RUN mkdir -p /app/uploads/incoming_invoices /app/backend/uploads/freight_docs

# Create non-root user for security
RUN adduser --disabled-password --gecos '' --shell /bin/bash appuser \
    && chown -R appuser:appuser /app /tmp/einvoices /tmp/pdfs
USER appuser

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8001/health || exit 1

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