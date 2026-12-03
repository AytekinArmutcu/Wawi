"""
Integrationstest: Angebot direkt anlegen (POST /api/sales-quotes).

Deckt den Weg ab, der ohne Verkaufs- oder Einkaufsanfrage auskommt — inklusive
der Stellen, an denen ein unvollständiges Angebot erst weiter hinten auffiele:
Detailseite (response_model=SalesQuote), Freigabe, Bestellung.

Aufräumen: Angebote werden gelöscht, der eigens angelegte Test-Artikel ebenso
(daran hängen die von `_auto_link_articles` erzeugten Artikel-Varianten).
Kunde und Lieferanten legt der Test selbst an (`_testdaten`). Früher las er
vorhandene und war auf einer leeren Datenbank rot; die Sorge, ein gelöschter
Kunde risse den Nummernkreis, ist seit dem Zähler (CLAUDE.md §5.3) erledigt.
"""
import os
import uuid

import pytest
import requests

from _testdaten import Testdaten, sitzung, api_oder_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 30


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Direktangebot")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def customer(daten):
    return daten.kunde()


@pytest.fixture(scope="module")
def suppliers(daten):
    """Zwei Lieferanten: die Bestellung wird je Lieferant getrennt."""
    return [daten.lieferant(), daten.lieferant()]


@pytest.fixture(scope="module")
def article(session):
    """Eigener Artikel – nimmt die automatisch angelegten Varianten mit ins Grab."""
    name = f"ZZ-Testprodukt Direktangebot {uuid.uuid4().hex[:8]}"
    r = session.post(f"{BASE_URL}/api/articles", json={"name": name}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    created = r.json()["article"]
    yield created
    api_oder_direkt(session.delete(f"{BASE_URL}/api/articles/{created['id']}", timeout=TIMEOUT), "articles", created['id'])


@pytest.fixture
def quotes_to_cleanup(session):
    created = []
    yield created
    for quote_id in created:
        session.delete(f"{BASE_URL}/api/sales-quotes/{quote_id}", timeout=TIMEOUT)


def _position(article, **over):
    item = {
        "position_number": 1,
        "article_id": article["id"],
        "article_name": article["name"],
        "material": "pe",
        "material_thickness": 50,
        "print_sides": "one_sided",
        "color_count": "2",
        "width": 100,
        "length": 200,
    }
    item.update(over)
    return item


def _create(session, quotes_to_cleanup, customer, items, **over):
    payload = {"customer_id": customer["id"], "items": items}
    payload.update(over)
    r = session.post(f"{BASE_URL}/api/sales-quotes", json=payload, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    body = r.json()
    quotes_to_cleanup.append(body["id"])
    return body


# ---------------------------------------------------------------------------
# Anlegen und Lesen
# ---------------------------------------------------------------------------

def test_creates_quote_with_numbers(session, quotes_to_cleanup, customer, article):
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    assert body["quote_number"].startswith("ANG-")
    assert body["project_number"].startswith("PRJ-")


def test_created_quote_is_readable(session, quotes_to_cleanup, customer, article):
    """Die zentrale Regression: fehlende QuoteItem-Pflichtfelder schlügen hier
    als 500 auf, weil GET /sales-quotes/{id} ein response_model hat."""
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    r = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    quote = r.json()

    assert quote["status"] == "draft"
    assert quote["approved"] is False
    assert quote["customer_name"]
    item = quote["items"][0]
    assert item["unit_price"] == pytest.approx(0.12)
    assert item["total_price"] == pytest.approx(600.0)
    assert quote["subtotal"] == pytest.approx(600.0)
    assert quote["total_amount"] == pytest.approx(714.0)


def test_customer_data_is_backfilled(session, quotes_to_cleanup, customer, article):
    """Lieferadresse und Bedingungen liest convert-to-confirmation direkt vom
    Angebot – sie müssen also schon beim Anlegen darin stehen."""
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    quote = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT).json()
    if customer.get("payment_terms"):
        assert quote["payment_terms"] == customer["payment_terms"]


# ---------------------------------------------------------------------------
# Preise: VK auf Positionsebene, EK separat
# ---------------------------------------------------------------------------

def test_item_level_fields_without_variants(session, quotes_to_cleanup, customer, article, suppliers):
    """Ohne Varianten trägt die Position alles, was die Bestellung braucht –
    und price_per_1000 ist der VK, nicht der EK."""
    sup = suppliers[0]
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0,
                  purchase_price_per_1000=95.0,
                  supplier_id=sup["id"], supplier_name=sup["name"],
                  delivery_time_min=2, delivery_time_max=3),
    ])
    item = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT).json()["items"][0]

    assert item["variants"] == []
    assert item["price_per_1000"] == pytest.approx(120.0)
    assert item["purchase_price_per_1000"] == pytest.approx(95.0)
    assert item["supplier_id"] == sup["id"]
    assert item["delivery_time_min"] == 2 and item["delivery_time_max"] == 3
    assert item["total_price"] == pytest.approx(600.0)


