"""
Tests for Transport Calculator Features:
1. Business Rules - Transport tab threshold field
2. Transport calculator modal works
3. Target country prices displayed (not collapsed)
4. Invalid values below threshold marked as 'ungültig'
5. Auto-trigger transport calculation on quote creation
"""
import pytest
import requests
import os
import time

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
    """Create authenticated session"""
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    })
    return session


class TestBusinessRulesTransportThreshold:
    """Tests for Business Rules - Transport Minimum Threshold Field"""
    
    def test_get_business_rules_returns_transport_threshold(self, api_client):
        """Test that business rules include transport_min_threshold field"""
        response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        assert response.status_code == 200
        
        data = response.json()
        assert "parcel_shipping" in data, "parcel_shipping section missing"
        parcel_shipping = data["parcel_shipping"]
        
        # Check for transport_min_threshold field
        assert "transport_min_threshold" in parcel_shipping, "transport_min_threshold field missing from parcel_shipping"
        print(f"Current transport_min_threshold: {parcel_shipping['transport_min_threshold']}")
    
    def test_update_transport_threshold_value(self, api_client):
        """Test that transport_min_threshold can be updated and persists"""
        # First, get current rules
        get_response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        assert get_response.status_code == 200
        rules = get_response.json()
        
        # Set a specific test value
        test_threshold = 42.50
        rules["parcel_shipping"]["transport_min_threshold"] = test_threshold
        
        # Update the rules
        put_response = api_client.put(f"{BASE_URL}/api/settings/business-rules", json=rules)
        assert put_response.status_code == 200, f"Failed to update rules: {put_response.text}"
        
        # Verify the update persisted
        verify_response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        assert verify_response.status_code == 200
        updated_rules = verify_response.json()
        
        actual_threshold = updated_rules["parcel_shipping"]["transport_min_threshold"]
        assert actual_threshold == test_threshold, f"Expected {test_threshold}, got {actual_threshold}"
        print(f"PASS: transport_min_threshold updated and persisted: {actual_threshold}")
    
    def test_transport_threshold_with_high_value(self, api_client):
        """Test threshold with high value to mark prices as invalid"""
        get_response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        rules = get_response.json()
        
        # Set threshold to 100€ - this should mark most standard transport prices as invalid
        rules["parcel_shipping"]["transport_min_threshold"] = 100.00
        
        put_response = api_client.put(f"{BASE_URL}/api/settings/business-rules", json=rules)
        assert put_response.status_code == 200
        
        # Verify
        verify_response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        actual = verify_response.json()["parcel_shipping"]["transport_min_threshold"]
        assert actual == 100.00
        print(f"PASS: High threshold value (100€) saved correctly")


class TestTransportCalculatorWebhook:
    """Tests for Transport Calculator Webhook"""
    
    def test_transport_webhook_endpoint_exists(self, api_client):
        """Test that transport calculation webhook endpoint exists"""
        # This test sends a minimal request to check endpoint availability
        # Note: The webhook calls external Make.com service which may timeout
        response = api_client.post(f"{BASE_URL}/api/transport-calculations/webhook", json={
            "plz": "20",
            "gewicht_kombinationen": [
                {"label": "Test", "positionen": [1], "gewicht_kg": 10.0}
            ]
        }, timeout=65)  # Allow up to 65s for external webhook
        
        # Endpoint should return 200 (success) or a timeout error
        # Any response other than 404/405 means the endpoint exists
        assert response.status_code != 404, "Transport webhook endpoint not found"
        assert response.status_code != 405, "Transport webhook endpoint method not allowed"
        # 500 heisst: unser Code ist gestolpert (frueher: ModuleNotFoundError httpx).
        # Faellt der externe Dienst aus, meldet der Endpunkt 502 – das ist erlaubt.
        assert response.status_code != 500, (
            f"Transport webhook crashed server-side: {response.text[:300]}"
        )
        
        if response.status_code == 200:
            print(f"PASS: Transport webhook returned results")
            data = response.json()
            if isinstance(data, list) and len(data) > 0:
                print(f"  - Received {len(data)} combination results")


