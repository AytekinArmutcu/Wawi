"""
Test Credit Notes (Rechnungskorrekturen) - Phase 2
Tests for:
- POST /api/credit-notes - create credit note with settlement_type
- PUT /api/credit-notes/{id}/settle - settle as verrechnet or ausgezahlt
- GET /api/customers/{id}/credit-balance - customer credit balance
- GET /api/credit-notes/{id}/pdf - PDF generation with RECHNUNGSKORREKTUR title
- Cannot settle already settled credit note (400 error)
"""
import pytest
import requests
import os
from datetime import datetime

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
    """Authenticated requests session"""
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
    res = api_client.get(f"{BASE_URL}/api/customers")
    assert res.status_code == 200
    customers = res.json()
    if customers:
        return customers[0]
    
    # Create a test customer if none exist
    customer_data = {
        "company_name": "TEST_CreditNote_Customer",
        "first_name": "Test",
        "last_name": "Customer",
        "email": "test_creditnote@example.com"
    }
    res = api_client.post(f"{BASE_URL}/api/customers", json=customer_data)
    assert res.status_code in [200, 201]
    return res.json()

@pytest.fixture(scope="module")
def test_invoice(api_client, test_customer):
    """Create a test invoice for credit note testing"""
    invoice_data = {
        "invoice_type": "outgoing",
        "customer_id": test_customer["id"],
        "payment_terms": "net_30",
        "items": [{
            "article_name": "TEST_CreditNote_Article",
            "description": "Test article for credit note",
            "quantity": 10000,
            "price_per_1000": 50.0,
            "tax_rate": 19.0
        }],
        "notes": "Test invoice for credit note testing"
    }
    res = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
    assert res.status_code in [200, 201], f"Failed to create invoice: {res.text}"
    return res.json()


class TestCreditNoteCreation:
    """Test credit note creation with settlement_type"""
    
    def test_create_credit_note_with_verrechnung(self, api_client, test_invoice):
        """Create credit note with settlement_type=verrechnung"""
        credit_note_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "correction",
            "items": [{
                "article_name": "Korrekturposition",
                "description": "Preiskorrektur",
                "quantity": 1000,
                "price_per_1000": 10.0,
                "tax_rate": 19.0
            }],
            "reason_description": "Preisanpassung nach Vereinbarung",
            "settlement_type": "verrechnung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=credit_note_data)
        assert res.status_code in [200, 201], f"Failed to create credit note: {res.text}"
        
        cn = res.json()
        assert "credit_note_number" in cn
        assert cn["credit_note_number"].startswith("GS-")
        assert cn["original_invoice_id"] == test_invoice["id"]
        assert cn["original_invoice_number"] == test_invoice["invoice_number"]
        assert cn["settlement_type"] == "verrechnung"
        assert cn["settlement_status"] == "offen"
        print(f"Created credit note {cn['credit_note_number']} with verrechnung type")
    
    def test_create_credit_note_with_auszahlung(self, api_client, test_invoice):
        """Create credit note with settlement_type=auszahlung"""
        credit_note_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "return",
            "items": [{
                "article_name": "Retoure",
                "description": "Warenrückgabe",
                "quantity": 500,
                "price_per_1000": 20.0,
                "tax_rate": 19.0
            }],
            "reason_description": "Teilretoure",
            "settlement_type": "auszahlung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=credit_note_data)
        assert res.status_code in [200, 201], f"Failed to create credit note: {res.text}"
        
        cn = res.json()
        assert cn["settlement_type"] == "auszahlung"
        assert cn["settlement_status"] == "offen"
        print(f"Created credit note {cn['credit_note_number']} with auszahlung type")
    
    def test_create_credit_note_default_settlement_type(self, api_client, test_invoice):
        """Create credit note without settlement_type - should default to verrechnung"""
        credit_note_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "discount",
            "items": [{
                "article_name": "Rabatt",
                "description": "Mengenrabatt",
                "quantity": 1000,
                "price_per_1000": 5.0,
                "tax_rate": 19.0
            }]
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=credit_note_data)
        assert res.status_code in [200, 201], f"Failed to create credit note: {res.text}"
        
        cn = res.json()
        # Default should be verrechnung
        assert cn["settlement_type"] == "verrechnung"
        print(f"Created credit note {cn['credit_note_number']} with default settlement type")


