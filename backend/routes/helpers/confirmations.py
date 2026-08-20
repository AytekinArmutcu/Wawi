"""Auftragsbestätigung ↔ Bestellung ↔ Angebot: eine Stelle für die Zuordnung.

Die AB entstand ursprünglich **nur** aus der Bestellung — das Modell führte
`purchase_order_id` als Pflichtfeld und kannte gar kein Angebotsfeld. Seit es
den Weg „Angebot → Auftragsbestätigung" gibt, stimmt das nicht mehr: eine AB
kann an der Bestellung hängen, am Angebot, oder an beidem.

Wer eine AB zu einer Bestellung sucht, darf sich deshalb nicht auf
`purchase_order_id` allein verlassen. `find_confirmation_for_order` prüft
zuerst die Bestellung und fällt dann auf das Angebot zurück — dort aber
**nur auf herrenlose ABs** (ohne `purchase_order_id`). Eine AB, die bereits zu
einer *anderen* Bestellung desselben Angebots gehört, ist nicht die gesuchte:
bei mehreren Lieferanten entsteht je Bestellung eine eigene.
"""
from pymongo import ReturnDocument

# Felder, über die eine AB einem Angebot zugeordnet ist. `quote_id` ist die
# ältere Schreibweise und steht noch an Altbeständen.
_QUOTE_KEYS = ("sales_quote_id", "quote_id")

_ORPHAN = {"$in": [None, ""]}


def quote_id_of(doc: dict) -> str | None:
    """Angebots-ID eines Belegs (Bestellung oder AB), beide Schreibweisen."""
    for key in _QUOTE_KEYS:
        value = (doc or {}).get(key)
        if value:
            return value
    return None


async def find_confirmation_for_order(db, order: dict, projection: dict | None = None):
    """Die Auftragsbestätigung zu einer Bestellung — oder ``None``.

    1. über `purchase_order_id`,
    2. sonst über das Angebot, aber nur eine AB **ohne** Bestellbezug.

    Ohne Schritt 2 blieb eine direkt aus dem Angebot erzeugte AB für den
    Wareneingang und die Logistik unsichtbar: die Verpackungspositionen trugen
    dann weder `order_confirmation_id` noch `confirmation_number`.
    """
    proj = projection if projection is not None else {"_id": 0}
    order_id = (order or {}).get("id")
    if order_id:
        found = await db.order_confirmations.find_one({"purchase_order_id": order_id}, proj)
        if found:
            return found

    quote_id = quote_id_of(order)
    if not quote_id:
        return None
    return await db.order_confirmations.find_one(
        {"sales_quote_id": quote_id, "purchase_order_id": _ORPHAN}, proj
    )


async def adopt_orphan_confirmation(db, order: dict):
    """Eine herrenlose AB des Angebots an diese Bestellung binden.

    Der Fall: jemand hat die AB direkt aus dem Angebot erzeugt und setzt die
    Bestellung danach auf „bestellt". Ohne diese Übernahme entstünde eine
    **zweite** AB zum selben Vorgang — mit denselben Positionen, aber eigener
    Nummer. Stattdessen bekommt die vorhandene den Bestellbezug nachgetragen.

    Die Positionen bleiben unangetastet: sie stammen aus dem Angebot und sind
    damit vollständiger als das, was die Bestellung führt (Lagerware steht gar
    nicht darin). Gibt die übernommene AB zurück, sonst ``None``.
    """
    quote_id = quote_id_of(order)
    if not quote_id or not order.get("id"):
        return None

    result = await db.order_confirmations.find_one_and_update(
        {"sales_quote_id": quote_id, "purchase_order_id": _ORPHAN},
        {"$set": {
            "purchase_order_id": order["id"],
            "order_number": order.get("order_number"),
        }},
        projection={"_id": 0},
        return_document=ReturnDocument.AFTER,
    )
    return result


async def confirmations_for_quote(db, quote_id: str, projection: dict | None = None) -> list:
    """Alle Auftragsbestätigungen eines Angebots (für den Doppelschutz)."""
    if not quote_id:
        return []
    proj = projection if projection is not None else {"_id": 0, "items": 0}
    return await db.order_confirmations.find({"sales_quote_id": quote_id}, proj).to_list(100)


def quote_position_numbers(items) -> set:
    """Angebots-Positionsnummern einer Positionsliste.

    Bestellung und AB nummerieren fortlaufend neu (übersprungene Lagerware
    hinterließe sonst eine Lücke); die Nummer im Angebot steht in
    `quote_position_number`. Nur ältere Belege haben sie nicht — dort *ist*
    `position_number` die des Angebots.
    """
    numbers = set()
    for item in items or []:
        if not isinstance(item, dict):
            continue
        number = item.get("quote_position_number") or item.get("position_number")
        if number is not None:
            numbers.add(number)
    return numbers


async def order_positions_already_confirmed(db, order: dict) -> bool:
    """Sind die Positionen dieser Bestellung schon in einer AB des Angebots?

    Der Fall entsteht, wenn jemand erst „Angebot → Auftragsbestätigung" nutzt
    (diese AB deckt das **ganze** Angebot ab) und danach die Bestellungen auf
    „bestellt" setzt. Die erste übernimmt die herrenlose AB
    (`adopt_orphan_confirmation`); bei mehreren Lieferanten fände die zweite
    keine mehr und legte eine an, deren Positionen längst bestätigt sind.

    Im Normalfall — je Bestellung eine eigene AB — greift das nicht: dort
    tragen die ABs disjunkte Angebotspositionen.
    """
    quote_id = quote_id_of(order)
    eigene = quote_position_numbers(order.get("items"))
    if not quote_id or not eigene:
        return False

    bestaetigt: set = set()
    async for other in db.order_confirmations.find(
        {"sales_quote_id": quote_id},
        {"_id": 0, "items.quote_position_number": 1, "items.position_number": 1},
    ):
        bestaetigt |= quote_position_numbers(other.get("items"))

    return eigene <= bestaetigt
