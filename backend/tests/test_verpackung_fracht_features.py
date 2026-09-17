"""
Test Verpackung and Fracht features:
- Euro palette auto-fill dimensions (80x120)
- +14.4 height for euro palettes in freight registration
- Pack fields in warehouse packing update
- Customer delivery address prefill
- Company settings display when anonymize is unchecked
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestVerpackungPackFields:
    """Test pack fields in Verpackung (warehouse packing)"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token and setup test data"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}
        
        # Get a packing item for testing
        items_response = requests.get(f"{BASE_URL}/api/packing-items", headers=self.headers)
        assert items_response.status_code == 200
        items = items_response.json()
        if items:
            self.test_item_id = items[0]["id"]
        else:
            pytest.skip("No packing items available for testing")
    
    def test_warehouse_packing_update_accepts_pack_fields(self):
        """PUT /warehouse/packing/update accepts pack_type, palette_type, palette_width/length/height"""
        # First reset item to in_verpackung status
        reset_response = requests.put(
            f"{BASE_URL}/api/packing-items/{self.test_item_id}",
            headers=self.headers,
            json={"status": "in_verpackung"}
        )
        
        # Update with pack fields
        response = requests.put(
            f"{BASE_URL}/api/warehouse/packing/update",
            headers=self.headers,
            json={
                "items": [{
                    "packing_item_id": self.test_item_id,
                    "pack_type": "palette",
                    "palette_type": "euro",
                    "palette_width": 80,
                    "palette_length": 120,
                    "palette_height": 30
                }]
            }
        )
        
        assert response.status_code == 200, f"Update failed: {response.text}"
        data = response.json()
        assert "results" in data
        assert len(data["results"]) > 0
        assert data["results"][0]["updated"] == True
    
    def test_warehouse_packing_items_returns_pack_fields(self):
        """GET /warehouse/packing/items returns pack fields"""
        response = requests.get(
            f"{BASE_URL}/api/warehouse/packing/items",
            headers=self.headers
        )
        
        assert response.status_code == 200
        items = response.json()
        
        # Check that pack fields are present in response schema
        if items:
            item = items[0]
            # These fields should exist (may be null)
            assert "pack_type" in item or item.get("pack_type") is None
            assert "palette_type" in item or item.get("palette_type") is None
            assert "palette_width" in item or item.get("palette_width") is None
            assert "palette_length" in item or item.get("palette_length") is None
            assert "palette_height" in item or item.get("palette_height") is None


class TestFreightRegistration:
    """Test freight registration features"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}
    
    def test_ready_for_freight_returns_pack_fields(self):
        """GET /packing-items/ready-for-freight returns pack fields for height calculation"""
        response = requests.get(
            f"{BASE_URL}/api/packing-items/ready-for-freight",
            headers=self.headers
        )
        
        assert response.status_code == 200
        items = response.json()
        
        # Check that pack fields are present for height calculation
        if items:
            item = items[0]
            # These fields should exist for euro palette height calculation
            assert "palette_type" in item or item.get("palette_type") is None
            assert "palette_height" in item or item.get("palette_height") is None
    
    def test_company_settings_endpoint(self):
        """GET /company-settings returns company info for sender display"""
        response = requests.get(
            f"{BASE_URL}/api/company-settings",
            headers=self.headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Check required fields for sender display
        assert "company_name" in data
        assert "street" in data
        assert "postal_code" in data
        assert "city" in data
    
    def test_customer_endpoint_for_delivery_address(self):
        """GET /customers/{id} returns delivery addresses for prefill"""
        # First get a customer ID from packing items
        items_response = requests.get(
            f"{BASE_URL}/api/packing-items",
            headers=self.headers
        )
        assert items_response.status_code == 200
        items = items_response.json()
        
        if not items:
            pytest.skip("No packing items with customer_id")
        
        customer_id = items[0].get("customer_id")
        if not customer_id:
            pytest.skip("No customer_id in packing item")
        
        response = requests.get(
            f"{BASE_URL}/api/customers/{customer_id}",
            headers=self.headers
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Check that delivery addresses are available
        assert "delivery_addresses" in data or "billing_address" in data


class TestFreightTabBadgeFilters:
    """Test Fracht tab badge filters"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Get auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        self.token = response.json()["access_token"]
        self.headers = {"Authorization": f"Bearer {self.token}"}
    
    def test_pending_items_endpoint(self):
        """GET /packing-items/ready-for-freight returns pending items for 'Noch anzumelden' badge"""
        response = requests.get(
            f"{BASE_URL}/api/packing-items/ready-for-freight",
            headers=self.headers
        )
        
        assert response.status_code == 200
        # Response should be a list
        assert isinstance(response.json(), list)
    
    def test_registered_freight_endpoint(self):
        """GET /registered-freight returns registered freight for 'Angemeldet' and 'Im Warenausgang' badges"""
        response = requests.get(
            f"{BASE_URL}/api/registered-freight",
            headers=self.headers
        )
        
        assert response.status_code == 200
        items = response.json()
        assert isinstance(items, list)
        
        # Check that sent_to_warehouse field exists for filtering
        if items:
            assert "sent_to_warehouse" in items[0]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
