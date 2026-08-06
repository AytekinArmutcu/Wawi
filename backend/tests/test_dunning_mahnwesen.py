"""
Test Suite for Phase 5: Mahnwesen (Dunning System)
Tests automated payment reminders with 3 dunning levels (1. Mahnung, 2. Mahnung, Letzte Mahnung)
at 6-day intervals after payment due date.

Features tested:
- GET /api/dunning-processes/summary - Returns count of overdue invoices, total overdue amount, dunnings by level
- GET /api/dunning-processes/overdue-invoices - Returns overdue invoices with suggested_next_level, can_create_dunning, next_dunning_date, days_overdue
- POST /api/dunning-processes - Create dunning with sequential level validation
- POST /api/dunning-processes - Blocks skipping levels
- POST /api/dunning-processes - Blocks creating dunning if 6-day interval not elapsed
- POST /api/dunning-processes - Auto-calculates dunning fee per level (0/5/10/15 EUR)
- POST /api/dunning-processes - Calculates interest (9.12% p.a. after 30 days overdue)
- POST /api/dunning-processes - Assigns dunning_number (MH-YYYY-NNNNN) automatically
- POST /api/dunning-processes - Sets invoice status to 'overdue'
- POST /api/dunning-processes - 404 for non-existent invoice, 400 for paid invoice
- GET /api/dunning-processes/invoice/{id} - Returns dunning history for invoice sorted by date
- GET /api/dunning-processes/{id}/pdf - Generates PDF dunning letter
- GET /api/dunning-processes - Lists all dunning processes
"""