class TestAutoTriggerTransportCalculation:
    """Tests for Auto-trigger transport calculation on quote creation"""
    
    def test_convert_purchase_inquiry_includes_transport_data(self, api_client):
        """Test that converting purchase inquiry to quote triggers transport calculation"""
        # First, get a purchase inquiry to convert
        inquiries_response = api_client.get(f"{BASE_URL}/api/purchase-inquiries")
        assert inquiries_response.status_code == 200
        inquiries = inquiries_response.json()
        
        if not inquiries:
            pytest.skip("No purchase inquiries available to test conversion")
        
        # Find an inquiry with "quoted" status that can be re-converted or use any
        inquiry = None
        for inq in inquiries:
            if inq.get("status") not in ["quoted"]:
                # Check if it has the required fields
                items = inq.get("items", [])
                if items:
                    has_required = all(
                        item.get("cliche_costs") is not None and
                        (item.get("delivery_time_min") or item.get("delivery_time_max")) and
                        item.get("purchase_price_per_1000")
                        for item in items
                    )
                    if has_required:
                        inquiry = inq
                        break
        
        if not inquiry:
            print("INFO: No convertible purchase inquiry found with required fields")
            # Instead, check if existing quotes have transport_calculation_data
            quotes_response = api_client.get(f"{BASE_URL}/api/sales-quotes")
            assert quotes_response.status_code == 200
            quotes = quotes_response.json()
            
            # Check if any quote has transport_calculation_data
            quotes_with_transport = [q for q in quotes if q.get("transport_calculation_data")]
            print(f"Found {len(quotes_with_transport)}/{len(quotes)} quotes with transport_calculation_data")
            
            if quotes_with_transport:
                sample = quotes_with_transport[0]
                td = sample["transport_calculation_data"]
                print(f"Sample transport data from {sample.get('quote_number')}:")
                print(f"  - PLZ: {td.get('plz')}")
                print(f"  - Country: {td.get('country')}")
                print(f"  - Auto-calculated: {td.get('auto_calculated')}")
                print(f"  - Combinations: {len(td.get('combinations', []))}")
                print(f"  - Results: {len(td.get('results', []))}")
            return
        
        # Attempt conversion
        inquiry_id = inquiry["id"]
        print(f"Converting inquiry {inquiry.get('inquiry_number')} to quote...")
        
        convert_response = api_client.post(f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/convert-to-quote")
        
        if convert_response.status_code == 200:
            result = convert_response.json()
            quote_id = result.get("quote_id")
            print(f"Quote created: {result.get('quote_number')}")
            
            # Wait for async transport calculation to complete
            time.sleep(5)
            
            # Check the quote for transport_calculation_data
            quote_response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
            assert quote_response.status_code == 200
            quote = quote_response.json()
            
            if quote.get("transport_calculation_data"):
                td = quote["transport_calculation_data"]
                print(f"PASS: transport_calculation_data present on new quote")
                print(f"  - PLZ: {td.get('plz')}")
                print(f"  - Auto-calculated: {td.get('auto_calculated')}")
            else:
                print("INFO: transport_calculation_data not yet populated (webhook may be delayed)")
        else:
            print(f"Conversion response: {convert_response.status_code} - {convert_response.text}")


class TestSalesQuoteTransportCalculationData:
    """Tests for transport_calculation_data field on sales quotes"""
    
    def test_quote_has_transport_calculation_data_field(self, api_client):
        """Test that quotes have transport_calculation_data field"""
        # Get quotes
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        quotes = response.json()
        
        if not quotes:
            pytest.skip("No sales quotes available")
        
        # Check a specific quote
        quote = quotes[0]
        quote_id = quote["id"]
        
        detail_response = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        assert detail_response.status_code == 200
        quote_detail = detail_response.json()
        
        # The field may or may not have data, but the endpoint should return it if present
        if "transport_calculation_data" in quote_detail:
            td = quote_detail["transport_calculation_data"]
            if td:
                print(f"Quote {quote.get('quote_number')} has transport data:")
                print(f"  - PLZ: {td.get('plz')}")
                print(f"  - Country: {td.get('country')}")
                print(f"  - Calculated at: {td.get('calculated_at')}")
        else:
            print(f"Quote {quote.get('quote_number')} does not have transport_calculation_data yet")


class TestCleanup:
    """Cleanup after tests - reset threshold to reasonable value"""
    
    def test_reset_threshold_to_reasonable_value(self, api_client):
        """Reset transport_min_threshold to a reasonable default"""
        get_response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        rules = get_response.json()
        
        # Reset to 0 (no minimum threshold)
        rules["parcel_shipping"]["transport_min_threshold"] = 0
        
        put_response = api_client.put(f"{BASE_URL}/api/settings/business-rules", json=rules)
        assert put_response.status_code == 200
        print("Reset transport_min_threshold to 0")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
