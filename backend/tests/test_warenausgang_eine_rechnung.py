"""
Je Fracht hoechstens eine Ausgangsrechnung (AUDIT.md #63).

`PUT /warehouse/outgoing/update-status` legte bei **jedem** Wechsel auf
`picked_up` eine Rechnung an. Der Warenausgang hat einen Zurueck-Knopf, und
"Abgeholt" -> "Bereit" -> "Abgeholt" ergab zwei Rechnungen mit eigener Nummer
ueber dieselbe Ware. Ein Doppelklick genuegte ebenso.

Die Rueckwaertsschritte bleiben erlaubt - sie sind gewollt. Geprueft wird,
dass sie keine zweite Rechnung mehr erzeugen, und dass nach dem Loeschen der
Rechnung wieder eine entstehen darf.

Integrationstest gegen die laufende API.
"""
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen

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


@pytest.fixture
def aufraeumen(session):
    ids = {"invoices": [], "freights": [], "orders": [], "customers": [], "suppliers": []}
    yield ids
    for iid in ids["invoices"]:
        session.delete(f"{BASE_URL}/api/invoices/{iid}", timeout=TIMEOUT)
    for fid in ids["freights"]:
        session.delete(f"{BASE_URL}/api/registered-freight/{fid}", timeout=TIMEOUT)
    for oid in ids["orders"]:
        session.delete(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=TIMEOUT)
    bestellungen_direkt_entfernen(ids["orders"])
    for cid in ids["customers"]:
        session.delete(f"{BASE_URL}/api/customers/{cid}", timeout=TIMEOUT)
    for sid in ids["suppliers"]:
        session.delete(f"{BASE_URL}/api/suppliers/{sid}", timeout=TIMEOUT)


def _fracht_im_warenausgang(session, aufraeumen) -> tuple:
    """Bestellung -> Wareneingang -> Logistik -> Fracht, bis "Bereit zur
    Abholung". Gibt (Fracht-ID, Firmenname des Kunden) zurueck; ueber den
    Namen lassen sich die Rechnungen genau dieses Tests zaehlen."""
    suffix = uuid.uuid4().hex[:8]
    firma = f"Warenausgang GmbH {suffix}"
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-WA-{suffix}",
        "first_name": "Warenausgang", "last_name": f"Kunde_{suffix}",
        "company": firma,
    })
    assert kunde.status_code == 200, kunde.text
    kunde_id = kunde.json()["id"]
    aufraeumen["customers"].append(kunde_id)

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-WA-{suffix}", "name": f"Warenausgang Lieferant {suffix}",
    })
    assert lieferant.status_code == 200, lieferant.text
    aufraeumen["suppliers"].append(lieferant.json()["id"])

    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde_id,
        "supplier_id": lieferant.json()["id"],
        "status_target": "ordered",
        "items": [{
            "article_id": f"art-{suffix}",
            "article_name": f"TEST_Warenausgang {suffix}",
            "quantity": 10000,
            "purchase_price_per_1000": 100,
            "sales_price_per_1000": 150,
            "width": 200, "length": 300,
            "material": "pet", "material_thickness": 80,
            "print_sides": "one_sided", "color_count": "4",
        }],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    aufraeumen["orders"].append(order_id)

    for r in (
        session.put(f"{BASE_URL}/api/production-plan/{order_id}/items/0/delivered-quantity",
                    json={"delivered_quantity": 10000}, timeout=TIMEOUT),
        session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                    json={"items": [{"order_id": order_id, "item_index": 0,
                                     "delivered_quantity": 10000}]}),
        session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                     json={"items": [{"order_id": order_id, "item_index": 0}]}),
    ):
        assert r.status_code == 200, r.text

    items = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                        timeout=TIMEOUT)
    assert items.status_code == 200, items.text
    ids = [p["id"] for p in items.json() if p.get("purchase_order_id") == order_id]
    assert ids, "keine Logistik-Position zur Bestellung gefunden"

    fracht = session.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test-Spedition",
        "customer_id": kunde_id,
        "customer_name": firma,
        "packing_item_ids": ids,
        "skip_auto_delivery_note": True,
    })
    assert fracht.status_code == 200, fracht.text
    fracht_id = fracht.json()["id"]
    aufraeumen["freights"].append(fracht_id)

    for status in ("labeled", "ready"):
        r = _status(session, fracht_id, status)
        assert r.status_code == 200, r.text
    return fracht_id, firma


def _status(session, fracht_id: str, status: str):
    return session.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                       json={"freight_id": fracht_id, "new_status": status})


def _rechnungen(session, firma: str) -> list:
    r = session.get(f"{BASE_URL}/api/invoices", params={"q": firma, "limit": 100},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [i for i in r.json() if i.get("customer_name") == firma]


def test_zurueck_und_wieder_abgeholt_ergibt_eine_rechnung(session, aufraeumen):
    """Der Kern des Befunds - der Weg ueber den Zurueck-Knopf."""
    fracht_id, firma = _fracht_im_warenausgang(session, aufraeumen)

    erste = _status(session, fracht_id, "picked_up")
    assert erste.status_code == 200, erste.text
    nummer = erste.json().get("invoice_number")
    assert nummer, f"keine Rechnung beim ersten Abholen: {erste.json()}"
    aufraeumen["invoices"].extend(i["id"] for i in _rechnungen(session, firma))

    assert _status(session, fracht_id, "ready").status_code == 200
    zweite = _status(session, fracht_id, "picked_up")
    assert zweite.status_code == 200, zweite.text

    rechnungen = _rechnungen(session, firma)
    aufraeumen["invoices"].extend(i["id"] for i in rechnungen)
    assert len(rechnungen) == 1, [i["invoice_number"] for i in rechnungen]
    # Die zweite Antwort meldet die bestehende, nicht eine neue.
    assert "invoice_number" not in zweite.json(), zweite.json()
    assert zweite.json().get("invoice_existing") == nummer


def test_doppelklick_ergibt_eine_rechnung(session, aufraeumen):
    """Zwei gleichzeitige Klicks auf "Abgeholt"."""
    fracht_id, firma = _fracht_im_warenausgang(session, aufraeumen)

    def klick(_):
        s = requests.Session()
        s.headers.update(session.headers)
        return _status(s, fracht_id, "picked_up").status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(pool.map(klick, range(4)))
    assert all(c == 200 for c in codes), codes

    rechnungen = _rechnungen(session, firma)
    aufraeumen["invoices"].extend(i["id"] for i in rechnungen)
    assert len(rechnungen) == 1, [i["invoice_number"] for i in rechnungen]


def test_nach_dem_loeschen_entsteht_wieder_eine(session, aufraeumen):
    """Die Sperre darf nicht zu viel sperren: wer die Auto-Rechnung loescht,
    um sie zu ersetzen, bekommt beim naechsten "Abgeholt" eine neue."""
    fracht_id, firma = _fracht_im_warenausgang(session, aufraeumen)

    erste = _status(session, fracht_id, "picked_up")
    alte = erste.json().get("invoice_id")
    assert alte, erste.json()
    r = session.delete(f"{BASE_URL}/api/invoices/{alte}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    assert _status(session, fracht_id, "ready").status_code == 200
    zweite = _status(session, fracht_id, "picked_up")
    assert zweite.status_code == 200, zweite.text
    neue = zweite.json().get("invoice_id")
    assert neue and neue != alte, zweite.json()

    rechnungen = _rechnungen(session, firma)
    aufraeumen["invoices"].extend(i["id"] for i in rechnungen)
    assert [i["id"] for i in rechnungen] == [neue]
