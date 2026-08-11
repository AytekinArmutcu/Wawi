"""
One-off migration: drop the legacy `stock` / `stock_movements` collections.

Context:
    Diese beiden Collections stammen aus einem frühen Bestandsansatz auf
    Artikel-/Varianten-Ebene. Sie hatten nie eine UI-Anbindung: `stock`-Sätze
    wurden beim Anlegen von Artikeln/Varianten mit `quantity=0` geschrieben und
    danach nie wieder verändert; `stock_movements` blieb komplett leer, weil der
    einzige schreibende Endpunkt (`POST /api/stock/movement`) von keinem Client
    aufgerufen wurde.

    Der reale Lagerbestand läuft über die `packing_items` des Lager-Kunden
    (`customers.is_internal_warehouse`), siehe
    `services/logistics_service.py::get_internal_warehouse_stock`.

    Mit dem Entfernen der Routen/Modelle werden die Collections zu reinem
    Ballast – inklusive des Unique-Index `{article_id, variant_id}`, der bei
    jedem Artikel-Insert mitgepflegt werden musste.

This migration:
    1) Meldet, wie viele Dokumente in den beiden Collections liegen.
    2) Droppt beide Collections, sofern vorhanden.

Idempotent: Ein zweiter Lauf findet nichts mehr vor und endet ohne Änderung.

Running:
    python -m backend.scripts.migrate_drop_legacy_stock_collections
"""
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

LEGACY_COLLECTIONS = ["stock", "stock_movements"]


async def main() -> None:
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    existing = set(await db.list_collection_names())
    dropped = []

    for name in LEGACY_COLLECTIONS:
        if name not in existing:
            print(f"  {name}: nicht vorhanden – nichts zu tun")
            continue
        count = await db[name].count_documents({})
        await db[name].drop()
        dropped.append(name)
        print(f"  {name}: gedroppt ({count} Dokumente entfernt)")

    if dropped:
        print(f"\nFertig: {len(dropped)} Collection(s) entfernt ({', '.join(dropped)}).")
    else:
        print("\nFertig: keine Änderung nötig.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
