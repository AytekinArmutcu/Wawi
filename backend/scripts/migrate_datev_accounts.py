"""
One-off migration: DATEV-Debitoren- und Kreditorenkonten vergeben.

Context:
    Der DATEV-Buchungsstapel bucht Ausgangsrechnungen gegen ein Debitorenkonto
    und Eingangsrechnungen gegen ein Kreditorenkonto. Die Kundennummern des
    Systems (`K-00001`) taugen dafür nicht — DATEV erwartet Zahlen aus dem
    Nummernkreis der Sachkontenlänge (Vorgabe: Debitoren ab 10000, Kreditoren
    ab 70000).

    Der Export vergibt fehlende Konten von selbst. Wer sie vorher sehen und mit
    dem Steuerberater abstimmen will, lässt dieses Skript einmal laufen.

This migration:
    1) Zählt Kunden/Lieferanten ohne Konto.
    2) Vergibt fortlaufende Nummern ab der konfigurierten Startnummer und
       überspringt bereits vergebene.

    Der interne Lager-Kunde (`is_internal_warehouse`) und Interessenten
    bleiben außen vor — an sie geht keine Rechnung.

Idempotent: Bereits gefüllte Felder werden nie überschrieben; ein zweiter Lauf
meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_datev_accounts --dry-run
    python -m backend.scripts.migrate_datev_accounts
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

DEFAULT_DEBITOR_START = 10000
DEFAULT_CREDITOR_START = 70000


async def _assign(db, collection: str, field: str, start: int, query: dict, dry_run: bool) -> int:
    docs = await db[collection].find({}, {"_id": 0, "id": 1, field: 1}).to_list(10000)
    taken = {int(d[field]) for d in docs if str(d.get(field) or "").isdigit()}

    pending = await db[collection].find(
        {**query, "$or": [{field: {"$exists": False}}, {field: None}, {field: ""}]},
        {"_id": 0, "id": 1, "name": 1, "company": 1, "customer_number": 1, "supplier_number": 1},
    ).sort("created_at", 1).to_list(10000)

    if not pending:
        print(f"  {collection}: alle Konten vorhanden")
        return 0

    next_number = max([*taken, start - 1]) + 1
    for doc in pending:
        while next_number in taken:
            next_number += 1
        label = doc.get("company") or doc.get("name") or doc.get("customer_number") or doc.get("supplier_number") or doc["id"]
        print(f"  {collection}: {label} → {next_number}")
        if not dry_run:
            await db[collection].update_one({"id": doc["id"]}, {"$set": {field: str(next_number)}})
        taken.add(next_number)
        next_number += 1
    return len(pending)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(MONGO_URL)
    db = client[DB_NAME]

    rules = await db.business_rules.find_one({}, {"_id": 0, "datev": 1}) or {}
    config = rules.get("datev") or {}
    debitor_start = int(config.get("debitor_start") or DEFAULT_DEBITOR_START)
    creditor_start = int(config.get("creditor_start") or DEFAULT_CREDITOR_START)

    if args.dry_run:
        print("Probelauf — es wird nichts geschrieben.\n")

    print(f"Debitoren ab {debitor_start}:")
    customers = await _assign(
        db, "customers", "datev_debitor_account", debitor_start,
        {"customer_type": {"$ne": "interessent"}, "is_internal_warehouse": {"$ne": True}},
        args.dry_run,
    )
    print(f"\nKreditoren ab {creditor_start}:")
    suppliers = await _assign(
        db, "suppliers", "datev_kreditor_account", creditor_start, {}, args.dry_run,
    )

    verb = "wären zu vergeben" if args.dry_run else "vergeben"
    print(f"\nFertig: {customers} Debitoren- und {suppliers} Kreditorenkonten {verb}.")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
