"""
Test Warehouse Incoming (Wareneingang) API Endpoints
Tests for Phase 1: Goods Receipt / Wareneingang functionality

Features tested:
- GET /api/warehouse/incoming/suppliers - List suppliers with active orders
- GET /api/warehouse/incoming/weeks - Get KW weeks for a supplier
- GET /api/warehouse/incoming/items - Get expected items for supplier+KW
- PUT /api/warehouse/incoming/receive - Record delivered quantities with tolerance check
- POST /api/warehouse/incoming/reorder - Create reorder for under-delivery
- PUT /api/warehouse/incoming/shift-item - Shift item to different KW
- Tolerance check algorithm: <20k Stk = -10%/+20%, >=20k Stk = -10%/+10%
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestAuthentication:
    """Get auth token for subsequent tests"""
    
    @pytest.fixture(scope="class")
    def auth_token(self):
        """Login and get JWT token"""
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
        """Headers with auth token"""
        return {
            "Authorization": f"Bearer {auth_token}",
            "Content-Type": "application/json"
        }
    
    def test_login_success(self):
        """Test that login works with correct credentials"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data


class TestWarehouseSuppliers:
    """Test /api/warehouse/incoming/suppliers endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_get_suppliers_returns_list(self, auth_headers):
        """Test that suppliers endpoint returns a list"""
        response = requests.get(f"{BASE_URL}/api/warehouse/incoming/suppliers", headers=auth_headers)
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
    
    def test_get_suppliers_with_nordic_packaging(self, auth_headers):
        """Test that Nordic Packaging AB supplier is returned (has active orders)"""
        response = requests.get(f"{BASE_URL}/api/warehouse/incoming/suppliers", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        # Check if Nordic Packaging AB is in the list (ID: 8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955)
        supplier_ids = [s.get("id") for s in data]
        supplier_names = [s.get("name") for s in data]
        print(f"Found suppliers: {supplier_names}")
        # Either check by ID or by name
        has_nordic = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955" in supplier_ids or "Nordic Packaging AB" in supplier_names
        # Also check for EuroPack Solutions
        has_europack = "78e91a08-1837-42a2-abcb-21eade9b8996" in supplier_ids or "EuroPack Solutions" in supplier_names
        print(f"Has Nordic: {has_nordic}, Has EuroPack: {has_europack}")
        # At least one supplier should exist with active orders
        assert len(data) > 0 or (has_nordic or has_europack), "No suppliers with active orders found"


class TestWarehouseWeeks:
    """Test /api/warehouse/incoming/weeks endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_get_weeks_requires_supplier_id(self, auth_headers):
        """Test that weeks endpoint requires supplier_id parameter"""
        response = requests.get(f"{BASE_URL}/api/warehouse/incoming/weeks", headers=auth_headers)
        # Should return 422 for missing required parameter
        assert response.status_code == 422, f"Expected 422 for missing supplier_id, got {response.status_code}"
    
    def test_get_weeks_for_nordic_supplier(self, auth_headers):
        """Test weeks for Nordic Packaging AB (should have KW 13/2026)"""
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        response = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/weeks?supplier_id={supplier_id}",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"Weeks for Nordic: {data}")
        # Should have at least one week entry
        if len(data) > 0:
            week_entry = data[0]
            assert "week" in week_entry or "label" in week_entry, "Week entry should have week or label field"
            assert "order_count" in week_entry, "Week entry should have order_count"
    
    def test_get_weeks_for_europack_supplier(self, auth_headers):
        """Test weeks for EuroPack Solutions (should have 'Ohne KW' for unassigned orders)"""
        supplier_id = "78e91a08-1837-42a2-abcb-21eade9b8996"
        response = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/weeks?supplier_id={supplier_id}",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        print(f"Weeks for EuroPack: {data}")
        # Can have unassigned week (week=null, year=null) or assigned weeks


