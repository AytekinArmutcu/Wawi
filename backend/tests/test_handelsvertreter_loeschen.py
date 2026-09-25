"""
Handelsvertreter werden nicht mehr hart geloescht (AUDIT.md #85).

`DELETE /commission-partners/{id}` war die letzte Loeschung im System, die
noch ein blankes `delete_one` war. Hing eine Provision daran, zeigte
`commissions.partner_id` danach ins Leere, und die Provisionsabrechnung - ein
Buchungsbeleg - verlor ihren Empfaenger. Wer das wusste, loeschte nie; dann
gab es fuer diese Personengruppe gar keine Loeschung.

Jetzt gilt derselbe Weg wie bei Kunde und Lieferant: ohne Provision wird der
Satz geloescht, mit Provision gesperrt und von den Kontaktdaten befreit. Name
und Anschrift bleiben als Empfaenger der Abrechnung.

Die API-Tests legen ihre Partner selbst an; die Provision schreiben sie direkt
in die Datenbank des laufenden Dienstes (`DB_NAME`), weil `POST /commissions`
eine bezahlte Rechnung verlangt. Aufgeraeumt wird nur, was dieser Lauf
erzeugt hat - erkennbar an der Marke.
"""
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest
import requests
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 60
MARKE = f"TESTHV{uuid.uuid4().hex[:8].upper()}"


# ---------------------------------------------------------------------------
# Sucher: keine harte Loeschung mehr
# ---------------------------------------------------------------------------

_HART = re.compile(r"db\.commission_partners\.delete_(one|many)")


def _harte_loeschungen(quelle: str) -> list:
    return [z.strip() for z in quelle.splitlines()
            if not z.lstrip().startswith("#") and _HART.search(z)]


def test_sucher_findet_die_alte_zeile():
    alt = '    result = await db.commission_partners.delete_one({"id": partner_id})'
    assert _harte_loeschungen(alt)


def test_kein_endpunkt_loescht_einen_handelsvertreter_hart():
    offen = []
    for datei in sorted((BACKEND / "routes").glob("*.py")):
        for zeile in _harte_loeschungen(datei.read_text(encoding="utf-8")):
            offen.append(f"{datei.name}: {zeile[:80]}")
    assert not offen, "harte Loeschung eines Handelsvertreters:\n  " + "\n  ".join(offen)


# ---------------------------------------------------------------------------
# Die Regel
# ---------------------------------------------------------------------------

def _loeschen():
    from routes.helpers import loeschen
    return loeschen


def test_name_und_anschrift_bleiben_die_kontaktdaten_gehen():
    loeschen = _loeschen()
    neu = loeschen.partner_pseudonym({"id": "p1", "name": "Hans Vertreter",
                                      "company": "HV GmbH", "street": "Weg",
                                      "city": "Ort", "vat_id": "DE1",
                                      "email": "hans@hv.de", "phone": "0123"})
    for bleibt in ("name", "company", "street", "house_number", "postal_code",
                   "city", "vat_id"):
        assert bleibt not in neu, f"{bleibt} wuerde ueberschrieben"
    assert neu["email"] is None and neu["phone"] is None
    assert neu["is_active"] is False and neu["geloescht_am"]


def test_das_modell_fuehrt_geloescht_am():
    """Sonst strippt das `response_model` es weg (dieselbe Falle wie #18)."""
    from models import CommissionPartner
    assert CommissionPartner(name="x", geloescht_am="2026-09-25").geloescht_am


def test_ein_gesperrter_partner_ist_nicht_aenderbar():
    loeschen = _loeschen()
    with pytest.raises(HTTPException) as fehler:
        loeschen.assert_nicht_pseudonymisiert({"geloescht_am": "2026-09-25"},
                                              "Dieser Handelsvertreter")
    assert fehler.value.status_code == 409


# ---------------------------------------------------------------------------
# Der Ablauf gegen die laufende API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    s.close()


@pytest.fixture(scope="module")
def db():
    from pymongo import MongoClient
    client = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=3000)
    datenbank = client[os.environ.get("DB_NAME", "business_central")]
    yield datenbank
    datenbank.commissions.delete_many({"customer_id": MARKE})
    datenbank.commission_partners.delete_many({"name": {"$regex": f"^{MARKE}"}})
    client.close()


