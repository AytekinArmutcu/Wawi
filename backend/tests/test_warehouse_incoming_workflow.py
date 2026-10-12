"""
Test: Warehouse Incoming Workflow (Wareneingang)
Tests the new workflow where items only appear in Wareneingang after
a delivered quantity is entered in Produktionsplan.

Workflow:
1. PO set to 'ordered' -> items appear in Produktionsplan
2. User enters 'Geliefert' (delivered_quantity) per position in Produktionsplan
3. Item gets ready_for_incoming=true flag
4. Item now appears in Wareneingang
5. Soll-Menge in Wareneingang = delivered_quantity from Produktionsplan
6. Ist-Menge in Wareneingang = received_quantity (starts empty)

Jeder Test bringt seine bestellte Bestellung selbst mit (`Testdaten.bestellt`,
CLAUDE.md §8). Bis 2026-10-12 trugen die Tests Liefer-, Ist-Mengen und "an die
Logistik" in den erstbesten Eintrag des Produktionsplans ein - eine fremde
Bestellung -, und ohne liegengebliebene Bestellung eines anderen Tests
sprangen sie aus. Mehrere Pruefungen standen hinter einem `if` und fielen
still weg, wenn die Position nicht im Wareneingang stand.
"""
import pytest
import os

from _testdaten import Testdaten, sitzung

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
TIMEOUT = 30
#: Eine KW, in der sonst nichts liegt - fuer den KW-Filter
KW, JAHR = 51, 2031


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Wareneingang")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def api_client(daten):
    """Authenticated requests session"""
    return daten.s


@pytest.fixture(scope="module")
def stamm(daten):
    """Kunde, Lieferant und Produkt fuer alle Bestellungen der Datei."""
    return {"kunde": daten.kunde(), "lieferant": daten.lieferant(), "produkt": daten.artikel()}


@pytest.fixture
def bestellung(daten, stamm):
    """Eine frische bestellte Bestellung mit zwei Positionen je Test - jeder
    Test veraendert Mengen und Status, keiner soll den naechsten beeinflussen."""
    lieferant = stamm["lieferant"]
    lief = {"supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
            "purchase_price_per_1000": 80.0}
    positionen = [
        daten.position(stamm["produkt"], position_number=1, quantity=8000, **lief),
        daten.position(stamm["produkt"], position_number=2, quantity=3000, width=150, **lief),
    ]
    bestellung = daten.bestellt(kunde=stamm["kunde"], positionen=positionen)["bestellung"]
    assert bestellung["status"] == "ordered"
    return bestellung


def _liefern(api_client, order_id, menge, index=0):
    r = api_client.put(
        f"{BASE_URL}/api/production-plan/{order_id}/items/{index}/delivered-quantity",
        json={"delivered_quantity": menge}, timeout=TIMEOUT)
    assert r.status_code == 200, f"Failed to set delivered quantity: {r.text}"
    return r.json()


def _eingang(api_client, order_id, **params):
    """Die Zeilen des Wareneingangs zu dieser Bestellung."""
    r = api_client.get(f"{BASE_URL}/api/warehouse/incoming/items",
                       params={"show_all": "true", **params}, timeout=TIMEOUT)
    assert r.status_code == 200, f"Failed to get incoming items: {r.text}"
    return [z for z in r.json() if z["order_id"] == order_id]


def _empfangen(api_client, order_id, menge, index=0):
    r = api_client.put(f"{BASE_URL}/api/warehouse/incoming/receive", timeout=TIMEOUT, json={
        "items": [{"order_id": order_id, "item_index": index, "delivered_quantity": menge}]})
    assert r.status_code == 200, f"Failed to receive items: {r.text}"
    return r.json()


