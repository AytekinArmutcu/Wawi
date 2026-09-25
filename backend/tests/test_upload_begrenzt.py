"""
Uploads werden begrenzt gelesen und am Inhalt erkannt (AUDIT.md #91), und die
Rumpfgroesse ist je Pfad gedeckelt (AUDIT.md #92).

#91: ``content = await file.read()`` las jede Datei komplett in den Speicher,
erst danach griff die 25-MB-Grenze; Caddy liess 100 MB durch. Geprueft wurde
nur die Endung - jede Datei namens `x.pdf` galt als PDF. Beim
Kunden-Lieferschein wurde zudem **zuerst** der alte entfernt und erst dann der
neue geprueft.

#92: Die 100 MB galten fuer jeden Pfad, auch fuer den Login.
"""
import asyncio
import fnmatch
import os
import re
import sys
import uuid
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from utils.uploads import (  # noqa: E402
    LESEBLOCK, MAX_UPLOAD_BYTES, check_content, lese_begrenzt, pruefe_upload,
)

BACKEND = Path(__file__).resolve().parents[1]
CADDYFILE = BACKEND.parent / "deploy" / "Caddyfile"
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
TIMEOUT = 30


class _Upload:
    """Liefert beliebig viele Bytes, ohne sie vorher zu erzeugen, und zaehlt mit."""

    def __init__(self, groesse: int, anfang: bytes = b"%PDF-1.4 "):
        self.rest, self.anfang, self.gelesen = groesse, anfang, 0

    async def read(self, n: int = -1) -> bytes:
        if self.rest <= 0:
            return b""
        n = self.rest if n is None or n < 0 else min(n, self.rest)
        block = (self.anfang + b"x" * n)[:n] if self.gelesen == 0 else b"x" * n
        self.rest -= n
        self.gelesen += n
        return block


# ---------------------------------------------------------------------------
# #91 - lesen
# ---------------------------------------------------------------------------

def test_grosser_upload_wird_frueh_abgebrochen():
    """Der Kern: bei 100 MB wird nach gut 25 MB aufgehoert, nicht alles gelesen."""
    datei = _Upload(100 * 1024 * 1024)
    with pytest.raises(HTTPException) as fehler:
        asyncio.run(lese_begrenzt(datei, "gross.pdf"))
    assert fehler.value.status_code == 413
    assert datei.gelesen <= MAX_UPLOAD_BYTES + LESEBLOCK


def test_normaler_upload_kommt_ganz_an():
    datei = _Upload(3 * LESEBLOCK + 17)
    inhalt = asyncio.run(lese_begrenzt(datei))
    assert len(inhalt) == 3 * LESEBLOCK + 17
    assert inhalt.startswith(b"%PDF-1.4")


def test_genau_an_der_grenze_geht_noch():
    assert len(asyncio.run(lese_begrenzt(_Upload(MAX_UPLOAD_BYTES)))) == MAX_UPLOAD_BYTES


# ---------------------------------------------------------------------------
# #91 - Inhalt
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("endung,inhalt", [
    (".pdf", b"%PDF-1.7\n..."),
    (".pdf", b"\xef\xbb\xbf\n%PDF-1.4"),          # PDF-Kopf nicht ganz vorn - erlaubt
    (".png", b"\x89PNG\r\n\x1a\n...."),
    (".jpg", b"\xff\xd8\xff\xe0...."),
    (".gif", b"GIF89a..."),
    (".webp", b"RIFF\x00\x00\x00\x00WEBPVP8 "),
    (".tif", b"II*\x00...."),
    (".xml", b"\xef\xbb\xbf  <?xml version='1.0'?><rsm:CrossIndustryInvoice/>"),
    (".docx", b"PK\x03\x04...."),
    (".csv", b"Menge;Preis\n1;2"),                # ohne Signatur: ungeprueft
])
def test_passender_inhalt(endung, inhalt):
    check_content(endung, inhalt)


@pytest.mark.parametrize("endung,inhalt", [
    (".pdf", b"<html><script>alert(1)</script></html>"),
    (".pdf", b""),
    (".png", b"%PDF-1.4"),
    (".jpg", b"GIF89a"),
    (".xml", b"MZ\x90\x00 kein XML"),
    (".zip", b"%PDF-1.4"),
])
def test_unpassender_inhalt(endung, inhalt):
    with pytest.raises(HTTPException) as fehler:
        check_content(endung, inhalt)
    assert fehler.value.status_code == 422


def test_pruefe_upload_prueft_den_inhalt():
    with pytest.raises(HTTPException):
        pruefe_upload("rechnung.pdf", b"<html>")


def _client():
    from starlette.testclient import TestClient

    from models import User, UserPermissions, UserRole
    from routes.helpers.auth import get_current_user
    from server import app

    admin = User(id="a1", email="a@test.de", role=UserRole.ADMIN,
                 permissions=UserPermissions())
    app.dependency_overrides[get_current_user] = lambda: admin
    return TestClient(app)