def _partner(session) -> dict:
    r = session.post(f"{BASE_URL}/api/commission-partners", json={
        "name": f"{MARKE} Hans Vertreter", "company": f"{MARKE} HV GmbH",
        "street": "Vertreterweg", "house_number": "1", "postal_code": "12345",
        "city": "Musterstadt", "email": "hans@hv-test.example.com", "phone": "0123 45",
    }, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _provision(db, partner_id):
    jetzt = datetime.now(timezone.utc)
    db.commissions.insert_one({
        "id": str(uuid.uuid4()), "partner_id": partner_id, "invoice_id": "rg-" + MARKE,
        "customer_id": MARKE, "commission_amount": 30.0, "commission_rate": 3.0,
        "invoice_amount": 1000.0, "commission_date": jetzt, "period_start": jetzt,
        "period_end": jetzt, "status": "calculated", "created_at": jetzt,
    })


def _liste(session, **params):
    r = session.get(f"{BASE_URL}/api/commission-partners", params=params, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {p["id"]: p for p in r.json()}


@braucht_api
def test_ohne_provision_wird_wirklich_geloescht(session, db):
    partner = _partner(session)
    r = session.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json().get("art") == "geloescht"
    assert db.commission_partners.count_documents({"id": partner["id"]}) == 0


@braucht_api
def test_mit_provision_bleibt_der_empfaenger_stehen(session, db):
    partner = _partner(session)
    _provision(db, partner["id"])

    r = session.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json().get("art") == "pseudonymisiert", r.text

    satz = db.commission_partners.find_one({"id": partner["id"]})
    assert satz is not None, "der Empfaenger der Abrechnung ist weg"
    assert satz["name"] == partner["name"] and satz["city"] == "Musterstadt"
    assert satz.get("email") is None and satz.get("phone") is None
    assert satz["geloescht_am"] and satz["is_active"] is False

    # Nicht mehr zur Wahl, aber fuer die alten Abrechnungen lesbar.
    assert partner["id"] not in _liste(session)
    gesperrt = _liste(session, geloescht="true")[partner["id"]]
    assert gesperrt["geloescht_am"]

    r = session.get(f"{BASE_URL}/api/commissions/report/{partner['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text


@braucht_api
def test_ein_gesperrter_partner_laesst_sich_nicht_wiederbeleben(session, db):
    partner = _partner(session)
    _provision(db, partner["id"])
    session.delete(f"{BASE_URL}/api/commission-partners/{partner['id']}", timeout=TIMEOUT)

    r = session.put(f"{BASE_URL}/api/commission-partners/{partner['id']}", json={
        "name": partner["name"], "email": "neu@hv-test.example.com", "is_active": True,
    }, timeout=TIMEOUT)
    assert r.status_code == 409, r.text
    assert db.commission_partners.find_one({"id": partner["id"]}).get("email") is None

    r = session.post(f"{BASE_URL}/api/commissions", json={
        "partner_id": partner["id"], "invoice_id": "gibt-es-nicht",
    }, timeout=TIMEOUT)
    assert r.status_code == 409, r.text


# ---------------------------------------------------------------------------
# Die Oberflaeche
# ---------------------------------------------------------------------------

FRONTEND = BACKEND.parent / "frontend" / "src" / "components"


def test_die_provisionsliste_kennt_auch_gesperrte_partner():
    """Sonst stuende an jeder alten Provision „Unbekannt"."""
    quelle = (FRONTEND / "commissions" / "useCommissions.js").read_text(encoding="utf-8")
    assert "geloescht: true" in quelle


def test_gesperrte_partner_stehen_nicht_zur_wahl():
    seite = (FRONTEND / "CommissionsPage.js").read_text(encoding="utf-8")
    assert "!p.geloescht_am" in seite, "die Partnertabelle zeigte gesperrte Partner"
    auswahl = (FRONTEND / "commissions" / "CommissionModal.jsx").read_text(encoding="utf-8")
    assert "!p.geloescht_am" in auswahl, "fuer gesperrte Partner liesse sich eine Provision anlegen"
