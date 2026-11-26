"""Auftragsbestätigung ↔ Bestellung ↔ Angebot: eine Stelle für die Zuordnung.

Die AB entstand ursprünglich **nur** aus der Bestellung — das Modell führte
`purchase_order_id` als Pflichtfeld und kannte gar kein Angebotsfeld. Seit es
den Weg „Angebot → Auftragsbestätigung" gibt, stimmt das nicht mehr: eine AB
kann an der Bestellung hängen, am Angebot, oder an beidem.

Wer eine AB zu einer Bestellung sucht, darf sich deshalb nicht auf
`purchase_order_id` allein verlassen. `find_confirmation_for_order` prüft
zuerst die Bestellung (`purchase_order_id`, dann `purchase_order_ids`) und
fällt dann auf das Angebot zurück: die herrenlose AB, sonst die einzige.

Seit 2026-11-26 gibt es **eine AB je Angebot** (`helpers/ab_anlage`): weitere
Bestellungen desselben Angebots hängen in `purchase_order_ids`. Bestand mit
zwei ABs (je Bestellung eine) bleibt lesbar: jede Bestellung findet ihre
eigene zuerst.
"""
import asyncio
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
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
    quote_id = quote_id_of(order)
    if order_id:
        found = await db.order_confirmations.find_one({"purchase_order_id": order_id}, proj)
        if found:
            return found
        # Seit 2026-11-26 eine AB je Angebot (`helpers/ab_anlage`): weitere
        # Bestellungen stehen in `purchase_order_ids`. Bei einer
        # Sammelbestellung haengt sie an mehreren ABs (je Angebot eine) - zuerst
        # die des Angebots im Kopf; die der einzelnen Positionen liefert
        # `ab_zur_bestellposition`.
        angehaengt = await db.order_confirmations.find(
            {"purchase_order_ids": order_id}, proj).to_list(50)
        if angehaengt:
            return next((a for a in angehaengt if quote_id_of(a) == quote_id), angehaengt[0])

    if not quote_id:
        return None
    herrenlos = await db.order_confirmations.find_one(
        {"sales_quote_id": quote_id, "purchase_order_id": _ORPHAN}, proj
    )
    if herrenlos:
        return herrenlos
    # Bestand vor 2026-11-26: eine AB aus dem Angebot, die die **erste**
    # Bestellung uebernommen hat - die zweite fand sie nie; oder zwei Teil-ABs
    # (je Bestellung eine) und eine weitere Bestellung zu einer ihrer
    # Positionen (Nachproduktion). Gesucht wird die AB, die **die Positionen
    # dieser Bestellung traegt** (`ab_deckt_bestellung`), bei mehreren die
    # aelteste (`ab_mit_den_positionen`). Eine AB nur anderer Positionen ist
    # nie die gesuchte.
    return await ab_mit_den_positionen(db, quote_id, order, proj)


async def ab_mit_den_positionen(db, quote_id: str, order: dict, projection: dict | None = None):
    """Unter allen ABs des Angebots die aelteste, die die Angebotspositionen
    der Bestellung traegt - oder ``None``. Fuer Lesen
    (`find_confirmation_for_order`) und Schreiben (`ab_anlage`) dieselbe
    Regel."""
    proj = projection if projection is not None else {"_id": 0}
    alle = await db.order_confirmations.find({"sales_quote_id": quote_id}, proj).to_list(100)
    deckend = [a for a in alle if ab_deckt_bestellung(a, order)]
    deckend.sort(key=lambda a: str(a.get("created_at") or ""))
    return deckend[0] if deckend else None


def ab_deckt_bestellung(ab: dict, order: dict) -> bool:
    """Traegt die AB die Angebotspositionen dieser Bestellung? Ohne
    Positionen an der Bestellung laesst sich das nicht sagen: nein."""
    eigene = quote_position_numbers((order or {}).get("items"))
    return bool(eigene) and eigene <= quote_position_numbers((ab or {}).get("items"))


def bestellung_der_ab_filter(order_id: str) -> dict:
    """Filter auf die ABs, an denen eine Bestellung haengt - als erste
    (``purchase_order_id``) oder angehaengt (``purchase_order_ids``).
    Fuer Zugriffe, die **alle** wissen muessen (Loeschen der Bestellung)."""
    return {"$or": [{"purchase_order_id": order_id}, {"purchase_order_ids": order_id}]}


