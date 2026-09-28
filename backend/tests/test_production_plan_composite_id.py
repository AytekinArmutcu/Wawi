"""Regression tests for the composite entry_id fix in production plan.

Ensures:
1. GET /production-plan returns 3-segment entry.id for BEST-2026-00001 in current week.
2. GET /production-plan/{entry_id}/order-items with 3-segment ID returns items.
3. GET /production-plan/{entry_id}/order-items with LEGACY 2-segment ID (`{po_id}::rest`) also returns items (backward compat).
4. Split-order (multiple suppliers, e.g. BEST-2026-00007) still filters items per supplier.
"""
import os
import pytest
import requests
from datetime import date

from _testdaten import TIMEOUT, Testdaten, sitzung

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")

# Die Bestellung der ersten Tests. Bis 2026-09-28 war das BEST-2026-00001 der
# Emergent-Sandbox; jetzt legt die Fixture eine eigene an (Flachbeutel, 10.000
# Stueck, bestellt, ohne Liefer-KW - daher Restzeile in der aktuellen Woche).
ZIEL_NUMMER = None


@pytest.fixture(scope="module", autouse=True)
def _eigene_bestellung():
    global ZIEL_NUMMER
    d = Testdaten(sitzung(), "TEST_Plan_EntryId")
    lieferant = d.lieferant()
    angebot = d.angebot(positionen=[d.position(
        d.artikel(name="TEST_Flachbeutel"), quantity=10000, purchase_price_per_1000=30.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])])
    d.freigeben(angebot["id"])
    best = d.bestellen(angebot["id"])
    r = d.s.put(f"{BASE_URL}/api/purchase-orders/{best['id']}", json={"status": "ordered"},
                timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ZIEL_NUMMER = best["order_number"]
    yield
    d.aufraeumen()


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    return r.json()["access_token"] if "access_token" in r.json() else r.json().get("token")


@pytest.fixture(scope="module")
def client(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def current_kw():
    y, w, _ = date.today().isocalendar()
    return w, y


def test_production_plan_entry_id_is_three_segments(client, current_kw):
    """BEST-2026-00001 should appear in current KW with 3-segment id `{po_id}::{sid_or_none}::rest`."""
    w, y = current_kw
    r = client.get(f"{BASE_URL}/api/production-plan?week={w}&year={y}")
    assert r.status_code == 200, r.text
    entries = r.json()
    target = [e for e in entries if e.get("order_number") == ZIEL_NUMMER]
    assert target, f"{ZIEL_NUMMER} nicht in KW {w}/{y}. Got orders: {[e.get('order_number') for e in entries]}"
    entry = target[0]
    entry_id = entry["id"]
    parts = entry_id.split("::")
    assert len(parts) == 3, f"Expected 3-segment id, got {entry_id!r}"
    assert parts[2] == "rest", f"Expected suffix 'rest', got {parts[2]!r}"
    # Middle segment must be either supplier UUID or literal 'none'
    assert parts[1], "Middle segment must not be empty"
    # Store for next tests
    pytest.best1_entry_id = entry_id
    pytest.best1_po_id = parts[0]


def test_order_items_with_three_segment_id_returns_items(client, current_kw):
    """3-segment entry_id yields items with _real_index for BEST-2026-00001."""
    if not hasattr(pytest, "best1_entry_id"):
        pytest.skip("Prereq test didn't run")
    eid = pytest.best1_entry_id
    r = client.get(f"{BASE_URL}/api/production-plan/{eid}/order-items")
    assert r.status_code == 200, r.text
    data = r.json()
    assert "items" in data and "customer" in data
    items = data["items"]
    assert len(items) > 0, f"Empty items for 3-segment id {eid}"
    # Position should be "Flachbeutel" with qty 10000
    first = items[0]
    assert "_real_index" in first
    # Softly check content
    names = [it.get("article_name") or it.get("name") or it.get("description") or "" for it in items]
    assert any("Flachbeutel" in n for n in names), f"Expected Flachbeutel in items, got {names}"
    total_qty = sum(int(it.get("quantity") or 0) for it in items)
    assert total_qty >= 10000, f"Expected qty >= 10000, got {total_qty}"


def test_order_items_with_legacy_two_segment_id_returns_items(client):
    """Old cached IDs `{po_id}::rest` must still return items (no supplier filter)."""
    if not hasattr(pytest, "best1_po_id"):
        pytest.skip("Prereq test didn't run")
    legacy_id = f"{pytest.best1_po_id}::rest"
    r = client.get(f"{BASE_URL}/api/production-plan/{legacy_id}/order-items")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) > 0, f"Legacy 2-segment id must still return items, got empty for {legacy_id}"


def test_order_items_with_legacy_kw_suffix_two_segment_id(client, current_kw):
    """Old KW-suffix IDs `{po_id}::{kw}-{year}` must also be robust."""
    if not hasattr(pytest, "best1_po_id"):
        pytest.skip("Prereq test didn't run")
    w, y = current_kw
    legacy_id = f"{pytest.best1_po_id}::{w}-{y}"
    r = client.get(f"{BASE_URL}/api/production-plan/{legacy_id}/order-items")
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    assert len(items) > 0


def test_split_supplier_order_still_filters_per_supplier(client):
    """BEST-2026-00007 (if it exists as multi-supplier split) — each split row returns only its supplier's items."""
    # Get across all weeks
    r = client.get(f"{BASE_URL}/api/production-plan")
    assert r.status_code == 200
    entries = r.json()
    b7 = [e for e in entries if e.get("order_number") == "BEST-2026-00007"]
    if not b7:
        pytest.skip("BEST-2026-00007 not present in DB")
    # Distinct supplier_ids among entries
    sids = {e.get("supplier_id") for e in b7}
    if len(sids) < 2:
        pytest.skip("BEST-2026-00007 not split by supplier in this DB state")
    for e in b7:
        eid = e["id"]
        # Must be 3-segment
        assert len(eid.split("::")) == 3, f"Split row must be 3-segment, got {eid}"
        rr = client.get(f"{BASE_URL}/api/production-plan/{eid}/order-items")
        assert rr.status_code == 200
        items = rr.json()["items"]
        assert len(items) > 0
        # All items must belong to this supplier (or header fallback matches)
        for it in items:
            item_sid = it.get("supplier_id")
            # If item has explicit supplier_id, it must match this entry's supplier_id
            if item_sid:
                assert item_sid == e["supplier_id"], f"Item supplier mismatch in split {eid}: {item_sid} vs {e['supplier_id']}"


def test_kw_split_produces_row_per_kw(client):
    """If any order has deliveries in multiple ISO weeks, one row per (kw, year) should exist."""
    r = client.get(f"{BASE_URL}/api/production-plan")
    assert r.status_code == 200
    entries = r.json()
    # Group by po_id + supplier
    from collections import defaultdict
    buckets = defaultdict(list)
    for e in entries:
        parts = e["id"].split("::")
        if len(parts) >= 2:
            buckets[(parts[0], parts[1])].append(e)
    multi = [(k, v) for k, v in buckets.items() if len(v) > 1]
    if not multi:
        pytest.skip("No multi-KW split orders in DB")
    # For at least one multi, check items load per row
    (po, sid), rows = multi[0]
    for row in rows:
        rr = client.get(f"{BASE_URL}/api/production-plan/{row['id']}/order-items")
        assert rr.status_code == 200, f"Row {row['id']} failed: {rr.text}"
