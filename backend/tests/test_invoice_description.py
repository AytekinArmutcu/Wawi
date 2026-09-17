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
    
    def test_prefill_from_order_confirmation_returns_description(self):
        """Test GET /api/invoices/prefill-from-order-confirmation/{id} returns items with description field"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200, f"Prefill failed: {resp.text}"
        data = resp.json()
        
        # Verify basic structure
        assert 'items' in data, "Response should contain 'items'"
        assert len(data['items']) > 0, "Should have at least one item"
        
        # Verify each item has description field
        for i, item in enumerate(data['items']):
            assert 'description' in item, f"Item {i} should have 'description' field"
            desc = item['description']
            assert isinstance(desc, str), f"Description should be a string"
            # Description should contain multi-line text (newlines)
            assert '\n' in desc, f"Description should be multi-line (contain newlines): {repr(desc)}"
    
    def test_prefill_from_order_confirmation_description_format(self):
        """Test that description matches AB-PDF format (dimensions, weight, material, print, processing)"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        # Check first item's description format
        item = data['items'][0]
        desc = item['description']
        lines = desc.split('\n')
        
        # Should have multiple lines
        assert len(lines) >= 3, f"Description should have at least 3 lines, got {len(lines)}: {desc}"
        
        # First line should be dimensions (e.g., "200 x 300 mm")
        assert 'mm' in lines[0].lower() or 'x' in lines[0], f"First line should contain dimensions: {lines[0]}"
        
        # Should contain weight info (kg/1.000)
        desc_lower = desc.lower()
        assert 'kg' in desc_lower, f"Description should contain weight info: {desc}"
        
        # Should contain material info (LDPE, HDPE, etc.)
        has_material = any(mat in desc.upper() for mat in ['LDPE', 'HDPE', 'PP', 'PET', 'PA', 'OPP', 'CPP'])
        assert has_material, f"Description should contain material type: {desc}"
    
    def test_prefill_from_order_confirmation_has_processing_properties(self):
        """Test that description includes processing properties (bundling, packaging, etc.)"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        # Check that at least one item has processing properties in description
        found_processing = False
        processing_keywords = ['bündel', 'karton', 'folie', 'rolle', 'banderole', 'inlay', 'verschluss']
        
        for item in data['items']:
            desc_lower = item['description'].lower()
            if any(kw in desc_lower for kw in processing_keywords):
                found_processing = True
                break
        
        assert found_processing, "At least one item should have processing properties in description"
    
    def test_prefill_from_delivery_note_returns_description(self):
        """Test GET /api/invoices/prefill-from-delivery-note/{id} returns items with description field"""
        dn_id = '11aae8b8-25fe-48dd-9614-9def2de24667'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-delivery-note/{dn_id}', headers=self.headers)
        
        assert resp.status_code == 200, f"Prefill failed: {resp.text}"
        data = resp.json()
        
        # Verify basic structure
        assert 'items' in data, "Response should contain 'items'"
        assert len(data['items']) > 0, "Should have at least one item"
        
        # Verify each item has description field
        for i, item in enumerate(data['items']):
            assert 'description' in item, f"Item {i} should have 'description' field"
            assert isinstance(item['description'], str), f"Description should be a string"
    
    def test_prefill_from_order_confirmation_all_fields(self):
        """Test that prefill returns all expected fields including description"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        # Check top-level fields
        expected_fields = ['customer_id', 'order_confirmation_id', 'confirmation_number', 'items']
        for field in expected_fields:
            assert field in data, f"Response should contain '{field}'"
        
        # Check item fields
        item = data['items'][0]
        item_fields = ['article_id', 'article_name', 'description', 'quantity', 'price_per_1000', 'total_price', 'tax_rate']
        for field in item_fields:
            assert field in item, f"Item should contain '{field}'"
    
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
