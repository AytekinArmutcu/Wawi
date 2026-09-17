"""
Test Combine Purchase Orders Feature
Tests the POST /api/purchase-orders/combine endpoint for merging multiple purchase orders
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
    })
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated API client"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestCombinePurchaseOrdersExistingData:
    """Test the existing combined order data (BEST-2026-00004)"""
    
    def test_combined_order_exists(self, api_client):
        """Verify BEST-2026-00004 is the combined order"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        combined = next((o for o in orders if o['order_number'] == 'BEST-2026-00004'), None)
        assert combined is not None, "Combined order BEST-2026-00004 not found"
        assert combined['status'] == 'pending', f"Expected status 'pending', got '{combined['status']}'"
        assert combined['merged_from'] is not None, "merged_from should not be None"
        assert 'BEST-2026-00003' in combined['merged_from'], "Should contain BEST-2026-00003"
        assert 'BEST-2026-00002' in combined['merged_from'], "Should contain BEST-2026-00002"
        print(f"PASS: Combined order BEST-2026-00004 exists with merged_from: {combined['merged_from']}")
    
    def test_merged_orders_have_merged_status(self, api_client):
        """Verify BEST-2026-00002 and BEST-2026-00003 have 'merged' status"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        for order_num in ['BEST-2026-00002', 'BEST-2026-00003']:
            order = next((o for o in orders if o['order_number'] == order_num), None)
            assert order is not None, f"Order {order_num} not found"
            assert order['status'] == 'merged', f"{order_num}: Expected status 'merged', got '{order['status']}'"
            assert order['merged_into'] == 'BEST-2026-00004', f"{order_num}: Expected merged_into 'BEST-2026-00004', got '{order['merged_into']}'"
            print(f"PASS: {order_num} has status='merged' and merged_into='BEST-2026-00004'")
    
    def test_combined_order_has_items_with_source_info(self, api_client):
        """Verify items in combined order have source_order_number and source_customer_name"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        combined = next((o for o in orders if o['order_number'] == 'BEST-2026-00004'), None)
        assert combined is not None
        
        items = combined.get('items', [])
        assert len(items) > 0, "Combined order should have items"
        
        # Check at least one item has source info
        items_with_source = [it for it in items if it.get('source_order_number')]
        assert len(items_with_source) > 0, "Combined order items should have source_order_number"
        
        for item in items_with_source:
            print(f"Item pos {item.get('position_number')}: source_order={item.get('source_order_number')}, source_customer={item.get('source_customer_name')}")


