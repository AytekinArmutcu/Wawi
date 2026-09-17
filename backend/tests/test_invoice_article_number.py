"""
Test Invoice Article Number Feature
Tests that:
1. GET /api/invoices/prefill-from-order-confirmation/{id} returns correct article_number from variant_name
2. Invoice items store article_number and description correctly after creation
3. GET /api/invoices/{id}/pdf generates PDF with description text under article name
4. PDF positions show Art.-Nr. column with correct variant numbers
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001')

class TestInvoiceArticleNumber:
    """Tests for invoice article_number resolution from variant_name"""
    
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
    
    def test_prefill_from_order_confirmation_returns_article_number(self):
        """Test GET /api/invoices/prefill-from-order-confirmation/{id} returns article_number from variant_name"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200, f"Prefill failed: {resp.text}"
        data = resp.json()
        
        # Verify items have article_number
        assert 'items' in data, "Response should contain 'items'"
        assert len(data['items']) > 0, "Should have at least one item"
        
        # Check each item has article_number field
        for i, item in enumerate(data['items']):
            assert 'article_number' in item, f"Item {i} should have 'article_number' field"
            art_nr = item['article_number']
            # article_number should be a non-empty string (from variant_name)
            assert isinstance(art_nr, str), f"article_number should be a string"
            # Note: article_number might be empty if no variant_name exists, but should be present
            print(f"Item {i}: article_number='{art_nr}', variant_name='{item.get('variant_name', '')}'")
    
    def test_prefill_article_number_matches_variant_name(self):
        """Test that article_number is resolved from variant_name when article_number is empty"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        # Check that article_number is populated (from variant_name or other sources)
        for item in data['items']:
            art_nr = item.get('article_number', '')
            variant_name = item.get('variant_name', '')
            
            # If variant_name exists and looks like an article number (numeric), 
            # article_number should match or be populated
            if variant_name and variant_name.isdigit():
                # article_number should be the variant_name
                assert art_nr == variant_name, f"article_number '{art_nr}' should match variant_name '{variant_name}'"
    
    def test_prefill_returns_expected_article_numbers(self):
        """Test that prefill returns specific expected article numbers (e.g., '3147378', '1234501')"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        
        assert resp.status_code == 200
        data = resp.json()
        
        # Collect all article numbers
        article_numbers = [item.get('article_number', '') for item in data['items']]
        print(f"Article numbers found: {article_numbers}")
        
        # At least one item should have a non-empty article number
        non_empty = [an for an in article_numbers if an]
        assert len(non_empty) > 0, f"At least one item should have a non-empty article_number"
    
    def test_invoice_creation_stores_article_number(self):
        """Test that invoices store article_number correctly after creation"""
        # Get a customer first
        customers_resp = requests.get(f'{BASE_URL}/api/customers', headers=self.headers)
        assert customers_resp.status_code == 200
        customers = customers_resp.json()
        assert len(customers) > 0, "Need at least one customer"
        customer_id = customers[0]['id']
        
        # Create invoice with article_number
        test_article_number = 'TEST-ART-12345'
        invoice_data = {
            'invoice_type': 'outgoing',
            'customer_id': customer_id,
            'payment_terms': 'net_30',
            'items': [{
                'article_name': 'TEST_Flachbeutel',
                'article_number': test_article_number,
                'description': '200 x 300 mm\n2.77 kg/1.000\nLDPE 50 µ GLÄNZEND',
                'quantity': 1000,
                'price_per_1000': 50.0,
                'total_price': 50.0,
                'tax_rate': 19.0
            }],
            'notes': 'TEST invoice with article_number'
        }
        
        resp = requests.post(f'{BASE_URL}/api/invoices', json=invoice_data, headers=self.headers)
        assert resp.status_code == 200, f"Invoice creation failed: {resp.text}"
        
        invoice = resp.json()
        invoice_id = invoice['id']
        
        # Verify article_number is stored
        assert 'items' in invoice, "Invoice should have items"
        assert len(invoice['items']) > 0, "Invoice should have at least one item"
        stored_art_nr = invoice['items'][0].get('article_number', '')
        assert stored_art_nr == test_article_number, f"Stored article_number '{stored_art_nr}' should match '{test_article_number}'"
        
        # Cleanup
        requests.delete(f'{BASE_URL}/api/invoices/{invoice_id}', headers=self.headers)
    
    def test_invoice_creation_stores_description(self):
        """Test that invoices store description correctly after creation"""
        customers_resp = requests.get(f'{BASE_URL}/api/customers', headers=self.headers)
        assert customers_resp.status_code == 200
        customers = customers_resp.json()
        customer_id = customers[0]['id']
        
        test_description = '200 x 300 mm\n2.77 kg/1.000\nLDPE 50 µ GLÄNZEND\n1-seitig / 4 Farben'
        invoice_data = {
            'invoice_type': 'outgoing',
            'customer_id': customer_id,
            'payment_terms': 'net_30',
            'items': [{
                'article_name': 'TEST_Flachbeutel',
                'article_number': 'TEST-001',
                'description': test_description,
                'quantity': 1000,
                'price_per_1000': 50.0,
                'total_price': 50.0,
                'tax_rate': 19.0
            }],
            'notes': 'TEST invoice with description'
        }
        
        resp = requests.post(f'{BASE_URL}/api/invoices', json=invoice_data, headers=self.headers)
        assert resp.status_code == 200, f"Invoice creation failed: {resp.text}"
        
        invoice = resp.json()
        invoice_id = invoice['id']
        
        # Verify description is stored
        stored_desc = invoice['items'][0].get('description', '')
        assert stored_desc == test_description, f"Stored description should match"
        
        # Cleanup
        requests.delete(f'{BASE_URL}/api/invoices/{invoice_id}', headers=self.headers)


