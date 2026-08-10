"""
Einmal-Reparatur: Positions-Anhänge ohne `file_id` wieder an ihre Datei binden.

Kontext:
    `useSalesInquiries.handleSubmit` bildete die Anhänge über eine Feldliste ab,
    die aus der Base64-Zeit stammte — `file_id` und `display_name` fehlten darin.
    Beim Speichern einer Verkaufsanfrage blieb dadurch nur eine „tote Hülle"
    zurück: Dateiname und Größe, aber weder Referenz noch Inhalt. Die Datei lag
    korrekt in `customer_files`, die Position zeigte aber ins Leere — kein
    Download, und im Drucksachen-Tab „keinem Beleg zugeordnet". Über die
    Konvertierungen wanderten diese Hüllen in Angebot, AB, Einkaufsanfrage und
    Bestellung weiter.

    Der Auslöser ist behoben (Anhänge werden unverändert durchgereicht), und
    `relink_orphan_attachment` heilt solche Hüllen künftig beim nächsten
    Speichern automatisch. Dieses Skript zieht den Bestand einmalig nach.

Zuordnung:
    Genau ein Treffer über `(customer_id, filename, file_size)` in
    `customer_files`. Bei mehreren Kandidaten bleibt die Hülle stehen und wird
    gemeldet — lieber sichtbar kaputt als falsch verknüpft.

Idempotent:
    Anhänge mit `file_id` werden übersprungen; ein zweiter Lauf meldet 0.

Running:
    python -m backend.scripts.repair_orphan_attachment_refs --dry-run
    python -m backend.scripts.repair_orphan_attachment_refs
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from routes.helpers.attachments import relink_orphan_attachment  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

COLLECTIONS = [
    ("sales_inquiries", "inquiry_number"),
    ("sales_quotes", "quote_number"),
    ("order_confirmations", "confirmation_number"),
    ("purchase_inquiries", "inquiry_number"),
    ("purchase_orders", "order_number"),
]


async def repair_collection(db, collection, label_field, dry_run):
    healed = unresolved = docs_touched = 0

    async for doc in db[collection].find({"items.attachments.0": {"$exists": True}}, {"_id": 0}):
        items = doc.get("items") or []
        changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            customer_id = item.get("source_customer_id") or doc.get("customer_id")
            for att in item.get("attachments") or []:
                if not isinstance(att, dict):
                    continue
                if att.get("file_id") or att.get("file_data") or att.get("data"):
                    continue
                if await relink_orphan_attachment(db, att, customer_id):
                    print(f"    {doc.get(label_field)} Pos{item.get('position_number')}: "
                          f"{att.get('filename')} -> {att['file_id'][:8]}…")
                    healed += 1
                    changed = True
                else:
                    print(f"    {doc.get(label_field)} Pos{item.get('position_number')}: "
                          f"{att.get('filename')} -> nicht eindeutig, bleibt stehen")
                    unresolved += 1

        if changed:
            docs_touched += 1
            if not dry_run:
                await db[collection].update_one({"id": doc["id"]}, {"$set": {"items": items}})

    return docs_touched, healed, unresolved


async def main(dry_run):
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    print(f"Datenbank: {DB_NAME}" + ("  [DRY RUN — es wird nichts geschrieben]" if dry_run else ""))

    t_docs = t_healed = t_unresolved = 0
    for collection, label_field in COLLECTIONS:
        print(f"  {collection}:")
        docs, healed, unresolved = await repair_collection(db, collection, label_field, dry_run)
        if healed == 0 and unresolved == 0:
            print("    nichts zu reparieren")
        t_docs += docs
        t_healed += healed
        t_unresolved += unresolved

    print("-" * 64)
    print(f"  Belege geändert: {t_docs}  |  geheilt: {t_healed}  |  offen: {t_unresolved}")
    if t_unresolved:
        print("  Offene Hüllen haben mehrere oder keine Kandidaten — bitte manuell prüfen.")
    client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nichts schreiben")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run))
