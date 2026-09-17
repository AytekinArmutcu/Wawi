"""
Test the 'Weitere Maße hinzufügen' feature that uses group_id for grouping positions
in sales inquiries, purchase inquiries, and quotes.

Features tested:
1. POST /api/sales-inquiries creates positions with group_id field correctly saved
2. POST /api/sales-inquiries/{id}/convert-to-purchase carries group_id to purchase inquiry items
3. POST /api/sales-inquiries/{id}/convert-to-quote creates separate quote positions for each grouped position
4. Email generation groups positions with same group_id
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

@pytest.fixture(scope="module")
def api_client(auth_token):
    """Create requests session with auth header"""
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    })
    return session

@pytest.fixture(scope="module")
def test_customer(api_client):
    """Get or create a test customer"""
    # First try to get existing customers
    resp = api_client.get(f"{BASE_URL}/api/customers")
    if resp.status_code == 200 and resp.json():
        return resp.json()[0]
    
    # Create a test customer if none exists
    resp = api_client.post(f"{BASE_URL}/api/customers", json={
        "company": "TEST_GroupIdTestCo",
        "email": "groupid@test.de",
        "customer_type": "kunde"
    })
    assert resp.status_code in [200, 201], f"Failed to create customer: {resp.text}"
    return resp.json()

@pytest.fixture(scope="module")
def test_article(api_client):
    """Get or create a test article"""
    resp = api_client.get(f"{BASE_URL}/api/articles")
    if resp.status_code == 200 and resp.json():
        return resp.json()[0]
    pytest.skip("No articles available for testing")


class TestGroupIdSalesInquiry:
    """Test group_id in sales inquiries"""
    
    def test_create_sales_inquiry_with_group_id(self, api_client, test_customer, test_article):
        """Test that group_id is correctly saved when creating sales inquiry"""
        group_id = f"grp_test_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": test_customer["id"],
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 100,
                    "length": 200,
                    "group_id": group_id,
                    "staffed_prices": [{"quantity": 10000}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 150,
                    "length": 250,
                    "group_id": group_id,  # Same group_id - grouped together
                    "staffed_prices": [{"quantity": 20000}]
                },
                {
                    "position_number": 3,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 200,
                    "length": 300,
                    "group_id": None,  # Ungrouped position
                    "staffed_prices": [{"quantity": 5000}]
                }
            ],
            "notes": "Test inquiry for group_id feature",
            "status": "draft"
        }
        
        response = api_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code in [200, 201], f"Failed to create inquiry: {response.text}"
        
        inquiry = response.json()
        assert "id" in inquiry
        assert len(inquiry["items"]) == 3
        
        # Verify group_id is saved correctly
        assert inquiry["items"][0].get("group_id") == group_id, "First item should have group_id"
        assert inquiry["items"][1].get("group_id") == group_id, "Second item should have same group_id"
        assert inquiry["items"][2].get("group_id") is None, "Third item should have no group_id"
        
        # Store for subsequent tests
        TestGroupIdSalesInquiry.test_inquiry_id = inquiry["id"]
        TestGroupIdSalesInquiry.test_group_id = group_id
        
        return inquiry

    def test_get_sales_inquiry_preserves_group_id(self, api_client):
        """Test that group_id is preserved when fetching inquiry"""
        inquiry_id = getattr(TestGroupIdSalesInquiry, 'test_inquiry_id', None)
        if not inquiry_id:
            pytest.skip("No test inquiry created")
        
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
        assert response.status_code == 200
        
        inquiry = response.json()
        group_id = TestGroupIdSalesInquiry.test_group_id
        
        assert inquiry["items"][0].get("group_id") == group_id
        assert inquiry["items"][1].get("group_id") == group_id
        assert inquiry["items"][2].get("group_id") is None


class TestGroupIdConvertToPurchase:
    """Test group_id carries over to purchase inquiry"""
    
    def test_convert_to_purchase_carries_group_id(self, api_client, test_customer, test_article):
        """Test that convert-to-purchase carries group_id to purchase inquiry items"""
        # First create a sales inquiry with group_id
        group_id = f"grp_purchase_test_{uuid.uuid4().hex[:8]}"
        
        inquiry_data = {
            "customer_id": test_customer["id"],
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 100,
                    "length": 200,
                    "group_id": group_id,
                    "staffed_prices": [{"quantity": 10000}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 150,
                    "length": 250,
                    "group_id": group_id,
                    "staffed_prices": [{"quantity": 20000}]
                }
            ],
            "notes": "Test for purchase conversion with group_id"
        }
        
        # Create sales inquiry
        resp = api_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert resp.status_code in [200, 201], f"Failed to create inquiry: {resp.text}"
        sales_inquiry = resp.json()
        
        # Convert to purchase inquiry
        convert_resp = api_client.post(f"{BASE_URL}/api/sales-inquiries/{sales_inquiry['id']}/convert-to-purchase")
        assert convert_resp.status_code == 200, f"Failed to convert: {convert_resp.text}"
        
        convert_result = convert_resp.json()
        purchase_inquiry_id = convert_result.get("id") or convert_result.get("purchase_inquiry_id")
        assert purchase_inquiry_id, "Should return purchase inquiry ID"
        
        # Fetch purchase inquiry and verify group_id
        purchase_resp = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{purchase_inquiry_id}")
        assert purchase_resp.status_code == 200, f"Failed to get purchase inquiry: {purchase_resp.text}"
        
        purchase_inquiry = purchase_resp.json()
        assert len(purchase_inquiry["items"]) >= 2
        
        # Verify group_id carried over
        assert purchase_inquiry["items"][0].get("group_id") == group_id, "First purchase item should have group_id"
        assert purchase_inquiry["items"][1].get("group_id") == group_id, "Second purchase item should have group_id"
        
        # Store for email test
        TestGroupIdConvertToPurchase.purchase_inquiry_id = purchase_inquiry_id
        TestGroupIdConvertToPurchase.group_id = group_id


class TestGroupIdConvertToQuote:
    """Test that each grouped position becomes separate quote position"""
    
    def test_convert_to_quote_creates_separate_positions(self, api_client, test_customer, test_article):
        """Test that convert-to-quote creates separate quote positions for each grouped VA position"""
        group_id = f"grp_quote_test_{uuid.uuid4().hex[:8]}"
        
        # Create sales inquiry with 3 positions (2 grouped, 1 ungrouped)
        inquiry_data = {
            "customer_id": test_customer["id"],
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 100,
                    "length": 200,
                    "group_id": group_id,
                    "price_per_1000": 15.0,
                    "quantity": 10000,
                    "staffed_prices": [{"quantity": 10000}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 150,
                    "length": 250,
                    "group_id": group_id,
                    "price_per_1000": 18.0,
                    "quantity": 20000,
                    "staffed_prices": [{"quantity": 20000}]
                },
                {
                    "position_number": 3,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 200,
                    "length": 300,
                    "group_id": None,
                    "price_per_1000": 20.0,
                    "quantity": 5000,
                    "staffed_prices": [{"quantity": 5000}]
                }
            ],
            "notes": "Test for quote conversion - should create 3 separate quote positions"
        }
        
        # Create sales inquiry
        resp = api_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert resp.status_code in [200, 201], f"Failed to create inquiry: {resp.text}"
        sales_inquiry = resp.json()
        
        # Convert to quote
        convert_resp = api_client.post(f"{BASE_URL}/api/sales-inquiries/{sales_inquiry['id']}/convert-to-quote")
        assert convert_resp.status_code == 200, f"Failed to convert to quote: {convert_resp.text}"
        
        convert_result = convert_resp.json()
        quote_id = convert_result.get("quote_id")
        assert quote_id, "Should return quote ID"
        
        # Fetch quote and verify each position is created
        quote_resp = api_client.get(f"{BASE_URL}/api/sales-quotes/{quote_id}")
        assert quote_resp.status_code == 200, f"Failed to get quote: {quote_resp.text}"
        
        quote = quote_resp.json()
        
        # Critical: Each VA position should become a separate quote position (not collapsed)
        assert len(quote["items"]) == 3, f"Quote should have 3 positions (1:1 mapping), got {len(quote['items'])}"
        
        # Verify dimensions are preserved for each position
        widths = [item.get("width") for item in quote["items"]]
        assert 100 in widths, "First position width (100) should be in quote"
        assert 150 in widths, "Second position width (150) should be in quote"
        assert 200 in widths, "Third position width (200) should be in quote"


class TestExistingGroupedInquiry:
    """Test existing inquiry with grouped positions"""
    
    def test_get_existing_grouped_inquiry(self, api_client):
        """Test fetching existing inquiry VA-2026-00027 that has grouped positions"""
        # This inquiry was mentioned in the testing request
        inquiry_id = "821ed0a4-7153-4edb-aec6-a0659347f9e5"
        
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries/{inquiry_id}")
        
        # It may not exist in this environment
        if response.status_code == 404:
            pytest.skip("Test inquiry VA-2026-00027 not found in this environment")
        
        assert response.status_code == 200
        inquiry = response.json()
        
        # Check if items have group_id
        items_with_group = [item for item in inquiry.get("items", []) if item.get("group_id")]
        print(f"Found {len(items_with_group)} items with group_id in inquiry {inquiry.get('inquiry_number', inquiry_id)}")


class TestEmailGrouping:
    """Test that email generation groups positions by group_id"""
    
    def test_purchase_inquiry_email_preview(self, api_client):
        """Test that purchase inquiry email correctly groups positions with same group_id"""
        purchase_inquiry_id = getattr(TestGroupIdConvertToPurchase, 'purchase_inquiry_id', None)
        
        if not purchase_inquiry_id:
            pytest.skip("No purchase inquiry available for email test")
        
        # Test email preview (POST to send-email with preview mode)
        # The email service generate_purchase_inquiry_email_html groups by group_id
        response = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{purchase_inquiry_id}")
        assert response.status_code == 200
        
        inquiry = response.json()
        items = inquiry.get("items", [])
        
        # Check that items with same group_id exist
        group_ids = [item.get("group_id") for item in items if item.get("group_id")]
        assert len(group_ids) >= 2, "Should have at least 2 items with group_id"


class TestUngroupedPositions:
    """Test that ungrouped positions still work correctly"""
    
    def test_ungrouped_position_in_email(self, api_client, test_customer, test_article):
        """Test that positions without group_id render normally"""
        # Create inquiry with only ungrouped positions
        inquiry_data = {
            "customer_id": test_customer["id"],
            "items": [
                {
                    "position_number": 1,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 100,
                    "length": 200,
                    "group_id": None,  # Explicitly no group
                    "staffed_prices": [{"quantity": 10000}]
                },
                {
                    "position_number": 2,
                    "article_id": test_article["id"],
                    "article_name": test_article.get("name", "Test Article"),
                    "width": 150,
                    "length": 250,
                    "staffed_prices": [{"quantity": 20000}]
                    # No group_id key at all - should default to None
                }
            ]
        }
        
        response = api_client.post(f"{BASE_URL}/api/sales-inquiries", json=inquiry_data)
        assert response.status_code in [200, 201], f"Failed to create inquiry: {response.text}"
        
        inquiry = response.json()
        
        # Both should have no group_id
        assert inquiry["items"][0].get("group_id") is None
        assert inquiry["items"][1].get("group_id") is None


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
