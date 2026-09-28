"""
Test Wareneingang (Goods Receipt) - Palette Auto-Grouping Feature
Tests the auto-grouping of packing items when sending items from the same order to logistics:
- Items from the same order should share the same freight_group_id
- When sending a second item later, it should join the existing palette group
- Single items should not be grouped
"""
import pytest
import requests
import os
import asyncio
from motor.motor_asyncio import AsyncIOMotorClient
import uuid
from datetime import datetime, timezone

BASE_URL = os.environ.get('REACT_APP_BACKEND_URL', '').rstrip('/')
# Dieselbe Datenbank wie das laufende Backend. Bis 2026-09-25 standen hier
# `mongodb://localhost:27017` und ein Datenbankname aus der Emergent-Sandbox
# fest im Code: lokal ist das die Dev-Mongo (nur ihr Passwort verhinderte das
# Schreiben), und die angelegte Bestellung lag in einer Datenbank, die das
# Backend nie liest - der Test konnte gar nicht gruen werden.
MONGO_URL = os.environ.get("MONGO_URL", "mongodb://localhost:27017")
DB_NAME = os.environ.get("DB_NAME", "business_central")


class TestPaletteAutoGrouping:
    """Test palette auto-grouping when sending items to logistics"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - get auth token and create test data"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
        
        # Store test order ID for cleanup
        self.test_order_id = None
    
    def _run_async(self, coro):
        """Helper to run async code in sync context"""
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()
    
    async def _create_test_order_with_items(self, num_items=3, delivered_quantities=None):
        """Create a test purchase order with multiple items"""
        client = AsyncIOMotorClient(MONGO_URL)
        db = client[DB_NAME]
        
        order_id = str(uuid.uuid4())
        items = []
        
        for i in range(num_items):
            delivered_qty = delivered_quantities[i] if delivered_quantities else 10000 * (i + 1)
            items.append({
                'id': str(uuid.uuid4()),
                'article_id': '0fb972fa-bc1e-4e38-8582-2ecb7fc8bda2',
                'article_name': f'Test Article {i + 1}',
                'variant_name': f'Variant {chr(65 + i)}',
                'quantity': 10000 * (i + 1),
                'delivered_quantity': delivered_qty,
                'sent_to_logistics': False,
                'position_number': i + 1
            })
        
        order = {
            'id': order_id,
            'order_number': f'TEST-PALETTE-{order_id[:8]}',
            'customer_id': '4a4c4fd5-4deb-44da-b270-586896a143ac',
            'customer_name': 'Test Palette Grouping',
            'supplier_id': 'test-supplier',
            'supplier_name': 'Test Supplier',
            'status': 'ordered',
            'delivery_week': 5,
            'delivery_year': 2026,
            'items': items,
            'created_at': datetime.now(timezone.utc).isoformat(),
            'updated_at': None
        }
        
        await db.purchase_orders.insert_one(order)
        client.close()
        return order_id, order['order_number']
    
    async def _get_packing_items_for_order(self, order_id):
        """Get packing items for a specific order"""
        client = AsyncIOMotorClient(MONGO_URL)
        db = client[DB_NAME]
        items = await db.packing_items.find(
            {'purchase_order_id': order_id},
            {'_id': 0}
        ).to_list(100)
        client.close()
        return items
    
    async def _cleanup_test_data(self, order_id):
        """Clean up test data"""
        client = AsyncIOMotorClient(MONGO_URL)
        db = client[DB_NAME]
        await db.purchase_orders.delete_one({'id': order_id})
        await db.packing_items.delete_many({'purchase_order_id': order_id})
        client.close()
    
    def test_send_multiple_items_creates_shared_palette_group(self):
        """When sending multiple items from same order, they should share freight_group_id"""
        # Create test order with 2 items that have delivered_quantity
        order_id, order_number = self._run_async(
            self._create_test_order_with_items(num_items=2, delivered_quantities=[10000, 15000])
        )
        self.test_order_id = order_id
        
        try:
            # Send both items to logistics at once
            response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
                "items": [
                    {"order_id": order_id, "item_index": 0},
                    {"order_id": order_id, "item_index": 1}
                ]
            })
            assert response.status_code == 200, f"Send to logistics failed: {response.text}"
            
            result = response.json()
            assert "results" in result
            assert len(result["results"]) == 2
            assert all(r.get("sent") == True for r in result["results"])
            
            # Check packing items have same freight_group_id
            packing_items = self._run_async(self._get_packing_items_for_order(order_id))
            assert len(packing_items) == 2, f"Expected 2 packing items, got {len(packing_items)}"
            
            group_ids = [item.get('freight_group_id') for item in packing_items]
            assert all(gid is not None for gid in group_ids), "All items should have freight_group_id"
            assert group_ids[0] == group_ids[1], f"Items should share same freight_group_id: {group_ids}"
            
            print(f"SUCCESS: Both items share freight_group_id: {group_ids[0]}")
            
        finally:
            self._run_async(self._cleanup_test_data(order_id))
    
    def test_send_second_item_joins_existing_group(self):
        """When sending a second item later, it should join the existing palette group"""
        # Create test order with 2 items
        order_id, order_number = self._run_async(
            self._create_test_order_with_items(num_items=2, delivered_quantities=[10000, 15000])
        )
        self.test_order_id = order_id
        
        try:
            # Send first item to logistics
            response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
                "items": [{"order_id": order_id, "item_index": 0}]
            })
            assert response.status_code == 200
            
            # Check first packing item - should NOT have freight_group_id yet (single item)
            packing_items = self._run_async(self._get_packing_items_for_order(order_id))
            assert len(packing_items) == 1
            first_group_id = packing_items[0].get('freight_group_id')
            # Single item may or may not have group_id depending on implementation
            print(f"First item freight_group_id: {first_group_id}")
            
            # Send second item to logistics
            response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
                "items": [{"order_id": order_id, "item_index": 1}]
            })
            assert response.status_code == 200
            
            # Check both packing items now share the same freight_group_id
            packing_items = self._run_async(self._get_packing_items_for_order(order_id))
            assert len(packing_items) == 2, f"Expected 2 packing items, got {len(packing_items)}"
            
            group_ids = [item.get('freight_group_id') for item in packing_items]
            assert all(gid is not None for gid in group_ids), "All items should have freight_group_id after second send"
            assert group_ids[0] == group_ids[1], f"Items should share same freight_group_id: {group_ids}"
            
            print(f"SUCCESS: Second item joined existing group: {group_ids[0]}")
            
        finally:
            self._run_async(self._cleanup_test_data(order_id))
    
    def test_single_item_order_no_grouping(self):
        """Single item orders should not create palette groups"""
        # Create test order with 1 item
        order_id, order_number = self._run_async(
            self._create_test_order_with_items(num_items=1, delivered_quantities=[10000])
        )
        self.test_order_id = order_id
        
        try:
            # Send single item to logistics
            response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
                "items": [{"order_id": order_id, "item_index": 0}]
            })
            assert response.status_code == 200
            
            # Check packing item - should NOT have freight_group_id (single item)
            packing_items = self._run_async(self._get_packing_items_for_order(order_id))
            assert len(packing_items) == 1
            
            # Single items should not be grouped
            group_id = packing_items[0].get('freight_group_id')
            assert group_id is None, f"Single item should not have freight_group_id, got: {group_id}"
            
            print(f"SUCCESS: Single item has no freight_group_id")
            
        finally:
            self._run_async(self._cleanup_test_data(order_id))
    
    def test_items_without_delivered_quantity_not_sent(self):
        """Items without delivered_quantity should not be sent to logistics"""
        # Create test order with 2 items, one without delivered_quantity
        order_id, order_number = self._run_async(
            self._create_test_order_with_items(num_items=2, delivered_quantities=[10000, 0])
        )
        self.test_order_id = order_id
        
        try:
            # Try to send both items
            response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
                "items": [
                    {"order_id": order_id, "item_index": 0},
                    {"order_id": order_id, "item_index": 1}
                ]
            })
            assert response.status_code == 200
            
            result = response.json()
            assert "results" in result
            
            # First item should be sent, second should have error
            results = result["results"]
            assert results[0].get("sent") == True
            assert results[1].get("error") == "No delivered quantity"
            
            # Only one packing item should be created
            packing_items = self._run_async(self._get_packing_items_for_order(order_id))
            assert len(packing_items) == 1, f"Expected 1 packing item, got {len(packing_items)}"
            
            print(f"SUCCESS: Item without delivered_quantity was rejected")
            
        finally:
            self._run_async(self._cleanup_test_data(order_id))


class TestExistingTestOrderGrouping:
    """Test using the existing TEST-GROUP-001 order"""
    
    @pytest.fixture(autouse=True)
    def setup(self):
        """Setup test - get auth token"""
        self.session = requests.Session()
        self.session.headers.update({"Content-Type": "application/json"})
        
        # Login
        response = self.session.post(f"{BASE_URL}/api/auth/login", json={
            "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
            "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")
        })
        assert response.status_code == 200, f"Login failed: {response.text}"
        token = response.json().get("access_token")
        self.session.headers.update({"Authorization": f"Bearer {token}"})
    
    def test_get_items_grouped_by_order(self):
        """GET /warehouse/incoming/items should return items that can be grouped by order_id"""
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        
        items = response.json()
        
        # Group items by order_id
        order_groups = {}
        for item in items:
            oid = item['order_id']
            if oid not in order_groups:
                order_groups[oid] = []
            order_groups[oid].append(item)
        
        # Find orders with multiple items
        multi_item_orders = {k: v for k, v in order_groups.items() if len(v) > 1}
        
        print(f"Total orders: {len(order_groups)}")
        print(f"Orders with multiple items: {len(multi_item_orders)}")
        
        for order_id, order_items in multi_item_orders.items():
            order_num = order_items[0]['order_number']
            print(f"  {order_num}: {len(order_items)} items")
            for item in order_items:
                print(f"    - {item['article_name']}: delivered={item['delivered_quantity']}, sent={item['sent_to_logistics']}")
        
        # Verify TEST-GROUP-001 exists with 3 items
        test_order_items = [i for i in items if i['order_number'] == 'TEST-GROUP-001']
        assert len(test_order_items) == 3, f"Expected 3 items for TEST-GROUP-001, got {len(test_order_items)}"
        
        print(f"SUCCESS: TEST-GROUP-001 has 3 items for grouping test")
    
    def test_send_alle_an_logistik_groups_items(self):
        """Sending all eligible items from an order should group them with same freight_group_id"""
        # Get items for TEST-GROUP-001
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        assert response.status_code == 200
        items = response.json()
        
        test_items = [i for i in items if i['order_number'] == 'TEST-GROUP-001']
        
        # Find eligible items (has delivered_quantity, not sent)
        eligible = [i for i in test_items if i['delivered_quantity'] > 0 and not i['sent_to_logistics']]
        
        if len(eligible) < 2:
            pytest.skip("Not enough eligible items for grouping test")
        
        order_id = eligible[0]['order_id']
        
        # Send all eligible items
        response = self.session.post(f"{BASE_URL}/api/warehouse/incoming/send-to-logistics", json={
            "items": [{"order_id": i['order_id'], "item_index": i['item_index']} for i in eligible]
        })
        assert response.status_code == 200
        
        result = response.json()
        sent_count = sum(1 for r in result['results'] if r.get('sent'))
        print(f"Sent {sent_count} items to logistics")
        
        # Verify items are now marked as sent
        response = self.session.get(f"{BASE_URL}/api/warehouse/incoming/items?show_all=true")
        items = response.json()
        test_items = [i for i in items if i['order_number'] == 'TEST-GROUP-001']
        
        sent_items = [i for i in test_items if i['sent_to_logistics']]
        print(f"Items now sent: {len(sent_items)}")
        
        assert len(sent_items) >= 2, "At least 2 items should be sent"
        print(f"SUCCESS: Multiple items sent to logistics")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
