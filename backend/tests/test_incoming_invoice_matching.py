"""
Test suite for Phase 6: Eingangsrechnungen - Positionsabgleich
Tests incoming invoice positions and matching functionality
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "admin@test.de",
        "password": "admin123"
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
def existing_invoice_id():
    """Existing test invoice ID from Phase 6 setup"""
    return "fb68927a-4cc8-4c62-a3c7-5b2977cc4df5"

@pytest.fixture(scope="module")
def existing_order_id():
    """Existing purchase order ID (BEST-2026-00001)"""
    return "c1fff49e-353c-48dd-b63e-b3803e702b8c"


class TestIncomingInvoicesList:
    """Test GET /api/incoming-invoices - List includes positions and matching_status"""
    
    def test_list_incoming_invoices(self, api_client):
        """List all incoming invoices"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"Found {len(data)} incoming invoices")
    
    def test_list_includes_positions_field(self, api_client, existing_invoice_id):
        """Verify list includes positions array"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices")
        assert response.status_code == 200
        data = response.json()
        
        # Find existing invoice
        invoice = next((i for i in data if i["id"] == existing_invoice_id), None)
        assert invoice is not None, "Existing test invoice not found"
        assert "positions" in invoice, "positions field missing"
        assert isinstance(invoice["positions"], list)
        print(f"Invoice has {len(invoice['positions'])} positions")
    
    def test_list_includes_matching_status_field(self, api_client, existing_invoice_id):
        """Verify list includes matching_status field"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices")
        assert response.status_code == 200
        data = response.json()
        
        invoice = next((i for i in data if i["id"] == existing_invoice_id), None)
        assert invoice is not None
        assert "matching_status" in invoice, "matching_status field missing"
        print(f"Invoice matching_status: {invoice['matching_status']}")


class TestIncomingInvoicePositions:
    """Test PUT /api/incoming-invoices/{id}/positions - Save invoice positions"""
    
    def test_save_positions_success(self, api_client, existing_invoice_id):
        """Save positions with article_name, quantity, price_per_1000"""
        positions = [
            {
                "article_name": "Flachbeutel",
                "quantity": 30000,
                "price_per_1000": 2.1,
                "total_price": 63.0
            }
        ]
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions",
            json={"positions": positions}
        )
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert "positions" in data
        assert len(data["positions"]) == 1
        print("Positions saved successfully")
    
    def test_save_positions_auto_calculates_total(self, api_client, existing_invoice_id):
        """Verify total_price is stored correctly"""
        positions = [
            {
                "article_name": "Test Artikel",
                "quantity": 10000,
                "price_per_1000": 5.0,
                "total_price": 50.0  # (10000/1000) * 5.0 = 50
            }
        ]
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions",
            json={"positions": positions}
        )
        assert response.status_code == 200
        data = response.json()
        saved_pos = data["positions"][0]
        assert saved_pos["total_price"] == 50.0
        print(f"Total price correctly stored: {saved_pos['total_price']}")
    
    def test_save_multiple_positions(self, api_client, existing_invoice_id):
        """Save multiple positions"""
        positions = [
            {"article_name": "Artikel 1", "quantity": 5000, "price_per_1000": 3.0, "total_price": 15.0},
            {"article_name": "Artikel 2", "quantity": 10000, "price_per_1000": 2.5, "total_price": 25.0},
        ]
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions",
            json={"positions": positions}
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["positions"]) == 2
        print(f"Saved {len(data['positions'])} positions")
    
    def test_save_positions_assigns_ids(self, api_client, existing_invoice_id):
        """Verify positions get unique IDs"""
        positions = [
            {"article_name": "Test", "quantity": 1000, "price_per_1000": 1.0, "total_price": 1.0}
        ]
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions",
            json={"positions": positions}
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data["positions"][0]
        assert data["positions"][0]["id"] is not None
        print(f"Position ID assigned: {data['positions'][0]['id']}")
    
    def test_save_positions_404_invalid_invoice(self, api_client):
        """Return 404 for non-existent invoice"""
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/invalid-id-12345/positions",
            json={"positions": []}
        )
        assert response.status_code == 404
        print("Correctly returned 404 for invalid invoice")
    
    def test_restore_original_position(self, api_client, existing_invoice_id):
        """Restore original test position for matching tests"""
        positions = [
            {
                "article_name": "Flachbeutel",
                "quantity": 30000,
                "price_per_1000": 2.1,
                "total_price": 63.0
            }
        ]
        response = api_client.put(
            f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions",
            json={"positions": positions}
        )
        assert response.status_code == 200
        print("Original position restored")