def test_endpunkt_lehnt_html_mit_pdf_endung_ab():
    antwort = _client().post("/api/incoming-invoices", files={
        "file": ("rechnung.pdf", b"<html><body>keine Rechnung</body></html>", "application/pdf")})
    assert antwort.status_code == 422, antwort.text
    assert "keine PDF" in antwort.json()["detail"]


def test_kein_upload_liest_mehr_am_stueck():
    """Sucher: `await file.read()` ohne Grenze gibt es unter `routes/` nicht mehr."""
    funde = []
    for datei in sorted((BACKEND / "routes").rglob("*.py")):
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"await\s+\w+\.read\(\s*\)", zeile):
                funde.append(f"{datei.name}:{nr}: {zeile.strip()}")
    assert not funde, "\n".join(funde)


# ---------------------------------------------------------------------------
# #91 - Kunden-Lieferschein: erst pruefen, dann ersetzen
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")
def test_abgelehnter_lieferschein_laesst_den_alten_stehen():
    from pymongo import MongoClient

    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login", timeout=TIMEOUT, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    s.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    db = client[os.environ.get("DB_NAME", "business_central")]
    fracht_id = "t91-" + uuid.uuid4().hex[:8]
    alter = {"id": "alt-ls", "filename": "alt.pdf", "file_path": "/gibt/es/nicht/alt.pdf",
             "doc_type": "customer_delivery_note"}
    db.registered_freight.insert_one({"id": fracht_id, "documents": [alter]})
    try:
        antwort = s.post(f"{BASE_URL}/api/registered-freight/{fracht_id}/upload-delivery-note",
                         timeout=TIMEOUT,
                         files={"file": ("neu.pdf", b"<html>kein PDF</html>", "application/pdf")})
        assert antwort.status_code == 422, antwort.text
        danach = db.registered_freight.find_one({"id": fracht_id})
        assert [d["id"] for d in danach.get("documents", [])] == ["alt-ls"], \
            "der bisherige Kunden-Lieferschein ist weg, obwohl der neue abgelehnt wurde"
    finally:
        db.registered_freight.delete_one({"id": fracht_id})
        client.close()


# ---------------------------------------------------------------------------
# #92 - Caddy
# ---------------------------------------------------------------------------

def _matcher(name: str, text: str) -> list:
    zeile = re.search(rf"^\s*@{name}\s+(not\s+)?path\s+(.+)$", text, re.MULTILINE)
    assert zeile, f"Matcher @{name} fehlt"
    return zeile.group(2).split()


def _groesse(name: str, text: str) -> int:
    block = re.search(rf"request_body\s+@{name}\s*\{{\s*max_size\s+(\d+)MB\s*\}}", text)
    assert block, f"request_body @{name} fehlt"
    return int(block.group(1))


def _trifft(muster: list, pfad: str) -> bool:
    return any(fnmatch.fnmatchcase(pfad, m) for m in muster)


def test_caddy_grenzen_je_pfad():
    text = CADDYFILE.read_text(encoding="utf-8")
    assert "max_size 100MB" not in text, "die pauschale 100-MB-Grenze ist zurueck"
    uploads, json_dateien = _matcher("uploads", text), _matcher("dateien_im_json", text)
    assert _matcher("uebrige", text) == uploads + json_dateien, \
        "@uebrige muss genau die beiden anderen Gruppen ausnehmen"
    assert _groesse("uebrige", text) <= 4
    # Die Upload-Grenze muss ueber der des Backends liegen, sonst schneidet
    # Caddy ab, bevor das Backend eine verstaendliche Meldung geben kann.
    assert _groesse("uploads", text) * 1024 * 1024 > MAX_UPLOAD_BYTES


def test_jeder_multipart_endpunkt_steht_in_der_upload_gruppe():
    """Wer einen neuen Upload-Endpunkt baut, sieht hier, dass Caddy ihn bei
    4 MB abschneiden wuerde."""
    from fastapi import UploadFile

    from server import app
    from tests._routen import api_routen

    uploads = _matcher("uploads", CADDYFILE.read_text(encoding="utf-8"))
    gefunden, fehlend = [], []
    for route in api_routen(app):
        felder = getattr(getattr(route, "dependant", None), "body_params", []) or []
        if any(getattr(getattr(f, "field_info", None), "annotation", None) is UploadFile
               for f in felder):
            gefunden.append(route.path)
            if not _trifft(uploads, re.sub(r"\{[^}]+\}", "x", route.path)):
                fehlend.append(route.path)
    # Selbsttest: sonst bestuende der Sucher leer, wenn sich die Erkennung aendert.
    assert len(gefunden) >= 3, gefunden
    assert not fehlend, f"Upload-Endpunkte ohne Caddy-Freigabe: {fehlend}"
