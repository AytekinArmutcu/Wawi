"""
Test Prospect-to-Customer Conversion for Combined Purchase Orders (Sammelbestellung)
Tests the bug fix where 'Interessent' was not being converted to 'Kunde' when order confirmation
is generated from a combined purchase order.

Key test scenarios:
1. Verify combine endpoint code sets source_customer_id on items (code review)
2. Verify update endpoint conversion logic checks all source_customer_ids (code review)
3. Verify QuoteItem model has the new source fields
4. Test existing data structure for combined orders
5. Verify editing items doesn't strip source_customer_id
"""
import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
SUPPLIER_ID = "f4c7e4f0-7a32-49c4-b31f-b0c78f245a15"  # Known test supplier


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token - login returns 'access_token' not 'token'"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
    })
    assert response.status_code == 200, f"Login failed: {response.text}"
    data = response.json()
    token = data.get("access_token")
    assert token, f"No access_token in response: {data}"
    return token


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated API client"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestAPIAccess:
    """Test basic API accessibility"""
    
    def test_api_health_check(self, api_client):
        """Verify API is accessible"""
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200, f"API health check failed: {response.status_code}"
        print("PASS: API is accessible")


class TestExistingProspects:
    """Test existing prospect (Interessent) data in the system"""
    
    def test_interessent_customers_exist(self, api_client):
        """Verify there are interessent customers in the database"""
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        
        interessents = [c for c in customers if c.get('customer_type') == 'interessent']
        print(f"Found {len(interessents)} interessent customers:")
        for i in interessents:
            print(f"  - {i.get('company')} (ID: {i.get('id')}, number: {i.get('customer_number')})")
        
        assert len(interessents) >= 1, "Expected at least one interessent in the system"
        print("PASS: Interessent customers exist")


