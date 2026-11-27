"""
Firmenname und Logo im Rahmen der Anwendung (2026-11-27).

`GET /api/public/branding` liefert ohne Anmeldung genau zwei Angaben aus den
Firmendaten: `company_name` (leer -> `None`) und `logo_data`, aber nur als
`data:image/…`-Wert. Anmeldeseite, Startseite und Seitenleiste zeigen damit
das hochgeladene Logo statt eines festen Zeichens.

* **`logo_url` geht nie hinaus**: ein fremdes Bild blockiert die CSP ohnehin,
  und eine fremde Adresse soll nicht oeffentlich werden.
* **data-URL im JSON statt eigener Bild-Antwort**: ein SVG unter einer eigenen
  Adresse in unserem Origin koennte beim direkten Aufruf Skript ausfuehren.
* Die Positivliste des Impressums (`OEFFENTLICHE_FELDER`) bleibt unberuehrt -
  das haelt `test_oeffentliche_angaben.py` fest.

Geprueft wird wie dort in einem eigenen Prozess gegen eine Wegwerf-Datenbank.
"""
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "firmenauftritt-test-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend" / "src"
sys.path.insert(0, str(BACKEND))

from routes.oeffentlich import OEFFENTLICHE_FELDER  # noqa: E402

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")

LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

_LAUF = r"""
import json, os, sys
from pymongo import MongoClient
import server
from starlette.testclient import TestClient
firma = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]].company_settings
logo = sys.argv[1]
aus = {}
with TestClient(server.app) as c:
    def holen(name):
        r = c.get("/api/public/branding")
        aus[name] = {"status": r.status_code, "json": r.json(), "roh": r.text,
                     "cache": r.headers.get("cache-control")}
    holen("leer")
    firma.insert_one({
        "id": "f1", "company_name": "  Folien Muster  ", "logo_data": logo,
        "logo_url": "https://geheim.example/l.png", "iban": "DE00GEHEIM",
        "tax_number": "GEHEIM/123", "street": "Geheimweg 1"})
    holen("voll")
    firma.update_one({"id": "f1"}, {"$set": {"company_name": "   ",
                                             "logo_data": "javascript:alert(1)"}})
    holen("unbrauchbar")
    firma.update_one({"id": "f1"}, {"$set": {"company_name": None, "logo_data": ""}})
    holen("geleert")
print(json.dumps(aus))
"""


@pytest.fixture(scope="module")
def lauf():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    try:
        MongoClient(MONGO_URL, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError as exc:
        pytest.skip(f"Keine MongoDB erreichbar: {exc}")
    db_name = "wawi_firmenauftritt_test_" + uuid.uuid4().hex[:8]
    env = {**os.environ, "MONGO_URL": MONGO_URL, "DB_NAME": db_name, "JWT_SECRET": "f" * 40,
           "RESEND_API_KEY": ""}
    try:
        ergebnis = subprocess.run([sys.executable, "-c", _LAUF, LOGO], cwd=BACKEND, env=env,
                                  capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert ergebnis.returncode == 0, ergebnis.stderr[-3000:]
        yield json.loads(ergebnis.stdout.strip().splitlines()[-1])
    finally:
        MongoClient(MONGO_URL).drop_database(db_name)


def test_antwortet_ohne_anmeldung(lauf):
    for fall in ("leer", "voll", "unbrauchbar", "geleert"):
        assert lauf[fall]["status"] == 200, fall


def test_liefert_genau_zwei_angaben(lauf):
    for fall in ("leer", "voll", "unbrauchbar", "geleert"):
        assert set(lauf[fall]["json"]) == {"company_name", "logo_data"}, fall


def test_ohne_firmendaten_beides_none(lauf):
    assert lauf["leer"]["json"] == {"company_name": None, "logo_data": None}


def test_name_und_logo_aus_den_firmendaten(lauf):
    assert lauf["voll"]["json"] == {"company_name": "Folien Muster", "logo_data": LOGO}


def test_logo_url_und_interne_daten_bleiben_intern(lauf):
    roh = lauf["voll"]["roh"]
    assert "geheim.example" not in roh, "logo_url ist oeffentlich"
    assert "GEHEIM" not in roh and "Geheimweg" not in roh


def test_leerer_name_und_fremder_wert_werden_none(lauf):
    assert lauf["unbrauchbar"]["json"] == {"company_name": None, "logo_data": None}
    assert lauf["geleert"]["json"] == {"company_name": None, "logo_data": None}


def test_nicht_lange_zwischengespeichert(lauf):
    assert lauf["voll"]["cache"] == "no-cache"


def test_das_impressum_nennt_das_logo_weiterhin_nicht():
    assert "logo_data" not in OEFFENTLICHE_FELDER
    assert "logo_url" not in OEFFENTLICHE_FELDER


def test_das_frontend_liest_den_endpunkt_an_einer_stelle():
    """Sidebar, Anmeldung und Startseite holen Name und Logo ueber
    `shared/firmenauftritt` - nicht jede fuer sich."""
    treffer = []
    for datei in [*FRONTEND.rglob("*.js"), *FRONTEND.rglob("*.jsx")]:
        if ".test." in datei.name:
            continue
        if re.search(r"['`]/public/branding", datei.read_text(encoding="utf-8")):
            treffer.append(datei.relative_to(FRONTEND).as_posix())
    assert treffer == ["components/shared/firmenauftritt.jsx"], treffer
    for rel in ("components/Sidebar.js", "components/LoginForm.js",
                "components/LandingPage.js"):
        assert "Firmenlogo" in (FRONTEND / rel).read_text(encoding="utf-8"), rel