async def ab_zur_bestellposition(db, order: dict, item: dict, cache: dict | None = None):
    """Die AB fuer **eine Position** einer Bestellung.

    Eine Sammelbestellung (§5.1c) buendelt Positionen mehrerer Quellen; seit
    2026-11-26 hat jede Quelle ihre AB (je Angebot eine, eine Quelle ohne
    Angebot ihre eigene, `purchase._abs_bei_bestellt`), und jede traegt die
    Quellbestellung in ``purchase_order_id`` oder ``purchase_order_ids``. Die
    Position fuehrt ihre Quelle (``source_order_number``); gesucht wird die AB
    **dieser Quelle**. Gibt es keine, nur eine AB, die direkt an der
    Sammelbestellung haengt (``purchase_order_id``, Bestand) - nie die eines
    anderen Angebots, also eines anderen Kunden. Fuer jede andere Bestellung
    gilt `find_confirmation_for_order`. ``cache`` haelt Quellbestellungen und
    ABs ueber eine Schleife.
    """
    cache = {} if cache is None else cache
    quelle = (item or {}).get("source_order_number") if isinstance(item, dict) else None
    if quelle and order.get("merged_from"):
        if ("q", quelle) not in cache:
            src = await db.purchase_orders.find_one({"order_number": quelle}, {"_id": 0, "id": 1})
            ab = None
            if src and src.get("id"):
                ab = await db.order_confirmations.find_one(
                    {"$or": [{"purchase_order_id": src["id"]},
                             {"purchase_order_ids": src["id"]}]}, {"_id": 0})
            cache[("q", quelle)] = ab
        if cache[("q", quelle)]:
            return cache[("q", quelle)]
        if ("sammel",) not in cache:
            cache[("sammel",)] = await db.order_confirmations.find_one(
                {"purchase_order_id": order.get("id")}, {"_id": 0}) if order.get("id") else None
        return cache[("sammel",)]
    if ("bestellung",) not in cache:
        cache[("bestellung",)] = await find_confirmation_for_order(db, order)
    return cache[("bestellung",)]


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


# ============================================================================
# VERSANDTE WARE -> AB-POSITION (AUDIT.md #67)
# ============================================================================
#
# Wer aus versandter Ware eine Rechnung baut, muss je Verpackungsposition die
# AB-Position finden, deren Preis gilt. Bis 2026-09-24 geschah das ueber die
# `article_id` - im Vokabular dieses Systems das **Produkt**, nicht der
# Artikel (CLAUDE.md §11). Zwei Positionen desselben Produkts in verschiedenen
# Groessen fielen auf denselben Schluessel, und das Woerterbuch behielt die
# zuletzt eingetragene: die Rechnung bepreiste Position 1 mit dem Preis von
# Position 2 und beschrieb sie mit deren Massen.
#
# Der Schluessel, den das System selbst zwischen den Belegen benutzt, ist die
# **Angebots-Positionsnummer** (`quote_position_numbers` oben). Eine
# Verpackungsposition kennt sie nicht direkt, fuehrt aber einen von zwei
# eindeutigen Bezuegen:
#
# * aus dem Wareneingang: `purchase_order_id` + `position_number` der
#   Bestellung - daraus die Bestellposition, daraus die Angebotsnummer;
# * aus einer Lagerentnahme (`pick-stock`): `order_confirmation_id` +
#   `position_number` **der AB**, ohne Bestellbezug.
#
# Nur wenn beides nicht traegt, gilt Artikel- bzw. Produkt-ID - und nur, wenn
# sie **eindeutig** ist. Bei Mehrdeutigkeit wird nicht geraten: die Zeile
# bleibt ohne Preis, und `positions_without_price` meldet sie, statt einen
# falschen Preis still zu uebernehmen.


def angebotsposition(item: dict):
    """Angebots-Positionsnummer einer Beleg-Position (Altbestand: `position_number`)."""
    return (item or {}).get("quote_position_number") or (item or {}).get("position_number")


def versandte_menge(packing_item: dict) -> int:
    """Menge einer Verpackungsposition fuer die Rechnung.

    `quantity_packed` ist die kommissionierte Menge. Fehlt sie, gilt
    `quantity_production` - eine Verpackungsposition fuehrt **kein** Feld
    `quantity`. Der fruehere Rueckfall darauf ergab immer 0; getroffen hat das
    vor allem Lagerware, die `perform_lager_pick` nur mit `quantity_production`
    anlegt: sie stand mit Menge 0 und 0 EUR auf der Rechnung.
    """
    pi = packing_item or {}
    return int(pi.get("quantity_packed") or pi.get("quantity_production") or 0)


def _eindeutig(kandidaten: list):
    return kandidaten[0] if len(kandidaten) == 1 else None


