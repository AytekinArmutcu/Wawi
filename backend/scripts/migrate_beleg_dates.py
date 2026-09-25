"""
One-off migration: `created_at` der Belege als echtes Datum (AUDIT.md #88).

Context:
    Dieselbe Krankheit wie bei den Lagerpositionen
    (`migrate_packing_item_dates`, CLAUDE.md §5.5a), nur in den Belegen: ein
    Teil der Erzeuger schrieb `created_at` als ISO-**String** (Angebot direkt,
    Sammelangebot, Angebot aus der Einkaufsanfrage, Angebot -> Bestellung,
    Angebot -> AB, Nachbestellung, Auto-Rechnung, Eingangsrechnung), der andere
    als **datetime** (Modelle, Schnellanlage aus dem Produktionsplan).

    Die Übersichten sortieren über `uebersicht()` absteigend nach `created_at`.
    MongoDB sortiert erst nach BSON-Typ und dann nach Wert, und ein Datum steht
    über jedem Text: alle Belege mit echtem Datum standen dauerhaft oben,
    unabhängig vom Alter, und mit Seitengrenzen verschob sich die Aufteilung —
    Belege erschienen beim Blättern doppelt oder gar nicht.

    Die Erzeuger schreiben seit 2026-09-25 ein datetime. Dieses Skript räumt
    den Altbestand auf.

This migration:
    Wandelt String-`created_at` in den Belegsammlungen in ein datetime (UTC)
    um. Geschrieben wird nur, solange der Wert noch derselbe String ist.
    Nicht parsbare Werte bleiben unangetastet und werden gemeldet. Ein zweiter
    Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_beleg_dates --dry-run
    python -m backend.scripts.migrate_beleg_dates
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

#: Sammlung -> Feld mit der Belegnummer (nur für das Protokoll).
SAMMLUNGEN = {
    "sales_inquiries": "inquiry_number",
    "sales_quotes": "quote_number",
    "order_confirmations": "confirmation_number",
    "purchase_inquiries": "inquiry_number",
    "purchase_orders": "order_number",
    "invoices": "invoice_number",
    "incoming_invoices": "invoice_number",
    "credit_notes": "credit_note_number",
    "dunning_processes": "dunning_number",
    "delivery_notes": "delivery_note_number",
}


def parse_iso(value: str):
    """ISO-String -> datetime (UTC). Gibt None zurück, wenn es keiner ist."""
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def umstellen(db, *, probelauf: bool = False, ausgabe=print) -> dict:
    """Je Sammlung ``{"umgestellt": n, "unlesbar": [...]}``. Auch vom Test benutzt."""
    ergebnis = {}
    for sammlung, nummer in SAMMLUNGEN.items():
        docs = await db[sammlung].find(
            {"created_at": {"$type": "string"}},
            {"_id": 0, "id": 1, "created_at": 1, nummer: 1},
        ).to_list(None)
        umgestellt, unlesbar = 0, []
        for doc in docs:
            parsed = parse_iso(doc.get("created_at"))
            if parsed is None or not doc.get("id"):
                unlesbar.append(doc)
                continue
            # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in
            # cp1252 und ein Migrationsskript soll nicht am eigenen Protokoll
            # scheitern.
            ausgabe(f"  ~ {sammlung} {doc.get(nummer) or doc['id']}: "
                    f"{doc['created_at']} -> {parsed.isoformat()}")
            if not probelauf:
                await db[sammlung].update_one(
                    {"id": doc["id"], "created_at": doc["created_at"]},
                    {"$set": {"created_at": parsed}},
                )
            umgestellt += 1
        for doc in unlesbar:
            ausgabe(f"  ! {sammlung}: unlesbares Datum, unverändert gelassen: "
                    f"{doc.get('id')} = {doc.get('created_at')!r}")
        ergebnis[sammlung] = {"umgestellt": umgestellt, "unlesbar": unlesbar}
    return ergebnis


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]
    try:
        if args.dry_run:
            print("Probelauf — es wird nichts geschrieben.\n")
        ergebnis = await umstellen(db, probelauf=args.dry_run)
        summe = sum(e["umgestellt"] for e in ergebnis.values())
        if not summe and not any(e["unlesbar"] for e in ergebnis.values()):
            print("Alle Belege führen bereits ein echtes Datum — nichts zu tun.")
        else:
            print(f"\n{summe} Beleg(e) {'umzustellen' if args.dry_run else 'umgestellt'}.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
