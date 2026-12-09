"""
Tests für das Musterlager (Stammdaten → Muster).

Deckt ab:
- Buchung aus dem Wareneingang legt Eintrag + IN-Bewegung an
- Zweite Buchung derselben Variante erhöht denselben Eintrag (keine Dublette)
- Buchung über die Restmenge hinaus / nach sent_to_logistics → 400
- Entnahme über den Bestand hinaus → 400, gültige Entnahme reduziert den Bestand
- Packing-Item nach send-to-logistics trägt Ist-Menge minus Mustermenge
- Lagerplatz/Notiz pflegen, Löschen inkl. Bewegungen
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


# ---------------------------------------------------------------------------
# Fixtures & Helper
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def session():
    s = requests.Session()
    s.headers.update({"Content-Type": "application/json"})
    r = s.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, f"Login fehlgeschlagen: {r.text}"
    s.headers.update({"Authorization": f"Bearer {r.json()['access_token']}"})
    return s


def _item_payload(**overrides):
    """Eine Bestellposition mit vollständiger Spezifikation (bestimmt den Fingerprint)."""
    payload = {
        "article_id": f"art-{uuid.uuid4().hex[:8]}",
        "article_name": "Standbodenbeutel Muster-Test",
        "quantity": 20000,
        "purchase_price_per_1000": 100,
        "sales_price_per_1000": 150,
        "width": 200,
        "length": 300,
        "bottom_fold": 40,
        "material": "pet",
        "material_thickness": 80,
        "print_sides": "one_sided",
        "color_count": "4",
    }
    payload.update(overrides)
    return payload


def _teardown(session, created):
    """Alles wieder abräumen – auch wenn das Setup mittendrin abgebrochen ist.

    Wichtig: Kunden-/Lieferantennummern werden über ``count + 1`` vergeben, ein
    zurückgelassener Datensatz reißt eine Lücke und lässt nachfolgende Tests
    an einem Duplicate-Key scheitern.
    """
    for sample_id in created.get("samples", []):
        # Zweistufig: der erste Aufruf bucht nur den Restbestand aus
        # („aufgebraucht"), erst der zweite löscht den Eintrag.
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
def incoming_item(session):
    """Legt Kunde, Lieferant und eine Bestellung an, meldet sie im Produktionsplan
    als geliefert und erfasst die Ist-Menge im Wareneingang.

    Liefert ein Dict mit order_id, item_index, item_payload und received.
    Räumt am Ende alles wieder ab.
    """
    suffix = uuid.uuid4().hex[:6]
    created = {"samples": []}
    try:
        yield from _build_incoming_item(session, suffix, created)
    finally:
        _teardown(session, created)


def _build_incoming_item(session, suffix, created, item=None):
    # Kunden-/Lieferantennummer explizit setzen: die Generatoren zählen Dokumente
    # (count + 1), sodass von anderen Suites zurückgelassene Datensätze sonst zu
    # einem Duplicate-Key führen würden.
    cust = session.post(
        f"{BASE_URL}/api/customers",
        json={
            "customer_number": f"K-TEST-{suffix}",
            "first_name": "Muster",
            "last_name": f"Kunde_{suffix}",
            "company": f"Muster GmbH {suffix}",
        },
        timeout=TIMEOUT,
    )
    assert cust.status_code == 200, cust.text
    created["customer"] = cust.json()

    sup = session.post(
        f"{BASE_URL}/api/suppliers",
        json={"supplier_number": f"L-TEST-{suffix}", "name": f"Muster Lieferant {suffix}"},
        timeout=TIMEOUT,
    )
    assert sup.status_code == 200, sup.text
    created["supplier"] = sup.json()

    item = item or _item_payload()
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

    # Produktionsplan: Lieferung erfassen → ready_for_incoming
    r = session.put(
        f"{BASE_URL}/api/production-plan/{order_id}/items/0/delivered-quantity",
        json={"delivered_quantity": 20000},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json().get("ready_for_incoming") is True

    # Wareneingang: Ist-Menge erfassen (leichte Übermenge, Toleranz ok)
    received = 20100
    r = session.put(
        f"{BASE_URL}/api/warehouse/incoming/receive",
        json={"items": [{"order_id": order_id, "item_index": 0, "delivered_quantity": received}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    yield {
        "order_id": order_id,
        "item_index": 0,
        "item": item,
        "received": received,
        "customer": created["customer"],
        "supplier": created["supplier"],
        "session": session,
        "created": created,
    }


def _book_sample(ctx, quantity, **extra):
    payload = {"order_id": ctx["order_id"], "item_index": ctx["item_index"], "quantity": quantity}
    payload.update(extra)
    r = ctx["session"].post(f"{BASE_URL}/api/samples/from-incoming", json=payload, timeout=TIMEOUT)
    if r.status_code == 200:
        ctx["created"]["samples"].append(r.json()["sample_id"])
    return r


def _get_incoming_row(ctx):
    r = ctx["session"].get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true", timeout=TIMEOUT)
    assert r.status_code == 200
    for row in r.json():
        if row["order_id"] == ctx["order_id"] and row["item_index"] == ctx["item_index"]:
            return row
    return None


# ---------------------------------------------------------------------------
# Buchung aus dem Wareneingang
# ---------------------------------------------------------------------------

def test_booking_creates_sample_and_movement(incoming_item):
    ctx = incoming_item
    r = _book_sample(ctx, 100, location="Regal B / Fach 3", note="Messemuster")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["created"] is True
    assert body["quantity"] == 100

    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{body['sample_id']}", timeout=TIMEOUT).json()
    assert sample["quantity"] == 100
    assert sample["location"] == "Regal B / Fach 3"
    assert sample["material"] == "pet"
    assert sample["material_thickness"] == 80
    assert sample["dimensions"].startswith("200")
    assert sample["customer_id"] == ctx["customer"]["id"]
    assert sample["supplier_id"] == ctx["supplier"]["id"]

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{body['sample_id']}/movements", timeout=TIMEOUT
    ).json()
    assert len(movements) == 1
    assert movements[0]["movement_type"] == "in"
    assert movements[0]["quantity"] == 100
    assert movements[0]["quantity_after"] == 100
    assert movements[0]["source_order_id"] == ctx["order_id"]
    assert movements[0]["note"] == "Messemuster"


def test_incoming_row_reports_sample_quantity(incoming_item):
    ctx = incoming_item
    assert _get_incoming_row(ctx)["sample_quantity"] == 0
    assert _book_sample(ctx, 100).status_code == 200

    row = _get_incoming_row(ctx)
    assert row["sample_quantity"] == 100
    # Ist-Menge bleibt unverändert – die Toleranzprüfung soll die Lieferung bewerten
    assert row["delivered_quantity"] == ctx["received"]
    assert row["tolerance"]["status"] == "ok"


def test_second_booking_increments_same_sample(incoming_item):
    ctx = incoming_item
    first = _book_sample(ctx, 100)
    assert first.status_code == 200

    second = _book_sample(ctx, 60)
    assert second.status_code == 200, second.text
    assert second.json()["created"] is False
    assert second.json()["sample_id"] == first.json()["sample_id"]
    assert second.json()["quantity"] == 160

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{first.json()['sample_id']}/movements", timeout=TIMEOUT
    ).json()
    assert len(movements) == 2


def test_booking_beyond_remaining_quantity_rejected(incoming_item):
    ctx = incoming_item
    assert _book_sample(ctx, 100).status_code == 200
    r = _book_sample(ctx, ctx["received"])  # mehr als die Restmenge
    assert r.status_code == 400
    assert "verfügbar" in r.json()["detail"]


def test_booking_rejects_zero_quantity(incoming_item):
    r = _book_sample(incoming_item, 0)
    assert r.status_code == 400


def test_booking_after_send_to_logistics_rejected(incoming_item):
    ctx = incoming_item
    r = ctx["session"].post(
        f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
        json={"items": [{"order_id": ctx["order_id"], "item_index": ctx["item_index"]}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text

    r = _book_sample(ctx, 50)
    assert r.status_code == 400
    assert "Logistik" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Abzug beim Versand an die Logistik
# ---------------------------------------------------------------------------

def test_send_to_logistics_deducts_sample_quantity(incoming_item):
    ctx = incoming_item
    assert _book_sample(ctx, 100).status_code == 200

    r = ctx["session"].post(
        f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
        json={"items": [{"order_id": ctx["order_id"], "item_index": ctx["item_index"]}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["results"][0].get("sent") is True

    packing = ctx["session"].get(f"{BASE_URL}/api/packing-items", timeout=TIMEOUT).json()
    mine = [p for p in packing if p.get("purchase_order_id") == ctx["order_id"]]
    assert len(mine) == 1
    assert mine[0]["quantity_production"] == ctx["received"] - 100


def test_send_to_logistics_blocked_when_all_booked_as_samples(incoming_item):
    ctx = incoming_item
    assert _book_sample(ctx, ctx["received"]).status_code == 200

    r = ctx["session"].post(
        f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
        json={"items": [{"order_id": ctx["order_id"], "item_index": ctx["item_index"]}]},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200
    assert r.json()["results"][0].get("error") == "Gesamte Menge als Muster gebucht"


# ---------------------------------------------------------------------------
# Bewegungen im Musterlager
# ---------------------------------------------------------------------------

def test_out_movement_reduces_stock(incoming_item):
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/{sample_id}/movements",
        json={"movement_type": "out", "quantity": 10,
              "customer_id": ctx["customer"]["id"], "note": "an Kunde geschickt"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["quantity_after"] == 90
    assert r.json()["customer_name"] == ctx["customer"]["company"]

    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["quantity"] == 90


def test_out_movement_beyond_stock_rejected(incoming_item):
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/{sample_id}/movements",
        json={"movement_type": "out", "quantity": 101},
        timeout=TIMEOUT,
    )
    assert r.status_code == 400
    assert "Musterbestand" in r.json()["detail"]


def test_correction_sets_absolute_stock(incoming_item):
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/{sample_id}/movements",
        json={"movement_type": "correction", "quantity": 42, "note": "Inventur"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["quantity_after"] == 42

    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["quantity"] == 42


# ---------------------------------------------------------------------------
# Pflege & Löschen
# ---------------------------------------------------------------------------

def test_patch_updates_location_and_notes(incoming_item):
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    r = ctx["session"].patch(
        f"{BASE_URL}/api/samples/{sample_id}",
        json={"location": "Regal C", "notes": "nur noch Restposten"},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert r.json()["location"] == "Regal C"
    assert r.json()["notes"] == "nur noch Restposten"


def test_delete_with_stock_marks_used_up(incoming_item):
    """Erste Stufe: der Restbestand wird ausgebucht, der Eintrag bleibt."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    r = ctx["session"].delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "used_up"

    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    assert sample.status_code == 200
    assert sample.json()["quantity"] == 0

    # Das Ausbuchen steht als Bewegung in der Historie
    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT
    ).json()
    latest = movements[0]
    assert latest["movement_type"] == "out"
    assert latest["quantity"] == 100
    assert latest["quantity_after"] == 0