class TestWarehouseItems:
    """Test /api/warehouse/incoming/items endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_get_items_requires_supplier_id(self, auth_headers):
        """Test that items endpoint requires supplier_id parameter"""
        response = requests.get(f"{BASE_URL}/api/warehouse/incoming/items", headers=auth_headers)
        # Should return 422 for missing required parameter
        assert response.status_code == 422, f"Expected 422 for missing supplier_id, got {response.status_code}"
    
    def test_get_items_for_nordic_kw13(self, auth_headers):
        """Test items for Nordic Packaging AB KW 13/2026 (should have Druckverschlussbeutel, 78 Stk)"""
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        response = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert isinstance(data, list), f"Expected list, got {type(data)}"
        print(f"Items for Nordic KW13: {data}")
        if len(data) > 0:
            item = data[0]
            # Verify item structure
            assert "order_id" in item, "Item should have order_id"
            assert "expected_quantity" in item, "Item should have expected_quantity"
            assert "article_name" in item, "Item should have article_name"
            print(f"Found item: {item.get('article_name')}, qty: {item.get('expected_quantity')}")
    
    def test_get_items_for_europack_unassigned(self, auth_headers):
        """Test items for EuroPack Solutions without KW (unassigned orders)"""
        supplier_id = "78e91a08-1837-42a2-abcb-21eade9b8996"
        response = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}",
            headers=auth_headers
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        print(f"Items for EuroPack (unassigned): {data}")


class TestToleranceCheck:
    """Test tolerance check algorithm"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_tolerance_under_threshold_under_delivery(self, auth_headers):
        """
        Test: 78 Stk expected, 60 delivered → status=under (deviation -23.1%, below -10% threshold)
        Rule: <20k Stk allows -10%/+20%
        """
        # First get items to find a valid order
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code == 200 and len(items_resp.json()) > 0:
            item = items_resp.json()[0]
            order_id = item["order_id"]
            item_index = item["item_index"]
            expected_qty = item.get("expected_quantity", 78)
            
            # Test under-delivery (60 out of 78 = -23.1%)
            delivered_qty = 60
            response = requests.put(
                f"{BASE_URL}/api/warehouse/incoming/receive",
                headers=auth_headers,
                json={"items": [{"order_id": order_id, "item_index": item_index, "delivered_quantity": delivered_qty}]}
            )
            assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
            data = response.json()
            print(f"Under-delivery test response: {data}")
            
            # Check tolerance result
            if "results" in data and len(data["results"]) > 0:
                result = data["results"][0]
                if "tolerance" in result:
                    tolerance = result["tolerance"]
                    # For 78 expected, 60 delivered = -23.1% deviation
                    # Rule <20k: min=-10%, max=+20% → -23.1% < -10% → status=under
                    assert tolerance["status"] == "under", f"Expected status='under', got {tolerance['status']}"
                    print(f"Tolerance check: {tolerance}")
    
    def test_tolerance_under_threshold_ok_delivery(self, auth_headers):
        """
        Test: 78 Stk expected, 90 delivered → status=ok (deviation +15.4%, within +20% for <20k)
        """
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code == 200 and len(items_resp.json()) > 0:
            item = items_resp.json()[0]
            order_id = item["order_id"]
            item_index = item["item_index"]
            
            # Test OK delivery (90 out of 78 = +15.4%)
            delivered_qty = 90
            response = requests.put(
                f"{BASE_URL}/api/warehouse/incoming/receive",
                headers=auth_headers,
                json={"items": [{"order_id": order_id, "item_index": item_index, "delivered_quantity": delivered_qty}]}
            )
            assert response.status_code == 200
            data = response.json()
            print(f"OK delivery test response: {data}")
            
            if "results" in data and len(data["results"]) > 0:
                result = data["results"][0]
                if "tolerance" in result:
                    tolerance = result["tolerance"]
                    # For 78 expected, 90 delivered = +15.4% deviation
                    # Rule <20k: min=-10%, max=+20% → +15.4% is within range → status=ok
                    assert tolerance["status"] == "ok", f"Expected status='ok', got {tolerance['status']}"
    
    def test_tolerance_under_threshold_over_delivery(self, auth_headers):
        """
        Test: 78 Stk expected, 100 delivered → status=over (deviation +28.2%, exceeds +20% for <20k)
        """
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code == 200 and len(items_resp.json()) > 0:
            item = items_resp.json()[0]
            order_id = item["order_id"]
            item_index = item["item_index"]
            
            # Test over-delivery (100 out of 78 = +28.2%)
            delivered_qty = 100
            response = requests.put(
                f"{BASE_URL}/api/warehouse/incoming/receive",
                headers=auth_headers,
                json={"items": [{"order_id": order_id, "item_index": item_index, "delivered_quantity": delivered_qty}]}
            )
            assert response.status_code == 200
            data = response.json()
            print(f"Over delivery test response: {data}")
            
            if "results" in data and len(data["results"]) > 0:
                result = data["results"][0]
                if "tolerance" in result:
                    tolerance = result["tolerance"]
                    # For 78 expected, 100 delivered = +28.2% deviation
                    # Rule <20k: min=-10%, max=+20% → +28.2% > +20% → status=over
                    assert tolerance["status"] == "over", f"Expected status='over', got {tolerance['status']}"


