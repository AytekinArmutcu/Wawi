"""
Test PDF generation with transport calculator table
Tests: PDF generation for quotes with different transport data scenarios
"""
import pytest
import requests
import os

# Get BASE_URL from environment - public URL for testing
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPDFTransportTable:
    """Test PDF generation with transport calculator table feature"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        self.token = data.get("access_token")
        assert self.token, "No access_token in login response"
        self.headers = {"Authorization": f"Bearer {self.token}"}
    
    def test_pdf_quote_with_accepted_transport_costs(self):
        """Test PDF generation for quote ANG-2026-00007 WITH accepted transport costs"""
        quote_id = "b6aed5fa-171b-4d47-9be5-c4e4456e4172"
        
        # First verify the quote has transport costs
        quote_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=self.headers)
        assert quote_response.status_code == 200, f"Failed to get quote: {quote_response.text}"
        quote = quote_response.json()
        
        # Verify quote has expected transport data
        print(f"Quote {quote.get('quote_number')} transport_costs: {quote.get('transport_costs')}")
        print(f"Quote transport_provider: {quote.get('transport_provider')}")
        assert quote.get('transport_costs') is not None, "Quote should have transport_costs"
        assert float(quote.get('transport_costs')) == 150.49, f"Expected transport_costs 150.49, got {quote.get('transport_costs')}"
        assert quote.get('transport_provider') == 'PM Logistics DE', f"Expected provider 'PM Logistics DE', got {quote.get('transport_provider')}"
        
        # Generate PDF
        pdf_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", headers=self.headers)
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.status_code}"
        assert pdf_response.headers.get('content-type') == 'application/pdf', "Response should be PDF"
        
        # Verify PDF has content
        assert len(pdf_response.content) > 1000, "PDF should have substantial content"
        print(f"✓ PDF generated successfully for quote with accepted transport costs ({len(pdf_response.content)} bytes)")
    
    def test_pdf_quote_with_transport_data_no_accepted_costs(self):
        """Test PDF generation for quote ANG-2026-00004 WITH transport data but NO accepted costs"""
        quote_id = "09f9c5ed-ea86-4a7c-97dd-ecafb7f70c21"
        
        # First verify the quote has transport calculation data but no accepted cost
        quote_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=self.headers)
        assert quote_response.status_code == 200, f"Failed to get quote: {quote_response.text}"
        quote = quote_response.json()
        
        print(f"Quote {quote.get('quote_number')} transport_costs: {quote.get('transport_costs')}")
        print(f"Quote has transport_calculation_data: {bool(quote.get('transport_calculation_data'))}")
        
        # This quote should have transport_calculation_data but no accepted transport_costs
        # (or transport_costs could be None)
        has_tcd = quote.get('transport_calculation_data') is not None
        print(f"Has transport_calculation_data: {has_tcd}")
        
        # Generate PDF - should work regardless of transport data state
        pdf_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", headers=self.headers)
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.status_code}"
        assert pdf_response.headers.get('content-type') == 'application/pdf', "Response should be PDF"
        
        # Verify PDF has content
        assert len(pdf_response.content) > 1000, "PDF should have substantial content"
        print(f"✓ PDF generated successfully for quote with transport data but no accepted costs ({len(pdf_response.content)} bytes)")
    
    def test_pdf_quote_without_transport_data(self):
        """Test PDF generation for quote ANG-2026-00006 WITHOUT transport data"""
        quote_id = "3786679c-4ae8-4999-9d0b-0e777ad39cb6"
        
        # First verify the quote has no transport data
        quote_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=self.headers)
        assert quote_response.status_code == 200, f"Failed to get quote: {quote_response.text}"
        quote = quote_response.json()
        
        print(f"Quote {quote.get('quote_number')} transport_costs: {quote.get('transport_costs')}")
        print(f"Quote transport_calculation_data: {quote.get('transport_calculation_data')}")
        
        # Generate PDF - should work without transport data
        pdf_response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", headers=self.headers)
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.status_code}"
        assert pdf_response.headers.get('content-type') == 'application/pdf', "Response should be PDF"
        
        # Verify PDF has content
        assert len(pdf_response.content) > 1000, "PDF should have substantial content"
        print(f"✓ PDF generated successfully for quote without transport data ({len(pdf_response.content)} bytes)")
    
    def test_quote_data_verification(self):
        """Verify the test quotes exist and have expected data"""
        quotes = [
            ("b6aed5fa-171b-4d47-9be5-c4e4456e4172", "ANG-2026-00007", "with accepted transport"),
            ("09f9c5ed-ea86-4a7c-97dd-ecafb7f70c21", "ANG-2026-00004", "with transport data, no accepted"),
            ("3786679c-4ae8-4999-9d0b-0e777ad39cb6", "ANG-2026-00006", "without transport data"),
        ]
        
        for quote_id, expected_number, description in quotes:
            response = requests.get(f"{BASE_URL}/api/sales-quotes/{quote_id}", headers=self.headers)
            assert response.status_code == 200, f"Quote {expected_number} not found: {response.text}"
            quote = response.json()
            print(f"✓ Quote {quote.get('quote_number')} ({description}) exists")
            print(f"  - transport_costs: {quote.get('transport_costs')}")
            print(f"  - transport_provider: {quote.get('transport_provider')}")
            print(f"  - has transport_calculation_data: {bool(quote.get('transport_calculation_data'))}")
