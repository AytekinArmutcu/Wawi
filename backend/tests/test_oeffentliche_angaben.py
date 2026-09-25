"""
Impressum und Datenschutzerklaerung nennen den Betreiber (AUDIT.md #121).

Bis 2026-09-25 standen beide Seiten fest im Frontend: der Entwickler als
Verantwortlicher und Anbieter, Kleinunternehmerregelung, "technisch
notwendige Cookies" (die Anwendung setzt keine), eine Registrierung (gibt es
nicht) - und weder Resend noch Make.com als Empfaenger. Jetzt liefert
`GET /api/public/imprint` ohne Anmeldung:

* den Betreiber aus den Firmendaten, **nur** die Felder aus
  `OEFFENTLICHE_FELDER` (keine Bankverbindung, keine Steuernummer),
* die eingerichteten Empfaenger aus `auskunft.EMPFAENGER`,
* die Frist des Versandprotokolls (#120).

Geprueft wird der Endpunkt in einem eigenen Prozess gegen eine
Wegwerf-Datenbank, dazu Sucher ueber die Seiten.
"""
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "oeffentlich-test-" + "x" * 30)

BACKEND = Path(__file__).resolve().parents[1]
FRONTEND = BACKEND.parent / "frontend" / "src" / "components"
sys.path.insert(0, str(BACKEND))

from routes.helpers.auskunft import EMPFAENGER, EMPFAENGER_SCHALTER  # noqa: E402
from routes.oeffentlich import OEFFENTLICHE_FELDER, empfaenger_im_betrieb  # noqa: E402

MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")

#: Was nie oeffentlich werden darf, obwohl es in den Firmendaten steht.
INTERN = ("iban", "bic", "bank_name", "tax_number", "tax_office", "logo_data", "logo_url", "fax")


# ---------------------------------------------------------------------------
# Empfaenger
# ---------------------------------------------------------------------------

def test_jeder_empfaenger_hat_schalter_und_sitz():
    assert set(EMPFAENGER_SCHALTER) == {e["dienst"] for e in EMPFAENGER}
    for eintrag in EMPFAENGER:
        assert eintrag.get("sitz"), eintrag["dienst"]
        for variable in EMPFAENGER_SCHALTER[eintrag["dienst"]]:
            assert variable in eintrag["aktiv_wenn"], (eintrag["dienst"], variable)


def test_nur_eingerichtete_empfaenger_werden_genannt():
    def dienste(umgebung):
        return [e["dienst"] for e in empfaenger_im_betrieb(umgebung)]

    assert dienste({}) == ["Steuerberatung (DATEV)"]
    assert dienste({"RESEND_API_KEY": "  "}) == ["Steuerberatung (DATEV)"]
    assert dienste({"RESEND_API_KEY": "re_x"}) == ["Resend", "Steuerberatung (DATEV)"]
    assert dienste({"MAKE_PRICECALC_WEBHOOK_URL": "https://x"}) == \
        ["Make.com", "Steuerberatung (DATEV)"]
    assert "aktiv_wenn" not in empfaenger_im_betrieb({})[0], \
        "die Konfigurationshinweise gehoeren nicht auf die oeffentliche Seite"


# ---------------------------------------------------------------------------
# Der Endpunkt
# ---------------------------------------------------------------------------

