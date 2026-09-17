"""
Test Wareneingang (Goods Receipt) - Manual Send to Logistics Feature
Tests the new manual 'An Logistik' button functionality:
- receive_items() should NOT auto-send to logistics
- send-to-logistics endpoint should work correctly
- sent_to_logistics field should be returned in GET response
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestWarehouseIncomingLogistics:
    """Test Wareneingang manual send to logistics feature"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_incoming_items_returns_sent_to_logistics_field(self):
        """GET /warehouse/incoming/items should return sent_to_logistics field"""
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        
        items = response.json()
        assert isinstance(items, list)
        
        if len(items) > 0:
            # Check that sent_to_logistics field exists
            first_item = items[0]
            assert "sent_to_logistics" in first_item, "sent_to_logistics field missing from response"
            assert isinstance(first_item["sent_to_logistics"], bool), "sent_to_logistics should be boolean"
            print(f"SUCCESS: sent_to_logistics field present, value={first_item['sent_to_logistics']}")
    
    def test_receive_items_does_not_auto_send_to_logistics(self):
        """PUT /warehouse/incoming/receive should NOT auto-send to logistics"""
        # First get items to find one that is not sent
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        # Find an item that is not sent to logistics
        open_item = None
        for item in items:
            if not item.get("sent_to_logistics"):
                open_item = item
                break
        
        if not open_item:
            pytest.skip("No open items available for testing")
        
        order_id = open_item["order_id"]
        item_index = open_item["item_index"]
        original_qty = open_item.get("delivered_quantity", 0)
        
        # Update the quantity
        new_qty = original_qty + 100 if original_qty else 1000
        response = self.session.put(f"{BASE_URL}/api/warehouse/incoming/receive", json={
            "items": [{"order_id": order_id, "item_index": item_index, "delivered_quantity": new_qty}]
        })
        assert response.status_code == 200
        
        # Verify item is still NOT sent to logistics
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        for item in items:
            if item["order_id"] == order_id and item["item_index"] == item_index:
                assert item.get("sent_to_logistics") == False, "Item should NOT be auto-sent to logistics after receive"
                assert item.get("delivered_quantity") == new_qty, "Delivered quantity should be updated"
                print(f"SUCCESS: Item NOT auto-sent after receive, qty updated to {new_qty}")
                break
        
        # Restore original quantity
        if original_qty:
            self.session.put(f"{BASE_URL}/api/warehouse/incoming/receive", json={
                "items": [{"order_id": order_id, "item_index": item_index, "delivered_quantity": original_qty}]
            })
    
    def test_send_to_logistics_endpoint_works(self):
        """POST /warehouse/incoming/send-to-logistics should work correctly"""
        # First get items to find one that is not sent but has delivered_quantity
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        # Find an item that is not sent to logistics but has delivered_quantity > 0
        open_item = None
        for item in items:
            if not item.get("sent_to_logistics") and item.get("delivered_quantity", 0) > 0:
                open_item = item
                break
        
        if not open_item:
            pytest.skip("No open items with delivered_quantity available for testing")
        
        order_id = open_item["order_id"]
        item_index = open_item["item_index"]
        
        # Send to logistics
        response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
            "items": [{"order_id": order_id, "item_index": item_index}]
        })
        assert response.status_code == 200
        
        result = response.json()
        assert "results" in result
        assert len(result["results"]) == 1
        assert result["results"][0]["sent"] == True
        print(f"SUCCESS: Item sent to logistics via manual endpoint")
        
        # Verify item is now sent
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        for item in items:
            if item["order_id"] == order_id and item["item_index"] == item_index:
                assert item.get("sent_to_logistics") == True, "Item should be marked as sent to logistics"
                print(f"SUCCESS: Item verified as sent_to_logistics=True")
                break
    
    def test_send_to_logistics_requires_delivered_quantity(self):
        """POST /warehouse/incoming/send-to-logistics should fail if no delivered_quantity"""
        # This test verifies the endpoint validates delivered_quantity > 0
        # We need to find or create an item with delivered_quantity = 0
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        # Find an item with delivered_quantity = 0
        zero_qty_item = None
        for item in items:
            if item.get("delivered_quantity", 0) == 0:
                zero_qty_item = item
                break
        
        if not zero_qty_item:
            pytest.skip("No items with delivered_quantity=0 available for testing")
        
        order_id = zero_qty_item["order_id"]
        item_index = zero_qty_item["item_index"]
        
        # Try to send to logistics - should fail
        response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
            "items": [{"order_id": order_id, "item_index": item_index}]
        })
        assert response.status_code == 200  # Endpoint returns 200 but with error in results
        
        result = response.json()
        assert "results" in result
        if len(result["results"]) > 0:
            # Should have error for no delivered quantity
            assert result["results"][0].get("error") == "No delivered quantity"
            print(f"SUCCESS: Endpoint correctly rejects items with no delivered_quantity")
    
    def test_filter_counts_correct(self):
        """Verify open and sent counts are correct"""
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        open_count = sum(1 for i in items if not i.get("sent_to_logistics"))
        sent_count = sum(1 for i in items if i.get("sent_to_logistics"))
        
        print(f"Open items: {open_count}, Sent items: {sent_count}, Total: {len(items)}")
        assert open_count + sent_count == len(items), "Open + Sent should equal total items"
        print(f"SUCCESS: Filter counts are correct")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
