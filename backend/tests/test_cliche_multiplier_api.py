"""
Integrationstest: Klischee-Faktor wirkt bis in die Belegsumme.

Setzt einen Faktor über die Produkteinstellungen, legt eine Bestellung mit
Schatten-Angebot an und prüft, dass die Summen den multiplizierten Betrag
enthalten. Die Produkteinstellungen werden am Ende wiederhergestellt.
"""
import copy
import os
import uuid

import pytest
import requests

from _testdaten import nach_409_direkt

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 30
COLOR_VALUE = "test_4farbig"
FACTOR = 4
CLICHE_BASE = 150.0
QUANTITY = 5000
SALES_PRICE_PER_1000 = 200.0     # => Warenwert 1000,00
GOODS_TOTAL = QUANTITY / 1000 * SALES_PRICE_PER_1000


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


@pytest.fixture
def color_option_with_factor(session):
    """Farbanzahl-Option mit Klischee-Faktor anlegen und danach zurückbauen."""
    original = session.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    original_options = copy.deepcopy(original.get("color_count_options") or [])

    options = copy.deepcopy(original_options)
    options.append({
        "value": COLOR_VALUE,
        "label": "4-farbig (Test)",
        "translations": {},
        "cliche_multiplier": FACTOR,
        "is_active": True,
    })
    r = session.put(f"{BASE_URL}/api/product-settings",
                    json={"color_count_options": options}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    try:
        yield FACTOR
    finally:
        session.put(f"{BASE_URL}/api/product-settings",
                    json={"color_count_options": original_options}, timeout=TIMEOUT)


@pytest.fixture
def documents(session):
    """Kunde, Lieferant, Bestellung und Schatten-Angebot mit Klischeekosten."""
    suffix = uuid.uuid4().hex[:6]
    created = {}
    try:
        cust = session.post(f"{BASE_URL}/api/customers", json={
            "customer_number": f"K-CLICHE-{suffix}",
            "first_name": "Klischee", "last_name": f"Kunde_{suffix}",
            "company": f"Klischee GmbH {suffix}",
        }, timeout=TIMEOUT)
        assert cust.status_code == 200, cust.text
        created["customer"] = cust.json()

        sup = session.post(f"{BASE_URL}/api/suppliers", json={
            "supplier_number": f"L-CLICHE-{suffix}", "name": f"Klischee Lieferant {suffix}",
        }, timeout=TIMEOUT)
        assert sup.status_code == 200, sup.text
        created["supplier"] = sup.json()

        order = session.post(f"{BASE_URL}/api/purchase-orders/quick-create", json={
            "customer_id": created["customer"]["id"],
            "supplier_id": created["supplier"]["id"],
            "status_target": "draft",
            "create_sales_quote": True,
            "items": [{
                "article_id": f"art-{suffix}",
                "article_name": "Klischee-Beutel",
                "quantity": QUANTITY,
                "purchase_price_per_1000": 100,
                "sales_price_per_1000": SALES_PRICE_PER_1000,
                "color_count": COLOR_VALUE,
                "cliche_costs": CLICHE_BASE,
            }],
        }, timeout=TIMEOUT)
        assert order.status_code == 200, order.text
        created["order_id"] = order.json()["order_id"]
        created["quote_id"] = order.json().get("sales_quote_id")
        assert created["quote_id"]

        yield created
    finally:
        for path, key in (("purchase-orders", "order_id"), ("sales-quotes", "quote_id")):
            if created.get(key):
                nach_409_direkt(session.delete(f"{BASE_URL}/api/{path}/{created[key]}", timeout=TIMEOUT), f"/api/{path}/{created[key]}")
        if created.get("supplier"):
            session.delete(f"{BASE_URL}/api/suppliers/{created['supplier']['id']}", timeout=TIMEOUT)
        if created.get("customer"):
            session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


def _quote(session, quote_id):
    r = session.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def test_option_keeps_multiplier_after_save(session, color_option_with_factor):
    """Das Feld muss den Roundtrip durch das response_model überleben."""
    settings = session.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    opt = next(o for o in settings["color_count_options"] if o["value"] == COLOR_VALUE)
    assert opt["cliche_multiplier"] == FACTOR


def test_quote_subtotal_contains_multiplied_cliche(session, color_option_with_factor, documents):
    quote = _quote(session, documents["quote_id"])
    expected = GOODS_TOTAL + CLICHE_BASE * FACTOR      # 1000 + 600
    assert quote["subtotal"] == pytest.approx(expected, abs=0.01), (
        f"subtotal {quote['subtotal']} != {expected}"
    )
    assert quote["tax_amount"] == pytest.approx(expected * 0.19, abs=0.02)
    assert quote["total_amount"] == pytest.approx(expected * 1.19, abs=0.02)


def test_position_total_stays_goods_only(session, color_option_with_factor, documents):
    """Der Positions-Gesamtpreis bleibt der reine Warenwert – das Klischee ist
    im PDF eine eigene Zeile und würde sonst doppelt zählen."""
    quote = _quote(session, documents["quote_id"])
    assert quote["items"][0]["total_price"] == pytest.approx(GOODS_TOTAL, abs=0.01)


def test_without_factor_only_base_amount_counts(session, documents):
    """Ohne gepflegten Faktor (Fixture bewusst nicht aktiv) zählt der Grundbetrag."""
    quote = _quote(session, documents["quote_id"])
    expected = GOODS_TOTAL + CLICHE_BASE               # 1000 + 150
    assert quote["subtotal"] == pytest.approx(expected, abs=0.01)


def test_changing_the_factor_is_retroactive(session, color_option_with_factor, documents):
    """Bewusste Entscheidung: der Faktor wird zur Laufzeit aufgelöst."""
    before = _quote(session, documents["quote_id"])["subtotal"]
    assert before == pytest.approx(GOODS_TOTAL + CLICHE_BASE * FACTOR, abs=0.01)

    settings = session.get(f"{BASE_URL}/api/product-settings", timeout=TIMEOUT).json()
    options = settings["color_count_options"]
    for o in options:
        if o["value"] == COLOR_VALUE:
            o["cliche_multiplier"] = 5
    session.put(f"{BASE_URL}/api/product-settings",
                json={"color_count_options": options}, timeout=TIMEOUT)

    after = _quote(session, documents["quote_id"])["subtotal"]
    assert after == pytest.approx(GOODS_TOTAL + CLICHE_BASE * 5, abs=0.01)


# ---------------------------------------------------------------------------
# Verkaufsanfrage → Einkaufsanfrage
# ---------------------------------------------------------------------------

def test_convert_to_purchase_keeps_print_specs_and_cliche(session):
    """Beim Verschieben nach Einkauf/Anfragen dürfen color_count, print_sides und
    cliche_costs nicht verloren gehen — cliche_costs fehlte in der Feldliste."""
    suffix = uuid.uuid4().hex[:6]
    created = {}
    try:
        cust = session.post(f"{BASE_URL}/api/customers", json={
            "customer_number": f"K-CONV-{suffix}",
            "first_name": "Convert", "last_name": f"Kunde_{suffix}",
        }, timeout=TIMEOUT)
        assert cust.status_code == 200, cust.text
        created["customer"] = cust.json()

        si = session.post(f"{BASE_URL}/api/sales-inquiries", json={
            "customer_id": created["customer"]["id"],
            "items": [{
                "position_number": 1,
                "article_id": f"art-{suffix}",
                "article_name": "Convert-Beutel",
                "quantity": 1000,
                "color_count": COLOR_VALUE,
                "print_sides": "ds1",
                "cliche_costs": CLICHE_BASE,
            }],
        }, timeout=TIMEOUT)
        assert si.status_code in (200, 201), si.text
        created["sales_id"] = si.json()["id"]

        conv = session.post(
            f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}/convert-to-purchase",
            json={}, timeout=TIMEOUT,
        )
        assert conv.status_code == 200, conv.text
        created["purchase_id"] = conv.json().get("purchase_inquiry_id") or conv.json().get("id")
        assert created["purchase_id"], conv.text

        pi = session.get(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT).json()
        item = pi["items"][0]
        assert item["color_count"] == COLOR_VALUE, f"color_count verloren: {item.get('color_count')!r}"
        assert item["print_sides"] == "ds1", f"print_sides verloren: {item.get('print_sides')!r}"
        assert item["cliche_costs"] == pytest.approx(CLICHE_BASE), (
            f"cliche_costs verloren: {item.get('cliche_costs')!r}"
        )
    finally:
        if created.get("purchase_id"):
            session.delete(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT)
        if created.get("sales_id"):
            session.delete(f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}", timeout=TIMEOUT)
        if created.get("customer"):
            session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


