"""
Test suite for duplicate variant detection feature.
Tests the POST /api/articles/{article_id}/add-variant endpoint.

Features tested:
- Create new variant returns is_duplicate: false
- Create duplicate variant returns is_duplicate: true with correct message
- Duplicate detection returns existing variant data
- Login functionality still works
- Articles API still works
"""

import pytest
import requests
import os
import uuid

# Get BASE_URL from environment
BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
if not BASE_URL:
    raise ValueError("REACT_APP_BACKEND_URL environment variable not set")


class TestDuplicateVariantDetection:
    """Test suite for duplicate variant detection in articles"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Get authentication token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        data = response.json()
        assert "access_token" in data, "No access_token in response"
        return data["access_token"]
    
    @pytest.fixture(scope="class")
    def auth_headers(self, auth_token):
        """Get headers with auth token"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }
    
    @pytest.fixture(scope="class")
    def test_article(self, auth_headers):
        """Create a test article for variant testing"""
        unique_id = str(uuid.uuid4())[:8]
        article_data = {
            "name": f"TEST_DuplicateVariant_Article_{unique_id}",
            "base_sku": f"TEST-DV-{unique_id}",
            "product_group": "Test",
            "has_material": True,
            "has_printing": True,
            "has_die_cut": True,
            "has_adhesive_strip": True,
            "has_bundling": True,
            "has_zip_closure": True,
            "has_box": True,
            "has_filling": True,
            "has_roll": True,
            "has_inlay": True,
            "has_packaging": True,
            "variants": []
        }
        
        response = requests.post(
            f"{BASE_URL}/api/articles",
            json=article_data,
            headers=auth_headers
        )
        assert response.status_code == 200, f"Failed to create test article: {response.text}"
        data = response.json()
        # API returns {"article": {...}, "message": "..."}
        article = data.get("article", data)
        yield article
        
        # Cleanup: Delete test article
        requests.delete(f"{BASE_URL}/api/articles/{article['id']}", headers=auth_headers)
    
    def test_login_functionality(self):
        """Test that login API still works correctly"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        
        assert response.status_code == 200, f"Login failed with status {response.status_code}"
        data = response.json()
        
        # Verify response structure
        assert "access_token" in data, "Missing access_token in login response"
        assert "token_type" in data, "Missing token_type in login response"
        assert "user" in data, "Missing user in login response"
        assert data["token_type"] == "bearer", "Token type should be 'bearer'"
        
        # Verify user data
        user = data["user"]
        assert user["email"] == os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "User email mismatch"
        print("✓ Login functionality works correctly")
    
    def test_articles_api_works(self, auth_headers):
        """Test that GET /api/articles still works"""
        response = requests.get(f"{BASE_URL}/api/articles", headers=auth_headers)
        
        assert response.status_code == 200, f"Articles API failed with status {response.status_code}"
        data = response.json()
        
        # Verify response is a list
        assert isinstance(data, list), "Articles response should be a list"
        print(f"✓ Articles API works - returned {len(data)} articles")
    
    def test_create_new_variant_returns_is_duplicate_false(self, auth_headers, test_article):
        """Test that creating a new variant returns is_duplicate: false"""
        unique_id = str(uuid.uuid4())[:8]
        variant_data = {
            "name": f"TEST_NewVariant_{unique_id}",
            "sku": f"TEST-NV-{unique_id}",
            "material": "ldpe",
            "material_thickness": 50,
            "material_finish": "transparent",
            "width": 100,
            "length": 200,
            "height": 10,
            "print_sides": "one_sided",
            "color_count": "2",
            "print_motif": "logo",
            "die_cut_type": "none",
            "adhesive_strip_type": "none",
            "bundling_type": "none",
            "zip_closure_type": "none",
            "box_type": "none",
            "filling_type": "none",
            "roll_type": "none",
            "inlay_type": "none",
            "packaging_type": "bag"
        }
        
        response = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=variant_data,
            headers=auth_headers
        )
        
        assert response.status_code == 200, f"Add variant failed: {response.text}"
        data = response.json()
        
        # Verify response structure
        assert "is_duplicate" in data, "Missing is_duplicate in response"
        assert "variant" in data, "Missing variant in response"
        
        # Verify is_duplicate is false for new variant
        assert data["is_duplicate"] == False, f"Expected is_duplicate=False, got {data['is_duplicate']}"
        
        # Verify variant data
        variant = data["variant"]
        assert variant["name"] == variant_data["name"], "Variant name mismatch"
        assert "id" in variant, "Variant should have an ID"
        
        print(f"✓ New variant created with is_duplicate=False, ID: {variant['id']}")
        
        # Store variant for duplicate test
        return variant
    
    def test_create_duplicate_variant_returns_is_duplicate_true(self, auth_headers, test_article):
        """Test that creating a duplicate variant returns is_duplicate: true with correct message"""
        # First, create a variant with specific properties
        unique_id = str(uuid.uuid4())[:8]
        original_variant_data = {
            "name": f"TEST_OriginalVariant_{unique_id}",
            "sku": f"TEST-OV-{unique_id}",
            "material": "hdpe",
            "material_thickness": 75,
            "material_finish": "matt",
            "width": 150,
            "length": 250,
            "height": 15,
            "print_sides": "two_sided",
            "color_count": "4",
            "print_motif": "full_design",
            "die_cut_type": "standard",
            "adhesive_strip_type": "permanent",
            "bundling_type": "100er",
            "zip_closure_type": "standard",
            "box_type": "standard",
            "box_quantity": 1000,
            "filling_type": "manual",
            "roll_type": "standard",
            "inlay_type": "paper",
            "packaging_type": "carton"
        }
        
        # Create original variant
        response1 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=original_variant_data,
            headers=auth_headers
        )
        assert response1.status_code == 200, f"Failed to create original variant: {response1.text}"
        original_result = response1.json()
        assert original_result["is_duplicate"] == False, "Original variant should not be a duplicate"
        original_variant = original_result["variant"]
        
        print(f"✓ Original variant created: {original_variant['name']}")
        
        # Now try to create a duplicate with same properties but different name
        duplicate_variant_data = {
            "name": f"TEST_DuplicateVariant_{unique_id}",  # Different name
            "sku": f"TEST-DUP-{unique_id}",  # Different SKU
            # Same properties as original
            "material": "hdpe",
            "material_thickness": 75,
            "material_finish": "matt",
            "width": 150,
            "length": 250,
            "height": 15,
            "print_sides": "two_sided",
            "color_count": "4",
            "print_motif": "full_design",
            "die_cut_type": "standard",
            "adhesive_strip_type": "permanent",
            "bundling_type": "100er",
            "zip_closure_type": "standard",
            "box_type": "standard",
            "box_quantity": 1000,
            "filling_type": "manual",
            "roll_type": "standard",
            "inlay_type": "paper",
            "packaging_type": "carton"
        }
        
        # Try to create duplicate
        response2 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=duplicate_variant_data,
            headers=auth_headers
        )
        
        assert response2.status_code == 200, f"Duplicate check failed: {response2.text}"
        duplicate_result = response2.json()
        
        # Verify is_duplicate is true
        assert duplicate_result["is_duplicate"] == True, f"Expected is_duplicate=True, got {duplicate_result['is_duplicate']}"
        
        # Verify message contains expected text
        assert "message" in duplicate_result, "Missing message in duplicate response"
        message = duplicate_result["message"]
        assert "existiert bereits" in message or "already exists" in message.lower(), \
            f"Message should indicate variant exists: {message}"
        
        print(f"✓ Duplicate detected with message: {message}")
        
        # Verify existing variant data is returned
        assert "variant" in duplicate_result, "Missing variant in duplicate response"
        returned_variant = duplicate_result["variant"]
        assert returned_variant["id"] == original_variant["id"], \
            f"Should return original variant ID. Expected {original_variant['id']}, got {returned_variant['id']}"
        assert returned_variant["name"] == original_variant["name"], \
            f"Should return original variant name. Expected {original_variant['name']}, got {returned_variant['name']}"
        
        print(f"✓ Existing variant data returned correctly: {returned_variant['name']}")
    
    def test_duplicate_detection_returns_existing_variant_data(self, auth_headers, test_article):
        """Test that duplicate detection returns complete existing variant data"""
        unique_id = str(uuid.uuid4())[:8]
        
        # Create a variant with all properties
        variant_data = {
            "name": f"TEST_CompleteVariant_{unique_id}",
            "sku": f"TEST-CV-{unique_id}",
            "material": "pp",
            "material_thickness": 100,
            "material_finish": "glossy",
            "width": 200,
            "length": 300,
            "height": 20,
            "print_sides": "one_sided",
            "color_count": "1",
            "print_motif": "text_only",
            "die_cut_type": "custom",
            "adhesive_strip_type": "removable",
            "bundling_type": "50er",
            "zip_closure_type": "premium",
            "box_type": "premium",
            "box_quantity": 500,
            "filling_type": "automatic",
            "roll_type": "premium",
            "inlay_type": "foam",
            "packaging_type": "box",
            "unit_price": 12.50
        }
        
        # Create original
        response1 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=variant_data,
            headers=auth_headers
        )
        assert response1.status_code == 200
        original = response1.json()["variant"]
        
        # Try duplicate
        duplicate_data = variant_data.copy()
        duplicate_data["name"] = f"TEST_DuplicateComplete_{unique_id}"
        duplicate_data["sku"] = f"TEST-DC-{unique_id}"
        
        response2 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=duplicate_data,
            headers=auth_headers
        )
        assert response2.status_code == 200
        result = response2.json()
        
        assert result["is_duplicate"] == True
        returned = result["variant"]
        
        # Verify all key properties are returned
        assert returned["id"] == original["id"]
        assert returned["name"] == original["name"]
        assert returned["sku"] == original["sku"]
        
        print(f"✓ Duplicate detection returns complete existing variant data")
    
    def test_check_variant_duplicate_endpoint(self, auth_headers, test_article):
        """Test the check-variant-duplicate endpoint for preview functionality"""
        unique_id = str(uuid.uuid4())[:8]
        
        # First create a variant
        variant_data = {
            "name": f"TEST_CheckDuplicate_{unique_id}",
            "sku": f"TEST-CD-{unique_id}",
            "material": "pet",
            "material_thickness": 60,
            "width": 120,
            "length": 180
        }
        
        response1 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=variant_data,
            headers=auth_headers
        )
        assert response1.status_code == 200
        
        # Now check for duplicate using the check endpoint
        check_data = {
            "material": "pet",
            "material_thickness": 60,
            "width": 120,
            "length": 180
        }
        
        response2 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/check-variant-duplicate",
            json=check_data,
            headers=auth_headers
        )
        
        assert response2.status_code == 200, f"Check duplicate failed: {response2.text}"
        result = response2.json()
        
        assert result["is_duplicate"] == True, "Should detect duplicate"
        assert "existing_variant" in result, "Should return existing variant"
        assert result["existing_variant"]["name"] == variant_data["name"]
        
        print(f"✓ Check-variant-duplicate endpoint works correctly")
    
    def test_non_duplicate_variant_with_different_properties(self, auth_headers, test_article):
        """Test that variants with different properties are not detected as duplicates"""
        unique_id = str(uuid.uuid4())[:8]
        
        # Create first variant
        variant1_data = {
            "name": f"TEST_Variant1_{unique_id}",
            "sku": f"TEST-V1-{unique_id}",
            "material": "ldpe",
            "material_thickness": 50,
            "width": 100,
            "length": 200
        }
        
        response1 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=variant1_data,
            headers=auth_headers
        )
        assert response1.status_code == 200
        assert response1.json()["is_duplicate"] == False
        
        # Create second variant with different properties
        variant2_data = {
            "name": f"TEST_Variant2_{unique_id}",
            "sku": f"TEST-V2-{unique_id}",
            "material": "hdpe",  # Different material
            "material_thickness": 75,  # Different thickness
            "width": 150,  # Different width
            "length": 250  # Different length
        }
        
        response2 = requests.post(
            f"{BASE_URL}/api/articles/{test_article['id']}/add-variant",
            json=variant2_data,
            headers=auth_headers
        )
        
        assert response2.status_code == 200
        result = response2.json()
        
        assert result["is_duplicate"] == False, \
            f"Variants with different properties should not be duplicates"
        
        print(f"✓ Different properties correctly identified as non-duplicate")


class TestArticleVariantIntegration:
    """Integration tests for article variant functionality"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get headers with auth token"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200
        token = response.json()["access_token"]
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    
    def test_article_variants_persist_after_add(self, auth_headers):
        """Test that variants are persisted correctly after adding"""
        unique_id = str(uuid.uuid4())[:8]
        
        # Create article
        article_data = {
            "name": f"TEST_PersistVariant_{unique_id}",
            "base_sku": f"TEST-PV-{unique_id}",
            "has_material": True
        }
        
        response = requests.post(
            f"{BASE_URL}/api/articles",
            json=article_data,
            headers=auth_headers
        )
        assert response.status_code == 200
        data = response.json()
        # API returns {"article": {...}, "message": "..."}
        article = data.get("article", data)
        article_id = article["id"]
        
        try:
            # Add variant
            variant_data = {
                "name": f"TEST_PersistVariant_V1_{unique_id}",
                "sku": f"TEST-PV-V1-{unique_id}",
                "material": "ldpe",
                "material_thickness": 50
            }
            
            response = requests.post(
                f"{BASE_URL}/api/articles/{article_id}/add-variant",
                json=variant_data,
                headers=auth_headers
            )
            assert response.status_code == 200
            
            # Fetch article and verify variant is there
            response = requests.get(
                f"{BASE_URL}/api/articles/{article_id}",
                headers=auth_headers
            )
            assert response.status_code == 200
            updated_article = response.json()
            
            assert "variants" in updated_article
            assert len(updated_article["variants"]) >= 1
            
            # Find our variant
            found = False
            for v in updated_article["variants"]:
                if v["name"] == variant_data["name"]:
                    found = True
                    break
            
            assert found, "Added variant should be persisted in article"
            print(f"✓ Variant persisted correctly in article")
            
        finally:
            # Cleanup
            requests.delete(f"{BASE_URL}/api/articles/{article_id}", headers=auth_headers)


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
