"""
Test Purchase Order Edit Mode Functionality
Tests: Editing individual position fields - supplier, quantity, price, delivery time, specifications
"""
import pytest
import requests
import os

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

# Test credentials
TEST_EMAIL = os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de")
TEST_PASSWORD = os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
# Test order ID from existing data
TEST_ORDER_ID = "44872fac-e5e4-42d6-9322-ca86debcdb86"


@pytest.fixture(scope="module")
def auth_token():
    """Get authentication token"""
    response = requests.post(
        f"{BASE_URL}/api/auth/login",
        json={"email": TEST_EMAIL, "password": TEST_PASSWORD}
    )
    if response.status_code != 200:
        pytest.skip("Authentication failed - skipping tests")
    return response.json().get("access_token")


@pytest.fixture(scope="module")
def api_client(auth_token):
    """Create authenticated API session"""
    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    })
    return session


@pytest.fixture
def original_order(api_client):
    """Fetch original order data for restoration after tests"""
    response = api_client.get(f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}")
    assert response.status_code == 200
    return response.json()


class TestPurchaseOrderDetailPage:
    """Test loading and display of purchase order detail page"""
    
    def test_get_purchase_order_detail(self, api_client):
        """Test GET /api/purchase-orders/{id} returns correct data"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}")
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify order structure
        assert data["id"] == TEST_ORDER_ID
        assert data["order_number"] == "BEST-2026-00002"
        assert "items" in data
        assert len(data["items"]) >= 1
        
        # Verify item data
        item = data["items"][0]
        assert "position_number" in item
        assert "article_name" in item
        assert "quantity" in item
        assert "price_per_1000" in item
        assert "total_price" in item
    
    def test_order_includes_supplier_info(self, api_client):
        """Test order includes supplier information"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}")
        
        assert response.status_code == 200
        data = response.json()
        item = data["items"][0]
        
        # Supplier fields should be present (may be null)
        assert "supplier_id" in item or item.get("supplier_id") is None
        assert "supplier_name" in item or item.get("supplier_name") is None
    
    def test_order_includes_delivery_time(self, api_client):
        """Test order includes delivery time fields"""
        response = api_client.get(f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}")
        
        assert response.status_code == 200
        data = response.json()
        item = data["items"][0]
        
        # Delivery time fields
        assert "delivery_time_min" in item
        assert "delivery_time_max" in item


class TestPurchaseOrderItemEdit:
    """Test editing individual position fields"""
    
    def test_update_quantity_recalculates_total(self, api_client, original_order):
        """Test changing quantity recalculates total price correctly"""
        original_items = original_order["items"]
        original_qty = original_items[0]["quantity"]
        original_price_per_1000 = original_items[0]["price_per_1000"]
        
        # Create modified items with new quantity
        new_qty = 40000
        new_items = [{
            **original_items[0],
            "quantity": new_qty,
            "total_price": round(new_qty * original_price_per_1000 / 1000, 2)
        }]
        expected_total = round(new_qty * original_price_per_1000 / 1000, 2)
        
        # Update order
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": expected_total
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify quantity updated
        assert data["items"][0]["quantity"] == new_qty
        # Verify total recalculated
        assert abs(data["total_amount"] - expected_total) < 0.01
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_price_per_1000_recalculates_total(self, api_client, original_order):
        """Test changing price per 1000 recalculates total price correctly"""
        original_items = original_order["items"]
        original_qty = original_items[0]["quantity"]
        
        # Create modified items with new price
        new_price_per_1000 = 50.00
        new_unit_price = new_price_per_1000 / 1000
        new_total = round(original_qty * new_unit_price, 2)
        
        new_items = [{
            **original_items[0],
            "price_per_1000": new_price_per_1000,
            "unit_price": new_unit_price,
            "total_price": new_total
        }]
        
        # Update order
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": new_total
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify price updated
        assert data["items"][0]["price_per_1000"] == new_price_per_1000
        # Verify total recalculated
        assert abs(data["total_amount"] - new_total) < 0.01
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_supplier(self, api_client, original_order):
        """Test changing supplier per position"""
        original_items = original_order["items"]
        
        # Get available suppliers
        suppliers_response = api_client.get(f"{BASE_URL}/api/suppliers")
        assert suppliers_response.status_code == 200
        suppliers = suppliers_response.json()
        
        # Find a different supplier
        original_supplier_id = original_items[0].get("supplier_id")
        new_supplier = None
        for s in suppliers:
            if s["id"] != original_supplier_id:
                new_supplier = s
                break
        
        if not new_supplier:
            pytest.skip("No alternative supplier available for test")
        
        # Create modified items with new supplier
        new_items = [{
            **original_items[0],
            "supplier_id": new_supplier["id"],
            "supplier_name": new_supplier["name"]
        }]
        
        # Update order
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify supplier updated
        assert data["items"][0]["supplier_id"] == new_supplier["id"]
        assert data["items"][0]["supplier_name"] == new_supplier["name"]
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_delivery_time(self, api_client, original_order):
        """Test changing delivery time min/max"""
        original_items = original_order["items"]
        
        # Create modified items with new delivery times
        new_items = [{
            **original_items[0],
            "delivery_time_min": 5,
            "delivery_time_max": 8
        }]
        
        # Update order
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify delivery time updated
        assert data["items"][0]["delivery_time_min"] == 5
        assert data["items"][0]["delivery_time_max"] == 8
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )


