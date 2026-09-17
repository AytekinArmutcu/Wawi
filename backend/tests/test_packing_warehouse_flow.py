"""
Test Packing Items → Warehouse → Freight Flow
Tests the new workflow: Packliste → Verpackung (Lager) → Fracht

Endpoints tested:
- POST /api/packing-items/send-to-warehouse (offen → in_verpackung)
- PUT /api/packing-items/{id}/toggle-urgent
- POST /api/packing-items/toggle-urgent-group
- GET /api/warehouse/packing/items (status=in_verpackung)
- PUT /api/warehouse/packing/update (quantity_packed, warehouse_notes)
- PUT /api/warehouse/packing/mark-done (in_verpackung → fertig)
- GET /api/packing-items/ready-for-freight (status=fertig)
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
    """Shared requests session with auth"""
    session = requests.Session()
    session.headers.update({
        "Content-Type": "application/json",
        "Authorization": f"Bearer {auth_token}"
    })
    return session

@pytest.fixture(scope="module")
def test_packing_item(api_client):
    """Create a test packing item for the flow tests"""
    # Create a new packing item with status 'offen'
    item_data = {
        "customer_name": "TEST_FlowTest GmbH",
        "customer_number": "TEST-001",
        "article_name": "TEST_Testprodukt",
        "order_number": f"TEST-{uuid.uuid4().hex[:8]}",
        "quantity_production": 5000,
        "quantity_packed": 0,
        "status": "offen",
        "is_urgent": False
    }
    response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
    assert response.status_code == 200, f"Failed to create test item: {response.text}"
    item = response.json()
    yield item
    # Cleanup
    api_client.delete(f"{BASE_URL}/api/packing-items/{item['id']}")


class TestPackingItemsEndpoints:
    """Test packing items basic endpoints"""
    
    def test_get_packing_items_all(self, api_client):
        """GET /api/packing-items returns list"""
        response = api_client.get(f"{BASE_URL}/api/packing-items")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        print(f"✓ GET /api/packing-items returned {len(data)} items")
    
    def test_get_packing_items_by_status(self, api_client):
        """GET /api/packing-items?status=offen filters correctly"""
        response = api_client.get(f"{BASE_URL}/api/packing-items?status=offen")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        for item in data:
            assert item.get("status") == "offen", f"Expected status 'offen', got {item.get('status')}"
        print(f"✓ GET /api/packing-items?status=offen returned {len(data)} items with correct status")


class TestToggleUrgent:
    """Test urgent flag toggle endpoints"""
    
    def test_toggle_urgent_single_item(self, api_client, test_packing_item):
        """PUT /api/packing-items/{id}/toggle-urgent toggles is_urgent"""
        item_id = test_packing_item["id"]
        
        # Toggle to urgent
        response = api_client.put(f"{BASE_URL}/api/packing-items/{item_id}/toggle-urgent")
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert data.get("is_urgent") == True
        print(f"✓ Toggle urgent ON: is_urgent={data.get('is_urgent')}")
        
        # Toggle back to not urgent
        response = api_client.put(f"{BASE_URL}/api/packing-items/{item_id}/toggle-urgent")
        assert response.status_code == 200
        data = response.json()
        assert data.get("success") == True
        assert data.get("is_urgent") == False
        print(f"✓ Toggle urgent OFF: is_urgent={data.get('is_urgent')}")
    
    def test_toggle_urgent_group(self, api_client):
        """POST /api/packing-items/toggle-urgent-group toggles for palette group"""
        # Create two items with same freight_group_id
        group_id = str(uuid.uuid4())
        items = []
        for i in range(2):
            item_data = {
                "customer_name": f"TEST_GroupTest{i}",
                "article_name": f"TEST_GroupProduct{i}",
                "order_number": f"TEST-GRP-{uuid.uuid4().hex[:6]}",
                "quantity_production": 1000,
                "status": "offen",
                "freight_group_id": group_id
            }
            response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
            assert response.status_code == 200
            items.append(response.json())
        
        try:
            # Toggle group urgent ON
            response = api_client.post(f"{BASE_URL}/api/packing-items/toggle-urgent-group", json={
                "freight_group_id": group_id,
                "is_urgent": True
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("success") == True
            assert data.get("is_urgent") == True
            assert data.get("updated_count") == 2
            print(f"✓ Toggle group urgent ON: updated_count={data.get('updated_count')}")
            
            # Verify both items are urgent
            for item in items:
                response = api_client.get(f"{BASE_URL}/api/packing-items/{item['id']}")
                assert response.status_code == 200
                assert response.json().get("is_urgent") == True
            print("✓ Verified both items in group are now urgent")
            
            # Toggle group urgent OFF
            response = api_client.post(f"{BASE_URL}/api/packing-items/toggle-urgent-group", json={
                "freight_group_id": group_id,
                "is_urgent": False
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("is_urgent") == False
            print(f"✓ Toggle group urgent OFF: updated_count={data.get('updated_count')}")
        finally:
            # Cleanup
            for item in items:
                api_client.delete(f"{BASE_URL}/api/packing-items/{item['id']}")


class TestSendToWarehouse:
    """Test send-to-warehouse endpoint"""
    
    def test_send_to_warehouse_changes_status(self, api_client):
        """POST /api/packing-items/send-to-warehouse changes status to in_verpackung"""
        # Create a test item
        item_data = {
            "customer_name": "TEST_WarehouseTest",
            "article_name": "TEST_WarehouseProduct",
            "order_number": f"TEST-WH-{uuid.uuid4().hex[:6]}",
            "quantity_production": 3000,
            "status": "offen"
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        
        try:
            # Send to warehouse
            response = api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("success") == True
            assert data.get("updated_count") == 1
            print(f"✓ Send to warehouse: updated_count={data.get('updated_count')}")
            
            # Verify status changed
            response = api_client.get(f"{BASE_URL}/api/packing-items/{item_id}")
            assert response.status_code == 200
            assert response.json().get("status") == "in_verpackung"
            print("✓ Verified status changed to 'in_verpackung'")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")
    
    def test_send_to_warehouse_includes_palette_group(self, api_client):
        """POST /api/packing-items/send-to-warehouse includes all items in palette group"""
        group_id = str(uuid.uuid4())
        items = []
        for i in range(2):
            item_data = {
                "customer_name": f"TEST_PaletteGroup{i}",
                "article_name": f"TEST_PaletteProduct{i}",
                "order_number": f"TEST-PG-{uuid.uuid4().hex[:6]}",
                "quantity_production": 1000,
                "status": "offen",
                "freight_group_id": group_id
            }
            response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
            assert response.status_code == 200
            items.append(response.json())
        
        try:
            # Send only first item - should include both due to group
            response = api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [items[0]["id"]]
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("success") == True
            assert data.get("updated_count") == 2, f"Expected 2 items updated, got {data.get('updated_count')}"
            print(f"✓ Send to warehouse with group: updated_count={data.get('updated_count')}")
            
            # Verify both items have status in_verpackung
            for item in items:
                response = api_client.get(f"{BASE_URL}/api/packing-items/{item['id']}")
                assert response.status_code == 200
                assert response.json().get("status") == "in_verpackung"
            print("✓ Verified both items in group have status 'in_verpackung'")
        finally:
            for item in items:
                api_client.delete(f"{BASE_URL}/api/packing-items/{item['id']}")


class TestWarehousePackingEndpoints:
    """Test warehouse packing endpoints"""
    
    def test_get_warehouse_packing_items(self, api_client):
        """GET /api/warehouse/packing/items returns items with status in_verpackung"""
        # Create and send item to warehouse
        item_data = {
            "customer_name": "TEST_WarehouseGet",
            "article_name": "TEST_WarehouseGetProduct",
            "order_number": f"TEST-WG-{uuid.uuid4().hex[:6]}",
            "quantity_production": 2000,
            "status": "offen"
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        
        try:
            # Send to warehouse
            api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            
            # Get warehouse packing items
            response = api_client.get(f"{BASE_URL}/api/warehouse/packing/items")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            
            # Find our test item
            test_item = next((i for i in data if i["id"] == item_id), None)
            assert test_item is not None, "Test item not found in warehouse packing items"
            assert test_item.get("status") == "in_verpackung"
            print(f"✓ GET /api/warehouse/packing/items returned {len(data)} items, found test item")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")
    
    def test_update_warehouse_packing(self, api_client):
        """PUT /api/warehouse/packing/update updates quantity_packed and warehouse_notes"""
        # Create and send item to warehouse
        item_data = {
            "customer_name": "TEST_WarehouseUpdate",
            "article_name": "TEST_WarehouseUpdateProduct",
            "order_number": f"TEST-WU-{uuid.uuid4().hex[:6]}",
            "quantity_production": 5000,
            "quantity_packed": 0,
            "status": "offen"
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        
        try:
            # Send to warehouse
            api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            
            # Update packed quantity and notes
            response = api_client.put(f"{BASE_URL}/api/warehouse/packing/update", json={
                "items": [{
                    "packing_item_id": item_id,
                    "quantity_packed": 4500,
                    "warehouse_notes": "TEST_Verpackt auf Europalette"
                }]
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("results")[0].get("updated") == True
            print(f"✓ PUT /api/warehouse/packing/update: updated={data.get('results')[0].get('updated')}")
            
            # Verify changes
            response = api_client.get(f"{BASE_URL}/api/packing-items/{item_id}")
            assert response.status_code == 200
            updated_item = response.json()
            assert updated_item.get("quantity_packed") == 4500
            assert updated_item.get("warehouse_notes") == "TEST_Verpackt auf Europalette"
            print("✓ Verified quantity_packed=4500 and warehouse_notes updated")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")
    
    def test_mark_packing_done(self, api_client):
        """PUT /api/warehouse/packing/mark-done changes status to fertig"""
        # Create and send item to warehouse
        item_data = {
            "customer_name": "TEST_MarkDone",
            "article_name": "TEST_MarkDoneProduct",
            "order_number": f"TEST-MD-{uuid.uuid4().hex[:6]}",
            "quantity_production": 1000,
            "status": "offen"
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        
        try:
            # Send to warehouse
            api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            
            # Mark as done
            response = api_client.put(f"{BASE_URL}/api/warehouse/packing/mark-done", json={
                "packing_item_ids": [item_id]
            })
            assert response.status_code == 200
            data = response.json()
            assert data.get("success") == True
            assert data.get("updated_count") == 1
            print(f"✓ PUT /api/warehouse/packing/mark-done: updated_count={data.get('updated_count')}")
            
            # Verify status changed to fertig
            response = api_client.get(f"{BASE_URL}/api/packing-items/{item_id}")
            assert response.status_code == 200
            assert response.json().get("status") == "fertig"
            print("✓ Verified status changed to 'fertig'")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")


class TestReadyForFreight:
    """Test ready-for-freight endpoint"""
    
    def test_get_items_ready_for_freight(self, api_client):
        """GET /api/packing-items/ready-for-freight returns items with status fertig"""
        # Create item and move through flow
        item_data = {
            "customer_name": "TEST_ReadyFreight",
            "article_name": "TEST_ReadyFreightProduct",
            "order_number": f"TEST-RF-{uuid.uuid4().hex[:6]}",
            "quantity_production": 2000,
            "status": "offen"
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        
        try:
            # Send to warehouse
            api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            
            # Mark as done
            api_client.put(f"{BASE_URL}/api/warehouse/packing/mark-done", json={
                "packing_item_ids": [item_id]
            })
            
            # Get ready for freight
            response = api_client.get(f"{BASE_URL}/api/packing-items/ready-for-freight")
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            
            # Find our test item
            test_item = next((i for i in data if i["id"] == item_id), None)
            assert test_item is not None, "Test item not found in ready-for-freight items"
            assert test_item.get("status") == "fertig"
            print(f"✓ GET /api/packing-items/ready-for-freight returned {len(data)} items, found test item with status 'fertig'")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")


class TestFullFlow:
    """Test complete flow: Packliste → Verpackung → Fertig → Fracht"""
    
    def test_complete_flow(self, api_client):
        """Test full workflow from offen to fertig"""
        # 1. Create packing item (simulates Wareneingang)
        item_data = {
            "customer_name": "TEST_FullFlow GmbH",
            "customer_number": "TEST-FF-001",
            "article_name": "TEST_FullFlowProduct",
            "order_number": f"TEST-FF-{uuid.uuid4().hex[:6]}",
            "quantity_production": 10000,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": False
        }
        response = api_client.post(f"{BASE_URL}/api/packing-items", json=item_data)
        assert response.status_code == 200
        item = response.json()
        item_id = item["id"]
        print(f"✓ Step 1: Created packing item with status 'offen'")
        
        try:
            # 2. Toggle urgent in Packliste
            response = api_client.put(f"{BASE_URL}/api/packing-items/{item_id}/toggle-urgent")
            assert response.status_code == 200
            assert response.json().get("is_urgent") == True
            print(f"✓ Step 2: Toggled urgent flag ON")
            
            # 3. Send to Verpackung (Lager)
            response = api_client.post(f"{BASE_URL}/api/packing-items/send-to-warehouse", json={
                "packing_item_ids": [item_id]
            })
            assert response.status_code == 200
            assert response.json().get("updated_count") == 1
            print(f"✓ Step 3: Sent to Verpackung (status → in_verpackung)")
            
            # 4. Verify item appears in warehouse packing items
            response = api_client.get(f"{BASE_URL}/api/warehouse/packing/items")
            assert response.status_code == 200
            warehouse_items = response.json()
            test_item = next((i for i in warehouse_items if i["id"] == item_id), None)
            assert test_item is not None
            assert test_item.get("status") == "in_verpackung"
            assert test_item.get("is_urgent") == True  # Urgent flag preserved
            print(f"✓ Step 4: Item visible in Verpackung with is_urgent=True")
            
            # 5. Update packed quantity and notes in Verpackung
            response = api_client.put(f"{BASE_URL}/api/warehouse/packing/update", json={
                "items": [{
                    "packing_item_id": item_id,
                    "quantity_packed": 9800,
                    "warehouse_notes": "TEST_2 Stk. beschädigt"
                }]
            })
            assert response.status_code == 200
            print(f"✓ Step 5: Updated quantity_packed=9800 and warehouse_notes")
            
            # 6. Mark as done (Fertig button)
            response = api_client.put(f"{BASE_URL}/api/warehouse/packing/mark-done", json={
                "packing_item_ids": [item_id]
            })
            assert response.status_code == 200
            assert response.json().get("updated_count") == 1
            print(f"✓ Step 6: Marked as 'fertig'")
            
            # 7. Verify item appears in ready-for-freight
            response = api_client.get(f"{BASE_URL}/api/packing-items/ready-for-freight")
            assert response.status_code == 200
            ready_items = response.json()
            test_item = next((i for i in ready_items if i["id"] == item_id), None)
            assert test_item is not None
            assert test_item.get("status") == "fertig"
            assert test_item.get("quantity_packed") == 9800
            assert test_item.get("warehouse_notes") == "TEST_2 Stk. beschädigt"
            print(f"✓ Step 7: Item appears in ready-for-freight with all data preserved")
            
            print("\n✅ FULL FLOW TEST PASSED: offen → in_verpackung → fertig")
        finally:
            api_client.delete(f"{BASE_URL}/api/packing-items/{item_id}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
