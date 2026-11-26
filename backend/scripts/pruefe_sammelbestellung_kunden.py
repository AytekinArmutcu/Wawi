"""
Pruefung: Verpackungspositionen von Sammelbestellungen mit falschem Kunden
(2026-11-26, CLAUDE.md 5.1c) - **liest nur, schreibt nie** (es gibt keinen
Schreibmodus).

Context:
    Bis 2026-11-26 bekam jede Verpackungsposition einer Sammelbestellung den
    Kunden des Bestellkopfs - den der ersten Quelle. Ware weiterer Kunden lief
    damit unter dem ersten: auf Pickliste, Lieferschein und Rechnung, mit
    dessen Etiketten; eine Lager-Nachbestellung kam nie im Lagerbestand an.
    Seitdem traegt jede Position den Kunden ihrer Quellbestellung. Bestand wird
    nicht repariert (Entscheidung des Betreibers) - dieses Skript zeigt ihn.

This check:
    Sammelbestellungen (``merged_from``) mit mehr als einem Quellkunden. Je
    Verpackungsposition, deren Kunde nicht der ihrer Quellbestellung ist:
    Sammelbestellung, Position (Nummer, Produkt), Kunde an der Position,
    richtiger Kunde, Status, Fracht, Lieferschein, Rechnung. Exit-Code 0
    ohne Fund, 1 mit Fund.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_sammelbestellung_kunden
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


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]

    funde = sammelbestellungen = 0
    async for sammel in db.purchase_orders.find(
            {"merged_from": {"$exists": True, "$nin": [None, []]}},
            {"_id": 0, "id": 1, "order_number": 1, "items": 1, "merged_from": 1}):
        quellen = {q["order_number"]: q for q in await db.purchase_orders.find(
            {"order_number": {"$in": list(sammel["merged_from"])}},
            {"_id": 0, "order_number": 1, "customer_id": 1, "customer_name": 1},
        ).to_list(len(sammel["merged_from"]))}
        kunden = {q.get("customer_id") for q in quellen.values()}
        if len(kunden) <= 1:
            continue
        sammelbestellungen += 1
        positionen = {it.get("position_number"): it for it in sammel.get("items") or []
                      if isinstance(it, dict)}
        async for pi in db.packing_items.find(
                {"purchase_order_id": sammel["id"]},
                {"_id": 0, "position_number": 1, "article_name": 1, "customer_id": 1,
                 "customer_name": 1, "status": 1, "freight_group_id": 1, "delivery_note_id": 1,
                 "id": 1, "origin_customer_id": 1}):
            item = positionen.get(pi.get("position_number")) or {}
            quelle = quellen.get(item.get("source_order_number")) or {}
            richtig_id = quelle.get("customer_id") or item.get("source_customer_id")
            if not richtig_id or richtig_id == pi.get("customer_id"):
                continue
            # Bewusst ins Lager geschickt ("Zum Lager schicken", CLAUDE.md
            # 5.5a): die Position traegt den Lager-Kunden, der richtige steht
            # als Herkunft daneben - kein Fund.
            if pi.get("origin_customer_id") == richtig_id:
                continue
            funde += 1
            fracht = await db.registered_freight.find_one(
                {"packing_item_ids": pi.get("id")},
                {"_id": 0, "id": 1, "freight_number": 1, "delivery_note_id": 1})
            lieferschein = None
            ls_id = pi.get("delivery_note_id") or (fracht or {}).get("delivery_note_id")
            if ls_id:
                lieferschein = await db.delivery_notes.find_one(
                    {"id": ls_id}, {"_id": 0, "delivery_note_number": 1})
            rechnung = await db.invoices.find_one(
                {"freight_id": (fracht or {}).get("id")}, {"_id": 0, "invoice_number": 1}
            ) if fracht else None
            richtig_name = quelle.get("customer_name") or item.get("source_customer_name") or richtig_id
            print(f"{sammel.get('order_number')}  Pos. {pi.get('position_number')} "
                  f"{pi.get('article_name') or ''}".rstrip())
            print(f"    Kunde an der Position: {pi.get('customer_name') or pi.get('customer_id')}"
                  f"  ->  richtig: {richtig_name}")
            print(f"    Status {pi.get('status') or '-'}"
                  f"  Fracht {(fracht or {}).get('freight_number') or ('ja' if fracht else '-')}"
                  f"  Lieferschein {(lieferschein or {}).get('delivery_note_number') or '-'}"
                  f"  Rechnung {(rechnung or {}).get('invoice_number') or '-'}")

    print()
    print(f"{sammelbestellungen} Sammelbestellung(en) mit mehreren Kunden, "
          f"{funde} Verpackungsposition(en) mit falschem Kunden")
    client.close()
    return 1 if funde else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
