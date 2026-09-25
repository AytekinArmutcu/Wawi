"""
Vorkasse nur ueber `mark-vorkasse` (AUDIT.md #60).

`is_vorkasse` und `vorkasse_amount` fehlten in `INVOICE_GESPERRT` und waren
damit ueber `PUT /invoices/{id}` frei setzbar. `create-final-invoice` liest
`vorkasse_amount` als bereits geleistete Zahlung: eine Entwurfsrechnung mit
`{"is_vorkasse": true, "vorkasse_amount": 5000}` ergab eine Schlussrechnung
mit einer Zahlung von 5.000 EUR, die nie eingegangen war.

Integrationstest gegen die laufende API. Belege, die in `paid` landen, lassen
sich ueber die API nicht mehr loeschen (#13) - sie werden am Ende direkt aus
der Datenbank genommen, hart gefiltert ueber die Laufmarke in `notes`.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30
MARKE = f"TEST_VORKASSE_{uuid.uuid4().hex[:8]}"

#: Netto 500 EUR, 19 % -> brutto 595 EUR.
BRUTTO = 595.0


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    yield s
    _aufraeumen_direkt()


def _aufraeumen_direkt():
    try:
        from pymongo import MongoClient
    except ImportError:      # pragma: no cover
        return
    url = os.environ.get("MONGO_URL")
    if not url:
        return
    try:
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        # Die Schlussrechnung traegt die Marke nicht im Text.
        ids += [r["id"] for r in db.invoices.find(
            {"vorkasse_invoice_id": {"$in": ids}}, {"id": 1})]
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf den Lauf nie kippen
        pass


def _rechnung(session) -> dict:
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing",
        "customer_id": "",
        "payment_terms": "net_30",
        "notes": f"{MARKE} - Vorkasse",
        "items": [{
            "article_name": "TEST_Vorkasse",
            "quantity": 10000,
            "price_per_1000": 50,
            "total_price": 500.0,
            "tax_rate": 19.0,
        }],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _lesen(session, invoice_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_put_setzt_keine_vorkasse(session):
    """Der Kern des Befunds: ueber PUT entsteht keine Vorkasse mehr, und damit
    auch keine Schlussrechnung mit erfundener Zahlung."""
    rechnung = _rechnung(session)
    r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT,
                    json={"is_vorkasse": True, "vorkasse_amount": 5000,
                          "notes": f"{MARKE} - Vorkasse gefaelscht"})
    assert r.status_code == 200, r.text

    gelesen = _lesen(session, rechnung["id"])
    assert gelesen.get("is_vorkasse") is False, gelesen
    assert gelesen.get("vorkasse_amount") is None, gelesen
    # Der legitime Teil des Rumpfs kommt weiter an.
    assert gelesen.get("notes", "").endswith("gefaelscht")

    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                     json={}, timeout=TIMEOUT)
    assert r.status_code == 400, r.text


def test_teil_vorkasse_laesst_sich_nicht_aufblaehen(session):
    """Eine Anzahlung, die den Beleg nicht deckt, laesst die Rechnung
    bearbeitbar. Ihr Betrag darf trotzdem nur ueber `mark-vorkasse` kommen."""
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": 100}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert _lesen(session, rechnung["id"])["status"] != "paid"

    r = session.put(f"{BASE_URL}/api/invoices/{rechnung['id']}", timeout=TIMEOUT,
                    json={"vorkasse_amount": 50000})
    assert r.status_code == 200, r.text
    assert _lesen(session, rechnung["id"])["vorkasse_amount"] == 100


def test_legitimer_weg_bleibt_offen(session):
    """Der Fix darf den vorgesehenen Ablauf nicht treffen:
    Vorkasse vermerken, dann Schlussrechnung."""
    rechnung = _rechnung(session)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/mark-vorkasse",
                     json={"vorkasse_amount": BRUTTO}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    gelesen = _lesen(session, rechnung["id"])
    assert gelesen["is_vorkasse"] is True
    assert gelesen["vorkasse_amount"] == BRUTTO

    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/create-final-invoice",
                     json={}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json().get("invoice_number")
