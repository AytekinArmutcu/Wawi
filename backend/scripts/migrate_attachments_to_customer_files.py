"""
One-off migration: Positions-Anhänge in die zentrale Kundendatei-Ablage überführen.

Kontext:
    Anhänge lagen bisher als Base64 direkt in `items[].attachments[].file_data`
    des jeweiligen Belegs. Das hat drei Probleme: das 16-MB-BSON-Limit gilt pro
    Beleg (bei der Einkaufsanfrage gab es gar kein Größenlimit), jede
    Konvertierung dupliziert den kompletten Blob, und Listen-Endpunkte laden bei
    jedem Aufruf sämtliche Dateien mit.

    Jetzt liegt jede Datei genau einmal in `customer_files`; die Position trägt
    nur noch eine Referenz (`file_id`). Dadurch sind die Dateien außerdem unter
    Stammdaten → Kunden → Drucksachen auffindbar und durchsuchbar.

Diese Migration:
    1) Läuft über alle fünf Beleg-Collections und schreibt jeden Inline-Anhang
       nach `customer_files` um (dieselbe Logik wie zur Laufzeit,
       `routes.helpers.attachments.adopt_inline_attachments`).
    2) Dedupliziert über sha256(file_data) + customer_id — eine Datei, die
       VA → Angebot → Bestellung durchlaufen hat, landet einmal in der Ablage
       und alle drei Fundstellen teilen sich eine `file_id`.
    3) Legt die Indizes auf `customer_files` an.

Idempotent:
    Anhänge mit `file_id` und ohne `file_data` werden übersprungen; ein zweiter
    Lauf findet über den `$exists`-Filter keine Dokumente mehr. Der Content-Hash
    verhindert Duplikate auch nach einem Teilabbruch.

Reihenfolge:
    Erst den neuen Code deployen, dann migrieren. Vorher migrieren würde die
    Downloads im alten Frontend brechen (dort fehlt der `file_id`-Pfad).
    Ein `mongodump` der fünf Collections vor dem Lauf ist dringend empfohlen —
    die Datenbank enthält Echtdaten.

Running:
    python -m backend.scripts.migrate_attachments_to_customer_files --dry-run
    python -m backend.scripts.migrate_attachments_to_customer_files
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from routes.helpers.attachments import adopt_inline_attachments  # noqa: E402

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

# Beleg-Collections mit Positions-Anhängen. `production_plan` fehlt bewusst:
# dort werden keine Anhänge gespeichert (nur lesend angezeigt).
COLLECTIONS = [
    "sales_inquiries",
    "sales_quotes",
    "order_confirmations",
    "purchase_inquiries",
    "purchase_orders",
]

# `$exists` trifft auch Anhänge mit `file_data: null` — die schreibt Pydantic seit
# der Umstellung bei jedem Speichern mit. Sie kosten einen Scan, werden von
# `adopt_inline_attachments` aber korrekt übersprungen (falsy = nichts zu tun).
INLINE_FILTER = {"items.attachments.file_data": {"$exists": True}}


def _item_customer_id(item: dict):
    """Sammelbestellung: die Position gehört ihrem Herkunftskunden."""
    return item.get("source_customer_id")


async def migrate_collection(db, collection: str, dry_run: bool) -> dict:
    stats = {
        "docs_scanned": 0,
        "docs_updated": 0,
        "attachments_migrated": 0,
        "skipped_no_customer": 0,
    }

    # Cursor statt to_list — die Dokumente tragen noch die Blobs.
    cursor = db[collection].find(INLINE_FILTER, {"_id": 0})
    async for doc in cursor:
        stats["docs_scanned"] += 1
        items = doc.get("items") or []
        customer_id = doc.get("customer_id")

        # Anhänge zählen, die ohne auflösbaren Kunden liegen bleiben.
        for item in items:
            if not isinstance(item, dict):
                continue
            target = (_item_customer_id(item) or customer_id) if collection == "purchase_orders" else customer_id
            if target:
                continue
            for att in item.get("attachments") or []:
                if isinstance(att, dict) and not att.get("file_id") and (att.get("file_data") or att.get("data")):
                    stats["skipped_no_customer"] += 1

        if dry_run:
            # Trockenlauf: nur zählen, nichts schreiben.
            for item in items:
                if not isinstance(item, dict):
                    continue
                target = (_item_customer_id(item) or customer_id) if collection == "purchase_orders" else customer_id
                if not target:
                    continue
                for att in item.get("attachments") or []:
                    if isinstance(att, dict) and not att.get("file_id") and (att.get("file_data") or att.get("data")):
                        stats["attachments_migrated"] += 1
            continue

        adopted = await adopt_inline_attachments(
            db, items, customer_id,
            item_customer_id=_item_customer_id if collection == "purchase_orders" else None,
        )
        if adopted:
            await db[collection].update_one({"id": doc["id"]}, {"$set": {"items": items}})
            stats["attachments_migrated"] += adopted
            stats["docs_updated"] += 1

    return stats


async def main(dry_run: bool):
    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    print(f"Datenbank: {DB_NAME}" + ("  [DRY RUN — es wird nichts geschrieben]" if dry_run else ""))

    if not dry_run:
        await db.customer_files.create_index("customer_id")
        await db.customer_files.create_index([("customer_id", 1), ("content_hash", 1)])
        print("Indizes auf `customer_files` sichergestellt.")

    files_before = await db.customer_files.count_documents({})
    totals = {"docs_scanned": 0, "docs_updated": 0, "attachments_migrated": 0, "skipped_no_customer": 0}

    for collection in COLLECTIONS:
        stats = await migrate_collection(db, collection, dry_run)
        for key, value in stats.items():
            totals[key] += value
        print(
            f"  {collection:22s} "
            f"geprüft={stats['docs_scanned']:4d}  "
            f"aktualisiert={stats['docs_updated']:4d}  "
            f"Anhänge={stats['attachments_migrated']:4d}  "
            f"ohne Kunde={stats['skipped_no_customer']:3d}"
        )

    files_after = await db.customer_files.count_documents({})
    print("-" * 78)
    print(
        f"  {'GESAMT':22s} "
        f"geprüft={totals['docs_scanned']:4d}  "
        f"aktualisiert={totals['docs_updated']:4d}  "
        f"Anhänge={totals['attachments_migrated']:4d}  "
        f"ohne Kunde={totals['skipped_no_customer']:3d}"
    )
    if dry_run:
        print(f"  customer_files: {files_before} (unverändert — Trockenlauf)")
    else:
        created = files_after - files_before
        deduped = totals["attachments_migrated"] - created
        print(f"  customer_files: {files_before} -> {files_after} "
              f"(neu={max(created, 0)}, dedupliziert={max(deduped, 0)})")
    if totals["skipped_no_customer"]:
        print("  Hinweis: Anhänge ohne auflösbaren Kunden bleiben inline liegen "
              "und sind weiterhin über den Reader-Fallback herunterladbar.")

    client.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Nur zählen, nichts schreiben")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run))