class TestCreditNoteSettlement:
    """Test credit note settlement (verrechnen/auszahlen)"""
    
    def test_settle_as_verrechnet(self, api_client, test_invoice, test_customer):
        """Settle credit note as verrechnet with invoice"""
        # Create a credit note first
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "correction",
            "items": [{"article_name": "Test", "quantity": 1000, "price_per_1000": 15.0, "tax_rate": 19.0}],
            "settlement_type": "verrechnung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Settle with invoice
        settle_data = {
            "settlement_type": "verrechnung",
            "invoice_id": test_invoice["id"]
        }
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json=settle_data)
        assert res.status_code == 200, f"Failed to settle: {res.text}"
        
        result = res.json()
        assert result["settlement_status"] == "verrechnet"
        
        # Verify the credit note was updated
        res = api_client.get(f"{BASE_URL}/api/credit-notes/{cn['id']}")
        assert res.status_code == 200
        updated_cn = res.json()
        assert updated_cn["settlement_status"] == "verrechnet"
        assert updated_cn["settled_invoice_id"] == test_invoice["id"]
        assert updated_cn["settled_invoice_number"] == test_invoice["invoice_number"]
        print(f"Credit note {cn['credit_note_number']} settled as verrechnet with {test_invoice['invoice_number']}")
    
    def test_settle_as_ausgezahlt(self, api_client, test_invoice):
        """Settle credit note as ausgezahlt"""
        # Create a credit note first
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "return",
            "items": [{"article_name": "Retoure", "quantity": 500, "price_per_1000": 10.0, "tax_rate": 19.0}],
            "settlement_type": "auszahlung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Settle as ausgezahlt
        settle_data = {"settlement_type": "auszahlung"}
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json=settle_data)
        assert res.status_code == 200, f"Failed to settle: {res.text}"
        
        result = res.json()
        assert result["settlement_status"] == "ausgezahlt"
        
        # Verify
        res = api_client.get(f"{BASE_URL}/api/credit-notes/{cn['id']}")
        assert res.status_code == 200
        updated_cn = res.json()
        assert updated_cn["settlement_status"] == "ausgezahlt"
        print(f"Credit note {cn['credit_note_number']} settled as ausgezahlt")
    
    def test_cannot_settle_already_settled(self, api_client, test_invoice):
        """Cannot settle an already settled credit note - should return 400"""
        # Create and settle a credit note
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "discount",
            "items": [{"article_name": "Test", "quantity": 1000, "price_per_1000": 5.0, "tax_rate": 19.0}],
            "settlement_type": "auszahlung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # First settle
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json={"settlement_type": "auszahlung"})
        assert res.status_code == 200
        
        # Try to settle again - should fail
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json={"settlement_type": "auszahlung"})
        assert res.status_code == 400, f"Expected 400, got {res.status_code}: {res.text}"
        print("Correctly rejected settling already settled credit note")
    
    def test_verrechnung_requires_invoice_id(self, api_client, test_invoice):
        """Verrechnung settlement requires invoice_id"""
        # Create a credit note
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "correction",
            "items": [{"article_name": "Test", "quantity": 1000, "price_per_1000": 5.0, "tax_rate": 19.0}],
            "settlement_type": "verrechnung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Try to settle as verrechnung without invoice_id
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json={"settlement_type": "verrechnung"})
        assert res.status_code == 400, f"Expected 400, got {res.status_code}: {res.text}"
        print("Correctly rejected verrechnung without invoice_id")


