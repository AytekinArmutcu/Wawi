"""
"Gutschrift verrechnen" tilgt die Rechnung, und nur die des eigenen Kunden (AUDIT.md #89).

`PUT /credit-notes/{id}/settle` mit `verrechnung` setzte nur die Gutschrift
auf `verrechnet`. Die Rechnung bekam weder Zahlung noch `paid_amount`: sie
blieb offen und wurde gemahnt. Und weder dieser Weg noch `confirm-payment`
prueften, ob Gutschrift und Rechnung zum selben Kunden gehoeren - ein Guthaben
von Kunde B konnte eine Rechnung von Kunde A tilgen.

Integrationstest gegen die laufende API. Aufgeraeumt wird direkt ueber die
Datenbank (bezahlte Rechnungen sind ueber die API nicht mehr loeschbar,
CLAUDE.md 5.6a), ausschliesslich ueber die Marke.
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
MARKE = f"TEST_GSVERR_{uuid.uuid4().hex[:8]}"

#: 1.000 netto, 19 % - brutto 1.190.
RECHNUNG_NETTO = 1000.0
#: 500 netto, 19 % - brutto 595.
GUTSCHRIFT_BRUTTO = 595.0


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
        ids += [r["id"] for r in db.invoices.find({"storno_of_invoice_id": {"$in": ids}}, {"id": 1})]
        db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        db.customers.delete_many({"company": {"$regex": MARKE}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf nie den Lauf kippen
        pass


def _kunde(session) -> str:
    suffix = uuid.uuid4().hex[:6]
    r = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-GSV-{suffix}", "company": f"{MARKE} {suffix}",
        "first_name": "Gutschrift", "last_name": "Test",
        "billing_address": {"address_type": "billing", "street": "Teststr. 1",
                            "city": "Testort", "postal_code": "10000", "country": "DE"},
    })
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _rechnung(session, kunde_id, netto=RECHNUNG_NETTO) -> dict:
    r = session.post(f"{BASE_URL}/api/invoices", timeout=TIMEOUT, json={
        "invoice_type": "outgoing", "customer_id": kunde_id, "payment_terms": "net_30",
        "notes": f"{MARKE} - Verrechnung",
        "items": [{"article_name": "TEST_Verrechnung", "quantity": 10000,
                   "price_per_1000": netto / 10, "total_price": netto, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()


def _gutschrift(session, kunde_id) -> str:
    """Offene Gutschrift ueber 595 EUR, an einer eigenen Rechnung des Kunden."""
    traeger = _rechnung(session, kunde_id)
    r = session.post(f"{BASE_URL}/api/credit-notes", timeout=TIMEOUT, json={
        "original_invoice_id": traeger["id"], "reason": "complaint",
        "items": [{"article_name": "TEST_Verrechnung", "quantity": 10000,
                   "price_per_1000": 50.0, "total_price": 500.0, "tax_rate": 19.0}],
    })
    assert r.status_code in (200, 201), r.text
    return r.json()["id"]


def _verrechnen(session, cn_id, invoice_id):
    return session.put(f"{BASE_URL}/api/credit-notes/{cn_id}/settle", timeout=TIMEOUT,
                       json={"settlement_type": "verrechnung", "invoice_id": invoice_id})


def _lesen(session, invoice_id) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _info(session, invoice_id) -> dict:
    r = session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _gs(session, cn_id) -> dict:
    r = session.get(f"{BASE_URL}/api/credit-notes/{cn_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Die Verrechnung tilgt
# ---------------------------------------------------------------------------

def test_verrechnung_tilgt_die_rechnung(session):
    """Der Kern des Befunds: vorher blieb `paid_amount` leer und der
    Restbetrag bei 1.190."""
    kunde = _kunde(session)
    rechnung, gs = _rechnung(session, kunde), _gutschrift(session, kunde)

    r = _verrechnen(session, gs, rechnung["id"])
    assert r.status_code == 200, r.text

    nachher = _lesen(session, rechnung["id"])
    assert nachher["paid_amount"] == pytest.approx(GUTSCHRIFT_BRUTTO)
    assert len(nachher["payments"]) == 1
    zahlung = nachher["payments"][0]
    assert zahlung["amount"] == 0
    assert zahlung["credit_amount"] == pytest.approx(GUTSCHRIFT_BRUTTO)
    assert zahlung["credit_note_ids"] == [gs]
    assert nachher["status"] != "paid", "595 von 1.190 sind keine Vollzahlung"
    assert _info(session, rechnung["id"])["remaining_amount"] == pytest.approx(595.0)

    verrechnet = _gs(session, gs)
    assert verrechnet["settlement_status"] == "verrechnet"
    assert verrechnet["settled_invoice_id"] == rechnung["id"]


def test_volle_deckung_setzt_bezahlt(session):
    """Deckt die Gutschrift die Rechnung, faellt sie aus dem Mahnwesen."""
    kunde = _kunde(session)
    rechnung, gs = _rechnung(session, kunde, netto=500.0), _gutschrift(session, kunde)

    r = _verrechnen(session, gs, rechnung["id"])
    assert r.status_code == 200, r.text
    assert r.json()["invoice_status"] == "paid"
    assert _lesen(session, rechnung["id"])["status"] == "paid"
    assert _info(session, rechnung["id"])["remaining_amount"] == pytest.approx(0.0, abs=0.01)


def test_restbetrag_nach_zahlung_mit_gutschrift(session):
    """Derselbe Restbetrag auf dem anderen Weg: `confirm-payment` mit
    Gutschrift. Vorher zog `payment-info` nur den Barbetrag ab."""
    kunde = _kunde(session)
    rechnung, gs = _rechnung(session, kunde), _gutschrift(session, kunde)
    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/confirm-payment", timeout=TIMEOUT,
                     json={"amount": 100.0, "credit_note_ids": [gs], "notes": MARKE})
    assert r.status_code == 200, r.text
    assert _info(session, rechnung["id"])["remaining_amount"] == pytest.approx(1190.0 - 100.0 - 595.0)


# ---------------------------------------------------------------------------
# Nur der eigene Kunde
# ---------------------------------------------------------------------------

def test_fremde_gutschrift_laesst_sich_nicht_verrechnen(session):
    kunde_a, kunde_b = _kunde(session), _kunde(session)
    rechnung, gs = _rechnung(session, kunde_a), _gutschrift(session, kunde_b)

    r = _verrechnen(session, gs, rechnung["id"])
    assert r.status_code == 409, r.text
    assert "anderen Kunden" in r.json()["detail"]
    assert _gs(session, gs)["settlement_status"] == "offen"
    assert not _lesen(session, rechnung["id"]).get("payments")


def test_fremde_gutschrift_geht_auch_nicht_ueber_die_zahlung(session):
    kunde_a, kunde_b = _kunde(session), _kunde(session)
    rechnung, gs = _rechnung(session, kunde_a), _gutschrift(session, kunde_b)

    r = session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/confirm-payment", timeout=TIMEOUT,
                     json={"amount": 0, "credit_note_ids": [gs], "notes": MARKE})
    assert r.status_code == 409, r.text
    assert _gs(session, gs)["settlement_status"] == "offen"
    assert not _lesen(session, rechnung["id"]).get("payments")


# ---------------------------------------------------------------------------
# Was bleibt, wie es war
# ---------------------------------------------------------------------------

def test_verrechnung_auf_stornierte_rechnung_wird_abgelehnt(session):
    kunde = _kunde(session)
    rechnung, gs = _rechnung(session, kunde), _gutschrift(session, kunde)
    assert session.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno",
                        timeout=TIMEOUT).status_code == 200

    r = _verrechnen(session, gs, rechnung["id"])
    assert r.status_code == 409, r.text
    assert _gs(session, gs)["settlement_status"] == "offen"


def test_auszahlung_bleibt_wie_sie_war(session):
    kunde = _kunde(session)
    gs = _gutschrift(session, kunde)
    r = session.put(f"{BASE_URL}/api/credit-notes/{gs}/settle", timeout=TIMEOUT,
                    json={"settlement_type": "auszahlung"})
    assert r.status_code == 200, r.text
    assert _gs(session, gs)["settlement_status"] == "ausgezahlt"
