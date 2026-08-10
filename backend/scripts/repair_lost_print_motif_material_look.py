"""
Einmal-Reparatur: verlorene `print_motif` / `material_look` aus der Verkaufsanfrage
zurückschreiben.

Kontext:
    `PUT /purchase-inquiries/{id}` ersetzt `items` als Ganzes. Die Bearbeiten-Maske
    (`PurchaseInquiryDetailPage.saveInquiry`) schickte eine explizite Feldliste, in
    der `print_motif` und `material_look` fehlten — beide Felder verschwanden damit
    beim ersten Speichern still aus der Einkaufsanfrage und fehlten anschließend in
    jedem daraus erzeugten Angebot.

    Die Verkaufsanfrage führt die Spezifikation und ist unbeschädigt geblieben (der
    Rück-Sync übernimmt nur mitgeschickte Felder), sie ist daher die Quelle für die
    Reparatur.

    Der Auslöser ist behoben: die Whitelist im Frontend ist vollständig, und
    `preserve_omitted_item_fields` im Backend verhindert, dass ein weggelassenes
    Spezifikationsfeld überhaupt noch gelöscht werden kann.

Reparaturweg:
    purchase_inquiries.sales_inquiry_id -> sales_inquiries  (Zuordnung: position_number)
    sales_quotes.inquiry_id             -> sales_inquiries  (Zuordnung: position_number)

Idempotent:
    Geschrieben wird nur, wenn das Feld fehlt oder leer ist UND die Verkaufsanfrage
    einen Wert hat. Ein zweiter Lauf meldet 0 Änderungen.

Running:
    python -m backend.scripts.repair_lost_print_motif_material_look --dry-run
    python -m backend.scripts.repair_lost_print_motif_material_look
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

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

FIELDS = ("print_motif", "material_look")

# (Collection, Feld mit der Referenz auf die Verkaufsanfrage, Anzeigefeld)
TARGETS = [
    ("purchase_inquiries", "sales_inquiry_id", "inquiry_number"),
    ("sales_quotes", "inquiry_id", "quote_number"),
]


async def repair_collection(db, collection, link_field, label_field, dry_run):
    repaired = 0
    docs_touched = 0

    async for doc in db[collection].find({link_field: {"$ne": None}}, {"_id": 0}):
        source_id = doc.get(link_field)
        if not source_id:
            continue
        source = await db.sales_inquiries.find_one(
            {"id": source_id}, {"_id": 0, "items": 1}
        )
        if not source:
            continue

        by_pos = {
            it.get("position_number"): it
            for it in source.get("items", []) or []
            if isinstance(it, dict)
        }

        items = doc.get("items") or []
        changed = False
        for item in items:
            if not isinstance(item, dict):
                continue
            src = by_pos.get(item.get("position_number"))
            if not src:
                continue
            for field in FIELDS:
                if item.get(field):
                    continue  # schon gesetzt — nicht anfassen
                value = src.get(field)
                if not value:
                    continue  # Verkaufsanfrage hat selbst keinen Wert
                print(f"    {doc.get(label_field)} Pos{item.get('position_number')}: "
                      f"{field} = {value!r}")
                item[field] = value
                repaired += 1
                changed = True

        if changed:
            docs_touched += 1
            if not dry_run:
                await db[collection].update_one({"id": doc["id"]}, {"$set": {"items": items}})

    return docs_touched, repaired


async def main(dry_run):
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]
    print(f"Datenbank: {DB_NAME}" + ("  [DRY RUN — es wird nichts geschrieben]" if dry_run else ""))

    total_docs = total_fields = 0
    for collection, link_field, label_field in TARGETS:
        print(f"  {collection}:")
        docs, fields = await repair_collection(db, collection, link_field, label_field, dry_run)
        if fields == 0:
            print("    nichts zu reparieren")
        total_docs += docs
        total_fields += fields

    print("-" * 60)
    print(f"  Belege geändert: {total_docs}  |  Felder gesetzt: {total_fields}")
    client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Nur anzeigen, nichts schreiben")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run))
