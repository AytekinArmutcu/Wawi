"""
Rechnungen aus versandter Ware bepreisen je Position (AUDIT.md #67).

Die Auto-Rechnung im Warenausgang und "Rechnung aus Lieferschein" ordneten
jede Verpackungsposition ueber `article_id` - das Produkt - einer AB-Position
zu. Zwei Positionen desselben Produkts in verschiedenen Groessen bekamen
Preis und Masse der zuletzt eingetragenen. Lagerware aus der AB stand mit
Menge 0 auf der Rechnung, weil die Menge auf ein nicht vorhandenes Feld
`quantity` zurueckfiel.

Integrationstest gegen die laufende API. Die Zuordnungsregeln prueft
`test_ab_position_zur_verpackung.py` ohne Datenbank.
"""
import os
import uuid

import pytest
import requests

from _testdaten import artikelnummer, bestellungen_direkt_entfernen, nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}
TIMEOUT = 30

#: Zwei Groessen desselben Produkts: (Name, Breite, VK je 1.000).
KLEIN = ("TEST_Beutel klein", 100.0, 150.0)
GROSS = ("TEST_Beutel gross", 300.0, 300.0)
MENGE = 10000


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
    ids = {"invoices": [], "freights": [], "confirmations": [], "quotes": [],
           "orders": [], "stock_articles": [], "articles": [],
           "customers": [], "suppliers": []}

    def aufraeumen():
        for art, pfad in (("invoices", "invoices"), ("freights", "registered-freight"),
                          ("confirmations", "order-confirmations"), ("quotes", "sales-quotes"),
                          ("orders", "purchase-orders"), ("stock_articles", "stock-articles"),
                          ("customers", "customers"), ("suppliers", "suppliers"),
                          ("articles", "articles")):
            for x in ids[art]:
                nach_409_direkt(session.delete(f"{BASE_URL}/api/{pfad}/{x}", timeout=TIMEOUT), f"/api/{pfad}/{x}")
            if art == "orders":
                bestellungen_direkt_entfernen(ids[art])

    request.addfinalizer(aufraeumen)
    return ids


def _status(session, fracht_id, status):
    r = session.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=TIMEOUT,
                    json={"freight_id": fracht_id, "new_status": status})
    assert r.status_code == 200, r.text
    return r.json()


def _fracht_abholen(session, bag, kunde_id, firma, packing_ids) -> tuple:
    """Fracht anmelden (mit Lieferschein), bis "Abgeholt". Gibt
    (Rechnung, Lieferschein-ID) zurueck."""
    fracht = session.post(f"{BASE_URL}/api/registered-freight", timeout=TIMEOUT, json={
        "carrier": "Test-Spedition", "customer_id": kunde_id, "customer_name": firma,
        "packing_item_ids": packing_ids,
    })
    assert fracht.status_code == 200, fracht.text
    bag["freights"].append(fracht.json()["id"])
    for status in ("labeled", "ready"):
        _status(session, fracht.json()["id"], status)
    antwort = _status(session, fracht.json()["id"], "picked_up")
    assert antwort.get("invoice_id"), antwort
    bag["invoices"].append(antwort["invoice_id"])
    rechnung = session.get(f"{BASE_URL}/api/invoices/{antwort['invoice_id']}", timeout=TIMEOUT)
    assert rechnung.status_code == 200, rechnung.text
    return rechnung.json(), fracht.json().get("delivery_note_id")


def _zwei_groessen_versandt(session, bag) -> tuple:
    """Eine Bestellung mit zwei Positionen desselben Produkts, beide durch
    Wareneingang und Logistik. Gibt (Kunde, Firma, Verpackungs-IDs) zurueck."""
    suffix = uuid.uuid4().hex[:8]
    firma = f"Je Position GmbH {suffix}"
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "customer_number": f"K-JP-{suffix}", "company": firma,
        "first_name": "Je", "last_name": f"Position_{suffix}"})
    assert kunde.status_code == 200, kunde.text
    bag["customers"].append(kunde.json()["id"])
    lieferant = session.post(f"{BASE_URL}/api/suppliers", timeout=TIMEOUT, json={
        "supplier_number": f"L-JP-{suffix}", "name": f"Je Position Lieferant {suffix}"})
    assert lieferant.status_code == 200, lieferant.text
    bag["suppliers"].append(lieferant.json()["id"])

    produkt = f"art-{suffix}"          # **dasselbe** Produkt fuer beide Positionen
    order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", timeout=TIMEOUT, json={
        "customer_id": kunde.json()["id"], "supplier_id": lieferant.json()["id"],
        "status_target": "ordered",
        "items": [{
            "article_id": produkt, "article_name": name, "quantity": MENGE,
            "purchase_price_per_1000": 80, "sales_price_per_1000": vk,
            "width": breite, "length": 300, "material": "pet", "material_thickness": 80,
            "print_sides": "one_sided", "color_count": "4",
        } for name, breite, vk in (KLEIN, GROSS)],
    })
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    bag["orders"].append(order_id)

    for i in (0, 1):
        for r in (
            session.put(f"{BASE_URL}/api/production-plan/{order_id}/items/{i}/delivered-quantity",
                        json={"delivered_quantity": MENGE}, timeout=TIMEOUT),
            session.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT,
                        json={"items": [{"order_id": order_id, "item_index": i,
                                         "delivered_quantity": MENGE}]}),
            session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                         json={"items": [{"order_id": order_id, "item_index": i}]}),
        ):
            assert r.status_code == 200, r.text

    items = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    ids = [p["id"] for p in items.json() if p.get("purchase_order_id") == order_id]
    assert len(ids) == 2, ids
    return kunde.json()["id"], firma, ids


