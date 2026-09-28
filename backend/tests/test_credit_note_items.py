"""
Test Credit Note Items Editor Feature
Tests for the new editable items table in CreditNoteModal:
- POST /api/credit-notes accepts items with reduced quantities
- Items have article_name, description, quantity, price_per_1000, total_price, tax_rate
- Total calculation: qty/1000 * price_per_1000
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

@pytest.fixture(scope="module")
def test_invoice(api_client):
    """Eine eigene Ausgangsrechnung mit zwei Positionen.

    Frueher nahm das Fixture die erstbeste vorhandene Rechnung und uebersprang
    sonst - auf einer leeren Datenbank (CI) liefen damit sieben der acht Tests
    gar nicht, nur der Listentest fiel auf (bis 2026-09-28)."""
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_GS_Positionen")
    kunde = d.kunde()
    r = api_client.post(f"{BASE_URL}/api/invoices", json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "items": [
            {"article_name": "TEST_Beutel A", "quantity": 10000, "price_per_1000": 50.0,
             "total_price": 500.0, "tax_rate": 19.0},
            {"article_name": "TEST_Beutel B", "quantity": 5000, "price_per_1000": 80.0,
             "total_price": 400.0, "tax_rate": 19.0},
        ]})
    assert r.status_code in (200, 201), r.text
    d.merken(f"/api/invoices/{r.json()['id']}")
    yield r.json()
    d.aufraeumen()


class TestCreditNoteItemsBackend:
    """Backend tests for credit note items editor feature"""
    
    def test_create_credit_note_with_full_quantity(self, api_client, test_invoice):
        """Test creating credit note with full original quantities"""
        original_items = test_invoice['items']
        
        # Create credit note items matching original invoice
        credit_items = []
        for item in original_items:
            credit_items.append({
                "article_name": item.get('article_name', ''),
                "description": item.get('description', ''),
                "quantity": item.get('quantity', 0),
                "price_per_1000": item.get('price_per_1000', 0),
                "total_price": item.get('total_price', 0),
                "tax_rate": item.get('tax_rate', 19.0)
            })
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "cancellation",
            "items": credit_items,
            "reason_description": "TEST_full_qty_credit_note",
            "notes": "Test credit note with full quantities",
            "settlement_type": "verrechnung"
        }
        
        response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert response.status_code == 200, f"Failed to create credit note: {response.text}"
        
        data = response.json()
        assert "id" in data
        assert "credit_note_number" in data
        assert data["original_invoice_id"] == test_invoice['id']
        assert len(data.get("items", [])) == len(original_items)
        
        # Verify items have correct structure
        for i, item in enumerate(data["items"]):
            assert "article_name" in item
            assert "quantity" in item
            assert "price_per_1000" in item
            assert "total_price" in item
            assert "tax_rate" in item
        
        print(f"✓ Created credit note {data['credit_note_number']} with {len(data['items'])} items")
    
    def test_create_credit_note_with_reduced_quantity(self, api_client, test_invoice):
        """Test creating credit note with reduced quantities (partial credit)"""
        original_items = test_invoice['items']
        
        # Create credit note items with REDUCED quantities (50% of original)
        credit_items = []
        for item in original_items:
            original_qty = item.get('quantity', 0)
            reduced_qty = original_qty / 2  # 50% of original
            price_per_1000 = item.get('price_per_1000', 0)
            # Calculate total: qty/1000 * price_per_1000
            calculated_total = round((reduced_qty / 1000) * price_per_1000, 2)
            
            credit_items.append({
                "article_name": item.get('article_name', ''),
                "description": item.get('description', ''),
                "quantity": reduced_qty,
                "price_per_1000": price_per_1000,
                "total_price": calculated_total,
                "tax_rate": item.get('tax_rate', 19.0)
            })
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "correction",
            "items": credit_items,
            "reason_description": "TEST_reduced_qty_credit_note",
            "notes": "Test credit note with 50% reduced quantities",
            "settlement_type": "verrechnung"
        }
        
        response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert response.status_code == 200, f"Failed to create credit note: {response.text}"
        
        data = response.json()
        assert "id" in data
        
        # Verify reduced quantities were accepted
        for i, item in enumerate(data["items"]):
            original_qty = original_items[i].get('quantity', 0)
            expected_qty = original_qty / 2
            assert item["quantity"] == expected_qty, f"Item {i} quantity mismatch: expected {expected_qty}, got {item['quantity']}"
        
        print(f"✓ Created credit note {data['credit_note_number']} with reduced quantities")
    
    def test_create_credit_note_with_single_item(self, api_client, test_invoice):
        """Test creating credit note with only one item (others removed)"""
        original_items = test_invoice['items']
        
        if len(original_items) < 1:
            pytest.skip("Invoice has no items")
        
        # Only include first item
        first_item = original_items[0]
        credit_items = [{
            "article_name": first_item.get('article_name', ''),
            "description": first_item.get('description', ''),
            "quantity": first_item.get('quantity', 0),
            "price_per_1000": first_item.get('price_per_1000', 0),
            "total_price": first_item.get('total_price', 0),
            "tax_rate": first_item.get('tax_rate', 19.0)
        }]
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "return",
            "items": credit_items,
            "reason_description": "TEST_single_item_credit_note",
            "notes": "Test credit note with single item",
            "settlement_type": "auszahlung"
        }
        
        response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert response.status_code == 200, f"Failed to create credit note: {response.text}"
        
        data = response.json()
        assert len(data.get("items", [])) == 1, "Credit note should have exactly 1 item"
        
        print(f"✓ Created credit note {data['credit_note_number']} with single item")
    
    def test_create_credit_note_with_modified_price(self, api_client, test_invoice):
        """Test creating credit note with modified price_per_1000"""
        original_items = test_invoice['items']
        
        if len(original_items) < 1:
            pytest.skip("Invoice has no items")
        
        first_item = original_items[0]
        original_price = first_item.get('price_per_1000', 0)
        modified_price = original_price * 0.8  # 20% discount
        qty = first_item.get('quantity', 0)
        calculated_total = round((qty / 1000) * modified_price, 2)
        
        credit_items = [{
            "article_name": first_item.get('article_name', ''),
            "description": first_item.get('description', ''),
            "quantity": qty,
            "price_per_1000": modified_price,
            "total_price": calculated_total,
            "tax_rate": first_item.get('tax_rate', 19.0)
        }]
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "discount",
            "items": credit_items,
            "reason_description": "TEST_modified_price_credit_note",
            "notes": "Test credit note with 20% price reduction",
            "settlement_type": "verrechnung"
        }
        
        response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert response.status_code == 200, f"Failed to create credit note: {response.text}"
        
        data = response.json()
        assert data["items"][0]["price_per_1000"] == modified_price
        
        print(f"✓ Created credit note {data['credit_note_number']} with modified price")
    
    def test_credit_note_total_calculation(self, api_client, test_invoice):
        """Test that total_price is correctly calculated: qty/1000 * price_per_1000"""
        original_items = test_invoice['items']
        
        if len(original_items) < 1:
            pytest.skip("Invoice has no items")
        
        first_item = original_items[0]
        qty = 5000  # Fixed quantity for testing
        price_per_1000 = 100.0  # Fixed price for testing
        expected_total = (qty / 1000) * price_per_1000  # 5000/1000 * 100 = 500
        
        credit_items = [{
            "article_name": first_item.get('article_name', 'Test Article'),
            "description": "Test calculation",
            "quantity": qty,
            "price_per_1000": price_per_1000,
            "total_price": expected_total,
            "tax_rate": 19.0
        }]
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "correction",
            "items": credit_items,
            "reason_description": "TEST_calculation_credit_note",
            "notes": "Test total calculation",
            "settlement_type": "verrechnung"
        }
        
        response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert response.status_code == 200, f"Failed to create credit note: {response.text}"
        
        data = response.json()
        actual_total = data["items"][0]["total_price"]
        assert actual_total == expected_total, f"Total mismatch: expected {expected_total}, got {actual_total}"
        
        print(f"✓ Total calculation verified: {qty}/1000 * {price_per_1000} = {actual_total}")
    
    def test_credit_note_all_reasons(self, api_client, test_invoice):
        """Test that all credit note reasons are accepted"""
        reasons = ['cancellation', 'discount', 'return', 'complaint', 'correction']
        
        first_item = test_invoice['items'][0] if test_invoice['items'] else None
        if not first_item:
            pytest.skip("Invoice has no items")
        
        for reason in reasons:
            credit_items = [{
                "article_name": first_item.get('article_name', ''),
                "description": first_item.get('description', ''),
                "quantity": 1000,
                "price_per_1000": 10.0,
                "total_price": 10.0,
                "tax_rate": 19.0
            }]
            
            payload = {
                "original_invoice_id": test_invoice['id'],
                "reason": reason,
                "items": credit_items,
                "reason_description": f"TEST_reason_{reason}",
                "settlement_type": "verrechnung"
            }
            
            response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
            assert response.status_code == 200, f"Failed for reason '{reason}': {response.text}"
            
            data = response.json()
            assert data["reason"] == reason
            print(f"  ✓ Reason '{reason}' accepted")
        
        print(f"✓ All {len(reasons)} credit note reasons accepted")
    
    def test_get_credit_notes_list(self, api_client):
        """Test retrieving list of credit notes"""
        response = api_client.get(f"{BASE_URL}/api/credit-notes")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        
        # Check that our test credit notes are in the list
        test_notes = [cn for cn in data if 'TEST_' in (cn.get('reason_description') or '')]
        assert len(test_notes) > 0, "No test credit notes found"
        
        print(f"✓ Retrieved {len(data)} credit notes, {len(test_notes)} are test notes")
    
    def test_get_single_credit_note(self, api_client, test_invoice):
        """Test retrieving a single credit note by ID"""
        # First create a credit note
        first_item = test_invoice['items'][0] if test_invoice['items'] else None
        if not first_item:
            pytest.skip("Invoice has no items")
        
        credit_items = [{
            "article_name": first_item.get('article_name', ''),
            "description": "Test single retrieval",
            "quantity": 1000,
            "price_per_1000": 50.0,
            "total_price": 50.0,
            "tax_rate": 19.0
        }]
        
        payload = {
            "original_invoice_id": test_invoice['id'],
            "reason": "correction",
            "items": credit_items,
            "reason_description": "TEST_single_retrieval",
            "settlement_type": "verrechnung"
        }
        
        create_response = api_client.post(f"{BASE_URL}/api/credit-notes", json=payload)
        assert create_response.status_code == 200
        created = create_response.json()
        
        # Now retrieve it
        get_response = api_client.get(f"{BASE_URL}/api/credit-notes/{created['id']}")
        assert get_response.status_code == 200
        
        retrieved = get_response.json()
        assert retrieved['id'] == created['id']
        assert retrieved['credit_note_number'] == created['credit_note_number']
        assert len(retrieved['items']) == 1
        
        print(f"✓ Retrieved credit note {retrieved['credit_note_number']} by ID")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