def test_variants_roundtrip_and_base_mirroring(session, quotes_to_cleanup, customer, article, suppliers):
    """Varianten bleiben erhalten, werden mit der Lieferzeit aus dem
    Lieferantenstamm angereichert, und die Basis-Variante landet zusätzlich auf
    Positionsebene (Fallback für convert-to-purchase-order)."""
    sup_a, sup_b = suppliers[0], suppliers[1]
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article,
                  staffed_prices=[{"quantity": 10000}, {"quantity": 25000}],
                  variants=[
                      {"label": "PE 50 – 10.000 Stk", "quantity": 10000, "is_base": True,
                       "material": "pe", "material_thickness": 50,
                       "purchase_price_per_1000": 70.0, "selected_vk_per_1000": 88.0,
                       "supplier_id": sup_a["id"], "supplier_name": sup_a["name"],
                       "delivery_time_min": 3, "delivery_time_max": 4},
                      {"label": "PE 50 – 25.000 Stk", "quantity": 25000, "is_base": False,
                       "material": "pe", "material_thickness": 50,
                       "purchase_price_per_1000": 62.0, "selected_vk_per_1000": 79.0,
                       "supplier_id": sup_b["id"], "supplier_name": sup_b["name"],
                       "delivery_time_min": 4, "delivery_time_max": 5},
                  ]),
    ])
    item = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT).json()["items"][0]

    assert len(item["variants"]) == 2
    # Basis-Variante auf Item-Ebene gespiegelt
    assert item["quantity"] == 10000
    assert item["price_per_1000"] == pytest.approx(88.0)
    assert item["purchase_price_per_1000"] == pytest.approx(70.0)
    assert item["supplier_id"] == sup_a["id"]
    assert item["total_price"] == pytest.approx(880.0)

    # Lieferzeit des Lieferanten aus den Stammdaten
    for variant, expected in zip(item["variants"], (sup_a, sup_b)):
        assert variant["supplier_delivery_time_min"] == expected.get("delivery_time_min")
        assert variant["supplier_delivery_time_max"] == expected.get("delivery_time_max")


def test_cliche_costs_are_part_of_subtotal(session, quotes_to_cleanup, customer, article):
    """Klischeekosten zählen zum Netto – Grundbetrag × Faktor der Farbanzahl."""
    settings = session.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    option = next((o for o in (settings.get("color_count_options") or [])
                   if str(o.get("value")) == "2"), None)
    factor = int(option.get("cliche_multiplier") or 1) if option else 1

    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0, cliche_costs=250.0),
    ])
    quote = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT).json()
    assert quote["subtotal"] == pytest.approx(600.0 + 250.0 * factor)


# ---------------------------------------------------------------------------
# Positionen bleiben Positionen
# ---------------------------------------------------------------------------

def test_identical_positions_are_kept(session, quotes_to_cleanup, customer, article):
    """Zwei Positionen mit gleicher Spezifikation, aber anderer Menge/anderem
    Preis dürfen nicht zusammengeführt werden (Dedupe gehört zur Anfrage)."""
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, position_number=1, quantity=5000, price_per_1000=120.0),
        _position(article, position_number=2, quantity=9000, price_per_1000=110.0),
    ])
    quote = session.get(f"{BASE_URL}/api/sales-quotes/{body['id']}", timeout=TIMEOUT).json()

    assert len(quote["items"]) == 2
    assert [i["position_number"] for i in quote["items"]] == [1, 2]
    assert quote["subtotal"] == pytest.approx(600.0 + 990.0)


def test_article_variant_is_linked_and_reused(session, quotes_to_cleanup, customer, article):
    """Ohne Anfrage muss das Angebot selbst die Artikel-Variante anlegen –
    beim zweiten Mal mit gleicher Spezifikation aber keine zweite."""
    first = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    item = session.get(f"{BASE_URL}/api/sales-quotes/{first['id']}", timeout=TIMEOUT).json()["items"][0]
    assert item["variant_id"], "Es wurde keine Artikel-Variante verknüpft"

    after_first = session.get(f"{BASE_URL}/api/articles/{article['id']}", timeout=TIMEOUT).json()
    count_first = len(after_first.get("variants") or [])

    second = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=7000, price_per_1000=115.0),
    ])
    item2 = session.get(f"{BASE_URL}/api/sales-quotes/{second['id']}", timeout=TIMEOUT).json()["items"][0]
    after_second = session.get(f"{BASE_URL}/api/articles/{article['id']}", timeout=TIMEOUT).json()

    assert item2["variant_id"] == item["variant_id"]
    assert len(after_second.get("variants") or []) == count_first


# ---------------------------------------------------------------------------
# Liste, Projektakte, Folgeprozess
# ---------------------------------------------------------------------------

def test_quote_appears_in_list_and_project(session, quotes_to_cleanup, customer, article):
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    listing = session.get(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT).json()
    assert any(q["id"] == body["id"] for q in listing)

    docs = session.get(f"{BASE_URL}/api/project/{body['project_number']}/documents", timeout=TIMEOUT)
    assert docs.status_code == 200, docs.text
    assert body["quote_number"] in docs.text