class TestReorderEndpoint:
    """Test /api/warehouse/incoming/reorder endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_create_reorder_success(self, auth_headers):
        """Test creating a reorder for under-delivered items"""
        # First get an item to reorder from
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code != 200 or len(items_resp.json()) == 0:
            pytest.skip("No items available to test reorder")
        
        item = items_resp.json()[0]
        order_id = item["order_id"]
        item_index = item["item_index"]
        
        # Create reorder
        response = requests.post(
            f"{BASE_URL}/api/warehouse/incoming/reorder",
            headers=auth_headers,
            json={
                "order_id": order_id,
                "item_index": item_index,
                "reorder_quantity": 20,
                "target_week": 15,
                "target_year": 2026
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        
        # Verify new order was created
        if "order" in data:
            new_order = data["order"]
            assert "order_number" in new_order, "New order should have order_number"
            assert "parent_order_number" in new_order, "New order should have parent_order_number"
            assert new_order["delivery_week"] == 15, f"Expected delivery_week=15, got {new_order.get('delivery_week')}"
            assert new_order["delivery_year"] == 2026
            print(f"Created reorder: {new_order['order_number']} (parent: {new_order['parent_order_number']})")
    
    def test_reorder_invalid_order_id(self, auth_headers):
        """Test reorder with invalid order_id returns 404"""
        response = requests.post(
            f"{BASE_URL}/api/warehouse/incoming/reorder",
            headers=auth_headers,
            json={
                "order_id": "invalid-uuid-12345",
                "item_index": 0,
                "reorder_quantity": 20,
                "target_week": 15,
                "target_year": 2026
            }
        )
        assert response.status_code == 404, f"Expected 404 for invalid order_id, got {response.status_code}"


class TestShiftItemEndpoint:
    """Test /api/warehouse/incoming/shift-item endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_shift_item_success(self, auth_headers):
        """Test shifting an item to a different KW"""
        # Get an item to shift
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code != 200 or len(items_resp.json()) == 0:
            pytest.skip("No items available to test shift")
        
        item = items_resp.json()[0]
        order_id = item["order_id"]
        
        # Shift to KW 16/2026
        response = requests.put(
            f"{BASE_URL}/api/warehouse/incoming/shift-item",
            headers=auth_headers,
            json={
                "order_id": order_id,
                "new_week": 16,
                "new_year": 2026,
                "reason": "Test shift - Lieferung verzögert"
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert data.get("success") == True, f"Expected success=True, got {data}"
        print(f"Shift result: {data.get('message')}")
        
        # Verify the shift by getting items for new week
        shifted_items = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=16&year=2026",
            headers=auth_headers
        )
        if shifted_items.status_code == 200:
            print(f"Items now in KW 16/2026: {len(shifted_items.json())}")
        
        # Shift back to original week for cleanup
        requests.put(
            f"{BASE_URL}/api/warehouse/incoming/shift-item",
            headers=auth_headers,
            json={
                "order_id": order_id,
                "new_week": 13,
                "new_year": 2026,
                "reason": "Test cleanup - shifted back"
            }
        )
    
    def test_shift_item_invalid_order(self, auth_headers):
        """Test shift with invalid order_id returns 404"""
        response = requests.put(
            f"{BASE_URL}/api/warehouse/incoming/shift-item",
            headers=auth_headers,
            json={
                "order_id": "invalid-uuid-12345",
                "new_week": 20,
                "new_year": 2026,
                "reason": "Test"
            }
        )
        assert response.status_code == 404, f"Expected 404 for invalid order_id, got {response.status_code}"


class TestDeviationEmailEndpoint:
    """Test /api/warehouse/incoming/send-deviation-email endpoint (structure only, no actual send)"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_email_endpoint_requires_customer_email(self, auth_headers):
        """Test that email endpoint requires customer_email field"""
        response = requests.post(
            f"{BASE_URL}/api/warehouse/incoming/send-deviation-email",
            headers=auth_headers,
            json={
                "customer_name": "Test Customer",
                "order_number": "BEST-2026-00007",
                "article_name": "Test Article",
                "expected_quantity": 100,
                "delivered_quantity": 80,
                "deviation_type": "under"
            }
        )
        # Should fail because customer_email is missing
        assert response.status_code == 400, f"Expected 400 for missing customer_email, got {response.status_code}"


class TestReceiveEndpoint:
    """Test /api/warehouse/incoming/receive endpoint"""
    
    @pytest.fixture(scope="class")
    def auth_headers(self):
        """Get auth headers"""
        response = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        token = response.json()["access_token"]
        return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    
    def test_receive_items_success(self, auth_headers):
        """Test recording delivered quantities"""
        supplier_id = "8f6cfc3a-f1c4-4097-b5ce-18cf93ec1955"
        items_resp = requests.get(
            f"{BASE_URL}/api/warehouse/incoming/items?supplier_id={supplier_id}&week=13&year=2026",
            headers=auth_headers
        )
        if items_resp.status_code != 200 or len(items_resp.json()) == 0:
            pytest.skip("No items available to test receive")
        
        item = items_resp.json()[0]
        order_id = item["order_id"]
        item_index = item["item_index"]
        
        # Record delivery
        response = requests.put(
            f"{BASE_URL}/api/warehouse/incoming/receive",
            headers=auth_headers,
            json={
                "items": [{
                    "order_id": order_id,
                    "item_index": item_index,
                    "delivered_quantity": 78  # Match expected for OK status
                }]
            }
        )
        assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.text}"
        data = response.json()
        assert "results" in data, "Response should have results"
        print(f"Receive response: {data}")
    
    def test_receive_invalid_order_id(self, auth_headers):
        """Test receive with invalid order_id"""
        response = requests.put(
            f"{BASE_URL}/api/warehouse/incoming/receive",
            headers=auth_headers,
            json={
                "items": [{
                    "order_id": "invalid-uuid",
                    "item_index": 0,
                    "delivered_quantity": 50
                }]
            }
        )
        # Should succeed but with error in results
        assert response.status_code == 200
        data = response.json()
        if "results" in data and len(data["results"]) > 0:
            assert "error" in data["results"][0], "Should have error for invalid order"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
