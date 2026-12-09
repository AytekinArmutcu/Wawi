"""
Reparatur: geloeschte Kunden und Lieferanten vom Musterlager nehmen (2026-12-09).

Context:
    Am Muster (`sample_articles`) stehen Name und Kennung des Kunden und des
    Lieferanten, aus deren Ware es stammt; an den Bewegungen
    (`sample_movements`) der Kunde, an den ein Muster ging, und der Lieferant
    einer Zubuchung. Bis 2026-12-09 raeumte das Loeschen eines Kunden oder
    Lieferanten dort nichts ab: der Stammsatz war weg oder gesperrt, der Name
    stand am Muster weiter.

    Seit dem Fix leert `services/sample_service.herkunft_entfernen` diese
    Angaben beim Loeschen. Dieses Skript zieht den Bestand nach: es sucht
    Muster und Bewegungen, die auf einen Kunden oder Lieferanten zeigen, den
    es **nicht mehr gibt** oder der **gesperrt** ist (`geloescht_am`), und
    wendet dieselbe Funktion an.

    Das Muster und sein Bestand bleiben. Mengen, Daten und Bestellnummern
    der Bewegungen bleiben. Es gehen nur Name und Kennung.

Was es nicht findet:
    Muster, an denen nur ein Name ohne Kennung steht (sehr alter Bestand),
    und Namen in Freitexten (Notiz am Muster, Notiz einer Bewegung).

Usage (im Backend-Container, erst ohne --apply):
    python -m scripts.repair_muster_geloeschte            # Probelauf, schreibt nichts
    python -m scripts.repair_muster_geloeschte --apply    # schreibt

Idempotent: ein zweiter Lauf findet nichts mehr.
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from services.sample_service import herkunft_entfernen  # noqa: E402

#: Je Stamm: Sammlung, Parameter von `herkunft_entfernen`, die Felder am
#: Muster (einzeln, Liste) und an der Bewegung, die auf ihn zeigen.
STAEMME = (
    ("customers", "kunde_id", "Kunde",
     ("customer_id", "customer_ids"), ("customer_id", "origin_customer_id")),
    ("suppliers", "lieferant_id", "Lieferant",
     ("supplier_id", "supplier_ids"), ("supplier_id",)),
)


async def _kennungen(db, sammlung: str, felder: tuple) -> set:
    """Alle Kennungen, die in diesen Feldern stehen (Einzelwert oder Liste)."""
    gefunden = set()
    for feld in felder:
        for wert in await db[sammlung].distinct(feld):
            if isinstance(wert, str) and wert:
                gefunden.add(wert)
    return gefunden


async def _geloeschte(db, stamm: str, kennungen: set) -> dict:
    """``{kennung: grund}`` fuer jede Kennung, deren Stammsatz fehlt oder
    gesperrt ist."""
    vorhanden = {}
    if kennungen:
        async for satz in db[stamm].find(
                {"id": {"$in": sorted(kennungen)}}, {"_id": 0, "id": 1, "geloescht_am": 1}):
            vorhanden[satz["id"]] = satz
    ergebnis = {}
    for kennung in sorted(kennungen):
        if kennung not in vorhanden:
            ergebnis[kennung] = "Stammsatz geloescht"
        elif vorhanden[kennung].get("geloescht_am"):
            ergebnis[kennung] = "Stammsatz gesperrt"
    return ergebnis


async def reparieren(db, anwenden: bool = False, ausgabe=print) -> dict:
    """Probelauf oder Reparatur. Gibt die Zaehler zurueck."""
    ergebnis = {"kunden": 0, "lieferanten": 0, "muster": 0, "bewegungen": 0}
    for stamm, parameter, wort, muster_felder, bewegungs_felder in STAEMME:
        kennungen = (await _kennungen(db, "sample_articles", muster_felder)
                     | await _kennungen(db, "sample_movements", bewegungs_felder))
        for kennung, grund in (await _geloeschte(db, stamm, kennungen)).items():
            am_muster = {"$or": [{f: kennung} for f in muster_felder]}
            an_bewegung = {"$or": [{f: kennung} for f in bewegungs_felder]}
            muster = await db.sample_articles.find(
                am_muster, {"_id": 0, "article_name": 1, "variant_number": 1, "quantity": 1}).to_list(1000)
            bewegungen = await db.sample_movements.count_documents(an_bewegung)
            ergebnis["kunden" if stamm == "customers" else "lieferanten"] += 1
            ergebnis["muster"] += len(muster)
            ergebnis["bewegungen"] += bewegungen
            # Nur die Kennung, nie der Name: der soll ja gerade verschwinden,
            # und das Protokoll dieses Laufs bleibt im Terminal stehen.
            ausgabe(f"{wort} {kennung} ({grund}): {len(muster)} Muster, {bewegungen} Bewegungen")
            for m in muster:
                ausgabe(f"    {m.get('article_name') or '-'} {m.get('variant_number') or ''}"
                        f" ({m.get('quantity') or 0} Stk.)")
            if anwenden:
                await herkunft_entfernen(db, **{parameter: kennung})
    return ergebnis


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--apply", action="store_true",
                        help="schreiben; ohne diesen Schalter nur auflisten")
    args = parser.parse_args()

    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        if not args.apply:
            print("Probelauf - es wird nichts geschrieben. Schreiben mit --apply.\n")
        e = await reparieren(db, anwenden=args.apply)
        if not (e["kunden"] or e["lieferanten"]):
            print("Kein Muster zeigt auf einen geloeschten Kunden oder Lieferanten - nichts zu tun.")
            return
        print(f"\nGeloeschte Kunden am Musterlager: {e['kunden']}")
        print(f"Geloeschte Lieferanten am Musterlager: {e['lieferanten']}")
        print(f"Muster {'bereinigt' if args.apply else 'zu bereinigen'}: {e['muster']}")
        print(f"Bewegungen {'bereinigt' if args.apply else 'zu bereinigen'}: {e['bewegungen']}")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
