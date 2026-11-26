"""
Erst den Ausgangsbeleg markieren, dann den Folgebeleg anlegen (AUDIT.md #32).

Beide Rechnungswege fuegten den **neuen** Beleg zuerst ein und aenderten
danach das Original - ohne Bedingung und ohne Kompensation:

* **Storno.** Scheitert das Update, steht der Storno in der Datenbank, waehrend
  die Rechnung offen bleibt. Der zweite Klick erzeugt einen zweiten Storno mit
  eigener SR-Nummer - in einer Buchhaltung nicht mehr zu heilen.
* **Schlussrechnung.** Dasselbe ueber `vorkasse_invoice_id`.

Jetzt wird zuerst das Original markiert, mit dem **erwarteten Ausgangszustand
im Filter**. Wer als Zweiter kommt, aendert nichts mehr und bekommt einen 409
statt eines Duplikats; scheitert das Einfuegen, wird die Markierung
zurueckgenommen.

Die beiden Faelle in `purchase.py` bleiben bewusst, wie sie sind - dort traegt
der Doppelschutz aus CLAUDE.md 5.5e; siehe den letzten Test.

Integrationstest gegen die laufende API.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_REIHENFOLGE_{uuid.uuid4().hex[:8]}"


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen()


def _aufraeumen():
    """Stornierte Rechnungen sind seit #13 nicht mehr ueber die API loeschbar."""
    try:
        from pymongo import MongoClient
        url = os.environ.get("MONGO_URL")
        if not url:
            return
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [i["id"] for i in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        ids += [i["id"] for i in db.invoices.find(
            {"$or": [{"storno_of_invoice_id": {"$in": ids}},
                     {"vorkasse_invoice_id": {"$in": ids}}]}, {"id": 1})]
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:
        pass


def _rechnung(session) -> dict:
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": "", "payment_terms": "net_30",
        "notes": f"{MARKE} - Reihenfolge",
        "items": [{"article_name": "TEST_Reihenfolge", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _stand(session, invoice_id: str) -> dict:
    return session.get(f"{BASE_URL}/api/invoices/{invoice_id}", timeout=TIMEOUT).json()


def _stornos_zu(session, invoice_id: str) -> list:
    alle = session.get(f"{BASE_URL}/api/invoices", timeout=TIMEOUT).json()
    return [i for i in alle if i.get("storno_of_invoice_id") == invoice_id]


# ---------------------------------------------------------------------------
# Storno
# ---------------------------------------------------------------------------

def test_storno_funktioniert_weiter(session):
    """Bestandsverhalten - der Umbau darf den Normalfall nicht treffen."""
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    original = _stand(session, rechnung["id"])
    assert original["status"] == "storniert"
    assert original["storno_invoice_id"] == r.json()["id"]


def test_nur_ein_storno_je_rechnung(session):
    """Der zweite Versuch darf keine zweite SR-Nummer verbrauchen."""
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno",
                        timeout=TIMEOUT).status_code == 200

    zweiter = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=TIMEOUT)
    assert zweiter.status_code in (400, 409), zweiter.text
    assert len(_stornos_zu(session, rechnung["id"])) == 1


def test_gleichzeitige_stornos_ergeben_nur_einen(session):
    """Das Fenster zwischen Pruefung und Markierung - jetzt zu."""
    rechnung = _rechnung(session)

    def stornieren(_):
        s = requests.Session()
        s.headers.update(session.headers)
        return s.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno",
                      timeout=TIMEOUT).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(stornieren, range(2)))

    assert codes.count(200) == 1, f"Codes: {codes}"
    assert len(_stornos_zu(session, rechnung["id"])) == 1, "zwei Storno-Belege entstanden"


# ---------------------------------------------------------------------------
# Schlussrechnung
# ---------------------------------------------------------------------------

def test_nur_eine_schlussrechnung_je_vorkasse(session):
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                        json={"vorkasse_amount": 595.0}, timeout=TIMEOUT).status_code == 200

    erste = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                         json={"notes": MARKE}, timeout=TIMEOUT)
    assert erste.status_code == 200, erste.text

    zweite = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                          json={"notes": MARKE}, timeout=TIMEOUT)
    assert zweite.status_code == 409, zweite.text


def test_gleichzeitige_schlussrechnungen_ergeben_nur_eine(session):
    rechnung = _rechnung(session)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                        json={"vorkasse_amount": 595.0}, timeout=TIMEOUT).status_code == 200

    def anlegen(_):
        s = requests.Session()
        s.headers.update(session.headers)
        return s.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                      json={"notes": MARKE}, timeout=TIMEOUT).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(anlegen, range(2)))

    assert codes.count(200) == 1, f"Codes: {codes}"


# ---------------------------------------------------------------------------
# Warum purchase.py bewusst so bleibt
# ---------------------------------------------------------------------------

def test_bestellung_hat_ihren_doppelschutz_woanders():
    """`purchase.py` legt die AB **nach** dem Statuswechsel an.

    Bricht sie ab, steht die Bestellung auf `ordered` ohne AB - **und ein
    zweiter Klick heilt das**: der AB-Schritt (`_abs_bei_bestellt`, eine AB je
    Angebot, CLAUDE.md 5.5e) laeuft erneut und findet ueber
    `vorhandene_ab_des_angebots` heraus, ob es die AB schon gibt - dann haengt
    er nur an (`ab_anhaengen`, idempotent); ohne Angebot schaut
    `_ab_aus_bestellung` zuerst nach der vorhandenen. Eine zweite AB entsteht
    also nicht (`test_eine_ab_je_angebot.test_zweiter_klick_keine_zweite_ab`).

    Deshalb bleibt die Reihenfolge dort, wie sie ist: sie umzudrehen braechte
    das spiegelbildliche Risiko (eine AB ohne bestellte Bestellung) ohne
    Gewinn - und ginge quer durch einen Endpunkt, der in derselben
    Schreiboperation auch Lieferantenwechsel und Lieferdetails erledigt.

    Der Test haelt fest, woran das haengt: fallen diese Waechter weg, traegt
    die Reihenfolge nicht mehr. Bis 2026-11-26 hiessen sie `existing_conf`,
    `adopt_orphan_confirmation` und `order_positions_already_confirmed` und
    standen im Endpunkt selbst.
    """
    import inspect
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ.setdefault("JWT_SECRET", "test-secret")
    os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")
    from routes import purchase

    assert "_abs_bei_bestellt(" in inspect.getsource(purchase.update_purchase_order)
    schritt = inspect.getsource(purchase._abs_bei_bestellt)
    for wache in ("vorhandene_ab_des_angebots(", "ab_anhaengen(", "_ab_aus_bestellung("):
        assert wache in schritt, f"{wache} fehlt - dann traegt die Reihenfolge nicht mehr"
    ohne_angebot = inspect.getsource(purchase._ab_aus_bestellung)
    assert "vorhanden" in ohne_angebot and "DuplicateKeyError" in ohne_angebot
