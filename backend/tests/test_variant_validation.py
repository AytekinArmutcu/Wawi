"""
Test variant-aware validation for purchase inquiry to quote conversion
Tests the requirement that when variants exist, validation checks variant-level
EK/Lieferant/Lieferzeit instead of item-level fields.
"""
import pytest
import requests
import os
import uuid

from _testdaten import Testdaten, sitzung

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
def auth_headers(auth_token):
    """Auth headers for requests"""
    return {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    }


@pytest.fixture(scope="module")
def daten():
    d = Testdaten(sitzung(), "TEST_Variantenpruefung")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def anfrage_mit_varianten(daten):
    """Eigene Einkaufsanfrage mit zwei Varianten, denen EK, Lieferant und
    Lieferzeit fehlen. Bis 2026-09-28 stand hier EA-2026-00002 der Sandbox."""
    ea = daten.einkaufsanfrage(positionen=[daten.position(daten.artikel(), variants=[
        {"label": "10.000", "quantity": 10000, "is_base": True},
        {"label": "20.000", "quantity": 20000},
    ])])
    return ea["id"]


class TestVariantValidation:
    """Varianten vorhanden: geprueft wird je Variante, nicht die Position."""

    def test_get_purchase_inquiry_with_variants(self, daten, anfrage_mit_varianten):
        ea = daten.lesen(f"/api/purchase-inquiries/{anfrage_mit_varianten}")
        assert ea["inquiry_number"].startswith("EA-")
        assert len(ea["items"][0]["variants"]) == 2

    def test_variant_structure(self, daten, anfrage_mit_varianten):
        for v in daten.lesen(f"/api/purchase-inquiries/{anfrage_mit_varianten}")["items"][0]["variants"]:
            for feld in ("purchase_price_per_1000", "supplier_id", "delivery_time_min",
                         "delivery_time_max"):
                assert feld in v, feld

    def test_conversion_succeeds_with_complete_variants(self, daten, anfrage_mit_varianten):
        lieferant = daten.lieferant()
        ea = daten.lesen(f"/api/purchase-inquiries/{anfrage_mit_varianten}")
        for vi, v in enumerate(ea["items"][0]["variants"]):
            v.update(purchase_price_per_1000=50.0 + vi * 5, supplier_id=lieferant["id"],
                     supplier_name=lieferant["name"], delivery_time_min=2, delivery_time_max=4)
        r = requests.put(f"{BASE_URL}/api/purchase-inquiries/{anfrage_mit_varianten}",
                         headers=daten.s.headers, json={"items": ea["items"]})
        assert r.status_code == 200, r.text
        r = requests.post(f"{BASE_URL}/api/purchase-inquiries/{anfrage_mit_varianten}/convert-to-quote",
                          headers=daten.s.headers)
        # Vorher liess der Test auch ein 400 durch, solange es nicht um
        # Pflichtfelder ging. Mit vollstaendigen Varianten muss es klappen.
        assert r.status_code == 200, r.text
        daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")


