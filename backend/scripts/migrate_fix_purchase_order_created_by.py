"""Migration: purchase_orders.created_by von E-Mail auf user.id normalisieren.

Hintergrund: Nachproduktions-Bestellungen aus dem Wareneingang
(`POST /warehouse/incoming/reorder`) schrieben `created_by` als E-Mail-Adresse,
während alle anderen Erzeuger die `user.id` speichern. Dadurch liefen der
Ersteller-Filter und die Vertreter-Anzeige in der Bestellliste ins Leere.

Diese Migration ersetzt alle `created_by`-Werte, die wie eine E-Mail aussehen
und zu einem bekannten User gehören, durch dessen `id`.

Idempotent: Bereits normalisierte Werte (User-IDs) werden nicht angefasst.
E-Mails ohne passenden User bleiben unverändert und werden am Ende gemeldet.

Aufruf:
    python -m backend.scripts.migrate_fix_purchase_order_created_by
    (oder aus /backend heraus: python scripts/migrate_fix_purchase_order_created_by.py)
"""
import asyncio
import os
import sys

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

    # E-Mail (lowercase) -> user.id
    email_to_id = {}
    known_ids = set()
    async for user in db.users.find({}, {"_id": 0, "id": 1, "email": 1}):
        uid = user.get("id")
        if not uid:
            continue
        known_ids.add(uid)
        email = (user.get("email") or "").strip().lower()
        if email:
            email_to_id[email] = uid

    scanned = 0
    migrated = 0
    already_ok = 0
    unresolved = {}

    async for order in db.purchase_orders.find({}, {"_id": 0, "id": 1, "order_number": 1, "created_by": 1}):
        scanned += 1
        created_by = order.get("created_by")
        if not created_by or not isinstance(created_by, str):
            continue

        if created_by in known_ids:
            already_ok += 1
            continue

        if "@" not in created_by:
            # Weder bekannte ID noch E-Mail -> unangetastet lassen, aber melden
            unresolved.setdefault(created_by, 0)
            unresolved[created_by] += 1
            continue

        user_id = email_to_id.get(created_by.strip().lower())
        if not user_id:
            unresolved.setdefault(created_by, 0)
            unresolved[created_by] += 1
            continue

        await db.purchase_orders.update_one(
            {"id": order["id"]},
            {"$set": {"created_by": user_id}},
        )
        migrated += 1
        print(f"  {order.get('order_number')}: {created_by} -> {user_id}")

    print()
    print(f"Bestellungen geprüft:            {scanned}")
    print(f"created_by migriert (E-Mail→ID): {migrated}")
    print(f"bereits korrekte User-ID:        {already_ok}")
    if unresolved:
        print(f"nicht auflösbar ({len(unresolved)} verschiedene Werte, unverändert gelassen):")
        for value, count in sorted(unresolved.items(), key=lambda kv: -kv[1]):
            print(f"  {value!r}: {count}x")
    else:
        print("nicht auflösbar:                 0")

    client.close()


if __name__ == "__main__":
    asyncio.run(run())