def test_conversion_check_survives_missing_inquiry(session, quotes_to_cleanup, customer, article):
    """Ein Angebot ohne inquiry_id darf die Konvertierungsprüfung nicht brechen."""
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    r = session.get(f"{BASE_URL}/api/check-conversions/sales_quote/{body['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text


def test_downstream_purchase_order(session, quotes_to_cleanup, customer, article, suppliers):
    """Freigabe → Bestellung: der Bestellwert rechnet mit dem EK und wird je
    Lieferant gesplittet."""
    sup_a, sup_b = suppliers[0], suppliers[1]
    body = _create(session, quotes_to_cleanup, customer, [
        _position(article, position_number=1, quantity=5000, price_per_1000=120.0,
                  purchase_price_per_1000=95.0,
                  supplier_id=sup_a["id"], supplier_name=sup_a["name"]),
        _position(article, position_number=2, quantity=9000, price_per_1000=110.0,
                  purchase_price_per_1000=90.0, length=250,
                  supplier_id=sup_b["id"], supplier_name=sup_b["name"]),
    ])
    quote_id = body["id"]

    quote = session.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", timeout=TIMEOUT).json()
    for item in quote["items"]:
        item["approved"] = True
        item["selected_quantity"] = item["quantity"]
    assert session.put(f"{BASE_URL}/api/sales-quotes/{quote_id}",
                       json={**quote, "items": quote["items"]}, timeout=TIMEOUT).status_code == 200
    assert session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/approve",
                        timeout=TIMEOUT).status_code == 200

    r = session.post(f"{BASE_URL}/api/sales-quotes/{quote_id}/convert-to-purchase-order", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    orders = r.json().get("orders") or []
    assert len(orders) == 2, f"Erwartet zwei Bestellungen (je Lieferant), bekam {r.text}"

    try:
        totals = []
        for entry in orders:
            order = session.get(f"{BASE_URL}/api/purchase-orders/{entry['order_id']}", timeout=TIMEOUT).json()
            for item in order["items"]:
                expected = item["quantity"] * item["purchase_price_per_1000"] / 1000
                assert item["total_price"] == pytest.approx(expected)
            totals.append(order["total_amount"])
        assert pytest.approx(475.0) in totals   # 5000 × 95 / 1000
        assert pytest.approx(810.0) in totals   # 9000 × 90 / 1000
    finally:
        for entry in orders:
            session.delete(f"{BASE_URL}/api/purchase-orders/{entry['order_id']}", timeout=TIMEOUT)


# ---------------------------------------------------------------------------
# Duplizieren
# ---------------------------------------------------------------------------

def test_copy_gets_own_numbers_and_reference(session, quotes_to_cleanup, customer, article):
    """Die Kopie ist ein eigenständiger Beleg: eigene Angebots- und
    Projektnummer, unfreigegeben, mit Verweis aufs Original."""
    original = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ])
    copy = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=8000, price_per_1000=115.0),
    ], copied_from_quote_id=original["id"])

    assert copy["quote_number"] != original["quote_number"]
    assert copy["project_number"] != original["project_number"]

    detail = session.get(f"{BASE_URL}/api/sales-quotes/{copy['id']}", timeout=TIMEOUT).json()
    assert detail["copied_from_quote_id"] == original["id"]
    assert detail["copied_from_quote_number"] == original["quote_number"]
    assert detail["status"] == "draft"
    assert detail["approved"] is False
    assert detail["items"][0]["quantity"] == 8000
    assert detail["items"][0]["total_price"] == pytest.approx(920.0)

    # Das Original bleibt unangetastet
    source = session.get(f"{BASE_URL}/api/sales-quotes/{original['id']}", timeout=TIMEOUT).json()
    assert source["items"][0]["quantity"] == 5000
    assert source.get("copied_from_quote_id") is None


def test_copy_survives_deleted_original(session, quotes_to_cleanup, customer, article):
    """Zeigt der Verweis ins Leere, wird das Angebot trotzdem angelegt."""
    copy = _create(session, quotes_to_cleanup, customer, [
        _position(article, quantity=5000, price_per_1000=120.0),
    ], copied_from_quote_id="gibt-es-nicht")
    detail = session.get(f"{BASE_URL}/api/sales-quotes/{copy['id']}", timeout=TIMEOUT).json()
    assert detail["copied_from_quote_id"] == "gibt-es-nicht"
    assert detail["copied_from_quote_number"] is None


# ---------------------------------------------------------------------------
# Fehlerfälle
# ---------------------------------------------------------------------------

def test_unknown_customer_is_404(session, article):
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT, json={
        "customer_id": "gibt-es-nicht",
        "items": [_position(article, quantity=1000, price_per_1000=10.0)],
    })
    assert r.status_code == 404


def test_quote_without_positions_is_400(session, customer):
    r = session.post(f"{BASE_URL}/api/sales-quotes", timeout=TIMEOUT,
                     json={"customer_id": customer["id"], "items": []})
    assert r.status_code == 400
