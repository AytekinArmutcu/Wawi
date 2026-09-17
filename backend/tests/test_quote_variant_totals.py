"""
Tests for quote variant total calculation and purchase order EK-based totals.

Bug fixes tested:
1. Purchase order total_price per item uses EK (purchase_price_per_1000) not VK
2. Sales quote total sums only selected variant (after approval) or basis variant (before approval)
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
    """Shared requests session with auth"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestPurchaseOrderEKTotals:
    """Test that purchase order totals are calculated using EK (purchase_price_per_1000)"""
    
    def test_purchase_order_total_uses_ek(self, api_client):
        """BEST-2026-00001 should have total_amount=880.00 based on EK prices"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        
        orders = response.json()
        target_order = next((o for o in orders if 'BEST-2026-00001' in o.get('order_number', '')), None)
        
        assert target_order is not None, "Purchase order BEST-2026-00001 not found"
        
        # Verify total_amount is 880.00 (based on EK)
        assert target_order['total_amount'] == 880.0, f"Expected 880.0, got {target_order['total_amount']}"
        
        # Verify individual item totals
        items = target_order.get('items', [])
        assert len(items) == 2, f"Expected 2 items, got {len(items)}"
        
        # Item 1: Headerbeutel - qty=20000, ek=29.0 -> total=580.0
        item1 = items[0]
        assert item1['article_name'] == 'Headerbeutel'
        assert item1['quantity'] == 20000
        assert item1['purchase_price_per_1000'] == 29.0
        assert item1['total_price'] == 580.0, f"Expected 580.0, got {item1['total_price']}"
        
        # Item 2: Flachbeutel - qty=10000, ek=30.0 -> total=300.0
        item2 = items[1]
        assert item2['article_name'] == 'Flachbeutel'
        assert item2['quantity'] == 10000
        assert item2['purchase_price_per_1000'] == 30.0
        assert item2['total_price'] == 300.0, f"Expected 300.0, got {item2['total_price']}"


class TestSalesQuoteVariantTotals:
    """Test that sales quote totals use only selected variant (not sum of all)"""
    
    def test_ordered_quote_uses_selected_variant_only(self, api_client):
        """ANG-2026-00001 (status=ordered) should sum only selected variants"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        
        quotes = response.json()
        target_quote = next((q for q in quotes if 'ANG-2026-00001' in q.get('quote_number', '')), None)
        
        assert target_quote is not None, "Sales quote ANG-2026-00001 not found"
        assert target_quote['status'] == 'ordered', f"Expected status 'ordered', got {target_quote['status']}"
        
        # Expected calculation:
        # Item 1: selected_quantity=20000, variant qty=20000 has vk=59.53 -> 20000*59.53/1000 = 1190.6
        # Item 2: selected_quantity=10000, variant qty=10000 has vk=78.75 -> 10000*78.75/1000 = 787.5
        # Subtotal: 1190.6 + 787.5 = 1978.1
        # Tax (19%): 375.84
        # Total: 2353.94
        
        assert abs(target_quote['subtotal'] - 1978.1) < 0.01, f"Expected subtotal ~1978.1, got {target_quote['subtotal']}"
        assert abs(target_quote['tax_amount'] - 375.84) < 0.01, f"Expected tax ~375.84, got {target_quote['tax_amount']}"
        assert abs(target_quote['total_amount'] - 2353.94) < 0.01, f"Expected total ~2353.94, got {target_quote['total_amount']}"
    
    def test_quote_detail_endpoint_returns_correct_totals(self, api_client):
        """GET /sales-quotes/{id} should return correct totals"""
        # First get the quote ID
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        
        quotes = response.json()
        target_quote = next((q for q in quotes if 'ANG-2026-00001' in q.get('quote_number', '')), None)
        assert target_quote is not None
        
        quote_id = target_quote['id']
        
        # Get quote detail
        detail_response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        assert detail_response.status_code == 200
        
        quote_detail = detail_response.json()
        
        # Verify totals match
        assert abs(quote_detail['subtotal'] - 1978.1) < 0.01
        assert abs(quote_detail['total_amount'] - 2353.94) < 0.01
        
        # Verify items have correct structure
        items = quote_detail.get('items', [])
        assert len(items) == 2
        
        # Item 1 should have selected_quantity=20000
        item1 = items[0]
        assert item1['selected_quantity'] == 20000
        assert len(item1.get('variants', [])) == 2  # Has 2 variants
        
        # Item 2 should have selected_quantity=10000
        item2 = items[1]
        assert item2['selected_quantity'] == 10000
        assert len(item2.get('variants', [])) == 2  # Has 2 variants


class TestPurchaseOrderDetailEK:
    """Test purchase order detail page shows correct EK-based totals"""
    
    def test_purchase_order_detail_uses_ek(self, api_client):
        """GET /purchase-orders/{id} should show EK-based totals"""
        # First get the order ID
        response = api_client.get(f"{BASE_URL}/api/purchase-orders")
        assert response.status_code == 200
        
        orders = response.json()
        target_order = next((o for o in orders if 'BEST-2026-00001' in o.get('order_number', '')), None)
        assert target_order is not None
        
        order_id = target_order['id']
        
        # Get order detail
        detail_response = api_client.get(f"{BASE_URL}/api/purchase-orders/{order_id}")
        assert detail_response.status_code == 200
        
        order_detail = detail_response.json()
        
        # Verify total_amount
        assert order_detail['total_amount'] == 880.0
        
        # Verify items
        items = order_detail.get('items', [])
        for item in items:
            # Each item's total_price should be qty * ek / 1000
            qty = item.get('quantity', 0)
            ek = item.get('purchase_price_per_1000', 0)
            expected_total = qty * ek / 1000
            assert abs(item['total_price'] - expected_total) < 0.01, \
                f"Item {item['article_name']}: expected {expected_total}, got {item['total_price']}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
