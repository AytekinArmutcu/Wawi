"""
Tests for Multi-Variant Calculation feature
- PUT /api/purchase-inquiries/{inquiry_id}/items/{item_index}/variants
- Variant data persistence and retrieval
"""
import pytest
import requests
import os
import uuid

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')


class TestMultiVariantCalculation:
    """Tests for multi-variant calculation feature"""
    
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
        assert token, "No access_token in login response"
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get test inquiry EA-2026-00002
        inquiries_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries")
        assert inquiries_response.status_code == 200
        inquiries = inquiries_response.json()
        self.test_inquiry = next((inq for inq in inquiries if inq.get("inquiry_number") == "EA-2026-00002"), None)
        
        if not self.test_inquiry:
            pytest.skip("Test inquiry EA-2026-00002 not found")
    
    def test_variants_endpoint_exists(self):
        """Test that PUT /api/purchase-inquiries/{id}/items/{index}/variants endpoint exists"""
        inquiry_id = self.test_inquiry["id"]
        
        # Send a minimal variants update
        variants = [{"material": "ldpe", "quantity": 1000, "label": "Test"}]
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/variants",
            json=variants
        )
        
        # Should return 200 or success message
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
    
    def test_save_multiple_variants(self):
        """Test saving multiple variants for an item"""
        inquiry_id = self.test_inquiry["id"]
        
        # Create 3 variants (material × quantities)
        variants = [
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 10000,
                "is_base": True,
                "label": "LDPE 50 µ - 10.000 Stk",
                "purchase_price_per_1000": 78.00,
                "supplier_id": None,
                "supplier_name": None,
                "delivery_time_min": None,
                "delivery_time_max": None
            },
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 25000,
                "is_base": False,
                "label": "LDPE 50 µ - 25.000 Stk",
                "purchase_price_per_1000": 72.00,
                "supplier_id": None,
                "supplier_name": None,
                "delivery_time_min": None,
                "delivery_time_max": None
            },
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 50000,
                "is_base": False,
                "label": "LDPE 50 µ - 50.000 Stk",
                "purchase_price_per_1000": 65.00,
                "supplier_id": None,
                "supplier_name": None,
                "delivery_time_min": None,
                "delivery_time_max": None
            }
        ]
        
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/variants",
            json=variants
        )
        
        assert response.status_code == 200, f"Failed to save variants: {response.text}"
        data = response.json()
        assert data.get("success") == True
        
        # Verify variants were persisted
        get_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}")
        assert get_response.status_code == 200
        
        inquiry_data = get_response.json()
        items = inquiry_data.get("items", [])
        assert len(items) > 0, "No items in inquiry"
        
        saved_variants = items[0].get("variants", [])
        assert len(saved_variants) == 3, f"Expected 3 variants, got {len(saved_variants)}"
        
        # Verify variant data
        assert saved_variants[0]["quantity"] == 10000
        assert saved_variants[0]["is_base"] == True
        assert saved_variants[0]["purchase_price_per_1000"] == 78.00
        
        assert saved_variants[1]["quantity"] == 25000
        assert saved_variants[1]["is_base"] == False
        assert saved_variants[1]["purchase_price_per_1000"] == 72.00
        
        assert saved_variants[2]["quantity"] == 50000
        assert saved_variants[2]["is_base"] == False
        assert saved_variants[2]["purchase_price_per_1000"] == 65.00
    
    def test_save_variants_with_price_calculation(self):
        """Test saving variants with price_calculation data"""
        inquiry_id = self.test_inquiry["id"]
        
        # Create variant with price_calculation result
        variants = [
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 10000,
                "is_base": True,
                "label": "LDPE 50 µ - 10.000 Stk",
                "purchase_price_per_1000": 78.00,
                "price_calculation": {
                    "folientyp": "FLACHBEUTEL",
                    "result": {
                        "program": "TEST_PROGRAM",
                        "gesamt_kg": "27.7",
                        "kg_per_1000": "2.77"
                    }
                }
            }
        ]
        
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/variants",
            json=variants
        )
        
        assert response.status_code == 200, f"Failed to save variants with price_calculation: {response.text}"
        
        # Verify price_calculation was persisted
        get_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}")
        assert get_response.status_code == 200
        
        inquiry_data = get_response.json()
        saved_variants = inquiry_data.get("items", [])[0].get("variants", [])
        
        assert len(saved_variants) == 1
        assert saved_variants[0].get("price_calculation") is not None
        assert saved_variants[0]["price_calculation"]["result"]["program"] == "TEST_PROGRAM"
    
    def test_invalid_item_index(self):
        """Test that invalid item index returns 404"""
        inquiry_id = self.test_inquiry["id"]
        
        # Try to update variants for non-existent item index
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/999/variants",
            json=[{"material": "test", "quantity": 1000, "label": "Test"}]
        )
        
        assert response.status_code == 404, f"Expected 404 for invalid index, got {response.status_code}"
    
    def test_invalid_inquiry_id(self):
        """Test that invalid inquiry ID returns 404"""
        fake_id = str(uuid.uuid4())
        
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{fake_id}/items/0/variants",
            json=[{"material": "test", "quantity": 1000, "label": "Test"}]
        )
        
        assert response.status_code == 404, f"Expected 404 for invalid inquiry ID, got {response.status_code}"
    
    def test_empty_variants_array(self):
        """Test saving empty variants array (clears existing variants)"""
        inquiry_id = self.test_inquiry["id"]
        
        # First save some variants
        self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/variants",
            json=[{"material": "test", "quantity": 1000, "label": "Test"}]
        )
        
        # Now clear with empty array
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/variants",
            json=[]
        )
        
        assert response.status_code == 200
        
        # Verify variants are cleared
        get_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}")
        assert get_response.status_code == 200
        
        inquiry_data = get_response.json()
        saved_variants = inquiry_data.get("items", [])[0].get("variants", [])
        assert len(saved_variants) == 0, f"Expected 0 variants after clearing, got {len(saved_variants)}"