_LAUF = r"""
import json, os
from pymongo import MongoClient
import server
from starlette.testclient import TestClient
aus = {}
with TestClient(server.app) as c:
    aus["leer"] = c.get("/api/public/imprint").json()
    MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]].company_settings.insert_one({
        "id": "f1", "company_name": "Folien Muster", "legal_form": "GmbH",
        "street": "Hauptstr. 1", "postal_code": "44787", "city": "Bochum", "country": "Deutschland",
        "phone": "0234 1", "email": "info@muster.example", "website": "muster.example",
        "managing_director": "Erika Muster", "vat_id": "DE123456789",
        "commercial_register": "Amtsgericht Bochum", "commercial_register_number": "HRB 1",
        "iban": "DE00GEHEIM", "bic": "GEHEIMBIC", "bank_name": "Geheimbank",
        "tax_number": "GEHEIM/123", "tax_office": "Geheimamt", "fax": "GEHEIMFAX",
        "logo_data": "data:image/png;base64,GEHEIM", "logo_url": "https://geheim.example/l.png"})
    antwort = c.get("/api/public/imprint")
    aus["status"] = antwort.status_code
    aus["voll"] = antwort.json()
    aus["roh"] = antwort.text
    aus["firmendaten_ohne_login"] = c.get("/api/company-settings").status_code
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
    db_name = "wawi_impressum_test_" + uuid.uuid4().hex[:8]
    env = {**os.environ, "MONGO_URL": MONGO_URL, "DB_NAME": db_name, "JWT_SECRET": "i" * 40,
           "RESEND_API_KEY": "", "MAKE_TRANSPORT_WEBHOOK_URL": "https://hook.example/t",
           "MAKE_PRICECALC_WEBHOOK_URL": "", "SENT_EMAILS_AUFBEWAHRUNG_TAGE": "2192"}
    try:
        ergebnis = subprocess.run([sys.executable, "-c", _LAUF], cwd=BACKEND, env=env,
                                  capture_output=True, text=True, encoding="utf-8", timeout=180)
        assert ergebnis.returncode == 0, ergebnis.stderr[-3000:]
        yield json.loads(ergebnis.stdout.strip().splitlines()[-1])
    finally:
        MongoClient(MONGO_URL).drop_database(db_name)


def test_ohne_firmendaten_gibt_es_keinen_betreiber(lauf):
    assert lauf["leer"]["betreiber"] is None


def test_der_betreiber_kommt_aus_den_firmendaten_ohne_anmeldung(lauf):
    assert lauf["status"] == 200
    betreiber = lauf["voll"]["betreiber"]
    assert set(betreiber) == set(OEFFENTLICHE_FELDER)
    assert betreiber["company_name"] == "Folien Muster"
    assert betreiber["vat_id"] == "DE123456789"
    assert betreiber["managing_director"] == "Erika Muster"


def test_interne_firmendaten_bleiben_intern(lauf):
    assert "GEHEIM" not in lauf["roh"], "Bankverbindung, Steuernummer oder Logo sind oeffentlich"
    assert not set(INTERN) & set(OEFFENTLICHE_FELDER)
    assert lauf["firmendaten_ohne_login"] == 401, "die Firmendaten selbst bleiben geschuetzt"


def test_empfaenger_und_frist_folgen_der_konfiguration(lauf):
    assert [e["dienst"] for e in lauf["voll"]["empfaenger"]] == \
        ["Make.com", "Steuerberatung (DATEV)"]
    assert lauf["voll"]["versandprotokoll_tage"] == 2192


# ---------------------------------------------------------------------------
# Die Seiten
# ---------------------------------------------------------------------------

SEITEN = ("ImpressumPage.js", "DatenschutzPage.js")


def _quelle(name):
    return (FRONTEND / name).read_text(encoding="utf-8")


@pytest.mark.parametrize("seite", SEITEN)
def test_die_seiten_lesen_den_betreiber(seite):
    quelle = _quelle(seite)
    assert "useBetreiber" in quelle
    for alt in ("Armutcu", "Gahlensche", "1590", "Kleinunternehmer",
                "ec.europa.eu/consumers/odr", "technisch notwendige Cookies",
                "ist eine Registrierung erforderlich"):
        assert alt not in quelle, f"{seite}: {alt!r} steht noch drin"


def test_die_startseite_nennt_als_kontakt_den_betreiber():
    quelle = _quelle("LandingPage.js")
    assert "useBetreiber" in quelle
    for alt in ("Gahlensche", "1590 6482427", "<li>info@aytekin-armutcu.de</li>"):
        assert alt not in quelle, alt


def test_das_frontend_liest_nur_oeffentliche_felder():
    """Jedes `betreiber.<feld>` in Seiten und Rahmen muss der Endpunkt liefern -
    sonst bliebe eine Zeile still leer."""
    gelesen = set()
    for datei in list(SEITEN) + ["LandingPage.js", "legal/RechtlicheSeite.jsx",
                                 "legal/useBetreiber.js"]:
        gelesen |= set(re.findall(r"betreiber\.([a-z_]+)", _quelle(datei)))
    assert gelesen, "Sucher findet nichts"
    assert gelesen <= set(OEFFENTLICHE_FELDER), gelesen - set(OEFFENTLICHE_FELDER)
