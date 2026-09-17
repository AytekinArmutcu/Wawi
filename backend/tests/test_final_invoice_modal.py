"""
Test Final Invoice Modal Feature (Schlussrechnung)
Tests the creation of final invoices from Vorkasse invoices with editable items.
"""
import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestFinalInvoiceModal:
    """Tests for Final Invoice (Schlussrechnung) creation from Vorkasse invoices"""
    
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
        
        yield
        
        # Cleanup: Delete test invoices
        try:
            invoices = self.session.get(f"{BASE_URL}/api/invoices").json()
            for inv in invoices:
                if inv.get("notes") and "TEST_FINAL_INVOICE" in inv.get("notes", ""):
                    self.session.delete(f"{BASE_URL}/api/invoices/{inv['id']}")
        except:
            pass
    
    def test_create_invoice_and_mark_vorkasse(self):
        """Test creating an invoice and marking it as Vorkasse"""
        # Create a test invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Test Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Test invoice for Vorkasse"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200, f"Failed to create invoice: {create_response.text}"
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse
        vorkasse_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,  # 500 + 19% MwSt
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        assert vorkasse_response.status_code == 200, f"Failed to mark as Vorkasse: {vorkasse_response.text}"
        
        # Verify invoice is now Vorkasse
        get_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        assert get_response.status_code == 200
        updated_invoice = get_response.json()
        assert updated_invoice.get("is_vorkasse") == True
        assert updated_invoice.get("vorkasse_amount") == 595.00
        assert updated_invoice.get("status") == "paid"
        
        print(f"✓ Invoice {invoice['invoice_number']} created and marked as Vorkasse")
        return invoice_id
    
    def test_create_final_invoice_with_original_items(self):
        """Test creating final invoice without modifying items (uses original items)"""
        # First create and mark as Vorkasse
        invoice_id = self.test_create_invoice_and_mark_vorkasse()
        
        # Create final invoice without final_items (should use original items)
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "notes": "TEST_FINAL_INVOICE - Schlussrechnung test"
        })
        assert final_response.status_code == 200, f"Failed to create final invoice: {final_response.text}"
        
        result = final_response.json()
        assert "invoice_number" in result
        assert "final_amount" in result
        assert "vorkasse_amount" in result
        assert "difference" in result
        assert "difference_label" in result
        
        # Verify amounts
        assert result["vorkasse_amount"] == 595.00
        # Final amount should be same as original (500 * 1.19 = 595)
        assert abs(result["final_amount"] - 595.00) < 0.01
        # Difference should be 0 (Ausgeglichen)
        assert abs(result["difference"]) < 0.01
        assert result["difference_label"] == "Ausgeglichen"
        
        print(f"✓ Final invoice {result['invoice_number']} created with original items - Ausgeglichen")
    
    def test_create_final_invoice_with_modified_items_nachzahlung(self):
        """Test creating final invoice with increased quantity (Nachzahlung)"""
        # Create and mark as Vorkasse
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Nachzahlung Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Nachzahlung test"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse with 595 EUR
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        
        # Create final invoice with INCREASED quantity (15000 instead of 10000)
        final_items = [{
            "article_name": "TEST_FINAL_INVOICE Nachzahlung Article",
            "quantity": 15000,  # Increased from 10000
            "price_per_1000": 50.00,
            "total_price": 750.00,  # 15000/1000 * 50 = 750
            "tax_rate": 19.0
        }]
        
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "final_items": final_items,
            "notes": "TEST_FINAL_INVOICE - Nachzahlung due to increased quantity"
        })
        assert final_response.status_code == 200, f"Failed: {final_response.text}"
        
        result = final_response.json()
        # Final amount: 750 * 1.19 = 892.50
        assert abs(result["final_amount"] - 892.50) < 0.01
        # Difference: 892.50 - 595 = 297.50 (Nachzahlung)
        assert result["difference"] > 0
        assert abs(result["difference"] - 297.50) < 0.01
        assert result["difference_label"] == "Nachzahlung"
        
        print(f"✓ Final invoice {result['invoice_number']} created with Nachzahlung: {result['difference']:.2f} EUR")
    
    def test_create_final_invoice_with_modified_items_gutschrift(self):
        """Test creating final invoice with decreased quantity (Gutschrift)"""
        # Create and mark as Vorkasse
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Gutschrift Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Gutschrift test"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse with 595 EUR
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        
        # Create final invoice with DECREASED quantity (5000 instead of 10000)
        final_items = [{
            "article_name": "TEST_FINAL_INVOICE Gutschrift Article",
            "quantity": 5000,  # Decreased from 10000
            "price_per_1000": 50.00,
            "total_price": 250.00,  # 5000/1000 * 50 = 250
            "tax_rate": 19.0
        }]
        
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "final_items": final_items,
            "notes": "TEST_FINAL_INVOICE - Gutschrift due to decreased quantity"
        })
        assert final_response.status_code == 200, f"Failed: {final_response.text}"
        
        result = final_response.json()
        # Final amount: 250 * 1.19 = 297.50
        assert abs(result["final_amount"] - 297.50) < 0.01
        # Difference: 297.50 - 595 = -297.50 (Gutschrift)
        assert result["difference"] < 0
        assert abs(result["difference"] - (-297.50)) < 0.01
        assert result["difference_label"] == "Gutschrift"
        
        print(f"✓ Final invoice {result['invoice_number']} created with Gutschrift: {abs(result['difference']):.2f} EUR")
    
    def test_create_final_invoice_with_modified_price(self):
        """Test creating final invoice with modified price_per_1000"""
        # Create and mark as Vorkasse
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Price Change Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Price change test"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse with 595 EUR
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        
        # Create final invoice with INCREASED price (60 instead of 50)
        final_items = [{
            "article_name": "TEST_FINAL_INVOICE Price Change Article",
            "quantity": 10000,
            "price_per_1000": 60.00,  # Increased from 50
            "total_price": 600.00,  # 10000/1000 * 60 = 600
            "tax_rate": 19.0
        }]
        
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "final_items": final_items,
            "notes": "TEST_FINAL_INVOICE - Price increased"
        })
        assert final_response.status_code == 200, f"Failed: {final_response.text}"
        
        result = final_response.json()
        # Final amount: 600 * 1.19 = 714
        assert abs(result["final_amount"] - 714.00) < 0.01
        # Difference: 714 - 595 = 119 (Nachzahlung)
        assert result["difference"] > 0
        assert abs(result["difference"] - 119.00) < 0.01
        
        print(f"✓ Final invoice {result['invoice_number']} created with price change - Nachzahlung: {result['difference']:.2f} EUR")
    
    def test_create_final_invoice_non_vorkasse_fails(self):
        """Test that creating final invoice from non-Vorkasse invoice fails"""
        # Create a regular invoice (not Vorkasse)
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Regular Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Regular invoice (not Vorkasse)"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Try to create final invoice (should fail)
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "notes": "TEST_FINAL_INVOICE - Should fail"
        })
        assert final_response.status_code == 400, "Should fail for non-Vorkasse invoice"
        assert "keine Vorkasse" in final_response.json().get("detail", "").lower() or "vorkasse" in final_response.json().get("detail", "").lower()
        
        print("✓ Creating final invoice from non-Vorkasse invoice correctly fails")
    
    def test_create_final_invoice_with_multiple_items(self):
        """Test creating final invoice with multiple items"""
        # Create invoice with multiple items
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "TEST_FINAL_INVOICE Item 1",
                    "quantity": 5000,
                    "price_per_1000": 40.00,
                    "total_price": 200.00,
                    "tax_rate": 19.0
                },
                {
                    "article_name": "TEST_FINAL_INVOICE Item 2",
                    "quantity": 10000,
                    "price_per_1000": 30.00,
                    "total_price": 300.00,
                    "tax_rate": 19.0
                }
            ],
            "notes": "TEST_FINAL_INVOICE - Multiple items test"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert create_response.status_code == 200
        invoice = create_response.json()
        invoice_id = invoice["id"]
        
        # Original total: (200 + 300) * 1.19 = 595
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        
        # Modify both items
        final_items = [
            {
                "article_name": "TEST_FINAL_INVOICE Item 1",
                "quantity": 6000,  # Increased
                "price_per_1000": 40.00,
                "total_price": 240.00,
                "tax_rate": 19.0
            },
            {
                "article_name": "TEST_FINAL_INVOICE Item 2",
                "quantity": 8000,  # Decreased
                "price_per_1000": 35.00,  # Price increased
                "total_price": 280.00,
                "tax_rate": 19.0
            }
        ]
        
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "final_items": final_items,
            "notes": "TEST_FINAL_INVOICE - Multiple items modified"
        })
        assert final_response.status_code == 200, f"Failed: {final_response.text}"
        
        result = final_response.json()
        # Final amount: (240 + 280) * 1.19 = 618.80
        expected_final = (240 + 280) * 1.19
        assert abs(result["final_amount"] - expected_final) < 0.01
        # Difference: 618.80 - 595 = 23.80 (Nachzahlung)
        expected_diff = expected_final - 595
        assert abs(result["difference"] - expected_diff) < 0.01
        
        print(f"✓ Final invoice {result['invoice_number']} created with multiple modified items")
    
    def test_final_invoice_links_to_vorkasse(self):
        """Test that final invoice is properly linked to Vorkasse invoice"""
        # Create and mark as Vorkasse
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": "",
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_FINAL_INVOICE Link Test Article",
                "quantity": 10000,
                "price_per_1000": 50.00,
                "total_price": 500.00,
                "tax_rate": 19.0
            }],
            "notes": "TEST_FINAL_INVOICE - Link test"
        }
        
        create_response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = create_response.json()
        invoice_id = invoice["id"]
        original_number = invoice["invoice_number"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.00,
            "vorkasse_paid_date": datetime.now().strftime("%Y-%m-%d")
        })
        
        # Create final invoice
        final_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={
            "notes": "TEST_FINAL_INVOICE - Link test final"
        })
        assert final_response.status_code == 200
        result = final_response.json()
        final_invoice_id = result["invoice_id"]
        final_invoice_number = result["invoice_number"]
        
        # Verify final invoice has link to Vorkasse
        final_invoice = self.session.get(f"{BASE_URL}/api/invoices/{final_invoice_id}").json()
        assert final_invoice.get("is_final_invoice") == True
        assert final_invoice.get("vorkasse_invoice_id") == invoice_id
        assert final_invoice.get("vorkasse_invoice_number") == original_number
        
        # Verify Vorkasse invoice has link to final invoice
        vorkasse_invoice = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}").json()
        assert vorkasse_invoice.get("vorkasse_invoice_id") == final_invoice_id
        assert vorkasse_invoice.get("vorkasse_invoice_number") == final_invoice_number
        
        print(f"✓ Final invoice {final_invoice_number} properly linked to Vorkasse {original_number}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
