"""
Speichern einer Bestellung loescht keine Wareneingangsdaten (AUDIT.md #61).

Der Weg aus dem Alltag: Wareneingang erfasst die Ist-Menge, die Position geht
an die Logistik, danach schmueckt jemand die Position auf der Bestell-
Detailseite. Die Oberflaeche schickt dabei `{...order, items}` an
`PUT /purchase-orders/{id}` (`PurchaseOrderDetailPage.js`). Bis 2026-09-24
waren danach `received_quantity`, `sent_to_logistics` und die uebrigen Felder
des Wareneingangs weg - `QuoteItem` kennt sie nicht, und der Endpunkt schrieb
das ganze Array.

Integrationstest gegen die laufende API. Die reine Zuordnungslogik prueft
`test_bewahre_serverfelder.py` ohne Datenbank.
"""
import os
import uuid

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

#: Felder, die der Wareneingang an die Position schreibt und die `QuoteItem`
#: nicht kennt.
WARENEINGANG = ("received_quantity", "sent_to_logistics", "delivered_quantity")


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
    ids = {"orders": [], "customers": [], "suppliers": []}
    yield ids
    for oid in ids["orders"]:
        session.delete(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=TIMEOUT)
    bestellungen_direkt_entfernen(ids["orders"])
    for cid in ids["customers"]:
        session.delete(f"{BASE_URL}/api/customers/{cid}", timeout=TIMEOUT)
    for sid in ids["suppliers"]:
        session.delete(f"{BASE_URL}/api/suppliers/{sid}", timeout=TIMEOUT)


def _position(nr: int) -> dict:
    return {
        "article_id": f"art-{uuid.uuid4().hex[:8]}",
        "article_name": f"TEST_Bewahren Pos {nr}",
        "quantity": 10000,
        "purchase_price_per_1000": 100,
        "sales_price_per_1000": 150,
        "width": 200,
        "length": 300,
        "material": "pet",
        "material_thickness": 80,
        "print_sides": "one_sided",
        "color_count": "4",
    }


def _bestellung_nach_wareneingang(session, aufraeumen, positionen: int = 2) -> str:
    """Bestellt, geliefert, im Wareneingang erfasst, an die Logistik gegeben."""
    suffix = uuid.uuid4().hex[:6]
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-BEW-{suffix}",
        "first_name": "Bewahren", "last_name": f"Kunde_{suffix}",
        "company": f"Bewahren GmbH {suffix}",
    })
    assert kunde.status_code == 200, kunde.text
    aufraeumen["customers"].append(kunde.json()["id"])

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-BEW-{suffix}", "name": f"Bewahren Lieferant {suffix}",
    })
    assert lieferant.status_code == 200, lieferant.text
    aufraeumen["suppliers"].append(lieferant.json()["id"])

    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"],
        "supplier_id": lieferant.json()["id"],
        "status_target": "ordered",
        "items": [_position(i) for i in range(positionen)],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    aufraeumen["orders"].append(order_id)

    for i in range(positionen):
        r = session.put(
            f"{BASE_URL}/api/production-plan/{order_id}/items/{i}/delivered-quantity",
            json={"delivered_quantity": 10000}, timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        r = session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": order_id, "item_index": i,
                                         "delivered_quantity": 9800 + i}]})
        assert r.status_code == 200, r.text
        r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                         timeout=TIMEOUT,
                         json={"items": [{"order_id": order_id, "item_index": i}]})
        assert r.status_code == 200, r.text
    return order_id


def _bestellung(session, order_id: str) -> dict:
    r = session.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_schmuecken_loescht_den_wareneingang_nicht(session, aufraeumen):
    """Der Kern des Befunds - genau der Aufruf der Detailseite."""
    order_id = _bestellung_nach_wareneingang(session, aufraeumen)
    order = _bestellung(session, order_id)
    vorher = [{f: p.get(f) for f in WARENEINGANG} for p in order["items"]]
    # Die Voraussetzung: der Wareneingang hat wirklich geschrieben.
    assert vorher[0]["received_quantity"] == 9800, vorher
    assert vorher[0]["sent_to_logistics"] is True, vorher

    items = [dict(p) for p in order["items"]]
    items[0]["decoration_name"] = "Kunde X"
    r = session.put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                    json={**order, "items": items}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    nachher = _bestellung(session, order_id)
    assert [{f: p.get(f) for f in WARENEINGANG} for p in nachher["items"]] == vorher
    assert nachher["items"][0]["decoration_name"] == "Kunde X"


def test_client_setzt_keine_ist_menge(session, aufraeumen):
    """Die Ist-Menge schreibt nur der Wareneingang. Ein mitgeschickter Wert
    aendert sie nicht - und ein weggelassener loescht sie nicht."""
    order_id = _bestellung_nach_wareneingang(session, aufraeumen, positionen=1)
    order = _bestellung(session, order_id)

    gefaelscht = [{**order["items"][0], "received_quantity": 999999,
                   "sent_to_logistics": False}]
    r = session.put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                    json={"items": gefaelscht}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    p = _bestellung(session, order_id)["items"][0]
    assert p["received_quantity"] == 9800
    assert p["sent_to_logistics"] is True

    ohne = {k: v for k, v in order["items"][0].items() if k not in WARENEINGANG}
    r = session.put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                    json={"items": [ohne]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    p = _bestellung(session, order_id)["items"][0]
    assert p["received_quantity"] == 9800
    assert p["sent_to_logistics"] is True


def test_position_bleibt_als_gesendet_markiert(session, aufraeumen):
    """Die Folge im Wareneingang. Vor dem Fix scheiterte ein zweiter Versand
    nach dem Speichern mit "No received quantity" - die Ist-Menge war weg, und
    der eigentliche Riegel aus #14 (`sent_to_logistics`) ebenso. Jetzt greift
    wieder der Riegel selbst."""
    order_id = _bestellung_nach_wareneingang(session, aufraeumen, positionen=1)
    order = _bestellung(session, order_id)
    r = session.put(f"{BASE_URL}/api/purchase-orders/{order_id}",
                    json={**order, "items": order["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    r = session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                     timeout=TIMEOUT,
                     json={"items": [{"order_id": order_id, "item_index": 0}]})
    assert r.status_code == 200, r.text
    ergebnis = r.json()["results"][0]
    assert "bereits an die Logistik" in (ergebnis.get("error") or ""), ergebnis
