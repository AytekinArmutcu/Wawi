"""
CORS kommt aus der Umgebung, nicht aus dem Code (AUDIT.md #24).

Bis 2026-09-09 stand in `server.py` `allow_origins=["*"]` fest verdrahtet,
waehrend `docker-compose.yml` sorgfaeltig ein `CORS_ORIGINS` setzte, das nie
gelesen wurde. Jede beliebige Website durfte damit im Browser eines
angemeldeten Nutzers die API ansprechen und Antworten auslesen.

Reiner Unit-Test: er importiert die App, spricht aber keine Datenbank an
(motor verbindet sich erst beim ersten Zugriff). Wie alle Unit-Tests hier
braucht er `JWT_SECRET` und `MONGO_URL` im Environment (CLAUDE.md 8).
"""
import os
import sys
from pathlib import Path

import pytest
from starlette.middleware.cors import CORSMiddleware

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from server import DEFAULT_CORS_ORIGINS, _parse_cors_origins, app  # noqa: E402


def _cors_options():
    """Die Optionen, mit denen die CORS-Middleware tatsaechlich haengt."""
    for mw in app.user_middleware:
        if mw.cls is CORSMiddleware:
            return mw.kwargs
    pytest.fail("CORSMiddleware ist nicht registriert")


@pytest.mark.parametrize(
    "raw, erwartet",
    [
        ("", []),
        ("   ", []),
        ("https://a.de", ["https://a.de"]),
        ("https://a.de,https://b.de", ["https://a.de", "https://b.de"]),
        (" https://a.de , https://b.de ", ["https://a.de", "https://b.de"]),
        ("https://a.de,,", ["https://a.de"]),
    ],
)
def test_parse_cors_origins(raw, erwartet):
    assert _parse_cors_origins(raw) == erwartet


def test_kein_wildcard_origin():
    """Der Kern des Befunds: '*' darf nicht mehr fest verdrahtet sein."""
    origins = _cors_options()["allow_origins"]
    assert "*" not in origins, f"Wildcard-Origin aktiv: {origins}"
    assert origins  # leer waere ebenfalls falsch


def test_default_ohne_umgebungsvariable():
    """Ohne CORS_ORIGINS gilt das Dev-Frontend - die Testumgebung setzt nichts."""
    if os.environ.get("CORS_ORIGINS"):
        pytest.skip("CORS_ORIGINS ist gesetzt, Default nicht pruefbar")
    assert _cors_options()["allow_origins"] == DEFAULT_CORS_ORIGINS


def test_methoden_und_header_eingeschraenkt():
    opts = _cors_options()
    assert opts["allow_methods"] == ["GET", "POST", "PUT", "PATCH", "DELETE"]
    assert opts["allow_headers"] == ["Authorization", "Content-Type"]
    # Ohne Cookies; mit True waere ein Wildcard-Origin gar nicht erlaubt.
    assert opts["allow_credentials"] is False


def test_eigene_header_bleiben_lesbar():
    """Die Antwort-Header der Rechnungs-PDFs waeren sonst fuer JS unsichtbar."""
    exposed = _cors_options()["expose_headers"]
    assert "X-EInvoice-Status" in exposed
    assert "Content-Disposition" in exposed