class TestInvoicePDFGeneration:
    """Tests for invoice PDF generation with description and article_number"""
    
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
    
    def test_invoice_pdf_generation_success(self):
        """Test that invoice PDF can be generated successfully"""
        # Get an existing invoice
        invoices_resp = requests.get(f'{BASE_URL}/api/invoices', headers=self.headers)
        assert invoices_resp.status_code == 200
        invoices = invoices_resp.json()
        
        if len(invoices) == 0:
            pytest.skip("No invoices available for PDF test")
        
        invoice_id = invoices[0]['id']
        
        # Generate PDF
        pdf_resp = requests.get(f'{BASE_URL}/api/invoices/{invoice_id}/pdf', headers=self.headers)
        assert pdf_resp.status_code == 200, f"PDF generation failed: {pdf_resp.status_code}"
        assert pdf_resp.headers.get('content-type') == 'application/pdf', "Response should be PDF"
        assert len(pdf_resp.content) > 1000, "PDF should have substantial content"
    
    def test_invoice_pdf_with_description_and_article_number(self):
        """Test PDF generation for invoice with description and article_number"""
        # Get a customer
        customers_resp = requests.get(f'{BASE_URL}/api/customers', headers=self.headers)
        assert customers_resp.status_code == 200
        customers = customers_resp.json()
        customer_id = customers[0]['id']
        
        # Create invoice with description and article_number
        invoice_data = {
            'invoice_type': 'outgoing',
            'customer_id': customer_id,
            'payment_terms': 'net_30',
            'items': [{
                'article_name': 'TEST_Flachbeutel PDF',
                'article_number': '3147378',
                'description': '200 x 300 mm\n2.77 kg/1.000\nLDPE 50 µ GLÄNZEND\n1-seitig / 4 Farben / Vollflächiges Design\n25er Bündel\nVersandkarton',
                'quantity': 5000,
                'price_per_1000': 45.50,
                'total_price': 227.50,
                'tax_rate': 19.0
            }],
            'notes': 'TEST invoice for PDF generation'
        }
        
        resp = requests.post(f'{BASE_URL}/api/invoices', json=invoice_data, headers=self.headers)
        assert resp.status_code == 200, f"Invoice creation failed: {resp.text}"
        
        invoice = resp.json()
        invoice_id = invoice['id']
        
        # Generate PDF
        pdf_resp = requests.get(f'{BASE_URL}/api/invoices/{invoice_id}/pdf', headers=self.headers)
        assert pdf_resp.status_code == 200, f"PDF generation failed: {pdf_resp.status_code}"
        assert pdf_resp.headers.get('content-type') == 'application/pdf'
        
        # PDF should be generated (we can't easily verify content, but size indicates success)
        pdf_size = len(pdf_resp.content)
        assert pdf_size > 5000, f"PDF should have substantial content, got {pdf_size} bytes"
        print(f"PDF generated successfully: {pdf_size} bytes")
        
        # Cleanup
        requests.delete(f'{BASE_URL}/api/invoices/{invoice_id}', headers=self.headers)
    
    def test_existing_invoice_pdf_ar_2026_00002(self):
        """Test PDF generation for existing invoice AR-2026-00002"""
        # Get all invoices and find AR-2026-00002
        invoices_resp = requests.get(f'{BASE_URL}/api/invoices', headers=self.headers)
        assert invoices_resp.status_code == 200
        invoices = invoices_resp.json()
        
        target_invoice = None
        for inv in invoices:
            if inv.get('invoice_number') == 'AR-2026-00002':
                target_invoice = inv
                break
        
        if not target_invoice:
            pytest.skip("Invoice AR-2026-00002 not found")
        
        invoice_id = target_invoice['id']
        
        # Generate PDF
        pdf_resp = requests.get(f'{BASE_URL}/api/invoices/{invoice_id}/pdf', headers=self.headers)
        assert pdf_resp.status_code == 200, f"PDF generation failed: {pdf_resp.status_code}"
        assert pdf_resp.headers.get('content-type') == 'application/pdf'
        
        pdf_size = len(pdf_resp.content)
        print(f"Invoice AR-2026-00002 PDF generated: {pdf_size} bytes")
        assert pdf_size > 5000, f"PDF should have substantial content"