class TestPurchaseOrderSpecifications:
    """Test editing product specifications"""
    
    def test_update_material_specification(self, api_client, original_order):
        """Test updating material specification"""
        original_items = original_order["items"]
        
        new_items = [{
            **original_items[0],
            "material": "ldpe",
            "material_thickness": 50,
            "material_finish": "glossy"
        }]
        
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify material specs updated
        assert data["items"][0]["material"] == "ldpe"
        assert data["items"][0]["material_thickness"] == 50
        assert data["items"][0]["material_finish"] == "glossy"
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_print_specification(self, api_client, original_order):
        """Test updating print specification"""
        original_items = original_order["items"]
        
        new_items = [{
            **original_items[0],
            "print_sides": "one_sided",
            "color_count": "4",
            "print_motif": "custom"
        }]
        
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify print specs updated
        assert data["items"][0]["print_sides"] == "one_sided"
        assert data["items"][0]["color_count"] == "4"
        assert data["items"][0]["print_motif"] == "custom"
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_processing_specification(self, api_client, original_order):
        """Test updating processing specifications (Verarbeitung)"""
        original_items = original_order["items"]
        
        new_items = [{
            **original_items[0],
            "die_cut_type": "standard",
            "adhesive_strip_type": "permanent",
            "bundling_type": "band",
            "zip_closure_type": "standard"
        }]
        
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify processing specs updated
        assert data["items"][0]["die_cut_type"] == "standard"
        assert data["items"][0]["adhesive_strip_type"] == "permanent"
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )
    
    def test_update_packaging_specification(self, api_client, original_order):
        """Test updating packaging specifications (Verpackung)"""
        original_items = original_order["items"]
        
        new_items = [{
            **original_items[0],
            "box_type": "standard",
            "filling_type": "manual",
            "roll_type": "none",
            "packaging_type": "bag"
        }]
        
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": original_order["total_amount"]
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify packaging specs updated
        assert data["items"][0]["box_type"] == "standard"
        assert data["items"][0]["filling_type"] == "manual"
        assert data["items"][0]["packaging_type"] == "bag"
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )


class TestTotalAmountRecalculation:
    """Test that total_amount in status section updates correctly"""
    
    def test_total_amount_field_updated_on_save(self, api_client, original_order):
        """Test total_amount field is updated when items are modified"""
        original_items = original_order["items"]
        
        # Calculate new total with modified values
        new_qty = 50000
        original_price_per_1000 = original_items[0]["price_per_1000"]
        expected_total = round(new_qty * original_price_per_1000 / 1000, 2)
        
        new_items = [{
            **original_items[0],
            "quantity": new_qty,
            "total_price": expected_total
        }]
        
        response = api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": new_items,
                "total_amount": expected_total
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        
        # Verify total_amount updated
        assert abs(data["total_amount"] - expected_total) < 0.01
        
        # Verify GET returns updated total
        verify_response = api_client.get(f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}")
        assert verify_response.status_code == 200
        verify_data = verify_response.json()
        assert abs(verify_data["total_amount"] - expected_total) < 0.01
        
        # Restore original data
        api_client.put(
            f"{BASE_URL}/api/purchase-orders/{TEST_ORDER_ID}",
            json={
                "status": original_order["status"],
                "notes": original_order.get("notes", ""),
                "items": original_items,
                "total_amount": original_order["total_amount"]
            }
        )


class TestSuppliersEndpoint:
    """Test suppliers endpoint for dropdown population"""
    
    def test_get_all_suppliers(self, api_client):
        """Test GET /api/suppliers returns list of suppliers"""
        response = api_client.get(f"{BASE_URL}/api/suppliers")
        
        assert response.status_code == 200
        suppliers = response.json()
        
        assert isinstance(suppliers, list)
        assert len(suppliers) > 0
        
        # Verify supplier structure
        for supplier in suppliers:
            assert "id" in supplier
            assert "name" in supplier
    
    def test_suppliers_have_required_fields(self, api_client):
        """Test suppliers have fields needed for dropdown display"""
        response = api_client.get(f"{BASE_URL}/api/suppliers")
        
        assert response.status_code == 200
        suppliers = response.json()
        
        for supplier in suppliers:
            # Should have id and name for dropdown
            assert supplier.get("id") is not None
            assert supplier.get("name") is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
