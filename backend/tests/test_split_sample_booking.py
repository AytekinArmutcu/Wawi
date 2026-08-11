"""Tests für den Packlisten-Split mit Grund "Muster".

Die Differenz eines nur teilweise verpackten Postens soll ins **Musterlager**
gebucht werden (Stammdaten → Muster) statt als Restposten in der Packliste zu
landen — analog zum Zurückbehalten im Wareneingang.

Deckt ab:
- Buchung legt Musterartikel + IN-Bewegung an, mit der Spezifikation aus der
  Bestellposition (nicht aus dem Packing-Item, das sie nicht trägt).
- Es entsteht KEIN Restposten; das Original wird auf die verpackte Menge reduziert.
- Zweite Buchung derselben Variante erhöht denselben Eintrag (Property-Hash).
- Ohne auflösbare Bestellposition greift der Restposten-Fallback.
- Die anderen Gründe legen weiterhin einen Restposten an und rühren das
  Musterlager nicht an.
"""
import os
import uuid

import pytest
import requests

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
        "article_name": "Seitenfaltenbeutel Split-Muster",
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
        session.delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    if created.get("order_id"):
        session.delete(f"{BASE_URL}/api/purchase-orders/{created['order_id']}", timeout=TIMEOUT)
    if created.get("supplier"):
        session.delete(f"{BASE_URL}/api/suppliers/{created['supplier']['id']}", timeout=TIMEOUT)
    if created.get("customer"):
        session.delete(f"{BASE_URL}/api/customers/{created['customer']['id']}", timeout=TIMEOUT)


@pytest.fixture
def partial_packing_item(session):
    """Baut die Kette bis zu einem Packing-Item, das nur teilweise verpackt ist:
    Kunde + Lieferant + Bestellung → Produktionsplan → Wareneingang →
    an Logistik senden → quantity_packed setzen."""
    suffix = uuid.uuid4().hex[:6]
    created = {"samples": [], "packing_items": []}
    try:
        yield from _build(session, suffix, created)
    finally:
        _teardown(session, created)


def _build(session, suffix, created):
    cust = session.post(
        f"{BASE_URL}/api/customers",
        json={
            "customer_number": f"K-SPLM-{suffix}",
            "first_name": "Split",
            "last_name": f"Muster_{suffix}",
            "company": f"Split Muster GmbH {suffix}",
        },
        timeout=TIMEOUT,
    )
    assert cust.status_code == 200, cust.text
    created["customer"] = cust.json()

    sup = session.post(
        f"{BASE_URL}/api/suppliers",
        json={"supplier_number": f"L-SPLM-{suffix}", "name": f"Split Lieferant {suffix}"},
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

    # Teilverpackung: 15.000 von 20.000 → Differenz 5.000
    r = session.put(
        f"{BASE_URL}/api/packing-items/{packing['id']}",
        json={"quantity_packed": 15000},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    yield {
        "session": session,
        "created": created,
        "order_id": order_id,
        "packing_item": packing,
        "item": item,
        "customer": created["customer"],
        "supplier": created["supplier"],
        "rest": 5000,
    }


def _send_with_reason(ctx, reason, **split_extra):
    split = {"reason": reason, "inherit_fields": []}
    split.update(split_extra)
    r = ctx["session"].post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={"packing_item_ids": [ctx["packing_item"]["id"]], "split": split},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    return r.json()


def _packing_items_for_customer(ctx):
    """Über `customer_id` filtern, nicht über `purchase_order_id`: Letzteres steckt
    in der Inherit-Gruppe `references` und fehlt einem Restposten, der ohne sie
    angelegt wurde — sonst übersähe der Test genau den Restposten, den er sucht."""
    return [
        p for p in ctx["session"].get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
        if p.get("customer_id") == ctx["customer"]["id"]
    ]


def _find_sample(ctx):
    samples = ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json()
    match = [s for s in samples if s.get("article_id") == ctx["item"]["article_id"]]
    for s in match:
        if s["id"] not in ctx["created"]["samples"]:
            ctx["created"]["samples"].append(s["id"])
    return match


# ---------------------------------------------------------------------------
# Muster-Buchung
# ---------------------------------------------------------------------------

def test_muster_books_into_sample_warehouse(partial_packing_item):
    ctx = partial_packing_item
    body = _send_with_reason(ctx, "Muster", sample_location="Regal C / Fach 1")

    assert body["sample_count"] == 1
    assert body["sample_quantity"] == ctx["rest"]
    assert body["split_count"] == 0
    assert body["sample_unresolved"] == 0

    samples = _find_sample(ctx)
    assert len(samples) == 1, "genau ein Musterartikel erwartet"
    sample = samples[0]
    assert sample["quantity"] == ctx["rest"]
    assert sample["location"] == "Regal C / Fach 1"
    # Spezifikation stammt aus der Bestellposition, nicht aus dem Packing-Item
    assert sample["material"] == "pe"
    assert sample["material_thickness"] == 90
    assert sample["print_sides"] == "two_sided"
    assert sample["color_count"] == "2"
    assert sample["dimensions"].startswith("250")
    assert sample["customer_id"] == ctx["customer"]["id"]
    assert sample["supplier_id"] == ctx["supplier"]["id"]


def test_muster_creates_no_rest_item_and_reduces_original(partial_packing_item):
    ctx = partial_packing_item
    _send_with_reason(ctx, "Muster")
    _find_sample(ctx)

    items = _packing_items_for_customer(ctx)
    assert len(items) == 1, "es darf kein Restposten entstehen"
    original = items[0]
    assert original["id"] == ctx["packing_item"]["id"]
    assert original["quantity_production"] == 15000
    assert original["status"] == "in_verpackung"
    assert "Musterlager" in (original.get("warehouse_notes") or "")


def test_muster_records_movement_with_order_reference(partial_packing_item):
    ctx = partial_packing_item
    _send_with_reason(ctx, "Muster", sample_note="Messemuster Halle 4")
    sample = _find_sample(ctx)[0]

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample['id']}/movements", timeout=TIMEOUT
    ).json()
    assert len(movements) == 1
    mv = movements[0]
    assert mv["movement_type"] == "in"
    assert mv["quantity"] == ctx["rest"]
    assert mv["quantity_after"] == ctx["rest"]
    assert mv["source_order_id"] == ctx["order_id"]
    assert mv["note"] == "Messemuster Halle 4"


