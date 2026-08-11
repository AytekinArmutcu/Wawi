"""Tests für den Lager-Pick (Auslagern aus Lager mit Mengen-/Kunden-Auswahl)."""
import os
import uuid

import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def headers():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": "admin@test.de", "password": "admin123"}, timeout=15)
    return {"Authorization": f"Bearer {r.json()['access_token']}", "Content-Type": "application/json"}


def _create_customer(headers, **overrides):
    payload = {"first_name": "X", "last_name": f"Y_{uuid.uuid4().hex[:6]}"}
    payload.update(overrides)
    r = requests.post(f"{BASE_URL}/api/customers", json=payload, headers=headers, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()


def _cleanup_warehouse(headers):
    r = requests.get(f"{BASE_URL}/api/customers/internal-warehouse", headers=headers, timeout=15)
    if r.status_code == 200:
        wc = r.json()
        all_items = requests.get(f"{BASE_URL}/api/packing-items", headers=headers, timeout=15).json()
        for i in all_items:
            if i.get("customer_id") == wc["id"]:
                requests.delete(f"{BASE_URL}/api/packing-items/{i['id']}", headers=headers, timeout=15)
        requests.delete(f"{BASE_URL}/api/customers/{wc['id']}", headers=headers, timeout=15)


@pytest.fixture(autouse=True)
def reset_warehouse(headers):
    _cleanup_warehouse(headers)
    yield
    _cleanup_warehouse(headers)


def _create_lager_item(headers, wc, article_id, variant_id, qty):
    r = requests.post(
        f"{BASE_URL}/api/packing-items",
        json={
            "customer_id": wc["id"],
            "customer_name": wc.get("company") or wc["last_name"],
            "customer_number": wc["customer_number"],
            "article_id": article_id,
            "article_name": f"Artikel {article_id}",
            "variant_id": variant_id,
            "variant_number": variant_id or "",
            "quantity_production": qty,
            "quantity_packed": 0,
            "status": "offen",
            "width": 200, "length": 300,
        },
        headers=headers, timeout=15,
    )
    return r.json()


def test_lager_pick_fifo_consumes_oldest_first(headers):
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers, company="Echter Kunde")

    a1 = _create_lager_item(headers, wc, "art-X", "var-X", 1000)  # älter
    a2 = _create_lager_item(headers, wc, "art-X", "var-X", 1500)  # neuer

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-X", "variant_id": "var-X", "quantity": 700,
              "customer_id": target["id"], "transport_provider": "DPD"},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["consumed_qty"] == 700
    assert body["shortfall"] == 0

    # a1 sollte 300 übrig haben, a2 unverändert
    fresh_a1 = requests.get(f"{BASE_URL}/api/packing-items/{a1['id']}", headers=headers, timeout=15).json()
    fresh_a2 = requests.get(f"{BASE_URL}/api/packing-items/{a2['id']}", headers=headers, timeout=15).json()
    assert fresh_a1["quantity_production"] == 300
    assert fresh_a2["quantity_production"] == 1500

    # Neues Pick-Item beim Zielkunden mit status=in_verpackung
    new = requests.get(f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15).json()
    assert new["customer_id"] == target["id"]
    assert new["status"] == "in_verpackung"
    assert new["quantity_production"] == 700
    assert new.get("transport_provider") == "DPD"
    # Maße müssen vererbt sein
    assert new.get("width") == 200
    assert new.get("length") == 300


def test_lager_pick_consumes_across_multiple_items(headers):
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-Y", "var-Y", 500)
    _create_lager_item(headers, wc, "art-Y", "var-Y", 800)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Y", "variant_id": "var-Y", "quantity": 1000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["consumed_qty"] == 1000
    assert len(body["consumed"]) == 2  # Beide Items wurden angefasst


def test_lager_pick_partial_shortfall(headers):
    """Wenn weniger Bestand als gefordert, wird so viel wie möglich entnommen + Hinweis."""
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-Z", "var-Z", 300)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Z", "variant_id": "var-Z", "quantity": 1000,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["consumed_qty"] == 300
    assert body["shortfall"] == 700


def test_lager_pick_rejects_invalid_input(headers):
    _create_customer(headers, company="Lager", is_internal_warehouse=True)
    # quantity = 0
    r = requests.post(f"{BASE_URL}/api/packing-items/lager-pick",
                      json={"article_id": "x", "quantity": 0, "customer_id": "y"},
                      headers=headers, timeout=15)
    assert r.status_code == 400


