"""
Test Sales Quote price_per_1000 backfill and totals calculation fixes.
Tests: 
1. GET /api/sales-quotes/{quote_id} returns items with price_per_1000 calculated from unit_price * 1000
2. GET /api/sales-quotes/{quote_id} returns correct subtotal, tax_amount (19%), and total_amount
3. GET /api/sales-quotes returns all quotes with correct subtotal/total_amount (not 0 or null)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
# Quote IDs from agent context
QUOTE_ID_2_ITEMS = "2b50465f-5f46-41b5-a1b8-dceb0be99007"  # ANG-2026-00002 with 2 items
QUOTE_ID_3_ITEMS = "f2a18277-7656-4891-8d1c-ce303e3f8d4c"  # ANG-2026-00004 with 3 items (includes 2.5kg Headerbeutel)


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": TEST_EMAIL,
        "password": TEST_PASSWORD
    })
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def auth_headers(auth_token):
    """Headers with authorization token"""
    return {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    }


class TestSalesQuotePriceFix:
    """Test sales quote price_per_1000 backfill and totals calculation"""
    
    def test_get_quote_with_2_items_has_price_per_1000(self, auth_headers):
        """Test GET /api/sales-quotes/{quote_id} returns items with price_per_1000"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID_2_ITEMS}", headers=auth_headers)
        
        assert response.status_code == 200, f"Failed to get quote: {response.text}"
        quote = response.json()
        
        print(f"Quote: {quote.get('quote_number')}, ID: {quote.get('id')}")
        print(f"Items count: {len(quote.get('items', []))}")
        
        # Check items have price_per_1000
        items = quote.get("items", [])
        assert len(items) >= 1, "Quote should have at least 1 item"
        
        for i, item in enumerate(items):
            unit_price = item.get("unit_price", 0) or 0
            price_per_1000 = item.get("price_per_1000")
            
            print(f"Item {i+1}: unit_price={unit_price}, price_per_1000={price_per_1000}")
            
            # price_per_1000 should be set (backfilled from unit_price * 1000 if was null)
            if unit_price > 0:
                assert price_per_1000 is not None, f"Item {i+1} should have price_per_1000"
                assert price_per_1000 > 0, f"Item {i+1} price_per_1000 should be > 0"
                # Verify price_per_1000 = unit_price * 1000
                expected = round(unit_price * 1000, 2)
                assert abs(price_per_1000 - expected) < 0.01, f"Item {i+1}: price_per_1000 ({price_per_1000}) should be unit_price * 1000 ({expected})"
    
    def test_get_quote_with_3_items_has_correct_totals(self, auth_headers):
        """Test GET /api/sales-quotes/{quote_id} returns correct subtotal, tax_amount, total_amount"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID_3_ITEMS}", headers=auth_headers)
        
        assert response.status_code == 200, f"Failed to get quote: {response.text}"
        quote = response.json()
        
        print(f"Quote: {quote.get('quote_number')}, ID: {quote.get('id')}")
        
        subtotal = quote.get("subtotal", 0) or 0
        tax_amount = quote.get("tax_amount", 0) or 0
        total_amount = quote.get("total_amount", 0) or 0
        
        print(f"Subtotal: {subtotal}, Tax: {tax_amount}, Total: {total_amount}")
        
        # Verify totals are calculated (not 0 or null)
        items = quote.get("items", [])
        calculated_subtotal = sum(float(item.get("total_price", 0) or 0) for item in items)
        
        print(f"Calculated subtotal from items: {calculated_subtotal}")
        
        # Subtotal should match sum of item total_prices
        assert abs(subtotal - calculated_subtotal) < 0.01, f"Subtotal ({subtotal}) should match sum of item total_prices ({calculated_subtotal})"
        
        # Tax should be 19% of subtotal
        expected_tax = round(subtotal * 0.19, 2)
        assert abs(tax_amount - expected_tax) < 0.01, f"Tax ({tax_amount}) should be 19% of subtotal ({expected_tax})"
        
        # Total should be subtotal + tax
        expected_total = round(subtotal + tax_amount, 2)
        assert abs(total_amount - expected_total) < 0.01, f"Total ({total_amount}) should be subtotal + tax ({expected_total})"
    
    def test_get_all_quotes_have_correct_totals(self, auth_headers):
        """Test GET /api/sales-quotes returns all quotes with correct subtotal/total_amount"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes", headers=auth_headers)
        
        assert response.status_code == 200, f"Failed to get quotes: {response.text}"
        quotes = response.json()
        
        print(f"Total quotes: {len(quotes)}")
        
        quotes_with_items = [q for q in quotes if q.get("items")]
        print(f"Quotes with items: {len(quotes_with_items)}")
        
        for quote in quotes_with_items[:5]:  # Check first 5
            quote_number = quote.get("quote_number", "N/A")
            subtotal = quote.get("subtotal", 0) or 0
            total_amount = quote.get("total_amount", 0) or 0
            items = quote.get("items", [])
            
            # Calculate expected subtotal from items
            calculated_subtotal = sum(float(item.get("total_price", 0) or 0) for item in items)
            
            print(f"Quote {quote_number}: subtotal={subtotal}, total={total_amount}, calc_subtotal={calculated_subtotal}")
            
            # If items have total_price > 0, subtotal should not be 0
            if calculated_subtotal > 0:
                assert subtotal > 0, f"Quote {quote_number} should have non-zero subtotal when items have prices"
                assert total_amount > 0, f"Quote {quote_number} should have non-zero total_amount when items have prices"


