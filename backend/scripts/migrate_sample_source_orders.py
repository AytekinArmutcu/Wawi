"""
One-off migration: Bestellnummern an den Musterartikeln nachziehen.

Context:
    Das Musterlager lässt sich seit 2026-08-14 nach der Bestellung filtern, aus
    der ein Muster stammt. Die Nummer stand bisher nur an den Bewegungen
    (`sample_movements.source_order_number`); am Muster selbst gab es sie nicht,
    weil ein Eintrag über mehrere Wareneingänge zusammenwachsen kann.

    `services/sample_service.book_sample_in` pflegt `source_order_numbers` jetzt
    bei jeder Zubuchung. Dieses Skript füllt das Feld für die Muster, die vorher
    entstanden sind.

This migration:
    1) Sammelt je Muster die Bestellnummern aus `sample_movements`.
    2) Ergänzt fehlende Nummern am Musterartikel (Reihenfolge: älteste zuerst).

    Bereits vorhandene Nummern bleiben unangetastet, es wird nie etwas entfernt
    — ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_sample_source_orders --dry-run
    python -m backend.scripts.migrate_sample_source_orders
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

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    if args.dry_run:
        print("Probelauf — es wird nichts geschrieben.\n")

    # Bestellnummern je Muster, älteste Buchung zuerst
    by_sample: dict[str, list[str]] = {}
    cursor = db.sample_movements.find(
        {"source_order_number": {"$nin": [None, ""]}},
        {"_id": 0, "sample_id": 1, "source_order_number": 1},
    ).sort("created_at", 1)
    async for movement in cursor:
        numbers = by_sample.setdefault(movement["sample_id"], [])
        number = movement["source_order_number"]
        if number not in numbers:
            numbers.append(number)

    samples = await db.sample_articles.find(
        {}, {"_id": 0, "id": 1, "article_name": 1, "source_order_numbers": 1}
    ).to_list(10000)

    updated = 0
    for sample in samples:
        existing = sample.get("source_order_numbers") or []
        missing = [n for n in by_sample.get(sample["id"], []) if n not in existing]
        if not missing:
            continue
        merged = existing + missing
        label = sample.get("article_name") or sample["id"]
        print(f"  {label}: + {', '.join(missing)}")
        if not args.dry_run:
            await db.sample_articles.update_one(
                {"id": sample["id"]}, {"$set": {"source_order_numbers": merged}}
            )
        updated += 1

    if updated == 0:
        print("  nichts zu tun — alle Muster tragen ihre Bestellnummern")
    else:
        verb = "wären zu ergänzen" if args.dry_run else "ergänzt"
        print(f"\nFertig: {updated} Muster {verb}.")

    without_movement = [
        s for s in samples
        if not (s.get("source_order_numbers") or []) and s["id"] not in by_sample
    ]
    if without_movement:
        print(f"Hinweis: {len(without_movement)} Muster haben keine Bewegung mit "
              f"Bestellnummer — sie bleiben ohne Zuordnung.")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
