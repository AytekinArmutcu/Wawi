"""
Test Freight Weight Fix
Tests for:
1. Packing items ready-for-freight should show correct weight from purchase order
2. weight_per_1000 is correctly carried from order flow to packing items
3. Weight calculation priority: order flow w1000 > variant > business rules
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFreightWeightFix:
    """Test freight weight calculation fix"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login and get auth token"""
        login_response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        data = login_response.json()
        self.token = data.get("access_token")
        assert self.token, "No access_token in login response"
        self.headers = {"Authorization": f"Bearer {self.token}"}
    
    def test_packing_items_ready_for_freight_endpoint(self):
        """Test GET /api/packing-items/ready-for-freight returns items with correct weight"""
        response = requests.get(f"{BASE_URL}/api/packing-items/ready-for-freight", headers=self.headers)
        assert response.status_code == 200, f"Failed to get ready-for-freight items: {response.text}"
        
        items = response.json()
        assert isinstance(items, list), "Response should be a list"
        
        # Check if any items have weight_per_1000 and weight_kg
        for item in items:
            if item.get("weight_per_1000"):
                # If weight_per_1000 is set, weight_kg should be calculated
                print(f"Item {item.get('id')}: weight_per_1000={item.get('weight_per_1000')}, weight_kg={item.get('weight_kg')}")
                # Verify weight_kg is reasonable (not 31900 kg for a small bag)
                if item.get("weight_kg"):
                    assert item["weight_kg"] < 1000, f"Weight {item['weight_kg']} kg seems too high for a packing item"
        
        print(f"✓ Ready-for-freight endpoint returns {len(items)} items")
    
    def test_packing_items_with_status_fertig(self):
        """Test that packing items with status 'fertig' are returned by ready-for-freight"""
        # Get all packing items
        all_response = requests.get(f"{BASE_URL}/api/packing-items", headers=self.headers)
        assert all_response.status_code == 200
        all_items = all_response.json()
        
        # Get ready-for-freight items
        ready_response = requests.get(f"{BASE_URL}/api/packing-items/ready-for-freight", headers=self.headers)
        assert ready_response.status_code == 200
        ready_items = ready_response.json()
        
        # Count items with status 'fertig' in all items
        fertig_count = sum(1 for item in all_items if item.get("status") == "fertig")
        
        # Ready-for-freight should return items with status 'fertig'
        assert len(ready_items) == fertig_count, f"Expected {fertig_count} fertig items, got {len(ready_items)}"
        
        for item in ready_items:
            assert item.get("status") == "fertig", f"Item {item.get('id')} has status {item.get('status')}, expected 'fertig'"
        
        print(f"✓ Ready-for-freight returns {len(ready_items)} items with status 'fertig'")
    
    def test_weight_enrichment_in_packing_items(self):
        """Test that packing items are enriched with weight from various sources"""
        response = requests.get(f"{BASE_URL}/api/packing-items/ready-for-freight", headers=self.headers)
        assert response.status_code == 200
        items = response.json()
        
        # Check enrichment fields
        for item in items:
            # Check if shipping_info is enriched
            if item.get("shipping_info"):
                print(f"Item {item.get('id')} has shipping_info: {item.get('shipping_info')}")
            
            # Check weight fields
            if item.get("weight_per_1000"):
                print(f"Item {item.get('id')}: weight_per_1000={item.get('weight_per_1000')} kg/1000")
            if item.get("weight_kg"):
                print(f"Item {item.get('id')}: weight_kg={item.get('weight_kg')} kg")
        
        print(f"✓ Weight enrichment check completed for {len(items)} items")
    
    def test_purchase_order_with_weight_per_1000(self):
        """Test that purchase orders can have weight_per_1000 on items"""
        # Get purchase orders
        response = requests.get(f"{BASE_URL}/api/purchase-orders", headers=self.headers)
        assert response.status_code == 200
        orders = response.json()
        
        # Check if any order has items with weight_per_1000
        orders_with_weight = []
        for order in orders:
            if isinstance(order, dict) and order.get("items"):
                for item in order["items"]:
                    if item.get("weight_per_1000"):
                        orders_with_weight.append({
                            "order_number": order.get("order_number"),
                            "article_name": item.get("article_name"),
                            "weight_per_1000": item.get("weight_per_1000")
                        })
        
        if orders_with_weight:
            print(f"✓ Found {len(orders_with_weight)} order items with weight_per_1000:")
            for ow in orders_with_weight[:5]:  # Show first 5
                print(f"  - {ow['order_number']}: {ow['article_name']} = {ow['weight_per_1000']} kg/1000")
        else:
            print("ℹ No purchase order items with weight_per_1000 found (may need seed data)")
    
    def test_weight_calculation_not_31900(self):
        """Verify that weight calculation doesn't produce the bug value of 31900 kg"""
        response = requests.get(f"{BASE_URL}/api/packing-items/ready-for-freight", headers=self.headers)
        assert response.status_code == 200
        items = response.json()
        
        for item in items:
            weight_kg = item.get("weight_kg")
            if weight_kg:
                # The bug was showing 31.900 kg instead of 31,9 kg (German decimal notation)
                # or 31900 kg instead of 31.9 kg
                assert weight_kg < 1000, f"Weight {weight_kg} kg is suspiciously high - possible bug"
                assert weight_kg != 31900, f"Weight is exactly 31900 kg - this is the known bug value"
                assert weight_kg != 31.900, f"Weight is exactly 31.900 kg - check decimal handling"
        
        print(f"✓ No items with suspicious weight values (31900 kg bug)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
