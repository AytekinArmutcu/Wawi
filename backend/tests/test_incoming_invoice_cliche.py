"""Klischeekosten in den Positionen einer Eingangsrechnung.

Sie kommen aus der Bestellposition, werden mitgespeichert und zählen in der
Anzeige zum Positions-Gesamt und zur Summe — deshalb dürfen sie NICHT in
``total_price`` stecken, sonst würden sie doppelt gezählt.
"""
import io
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
ADMIN_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
ADMIN_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")

CLICHE_BASE = 120.0          # Klischee-Grundbetrag der ersten Position
GOODS_1 = 500.0              # 10.000 Stk × 50,00 / 1000
GOODS_2 = 100.0              # 5.000 Stk × 20,00 / 1000


@pytest.fixture(scope="module")
def headers():
    # Integrationstests: ohne erreichbare API überspringen statt zu scheitern
    # (im Container ist REACT_APP_BACKEND_URL nicht gesetzt).
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    try:
        r = requests.post(f"{BASE_URL}/api/auth/login",
                          json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    except requests.RequestException as exc:
        pytest.skip(f"Backend nicht erreichbar: {exc}")
    if r.status_code != 200:
        pytest.skip("Login fehlgeschlagen")
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def order(headers):
    """Bestellung mit zwei Positionen — eine mit Klischee, eine ohne.

    Kunde und Lieferant werden bewusst **wiederverwendet** statt angelegt: ihre
    Nummernkreise zählen Dokumente (``count + 1``), ein wieder gelöschter
    Testdatensatz risse eine Lücke und der nächste echte Anlagevorgang liefe in
    einen Duplicate-Key. Bestellnummern zählen dagegen ``max + 1`` — die
    Bestellung darf deshalb am Ende weg.

    ``color_count`` bleibt leer, damit der Klischee-Faktor 1 ist und der Test
    nicht an den Produkteinstellungen des Systems hängt.
    """
    customers = requests.get(f"{BASE_URL}/api/customers", headers=headers, timeout=15).json()
    suppliers = requests.get(f"{BASE_URL}/api/suppliers", headers=headers, timeout=15).json()
    assert customers, "Test braucht mindestens einen Kunden"
    assert suppliers, "Test braucht mindestens einen Lieferanten"

    tag = uuid.uuid4().hex[:6]
    payload = {
        "customer_id": customers[0]["id"],
        "supplier_id": suppliers[0]["id"],
        "items": [
            {
                # article_id ohne Artikel-Stammsatz: `_auto_link_articles` überspringt
                # die Position dann, es entsteht keine Variante in den Stammdaten.
                "article_id": f"test-cliche-{tag}",
                "article_name": f"Klischee-Artikel {tag}",
                "quantity": 10000,
                "purchase_price_per_1000": 50.0,
                "sales_price_per_1000": 80.0,
                "cliche_costs": CLICHE_BASE,
            },
            {
                "article_id": f"test-plain-{tag}",
                "article_name": f"Artikel ohne Klischee {tag}",
                "quantity": 5000,
                "purchase_price_per_1000": 20.0,
                "sales_price_per_1000": 30.0,
            },
        ],
    }
    r = requests.post(f"{BASE_URL}/api/purchase-orders/quick-create",
                      json=payload, headers=headers, timeout=30)
    assert r.status_code == 200, r.text
    created = r.json()
    yield created
    requests.delete(f"{BASE_URL}/api/purchase-orders/{created['order_id']}",
                    headers=headers, timeout=15)


def _upload_invoice(headers, order_ids=""):
    files = {"file": (f"er-{uuid.uuid4().hex[:6]}.pdf", io.BytesIO(b"%PDF-1.4 test"), "application/pdf")}
    r = requests.post(f"{BASE_URL}/api/incoming-invoices", files=files,
                      data={"purchase_order_ids": order_ids, "notes": "Test Bestellsummen"},
                      headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def invoice(headers, order):
    inv = _upload_invoice(headers, order["order_id"])
    yield inv
    requests.delete(f"{BASE_URL}/api/incoming-invoices/{inv['id']}", headers=headers, timeout=15)


def _fetch(headers, invoice_id):
    r = requests.get(f"{BASE_URL}/api/incoming-invoices", headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    found = next((i for i in r.json() if i["id"] == invoice_id), None)
    assert found is not None, "Eingangsrechnung nicht in der Liste"
    return found


def _prefill(headers, order_id):
    r = requests.get(f"{BASE_URL}/api/incoming-invoices/prefill-from-orders",
                     params={"order_ids": order_id}, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def test_prefill_liefert_klischeekosten(headers, order):
    positions = _prefill(headers, order["order_id"])
    assert len(positions) == 2

    with_cliche = next(p for p in positions if p["article_name"].startswith("Klischee-Artikel"))
    without = next(p for p in positions if p["article_name"].startswith("Artikel ohne"))

    assert with_cliche["cliche_costs"] == CLICHE_BASE
    assert with_cliche["cliche_factor"] == 1
    assert without["cliche_costs"] == 0
    # Klischee steckt NICHT im Warenwert der Position
    assert with_cliche["total_price"] == GOODS_1
    assert without["total_price"] == GOODS_2
    # Positionsindex zeigt auf die jeweils eigene Bestellposition
    assert {p["matched_item_index"] for p in positions} == {0, 1}


def test_positionen_speichern_behaelt_das_klischee(headers, order, invoice):
    positions = _prefill(headers, order["order_id"])
    r = requests.put(f"{BASE_URL}/api/incoming-invoices/{invoice['id']}/positions",
                     json={"positions": positions}, headers=headers, timeout=15)
    assert r.status_code == 200, r.text

    saved = _fetch(headers, invoice["id"])["positions"]
    assert sum(p["cliche_costs"] for p in saved) == CLICHE_BASE
    assert next(p for p in saved if p["cliche_costs"])["cliche_factor"] == 1


def test_manuell_erfasstes_klischee_bleibt_erhalten(headers, invoice):
    """Ein von Hand eingetragener Betrag darf nicht verloren gehen (kein Prefill)."""
    r = requests.put(
        f"{BASE_URL}/api/incoming-invoices/{invoice['id']}/positions",
        json={"positions": [{"article_name": "Handpos", "quantity": 1000,
                             "price_per_1000": 10.0, "total_price": 10.0,
                             "cliche_costs": 89.0}]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text

    saved = _fetch(headers, invoice["id"])["positions"]
    assert saved[0]["cliche_costs"] == 89.0
    assert saved[0]["total_price"] == 10.0   # Warenwert bleibt unberührt


def test_summe_der_positionen_entspricht_der_bestellsumme(headers, order, invoice):
    """Waren + Klischee der Rechnung = Nettobetrag der Bestellung."""
    positions = _prefill(headers, order["order_id"])
    requests.put(f"{BASE_URL}/api/incoming-invoices/{invoice['id']}/positions",
                 json={"positions": positions}, headers=headers, timeout=15)

    saved = _fetch(headers, invoice["id"])["positions"]
    summe = round(sum(p["total_price"] + p["cliche_costs"] for p in saved), 2)
    assert summe == GOODS_1 + GOODS_2 + CLICHE_BASE

    po = requests.get(f"{BASE_URL}/api/purchase-orders/{order['order_id']}",
                      headers=headers, timeout=15).json()
    assert summe == po["total_amount"]


def test_prefill_liefert_artikel_und_bestellnummer(headers, order):
    """Beide stehen als eigene Spalte in der Positionstabelle."""
    positions = _prefill(headers, order["order_id"])
    assert all("variant_number" in p for p in positions)
    assert {p["order_number"] for p in positions} == {order["order_number"]}


def test_artikel_und_bestellnummer_ueberleben_das_speichern(headers, invoice):
    """Sie fielen früher beim Speichern heraus — `PUT /positions` verwarf jedes
    Feld, das es nicht ausdrücklich übernimmt."""
    r = requests.put(
        f"{BASE_URL}/api/incoming-invoices/{invoice['id']}/positions",
        json={"positions": [{"article_name": "Flachbeutel", "variant_number": "1002345",
                             "order_number": "BEST-2026-09999", "quantity": 1000,
                             "price_per_1000": 10.0, "total_price": 10.0}]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text

    saved = _fetch(headers, invoice["id"])["positions"]
    assert saved[0]["variant_number"] == "1002345"
    assert saved[0]["order_number"] == "BEST-2026-09999"


def test_positionen_ohne_klischee_bleiben_bei_null(headers, invoice):
    r = requests.put(
        f"{BASE_URL}/api/incoming-invoices/{invoice['id']}/positions",
        json={"positions": [{"article_name": "Ohne", "quantity": 1000,
                             "price_per_1000": 10.0, "total_price": 10.0}]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json()["positions"][0]["cliche_costs"] == 0
