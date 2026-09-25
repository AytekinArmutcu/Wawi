"""
Downloads laufen mit kurzlebigen, pfadgebundenen Token (AUDIT.md #9).

Beleg-PDFs oeffnet das Frontend per ``window.open``; einen
``Authorization``-Header kann es dabei nicht setzen. Bis 2026-09-09 hing
deshalb das **Anmelde-Token** als ``?token=`` an der URL - 24 Stunden gueltig,
mit vollem Zugriff auf die gesamte API. Es landete damit im uvicorn-Access-Log,
in der Browser-History und in der Adresszeile des geoeffneten Tabs.

Reiner Unit-Test, keine Datenbank.
"""
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers.auth import (  # noqa: E402
    DOWNLOAD_SCOPE,
    DOWNLOAD_TOKEN_SECONDS,
    JWT_ALGORITHM,
    JWT_SECRET,
    create_access_token,
    create_download_token,
)

PFAD = "/api/invoices/abc-123/pdf"


def _inhalt(token: str) -> dict:
    return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])


# ---------------------------------------------------------------------------
# Das Token selbst
# ---------------------------------------------------------------------------

def test_download_token_ist_pfadgebunden():
    daten = _inhalt(create_download_token("u1", PFAD))
    assert daten["scope"] == DOWNLOAD_SCOPE
    assert daten["path"] == PFAD
    assert daten["sub"] == "u1"


def test_download_token_laeuft_schnell_ab():
    """Zwei Minuten statt 24 Stunden."""
    daten = _inhalt(create_download_token("u1", PFAD))
    rest = datetime.fromtimestamp(daten["exp"], timezone.utc) - datetime.now(timezone.utc)
    assert rest <= timedelta(seconds=DOWNLOAD_TOKEN_SECONDS + 5)
    assert DOWNLOAD_TOKEN_SECONDS <= 300, "ein Download-Token darf nicht lange leben"


def test_anmelde_token_traegt_keinen_scope():
    """Nur daran unterscheidet `get_current_user` die beiden."""
    assert "scope" not in _inhalt(create_access_token({"sub": "u1"}))


# ---------------------------------------------------------------------------
# Die Auswertung
# ---------------------------------------------------------------------------

def _aufloesen(token: str, pfad: str, als_query: bool, methode: str = "GET"):
    """`get_current_user` mit einem gefaelschten Request aufrufen."""
    import asyncio

    from fastapi.security import HTTPAuthorizationCredentials

    from routes.helpers.auth import get_current_user

    class FakeURL:
        def __init__(self, p): self.path = p

    class FakeRequest:
        def __init__(self, p): self.url, self.method = FakeURL(p), methode

    creds = None if als_query else HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    return asyncio.run(get_current_user(
        FakeRequest(pfad), credentials=creds, token=token if als_query else None,
    ))


def test_anmelde_token_als_query_wird_abgelehnt():
    """Der Kern des Befunds: genau das ging vorher."""
    with pytest.raises(HTTPException) as exc:
        _aufloesen(create_access_token({"sub": "u1"}), PFAD, als_query=True)
    assert exc.value.status_code == 401
    assert "Download-Token" in exc.value.detail


def test_download_token_fuer_fremden_pfad_wird_abgelehnt():
    """Ein Token fuer die eigene Rechnung oeffnet nicht die des Nachbarn."""
    token = create_download_token("u1", "/api/invoices/meine/pdf")
    with pytest.raises(HTTPException) as exc:
        _aufloesen(token, "/api/invoices/fremde/pdf", als_query=True)
    assert exc.value.status_code == 401
    assert "Pfad" in exc.value.detail


def test_download_token_traegt_die_methode():
    assert _inhalt(create_download_token("u1", PFAD))["method"] == "GET"


def test_download_token_gilt_nicht_zum_schreiben():
    """AUDIT.md #97: ein Token fuer den Aussteller selbst stellte per POST das
    naechste aus - eine Kette ohne Ablauf."""
    pfad = "/api/auth/download-token"
    with pytest.raises(HTTPException) as exc:
        _aufloesen(create_download_token("u1", pfad), pfad, als_query=True, methode="POST")
    assert exc.value.status_code == 401
    assert "Abrufen" in exc.value.detail


def test_download_token_als_header_wird_abgelehnt():
    """Sonst waere es doch wieder ein Vollzugriffs-Token."""
    with pytest.raises(HTTPException) as exc:
        _aufloesen(create_download_token("u1", PFAD), PFAD, als_query=False)
    assert exc.value.status_code == 401


def test_abgelaufenes_download_token():
    abgelaufen = jwt.encode(
        {"sub": "u1", "scope": DOWNLOAD_SCOPE, "path": PFAD,
         "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
        JWT_SECRET, algorithm=JWT_ALGORITHM,
    )
    with pytest.raises(HTTPException) as exc:
        _aufloesen(abgelaufen, PFAD, als_query=True)
    assert exc.value.status_code == 401


# ---------------------------------------------------------------------------
# Der Ausgabe-Endpunkt
# ---------------------------------------------------------------------------

def _client():
    from starlette.testclient import TestClient

    from models import User, UserPermissions, UserRole
    from routes.helpers.auth import get_current_user
    from server import app

    admin = User(id="a1", email="a@test.de", role=UserRole.ADMIN,
                 permissions=UserPermissions())
    app.dependency_overrides[get_current_user] = lambda: admin
    return TestClient(app)


def test_endpunkt_gibt_ein_token_aus():
    antwort = _client().post("/api/auth/download-token", json={"path": PFAD})
    assert antwort.status_code == 200, antwort.text
    daten = _inhalt(antwort.json()["token"])
    assert daten["path"] == PFAD and daten["scope"] == DOWNLOAD_SCOPE


@pytest.mark.parametrize("pfad", [
    "https://angreifer.example/klau",   # fremde Herkunft
    "//angreifer.example/klau",
    "/api/../../etc/passwd",
    "/etc/passwd",
    "",
    "/api/auth/download-token",           # der Aussteller selbst (AUDIT.md #97)
])
def test_endpunkt_lehnt_fremde_pfade_ab(pfad):
    antwort = _client().post("/api/auth/download-token", json={"path": pfad})
    assert antwort.status_code == 400, antwort.text


def test_kein_anmelde_token_mehr_in_der_download_hilfe():
    """Das Frontend darf `localStorage.token` nicht mehr an URLs haengen."""
    quelle = (Path(__file__).resolve().parents[2]
              / "frontend" / "src" / "utils" / "downloadFile.js").read_text(encoding="utf-8")
    assert "localStorage.getItem('token')" not in quelle
    assert "auth/download-token" in quelle
