"""
Reparatur: Nettobetrag der Bestellungen und die Positionen der Nachproduktion
(2026-10-21, CLAUDE.md 5.5, 5.5g).

Context:
    ``purchase_orders.total_amount`` ist der Nettobetrag: Positionsbetraege
    (``total_price``, EK-basiert) plus Klischee mit Faktor. Seit 2026-10-21
    rechnet jeder Erzeuger ihn ueber ``utils/pricing.bestellsumme``. Vorher
    wich die **Nachproduktion aus dem Wareneingang** (``POST
    /warehouse/incoming/reorder``, ``BEST-…-n``) davon ab:

    * ``total_price`` der Position kam aus ``unit_price`` - dem **VK je
      Stueck** - statt aus dem Einkaufspreis je 1.000;
    * ``total_amount`` war nur dieser Positionsbetrag, **ohne Klischee**,
      obwohl die kopierte Position ihr Klischee behielt (und das Bestell-PDF
      es als Zeile druckt). Seit 2026-10-21 legt die Nachproduktion die
      Position ganz ohne Klischee an (Entscheidung des Betreibers: die
      Druckplatten werden nicht erneut berechnet).

    Ein ``PUT`` nur mit ``total_amount`` (ohne Positionen) uebernahm
    ausserdem den Wert des Clients.

This repair:
    1. **Positionen der Nachproduktion**: ``total_price`` = Menge × EK je
       1.000 (``bestellposition_betrag``), aber **nur mit EK**; ohne EK wird
       die Position nur gemeldet. Ein Klischee an einer alten Nachproduktion
       bleibt stehen und wird **nur gemeldet** - ob es dort berechnet wurde,
       ist mit dem Lieferanten zu klaeren. Nachproduktion heisst: ``source`` ist
       ``reorder_from_incoming`` (seit 2026-10-21), oder - Altbestand -
       ``parent_order_number`` zeigt auf eine **bestehende** Bestellung und die
       eigene Nummer beginnt mit ``<parent>-``. Teilbestellungen je Lieferant
       (``BEST-…-1``, ``-2``) haben ebenfalls ``parent_order_number``, deren
       Basisnummer ist aber keine Bestellung - sie bleiben aussen vor.
    2. **Alle Bestellungen**: ``total_amount`` ueber ``bestellsumme`` mit den
       Klischee-Faktoren der heutigen Produkteinstellungen, nach Schritt 1.
       Geschrieben wird nur, wo es um mindestens einen Cent abweicht.

    Geschrieben wird je Feld (``items.<i>.total_price``, ``total_amount``) und
    nur, solange der Wert noch so steht wie gelesen. Ein zweiter Lauf meldet
    "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_bestellsummen
    docker exec wawi_backend python -m scripts.repair_bestellsummen --apply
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

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from routes.helpers.pricing import load_cliche_multipliers  # noqa: E402
from utils.pricing import bestellposition_betrag, bestellsumme  # noqa: E402

#: Herkunft, die `warehouse.create_reorder` seit 2026-10-21 setzt.
QUELLE_NACHPRODUKTION = "reorder_from_incoming"

#: Unterhalb davon ist es Rundung, keine Abweichung.
CENT = 0.005


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def ist_nachproduktion(order: dict, nummern: set) -> bool:
    """Eine Nachproduktion aus dem Wareneingang (siehe Modul-Docstring)."""
    if order.get("source") == QUELLE_NACHPRODUKTION:
        return True
    eltern = order.get("parent_order_number")
    return bool(eltern and eltern in nummern
                and str(order.get("order_number") or "").startswith(f"{eltern}-"))


async def reparieren(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """``{"positionen": [...], "summen": [...], "pruefen": [...]}``.

    ``positionen``: ``(nummer, position, alt, neu)``, ``summen``:
    ``(nummer, alt, neu)``, ``pruefen``: ``(nummer, position, grund)``. Auch
    vom Test benutzt.
    """
    faktoren = await load_cliche_multipliers(db)
    projektion = {"_id": 0, "id": 1, "order_number": 1, "parent_order_number": 1,
                  "source": 1, "items": 1, "total_amount": 1}
    bestellungen = await db.purchase_orders.find({}, projektion).to_list(None)
    nummern = {b.get("order_number") for b in bestellungen if b.get("order_number")}

    positionen, summen, pruefen = [], [], []
    for order in bestellungen:
        nummer = order.get("order_number") or order.get("id")
        items = [dict(it) if isinstance(it, dict) else it for it in (order.get("items") or [])]
        aenderungen, bedingungen = {}, {"id": order["id"]}

        if ist_nachproduktion(order, nummern):
            for i, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                pos = item.get("position_number") or i + 1
                if _zahl(item.get("cliche_costs")) > 0:
                    pruefen.append((nummer, pos, "Klischee an der Nachproduktion"))
                    ausgabe(f"  ? {nummer} Pos. {pos}: Klischee an der Nachproduktion - "
                            "bleibt, nur gemeldet")
                ek = item.get("purchase_price_per_1000")
                if not _zahl(ek):
                    pruefen.append((nummer, pos, "kein Einkaufspreis"))
                    ausgabe(f"  ? {nummer} Pos. {pos}: kein Einkaufspreis - nur gemeldet")
                    continue
                alt = item.get("total_price")
                neu = bestellposition_betrag(item.get("quantity"), ek)
                if abs(_zahl(alt) - neu) < CENT:
                    continue
                ausgabe(f"  ~ {nummer} Pos. {pos}: total_price {alt} -> {neu}")
                positionen.append((nummer, pos, alt, neu))
                aenderungen[f"items.{i}.total_price"] = neu
                bedingungen[f"items.{i}.total_price"] = alt
                item["total_price"] = neu

        alt_summe = order.get("total_amount")
        neu_summe = bestellsumme(items, faktoren)
        if abs(_zahl(alt_summe) - neu_summe) >= CENT:
            ausgabe(f"  ~ {nummer}: total_amount {alt_summe} -> {neu_summe}")
            summen.append((nummer, alt_summe, neu_summe))
            aenderungen["total_amount"] = neu_summe
            bedingungen["total_amount"] = alt_summe

        if anwenden and aenderungen:
            await db.purchase_orders.update_one(bedingungen, {"$set": aenderungen})

    return {"positionen": positionen, "summen": summen, "pruefen": pruefen}


async def main() -> None:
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
        ergebnis = await reparieren(db, anwenden=args.apply)
        anzahl = len(ergebnis["positionen"]) + len(ergebnis["summen"])
        if ergebnis["pruefen"]:
            print(f"\n{len(ergebnis['pruefen'])} Position(en) ohne Einkaufspreis oder "
                  "mit Klischee an einer Nachproduktion - bitte von Hand pruefen.")
        if not anzahl:
            print("Alle Bestellsummen stimmen - nichts zu tun.")
            return
        print(f"\n{len(ergebnis['positionen'])} Position(en), {len(ergebnis['summen'])} "
              f"Bestellsumme(n) {'korrigiert' if args.apply else 'zu korrigieren'}.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