def test_editing_color_count_in_purchase_syncs_back_to_sales(session):
    """Der gemeldete Ablauf: Farbanzahl in Einkauf/Anfragen von fz auf fz2 ändern.

    Anzeige und Bearbeiten-Formular der Einkaufsanfrage lesen die Positionen der
    Verkaufsanfrage — ohne Rückspiegelung wirkt die Änderung wie verworfen.
    """
    suffix = uuid.uuid4().hex[:6]
    created = {}
    try:
        cust = session.post(f"{BASE_URL}/api/customers", json={
            "customer_number": f"K-SYNC-{suffix}",
            "first_name": "Sync", "last_name": f"Kunde_{suffix}",
        }, timeout=TIMEOUT)
        assert cust.status_code == 200, cust.text
        created["customer"] = cust.json()

        si = session.post(f"{BASE_URL}/api/sales-inquiries", json={
            "customer_id": created["customer"]["id"],
            "items": [{
                "position_number": 1,
                "article_id": f"art-{suffix}", "article_name": "Sync-Beutel",
                "quantity": 1000, "color_count": "fz", "print_sides": "ds1",
            }],
        }, timeout=TIMEOUT)
        assert si.status_code in (200, 201), si.text
        created["sales_id"] = si.json()["id"]

        conv = session.post(
            f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}/convert-to-purchase",
            json={}, timeout=TIMEOUT,
        )
        assert conv.status_code == 200, conv.text
        created["purchase_id"] = conv.json().get("purchase_inquiry_id") or conv.json().get("id")

        # Bearbeiten in Einkauf/Anfragen: fz -> fz2
        pi = session.get(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT).json()
        items = pi["items"]
        items[0]["color_count"] = "fz2"
        upd = session.put(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}",
                          json={"items": items}, timeout=TIMEOUT)
        assert upd.status_code == 200, upd.text

        # Beide Seiten müssen den neuen Wert zeigen
        pi_after = session.get(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT).json()
        assert pi_after["items"][0]["color_count"] == "fz2"

        si_after = session.get(f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}", timeout=TIMEOUT).json()
        assert si_after["items"][0]["color_count"] == "fz2", (
            "Rückspiegelung fehlt – die Oberfläche zeigt weiter den alten Wert"
        )
        # Nicht mitgeschickte Felder dürfen dabei nicht geleert werden
        assert si_after["items"][0]["print_sides"] == "ds1"
    finally:
        if created.get("purchase_id"):
            session.delete(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT)
        if created.get("sales_id"):
            session.delete(f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}", timeout=TIMEOUT)
        if created.get("customer"):
            session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


