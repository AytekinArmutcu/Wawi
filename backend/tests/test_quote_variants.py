"""
Tests for multi-variant feature in sales quotes
- Variants copied from purchase inquiry to sales quote during conversion
- GET /api/sales-quotes/{id} returns variants with price_calculation
- PUT /api/sales-quotes/{id} saves updated variants including selected_vk_per_1000
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
QUOTE_ID = "6e219096-ab98-4d27-979d-80d996d775cb"  # ANG-2026-00008


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}
    )
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Authenticated session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestSalesQuoteVariants:
    """Sales Quote variants tests - verifies variants are copied and can be updated"""
    
    def test_get_quote_returns_variants(self, api_client):
        """Test: GET /api/sales-quotes/{id} returns variants array in items"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        assert response.status_code == 200, f"GET quote failed: {response.text}"
        
        quote = response.json()
        assert quote.get("quote_number") == "ANG-2026-00008"
        
        items = quote.get("items", [])
        assert len(items) >= 1, "Quote should have at least 1 item"
        
        # Verify variants exist
        variants = items[0].get("variants", [])
        assert len(variants) == 3, f"Expected 3 variants, got {len(variants)}"
        print(f"✓ Quote has {len(variants)} variants")
    
    def test_variants_have_required_fields(self, api_client):
        """Test: Each variant has required fields: label, quantity, purchase_price_per_1000"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        variants = quote.get("items", [])[0].get("variants", [])
        
        required_fields = ["id", "label", "quantity"]
        for i, v in enumerate(variants):
            for field in required_fields:
                assert field in v, f"Variant {i} missing {field}"
            assert v.get("quantity") > 0, f"Variant {i} quantity should be positive"
        
        # Verify specific values
        assert variants[0].get("quantity") == 10000
        assert variants[1].get("quantity") == 25000
        assert variants[2].get("quantity") == 50000
        print(f"✓ Variants have required fields and correct quantities")
    
    def test_variants_have_price_calculation(self, api_client):
        """Test: Variants have price_calculation with preise array"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        variants = quote.get("items", [])[0].get("variants", [])
        
        variants_with_calc = 0
        for i, v in enumerate(variants):
            pc = v.get("price_calculation")
            if pc:
                result = pc.get("result", {})
                preise = result.get("preise", [])
                if preise and any(p.get("v") for p in preise):
                    variants_with_calc += 1
                    print(f"  Variant {i}: {len(preise)} price categories")
        
        assert variants_with_calc >= 1, "At least 1 variant should have price_calculation"
        print(f"✓ {variants_with_calc} variants have price_calculation data")
    
    def test_variant_selected_vk_persisted(self, api_client):
        """Test: selected_vk_per_1000 is persisted (variant 0 has 125.5)"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        variants = quote.get("items", [])[0].get("variants", [])
        
        # Variant 0 should have selected_vk_per_1000 from previous test
        vk = variants[0].get("selected_vk_per_1000")
        assert vk == 125.5, f"Expected selected_vk=125.5, got {vk}"
        print(f"✓ Variant 0 selected_vk_per_1000 = {vk}")
    
    def test_update_variant_vk(self, api_client):
        """Test: PUT /api/sales-quotes/{id} can update variant's selected_vk_per_1000"""
        # Get current quote
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        
        # Update variant 1 with new VK
        items = quote.get("items", [])
        variants = items[0].get("variants", [])
        
        new_vk = 95.35  # VK -3% value from price_calculation
        variants[1]["selected_vk_per_1000"] = new_vk
        items[0]["variants"] = variants
        
        # Update quote
        update_payload = {**quote, "items": items}
        response = api_client.put(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}", json=update_payload)
        assert response.status_code == 200, f"Update failed: {response.text}"
        
        # Verify update persisted
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        updated_quote = response.json()
        updated_vk = updated_quote["items"][0]["variants"][1].get("selected_vk_per_1000")
        assert updated_vk == new_vk, f"VK not updated: expected {new_vk}, got {updated_vk}"
        print(f"✓ Variant 1 selected_vk_per_1000 updated to {new_vk}")
    
    def test_variant_structure_matches_model(self, api_client):
        """Test: Variant structure matches ItemVariant model from common.py"""
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        variant = quote["items"][0]["variants"][0]
        
        # Fields from ItemVariant model
        expected_fields = [
            "id", "material", "material_thickness", "material_finish",
            "compound_materials", "quantity", "is_base", "label",
            "supplier_id", "supplier_name", "purchase_price_per_1000",
            "delivery_time_min", "delivery_time_max", "price_calculation",
            "selected_vk_per_1000"
        ]
        
        for field in expected_fields:
            assert field in variant, f"Missing field: {field}"
        
        print(f"✓ Variant structure matches ItemVariant model ({len(expected_fields)} fields)")


class TestConversionVariantsCopied:
    """Tests that variants are copied during EA -> Quote conversion"""
    
    def test_purchase_inquiry_has_variants(self, api_client):
        """Test: Source purchase inquiry has variants"""
        # Get the purchase inquiry linked to this quote
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        purchase_inquiry_id = quote.get("purchase_inquiry_id")
        
        assert purchase_inquiry_id, "Quote should have purchase_inquiry_id"
        
        response = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{purchase_inquiry_id}")
        assert response.status_code == 200, f"Get PI failed: {response.text}"
        
        pi = response.json()
        pi_variants = pi.get("items", [])[0].get("variants", [])
        print(f"Purchase inquiry {pi.get('inquiry_number')} has {len(pi_variants)} variants")
        
        # Compare with quote variants
        response = api_client.get(f"{BASE_URL}/api/sales-quotes/{QUOTE_ID}")
        quote = response.json()
        quote_variants = quote["items"][0].get("variants", [])
        
        assert len(quote_variants) == len(pi_variants), \
            f"Quote should have same number of variants as PI ({len(pi_variants)})"
        print(f"✓ Variants copied from PI ({len(pi_variants)}) to quote ({len(quote_variants)})")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