class TestConversionValidationErrors:
    """Tests for validation error messages when variant data is incomplete"""
    
    def test_conversion_fails_with_missing_ek(self, auth_headers):
        """Test conversion fails when variant is missing EK (purchase_price_per_1000)"""
        # Create a new test purchase inquiry
        test_inquiry_id = self._create_test_inquiry_with_incomplete_variants(
            auth_headers,
            missing_field="purchase_price_per_1000"
        )
        
        if not test_inquiry_id:
            pytest.skip("Could not create test inquiry")
        
        try:
            # Try to convert - should fail
            response = requests.post(
                f"{BASE_URL}/api/purchase-inquiries/{test_inquiry_id}/convert-to-quote",
                headers=auth_headers
            )
            
            print(f"Conversion response: {response.status_code} - {response.text}")
            
            # Should fail with 400
            assert response.status_code == 400, f"Expected 400, got {response.status_code}"
            
            error = response.json()
            error_detail = error.get("detail", "")
            assert "Pflichtfelder fehlen" in error_detail, f"Expected 'Pflichtfelder fehlen' in error: {error_detail}"
            assert "EK/1.000" in error_detail, f"Expected 'EK/1.000' in error: {error_detail}"
        finally:
            # Cleanup: delete test inquiry
            self._delete_test_inquiry(auth_headers, test_inquiry_id)

    def test_conversion_fails_with_missing_supplier(self, auth_headers):
        """Test conversion fails when variant is missing supplier_id"""
        test_inquiry_id = self._create_test_inquiry_with_incomplete_variants(
            auth_headers,
            missing_field="supplier_id"
        )
        
        if not test_inquiry_id:
            pytest.skip("Could not create test inquiry")
        
        try:
            response = requests.post(
                f"{BASE_URL}/api/purchase-inquiries/{test_inquiry_id}/convert-to-quote",
                headers=auth_headers
            )
            
            print(f"Conversion response: {response.status_code} - {response.text}")
            
            assert response.status_code == 400, f"Expected 400, got {response.status_code}"
            
            error = response.json()
            error_detail = error.get("detail", "")
            assert "Pflichtfelder fehlen" in error_detail
            assert "Lieferant" in error_detail, f"Expected 'Lieferant' in error: {error_detail}"
        finally:
            self._delete_test_inquiry(auth_headers, test_inquiry_id)

    def test_conversion_fails_with_missing_delivery_time(self, auth_headers):
        """Test conversion fails when variant is missing delivery_time"""
        test_inquiry_id = self._create_test_inquiry_with_incomplete_variants(
            auth_headers,
            missing_field="delivery_time"
        )
        
        if not test_inquiry_id:
            pytest.skip("Could not create test inquiry")
        
        try:
            response = requests.post(
                f"{BASE_URL}/api/purchase-inquiries/{test_inquiry_id}/convert-to-quote",
                headers=auth_headers
            )
            
            print(f"Conversion response: {response.status_code} - {response.text}")
            
            assert response.status_code == 400, f"Expected 400, got {response.status_code}"
            
            error = response.json()
            error_detail = error.get("detail", "")
            assert "Pflichtfelder fehlen" in error_detail
            assert "Lieferzeit" in error_detail, f"Expected 'Lieferzeit' in error: {error_detail}"
        finally:
            self._delete_test_inquiry(auth_headers, test_inquiry_id)

    def _create_test_inquiry_with_incomplete_variants(self, auth_headers, missing_field):
        """Helper to create a test purchase inquiry with incomplete variant data"""
        # First, get a customer ID
        customers_response = requests.get(f"{BASE_URL}/api/customers", headers=auth_headers)
        if customers_response.status_code != 200 or not customers_response.json():
            print("No customers found")
            return None
        
        customer = customers_response.json()[0]
        customer_id = customer.get("id")
        
        # Create variants with missing field
        variants = []
        for i in range(2):
            v = {
                "label": f"Test Variant {i+1}",
                "quantity": 10000 * (i + 1),
                "is_base": i == 0,
            }
            # Add fields except the missing one
            if missing_field != "purchase_price_per_1000":
                v["purchase_price_per_1000"] = 50.0 + (i * 5)
            if missing_field != "supplier_id":
                v["supplier_id"] = "test-supplier"
                v["supplier_name"] = "Test Supplier"
            if missing_field != "delivery_time":
                v["delivery_time_min"] = 2
                v["delivery_time_max"] = 4
            variants.append(v)
        
        # Create the inquiry
        inquiry_data = {
            "customer_id": customer_id,
            "items": [{
                "position_number": 1,
                "article_id": "test-article",
                "article_name": "Test Article",
                "quantity": 10000,
                "variants": variants
            }],
            "status": "draft"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries",
            headers=auth_headers,
            json=inquiry_data
        )
        
        if response.status_code == 200 or response.status_code == 201:
            inquiry = response.json()
            print(f"Created test inquiry: {inquiry.get('id')}")
            return inquiry.get("id")
        else:
            print(f"Failed to create inquiry: {response.status_code} - {response.text}")
            return None

    def _delete_test_inquiry(self, auth_headers, inquiry_id):
        """Helper to delete test inquiry"""
        if inquiry_id:
            requests.delete(
                f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}",
                headers=auth_headers
            )


class TestNoVariantsValidation:
    """Test that item-level validation still works when no variants"""
    
    def test_item_level_validation_without_variants(self, auth_headers):
        """When no variants, should validate item-level fields"""
        # Get customer
        customers_response = requests.get(f"{BASE_URL}/api/customers", headers=auth_headers)
        if customers_response.status_code != 200 or not customers_response.json():
            pytest.skip("No customers")
        
        customer = customers_response.json()[0]
        
        # Create inquiry without variants but missing delivery_time
        inquiry_data = {
            "customer_id": customer.get("id"),
            "items": [{
                "position_number": 1,
                "article_id": "test-article",
                "article_name": "Test Article",
                "quantity": 10000,
                "purchase_price_per_1000": 50.0,
                # No variants, missing delivery_time
            }],
            "status": "draft"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/purchase-inquiries",
            headers=auth_headers,
            json=inquiry_data
        )
        
        if response.status_code not in [200, 201]:
            pytest.skip("Could not create inquiry")
        
        inquiry = response.json()
        inquiry_id = inquiry.get("id")
        
        try:
            # Try conversion - should fail due to missing delivery_time at item level
            convert_response = requests.post(
                f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}/convert-to-quote",
                headers=auth_headers
            )
            
            print(f"Conversion response: {convert_response.status_code} - {convert_response.text}")
            
            # Should fail with 400 and mention Lieferzeit
            assert convert_response.status_code == 400
            error_detail = convert_response.json().get("detail", "")
            assert "Lieferzeit" in error_detail, f"Expected 'Lieferzeit' in error: {error_detail}"
        finally:
            requests.delete(f"{BASE_URL}/api/purchase-inquiries/{inquiry_id}", headers=auth_headers)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
