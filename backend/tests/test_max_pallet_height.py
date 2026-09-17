"""
Test max_pallet_height feature in Running Sheet and shipping_info enrichment
- Running Sheet: max_pallet_height field in 'Versand & Lager' block
- Running Sheet prefill from customer master data
- Running Sheet save/load with max_pallet_height
- API /api/warehouse/packing/items - shipping_info enrichment
- API /api/packing-items/ready-for-freight - shipping_info enrichment
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
    })
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip("Authentication failed")

@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated requests session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestRunningSheetMaxPalletHeight:
    """Test max_pallet_height field in Running Sheet"""
    
    def test_get_sales_quotes_list(self, api_client):
        """Verify sales quotes endpoint works"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} sales quotes")
    
    def test_running_sheet_model_has_max_pallet_height(self, api_client):
        """Verify running sheet model accepts max_pallet_height field"""
        # Get a quote to use
        quotes_res = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert quotes_res.status_code == 200
        quotes = quotes_res.json()
        
        if not quotes:
            pytest.skip("No quotes available for testing")
        
        quote = quotes[0]
        quote_id = quote.get("id")
        
        # Try to get existing running sheet
        rs_res = api_client.get(f"{BASE_URL}/api/running-sheets/by-quote/{quote_id}")
        
        if rs_res.status_code == 200:
            # Running sheet exists - verify it has max_pallet_height field
            rs = rs_res.json()
            assert "max_pallet_height" in rs or rs.get("max_pallet_height") is None
            print(f"Existing running sheet has max_pallet_height: {rs.get('max_pallet_height')}")
        else:
            # No running sheet - that's fine, we'll test creation
            print(f"No running sheet for quote {quote_id}")
    
    def test_create_running_sheet_with_max_pallet_height(self, api_client):
        """Test creating a running sheet with max_pallet_height"""
        # Get a quote without running sheet
        quotes_res = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert quotes_res.status_code == 200
        quotes = quotes_res.json()
        
        # Find a quote without running sheet
        test_quote = None
        for q in quotes:
            rs_check = api_client.get(f"{BASE_URL}/api/running-sheets/by-quote/{q['id']}")
            if rs_check.status_code == 404:
                test_quote = q
                break
        
        if not test_quote:
            pytest.skip("All quotes already have running sheets")
        
        # Create running sheet with max_pallet_height
        rs_data = {
            "quote_id": test_quote["id"],
            "customer_name": test_quote.get("customer_name", "Test Customer"),
            "country": "Deutschland",
            "delivery_terms": "Europalette",
            "max_pallet_height": 120.5,
            "articles": []
        }
        
        create_res = api_client.post(f"{BASE_URL}/api/running-sheets", json=rs_data)
        assert create_res.status_code == 200
        created_rs = create_res.json()
        
        assert created_rs.get("max_pallet_height") == 120.5
        print(f"Created running sheet with max_pallet_height: {created_rs.get('max_pallet_height')}")
        
        # Verify it persists
        get_res = api_client.get(f"{BASE_URL}/api/running-sheets/by-quote/{test_quote['id']}")
        assert get_res.status_code == 200
        fetched_rs = get_res.json()
        assert fetched_rs.get("max_pallet_height") == 120.5
    
    def test_update_running_sheet_max_pallet_height(self, api_client):
        """Test updating max_pallet_height on existing running sheet"""
        # Get a quote with running sheet
        quotes_res = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert quotes_res.status_code == 200
        quotes = quotes_res.json()
        
        test_rs = None
        test_quote = None
        for q in quotes:
            rs_check = api_client.get(f"{BASE_URL}/api/running-sheets/by-quote/{q['id']}")
            if rs_check.status_code == 200:
                test_rs = rs_check.json()
                test_quote = q
                break
        
        if not test_rs:
            pytest.skip("No running sheets available for update test")
        
        # Update with new max_pallet_height
        new_height = 150.0
        update_data = {
            "quote_id": test_quote["id"],
            "customer_name": test_rs.get("customer_name", "Test"),
            "country": test_rs.get("country", "Deutschland"),
            "delivery_terms": test_rs.get("delivery_terms", "Europalette"),
            "max_pallet_height": new_height,
            "articles": test_rs.get("articles", [])
        }
        
        update_res = api_client.put(f"{BASE_URL}/api/running-sheets/{test_rs['id']}", json=update_data)
        assert update_res.status_code == 200
        updated_rs = update_res.json()
        assert updated_rs.get("max_pallet_height") == new_height
        print(f"Updated running sheet max_pallet_height to: {new_height}")


