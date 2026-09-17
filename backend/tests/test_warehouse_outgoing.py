"""
Test Warehouse Outgoing (Warenausgang) API Endpoints
Tests for Phase 3: Goods Out / Warenausgang functionality

Features tested:
- GET /api/warehouse/outgoing/items - List fully packed items ready for pickup
- GET /api/warehouse/outgoing/items?show_picked_up=false - Default: hide picked up items
- GET /api/warehouse/outgoing/items?show_picked_up=true - Include picked up items
- PUT /api/warehouse/outgoing/update-status - Advance status: labeled → ready → picked_up
- Status flow validation: reject backward transitions
- Order completion: when all items are picked_up, order status becomes 'completed'

Status flow: labeled (Palettenschein beklebt) → ready (Bereit zur Abholung) → picked_up (Abgeholt)
"""

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestOutgoingAuth:
    """Authentication fixture for outgoing tests"""
    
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


class TestGetOutgoingItems:
    """Test GET /api/warehouse/outgoing/items endpoint"""
    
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
        print(f"Found {len(data)} outgoing items (show_picked_up=false by default)")
    
    def test_get_outgoing_items_default_hides_picked_up(self, auth_headers):
        """Test that default query (show_picked_up=false) hides picked up items"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify no picked_up items in response
        picked_up_items = [item for item in data if item.get("outgoing_status") == "picked_up"]
        assert len(picked_up_items) == 0, f"Default should hide picked_up items, found {len(picked_up_items)}"
        print(f"Confirmed: {len(data)} items, none with picked_up status")
    
    def test_get_outgoing_items_explicit_false_hides_picked_up(self, auth_headers):
        """Test that explicit show_picked_up=false hides picked up items"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=false",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # Verify no picked_up items
        picked_up_items = [item for item in data if item.get("outgoing_status") == "picked_up"]
        assert len(picked_up_items) == 0, f"show_picked_up=false should hide picked_up items"
    
    def test_get_outgoing_items_show_picked_up_true(self, auth_headers):
        """Test that show_picked_up=true includes all items"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"With show_picked_up=true: {len(data)} items")
    
    def test_outgoing_item_structure(self, auth_headers):
        """Test that outgoing items have correct structure"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        if len(data) > 0:
            item = data[0]
            # Required fields
            assert "order_id" in item, "Item should have order_id"
            assert "order_number" in item, "Item should have order_number"
            assert "item_index" in item, "Item should have item_index"
            assert "article_name" in item, "Item should have article_name"
            assert "customer_name" in item, "Item should have customer_name"
            assert "packed_quantity" in item, "Item should have packed_quantity"
            assert "outgoing_status" in item, "Item should have outgoing_status"
            assert "outgoing_status_label" in item, "Item should have outgoing_status_label"
            
            # Verify status is valid
            valid_statuses = ["labeled", "ready", "picked_up"]
            assert item["outgoing_status"] in valid_statuses, f"Invalid status: {item['outgoing_status']}"
            
            print(f"Item structure verified: {item['order_number']}, status={item['outgoing_status']}")
        else:
            print("No outgoing items found - this may be expected if no items are fully packed")
    
    def test_outgoing_items_sorted_by_status(self, auth_headers):
        """Test that items are sorted: labeled first, then ready, then picked_up"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        if len(data) > 1:
            status_order = {"labeled": 0, "ready": 1, "picked_up": 2}
            for i in range(len(data) - 1):
                current_order = status_order.get(data[i].get("outgoing_status"), 99)
                next_order = status_order.get(data[i+1].get("outgoing_status"), 99)
                assert current_order <= next_order, f"Items not sorted correctly: {data[i]['outgoing_status']} before {data[i+1]['outgoing_status']}"
            print("Confirmed items are sorted by status (labeled → ready → picked_up)")


class TestUpdateOutgoingStatus:
    """Test PUT /api/warehouse/outgoing/update-status endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    @pytest.fixture(scope="class")
    def get_test_item(self, auth_headers):
        """Get an item to test status updates"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code == 200 and len(response.json()) > 0:
            # Find an item that is not yet picked_up
            items = response.json()
            for item in items:
                if item.get("outgoing_status") in ["labeled", "ready"]:
                    return item
            # If all are picked_up, return the first one for testing backward transition rejection
            return items[0]
        return None
    
    def test_update_status_invalid_status(self, auth_headers, get_test_item):
        """Test that invalid status values are rejected"""
        if not get_test_item:
            pytest.skip("No outgoing items available")
        
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": get_test_item["order_id"],
                "item_index": get_test_item["item_index"],
                "new_status": "invalid_status"
            }
        )
        assert response.status_code == 400, f"Expected 400 for invalid status, got {response.status_code}"
        print("Confirmed: invalid status rejected with 400")
    
    def test_update_status_invalid_order_id(self, auth_headers):
        """Test that invalid order_id returns 404"""
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": "invalid-uuid-12345",
                "item_index": 0,
                "new_status": "ready"
            }
        )
        assert response.status_code == 404, f"Expected 404 for invalid order_id, got {response.status_code}"
        print("Confirmed: invalid order_id rejected with 404")
    
    def test_update_status_invalid_item_index(self, auth_headers, get_test_item):
        """Test that invalid item_index returns 400"""
        if not get_test_item:
            pytest.skip("No outgoing items available")
        
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": get_test_item["order_id"],
                "item_index": 999,  # Invalid index
                "new_status": "ready"
            }
        )
        assert response.status_code == 400, f"Expected 400 for invalid item_index, got {response.status_code}"
        print("Confirmed: invalid item_index rejected with 400")
    
    def test_advance_labeled_to_ready(self, auth_headers):
        """Test advancing status from 'labeled' to 'ready'"""
        # First get items to find one with labeled status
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
        
        # Advance to ready
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": labeled_item["order_id"],
                "item_index": labeled_item["item_index"],
                "new_status": "ready"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        assert data.get("new_status") == "ready", f"Expected new_status='ready', got {data.get('new_status')}"
        assert data.get("label") == "Bereit zur Abholung", f"Expected German label, got {data.get('label')}"
        print(f"Successfully advanced {labeled_item['order_number']} from labeled → ready")
    
    def test_advance_ready_to_picked_up(self, auth_headers):
        """Test advancing status from 'ready' to 'picked_up'"""
        # Get items to find one with ready status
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
        
        # Advance to picked_up
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": ready_item["order_id"],
                "item_index": ready_item["item_index"],
                "new_status": "picked_up"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True
        assert data.get("new_status") == "picked_up"
        assert data.get("label") == "Abgeholt"
        print(f"Successfully advanced {ready_item['order_number']} from ready → picked_up")
        # Check if order_completed is returned
        print(f"Order completed: {data.get('order_completed')}")
    
    def test_reject_backward_transition_picked_up_to_ready(self, auth_headers):
        """Test that backward transitions are rejected (picked_up → ready)"""
        # Get items to find one with picked_up status
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        items = response.json()
        picked_up_item = None
        for item in items:
            if item.get("outgoing_status") == "picked_up":
                picked_up_item = item
                break
        
        if not picked_up_item:
            pytest.skip("No item with 'picked_up' status found")
        
        # Try to go backward to ready - should fail
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": picked_up_item["order_id"],
                "item_index": picked_up_item["item_index"],
                "new_status": "ready"
            }
        )
        assert response.status_code == 400, f"Expected 400 for backward transition, got {response.status_code}"
        print("Confirmed: backward transition (picked_up → ready) rejected with 400")
    
    def test_reject_backward_transition_ready_to_labeled(self, auth_headers):
        """Test that backward transitions are rejected (ready → labeled)"""
        # Get items to find one with ready status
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
        
        # Try to go backward to labeled - should fail
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": ready_item["order_id"],
                "item_index": ready_item["item_index"],
                "new_status": "labeled"
            }
        )
        assert response.status_code == 400, f"Expected 400 for backward transition, got {response.status_code}"
        print("Confirmed: backward transition (ready → labeled) rejected with 400")
    
    def test_same_status_transition_allowed(self, auth_headers):
        """Test that setting the same status is allowed (no change)"""
        # Get any item
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        if response.status_code != 200 or len(response.json()) == 0:
            pytest.skip("No outgoing items available")
        
        item = response.json()[0]
        current_status = item.get("outgoing_status")
        
        # Set to same status - should succeed (no change)
        response = requests.put(
            f"{BASE_URL}/api/warehouse/outgoing/update-status",
            headers=auth_headers,
            json={
                "order_id": item["order_id"],
                "item_index": item["item_index"],
                "new_status": current_status
            }
        )
        assert response.status_code == 200, f"Expected 200 for same status, got {response.status_code}"
        print(f"Confirmed: setting same status ({current_status}) is allowed")


class TestOutgoingStatusLabels:
    """Test that status labels are correct in German"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_status_labels_in_german(self, auth_headers):
        """Test that status labels are in German"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        expected_labels = {
            "labeled": "Palettenschein beklebt",
            "ready": "Bereit zur Abholung",
            "picked_up": "Abgeholt"
        }
        
        for item in data:
            status = item.get("outgoing_status")
            label = item.get("outgoing_status_label")
            if status in expected_labels:
                assert label == expected_labels[status], f"Expected '{expected_labels[status]}', got '{label}' for status '{status}'"
        
        print(f"Verified German labels for {len(data)} items")


class TestOutgoingItemsFilter:
    """Test items filtering - only fully packed items should appear"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_only_fully_packed_items_appear(self, auth_headers):
        """Test that only items with packed_quantity >= delivered_quantity > 0 appear"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/outgoing/items?show_picked_up=true",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        # All items should have packed_quantity > 0
        for item in data:
            assert item.get("packed_quantity", 0) > 0, f"Item {item.get('order_number')} has no packed_quantity"
        
        print(f"All {len(data)} outgoing items have packed_quantity > 0")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