def ab_position_zur_verpackung(packing_item: dict, ab: dict, bestellpositionen: dict):
    """Die AB-Position, deren Preis fuer diese Verpackungsposition gilt, oder None.

    `bestellpositionen` ist ``{order_id: {position_number: bestellposition}}``
    (siehe `lade_bestellpositionen`).
    """
    pi = packing_item or {}
    items = [i for i in (ab or {}).get("items") or [] if isinstance(i, dict)]
    if not items:
        return None

    order_id = pi.get("purchase_order_id")
    if order_id:
        bestellposition = (bestellpositionen.get(order_id) or {}).get(pi.get("position_number"))
        if bestellposition:
            nummer = angebotsposition(bestellposition)
            treffer = _eindeutig([i for i in items if angebotsposition(i) == nummer])
            if treffer is not None:
                return treffer
    elif pi.get("order_confirmation_id") == ab.get("id") and pi.get("position_number") is not None:
        treffer = _eindeutig([i for i in items if i.get("position_number") == pi.get("position_number")])
        if treffer is not None:
            return treffer

    # Rueckfall - nur bei Eindeutigkeit. Eine mehrdeutige Variante faellt
    # **nicht** auf das Produkt durch: das waere noch ungenauer.
    for feld in ("variant_id", "article_id"):
        wert = pi.get(feld)
        if not wert:
            continue
        kandidaten = [i for i in items if i.get(feld) == wert]
        if kandidaten:
            return _eindeutig(kandidaten)
    return None


def _vorgangsposition_zur_rechnungsposition(item: dict, positionen: list):
    """Die AB- bzw. Angebotsposition zu einer Rechnungsposition, oder None.

    Ueber `quote_position_number`, sonst `position_number`, sonst die
    `article_id` - jeweils nur bei **genau einem** Treffer. Zwei Positionen
    desselben Produkts in verschiedenen Groessen sind normal (AUDIT.md #67);
    geraten wird nicht.
    """
    nummer = item.get("quote_position_number")
    if nummer is not None:
        treffer = _eindeutig([p for p in positionen if angebotsposition(p) == nummer])
        if treffer is not None:
            return treffer
    nummer = item.get("position_number")
    if nummer is not None:
        treffer = _eindeutig([p for p in positionen if p.get("position_number") == nummer])
        if treffer is not None:
            return treffer
    article_id = item.get("article_id")
    if article_id:
        return _eindeutig([p for p in positionen if p.get("article_id") == article_id])
    return None


async def bestellmengen_der_rechnung(db, rechnung: dict) -> dict:
    """``{invoice_item_id: Bestellmenge}`` - die **bestellte** Menge je
    Rechnungsposition (CLAUDE.md 5.6d).

    Die Menge an der Rechnungsposition ist bei Rechnungen aus Lieferschein
    und Warenausgang die *gelieferte* (`versandte_menge`); bestellt wurde,
    was in der AB steht. Quelle ist deshalb die AB der Rechnung
    (`order_confirmation_id`), ohne sie das Angebot (`sales_quote_id`); die
    Menge ueber `utils/pricing.effective_quantity` (die freigegebene Staffel).

    Eine Rechnungsposition ohne eindeutige Vorgangsposition fehlt im
    Ergebnis - der Aufrufer zeigt dann keine Bestellmenge, statt auf die
    Rechnungsmenge zurueckzufallen. Genutzt vom Gutschrift-PDF.
    """
    from utils.pricing import effective_quantity

    rechnung = rechnung or {}
    vorgang = None
    if rechnung.get("order_confirmation_id"):
        vorgang = await db.order_confirmations.find_one(
            {"id": str(rechnung["order_confirmation_id"])}, {"_id": 0, "items": 1})
    if vorgang is None and rechnung.get("sales_quote_id"):
        vorgang = await db.sales_quotes.find_one(
            {"id": str(rechnung["sales_quote_id"])}, {"_id": 0, "items": 1})
    positionen = [p for p in (vorgang or {}).get("items") or [] if isinstance(p, dict)]
    if not positionen:
        return {}

    ergebnis = {}
    for item in rechnung.get("items") or []:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        quelle = _vorgangsposition_zur_rechnungsposition(item, positionen)
        menge = effective_quantity(quelle) if quelle else 0
        if menge and menge > 0:
            ergebnis[item["id"]] = menge
    return ergebnis


async def lade_bestellpositionen(db, packing_items, felder=()) -> dict:
    """``{order_id: {position_number: bestellposition}}`` fuer alle Bestellungen
    der Verpackungspositionen - ein Zugriff fuer alle, nicht einer je Position.

    Gelesen werden Positions- und Angebotspositionsnummer; ``felder`` nimmt
    weitere Felder der Bestellposition dazu (die Pickliste: Masse, Material,
    Druck, CLAUDE.md 7 „Pickliste-PDF“)."""
    ids = sorted({pi.get("purchase_order_id") for pi in packing_items or []
                  if isinstance(pi, dict) and pi.get("purchase_order_id")})
    if not ids:
        return {}
    projektion = {"_id": 0, "id": 1, "items.position_number": 1, "items.quote_position_number": 1}
    projektion.update({f"items.{feld}": 1 for feld in felder})
    ergebnis = {}
    async for order in db.purchase_orders.find({"id": {"$in": ids}}, projektion):
        ergebnis[order["id"]] = {
            i.get("position_number"): i for i in order.get("items") or [] if isinstance(i, dict)
        }
    return ergebnis


