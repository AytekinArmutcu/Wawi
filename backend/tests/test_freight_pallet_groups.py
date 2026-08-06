"""
Test suite for Frachtgruppe (freight group) and Paletten-Gruppe (pallet group) features.
Tests the renamed API endpoints and new pallet grouping functionality.
"""
import pytest
import requests
import os
import uuid
from datetime import datetime, timezone

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token for API calls."""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD
    })
    if response.status_code == 200:
        data = response.json()
        return data.get("access_token") or data.get("token")
    pytest.skip(f"Authentication failed: {response.status_code} - {response.text}")


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Create authenticated session."""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


@pytest.fixture(scope="module")
def test_packing_items(api_client):
    """Create test packing items for grouping tests."""
    items = []
    customer_id = f"TEST_CUSTOMER_{uuid.uuid4().hex[:8]}"
    customer_name = "Test Kunde GmbH"
    
    # Create 4 test items - 2 for same customer (pallet group), 2 for different customer
    for i in range(4):
        item_data = {
            "customer_id": customer_id if i < 3 else f"OTHER_CUSTOMER_{uuid.uuid4().hex[:8]}",
            "customer_name": customer_name if i < 3 else "Anderer Kunde AG",
            "customer_number": f"TEST-{i+1:03d}",
            "article_name": f"Test Artikel {i+1}",
            "order_number": f"TEST-ORDER-{uuid.uuid4().hex[:8]}",
            "quantity_production": 1000,
            "quantity_packed": 500,
            "status": "in_verpackung",
            "is_urgent": i == 0,
            "is_anonymous": i == 1
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        if response.status_code in [200, 201]:
            items.append(response.json())
    
    yield items
    
    # Cleanup
    for item in items:
        try:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item['id']}")
        except:
            pass


class TestAuthentication:
    """Test login functionality."""
    
    def test_login_success(self):
        """Test successful login with admin credentials."""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "access_token" in data or "token" in data, "No token in response"


class TestFreightGroupEndpoints:
    """Test renamed freight group endpoints (formerly palette group)."""
    
    def test_group_freight_endpoint_exists(self, api_client, test_packing_items):
        """Test POST /api/packing-items/group-freight creates a freight group."""
        if len(test_packing_items) < 2:
            pytest.skip("Not enough test items")
        
        item_ids = [test_packing_items[0]['id'], test_packing_items[1]['id']]
        # item_ids is passed as JSON body (List[str])
        response = api_client.post(
            f"{BASE_URL}/api/packing-items/group-freight",
            json=item_ids
        )
        
        assert response.status_code == 200, f"group-freight failed: {response.text}"
        data = response.json()
        assert "freight_group_id" in data, "No freight_group_id in response"
        assert data.get("freight_group_id") is not None
    
    def test_ungroup_freight_endpoint_exists(self, api_client, test_packing_items):
        """Test POST /api/packing-items/ungroup-freight removes freight group."""
        if len(test_packing_items) < 2:
            pytest.skip("Not enough test items")
        
        # First create a group
        item_ids = [test_packing_items[0]['id'], test_packing_items[1]['id']]
        group_response = api_client.post(
            f"{BASE_URL}/api/packing-items/group-freight",
            json=item_ids
        )
        
        if group_response.status_code != 200:
            pytest.skip("Could not create freight group for ungroup test")
        
        freight_group_id = group_response.json().get("freight_group_id")
        
        # Now ungroup
        response = api_client.post(
            f"{BASE_URL}/api/packing-items/ungroup-freight",
            json={"freight_group_id": freight_group_id}
        )
        
        assert response.status_code == 200, f"ungroup-freight failed: {response.text}"
        
        # Verify items are ungrouped
        for item_id in item_ids:
            item_response = api_client.get(f"{BASE_URL}/api/packing-items/{item_id}")
            if item_response.status_code == 200:
                item_data = item_response.json()
                assert item_data.get("freight_group_id") is None, "Item still has freight_group_id"


