"""Tests für die Musterbuchung aus der Packliste.

`POST /api/samples/from-packing-item` ist das Gegenstück zu `/from-incoming`
für Ware, die den Wareneingang schon verlassen hat. Die Mustermenge wird direkt
von `quantity_production` abgezogen, weil es hier keinen späteren Abzugspunkt
mehr gibt.

Deckt ab:
- Buchung legt Musterartikel + IN-Bewegung an, mit der Spezifikation aus der
  Bestellposition (nicht aus dem Packing-Item, das sie nicht trägt).
- Offene Menge wird reduziert, Audit-Notiz landet am Packing-Item.
- Zweite Buchung derselben Variante erhöht denselben Eintrag (Property-Hash).
- Vollständige Buchung lässt die Position mit 0 zurück.
- Validierung: zu große Menge, nicht-offene Position, fehlender Bestellbezug.
"""
import os
import uuid

import pytest
import requests
from _testdaten import bestellungen_direkt_entfernen

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
assert BASE_URL, "REACT_APP_BACKEND_URL missing"

ADMIN_CREDS = {
    "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
    "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123"),
}

TIMEOUT = 20


@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _item_payload(**overrides):
    """Bestellposition mit vollständiger Spezifikation – sie bestimmt den
    Property-Hash, über den Muster gruppiert werden."""
    payload = {
        "article_id": f"art-{uuid.uuid4().hex[:8]}",
        "article_name": "Seitenfaltenbeutel Muster-Packliste",
        "quantity": 20000,
        "purchase_price_per_1000": 100,
        "sales_price_per_1000": 150,
        "width": 250,
        "length": 400,
        "side_pocket": 60,
        "material": "pe",
        "material_thickness": 90,
        "print_sides": "two_sided",
        "color_count": "2",
    }
    payload.update(overrides)
    return payload


def _teardown(session, created):
    """Aufräumen strikt über IDs aus den Anlege-Antworten – Kunden-/Lieferanten-
    nummern werden über ``count + 1`` vergeben, eine Lücke lässt nachfolgende
    Tests an einem Duplicate-Key scheitern."""
    for item_id in created.get("packing_items", []):
        session.delete(f"{BASE_URL}/api/packing-items/{item_id}", timeout=TIMEOUT)
    for sample_id in created.get("samples", []):
        # Zweistufig: erst aufbrauchen, dann löschen.
        session.delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
        session.delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    if created.get("order_id"):
        session.delete(f"{BASE_URL}/api/purchase-orders/{created['order_id']}", timeout=TIMEOUT)
        bestellungen_direkt_entfernen([created["order_id"]])
    if created.get("supplier"):
        session.delete(f"{BASE_URL}/api/suppliers/{created['supplier']['id']}", timeout=TIMEOUT)
    if created.get("customer"):
        session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


@pytest.fixture
def packing_item(session):
    """Baut die Kette bis zu einem offenen Packing-Item:
    Kunde + Lieferant + Bestellung → Produktionsplan → Wareneingang →
    an Logistik senden."""
    suffix = uuid.uuid4().hex[:6]
    created = {"samples": [], "packing_items": []}
    try:
        yield from _build(session, suffix, created)
    finally:
        _teardown(session, created)


@pytest.fixture
def packing_item_with_incoming_sample(session):
    """Wie `packing_item`, aber es wurde schon im **Wareneingang** ein Muster
    zurückbehalten — die Menge ist an der Packlisten-Position damit weg."""
    suffix = uuid.uuid4().hex[:6]
    created = {"samples": [], "packing_items": []}
    try:
        yield from _build(session, suffix, created, incoming_sample=50)
    finally:
        _teardown(session, created)