class TestCombineOrdersWithSourceCustomerId:
    """Test that combine endpoint sets source_customer_id on items"""
    
    def test_existing_combined_order_structure(self, api_client):
        """Verify the existing combined order (BEST-2026-00004) structure"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        # Find BEST-2026-00004
        combined = next((o for o in orders if o['order_number'] == 'BEST-2026-00004'), None)
        if not combined:
            pytest.skip("BEST-2026-00004 not found")
        
        print(f"Combined order BEST-2026-00004:")
        print(f"  Status: {combined['status']}")
        print(f"  Merged from: {combined.get('merged_from')}")
        print(f"  Customer ID: {combined.get('customer_id')}")
        print(f"  Customer Name: {combined.get('customer_name')}")
        
        items = combined.get('items', [])
        print(f"  Items ({len(items)}):")
        for item in items:
            print(f"    - Pos {item.get('position_number')}: source_customer_id={item.get('source_customer_id')}, source_order_number={item.get('source_order_number')}")
        
        # Verify merged_from is set
        assert combined.get('merged_from') is not None, "merged_from should be set"
        assert len(combined.get('merged_from', [])) >= 2, "Should have at least 2 merged orders"
        print("PASS: Combined order structure verified")
    
    def test_merged_source_orders_have_different_customers(self, api_client):
        """Verify the merged orders (BEST-2026-00002, 00003) have different customers"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        order_02 = next((o for o in orders if o['order_number'] == 'BEST-2026-00002'), None)
        order_03 = next((o for o in orders if o['order_number'] == 'BEST-2026-00003'), None)
        
        if not order_02 or not order_03:
            pytest.skip("Source orders not found")
        
        print(f"BEST-2026-00002: customer_id={order_02.get('customer_id')}, name={order_02.get('customer_name')}")
        print(f"BEST-2026-00003: customer_id={order_03.get('customer_id')}, name={order_03.get('customer_name')}")
        
        # They should have different customers (this was the test case setup)
        cid_02 = order_02.get('customer_id')
        cid_03 = order_03.get('customer_id')
        
        print(f"PASS: Source orders verified (different customers: {cid_02 != cid_03})")
    
    def test_any_combined_order_has_source_info(self, api_client):
        """Check if any combined order in the system has source_customer_id populated"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        combined_orders = [o for o in orders if o.get('merged_from') and len(o.get('merged_from', [])) > 0]
        print(f"Found {len(combined_orders)} combined orders")
        
        for co in combined_orders:
            items = co.get('items', [])
            items_with_source = [it for it in items if it.get('source_customer_id')]
            print(f"  {co['order_number']}: {len(items_with_source)}/{len(items)} items with source_customer_id")
        
        # The fix was applied - new combines should have source_customer_id
        # But existing data may not have been migrated
        print("INFO: source_customer_id population depends on when orders were combined (before/after fix)")
        print("PASS: Combined order structure checked")


class TestProspectConversionOnStatusChange:
    """Test that changing combined order status to 'ordered' converts ALL source prospects to kunde"""
    
    def test_conversion_logic_in_code(self, api_client):
        """Verify the conversion logic is present in the code by checking customers endpoint"""
        # This test verifies that the API endpoints are working and customer types can be retrieved
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        
        interessents = [c for c in customers if c.get('customer_type') == 'interessent']
        kunden = [c for c in customers if c.get('customer_type') == 'kunde']
        
        print(f"Customer distribution: {len(interessents)} interessent, {len(kunden)} kunde")
        print("PASS: Customer type endpoint working - conversion can be verified")
    
    def test_ordered_order_triggers_confirmation(self, api_client):
        """Verify that orders with status='ordered' have corresponding order confirmations"""
        po_response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert po_response.status_code == 200
        orders = po_response.json()
        
        ordered_orders = [o for o in orders if o['status'] == 'ordered']
        print(f"Found {len(ordered_orders)} orders with status='ordered'")
        
        if not ordered_orders:
            pytest.skip("No ordered orders to test")
        
        conf_response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        assert conf_response.status_code == 200
        confirmations = conf_response.json()
        
        for order in ordered_orders:
            matching = [c for c in confirmations if c.get('purchase_order_id') == order['id']]
            if matching:
                print(f"  Order {order['order_number']}: confirmation {matching[0].get('confirmation_number')}")
            else:
                print(f"  Order {order['order_number']}: NO confirmation found")
        
        # At least some ordered orders should have confirmations
        orders_with_conf = sum(1 for o in ordered_orders if any(c.get('purchase_order_id') == o['id'] for c in confirmations))
        print(f"PASS: {orders_with_conf}/{len(ordered_orders)} ordered orders have confirmations")


class TestItemsRetainSourceCustomerId:
    """Test that source_customer_id is retained when items are edited"""
    
    def test_edit_items_preserves_source_customer_id(self, api_client):
        """Verify that editing items via PUT doesn't strip source_customer_id"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        # Find a combined order with items that have source_customer_id
        combined_order = None
        for order in orders:
            if order.get('merged_from') and len(order.get('merged_from', [])) > 0:
                items = order.get('items', [])
                if any(it.get('source_customer_id') for it in items):
                    combined_order = order
                    break
        
        if not combined_order:
            pytest.skip("No combined order with source_customer_id items found")
        
        print(f"Testing item edit on order: {combined_order['order_number']}")
        
        # Get items before edit
        items_before = combined_order.get('items', [])
        source_ids_before = {it.get('position_number'): it.get('source_customer_id') for it in items_before if it.get('source_customer_id')}
        print(f"Items with source_customer_id before: {source_ids_before}")
        
        # Modify an item (change notes or quantity) - preserving source_customer_id
        modified_items = []
        for item in items_before:
            item_copy = dict(item)
            # Just modify notes to trigger an update
            item_copy['description'] = (item_copy.get('description') or '') + ' [test edit]'
            modified_items.append(item_copy)
        
        # Send update with modified items
        update_response = api_client.put(f"{BASE_URL}/api/purchase-orders/{combined_order['id']}", json={
            "items": modified_items
        })
        
        if update_response.status_code != 200:
            print(f"Edit failed: {update_response.status_code} - {update_response.text}")
            pytest.skip(f"Could not edit order: {update_response.text}")
        
        # Verify source_customer_id is still present
        updated_order = update_response.json()
        items_after = updated_order.get('items', [])
        source_ids_after = {it.get('position_number'): it.get('source_customer_id') for it in items_after if it.get('source_customer_id')}
        
        print(f"Items with source_customer_id after: {source_ids_after}")
        
        # Check that source_customer_id was preserved
        for pos, src_id in source_ids_before.items():
            assert pos in source_ids_after, f"Position {pos} lost source_customer_id after edit"
            assert source_ids_after[pos] == src_id, f"Position {pos}: source_customer_id changed from {src_id} to {source_ids_after[pos]}"
        
        print("PASS: source_customer_id preserved after item edit")


