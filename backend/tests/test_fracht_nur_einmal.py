"""
Dieselbe Ware kommt in keine zweite Fracht (AUDIT.md #64).

`POST /registered-freight` setzte die Verpackungspositionen per
`update_many` ohne Statusfilter auf `versendet`. Bereits versendete Ware
liess sich in eine zweite Fracht packen und bekam einen zweiten Lieferschein.
Und weil die Positionen **vor** dem Anlegen der Fracht umgestellt wurden,
verschwanden sie bei einem Fehler aus der Pickliste, ohne dass es eine
Fracht gab.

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
    ids = {"freights": [], "orders": [], "customers": [], "suppliers": []}

    def aufraeumen():
        for fid in ids["freights"]:
            session.delete(f"{BASE_URL}/api/registered-freight/{fid}", timeout=TIMEOUT)
        for oid in ids["orders"]:
            session.delete(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=TIMEOUT)
        bestellungen_direkt_entfernen(ids["orders"])
        for cid in ids["customers"]:
            session.delete(f"{BASE_URL}/api/customers/{cid}", timeout=TIMEOUT)
        for sid in ids["suppliers"]:
            session.delete(f"{BASE_URL}/api/suppliers/{sid}", timeout=TIMEOUT)

    request.addfinalizer(aufraeumen)
    return ids


def _zwei_positionen(session, bag) -> tuple:
    """Zwei Verpackungspositionen aus Wareneingang und Logistik.
    Gibt (Kunden-ID, Firma, [ID Position 1, ID Position 2]) zurueck."""
    suffix = uuid.uuid4().hex[:8]
    firma = f"Fracht Einmal GmbH {suffix}"
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-FE-{suffix}", "company": firma,
        "first_name": "Fracht", "last_name": f"Einmal_{suffix}"})
    assert kunde.status_code == 200, kunde.text
    bag["customers"].append(kunde.json()["id"])
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-FE-{suffix}", "name": f"Fracht Einmal Lieferant {suffix}"})
    assert lieferant.status_code == 200, lieferant.text
    bag["suppliers"].append(lieferant.json()["id"])

    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"], "supplier_id": lieferant.json()["id"],
        "status_target": "ordered",
        "items": [{
            "article_id": f"art-{suffix}-{nr}", "article_name": f"TEST_Fracht Pos {nr}",
            "quantity": 5000, "purchase_price_per_1000": 80, "sales_price_per_1000": 150,
            "width": 200, "length": 300, "material": "pet", "material_thickness": 80,
            "print_sides": "one_sided", "color_count": "4",
        } for nr in (1, 2)],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    bag["orders"].append(order_id)

    for i in (0, 1):
        for r in (
            session.put(f"{BASE_URL}/api/production-plan/{order_id}/items/{i}/delivered-quantity",
                        json={"delivered_quantity": 5000}, timeout=TIMEOUT),
            session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": order_id, "item_index": i,
                                         "delivered_quantity": 5000}]}),
            session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                         json={"items": [{"order_id": order_id, "item_index": i}]}),
        ):
            assert r.status_code == 200, r.text

    positionen = sorted(
        (p for p in _positionen(session) if p.get("purchase_order_id") == order_id),
        key=lambda p: p.get("position_number") or 0)
    assert len(positionen) == 2, positionen
    return kunde.json()["id"], firma, [p["id"] for p in positionen]


def _positionen(session) -> list:
    r = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _position(session, pid) -> dict:
    return next(p for p in _positionen(session) if p["id"] == pid)


def _fracht(session, kunde_id, firma, ids):
    return session.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test-Spedition", "customer_id": kunde_id, "customer_name": firma,
        "packing_item_ids": ids,
    })


def _lieferscheine_zu(session, ids) -> list:
    r = session.get(f"{BASE_URL}/api/delivery-notes", params={"limit": 500}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return [n for n in r.json() if set(n.get("packing_item_ids") or []) & set(ids)]


def test_zweite_fracht_ueber_dieselbe_ware_wird_abgelehnt(session, bag):
    """Der Kern des Befunds."""
    kunde_id, firma, ids = _zwei_positionen(session, bag)

    erste = _fracht(session, kunde_id, firma, ids)
    assert erste.status_code == 200, erste.text
    bag["freights"].append(erste.json()["id"])

    zweite = _fracht(session, kunde_id, firma, [ids[0]])
    if zweite.status_code == 200:
        bag["freights"].append(zweite.json()["id"])
    assert zweite.status_code == 409, zweite.text
    assert "TEST_Fracht Pos 1" in zweite.json()["detail"]
    assert len(_lieferscheine_zu(session, ids)) == 1


def test_teilueberschneidung_nimmt_nichts_mit(session, bag):
    """Position 1 ist schon versendet, Position 2 nicht. Die abgelehnte
    Fracht darf Position 2 nicht halb mitnehmen - sonst verschwaende sie aus
    der Pickliste, ohne in einer Fracht zu stehen."""
    kunde_id, firma, ids = _zwei_positionen(session, bag)
    vorher = _position(session, ids[1])

    erste = _fracht(session, kunde_id, firma, [ids[0]])
    assert erste.status_code == 200, erste.text
    bag["freights"].append(erste.json()["id"])

    zweite = _fracht(session, kunde_id, firma, [ids[1], ids[0]])
    if zweite.status_code == 200:
        bag["freights"].append(zweite.json()["id"])
    assert zweite.status_code == 409, zweite.text

    nachher = _position(session, ids[1])
    assert nachher["status"] == vorher["status"], (vorher["status"], nachher["status"])
    assert nachher.get("delivery_note_id") == vorher.get("delivery_note_id")


def test_doppelklick_ergibt_eine_fracht(session, bag):
    """Vier gleichzeitige Anmeldungen derselben Positionen."""
    kunde_id, firma, ids = _zwei_positionen(session, bag)

    def klick(_):
        s = requests.Session()
        s.headers.update(session.headers)
        return _fracht(s, kunde_id, firma, ids)

    with ThreadPoolExecutor(max_workers=4) as pool:
        antworten = list(pool.map(klick, range(4)))
    for a in antworten:
        if a.status_code == 200:
            bag["freights"].append(a.json()["id"])

    codes = sorted(a.status_code for a in antworten)
    assert codes == [200, 409, 409, 409], codes
    assert len(_lieferscheine_zu(session, ids)) == 1
