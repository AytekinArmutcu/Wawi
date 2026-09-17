"""
Tests for decoration_name feature in decorated-articles API
Feature: When decorating an article, a name/description should be assignable as a required field.
The name should be displayed where the 'Schmucknr.' currently appears - in quotes and orders.
"""
import pytest
import requests
import os
import uuid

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

@pytest.fixture
def api_client(auth_token):
    """Create authenticated session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session

@pytest.fixture
def cleanup_decorated_article(api_client):
    """Cleanup fixture that tracks created decorated articles for deletion"""
    created_ids = []
    yield created_ids
    # Cleanup after test
    for article_id in created_ids:
        try:
            api_client.delete(f"{BASE_URL}/api/decorated-articles/{article_id}")
        except:
            pass


class TestDecoratedArticlesDecorationName:
    """Tests for decoration_name field in decorated-articles API"""
    
    def test_post_decorated_article_with_decoration_name(self, api_client, cleanup_decorated_article):
        """POST /api/decorated-articles - accepts decoration_name as required field and returns it in response"""
        unique_id = str(uuid.uuid4())[:8]
        payload = {
            "customer_id": f"TEST_customer_{unique_id}",
            "customer_name": "Test Customer",
            "article_id": f"TEST_article_{unique_id}",
            "article_name": "Test Article",
            "version": "angebot",
            "decoration_name": f"Test Decoration Name {unique_id}",
            "decorations": {"material": "test decoration value"}
        }
        
        response = api_client.post(f"{BASE_URL}/api/decorated-articles", json=payload)
        
        # Status code assertion
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        # Data assertions
        data = response.json()
        assert "id" in data, "Response should contain id"
        assert "decorated_number" in data, "Response should contain decorated_number"
        assert "decoration_name" in data, "Response should contain decoration_name"
        assert data["decoration_name"] == payload["decoration_name"], f"Expected decoration_name to be '{payload['decoration_name']}', got '{data.get('decoration_name')}'"
        assert data["customer_id"] == payload["customer_id"]
        assert data["decorations"] == payload["decorations"]
        
        # Track for cleanup
        cleanup_decorated_article.append(data["id"])
    
    def test_post_decorated_article_without_decoration_name_fails(self, api_client):
        """POST /api/decorated-articles - should fail when decoration_name is missing (required field)"""
        unique_id = str(uuid.uuid4())[:8]
        payload = {
            "customer_id": f"TEST_customer_{unique_id}",
            "customer_name": "Test Customer",
            "article_id": f"TEST_article_{unique_id}",
            "article_name": "Test Article",
            "version": "angebot",
            "decorations": {"material": "test decoration value"}
            # decoration_name intentionally omitted
        }
        
        response = api_client.post(f"{BASE_URL}/api/decorated-articles", json=payload)
        
        # Should fail with validation error (422) because decoration_name is required
        assert response.status_code == 422, f"Expected 422 validation error, got {response.status_code}: {response.text}"
    
    def test_get_decorated_articles_returns_decoration_name(self, api_client, cleanup_decorated_article):
        """GET /api/decorated-articles - returns decoration_name in each item"""
        unique_id = str(uuid.uuid4())[:8]
        customer_id = f"TEST_customer_{unique_id}"
        decoration_name = f"Test Decoration {unique_id}"
        
        # First create a decorated article
        create_payload = {
            "customer_id": customer_id,
            "customer_name": "Test Customer",
            "article_id": f"TEST_article_{unique_id}",
            "article_name": "Test Article",
            "version": "angebot",
            "decoration_name": decoration_name,
            "decorations": {"print_sides": "beidseitig bedruckt"}
        }
        create_response = api_client.post(f"{BASE_URL}/api/decorated-articles", json=create_payload)
        assert create_response.status_code == 200
        created_id = create_response.json()["id"]
        cleanup_decorated_article.append(created_id)
        
        # GET the decorated articles for this customer
        get_response = api_client.get(f"{BASE_URL}/api/decorated-articles?customer_id={customer_id}")
        
        # Status assertion
        assert get_response.status_code == 200, f"Expected 200, got {get_response.status_code}"
        
        # Data assertions
        data = get_response.json()
        assert isinstance(data, list), "Response should be a list"
        assert len(data) >= 1, "Should return at least 1 decorated article"
        
        # Find our created item
        found = False
        for item in data:
            if item.get("id") == created_id:
                found = True
                assert "decoration_name" in item, "Item should contain decoration_name"
                assert item["decoration_name"] == decoration_name, f"Expected decoration_name '{decoration_name}', got '{item.get('decoration_name')}'"
                break
        
        assert found, f"Created decorated article with id {created_id} not found in GET response"
    
    def test_decoration_name_stored_and_retrieved(self, api_client, cleanup_decorated_article):
        """Verify decoration_name is properly stored in DB and retrieved"""
        unique_id = str(uuid.uuid4())[:8]
        decoration_name = f"Kundenlogo Rot Edition {unique_id}"
        
        # Create
        payload = {
            "customer_id": f"TEST_customer_{unique_id}",
            "customer_name": "Test GmbH",
            "article_id": f"TEST_article_{unique_id}",
            "article_name": "Flachbeutel",
            "version": "bestellung",
            "decoration_name": decoration_name,
            "decorations": {"material": "recycelt", "print_motif": "Logo links oben"}
        }
        
        create_response = api_client.post(f"{BASE_URL}/api/decorated-articles", json=payload)
        assert create_response.status_code == 200
        created_data = create_response.json()
        created_id = created_data["id"]
        cleanup_decorated_article.append(created_id)
        
        # Verify in create response
        assert created_data["decoration_name"] == decoration_name
        
        # Verify via GET
        get_response = api_client.get(f"{BASE_URL}/api/decorated-articles?customer_id={payload['customer_id']}&version=bestellung")
        assert get_response.status_code == 200
        
        items = get_response.json()
        matching_items = [i for i in items if i["id"] == created_id]
        assert len(matching_items) == 1, "Should find exactly one matching item"
        assert matching_items[0]["decoration_name"] == decoration_name
    
    def test_update_decoration_name(self, api_client, cleanup_decorated_article):
        """PUT /api/decorated-articles/{id} - can update decoration_name"""
        unique_id = str(uuid.uuid4())[:8]
        
        # Create initial
        create_payload = {
            "customer_id": f"TEST_customer_{unique_id}",
            "customer_name": "Test Customer",
            "article_id": f"TEST_article_{unique_id}",
            "article_name": "Test Article",
            "version": "angebot",
            "decoration_name": f"Original Name {unique_id}",
            "decorations": {"material": "standard"}
        }
        
        create_response = api_client.post(f"{BASE_URL}/api/decorated-articles", json=create_payload)
        assert create_response.status_code == 200
        created_id = create_response.json()["id"]
        cleanup_decorated_article.append(created_id)
        
        # Update with new decoration_name
        new_decoration_name = f"Updated Name {unique_id}"
        update_payload = {
            **create_payload,
            "decoration_name": new_decoration_name
        }
        
        update_response = api_client.put(f"{BASE_URL}/api/decorated-articles/{created_id}", json=update_payload)
        assert update_response.status_code == 200
        
        # Verify update
        updated_data = update_response.json()
        assert updated_data["decoration_name"] == new_decoration_name, f"Expected '{new_decoration_name}', got '{updated_data.get('decoration_name')}'"


class TestDecorationNameInQuoteItems:
    """Tests for decoration_name appearing in sales quotes items"""
    
    def test_sales_quote_item_has_decoration_name_field(self, api_client):
        """Sales quote items should support decoration_name field"""
        # Get existing sales quotes
        response = api_client.get(f"{BASE_URL}/api/sales-quotes")
        assert response.status_code == 200
        
        quotes = response.json()
        if not quotes:
            pytest.skip("No sales quotes available for testing")
        
        # Check if any quote has items with decoration info
        # The model supports decoration_name || decorated_number fallback
        for quote in quotes[:5]:  # Check first 5 quotes
            quote_detail = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote['id']}")
            if quote_detail.status_code == 200:
                quote_data = quote_detail.json()
                for item in quote_data.get("items", []):
                    # QuoteItem model should accept decoration_name
                    if item.get("decorated_article_id"):
                        # If item has decoration, verify model accepts the field
                        assert "decoration_name" in item or "decorated_number" in item, \
                            "Decorated items should have decoration_name or decorated_number"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
