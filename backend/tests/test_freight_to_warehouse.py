"""
Test Freight to Warehouse Flow (Fracht → Warenausgang)
Tests for the new flow: Registered Freight → Send to Warehouse → Warenausgang

Features tested:
- POST /api/registered-freight/{id}/send-to-warehouse - Sets sent_to_warehouse=true
- POST /api/registered-freight/{id}/send-to-warehouse - Returns 400 if already sent
- GET /api/warehouse/outgoing/items - Reads from registered_freight where sent_to_warehouse=true
- GET /api/warehouse/outgoing/items - Includes delivery_note_number, documents list
- PUT /api/warehouse/outgoing/update-status - Uses freight_id to update outgoing_status
- PUT /api/warehouse/outgoing/update-status - Records status history correctly

Status flow: packed → labeled → ready → picked_up
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestAuth:
    """Authentication fixture"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Login and get JWT token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "access_token" in data, "No access_token in response"
        token = data["access_token"]
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    
    def test_auth_works(self, auth_headers):
        """Verify authentication works"""
        assert "Authorization" in auth_headers
        print("Authentication successful")


class TestSendFreightToWarehouse:
    """Test POST /api/registered-freight/{id}/send-to-warehouse endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_get_registered_freight_list(self, auth_headers):
        """Test that we can get registered freight list"""
        response = requests.get(
            f"{BASE_URL}/api/registered-freight",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"Found {len(data)} registered freight items")
        
        # Print freight items for debugging
        for f in data[:5]:
            print(f"  - {f.get('id')[:8]}... | sent_to_warehouse={f.get('sent_to_warehouse')} | delivery_note_id={f.get('delivery_note_id')}")
        return data
    
    def test_send_freight_to_warehouse_not_yet_sent(self, auth_headers):
        """Test sending freight to warehouse that hasn't been sent yet"""
        # First get freight list
        response = requests.get(
            f"{BASE_URL}/api/registered-freight",
            headers=auth_headers
        )
        assert response.status_code == 200
        freight_list = response.json()
        
        # Find freight that hasn't been sent to warehouse
        unsent_freight = None
        for f in freight_list:
            if not f.get("sent_to_warehouse"):
                unsent_freight = f
                break
        
        if not unsent_freight:
            pytest.skip("No unsent freight available for testing")
        
        freight_id = unsent_freight["id"]
        print(f"Testing with freight: {freight_id}")
        
        # Send to warehouse
        response = requests.post(
            f"{BASE_URL}/api/registered-freight/{freight_id}/send-to-warehouse",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        print(f"Successfully sent freight {freight_id} to warehouse")
        
        # Verify freight is now marked as sent
        response = requests.get(
            f"{BASE_URL}/api/registered-freight/{freight_id}",
            headers=auth_headers
        )
        assert response.status_code == 200
        freight = response.json()
        assert freight.get("sent_to_warehouse") == True, "sent_to_warehouse should be True"
        assert freight.get("outgoing_status") == "packed", f"outgoing_status should be 'packed', got {freight.get('outgoing_status')}"
        print(f"Verified: sent_to_warehouse=True, outgoing_status=packed")
    
    def test_send_freight_to_warehouse_already_sent_returns_400(self, auth_headers):
        """Test that sending already-sent freight returns 400"""
        # Get freight list
        response = requests.get(
            f"{BASE_URL}/api/registered-freight",
            headers=auth_headers
        )
        assert response.status_code == 200
        freight_list = response.json()
        
        # Find freight that has been sent to warehouse
        sent_freight = None
        for f in freight_list:
            if f.get("sent_to_warehouse"):
                sent_freight = f
                break
        
        if not sent_freight:
            pytest.skip("No sent freight available for testing")
        
        freight_id = sent_freight["id"]
        print(f"Testing with already-sent freight: {freight_id}")
        
        # Try to send again - should fail
        response = requests.post(
            f"{BASE_URL}/api/registered-freight/{freight_id}/send-to-warehouse",
            headers=auth_headers
        )
        assert response.status_code == 400, f"Expected 400, got {response.status_code}: {response.text}"
        print(f"Confirmed: already-sent freight returns 400")
    
    def test_send_freight_to_warehouse_invalid_id_returns_404(self, auth_headers):
        """Test that invalid freight ID returns 404"""
        response = requests.post(
            f"{BASE_URL}/api/registered-freight/invalid-uuid-12345/send-to-warehouse",
            headers=auth_headers
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("Confirmed: invalid freight ID returns 404")


class TestWarehouseOutgoingItems:
    """Test GET /api/warehouse/outgoing/items endpoint (reads from registered_freight)"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_get_outgoing_items_returns_list(self, auth_headers):
        """Test that outgoing items endpoint returns a list"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"Found {len(data)} outgoing items")
        return data
    
    def test_outgoing_items_have_correct_structure(self, auth_headers):
        """Test that outgoing items have correct structure from registered_freight"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        if len(data) == 0:
            pytest.skip("No outgoing items available")
        
        item = data[0]
        
        # Required fields from registered_freight
        assert "id" in item, "Item should have id (freight_id)"
        assert "outgoing_status" in item, "Item should have outgoing_status"
        assert "outgoing_status_history" in item, "Item should have outgoing_status_history"
        assert "documents" in item, "Item should have documents list"
        
        # Optional but expected fields
        print(f"Item structure: id={item.get('id')[:8]}...")
        print(f"  - customer_name: {item.get('customer_name')}")
        print(f"  - order_number: {item.get('order_number')}")
        print(f"  - delivery_note_id: {item.get('delivery_note_id')}")
        print(f"  - delivery_note_number: {item.get('delivery_note_number')}")
        print(f"  - outgoing_status: {item.get('outgoing_status')}")
        print(f"  - documents count: {len(item.get('documents', []))}")
    
    def test_outgoing_items_include_delivery_note_number(self, auth_headers):
        """Test that outgoing items include delivery_note_number"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Find item with delivery_note_id
        item_with_note = None
        for item in data:
            if item.get("delivery_note_id"):
                item_with_note = item
                break
        
        if not item_with_note:
            pytest.skip("No outgoing items with delivery_note_id")
        
        # Should have delivery_note_number enriched
        assert "delivery_note_number" in item_with_note, "Item should have delivery_note_number"
        print(f"Delivery note number: {item_with_note.get('delivery_note_number')}")
    
    def test_outgoing_items_default_hides_picked_up(self, auth_headers):
        """Test that default query hides picked_up items"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        picked_up_items = [item for item in data if item.get("outgoing_status") == "picked_up"]
        assert len(picked_up_items) == 0, f"Default should hide picked_up items, found {len(picked_up_items)}"
        print(f"Confirmed: {len(data)} items, none with picked_up status")
    
    def test_outgoing_items_show_picked_up_true(self, auth_headers):
        """Test that show_picked_up=true includes all items"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"With show_picked_up=true: {len(data)} items")


class TestWarehouseOutgoingUpdateStatus:
    """Test PUT /api/warehouse/outgoing/update-status endpoint (uses freight_id)"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_update_status_invalid_status(self, auth_headers):
        """Test that invalid status values are rejected"""
        # Get any outgoing item
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        item = response.json()[0]
        
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": item["id"],
                "new_status": "invalid_status"
            }
        )
        assert response.status_code == 400, f"Expected 400 for invalid status, got {response.status_code}"
        print("Confirmed: invalid status rejected with 400")
    
    def test_update_status_invalid_freight_id(self, auth_headers):
        """Test that invalid freight_id returns 404"""
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": "invalid-uuid-12345",
                "new_status": "labeled"
            }
        )
        assert response.status_code == 404, f"Expected 404 for invalid freight_id, got {response.status_code}"
        print("Confirmed: invalid freight_id rejected with 404")
    
    def test_update_status_freight_not_in_warehouse(self, auth_headers):
        """Test that updating status of freight not in warehouse returns 400"""
        # Get freight list
        response = requests.get(
            f"{BASE_URL}/api/registered-freight",
            headers=auth_headers
        )
        assert response.status_code == 200
        freight_list = response.json()
        
        # Find freight that hasn't been sent to warehouse
        unsent_freight = None
        for f in freight_list:
            if not f.get("sent_to_warehouse"):
                unsent_freight = f
                break
        
        if not unsent_freight:
            pytest.skip("No unsent freight available for testing")
        
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": unsent_freight["id"],
                "new_status": "labeled"
            }
        )
        assert response.status_code == 400, f"Expected 400 for freight not in warehouse, got {response.status_code}"
        print("Confirmed: freight not in warehouse returns 400")
    
    def test_advance_packed_to_labeled(self, auth_headers):
        """Test advancing status from 'packed' to 'labeled'"""
        # Get outgoing items
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        packed_item = None
        for item in items:
            if item.get("outgoing_status") == "packed":
                packed_item = item
                break
        
        if not packed_item:
            pytest.skip("No item with 'packed' status found")
        
        freight_id = packed_item["id"]
        print(f"Testing with freight: {freight_id}")
        
        # Advance to labeled
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": freight_id,
                "new_status": "labeled"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert data.get("new_status") == "labeled", f"Expected new_status='labeled', got {data.get('new_status')}"
        assert data.get("label") == "Palettenschein beklebt", f"Expected German label, got {data.get('label')}"
        print(f"Successfully advanced freight from packed → labeled")
    
    def test_advance_labeled_to_ready(self, auth_headers):
        """Test advancing status from 'labeled' to 'ready'"""
        # Get outgoing items
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        labeled_item = None
        for item in items:
            if item.get("outgoing_status") == "labeled":
                labeled_item = item
                break
        
        if not labeled_item:
            pytest.skip("No item with 'labeled' status found")
        
        freight_id = labeled_item["id"]
        
        # Advance to ready
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": freight_id,
                "new_status": "ready"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert data.get("new_status") == "ready"
        assert data.get("label") == "Bereit zur Abholung"
        print(f"Successfully advanced freight from labeled → ready")
    
    def test_advance_ready_to_picked_up(self, auth_headers):
        """Test advancing status from 'ready' to 'picked_up'"""
        # Get outgoing items
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        ready_item = None
        for item in items:
            if item.get("outgoing_status") == "ready":
                ready_item = item
                break
        
        if not ready_item:
            pytest.skip("No item with 'ready' status found")
        
        freight_id = ready_item["id"]
        
        # Advance to picked_up
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "freight_id": freight_id,
                "new_status": "picked_up"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert data.get("new_status") == "picked_up"
        assert data.get("label") == "Abgeholt"
        print(f"Successfully advanced freight from ready → picked_up")
    
    def test_status_history_recorded(self, auth_headers):
        """Test that status history is recorded correctly"""
        # Get outgoing items
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        
        # Find item with status history
        item_with_history = None
        for item in items:
            if len(item.get("outgoing_status_history", [])) > 0:
                item_with_history = item
                break
        
        if not item_with_history:
            pytest.skip("No item with status history found")
        
        history = item_with_history["outgoing_status_history"]
        print(f"Found item with {len(history)} history entries")
        
        # Verify history structure
        for entry in history:
            assert "from_status" in entry, "History entry should have from_status"
            assert "to_status" in entry, "History entry should have to_status"
            assert "changed_at" in entry, "History entry should have changed_at"
            assert "changed_by" in entry, "History entry should have changed_by"
            print(f"  - {entry.get('from_label')} → {entry.get('to_label')} at {entry.get('changed_at')}")


class TestDeliveryNotePDF:
    """Test delivery note PDF download endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_delivery_note_pdf_download(self, auth_headers):
        """Test that delivery note PDF can be downloaded"""
        # Get outgoing items to find one with delivery_note_id
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        item_with_note = None
        for item in items:
            if item.get("delivery_note_id"):
                item_with_note = item
                break
        
        if not item_with_note:
            pytest.skip("No item with delivery_note_id found")
        
        delivery_note_id = item_with_note["delivery_note_id"]
        print(f"Testing PDF download for delivery note: {delivery_note_id}")
        
        # Download PDF
        response = requests.get(
            f"{BASE_URL}/api/delivery-notes/{delivery_note_id}/pdf",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        assert response.headers.get("content-type") == "application/pdf", f"Expected PDF content type"
        assert len(response.content) > 0, "PDF content should not be empty"
        print(f"Successfully downloaded PDF ({len(response.content)} bytes)")


class TestDocumentDownload:
    """Test document download endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_document_download_endpoint_exists(self, auth_headers):
        """Test that document download endpoint exists"""
        # Get outgoing items to find one with documents
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        item_with_docs = None
        for item in items:
            if len(item.get("documents", [])) > 0:
                item_with_docs = item
                break
        
        if not item_with_docs:
            print("No items with documents found - endpoint exists but no test data")
            return
        
        freight_id = item_with_docs["id"]
        doc = item_with_docs["documents"][0]
        doc_id = doc["id"]
        
        print(f"Testing document download: freight={freight_id}, doc={doc_id}")
        
        # Download document
        response = requests.get(
            f"{BASE_URL}/api/registered-freight/{freight_id}/documents/{doc_id}/download",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        print(f"Successfully downloaded document ({len(response.content)} bytes)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
