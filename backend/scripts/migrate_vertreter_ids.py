"""
One-off migration: den Handelsvertreter am Kunden als ID statt als Namen.

Context:
    Bis 2026-09-25 speicherte die Kundenmaske in `customers.sales_representative`
    den **Namen** des Handelsvertreters (`commission_partners.name`) oder "ICH".
    Nach einer Umbenennung stand dort der alte Name, nach dem Loeschen
    (AUDIT.md #85) der Name einer Person, die es im System nicht mehr gibt.

    Seit dem Fix speichert die Maske die ID und zeigt den Namen daneben
    (`customers.mit_vertreternamen`). Dieses Skript stellt den Bestand um.

This migration:
    Ersetzt einen Namen durch die ID des Partners, der **genau so** heisst
    (Gross-/Kleinschreibung und Leerzeichen am Rand zaehlen nicht).
    **Nur eindeutige Namen**, und nur Partner, die nicht geloescht sind:
    heissen zwei gleich, bleibt der Wert stehen und wird am Ende aufgelistet -
    raten hiesse, einem Vertreter den Kunden eines anderen zuzuschreiben.
    "ICH", leere Werte und Werte, die schon eine ID sind, bleiben unberuehrt.
    Was stehen bleibt, zeigt die Maske weiter als Text an.

    Idempotent: ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_vertreter_ids --dry-run
    python -m backend.scripts.migrate_vertreter_ids
"""
import argparse
import asyncio
import os
import sys
from collections import Counter
from pathlib import Path

from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

ICH = "ICH"


def _schluessel(name) -> str:
    return " ".join(str(name or "").split()).casefold()


def zuordnung(partner: list) -> tuple:
    """``(name -> id, mehrdeutige Namen, alle IDs)``; geloeschte Partner
    zaehlen fuer die IDs, aber nicht fuer die Namen."""
    aktiv = [p for p in partner if not p.get("geloescht_am")]
    zaehler = Counter(_schluessel(p.get("name")) for p in aktiv if _schluessel(p.get("name")))
    eindeutig = {_schluessel(p["name"]): p["id"] for p in aktiv
                 if _schluessel(p.get("name")) and zaehler[_schluessel(p["name"])] == 1}
    mehrdeutig = {name for name, anzahl in zaehler.items() if anzahl > 1}
    return eindeutig, mehrdeutig, {p["id"] for p in partner}


async def migriere(db, *, probelauf: bool) -> dict:
    partner = await db.commission_partners.find(
        {}, {"_id": 0, "id": 1, "name": 1, "geloescht_am": 1}).to_list(10000)
    eindeutig, mehrdeutig, ids = zuordnung(partner)
    geaendert, offen = 0, {}

    async for kunde in db.customers.find(
            {"sales_representative": {"$nin": [None, "", ICH]}},
            {"_id": 0, "id": 1, "sales_representative": 1}):
        wert = kunde["sales_representative"]
        if not isinstance(wert, str) or wert in ids:
            continue
        neu = eindeutig.get(_schluessel(wert))
        if neu is None:
            grund = ("mehrere Handelsvertreter heissen so"
                     if _schluessel(wert) in mehrdeutig else "kein Handelsvertreter mit diesem Namen")
            offen[wert] = grund
            continue
        geaendert += 1
        if not probelauf:
            await db.customers.update_one(
                {"id": kunde["id"], "sales_representative": wert},
                {"$set": {"sales_representative": neu}})

    return {"geaendert": geaendert, "offen": offen}


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="nur anzeigen, nichts schreiben")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ["DB_NAME"]]
    if args.dry_run:
        print("Probelauf - es wird nichts geschrieben.\n")

    ergebnis = await migriere(db, probelauf=args.dry_run)
    if not ergebnis["geaendert"]:
        print("Kein zuordenbarer Vertretername mehr am Kunden - nichts zu tun.")
    elif args.dry_run:
        print(f"{ergebnis['geaendert']} Kunden waeren umgestellt worden.")
    else:
        print(f"{ergebnis['geaendert']} Kunden umgestellt.")

    if ergebnis["offen"]:
        print("\nNicht zuordenbar - bleibt als Text stehen:")
        for wert, grund in sorted(ergebnis["offen"].items()):
            print(f"  {wert}  ({grund})")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