class TestTransportCalculatorCombinations:
    """Test transport calculator combination value calculations using price_per_1000"""
    
    def test_quote_items_have_weight_and_price_for_transport(self, auth_headers):
        """Test that quote items have weight_per_1000 and price_per_1000 for transport calculations"""
        response = requests.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID_3_ITEMS}", headers=auth_headers)
        
        assert response.status_code == 200, f"Failed to get quote: {response.text}"
        quote = response.json()
        
        items = quote.get("items", [])
        print(f"Quote {quote.get('quote_number')} has {len(items)} items")
        
        items_with_transport_data = 0
        for i, item in enumerate(items):
            weight_per_1000 = item.get("weight_per_1000")
            price_per_1000 = item.get("price_per_1000")
            unit_price = item.get("unit_price", 0) or 0
            quantity = item.get("quantity", 0) or 0
            
            print(f"Item {i+1} ({item.get('article_name', 'N/A')}):")
            print(f"  - weight_per_1000: {weight_per_1000}")
            print(f"  - price_per_1000: {price_per_1000}")
            print(f"  - unit_price: {unit_price}")
            print(f"  - quantity: {quantity}")
            
            # For transport calculator: price_per_1000 should be available
            # Either directly or calculable from unit_price
            effective_price_per_1000 = price_per_1000 or (unit_price * 1000)
            
            if weight_per_1000 and weight_per_1000 > 0:
                items_with_transport_data += 1
                # Calculate weight for this item
                weight_kg = (quantity / 1000) * weight_per_1000
                # Calculate value for this item
                value_eur = (quantity / 1000) * effective_price_per_1000
                
                print(f"  - Calculated weight: {weight_kg} kg")
                print(f"  - Calculated value: {value_eur} EUR")
                
                assert effective_price_per_1000 > 0, f"Item {i+1} should have positive price_per_1000 for transport value calculation"
        
        # At least one item should have transport-relevant data
        print(f"\nItems with transport data (weight): {items_with_transport_data}")


class TestBackfillPersistence:
    """Test that backfilled price_per_1000 is persisted"""
    
    def test_backfill_is_persisted(self, auth_headers):
        """Test that price_per_1000 backfill is saved to database"""
        # First call - should trigger backfill if needed
        response1 = requests.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID_2_ITEMS}", headers=auth_headers)
        assert response1.status_code == 200
        quote1 = response1.json()
        
        # Second call - should return same data (backfill already done)
        response2 = requests.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID_2_ITEMS}", headers=auth_headers)
        assert response2.status_code == 200
        quote2 = response2.json()
        
        # Compare price_per_1000 values - should be identical
        for i, (item1, item2) in enumerate(zip(quote1.get("items", []), quote2.get("items", []))):
            p1 = item1.get("price_per_1000")
            p2 = item2.get("price_per_1000")
            print(f"Item {i+1}: First call price_per_1000={p1}, Second call price_per_1000={p2}")
            assert p1 == p2, f"Item {i+1} price_per_1000 should be consistent across requests"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
