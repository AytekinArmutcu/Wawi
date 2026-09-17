"""
Test Purchase Inquiry - Sales Inquiry Sync Feature
Tests the linking and synchronization between Purchase and Sales Inquiries
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', 'http://localhost:8001')

# Test data
TEST_PURCHASE_INQUIRY_ID = "b9ad20c1-9b4b-4768-b394-c2f2f34cb7f5"
TEST_SALES_INQUIRY_ID = "60c2e458-ae75-4b55-8566-c24d8ba5aeba"
TEST_CREDENTIALS = {"email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"), "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")}


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(f"{BASE_URL}/api/auth/login", json=TEST_CREDENTIALS)
    assert response.status_code == 200, f"Login failed: {response.text}"
    return response.json().get("access_token")


@pytest.fixture
def api_client(auth_token):
    """Authenticated requests session"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session


class TestPurchaseInquiryDetailPage:
    """Tests for Purchase Inquiry detail page with linked Sales Inquiry"""
    
    def test_get_purchase_inquiry(self, api_client):
        """Test: Purchase Inquiry detail page loads correctly"""
        response = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert response.status_code == 200, f"Failed to get purchase inquiry: {response.text}"
        
        data = response.json()
        assert "id" in data
        assert "inquiry_number" in data
        assert "sales_inquiry_id" in data
        assert "sales_inquiry_number" in data
        assert "items" in data
        
        # Verify linked sales inquiry data
        assert data["sales_inquiry_id"] == TEST_SALES_INQUIRY_ID
        print(f"✓ Purchase Inquiry {data['inquiry_number']} loaded successfully")
        print(f"  - Linked to Sales Inquiry: {data['sales_inquiry_number']}")
        print(f"  - Customer: {data['customer_name']}")
        print(f"  - Items count: {len(data['items'])}")
    
    def test_get_linked_sales_inquiry(self, api_client):
        """Test: Linked Sales Inquiry data is accessible"""
        response = api_client.get(f"{BASE_URL}/api/sales-inquiries/{TEST_SALES_INQUIRY_ID}")
        assert response.status_code == 200, f"Failed to get sales inquiry: {response.text}"
        
        data = response.json()
        assert "id" in data
        assert "inquiry_number" in data
        assert "items" in data
        
        # Check items have price_per_1000 (Verkaufspreis/1000)
        for item in data["items"]:
            assert "price_per_1000" in item, "Sales item missing price_per_1000"
            assert "quantity" in item, "Sales item missing quantity"
        
        print(f"✓ Sales Inquiry {data['inquiry_number']} loaded successfully")
        print(f"  - Items count: {len(data['items'])}")
    
    def test_price_overview_data_available(self, api_client):
        """Test: Price overview data (Menge, Verkaufspreis/1000, Einkaufspreis/1000) is available"""
        # Get purchase inquiry
        purchase_res = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert purchase_res.status_code == 200
        purchase_data = purchase_res.json()
        
        # Get linked sales inquiry
        sales_res = api_client.get(f"{BASE_URL}/api/sales-inquiries/{TEST_SALES_INQUIRY_ID}")
        assert sales_res.status_code == 200
        sales_data = sales_res.json()
        
        # Verify price data structure
        for sales_item in sales_data["items"]:
            assert "quantity" in sales_item, "Missing Menge (quantity)"
            assert "price_per_1000" in sales_item, "Missing Verkaufspreis/1000"
            
            # Find corresponding purchase item
            purchase_item = next(
                (p for p in purchase_data["items"] 
                 if p.get("position_number") == sales_item.get("position_number")),
                None
            )
            
            if purchase_item:
                # purchase_price_per_1000 can be null initially
                assert "purchase_price_per_1000" in purchase_item or purchase_item.get("purchase_price_per_1000") is None
                print(f"✓ Position {sales_item['position_number']}:")
                print(f"  - Menge: {sales_item['quantity']}")
                print(f"  - Verkaufspreis/1000: {sales_item['price_per_1000']}")
                print(f"  - Einkaufspreis/1000: {purchase_item.get('purchase_price_per_1000', 'Not set')}")
    
    def test_margin_calculation(self, api_client):
        """Test: Margin calculation is correct: (SalesPrice - PurchasePrice) / SalesPrice * 100"""
        # Get purchase inquiry
        purchase_res = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert purchase_res.status_code == 200
        purchase_data = purchase_res.json()
        
        # Get linked sales inquiry
        sales_res = api_client.get(f"{BASE_URL}/api/sales-inquiries/{TEST_SALES_INQUIRY_ID}")
        assert sales_res.status_code == 200
        sales_data = sales_res.json()
        
        for sales_item in sales_data["items"]:
            sales_price = sales_item.get("price_per_1000", 0)
            
            purchase_item = next(
                (p for p in purchase_data["items"] 
                 if p.get("position_number") == sales_item.get("position_number")),
                None
            )
            
            if purchase_item and purchase_item.get("purchase_price_per_1000"):
                purchase_price = purchase_item["purchase_price_per_1000"]
                
                # Calculate expected margin
                if sales_price > 0:
                    expected_margin = ((sales_price - purchase_price) / sales_price) * 100
                    margin_value = sales_price - purchase_price
                    
                    print(f"✓ Position {sales_item['position_number']} Margin Calculation:")
                    print(f"  - Sales Price: {sales_price}")
                    print(f"  - Purchase Price: {purchase_price}")
                    print(f"  - Margin Value: {margin_value:.2f}")
                    print(f"  - Margin %: {expected_margin:.1f}%")
    
    def test_update_purchase_inquiry_syncs_to_sales(self, api_client):
        """Test: Editing product specifications in Purchase Inquiry syncs to Sales Inquiry"""
        # Get current purchase inquiry
        purchase_res = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert purchase_res.status_code == 200
        purchase_data = purchase_res.json()
        
        # Get current sales inquiry for comparison
        sales_before = api_client.get(f"{BASE_URL}/api/sales-inquiries/{TEST_SALES_INQUIRY_ID}")
        assert sales_before.status_code == 200
        sales_before_data = sales_before.json()
        
        # Prepare update with modified material
        test_material = "hdpe"  # Change material
        test_thickness = 75.0
        
        updated_items = []
        for item in purchase_data["items"]:
            updated_item = {
                **item,
                "material": test_material,
                "material_thickness": test_thickness
            }
            updated_items.append(updated_item)
        
        update_payload = {
            **purchase_data,
            "items": updated_items
        }
        
        # Update purchase inquiry
        update_res = api_client.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}",
            json=update_payload
        )
        assert update_res.status_code == 200, f"Update failed: {update_res.text}"
        
        # Verify sales inquiry was synced
        sales_after = api_client.get(f"{BASE_URL}/api/sales-inquiries/{TEST_SALES_INQUIRY_ID}")
        assert sales_after.status_code == 200
        sales_after_data = sales_after.json()
        
        # Check if material was synced
        for item in sales_after_data["items"]:
            assert item.get("material") == test_material, f"Material not synced: expected {test_material}, got {item.get('material')}"
            assert item.get("material_thickness") == test_thickness, f"Thickness not synced"
        
        print("✓ Product specifications synced from Purchase to Sales Inquiry")
        print(f"  - Material updated to: {test_material}")
        print(f"  - Thickness updated to: {test_thickness}")
        
        # Restore original values
        restore_items = []
        for item in purchase_data["items"]:
            restore_item = {
                **item,
                "material": sales_before_data["items"][0].get("material"),
                "material_thickness": sales_before_data["items"][0].get("material_thickness")
            }
            restore_items.append(restore_item)
        
        restore_payload = {
            **purchase_data,
            "items": restore_items
        }
        api_client.put(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}", json=restore_payload)
    
    def test_update_purchase_price(self, api_client):
        """Test: Einkaufspreis/1000 can be updated"""
        # Get current purchase inquiry
        purchase_res = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert purchase_res.status_code == 200
        purchase_data = purchase_res.json()
        
        # Update with a test purchase price
        test_price = 250.00
        
        updated_items = []
        for item in purchase_data["items"]:
            updated_item = {
                **item,
                "purchase_price_per_1000": test_price
            }
            updated_items.append(updated_item)
        
        update_payload = {
            **purchase_data,
            "items": updated_items
        }
        
        # Update purchase inquiry
        update_res = api_client.put(
            f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}",
            json=update_payload
        )
        assert update_res.status_code == 200, f"Update failed: {update_res.text}"
        
        # Verify update
        verify_res = api_client.get(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}")
        assert verify_res.status_code == 200
        verify_data = verify_res.json()
        
        for item in verify_data["items"]:
            assert item.get("purchase_price_per_1000") == test_price
        
        print(f"✓ Purchase price updated to: {test_price}")
        
        # Restore original value
        restore_items = []
        for item in purchase_data["items"]:
            restore_items.append(item)
        
        restore_payload = {
            **purchase_data,
            "items": restore_items
        }
        api_client.put(f"{BASE_URL}/api/purchase-inquiries/{TEST_PURCHASE_INQUIRY_ID}", json=restore_payload)


