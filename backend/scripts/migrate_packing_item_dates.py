"""
One-off migration: `created_at` der Verpackungs-Positionen als echtes Datum.

Context:
    Der Lagerbestand sind die `packing_items` des Lager-Kunden (CLAUDE.md §5.5a).
    Beim Auslagern greift `logistics_service.perform_lager_pick` per FIFO auf die
    ältesten Lose zu, sortiert über `created_at`.

    Dieses Feld wurde uneinheitlich geschrieben: der Wareneingang legte es als
    ISO-**String** an, Restposten-Split und Zugangsbuchung als **datetime**.
    MongoDB sortiert erst nach BSON-Typ und dann nach Wert — String steht vor
    Date. Damit lief jedes vom Wareneingang erzeugte Los grundsätzlich vor jedem
    anderen, unabhängig vom Alter, und eine Entnahme über mehrere Lose griff in
    der falschen Reihenfolge zu (aufgefallen an BEST-2026-00106: 20.000 aus dem
    jüngeren, danach 10.000 aus dem älteren Los).

    Der Erzeuger schreibt seit 2026-08-19 ein datetime; `perform_lager_pick`
    sortiert zusätzlich in Python und kommt deshalb auch mit Altbestand klar.
    Dieses Skript räumt den Altbestand trotzdem auf — davon profitieren alle
    weiteren Stellen, die serverseitig über `created_at` sortieren (etwa die
    Referenzzeile der Lagerbestands-Aggregation).

This migration:
    Wandelt String-`created_at` in `packing_items` in ein datetime um.
    Nicht parsbare Werte bleiben unangetastet und werden gemeldet.
    Ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_packing_item_dates --dry-run
    python -m backend.scripts.migrate_packing_item_dates
"""
import argparse
import asyncio
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

MONGO_URL = os.environ["MONGO_URL"]
DB_NAME = os.environ["DB_NAME"]


def parse_iso(value: str):
    """ISO-String → datetime (UTC). Gibt None zurück, wenn es keiner ist."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    if args.dry_run:
        print("Probelauf — es wird nichts geschrieben.\n")

    docs = await db.packing_items.find(
        {"created_at": {"$type": "string"}},
        {"_id": 0, "id": 1, "created_at": 1, "order_number": 1, "article_name": 1},
    ).to_list(20000)

    if not docs:
        print("Alle Positionen führen bereits ein echtes Datum — nichts zu tun.")
        client.close()
        return

    umgestellt = 0
    unlesbar = []
    for doc in docs:
        parsed = parse_iso(doc.get("created_at"))
        if parsed is None:
            unlesbar.append(doc)
            continue
        label = doc.get("article_name") or doc.get("id")
        # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252
        # und ein Migrationsskript soll nicht am eigenen Protokoll scheitern.
        print(f"  ~ {label} ({doc.get('order_number') or 'ohne Bestellung'}): "
              f"{doc['created_at']} -> {parsed.isoformat()}")
        if not args.dry_run:
            await db.packing_items.update_one({"id": doc["id"]}, {"$set": {"created_at": parsed}})
        umgestellt += 1

    print(f"\n{umgestellt} Position(en) umgestellt.")
    for doc in unlesbar:
        print(f"  ! unlesbares Datum, unverändert gelassen: {doc.get('id')} = {doc.get('created_at')!r}")

    client.close()


if __name__ == "__main__":
    asyncio.run(main())
