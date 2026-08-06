"""
Tests for Incoming Invoice Matching and Prefill Features (Enhanced)
- GET /api/incoming-invoices/prefill-from-orders?order_ids=...
- GET /api/incoming-invoices/{id}/matching
- Inline matching data in positions table
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestIncomingInvoiceMatchingEnhanced:
    """Tests for incoming invoice matching and prefill features - enhanced version"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup: Login and get token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_resp = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": "admin@test.de",
            "password": "admin123"
        })
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        token = login_resp.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get existing incoming invoices
        inv_resp = self.session.get(f"{BASE_URL}/api/incoming-invoices")
        assert inv_resp.status_code == 200
        self.invoices = inv_resp.json()
        
        # Get existing purchase orders
        orders_resp = self.session.get(f"{BASE_URL}/api/purchase-orders")
        assert orders_resp.status_code == 200
        self.orders = orders_resp.json()
    
    def test_incoming_invoices_list_has_required_fields(self):
        """Test that incoming invoices list returns data with positions, orders, and matching_status"""
        assert len(self.invoices) >= 2, "Expected at least 2 incoming invoices"
        
        for inv in self.invoices:
            assert "id" in inv
            assert "filename" in inv
            assert "positions" in inv, "Invoice should have positions field"
            assert "purchase_order_ids" in inv, "Invoice should have purchase_order_ids field"
            # matching_status may be None if not yet computed
            print(f"Invoice: {inv.get('filename')} - positions={len(inv.get('positions', []))}, orders={len(inv.get('purchase_order_ids', []))}, status={inv.get('matching_status')}")
    
    def test_matching_endpoint_with_deviations(self):
        """Test matching endpoint for invoice with 'abweichungen' status"""
        inv = next((i for i in self.invoices if i.get('matching_status') == 'abweichungen'), None)
        if not inv:
            pytest.skip("No invoice with 'abweichungen' status found")
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/{inv['id']}/matching")
        assert resp.status_code == 200
        
        data = resp.json()
        summary = data.get("summary", {})
        assert summary.get("deviations", 0) > 0, "Invoice with 'abweichungen' should have deviations"
        
        # Check that we have warning or critical statuses
        results = data.get("matching_results", [])
        statuses = [r.get("status") for r in results]
        assert "warning" in statuses or "critical" in statuses, "Should have warning or critical results"
        print(f"Deviations found: {summary.get('deviations')}, statuses: {set(statuses)}")
    
    def test_matching_endpoint_with_ok_status(self):
        """Test matching endpoint for invoice with 'ok' status"""
        inv = next((i for i in self.invoices if i.get('matching_status') == 'ok'), None)
        if not inv:
            pytest.skip("No invoice with 'ok' status found")
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/{inv['id']}/matching")
        assert resp.status_code == 200
        
        data = resp.json()
        summary = data.get("summary", {})
        assert summary.get("deviations", 0) == 0, "Invoice with 'ok' should have no deviations"
        assert summary.get("status") == "ok"
        print(f"OK invoice: matched={summary.get('matched')}, deviations={summary.get('deviations')}")
    
    def test_matching_quantity_comparison_fields(self):
        """Test that quantity comparison has all required fields"""
        inv = next((i for i in self.invoices if i.get('positions') and i.get('purchase_order_ids')), None)
        assert inv is not None
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/{inv['id']}/matching")
        assert resp.status_code == 200
        
        results = resp.json().get("matching_results", [])
        matched = [r for r in results if r.get("status") in ["ok", "warning", "critical"]]
        
        for r in matched:
            qc = r.get("quantity_comparison", {})
            assert "invoice_qty" in qc, "Should have invoice_qty"
            assert "order_qty" in qc, "Should have order_qty"
            assert "received_qty" in qc, "Should have received_qty"
            assert "compare_qty" in qc, "Should have compare_qty"
            assert "difference" in qc, "Should have difference"
            assert "difference_pct" in qc, "Should have difference_pct"
            assert "status" in qc, "Should have status"
            print(f"  Qty comparison: inv={qc['invoice_qty']}, order={qc['order_qty']}, received={qc['received_qty']}, diff={qc['difference']} ({qc['difference_pct']}%)")
    
    def test_matching_price_comparison_fields(self):
        """Test that price comparison has all required fields"""
        inv = next((i for i in self.invoices if i.get('positions') and i.get('purchase_order_ids')), None)
        assert inv is not None
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/{inv['id']}/matching")
        assert resp.status_code == 200
        
        results = resp.json().get("matching_results", [])
        matched = [r for r in results if r.get("status") in ["ok", "warning", "critical"]]
        
        for r in matched:
            pc = r.get("price_comparison", {})
            assert "invoice_price_per_1000" in pc, "Should have invoice_price_per_1000"
            assert "order_price_per_1000" in pc, "Should have order_price_per_1000"
            assert "difference" in pc, "Should have difference"
            assert "difference_pct" in pc, "Should have difference_pct"
            assert "status" in pc, "Should have status"
            print(f"  Price comparison: inv={pc['invoice_price_per_1000']}, order={pc['order_price_per_1000']}, diff={pc['difference']} ({pc['difference_pct']}%)")
    
    def test_prefill_positions_have_order_reference(self):
        """Test that prefilled positions include order reference data"""
        order = next((o for o in self.orders if o.get('items')), None)
        assert order is not None
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/prefill-from-orders?order_ids={order['id']}")
        assert resp.status_code == 200
        
        positions = resp.json()
        for pos in positions:
            assert "matched_order_id" in pos, "Should have matched_order_id"
            assert "matched_item_index" in pos, "Should have matched_item_index"
            assert "order_number" in pos, "Should have order_number"
            assert pos["matched_order_id"] == order["id"], "matched_order_id should match"
            print(f"  Position: {pos['article_name']} from order {pos['order_number']}")
    
    def test_order_position_fields_in_matching(self):
        """Test that order_position in matching results has all required fields"""
        inv = next((i for i in self.invoices if i.get('positions') and i.get('purchase_order_ids')), None)
        assert inv is not None
        
        resp = self.session.get(f"{BASE_URL}/api/incoming-invoices/{inv['id']}/matching")
        assert resp.status_code == 200
        
        results = resp.json().get("matching_results", [])
        matched = [r for r in results if r.get("order_position")]
        
        for r in matched:
            op = r.get("order_position", {})
            assert "order_number" in op, "Should have order_number"
            assert "article_name" in op, "Should have article_name"
            assert "order_quantity" in op, "Should have order_quantity"
            assert "received_quantity" in op, "Should have received_quantity"
            assert "purchase_price_per_1000" in op, "Should have purchase_price_per_1000"
            print(f"  Order position: {op['article_name']} ({op['order_number']}) - qty={op['order_quantity']}, received={op['received_quantity']}, price={op['purchase_price_per_1000']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
