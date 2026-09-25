"""
One-off migration: Klarnamen an Kundendateien entfernen.

Context:
    Bis 2026-09-25 schrieb die Ablage der Kundendateien (`customer_files`)
    neben die Nutzer-ID `uploaded_by` auch den Klarnamen `uploaded_by_name`.
    Ueberall sonst steht nur die ID, der Name wird beim Lesen aufgeloest
    (CLAUDE.md 5.11). Das Loeschen eines Mitarbeiters raeumt den Namen zwar ab
    (AUDIT.md #90), bis dahin lag er aber in jeder Datei und jeder Sicherung.

    Seit dem Fix speichert die Ablage nur die ID. Dieses Skript stellt den
    Bestand um.

This migration:
    * Steht eine `uploaded_by` daneben, faellt der Name weg - die Anzeige holt
      ihn aus dem Zugang.
    * Fehlt die ID, wird der Name einem Zugang zugeordnet, der **genau so**
      heisst (wie `migrate_nutzer_namen`); nur eindeutige Namen. Sonst bleibt
      er stehen und wird am Ende aufgelistet - raten hiesse, einem Menschen
      die Datei eines anderen zuzuschreiben.

    Idempotent: ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_kundendatei_namen --dry-run
    python -m backend.scripts.migrate_kundendatei_namen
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

from scripts.migrate_nutzer_namen import zuordnung  # noqa: E402


async def migriere(db, *, probelauf: bool) -> dict:
    nutzer = await db.users.find(
        {}, {"_id": 0, "id": 1, "email": 1, "first_name": 1, "last_name": 1}).to_list(5000)
    eindeutig, mehrdeutig, _ids = zuordnung(nutzer)
    entfernt = zugeordnet = 0
    offen: dict = {}

    async for datei in db.customer_files.find(
            {"uploaded_by_name": {"$exists": True}},
            {"_id": 0, "id": 1, "uploaded_by": 1, "uploaded_by_name": 1}):
        name = datei.get("uploaded_by_name")
        if datei.get("uploaded_by") or not name:
            entfernt += 1
            if not probelauf:
                await db.customer_files.update_one(
                    {"id": datei["id"]}, {"$unset": {"uploaded_by_name": ""}})
            continue
        kennung = eindeutig.get(name)
        if kennung is None:
            offen[name] = ("mehrere Zugaenge heissen so" if name in mehrdeutig
                           else "kein Zugang mit diesem Namen")
            continue
        zugeordnet += 1
        if not probelauf:
            await db.customer_files.update_one(
                {"id": datei["id"]},
                {"$set": {"uploaded_by": kennung}, "$unset": {"uploaded_by_name": ""}})

    return {"entfernt": entfernt, "zugeordnet": zugeordnet, "offen": offen}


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
    summe = ergebnis["entfernt"] + ergebnis["zugeordnet"]
    if not summe:
        print("Kein Klarname mehr an einer Kundendatei - nichts zu tun.")
    else:
        verb = "waeren" if args.dry_run else "wurden"
        print(f"{ergebnis['entfernt']} Namen neben einer ID {verb} entfernt, "
              f"{ergebnis['zugeordnet']} Namen {verb} einer ID zugeordnet.")
    if ergebnis["offen"]:
        print("\nNicht zuordenbar - bleibt stehen:")
        for name, grund in sorted(ergebnis["offen"].items()):
            print(f"  {name}  ({grund})")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
