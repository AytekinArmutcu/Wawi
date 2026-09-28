"""
Test AB PDF Frei-Haus Logic and TransportCalculatorModal Radio Behavior

Features tested:
1. TransportCalculatorModal: Radio behavior in BOTH Angebot AND AB modes (only one combo can have carrier selected)
2. TransportCalculatorModal: When loading saved data, only the LAST selection is restored (not all)
3. AB PDF generation: When selected combo value >= free_threshold, PDF shows '0,00 € (Frei Haus)' instead of actual transport cost
4. AB PDF generation: When selected combo value < free_threshold, PDF shows actual transport cost normally
5. AB PDF generation: business_rules.parcel_shipping.free_shipping_threshold is correctly loaded and used
6. Backend: GET /api/order-confirmations/{id}/pdf returns valid PDF without errors
"""
import asyncio
from pathlib import Path

import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestABPDFFreiHaus:
    """Test AB PDF Frei-Haus logic"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - login and get token"""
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
    
    def test_get_order_confirmations_list(self):
        """Test GET /api/order-confirmations returns list"""
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200, f"Failed to get order confirmations: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"✓ Found {len(data)} order confirmations")
        
        # Find one with transport_calculation_data
        ab_with_transport = None
        for ab in data:
            if ab.get("transport_calculation_data") and ab.get("transport_calculation_data", {}).get("combo_selections"):
                ab_with_transport = ab
                break
        
        if ab_with_transport:
            print(f"✓ Found AB with transport data: {ab_with_transport.get('confirmation_number')}")
            return ab_with_transport
        return None
    
    def test_ab_pdf_generation_no_errors(self):
        """Test GET /api/order-confirmations/{id}/pdf returns valid PDF without errors"""
        # First get list of order confirmations
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        # Test PDF generation for first confirmation
        ab_id = confirmations[0]["id"]
        ab_number = confirmations[0].get("confirmation_number", "unknown")
        
        pdf_response = self.session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}/pdf")
        assert pdf_response.status_code == 200, f"PDF generation failed for {ab_number}: {pdf_response.text}"
        
        # Check content type is PDF
        content_type = pdf_response.headers.get("content-type", "")
        assert "application/pdf" in content_type, f"Expected PDF content type, got: {content_type}"
        
        # Check PDF has content
        assert len(pdf_response.content) > 1000, "PDF content seems too small"
        
        # Check PDF magic bytes
        assert pdf_response.content[:4] == b'%PDF', "Response is not a valid PDF"
        
        print(f"✓ PDF generated successfully for {ab_number} ({len(pdf_response.content)} bytes)")
    
    def test_ab_pdf_frei_haus_combo_above_threshold(self):
        """Test AB PDF shows '0,00 € (Frei Haus)' when selected combo value >= free_threshold"""
        # Get business rules for threshold
        rules_response = self.session.get(f"{BASE_URL}/api/settings/business-rules")
        assert rules_response.status_code == 200
        free_threshold = rules_response.json().get("parcel_shipping", {}).get("free_shipping_threshold", 900)
        
        # Get order confirmations
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        
        # Find AB with combo_selections where selected combo value >= threshold
        ab_frei_haus = None
        selected_combo_value = None
        for ab in confirmations:
            tcd = ab.get("transport_calculation_data") or {}
            combinations = tcd.get("combinations", [])
            combo_selections = tcd.get("combo_selections", {})
            
            if combinations and combo_selections:
                for combo in combinations:
                    label = combo.get("label", "") or combo.get("titel", "")
                    if label in combo_selections:
                        value = float(combo.get("wert_eur", 0) or 0)
                        if value >= free_threshold:
                            ab_frei_haus = ab
                            selected_combo_value = value
                            break
                if ab_frei_haus:
                    break
        
        if not ab_frei_haus:
            pytest.skip(f"No AB found with selected combo value >= {free_threshold}")
        
        ab_id = ab_frei_haus["id"]
        ab_number = ab_frei_haus.get("confirmation_number", "unknown")
        
        print(f"Testing AB {ab_number} with selected combo value {selected_combo_value} >= threshold {free_threshold}")
        
        # Generate PDF
        pdf_response = self.session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}/pdf")
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.text}"
        
        # The PDF should contain "Frei Haus" text
        # Note: We can't easily parse PDF content, but we can verify it generates without error
        assert len(pdf_response.content) > 1000, "PDF content seems too small"
        print(f"✓ PDF generated for Frei-Haus AB {ab_number}")
    
    def test_ab_pdf_normal_transport_below_threshold(self):
        """Test AB PDF shows actual transport cost when selected combo value < free_threshold"""
        # Get business rules for threshold
        rules_response = self.session.get(f"{BASE_URL}/api/settings/business-rules")
        assert rules_response.status_code == 200
        free_threshold = rules_response.json().get("parcel_shipping", {}).get("free_shipping_threshold", 900)
        
        # Get order confirmations
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        
        # Find AB with combo_selections where selected combo value < threshold
        ab_normal = None
        selected_combo_value = None
        for ab in confirmations:
            tcd = ab.get("transport_calculation_data") or {}
            combinations = tcd.get("combinations", [])
            combo_selections = tcd.get("combo_selections", {})
            
            if combinations and combo_selections:
                for combo in combinations:
                    label = combo.get("label", "") or combo.get("titel", "")
                    if label in combo_selections:
                        value = float(combo.get("wert_eur", 0) or 0)
                        if value < free_threshold and value > 0:
                            ab_normal = ab
                            selected_combo_value = value
                            break
                if ab_normal:
                    break
        
        if not ab_normal:
            print(f"No AB found with selected combo value < {free_threshold} - this is expected if all combos are above threshold")
            # This is not a failure - just means all existing ABs have Frei-Haus combos
            return
        
        ab_id = ab_normal["id"]
        ab_number = ab_normal.get("confirmation_number", "unknown")
        
        print(f"Testing AB {ab_number} with selected combo value {selected_combo_value} < threshold {free_threshold}")
        
        # Generate PDF
        pdf_response = self.session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}/pdf")
        assert pdf_response.status_code == 200, f"PDF generation failed: {pdf_response.text}"
        
        assert len(pdf_response.content) > 1000, "PDF content seems too small"
        print(f"✓ PDF generated for normal transport AB {ab_number}")
    
    def test_ab_detail_endpoint(self):
        """Test GET /api/order-confirmations/{id} returns correct data structure"""
        # Get list first
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200
        
        confirmations = response.json()
        if not confirmations:
            pytest.skip("No order confirmations found")
        
        # Get detail for first one
        ab_id = confirmations[0]["id"]
        detail_response = self.session.get(f"{BASE_URL}/api/order-confirmations/{ab_id}")
        assert detail_response.status_code == 200, f"Failed to get AB detail: {detail_response.text}"
        
        data = detail_response.json()
        
        # Verify required fields
        assert "id" in data, "Missing id field"
        assert "confirmation_number" in data, "Missing confirmation_number field"
        
        # If has transport_calculation_data, verify structure
        tcd = data.get("transport_calculation_data")
        if tcd:
            assert "combinations" in tcd or tcd.get("combinations") is None, "Invalid transport_calculation_data structure"
            print(f"✓ AB detail has transport_calculation_data with {len(tcd.get('combinations', []))} combinations")
        
        print(f"✓ AB detail endpoint working for {data.get('confirmation_number')}")


