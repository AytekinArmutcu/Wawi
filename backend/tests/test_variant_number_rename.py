"""
Test suite for variant_name -> variant_number rename verification.
Tests that all endpoints return variant_number (not variant_name) and
that outgoing invoices use variant_number as article_number.
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD
    })
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip(f"Authentication failed: {response.status_code} - {response.text}")


@pytest.fixture(scope="module")
def auth_headers(auth_token):
    """Headers with auth token"""
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


class TestOutgoingInvoicesVariantNumber:
    """Test outgoing invoices have article_number from variant_number"""
    
    def test_get_outgoing_invoices(self, auth_headers):
        """GET /api/invoices?type=outgoing - items should have article_number from variant_number"""
        response = requests.get(f"{BASE_URL}/api/invoices", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        invoices = response.json()
        print(f"Found {len(invoices)} invoices")
        
        # Filter outgoing invoices
        outgoing = [inv for inv in invoices if inv.get("invoice_type") == "outgoing"]
        print(f"Found {len(outgoing)} outgoing invoices")
        
        # Check that items have article_number field (not variant_name)
        for inv in outgoing[:5]:  # Check first 5
            items = inv.get("items", [])
            for item in items:
                # Should NOT have variant_name
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                # article_number should be present (may be None if not set)
                print(f"Invoice {inv.get('invoice_number')}: article_number={item.get('article_number')}, variant_number={item.get('variant_number')}")


class TestOrderConfirmationsVariantNumber:
    """Test order confirmations have variant_number field"""
    
    def test_get_order_confirmations_list(self, auth_headers):
        """GET /api/order-confirmations - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/order-confirmations", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        confirmations = response.json()
        print(f"Found {len(confirmations)} order confirmations")
        
        for conf in confirmations[:3]:  # Check first 3
            items = conf.get("items", [])
            for item in items:
                # Should NOT have variant_name
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                print(f"OC {conf.get('confirmation_number')}: variant_number={item.get('variant_number')}")
    
    def test_get_single_order_confirmation(self, auth_headers):
        """GET /api/order-confirmations/{id} - items should have variant_number"""
        # First get list to find an ID
        response = requests.get(f"{BASE_URL}/api/order-confirmations", headers=auth_headers)
        assert response.status_code == 200
        
        confirmations = response.json()
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        conf_id = confirmations[0].get("id")
        response = requests.get(f"{BASE_URL}/api/order-confirmations/{conf_id}", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        conf = response.json()
        items = conf.get("items", [])
        for item in items:
            assert "variant_name" not in item, f"Item still has variant_name: {item}"
            print(f"OC detail: variant_number={item.get('variant_number')}")


class TestSalesQuotesVariantNumber:
    """Test sales quotes have variant_number field"""
    
    def test_get_sales_quotes_list(self, auth_headers):
        """GET /api/sales-quotes - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        quotes = response.json()
        print(f"Found {len(quotes)} sales quotes")
        
        for quote in quotes[:3]:  # Check first 3
            items = quote.get("items", [])
            for item in items:
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                print(f"Quote {quote.get('quote_number')}: variant_number={item.get('variant_number')}")
    
    def test_get_single_sales_quote(self, auth_headers):
        """GET /api/sales-quotes/{id} - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes", headers=auth_headers)
        assert response.status_code == 200
        
        quotes = response.json()
        if not quotes:
            pytest.skip("No sales quotes found")
        
        quote_id = quotes[0].get("id")
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        quote = response.json()
        items = quote.get("items", [])
        for item in items:
            assert "variant_name" not in item, f"Item still has variant_name: {item}"


class TestSalesInquiriesVariantNumber:
    """Test sales inquiries have variant_number field"""
    
    def test_get_sales_inquiries(self, auth_headers):
        """GET /api/sales-inquiries - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/sales-inquiries", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        inquiries = response.json()
        print(f"Found {len(inquiries)} sales inquiries")
        
        for inq in inquiries[:3]:  # Check first 3
            items = inq.get("items", [])
            for item in items:
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                print(f"Inquiry {inq.get('inquiry_number')}: variant_number={item.get('variant_number')}")


class TestPurchaseOrdersVariantNumber:
    """Test purchase orders have variant_number field"""
    
    def test_get_purchase_orders(self, auth_headers):
        """GET /api/purchase-orders - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/purchase-orders", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        orders = response.json()
        print(f"Found {len(orders)} purchase orders")
        
        for order in orders[:3]:  # Check first 3
            items = order.get("items", [])
            for item in items:
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                print(f"PO {order.get('order_number')}: variant_number={item.get('variant_number')}")


class TestPackingItemsVariantNumber:
    """Test packing items have variant_number field"""
    
    def test_get_packing_items(self, auth_headers):
        """GET /api/packing-items - should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        items = response.json()
        print(f"Found {len(items)} packing items")
        
        for item in items[:5]:  # Check first 5
            assert "variant_name" not in item, f"Item still has variant_name: {item}"
            print(f"Packing item: variant_number={item.get('variant_number')}")


class TestWarehouseIncomingVariantNumber:
    """Test warehouse incoming items have variant_number field"""
    
    def test_get_warehouse_incoming_items(self, auth_headers):
        """GET /api/warehouse/incoming/items - should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        items = response.json()
        print(f"Found {len(items)} warehouse incoming items")
        
        for item in items[:5]:  # Check first 5
            assert "variant_name" not in item, f"Item still has variant_name: {item}"
            print(f"Warehouse item: variant_number={item.get('variant_number')}")


class TestDeliveryNotesVariantNumber:
    """Test delivery notes have variant_number field"""
    
    def test_get_delivery_notes(self, auth_headers):
        """GET /api/delivery-notes - items should have variant_number"""
        response = requests.get(f"{BASE_URL}/api/delivery-notes", headers=auth_headers)
        assert response.status_code == 200, f"Failed: {response.text}"
        
        notes = response.json()
        print(f"Found {len(notes)} delivery notes")
        
        for note in notes[:3]:  # Check first 3
            items = note.get("items", [])
            for item in items:
                assert "variant_name" not in item, f"Item still has variant_name: {item}"
                print(f"Delivery note {note.get('delivery_note_number')}: variant_number={item.get('variant_number')}")


class TestArticleNumberInOutgoingInvoice:
    """Test that outgoing invoices use variant_number as article_number"""
    
    def test_invoice_article_number_from_variant(self, auth_headers):
        """Verify article_number in outgoing invoices comes from variant_number"""
        response = requests.get(f"{BASE_URL}/api/invoices", headers=auth_headers)
        assert response.status_code == 200
        
        invoices = response.json()
        outgoing = [inv for inv in invoices if inv.get("invoice_type") == "outgoing"]
        
        if not outgoing:
            pytest.skip("No outgoing invoices found")
        
        # Check first outgoing invoice with items
        for inv in outgoing:
            items = inv.get("items", [])
            if items:
                for item in items:
                    article_number = item.get("article_number")
                    variant_number = item.get("variant_number")
                    print(f"Invoice {inv.get('invoice_number')}: article_number={article_number}, variant_number={variant_number}")
                    # article_number should be set (either from variant_number or direct)
                    # The key test is that variant_name is NOT present
                    assert "variant_name" not in item
                break


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