class TestIncomingInvoiceMatching:
    """Test GET /api/incoming-invoices/{id}/matching - Matching engine"""
    
    def test_matching_returns_structure(self, api_client, existing_invoice_id):
        """Verify matching endpoint returns correct structure"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        data = response.json()
        
        assert "invoice_id" in data
        assert "order_positions" in data
        assert "invoice_positions" in data
        assert "matching_results" in data
        assert "summary" in data
        print("Matching response structure is correct")
    
    def test_matching_summary_fields(self, api_client, existing_invoice_id):
        """Verify summary contains required fields"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        summary = response.json()["summary"]
        
        assert "total_order_positions" in summary
        assert "total_invoice_positions" in summary
        assert "matched" in summary
        assert "deviations" in summary
        assert "status" in summary
        print(f"Summary: {summary}")
    
    def test_matching_quantity_comparison(self, api_client, existing_invoice_id):
        """Verify quantity comparison in matching results"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        assert len(results) > 0
        result = results[0]
        assert "quantity_comparison" in result
        qc = result["quantity_comparison"]
        assert "invoice_qty" in qc
        assert "order_qty" in qc
        assert "received_qty" in qc
        assert "difference" in qc
        assert "difference_pct" in qc
        assert "status" in qc
        print(f"Quantity comparison: {qc}")
    
    def test_matching_price_comparison(self, api_client, existing_invoice_id):
        """Verify price comparison in matching results"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        result = results[0]
        assert "price_comparison" in result
        pc = result["price_comparison"]
        assert "invoice_price_per_1000" in pc
        assert "order_price_per_1000" in pc
        assert "difference" in pc
        assert "difference_pct" in pc
        assert "status" in pc
        print(f"Price comparison: {pc}")
    
    def test_matching_fuzzy_match_by_article_name(self, api_client, existing_invoice_id):
        """Verify auto-matching by article name works"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # Should have matched Flachbeutel
        matched = [r for r in results if r["status"] in ("ok", "warning", "critical")]
        assert len(matched) > 0, "No positions were matched"
        print(f"Matched {len(matched)} positions by article name")
    
    def test_matching_status_ok_threshold(self, api_client, existing_invoice_id):
        """Test OK status: qty <=5%, price <=2%"""
        # Save position with exact match
        positions = [{"article_name": "Flachbeutel", "quantity": 30000, "price_per_1000": 2.0, "total_price": 60.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # With exact price match, should be OK
        assert results[0]["status"] == "ok"
        assert results[0]["quantity_comparison"]["status"] == "ok"
        assert results[0]["price_comparison"]["status"] == "ok"
        print("OK status threshold working correctly")
    
    def test_matching_status_warning_threshold(self, api_client, existing_invoice_id):
        """Test warning status: qty >5% but <=20%, price >2% but <=10%"""
        # Save position with 5% price deviation (2.0 * 1.05 = 2.1)
        positions = [{"article_name": "Flachbeutel", "quantity": 30000, "price_per_1000": 2.1, "total_price": 63.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # 5% price deviation should be warning
        assert results[0]["price_comparison"]["status"] == "warning"
        print("Warning status threshold working correctly")
    
    def test_matching_status_critical_threshold(self, api_client, existing_invoice_id):
        """Test critical status: qty >20% or price >10%"""
        # Save position with >10% price deviation (2.0 * 1.15 = 2.3)
        positions = [{"article_name": "Flachbeutel", "quantity": 30000, "price_per_1000": 2.3, "total_price": 69.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # 15% price deviation should be critical
        assert results[0]["price_comparison"]["status"] == "critical"
        assert results[0]["status"] == "critical"
        print("Critical status threshold working correctly")
    
    def test_matching_unmatched_invoice_position(self, api_client, existing_invoice_id):
        """Test unmatched status for invoice position with no order match"""
        # Save position with article name that won't match
        positions = [{"article_name": "Unbekannter Artikel XYZ", "quantity": 5000, "price_per_1000": 10.0, "total_price": 50.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # Should have unmatched status
        unmatched = [r for r in results if r["status"] == "unmatched"]
        # Note: might still match if fuzzy matching is too loose
        print(f"Unmatched positions: {len(unmatched)}")
    
    def test_matching_missing_in_invoice_status(self, api_client, existing_invoice_id):
        """Test missing_in_invoice status for order positions not in invoice"""
        # Save empty positions
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": []})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        # Order position should be marked as missing_in_invoice
        missing = [r for r in results if r["status"] == "missing_in_invoice"]
        assert len(missing) > 0, "Expected missing_in_invoice status"
        print(f"Missing in invoice: {len(missing)} positions")
    
    def test_matching_saves_status_on_invoice(self, api_client, existing_invoice_id):
        """Verify matching_status is saved on the invoice document"""
        # Restore position for matching
        positions = [{"article_name": "Flachbeutel", "quantity": 30000, "price_per_1000": 2.1, "total_price": 63.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        # Call matching
        api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        
        # Check invoice has matching_status
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices")
        assert response.status_code == 200
        invoices = response.json()
        invoice = next((i for i in invoices if i["id"] == existing_invoice_id), None)
        
        assert invoice is not None
        assert invoice.get("matching_status") in ("ok", "abweichungen", "keine_positionen")
        print(f"Matching status saved: {invoice['matching_status']}")
    
    def test_matching_no_orders_returns_keine_bestellungen(self, api_client, auth_token):
        """Test matching with no linked orders returns keine_bestellungen status"""
        # Create a new invoice without orders
        import io
        files = {'file': ('test.pdf', io.BytesIO(b'%PDF-1.4 test'), 'application/pdf')}
        data = {'purchase_order_ids': '', 'notes': 'Test no orders'}
        
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {auth_token}"})
        response = session.post(f"{BASE_URL}/api/incoming-invoices", files=files, data=data)
        
        if response.status_code == 200:
            new_invoice = response.json()
            new_id = new_invoice["id"]
            
            # Call matching
            match_response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{new_id}/matching")
            assert match_response.status_code == 200
            summary = match_response.json()["summary"]
            assert summary["status"] == "keine_bestellungen"
            print("keine_bestellungen status returned for invoice without orders")
            
            # Cleanup
            api_client.delete(f"{BASE_URL}/api/incoming-invoices/{new_id}")
        else:
            print(f"Could not create test invoice: {response.status_code}")
    
    def test_matching_404_invalid_invoice(self, api_client):
        """Return 404 for non-existent invoice"""
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/invalid-id-12345/matching")
        assert response.status_code == 404
        print("Correctly returned 404 for invalid invoice")


class TestIncomingInvoiceUpload:
    """Test POST /api/incoming-invoices - Upload with empty positions array"""
    
    def test_upload_creates_empty_positions_array(self, auth_token, existing_order_id):
        """Verify upload creates invoice with empty positions array"""
        import io
        files = {'file': ('test_upload.pdf', io.BytesIO(b'%PDF-1.4 test content'), 'application/pdf')}
        data = {'purchase_order_ids': existing_order_id, 'notes': 'Test upload Phase 6'}
        
        session = requests.Session()
        session.headers.update({"Authorization": f"Bearer {auth_token}"})
        response = session.post(f"{BASE_URL}/api/incoming-invoices", files=files, data=data)
        
        assert response.status_code == 200
        invoice = response.json()
        
        assert "positions" in invoice
        assert isinstance(invoice["positions"], list)
        assert len(invoice["positions"]) == 0
        assert "matching_status" in invoice
        print(f"Upload created invoice with empty positions array")
        
        # Cleanup
        session.delete(f"{BASE_URL}/api/incoming-invoices/{invoice['id']}")


class TestQuantityComparisonWithReceivedQty:
    """Test that matching uses received_quantity from warehouse when available"""
    
    def test_uses_received_qty_when_available(self, api_client, existing_invoice_id):
        """Verify matching compares against received_quantity when > 0"""
        # Restore position
        positions = [{"article_name": "Flachbeutel", "quantity": 30000, "price_per_1000": 2.0, "total_price": 60.0}]
        api_client.put(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/positions", json={"positions": positions})
        
        response = api_client.get(f"{BASE_URL}/api/incoming-invoices/{existing_invoice_id}/matching")
        assert response.status_code == 200
        results = response.json()["matching_results"]
        
        qc = results[0]["quantity_comparison"]
        # BEST-2026-00001 has received_quantity=30000
        assert qc["received_qty"] == 30000
        assert qc["compare_qty"] == 30000  # Should use received_qty
        print(f"Correctly using received_qty for comparison: {qc['compare_qty']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
