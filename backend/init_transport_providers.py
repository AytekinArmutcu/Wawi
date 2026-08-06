#!/usr/bin/env python3
"""
Initialize default German transport providers in the database
"""

import asyncio
import os
from motor.motor_asyncio import AsyncIOMotorClient
from datetime import datetime, timezone
import uuid

# Load environment
from dotenv import load_dotenv
load_dotenv()

async def init_transport_providers():
    """Initialize default transport providers"""
    
    # MongoDB connection
    mongo_url = os.environ['MONGO_URL']
    client = AsyncIOMotorClient(mongo_url)
    db = client[os.environ['DB_NAME']]
    
    # Check if providers already exist
    existing_count = await db.transport_providers.count_documents({})
    if existing_count > 0:
        print(f"Transport providers already exist ({existing_count} found). Skipping initialization.")
        return
    
    # Default German transport providers
    providers = [
        {
            "id": str(uuid.uuid4()),
            "name": "DHL",
            "code": "DHL",
            "base_cost": 4.99,
            "cost_per_kg": 0.50,
            "cost_per_km": 0.02,
            "max_weight": 31.5,
            "max_dimensions": {"length": 120, "width": 60, "height": 60},
            "delivery_time_days": 1,
            "is_active": True,
            "api_credentials": None,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "DPD",
            "code": "DPD",
            "base_cost": 5.49,
            "cost_per_kg": 0.45,
            "cost_per_km": 0.018,
            "max_weight": 31.5,
            "max_dimensions": {"length": 175, "width": 60, "height": 60},
            "delivery_time_days": 1,
            "is_active": True,
            "api_credentials": None,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "UPS",
            "code": "UPS",
            "base_cost": 6.99,
            "cost_per_kg": 0.55,
            "cost_per_km": 0.025,
            "max_weight": 30.0,
            "max_dimensions": {"length": 108, "width": 70, "height": 70},
            "delivery_time_days": 1,
            "is_active": True,
            "api_credentials": None,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "Hermes",
            "code": "HERMES",
            "base_cost": 3.99,
            "cost_per_kg": 0.40,
            "cost_per_km": 0.015,
            "max_weight": 25.0,
            "max_dimensions": {"length": 120, "width": 60, "height": 60},
            "delivery_time_days": 2,
            "is_active": True,
            "api_credentials": None,
            "created_at": datetime.now(timezone.utc)
        },
        {
            "id": str(uuid.uuid4()),
            "name": "GLS",
            "code": "GLS",
            "base_cost": 4.49,
            "cost_per_kg": 0.42,
            "cost_per_km": 0.016,
            "max_weight": 31.5,
            "max_dimensions": {"length": 150, "width": 80, "height": 80},
            "delivery_time_days": 1,
            "is_active": True,
            "api_credentials": None,
            "created_at": datetime.now(timezone.utc)
        }
    ]
    
    # Insert providers
    result = await db.transport_providers.insert_many(providers)
    print(f"Successfully initialized {len(result.inserted_ids)} transport providers:")
    for provider in providers:
        print(f"  - {provider['name']} ({provider['code']})")
    
    client.close()

if __name__ == "__main__":
    asyncio.run(init_transport_providers())