def test_second_delete_removes_sample_and_movements(incoming_item):
    """Zweite Stufe: auf einem aufgebrauchten Muster wird endgültig gelöscht."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    ctx["session"].delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    r = ctx["session"].delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "deleted"
    ctx["created"]["samples"].remove(sample_id)

    assert ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).status_code == 404
    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT
    ).json()
    assert movements == []


def test_used_up_sample_can_be_restocked(incoming_item):
    """Das Aufbrauchen ist umkehrbar — eine Zubuchung reicht."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]
    ctx["session"].delete(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT)

    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/{sample_id}/movements",
        json={"movement_type": "in", "quantity": 25},
        timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["quantity"] == 25


def test_sample_carries_source_order_number(incoming_item):
    """Für den Bestellfilter führt das Muster die Bestellnummern mit."""
    ctx = incoming_item
    order = ctx["session"].get(
        f"{BASE_URL}/api/purchase-orders/{ctx['order_id']}", timeout=TIMEOUT
    ).json()
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["source_order_numbers"] == [order["order_number"]]

    # Zweite Buchung aus derselben Bestellung ergibt keinen Doppeleintrag
    _book_sample(ctx, 50)
    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["source_order_numbers"] == [order["order_number"]]


def test_list_contains_booked_sample(incoming_item):
    ctx = incoming_item
    sample_id = _book_sample(ctx, 100).json()["sample_id"]

    samples = ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json()
    assert any(s["id"] == sample_id for s in samples)