def test_lager_pick_rejects_warehouse_as_target(headers):
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    _create_lager_item(headers, wc, "art-A", "var-A", 100)
    r = requests.post(f"{BASE_URL}/api/packing-items/lager-pick",
                      json={"article_id": "art-A", "variant_id": "var-A",
                            "quantity": 50, "customer_id": wc["id"]},
                      headers=headers, timeout=15)
    assert r.status_code == 400


def test_lager_pick_marks_fully_consumed_as_versendet(headers):
    """Lager-Item, das auf 0 reduziert wird, bekommt Status 'versendet' (raus aus dem Bestand)."""
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-Q", "var-Q", 500)

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-Q", "variant_id": "var-Q", "quantity": 500,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200
    fresh = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh["status"] == "versendet"
    assert fresh["quantity_production"] == 0
    assert fresh["quantity_packed"] == 0


def test_lager_pick_reduces_packed_quantity_too(headers):
    """`quantity_packed` muss beim Entnehmen mitsinken, sonst kann es die
    Gesamtmenge übersteigen (Anzeige "900/800" in der Packliste)."""
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-P", "var-P", 1000)
    requests.put(
        f"{BASE_URL}/api/packing-items/{src['id']}",
        json={"quantity_packed": 1000},
        headers=headers, timeout=15,
    )

    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-P", "variant_id": "var-P", "quantity": 200,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200

    fresh = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh["quantity_production"] == 800
    assert fresh["quantity_packed"] == 800
    assert fresh["quantity_packed"] <= fresh["quantity_production"]


def test_lager_pick_scheduled_reserves_now_and_stays_open(headers):
    """Geplanter Pick: Bestand wird sofort entnommen (reserviert), die neue
    Position bleibt aber `offen` und traegt `scheduled_send_at` – der Worker
    schaltet sie zum Termin auf `in_verpackung`."""
    from datetime import datetime, timedelta, timezone as _tz

    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    src = _create_lager_item(headers, wc, "art-S", "var-S", 5000)

    when = (datetime.now(_tz.utc) + timedelta(days=14)).replace(microsecond=0)
    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-S", "variant_id": "var-S", "quantity": 2000,
              "customer_id": target["id"], "scheduled_at": when.isoformat()},
        headers=headers, timeout=15,
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["scheduled_at"] is not None

    # Bestand ist sofort weg (Reservierung)
    fresh_src = requests.get(f"{BASE_URL}/api/packing-items/{src['id']}", headers=headers, timeout=15).json()
    assert fresh_src["quantity_production"] == 3000

    # Neue Position wartet auf den Termin
    new_item = requests.get(
        f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15
    ).json()
    assert new_item["status"] == "offen"
    assert new_item["scheduled_send_at"]
    assert new_item["customer_id"] == target["id"]
    assert new_item["quantity_production"] == 2000


def test_lager_pick_without_schedule_goes_straight_to_packaging(headers):
    """Regression: ohne `scheduled_at` bleibt das bisherige Verhalten."""
    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-T", "var-T", 1000)

    body = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-T", "variant_id": "var-T", "quantity": 400,
              "customer_id": target["id"]},
        headers=headers, timeout=15,
    ).json()

    new_item = requests.get(
        f"{BASE_URL}/api/packing-items/{body['new_item_id']}", headers=headers, timeout=15
    ).json()
    assert new_item["status"] == "in_verpackung"
    assert not new_item.get("scheduled_send_at")
    assert body["scheduled_at"] is None


def test_lager_pick_rejects_past_schedule(headers):
    from datetime import datetime, timedelta, timezone as _tz

    wc = _create_customer(headers, company="Lager AG", is_internal_warehouse=True)
    target = _create_customer(headers)
    _create_lager_item(headers, wc, "art-U", "var-U", 1000)

    past = (datetime.now(_tz.utc) - timedelta(days=1)).isoformat()
    r = requests.post(
        f"{BASE_URL}/api/packing-items/lager-pick",
        json={"article_id": "art-U", "variant_id": "var-U", "quantity": 100,
              "customer_id": target["id"], "scheduled_at": past},
        headers=headers, timeout=15,
    )
    assert r.status_code == 400
    assert "Zukunft" in r.json()["detail"]
