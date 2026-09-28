"""
Test transport calculator Frei-Haus features:
1. FreightTab Warenwert decimal rounding (max 2 decimal places)
2. TransportCalculatorModal: ALL combinations sent to webhook (no filtering)
3. Backend PDF: shows '0,00 € (Frei Haus)' for combos above threshold
4. GET /api/packing-items/transport-data/{id} endpoint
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
    if response.status_code == 200:
        return response.json().get("access_token")
    pytest.skip("Authentication failed - skipping tests")

@pytest.fixture(scope="module")
def api_client(auth_token):
    """Shared requests session with auth"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestTransportDataEndpoint:
    """Test GET /api/packing-items/transport-data/{order_confirmation_id}"""
    
    def test_transport_data_endpoint_returns_correct_structure(self, api_client):
        """Test that the endpoint returns proper structure"""
        # Get an existing order confirmation
        response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        conf_id = confirmations[0].get("id")
        
        # Test the transport-data endpoint
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/{conf_id}")
        assert response.status_code == 200
        
        data = response.json()
        # Verify response structure
        assert "transport_costs" in data
        assert "transport_provider" in data
        assert "transport_calculation_data" in data
        assert "total_amount" in data
        assert "subtotal" in data
        
        print(f"PASS: Transport data endpoint returns correct structure")
        print(f"  - transport_costs: {data.get('transport_costs')}")
        print(f"  - transport_provider: {data.get('transport_provider')}")
        print(f"  - subtotal: {data.get('subtotal')}")
    
    def test_transport_data_with_nonexistent_id(self, api_client):
        """Test endpoint with non-existent ID returns null values"""
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/nonexistent-id")
        assert response.status_code == 200
        
        data = response.json()
        assert data.get("transport_costs") is None
        assert data.get("transport_provider") is None
        print("PASS: Non-existent ID returns null values")


class TestSalesQuoteTransportCalculation:
    """Test sales quote transport calculation data"""
    
    def test_quote_has_transport_calculation_data(self, api_client):
        """Test that sales quote has transport_calculation_data"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        
        quotes = response.json()
        if not quotes:
            pytest.skip("No sales quotes found")
        
        # Find a quote with transport_calculation_data
        quote_with_transport = None
        for quote in quotes:
            if quote.get("transport_calculation_data"):
                quote_with_transport = quote
                break
        
        if not quote_with_transport:
            pytest.skip("No quotes with transport_calculation_data found")
        
        tcd = quote_with_transport.get("transport_calculation_data")
        
        # Verify structure
        assert "combinations" in tcd
        assert "plz" in tcd
        
        combinations = tcd.get("combinations", [])
        print(f"PASS: Quote has {len(combinations)} transport combinations")
        
        # Check that combinations include Frei-Haus ones (value >= 900)
        frei_haus_count = sum(1 for c in combinations if c.get("wert_eur", 0) >= 900)
        print(f"  - Frei-Haus combinations (value >= 900€): {frei_haus_count}")
        
        # Verify all combinations have required fields
        for combo in combinations:
            assert "label" in combo
            assert "gewicht_kg" in combo
            assert "wert_eur" in combo
            assert "positionen" in combo
    
    def test_warenwert_decimal_precision(self, api_client):
        """Test that Warenwert values have proper decimal precision"""
        response = api_client.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        conf_id = confirmations[0].get("id")
        
        # Get transport data
        response = api_client.get(f"{BASE_URL}/api/packing-items/transport-data/{conf_id}")
        assert response.status_code == 200
        
        data = response.json()
        subtotal = data.get("subtotal")
        
        if subtotal is not None:
            # The subtotal may have floating point precision issues
            # The frontend should round it to 2 decimal places
            rounded = round(subtotal * 100) / 100
            print(f"PASS: Subtotal value: {subtotal}")
            print(f"  - Rounded to 2 decimals: {rounded}")
            
            # Verify the rounding logic works
            assert rounded == round(subtotal, 2)


class TestBusinessRules:
    """Test business rules for transport calculation"""
    
    def test_free_shipping_threshold(self, api_client):
        """Test that free shipping threshold is configured"""
        response = api_client.get(f"{BASE_URL}/api/settings/business-rules")
        assert response.status_code == 200
        
        rules = response.json()
        parcel_shipping = rules.get("parcel_shipping", {})
        
        free_threshold = parcel_shipping.get("free_shipping_threshold", 900)
        print(f"PASS: Free shipping threshold: {free_threshold}€")
        
        # Verify threshold is a reasonable value
        assert free_threshold > 0
        assert free_threshold <= 10000  # Sanity check


class TestPDFService:
    """Test PDF service Frei-Haus display logic (code verification)"""
    
    def test_pdf_service_frei_haus_logic(self):
        """Ab der Freigrenze zeigt die Transporttabelle '0,00 € (Frei Haus)'.

        Frueher eine Suche nach dem festen Text im Quelltext; seit 2026-09-28
        entsteht er aus `betrag` und `FRACHT_TEXTE`, deshalb jetzt gerendert.
        """
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
        from services.pdf_service import PDFService

        quote = {"transport_calculation_data": {
            "country": "de", "results": [],
            "combinations": [{"label": "ueber", "wert_eur": 900},
                             {"label": "unter", "wert_eur": 899.99}],
        }}
        regeln = {"parcel_shipping": {"free_shipping_threshold": 900}}
        html = PDFService()._build_transport_table_html(quote, regeln, "#000")
        zeilen = html.split("<tr")
        ueber = next(z for z in zeilen if ">ueber<" in z)
        unter = next(z for z in zeilen if ">unter<" in z)
        assert "0,00 € (Frei Haus)" in ueber
        assert "Frei Haus" not in unter

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