def test_second_muster_booking_increases_same_sample(partial_packing_item):
    """Zweite Buchung derselben Spezifikation darf keine Dublette erzeugen."""
    ctx = partial_packing_item
    _send_with_reason(ctx, "Muster")
    first = _find_sample(ctx)[0]

    # Position erneut oeffnen und nochmals teilweise verpacken
    s = ctx["session"]
    s.put(
        f"{BASE_URL}/api/packing-items/{ctx['packing_item']['id']}",
        json={"status": "offen", "quantity_packed": 10000},
        timeout=TIMEOUT,
    )
    body = _send_with_reason(ctx, "Muster")
    assert body["sample_count"] == 1
    assert body["sample_quantity"] == 5000  # 15.000 - 10.000

    samples = _find_sample(ctx)
    assert len(samples) == 1, "kein zweiter Eintrag, sondern Bestand erhoeht"
    assert samples[0]["id"] == first["id"]
    assert samples[0]["quantity"] == 10000


def test_muster_without_order_reference_falls_back_to_rest_item(session):
    """Ohne aufloesbare Bestellposition fehlt die Spezifikation – dann muss ein
    Restposten entstehen, damit die Menge nicht verlorengeht."""
    created = {"packing_items": []}
    try:
        r = session.post(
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
        )
        assert r.status_code == 200, r.text
        item = r.json()
        created["packing_items"].append(item["id"])

        session.put(
            f"{BASE_URL}/api/packing-items/{item['id']}",
            json={"quantity_packed": 6000},
            timeout=TIMEOUT,
        )

        body = session.post(
            f"{BASE_URL}/api/packing-items/send-to-warehouse",
            json={
                "packing_item_ids": [item["id"]],
                "split": {"reason": "Muster", "inherit_fields": []},
            },
            timeout=TIMEOUT,
        ).json()

        assert body["sample_count"] == 0
        assert body["sample_unresolved"] == 1
        assert body["split_count"] == 1

        rest = [
            p for p in session.get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
            if p.get("customer_name") == item["customer_name"] and p["id"] != item["id"]
        ]
        assert len(rest) == 1
        assert rest[0]["quantity_production"] == 2000
        created["packing_items"].append(rest[0]["id"])
    finally:
        for pid in created["packing_items"]:
            session.delete(f"{BASE_URL}/api/packing-items/{pid}", timeout=TIMEOUT)


def test_teilbestellung_does_not_touch_sample_warehouse(partial_packing_item):
    """Regression: die anderen Gruende buchen weiterhin nichts ins Musterlager."""
    ctx = partial_packing_item
    before = len(ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json())

    body = _send_with_reason(ctx, "Teilbestellung")
    assert body["split_count"] == 1
    assert body["sample_count"] == 0

    after = ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json()
    assert len(after) == before

    items = _packing_items_for_customer(ctx)
    assert len(items) == 2
    for p in items:
        if p["id"] not in ctx["created"]["packing_items"]:
            ctx["created"]["packing_items"].append(p["id"])
