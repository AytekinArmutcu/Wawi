"""
Test suite for AllCalcModal functionality - Price Calculation and Variant Saving
Tests: 
- PUT /api/purchase-inquiries/{id}/items/{idx}/price-calculation 
- PUT /api/purchase-inquiries/{id}/items/{idx}/variants
"""
import pytest
import requests
import os
import json

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test inquiry with variants
TEST_INQUIRY_ID = "a4eceb5d-69fd-4e45-bd57-19f18bbf5022"  # EA-2026-00011
ALT_INQUIRY_ID = "83a6b1bc-d58b-4ccb-94cb-bbc37ef5611c"  # EA-2026-00013


class TestAuth:
    """Get auth token for authenticated requests"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Login and get access_token"""
        response = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
        )
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        # Note: API returns "access_token" not "token"
        token = data.get("access_token") or data.get("token")
        assert token, f"No token in response: {data}"
        return token
    
    @pytest.fixture(scope="class")
    def auth_headers(self, auth_token):
        """Return headers with auth token"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }


class TestPurchaseInquiryAccess(TestAuth):
    """Verify we can access the test purchase inquiry"""
    
    def test_get_purchase_inquiry(self, auth_headers):
        """Test GET /api/purchase-inquiries/{id}"""
        response = requests.get(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Failed to get inquiry: {response.text}"
        data = response.json()
        
        # Verify inquiry structure
        assert "id" in data
        assert "inquiry_number" in data
        assert "items" in data
        
        # EA-2026-00011 should have 2 items
        items = data.get("items", [])
        assert len(items) >= 1, "Inquiry should have at least 1 item"
        
        print(f"Inquiry: {data.get('inquiry_number')}")
        print(f"Items count: {len(items)}")
        
        # Check if items have variants
        for i, item in enumerate(items):
            variants = item.get("variants", [])
            print(f"Item {i} ({item.get('article_name', 'Unknown')}): {len(variants)} variants")


class TestPriceCalculationEndpoint(TestAuth):
    """Test PUT /api/purchase-inquiries/{id}/items/{idx}/price-calculation"""
    
    def test_save_price_calculation_item_0(self, auth_headers):
        """Test saving price calculation for first item (index 0)"""
        calc_data = {
            "position_number": 1,
            "article_name": "Flachbeutel",
            "folientyp": "FLACHBEUTEL",
            "material": "LDPE",
            "material_staerke": 50,
            "quotation": 78.0,
            "menge": 10000,
            "verbund_materialien": [],
            "klebverschluss": "OHNE",
            "stanzung": "OHNE",
            "druck": "AB 2 FARBE",
            "inlay": "OHNE",
            "masse_breite": 200,
            "masse_laenge": 300,
            "druckkosten": 0.4,
            "fob_zu_dap": False,
            "verschnitt": False,
            "extra_beutel": False,
            "seitentasche": False,
            "bodenfalte": False,
            "falten": False,
            "header": False,
            "breite_unten": False,
            "result": {
                "program": "TEST-PROGRAM",
                "diff_pr_quot": "5%",
                "program_kg_preise": "2.50",
                "quotation_kg_preise": "2.60",
                "gesamt_kg": "27.70",
                "kg_per_1000": "2.77"
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/0/price-calculation",
            headers=auth_headers,
            json=calc_data
        )
        
        assert response.status_code == 200, f"Failed to save calc: {response.text}"
        data = response.json()
        assert data.get("success") == True or "success" in str(data).lower(), f"Unexpected response: {data}"
        print(f"Price calculation saved for item 0: {data}")
    
    def test_save_price_calculation_item_1(self, auth_headers):
        """Test saving price calculation for second item (index 1)"""
        calc_data = {
            "position_number": 2,
            "article_name": "Headerbeutel",
            "folientyp": "HEADERBEUTEL",
            "material": "HDPE",
            "material_staerke": 78,
            "quotation": 47.0,
            "menge": 20000,
            "verbund_materialien": [],
            "klebverschluss": "REVERSIBEL",
            "stanzung": "mit Euroloch",
            "druck": "AB 2 FARBE",
            "inlay": "MIT",
            "masse_breite": 89,
            "masse_laenge": 67,
            "druckkosten": 0.4,
            "fob_zu_dap": False,
            "verschnitt": False,
            "extra_beutel": False,
            "seitentasche": False,
            "bodenfalte": False,
            "falten": False,
            "header": True,
            "header_wert": 34,
            "breite_unten": False,
            "result": {
                "program": "TEST-PROGRAM-2",
                "diff_pr_quot": "3%"
            }
        }
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/1/price-calculation",
            headers=auth_headers,
            json=calc_data
        )
        
        assert response.status_code == 200, f"Failed to save calc: {response.text}"
        data = response.json()
        assert data.get("success") == True or "success" in str(data).lower()
        print(f"Price calculation saved for item 1: {data}")
    
    def test_save_price_calculation_invalid_index(self, auth_headers):
        """Test saving price calculation with invalid item index returns 404"""
        calc_data = {"position_number": 99, "material": "TEST"}
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/99/price-calculation",
            headers=auth_headers,
            json=calc_data
        )
        
        assert response.status_code == 404, f"Expected 404, got {response.status_code}: {response.text}"
        print("Correctly rejected invalid item index with 404")
    
    def test_verify_price_calculation_persisted(self, auth_headers):
        """Verify price calculation was saved by re-fetching inquiry"""
        response = requests.get(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        assert len(items) >= 2, "Should have at least 2 items"
        
        # Check item 0 has price_calculation
        item0_calc = items[0].get("price_calculation")
        assert item0_calc is not None, "Item 0 should have price_calculation"
        assert item0_calc.get("material") == "LDPE", f"Expected LDPE, got {item0_calc.get('material')}"
        print(f"Item 0 price_calculation verified: material={item0_calc.get('material')}")
        
        # Check item 1 has price_calculation  
        item1_calc = items[1].get("price_calculation")
        assert item1_calc is not None, "Item 1 should have price_calculation"
        assert item1_calc.get("material") == "HDPE", f"Expected HDPE, got {item1_calc.get('material')}"
        print(f"Item 1 price_calculation verified: material={item1_calc.get('material')}")


class TestVariantsEndpoint(TestAuth):
    """Test PUT /api/purchase-inquiries/{id}/items/{idx}/variants"""
    
    def test_save_variants_item_0(self, auth_headers):
        """Test saving variants for first item (index 0)"""
        variants_data = [
            {
                "label": "10.000 Stk",
                "is_base": True,
                "quantity": 10000,
                "material": "LDPE",
                "material_thickness": 50,
                "purchase_price_per_1000": 78,
                "price_calculation": {
                    "material": "LDPE",
                    "quotation": 78,
                    "menge": 10000,
                    "result": {"program": "VARIANT-TEST-1"}
                }
            },
            {
                "label": "20.000 Stk",
                "is_base": False,
                "quantity": 20000,
                "material": "LDPE",
                "material_thickness": 50,
                "purchase_price_per_1000": 77,
                "price_calculation": {
                    "material": "LDPE",
                    "quotation": 77,
                    "menge": 20000,
                    "result": {"program": "VARIANT-TEST-2"}
                }
            }
        ]
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/0/variants",
            headers=auth_headers,
            json=variants_data
        )
        
        assert response.status_code == 200, f"Failed to save variants: {response.text}"
        data = response.json()
        assert data.get("success") == True or "success" in str(data).lower()
        print(f"Variants saved for item 0: {data}")
    
    def test_save_variants_item_1(self, auth_headers):
        """Test saving variants for second item (index 1)"""
        variants_data = [
            {
                "label": "20.000 Stk",
                "is_base": True,
                "quantity": 20000,
                "material": "HDPE",
                "material_thickness": 78,
                "purchase_price_per_1000": 47,
                "price_calculation": {
                    "material": "HDPE",
                    "quotation": 47,
                    "menge": 20000,
                    "result": {"program": "HEADER-TEST-1"}
                }
            },
            {
                "label": "30.000 Stk",
                "is_base": False,
                "quantity": 30000,
                "material": "HDPE",
                "material_thickness": 78,
                "purchase_price_per_1000": 77,
                "price_calculation": {
                    "material": "HDPE",
                    "quotation": 77,
                    "menge": 30000,
                    "result": {"program": "HEADER-TEST-2"}
                }
            }
        ]
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/1/variants",
            headers=auth_headers,
            json=variants_data
        )
        
        assert response.status_code == 200, f"Failed to save variants: {response.text}"
        data = response.json()
        assert data.get("success") == True or "success" in str(data).lower()
        print(f"Variants saved for item 1: {data}")
    
    def test_save_variants_invalid_index(self, auth_headers):
        """Test saving variants with invalid item index returns 404"""
        variants_data = [{"label": "Test", "quantity": 1000}]
        
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}/items/99/variants",
            headers=auth_headers,
            json=variants_data
        )
        
        assert response.status_code == 404, f"Expected 404, got {response.status_code}"
        print("Correctly rejected invalid item index with 404")
    
    def test_verify_variants_persisted(self, auth_headers):
        """Verify variants were saved by re-fetching inquiry"""
        response = requests.get(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_INQUIRY_ID}",
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        
        items = data.get("items", [])
        
        # Check item 0 variants
        item0_variants = items[0].get("variants", [])
        assert len(item0_variants) == 2, f"Item 0 should have 2 variants, got {len(item0_variants)}"
        
        # Verify first variant has price_calculation
        v0 = item0_variants[0]
        assert v0.get("label") == "10.000 Stk"
        assert v0.get("price_calculation") is not None
        print(f"Item 0 variant 0: {v0.get('label')}, has price_calculation: {v0.get('price_calculation') is not None}")
        
        # Check item 1 variants
        item1_variants = items[1].get("variants", [])
        assert len(item1_variants) == 2, f"Item 1 should have 2 variants, got {len(item1_variants)}"
        print(f"Item 1 has {len(item1_variants)} variants with price_calculation data")


class TestInquiryNotFound(TestAuth):
    """Test error handling for non-existent inquiry"""
    
    def test_price_calc_inquiry_not_found(self, auth_headers):
        """Test price calculation endpoint with non-existent inquiry ID"""
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/non-existent-id/items/0/price-calculation",
            headers=auth_headers,
            json={"material": "TEST"}
        )
        assert response.status_code == 404
        print("Correctly returned 404 for non-existent inquiry")
    
    def test_variants_inquiry_not_found(self, auth_headers):
        """Test variants endpoint with non-existent inquiry ID"""
        response = requests.put(
            f"{BASE_URL}/api/purchase-inquiries/non-existent-id/items/0/variants",
            headers=auth_headers,
            json=[{"label": "Test"}]
        )
        assert response.status_code == 404
        print("Correctly returned 404 for non-existent inquiry")


class TestAltInquiry(TestAuth):
    """Test with alternative inquiry EA-2026-00013"""
    
    def test_get_alt_inquiry(self, auth_headers):
        """Verify alternative inquiry exists and has items with variants"""
        response = requests.get(
            f"{BASE_URL}/api/purchase-inquiries/{ALT_INQUIRY_ID}",
            headers=auth_headers
        )
        
        if response.status_code == 404:
            pytest.skip("Alternative inquiry EA-2026-00013 not found")
        
        assert response.status_code == 200
        data = response.json()
        
        print(f"Alt Inquiry: {data.get('inquiry_number')}")
        items = data.get("items", [])
        print(f"Items: {len(items)}")
        for i, item in enumerate(items):
            variants = item.get("variants", [])
            print(f"  Item {i}: {len(variants)} variants")
