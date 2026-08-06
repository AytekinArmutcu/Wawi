"""Migration: delivered_quantity → deliveries[].

Konvertiert vorhandene Positionen mit gesetzter `delivered_quantity` in einen
einzelnen Teillieferungs-Eintrag im neuen `deliveries`-Array.

Idempotent: Positionen, die bereits ein `deliveries`-Array haben (auch leer),
werden übersprungen. Sonst wird EINE Teillieferung angelegt mit
- id: neue UUID
- quantity: der bisherigen delivered_quantity
- delivered_date: order.updated_at oder heute (ISO date)
- notes: "Migriert aus Legacy-delivered_quantity"
- created_by/created_at

Aufruf:
    python -m backend.scripts.migrate_deliveries
"""
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone, date

# Ensure backend package importable
_BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from motor.motor_asyncio import AsyncIOMotorClient  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(_BACKEND_DIR, ".env"))


async def run():
    mongo_url = os.environ["MONGO_URL"]
    db_name = os.environ["DB_NAME"]
    client = AsyncIOMotorClient(mongo_url)
    db = client[db_name]

    total_orders = 0
    total_items_migrated = 0
    total_skipped = 0

    async for order in db.purchase_orders.find({}):
        total_orders += 1
        items = order.get("items") or []
        changed = False
        for it in items:
            has_deliveries = "deliveries" in it and isinstance(it.get("deliveries"), list)
            legacy_qty = it.get("delivered_quantity")
            if has_deliveries:
                total_skipped += 1
                continue
            if not legacy_qty or int(legacy_qty) <= 0:
                # Auch für unbeliefert: `deliveries` als leeres Array setzen -> saubere Daten
                it["deliveries"] = []
                changed = True
                continue
            # Datum aus updated_at oder created_at der Bestellung ableiten
            date_src = order.get("updated_at") or order.get("created_at")
            iso_date = str(date_src)[:10] if date_src else date.today().isoformat()
            entry = {
                "id": str(uuid.uuid4()),
                "quantity": int(legacy_qty),
                "delivered_date": iso_date,
                "notes": "Migriert aus Legacy-delivered_quantity",
                "created_at": datetime.now(timezone.utc).isoformat(),
                "created_by": "migration_script",
            }
            it["deliveries"] = [entry]
            total_items_migrated += 1
            changed = True

        if changed:
            await db.purchase_orders.update_one(
                {"id": order["id"]},
                {"$set": {"items": items}},
            )

    print(f"Orders scanned:         {total_orders}")
    print(f"Items migrated:         {total_items_migrated}")
    print(f"Items skipped (bereits deliveries): {total_skipped}")


if __name__ == "__main__":
    asyncio.run(run())