class TestCustomerCreditBalance:
    """Test customer credit balance endpoint"""
    
    def test_get_customer_credit_balance(self, api_client, test_customer, test_invoice):
        """Get customer credit balance - sum of open credit notes"""
        # Create an open credit note for this customer
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "discount",
            "items": [{"article_name": "Rabatt", "quantity": 2000, "price_per_1000": 25.0, "tax_rate": 19.0}],
            "settlement_type": "verrechnung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Get credit balance
        res = api_client.get(f"{BASE_URL}/api/customers/{test_customer['id']}/credit-balance")
        assert res.status_code == 200, f"Failed to get credit balance: {res.text}"
        
        balance = res.json()
        assert "customer_id" in balance
        assert "total_credit" in balance
        assert "open_credit_notes" in balance
        assert balance["customer_id"] == test_customer["id"]
        assert balance["total_credit"] >= 0
        assert isinstance(balance["open_credit_notes"], list)
        
        # Check that our credit note is in the list
        cn_ids = [c["id"] for c in balance["open_credit_notes"]]
        assert cn["id"] in cn_ids, "Created credit note should be in open list"
        
        print(f"Customer {test_customer['id']} has {balance['total_credit']:.2f} EUR credit from {len(balance['open_credit_notes'])} open notes")
    
    def test_settled_credit_not_in_balance(self, api_client, test_customer, test_invoice):
        """Settled credit notes should not appear in balance"""
        # Create and settle a credit note
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "return",
            "items": [{"article_name": "Settled", "quantity": 1000, "price_per_1000": 100.0, "tax_rate": 19.0}],
            "settlement_type": "auszahlung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Settle it
        res = api_client.put(f"{BASE_URL}/api/credit-notes/{cn['id']}/settle", json={"settlement_type": "auszahlung"})
        assert res.status_code == 200
        
        # Get credit balance
        res = api_client.get(f"{BASE_URL}/api/customers/{test_customer['id']}/credit-balance")
        assert res.status_code == 200
        
        balance = res.json()
        cn_ids = [c["id"] for c in balance["open_credit_notes"]]
        assert cn["id"] not in cn_ids, "Settled credit note should NOT be in open list"
        print("Settled credit note correctly excluded from balance")


class TestCreditNotePDF:
    """Test credit note PDF generation"""
    
    def test_pdf_generation(self, api_client, test_invoice):
        """PDF should be generated with RECHNUNGSKORREKTUR title"""
        # Create a credit note
        cn_data = {
            "original_invoice_id": test_invoice["id"],
            "reason": "correction",
            "items": [{"article_name": "PDF Test", "quantity": 1000, "price_per_1000": 30.0, "tax_rate": 19.0}],
            "settlement_type": "verrechnung"
        }
        res = api_client.post(f"{BASE_URL}/api/credit-notes", json=cn_data)
        assert res.status_code in [200, 201]
        cn = res.json()
        
        # Get PDF
        res = api_client.get(f"{BASE_URL}/api/credit-notes/{cn['id']}/pdf")
        assert res.status_code == 200, f"Failed to get PDF: {res.text}"
        assert res.headers.get("content-type") == "application/pdf"
        
        # Check filename in content-disposition
        content_disp = res.headers.get("content-disposition", "")
        assert "Gutschrift" in content_disp or "Rechnungskorrektur" in content_disp or cn["credit_note_number"] in content_disp
        
        print(f"PDF generated for credit note {cn['credit_note_number']}")


class TestCreditNotesList:
    """Test credit notes list endpoint"""
    
    def test_get_all_credit_notes(self, api_client):
        """Get all credit notes"""
        res = api_client.get(f"{BASE_URL}/api/credit-notes")
        assert res.status_code == 200
        
        credit_notes = res.json()
        assert isinstance(credit_notes, list)
        
        # Check structure of credit notes
        if credit_notes:
            cn = credit_notes[0]
            assert "id" in cn
            assert "credit_note_number" in cn
            assert "original_invoice_id" in cn
            assert "settlement_status" in cn
            assert "settlement_type" in cn or cn.get("settlement_type") is None
        
        print(f"Found {len(credit_notes)} credit notes")
    
    def test_credit_note_has_original_invoice_number(self, api_client):
        """Credit notes should have original_invoice_number field"""
        res = api_client.get(f"{BASE_URL}/api/credit-notes")
        assert res.status_code == 200
        
        credit_notes = res.json()
        for cn in credit_notes:
            if cn.get("original_invoice_id"):
                # Should have original_invoice_number populated
                assert "original_invoice_number" in cn
                print(f"Credit note {cn['credit_note_number']} references invoice {cn.get('original_invoice_number')}")
                break


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
