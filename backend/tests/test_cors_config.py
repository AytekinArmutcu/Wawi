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


def test_beide_schreibweisen_der_schleife_sind_erlaubt():
    """`localhost` und `127.0.0.1` sind fuer den Browser zwei Herkuenfte.

    Der Dev-Stack veroeffentlicht seine Ports seit AUDIT.md #21 auf
    `127.0.0.1`. Wer die Anwendung dort aufruft, schickt genau diesen Origin
    mit - stand in der Liste nur `localhost`, scheiterte der Preflight mit 400
    und die Anmeldung meldete bloss „Ein Fehler ist aufgetreten". Am
    2026-09-10 im Browser genau so passiert.
    """
    from server import DEFAULT_CORS_ORIGINS

    assert "http://localhost:3000" in DEFAULT_CORS_ORIGINS
    assert "http://127.0.0.1:3000" in DEFAULT_CORS_ORIGINS


def test_der_dev_stack_erlaubt_seinen_eigenen_port():
    """Gegenprobe am Compose-File: was dort veroeffentlicht wird, muss auch
    als Herkunft durchkommen."""
    import re
    from pathlib import Path

    wurzel = Path(__file__).resolve().parents[2]
    compose = (wurzel / "docker-compose.yml").read_text(encoding="utf-8")
    zeile = next(z for z in compose.splitlines() if "CORS_ORIGINS=" in z)
    erlaubt = zeile.split("=", 1)[1]
    # Der veroeffentlichte Port des Frontends
    port = re.search(r'"(?:127\.0\.0\.1:)?(\d+):3000"', compose)
    assert port, "Portmapping des Frontends nicht gefunden"
    for schreibweise in ("localhost", "127.0.0.1"):
        assert f"http://{schreibweise}:{port.group(1)}" in erlaubt, schreibweise
