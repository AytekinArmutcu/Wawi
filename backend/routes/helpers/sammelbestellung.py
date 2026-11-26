"""
Kunde und Auftrag einer Position in einer Sammelbestellung (seit 2026-11-26,
CLAUDE.md 5.1c).

Eine Sammelbestellung buendelt Bestellungen mehrerer Kunden beim selben
Lieferanten. Ihr Kopf traegt Kunde, Angebot und Projektnummer der **ersten**
Quelle (`purchase.combine_purchase_orders`). Bis 2026-11-26 lasen Wareneingang,
"an die Logistik geben", Muster, Abweichungs-Mail und Nachproduktion daraus -
die Ware aller Kunden lief unter dem ersten: auf Pickliste, Lieferschein und
Rechnung, mit dessen Etiketten, Palettentyp und KW-Wunsch; eine
Lager-Nachbestellung kam nie im Lagerbestand an.

`quelle_der_bestellposition` liefert fuer eine Position, wohin sie gehoert:
bei einer Sammelbestellung aus ihrer Quellbestellung (``source_order_number``),
sonst aus dem Kopf. Fehlt die Quellbestellung (geloescht, Bestand), gelten
``source_customer_id``/``source_customer_name`` der Position, sonst der Kopf -
die Funktion bricht nie ab.
"""
from __future__ import annotations

from .confirmations import quote_id_of


def _aus(bestellung: dict) -> dict:
    return {
        "customer_id": bestellung.get("customer_id"),
        "customer_name": bestellung.get("customer_name"),
        "quote_id": quote_id_of(bestellung),
        "project_number": bestellung.get("project_number"),
        "bestellung": bestellung,
    }


async def quelle_der_bestellposition(db, order: dict, item: dict, cache: dict | None = None) -> dict:
    """``{customer_id, customer_name, quote_id, project_number, bestellung}``
    fuer eine Position von ``order``.

    ``bestellung`` ist die Quellbestellung (bei einer Sammelbestellung), sonst
    ``order`` selbst. ``cache`` haelt Quellbestellungen ueber eine Schleife.
    """
    order = order or {}
    quelle = item.get("source_order_number") if isinstance(item, dict) else None
    if not (quelle and order.get("merged_from")):
        return _aus(order)
    cache = {} if cache is None else cache
    if ("quelle", quelle) not in cache:
        cache[("quelle", quelle)] = await db.purchase_orders.find_one(
            {"order_number": quelle}, {"_id": 0})
    src = cache[("quelle", quelle)]
    if src:
        return _aus(src)
    # Quellbestellung fehlt: der Kunde steht an der Position, Angebot und
    # Projekt nicht - dann die des Kopfes nur, wenn der Kunde derselbe ist.
    kunde = item.get("source_customer_id")
    if kunde and kunde != order.get("customer_id"):
        return {"customer_id": kunde, "customer_name": item.get("source_customer_name"),
                "quote_id": None, "project_number": None, "bestellung": order}
    return _aus(order)