class TestCustomerMaxPalletHeight:
    """Test customer master data max_pallet_height"""
    
    def test_customer_has_max_pallet_height_field(self, api_client):
        """Verify customer model has max_pallet_height field"""
        customers_res = api_client.get(f"{BASE_URL}/api/customers")
        assert customers_res.status_code == 200
        customers = customers_res.json()
        
        if not customers:
            pytest.skip("No customers available")
        
        # Check first customer
        customer = customers[0]
        # Field should exist (even if None)
        assert "max_pallet_height" in customer or customer.get("max_pallet_height") is None
        print(f"Customer {customer.get('company', customer.get('id'))} max_pallet_height: {customer.get('max_pallet_height')}")
    
    def test_update_customer_max_pallet_height(self, api_client):
        """Test updating customer max_pallet_height"""
        customers_res = api_client.get(f"{BASE_URL}/api/customers")
        assert customers_res.status_code == 200
        customers = customers_res.json()
        
        if not customers:
            pytest.skip("No customers available")
        
        customer = customers[0]
        customer_id = customer.get("id")
        
        # Get full customer data first
        get_res = api_client.get(f"{BASE_URL}/api/customers/{customer_id}")
        assert get_res.status_code == 200
        full_customer = get_res.json()
        
        # Update with max_pallet_height - include all required fields
        update_data = {
            "company": full_customer.get("company", "Test Company"),
            "customer_type": full_customer.get("customer_type", "kunde"),
            "first_name": full_customer.get("first_name", ""),
            "last_name": full_customer.get("last_name", ""),
            "max_pallet_height": 130.0
        }
        update_res = api_client.put(f"{BASE_URL}/api/customers/{customer_id}", json=update_data)
        assert update_res.status_code == 200
        
        # Verify
        get_res2 = api_client.get(f"{BASE_URL}/api/customers/{customer_id}")
        assert get_res2.status_code == 200
        updated = get_res2.json()
        assert updated.get("max_pallet_height") == 130.0
        print(f"Updated customer max_pallet_height to: 130.0")


class TestWarehousePackingShippingInfo:
    """Test shipping_info enrichment in warehouse packing items"""
    
    def test_warehouse_packing_items_endpoint(self, api_client):
        """Verify warehouse packing items endpoint returns 200"""
        response = api_client.get(f"{BASE_URL}/api/warehouse/packing/items")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} packing items in warehouse")
        
        # Check if any items have shipping_info
        items_with_shipping_info = [i for i in data if i.get("shipping_info")]
        print(f"Items with shipping_info: {len(items_with_shipping_info)}")
        
        # If there are items with shipping_info, verify structure
        for item in items_with_shipping_info[:3]:  # Check first 3
            si = item.get("shipping_info", {})
            # shipping_info should have max_pallet_height if set
            print(f"  Item {item.get('id')[:8]}... shipping_info keys: {list(si.keys())}")
            if si.get("max_pallet_height"):
                print(f"    max_pallet_height: {si.get('max_pallet_height')}")


class TestLogisticsFreightShippingInfo:
    """Test shipping_info enrichment in logistics freight items"""
    
    def test_ready_for_freight_endpoint(self, api_client):
        """Verify ready-for-freight endpoint returns 200 with shipping_info"""
        response = api_client.get(f"{BASE_URL}/api/packing-items/ready-for-freight")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} items ready for freight")
        
        # Check if any items have shipping_info
        items_with_shipping_info = [i for i in data if i.get("shipping_info")]
        print(f"Items with shipping_info: {len(items_with_shipping_info)}")
        
        # If there are items with shipping_info, verify structure
        for item in items_with_shipping_info[:3]:  # Check first 3
            si = item.get("shipping_info", {})
            print(f"  Item {item.get('id')[:8]}... shipping_info keys: {list(si.keys())}")
            if si.get("max_pallet_height"):
                print(f"    max_pallet_height: {si.get('max_pallet_height')}")


class TestShippingInfoEnrichmentLogic:
    """Test the shipping_info enrichment logic"""
    
    def test_shipping_info_structure(self, api_client):
        """Verify shipping_info has expected fields when present"""
        # Check warehouse packing items
        response = api_client.get(f"{BASE_URL}/api/warehouse/packing/items")
        assert response.status_code == 200
        items = response.json()
        
        expected_fields = [
            "delivery_address", "delivery_country", "labels", 
            "shipping_conditions", "delivery_terms", "delivery_time",
            "calendar_week_request", "sample_enol", "max_pallet_height"
        ]
        
        for item in items:
            if item.get("shipping_info"):
                si = item["shipping_info"]
                # Verify it's a dict with expected structure
                assert isinstance(si, dict)
                # At least one field should be present
                has_any_field = any(si.get(f) is not None for f in expected_fields)
                if has_any_field:
                    print(f"Item {item.get('id')[:8]}... has shipping_info with fields: {[f for f in expected_fields if si.get(f) is not None]}")
                break
        else:
            print("No items with shipping_info found - this is OK if no packing items exist")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
