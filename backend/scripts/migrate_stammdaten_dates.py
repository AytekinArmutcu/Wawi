"""
Migration: `created_at`/`updated_at` der Kunden und Lieferanten als echtes
Datum (2026-11-24, CLAUDE.md 5.10).

Context:
    `POST /customers/quick-create` ("Als Interessent anlegen") schrieb
    `created_at` und `updated_at` als ISO-**Text**, ebenso der Seed beim
    DB-Reset (Kunden und Lieferanten) und die Umwandlung Interessent -> Kunde
    (`updated_at`). Alle anderen Wege schreiben ein datetime.

    Die Kundenliste sortiert in MongoDB absteigend nach `created_at`, und
    MongoDB sortiert erst nach BSON-Typ: jedes Datum steht vor jedem Text.
    Ein Interessent aus der Schnellanlage stand damit hinter allen anderen
    Kunden und fiel ab 2.000 Kunden (`STANDARD_LISTE`) ganz aus der Liste.
    Seit 2026-11-24 schreiben alle Wege ein datetime; dieses Skript raeumt den
    Altbestand auf.

This migration:
    Wandelt in `customers` und `suppliers` Text in `created_at` und
    `updated_at` in ein datetime (UTC) um. Ein reines Datum ("2026-10-01")
    wird 00:00 UTC, eine Zeit ohne Zone gilt als UTC, eine mit Zone wird nach
    UTC umgerechnet. Geschrieben wird je Feld und nur, solange der Wert noch
    derselbe Text ist. Nicht lesbare Werte bleiben stehen und werden
    gemeldet. Ein zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.migrate_stammdaten_dates
    docker exec wawi_backend python -m scripts.migrate_stammdaten_dates --apply

Exit-Code: 0, auch bei "nichts zu tun"; 1, wenn unlesbare Werte stehen
bleiben (von Hand pruefen).
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.migrate_rechnungsdaten import als_datum  # noqa: E402

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

#: Sammlung -> Nummernfeld (fuer die Ausgabe).
SAMMLUNGEN = {"customers": "customer_number", "suppliers": "supplier_number"}

#: Die Datumsfelder der Stammdaten, die als Text vorkommen koennen.
FELDER = ("created_at", "updated_at")


async def _kandidaten(db, sammlung: str) -> list:
    """Saetze mit mindestens einem Datumsfeld als Text."""
    filter_ = {"$or": [{feld: {"$type": "string"}} for feld in FELDER]}
    projektion = {"_id": 0, "id": 1, SAMMLUNGEN[sammlung]: 1, **{feld: 1 for feld in FELDER}}
    return await db[sammlung].find(filter_, projektion).to_list(None)


async def umstellen(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """Stellt um (mit ``anwenden``) oder zeigt nur an. Auch vom Test benutzt.

    Ergebnis: ``felder`` (umgestellte bzw. umzustellende Felder), ``saetze``
    (je Sammlung die Nummern), ``unlesbar`` (``[{sammlung, nummer, id, feld,
    wert}]``), ``uebersprungen`` (Felder, die sich zwischen Lesen und
    Schreiben geaendert haben).
    """
    ergebnis = {"felder": 0, "saetze": {s: [] for s in SAMMLUNGEN}, "unlesbar": [],
                "uebersprungen": 0}
    for sammlung, nummernfeld in SAMMLUNGEN.items():
        for doc in await _kandidaten(db, sammlung):
            nummer = doc.get(nummernfeld) or doc.get("id")
            if not doc.get("id"):
                ergebnis["unlesbar"].append({"sammlung": sammlung, "nummer": nummer,
                                             "id": None, "feld": "id", "wert": None})
                ausgabe(f"  ! {sammlung} ohne id, unveraendert gelassen: {nummer}")
                continue
            geaendert = 0
            for feld in FELDER:
                alt = doc.get(feld)
                if not isinstance(alt, str):
                    continue
                neu = als_datum(alt)
                if neu is None:
                    ergebnis["unlesbar"].append({"sammlung": sammlung, "nummer": nummer,
                                                 "id": doc["id"], "feld": feld, "wert": alt})
                    ausgabe(f"  ! {sammlung} {nummer} {feld}: unlesbar, unveraendert "
                            f"gelassen: {alt!r}")
                    continue
                if anwenden:
                    treffer = await db[sammlung].update_one(
                        {"id": doc["id"], feld: alt}, {"$set": {feld: neu}})
                    if treffer.modified_count != 1:
                        ergebnis["uebersprungen"] += 1
                        ausgabe(f"  ? {sammlung} {nummer} {feld}: inzwischen geaendert, "
                                "uebersprungen")
                        continue
                # "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
                ausgabe(f"  ~ {sammlung} {nummer} {feld}: {alt} -> {neu.isoformat()}")
                geaendert += 1
            if geaendert:
                ergebnis["felder"] += geaendert
                ergebnis["saetze"][sammlung].append(nummer)
    return ergebnis


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="wirklich schreiben (ohne: nur anzeigen)")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        ergebnis = await umstellen(db, anwenden=args.apply)
        if not ergebnis["felder"] and not ergebnis["unlesbar"] and not ergebnis["uebersprungen"]:
            print("Kunden und Lieferanten fuehren ihre Daten bereits als Datum - "
                  "nichts zu tun.")
            return 0
        kunden = len(ergebnis["saetze"]["customers"])
        lieferanten = len(ergebnis["saetze"]["suppliers"])
        print(f"\n{ergebnis['felder']} Feld(er) in {kunden} Kunde(n) und "
              f"{lieferanten} Lieferant(en) "
              f"{'umgestellt' if args.apply else 'umzustellen'}.")
        if ergebnis["uebersprungen"]:
            print(f"{ergebnis['uebersprungen']} Feld(er) zwischendurch geaendert und "
                  "uebersprungen - erneut laufen lassen.")
        if ergebnis["unlesbar"]:
            print(f"\n{len(ergebnis['unlesbar'])} unlesbare(r) Wert(e) stehen geblieben - "
                  "bitte von Hand pruefen.")
            return 1
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
