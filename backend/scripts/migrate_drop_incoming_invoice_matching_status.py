"""
One-off migration: `matching_status` aus den Eingangsrechnungen entfernen.

Context:
    Der Positionsabgleich der Eingangsrechnung (Rechnungspositionen gegen
    Bestellpositionen und Wareneingang) wurde auf Wunsch entfernt — samt
    Endpunkt `GET /api/incoming-invoices/{id}/matching`, der als einziger
    das Feld `matching_status` geschrieben hat, und der Statusanzeige im
    Buchhaltungs-Tab, die es als einzige gelesen hat.

    In bereits gespeicherten Dokumenten bleibt das Feld sonst als toter
    Wert stehen und legt beim nächsten Blick in die Collection eine
    Funktion nahe, die es nicht mehr gibt.

This migration:
    1) Meldet, wie viele Eingangsrechnungen das Feld noch tragen.
    2) Entfernt es per `$unset`.

Idempotent: Der `$exists`-Filter findet beim zweiten Lauf nichts mehr.

Running:
    python -m backend.scripts.migrate_drop_incoming_invoice_matching_status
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


async def main() -> None:
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    query = {"matching_status": {"$exists": True}}
    count = await db.incoming_invoices.count_documents(query)
    if not count:
        print("Fertig: keine Eingangsrechnung trägt noch `matching_status`.")
        client.close()
        return

    result = await db.incoming_invoices.update_many(query, {"$unset": {"matching_status": ""}})
    print(f"Fertig: `matching_status` bei {result.modified_count} von {count} Eingangsrechnungen entfernt.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
