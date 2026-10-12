"""
Ein Muster wird genau einmal gebucht (AUDIT.md #86).

`POST /samples/packing-request/{id}/confirm` buchte erst ins Musterlager und
schrieb danach die Menge der Position **absolut** (`gelesen - Muster`).
`book_sample_in` schrieb die Mustermenge ebenfalls absolut, und es gab keinen
Unique-Index auf (Artikel, Spezifikation). Zwei gleichzeitige Bestaetigungen
buchten das Muster doppelt, zwei gleichzeitige Erstbuchungen legten zwei
Musterartikel an. `POST /samples/from-incoming` pruefte "noch verfuegbar" und
buchte ohne Bedingung - zusammen liess sich mehr zurueckbehalten, als
geliefert war.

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
def bag(session, request):
    ids = {"orders": [], "customers": [], "suppliers": [], "articles": []}

    def aufraeumen():
        alle = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500},
                           timeout=TIMEOUT).json()
        for p in alle:
            if p.get("purchase_order_id") in ids["orders"]:
                session.delete(f"{BASE_URL}/api/packing-items/{p['id']}", timeout=TIMEOUT)
        for m in session.get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json():
            if m.get("article_id") in ids["articles"]:
                # Zweistufig: erst aufbrauchen, dann loeschen (CLAUDE.md 5.5b).
                session.delete(f"{BASE_URL}/api/samples/{m['id']}", timeout=TIMEOUT)
                session.delete(f"{BASE_URL}/api/samples/{m['id']}", timeout=TIMEOUT)
        for oid in ids["orders"]:
            session.delete(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=TIMEOUT)
        bestellungen_direkt_entfernen(ids["orders"])
        for cid in ids["customers"]:
            session.delete(f"{BASE_URL}/api/customers/{cid}", timeout=TIMEOUT)
        for sid in ids["suppliers"]:
            session.delete(f"{BASE_URL}/api/suppliers/{sid}", timeout=TIMEOUT)

    request.addfinalizer(aufraeumen)
    return ids


def _bestellung(session, bag, mengen, an_logistik=True) -> dict:
    """Eine Bestellung mit einer Position je Menge, alle vom selben Artikel und
    mit derselben Spezifikation - sie landen damit im selben Muster."""
    suffix = uuid.uuid4().hex[:8]
    artikel = f"art-{suffix}"
    bag["articles"].append(artikel)
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-ME-{suffix}", "company": f"Muster Einmal GmbH {suffix}",
        "first_name": "Muster", "last_name": f"Einmal_{suffix}"})
    assert kunde.status_code == 200, kunde.text
    bag["customers"].append(kunde.json()["id"])
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-ME-{suffix}", "name": f"Muster Einmal Lieferant {suffix}"})
    assert lieferant.status_code == 200, lieferant.text
    bag["suppliers"].append(lieferant.json()["id"])

    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"], "supplier_id": lieferant.json()["id"],
        "status_target": "ordered",
        "items": [{
            "article_id": artikel, "article_name": "TEST_Muster einmal",
            "quantity": menge, "purchase_price_per_1000": 80, "sales_price_per_1000": 150,
            "width": 250, "length": 400, "material": "pe", "material_thickness": 90,
            "print_sides": "two_sided", "color_count": "2",
        } for menge in mengen],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    bag["orders"].append(order_id)

    for i, menge in enumerate(mengen):
        schritte = [
            session.put(f"{BASE_URL}/api/production-plan/{order_id}/items/{i}/delivered-quantity",
                        json={"delivered_quantity": menge}, timeout=TIMEOUT),
            session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": order_id, "item_index": i,
                                         "delivered_quantity": menge}]}),
        ]
        if an_logistik:
            schritte.append(session.post(
                f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                json={"items": [{"order_id": order_id, "item_index": i}]}))
        for r in schritte:
            assert r.status_code == 200, r.text

    positionen = sorted(
        (p for p in _positionen(session) if p.get("purchase_order_id") == order_id),
        key=lambda p: p.get("position_number") or 0)
    return {"order_id": order_id, "article_id": artikel, "positionen": positionen}


def _positionen(session) -> list:
    r = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _menge(session, pid) -> int:
    return int(next(p for p in _positionen(session) if p["id"] == pid)["quantity_production"])


def _muster(session, article_id) -> list:
    r = session.get(f"{BASE_URL}/api/samples", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [m for m in r.json() if m.get("article_id") == article_id]


def _beauftragen(session, pid, menge):
    r = session.post(f"{BASE_URL}/api/samples/from-packing-item", timeout=TIMEOUT,
                     json={"packing_item_id": pid, "quantity": menge})
    assert r.status_code == 200, r.text


def _zweite_session(session):
    s = requests.Session()
    s.headers.update(session.headers)
    return s


def _parallel(n, aufruf):
    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(aufruf, range(n)))


def test_doppelte_bestaetigung_bucht_einmal(session, bag):
    """Der Kern des Befunds: vier Klicks auf "Muster entnommen"."""
    b = _bestellung(session, bag, [20000])
    pid = b["positionen"][0]["id"]
    _beauftragen(session, pid, 100)

    antworten = _parallel(4, lambda _: _zweite_session(session).post(
        f"{BASE_URL}/api/samples/packing-request/{pid}/confirm", timeout=TIMEOUT))
    codes = sorted(a.status_code for a in antworten)
    assert codes.count(200) == 1, [a.text for a in antworten]

    assert _menge(session, pid) == 19900
    muster = _muster(session, b["article_id"])
    assert len(muster) == 1
    assert muster[0]["quantity"] == 100
    bewegungen = session.get(f"{BASE_URL}/api/samples/{muster[0]['id']}/movements",
                             timeout=TIMEOUT).json()
    assert len(bewegungen) == 1


def test_zwei_erstbuchungen_ergeben_ein_muster(session, bag):
    """Zwei Positionen derselben Spezifikation, gleichzeitig bestaetigt: ein
    Musterartikel mit der Summe, nicht zwei - und keine Menge geht verloren."""
    b = _bestellung(session, bag, [20000, 10000])
    assert len(b["positionen"]) == 2, b["positionen"]
    for p in b["positionen"]:
        _beauftragen(session, p["id"], 100)

    antworten = _parallel(2, lambda i: _zweite_session(session).post(
        f"{BASE_URL}/api/samples/packing-request/{b['positionen'][i]['id']}/confirm",
        timeout=TIMEOUT))
    assert [a.status_code for a in antworten] == [200, 200], [a.text for a in antworten]

    muster = _muster(session, b["article_id"])
    assert len(muster) == 1, [m["id"] for m in muster]
    assert muster[0]["quantity"] == 200


def test_wareneingang_behaelt_nicht_mehr_zurueck_als_geliefert(session, bag):
    """5.000 geliefert, vier gleichzeitige Muster zu je 2.000."""
    b = _bestellung(session, bag, [5000], an_logistik=False)

    antworten = _parallel(4, lambda _: _zweite_session(session).post(
        f"{BASE_URL}/api/samples/from-incoming", timeout=TIMEOUT,
        json={"order_id": b["order_id"], "item_index": 0, "quantity": 2000}))
    gebucht = 2000 * sum(1 for a in antworten if a.status_code == 200)
    assert gebucht <= 5000, [a.text for a in antworten]
    assert all(a.status_code in (200, 400, 409) for a in antworten), [a.text for a in antworten]

    order = session.get(f"{BASE_URL}/api/purchase-orders/{b['order_id']}", timeout=TIMEOUT).json()
    assert int(order["items"][0].get("sample_quantity") or 0) == gebucht
    muster = _muster(session, b["article_id"])
    assert sum(m["quantity"] for m in muster) == gebucht