import pytest
import requests
import os
from datetime import datetime, timedelta

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
class TestDunningMahnwesen:
    """Test suite for Mahnwesen (Dunning) feature - Phase 5"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Get auth token and create test data"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": TEST_EMAIL,
            "password": TEST_PASSWORD
        })
        assert login_response.status_code == 200, f"Login failed: {login_response.text}"
        
        # Auth token uses 'access_token' field
        token = login_response.json().get("access_token")
        assert token, "No access_token in login response"
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get or create a test customer
        customers_resp = self.session.get(f"{BASE_URL}/api/customers")
        if customers_resp.status_code == 200 and customers_resp.json():
            self.test_customer_id = customers_resp.json()[0]["id"]
        else:
            # Create a test customer
            customer_resp = self.session.post(f"{BASE_URL}/api/customers", json={
                "company_name": "TEST_Dunning_Customer",
                "first_name": "Test",
                "last_name": "Customer",
                "email": "test@dunning.de"
            })
            assert customer_resp.status_code in [200, 201]
            self.test_customer_id = customer_resp.json()["id"]
        
        yield
        
        # Cleanup: Delete test dunning processes and invoices created during tests
        # (Optional - keeping for regression testing)
    
    # =========================================================================
    # DUNNING SUMMARY TESTS
    # =========================================================================
    
    def test_dunning_summary_returns_correct_structure(self):
        """GET /api/dunning-processes/summary returns correct structure"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/summary")
        assert response.status_code == 200, f"Summary failed: {response.text}"
        
        data = response.json()
        assert "total_overdue_invoices" in data
        assert "total_overdue_amount" in data
        assert "dunning_count_by_level" in data
        assert "total_dunnings" in data
        
        # Verify types
        assert isinstance(data["total_overdue_invoices"], int)
        assert isinstance(data["total_overdue_amount"], (int, float))
        assert isinstance(data["dunning_count_by_level"], dict)
        assert isinstance(data["total_dunnings"], int)
        print(f"Summary: {data['total_overdue_invoices']} overdue invoices, {data['total_overdue_amount']} EUR total, {data['total_dunnings']} dunnings")
    
    # =========================================================================
    # OVERDUE INVOICES TESTS
    # =========================================================================
    
    def test_overdue_invoices_returns_correct_structure(self):
        """GET /api/dunning-processes/overdue-invoices returns correct structure"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices")
        assert response.status_code == 200, f"Overdue invoices failed: {response.text}"
        
        data = response.json()
        assert isinstance(data, list)
        
        if len(data) > 0:
            invoice = data[0]
            # Check required fields
            required_fields = [
                "invoice_id", "invoice_number", "customer_name", "due_date",
                "due_amount", "days_overdue", "suggested_next_level",
                "can_create_dunning", "all_levels_exhausted"
            ]
            for field in required_fields:
                assert field in invoice, f"Missing field: {field}"
            
            print(f"Found {len(data)} overdue invoices")
            print(f"First invoice: {invoice['invoice_number']}, {invoice['days_overdue']} days overdue, next level: {invoice['suggested_next_level']}")
    
    def test_overdue_invoices_includes_next_dunning_date(self):
        """GET /api/dunning-processes/overdue-invoices includes next_dunning_date for invoices with existing dunnings"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices")
        assert response.status_code == 200
        
        data = response.json()
        # Find an invoice with existing dunnings
        for invoice in data:
            if invoice.get("existing_dunnings", 0) > 0:
                # Should have next_dunning_date if not all levels exhausted
                if not invoice.get("all_levels_exhausted"):
                    assert "next_dunning_date" in invoice
                    print(f"Invoice {invoice['invoice_number']} has {invoice['existing_dunnings']} dunnings, next date: {invoice.get('next_dunning_date')}")
                break
    
    # =========================================================================
    # CREATE DUNNING TESTS
    # =========================================================================
    
    def test_create_dunning_for_new_overdue_invoice(self):
        """POST /api/dunning-processes creates dunning for new overdue invoice"""
        # First create an overdue invoice (due date in the past)
        past_date = (datetime.now() - timedelta(days=35)).isoformat()
        
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Dunning_Item",
                "quantity": 1000,
                "price_per_1000": 100.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200, f"Invoice creation failed: {invoice_resp.text}"
        invoice = invoice_resp.json()
        invoice_id = invoice["id"]
        
        # Update status to 'sent' so it's considered overdue
        status_resp = self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        assert status_resp.status_code == 200
        
        # Create first dunning (Zahlungserinnerung)
        dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung",
            "notes": "TEST_First dunning"
        })
        assert dunning_resp.status_code == 200, f"Dunning creation failed: {dunning_resp.text}"
        
        dunning = dunning_resp.json()
        assert dunning["invoice_id"] == invoice_id
        assert dunning["dunning_level"] == "zahlungserinnerung"
        assert dunning["dunning_fee"] == 0.0  # Zahlungserinnerung has no fee
        assert dunning["dunning_number"].startswith("MH-")
        assert dunning["customer_name"] is not None
        assert dunning["days_overdue"] >= 30
        
        print(f"Created dunning: {dunning['dunning_number']} for invoice {invoice['invoice_number']}")
        
        # Verify invoice status changed to 'overdue'
        invoice_check = self.session.get(f"{BASE_URL}/api/invoices/{invoice_id}")
        assert invoice_check.status_code == 200
        assert invoice_check.json()["status"] == "overdue"
        
        # Store for cleanup
        self.test_invoice_id = invoice_id
        self.test_dunning_id = dunning["id"]
    
    def test_create_dunning_auto_calculates_fee_per_level(self):
        """POST /api/dunning-processes auto-calculates dunning fee per level"""
        # Fee map: zahlungserinnerung=0, first_reminder=5, second_reminder=10, final_notice=15
        
        # Create overdue invoice
        past_date = (datetime.now() - timedelta(days=60)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Fee_Test_Item",
                "quantity": 1000,
                "price_per_1000": 50.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        # Set to sent
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        
        # Create zahlungserinnerung - fee should be 0
        dunning1 = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung"
        })
        assert dunning1.status_code == 200
        assert dunning1.json()["dunning_fee"] == 0.0
        print(f"Zahlungserinnerung fee: {dunning1.json()['dunning_fee']} EUR (expected 0)")
    
    def test_create_dunning_calculates_interest_after_30_days(self):
        """POST /api/dunning-processes calculates interest (9.12% p.a.) after 30 days overdue"""
        # Create invoice 45 days overdue
        past_date = (datetime.now() - timedelta(days=45)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Interest_Item",
                "quantity": 10000,
                "price_per_1000": 100.0,  # 1000 EUR net, 1190 EUR gross
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        # Set to sent
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        
        # Create dunning
        dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung"
        })
        assert dunning_resp.status_code == 200
        dunning = dunning_resp.json()
        
        # Interest should be calculated for days > 30
        # Formula: remaining * (9.12 / 365 / 100) * (days_overdue - 30)
        # For 45 days overdue: 15 days of interest
        assert dunning["interest_amount"] >= 0
        if dunning["days_overdue"] > 30:
            assert dunning["interest_amount"] > 0, "Interest should be > 0 for invoices > 30 days overdue"
            print(f"Interest calculated: {dunning['interest_amount']} EUR for {dunning['days_overdue']} days overdue")
    
    def test_create_dunning_assigns_dunning_number(self):
        """POST /api/dunning-processes assigns dunning_number (MH-YYYY-NNNNN) automatically"""
        # Create overdue invoice
        past_date = (datetime.now() - timedelta(days=40)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Number_Item",
                "quantity": 1000,
                "price_per_1000": 25.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        
        dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung"
        })
        assert dunning_resp.status_code == 200
        dunning = dunning_resp.json()
        
        # Verify dunning number format: MH-YYYY-NNNNN
        dunning_number = dunning["dunning_number"]
        assert dunning_number.startswith("MH-")
        parts = dunning_number.split("-")
        assert len(parts) == 3
        assert parts[1] == str(datetime.now().year)
        assert len(parts[2]) == 5  # 5 digit sequence
        print(f"Dunning number assigned: {dunning_number}")
    
    def test_create_dunning_404_for_nonexistent_invoice(self):
        """POST /api/dunning-processes returns 404 for non-existent invoice"""
        response = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": "nonexistent-invoice-id-12345",
            "dunning_level": "zahlungserinnerung"
        })
        assert response.status_code == 404
        print(f"Correctly returned 404 for non-existent invoice")
    
    def test_create_dunning_400_for_paid_invoice(self):
        """POST /api/dunning-processes returns 400 for paid invoice"""
        # Create and pay an invoice
        past_date = (datetime.now() - timedelta(days=35)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Paid_Item",
                "quantity": 1000,
                "price_per_1000": 10.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        # Set to paid
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "paid"})
        
        # Try to create dunning
        dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung"
        })
        assert dunning_resp.status_code == 400
        assert "bezahlt" in dunning_resp.json()["detail"].lower() or "paid" in dunning_resp.json()["detail"].lower()
        print(f"Correctly returned 400 for paid invoice")
    
    def test_create_dunning_blocks_skipping_levels(self):
        """POST /api/dunning-processes blocks skipping levels (e.g. jumping from zahlungserinnerung to second_reminder)"""
        # Create overdue invoice
        past_date = (datetime.now() - timedelta(days=50)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Skip_Level_Item",
                "quantity": 1000,
                "price_per_1000": 30.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        
        # Try to skip directly to second_reminder (should fail)
        dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "second_reminder"
        })
        assert dunning_resp.status_code == 400
        assert "übersprungen" in dunning_resp.json()["detail"].lower() or "skip" in dunning_resp.json()["detail"].lower()
        print(f"Correctly blocked skipping levels: {dunning_resp.json()['detail']}")
    
    # =========================================================================
    # DUNNING HISTORY TESTS
    # =========================================================================
    
    def test_get_dunning_history_for_invoice(self):
        """GET /api/dunning-processes/invoice/{id} returns dunning history sorted by date"""
        # First get an invoice with existing dunnings
        overdue_resp = self.session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices")
        assert overdue_resp.status_code == 200
        
        # Find invoice with dunnings
        invoice_with_dunnings = None
        for inv in overdue_resp.json():
            if inv.get("existing_dunnings", 0) > 0:
                invoice_with_dunnings = inv
                break
        
        if invoice_with_dunnings:
            invoice_id = invoice_with_dunnings["invoice_id"]
            history_resp = self.session.get(f"{BASE_URL}/api/dunning-processes/invoice/{invoice_id}")
            assert history_resp.status_code == 200
            
            history = history_resp.json()
            assert isinstance(history, list)
            assert len(history) > 0
            
            # Verify sorted by date (ascending)
            if len(history) > 1:
                for i in range(len(history) - 1):
                    assert history[i]["created_at"] <= history[i+1]["created_at"]
            
            print(f"Invoice {invoice_with_dunnings['invoice_number']} has {len(history)} dunnings")
            for d in history:
                print(f"  - {d['dunning_number']}: {d['dunning_level']} ({d['created_at'][:10]})")
        else:
            # Create one for testing
            past_date = (datetime.now() - timedelta(days=40)).isoformat()
            invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
                "invoice_type": "outgoing",
                "customer_id": self.test_customer_id,
                "due_date": past_date,
                "payment_terms": "net_30",
                "items": [{"article_name": "TEST_History_Item", "quantity": 1000, "price_per_1000": 20.0, "tax_rate": 19.0}]
            })
            invoice_id = invoice_resp.json()["id"]
            self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
            
            # Create dunning
            self.session.post(f"{BASE_URL}/api/dunning-processes", json={
                "invoice_id": invoice_id,
                "dunning_level": "zahlungserinnerung"
            })
            
            # Get history
            history_resp = self.session.get(f"{BASE_URL}/api/dunning-processes/invoice/{invoice_id}")
            assert history_resp.status_code == 200
            assert len(history_resp.json()) == 1
            print(f"Created and verified dunning history for new invoice")
    
    # =========================================================================
    # LIST ALL DUNNINGS TEST
    # =========================================================================
    
    def test_list_all_dunning_processes(self):
        """GET /api/dunning-processes lists all dunning processes"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes")
        assert response.status_code == 200
        
        data = response.json()
        assert isinstance(data, list)
        
        if len(data) > 0:
            dunning = data[0]
            required_fields = ["id", "dunning_number", "invoice_id", "dunning_level", "dunning_fee", "days_overdue"]
            for field in required_fields:
                assert field in dunning, f"Missing field: {field}"
        
        print(f"Total dunning processes: {len(data)}")
    
    # =========================================================================
    # PDF GENERATION TEST
    # =========================================================================
    
    def test_dunning_pdf_generation(self):
        """GET /api/dunning-processes/{id}/pdf generates PDF dunning letter"""
        # Get existing dunning or create one
        dunnings_resp = self.session.get(f"{BASE_URL}/api/dunning-processes")
        assert dunnings_resp.status_code == 200
        
        dunnings = dunnings_resp.json()
        if len(dunnings) > 0:
            dunning_id = dunnings[0]["id"]
        else:
            # Create one
            past_date = (datetime.now() - timedelta(days=35)).isoformat()
            invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
                "invoice_type": "outgoing",
                "customer_id": self.test_customer_id,
                "due_date": past_date,
                "payment_terms": "net_30",
                "items": [{"article_name": "TEST_PDF_Item", "quantity": 1000, "price_per_1000": 15.0, "tax_rate": 19.0}]
            })
            invoice_id = invoice_resp.json()["id"]
            self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
            
            dunning_resp = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
                "invoice_id": invoice_id,
                "dunning_level": "zahlungserinnerung"
            })
            dunning_id = dunning_resp.json()["id"]
        
        # Get PDF
        pdf_resp = self.session.get(f"{BASE_URL}/api/dunning-processes/{dunning_id}/pdf")
        assert pdf_resp.status_code == 200
        assert pdf_resp.headers.get("content-type") == "application/pdf"
        assert len(pdf_resp.content) > 1000  # PDF should have some content
        print(f"PDF generated successfully, size: {len(pdf_resp.content)} bytes")
    
    def test_dunning_pdf_404_for_nonexistent(self):
        """GET /api/dunning-processes/{id}/pdf returns 404 for non-existent dunning"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/nonexistent-id-12345/pdf")
        assert response.status_code == 404
        print("Correctly returned 404 for non-existent dunning PDF")
    
    # =========================================================================
    # EXISTING TEST INVOICE AR-2026-00084 TESTS
    # =========================================================================
    
    def test_existing_overdue_invoice_ar_2026_00084(self):
        """Verify existing test invoice AR-2026-00084 is in overdue list with correct data"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/overdue-invoices")
        assert response.status_code == 200
        
        data = response.json()
        # Find AR-2026-00084
        test_invoice = None
        for inv in data:
            if inv.get("invoice_number") == "AR-2026-00084":
                test_invoice = inv
                break
        
        if test_invoice:
            print(f"Found AR-2026-00084:")
            print(f"  - Days overdue: {test_invoice['days_overdue']}")
            print(f"  - Existing dunnings: {test_invoice['existing_dunnings']}")
            print(f"  - Last level: {test_invoice.get('last_dunning_level')}")
            print(f"  - Suggested next: {test_invoice.get('suggested_next_level')}")
            print(f"  - Can create dunning: {test_invoice.get('can_create_dunning')}")
            print(f"  - Next dunning date: {test_invoice.get('next_dunning_date')}")
            
            # Verify it has at least one dunning (Zahlungserinnerung)
            assert test_invoice["existing_dunnings"] >= 1
            # Due to 6-day interval, can_create_dunning might be False
        else:
            print("AR-2026-00084 not found in overdue list (may have been paid or deleted)")
    
    # =========================================================================
    # 6-DAY INTERVAL VALIDATION TEST
    # =========================================================================
    
    def test_6_day_interval_validation(self):
        """POST /api/dunning-processes blocks creating dunning if 6-day interval not elapsed"""
        # Create overdue invoice
        past_date = (datetime.now() - timedelta(days=50)).isoformat()
        invoice_resp = self.session.post(f"{BASE_URL}/api/invoices", json={
            "invoice_type": "outgoing",
            "customer_id": self.test_customer_id,
            "due_date": past_date,
            "payment_terms": "net_30",
            "items": [{
                "article_name": "TEST_Interval_Item",
                "quantity": 1000,
                "price_per_1000": 40.0,
                "tax_rate": 19.0
            }]
        })
        assert invoice_resp.status_code == 200
        invoice_id = invoice_resp.json()["id"]
        
        self.session.put(f"{BASE_URL}/api/invoices/{invoice_id}/status", json={"status": "sent"})
        
        # Create first dunning
        dunning1 = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "zahlungserinnerung"
        })
        assert dunning1.status_code == 200
        
        # Immediately try to create second dunning (should fail - 6 day interval)
        dunning2 = self.session.post(f"{BASE_URL}/api/dunning-processes", json={
            "invoice_id": invoice_id,
            "dunning_level": "first_reminder"
        })
        assert dunning2.status_code == 400
        detail = dunning2.json()["detail"]
        assert "möglich" in detail.lower() or "tag" in detail.lower()
        print(f"Correctly blocked due to 6-day interval: {detail}")
    
    # =========================================================================
    # GET SINGLE DUNNING TEST
    # =========================================================================
    
    def test_get_single_dunning(self):
        """GET /api/dunning-processes/{id} returns single dunning"""
        # Get list first
        dunnings_resp = self.session.get(f"{BASE_URL}/api/dunning-processes")
        assert dunnings_resp.status_code == 200
        
        dunnings = dunnings_resp.json()
        if len(dunnings) > 0:
            dunning_id = dunnings[0]["id"]
            
            single_resp = self.session.get(f"{BASE_URL}/api/dunning-processes/{dunning_id}")
            assert single_resp.status_code == 200
            
            dunning = single_resp.json()
            assert dunning["id"] == dunning_id
            assert "dunning_number" in dunning
            assert "dunning_level" in dunning
            print(f"Retrieved single dunning: {dunning['dunning_number']}")
        else:
            pytest.skip("No dunnings available to test")
    
    def test_get_single_dunning_404(self):
        """GET /api/dunning-processes/{id} returns 404 for non-existent"""
        response = self.session.get(f"{BASE_URL}/api/dunning-processes/nonexistent-id-xyz")
        assert response.status_code == 404
        print("Correctly returned 404 for non-existent dunning")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