def _je_name(zeilen) -> dict:
    return {z.get("article_name"): z for z in zeilen}


def test_auto_rechnung_bepreist_jede_groesse_selbst(session, bag):
    """Der Kern des Befunds."""
    kunde_id, firma, packing_ids = _zwei_groessen_versandt(session, bag)
    rechnung, _ = _fracht_abholen(session, bag, kunde_id, firma, packing_ids)

    zeilen = _je_name(rechnung["items"])
    for name, breite, vk in (KLEIN, GROSS):
        assert name in zeilen, list(zeilen)
        assert zeilen[name]["price_per_1000"] == vk, (name, zeilen[name]["price_per_1000"])
        assert zeilen[name]["width"] == breite, (name, zeilen[name].get("width"))
        assert zeilen[name]["quantity"] == MENGE


def test_rechnung_aus_lieferschein_bepreist_jede_groesse_selbst(session, bag):
    """Derselbe Fall ueber "Rechnung aus Lieferschein" - dieselbe Zuordnung."""
    kunde_id, firma, packing_ids = _zwei_groessen_versandt(session, bag)
    _, lieferschein_id = _fracht_abholen(session, bag, kunde_id, firma, packing_ids)
    assert lieferschein_id, "die Fracht hat keinen Lieferschein angelegt"

    r = session.get(f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{lieferschein_id}",
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    zeilen = _je_name(r.json()["items"])
    for name, breite, vk in (KLEIN, GROSS):
        assert zeilen[name]["price_per_1000"] == vk, (name, zeilen[name]["price_per_1000"])
        assert zeilen[name]["width"] == breite, (name, zeilen[name].get("width"))


def test_lagerware_aus_der_ab_steht_mit_menge_auf_der_rechnung(session, bag):
    """`pick-stock` legt die Verpackungsposition nur mit `quantity_production`
    an. Vorher stand sie mit Menge 0 und 0 EUR auf der Auto-Rechnung."""
    tag = uuid.uuid4().hex[:8]
    artikel = session.post(f"{BASE_URL}/api/articles", timeout=TIMEOUT, json={
        "name": f"ZZ-Test Rechnung Lagerware {tag}", "article_type": "stock_item",
        "variants": [{"id": str(uuid.uuid4()), "article_number_7": artikelnummer("7"),
                      "material": "PE", "material_thickness": 60.0,
                      "width": 120.0, "length": 240.0}],
    })
    assert artikel.status_code == 200, artikel.text
    artikel = artikel.json()["article"]
    bag["articles"].append(artikel["id"])
    variante = artikel["variants"][0]

    lager = session.post(f"{BASE_URL}/api/stock-articles", timeout=TIMEOUT, json={
        "article_id": artikel["id"], "variant_id": variante["id"],
        "price_per_1000": 88.0, "purchase_price_per_1000": 55.0,
        "min_stock": 0, "initial_quantity": 10000})
    assert lager.status_code == 200, lager.text
    bag["stock_articles"].append(lager.json()["id"])

    firma = f"ZZ-Test Lagerkunde {tag}"
    kunde = session.post(f"{BASE_URL}/api/customers", timeout=TIMEOUT, json={
        "company": firma, "customer_number": f"TMP-RL-{tag}", "customer_type": "kunde",
        "first_name": "Lager", "last_name": f"Kunde {tag}"})
    assert kunde.status_code == 200, kunde.text
    kunde_id = kunde.json()["id"]
    bag["customers"].append(kunde_id)

    angebot = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": kunde_id,
        "items": [{
            "position_number": 1, "article_id": artikel["id"], "article_name": artikel["name"],
            "variant_id": variante["id"], "variant_number": variante["article_number_7"],
            "quantity": 4000, "price_per_1000": 88.0, "purchase_price_per_1000": 55.0,
            "staffed_prices": [{"quantity": 4000}],
            "is_stock_item": True, "stock_article_id": lager.json()["id"],
        }]})
    assert angebot.status_code == 200, angebot.text
    quote_id = angebot.json()["quote_id"]
    bag["quotes"].append(quote_id)
    assert session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                        timeout=TIMEOUT).status_code == 200
    ab = session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-confirmation",
                      timeout=TIMEOUT)
    assert ab.status_code == 200, ab.text
    ab_id = ab.json()["confirmation_id"]
    bag["confirmations"].append(ab_id)

    position = session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}/stock-items",
                           timeout=TIMEOUT).json()["items"][0]
    pick = session.post(f"{BASE_URL}/api/order-confirmations/{ab_id}/pick-stock", timeout=TIMEOUT,
                        json={"picks": [{"item_id": position["item_id"], "quantity": 4000}]})
    assert pick.status_code == 200 and pick.json()["success"], pick.text

    items = session.get(f"{BASE_URL}/api/packing-items", params={"limit": 500}, timeout=TIMEOUT)
    ids = [p["id"] for p in items.json()
           if p.get("order_confirmation_id") == ab_id and p.get("customer_id") == kunde_id]
    assert len(ids) == 1, ids

    rechnung, _ = _fracht_abholen(session, bag, kunde_id, firma, ids)
    zeile = rechnung["items"][0]
    assert zeile["quantity"] == 4000, zeile
    assert zeile["price_per_1000"] == 88.0, zeile
    assert zeile["total_price"] == pytest.approx(352.0), zeile
