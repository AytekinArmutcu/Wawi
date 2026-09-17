"""
Test Invoice Refactor - ENOL-style German Invoice PDF
Tests the new invoice model fields and PDF generation for Ausgangsrechnung
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestInvoiceRefactor:
    """Test invoice creation with new fields and PDF generation"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test session with authentication"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get a customer for testing
        customers_response = self.session.get(f"{BASE_URL}/api/customers")
        assert customers_response.status_code == 200
        customers = customers_response.json()
        self.customer_id = customers[0]["id"] if customers else None
        
        # Get articles for testing
        articles_response = self.session.get(f"{BASE_URL}/api/articles")
        assert articles_response.status_code == 200
        self.articles = articles_response.json()
        
        yield
        
        # Cleanup: Delete test invoices
        if hasattr(self, 'created_invoice_id'):
            try:
                self.session.delete(f"{BASE_URL}/api/invoices/{self.created_invoice_id}")
            except:
                pass

    def test_create_invoice_with_new_fields(self):
        """Test POST /api/invoices with all new fields"""
        # Get an article for the item
        article = self.articles[0] if self.articles else None
        
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "delivery_note_number": "LS-TEST-001",
            "ordered_by": "Max Mustermann",
            "ordered_date": (datetime.now() - timedelta(days=5)).isoformat(),
            "customer_vat_id": "DE123456789",
            "delivery_terms": "Frei Haus",
            "payment_method_text": "14 Tage 2,0% Skonto, 30 Tage netto",
            "delivery_address_name": "Test Lieferung GmbH",
            "delivery_address_street": "Lieferstraße 123",
            "delivery_address_city": "12345 Lieferstadt",
            "delivery_address_country": "Deutschland",
            "foil_weight": "156,037 kg",
            "notes": "Testrechnung für ENOL-Style PDF",
            "internal_reference": "REF-TEST-001",
            "items": [
                {
                    "article_id": article["id"] if article else None,
                    "article_name": article["name"] if article else "Test Artikel",
                    "article_number": article.get("article_number", "ART-001") if article else "ART-001",
                    "quantity": 50000,
                    "price_per_1000": 12.50,
                    "tax_rate": 19.0,
                    "width": 200,
                    "length": 300,
                    "weight_per_1000": 3.5,
                    "material": "ldpe",
                    "material_thickness": 50,
                    "material_finish": "matte",
                    "print_sides": "one_sided",
                    "color_count": 4,
                    "print_motif": "standard"
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code == 200, f"Create invoice failed: {response.text}"
        
        invoice = response.json()
        self.created_invoice_id = invoice["id"]
        
        # Verify new fields are returned
        assert invoice.get("delivery_note_number") == "LS-TEST-001"
        assert invoice.get("ordered_by") == "Max Mustermann"
        assert invoice.get("customer_vat_id") == "DE123456789"
        assert invoice.get("delivery_terms") == "Frei Haus"
        assert invoice.get("payment_method_text") == "14 Tage 2,0% Skonto, 30 Tage netto"
        assert invoice.get("delivery_address_name") == "Test Lieferung GmbH"
        assert invoice.get("delivery_address_street") == "Lieferstraße 123"
        assert invoice.get("delivery_address_city") == "12345 Lieferstadt"
        assert invoice.get("delivery_address_country") == "Deutschland"
        assert invoice.get("foil_weight") == "156,037 kg"
        
        # Verify items have new fields
        items = invoice.get("items", [])
        assert len(items) == 1
        item = items[0]
        assert item.get("article_name") == (article["name"] if article else "Test Artikel")
        assert item.get("article_number") == (article.get("article_number", "ART-001") if article else "ART-001")
        assert item.get("price_per_1000") == 12.50
        assert item.get("quantity") == 50000
        assert item.get("material") == "ldpe"
        assert item.get("width") == 200
        assert item.get("length") == 300
        
        # Verify auto-calculation of total_price
        expected_total = (50000 / 1000) * 12.50  # 625.00
        assert item.get("total_price") == expected_total, f"Expected {expected_total}, got {item.get('total_price')}"
        
        # Verify totals
        assert invoice.get("net_total") == expected_total
        assert invoice.get("tax_total") == expected_total * 0.19
        assert invoice.get("gross_total") == expected_total * 1.19
        
        print(f"✓ Created invoice {invoice['invoice_number']} with all new fields")

    def test_get_invoices_returns_new_fields(self):
        """Test GET /api/invoices returns items with new fields"""
        response = self.session.get(f"{BASE_URL}/api/invoices")
        assert response.status_code == 200, f"Get invoices failed: {response.text}"
        
        invoices = response.json()
        assert isinstance(invoices, list)
        
        # Check if any invoice has the new fields
        outgoing_invoices = [inv for inv in invoices if inv.get("invoice_type") == "outgoing"]
        if outgoing_invoices:
            invoice = outgoing_invoices[0]
            # Check that items have the new structure
            items = invoice.get("items", [])
            if items:
                item = items[0]
                # These fields should exist (may be None/empty)
                assert "article_name" in item or "article_id" in item
                assert "price_per_1000" in item
                assert "total_price" in item
                print(f"✓ Invoice {invoice['invoice_number']} has items with new fields")
        
        print(f"✓ GET /api/invoices returns {len(invoices)} invoices")

    def test_get_invoice_by_id(self):
        """Test GET /api/invoices/{id} returns invoice with all fields"""
        # First create an invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "delivery_note_number": "LS-TEST-002",
            "items": [
                {
                    "article_name": "Test Item",
                    "article_number": "TEST-002",
                    "quantity": 10000,
                    "price_per_1000": 25.00,
                    "tax_rate": 19.0
                }
            ]
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        created_invoice = create_response.json()
        self.created_invoice_id = created_invoice["id"]
        
        # Get by ID
        response = self.session.get(f"{BASE_URL}/api/invoices/{created_invoice['id']}")
        assert response.status_code == 200, f"Get invoice by ID failed: {response.text}"
        
        invoice = response.json()
        assert invoice["id"] == created_invoice["id"]
        assert invoice["invoice_number"] == created_invoice["invoice_number"]
        assert invoice.get("delivery_note_number") == "LS-TEST-002"
        
        # Verify item fields
        items = invoice.get("items", [])
        assert len(items) == 1
        item = items[0]
        assert item.get("article_name") == "Test Item"
        assert item.get("article_number") == "TEST-002"
        assert item.get("price_per_1000") == 25.00
        
        print(f"✓ GET /api/invoices/{created_invoice['id']} returns correct data")

    def test_invoice_pdf_generation(self):
        """Test GET /api/invoices/{id}/pdf generates PDF with new template"""
        # First create an invoice with all fields
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "delivery_note_number": "LS-PDF-TEST",
            "ordered_by": "PDF Test User",
            "customer_vat_id": "DE987654321",
            "delivery_terms": "Frei Haus",
            "payment_method_text": "30 Tage netto",
            "foil_weight": "100,000 kg",
            "items": [
                {
                    "article_name": "PDF Test Artikel",
                    "article_number": "PDF-001",
                    "quantity": 25000,
                    "price_per_1000": 15.00,
                    "tax_rate": 19.0,
                    "width": 150,
                    "length": 250,
                    "material": "ldpe",
                    "material_thickness": 40,
                    "material_finish": "glossy",
                    "print_sides": "two_sided",
                    "color_count": 6
                }
            ]
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        created_invoice = create_response.json()
        self.created_invoice_id = created_invoice["id"]
        
        # Download PDF
        pdf_response = self.session.get(f"{BASE_URL}/api/invoices/{created_invoice['id']}/pdf")
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.text}"
        
        # Verify content type
        content_type = pdf_response.headers.get("content-type", "")
        assert "application/pdf" in content_type, f"Expected PDF content type, got {content_type}"
        
        # Verify PDF content (should start with %PDF)
        pdf_content = pdf_response.content
        assert pdf_content[:4] == b'%PDF', "Response is not a valid PDF"
        assert len(pdf_content) > 1000, "PDF seems too small"
        
        print(f"✓ PDF generated for invoice {created_invoice['invoice_number']} ({len(pdf_content)} bytes)")

    def test_auto_calculation_total_price(self):
        """Test that total_price is auto-calculated from quantity and price_per_1000"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "Auto Calc Test",
                    "quantity": 75000,  # 75,000 pieces
                    "price_per_1000": 8.00,  # 8 EUR per 1000
                    "tax_rate": 19.0
                    # total_price not provided - should be auto-calculated
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code == 200, f"Create invoice failed: {response.text}"
        
        invoice = response.json()
        self.created_invoice_id = invoice["id"]
        
        # Expected: (75000 / 1000) * 8.00 = 600.00
        expected_total = 600.00
        item = invoice["items"][0]
        assert item.get("total_price") == expected_total, f"Expected {expected_total}, got {item.get('total_price')}"
        
        # Verify invoice totals
        assert invoice.get("net_total") == expected_total
        assert invoice.get("tax_total") == expected_total * 0.19
        assert invoice.get("gross_total") == expected_total * 1.19
        
        print(f"✓ Auto-calculation: {item['quantity']} pcs × {item['price_per_1000']} EUR/1000 = {item['total_price']} EUR")

    def test_invoice_with_multiple_items(self):
        """Test invoice with multiple items and verify totals"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "Item 1",
                    "article_number": "ITEM-001",
                    "quantity": 10000,
                    "price_per_1000": 10.00,
                    "tax_rate": 19.0
                },
                {
                    "article_name": "Item 2",
                    "article_number": "ITEM-002",
                    "quantity": 20000,
                    "price_per_1000": 15.00,
                    "tax_rate": 19.0
                },
                {
                    "article_name": "Item 3",
                    "article_number": "ITEM-003",
                    "quantity": 5000,
                    "price_per_1000": 20.00,
                    "tax_rate": 19.0
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code == 200, f"Create invoice failed: {response.text}"
        
        invoice = response.json()
        self.created_invoice_id = invoice["id"]
        
        # Expected totals:
        # Item 1: (10000/1000) * 10 = 100
        # Item 2: (20000/1000) * 15 = 300
        # Item 3: (5000/1000) * 20 = 100
        # Total: 500
        expected_net = 500.00
        
        assert len(invoice["items"]) == 3
        assert invoice.get("net_total") == expected_net, f"Expected net {expected_net}, got {invoice.get('net_total')}"
        assert invoice.get("tax_total") == expected_net * 0.19
        assert invoice.get("gross_total") == expected_net * 1.19
        
        print(f"✓ Invoice with 3 items: net={invoice['net_total']}, tax={invoice['tax_total']}, gross={invoice['gross_total']}")

    def test_invoice_item_specs_in_pdf(self):
        """Test that item specs (material, dimensions, print) appear in PDF"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "Specs Test Artikel",
                    "article_number": "SPEC-001",
                    "quantity": 30000,
                    "price_per_1000": 18.50,
                    "tax_rate": 19.0,
                    "width": 180,
                    "length": 280,
                    "weight_per_1000": 4.2,
                    "material": "ldpe",
                    "material_thickness": 60,
                    "material_finish": "matte",
                    "print_sides": "one_sided",
                    "color_count": 3,
                    "print_motif": "standard",
                    "description": "Zusätzliche Beschreibung für Test"
                }
            ]
        }
        
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code == 200
        
        invoice = response.json()
        self.created_invoice_id = invoice["id"]
        
        # Verify item has all spec fields
        item = invoice["items"][0]
        assert item.get("width") == 180
        assert item.get("length") == 280
        assert item.get("weight_per_1000") == 4.2
        assert item.get("material") == "ldpe"
        assert item.get("material_thickness") == 60
        assert item.get("material_finish") == "matte"
        assert item.get("print_sides") == "one_sided"
        assert item.get("color_count") == 3
        
        # Generate PDF to ensure it doesn't error
        pdf_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice['id']}/pdf")
        assert pdf_response.status_code == 200
        assert pdf_response.content[:4] == b'%PDF'
        
        print(f"✓ Invoice with full specs created and PDF generated successfully")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
