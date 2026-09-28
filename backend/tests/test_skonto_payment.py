"""
Test Skonto & Zahlungsbestätigung (Payment Confirmation) Feature - Phase 3

Tests:
1. Invoice creation with automatic skonto configuration (net_30 → 14 days, 2%)
2. GET /api/invoices/{id}/payment-info returns skonto info, within_skonto, expected amounts
3. POST /api/invoices/{id}/confirm-payment records payment, applies skonto, sets status
4. Partial payment (is_full_payment=false) records payment without changing status
5. confirm-payment with credit_note_ids auto-settles those credit notes
"""
import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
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
def test_customer(api_client):
    """Get or create a test customer"""
    # First try to get existing customers
    response = api_client.get(f"{BASE_URL}/api/customers")
    if response.status_code == 200 and response.json():
        return response.json()[0]
    
    # Create a new customer if none exist
    customer_data = {
        "company_name": "TEST_Skonto_Customer",
        "first_name": "Test",
        "last_name": "Customer",
        "email": "test@skonto.de",
        "customer_type": "kunde"
    }
    response = api_client.post(f"{BASE_URL}/api/customers", json=customer_data)
    assert response.status_code in [200, 201], f"Failed to create customer: {response.text}"
    return response.json()


class TestSkontoInvoiceCreation:
    """Test invoice creation with automatic skonto configuration"""
    
    def test_create_invoice_net_30_has_skonto(self, api_client, test_customer):
        """Invoice with net_30 payment terms should have skonto_days=14, skonto_percentage=2.0"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Skonto_Article",
                "quantity": 10000,
                "price_per_1000": 50.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code in [200, 201], f"Failed to create invoice: {response.text}"
        
        invoice = response.json()
        
        # Verify skonto configuration
        assert invoice.get("skonto_days") == 14, f"Expected skonto_days=14, got {invoice.get('skonto_days')}"
        assert invoice.get("skonto_percentage") == 2.0, f"Expected skonto_percentage=2.0, got {invoice.get('skonto_percentage')}"
        assert invoice.get("skonto_deadline") is not None, "skonto_deadline should be set"
        
        # Verify skonto_deadline is approximately 14 days from invoice_date (allow for timezone differences)
        invoice_date = datetime.fromisoformat(invoice["invoice_date"].replace("Z", "+00:00"))
        skonto_deadline = datetime.fromisoformat(invoice["skonto_deadline"].replace("Z", "+00:00"))
        days_diff = (skonto_deadline - invoice_date).days
        assert days_diff in [13, 14], f"Expected ~14 days between invoice_date and skonto_deadline, got {days_diff}"
        
        return invoice
    
    def test_create_invoice_net_60_has_skonto(self, api_client, test_customer):
        """Invoice with net_60 payment terms should also have skonto_days=14, skonto_percentage=2.0"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_60",
            "items": [{
                "article_name": "TEST_Skonto_Article_Net60",
                "quantity": 5000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code in [200, 201], f"Failed to create invoice: {response.text}"
        
        invoice = response.json()
        assert invoice.get("skonto_days") == 14
        assert invoice.get("skonto_percentage") == 2.0
        assert invoice.get("skonto_deadline") is not None
    
    def test_create_invoice_immediate_no_skonto(self, api_client, test_customer):
        """Invoice with immediate payment terms should have no skonto"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "immediate",
            "items": [{
                "article_name": "TEST_No_Skonto_Article",
                "quantity": 1000,
                "price_per_1000": 200.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code in [200, 201], f"Failed to create invoice: {response.text}"
        
        invoice = response.json()
        assert invoice.get("skonto_days") is None, f"Expected no skonto_days, got {invoice.get('skonto_days')}"
        assert invoice.get("skonto_percentage") is None, f"Expected no skonto_percentage, got {invoice.get('skonto_percentage')}"
        assert invoice.get("skonto_deadline") is None, f"Expected no skonto_deadline, got {invoice.get('skonto_deadline')}"


class TestPaymentInfo:
    """Test GET /api/invoices/{id}/payment-info endpoint"""
    
    @pytest.fixture
    def invoice_with_skonto(self, api_client, test_customer):
        """Create a fresh invoice with skonto for testing"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_PaymentInfo_Article",
                "quantity": 10000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code in [200, 201]
        return response.json()
    
    def test_payment_info_returns_skonto_data(self, api_client, invoice_with_skonto):
        """Payment info should return skonto configuration and calculations"""
        invoice_id = invoice_with_skonto["id"]
        
        response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        assert response.status_code == 200, f"Failed to get payment info: {response.text}"
        
        info = response.json()
        
        # Verify required fields
        assert "invoice_id" in info
        assert "gross_total" in info
        assert "skonto_days" in info
        assert "skonto_percentage" in info
        assert "skonto_deadline" in info
        assert "within_skonto" in info
        assert "skonto_amount" in info
        assert "remaining_amount" in info
        assert "expected_with_skonto" in info
        assert "expected_without_skonto" in info
        assert "open_credits" in info
        assert "total_open_credit" in info
        
        # Verify values
        assert info["skonto_days"] == 14
        assert info["skonto_percentage"] == 2.0
        assert info["within_skonto"] == True, "New invoice should be within skonto deadline"
        
        # Verify skonto calculation: 2% of gross_total
        gross = info["gross_total"]
        expected_skonto = round(gross * 0.02, 2)
        assert abs(info["skonto_amount"] - expected_skonto) < 0.01, f"Skonto amount mismatch: {info['skonto_amount']} vs {expected_skonto}"
        
        # Verify expected amounts
        assert info["expected_without_skonto"] == info["remaining_amount"]
        assert abs(info["expected_with_skonto"] - (info["remaining_amount"] - info["skonto_amount"])) < 0.01
    
    def test_payment_info_shows_open_credits(self, api_client, test_customer, invoice_with_skonto):
        """Payment info should list open credit notes for the customer"""
        # First create a credit note for this customer
        # We need an existing invoice to create a credit note
        invoices_response = api_client.get(f"{BASE_URL}/api/invoices")
        invoices = [i for i in invoices_response.json() if i.get("customer_id") == test_customer["id"] and i.get("invoice_type") == "outgoing"]
        
        if invoices:
            original_invoice = invoices[0]
            credit_note_data = {
                "original_invoice_id": original_invoice["id"],
                "reason": "discount",
                "items": [{
                    "article_name": "TEST_Credit_Item",
                    "quantity": 1000,
                    "price_per_1000": 10.0,
                    "tax_rate": 19.0
                }],
                "settlement_type": "verrechnung"
            }
            api_client.post(f"{BASE_URL}/api/credit-notes", json=credit_note_data)
        
        # Now check payment info
        response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_with_skonto['id']}/payment-info")
        assert response.status_code == 200
        
        info = response.json()
        assert "open_credits" in info
        assert isinstance(info["open_credits"], list)


class TestConfirmPayment:
    """Test POST /api/invoices/{id}/confirm-payment endpoint"""
    
    @pytest.fixture
    def fresh_invoice(self, api_client, test_customer):
        """Create a fresh invoice for payment testing"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Payment_Article",
                "quantity": 10000,
                "price_per_1000": 50.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        assert response.status_code in [200, 201]
        return response.json()
    
    def test_full_payment_with_skonto(self, api_client, fresh_invoice):
        """Full payment with skonto should set status to paid"""
        invoice_id = fresh_invoice["id"]
        
        # Get payment info first
        info_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        info = info_response.json()
        
        payment_data = {
            "amount": info["expected_with_skonto"],
            "skonto_applied": True,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Full_Payment_With_Skonto",
            "is_full_payment": True
        }
        
        response = api_client.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment_data)
        assert response.status_code == 200, f"Failed to confirm payment: {response.text}"
        
        result = response.json()
        assert result.get("status") == "paid", f"Expected status=paid, got {result.get('status')}"
        assert result.get("skonto_amount") > 0, "Skonto amount should be recorded"
        
        # Verify invoice is updated
        invoice_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        invoice = invoice_response.json()
        assert invoice.get("status") == "paid"
        assert invoice.get("skonto_applied") == True
        # paid_amount ist das Getilgte: Zahlung + gewaehrter Skonto (CLAUDE.md
        # §5.6a, AUDIT.md #68). Frueher stand hier nur der Barbetrag - dann
        # schlug der Dialog nach der Zahlung den Skonto noch als Rest vor.
        assert invoice.get("paid_amount") == pytest.approx(
            payment_data["amount"] + result["skonto_amount"], abs=0.01)

    def test_full_payment_without_skonto(self, api_client, test_customer):
        """Full payment without skonto should also set status to paid"""
        # Create fresh invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Payment_No_Skonto",
                "quantity": 5000,
                "price_per_1000": 80.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        
        # Get payment info
        info_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        info = info_response.json()
        
        payment_data = {
            "amount": info["remaining_amount"],
            "skonto_applied": False,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Full_Payment_No_Skonto",
            "is_full_payment": True
        }
        
        response = api_client.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment_data)
        assert response.status_code == 200
        
        result = response.json()
        assert result.get("status") == "paid"
        
        # Verify invoice
        invoice_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        invoice = invoice_response.json()
        assert invoice.get("status") == "paid"
        assert invoice.get("skonto_applied") == False
    
    def test_partial_payment_does_not_change_status(self, api_client, test_customer):
        """Partial payment (is_full_payment=false) should not change status to paid"""
        # Create fresh invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Partial_Payment",
                "quantity": 10000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        original_status = invoice.get("status")
        
        # Make partial payment
        payment_data = {
            "amount": 500.0,  # Partial amount
            "skonto_applied": False,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Partial_Payment_1",
            "is_full_payment": False
        }
        
        response = api_client.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment_data)
        assert response.status_code == 200
        
        result = response.json()
        # Status should NOT be "paid" for partial payment
        assert result.get("status") != "paid", f"Partial payment should not set status to paid, got {result.get('status')}"
        
        # Verify invoice status unchanged
        invoice_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        invoice = invoice_response.json()
        assert invoice.get("status") != "paid"
        assert invoice.get("paid_amount") == 500.0
        
        # Verify payment is recorded in payments array
        assert len(invoice.get("payments", [])) == 1
        assert invoice["payments"][0]["amount"] == 500.0
    
    def test_multiple_partial_payments(self, api_client, test_customer):
        """Multiple partial payments should accumulate"""
        # Create fresh invoice
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Multiple_Partial",
                "quantity": 10000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        
        # First partial payment
        payment1 = {
            "amount": 300.0,
            "skonto_applied": False,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Partial_1",
            "is_full_payment": False
        }
        api_client.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment1)
        
        # Second partial payment
        payment2 = {
            "amount": 400.0,
            "skonto_applied": False,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Partial_2",
            "is_full_payment": False
        }
        api_client.post(f"{BASE_URL}/api/invoices/{invoice_id}/confirm-payment", json=payment2)
        
        # Verify total paid
        invoice_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        invoice = invoice_response.json()
        assert invoice.get("paid_amount") == 700.0
        assert len(invoice.get("payments", [])) == 2
        
        # Verify payment info shows correct remaining
        info_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice_id}/payment-info")
        info = info_response.json()
        assert info["total_paid"] == 700.0
        assert info["remaining_amount"] == info["gross_total"] - 700.0


class TestPaymentWithCreditNotes:
    """Test payment with credit note settlement"""
    
    def test_payment_with_credit_note_settles_credit(self, api_client, test_customer):
        """Payment with credit_note_ids should auto-settle those credit notes"""
        # Create an invoice first
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Credit_Settlement_Invoice",
                "quantity": 10000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        invoice_id = invoice["id"]
        
        # Create a credit note for this customer
        credit_note_data = {
            "original_invoice_id": invoice_id,
            "reason": "discount",
            "items": [{
                "article_name": "TEST_Credit_For_Settlement",
                "quantity": 1000,
                "price_per_1000": 50.0,
                "tax_rate": 19.0
            }],
            "settlement_type": "verrechnung"
        }
        cn_response = api_client.post(f"{BASE_URL}/api/credit-notes", json=credit_note_data)
        assert cn_response.status_code in [200, 201], f"Failed to create credit note: {cn_response.text}"
        credit_note = cn_response.json()
        credit_note_id = credit_note["id"]
        
        # Verify credit note is open
        cn_check = api_client.get(f"{BASE_URL}/api/credit-notes/{credit_note_id}")
        assert cn_check.json().get("settlement_status") == "offen"
        
        # Create another invoice to pay with credit note
        invoice2_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Invoice_For_Credit_Settlement",
                "quantity": 5000,
                "price_per_1000": 200.0,
                "tax_rate": 19.0
            }]
        }
        response2 = api_client.post(f"{BASE_URL}/api/invoices", json=invoice2_data)
        invoice2 = response2.json()
        invoice2_id = invoice2["id"]
        
        # Get payment info
        info_response = api_client.get(f"{BASE_URL}/api/invoices/{invoice2_id}/payment-info")
        info = info_response.json()
        
        # Make payment with credit note
        payment_data = {
            "amount": info["remaining_amount"] - 50.0,  # Reduced by credit note amount
            "skonto_applied": False,
            "date": datetime.now().strftime("%Y-%m-%d"),
            "notes": "TEST_Payment_With_Credit",
            "credit_note_ids": [credit_note_id],
            "is_full_payment": True
        }
        
        response = api_client.post(f"{BASE_URL}/api/invoices/{invoice2_id}/confirm-payment", json=payment_data)
        assert response.status_code == 200, f"Failed to confirm payment: {response.text}"
        
        # Verify credit note is now settled
        cn_check = api_client.get(f"{BASE_URL}/api/credit-notes/{credit_note_id}")
        cn_data = cn_check.json()
        assert cn_data.get("settlement_status") == "verrechnet", f"Credit note should be verrechnet, got {cn_data.get('settlement_status')}"
        assert cn_data.get("settled_invoice_id") == invoice2_id
        
        # Verify invoice has credit note reference
        invoice_check = api_client.get(f"{BASE_URL}/api/invoices/{invoice2_id}")
        invoice_data = invoice_check.json()
        assert credit_note_id in invoice_data.get("applied_credit_note_ids", [])


class TestSkontoHelperFunction:
    """Test the get_skonto_config helper function behavior"""
    
    def test_net_30_skonto_config(self, api_client, test_customer):
        """net_30 should have 14 days, 2% skonto"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_30",
            "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 10.0, "tax_rate": 19.0}]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        assert invoice.get("skonto_days") == 14
        assert invoice.get("skonto_percentage") == 2.0
    
    def test_net_60_skonto_config(self, api_client, test_customer):
        """net_60 should have 14 days, 2% skonto"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_60",
            "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 10.0, "tax_rate": 19.0}]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        assert invoice.get("skonto_days") == 14
        assert invoice.get("skonto_percentage") == 2.0
    
    def test_net_7_no_skonto(self, api_client, test_customer):
        """net_7 should have no skonto"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_7",
            "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 10.0, "tax_rate": 19.0}]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        assert invoice.get("skonto_days") is None
        assert invoice.get("skonto_percentage") is None
    
    def test_net_14_no_skonto(self, api_client, test_customer):
        """net_14 should have no skonto"""
        invoice_data = {
            "invoice_type": "outgoing",
            "customer_id": test_customer["id"],
            "payment_terms": "net_14",
            "items": [{"article_name": "TEST", "quantity": 1000, "price_per_1000": 10.0, "tax_rate": 19.0}]
        }
        response = api_client.post(f"{BASE_URL}/api/invoices", json=invoice_data)
        invoice = response.json()
        assert invoice.get("skonto_days") is None
        assert invoice.get("skonto_percentage") is None
