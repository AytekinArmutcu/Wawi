"""
Phase 4: Vorkasse & Schlussrechnung Tests
Tests for prepayment (Vorkasse) and final invoice (Schlussrechnung) functionality.

Features tested:
- POST /api/invoices/{id}/mark-vorkasse - Mark invoice as prepayment
- POST /api/invoices/{id}/create-final-invoice - Create final invoice from prepayment
- Vorkasse-Rechnung fields: is_vorkasse, vorkasse_amount, status=paid
- Schlussrechnung fields: is_final_invoice, vorkasse_invoice_id/number, vorkasse_difference
- Bidirectional linking between Vorkasse and Schlussrechnung
- Skonto config applied to Schlussrechnung
- Error handling: 404 for non-existent, 400 for non-Vorkasse invoice
"""

import pytest
import requests
import os
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestVorkasseSchlussrechnung:
    """Tests for Vorkasse (prepayment) and Schlussrechnung (final invoice) functionality"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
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
        
        # Get or create a test customer
        customers_response = self.session.get(f"{BASE_URL}/api/customers")
        customers = customers_response.json()
        if customers:
            self.customer_id = customers[0]["id"]
        else:
            # Create a test customer
            customer_response = self.session.post(f"{BASE_URL}/api/customers", json={
                "company_name": "TEST_Vorkasse_Customer",
                "first_name": "Test",
                "last_name": "Customer",
                "email": "test@vorkasse.de"
            })
            self.customer_id = customer_response.json()["id"]
        
        yield
        
        # Cleanup: Delete test invoices created during tests
        # (Optional - can be done if needed)
    
    def create_test_invoice(self, payment_terms="net_30"):
        """Helper: Create a test outgoing invoice"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": payment_terms,
            "items": [
                {
                    "article_name": "TEST_Vorkasse_Article",
                    "article_number": "VK-001",
                    "quantity": 10000,
                    "price_per_1000": 50.0,
                    "total_price": 500.0,
                    "tax_rate": 19.0
                }
            ],
            "notes": "Test invoice for Vorkasse testing"
        }
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code == 200, f"Failed to create invoice: {response.text}"
        return response.json()
    
    # ============================================================================
    # MARK-VORKASSE ENDPOINT TESTS
    # ============================================================================
    
    def test_mark_vorkasse_success(self):
        """Test: POST /api/invoices/{id}/mark-vorkasse marks invoice as prepayment"""
        # Create invoice
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse
        vorkasse_data = {
            "vorkasse_amount": 595.0,  # gross total (500 * 1.19)
            "vorkasse_paid_date": "2026-01-15"
        }
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json=vorkasse_data)
        
        assert response.status_code == 200, f"Mark vorkasse failed: {response.text}"
        result = response.json()
        assert result["message"] == "Vorkasse vermerkt"
        assert result["vorkasse_amount"] == 595.0
        
        # Verify invoice was updated
        get_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        assert get_response.status_code == 200
        updated_invoice = get_response.json()
        
        assert updated_invoice["is_vorkasse"] == True
        assert updated_invoice["vorkasse_amount"] == 595.0
        assert updated_invoice["status"] == "paid"
        assert updated_invoice["paid_amount"] == 595.0
        assert updated_invoice["paid_date"] == "2026-01-15"
        
        # Verify payment entry was added
        assert len(updated_invoice.get("payments", [])) >= 1
        payment = updated_invoice["payments"][-1]
        assert payment["amount"] == 595.0
        assert payment["notes"] == "Vorkasse"
        
        print(f"✓ Invoice {updated_invoice['invoice_number']} marked as Vorkasse successfully")
    
    def test_mark_vorkasse_default_date(self):
        """Test: mark-vorkasse uses today's date if not provided"""
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse without date
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 100.0
        })
        
        assert response.status_code == 200
        
        # Verify date is today
        get_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        updated_invoice = get_response.json()
        today = datetime.now().strftime("%Y-%m-%d")
        assert updated_invoice["paid_date"] == today
        
        print("✓ Vorkasse uses today's date when not provided")
    
    def test_mark_vorkasse_404_nonexistent(self):
        """Test: mark-vorkasse returns 404 for non-existent invoice"""
        response = self.session.post(f"{BASE_URL}/api/invoices/nonexistent-id-12345/mark-vorkasse", json={
            "vorkasse_amount": 100.0
        })
        
        assert response.status_code == 404
        assert "nicht gefunden" in response.json().get("detail", "").lower() or "not found" in response.json().get("detail", "").lower()
        
        print("✓ mark-vorkasse returns 404 for non-existent invoice")
    
    # ============================================================================
    # CREATE-FINAL-INVOICE ENDPOINT TESTS
    # ============================================================================
    
    def test_create_final_invoice_success(self):
        """Test: POST /api/invoices/{id}/create-final-invoice creates Schlussrechnung"""
        # Create and mark invoice as Vorkasse
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.0,
            "vorkasse_paid_date": "2026-01-15"
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        
        assert response.status_code == 200, f"Create final invoice failed: {response.text}"
        result = response.json()
        
        assert result["message"] == "Schlussrechnung erstellt"
        assert "invoice_id" in result
        assert "invoice_number" in result
        assert result["vorkasse_amount"] == 595.0
        assert "final_amount" in result
        assert "difference" in result
        assert result["difference_label"] in ["Nachzahlung", "Gutschrift", "Ausgeglichen"]
        
        final_invoice_id = result["invoice_id"]
        
        # Verify final invoice was created correctly
        get_response = self.session.get(f"{BASE_URL}/api/invoices/{final_invoice_id}")
        assert get_response.status_code == 200
        final_invoice = get_response.json()
        
        assert final_invoice["is_final_invoice"] == True
        assert final_invoice["vorkasse_invoice_id"] == invoice_id
        assert final_invoice["vorkasse_invoice_number"] == invoice["invoice_number"]
        assert final_invoice["vorkasse_amount"] == 595.0
        assert final_invoice["vorkasse_difference"] is not None
        
        # Verify Vorkasse amount is pre-loaded as first payment
        assert len(final_invoice.get("payments", [])) >= 1
        first_payment = final_invoice["payments"][0]
        assert first_payment["amount"] == 595.0
        assert "Vorkasse" in first_payment["notes"]
        
        print(f"✓ Schlussrechnung {final_invoice['invoice_number']} created successfully")
        print(f"  - Vorkasse: {result['vorkasse_amount']} EUR")
        print(f"  - Final amount: {result['final_amount']} EUR")
        print(f"  - Difference: {result['difference']} EUR ({result['difference_label']})")
        
        return invoice_id, final_invoice_id
    
    def test_create_final_invoice_bidirectional_linking(self):
        """Test: Vorkasse-Rechnung gets linked to Schlussrechnung after creation"""
        # Create and mark invoice as Vorkasse
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.0
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        assert response.status_code == 200
        result = response.json()
        final_invoice_id = result["invoice_id"]
        final_invoice_number = result["invoice_number"]
        
        # Verify Vorkasse invoice now has reference to final invoice
        get_vorkasse = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        vorkasse_invoice = get_vorkasse.json()
        
        assert vorkasse_invoice["vorkasse_invoice_id"] == final_invoice_id
        assert vorkasse_invoice["vorkasse_invoice_number"] == final_invoice_number
        
        print("✓ Bidirectional linking verified:")
        print(f"  - Vorkasse {vorkasse_invoice['invoice_number']} → Schlussrechnung {final_invoice_number}")
        print(f"  - Schlussrechnung {final_invoice_number} → Vorkasse {vorkasse_invoice['invoice_number']}")
    
    def test_create_final_invoice_difference_nachzahlung(self):
        """Test: Schlussrechnung calculates positive difference (Nachzahlung)"""
        # Create invoice with higher value
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "TEST_High_Value_Article",
                    "quantity": 10000,
                    "price_per_1000": 100.0,
                    "total_price": 1000.0,
                    "tax_rate": 19.0
                }
            ]
        }
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse with lower amount (partial prepayment)
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 500.0  # Less than gross total (1190)
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        result = response.json()
        
        assert result["difference"] > 0, "Difference should be positive (Nachzahlung)"
        assert result["difference_label"] == "Nachzahlung"
        
        print(f"✓ Nachzahlung calculated: {result['difference']} EUR")
    
    def test_create_final_invoice_difference_gutschrift(self):
        """Test: Schlussrechnung calculates negative difference (Gutschrift)"""
        # Create invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [
                {
                    "article_name": "TEST_Low_Value_Article",
                    "quantity": 1000,
                    "price_per_1000": 50.0,
                    "total_price": 50.0,
                    "tax_rate": 19.0
                }
            ]
        }
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        
        # Mark as Vorkasse with higher amount (overpayment)
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 100.0  # More than gross total (59.5)
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        result = response.json()
        
        assert result["difference"] < 0, "Difference should be negative (Gutschrift)"
        assert result["difference_label"] == "Gutschrift"
        
        print(f"✓ Gutschrift calculated: {result['difference']} EUR")
    
    def test_create_final_invoice_difference_ausgeglichen(self):
        """Test: Schlussrechnung calculates zero difference (Ausgeglichen)"""
        # Create invoice
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        # Calculate exact gross total
        gross_total = 500.0 * 1.19  # 595.0
        
        # Mark as Vorkasse with exact amount
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": gross_total
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        result = response.json()
        
        assert result["difference"] == 0, "Difference should be zero (Ausgeglichen)"
        assert result["difference_label"] == "Ausgeglichen"
        
        print("✓ Ausgeglichen calculated: difference = 0")
    
    def test_create_final_invoice_skonto_applied(self):
        """Test: Schlussrechnung gets skonto config based on payment_terms"""
        # Create invoice with net_30 (should get skonto)
        invoice = self.create_test_invoice(payment_terms="net_30")
        invoice_id = invoice["id"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.0
        })
        
        # Create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        result = response.json()
        final_invoice_id = result["invoice_id"]
        
        # Verify skonto config on final invoice
        get_response = self.session.get(f"{BASE_URL}/api/invoices/{final_invoice_id}")
        final_invoice = get_response.json()
        
        assert final_invoice["skonto_days"] == 14
        assert final_invoice["skonto_percentage"] == 2.0
        assert final_invoice["skonto_deadline"] is not None
        
        print("✓ Skonto config applied to Schlussrechnung:")
        print(f"  - skonto_days: {final_invoice['skonto_days']}")
        print(f"  - skonto_percentage: {final_invoice['skonto_percentage']}%")
    
    def test_create_final_invoice_404_nonexistent(self):
        """Test: create-final-invoice returns 404 for non-existent invoice"""
        response = self.session.post(f"{BASE_URL}/api/invoices/nonexistent-id-12345/create-final-invoice", json={})
        
        assert response.status_code == 404
        
        print("✓ create-final-invoice returns 404 for non-existent invoice")
    
    def test_create_final_invoice_400_not_vorkasse(self):
        """Test: create-final-invoice returns 400 for non-Vorkasse invoice"""
        # Create invoice but don't mark as Vorkasse
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        # Try to create final invoice
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        
        assert response.status_code == 400
        detail = response.json().get("detail", "").lower()
        assert "keine vorkasse" in detail or "vorkasse" in detail
        
        print("✓ create-final-invoice returns 400 for non-Vorkasse invoice")
    
    # ============================================================================
    # PAYMENT-INFO ENDPOINT TESTS (Vorkasse fields)
    # ============================================================================
    
    def test_payment_info_includes_vorkasse_fields(self):
        """Test: GET /api/invoices/{id}/payment-info includes Vorkasse fields"""
        # Create and mark as Vorkasse
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.0
        })
        
        # Get payment info
        response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert response.status_code == 200
        info = response.json()
        
        assert "is_vorkasse" in info
        assert info["is_vorkasse"] == True
        assert "vorkasse_amount" in info
        assert info["vorkasse_amount"] == 595.0
        
        print("✓ payment-info includes Vorkasse fields")
    
    def test_payment_info_includes_final_invoice_fields(self):
        """Test: GET /api/invoices/{id}/payment-info includes final invoice fields"""
        # Create Vorkasse and final invoice
        invoice = self.create_test_invoice()
        invoice_id = invoice["id"]
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/mark-vorkasse", json={
            "vorkasse_amount": 595.0
        })
        
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/create-final-invoice", json={})
        final_invoice_id = response.json()["invoice_id"]
        
        # Get payment info for final invoice
        info_response = self.session.get(f"{BASE_URL}/api/invoices/{final_invoice_id}/payment-info")
        assert info_response.status_code == 200
        info = info_response.json()
        
        assert "is_final_invoice" in info
        assert info["is_final_invoice"] == True
        assert "vorkasse_invoice_number" in info
        assert "vorkasse_difference" in info
        
        print("✓ payment-info includes final invoice fields")


