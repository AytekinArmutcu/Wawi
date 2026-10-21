"""
Test Storno-Rechnung (Cancellation Invoice) Feature
Tests for Phase 1: Storno-Rechnung implementation

Features tested:
- POST /api/invoices/{invoice_id}/storno creates storno invoice with SR- prefix
- Original invoice status changes to 'storniert'
- Storno invoice has negative amounts
- Bidirectional linking between original and storno
- Cannot storno already storniert invoice
- Cannot storno a storno invoice
- PUT /api/invoices/{id}/status blocks 'storniert' status
- GET /api/invoices/{storno_id}/pdf generates PDF with STORNORECHNUNG title
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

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
    """Session with auth header"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session

@pytest.fixture(scope="module")
def test_customer(api_client):
    """Get or create a test customer"""
    # First try to get existing customers
    response = api_client.get(f"{BASE_URL}/api/customers")
    if response.status_code == 200 and response.json():
        return response.json()[0]
    
    # Create a test customer if none exist
    customer_data = {
        "company_name": "TEST_Storno_Customer",
        "first_name": "Test",
        "last_name": "Customer",
        "email": "test@storno.de",
        "customer_type": "kunde"
    }
    response = api_client.post(f"{BASE_URL}/api/customers", json=customer_data)
    if response.status_code in [200, 201]:
        return response.json()
    pytest.skip("Could not get or create test customer")

@pytest.fixture
def test_invoice(api_client, test_customer):
    """Create a test invoice for storno testing"""
    invoice_data = {
        "invoice_type": "outgoing",
        "customer_id": test_customer["id"],
        "payment_terms": "net_30",
        "items": [{
            "article_name": "TEST_Storno_Article",
            "article_number": "TEST-001",
            "quantity": 1000,
            "price_per_1000": 50.00,
            "tax_rate": 19.0
        }],
        "notes": "Test invoice for storno testing"
    }
    response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
    assert response.status_code in [200, 201], f"Failed to create test invoice: {response.text}"
    invoice = response.json()
    yield invoice
    # Cleanup - try to delete the invoice
    try:
        api_client.delete(f"{BASE_URL}/api/invoices/{invoice['id']}")
    except:
        pass


class TestStornoInvoiceCreation:
    """Tests for creating storno invoices"""
    
    def test_create_storno_invoice_success(self, api_client, test_invoice):
        """Test POST /api/invoices/{invoice_id}/storno creates storno invoice"""
        original_id = test_invoice["id"]
        original_number = test_invoice["invoice_number"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200, f"Storno creation failed: {response.text}"
        
        storno = response.json()
        
        # Verify storno invoice number starts with SR-
        assert storno["invoice_number"].startswith("SR-"), f"Storno number should start with SR-, got: {storno['invoice_number']}"
        
        # Verify storno number format: SR-YYYY-NNNNN
        parts = storno["invoice_number"].split("-")
        assert len(parts) == 3, f"Storno number format should be SR-YYYY-NNNNN, got: {storno['invoice_number']}"
        assert parts[0] == "SR"
        assert len(parts[1]) == 4  # Year
        assert len(parts[2]) == 5  # Sequence number
        
        # Verify is_storno flag
        assert storno["is_storno"] == True, "is_storno should be True"
        
        # Verify storno references original
        assert storno["storno_of_invoice_id"] == original_id, "storno_of_invoice_id should match original"
        assert storno["storno_of_invoice_number"] == original_number, "storno_of_invoice_number should match original"
        
        print(f"PASS: Storno invoice {storno['invoice_number']} created for original {original_number}")
        
        # Cleanup storno
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno['id']}")
        except:
            pass
    
    def test_storno_has_negative_amounts(self, api_client, test_invoice):
        """Storno: Menge und Betraege negativ, der Preis je 1.000 positiv.

        Seit 2026-10-21 steht das Minus an der Menge, nicht am Preis
        (EN 16931 BR-27, CLAUDE.md 5.6e)."""
        original_id = test_invoice["id"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        
        storno = response.json()
        
        # Verify items have negative amounts
        assert len(storno["items"]) > 0, "Storno should have items"
        for item in storno["items"]:
            assert item["price_per_1000"] >= 0, f"price_per_1000 must not be negative (BR-27), got: {item['price_per_1000']}"
            assert item["quantity"] < 0, f"quantity should be negative, got: {item['quantity']}"
            if item.get("total_price"):
                assert item["total_price"] < 0, f"total_price should be negative, got: {item['total_price']}"
        
        # Verify totals are negative
        assert storno["net_total"] < 0, f"net_total should be negative, got: {storno['net_total']}"
        assert storno["gross_total"] < 0, f"gross_total should be negative, got: {storno['gross_total']}"
        
        print(f"PASS: Storno invoice has negative amounts (net: {storno['net_total']}, gross: {storno['gross_total']})")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno['id']}")
        except:
            pass


