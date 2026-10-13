"""
Der Typ einer Kundendatei kommt aus der Endung, nicht vom Browser (AUDIT.md #109).

`POST /customer-files` speicherte `file_type` so, wie der Browser es schickte,
und `GET /customer-files/{id}/download` gab es als `Content-Type` wieder aus.
Heute fangen `attachment` und das `nosniff` von Caddy das ab; ohne Caddy oder
bei einer spaeteren Inline-Anzeige waere eine `bild.png` mit `text/html` ein
Einfallstor.

Integrationstest gegen die laufende API, dazu der Helfer als Unit-Test.
"""
import base64
import os
import sys
import uuid
from pathlib import Path

import pytest
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.uploads import content_type_for_name  # noqa: E402

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.mark.parametrize("name, typ", [
    ("druck.PDF", "application/pdf"), ("bild.png", "image/png"), ("C:\\ordner\\foto.jpeg", "image/jpeg"),
    ("logo.svg", "application/octet-stream"), ("seite.html", "application/octet-stream"),
    ("daten.zip", "application/octet-stream"), ("ohne_endung", "application/octet-stream"),
])
def test_typ_aus_dem_namen(name, typ):
    assert content_type_for_name(name) == typ


@pytest.fixture(scope="module")
def admin():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def kunde(admin):
    r = admin.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"Typ-Test {uuid.uuid4().hex[:6]}", "first_name": "T", "last_name": "T",
        "email": "typ@example.com"})
    assert r.status_code in (200, 201), r.text
    yield r.json()["id"]
    admin.delete(f"{BASE_URL}/api/customers/{r.json()['id']}", timeout=TIMEOUT)


def _hochladen(admin, kunde, name, inhalt, behaupteter_typ):
    r = admin.post(f"{BASE_URL}/api/customer-files", timeout=TIMEOUT, json={
        "customer_id": kunde, "filename": name, "file_type": behaupteter_typ,
        "file_data": base64.b64encode(inhalt + uuid.uuid4().bytes).decode()})
    assert r.status_code == 200, r.text
    return r.json()


# PDF und Bilder gehen `inline` hinaus (neuer Tab, `customer_files.IM_BROWSER_ANZEIGBAR`),
# alles andere als Download.
@pytest.mark.parametrize("name, behauptet, erwartet, disposition", [
    ("bild.png", "text/html", "image/png", "inline"),                          # der Befund
    ("logo.svg", "image/svg+xml", "application/octet-stream", "attachment"),   # SVG nie als Bild
    ("druck.pdf", "application/x-bogus", "application/pdf", "inline"),
])
def test_gespeicherter_typ_und_download(admin, kunde, name, behauptet, erwartet, disposition):
    datei = _hochladen(admin, kunde, name, PNG, behauptet)
    assert datei["file_type"] == erwartet
    r = admin.get(f"{BASE_URL}/api/customer-files/{datei['id']}/download", timeout=TIMEOUT)
    assert r.status_code == 200
    assert r.headers["content-type"].split(";")[0] == erwartet
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers["content-disposition"].startswith(disposition + ";")