class TestVorkasseEdgeCases:
    """Edge case tests for Vorkasse functionality"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert login_response.status_code == 200
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        customers_response = self.session.get(f"{BASE_URL}/api/customers")
        customers = customers_response.json()
        self.customer_id = customers[0]["id"] if customers else None
    
    def test_vorkasse_with_zero_amount(self):
        """Test: Vorkasse with zero amount"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [{"article_name": "TEST_Zero", "quantity": 1000, "price_per_1000": 10.0, "total_price": 10.0, "tax_rate": 19.0}]
        }
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        
        # Mark with zero amount
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice['id']}/mark-vorkasse", json={
            "vorkasse_amount": 0
        })
        
        assert response.status_code == 200
        print("✓ Vorkasse with zero amount accepted")
    
    def test_final_invoice_with_custom_items(self):
        """Test: Create final invoice with custom items (different from original)"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": self.customer_id,
            "payment_terms": "net_30",
            "items": [{"article_name": "TEST_Original", "quantity": 1000, "price_per_1000": 50.0, "total_price": 50.0, "tax_rate": 19.0}]
        }
        response = self.session.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        
        self.session.post(f"{BASE_URL}/api/invoices/{invoice['id']}/mark-vorkasse", json={
            "vorkasse_amount": 59.5
        })
        
        # Create final invoice with different items
        custom_items = [
            {"article_name": "TEST_Final_Item", "quantity": 2000, "price_per_1000": 100.0, "total_price": 200.0, "tax_rate": 19.0}
        ]
        response = self.session.post(f"{BASE_URL}/api/invoices/{invoice['id']}/create-final-invoice", json={
            "final_items": custom_items,
            "notes": "Custom final invoice"
        })
        
        assert response.status_code == 200
        result = response.json()
        
        # Final amount should be based on custom items (200 * 1.19 = 238)
        assert result["final_amount"] == 238.0
        assert result["difference"] == 238.0 - 59.5  # 178.5
        
        print(f"✓ Final invoice with custom items: final_amount={result['final_amount']}, difference={result['difference']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