# ---------------------------------------------------------------------------
# Was die Musterliste zeigt (seit 2026-12-09)
# ---------------------------------------------------------------------------

def test_masse_in_einer_zeile_wie_auf_den_belegen(incoming_item):
    """Vorher „200.0 x 300.0 mm + BF 40.0“ - eigene Kürzel, roh mit „.0“."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 10).json()["sample_id"]
    sample = ctx["session"].get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["dimensions"] == "200 x 300 + 40 mm"
    assert sample["dimensions_legend"] is None

    in_der_liste = next(
        s for s in ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT).json()
        if s["id"] == sample_id)
    assert in_der_liste["dimensions"] == "200 x 300 + 40 mm"


def test_bewegung_nennt_wer_gebucht_hat(incoming_item):
    """Gespeichert wird die Nutzer-ID, der Name kommt beim Lesen dazu. Die
    Oberfläche las `created_by_email`, das niemand mehr schreibt."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 10).json()["sample_id"]
    r = ctx["session"].post(
        f"{BASE_URL}/api/samples/{sample_id}/movements",
        json={"movement_type": "out", "quantity": 2}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text

    movements = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT).json()
    assert len(movements) == 2
    for m in movements:
        assert m["created_by"], m
        assert m["created_by_name"], m
        assert m["created_by_name"] != m["created_by"], "die ID ist kein Name"
        assert not m.get("created_by_email")