class TestDeliveredQuantityEndpoint:
    """Test PUT /api/production-plan/{entry_id}/items/{item_index}/delivered-quantity"""

    def test_set_delivered_quantity_marks_ready_for_incoming(self, api_client, daten, bestellung):
        """When delivered_quantity is set > 0, item should be marked ready_for_incoming=true"""
        data = _liefern(api_client, bestellung["id"], 5000)
        assert data.get("ready_for_incoming") is True, "Item should be marked ready_for_incoming"
        assert "message" in data, "Response should contain message"

        items = daten.lesen(f"/api/production-plan/{bestellung['id']}/items")
        assert items[0]["delivered_quantity"] == 5000
        assert items[0]["ready_for_incoming"] is True
        assert not items[1].get("ready_for_incoming"), "die zweite Position wurde mitgemeldet"

    def test_set_zero_delivered_quantity_clears_ready_flag(self, api_client, daten, bestellung):
        """When delivered_quantity is set to 0 or null, ready_for_incoming should be false"""
        _liefern(api_client, bestellung["id"], 5000)
        data = _liefern(api_client, bestellung["id"], 0)
        assert data.get("ready_for_incoming") is False, "Item should NOT be ready_for_incoming when qty=0"

        items = daten.lesen(f"/api/production-plan/{bestellung['id']}/items")
        assert items[0]["ready_for_incoming"] is False
        assert not items[0].get("delivered_quantity")
        assert _eingang(api_client, bestellung["id"]) == [], "die Position steht noch im Wareneingang"

    def test_auto_update_po_status_to_delivered(self, api_client, daten, bestellung):
        """When delivered_quantity is set and PO status is 'ordered', it should auto-update to 'delivered'"""
        _liefern(api_client, bestellung["id"], 1000)
        po = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")
        assert po.get("status") == "delivered", f"PO status should be 'delivered', got: {po.get('status')}"


class TestWarehouseIncomingItems:
    """Test GET /api/warehouse/incoming/items - only shows items with ready_for_incoming=true"""

    def test_incoming_items_only_shows_ready_items(self, api_client, bestellung):
        """Wareneingang should only show items that have ready_for_incoming=true"""
        assert _eingang(api_client, bestellung["id"]) == [], "ohne Liefermenge schon im Wareneingang"

        _liefern(api_client, bestellung["id"], 8000, index=0)
        zeilen = _eingang(api_client, bestellung["id"])
        assert [z["item_index"] for z in zeilen] == [0], "nur die gemeldete Position gehoert hinein"
        item = zeilen[0]
        assert "order_id" in item, "Item should have order_id"
        assert "expected_quantity" in item, "Item should have expected_quantity (Soll-Menge)"
        assert "delivered_quantity" in item, "Item should have delivered_quantity (Ist-Menge)"
        assert item["order_number"] == bestellung["order_number"]

    def test_soll_menge_is_delivered_quantity_from_produktionsplan(self, api_client, bestellung):
        """Soll-Menge in Wareneingang should be the delivered_quantity from Produktionsplan"""
        delivered_qty = 7500  # bewusst nicht die Bestellmenge (8000)
        _liefern(api_client, bestellung["id"], delivered_qty)

        item = _eingang(api_client, bestellung["id"])[0]
        assert item["expected_quantity"] == delivered_qty, \
            f"Soll-Menge should be {delivered_qty}, got {item['expected_quantity']}"
        assert item["original_order_quantity"] == 8000


class TestWarehouseReceiveItems:
    """Test PUT /api/warehouse/incoming/receive - saves received_quantity (Ist-Menge)"""

    def test_receive_items_saves_received_quantity(self, api_client, daten, bestellung):
        """Receiving items should save received_quantity (not delivered_quantity)"""
        _liefern(api_client, bestellung["id"], 7500)
        received_qty = 7200  # Ist-Menge

        data = _empfangen(api_client, bestellung["id"], received_qty)
        assert "results" in data, "Response should contain results"
        result = data["results"][0]
        assert result.get("delivered_quantity") == received_qty, \
            f"Received quantity should be {received_qty}"
        assert result.get("tolerance"), "keine Toleranzpruefung in der Antwort"

        # Gespeichert als Ist-Menge, die Soll-Menge aus dem Produktionsplan bleibt
        position = daten.lesen(f"/api/purchase-orders/{bestellung['id']}")["items"][0]
        assert position["received_quantity"] == received_qty
        assert position["delivered_quantity"] == 7500
        item = _eingang(api_client, bestellung["id"])[0]
        assert item["delivered_quantity"] == received_qty
        assert item["expected_quantity"] == 7500

    def test_ist_menge_starts_empty_for_new_items(self, api_client, bestellung):
        """New items in Wareneingang should have empty Ist-Menge (received_quantity)"""
        _liefern(api_client, bestellung["id"], 8000)
        item = _eingang(api_client, bestellung["id"])[0]
        # delivered_quantity in the response is the Ist-Menge (received_quantity)
        assert item["delivered_quantity"] == 0
        assert item["tolerance"] is None, "Toleranz ohne Ist-Menge"
        assert item["sent_to_logistics"] is False


