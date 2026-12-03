"""
Pruefung: Angebote mit mehr als einer Auftragsbestaetigung (2026-11-26,
CLAUDE.md 5.5e) - **liest nur, schreibt nie** (es gibt keinen Schreibmodus).

Context:
    Bis 2026-11-26 legte "Bestellt" je Bestellung eine eigene AB an. Ein
    Angebot mit zwei Lieferanten bekam so zwei ABs, jede mit der vollen
    Fracht des Angebots, und jede pruefte die Frei-Haus-Grenze nur fuer ihren
    Teil. Seitdem gibt es eine AB je Angebot; weitere Bestellungen haengen sich
    an (``purchase_order_ids``). Verschickte Belege werden nicht nachtraeglich
    geaendert - der Bestand bleibt, wie er ist, und funktioniert weiter (jede
    Bestellung findet ihre alte AB).

This check:
    Je Angebot mit mehr als einer AB eine Zeile: Angebot, Kunde (Nummer und
    Firma), je AB Nummer, Status, Bestellung, Fracht am Beleg und die
    Rechnungen zu ihr samt Fracht. Am Ende die Zahl der Angebote und der
    Rechnungen mit Fracht darunter (dort ist die Fracht womoeglich mehrfach
    berechnet). Exit-Code 0 ohne Fund, 1 mit Fund.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_abs_je_angebot
"""
import asyncio
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

# Allow running as a standalone script
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

load_dotenv(Path(__file__).resolve().parents[1] / ".env")


def _betrag(wert) -> float:
    try:
        return round(float(wert or 0), 2)
    except (TypeError, ValueError):
        return 0.0


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]

    gruppen = db.order_confirmations.aggregate([
        {"$match": {"sales_quote_id": {"$nin": [None, ""]}}},
        {"$group": {"_id": "$sales_quote_id", "anzahl": {"$sum": 1}}},
        {"$match": {"anzahl": {"$gt": 1}}},
        {"$sort": {"_id": 1}},
    ])
    angebote = rechnungen_mit_fracht = 0
    async for gruppe in gruppen:
        angebote += 1
        angebot = await db.sales_quotes.find_one(
            {"id": gruppe["_id"]}, {"_id": 0, "quote_number": 1, "customer_id": 1}) or {}
        kunde = await db.customers.find_one(
            {"id": angebot.get("customer_id")}, {"_id": 0, "customer_number": 1, "company": 1}) or {}
        print(f"{angebot.get('quote_number') or gruppe['_id']}  Kunde {kunde.get('customer_number') or '-'}"
              f" {kunde.get('company') or ''}".rstrip())
        async for ab in db.order_confirmations.find(
                {"sales_quote_id": gruppe["_id"]},
                {"_id": 0, "id": 1, "confirmation_number": 1, "status": 1, "order_number": 1,
                 "transport_costs": 1}).sort("created_at", 1):
            rechnungen = await db.invoices.find(
                {"order_confirmation_id": ab["id"], "invoice_type": "outgoing",
                 "is_storno": {"$ne": True}},
                {"_id": 0, "invoice_number": 1, "status": 1, "transport_costs": 1}).to_list(50)
            mit_fracht = [r for r in rechnungen if _betrag(r.get("transport_costs")) > 0
                          and r.get("status") != "storniert"]
            rechnungen_mit_fracht += len(mit_fracht)
            liste = ", ".join(f"{r.get('invoice_number')} Fracht {_betrag(r.get('transport_costs')):.2f}"
                              for r in rechnungen) or "keine Rechnung"
            print(f"    {ab.get('confirmation_number')}  status={ab.get('status')}"
                  f"  Bestellung {ab.get('order_number') or '-'}"
                  f"  Fracht am Beleg {_betrag(ab.get('transport_costs')):.2f}  -> {liste}")

    print()
    print(f"{angebote} Angebot(e) mit mehr als einer AB, {rechnungen_mit_fracht} Rechnung(en) "
          "mit Fracht darunter")
    client.close()
    return 1 if angebote else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