def test_druckmotiv_und_optik_stehen_am_muster(session):
    """Beide zählen zum Fingerprint: zwei Muster können sich allein darin
    unterscheiden, und die Liste zeigte den Unterschied nicht."""
    suffix = uuid.uuid4().hex[:6]
    created = {"samples": []}
    try:
        item = _item_payload(print_motif="vollflaechig", material_look="transparent")
        ctx = next(_build_incoming_item(session, suffix, created, item=item))
        sample_id = _book_sample(ctx, 10).json()["sample_id"]
        sample = session.get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
        assert sample["print_motif"] == "vollflaechig"
        assert sample["material_look"] == "transparent"
    finally:
        _teardown(session, created)


def test_muster_aus_zwei_bestellungen_zeigt_beide_kunden(session):
    """Wächst ein Muster über zwei Bestellungen zusammen, stand weiter nur der
    Kunde der ersten Buchung da."""
    item = _item_payload()
    erste, zweite = {"samples": []}, {"samples": []}
    try:
        ctx1 = next(_build_incoming_item(session, uuid.uuid4().hex[:6], erste, item=dict(item)))
        ctx2 = next(_build_incoming_item(session, uuid.uuid4().hex[:6], zweite, item=dict(item)))

        r1 = _book_sample(ctx1, 10)
        assert r1.status_code == 200 and r1.json()["created"] is True, r1.text
        r2 = _book_sample(ctx2, 5)
        assert r2.status_code == 200, r2.text
        assert r2.json()["created"] is False, "gleiche Spezifikation, gleiches Muster"
        assert r2.json()["sample_id"] == r1.json()["sample_id"]
        # Sonst löschte der zweite Teardown ein schon gelöschtes Muster - harmlos, aber unnötig.
        zweite["samples"] = []

        sample = session.get(
            f"{BASE_URL}/api/samples/{r1.json()['sample_id']}", timeout=TIMEOUT).json()
        assert sample["quantity"] == 15
        # Die erste Buchung bleibt die Hauptangabe ...
        assert sample["customer_id"] == ctx1["customer"]["id"]
        # ... und beide stehen in der Liste, die erste vorn, mit Namen.
        assert [k["id"] for k in sample["customers"]] == [ctx1["customer"]["id"], ctx2["customer"]["id"]]
        assert [k["name"] for k in sample["customers"]] == [
            ctx1["customer"]["company"], ctx2["customer"]["company"]]
        assert [lf["id"] for lf in sample["suppliers"]] == [ctx1["supplier"]["id"], ctx2["supplier"]["id"]]
        assert [lf["name"] for lf in sample["suppliers"]] == [
            ctx1["supplier"]["name"], ctx2["supplier"]["name"]]
        assert len(sample["source_order_numbers"]) == 2
    finally:
        _teardown(session, erste)
        _teardown(session, zweite)


