"""
Wareneingang schreibt positionsweise (AUDIT.md #14).

Beide Endpunkte lasen die Bestellung, aenderten *eine* Position in der
gelesenen Kopie und schrieben mit `{"$set": {"items": items_list}}` das
**ganze Array** zurueck. Daraus folgten drei Fehler:

* **Verlorene Erfassung.** Zwei Mitarbeiter erfassen gleichzeitig die
  Ist-Mengen zweier Positionen derselben Bestellung - der zweite Schreibvorgang
  ueberschreibt die Menge des ersten, ohne Meldung.
* **Doppelversand an die Logistik.** `send-to-logistics` prueft
  `sent_to_logistics` nicht. Der zweite Klick setzte bei vorhandener
  Logistik-Position `quantity_production` **absolut** auf die Ist-Menge: aus
  10.000 Stk., von denen 4.000 ins Lager abgespalten waren, wurden wieder
  10.000 - insgesamt 14.000 im Umlauf (CLAUDE.md 5.5a).
* **Kennzeichen vor dem Anlegen.** `sent_to_logistics` wurde gesetzt, *bevor*
  das Packing-Item existierte. Brach der Insert ab, galt die Position als
  erledigt, ohne dass die Ware irgendwo auftauchte.

Integrationstest gegen die laufende API. Der erste Fall braucht echte
Gleichzeitigkeit, deshalb Threads.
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

#: So viele Positionen bekommt die Bestellung - und so viele gleichzeitige
#: Erfassungen laufen darauf. Bei einem Schreibvorgang ueber das ganze Array
#: ueberlebt praktisch nie die letzte.
POSITIONEN = 6


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _position(nr: int) -> dict:
    return {
        "article_id": f"art-{uuid.uuid4().hex[:8]}",
        "article_name": f"TEST_Positionsschreiben Pos {nr}",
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


def _bestellung(session, aufraeumen, positionen: int = POSITIONEN) -> str:
    """Kunde, Lieferant und eine bestellte Position je Index - bis zum
    Wareneingang durchgereicht."""
    suffix = uuid.uuid4().hex[:6]

    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-POSW-{suffix}",
        "first_name": "Positions", "last_name": f"Kunde_{suffix}",
        "company": f"Positions GmbH {suffix}",
    })
    assert kunde.status_code == 200, kunde.text
    aufraeumen["customers"].append(kunde.json()["id"])

    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-POSW-{suffix}", "name": f"Positions Lieferant {suffix}",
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

    return order_id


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


def _erfassen(session, order_id: str, index: int, menge):
    return session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                       json={"items": [{"order_id": order_id, "item_index": index,
                                        "delivered_quantity": menge}]})


def _an_logistik(session, order_id: str, index: int):
    return session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                        timeout=TIMEOUT,
                        json={"items": [{"order_id": order_id, "item_index": index}]})


def _positionen(session, order_id: str) -> list:
    r = session.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json().get("items", [])


# ---------------------------------------------------------------------------
# Verlorene Erfassung
# ---------------------------------------------------------------------------

def test_gleichzeitige_erfassung_verliert_nichts(session, aufraeumen):
    """Der Kern des Befunds.

    Jede Anfrage aendert eine andere Position. Beim Schreiben des ganzen
    Arrays gewinnt der letzte und alle uebrigen Mengen sind weg.
    """
    order_id = _bestellung(session, aufraeumen)
    mengen = {i: 10000 + (i + 1) * 111 for i in range(POSITIONEN)}

    def eine(i):
        # Eigene Session je Thread - `requests.Session` ist nicht thread-sicher.
        s = requests.Session()
        s.headers.update(session.headers)
        return _erfassen(s, order_id, i, mengen[i]).status_code

    with ThreadPoolExecutor(max_workers=POSITIONEN) as pool:
        codes = list(pool.map(eine, range(POSITIONEN)))
    assert all(c == 200 for c in codes), codes

    gespeichert = {i: p.get("received_quantity") for i, p in enumerate(_positionen(session, order_id))}
    assert gespeichert == mengen, f"verlorene Erfassungen: {gespeichert} statt {mengen}"


def test_erfassung_nacheinander_summiert_richtig(session, aufraeumen):
    """`total_received` ist die Summe ueber alle Positionen."""
    order_id = _bestellung(session, aufraeumen, positionen=3)
    for i, menge in enumerate((1000, 2000, 3000)):
        assert _erfassen(session, order_id, i, menge).status_code == 200

    order = session.get(f"{BASE_URL}/api/purchase-orders/{order_id}", timeout=TIMEOUT).json()
    assert order["total_received"] == 6000


def test_korrektur_laesst_die_nachbarn_stehen(session, aufraeumen):
    order_id = _bestellung(session, aufraeumen, positionen=3)
    for i, menge in enumerate((1000, 2000, 3000)):
        assert _erfassen(session, order_id, i, menge).status_code == 200

    assert _erfassen(session, order_id, 1, 2500).status_code == 200
    mengen = [p.get("received_quantity") for p in _positionen(session, order_id)]
    assert mengen == [1000, 2500, 3000]


# ---------------------------------------------------------------------------
# Der Positionspfad kommt aus dem Anfragerumpf
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("index", ["0", 0.5, True, -1, 99, None, "x.y", {"$ne": 1}])
def test_ungueltiger_positionsindex(session, aufraeumen, index):
    """Aus dem Index wird ein Feldpfad (`items.3.received_quantity`) - er muss
    wirklich eine Zahl im gueltigen Bereich sein."""
    order_id = _bestellung(session, aufraeumen, positionen=2)
    r = _erfassen(session, order_id, index, 5000)
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("error") == "Invalid item index"

    for p in _positionen(session, order_id):
        assert p.get("received_quantity") in (None, 0)


@pytest.mark.parametrize("menge", ["viel", None, -5, True])
def test_ungueltige_menge(session, aufraeumen, menge):
    order_id = _bestellung(session, aufraeumen, positionen=1)
    r = _erfassen(session, order_id, 0, menge)
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("error") == "Ungueltige Menge"


# ---------------------------------------------------------------------------
# An die Logistik geben
# ---------------------------------------------------------------------------

def test_an_logistik_legt_genau_eine_position_an(session, aufraeumen):
    order_id = _bestellung(session, aufraeumen, positionen=1)
    assert _erfassen(session, order_id, 0, 10000).status_code == 200

    r = _an_logistik(session, order_id, 0)
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("sent") is True

    packing = session.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
    meine = [p for p in packing if p.get("purchase_order_id") == order_id]
    assert len(meine) == 1
    assert meine[0]["quantity_production"] == 10000


def test_zweiter_versand_wird_abgelehnt(session, aufraeumen):
    """Der Kern: sonst wird die Menge der vorhandenen Position wieder auf die
    volle Ist-Menge gesetzt - eine abgespaltene Teilmenge waere doppelt da."""
    order_id = _bestellung(session, aufraeumen, positionen=1)
    assert _erfassen(session, order_id, 0, 10000).status_code == 200
    assert _an_logistik(session, order_id, 0).json()["results"][0].get("sent") is True

    r = _an_logistik(session, order_id, 0)
    assert r.status_code == 200, r.text
    ergebnis = r.json()["results"][0]
    assert ergebnis.get("sent") is not True
    assert "bereits" in ergebnis.get("error", "")

    packing = session.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
    meine = [p for p in packing if p.get("purchase_order_id") == order_id]
    assert len(meine) == 1, "es darf keine zweite Logistik-Position entstehen"


def test_versand_nach_teilabspaltung_setzt_die_menge_nicht_zurueck(session, aufraeumen):
    """Die Folge in Zahlen: 10.000 empfangen, 4.000 ins Lager abgespalten,
    dann erneut 'an die Logistik'. Vorher standen danach wieder 10.000 in der
    Pickliste - zusammen mit den 4.000 im Lager also 14.000."""
    order_id = _bestellung(session, aufraeumen, positionen=1)
    assert _erfassen(session, order_id, 0, 10000).status_code == 200
    assert _an_logistik(session, order_id, 0).json()["results"][0].get("sent") is True

    packing = session.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
    meine = [p for p in packing if p.get("purchase_order_id") == order_id][0]

    split = session.post(f"{BASE_URL}/api/packing-items/split-off", timeout=TIMEOUT, json={
        "packing_item_id": meine["id"], "quantity": 4000, "target": "lager",
        "note": "TEST_Positionsschreiben",
    })
    assert split.status_code == 200, split.text

    _an_logistik(session, order_id, 0)

    danach = session.get(f"{BASE_URL}/api/packing-items/{meine['id']}", timeout=TIMEOUT)
    assert danach.status_code == 200, danach.text
    assert danach.json()["quantity_production"] == 6000, "Restmenge wurde zurueckgesetzt"


def test_ohne_ist_menge_kein_versand(session, aufraeumen):
    """Bestandsverhalten, unveraendert."""
    order_id = _bestellung(session, aufraeumen, positionen=1)
    r = _an_logistik(session, order_id, 0)
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("error") == "No received quantity"


def test_unbekannte_bestellung_meldet_sich(session):
    r = _an_logistik(session, "gibt-es-nicht", 0)
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("error") == "Order not found"
