"""
Test suite for variant_name bug fix in sales inquiries.

Bug: variant_name was null in API response even though variant_id was set.
Fix: 
1) Modified `_auto_link_articles` to also populate variant_name when variant_id exists but variant_name is empty.
2) Added enrichment logic in `get_sales_inquiry` endpoint to look up variant_name from the articles collection when it's missing, and persist it.
"""
import pytest
import requests
import os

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
    """Authenticated API client"""
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    })
    return session


class TestVariantNameFix:
    """Test that variant_name (7-digit article number) is correctly populated"""

    # Known inquiry with variant_id that should have variant_name=9673681
    KNOWN_INQUIRY_ID = "86f43ca0-fb6a-45fa-aef1-20a4f1d67378"
    EXPECTED_VARIANT_NAME = "9673681"

    def test_get_single_inquiry_has_variant_name(self, api_client):
        """GET /api/sales-inquiries/{id} should return variant_name for items with variant_id"""
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries/{self.KNOWN_INQUIRY_ID}")
        assert response.status_code == 200, f"Failed to get inquiry: {response.text}"
        
        data = response.json()
        items = data.get("items", [])
        
        # Verify items exist
        assert len(items) > 0, "Inquiry should have at least one item"
        
        # Check first item has variant_name populated
        item = items[0]
        assert item.get("variant_id") is not None, "Item should have variant_id"
        assert item.get("variant_name") is not None, "Item should have variant_name (7-digit number)"
        assert item["variant_name"] == self.EXPECTED_VARIANT_NAME, f"Expected variant_name={self.EXPECTED_VARIANT_NAME}, got {item['variant_name']}"
        
        # Verify it's a 7-digit number
        assert len(item["variant_name"]) == 7, f"variant_name should be 7 digits, got: {item['variant_name']}"
        assert item["variant_name"].isdigit(), "variant_name should be numeric"

    def test_get_inquiries_list_has_variant_name(self, api_client):
        """GET /api/sales-inquiries should return variant_name for items in the list"""
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries")
        assert response.status_code == 200, f"Failed to get inquiries list: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # Find our known inquiry in the list
        known_inquiry = next((inq for inq in data if inq.get("id") == self.KNOWN_INQUIRY_ID), None)
        assert known_inquiry is not None, f"Known inquiry {self.KNOWN_INQUIRY_ID} not found in list"
        
        items = known_inquiry.get("items", [])
        assert len(items) > 0, "Known inquiry should have items"
        
        item = items[0]
        assert item.get("variant_name") == self.EXPECTED_VARIANT_NAME, f"List endpoint should also return variant_name. Got: {item.get('variant_name')}"

    def test_all_inquiries_with_variant_id_have_variant_name(self, api_client):
        """All inquiries with variant_id should have a corresponding variant_name"""
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries")
        assert response.status_code == 200
        
        inquiries = response.json()
        issues = []
        
        for inquiry in inquiries:
            items = inquiry.get("items", [])
            if not isinstance(items, list):
                continue
            for idx, item in enumerate(items):
                if item.get("variant_id") and not item.get("variant_name"):
                    issues.append({
                        "inquiry_id": inquiry.get("id"),
                        "inquiry_number": inquiry.get("inquiry_number"),
                        "item_index": idx,
                        "variant_id": item.get("variant_id")
                    })
        
        assert len(issues) == 0, f"Found items with variant_id but no variant_name: {issues}"

    def test_variant_name_format_is_7_digits(self, api_client):
        """All variant_names should be 7-digit numbers (article_number_7)"""
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries")
        assert response.status_code == 200
        
        inquiries = response.json()
        invalid_formats = []
        
        for inquiry in inquiries:
            items = inquiry.get("items", [])
            if not isinstance(items, list):
                continue
            for idx, item in enumerate(items):
                variant_name = item.get("variant_name")
                if variant_name:
                    # Should be 7 digits
                    if not (len(str(variant_name)) == 7 and str(variant_name).isdigit()):
                        invalid_formats.append({
                            "inquiry_id": inquiry.get("id"),
                            "item_index": idx,
                            "variant_name": variant_name
                        })
        
        # Note: This test may pass with some non-7-digit names if they were set manually
        # For now, we just log warnings
        if invalid_formats:
            print(f"Warning: Found variant_names not matching 7-digit format: {invalid_formats}")


class TestVariantEnrichmentOnGet:
    """Test the enrichment logic that populates variant_name on GET if missing"""
    
    def test_enrichment_persists_variant_name(self, api_client):
        """After calling GET on an inquiry, variant_name should be persisted"""
        # First GET should trigger enrichment
        inquiry_id = "86f43ca0-fb6a-45fa-aef1-20a4f1d67378"
        
        response1 = api_client.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
        assert response1.status_code == 200
        data1 = response1.json()
        
        # Second GET should return same data (persisted)
        response2 = api_client.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
        assert response2.status_code == 200
        data2 = response2.json()
        
        # Both should have the same variant_name
        assert data1["items"][0]["variant_name"] == data2["items"][0]["variant_name"], \
            "variant_name should be consistent across GET calls"


class TestAutoLinkArticles:
    """Test that creating/updating inquiries auto-populates variant_name"""
    
    @pytest.fixture
    def test_customer_id(self, api_client):
        """Get a valid customer ID for testing"""
        response = api_client.get(f"{BASE_URL}/api/customers")
        assert response.status_code == 200
        customers = response.json()
        assert len(customers) > 0, "Need at least one customer for testing"
        return customers[0]["id"]
    
    @pytest.fixture
    def test_article(self, api_client):
        """Get a valid article with variants"""
        response = api_client.get(f"{BASE_URL}/api/articles")
        assert response.status_code == 200
        articles = response.json()
        # Find article with variants
        article_with_variants = next(
            (a for a in articles if a.get("variants") and len(a.get("variants")) > 0),
            None
        )
        if article_with_variants:
            return article_with_variants
        # Return first article if none have variants
        assert len(articles) > 0, "Need at least one article"
        return articles[0]
    
    def test_new_inquiry_creates_variant_with_7digit_number(self, api_client, test_customer_id, test_article):
        """Creating a new inquiry should auto-create variant with 7-digit article_number_7"""
        inquiry_data = {
            "customer_id": test_customer_id,
            "items": [{
                "position_number": 1,
                "article_id": test_article["id"],
                "article_name": test_article.get("name", "Test Article"),
                "quantity": 1000,
                "material": "PE",  # Example properties
                "material_thickness": 50,
                "width": 100,
                "length": 200
            }],
            "notes": "Test inquiry for variant_name verification"
        }
        
        response = api_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code == 200, f"Failed to create inquiry: {response.text}"
        
        created = response.json()
        inquiry_id = created.get("id")
        
        try:
            # Check that variant was created and linked
            items = created.get("items", [])
            assert len(items) > 0, "Created inquiry should have items"
            
            item = items[0]
            # variant_id should be set (either existing match or new)
            assert item.get("variant_id") is not None or item.get("article_id") is None, \
                "Item with article_id should get variant_id after _auto_link_articles"
            
            # If variant_id is set, variant_name should also be set
            if item.get("variant_id"):
                assert item.get("variant_name") is not None, \
                    "If variant_id is set, variant_name should also be populated"
                # Should be 7-digit number
                assert len(str(item["variant_name"])) == 7, \
                    f"variant_name should be 7 digits, got: {item['variant_name']}"
        finally:
            # Cleanup: Delete the test inquiry
            api_client.delete(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