def test_liste_nennt_die_gesamtzahl(incoming_item):
    """Über `helpers.listen.uebersicht`: ab hier meldet die Oberfläche von
    selbst, wenn mehr Muster da sind als geladen (`X-Truncated`)."""
    ctx = incoming_item
    _book_sample(ctx, 10)
    r = ctx["session"].get(f"{BASE_URL}/api/samples", timeout=TIMEOUT)
    assert r.status_code == 200
    assert int(r.headers["X-Total-Count"]) >= len(r.json()) >= 1
    assert "X-Truncated" not in r.headers


# ---------------------------------------------------------------------------
# Auskunft und Loeschen (seit 2026-12-09)
# ---------------------------------------------------------------------------

def test_zubuchung_merkt_sich_den_kunden_als_kennung(incoming_item):
    """Darueber findet die Auskunft nach Art. 15 die Zubuchung."""
    ctx = incoming_item
    sample_id = _book_sample(ctx, 10).json()["sample_id"]
    bewegung = ctx["session"].get(
        f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT).json()[0]
    assert bewegung["movement_type"] == "in"
    assert bewegung["origin_customer_id"] == ctx["customer"]["id"]
    assert not bewegung.get("customer_id"), "das bleibt das Ziel einer Entnahme"


def test_auskunft_nennt_das_muster_ohne_die_gegenseite(incoming_item):
    """Kunde und Lieferant finden ihr Muster in der Auskunft - der Kunde ohne
    den Lieferanten, der Lieferant ohne den Kunden, beide ohne Lagerplatz."""
    ctx = incoming_item
    s = ctx["session"]
    sample_id = _book_sample(ctx, 10, location="Regal Geheim").json()["sample_id"]

    for pfad, gegenseite in (
            (f"/api/customers/{ctx['customer']['id']}/export", ctx["supplier"]["name"]),
            (f"/api/suppliers/{ctx['supplier']['id']}/export", ctx["customer"]["company"])):
        r = s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
        assert r.status_code == 200, r.text
        daten = r.json()["daten"]
        assert [m["id"] for m in daten["sample_articles"]["eintraege"]] == [sample_id], pfad
        assert daten["sample_articles"]["eintraege"][0]["quantity"] == 10
        bewegungen = daten["sample_movements"]["eintraege"]
        assert [(b["movement_type"], b["quantity"]) for b in bewegungen] == [("in", 10)], pfad
        muster_teil = repr(daten["sample_articles"]) + repr(daten["sample_movements"])
        assert gegenseite not in muster_teil, pfad
        assert "Regal Geheim" not in muster_teil, pfad


def test_geloeschter_kunde_verschwindet_vom_muster(incoming_item):
    """Das Muster und sein Bestand bleiben, Name und Kennung gehen - auch wenn
    der Kunde wegen seiner Bestellung nur gesperrt wird."""
    ctx = incoming_item
    s = ctx["session"]
    sample_id = _book_sample(ctx, 10).json()["sample_id"]

    r = s.delete(f"{BASE_URL}/api/customers/{ctx['customer']['id']}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["muster"] == {"muster": 1, "bewegungen": 1}

    sample = s.get(f"{BASE_URL}/api/samples/{sample_id}", timeout=TIMEOUT).json()
    assert sample["quantity"] == 10
    assert sample["customer_id"] is None and sample["customer_name"] is None
    assert sample["customers"] == [] and sample["customer_ids"] == []
    # Der Lieferant ist nicht geloescht worden.
    assert sample["supplier_id"] == ctx["supplier"]["id"]
    bewegung = s.get(f"{BASE_URL}/api/samples/{sample_id}/movements", timeout=TIMEOUT).json()[0]
    assert bewegung["origin_customer_id"] is None and bewegung["quantity"] == 10


def test_unknown_sample_returns_404(session):
    r = session.get(f"{BASE_URL}/api/samples/{uuid.uuid4()}", timeout=TIMEOUT)
    assert r.status_code == 404


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