class TestPriceCalculationEndpoint:
    """Tests for the price calculation endpoint (existing functionality)"""
    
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
        assert login_response.status_code == 200
        token = login_response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Get test inquiry
        inquiries_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries")
        inquiries = inquiries_response.json()
        self.test_inquiry = next((inq for inq in inquiries if inq.get("inquiry_number") == "EA-2026-00002"), None)
        
        if not self.test_inquiry:
            pytest.skip("Test inquiry EA-2026-00002 not found")
    
    def test_save_price_calculation(self):
        """Test saving price calculation for an item"""
        inquiry_id = self.test_inquiry["id"]
        
        calc_data = {
            "folientyp": "FLACHBEUTEL",
            "material": "LDPE",
            "material_staerke": 50,
            "quotation": 78,
            "menge": 10000,
            "klebverschluss": "OHNE",
            "stanzung": "OHNE",
            "druck": "AB 2 FARBE",
            "inlay": "OHNE",
            "masse_breite": 200,
            "masse_laenge": 300,
            "druckkosten": 450,
            "fob_zu_dap": False,
            "result": {
                "program": "TEST",
                "gesamt_kg": "27.7"
            }
        }
        
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/items/0/price-calculation",
            json=calc_data
        )
        
        assert response.status_code == 200, f"Failed to save price calculation: {response.text}"


# Cleanup test - restore original variants after tests
class TestCleanup:
    """Cleanup after tests"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        if login_response.status_code == 200:
            token = login_response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_restore_test_data(self):
        """Restore test data to original state"""
        # Get inquiry
        inquiries_response = self.session.get(f"{BASE_URL}/api/purchase-inquiries")
        if inquiries_response.status_code != 200:
            pytest.skip("Cannot restore - login failed")
        
        inquiries = inquiries_response.json()
        test_inquiry = next((inq for inq in inquiries if inq.get("inquiry_number") == "EA-2026-00002"), None)
        
        if not test_inquiry:
            pytest.skip("Test inquiry not found")
        
        # Restore 3 variants
        variants = [
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 10000,
                "is_base": True,
                "label": "LDPE 50 µ - 10.000 Stk",
                "purchase_price_per_1000": 78.00
            },
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 25000,
                "is_base": False,
                "label": "LDPE 50 µ - 25.000 Stk",
                "purchase_price_per_1000": 72.00
            },
            {
                "material": "ldpe",
                "material_thickness": 50,
                "quantity": 50000,
                "is_base": False,
                "label": "LDPE 50 µ - 50.000 Stk",
                "purchase_price_per_1000": 65.00
            }
        ]
        
        response = self.session.put(
            f"{BASE_URL}/api/purchase-inquiries/{test_inquiry['id']}/items/0/variants",
            json=variants
        )
        
        assert response.status_code == 200, "Failed to restore test data"
