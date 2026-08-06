"""
Test data setup for JETZT VERPACKEN badge testing.
Creates packing items with different delivery weeks to test the feature.
"""
import os
from pymongo import MongoClient
from datetime import datetime, timezone
import uuid

# MongoDB connection
MONGO_URL = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
DB_NAME = os.environ.get('DB_NAME', 'purchase-sales-sync-business_central')

client = MongoClient(MONGO_URL)
db = client[DB_NAME]

# Current date is March 30, 2026 -> ISO week 14, next week = 15
CURRENT_WEEK = 14
NEXT_WEEK = 15
FUTURE_WEEK = 20
CURRENT_YEAR = 2026

# Test data prefix for cleanup
TEST_PREFIX = "TEST_PACK_NOW_"

def cleanup_test_data():
    """Remove all test data created by this script"""
    result = db.packing_items.delete_many({
        "customer_number": {"$regex": f"^{TEST_PREFIX}"}
    })
    print(f"Cleaned up {result.deleted_count} test packing items")

def create_test_packing_items():
    """Create test packing items for JETZT VERPACKEN badge testing"""
    
    # Generate unique IDs
    item1_id = str(uuid.uuid4())
    item2_id = str(uuid.uuid4())
    item3_id = str(uuid.uuid4())
    item4_id = str(uuid.uuid4())
    item5_id = str(uuid.uuid4())
    freight_group_id = str(uuid.uuid4())
    
    test_items = [
        # Item 1: KW15 (next week), NOT urgent -> should show green "JETZT VERPACKEN" badge
        {
            "id": item1_id,
            "customer_name": "Test Kunde Grün",
            "customer_number": f"{TEST_PREFIX}001",
            "article_name": "Test Artikel KW15 Normal",
            "order_number": f"{TEST_PREFIX}ORDER-001",
            "delivery_week_ab": NEXT_WEEK,
            "delivery_year_ab": CURRENT_YEAR,
            "quantity_production": 100,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": False,
            "is_anonymous": False,
            "freight_group_id": None,
            "created_at": datetime.now(timezone.utc)
        },
        # Item 2: KW15 (next week) + is_urgent=True -> should show ONLY red "EILIG" badge (no green)
        {
            "id": item2_id,
            "customer_name": "Test Kunde Eilig",
            "customer_number": f"{TEST_PREFIX}002",
            "article_name": "Test Artikel KW15 Eilig",
            "order_number": f"{TEST_PREFIX}ORDER-002",
            "delivery_week_ab": NEXT_WEEK,
            "delivery_year_ab": CURRENT_YEAR,
            "quantity_production": 50,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": True,
            "is_anonymous": False,
            "freight_group_id": None,
            "created_at": datetime.now(timezone.utc)
        },
        # Item 3: KW20 (future week) -> no special badge, no green background
        {
            "id": item3_id,
            "customer_name": "Test Kunde Zukunft",
            "customer_number": f"{TEST_PREFIX}003",
            "article_name": "Test Artikel KW20 Normal",
            "order_number": f"{TEST_PREFIX}ORDER-003",
            "delivery_week_ab": FUTURE_WEEK,
            "delivery_year_ab": CURRENT_YEAR,
            "quantity_production": 75,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": False,
            "is_anonymous": False,
            "freight_group_id": None,
            "created_at": datetime.now(timezone.utc)
        },
        # Item 4: KW15 in palette group -> group should have green border
        {
            "id": item4_id,
            "customer_name": "Test Palette Grün 1",
            "customer_number": f"{TEST_PREFIX}004",
            "article_name": "Test Palette Item 1",
            "order_number": f"{TEST_PREFIX}ORDER-004",
            "delivery_week_ab": NEXT_WEEK,
            "delivery_year_ab": CURRENT_YEAR,
            "quantity_production": 30,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": False,
            "is_anonymous": False,
            "freight_group_id": freight_group_id,
            "created_at": datetime.now(timezone.utc)
        },
        # Item 5: KW15 in same palette group -> group should have green border
        {
            "id": item5_id,
            "customer_name": "Test Palette Grün 2",
            "customer_number": f"{TEST_PREFIX}005",
            "article_name": "Test Palette Item 2",
            "order_number": f"{TEST_PREFIX}ORDER-005",
            "delivery_week_ab": NEXT_WEEK,
            "delivery_year_ab": CURRENT_YEAR,
            "quantity_production": 40,
            "quantity_packed": 0,
            "status": "offen",
            "is_urgent": False,
            "is_anonymous": False,
            "freight_group_id": freight_group_id,
            "created_at": datetime.now(timezone.utc)
        }
    ]
    
    # Insert test items
    result = db.packing_items.insert_many(test_items)
    print(f"Created {len(result.inserted_ids)} test packing items")
    
    return {
        "item1_id": item1_id,  # KW15 normal -> green badge
        "item2_id": item2_id,  # KW15 urgent -> red badge only
        "item3_id": item3_id,  # KW20 -> no badge
        "item4_id": item4_id,  # KW15 palette group
        "item5_id": item5_id,  # KW15 palette group
        "freight_group_id": freight_group_id
    }

if __name__ == "__main__":
    print("Setting up test data for JETZT VERPACKEN badge testing...")
    cleanup_test_data()
    ids = create_test_packing_items()
    print(f"Test item IDs: {ids}")
    print("Done!")