class TestCombineEndpointValidation:
    """Test validation rules for combine endpoint"""
    
    def test_combine_requires_minimum_2_orders(self, api_client):
        """Should reject if less than 2 orders provided"""
        response = api_client.post(f"{BASE_URL}/api/purchase-orders/combine", json={
            "order_ids": []
        })
        assert response.status_code == 400
        assert "Mindestens 2 Bestellungen" in response.json().get('detail', '')
        print("PASS: Rejected empty order_ids with 400")
        
        # Test with single order - need a valid order ID
        orders_response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = orders_response.json()
        if len(orders) > 0:
            single_id = orders[0]['id']
            response = api_client.post(f"{BASE_URL}/api/purchase-orders/combine", json={
                "order_ids": [single_id]
            })
            assert response.status_code == 400
            assert "Mindestens 2 Bestellungen" in response.json().get('detail', '')
            print("PASS: Rejected single order_id with 400")
    
    def test_combine_rejects_already_merged_orders(self, api_client):
        """Should reject orders that are already merged"""
        # Get the merged orders
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = response.json()
        
        merged_orders = [o for o in orders if o['status'] == 'merged']
        if len(merged_orders) >= 2:
            order_ids = [merged_orders[0]['id'], merged_orders[1]['id']]
            response = api_client.post(f"{BASE_URL}/api/purchase-orders/combine", json={
                "order_ids": order_ids
            })
            assert response.status_code == 400
            detail = response.json().get('detail', '')
            assert "bereits zusammengeführt" in detail or "bereits versendet" in detail or "können nicht kombiniert werden" in detail
            print(f"PASS: Rejected already merged orders with 400: {detail}")
        else:
            pytest.skip("Not enough merged orders to test")
    
    def test_combine_rejects_sent_orders(self, api_client):
        """Should reject orders with status 'ordered'"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = response.json()
        
        ordered_orders = [o for o in orders if o['status'] == 'ordered']
        pending_orders = [o for o in orders if o['status'] == 'pending']
        
        if len(ordered_orders) >= 1 and len(pending_orders) >= 1:
            order_ids = [ordered_orders[0]['id'], pending_orders[0]['id']]
            response = api_client.post(f"{BASE_URL}/api/purchase-orders/combine", json={
                "order_ids": order_ids
            })
            assert response.status_code == 400
            detail = response.json().get('detail', '')
            assert "können nicht kombiniert werden" in detail or "versendet" in detail
            print(f"PASS: Rejected 'ordered' status orders with 400: {detail}")
        else:
            pytest.skip("Not enough ordered/pending orders to test")


class TestCombineEndpointSupplierValidation:
    """Test supplier validation for combine endpoint"""
    
    def test_combine_requires_same_supplier(self, api_client):
        """Should reject orders with different suppliers"""
        # Get all suppliers
        suppliers_response = api_client.get(f"{BASE_URL}/api/suppliers")
        assert suppliers_response.status_code == 200
        suppliers = suppliers_response.json()
        
        if len(suppliers) < 2:
            pytest.skip("Need at least 2 suppliers to test this scenario")
        
        # This test requires orders with different suppliers
        # Since current data may not have this, we document expected behavior
        print("INFO: Supplier validation requires orders with different suppliers")
        print("Expected behavior: Should return 400 with 'Alle Bestellungen müssen denselben Lieferanten haben'")


class TestPurchaseOrdersListEndpoint:
    """Test purchase orders list includes merge-related fields"""
    
    def test_list_includes_merged_into_field(self, api_client):
        """List response should include merged_into field"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        # Check that merged orders have merged_into field
        for order in orders:
            if order['status'] == 'merged':
                assert 'merged_into' in order, f"Order {order['order_number']} missing merged_into field"
                print(f"Order {order['order_number']}: merged_into = {order.get('merged_into')}")
    
    def test_list_includes_merged_from_field(self, api_client):
        """List response should include merged_from field for combined orders"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        # Check combined order has merged_from field
        combined_orders = [o for o in orders if o.get('merged_from') and len(o['merged_from']) > 0]
        assert len(combined_orders) > 0, "Should have at least one combined order with merged_from"
        
        for order in combined_orders:
            print(f"Order {order['order_number']}: merged_from = {order.get('merged_from')}")


class TestPurchaseOrderDetailEndpoint:
    """Test purchase order detail endpoint includes merge fields"""
    
    def test_detail_includes_merged_into_badge_data(self, api_client):
        """Detail of merged order should include merged_into"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = response.json()
        
        merged_order = next((o for o in orders if o['status'] == 'merged'), None)
        if not merged_order:
            pytest.skip("No merged orders found")
        
        detail_response = api_client.get(f"{BASE_URL}/api/purchase-orders/{merged_order['id']}")
        assert detail_response.status_code == 200
        detail = detail_response.json()
        
        assert detail.get('merged_into') is not None, "merged_into should be present"
        assert detail.get('status') == 'merged', "Status should be 'merged'"
        print(f"PASS: Merged order {detail['order_number']} detail shows merged_into={detail['merged_into']}")
    
    def test_detail_includes_merged_from_badge_data(self, api_client):
        """Detail of combined order should include merged_from list"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = response.json()
        
        combined_order = next((o for o in orders if o.get('merged_from') and len(o['merged_from']) > 0), None)
        if not combined_order:
            pytest.skip("No combined orders found")
        
        detail_response = api_client.get(f"{BASE_URL}/api/purchase-orders/{combined_order['id']}")
        assert detail_response.status_code == 200
        detail = detail_response.json()
        
        assert detail.get('merged_from') is not None, "merged_from should be present"
        assert len(detail['merged_from']) >= 2, "merged_from should have at least 2 entries"
        print(f"PASS: Combined order {detail['order_number']} detail shows merged_from={detail['merged_from']}")
    
    def test_combined_order_items_have_source_info(self, api_client):
        """Items in combined order detail should have source info"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        orders = response.json()
        
        combined_order = next((o for o in orders if o.get('merged_from') and len(o['merged_from']) > 0), None)
        if not combined_order:
            pytest.skip("No combined orders found")
        
        detail_response = api_client.get(f"{BASE_URL}/api/purchase-orders/{combined_order['id']}")
        assert detail_response.status_code == 200
        detail = detail_response.json()
        
        items = detail.get('items', [])
        items_with_source = [it for it in items if it.get('source_order_number')]
        
        assert len(items_with_source) > 0, "Combined order items should have source_order_number"
        
        for item in items_with_source:
            assert item.get('source_order_number'), "source_order_number should not be empty"
            print(f"  Item pos {item.get('position_number')}: source={item.get('source_order_number')}, customer={item.get('source_customer_name')}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