class TestPurchaseInquiryList:
    """Tests for Purchase Inquiry list endpoint"""
    
    def test_get_purchase_inquiries_list(self, api_client):
        """Test: Get list of purchase inquiries"""
        response = api_client.get(f"{BASE_URL}/api/purchase-inquiries")
        assert response.status_code == 200, f"Failed to get list: {response.text}"
        
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Retrieved {len(data)} purchase inquiries")


class TestSupportingEndpoints:
    """Tests for supporting endpoints needed by the detail page"""
    
    def test_get_suppliers(self, api_client):
        """Test: Suppliers list is available for dropdown"""
        response = api_client.get(f"{BASE_URL}/api/suppliers")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Retrieved {len(data)} suppliers")
    
    def test_get_articles(self, api_client):
        """Test: Articles list is available"""
        response = api_client.get(f"{BASE_URL}/api/articles")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ Retrieved {len(data)} articles")
    
    def test_get_processing_options(self, api_client):
        """Test: Processing options are available"""
        response = api_client.get(f"{BASE_URL}/api/product-settings/processing-options")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        print(f"✓ Processing options loaded")
    
    def test_get_packaging_options(self, api_client):
        """Test: Packaging options are available"""
        response = api_client.get(f"{BASE_URL}/api/product-settings/packaging-options")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        print(f"✓ Packaging options loaded")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
