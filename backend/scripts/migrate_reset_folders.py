"""
Migration: reset all folders to make them user-private.

User decided (Feb 2026) that folders in the following areas should only be
visible to the user who created them, with an optional `is_public` flag.

Choice a3: Delete ALL existing folders and clear `folder_id` on the linked
items – nothing is auto-migrated to a specific owner.
"""
import asyncio
import os
from motor.motor_asyncio import AsyncIOMotorClient


async def run():
    mongo_url = os.environ["MONGO_URL"]
    db_name = os.environ["DB_NAME"]
    client = AsyncIOMotorClient(mongo_url)
    db = client[db_name]

    folder_collections = [
        "sales_folders",       # Verkaufsanfragen
        "quote_folders",       # Verkaufsangebote
        "confirmation_folders",  # Auftragsbestätigungen (new)
        "purchase_folders",    # Einkaufsanfragen
        "order_folders",       # Einkaufsbestellungen
    ]
    item_collections_with_folder_id = [
        "sales_inquiries",
        "sales_quotes",
        "order_confirmations",
        "purchase_inquiries",
        "purchase_orders",
    ]

    totals = {"folders_deleted": 0, "items_cleared": 0}
    for coll in folder_collections:
        res = await db[coll].delete_many({})
        totals["folders_deleted"] += res.deleted_count
        print(f"  [folders] {coll}: {res.deleted_count} gelöscht")

    for coll in item_collections_with_folder_id:
        res = await db[coll].update_many(
            {"folder_id": {"$ne": None}},
            {"$set": {"folder_id": None, "folder_name": None}}
        )
        totals["items_cleared"] += res.modified_count
        print(f"  [items]   {coll}: {res.modified_count} folder_id geleert")

    print(f"\nFertig. Total {totals}")
    client.close()


if __name__ == "__main__":
    asyncio.run(run())
