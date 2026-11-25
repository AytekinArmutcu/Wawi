"""
Pruefung: Bestellpositionen mit einem Betrag, der nicht Menge × EK ist
(2026-11-25, CLAUDE.md 5.5g) - **liest nur, schreibt nie** (es gibt keinen
Schreibmodus).

Context:
    Der Positionsbetrag einer Bestellung (``items[].total_price``) ist Menge ×
    Einkaufspreis je 1.000, ohne EK 0 (``utils/pricing.bestellposition_betrag``).
    Er steht auf dem Bestell-PDF als „Betrag“ und geht in ``total_amount``.
    Bis 2026-11-25 (`34ba4d94`) setzte ``convert-to-purchase-order`` einer
    Position **ohne EK** den VK × Menge bzw. den Betrag der Angebotsposition -
    den **Kundenbetrag**. Hat eine solche Bestellung den Lieferanten erreicht,
    hat er unseren Verkaufspreis gesehen.

    ``scripts/repair_bestellsummen`` deckt das nicht ab: es rechnet die
    Positionsbetraege nur bei Nachproduktionen neu und sonst nur
    ``total_amount`` aus den (falschen) Positionsbetraegen.

This check:
    Je Bestellposition ``erwartet = bestellposition_betrag(Menge, EK)`` mit der
    bestellten Menge der Position (Teillieferungen aendern den Betrag nicht).
    Gemeldet wird, was um mehr als einen Cent abweicht, in zwei Gruppen:

    * ``A ohne EK, mit Betrag`` - der Verdachtsfall „Kundenbetrag“;
    * ``B EK da, Betrag weicht ab``.

    Je Zeile: Bestellnummer, Status, Lieferant, Position, Menge, EK,
    gespeicherter und erwarteter Betrag, dazu

    * ``=Angebot`` - der Betrag entspricht dem der Angebotsposition (ueber
      ``sales_quote_id`` und ``quote_position_number``/``position_number``)
      bzw. Menge × VK des Angebots: dann war es sicher der Kundenbetrag;
    * ``BEIM LIEFERANTEN`` - die Bestellung war bestellt
      (``ordered``/``delivered``/``completed``), traegt ``sent_at`` oder steht
      im Versandprotokoll (``sent_emails``, ``document_type`` =
      ``purchase_order``). Das ist die Frage des Betreibers: bei welchen
      Bestellungen hat ein Lieferant den Kundenbetrag gesehen?
    * ``Nachproduktion`` - Altbestand vor 2026-10-21 rechnete aus dem VK je
      Stueck; ``repair_bestellsummen --apply`` korrigiert die mit EK.

    Bewusst **nicht** verdaechtigt:

    * Quellen einer Sammelbestellung (``merged_into``): ihre Positionen stehen
      unveraendert in der Sammelbestellung und werden dort geprueft - sonst
      erschiene jede doppelt. Die Sammelbestellung selbst wird geprueft
      (``Sammel`` an der Zeile), sie geht an den Lieferanten.
    * Klischee und Fracht - sie sind kein Positionsbetrag (``cliche_costs``
      liegt neben ``total_price``, Fracht steht an keiner Bestellposition).
    * Lagerware - eine Angebotsposition mit ``is_stock_item`` wird nicht
      bestellt.

    Am Ende die Zahlen je Gruppe. Exit-Code 0 ohne Fund, 1 mit Fund.

Running (auf dem Server im Backend-Container):
    docker exec wawi_backend python -m scripts.pruefe_bestellbetraege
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

from utils.pricing import bestellposition_betrag  # noqa: E402

#: Ab hier gilt ein Betrag als abweichend (Rundung auf Cent zugelassen).
TOLERANZ = 0.011

#: Status, in denen die Bestellung beim Lieferanten war.
BEIM_LIEFERANTEN = ("ordered", "delivered", "completed")

#: Wie bei `repair_bestellsummen`.
QUELLE_NACHPRODUKTION = "reorder_from_incoming"


def _zahl(wert) -> float:
    try:
        return float(wert or 0)
    except (TypeError, ValueError):
        return 0.0


def _gleich(a, b) -> bool:
    return abs(_zahl(a) - _zahl(b)) <= TOLERANZ


def ist_nachproduktion(order: dict, nummern: set) -> bool:
    """Wie `repair_bestellsummen.ist_nachproduktion`."""
    if order.get("source") == QUELLE_NACHPRODUKTION:
        return True
    eltern = order.get("parent_order_number")
    nummer = order.get("order_number") or ""
    return bool(eltern) and eltern in nummern and nummer.startswith(f"{eltern}-")


def _angebotsposition(angebot: dict | None, item: dict) -> dict | None:
    if not angebot:
        return None
    nummer = item.get("quote_position_number") or item.get("position_number")
    return next((p for p in angebot.get("items") or []
                 if isinstance(p, dict) and p.get("position_number") == nummer), None)


def _kundenbetraege(position: dict | None, menge) -> list:
    """Was als Kundenbetrag einer Angebotsposition in Frage kommt: ihr
    ``total_price`` und Menge × VK (``selected_vk_per_1000`` der freigegebenen
    Variante, ``sales_price_per_1000``, ``price_per_1000``)."""
    if not position:
        return []
    werte = [_zahl(position.get("total_price"))]
    vks = [position.get("sales_price_per_1000"), position.get("price_per_1000")]
    gewaehlt = position.get("selected_quantity")
    for variante in position.get("variants") or []:
        if isinstance(variante, dict) and variante.get("selected_vk_per_1000") and (
                gewaehlt is None or variante.get("quantity") == gewaehlt):
            vks.append(variante.get("selected_vk_per_1000"))
    werte += [round(_zahl(menge) * _zahl(vk) / 1000, 2) for vk in vks if _zahl(vk)]
    return [w for w in werte if w]


async def pruefen(db, *, ausgabe=print) -> dict:
    """``{"A": [...], "B": [...], "uebersprungen": n, "beim_lieferanten": n}``.
    Auch vom Test benutzt; schreibt nichts."""
    nummern = {o["order_number"] async for o in db.purchase_orders.find(
        {}, {"_id": 0, "order_number": 1}) if o.get("order_number")}
    versendet = {e.get("document_id") async for e in db.sent_emails.find(
        {"document_type": "purchase_order"}, {"_id": 0, "document_id": 1})}
    angebote: dict = {}
    funde = {"A": [], "B": []}
    uebersprungen = 0

    async for order in db.purchase_orders.find({}, {"_id": 0}).sort("order_number", 1):
        if order.get("merged_into"):
            uebersprungen += 1
            continue
        beim_lieferanten = (order.get("status") in BEIM_LIEFERANTEN or bool(order.get("sent_at"))
                            or order.get("id") in versendet)
        merkmale = []
        if ist_nachproduktion(order, nummern):
            merkmale.append("Nachproduktion")
        if order.get("merged_from"):
            merkmale.append("Sammel")
        quote_id = order.get("sales_quote_id") or order.get("quote_id")
        for item in order.get("items") or []:
            if not isinstance(item, dict):
                continue
            menge = item.get("quantity")
            ek = _zahl(item.get("purchase_price_per_1000"))
            gespeichert = _zahl(item.get("total_price"))
            erwartet = bestellposition_betrag(menge, ek)
            if _gleich(gespeichert, erwartet):
                continue
            gruppe = "B" if ek else "A"
            hinweise = list(merkmale)
            if quote_id and not item.get("source_order_number"):
                if quote_id not in angebote:
                    angebote[quote_id] = await db.sales_quotes.find_one(
                        {"id": quote_id}, {"_id": 0, "items": 1})
                position = _angebotsposition(angebote[quote_id], item)
                if any(_gleich(gespeichert, k) for k in _kundenbetraege(position, menge)):
                    hinweise.append("=Angebot")
            if beim_lieferanten:
                hinweise.append("BEIM LIEFERANTEN")
            zeile = {
                "bestellung": order.get("order_number"), "status": order.get("status"),
                "lieferant": item.get("supplier_name") or order.get("supplier_name"),
                "position": item.get("position_number"), "menge": menge, "ek": ek or None,
                "gespeichert": gespeichert, "erwartet": erwartet, "hinweise": hinweise,
                "beim_lieferanten": beim_lieferanten,
            }
            funde[gruppe].append(zeile)
            ausgabe(f"  {gruppe} {zeile['bestellung']} [{zeile['status']}] {zeile['lieferant'] or '-'}"
                    f" Pos. {zeile['position']}: Menge {menge}, EK {ek or '-'},"
                    f" Betrag {gespeichert:.2f} statt {erwartet:.2f}"
                    + (f"  ({', '.join(hinweise)})" if hinweise else ""))
    return {**funde, "uebersprungen": uebersprungen,
            "beim_lieferanten": len({z["bestellung"] for g in funde.values() for z in g
                                     if z["beim_lieferanten"]})}


async def main() -> int:
    client = AsyncIOMotorClient(os.environ["MONGO_URL"])
    db = client[os.environ.get("DB_NAME", "business_central")]
    try:
        print("Pruefung der Positionsbetraege (liest nur).\n")
        ergebnis = await pruefen(db)
        a, b = ergebnis["A"], ergebnis["B"]
        print()
        print(f"A ohne EK, mit Betrag:        {len(a)} Position(en)"
              f", davon {sum('=Angebot' in z['hinweise'] for z in a)} = Angebotsbetrag")
        print(f"B EK da, Betrag weicht ab:    {len(b)} Position(en)")
        print(f"Bestellungen beim Lieferanten mit Fund: {ergebnis['beim_lieferanten']}")
        print(f"Quellen von Sammelbestellungen uebersprungen: {ergebnis['uebersprungen']}")
        if not a and not b:
            print("\nKein Fund - jeder Positionsbetrag ist Menge × EK.")
            return 0
        return 1
    finally:
        client.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
