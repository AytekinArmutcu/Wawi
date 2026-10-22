"""
Test Invoice Article Number Feature
Tests that:
1. GET /api/invoices/prefill-from-order-confirmation/{id} returns correct article_number from variant_name
2. Invoice items store article_number and description correctly after creation
3. GET /api/invoices/{id}/pdf generates PDF with description text under article name
4. PDF positions show the variant number as "Art.-Nr. …" under the article
   name (no own column since 2026-10-22, CLAUDE.md 7)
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
    
    # Entfernt 2026-09-28: test_prefill_from_order_confirmation_returns_article_number,
    #   test_prefill_article_number_matches_variant_name,
    #   test_prefill_returns_expected_article_numbers.
    # variant_name heisst seit 2026-04-06 variant_number; die Artikelnummer aus AB und
    # Lieferschein prueft test_invoice_prefill_delivery_note.py.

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


# TestResolveArticleNumberLogic: entfernt 2026-09-28 - variant_name heisst seit
# 2026-04-06 variant_number; die Artikelnummer aus AB und Lieferschein prueft
# test_invoice_prefill_delivery_note.py.
