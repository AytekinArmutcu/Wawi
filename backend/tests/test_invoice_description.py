"""
Test Invoice Prefill Description Feature
Tests that invoice prefill endpoints return items with 'description' field
containing multi-line article spec text (like AB-PDF format)
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001')

class TestInvoiceDescriptionPrefill:
    """Tests for invoice prefill description field generation"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login and get auth token"""
        login_resp = requests.post(f'{BASE_URL}/api/auth/login', json={
            'email': os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            'password': os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        self.token = login_resp.json().get('access_token')
        self.headers = {'Authorization': f'Bearer {self.token}'}
    
    # Entfernt 2026-09-28: test_prefill_from_order_confirmation_returns_description,
    #   test_prefill_from_order_confirmation_description_format,
    #   test_prefill_from_order_confirmation_has_processing_properties,
    #   test_prefill_from_delivery_note_returns_description,
    #   test_prefill_from_order_confirmation_all_fields.
    # hing an Sandbox-Belegen; Beschreibungstext und Felder prueft
    # test_invoice_prefill_delivery_note.py / test_invoice_prefill.py mit eigener
    # Lieferkette (Verarbeitungsfelder gibt es seit dem Legacy-Cleanup nicht mehr).

    def test_prefill_nonexistent_order_confirmation(self):
        """Test that prefill returns 404 for non-existent order confirmation"""
        fake_id = 'nonexistent-id-12345'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{fake_id}', headers=self.headers)
        
        assert resp.status_code == 404, f"Should return 404 for non-existent AB: {resp.status_code}"
    
    def test_prefill_nonexistent_delivery_note(self):
        """Test that prefill returns 404 for non-existent delivery note"""
        fake_id = 'nonexistent-id-12345'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-delivery-note/{fake_id}', headers=self.headers)
        
        assert resp.status_code == 404, f"Should return 404 for non-existent DN: {resp.status_code}"


class TestInvoiceFormSimplification:
    """Tests to verify the simplified invoice form structure"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Login and get auth token"""
        login_resp = requests.post(f'{BASE_URL}/api/auth/login', json={
            'email': os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            'password': os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_resp.status_code == 200
        self.token = login_resp.json().get('access_token')
        self.headers = {'Authorization': f'Bearer {self.token}'}
    
    def test_create_invoice_with_description_field(self):
        """Test that invoices can be created with description field in items"""
        # Get a customer first
        customers_resp = requests.get(f'{BASE_URL}/api/customers', headers=self.headers)
        assert customers_resp.status_code == 200
        customers = customers_resp.json()
        assert len(customers) > 0, "Need at least one customer"
        customer_id = customers[0]['id']
        
        # Create invoice with description field
        invoice_data = {
            'invoice_type': 'outgoing',
            'customer_id': customer_id,
            'payment_terms': 'net_30',
            'items': [{
                'article_name': 'TEST_Flachbeutel',
                'article_number': 'TEST-001',
                'description': '200 x 300 mm\n2.77 kg/1.000\nLDPE 50 µ GLÄNZEND\n1-seitig / 4 Farben',
                'quantity': 1000,
                'price_per_1000': 50.0,
                'total_price': 50.0,
                'tax_rate': 19.0
            }],
            'notes': 'TEST invoice with description field'
        }
        
        resp = requests.post(f'{BASE_URL}/api/invoices', json=invoice_data, headers=self.headers)
        assert resp.status_code == 200, f"Invoice creation failed: {resp.text}"
        
        invoice = resp.json()
        assert 'id' in invoice, "Invoice should have an ID"
        
        # Cleanup - delete the test invoice
        delete_resp = requests.delete(f'{BASE_URL}/api/invoices/{invoice["id"]}', headers=self.headers)
        # Note: delete might fail if user is not admin, that's ok for this test