def test_partial_update_does_not_wipe_sales_spec(session):
    """Ein PUT ohne Spezifikationsfelder darf die Verkaufsanfrage nicht leeren
    — `.get()` schrieb dort vorher bedingungslos None hinein."""
    suffix = uuid.uuid4().hex[:6]
    created = {}
    try:
        cust = session.post(f"{BASE_URL}/api/customers", json={
            "customer_number": f"K-PART-{suffix}",
            "first_name": "Partial", "last_name": f"Kunde_{suffix}",
        }, timeout=TIMEOUT).json()
        created["customer"] = cust

        si = session.post(f"{BASE_URL}/api/sales-inquiries", json={
            "customer_id": cust["id"],
            "items": [{
                "position_number": 1, "article_id": f"art-{suffix}",
                "article_name": "Partial-Beutel", "quantity": 1000,
                "color_count": "fz2", "print_sides": "ds1", "material": "pet",
            }],
        }, timeout=TIMEOUT)
        created["sales_id"] = si.json()["id"]

        conv = session.post(
            f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}/convert-to-purchase",
            json={}, timeout=TIMEOUT,
        )
        created["purchase_id"] = conv.json().get("purchase_inquiry_id") or conv.json().get("id")

        # Teil-Update: nur die Position mit Lieferzeit, ohne Spezifikationsfelder
        session.put(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}",
                    json={"items": [{"position_number": 1, "delivery_time_min": 3}]},
                    timeout=TIMEOUT)

        si_after = session.get(f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}", timeout=TIMEOUT).json()
        item = si_after["items"][0]
        assert item["color_count"] == "fz2", "Spezifikation wurde durch ein Teil-Update geleert"
        assert item["print_sides"] == "ds1"
        assert item["material"] == "pet"
        assert item["delivery_time_min"] == 3
    finally:
        if created.get("purchase_id"):
            session.delete(f"{BASE_URL}/api/purchase-inquiries/{created['purchase_id']}", timeout=TIMEOUT)
        if created.get("sales_id"):
            session.delete(f"{BASE_URL}/api/sales-inquiries/{created['sales_id']}", timeout=TIMEOUT)
        if created.get("customer"):
            session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
