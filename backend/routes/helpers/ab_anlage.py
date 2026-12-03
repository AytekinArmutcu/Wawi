"""
Eine Auftragsbestaetigung je Angebot (seit 2026-11-26, CLAUDE.md 5.5e).

Bis dahin entstand die AB auf zwei Wegen mit zwei Inhalten:

* „Angebot -> Auftragsbestaetigung“ (`sales.convert-to-confirmation`): ueber
  das ganze Angebot, herrenlos;
* „Bestellt“ (`purchase.update_purchase_order`): je Bestellung eine AB, nur
  mit deren Positionen - bei zwei Lieferanten bekam der Kunde zwei ABs, jede
  mit der vollen Fracht und jede pruefte die Frei-Haus-Grenze nur fuer ihren
  Teil. Und nach dem ersten Weg fand die **zweite** Bestellung die AB nicht
  mehr: ihre Verpackungspositionen trugen keine AB, die Rechnung aus ihrem
  Lieferschein kam ohne Preis.

Entscheidung des Betreibers: aus einem Angebot entsteht fuer den Kunden
**genau eine** AB, gleich auf wie viele Bestellungen es sich verteilt. Bei
einer Sammelbestellung behaelt jeder Kunde seine eigene AB aus seinem
Angebot.

Die Regel:

* **anlegen** (`ab_aus_angebot`) - beide Wege bauen die AB **hier**, ueber
  alle freigegebenen Positionen des Angebots, mit dessen Fracht, Verkaeufer,
  Notizen und Kundendaten;
* **anhaengen** (`ab_anhaengen`) - gibt es zum Angebot schon eine AB, haengt
  „Bestellt“ die Bestellung an sie an: ``purchase_order_ids`` und
  ``order_numbers`` (Listen) tragen alle Bestellungen,
  ``purchase_order_id``/``order_number`` bleiben die der ersten (Bestand,
  Unique-Index ``confirmation_purchase_order``).

Die Leser gehen von einer Bestellung zur AB ueber
`confirmations.find_confirmation_for_order` (bzw. `ab_zur_bestellposition`
fuer eine Position einer Sammelbestellung).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from pymongo.errors import DuplicateKeyError

from utils.address import backfill_customer_data
from utils.preiszeilen import fuer_folgebeleg
from utils.pricing import effective_quantity, invoice_position_price, recalculate_totals

from .notizen import interne_notiz
from .numbering import generate_confirmation_number
from .pricing import belegfracht, load_cliche_multipliers
from .verkaeufer import verkaeufer_fuer_ab

_ORPHAN = {"$in": [None, ""]}


def ab_positionen(quote: dict) -> list:
    """Die Positionen der AB: jede **freigegebene** Angebotsposition
    (``approved`` nicht ``False``; Lagerware eingeschlossen) mit der
    freigegebenen Menge (`effective_quantity`) und ihrer
    Angebots-Positionsnummer (``quote_position_number``) - darueber finden
    Wareneingang und Rechnung die Position wieder (`ab_position_zur_verpackung`).
    Die Positionsnummer bleibt die des Angebots, das der Kunde kennt.

    ``total_price`` ist der Betrag der freigegebenen Menge zum Preis der
    gewaehlten Preiszeile (`invoice_position_price`, dieselbe Quelle wie
    AB-PDF und Rechnung, CLAUDE.md 5.6b). Bis 2026-11-27 wurde er vom Angebot
    kopiert - dort steht Basismenge x Basispreis, und die AB-Detailseite
    summierte beim Bearbeiten diesen Betrag (20.000 Stueck zu 70 EUR
    freigegeben, auf der Seite 1.000 EUR statt 1.400 EUR).

    ``offered_spec`` (die angebotene Hauptauswahl) bleibt am Angebot: die AB
    traegt die **gewaehlte** Spezifikation in den Hauptfeldern
    (`utils.preiszeilen.fuer_folgebeleg`), sonst zeigte die gemeinsame
    Positionskarte dort das Angebotene."""
    return [{**fuer_folgebeleg(qi), "quantity": effective_quantity(qi),
             "total_price": invoice_position_price(qi)[1],
             "quote_position_number": qi.get("position_number")}
            for qi in quote.get("items") or []
            if isinstance(qi, dict) and qi.get("approved") is not False]


async def ab_aus_angebot(db, quote: dict, angelegt_von: str, *, status: str,
                         bindung: dict | None = None, weitere: list | None = None) -> dict:
    """Die AB eines Angebots anlegen und zurueckgeben - **die** Fassung fuer
    „Angebot -> AB“ (``status="draft"``, ohne Bestellung) und „Bestellt“
    (``status="confirmed"``, ``bindung`` = die Bestellung).

    ``bindung`` wird ``purchase_order_id``/``order_number`` (bei einer
    Sammelbestellung die Quellbestellung dieses Angebots, damit der
    Unique-Index je Bestellung eine AB haelt), ``weitere`` kommen nur in die
    Listen. Die Belegnummer wird hier gezogen - der Aufrufer prueft vorher.
    """
    items = ab_positionen(quote)
    customer = (await db.customers.find_one({"id": quote["customer_id"]}, {"_id": 0})
                if quote.get("customer_id") else None)
    # Frei Haus ueber die Positionen der AB mit ihrer bestaetigten Menge -
    # dieselbe Frage, die spaeter Rechnung und Lieferschein der AB stellen
    # (CLAUDE.md 5.6b).
    subtotal, tax_amount, total_amount = recalculate_totals(
        items, quote_status=quote.get("status"),
        cliche_multipliers=await load_cliche_multipliers(db), customer=customer,
        transport_costs=await belegfracht(db, {**quote, "items": items}, bestaetigt=True))

    resolved = {"delivery_address": quote.get("delivery_address"),
                "payment_terms": quote.get("payment_terms"),
                "delivery_terms": quote.get("delivery_terms")}
    backfill_customer_data(resolved, customer)

    bestellungen = [b for b in [bindung, *(weitere or [])] if isinstance(b, dict) and b.get("id")]
    confirmation = {
        "id": str(uuid.uuid4()),
        "confirmation_number": await generate_confirmation_number(),
        "project_number": quote.get("project_number"),
        "sales_quote_id": quote.get("id"),
        "quote_number": quote.get("quote_number"),
        "purchase_order_id": (bindung or {}).get("id"),
        "order_number": (bindung or {}).get("order_number"),
        "purchase_order_ids": list(dict.fromkeys(b["id"] for b in bestellungen)),
        "order_numbers": list(dict.fromkeys(b.get("order_number") for b in bestellungen
                                            if b.get("order_number"))),
        "customer_id": quote.get("customer_id"),
        "customer_name": quote.get("customer_name"),
        "items": items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "delivery_address": resolved["delivery_address"],
        "payment_terms": resolved.get("payment_terms"),
        "delivery_terms": resolved.get("delivery_terms"),
        "transport_costs": quote.get("transport_costs"),
        "transport_provider": quote.get("transport_provider"),
        "transport_calculation_data": quote.get("transport_calculation_data"),
        "notes": quote.get("notes"),
        # „Aus Angebot: …", eine fruehere Herkunft bleibt (CLAUDE.md 5.1d).
        "internal_notes": interne_notiz(quote.get("internal_notes"), "Aus Angebot"),
        "status": status,
        "created_at": datetime.now(timezone.utc),
        "created_by": angelegt_von,
        # Der Verkaeufer des Angebots (CLAUDE.md 5.11).
        "seller_id": await verkaeufer_fuer_ab(db, quote.get("id"), angelegt_von),
    }
    await db.order_confirmations.insert_one(confirmation)
    return confirmation


async def ab_anhaengen(db, ab: dict, bindung: dict, weitere: list | None = None) -> dict:
    """Bestellungen an eine vorhandene AB haengen und sie neu gelesen zurueckgeben.

    ``purchase_order_ids``/``order_numbers`` bekommen alle (auch die bisherige
    erste, wenn die Listen noch fehlen - Bestand). Eine herrenlose AB (aus
    „Angebot -> AB“) bekommt ausserdem ``bindung`` als ``purchase_order_id``
    - bedingt, nur solange sie herrenlos ist; traegt eine andere AB diese
    Bestellung schon (Bestand), bleibt das Feld leer, die Liste genuegt.
    """
    bestellungen = [b for b in [bindung, *(weitere or [])] if isinstance(b, dict) and b.get("id")]
    ids = [ab.get("purchase_order_id")] + [b["id"] for b in bestellungen]
    nummern = [ab.get("order_number")] + [b.get("order_number") for b in bestellungen]
    await db.order_confirmations.update_one(
        {"id": ab["id"]},
        {"$addToSet": {"purchase_order_ids": {"$each": [i for i in ids if i]},
                       "order_numbers": {"$each": [n for n in nummern if n]}},
         "$set": {"updated_at": datetime.now(timezone.utc)}})
    if bindung and not ab.get("purchase_order_id"):
        try:
            await db.order_confirmations.update_one(
                {"id": ab["id"], "purchase_order_id": _ORPHAN},
                {"$set": {"purchase_order_id": bindung["id"],
                          "order_number": bindung.get("order_number")}})
        except DuplicateKeyError:
            pass
    return await db.order_confirmations.find_one({"id": ab["id"]}, {"_id": 0})


async def vorhandene_ab_des_angebots(db, quote_id: str, order_ids, positionen) -> tuple:
    """Woran „Bestellt“ eine Bestellung dieses Angebots haengt: ``(ab, art)``.

    ``art`` sagt, warum - der Aufrufer behandelt die Faelle ausdruecklich:

    * ``"eigene"`` - die AB, an der die Bestellung schon haengt
      (``purchase_order_id`` oder in ``purchase_order_ids``);
    * ``"herrenlos"`` - die AB aus „Angebot -> AB“ ohne Bestellbezug; sie wird
      **ohne Deckungspruefung** uebernommen (sie traegt das ganze Angebot, wie
      frueher `adopt_orphan_confirmation`);
    * ``"deckend"`` - unter allen ABs des Angebots die aelteste, die die
      Angebotspositionen dieser Bestellung traegt (`ab_mit_den_positionen`;
      eine AB je Angebot, oder Bestand mit Teil-ABs und eine Nachproduktion
      zu einer ihrer Positionen);
    * ``"keine_deckt"`` - es gibt ABs, aber keine traegt diese Positionen
      (Bestand: je Bestellung eine Teil-AB) - ``ab`` ist ``None``;
    * ``None`` - das Angebot hat noch gar keine AB.

    ``positionen`` sind die Positionen der Bestellung zu **diesem** Angebot
    (bei einer Sammelbestellung die der Quelle); ohne Positionen gilt die
    aelteste AB (Rueckfall wie bisher).
    """
    from .confirmations import ab_mit_den_positionen

    ids = [i for i in order_ids or [] if isinstance(i, str) and i]
    if ids:
        eigene = await db.order_confirmations.find_one(
            {"sales_quote_id": quote_id,
             "$or": [{"purchase_order_id": {"$in": ids}}, {"purchase_order_ids": {"$in": ids}}]},
            {"_id": 0})
        if eigene:
            return eigene, "eigene"
    herrenlos = await db.order_confirmations.find_one(
        {"sales_quote_id": quote_id, "purchase_order_id": _ORPHAN}, {"_id": 0})
    if herrenlos:
        return herrenlos, "herrenlos"
    if positionen:
        deckend = await ab_mit_den_positionen(db, quote_id, {"items": positionen})
        if deckend:
            return deckend, "deckend"
    alle = await db.order_confirmations.find(
        {"sales_quote_id": quote_id}, {"_id": 0}).sort("created_at", 1).to_list(1)
    if not alle:
        return None, None
    if positionen:
        return None, "keine_deckt"
    return alle[0], "deckend"