class TestSendToLogistics:
    """Test POST /api/warehouse/incoming/send-to-logistics"""

    def test_send_to_logistics_marks_item(self, api_client, daten, bestellung):
        """Sending to logistics should mark item as sent_to_logistics=true"""
        _liefern(api_client, bestellung["id"], 8000)
        _empfangen(api_client, bestellung["id"], 8000)

        response = api_client.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics",
                                   timeout=TIMEOUT, json={
                                       "items": [{"order_id": bestellung["id"], "item_index": 0}]})
        assert response.status_code == 200, f"Failed to send to logistics: {response.text}"
        data = response.json()
        assert "results" in data
        result = data["results"][0]
        assert result.get("sent") is True, "Item should be marked as sent"

        assert _eingang(api_client, bestellung["id"])[0]["sent_to_logistics"] is True
        verpackung = [p for p in daten.lesen("/api/packing-items?limit=500")
                      if p.get("purchase_order_id") == bestellung["id"]]
        assert len(verpackung) == 1, verpackung
        assert verpackung[0]["quantity_production"] == 8000


class TestWarehouseIncomingFilters:
    """Test filtering in Wareneingang"""

    def test_filter_by_supplier(self, api_client, daten, stamm, bestellung):
        """Should be able to filter incoming items by supplier"""
        lieferant = stamm["lieferant"]
        _liefern(api_client, bestellung["id"], 8000)

        suppliers = daten.lesen("/api/warehouse/incoming/suppliers")
        assert {"id": lieferant["id"], "name": lieferant["name"]} in suppliers

        r = api_client.get(f"{BASE_URL}/api/warehouse/incoming/items", timeout=TIMEOUT,
                           params={"supplier_id": lieferant["id"], "show_all": "true"})
        assert r.status_code == 200
        items = r.json()
        assert any(i["order_id"] == bestellung["id"] for i in items)
        assert all(i["supplier_id"] == lieferant["id"] for i in items), "fremder Lieferant im Filter"

    def test_filter_by_week(self, api_client, daten, bestellung):
        """Should be able to filter incoming items by week"""
        r = api_client.put(f"{BASE_URL}/api/production-plan/{bestellung['id']}", timeout=TIMEOUT,
                           json={"delivery_week": KW, "delivery_year": JAHR})
        assert r.status_code == 200, r.text
        _liefern(api_client, bestellung["id"], 8000)

        weeks = daten.lesen("/api/warehouse/incoming/weeks")
        assert any(w.get("week") == KW and w.get("year") == JAHR for w in weeks), weeks

        r = api_client.get(f"{BASE_URL}/api/warehouse/incoming/items", timeout=TIMEOUT,
                           params={"week": KW, "year": JAHR})
        assert r.status_code == 200
        items = r.json()
        assert any(i["order_id"] == bestellung["id"] for i in items)
        assert all((i["delivery_week"], i["delivery_year"]) == (KW, JAHR) for i in items)


class TestEndToEndWorkflow:
    """Test the complete workflow from Produktionsplan to Wareneingang"""

    def test_complete_workflow(self, api_client, daten, bestellung):
        """
        Complete workflow test:
        1. Get a PO in production plan
        2. Set delivered_quantity in Produktionsplan
        3. Verify item appears in Wareneingang with correct Soll-Menge
        4. Enter Ist-Menge in Wareneingang
        5. Send to logistics
        """
        entry_id = bestellung["id"]
        delivered_qty = 8000

        # Step 1: die Bestellung steht im Produktionsplan
        plan = daten.lesen("/api/production-plan")
        assert any(e["id"] == entry_id or e["id"].startswith(f"{entry_id}::") for e in plan)

        # Step 2: Set delivered_quantity in Produktionsplan
        assert _liefern(api_client, entry_id, delivered_qty).get("ready_for_incoming") is True

        # Step 3: Verify item appears in Wareneingang
        zeilen = _eingang(api_client, entry_id)
        assert len(zeilen) == 1
        assert zeilen[0]["expected_quantity"] == delivered_qty, f"Soll-Menge should be {delivered_qty}"

        # Step 4: Ist-Menge im Wareneingang
        _empfangen(api_client, entry_id, 7900)
        assert _eingang(api_client, entry_id)[0]["delivered_quantity"] == 7900

        # Step 5: an die Logistik - die Verpackungsposition traegt die Ist-Menge
        r = api_client.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", timeout=TIMEOUT,
                            json={"items": [{"order_id": entry_id, "item_index": 0}]})
        assert r.status_code == 200 and r.json()["results"][0].get("sent") is True, r.text
        verpackung = [p for p in daten.lesen("/api/packing-items?limit=500")
                      if p.get("purchase_order_id") == entry_id]
        assert [p["quantity_production"] for p in verpackung] == [7900]


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