async def lade_abs_zur_verpackung(db, packing_items, standard_ab: dict = None) -> dict:
    """``{ab_id: ab}`` fuer alle ABs, auf die die Positionen zeigen.

    Eine Fracht kann Ware aus mehreren Auftragsbestaetigungen tragen. Jede
    Position wird gegen **ihre** AB bepreist; die Standard-AB (die der Fracht
    oder des Lieferscheins) gilt nur fuer Positionen ohne eigenen Bezug.
    """
    abs_ = {}
    if standard_ab and standard_ab.get("id"):
        abs_[standard_ab["id"]] = standard_ab
    fehlend = sorted({pi.get("order_confirmation_id") for pi in packing_items or []
                      if isinstance(pi, dict) and pi.get("order_confirmation_id")
                      and pi.get("order_confirmation_id") not in abs_})
    if fehlend:
        async for ab in db.order_confirmations.find({"id": {"$in": fehlend}}, {"_id": 0}):
            abs_[ab["id"]] = ab
    return abs_


def ab_zur_verpackung(packing_item: dict, abs_: dict, standard_ab: dict = None):
    """Die AB dieser Position: ihre eigene, sonst die Standard-AB."""
    eigene = (packing_item or {}).get("order_confirmation_id")
    if eigene and eigene in abs_:
        return abs_[eigene]
    return standard_ab


#: So lange haelt eine angefangene AB-Anlage das Angebot fest. Bricht der
#: Prozess mittendrin ab, gibt die Sperre das Angebot danach von selbst frei.
AB_ANLAGE_SPERRE = timedelta(seconds=30)

#: So lange wartet ein zweiter Aufruf auf die Sperre, bevor er mit 409 aufgibt.
AB_ANLAGE_WARTEN = 5.0


@asynccontextmanager
async def ab_anlage_sperre(db, quote_id):
    """Pruefen und Anlegen einer AB je Angebot **nacheinander** (AUDIT.md #87).

    Beide Wege zur AB - "Angebot -> Auftragsbestaetigung" (`sales.py`) und
    "Bestellung -> bestellt" (`purchase.py`) - pruefen erst, ob es schon eine
    gibt, und legen dann an. Dazwischen liegen mehrere `await`: zwei
    gleichzeitige Klicks legten beide an. Ein Unique-Index auf
    `purchase_order_id` faengt nur den Fall zweier "Bestellt"; der Kreuzweg
    (eine herrenlose AB aus dem Angebot, eine gebundene aus der Bestellung,
    beide mit denselben Positionen) faellt durch jedes Index-Raster.

    Die Sperre haengt am Angebot (`ab_anlage_sperre`), wird bedingt gesetzt und
    nur mit dem eigenen Token wieder geloest. Ein zweiter Aufruf wartet bis zu
    `AB_ANLAGE_WARTEN` Sekunden und prueft danach selbst - er sieht dann die AB
    des ersten. Ohne Angebot (oder ohne Angebotsdokument) gibt es nichts zu
    sperren; dort traegt allein der Unique-Index.
    """
    if not quote_id:
        yield
        return
    token = str(uuid.uuid4())
    frist = time.monotonic() + AB_ANLAGE_WARTEN
    while True:
        jetzt = datetime.now(timezone.utc)
        gesetzt = await db.sales_quotes.update_one(
            {"id": quote_id,
             "$or": [{"ab_anlage_sperre": None},
                     {"ab_anlage_sperre.seit": {"$lt": jetzt - AB_ANLAGE_SPERRE}}]},
            {"$set": {"ab_anlage_sperre": {"token": token, "seit": jetzt}}},
        )
        if gesetzt.matched_count:
            break
        if not await db.sales_quotes.find_one({"id": quote_id}, {"_id": 1}):
            yield
            return
        if time.monotonic() > frist:
            raise HTTPException(
                status_code=409,
                detail=("Zu diesem Angebot wird gerade eine Auftragsbestätigung angelegt. "
                        "Bitte in einem Moment erneut versuchen."),
            )
        await asyncio.sleep(0.1)
    try:
        yield
    finally:
        await db.sales_quotes.update_one(
            {"id": quote_id, "ab_anlage_sperre.token": token},
            {"$set": {"ab_anlage_sperre": None}},
        )