def _build(session, suffix, created, incoming_sample=0):
    cust = session.post(
        f"{BASE_URL}/api/customers",
        json={
            "customer_number": f"K-PSMP-{suffix}",
            "first_name": "Muster",
            "last_name": f"Packliste_{suffix}",
            "company": f"Muster Packliste GmbH {suffix}",
        },
        timeout=TIMEOUT,
    )
    assert cust.status_code == 200, cust.text
    created["customer"] = cust.json()

    sup = session.post(
        f"{BASE_URL}/api/suppliers",
        json={"supplier_number": f"L-PSMP-{suffix}", "name": f"Muster Lieferant {suffix}"},
        timeout=TIMEOUT,
    )
    assert sup.status_code == 200, sup.text
    created["supplier"] = sup.json()

    item = _item_payload()
    order = session.post(
        f"{BASE_URL}/api/purchase-orders/quick-create",
        json={
            "customer_id": created["customer"]["id"],
            "supplier_id": created["supplier"]["id"],
            "status_target": "ordered",
            "items": [item],
        },
        timeout=TIMEOUT,
    )
    assert order.status_code == 200, order.text
    order_id = order.json()["order_id"]
    created["order_id"] = order_id

    r = session.put(
        f"{BASE_URL}/api/production-plan/{order_id}/items/0/delivered-quantity",
        json={"delivered_quantity": 20000},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    r = session.put(
        f"{BASE_URL}/api/warehouse/incoming/receive",
        json={"items": [{"order_id": order_id, "item_index": 0, "delivered_quantity": 20000}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    if incoming_sample:
        # Muss VOR dem Versand an die Logistik passieren – danach lehnt
        # `/samples/from-incoming` ab.
        r = session.post(
            f"{BASE_URL}/api/samples/from-incoming",
            json={"order_id": order_id, "item_index": 0, "quantity": incoming_sample},
            timeout=TIMEOUT,
        )
        assert r.status_code == 200, r.text
        created["samples"].append(r.json()["sample_id"])

    r = session.post(
        f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
        json={"items": [{"order_id": order_id, "item_index": 0}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    packing = next(
        p for p in session.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
        if p.get("purchase_order_id") == order_id
    )
    created["packing_items"].append(packing["id"])

    yield {
        "session": session,
        "created": created,
        "order_id": order_id,
        "packing_item": packing,
        "item": item,
        "customer": created["customer"],
        "supplier": created["supplier"],
        # Die Mustermenge aus dem Wareneingang wird beim Versand an die
        # Logistik abgezogen.
        "available": 20000 - incoming_sample,
        "incoming_sample": incoming_sample,
    }


def _request_sample(ctx, quantity, **extra):
    """Erste Stufe: Musterentnahme beauftragen (bucht noch nichts)."""
    payload = {"packing_item_id": ctx["packing_item"]["id"], "quantity": quantity}
    payload.update(extra)
    return ctx["session"].post(
        f"{BASE_URL}/api/samples/from-packing-item", json=payload, timeout=TIMEOUT
    )


def _confirm_sample(ctx):
    """Zweite Stufe: Entnahme bestätigen – jetzt sinkt die Menge und der
    Musterbestand entsteht."""
    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/packing-request/{ctx['packing_item']['id']}/confirm",
        timeout=TIMEOUT,
    )
    if r.status_code == 200:
        ctx["created"]["samples"].append(r.json()["sample_id"])
    return r


def _cancel_sample(ctx):
    return ctx["session"].delete(
        f"{BASE_URL}/api/samples/packing-request/{ctx['packing_item']['id']}", timeout=TIMEOUT
    )


def _book(ctx, quantity, **extra):
    """Beide Stufen in einem Rutsch — für die Tests, die nur das Ergebnis prüfen."""
    r = _request_sample(ctx, quantity, **extra)
    if r.status_code != 200:
        return r
    return _confirm_sample(ctx)


def _reload_packing_item(ctx):
    return next(
        p for p in ctx["session"].get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
        if p["id"] == ctx["packing_item"]["id"]
    )


# ---------------------------------------------------------------------------
# Buchung
# ---------------------------------------------------------------------------

def test_booking_creates_sample_with_spec_from_order_item(packing_item):
    ctx = packing_item
    r = _book(ctx, 500, location="Regal C / Fach 1", note="Messemuster")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    assert body["quantity"] == 500
    assert body["remaining_quantity"] == 19500

    sample = ctx["session"].get(
        f"{BASE_URL}/api/samples/{body['sample_id']}", timeout=TIMEOUT
    ).json()
    assert sample["quantity"] == 500
    assert sample["location"] == "Regal C / Fach 1"
    # Spezifikation stammt aus der Bestellposition, nicht aus dem Packing-Item
    assert sample["material"] == "pe"
    assert sample["material_thickness"] == 90
    assert sample["print_sides"] == "two_sided"
    assert sample["color_count"] == "2"
    assert sample["dimensions"].startswith("250")
    assert sample["customer_id"] == ctx["customer"]["id"]
    assert sample["supplier_id"] == ctx["supplier"]["id"]


def test_booking_reduces_open_quantity_and_notes_it(packing_item):
    ctx = packing_item
    _book(ctx, 500)

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == 19500
    assert item["status"] == "offen"
    assert "Musterlager" in (item.get("warehouse_notes") or "")


def test_booking_reduces_packed_quantity_too(packing_item):
    """Die Ware verlässt die Position physisch – `quantity_packed` muss
    mitsinken, sonst steht in der Packliste "verpackt > Gesamtmenge"
    (gemeldet als "9900/9800")."""
    ctx = packing_item
    # Position ist voll verpackt: 20.000 von 20.000
    ctx["session"].put(
        f"{BASE_URL}/api/packing-items/{ctx['packing_item']['id']}",
        json={"quantity_packed": 20000},
        timeout=TIMEOUT,
    )

    _book(ctx, 100)

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == 19900
    assert item["quantity_packed"] == 19900
    assert item["quantity_packed"] <= item["quantity_production"]


def test_booking_never_pushes_packed_below_zero(packing_item):
    """Teilverpackte Position: `quantity_packed` darf nicht negativ werden,
    wenn mehr gebucht wird als verpackt ist."""
    ctx = packing_item
    ctx["session"].put(
        f"{BASE_URL}/api/packing-items/{ctx['packing_item']['id']}",
        json={"quantity_packed": 50},
        timeout=TIMEOUT,
    )

    _book(ctx, 500)

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == 19500
    assert item["quantity_packed"] == 0


def test_booking_records_movement_with_order_reference(packing_item):
    ctx = packing_item
    r = _book(ctx, 300, note="Messemuster Halle 4")
    sample_id = r.json()["sample_id"]

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT
    ).json()
    assert len(movements) == 1
    mv = movements[0]
    assert mv["movement_type"] == "in"
    assert mv["quantity"] == 300
    assert mv["quantity_after"] == 300
    assert mv["source_order_id"] == ctx["order_id"]
    assert mv["note"] == "Messemuster Halle 4"


def test_second_booking_increases_same_sample(packing_item):
    """Zweite Buchung derselben Spezifikation darf keine Dublette erzeugen."""
    ctx = packing_item
    first = _book(ctx, 500).json()
    second = _book(ctx, 200).json()

    assert second["sample_id"] == first["sample_id"]
    assert second["created"] is False
    assert second["quantity"] == 700
    assert second["remaining_quantity"] == 19300

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{first['sample_id']}/movements", timeout=TIMEOUT
    ).json()
    assert len(movements) == 2


def test_booking_full_quantity_leaves_position_empty(packing_item):
    ctx = packing_item
    r = _book(ctx, ctx["available"])
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 0
    assert "keine offene Menge" in r.json()["message"]

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == 0


# ---------------------------------------------------------------------------
# Zweistufig: beauftragen, dann bestätigen
# ---------------------------------------------------------------------------

def test_request_does_not_touch_quantity(packing_item):
    """Erste Stufe ist nur ein Auftrag — die Ware liegt noch im Stapel."""
    ctx = packing_item
    r = _request_sample(ctx, 500, location="Regal C / Fach 1", note="Messemuster")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "requested"

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == ctx["available"]
    assert item["sample_request"]["quantity"] == 500
    assert item["sample_request"]["location"] == "Regal C / Fach 1"
    assert item["sample_request"]["note"] == "Messemuster"

    # Noch kein Musterbestand entstanden
    samples = ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json()
    assert not any(s.get("article_id") == ctx["item"]["article_id"] for s in samples)


def test_confirm_books_sample_and_reduces_quantity(packing_item):
    """Zweite Stufe: erst jetzt sinkt die Menge und der Musterbestand entsteht."""
    ctx = packing_item
    _request_sample(ctx, 500, note="Messemuster")
    r = _confirm_sample(ctx)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "confirmed"
    assert body["remaining_quantity"] == ctx["available"] - 500

    item = _reload_packing_item(ctx)
    assert item["quantity_production"] == ctx["available"] - 500
    assert item.get("sample_request") is None
    assert "entnommen" in (item.get("warehouse_notes") or "")

    sample = ctx["session"].get(
        f"{BASE_URL}/api/samples/{body['sample_id']}", timeout=TIMEOUT
    ).json()
    assert sample["quantity"] == 500


def test_second_request_replaces_the_open_one(packing_item):
    """Ein erneuter Auftrag korrigiert die Menge, statt einen zweiten anzulegen."""
    ctx = packing_item
    _request_sample(ctx, 500)
    _request_sample(ctx, 800)

    item = _reload_packing_item(ctx)
    assert item["sample_request"]["quantity"] == 800

    body = _confirm_sample(ctx).json()
    assert body["quantity"] == 800


def test_request_can_be_cancelled(packing_item):
    ctx = packing_item
    _request_sample(ctx, 500)

    r = _cancel_sample(ctx)
    assert r.status_code == 200, r.text
    item = _reload_packing_item(ctx)
    assert item.get("sample_request") is None
    assert item["quantity_production"] == ctx["available"]
    assert "verworfen" in (item.get("warehouse_notes") or "")


def test_confirm_without_request_rejected(packing_item):
    r = _confirm_sample(packing_item)
    assert r.status_code == 400
    assert "beauftragt" in r.json()["detail"]


def test_request_blocked_when_sample_taken_at_incoming(packing_item_with_incoming_sample):
    """Wurde die Menge schon im Wareneingang zurückbehalten, ist sie hier weg."""
    r = _request_sample(packing_item_with_incoming_sample, 100)
    assert r.status_code == 400
    assert "Wareneingang" in r.json()["detail"]


def test_packlist_reports_incoming_sample_quantity(packing_item_with_incoming_sample):
    """Die Packliste braucht die Wareneingangs-Mustermenge, um die Aktion
    auszublenden."""
    ctx = packing_item_with_incoming_sample
    item = _reload_packing_item(ctx)
    assert item["incoming_sample_quantity"] == ctx["incoming_sample"]
    assert item["quantity_production"] == ctx["available"]


def test_packlist_without_incoming_sample_reports_zero(packing_item):
    assert _reload_packing_item(packing_item)["incoming_sample_quantity"] == 0


# ---------------------------------------------------------------------------
# Validierung
# ---------------------------------------------------------------------------

def test_booking_beyond_available_rejected(packing_item):
    ctx = packing_item
    r = _book(ctx, ctx["available"] + 1)
    assert r.status_code == 400
    assert "verfügbar" in r.json()["detail"]
    assert _reload_packing_item(ctx)["quantity_production"] == ctx["available"]


def test_booking_zero_or_negative_rejected(packing_item):
    ctx = packing_item
    assert _book(ctx, 0).status_code == 400
    assert _book(ctx, -5).status_code == 400


def test_booking_on_non_open_position_rejected(packing_item):
    ctx = packing_item
    ctx["session"].put(
        f"{BASE_URL}/api/packing-items/{ctx['packing_item']['id']}",
        json={"status": "in_verpackung"},
        timeout=TIMEOUT,
    )
    r = _book(ctx, 100)
    assert r.status_code == 400
    assert "offene Positionen" in r.json()["detail"]


def test_booking_unknown_packing_item_returns_404(session):
    r = session.post(
        f"{BASE_URL}/api/samples/from-packing-item",
        json={"packing_item_id": "does-not-exist", "quantity": 10},
        timeout=TIMEOUT,
    )
    assert r.status_code == 404


def test_booking_without_order_reference_rejected(session):
    """Ohne Bestellbezug fehlt die Spezifikation – dann muss die Buchung mit
    einer verständlichen Meldung abgelehnt werden statt falsch zu gruppieren."""
    created = []
    try:
        item = session.post(
            f"{BASE_URL}/api/packing-items",
            json={
                "customer_id": "cust-orphan",
                "customer_name": f"ORPHAN_{uuid.uuid4().hex[:6]}",
                "article_id": f"art-{uuid.uuid4().hex[:8]}",
                "article_name": "Ohne Bestellbezug",
                "quantity_production": 8000,
                "quantity_packed": 0,
                "status": "offen",
            },
            timeout=TIMEOUT,
        ).json()
        created.append(item["id"])

        r = session.post(
            f"{BASE_URL}/api/samples/from-packing-item",
            json={"packing_item_id": item["id"], "quantity": 100},
            timeout=TIMEOUT,
        )
        assert r.status_code == 400
        assert "Bestellposition" in r.json()["detail"]
    finally:
        for pid in created:
            session.delete(f"{BASE_URL}/api/packing-items/{pid}", timeout=TIMEOUT)
