"""
One-off migration: Lagerartikel-Stammsätze aus dem vorhandenen Lagerbestand.

Context:
    Seit 2026-08-16 ist Lagerware ein eigener Stammsatz (`stock_articles`) mit
    Festpreis und Mindestbestand. Der Bestand selbst bleibt abgeleitet — er sind
    die `packing_items` des Lager-Kunden (CLAUDE.md §5.5a).

    Ware, die vor der Umstellung ins Lager gewandert ist (Restposten-Split,
    Bestellung auf den Lager-Kunden), hat noch keinen Stammsatz und stünde im
    Lagerbestand-Tab als „nicht gepflegt". Dieses Skript legt dafür je
    Produkt/Artikel einen Satz an — **inaktiv und ohne Preis**, denn beides ist
    eine kaufmännische Entscheidung, die niemand raten darf. Wer die Ware
    tatsächlich als Lagerware führen will, trägt Preis und Mindestbestand nach
    und setzt sie aktiv.

This migration:
    1) Legt den Partial-Unique-Index auf (article_id, variant_id) an.
    2) Erzeugt fehlende Stammsätze aus dem aktuellen Bestand.

    Bereits vorhandene Sätze bleiben unangetastet, es wird nie etwas entfernt
    oder überschrieben — ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_stock_articles --dry-run
    python -m backend.scripts.migrate_stock_articles
"""
import argparse
import asyncio
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]

# Zählweise wie im Lagerbestand: `versendet` ist Historie, kein Bestand.
STOCK_STATUSES = ("offen", "in_verpackung", "fertig")


def leer_als_null(feld):
    """Fehlend, `null` und `""` als ein Gruppenschlüssel — wie
    `logistics_service.leer_als_null` im Lagerbestand."""
    return {"$cond": [{"$eq": [{"$ifNull": ["$" + feld, ""]}, ""]}, None, "$" + feld]}


async def ensure_index(db, dry_run: bool) -> None:
    """Ein Stammsatz je Ware. Partial, weil `variant_id` None sein darf und ein
    normaler Unique-Index dann nur einen einzigen None-Satz zuließe."""
    if dry_run:
        print("  (Probelauf: Index würde angelegt)")
        return
    await db.stock_articles.create_index(
        [("article_id", 1), ("variant_id", 1)],
        unique=True,
        name="stock_article_key",
    )
    print("  Index stock_article_key sichergestellt")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    if args.dry_run:
        print("Probelauf — es wird nichts geschrieben.\n")

    await ensure_index(db, args.dry_run)

    warehouse = await db.customers.find_one({"is_internal_warehouse": True}, {"_id": 0, "id": 1})
    if not warehouse:
        print("Kein Lager-Kunde vorhanden — nichts zu migrieren.")
        client.close()
        return

    # Vorhandene Ware im Lager, gruppiert wie im Lagerbestand-Tab.
    rows = await db.packing_items.aggregate([
        {"$match": {
            "customer_id": warehouse["id"],
            "status": {"$in": list(STOCK_STATUSES)},
        }},
        {"$group": {
            # Ohne die Angleichung ergäbe dieselbe Ware zwei Gruppen, und der
            # zweite Stammsatz scheiterte am Unique-Index.
            "_id": {"article_id": leer_als_null("article_id"),
                    "variant_id": leer_als_null("variant_id")},
            "article_name": {"$first": "$article_name"},
            "variant_number": {"$first": "$variant_number"},
            "quantity": {"$sum": "$quantity_production"},
        }},
    ]).to_list(5000)

    existing = await db.stock_articles.find(
        {}, {"_id": 0, "article_id": 1, "variant_id": 1}
    ).to_list(5000)
    known = {(e.get("article_id"), e.get("variant_id") or None) for e in existing}

    now = datetime.now(timezone.utc)
    created = 0
    for row in rows:
        article_id = row["_id"].get("article_id")
        if not article_id:
            continue  # Position ohne Produkt — nicht zuzuordnen
        variant_id = row["_id"].get("variant_id") or None
        if (article_id, variant_id) in known:
            continue

        label = row.get("article_name") or article_id
        print(f"  + {label} ({row.get('variant_number') or 'ohne Artikel'}): "
              f"{row['quantity']} Stk. im Bestand")
        if not args.dry_run:
            await db.stock_articles.insert_one({
                "id": str(uuid.uuid4()),
                "article_id": article_id,
                "article_name": row.get("article_name"),
                "variant_id": variant_id,
                "variant_number": row.get("variant_number"),
                "price_per_1000": None,
                "purchase_price_per_1000": None,
                "min_stock": 0,
                "supplier_id": None,
                "supplier_name": None,
                # Bewusst inaktiv: erst wenn jemand Preis und Mindestbestand
                # gepflegt hat, ist es wirklich eine Lagerware.
                "is_active": False,
                "notes": "Automatisch aus dem vorhandenen Lagerbestand angelegt.",
                "created_by": None,
                "created_at": now,
                "updated_at": None,
            })
        known.add((article_id, variant_id))
        created += 1

    if created == 0:
        print("  nichts zu tun — jede Ware im Lager hat bereits einen Stammsatz")
    else:
        verb = "wären anzulegen" if args.dry_run else "angelegt"
        print(f"\nFertig: {created} Lagerartikel {verb} (inaktiv, ohne Preis).")
        print("Preis und Mindestbestand bitte unter Logistik → Lagerbestand nachtragen.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
