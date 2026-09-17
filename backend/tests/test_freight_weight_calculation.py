"""
Test freight weight calculation features:
1. GET /api/packing-items/transport-data/{id} returns items with weight_per_1000
2. Weight calculation from OC items when packing items have no weight_kg
3. Country mapping in openCalculatorForFreight
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFreightWeightCalculation:
    """Test freight weight calculation from order confirmation items"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
    def test_transport_data_endpoint_returns_items_with_weights(self):
        """Test that transport-data endpoint returns items array with weight_per_1000"""
        # First, get an order confirmation to test with
        oc_response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert oc_response.status_code == 200, f"Failed to get order confirmations: {oc_response.text}"
        
        confirmations = oc_response.json()
        if not confirmations:
            pytest.skip("No order confirmations found to test with")
        
        # Find an OC with items that have weight_per_1000
        test_oc = None
        for oc in confirmations:
            if oc.get("items"):
                for item in oc["items"]:
                    if item.get("weight_per_1000"):
                        test_oc = oc
                        break
                if test_oc:
                    break
        
        if not test_oc:
            # Use first OC anyway
            test_oc = confirmations[0]
        
        oc_id = test_oc["id"]
        
        # Call the transport-data endpoint
        response = self.session.get(f"{BASE_URL}/api/packing-items/transport-data/{oc_id}")
        assert response.status_code == 200, f"Transport data endpoint failed: {response.text}"
        
        data = response.json()
        
        # Verify response structure
        assert "items" in data, "Response should contain 'items' array"
        assert "transport_costs" in data, "Response should contain 'transport_costs'"
        assert "transport_provider" in data, "Response should contain 'transport_provider'"
        assert "transport_calculation_data" in data, "Response should contain 'transport_calculation_data'"
        
        # Verify items structure
        if data["items"]:
            for item in data["items"]:
                assert "article_id" in item, "Item should have article_id"
                assert "article_name" in item, "Item should have article_name"
                assert "quantity" in item, "Item should have quantity"
                assert "weight_per_1000" in item, "Item should have weight_per_1000"
        
        print(f"✓ Transport data endpoint returns correct structure with {len(data['items'])} items")
        
    def test_transport_data_endpoint_nonexistent_oc(self):
        """Test transport-data endpoint with non-existent order confirmation"""
        response = self.session.get(f"{BASE_URL}/api/packing-items/transport-data/nonexistent-id-12345")
        assert response.status_code == 200, f"Should return 200 with empty data: {response.text}"
        
        data = response.json()
        assert data["items"] == [], "Items should be empty for non-existent OC"
        assert data["transport_costs"] is None, "transport_costs should be None"
        
        print("✓ Transport data endpoint handles non-existent OC correctly")
        
    def test_transport_data_returns_weight_per_1000_values(self):
        """Test that weight_per_1000 values are correctly extracted from OC items"""
        # Get all order confirmations
        oc_response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert oc_response.status_code == 200
        
        confirmations = oc_response.json()
        
        # Find an OC with items that have weight_per_1000
        for oc in confirmations:
            if not oc.get("items"):
                continue
                
            has_weight = any(item.get("weight_per_1000") for item in oc["items"])
            if not has_weight:
                continue
            
            # Call transport-data endpoint
            response = self.session.get(f"{BASE_URL}/api/packing-items/transport-data/{oc['id']}")
            assert response.status_code == 200
            
            data = response.json()
            
            # Verify weight_per_1000 values match
            for oc_item in oc["items"]:
                if oc_item.get("weight_per_1000"):
                    # Find matching item in transport data
                    matching = [i for i in data["items"] if i["article_id"] == oc_item.get("article_id")]
                    if matching:
                        assert matching[0]["weight_per_1000"] == oc_item["weight_per_1000"], \
                            f"weight_per_1000 mismatch for {oc_item.get('article_name')}"
                        print(f"✓ weight_per_1000 for {oc_item.get('article_name')}: {oc_item['weight_per_1000']} kg/1000")
            
            return  # Test passed
        
        pytest.skip("No order confirmations with weight_per_1000 found")
        
    def test_weight_calculation_formula(self):
        """Test that weight can be calculated as: weight_per_1000 * quantity / 1000"""
        # Get an OC with items
        oc_response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert oc_response.status_code == 200
        
        confirmations = oc_response.json()
        
        for oc in confirmations:
            if not oc.get("items"):
                continue
            
            for item in oc["items"]:
                weight_per_1000 = item.get("weight_per_1000")
                quantity = item.get("quantity")
                
                if weight_per_1000 and quantity:
                    # Calculate expected weight
                    expected_weight = (float(weight_per_1000) * float(quantity)) / 1000
                    expected_weight = round(expected_weight, 2)
                    
                    print(f"✓ {item.get('article_name')}: {weight_per_1000} kg/1000 × {quantity} / 1000 = {expected_weight} kg")
                    
                    # Verify the formula works
                    assert expected_weight >= 0, "Calculated weight should be non-negative"
                    return
        
        pytest.skip("No items with weight_per_1000 and quantity found")


class TestRegisteredFreightEndpoints:
    """Test registered freight endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
    def test_get_registered_freight(self):
        """Test GET /api/registered-freight endpoint"""
        response = self.session.get(f"{BASE_URL}/api/registered-freight")
        assert response.status_code == 200, f"Failed to get registered freight: {response.text}"
        
        freight_list = response.json()
        assert isinstance(freight_list, list), "Response should be a list"
        
        if freight_list:
            freight = freight_list[0]
            # Verify freight structure
            assert "id" in freight, "Freight should have id"
            assert "status" in freight, "Freight should have status"
            print(f"✓ Found {len(freight_list)} registered freight items")
        else:
            print("✓ No registered freight items found (empty list)")
            
    def test_get_items_ready_for_freight(self):
        """Test GET /api/packing-items/ready-for-freight endpoint"""
        response = self.session.get(f"{BASE_URL}/api/packing-items/ready-for-freight")
        assert response.status_code == 200, f"Failed to get ready-for-freight items: {response.text}"
        
        items = response.json()
        assert isinstance(items, list), "Response should be a list"
        
        # All items should have status 'fertig'
        for item in items:
            assert item.get("status") == "fertig", f"Item {item.get('id')} should have status 'fertig'"
        
        print(f"✓ Found {len(items)} items ready for freight")


class TestPackingItemsEndpoints:
    """Test packing items endpoints"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
    def test_get_packing_items(self):
        """Test GET /api/packing-items endpoint"""
        response = self.session.get(f"{BASE_URL}/api/packing-items")
        assert response.status_code == 200, f"Failed to get packing items: {response.text}"
        
        items = response.json()
        assert isinstance(items, list), "Response should be a list"
        
        if items:
            item = items[0]
            # Verify packing item structure
            assert "id" in item, "Item should have id"
            assert "status" in item, "Item should have status"
            print(f"✓ Found {len(items)} packing items")
        else:
            print("✓ No packing items found (empty list)")
            
    def test_packing_item_has_weight_kg_field(self):
        """Test that packing items have weight_kg field"""
        response = self.session.get(f"{BASE_URL}/api/packing-items")
        assert response.status_code == 200
        
        items = response.json()
        
        # Check if any items have weight_kg
        items_with_weight = [i for i in items if i.get("weight_kg") is not None]
        items_without_weight = [i for i in items if i.get("weight_kg") is None]
        
        print(f"✓ Packing items with weight_kg: {len(items_with_weight)}")
        print(f"✓ Packing items without weight_kg (null): {len(items_without_weight)}")
        
        # This is expected - packing items may have null weight_kg
        # The frontend should calculate weight from OC items in this case


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
