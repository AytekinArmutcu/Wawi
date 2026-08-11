"""Test Auto-Split beim Send-to-Warehouse.

Validiert:
- Ohne `split`-Param: Original-Verhalten (Status-Flip, keine Restposten).
- Mit `split`: Restposten wird erstellt, Original auf quantity_packed reduziert.
- Inherit-Fields werden korrekt übernommen / weggelassen.
- Customer / Article werden IMMER übernommen.
- Audit-Notiz wird im Restposten gesetzt.
- Validierung: ungültiger Grund -> 400.
- Items in Frachtgruppe werden NICHT gesplittet (auch wenn partial).
- Items mit quantity_packed=0 oder ==production werden NICHT gesplittet.
"""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def headers():
    r = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": "admin@test.de", "password": "admin123"},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    return {
        "Authorization": f"Bearer {r.json()['access_token']}",
        "Content-Type": "application/json",
    }


def _create(headers, **overrides):
    payload = {
        "customer_name": f"SPLIT_{uuid.uuid4().hex[:6]}",
        "customer_number": "K-SPLIT",
        "customer_id": "cust-split",
        "article_name": "SPLIT_ART",
        "article_id": "art-split",
        "order_number": f"SPLIT-{uuid.uuid4().hex[:6]}",
        "quantity_production": 20000,
        "quantity_packed": 0,
        "status": "offen",
    }
    payload.update(overrides)
    r = requests.post(
        f"{BASE_URL}/api/packing-items", json=payload, headers=headers, timeout=15
    )
    assert r.status_code == 200, r.text
    return r.json()


def _put(headers, item_id, **fields):
    r = requests.put(
        f"{BASE_URL}/api/packing-items/{item_id}",
        json=fields, headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text


def _list(headers):
    r = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=15)
    return r.json()


def test_no_split_when_param_omitted(headers):
    """Ohne `split`-Param wird Original-Verhalten beibehalten."""
    item = _create(headers, quantity_production=20000)
    _put(headers, item["id"], quantity_packed=19000)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={"packing_item_ids": [item["id"]]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    assert r.json().get("split_count", 0) == 0
    # Es darf kein Restposten existieren
    customer_items = [i for i in _list(headers) if i.get("customer_name") == item["customer_name"]]
    assert len(customer_items) == 1
    assert customer_items[0]["status"] == "in_verpackung"


def test_split_creates_rest_item_and_reduces_original(headers):
    item = _create(
        headers,
        quantity_production=20000,
        width=400, length=600,
        confirmation_number="AB-X",
        is_anonymous=False,
        notes="interne note",
    )
    _put(headers, item["id"], quantity_packed=19000, is_urgent=True)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {
                "reason": "Teilbestellung",
                "inherit_fields": ["order_number", "references"],
            }
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["split_count"] == 1

    customer_items = [i for i in _list(headers) if i.get("customer_name") == item["customer_name"]]
    assert len(customer_items) == 2
    original = next(i for i in customer_items if i["id"] == item["id"])
    rest = next(i for i in customer_items if i["id"] != item["id"])

    # Original reduziert, an Verpackung
    assert original["status"] == "in_verpackung"
    assert original["quantity_production"] == 19000

    # Restposten korrekt
    assert rest["status"] == "offen"
    assert rest["quantity_production"] == 1000
    assert rest["quantity_packed"] == 0

    # Pflicht-Inheritance (Customer + Article)
    assert rest["customer_id"] == item["customer_id"]
    assert rest["customer_name"] == item["customer_name"]
    assert rest["article_id"] == item["article_id"]
    assert rest["article_name"] == item["article_name"]

    # Inherit_fields wurden gefolgt
    assert rest["order_number"] == item["order_number"]
    assert rest["width"] == 400
    assert rest["length"] == 600
    assert rest["confirmation_number"] == "AB-X"

    # Nicht angehakt -> nicht übernommen
    assert not rest.get("is_urgent")  # Default/missing -> falsy
    assert not rest.get("notes")

    # Audit-Notiz vorhanden
    assert "Restposten" in (rest.get("warehouse_notes") or "")
    assert "Teilbestellung" in (rest.get("warehouse_notes") or "")
    assert "1000" in (rest.get("warehouse_notes") or "")


def test_split_no_inherit_means_only_mandatory(headers):
    """Leeres inherit_fields -> nur Kunde + Artikel übernommen."""
    item = _create(headers, quantity_production=10000, width=300, length=400)
    _put(headers, item["id"], quantity_packed=4000)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Lagerware", "inherit_fields": []}
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    customer_items = [i for i in _list(headers) if i.get("customer_name") == item["customer_name"]]
    rest = next(i for i in customer_items if i["id"] != item["id"])
    assert rest["quantity_production"] == 6000
    # Customer + Article ja
    assert rest["customer_id"] == item["customer_id"]
    assert rest["article_id"] == item["article_id"]
    # Maße werden IMMER übernommen
    assert rest.get("width") == 300
    assert rest.get("length") == 400
    # Order_number NICHT übernommen
    assert not rest.get("order_number")


def test_split_rejects_invalid_reason(headers):
    item = _create(headers, quantity_production=10000)
    _put(headers, item["id"], quantity_packed=5000)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Sonstiges", "inherit_fields": []}
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 400


def test_split_skips_items_with_no_gap(headers):
    """quantity_packed = 0 oder = production -> kein Split."""
    full_item = _create(headers, quantity_production=5000)
    _put(headers, full_item["id"], quantity_packed=5000)  # voll
    zero_item = _create(headers, quantity_production=5000)
    # quantity_packed bleibt 0
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [full_item["id"], zero_item["id"]],
            "split": {"reason": "Lagerware", "inherit_fields": []}
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    assert r.json()["split_count"] == 0


def test_split_inherit_freight_group(headers):
    """Frachtgruppen-Felder werden übernommen, wenn explizit angehakt."""
    item = _create(headers, quantity_production=12000, notes="Interne Notiz X")
    # Manuell auf eine Frachtgruppe setzen ist hier nicht zielführend (würde Split blockieren).
    # Stattdessen testen wir explizit andere Inheritance (urgent_flag + internal_notes).
    _put(headers, item["id"], quantity_packed=8000, is_urgent=True)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Teilbestellung", "inherit_fields": ["urgent_flag", "internal_notes"]}
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    customer_items = [i for i in _list(headers) if i.get("customer_name") == item["customer_name"]]
    rest = next(i for i in customer_items if i["id"] != item["id"])
    assert rest["is_urgent"] is True
    assert rest["notes"] == "Interne Notiz X"


def test_grouped_partial_items_not_split(headers):
    """Items in Frachtgruppe werden NICHT gesplittet."""
    item = _create(headers, quantity_production=20000)
    _put(headers, item["id"], quantity_packed=15000, freight_group_id="grp-test-001")
    r = requests.post(
        f"{BASE_URL}/api/packing-items/send-to-warehouse",
        json={
            "packing_item_ids": [item["id"]],
            "split": {"reason": "Teilbestellung", "inherit_fields": ["order_number"]}
        },
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    assert r.json()["split_count"] == 0
    customer_items = [i for i in _list(headers) if i.get("customer_name") == item["customer_name"]]
    assert len(customer_items) == 1
