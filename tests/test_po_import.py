"""
Test Purchase Order Import Feature for Sales Inquiries
Tests the new endpoint: GET /purchase-orders/search/by-number?q=SEARCHTERM
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001')

class TestPurchaseOrderSearch:
    """Test Purchase Order Search API for RPT-Info Import"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        
        if login_response.status_code == 200:
            token = login_response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
            self.token = token
        else:
            pytest.skip(f"Login failed: {login_response.status_code}")
    
    def test_search_purchase_orders_with_valid_query(self):
        """Test searching purchase orders with 'BEST' query"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders/search/by-number?q=BEST")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        
        # If there are results, verify structure
        if len(data) > 0:
            first_result = data[0]
            assert "id" in first_result, "Result should have 'id'"
            assert "order_number" in first_result, "Result should have 'order_number'"
            assert "customer_name" in first_result, "Result should have 'customer_name'"
            assert "items_count" in first_result, "Result should have 'items_count'"
            
            # Verify order_number contains search term
            assert "BEST" in first_result["order_number"].upper(), "Order number should contain search term"
            
            print(f"Found {len(data)} purchase orders matching 'BEST'")
            for po in data[:3]:
                print(f"  - {po['order_number']}: {po['customer_name']} ({po['items_count']} items)")
        else:
            print("No purchase orders found matching 'BEST'")
    
    def test_search_purchase_orders_short_query(self):
        """Test that short queries (< 2 chars) return empty list"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders/search/by-number?q=B")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        assert len(data) == 0, "Short query should return empty list"
        print("Short query correctly returns empty list")
    
    def test_search_purchase_orders_empty_query(self):
        """Test that empty query returns empty list"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders/search/by-number?q=")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        assert len(data) == 0, "Empty query should return empty list"
        print("Empty query correctly returns empty list")
    
    def test_search_purchase_orders_no_match(self):
        """Test search with non-matching query"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders/search/by-number?q=ZZZZNONEXISTENT")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        assert len(data) == 0, "Non-matching query should return empty list"
        print("Non-matching query correctly returns empty list")
    
    def test_get_purchase_order_details(self):
        """Test getting full purchase order details for import"""
        # First search for a purchase order
        search_response = self.session.get(f"{BASE_URL}/api/purchase-orders/search/by-number?q=BEST")
        
        if search_response.status_code != 200:
            pytest.skip("Search endpoint not working")
        
        search_results = search_response.json()
        
        if len(search_results) == 0:
            pytest.skip("No purchase orders found to test details")
        
        # Get the first result's ID
        po_id = search_results[0]["id"]
        
        # Get full details
        detail_response = self.session.get(f"{BASE_URL}/api/purchase-orders/{po_id}")
        
        assert detail_response.status_code == 200, f"Expected 200, got {detail_response.status_code}"
        
        po_data = detail_response.json()
        
        # Verify structure
        assert "id" in po_data, "Should have 'id'"
        assert "order_number" in po_data, "Should have 'order_number'"
        assert "items" in po_data, "Should have 'items'"
        
        # Verify items have required fields for import
        if len(po_data.get("items", [])) > 0:
            first_item = po_data["items"][0]
            print(f"Purchase Order {po_data['order_number']} has {len(po_data['items'])} items")
            print(f"First item fields: {list(first_item.keys())}")
            
            # Check for product specification fields
            expected_fields = ["article_name", "material", "width", "length"]
            for field in expected_fields:
                if field in first_item:
                    print(f"  - {field}: {first_item.get(field)}")
        else:
            print(f"Purchase Order {po_data['order_number']} has no items")


class TestSalesInquiryAPI:
    """Test Sales Inquiry API for import functionality"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        
        if login_response.status_code == 200:
            token = login_response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
        else:
            pytest.skip(f"Login failed: {login_response.status_code}")
    
    def test_get_sales_inquiries(self):
        """Test getting sales inquiries list"""
        response = self.session.get(f"{BASE_URL}/api/sales-inquiries")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"Found {len(data)} sales inquiries")
    
    def test_get_customers(self):
        """Test getting customers for sales inquiry form"""
        response = self.session.get(f"{BASE_URL}/api/customers")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"Found {len(data)} customers")
        
        if len(data) > 0:
            print(f"First customer: {data[0].get('company') or data[0].get('first_name')}")
    
    def test_get_articles(self):
        """Test getting articles for sales inquiry form"""
        response = self.session.get(f"{BASE_URL}/api/articles")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        assert isinstance(data, list), "Response should be a list"
        print(f"Found {len(data)} articles")


class TestListPurchaseOrders:
    """List existing purchase orders for testing"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        login_response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        
        if login_response.status_code == 200:
            token = login_response.json().get("access_token")
            self.session.headers.update({"Authorization": f"Bearer {token}"})
        else:
            pytest.skip(f"Login failed: {login_response.status_code}")
    
    def test_list_all_purchase_orders(self):
        """List all purchase orders to see what's available"""
        response = self.session.get(f"{BASE_URL}/api/purchase-orders")
        
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        
        data = response.json()
        print(f"\n=== Found {len(data)} Purchase Orders ===")
        
        for po in data[:10]:  # Show first 10
            print(f"  - {po.get('order_number')}: {po.get('customer_name', 'N/A')} ({len(po.get('items', []))} items)")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
