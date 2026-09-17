"""
Test Invoice Prefill Endpoints
Tests for:
- GET /api/invoices/prefill-from-order-confirmation/{id} - NEW endpoint
- GET /api/invoices/prefill-from-delivery-note/{id} - Updated with additional fields
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestInvoicePrefillEndpoints:
    """Test invoice prefill from Order Confirmation and Delivery Note"""
    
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
        
        # Known test data IDs
        self.order_confirmation_id = "fb67b996-2542-47b6-9e76-413b39b85c39"
        self.delivery_note_id = "11aae8b8-25fe-48dd-9614-9def2de24667"
    
    # ============================================================================
    # PREFILL FROM ORDER CONFIRMATION TESTS
    # ============================================================================
    
    def test_prefill_from_order_confirmation_returns_200(self):
        """Test that prefill from order confirmation returns 200"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Prefill from order confirmation returns 200")
    
    def test_prefill_from_order_confirmation_returns_customer_data(self):
        """Test that prefill includes customer_id and customer_vat_id"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "customer_id" in data, "Missing customer_id"
        assert data["customer_id"], "customer_id is empty"
        assert "customer_vat_id" in data, "Missing customer_vat_id"
        print(f"PASS: Customer data present - customer_id: {data['customer_id']}, vat_id: {data['customer_vat_id']}")
    
    def test_prefill_from_order_confirmation_returns_confirmation_number(self):
        """Test that prefill includes confirmation_number"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "confirmation_number" in data, "Missing confirmation_number"
        assert data["confirmation_number"] == "AB-2026-00001", f"Wrong confirmation_number: {data['confirmation_number']}"
        print(f"PASS: Confirmation number present: {data['confirmation_number']}")
    
    def test_prefill_from_order_confirmation_returns_delivery_address(self):
        """Test that prefill includes delivery address fields"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "delivery_address_name" in data, "Missing delivery_address_name"
        assert "delivery_address_street" in data, "Missing delivery_address_street"
        assert "delivery_address_city" in data, "Missing delivery_address_city"
        assert "delivery_address_country" in data, "Missing delivery_address_country"
        print(f"PASS: Delivery address present - {data['delivery_address_name']}, {data['delivery_address_city']}")
    
    def test_prefill_from_order_confirmation_returns_items_with_all_fields(self):
        """Test that prefill includes items with ALL processing fields"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "items" in data, "Missing items"
        assert len(data["items"]) > 0, "No items in response"
        
        item = data["items"][0]
        
        # Basic fields
        assert "article_id" in item, "Missing article_id"
        assert "article_name" in item, "Missing article_name"
        assert "quantity" in item, "Missing quantity"
        assert "price_per_1000" in item, "Missing price_per_1000"
        assert "total_price" in item, "Missing total_price"
        
        # Dimension fields
        assert "width" in item, "Missing width"
        assert "length" in item, "Missing length"
        assert "weight_per_1000" in item, "Missing weight_per_1000"
        
        # Material fields
        assert "material" in item, "Missing material"
        assert "material_thickness" in item, "Missing material_thickness"
        assert "material_finish" in item, "Missing material_finish"
        
        # Print fields
        assert "print_sides" in item, "Missing print_sides"
        assert "color_count" in item, "Missing color_count"
        assert "print_motif" in item, "Missing print_motif"
        
        # Processing fields (NEW - these should now be included)
        assert "adhesive_strip_type" in item, "Missing adhesive_strip_type"
        assert "die_cut_type" in item, "Missing die_cut_type"
        assert "bundling_type" in item, "Missing bundling_type"
        assert "box_type" in item, "Missing box_type"
        assert "filling_type" in item, "Missing filling_type"
        assert "inlay_type" in item, "Missing inlay_type"
        assert "zip_closure_type" in item, "Missing zip_closure_type"
        assert "roll_type" in item, "Missing roll_type"
        assert "packaging_type" in item, "Missing packaging_type"
        
        print(f"PASS: Item has all fields - bundling_type: {item.get('bundling_type')}, packaging_type: {item.get('packaging_type')}")
    
    def test_prefill_from_order_confirmation_returns_foil_weight(self):
        """Test that prefill includes calculated foil_weight"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "foil_weight" in data, "Missing foil_weight"
        assert data["foil_weight"], "foil_weight is empty"
        print(f"PASS: Foil weight calculated: {data['foil_weight']}")
    
    def test_prefill_from_order_confirmation_returns_transport_info(self):
        """Test that prefill includes transport_costs and transport_provider"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/{self.order_confirmation_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "transport_costs" in data, "Missing transport_costs"
        assert "transport_provider" in data, "Missing transport_provider"
        print(f"PASS: Transport info present - costs: {data['transport_costs']}, provider: {data['transport_provider']}")
    
    def test_prefill_from_order_confirmation_not_found(self):
        """Test that prefill returns 404 for non-existent order confirmation"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-order-confirmation/non-existent-id"
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("PASS: Returns 404 for non-existent order confirmation")
    
    # ============================================================================
    # PREFILL FROM DELIVERY NOTE TESTS
    # ============================================================================
    
    def test_prefill_from_delivery_note_returns_200(self):
        """Test that prefill from delivery note returns 200"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{self.delivery_note_id}"
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        print("PASS: Prefill from delivery note returns 200")
    
    def test_prefill_from_delivery_note_returns_delivery_note_number(self):
        """Test that prefill includes delivery_note_number"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{self.delivery_note_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "delivery_note_number" in data, "Missing delivery_note_number"
        assert data["delivery_note_number"], "delivery_note_number is empty"
        print(f"PASS: Delivery note number present: {data['delivery_note_number']}")
    
    def test_prefill_from_delivery_note_returns_delivery_address(self):
        """Test that prefill includes delivery address from recipient"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{self.delivery_note_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "delivery_address_name" in data, "Missing delivery_address_name"
        assert "delivery_address_street" in data, "Missing delivery_address_street"
        assert "delivery_address_city" in data, "Missing delivery_address_city"
        print(f"PASS: Delivery address from recipient: {data['delivery_address_name']}, {data['delivery_address_city']}")
    
    def test_prefill_from_delivery_note_returns_items_with_processing_fields(self):
        """Test that prefill includes items with processing fields (adhesive_strip_type, die_cut_type, etc.)"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-delivery-note/{self.delivery_note_id}"
        )
        assert response.status_code == 200
        data = response.json()
        
        assert "items" in data, "Missing items"
        assert len(data["items"]) > 0, "No items in response"
        
        item = data["items"][0]
        
        # Check that processing fields are present in the response structure
        # (values may be null if not set on the source)
        processing_fields = [
            "adhesive_strip_type", "die_cut_type", "bundling_type",
            "box_type", "filling_type", "inlay_type", "zip_closure_type",
            "roll_type", "packaging_type"
        ]
        
        for field in processing_fields:
            assert field in item, f"Missing {field} in item"
        
        print(f"PASS: Item has all processing fields in structure")
    
    def test_prefill_from_delivery_note_not_found(self):
        """Test that prefill returns 404 for non-existent delivery note"""
        response = self.session.get(
            f"{BASE_URL}/api/invoices/prefill-from-delivery-note/non-existent-id"
        )
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("PASS: Returns 404 for non-existent delivery note")
    
    # ============================================================================
    # ORDER CONFIRMATIONS LIST TEST
    # ============================================================================
    
    def test_order_confirmations_list_returns_data(self):
        """Test that order confirmations list endpoint works"""
        response = self.session.get(f"{BASE_URL}/api/order-confirmations")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Expected list response"
        assert len(data) > 0, "No order confirmations found"
        
        # Check first item has required fields
        oc = data[0]
        assert "id" in oc, "Missing id"
        assert "confirmation_number" in oc, "Missing confirmation_number"
        assert "customer_id" in oc or "customer_name" in oc, "Missing customer info"
        
        print(f"PASS: Order confirmations list works - found {len(data)} items")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
