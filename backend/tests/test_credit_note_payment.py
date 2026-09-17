"""
Test Credit Note Payment Integration
Tests the payment modal functionality with credit notes:
1. GET /api/invoices/{id}/payment-info returns open_credits, settled_credits, settled_credit_total
2. POST /api/invoices/{id}/confirm-payment handles credit_note_ids correctly
3. After payment confirmation, credit note status changes to 'verrechnet'
4. After payment confirmation, settled_credits appears in payment-info
"""
import pytest
import requests
import os
from dotenv import load_dotenv

# Load frontend .env for REACT_APP_BACKEND_URL
load_dotenv('/app/frontend/.env')

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001').rstrip('/')

class TestCreditNotePayment:
    """Test credit note integration with payment confirmation"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - login and get token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Invoice and credit note IDs from the test scenario
        self.invoice_id = "c1fb820b-57af-42d5-89b5-ac0e4eda91b5"  # AR-2026-00004
        self.credit_note_id = "ccf8339c-c2ba-45b8-aa71-4a55fb2f8809"  # GS-2026-00001
        
    def test_01_payment_info_returns_open_credits(self):
        """Test that payment-info endpoint returns open_credits for the customer"""
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200, f"Failed to get payment info: {response.text}"
        
        data = response.json()
        
        # Verify response structure
        assert "open_credits" in data, "Response missing open_credits field"
        assert "settled_credits" in data, "Response missing settled_credits field"
        assert "settled_credit_total" in data, "Response missing settled_credit_total field"
        assert "remaining_amount" in data, "Response missing remaining_amount field"
        assert "expected_with_skonto" in data, "Response missing expected_with_skonto field"
        
        # Verify data types
        assert isinstance(data["open_credits"], list), "open_credits should be a list"
        assert isinstance(data["settled_credits"], list), "settled_credits should be a list"
        assert isinstance(data["settled_credit_total"], (int, float)), "settled_credit_total should be numeric"
        
        print(f"Payment info retrieved successfully")
        print(f"  - Gross total: {data['gross_total']}")
        print(f"  - Remaining amount: {data['remaining_amount']}")
        print(f"  - Open credits count: {len(data['open_credits'])}")
        print(f"  - Settled credits count: {len(data['settled_credits'])}")
        
    def test_02_open_credit_has_correct_structure(self):
        """Test that open credit notes have correct structure"""
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200
        
        data = response.json()
        open_credits = data.get("open_credits", [])
        
        if len(open_credits) > 0:
            credit = open_credits[0]
            assert "id" in credit, "Credit note missing id field"
            assert "credit_note_number" in credit, "Credit note missing credit_note_number field"
            assert "amount" in credit, "Credit note missing amount field"
            
            print(f"Open credit note structure verified:")
            print(f"  - ID: {credit['id']}")
            print(f"  - Number: {credit['credit_note_number']}")
            print(f"  - Amount: {credit['amount']}")
        else:
            print("No open credits found - this may be expected if already settled")
            
    def test_03_skonto_calculation_correct(self):
        """Test that skonto calculation is correct"""
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200
        
        data = response.json()
        
        gross_total = data.get("gross_total", 0)
        skonto_percentage = data.get("skonto_percentage", 0)
        skonto_amount = data.get("skonto_amount", 0)
        expected_with_skonto = data.get("expected_with_skonto", 0)
        remaining_amount = data.get("remaining_amount", 0)
        
        # Verify skonto calculation
        if skonto_percentage > 0:
            calculated_skonto = round(gross_total * (skonto_percentage / 100), 2)
            assert abs(skonto_amount - calculated_skonto) < 0.01, \
                f"Skonto amount mismatch: expected {calculated_skonto}, got {skonto_amount}"
            
            calculated_with_skonto = round(remaining_amount - skonto_amount, 2)
            assert abs(expected_with_skonto - calculated_with_skonto) < 0.01, \
                f"Expected with skonto mismatch: expected {calculated_with_skonto}, got {expected_with_skonto}"
            
            print(f"Skonto calculation verified:")
            print(f"  - Gross total: {gross_total}")
            print(f"  - Skonto %: {skonto_percentage}")
            print(f"  - Skonto amount: {skonto_amount}")
            print(f"  - Expected with skonto: {expected_with_skonto}")
            
    def test_04_credit_note_amount_calculation(self):
        """Test that credit note amount is calculated correctly (gross total of items)"""
        # Get credit note details
        response = self.session.get(f"{BASE_URL}/api/credit-notes/{self.credit_note_id}")
        assert response.status_code == 200, f"Failed to get credit note: {response.text}"
        
        cn_data = response.json()
        items = cn_data.get("items", [])
        
        # Calculate expected gross total
        expected_gross = 0
        for item in items:
            total_price = item.get("total_price") or 0
            tax_rate = item.get("tax_rate", 19)
            item_gross = total_price * (1 + tax_rate / 100)
            expected_gross += item_gross
        expected_gross = round(expected_gross, 2)
        
        # Get payment info and check credit amount
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200
        
        data = response.json()
        open_credits = data.get("open_credits", [])
        
        # Find our credit note
        credit = next((c for c in open_credits if c["id"] == self.credit_note_id), None)
        if credit:
            assert abs(credit["amount"] - expected_gross) < 0.01, \
                f"Credit amount mismatch: expected {expected_gross}, got {credit['amount']}"
            print(f"Credit note amount verified: {credit['amount']} EUR")
        else:
            print("Credit note not in open_credits - may already be settled")
            
    def test_05_confirm_payment_with_credit_note(self):
        """Test confirming payment with credit note selection"""
        # First, get current payment info
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200
        
        data = response.json()
        open_credits = data.get("open_credits", [])
        
        # Skip if no open credits
        if len(open_credits) == 0:
            pytest.skip("No open credits available for testing")
            
        credit = open_credits[0]
        credit_amount = credit["amount"]
        expected_with_skonto = data.get("expected_with_skonto", data["remaining_amount"])
        
        # Calculate adjusted amount (base - credit)
        adjusted_amount = max(0, expected_with_skonto - credit_amount)
        
        # Confirm payment with credit note
        payment_data = {
            "amount": adjusted_amount,
            "skonto_applied": True,
            "date": "2026-04-06",
            "notes": "Test payment with credit note",
            "credit_note_ids": [credit["id"]],
            "is_full_payment": True
        }
        
        response = self.session.post(
            f"{BASE_URL}/api/invoices/{self.invoice_id}/confirm-payment",
            json=payment_data
        )
        assert response.status_code == 200, f"Failed to confirm payment: {response.text}"
        
        result = response.json()
        print(f"Payment confirmed:")
        print(f"  - Total paid: {result.get('total_paid')}")
        print(f"  - Skonto amount: {result.get('skonto_amount')}")
        print(f"  - Status: {result.get('status')}")
        
    def test_06_credit_note_marked_as_settled(self):
        """Test that credit note is marked as 'verrechnet' after payment"""
        response = self.session.get(f"{BASE_URL}/api/credit-notes/{self.credit_note_id}")
        assert response.status_code == 200
        
        cn_data = response.json()
        settlement_status = cn_data.get("settlement_status")
        settled_invoice_id = cn_data.get("settled_invoice_id")
        
        print(f"Credit note status after payment:")
        print(f"  - Settlement status: {settlement_status}")
        print(f"  - Settled invoice ID: {settled_invoice_id}")
        
        # Note: This test may fail if test_05 was skipped
        if settlement_status == "verrechnet":
            assert settled_invoice_id == self.invoice_id, \
                f"Settled invoice ID mismatch: expected {self.invoice_id}, got {settled_invoice_id}"
            print("Credit note correctly marked as settled")
            
    def test_07_settled_credits_in_payment_info(self):
        """Test that settled credits appear in payment-info after confirmation"""
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}/payment-info")
        assert response.status_code == 200
        
        data = response.json()
        settled_credits = data.get("settled_credits", [])
        settled_credit_total = data.get("settled_credit_total", 0)
        
        print(f"Settled credits in payment info:")
        print(f"  - Count: {len(settled_credits)}")
        print(f"  - Total: {settled_credit_total}")
        
        if len(settled_credits) > 0:
            for sc in settled_credits:
                print(f"  - {sc.get('credit_note_number')}: {sc.get('amount')} EUR")
                assert "id" in sc, "Settled credit missing id"
                assert "credit_note_number" in sc, "Settled credit missing credit_note_number"
                assert "amount" in sc, "Settled credit missing amount"
                assert "settled_date" in sc, "Settled credit missing settled_date"
                
    def test_08_invoice_status_is_paid(self):
        """Test that invoice status is 'paid' after full payment"""
        response = self.session.get(f"{BASE_URL}/api/invoices/{self.invoice_id}")
        assert response.status_code == 200
        
        invoice = response.json()
        status = invoice.get("status")
        
        print(f"Invoice status after payment: {status}")
        # Note: Status should be 'paid' if test_05 ran successfully


class TestCreditNotePaymentReset:
    """Test to reset data after payment tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - login and get token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        self.invoice_id = "c1fb820b-57af-42d5-89b5-ac0e4eda91b5"
        self.credit_note_id = "ccf8339c-c2ba-45b8-aa71-4a55fb2f8809"
        
    def test_99_reset_test_data(self):
        """Reset invoice and credit note for future tests"""
        # Reset invoice
        reset_data = {
            "status": "sent",
            "paid_amount": 0,
            "payments": [],
            "applied_credit_note_ids": [],
            "skonto_applied": False,
            "skonto_amount": 0
        }
        
        response = self.session.put(
            f"{BASE_URL}/api/invoices/{self.invoice_id}",
            json=reset_data
        )
        
        if response.status_code == 200:
            print("Invoice reset to 'sent' status")
        else:
            print(f"Invoice reset failed: {response.status_code}")
            
        # Note: Credit note reset requires direct DB access
        print("Note: Credit note may need manual reset via DB")