class TestPalletGroupEndpoints:
    """Test new pallet group endpoints for warehouse packing."""
    
    def test_group_pallet_endpoint_exists(self, api_client, test_packing_items):
        """Test POST /api/warehouse/packing/group-pallet creates a pallet group."""
        # Get items from same customer (first 3 items)
        same_customer_items = [i for i in test_packing_items if "TEST_CUSTOMER" in (i.get("customer_id") or "")]
        
        if len(same_customer_items) < 2:
            pytest.skip("Not enough same-customer items")
        
        item_ids = [same_customer_items[0]['id'], same_customer_items[1]['id']]
        response = api_client.post(
            f"{BASE_URL}/api/warehouse/packing/group-pallet",
            json={"item_ids": item_ids}
        )
        
        assert response.status_code == 200, f"group-pallet failed: {response.text}"
        data = response.json()
        assert "pallet_group_id" in data, "No pallet_group_id in response"
        
        return data.get("pallet_group_id")
    
    def test_group_pallet_rejects_different_customers(self, api_client, test_packing_items):
        """Test that pallet grouping rejects items from different customers."""
        # Get items from different customers
        if len(test_packing_items) < 4:
            pytest.skip("Not enough test items")
        
        # Item 0-2 are same customer, item 3 is different customer
        item_ids = [test_packing_items[0]['id'], test_packing_items[3]['id']]
        response = api_client.post(
            f"{BASE_URL}/api/warehouse/packing/group-pallet",
            json={"item_ids": item_ids}
        )
        
        # Should fail with 400 error
        assert response.status_code == 400, f"Expected 400 for different customers, got {response.status_code}"
        data = response.json()
        assert "detail" in data, "No error detail in response"
        assert "Kunde" in data.get("detail", "") or "customer" in data.get("detail", "").lower(), \
            f"Error should mention customer: {data.get('detail')}"
    
    def test_ungroup_pallet_endpoint_exists(self, api_client, test_packing_items):
        """Test POST /api/warehouse/packing/ungroup-pallet removes pallet group."""
        same_customer_items = [i for i in test_packing_items if "TEST_CUSTOMER" in (i.get("customer_id") or "")]
        
        if len(same_customer_items) < 2:
            pytest.skip("Not enough same-customer items")
        
        # First create a pallet group
        item_ids = [same_customer_items[0]['id'], same_customer_items[1]['id']]
        group_response = api_client.post(
            f"{BASE_URL}/api/warehouse/packing/group-pallet",
            json={"item_ids": item_ids}
        )
        
        if group_response.status_code != 200:
            pytest.skip("Could not create pallet group for ungroup test")
        
        pallet_group_id = group_response.json().get("pallet_group_id")
        
        # Now ungroup
        response = api_client.post(
            f"{BASE_URL}/api/warehouse/packing/ungroup-pallet",
            json={"pallet_group_id": pallet_group_id}
        )
        
        assert response.status_code == 200, f"ungroup-pallet failed: {response.text}"


class TestWarehousePackingItems:
    """Test warehouse packing items endpoint."""
    
    def test_get_packing_items(self, api_client):
        """Test GET /api/warehouse/packing/items returns items in verpackung."""
        response = api_client.get(f"{BASE_URL}/api/warehouse/packing/items")
        
        assert response.status_code == 200, f"Failed to get packing items: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"


class TestPackingItemsEndpoints:
    """Test packing items CRUD and related endpoints."""
    
    def test_get_packing_items_list(self, api_client):
        """Test GET /api/packing-items returns list."""
        response = api_client.get(f"{BASE_URL}/api/packing-items")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
    
    def test_get_packing_items_by_status(self, api_client):
        """Test GET /api/packing-items?status=offen filters by status."""
        response = api_client.get(f"{BASE_URL}/api/packing-items?status=offen")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        # All items should have status 'offen'
        for item in data:
            assert item.get("status") == "offen", f"Item has wrong status: {item.get('status')}"
    
    def test_toggle_urgent_group(self, api_client, test_packing_items):
        """Test POST /api/packing-items/toggle-urgent-group."""
        if len(test_packing_items) < 2:
            pytest.skip("Not enough test items")
        
        # First create a freight group
        item_ids = [test_packing_items[0]['id'], test_packing_items[1]['id']]
        group_response = api_client.post(
            f"{BASE_URL}/api/packing-items/group-freight",
            json=item_ids
        )
        
        if group_response.status_code != 200:
            pytest.skip("Could not create freight group")
        
        freight_group_id = group_response.json().get("freight_group_id")
        
        # Toggle urgent
        response = api_client.post(
            f"{BASE_URL}/api/packing-items/toggle-urgent-group",
            json={"freight_group_id": freight_group_id, "is_urgent": True}
        )
        
        assert response.status_code == 200, f"toggle-urgent-group failed: {response.text}"
    
    def test_toggle_anonymous_group(self, api_client, test_packing_items):
        """Test POST /api/packing-items/toggle-anonymous-group."""
        if len(test_packing_items) < 2:
            pytest.skip("Not enough test items")
        
        # First create a freight group
        item_ids = [test_packing_items[0]['id'], test_packing_items[1]['id']]
        group_response = api_client.post(
            f"{BASE_URL}/api/packing-items/group-freight",
            json=item_ids
        )
        
        if group_response.status_code != 200:
            pytest.skip("Could not create freight group")
        
        freight_group_id = group_response.json().get("freight_group_id")
        
        # Toggle anonymous
        response = api_client.post(
            f"{BASE_URL}/api/packing-items/toggle-anonymous-group",
            json={"freight_group_id": freight_group_id, "is_anonymous": True}
        )
        
        assert response.status_code == 200, f"toggle-anonymous-group failed: {response.text}"


class TestRegisteredFreight:
    """Test registered freight endpoints."""
    
    def test_get_registered_freight(self, api_client):
        """Test GET /api/registered-freight returns list."""
        response = api_client.get(f"{BASE_URL}/api/registered-freight")
        
        assert response.status_code == 200, f"Failed: {response.text}"
        data = response.json()
        assert isinstance(data, list), "Response should be a list"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