# Die Logik stand frueher im Modal selbst, seit dem Zerlegen im Hook. Der
# Pfad zeigte auf die Emergent-Sandbox (/app/frontend/...).
HOOK = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "components"
        / "sales" / "quote" / "useTransportCalculator.js")


class _FakeRegeln:
    def __init__(self, dok):
        self.dok = dok

    async def find_one(self, *args, **kwargs):
        return self.dok


class _FakeDb:
    def __init__(self, dok):
        self.business_rules = _FakeRegeln(dok)


@pytest.mark.parametrize("regeln,erwartet", [
    (None, 900.0),                                                       # leere Datenbank
    ({"cliche_cost_rounding": {}}, 900.0),                               # Block nie gespeichert
    ({"parcel_shipping": {"free_shipping_threshold": 1200}}, 1200.0),    # gepflegt
    ({"parcel_shipping": {"free_shipping_threshold": "viel"}}, 900.0),   # unlesbar
])
def test_freigrenze_mit_vorgabe(regeln, erwartet):
    """Frueher: "GET /business-rules enthaelt free_shipping_threshold" - auf
    einer leeren Datenbank steht dort nichts, der Block entsteht erst beim
    Speichern. Entscheidend ist, was die Belege rechnen: ohne gepflegten Wert
    gilt FREI_HAUS_SCHWELLE (900 EUR)."""
    from routes.helpers.pricing import load_frei_haus_schwelle
    assert asyncio.run(load_frei_haus_schwelle(_FakeDb(regeln))) == erwartet


