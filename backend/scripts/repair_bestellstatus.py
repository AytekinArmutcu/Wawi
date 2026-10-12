"""
Reparatur: Angebot und AB folgen dem echten Bestellen (2026-10-12).

Context:
    Zwei Stellen setzten den Status falsch:

    * **Das Angebot wurde schon beim Anlegen des Bestellentwurfs "Bestellt"**
      (`convert-to-purchase-order`), waehrend beim Lieferanten noch nichts lag.
      Die Schnellanlage liess umgekehrt ihr Schatten-Angebot auf
      "Freigegeben", obwohl die Bestellung direkt bestellt war.
    * **Eine AB, die "Bestellt" uebernimmt** (vorher aus dem Angebot erzeugt),
      blieb "Entwurf" - eine neu angelegte war "Bestaetigt". Die Schnellanlage
      legte ihre AB als "pending" an.

    Seither wird das Angebot erst "Bestellt", wenn eine seiner Bestellungen
    bestellt ist, und jede AB zu einer bestellten Bestellung "Bestaetigt"
    (`routes/helpers/vorgang.py`). Dieses Skript zieht den Altbestand nach.

This repair:
    =========================================  =========================
    Beleg                                      wird
    =========================================  =========================
    Angebot "Bestellt", nichts bestellt        Freigegeben (``approved``)
    Angebot "Freigegeben", etwas bestellt      Bestellt (``ordered``)
    AB mit bestellter Bestellung, Status       Bestaetigt (``confirmed``)
    Entwurf/pending/versendet
    =========================================  =========================

    "Bestellt" heisst: eine Bestellung des Angebots steht auf ``ordered``,
    ``delivered`` oder ``completed`` - auch ueber eine Sammelbestellung.
    Geschrieben wird nur, solange der Beleg noch im erwarteten Status steht;
    ein zweiter Lauf meldet "nichts zu tun".

Running (auf dem Server im Backend-Container, erst ohne --apply):
    docker exec wawi_backend python -m scripts.repair_bestellstatus
    docker exec wawi_backend python -m scripts.repair_bestellstatus --apply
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

# Eine Regel, eine Stelle: dieselben Fragen, die "Bestellt" stellt.
from routes.helpers.vorgang import AB_BESTAETIGBAR, BESTELLT, angebot_ist_bestellt  # noqa: E402


async def reparieren(db, *, anwenden: bool = False, ausgabe=print) -> dict:
    """``{"angebote": [...], "abs": [...]}`` mit ``(nummer, alt, neu)``. Auch vom Test benutzt."""
    angebote, abs_ = [], []

    async for q in db.sales_quotes.find({"status": {"$in": ["ordered", "approved"]}},
                                        {"_id": 0, "id": 1, "quote_number": 1, "status": 1}):
        bestellt = await angebot_ist_bestellt(db, q["id"])
        neu = ("approved" if q["status"] == "ordered" and not bestellt
               else "ordered" if q["status"] == "approved" and bestellt
               else None)
        if not neu:
            continue
        name = q.get("quote_number") or q["id"]
        # Bewusst "->" statt eines Pfeils: die Windows-Konsole laeuft in cp1252.
        ausgabe(f"  ~ Angebot {name}: {q['status']} -> {neu}")
        if anwenden:
            await db.sales_quotes.update_one({"id": q["id"], "status": q["status"]},
                                             {"$set": {"status": neu}})
        angebote.append((name, q["status"], neu))

    bestellt = {b["id"] async for b in db.purchase_orders.find(
        {"status": {"$in": list(BESTELLT)}}, {"_id": 0, "id": 1})}
    async for ab in db.order_confirmations.find(
            {"purchase_order_id": {"$in": sorted(bestellt)},
             "status": {"$in": list(AB_BESTAETIGBAR)}},
            {"_id": 0, "id": 1, "confirmation_number": 1, "status": 1}):
        name = ab.get("confirmation_number") or ab["id"]
        ausgabe(f"  ~ AB {name}: {ab['status']} -> confirmed")
        if anwenden:
            await db.order_confirmations.update_one({"id": ab["id"], "status": ab["status"]},
                                                    {"$set": {"status": "confirmed"}})
        abs_.append((name, ab["status"], "confirmed"))

    return {"angebote": angebote, "abs": abs_}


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
        summe = len(ergebnis["angebote"]) + len(ergebnis["abs"])
        if not summe:
            print("Angebote und ABs folgen bereits dem Bestellstand - nichts zu tun.")
            return
        print(f"\n{summe} Beleg(e) {'korrigiert' if args.apply else 'zu korrigieren'}.")
    finally:
        client.close()


if __name__ == "__main__":
    asyncio.run(main())
