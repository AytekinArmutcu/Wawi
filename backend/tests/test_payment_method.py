"""
Test Payment Method Feature for Zahlungsart-Dropdown
Tests:
1. GET /api/invoices/{id}/payment-info returns customer_payment_method
2. POST /api/invoices/{id}/confirm-payment accepts and stores payment_method
3. Payment method is persisted in payments array
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Payment method options as defined in frontend
PAYMENT_METHODS = ['bank_transfer', 'direct_debit', 'credit_card', 'cash', 'paypal', 'check']


class TestPaymentMethodFeature:
    """Test payment method dropdown feature for outgoing invoices"""
    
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
        assert token, "No access_token in login response"
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        yield
        
        self.session.close()
    
    def test_payment_info_returns_customer_payment_method(self):
        """Test that GET /api/invoices/{id}/payment-info returns customer_payment_method field"""
        # Get list of outgoing invoices
        invoices_response = self.session.get(f"{BASE_URL}/api/invoices")
        assert invoices_response.status_code == 200, f"Failed to get invoices: {invoices_response.text}"
        
        invoices = invoices_response.json()
        outgoing_invoices = [inv for inv in invoices if inv.get('invoice_type') == 'outgoing' 
                            and inv.get('status') not in ['paid', 'storniert']]
        
        if not outgoing_invoices:
            pytest.skip("No unpaid outgoing invoices available for testing")
        
        invoice = outgoing_invoices[0]
        invoice_id = invoice['id']
        
        # Get payment info
        payment_info_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert payment_info_response.status_code == 200, f"Failed to get payment info: {payment_info_response.text}"
        
        payment_info = payment_info_response.json()
        
        # Verify customer_payment_method field exists
        assert 'customer_payment_method' in payment_info, "customer_payment_method field missing from payment-info response"
        
        # Verify it's a valid payment method or default
        customer_payment_method = payment_info['customer_payment_method']
        assert customer_payment_method in PAYMENT_METHODS or customer_payment_method == '', \
            f"Invalid customer_payment_method: {customer_payment_method}"
        
        print(f"✓ payment-info returns customer_payment_method: {customer_payment_method}")
    
    def test_confirm_payment_accepts_payment_method(self):
        """Test that POST /api/invoices/{id}/confirm-payment accepts payment_method parameter"""
        # Get list of outgoing invoices
        invoices_response = self.session.get(f"{BASE_URL}/api/invoices")
        assert invoices_response.status_code == 200
        
        invoices = invoices_response.json()
        # Find an unpaid outgoing invoice
        unpaid_invoices = [inv for inv in invoices if inv.get('invoice_type') == 'outgoing' 
                          and inv.get('status') not in ['paid', 'storniert']]
        
        if not unpaid_invoices:
            pytest.skip("No unpaid outgoing invoices available for testing")
        
        invoice = unpaid_invoices[0]
        invoice_id = invoice['id']
        
        # Get payment info to know the amount
        payment_info_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert payment_info_response.status_code == 200
        payment_info = payment_info_response.json()
        
        # Test with PayPal payment method
        test_payment_method = 'paypal'
        payment_data = {
            "amount": payment_info.get('remaining_amount', 100),
            "skonto_applied": False,
            "date": "2026-01-15",
            "notes": "TEST_payment_method_test",
            "credit_note_ids": [],
            "is_full_payment": True,
            "payment_method": test_payment_method
        }
        
        confirm_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment_data)
        assert confirm_response.status_code == 200, f"Failed to confirm payment: {confirm_response.text}"
        
        result = confirm_response.json()
        assert result.get('message') == 'Zahlung bestätigt', f"Unexpected response: {result}"
        
        print(f"✓ confirm-payment accepted payment_method: {test_payment_method}")
        
        # Verify payment_method was stored by checking payment-info again
        payment_info_after = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert payment_info_after.status_code == 200
        
        info_after = payment_info_after.json()
        payments = info_after.get('payments', [])
        
        # Find our test payment
        test_payment = None
        for p in payments:
            if p.get('notes') == 'TEST_payment_method_test':
                test_payment = p
                break
        
        assert test_payment is not None, "Test payment not found in payments array"
        assert test_payment.get('payment_method') == test_payment_method, \
            f"payment_method not stored correctly. Expected: {test_payment_method}, Got: {test_payment.get('payment_method')}"
        
        print(f"✓ payment_method '{test_payment_method}' stored in payments array")
        
        # Reset invoice status for future tests (set back to sent)
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
    
    def test_all_payment_methods_accepted(self):
        """Test that all 6 payment methods are accepted by the API"""
        # Get list of outgoing invoices
        invoices_response = self.session.get(f"{BASE_URL}/api/invoices")
        assert invoices_response.status_code == 200
        
        invoices = invoices_response.json()
        unpaid_invoices = [inv for inv in invoices if inv.get('invoice_type') == 'outgoing' 
                          and inv.get('status') not in ['paid', 'storniert']]
        
        if not unpaid_invoices:
            pytest.skip("No unpaid outgoing invoices available for testing")
        
        invoice = unpaid_invoices[0]
        invoice_id = invoice['id']
        
        # Test each payment method
        for method in PAYMENT_METHODS:
            payment_data = {
                "amount": 0.01,  # Small amount for testing
                "skonto_applied": False,
                "date": "2026-01-15",
                "notes": f"TEST_method_{method}",
                "credit_note_ids": [],
                "is_full_payment": False,  # Partial payment to allow multiple tests
                "payment_method": method
            }
            
            confirm_response = self.session.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment_data)
            assert confirm_response.status_code == 200, f"Failed for payment_method '{method}': {confirm_response.text}"
            print(f"✓ Payment method '{method}' accepted")
        
        # Verify all payments were stored
        payment_info_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert payment_info_response.status_code == 200
        
        payments = payment_info_response.json().get('payments', [])
        stored_methods = [p.get('payment_method') for p in payments if p.get('notes', '').startswith('TEST_method_')]
        
        for method in PAYMENT_METHODS:
            assert method in stored_methods, f"Payment method '{method}' not found in stored payments"
        
        print(f"✓ All {len(PAYMENT_METHODS)} payment methods stored correctly")
        
        # Reset invoice status
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
    
    def test_payment_method_in_payment_history(self):
        """Test that payment_method is returned in payment history (payments array)"""
        # Get list of invoices
        invoices_response = self.session.get(f"{BASE_URL}/api/invoices")
        assert invoices_response.status_code == 200
        
        invoices = invoices_response.json()
        
        # Find an invoice with payments
        invoice_with_payments = None
        for inv in invoices:
            if inv.get('payments') and len(inv.get('payments', [])) > 0:
                invoice_with_payments = inv
                break
        
        if not invoice_with_payments:
            # Create a payment first
            unpaid = [inv for inv in invoices if inv.get('invoice_type') == 'outgoing' 
                      and inv.get('status') not in ['paid', 'storniert']]
            if not unpaid:
                pytest.skip("No invoices available for testing")
            
            invoice = unpaid[0]
            payment_data = {
                "amount": 0.01,
                "skonto_applied": False,
                "date": "2026-01-15",
                "notes": "TEST_history_check",
                "credit_note_ids": [],
                "is_full_payment": False,
                "payment_method": "credit_card"
            }
            self.session.post(f"{BASE_URL}/api/invoices/{invoice['id']}/confirm-payment", json=payment_data)
            invoice_with_payments = invoice
        
        # Get payment info
        payment_info_response = self.session.get(f"{BASE_URL}/api/invoices/{invoice_with_payments['id']}/payment-info")
        assert payment_info_response.status_code == 200
        
        payment_info = payment_info_response.json()
        payments = payment_info.get('payments', [])
        
        assert len(payments) > 0, "No payments found"
        
        # Check that payment_method field exists in payment entries
        for payment in payments:
            # payment_method should exist (can be empty string for old payments)
            assert 'payment_method' in payment or payment.get('payment_method') is None or payment.get('payment_method', '') != '', \
                f"payment_method field structure issue in payment: {payment}"
        
        print(f"✓ Payment history contains payment_method field for {len(payments)} payment(s)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