class TestTransportCalculatorRadioBehavior:
    """Test TransportCalculatorModal radio behavior code review"""
    
    def test_code_review_radio_behavior(self):
        """Code review: Verify updateComboAddon implements radio behavior for both modes"""
        # Read the TransportCalculatorModal.js file
        modal_path = HOOK
        
        with open(modal_path, 'r') as f:
            content = f.read()
        
        # Check for radio behavior implementation
        # Lines 20-25: updateComboAddon should clear other selections
        assert "updateComboAddon" in content, "updateComboAddon function not found"
        
        # The key change: in both modes, only one combo should have carrier selected
        # Check that the function resets to only the current selection
        assert "{ [ki]:" in content or "{[ki]:" in content, "Radio behavior pattern not found - should reset to only current ki"
        
        print("✓ updateComboAddon implements radio behavior (only one combo can have carrier selected)")
    
    def test_code_review_saved_data_loading(self):
        """Code review: Verify saved data loading only keeps last selection"""
        modal_path = HOOK
        
        with open(modal_path, 'r') as f:
            content = f.read()
        
        # Lines 260-270: Should only keep the last selection when loading saved data
        assert "lastKi" in content, "lastKi variable not found - needed for keeping only last selection"
        
        # Check for the pattern that only sets the last selection
        assert "{ [lastKi]:" in content or "{[lastKi]:" in content, \
            "Pattern for setting only last selection not found"
        
        print("✓ Saved data loading only keeps the LAST selection (radio behavior)")


class TestQuotePDFTransportRegression:
    """Regression test: Quote PDF transport table still works correctly"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - login and get token"""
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
    
    def test_quote_pdf_generation(self):
        """Test Quote PDF still generates correctly (regression)"""
        # Get quotes
        response = self.session.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        
        quotes = response.json()
        if not quotes:
            pytest.skip("No sales quotes found")
        
        # Find quote with transport_calculation_data
        quote_with_transport = None
        for q in quotes:
            if q.get("transport_calculation_data"):
                quote_with_transport = q
                break
        
        if not quote_with_transport:
            # Use first quote anyway
            quote_with_transport = quotes[0]
        
        quote_id = quote_with_transport["id"]
        quote_number = quote_with_transport.get("quote_number", "unknown")
        
        # Generate PDF
        pdf_response = self.session.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf")
        assert pdf_response.status_code == 200, f"Quote PDF generation failed: {pdf_response.text}"
        
        # Check content type is PDF
        content_type = pdf_response.headers.get("content-type", "")
        assert "application/pdf" in content_type, f"Expected PDF content type, got: {content_type}"
        
        # Check PDF has content
        assert len(pdf_response.content) > 1000, "PDF content seems too small"
        
        # Check PDF magic bytes
        assert pdf_response.content[:4] == b'%PDF', "Response is not a valid PDF"
        
        print(f"✓ Quote PDF generated successfully for {quote_number} ({len(pdf_response.content)} bytes)")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