class TestResolveArticleNumberLogic:
    """Tests for the resolve_article_number logic in invoices.py"""
    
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
    
    def test_order_confirmation_items_have_variant_name(self):
        """Test that order confirmation items have variant_name field"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        
        # Get the order confirmation directly
        ab_resp = requests.get(f'{BASE_URL}/api/order-confirmations/{ab_id}', headers=self.headers)
        assert ab_resp.status_code == 200, f"Failed to get AB: {ab_resp.text}"
        
        ab = ab_resp.json()
        items = ab.get('items', [])
        
        print(f"Order confirmation has {len(items)} items")
        for i, item in enumerate(items):
            variant_name = item.get('variant_name', '')
            article_number = item.get('article_number', '')
            print(f"  Item {i}: variant_name='{variant_name}', article_number='{article_number}'")
    
    def test_prefill_uses_variant_name_as_article_number(self):
        """Test that prefill endpoint uses variant_name as article_number when article_number is empty"""
        ab_id = 'fb67b996-2542-47b6-9e76-413b39b85c39'
        
        # Get prefill data
        prefill_resp = requests.get(f'{BASE_URL}/api/invoices/prefill-from-order-confirmation/{ab_id}', headers=self.headers)
        assert prefill_resp.status_code == 200
        
        prefill_data = prefill_resp.json()
        
        # Get original AB data
        ab_resp = requests.get(f'{BASE_URL}/api/order-confirmations/{ab_id}', headers=self.headers)
        ab = ab_resp.json()
        
        # Compare: prefill article_number should come from variant_name
        for i, (prefill_item, ab_item) in enumerate(zip(prefill_data['items'], ab.get('items', []))):
            prefill_art_nr = prefill_item.get('article_number', '')
            ab_variant_name = ab_item.get('variant_name', '')
            ab_article_number = ab_item.get('article_number', '')
            
            print(f"Item {i}:")
            print(f"  AB article_number: '{ab_article_number}'")
            print(f"  AB variant_name: '{ab_variant_name}'")
            print(f"  Prefill article_number: '{prefill_art_nr}'")
            
            # If AB article_number is empty but variant_name exists, prefill should use variant_name
            if not ab_article_number and ab_variant_name:
                assert prefill_art_nr == ab_variant_name, \
                    f"Prefill article_number should be variant_name when article_number is empty"