class TestOriginalInvoiceStatusUpdate:
    """Tests for original invoice status after storno"""
    
    def test_original_status_changes_to_storniert(self, api_client, test_invoice):
        """Test original invoice status changes to 'storniert' after storno"""
        original_id = test_invoice["id"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        storno = response.json()
        
        # Fetch original invoice to verify status
        response = api_client.get(f"{BASE_URL}/api/invoices/{original_id}")
        assert response.status_code == 200
        
        original = response.json()
        assert original["status"] == "storniert", f"Original status should be 'storniert', got: {original['status']}"
        
        print(f"PASS: Original invoice status changed to 'storniert'")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno['id']}")
        except:
            pass


class TestBidirectionalLinking:
    """Tests for bidirectional linking between original and storno"""
    
    def test_bidirectional_linking(self, api_client, test_invoice):
        """Test both invoices are linked to each other"""
        original_id = test_invoice["id"]
        original_number = test_invoice["invoice_number"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        storno = response.json()
        storno_id = storno["id"]
        storno_number = storno["invoice_number"]
        
        # Verify storno references original
        assert storno["storno_of_invoice_id"] == original_id
        assert storno["storno_of_invoice_number"] == original_number
        
        # Fetch original and verify it references storno
        response = api_client.get(f"{BASE_URL}/api/invoices/{original_id}")
        assert response.status_code == 200
        original = response.json()
        
        assert original["storno_invoice_id"] == storno_id, f"Original should reference storno ID, got: {original.get('storno_invoice_id')}"
        assert original["storno_invoice_number"] == storno_number, f"Original should reference storno number, got: {original.get('storno_invoice_number')}"
        
        print(f"PASS: Bidirectional linking verified - Original {original_number} <-> Storno {storno_number}")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno_id}")
        except:
            pass


class TestStornoRestrictions:
    """Tests for storno restrictions"""
    
    def test_cannot_storno_already_storniert_invoice(self, api_client, test_invoice):
        """Test cannot storno an already storniert invoice (400 error)"""
        original_id = test_invoice["id"]
        
        # First storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        storno = response.json()
        
        # Try to storno again - should fail
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 400, f"Should return 400 for already storniert invoice, got: {response.status_code}"
        
        error_detail = response.json().get("detail", "")
        assert "bereits storniert" in error_detail.lower() or "already" in error_detail.lower(), f"Error should mention already storniert: {error_detail}"
        
        print(f"PASS: Cannot storno already storniert invoice (400 returned)")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno['id']}")
        except:
            pass
    
    def test_cannot_storno_a_storno_invoice(self, api_client, test_invoice):
        """Test cannot storno a storno invoice (400 error)"""
        original_id = test_invoice["id"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        storno = response.json()
        storno_id = storno["id"]
        
        # Try to storno the storno invoice - should fail
        response = api_client.post(f"{BASE_URL}/api/invoices/{storno_id}/storno")
        assert response.status_code == 400, f"Should return 400 for storno invoice, got: {response.status_code}"
        
        error_detail = response.json().get("detail", "")
        assert "storno" in error_detail.lower(), f"Error should mention storno: {error_detail}"
        
        print(f"PASS: Cannot storno a storno invoice (400 returned)")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno_id}")
        except:
            pass