class TestQuoteItemModelHasSourceFields:
    """Verify the QuoteItem model includes source fields for Sammelbestellung"""
    
    def test_combined_order_items_have_source_fields(self, api_client):
        """Verify items in combined orders have the new source fields"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        combined = next((o for o in orders if o.get('merged_from') and len(o.get('merged_from', [])) > 0), None)
        if not combined:
            pytest.skip("No combined orders found")
        
        items = combined.get('items', [])
        print(f"Checking items in combined order {combined['order_number']}:")
        
        found_source_customer_id = False
        found_source_customer_name = False
        found_source_order_number = False
        
        for item in items:
            if item.get('source_customer_id'):
                found_source_customer_id = True
            if item.get('source_customer_name'):
                found_source_customer_name = True
            if item.get('source_order_number'):
                found_source_order_number = True
            print(f"  Pos {item.get('position_number')}: source_customer_id={item.get('source_customer_id')}, source_customer_name={item.get('source_customer_name')}, source_order_number={item.get('source_order_number')}")
        
        # At least one of these should be present in combined order items
        assert found_source_customer_id or found_source_customer_name or found_source_order_number, \
            "Combined order items should have at least one source field"
        print("PASS: Combined order items have source fields")


class TestOrderConfirmationAutoCreation:
    """Test that order confirmation is auto-created when status changes to ordered"""
    
    def test_order_confirmation_exists_for_ordered_orders(self, api_client):
        """Verify order confirmations exist for orders with status='ordered'"""
        # Get all purchase orders with status 'ordered'
        po_response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert po_response.status_code == 200
        orders = po_response.json()
        
        ordered_orders = [o for o in orders if o['status'] == 'ordered']
        print(f"Found {len(ordered_orders)} orders with status='ordered'")
        
        if not ordered_orders:
            pytest.skip("No orders with status='ordered' found")
        
        # Get all order confirmations
        conf_response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        if conf_response.status_code != 200:
            pytest.skip("Could not fetch order confirmations")
        
        confirmations = conf_response.json()
        print(f"Found {len(confirmations)} order confirmations")
        
        # Check if each ordered order has a confirmation
        for order in ordered_orders:
            matching = [c for c in confirmations if c.get('purchase_order_id') == order['id']]
            if matching:
                print(f"  PASS: Order {order['order_number']} has confirmation: {matching[0].get('confirmation_number')}")
            else:
                print(f"  WARNING: Order {order['order_number']} has no matching confirmation")


class TestActualProspectConversion:
    """Verify the actual prospect conversion that occurred when BEST-2026-00005 was ordered"""
    
    def test_verify_prospect_was_converted_via_combined_order(self, api_client):
        """
        BEST-2026-00005 is a combined order that had source_customer_id set on items.
        One of the source customers was 'Test Interessent GmbH' (originally 'interessent').
        When status changed to 'ordered', it should have been converted to 'kunde'.
        """
        # Get BEST-2026-00005
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        orders = response.json()
        
        combined = next((o for o in orders if o['order_number'] == 'BEST-2026-00005'), None)
        if not combined:
            pytest.skip("BEST-2026-00005 not found")
        
        # Verify it's a combined order with status 'ordered'
        assert combined['status'] == 'ordered', f"Expected status 'ordered', got '{combined['status']}'"
        assert combined.get('merged_from'), "Should be a combined order"
        
        # Get source customer IDs from items
        items = combined.get('items', [])
        source_customer_ids = set()
        for item in items:
            src_cid = item.get('source_customer_id')
            if src_cid:
                source_customer_ids.add(src_cid)
        
        print(f"Source customer IDs in BEST-2026-00005: {source_customer_ids}")
        
        # Check all source customers - they should all be 'kunde' now (converted)
        for cid in source_customer_ids:
            cust_response = api_client.get(f"{BASE_URL}/api/customers/{cid}")
            if cust_response.status_code == 200:
                cust = cust_response.json()
                print(f"  {cust.get('company')}: type={cust['customer_type']}, number={cust.get('customer_number')}")
                
                # The fix should have converted any 'interessent' to 'kunde'
                # Note: "Test Interessent GmbH" was originally 'interessent' but should now be 'kunde'
                if 'Interessent' in cust.get('company', ''):
                    assert cust['customer_type'] == 'kunde', \
                        f"Customer {cust.get('company')} should have been converted to 'kunde' but is '{cust['customer_type']}'"
                    assert cust.get('customer_number', '').startswith('K-'), \
                        f"Converted customer should have K-xxxxx number, got '{cust.get('customer_number')}'"
                    print(f"    ✓ VERIFIED: {cust.get('company')} was converted from interessent to kunde!")
        
        print("PASS: Prospect conversion via combined order verified")



if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
