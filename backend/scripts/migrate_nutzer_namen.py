"""
One-off migration: Klarnamen an Lagerpositionen durch die Nutzer-ID ersetzen.

Context:
    Bis 2026-09-25 (AUDIT.md #141) schrieben Abspalten, Auslagern und
    Zugangsbuchung den **Namen** des Mitarbeiters (`nutzer_label`) in drei
    strukturierte Felder:

    * `packing_items.created_by`
    * `packing_items.stock_movements[].user`
    * `order_confirmations.items[].stock_picks[].picked_by`

    Ueberall sonst steht dort die ID (CLAUDE.md 5.11). Auskunft und Loeschen
    suchen nach ID und Adresse - einen Namen fanden sie nie, und nach der
    Pseudonymisierung eines Mitarbeiters blieb er stehen.

    Seit dem Fix schreibt der Code die ID. Dieses Skript stellt den Bestand um.

This migration:
    Ersetzt einen Namen durch die ID des Zugangs, der **genau so** heisst
    (Vor- und Nachname, wie `nutzer_label` ihn schrieb; ohne Namen die
    Adresse). **Nur eindeutige Namen**: heissen zwei Zugaenge gleich, bleibt der
    Wert stehen und wird am Ende aufgelistet - raten hiesse, einem Menschen die
    Handlung eines anderen zuzuschreiben. Werte, die schon eine ID sind,
    bleiben unberuehrt.

    Freitexte („abgespalten durch …") bleiben, wie sie sind: dort gehoert der
    Name hin (CLAUDE.md 5.11).

    Idempotent: ein zweiter Lauf meldet „nichts zu tun".

Running:
    python -m backend.scripts.migrate_nutzer_namen --dry-run
    python -m backend.scripts.migrate_nutzer_namen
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


def name_des_zugangs(nutzer: dict) -> str:
    """So hat `nutzer_label` ihn geschrieben: Vor- und Nachname, sonst die
    Adresse (`User.full_name`)."""
    name = f"{nutzer.get('first_name') or ''} {nutzer.get('last_name') or ''}".strip()
    return name or (nutzer.get("email") or "")


def zuordnung(nutzer: list) -> tuple:
    """``(name -> id, mehrdeutige Namen, alle IDs)``."""
    namen = [name_des_zugangs(n) for n in nutzer]
    zaehler = Counter(n for n in namen if n)
    eindeutig = {name: n["id"] for name, n in zip(namen, nutzer)
                 if name and zaehler[name] == 1}
    mehrdeutig = {name for name, anzahl in zaehler.items() if anzahl > 1}
    return eindeutig, mehrdeutig, {n["id"] for n in nutzer}


def umstellen(wert, eindeutig: dict, ids: set, offen: set):
    """Neuer Wert oder ``None``, wenn nichts zu tun ist."""
    if not isinstance(wert, str) or not wert or wert in ids:
        return None
    if wert in eindeutig:
        return eindeutig[wert]
    offen.add(wert)
    return None


async def migriere(db, *, probelauf: bool) -> dict:
    nutzer = await db.users.find(
        {}, {"_id": 0, "id": 1, "email": 1, "first_name": 1, "last_name": 1}).to_list(5000)
    eindeutig, mehrdeutig, ids = zuordnung(nutzer)
    offen: set = set()
    geaendert = {"packing_items": 0, "order_confirmations": 0}

    async for pos in db.packing_items.find(
            {"$or": [{"created_by": {"$exists": True}},
                     {"stock_movements.user": {"$exists": True}}]},
            {"_id": 0, "id": 1, "created_by": 1, "stock_movements": 1}):
        setzen = {}
        neu = umstellen(pos.get("created_by"), eindeutig, ids, offen)
        if neu:
            setzen["created_by"] = neu
        bewegungen = pos.get("stock_movements") or []
        beruehrt = False
        for bewegung in bewegungen:
            if isinstance(bewegung, dict):
                neu = umstellen(bewegung.get("user"), eindeutig, ids, offen)
                if neu:
                    bewegung["user"] = neu
                    beruehrt = True
        if beruehrt:
            setzen["stock_movements"] = bewegungen
        if setzen:
            geaendert["packing_items"] += 1
            if not probelauf:
                await db.packing_items.update_one({"id": pos["id"]}, {"$set": setzen})

    async for ab in db.order_confirmations.find(
            {"items.stock_picks.picked_by": {"$exists": True}},
            {"_id": 0, "id": 1, "items": 1}):
        positionen = ab.get("items") or []
        beruehrt = False
        for position in positionen:
            for entnahme in (position.get("stock_picks") or []) if isinstance(position, dict) else []:
                if isinstance(entnahme, dict):
                    neu = umstellen(entnahme.get("picked_by"), eindeutig, ids, offen)
                    if neu:
                        entnahme["picked_by"] = neu
                        beruehrt = True
        if beruehrt:
            geaendert["order_confirmations"] += 1
            if not probelauf:
                await db.order_confirmations.update_one(
                    {"id": ab["id"]}, {"$set": {"items": positionen}})

    return {"geaendert": geaendert, "offen": sorted(offen), "mehrdeutig": sorted(mehrdeutig)}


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
    summe = sum(ergebnis["geaendert"].values())
    for sammlung, anzahl in ergebnis["geaendert"].items():
        if anzahl:
            print(f"  {sammlung}: {anzahl} Dokumente")
    if not summe:
        print("Kein Name mehr in einem Kennungsfeld - nichts zu tun.")
    elif args.dry_run:
        print(f"{summe} Dokumente waeren umgestellt worden.")
    else:
        print(f"{summe} Dokumente umgestellt.")

    if ergebnis["offen"]:
        print("\nNicht zuordenbar - bleibt stehen:")
        for wert in ergebnis["offen"]:
            grund = "mehrere Zugaenge heissen so" if wert in ergebnis["mehrdeutig"] else "kein Zugang mit diesem Namen"
            print(f"  {wert}  ({grund})")
    client.close()


if __name__ == "__main__":
    asyncio.run(main())