class TestStatusEndpointRestriction:
    """Tests for status endpoint restriction"""
    
    def test_status_endpoint_blocks_storniert(self, api_client, test_invoice):
        """Test PUT /api/invoices/{id}/status blocks 'storniert' status"""
        invoice_id = test_invoice["id"]
        
        # Try to set status to 'storniert' via status endpoint
        response = api_client.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "storniert"})
        assert response.status_code == 400, f"Should return 400 when trying to set storniert via status endpoint, got: {response.status_code}"
        
        error_detail = response.json().get("detail", "")
        assert "storno" in error_detail.lower(), f"Error should mention storno endpoint: {error_detail}"
        
        print(f"PASS: Status endpoint blocks 'storniert' status (400 returned)")
    
    def test_status_endpoint_allows_other_statuses(self, api_client, test_invoice):
        """Test PUT /api/invoices/{id}/status allows other statuses"""
        invoice_id = test_invoice["id"]
        
        # Set status to 'sent'
        response = api_client.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        assert response.status_code == 200, f"Should allow setting status to 'sent', got: {response.status_code}"
        
        # Set status to 'paid'
        response = api_client.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "paid"})
        assert response.status_code == 200, f"Should allow setting status to 'paid', got: {response.status_code}"
        
        print(f"PASS: Status endpoint allows other statuses (sent, paid)")


class TestStornoPDF:
    """Tests for storno PDF generation"""
    
    def test_storno_pdf_generation(self, api_client, test_invoice):
        """Test GET /api/invoices/{storno_id}/pdf generates PDF"""
        original_id = test_invoice["id"]
        
        # Create storno
        response = api_client.post(f"{BASE_URL}/api/invoices/{original_id}/storno")
        assert response.status_code == 200
        storno = response.json()
        storno_id = storno["id"]
        
        # Download PDF
        response = api_client.get(f"{BASE_URL}/api/invoices/{storno_id}/pdf")
        assert response.status_code == 200, f"PDF download failed: {response.status_code}"
        assert response.headers.get("content-type") == "application/pdf", f"Content-Type should be application/pdf"
        
        # Check filename contains Stornorechnung
        content_disposition = response.headers.get("content-disposition", "")
        assert "Stornorechnung" in content_disposition or "stornorechnung" in content_disposition.lower(), \
            f"Filename should contain 'Stornorechnung': {content_disposition}"
        
        # Verify PDF content is not empty
        assert len(response.content) > 1000, "PDF content seems too small"
        
        print(f"PASS: Storno PDF generated successfully")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno_id}")
        except:
            pass


class TestStornoNumberSequence:
    """Tests for storno number sequence"""
    
    def test_storno_number_increments(self, api_client, test_customer):
        """Test storno numbers increment correctly"""
        # Create two invoices
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Sequence_Article",
                "quantity": 1000,
                "price_per_1000": 25.00,
                "tax_rate": 19.0
            }]
        }
        
        response1 = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response1.status_code in [200, 201]
        invoice1 = response1.json()
        
        response2 = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response2.status_code in [200, 201]
        invoice2 = response2.json()
        
        # Create stornos
        storno1_resp = api_client.post(f"{BASE_URL}/api/invoices/{invoice1['id']}/storno")
        assert storno1_resp.status_code == 200
        storno1 = storno1_resp.json()
        
        storno2_resp = api_client.post(f"{BASE_URL}/api/invoices/{invoice2['id']}/storno")
        assert storno2_resp.status_code == 200
        storno2 = storno2_resp.json()
        
        # Extract sequence numbers
        seq1 = int(storno1["invoice_number"].split("-")[-1])
        seq2 = int(storno2["invoice_number"].split("-")[-1])
        
        assert seq2 > seq1, f"Second storno number should be higher: {storno1['invoice_number']} vs {storno2['invoice_number']}"
        
        print(f"PASS: Storno numbers increment correctly ({storno1['invoice_number']} -> {storno2['invoice_number']})")
        
        # Cleanup
        try:
            api_client.delete(f"{BASE_URL}/api/invoices/{storno1['id']}")
            api_client.delete(f"{BASE_URL}/api/invoices/{storno2['id']}")
            api_client.delete(f"{BASE_URL}/api/invoices/{invoice1['id']}")
            api_client.delete(f"{BASE_URL}/api/invoices/{invoice2['id']}")
        except:
            pass


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
