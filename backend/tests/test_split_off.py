"""Tests für das Abspalten einer Teilmenge aus der Packliste.

`POST /api/packing-items/split-off` löst die frühere Split-Logik im
Send-to-Warehouse ab. Kernregel: das **Original bleibt bestehen und behält den
Rest**, abgespalten wird die eingegebene Menge als neue Position — bei
`target="lager"` beim Lager-Kunden (Status `offen` = eingelagert), bei
`target="teilbestellung"` beim selben Kunden im Status `in_verpackung`.

Deckt ab:
- Lagerware: neue Position beim Lager-Kunden, Original behält den Rest.
- Teilbestellung: neue Position in der Verpackung, Rest bleibt offen beim Kunden.
- Vererbung der Bezüge; Frachtgruppen-Felder werden NICHT vererbt.
- `quantity_packed` sinkt am Original mit (Invariante verpackt <= Gesamtmenge).
- Validierung: Menge, Status, Frachtgruppe, unbekannte ID, ungültiges Ziel,
  fehlender Lager-Kunde.
- Regression: `send-to-warehouse` nimmt keinen `split`-Parameter mehr entgegen
  und sendet die komplette Menge.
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
def headers():
    r = requests.post(f"{BASE_URL}/api/auth/login", json=ADMIN_CREDS, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return {
        "Authorization": f"Bearer {r.json()['access_token']}",
        "Content-Type": "application/json",
    }


def _create_item(headers, **overrides):
    payload = {
        "customer_id": f"cust-{uuid.uuid4().hex[:8]}",
        "customer_name": f"SPLITOFF_{uuid.uuid4().hex[:6]}",
        "customer_number": "K-SPLITOFF",
        "article_id": "art-splitoff",
        "article_name": "SPLITOFF_ART",
        "order_number": f"SO-{uuid.uuid4().hex[:6]}",
        "quantity_production": 10000,
        "quantity_packed": 0,
        "status": "offen",
        "width": 400, "length": 600,
    }
    payload.update(overrides)
    r = requests.post(f"{BASE_URL}/api/packing-items", json=payload, headers=headers, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    return r.json()


def _put(headers, item_id, **fields):
    r = requests.put(
        f"{BASE_URL}/api/packing-items/{item_id}", json=fields, headers=headers, timeout=TIMEOUT
    )
    assert r.status_code == 200, r.text
    return r.json()


def _split_off(headers, item_id, quantity, target, note=None):
    return requests.post(
        f"{BASE_URL}/api/packing-items/split-off",
        json={"packing_item_id": item_id, "quantity": quantity, "target": target, "note": note},
        headers=headers, timeout=TIMEOUT,
    )


def _all_items(headers):
    return requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=TIMEOUT).json()


def _items_of_customer(headers, customer_name):
    return [i for i in _all_items(headers) if i.get("customer_name") == customer_name]


def _create_warehouse_customer(headers):
    suffix = uuid.uuid4().hex[:6]
    r = requests.post(
        f"{BASE_URL}/api/customers",
        json={
            "customer_number": f"K-LAGER-{suffix}",
            "first_name": "Eigen",
            "last_name": f"Lager_{suffix}",
            "company": f"Eigenes Lager {suffix}",
            "is_internal_warehouse": True,
        },
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------------------
# Lagerware
# ---------------------------------------------------------------------------

def test_split_off_to_lager_creates_stock_item_and_keeps_rest(headers):
    wc = _create_warehouse_customer(headers)
    item = _create_item(headers, quantity_production=10000)

    r = _split_off(headers, item["id"], 2000, "lager", note="Rest wartet auf Freigabe")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["quantity"] == 2000
    assert body["remaining_quantity"] == 8000

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 8000
    assert original["status"] == "offen"
    assert original["customer_id"] == item["customer_id"]

    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])
    assert new_item["quantity_production"] == 2000
    assert new_item["status"] == "offen"
    assert new_item["customer_id"] == wc["id"]
    assert "Lagerware" in (new_item.get("warehouse_notes") or "")
    assert "Rest wartet auf Freigabe" in (new_item.get("warehouse_notes") or "")

    requests.delete(f"{BASE_URL}/api/customers/{wc['id']}", headers=headers, timeout=TIMEOUT)


def test_split_off_to_lager_without_warehouse_customer_rejected(headers):
    """Ohne Lager-Kunden gibt es kein Ziel – muss mit klarer Meldung scheitern."""
    existing = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=TIMEOUT)
    if existing.status_code == 200:
        pytest.skip("Es existiert bereits ein Lager-Kunde in dieser DB")

    item = _create_item(headers)
    r = _split_off(headers, item["id"], 100, "lager")
    assert r.status_code == 400
    assert "Lager-Kunde" in r.json()["detail"]


# ---------------------------------------------------------------------------
# Teilbestellung
# ---------------------------------------------------------------------------

def test_split_off_partial_order_goes_to_packaging(headers):
    item = _create_item(headers, quantity_production=10000)

    r = _split_off(headers, item["id"], 3000, "teilbestellung")
    assert r.status_code == 200, r.text
    body = r.json()

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])

    # Original bleibt offen beim Kunden und behaelt den Rest
    assert original["quantity_production"] == 7000
    assert original["status"] == "offen"
    assert original["customer_id"] == item["customer_id"]

    # Teilbestellung geht an die Verpackung, gleicher Kunde
    assert new_item["quantity_production"] == 3000
    assert new_item["quantity_packed"] == 3000
    assert new_item["status"] == "in_verpackung"
    assert new_item["customer_id"] == item["customer_id"]


def test_split_off_inherits_references_but_not_freight_group(headers):
    item = _create_item(
        headers,
        quantity_production=10000,
        confirmation_number="AB-SPLITOFF",
        delivery_week_customer=17,
        delivery_year_customer=2026,
        notes="interne Notiz",
    )
    _put(headers, item["id"], is_urgent=True)

    body = _split_off(headers, item["id"], 4000, "teilbestellung").json()
    new_item = next(i for i in _all_items(headers) if i["id"] == body["new_item_id"])

    assert new_item["order_number"] == item["order_number"]
    assert new_item["confirmation_number"] == "AB-SPLITOFF"
    assert new_item["delivery_week_customer"] == 17
    assert new_item["article_name"] == item["article_name"]
    assert new_item["width"] == 400
    assert new_item["is_urgent"] is True
    assert new_item["notes"] == "interne Notiz"
    # Frachtgruppen-Zugehoerigkeit darf NICHT mitwandern
    assert not new_item.get("freight_group_id")


def test_split_off_reduces_packed_quantity_on_original(headers):
    """Invariante: verpackte Menge darf die Gesamtmenge nie uebersteigen."""
    item = _create_item(headers, quantity_production=10000)
    _put(headers, item["id"], quantity_packed=10000)

    r = _split_off(headers, item["id"], 2500, "teilbestellung")
    assert r.status_code == 200, r.text

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 7500
    assert original["quantity_packed"] == 7500
    assert original["quantity_packed"] <= original["quantity_production"]


def test_split_off_full_quantity_leaves_position_empty(headers):
    item = _create_item(headers, quantity_production=5000)
    r = _split_off(headers, item["id"], 5000, "teilbestellung")
    assert r.status_code == 200, r.text
    assert r.json()["remaining_quantity"] == 0
    assert "keine offene Menge" in r.json()["message"]

    original = next(i for i in _all_items(headers) if i["id"] == item["id"])
    assert original["quantity_production"] == 0


# ---------------------------------------------------------------------------
# Validierung
# ---------------------------------------------------------------------------

def test_split_off_beyond_available_rejected(headers):
    item = _create_item(headers, quantity_production=1000)
    r = _split_off(headers, item["id"], 1001, "teilbestellung")
    assert r.status_code == 400
    assert "verfügbar" in r.json()["detail"]


def test_split_off_zero_rejected(headers):
    item = _create_item(headers)
    assert _split_off(headers, item["id"], 0, "teilbestellung").status_code == 400
    assert _split_off(headers, item["id"], -10, "teilbestellung").status_code == 400


def test_split_off_invalid_target_rejected(headers):
    item = _create_item(headers)
    r = _split_off(headers, item["id"], 100, "muster")
    assert r.status_code == 400
    assert "Ziel" in r.json()["detail"]


def test_split_off_non_open_position_rejected(headers):
    item = _create_item(headers)
    _put(headers, item["id"], status="in_verpackung")
    r = _split_off(headers, item["id"], 100, "teilbestellung")
    assert r.status_code == 400
    assert "offene Positionen" in r.json()["detail"]


def test_split_off_grouped_position_rejected(headers):
    """Frachtgruppen gehen als komplette Palette raus - nicht teilbar."""
    item = _create_item(headers)
    _put(headers, item["id"], freight_group_id="grp-splitoff-001")
    r = _split_off(headers, item["id"], 100, "teilbestellung")
    assert r.status_code == 400
    assert "Frachtgruppe" in r.json()["detail"]


def test_split_off_unknown_item_returns_404(headers):
    r = _split_off(headers, "does-not-exist", 100, "lager")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# Regression: send-to-warehouse kennt keinen Split mehr
# ---------------------------------------------------------------------------

def test_send_to_warehouse_sends_full_quantity_without_split(headers):
    item = _create_item(headers, quantity_production=9000)
    _put(headers, item["id"], quantity_packed=6000)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={"packing_item_ids": [item["id"]]},
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    assert "split_count" not in r.json()

    mine = _items_of_customer(headers, item["customer_name"])
    assert len(mine) == 1, "kein Restposten mehr - die volle Menge geht raus"
    assert mine[0]["status"] == "in_verpackung"
    assert mine[0]["quantity_production"] == 9000


def test_send_to_warehouse_ignores_legacy_split_param(headers):
    """Ein alter Client mit `split` im Body darf keinen 500er ausloesen."""
    item = _create_item(headers, quantity_production=4000)
    _put(headers, item["id"], quantity_packed=1000)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Teilbestellung", "inherit_fields": []},
        },
        headers=headers, timeout=TIMEOUT,
    )
    assert r.status_code == 200, r.text
    mine = _items_of_customer(headers, item["customer_name"])
    assert len(mine) == 1
    assert mine[0]["quantity_production"] == 4000
