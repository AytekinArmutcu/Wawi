"""
Gleichzeitige Klicks erzeugen keine zweite AB und keine zweite Logistikposition (AUDIT.md #87).

Der Doppelschutz aus CLAUDE.md 5.5e und AUDIT.md #14 pruefte mit `find_one`
und schrieb danach - dazwischen lagen mehrere `await`, und kein Unique-Index
fing den zweiten Schreiber. Er deckte nur den Fall **nacheinander** ab:

* zweimal gleichzeitig "Bestellt" -> zwei Auftragsbestaetigungen zur Bestellung,
* "Angebot -> AB" und "Bestellt" zugleich -> eine herrenlose und eine gebundene
  AB mit denselben Positionen,
* zweimal gleichzeitig "an die Logistik" -> zwei Positionen ueber dieselbe
  Ist-Menge.

Integrationstest gegen die laufende API.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen, nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def aufraeumen(session):
    ids = {"order-confirmations": [], "purchase-orders": [], "sales-quotes": [],
           "articles": [], "customers": [], "suppliers": []}
    yield ids
    for pfad in ids:
        for oid in ids[pfad]:
            nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{oid}", timeout=TIMEOUT), f"/api/{pfad}/{oid}")
        if pfad == "purchase-orders":
            bestellungen_direkt_entfernen(ids[pfad])


@pytest.fixture(scope="module")
def stammdaten(session, aufraeumen):
    tag = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": f"DOPPELT_{tag}", "first_name": "Test", "last_name": "Kunde"})
    assert kunde.status_code in (200, 201), kunde.text
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "name": f"DOPPELT_L_{tag}"})
    assert lieferant.status_code in (200, 201), lieferant.text
    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"DOPPELT_A_{tag}"})
    assert artikel.status_code in (200, 201), artikel.text
    aufraeumen["customers"].append(kunde.json()["id"])
    aufraeumen["suppliers"].append(lieferant.json()["id"])
    aufraeumen["articles"].append(artikel.json()["article"]["id"])
    return {"kunde": kunde.json(), "lieferant": lieferant.json(),
            "artikel": artikel.json()["article"]}


def _freigegebenes_angebot(session, stammdaten, aufraeumen) -> str:
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": stammdaten["kunde"]["id"],
        "customer_name": stammdaten["kunde"]["company"],
        "items": [{
            "position_number": 1, "article_id": stammdaten["artikel"]["id"],
            "article_name": stammdaten["artikel"]["name"], "quantity": 1000,
            "price_per_1000": 100.0, "purchase_price_per_1000": 60.0,
            "width": 100, "length": 200, "staffed_prices": [{"quantity": 1000}],
            "supplier_id": stammdaten["lieferant"]["id"],
            "supplier_name": stammdaten["lieferant"]["name"],
        }],
    })
    assert r.status_code in (200, 201), r.text
    quote_id = r.json().get("id") or r.json()["quote_id"]
    aufraeumen["sales-quotes"].append(quote_id)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                        timeout=TIMEOUT).status_code == 200
    return quote_id


def _bestellung_zum_angebot(session, quote_id, aufraeumen) -> str:
    r = session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order",
                     timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    order_id = r.json()["order_id"]
    aufraeumen["purchase-orders"].append(order_id)
    return order_id


def _abs_zum_angebot(session, quote_id, aufraeumen) -> list:
    r = session.get(f"{BASE_URL}/api/order-confirmations", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    abs_ = [c for c in r.json() if c.get("sales_quote_id") == quote_id]
    for c in abs_:
        if c["id"] not in aufraeumen["order-confirmations"]:
            aufraeumen["order-confirmations"].append(c["id"])
    return abs_


def _parallel(aufrufe):
    with ThreadPoolExecutor(max_workers=len(aufrufe)) as pool:
        return list(pool.map(lambda f: f(), aufrufe))


def _zweite(session):
    s = requests.Session()
    s.headers.update(session.headers)
    return s


def _bestellt(session, order_id):
    return lambda: _zweite(session).put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                                        json={"status": "ordered"}, timeout=TIMEOUT)


def _angebot_zu_ab(session, quote_id):
    return lambda: _zweite(session).post(
        f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-confirmation", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Auftragsbestaetigung
# ---------------------------------------------------------------------------

def test_viermal_bestellt_ergibt_eine_ab(session, stammdaten, aufraeumen):
    quote_id = _freigegebenes_angebot(session, stammdaten, aufraeumen)
    order_id = _bestellung_zum_angebot(session, quote_id, aufraeumen)

    antworten = _parallel([_bestellt(session, order_id)] * 4)
    assert all(a.status_code == 200 for a in antworten), [a.text for a in antworten]

    abs_ = _abs_zum_angebot(session, quote_id, aufraeumen)
    assert len(abs_) == 1, [c.get("confirmation_number") for c in abs_]
    assert abs_[0]["purchase_order_id"] == order_id


def test_angebot_zu_ab_und_bestellt_zugleich_ergibt_eine_ab(session, stammdaten, aufraeumen):
    """Der Kreuzweg: eine herrenlose und eine gebundene AB, derselbe Auftrag."""
    quote_id = _freigegebenes_angebot(session, stammdaten, aufraeumen)
    order_id = _bestellung_zum_angebot(session, quote_id, aufraeumen)

    _parallel([_angebot_zu_ab(session, quote_id), _bestellt(session, order_id)])

    abs_ = _abs_zum_angebot(session, quote_id, aufraeumen)
    assert len(abs_) == 1, [c.get("confirmation_number") for c in abs_]


def test_viermal_angebot_zu_ab_ergibt_eine_ab(session, stammdaten, aufraeumen):
    quote_id = _freigegebenes_angebot(session, stammdaten, aufraeumen)

    antworten = _parallel([_angebot_zu_ab(session, quote_id)] * 4)
    codes = sorted(a.status_code for a in antworten)
    assert codes.count(200) == 1, [a.text for a in antworten]
    assert set(codes) <= {200, 400, 409}, codes
    assert len(_abs_zum_angebot(session, quote_id, aufraeumen)) == 1


# ---------------------------------------------------------------------------
# An die Logistik
# ---------------------------------------------------------------------------

def test_viermal_an_die_logistik_ergibt_eine_position(session, stammdaten, aufraeumen):
    tag = uuid.uuid4().hex[:8]
    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": stammdaten["kunde"]["id"], "supplier_id": stammdaten["lieferant"]["id"],
        "status_target": "ordered",
        "items": [{"article_id": f"art-{tag}", "article_name": f"TEST_Doppelt {tag}",
                   "quantity": 5000, "purchase_price_per_1000": 80, "sales_price_per_1000": 150,
                   "width": 200, "length": 300, "material": "pe", "material_thickness": 60}],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    aufraeumen["purchase-orders"].append(order_id)
    for r in (
        session.put(f"{BASE_URL}/api/production-plan/{order_id}/items/0/delivered-quantity",
                    json={"delivered_quantity": 5000}, timeout=TIMEOUT),
        session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": order_id, "item_index": 0,
                                     "delivered_quantity": 5000}]}),
    ):
        assert r.status_code == 200, r.text

    senden = lambda: _zweite(session).post(  # noqa: E731
        f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
        json={"items": [{"order_id": order_id, "item_index": 0}]})
    antworten = _parallel([senden] * 4)
    gesendet = [e for a in antworten for e in a.json()["results"] if e.get("sent")]
    assert len(gesendet) == 1, [a.text for a in antworten]

    alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                       timeout=TIMEOUT).json()
    positionen = [p for p in alle if p.get("purchase_order_id") == order_id]
    try:
        assert len(positionen) == 1, [p["quantity_production"] for p in positionen]
        assert positionen[0]["quantity_production"] == 5000
    finally:
        for p in positionen:
            session.delete(f"{BASE_URL}/api/packing-items/{p['id']}", timeout=TIMEOUT)
