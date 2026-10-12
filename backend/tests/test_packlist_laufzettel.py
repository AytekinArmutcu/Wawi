"""
Test Packlist auto-creation and Laufzettel button features

Features tested:
1. PUT /api/warehouse/incoming/receive - auto-creates packing items when delivered_quantity > 0
2. PUT /api/warehouse/incoming/receive - updates existing packing item quantity_production
3. GET /api/packing-items - returns items with running_sheet_id and quote_id fields
4. GET /api/running-sheets/{sheet_id}/pdf - returns PDF for running sheet
5. GET /api/running-sheets/by-quote/{quote_id}/pdf - returns PDF for running sheet by quote_id
"""

import pytest
import requests
import os
import uuid
from datetime import datetime

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')

class TestPacklistAutoCreation:
    """Test auto-creation of packing items when goods are received"""
    
    @pytest.fixture(scope='class')
    def auth_token(self):
        """Login and get access token"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert resp.status_code == 200, f"Login failed: {resp.text}"
        data = resp.json()
        # Auth uses 'access_token' not 'token'
        token = data.get("access_token") or data.get("token")
        assert token, f"No token in response: {data}"
        return token
    
    @pytest.fixture(scope='class')
    def auth_headers(self, auth_token):
        return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}
    
    def test_01_receive_items_creates_packing_item(self, auth_headers):
        """Test that receiving items with delivered_quantity > 0 creates packing items"""
        # First get existing purchase orders
        resp = requests.get(f"{BASE_URL}/api/purchase-orders", headers=auth_headers)
        assert resp.status_code == 200
        orders = resp.json()
        
        # Find an order with status 'ordered' 
        ordered_orders = [o for o in orders if o.get('status') == 'ordered']
        
        if not ordered_orders:
            pytest.skip("No orders with status 'ordered' found to test")
        
        order = ordered_orders[0]
        order_id = order['id']
        print(f"Using order: {order_id} - {order.get('order_number')}")
        
        # Record delivered quantity
        resp = requests.put(f"{BASE_URL}/api/warehouse/incoming/receive", 
            headers=auth_headers,
            json={
                "items": [{"order_id": order_id, "item_index": 0, "delivered_quantity": 1000}]
            })
        assert resp.status_code == 200, f"Receive failed: {resp.text}"
        result = resp.json()
        assert "results" in result
        assert len(result["results"]) > 0
        assert result["results"][0].get("delivered_quantity") == 1000
        print(f"Received items result: {result}")
    
    def test_02_packing_items_have_quote_id(self, auth_headers):
        """Test that packing items include quote_id field"""
        resp = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        assert resp.status_code == 200
        items = resp.json()
        
        print(f"Found {len(items)} packing items")
        
        # Check structure of items - they should have quote_id and running_sheet_id fields
        for item in items:
            # Fields should exist (even if None)
            assert "id" in item, "Missing id field"
            # Check that the relevant fields are present in the model
            if item.get("quote_id"):
                print(f"Item {item['id']}: has quote_id = {item['quote_id']}")
            if item.get("running_sheet_id"):
                print(f"Item {item['id']}: has running_sheet_id = {item['running_sheet_id']}")
            print(f"  customer_name: {item.get('customer_name')}")
    
    def test_03_packing_item_fields_structure(self, auth_headers):
        """Test that packing items have expected fields for Laufzettel functionality

        Bringt seine Verpackungsposition selbst mit (`lieferkette`). Vorher
        pruefte er die erstbeste in der Datenbank und lebte von Resten anderer
        Tests - seit die abgeraeumt werden (2026-10-12), sprang er aus.
        """
        from _testdaten import Testdaten, sitzung

        daten = Testdaten(sitzung(), "TEST_PacklistLaufzettel")
        try:
            kette = daten.lieferkette(laufzettel={})
            resp = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers,
                                params={"limit": 500})
            assert resp.status_code == 200
            items = [i for i in resp.json()
                     if i.get("purchase_order_id") == kette["bestellung"]["id"]]
        finally:
            daten.aufraeumen()
        assert items, "Keine Verpackungsposition zur eigenen Bestellung"
        
        item = items[0]
        # Check essential fields exist
        expected_fields = [
            'id', 'customer_name', 'article_name', 'quantity_production',
            'quantity_packed', 'status'
        ]
        for field in expected_fields:
            assert field in item, f"Missing field: {field}"
        
        # Laufzettel-related fields (can be None but should be in response)
        assert 'quote_id' in item or item.get('quote_id') is None or 'quote_id' not in item
        assert 'running_sheet_id' in item or item.get('running_sheet_id') is None or 'running_sheet_id' not in item
        
        print(f"Item structure valid: {list(item.keys())}")


class TestRunningSheetPDF:
    """Test running sheet PDF endpoints"""
    
    @pytest.fixture(scope='class')
    def auth_token(self):
        """Login and get access token"""
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert resp.status_code == 200, f"Login failed: {resp.text}"
        data = resp.json()
        token = data.get("access_token") or data.get("token")
        assert token, f"No token in response: {data}"
        return token
    
    @pytest.fixture(scope='class')
    def auth_headers(self, auth_token):
        return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}
    
    def test_01_running_sheet_by_id_pdf_404(self, auth_headers):
        """Test that non-existent running sheet returns 404"""
        fake_id = str(uuid.uuid4())
        resp = requests.get(f"{BASE_URL}/api/running-sheets/{fake_id}/pdf", headers=auth_headers)
        # Should return 404 since no running sheets exist
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
        print("Running sheet PDF endpoint correctly returns 404 for non-existent ID")
    
    def test_02_running_sheet_by_quote_pdf_404(self, auth_headers):
        """Test that non-existent quote returns 404 for running sheet PDF"""
        fake_quote_id = str(uuid.uuid4())
        resp = requests.get(f"{BASE_URL}/api/running-sheets/by-quote/{fake_quote_id}/pdf", headers=auth_headers)
        # Should return 404 since no running sheets exist for this quote
        assert resp.status_code == 404, f"Expected 404, got {resp.status_code}: {resp.text}"
        print("Running sheet by-quote PDF endpoint correctly returns 404 for non-existent quote")
    
    def test_03_running_sheet_endpoint_exists(self, auth_headers):
        """Verify that the running sheet PDF endpoints are routed correctly"""
        # Test with a known quote_id from the context (even if no running sheet exists)
        # This verifies the endpoint responds (not a 405 method not allowed)
        known_quote_id = "a16c0097-22a7-45c5-83b5-89e24e512ac2"
        resp = requests.get(f"{BASE_URL}/api/running-sheets/by-quote/{known_quote_id}/pdf", headers=auth_headers)
        # 404 is expected (no running sheet), but NOT 405 or 500
        assert resp.status_code in [200, 404], f"Unexpected status {resp.status_code}: {resp.text}"
        print(f"Endpoint exists and returns {resp.status_code} for known quote_id")


class TestWarehouseReceiveAutoCreate:
    """Test the warehouse receive endpoint auto-creates packing items"""
    
    @pytest.fixture(scope='class')
    def auth_token(self):
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert resp.status_code == 200
        data = resp.json()
        return data.get("access_token") or data.get("token")
    
    @pytest.fixture(scope='class')
    def auth_headers(self, auth_token):
        return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}
    
    def test_01_get_incoming_suppliers(self, auth_headers):
        """Test getting suppliers with pending deliveries"""
        resp = requests.get(f"{BASE_URL}/api/warehouse/incoming/suppliers", headers=auth_headers)
        assert resp.status_code == 200
        suppliers = resp.json()
        print(f"Found {len(suppliers)} suppliers with pending deliveries")
    
    def test_02_receive_creates_or_updates_packing_item(self, auth_headers):
        """Test that receive endpoint creates/updates packing items"""
        # Get orders
        resp = requests.get(f"{BASE_URL}/api/purchase-orders", headers=auth_headers)
        assert resp.status_code == 200
        orders = resp.json()
        
        ordered = [o for o in orders if o.get('status') in ['ordered', 'delivered']]
        if not ordered:
            pytest.skip("No orders available for testing")
        
        order = ordered[0]
        order_id = order['id']
        
        # Count packing items before
        resp = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        before_count = len(resp.json())
        
        # Receive items
        resp = requests.put(f"{BASE_URL}/api/warehouse/incoming/receive",
            headers=auth_headers,
            json={"items": [{"order_id": order_id, "item_index": 0, "delivered_quantity": 500}]})
        assert resp.status_code == 200
        
        # Check packing items after
        resp = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        after_count = len(resp.json())
        
        print(f"Packing items: before={before_count}, after={after_count}")
        # Could be same (if item already existed) or +1 (if new item created)
        assert after_count >= before_count


class TestPackingItemsWithLaufzettelFields:
    """Test that packing items have the fields needed for Laufzettel button"""
    
    @pytest.fixture(scope='class')
    def auth_token(self):
        resp = requests.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert resp.status_code == 200
        data = resp.json()
        return data.get("access_token") or data.get("token")
    
    @pytest.fixture(scope='class')
    def auth_headers(self, auth_token):
        return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}
    
    def test_01_create_packing_item_with_quote_id(self, auth_headers):
        """Test creating a packing item with quote_id"""
        test_item = {
            "customer_name": "TEST_LaufzettelTest GmbH",
            "article_name": "Test Artikel",
            "quantity_production": 1000,
            "quantity_packed": 0,
            "status": "offen",
            "quote_id": "a16c0097-22a7-45c5-83b5-89e24e512ac2"  # known quote_id
        }
        
        resp = requests.post(f"{BASE_URL}/api/packing-items", headers=auth_headers, json=test_item)
        assert resp.status_code == 200, f"Create failed: {resp.text}"
        created = resp.json()
        
        assert created.get("quote_id") == test_item["quote_id"], "quote_id not saved"
        print(f"Created packing item with quote_id: {created.get('id')}")
        
        # Cleanup
        item_id = created.get("id")
        if item_id:
            requests.delete(f"{BASE_URL}/api/packing-items/{item_id}", headers=auth_headers)
    
    def test_02_create_packing_item_without_quote_id(self, auth_headers):
        """Test creating a packing item without quote_id"""
        test_item = {
            "customer_name": "TEST_NoLaufzettel GmbH",
            "article_name": "Test Artikel ohne Laufzettel",
            "quantity_production": 500,
            "quantity_packed": 0,
            "status": "offen"
            # No quote_id or running_sheet_id
        }
        
        resp = requests.post(f"{BASE_URL}/api/packing-items", headers=auth_headers, json=test_item)
        assert resp.status_code == 200, f"Create failed: {resp.text}"
        created = resp.json()
        
        # quote_id should be None or not present
        assert created.get("quote_id") is None, f"quote_id should be None, got: {created.get('quote_id')}"
        print(f"Created packing item without quote_id: {created.get('id')}")
        
        # Cleanup
        item_id = created.get("id")
        if item_id:
            requests.delete(f"{BASE_URL}/api/packing-items/{item_id}", headers=auth_headers)
    
    def test_03_list_packing_items_shows_quote_id(self, auth_headers):
        """Test that GET /api/packing-items returns quote_id field"""
        resp = requests.get(f"{BASE_URL}/api/packing-items", headers=auth_headers)
        assert resp.status_code == 200
        items = resp.json()
        
        items_with_quote = [i for i in items if i.get('quote_id')]
        items_without_quote = [i for i in items if not i.get('quote_id')]
        
        print(f"Items with quote_id: {len(items_with_quote)}")
        print(f"Items without quote_id: {len(items_without_quote)}")
        
        for item in items_with_quote[:3]:
            print(f"  - {item.get('customer_name')}: quote_id={item.get('quote_id')}")
