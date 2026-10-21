"""
Logistics service layer.

Extracts business logic from `routes/logistics.py` so the routes stay thin
HTTP wrappers. Functions here receive an `AsyncIOMotorDatabase` instance
explicitly and never depend on FastAPI globals.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import uuid as _uuid

from fastapi import HTTPException
from pymongo import ReturnDocument

from models import (
    DeliveryNote, DeliveryNoteItem, RegisteredFreight,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Der Lager-Kunde
# ---------------------------------------------------------------------------

# Das eigene Lager ist technisch ein Kunde: die Lagerpositionen sind
# `packing_items`, und die brauchen einen Kunden. Er wird deshalb **automatisch
# angelegt** statt von Hand über eine Checkbox markiert — seit 2026-08-12 gibt
# es die nicht mehr. Sichtbar und auswählbar bleibt er trotzdem: eine Anfrage
# oder Bestellung kann direkt auf das Lager laufen, damit Ware ohne Umweg
# eingelagert wird.
WAREHOUSE_CUSTOMER_NUMBER = "LAGER"
WAREHOUSE_CUSTOMER_NAME = "Eigenes Lager"


async def ensure_warehouse_customer(db) -> dict:
    """Den Lager-Kunden liefern; ihn anlegen, falls es ihn noch nicht gibt.

    Idempotent und die einzige Stelle, die den Datensatz erzeugt. Ein bereits
    vorhandener (früher von Hand markierter) Lager-Kunde wird unverändert
    übernommen — an seiner ID hängt der gesamte Bestand.

    Die Kundennummer ist bewusst ``LAGER`` statt aus dem ``K-``-Kreis: der zählt
    Dokumente (`generate_customer_number`), und eine gezogene Nummer für einen
    internen Datensatz verschöbe alle folgenden.
    """
    warehouse = await db.customers.find_one({"is_internal_warehouse": True})
    if warehouse:
        return warehouse

    company = await db.company_settings.find_one({}, {"_id": 0, "company_name": 1}) or {}
    label = f"{company.get('company_name')} Lager".strip() if company.get("company_name") else WAREHOUSE_CUSTOMER_NAME
    now = datetime.now(timezone.utc)
    warehouse = {
        "id": str(_uuid.uuid4()),
        "customer_number": WAREHOUSE_CUSTOMER_NUMBER,
        "customer_type": "kunde",
        "company": label,
        "first_name": "",
        "last_name": label,
        "is_internal_warehouse": True,
        "is_active": True,
        "contacts": [],
        "delivery_addresses": [],
        "notes": "Systemdatensatz für das eigene Lager – wird automatisch geführt.",
        "created_at": now,
        "updated_at": now,
    }
    await db.customers.insert_one(dict(warehouse))
    warehouse.pop("_id", None)
    return warehouse


# ---------------------------------------------------------------------------
# Vererbung beim Abspalten einer Teilmenge
# ---------------------------------------------------------------------------

# Kern-Identität einer Position. Ohne diese Felder ist eine abgespaltene Menge
# weder zuzuordnen noch eindeutig dimensioniert.
ALWAYS_INHERITED = [
    "customer_id", "customer_number", "customer_name",
    "article_id", "article_name", "variant_id", "variant_number",
    "position_number", "weight_per_1000",
    "width", "length", "height",
]

# Zusätzliche Felder, die eine abgespaltene Position übernimmt, damit sie die
# Belegkette (Verpackung → Warenausgang → Fracht → Lieferschein → Rechnung)
# genauso durchläuft wie das Original.
#
# Bewusst NICHT dabei: `freight_group_id` und `pallet_group_id`. Eine neue
# Position darf nicht stillschweigend einer bestehenden Frachtgruppe beitreten —
# die Palette ist bereits kalkuliert. Die Paletten-Maße kommen dagegen mit, sie
# beschreiben die Verpackungsart des Artikels.
SPLIT_OFF_INHERITED = [
    "order_number",
    "delivery_week_ab", "delivery_year_ab",
    "delivery_week_customer", "delivery_year_customer",
    "purchase_order_id", "order_confirmation_id", "confirmation_number",
    "running_sheet_id", "quote_id",
    "is_urgent", "notes",
    "pack_type", "palette_width", "palette_length", "palette_height", "palette_type",
]


# ---------------------------------------------------------------------------
# Enrichment: shipping_info + weight_kg for packing items
# ---------------------------------------------------------------------------

async def enrich_packing_items_with_shipping_info(items: list, db) -> list:
    """Add shipping_info (incl. has_loading_dock) and weight_kg to packing items."""
    from utils.weight import calculate_weight_per_1000

    customer_ids = list({i.get("customer_id") for i in items if i.get("customer_id")})
    quote_ids = list({i.get("quote_id") for i in items if i.get("quote_id")})
    article_ids = list({i.get("article_id") for i in items if i.get("article_id")})

    customers_map = {}
    if customer_ids:
        customers = await db.customers.find(
            {"id": {"$in": customer_ids}},
            {"_id": 0, "id": 1, "max_pallet_height": 1, "pallet_type": 1,
             "billing_address": 1, "neutral_labels": 1, "frei_haus": 1, "has_loading_dock": 1}
        ).to_list(len(customer_ids))
        customers_map = {c["id"]: c for c in customers}

    sheets_map = {}
    if quote_ids:
        sheets = await db.running_sheets.find(
            {"quote_id": {"$in": quote_ids}},
            {"_id": 0, "quote_id": 1, "delivery_address": 1, "delivery_country": 1,
             "labels": 1, "shipping_conditions": 1, "delivery_terms": 1,
             "delivery_time": 1, "calendar_week_request": 1, "sample_enol": 1,
             "max_pallet_height": 1}
        ).to_list(len(quote_ids))
        sheets_map = {s["quote_id"]: s for s in sheets}

    articles_map = {}
    if article_ids:
        articles = await db.articles.find(
            {"id": {"$in": article_ids}},
            {"_id": 0, "id": 1, "name": 1, "weight_per_1000": 1, "variants": 1}
        ).to_list(len(article_ids))
        articles_map = {a["id"]: a for a in articles}

    # Mustermenge, die schon im Wareneingang zurückbehalten wurde. Steht nur auf
    # der Bestellposition (`sample_quantity`); die Packliste braucht sie, um die
    # Aktion „Als Muster buchen" auszublenden — dort ist die Menge längst weg.
    # Ein Batch-Query je Bestellung statt einer Auflösung pro Position.
    order_ids = list({i.get("purchase_order_id") for i in items if i.get("purchase_order_id")})
    orders_map = {}
    if order_ids:
        orders = await db.purchase_orders.find(
            {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "items": 1}
        ).to_list(len(order_ids))
        orders_map = {o["id"]: o for o in orders}

    # Fetch business rules for weight calculation fallback
    business_rules = await db.business_rules.find_one({}, {"_id": 0})
    wc = (business_rules or {}).get("weight_calculation", {})
    wc_formulas = wc.get("formulas", [])
    wc_densities = wc.get("material_densities", [])
    wc_adjustments = wc.get("length_adjustments", [])
    wc_enabled = wc.get("enabled", False) and wc_formulas and wc_densities

    for item in items:
        order = orders_map.get(item.get("purchase_order_id"))
        if order:
            position = item.get("position_number")
            for idx, order_item in enumerate(order.get("items") or []):
                if order_item.get("position_number", idx + 1) == position:
                    item["incoming_sample_quantity"] = int(order_item.get("sample_quantity") or 0)
                    break

        sheet = sheets_map.get(item.get("quote_id"))
        cust = customers_map.get(item.get("customer_id"))
        max_ph = None
        if sheet and sheet.get("max_pallet_height"):
            max_ph = sheet["max_pallet_height"]
        elif cust and cust.get("max_pallet_height"):
            max_ph = cust["max_pallet_height"]

        if sheet:
            item["shipping_info"] = {
                "delivery_address": sheet.get("delivery_address"),
                "delivery_country": sheet.get("delivery_country"),
                "labels": sheet.get("labels"),
                "shipping_conditions": sheet.get("shipping_conditions"),
                "delivery_terms": sheet.get("delivery_terms"),
                "delivery_time": sheet.get("delivery_time"),
                "calendar_week_request": sheet.get("calendar_week_request"),
                "sample_enol": sheet.get("sample_enol"),
                "max_pallet_height": max_ph,
                "has_loading_dock": cust.get("has_loading_dock", False) if cust else False,
            }
        elif cust:
            ba = cust.get("billing_address") or {}
            addr = f"{ba.get('street', '')}, {ba.get('postal_code', '')} {ba.get('city', '')}".strip(", ")
            label_parts = []
            if cust.get("neutral_labels"):
                label_parts.append("neutrale Etiketten")
            if cust.get("frei_haus"):
                label_parts.append("Frei Haus")
            pallet_map = {"euro_pallet": "Europalette", "disposable_pallet": "Einwegpalette"}
            delivery_terms = pallet_map.get(cust.get("pallet_type"), "")
            item["shipping_info"] = {
                "delivery_address": addr if addr else None,
                "delivery_country": ba.get("country"),
                "labels": ", ".join(label_parts) if label_parts else None,
                "delivery_terms": delivery_terms or None,
                "max_pallet_height": max_ph,
                "has_loading_dock": cust.get("has_loading_dock", False),
            }
        elif max_ph:
            item["shipping_info"] = {"max_pallet_height": max_ph}

        # Enrich weight_kg from order-flow weight_per_1000, variant, or business rules
        if not item.get("weight_kg"):
            qty = float(item.get("quantity_packed") or item.get("quantity_production") or 0)
            w1000 = None

            # Priority 1: weight_per_1000 carried from order flow (already in kg)
            if item.get("weight_per_1000"):
                w1000 = float(item["weight_per_1000"])

            # Priority 2+: fallback to variant / business rules / article
            if not w1000:
                article = articles_map.get(item.get("article_id"))
                if article:
                    vid = item.get("variant_id")
                    variant = None
                    if vid:
                        variant = next(
                            (v for v in (article.get("variants") or []) if v.get("id") == vid),
                            None,
                        )
                        if variant and variant.get("weight_per_1000"):
                            # stored in grams → convert to kg
                            w1000 = float(variant["weight_per_1000"]) / 1000

                    # Fallback: calculate from business rules
                    if not w1000 and wc_enabled and variant:
                        calc_w = calculate_weight_per_1000(
                            variant=variant,
                            article_name=article.get("name", ""),
                            formulas=wc_formulas,
                            material_densities=wc_densities,
                            length_adjustments=wc_adjustments,
                        )
                        if calc_w:
                            w1000 = calc_w

                    # Last fallback: article-level weight_per_1000
                    if not w1000 and article.get("weight_per_1000"):
                        w1000 = float(article["weight_per_1000"]) / 1000

            if w1000 and qty:
                item["weight_kg"] = round((qty / 1000) * w1000, 2)
                item["weight_per_1000"] = round(w1000, 3)

        # Normalize scheduled_send_at to ISO-8601 UTC string so JS clients
        # interpret it correctly (otherwise naive datetimes are treated as local time).
        sched = item.get("scheduled_send_at")
        if isinstance(sched, datetime):
            if sched.tzinfo is None:
                sched = sched.replace(tzinfo=timezone.utc)
            item["scheduled_send_at"] = sched.isoformat()

    return items


# ---------------------------------------------------------------------------
# Boxen je Lieferung auf der Pickliste (CLAUDE.md 5.5, 7 „Pickliste-PDF“)
# ---------------------------------------------------------------------------

async def boxen_der_positionen(db, items: list) -> dict:
    """``{packing_item_id: {"boxes": [...], "box_count": n}}`` fuer jede Position.

    **Abgeleitet beim Lesen, nichts kopiert:** die Box-Zeilen stehen an den
    Lieferungen der Bestellposition (`items[].deliveries[].boxes`, erfasst im
    Produktionsplan). Die Picklisten-Position findet ihre Bestellposition ueber
    `purchase_order_id` + `position_number` - dieselbe Zuordnung wie beim
    Anlegen im Wareneingang (`position_number`, sonst Stelle + 1). Alle
    Lieferungen der Position zusammen (`utils/boxen.boxen_der_lieferungen`).

    **Nur die urspruengliche Position traegt die Boxen.** Eine abgespaltene
    (`split_off_quantity`: Teilbestellung oder Lager) erbt `purchase_order_id`
    und `position_number`, ein eigenes Kennzeichen hat sie nicht. Urspruenglich
    ist deshalb die **aelteste** Position je Bestellposition (`created_at`,
    sortiert wie im FIFO, `fifo_order`) - gesucht ueber alle Positionen der
    Bestellung, nicht nur die angezeigten: ist das Original ausgeblendet
    (keine offene Menge) oder schon versendet, stehen die Boxen bei keiner
    Kopie, sonst zaehlte die Summe doppelt. Lagerware ohne Bestellposition
    bleibt leer.

    Zwei Zugriffe fuer alle Positionen (Bestellungen, Positionen der
    Bestellungen), keiner je Position.
    """
    from utils.boxen import boxen_anzahl, boxen_der_lieferungen

    ergebnis = {pi.get("id"): {"boxes": [], "box_count": 0}
                for pi in items or [] if isinstance(pi, dict)}
    order_ids = sorted({pi.get("purchase_order_id") for pi in items or []
                        if isinstance(pi, dict) and pi.get("purchase_order_id")})
    if not order_ids:
        return ergebnis

    boxen_je_position = {}
    async for order in db.purchase_orders.find(
            {"id": {"$in": order_ids}},
            {"_id": 0, "id": 1, "items.position_number": 1, "items.deliveries.boxes": 1}):
        for idx, position in enumerate(order.get("items") or []):
            if not isinstance(position, dict):
                continue
            boxen = boxen_der_lieferungen(position.get("deliveries"))
            if boxen:
                boxen_je_position[(order["id"], position.get("position_number", idx + 1))] = boxen
    if not boxen_je_position:
        return ergebnis

    alle = await db.packing_items.find(
        {"purchase_order_id": {"$in": order_ids}},
        {"_id": 0, "id": 1, "purchase_order_id": 1, "position_number": 1, "created_at": 1},
    ).to_list(None)
    urspruenglich = {}
    for pi in fifo_order(alle):
        urspruenglich.setdefault((pi.get("purchase_order_id"), pi.get("position_number")), pi.get("id"))

    for pi in items or []:
        if not isinstance(pi, dict):
            continue
        schluessel = (pi.get("purchase_order_id"), pi.get("position_number"))
        boxen = boxen_je_position.get(schluessel)
        if boxen and urspruenglich.get(schluessel) == pi.get("id"):
            ergebnis[pi.get("id")] = {"boxes": boxen, "box_count": boxen_anzahl(boxen)}
    return ergebnis


# ---------------------------------------------------------------------------
# Partial split (Restposten) for send-to-warehouse
# ---------------------------------------------------------------------------

async def resolve_source_order_item(db, packing_item):
    """Findet die Bestellposition, aus der ein Packing-Item entstanden ist.

    Nötig, weil das Packing-Item nur Artikel-Referenz und Maße trägt — die
    **vollständige Spezifikation** (Material, Druck, `template_values`) steht
    ausschließlich auf der Bestellposition. Ohne sie liefert
    `generate_variant_property_hash` einen Hash über eine fast leere Spec und
    alle Muster eines Artikels fielen in denselben Topf.

    Gibt `(order, item, item_index)` zurück oder `(None, None, None)`.
    """
    order_id = packing_item.get("purchase_order_id")
    if not order_id:
        return None, None, None
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        return None, None, None

    items = order.get("items") or []
    position = packing_item.get("position_number")
    for idx, item in enumerate(items):
        if item.get("position_number", idx + 1) == position:
            return order, item, idx
    return None, None, None


async def append_warehouse_note(db, item_id, existing_notes, line, now):
    """Hängt eine Audit-Zeile an `warehouse_notes` an (gleiche Konvention wie
    der Lager-Pick: eine Zeile je Vorgang, Zeitstempel vorne)."""
    base = (existing_notes or "").rstrip()
    merged = f"{base}\n{line}" if base else line
    await db.packing_items.update_one(
        {"id": item_id}, {"$set": {"warehouse_notes": merged, "updated_at": now}}
    )


def stock_movement(kind: str, quantity: int, text: str, user_id: str | None, now,
                   entnahme_id: str | None = None) -> dict:
    """Eine **Veränderung** an einer bereits eingelagerten Position.

    Bewusst nur Abgänge (`out`) und Korrekturen (`correction`): der Zugang wird
    nicht mitgeschrieben, sondern in `_build_stock_movements` zurückgerechnet
    (heutige Menge minus aller seither gebuchten Veränderungen). Damit taucht
    **jeder** Weg ins Lager in der Bewegungsliste auf — Bestellung,
    Restposten-Split, manuelle Zugangsbuchung —, ohne dass jede erzeugende
    Stelle daran denken muss.

    `quantity` ist vorzeichenbehaftet (Abgang negativ).

    `user` ist die **Nutzer-ID** (AUDIT.md #141), wie ueberall am Beleg
    (CLAUDE.md 5.11); den Namen legt `get_internal_warehouse_stock` beim Lesen
    als `user_name` daneben. Bis 2026-09-25 stand hier der Klarname - weder
    Auskunft noch Loeschen fanden ihn.

    `entnahme_id` (seit 2026-10-13) verbindet die Abgänge **einer** Entnahme,
    die per FIFO aus mehreren Losen genommen hat. Gebucht wird weiter je Los;
    die Anzeige fasst sie über diese Kennung zu einer Zeile zusammen.
    Korrekturen tragen keine.
    """
    bewegung = {
        "type": kind,
        "quantity": int(quantity),
        "text": text,
        "user": user_id,
        "created_at": now,
    }
    if entnahme_id:
        bewegung["entnahme_id"] = entnahme_id
    return bewegung


# Ziele, auf die eine Teilmenge abgespalten werden kann.
SPLIT_OFF_TARGETS = {
    # Menge geht als Lagerware an den systemweiten Lager-Kunden und taucht im
    # Lagerbestand auf (Status `offen` = eingelagert).
    "lager": {
        "label": "Lagerware",
        "status": "offen",
        "packed_equals_quantity": False,
    },
    # Menge geht als Teilbestellung direkt an die Verpackung, Kunde bleibt.
    # `quantity_packed` = Menge, wie bei einer frisch aus dem Wareneingang
    # erzeugten Position — die Verpackung korrigiert nach unten, falls weniger
    # verpackt wurde.
    "teilbestellung": {
        "label": "Teilbestellung",
        "status": "in_verpackung",
        "packed_equals_quantity": True,
    },
}


async def split_off_quantity(db, *, packing_item_id, quantity, target, note, user_label,
                             user_id=None, now=None):
    """Spaltet `quantity` von einer Packlisten-Position ab.

    Das **Original bleibt bestehen** und behält den Rest — abgespalten wird die
    eingegebene Menge als neue Position. Das gilt für beide Ziele, damit sich
    „Zum Lager schicken" und „Teilbestellung" gleich verhalten (und wie
    „Als Muster buchen": die eingegebene Menge ist immer das, was die Position
    verlässt).

    - `target="lager"`          → neue Position beim Lager-Kunden, Status `offen`
    - `target="teilbestellung"` → neue Position beim selben Kunden, `in_verpackung`

    Raises HTTPException bei ungültiger Eingabe.
    """
    cfg = SPLIT_OFF_TARGETS.get(target)
    if cfg is None:
        raise HTTPException(
            status_code=400,
            detail=f"Ungültiges Ziel. Erlaubt: {sorted(SPLIT_OFF_TARGETS)}",
        )

    quantity = int(quantity or 0)
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")

    original = await db.packing_items.find_one({"id": packing_item_id}, {"_id": 0})
    if not original:
        raise HTTPException(status_code=404, detail="Picklisten-Position nicht gefunden")
    if original.get("status") != "offen":
        raise HTTPException(
            status_code=400,
            detail="Nur offene Positionen können aufgeteilt werden.",
        )
    if original.get("freight_group_id"):
        raise HTTPException(
            status_code=400,
            detail="Positionen in einer Frachtgruppe können nicht aufgeteilt werden.",
        )

    available = int(original.get("quantity_production") or 0)
    if available <= 0:
        raise HTTPException(status_code=400, detail="Diese Position hat keine offene Menge mehr.")
    if quantity > available:
        raise HTTPException(
            status_code=400,
            detail=f"Nur noch {available} Stk. in dieser Position verfügbar.",
        )

    now = now or datetime.now(timezone.utc)
    ts_label = now.strftime("%d.%m.%Y %H:%M UTC")

    new_item = {"id": str(_uuid.uuid4())}
    for field in ALWAYS_INHERITED + SPLIT_OFF_INHERITED:
        if original.get(field) is not None:
            new_item[field] = original[field]

    target_label = cfg["label"]
    herkunft_label = None
    if target == "lager":
        warehouse = await ensure_warehouse_customer(db)
        # Der Kunde der Position wird durch den Lager-Kunden ersetzt — sonst
        # zählte die Menge nicht zum Lagerbestand. Damit war er bisher weg.
        # Er wandert jetzt als **Herkunft** mit: die Ware liegt fast immer für
        # denselben Kunden im Lager, und der Auslager-Dialog belegt ihn damit
        # vor, statt ihn im ganzen Kundenstamm suchen zu lassen (§5.5a).
        #
        # Lag die Position schon im Lager (Split eines Lagerloses), bleibt die
        # bereits vermerkte Herkunft stehen — der Lager-Kunde selbst ist keine.
        if original.get("customer_id") == warehouse["id"]:
            herkunft = {
                "id": original.get("origin_customer_id"),
                "number": original.get("origin_customer_number"),
                "name": original.get("origin_customer_name"),
            }
        else:
            herkunft = {
                "id": original.get("customer_id"),
                "number": original.get("customer_number"),
                "name": original.get("customer_name"),
            }
        if herkunft["id"]:
            new_item["origin_customer_id"] = herkunft["id"]
            new_item["origin_customer_number"] = herkunft["number"]
            new_item["origin_customer_name"] = herkunft["name"]
            herkunft_label = herkunft["name"] or herkunft["number"]

        new_item["customer_id"] = warehouse["id"]
        new_item["customer_number"] = warehouse.get("customer_number")
        new_item["customer_name"] = (
            warehouse.get("company")
            or f"{warehouse.get('first_name','')} {warehouse.get('last_name','')}".strip()
            or "Eigenes Lager"
        )

    audit = (
        f"[{ts_label}] {quantity} Stk. aus Position "
        f"(Best-Nr {original.get('order_number') or '-'}) als {target_label} "
        f"abgespalten durch {user_label}"
    )
    if herkunft_label:
        audit += f" · Herkunft: {herkunft_label}"
    if note:
        audit += f" · Notiz: {note}"

    new_item.update({
        "quantity_production": quantity,
        "quantity_packed": quantity if cfg["packed_equals_quantity"] else 0,
        "status": cfg["status"],
        "is_anonymous": original.get("is_anonymous", False),
        "warehouse_notes": audit,
        "created_by": user_id,
        "created_at": now,
    })
    # ── Reihenfolge und Atomarität (AUDIT.md #6) ──────────────────────
    # Erst die Menge am Original **atomar** reservieren, dann die neue Position
    # anlegen. Vorher lief es andersherum und mit einem absoluten `$set`: zwei
    # gleichzeitige Splits lasen denselben Stand, legten beide ihre Position an
    # und schrieben beide ihr Ergebnis - die Menge war damit doppelt im Umlauf.
    # Der Filter auf `quantity_production` lässt genau einen der beiden durch.
    reserviert = await db.packing_items.update_one(
        {"id": original["id"], "quantity_production": {"$gte": quantity}},
        {"$inc": {"quantity_production": -quantity, "quantity_packed": -quantity},
         "$set": {"updated_at": now}},
    )
    if reserviert.matched_count == 0:
        raise HTTPException(
            status_code=409,
            detail="Die Position wurde zwischenzeitlich verändert. Bitte neu laden.",
        )
    # `quantity_packed` darf nicht negativ werden (Anzeige "9900/9800").
    await db.packing_items.update_one(
        {"id": original["id"], "quantity_packed": {"$lt": 0}},
        {"$set": {"quantity_packed": 0}},
    )

    try:
        await db.packing_items.insert_one(new_item)
    except Exception:
        # Die Reservierung zurücknehmen - sonst wäre die Menge verschwunden,
        # ohne dass es die neue Position gibt.
        await db.packing_items.update_one(
            {"id": original["id"]},
            {"$inc": {"quantity_production": quantity, "quantity_packed": quantity}},
        )
        raise

    # Was am Original übrig bleibt. Bewusst aus dem **geschriebenen** Stand
    # gelesen und nicht aus `available - quantity` gerechnet: zwischen dem
    # Lesen und der Reservierung kann sich die Position verändert haben.
    nachher = await db.packing_items.find_one(
        {"id": original["id"]}, {"_id": 0, "quantity_production": 1}
    )
    remaining = int((nachher or {}).get("quantity_production") or 0)
    await append_warehouse_note(db, original["id"], original.get("warehouse_notes"), audit, now)

    if target == "lager":
        message = f"{quantity} Stk. als Lagerware in den Lagerbestand gebucht"
    else:
        message = f"{quantity} Stk. als Teilbestellung an die Kommissionierung gesendet"
    message += (
        " – die Position hat keine offene Menge mehr"
        if remaining == 0
        else f", {remaining} Stk. bleiben in der Pickliste"
    )

    return {
        "success": True,
        "new_item_id": new_item["id"],
        "quantity": quantity,
        "remaining_quantity": remaining,
        "message": message,
    }


# ---------------------------------------------------------------------------
# Scheduled sends worker
# ---------------------------------------------------------------------------

async def handover_planned_lager_picks(db):
    """Übergibt geplante Lager-Auslagerungen an die Packliste.

    Eine geplante Auslagerung liegt bis kurz vor dem Termin beim Lager-Kunden
    (mit `planned_customer_id`) und ist dort als verplante Position sichtbar.
    `PLANNED_HANDOVER_LEAD_DAYS` vor dem Versandtermin wird sie auf den
    Zielkunden umgeschrieben — damit verschwindet sie aus dem Lagerbestand und
    taucht in der Packliste auf, wo `process_scheduled_sends` sie zum Termin auf
    `in_verpackung` schaltet. Zwei Schwellen auf demselben `scheduled_send_at`.
    """
    now = datetime.now(timezone.utc)
    threshold = now + timedelta(days=PLANNED_HANDOVER_LEAD_DAYS)
    due = await db.packing_items.find(
        {
            "planned_customer_id": {"$nin": [None, ""]},
            "scheduled_send_at": {"$lte": threshold},
            "status": "offen",
        },
        {"_id": 0},
    ).to_list(1000)
    if not due:
        return {"handed_over": 0}

    ts_label = now.strftime("%d.%m.%Y %H:%M UTC")
    uebergeben = 0
    for item in due:
        note = (
            f"[{ts_label}] Geplante Auslagerung an die Pickliste übergeben "
            f"(Versand {item['scheduled_send_at'].strftime('%d.%m.%Y')}"
            if isinstance(item.get("scheduled_send_at"), datetime)
            else f"[{ts_label}] Geplante Auslagerung an die Pickliste übergeben ("
        )
        note += f", Kunde „{item.get('planned_customer_name') or '-'}\")"
        base = (item.get("warehouse_notes") or "").rstrip()
        try:
            ergebnis = await db.packing_items.update_one(
                # Nur, solange die Planung noch so steht wie gelesen (AUDIT.md
                # #129). Vorher filterte das Update allein auf die ID: wurde
                # die Planung zwischen Lesen und Schreiben aufgehoben, schrieb
                # die Übergabe den alten Zielkunden trotzdem auf die Position -
                # die Ware ging an den Kunden statt zurück in den Bestand.
                {"id": item["id"], "status": "offen",
                 "planned_customer_id": item.get("planned_customer_id"),
                 "scheduled_send_at": item.get("scheduled_send_at")},
                {
                    "$set": {
                        "customer_id": item.get("planned_customer_id"),
                        "customer_number": item.get("planned_customer_number"),
                        "customer_name": item.get("planned_customer_name"),
                        "warehouse_notes": f"{base}\n{note}" if base else note,
                        "updated_at": now,
                    },
                    "$unset": {
                        "planned_customer_id": "",
                        "planned_customer_number": "",
                        "planned_customer_name": "",
                    },
                },
            )
        except Exception:
            # Eine Position darf den Durchlauf nicht abbrechen - vorher blieben
            # alle danach stehen, bei jedem Lauf des Workers wieder.
            logger.exception("Übergabe der geplanten Auslagerung %s gescheitert", item.get("id"))
            continue
        uebergeben += ergebnis.modified_count
    return {"handed_over": uebergeben}


async def cancel_lager_plan(db, *, packing_item_id, user_label, now=None):
    """Hebt die Planung einer reservierten Lager-Position auf.

    Die Menge wird damit wieder freier Bestand: `planned_*` und
    `scheduled_send_at` fallen weg, die Position bleibt beim Lager-Kunden und
    zählt wieder in die Bestandszeile des Artikels. Gegenstück zu
    „Planung aufheben" in der Packliste — dort ist die Position aber schon
    übergeben und wird zur normalen Kundenposition.
    """
    item = await db.packing_items.find_one({"id": packing_item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Position nicht gefunden")
    if not item.get("planned_customer_id"):
        raise HTTPException(
            status_code=400, detail="Diese Position ist nicht verplant."
        )

    now = now or datetime.now(timezone.utc)
    note = (
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] Planung aufgehoben "
        f"(war: „{item.get('planned_customer_name') or '-'}\") durch {user_label} – "
        f"Menge wieder frei verfügbar"
    )
    base = (item.get("warehouse_notes") or "").rstrip()
    await db.packing_items.update_one(
        {"id": item["id"]},
        {
            "$set": {"warehouse_notes": f"{base}\n{note}" if base else note, "updated_at": now},
            "$unset": {
                "planned_customer_id": "",
                "planned_customer_number": "",
                "planned_customer_name": "",
                "scheduled_send_at": "",
            },
        },
    )
    return {
        "success": True,
        "quantity": int(item.get("quantity_production") or 0),
        "message": (
            f"Planung aufgehoben – {int(item.get('quantity_production') or 0)} Stk. "
            f"wieder frei im Lagerbestand"
        ),
    }


async def process_scheduled_sends(db):
    """Find scheduled_send_at <= now AND status='offen', flip to 'in_verpackung'.

    Läuft NACH `handover_planned_lager_picks`: eine geplante Lager-Auslagerung
    muss erst beim Zielkunden angekommen sein, bevor sie in die Verpackung geht.
    """
    now = datetime.now(timezone.utc)
    due = await db.packing_items.find(
        {
            "scheduled_send_at": {"$lte": now},
            "status": "offen",
            # Noch nicht übergebene Lagerware nicht anfassen (Sicherheitsnetz,
            # falls der Vorlauf einmal 0 wäre).
            "planned_customer_id": {"$in": [None, ""]},
        },
        {"_id": 0, "id": 1, "freight_group_id": 1},
    ).to_list(1000)
    if not due:
        return {"processed": 0}

    ids = [d["id"] for d in due]
    group_ids = {d["freight_group_id"] for d in due if d.get("freight_group_id")}

    update_fields = {
        "status": "in_verpackung",
        "updated_at": now,
    }
    if group_ids:
        await db.packing_items.update_many(
            {"freight_group_id": {"$in": list(group_ids)}, "status": "offen"},
            {"$set": {**update_fields, "pack_type": "palette"}, "$unset": {"scheduled_send_at": ""}},
        )
    result = await db.packing_items.update_many(
        {"id": {"$in": ids}, "status": "offen"},
        {"$set": update_fields, "$unset": {"scheduled_send_at": ""}},
    )
    return {"processed": max(result.modified_count, len(ids))}


# ---------------------------------------------------------------------------
# Delivery note helpers
# ---------------------------------------------------------------------------

#: Anfang der Notiz, die ein aus der Fracht erzeugter Lieferschein bekommt.
#: Ein interner Hinweis fuer die Lieferscheinliste - das PDF geht an den
#: Kunden und laesst ihn weg (`pdf_service.generate_delivery_note_html`).
AUTO_NOTIZ = "Automatisch erstellt aus Fracht"


def absender_aus_firmendaten(company: dict | None) -> dict:
    """Absender eines Lieferscheins aus den Firmendaten (`company_settings`).

    Bis 2026-10-20 lasen beide Erzeuger `db.settings` mit
    ``{"type": "company"}`` - die Sammlung gibt es nicht, der gespeicherte
    Absender blieb immer leer. Ohne Firmendaten ist alles ``None``.
    """
    c = company or {}
    name = f"{c.get('company_name') or ''} {c.get('legal_form') or ''}".strip()
    return {
        "sender_name": name or None,
        "sender_address": c.get("street") or None,
        "sender_zip": c.get("postal_code") or None,
        "sender_city": c.get("city") or None,
        "sender_country": c.get("country") or ("Deutschland" if company else None),
    }


def _gleich(a, b) -> bool:
    """Gleich, wobei fehlend, ``None`` und ``""`` dasselbe sind."""
    return (a or None) == (b or None)


def lieferschein_zuordnung(items: list, packing_items: list) -> list:
    """Je Lieferscheinzeile ihre Verpackungsposition (oder ``None``).

    1. ueber `packing_item_id` an der Zeile (seit 2026-10-20);
    2. Altbestand: unter den noch freien Positionen des Lieferscheins nach
       Positionsnummer, Produktname und Artikelnummer - jeweils nur, wenn
       genau eine passt. Die Positionsnummer allein ist die der Bestellung
       und zwischen zwei Bestellungen nicht eindeutig; geraten wird nicht.
    """
    nach_id = {pi.get("id"): pi for pi in packing_items or [] if isinstance(pi, dict)}
    vergeben: set = set()
    ergebnis: list = [None] * len(items or [])

    for i, item in enumerate(items or []):
        pid = (item or {}).get("packing_item_id")
        if pid and pid in nach_id and pid not in vergeben:
            ergebnis[i] = nach_id[pid]
            vergeben.add(pid)

    stufen = (
        ("position_number", "article_name", "variant_number"),
        ("position_number", "article_name"),
        ("article_name", "variant_number"),
    )
    for i, item in enumerate(items or []):
        if ergebnis[i] is not None or (item or {}).get("packing_item_id") in vergeben:
            continue
        for felder in stufen:
            frei = [pi for pid, pi in nach_id.items() if pid not in vergeben]
            treffer = [pi for pi in frei
                       if all(_gleich(pi.get(f), item.get(f)) for f in felder)]
            if len(treffer) == 1:
                ergebnis[i] = treffer[0]
                vergeben.add(treffer[0].get("id"))
                break
    return ergebnis


async def generate_delivery_note_number(db) -> str:
    """Naechste Lieferscheinnummer - aus dem persistenten Zaehler.

    Bis 2026-09-24 stand hier "hoechste vorhandene Nummer + 1" (AUDIT.md #66):
    doppelte Nummern bei gleichzeitiger Anlage und eine wiederverwendete Nummer
    nach dem Loeschen. Jetzt derselbe Weg wie bei allen anderen Belegarten
    (`routes/helpers/numbering.py`, CLAUDE.md 5.3). ``db`` bleibt als Parameter
    stehen, damit die Aufrufer unveraendert bleiben; der Zaehler liest die
    Datenbank ueber ``get_db()`` wie jeder andere Generator.
    """
    from routes.helpers.numbering import generate_delivery_note_number as naechste

    return await naechste()


async def auto_create_delivery_note(
    db,
    freight: RegisteredFreight,
    packing_item_ids: list,
    current_user,
    create_data=None,
) -> str | None:
    """Auto-generate a delivery note when freight is registered."""
    note_items = []
    packing_items = []
    if packing_item_ids:
        packing_items = await db.packing_items.find(
            {"id": {"$in": packing_item_ids}}, {"_id": 0}
        ).to_list(100)

    for pi in packing_items:
        note_items.append(DeliveryNoteItem(
            position_number=pi.get("position_number") or (len(note_items) + 1),
            article_name=pi.get("article_name"),
            variant_number=pi.get("variant_number"),
            quantity=pi.get("quantity_packed") or pi.get("quantity_production", 0),
            unit="Stück",
            notes=None,
            packing_item_id=pi.get("id"),
        ))

    # If no packing items, create a single item from content_description
    if not note_items and freight.content_description:
        note_items.append(DeliveryNoteItem(
            position_number=1,
            article_name=freight.content_description,
            quantity=1,
            unit="Stück",
        ))

    # Absender = die eigenen Firmendaten (CLAUDE.md 5.15)
    absender = absender_aus_firmendaten(await db.company_settings.find_one({}, {"_id": 0}))

    # Anonymization
    is_anonymous = False
    anon_sender_name = anon_sender_address = anon_sender_zip = anon_sender_city = anon_sender_country = None
    if create_data and getattr(create_data, "anonymize_delivery_note", False):
        is_anonymous = True
        anon_sender_name = getattr(create_data, "anonymous_sender_name", None)
        anon_sender_address = getattr(create_data, "anonymous_sender_address", None)
        anon_sender_zip = getattr(create_data, "anonymous_sender_zip", None)
        anon_sender_city = getattr(create_data, "anonymous_sender_city", None)
        anon_sender_country = getattr(create_data, "anonymous_sender_country", None)

    number = await generate_delivery_note_number(db)

    note = DeliveryNote(
        delivery_note_number=number,
        order_number=freight.order_number,
        customer_name=freight.customer_name,
        customer_id=freight.customer_id,
        packing_item_ids=packing_item_ids or [],
        **absender,
        recipient_name=freight.customer_name,
        recipient_address=freight.delivery_address,
        recipient_zip=freight.delivery_zip,
        recipient_city=freight.delivery_city,
        recipient_country=freight.delivery_country or "Deutschland",
        is_anonymous=is_anonymous,
        anonymous_sender_name=anon_sender_name,
        anonymous_sender_address=anon_sender_address,
        anonymous_sender_zip=anon_sender_zip,
        anonymous_sender_city=anon_sender_city,
        anonymous_sender_country=anon_sender_country,
        items=note_items,
        delivery_date=freight.pickup_date,
        notes=f"{AUTO_NOTIZ} ({freight.carrier or 'Spediteur'})",
        status="erstellt",
        created_by=current_user.id,
    )
    await db.delivery_notes.insert_one(note.dict())

    # Update packing items with delivery note reference
    if packing_item_ids:
        await db.packing_items.update_many(
            {"id": {"$in": packing_item_ids}},
            {"$set": {"delivery_note_id": note.id, "delivery_note_requested": True,
                      "updated_at": datetime.now(timezone.utc)}}
        )

    return note.id


# ---------------------------------------------------------------------------
# Lager-Pick (FIFO consumption)
# ---------------------------------------------------------------------------

# Vorlauf, mit dem eine geplante Auslagerung vom Lagerbestand in die Packliste
# wandert. Bis dahin bleibt die Menge als verplante Position im Lager sichtbar.
PLANNED_HANDOVER_LEAD_DAYS = 7


def parse_future_timestamp(value, field_label="Zeitpunkt"):
    """Parst einen ISO-Zeitstempel und stellt sicher, dass er in der Zukunft liegt.
    Gleiche Konvention wie `POST /packing-items/schedule-send`."""
    try:
        if isinstance(value, str):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        else:
            parsed = value
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Ungültiges Datumsformat: {exc}")

    if parsed <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=400, detail=f"{field_label} muss in der Zukunft liegen"
        )
    return parsed


def fifo_order(items: list) -> list:
    """Lager-Lose in Entnahmereihenfolge: das älteste zuerst.

    Sortiert wird **in Python**, nicht über `.sort("created_at", 1)`.
    `created_at` liegt je nach Erzeuger als ISO-String oder als BSON-Date vor
    (siehe `_iso_timestamp`), und MongoDB sortiert erst nach BSON-Typ und dann
    nach Wert — String steht dabei vor Date. Damit lief jedes vom Wareneingang
    angelegte Los grundsätzlich vor jedem per Split oder Zugangsbuchung
    entstandenen, unabhängig vom Alter. Eine Entnahme über zwei Lose griff
    deshalb in der falschen Reihenfolge zu (aufgefallen an BEST-2026-00106:
    20.000 aus dem jüngeren, dann 10.000 aus dem älteren Los).

    Der Erzeuger schreibt inzwischen ein datetime und
    `scripts/migrate_packing_item_dates` räumt den Altbestand auf; diese
    Sortierung ist trotzdem die Absicherung, weil ein einziger String-Schreiber
    genügt, um die Reihenfolge wieder zu kippen.
    """
    return sorted(items, key=lambda item: _iso_timestamp(item.get("created_at")) or "")


#: Wie oft ein Los erneut versucht wird, wenn jemand gleichzeitig entnimmt.
#: Drei genügen: bei jedem Versuch hat mindestens ein Beteiligter Erfolg, und
#: mehr als eine Handvoll gleichzeitiger Auslagerungen gibt es hier nicht.
_LOT_RETRIES = 3


async def _consume_from_lot(db, lot_id: str, wanted: int, grund: str,
                            user_id: str | None, now: datetime,
                            entnahme_id: str | None = None) -> dict | None:
    """Bis zu ``wanted`` Stück **atomar** aus einem Los nehmen.

    Gibt ``None`` zurück, wenn nichts entnommen wurde (das Los ist inzwischen
    leer oder verplant), sonst den Rückbauschein für :func:`_return_to_lot`:
    Menge, tatsächlich abgezogene Verpackt-Menge und die ID der Bewegung.

    Bis 2026-09-09 wurde die Menge gelesen, in Python verrechnet und **absolut**
    zurückgeschrieben (AUDIT.md #6). Zwei gleichzeitige Auslagerungen lasen
    damit denselben Stand und schrieben beide ihr Ergebnis: bei einem Los über
    10.000 Stück und zwei Entnahmen à 8.000 gingen **16.000 raus**, während der
    Bestand 2.000 anzeigte. Jetzt entscheidet die Datenbank: der Filter
    ``quantity_production >= take`` und das ``$inc`` sind eine einzige
    Operation, die entweder ganz oder gar nicht greift.

    Transaktionen wären der andere Weg, brauchen aber ein Replica-Set - die
    Anwendung läuft gegen ein einzelnes MongoDB (docker-compose.server.yml).
    """
    for _ in range(_LOT_RETRIES):
        lot = await db.packing_items.find_one({"id": lot_id}, {"_id": 0, "quantity_production": 1})
        verfuegbar = int((lot or {}).get("quantity_production") or 0)
        if verfuegbar <= 0:
            return 0
        take = min(verfuegbar, wanted)

        bewegung = stock_movement("out", -take, grund, user_id, now, entnahme_id)
        # Nur für den Rückbau (AUDIT.md #128): damit lässt sich genau diese
        # Bewegung wieder entfernen, falls die Auslagerung danach scheitert.
        bewegung["id"] = str(_uuid.uuid4())
        aktualisiert = await db.packing_items.find_one_and_update(
            {
                "id": lot_id,
                "status": "offen",
                "planned_customer_id": {"$in": [None, ""]},
                # Der Kern: das Los muss die Menge **jetzt noch** haben.
                "quantity_production": {"$gte": take},
            },
            {
                "$inc": {"quantity_production": -take, "quantity_packed": -take},
                "$set": {"updated_at": now},
                "$push": {"stock_movements": bewegung},
            },
            return_document=ReturnDocument.AFTER,
        )
        if aktualisiert is None:
            continue  # jemand war schneller - mit dem neuen Stand erneut versuchen

        # Nachlauf: `quantity_packed` darf nicht negativ werden, und ein leeres
        # Los fällt auf `versendet`, damit es aus dem Bestand verschwindet.
        gepackt_nach = int(aktualisiert.get("quantity_packed") or 0)
        gepackt_vorher = gepackt_nach + take
        nach = {}
        if gepackt_nach < 0:
            nach["quantity_packed"] = 0
            gepackt_nach = 0
        leer = int(aktualisiert.get("quantity_production") or 0) <= 0
        if leer:
            nach.update({"status": "versendet", "quantity_production": 0, "quantity_packed": 0})
            gepackt_nach = 0
        if nach:
            await db.packing_items.update_one({"id": lot_id}, {"$set": nach})
        return {
            "lot_id": lot_id,
            "quantity": take,
            "packed": gepackt_vorher - gepackt_nach,
            "movement_id": bewegung["id"],
            "emptied": leer,
        }
    return None


async def _return_to_lot(db, schein: dict, now: datetime) -> None:
    """Macht eine Entnahme aus :func:`_consume_from_lot` rückgängig.

    Relativ über ``$inc``, nie absolut: in der Zwischenzeit darf jemand
    anderes aus demselben Los genommen haben, und dessen Entnahme bleibt
    stehen. Die Bewegung wird entfernt, nicht gegengebucht - die Auslagerung
    hat nie stattgefunden. Ein durch die Entnahme geleertes Los kommt von
    `versendet` zurück nach `offen`; nur diese Entnahme kann es geleert
    haben, denn ein `versendet`es Los fasst niemand mehr an.
    """
    aenderung = {
        "$inc": {"quantity_production": schein["quantity"],
                 "quantity_packed": schein["packed"]},
        "$set": {"updated_at": now},
        "$pull": {"stock_movements": {"id": schein["movement_id"]}},
    }
    if schein.get("emptied"):
        aenderung["$set"]["status"] = "offen"
    await db.packing_items.update_one({"id": schein["lot_id"]}, aenderung)


async def _auslagerung_gescheitert(db, scheine: list, now: datetime):
    """Entnahmen zurückbuchen und mit 500 abbrechen (AUDIT.md #128).

    Aus einem ``except`` heraus aufgerufen: ``logger.exception`` schreibt die
    eigentliche Ursache ins Log, der Aufrufer bekommt eine klare Meldung.
    """
    logger.exception("Lager-Pick gescheitert, buche %s Los(e) zurück", len(scheine))
    offen = []
    for schein in scheine:
        try:
            await _return_to_lot(db, schein, now)
        except Exception:  # pragma: no cover - nur bei Datenbankausfall
            logger.exception("Rückbuchung ins Los %s gescheitert (%s Stk.)",
                             schein["lot_id"], schein["quantity"])
            offen.append(schein)
    if offen:  # pragma: no cover - nur bei Datenbankausfall
        raise HTTPException(
            status_code=500,
            detail=("Auslagerung gescheitert, und die Rückbuchung ins Lager ist für "
                    + ", ".join(f"{s['quantity']} Stk. aus Los {s['lot_id']}" for s in offen)
                    + " nicht gelungen - bitte den Bestand prüfen."),
        )
    raise HTTPException(
        status_code=500,
        detail="Auslagerung gescheitert - der Bestand ist unverändert, bitte erneut versuchen.",
    )


async def perform_lager_pick(
    db,
    *,
    article_id: str,
    variant_id: str | None,
    quantity: int,
    customer_id: str,
    transport_provider: str | None,
    user_label: str,
    scheduled_at=None,
    user_id: str | None = None,
) -> dict:
    """Entnimmt eine Stückzahl per FIFO aus dem Lager-Bestand und erstellt
    ein neues Verpackungs-Item für den Zielkunden.

    Mit `scheduled_at` wird die Auslagerung **geplant**: Der Bestand wird sofort
    entnommen (die Menge ist damit reserviert und kann nicht doppelt verplant
    werden), die neue Position bleibt aber im Status `offen` und trägt
    `scheduled_send_at`. Der Worker in `server.py` schaltet sie zum Termin auf
    `in_verpackung` — derselbe Mechanismus wie „Geplant senden" in der Packliste,
    inklusive „Planung aufheben".

    Raises HTTPException for invalid input or missing warehouse.
    """
    if not article_id or not customer_id or quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="article_id, customer_id und quantity (>0) sind Pflichtfelder",
        )

    scheduled_dt = parse_future_timestamp(scheduled_at, "Geplanter Zeitpunkt") if scheduled_at else None

    warehouse = await ensure_warehouse_customer(db)

    target_customer = await db.customers.find_one({"id": customer_id})
    if not target_customer:
        raise HTTPException(status_code=400, detail="Empfänger-Kunde nicht gefunden")
    if target_customer.get("is_internal_warehouse"):
        raise HTTPException(status_code=400, detail="Ziel darf nicht der Lager-Kunde selbst sein")

    # Bereits verplante Positionen sind reserviert und dürfen vom FIFO NICHT
    # angefasst werden – sonst würde eine neue Auslagerung eine Menge aufzehren,
    # die für einen anderen Kunden schon fest zugesagt ist.
    query = {
        "customer_id": warehouse["id"],
        "article_id": article_id,
        "status": "offen",
        "planned_customer_id": {"$in": [None, ""]},
    }
    if variant_id:
        query["variant_id"] = variant_id
    else:
        query["$or"] = [{"variant_id": {"$exists": False}}, {"variant_id": None}, {"variant_id": ""}]

    sources = fifo_order(await db.packing_items.find(query).to_list(1000))

    now = datetime.now(timezone.utc)
    ts_label = now.strftime("%d.%m.%Y %H:%M UTC")
    target_name = (
        target_customer.get("company")
        or f"{target_customer.get('first_name','')} {target_customer.get('last_name','')}".strip()
        or "Kunde"
    )

    # Eine Kennung je Entnahme, zugleich die ID der neuen Zielposition: jeder
    # Abgang aus jedem Los trägt sie als `entnahme_id` (Anzeige gruppiert).
    neue_id = str(_uuid.uuid4())
    remaining = quantity
    consumed_ids: list[str] = []
    scheine: list[dict] = []
    template_source = None
    grund = (
        (f"Reserviert für „{target_name}\" · Versand KW {scheduled_dt.isocalendar()[1]}"
         if scheduled_dt else f"Auslagerung an „{target_name}\"")
        + (f" · Spediteur: {transport_provider}" if transport_provider else "")
    )
    try:
        for src in sources:
            if remaining <= 0:
                break
            if template_source is None:
                template_source = src
            schein = await _consume_from_lot(
                db, src["id"], remaining, grund, user_id, now, entnahme_id=neue_id,
            )
            if not schein:
                continue
            scheine.append(schein)
            consumed_ids.append(src["id"])
            remaining -= schein["quantity"]
    except Exception:
        await _auslagerung_gescheitert(db, scheine, now)

    consumed_qty = quantity - remaining
    if consumed_qty <= 0:
        raise HTTPException(
            status_code=400,
            detail="Kein verfügbarer Lagerbestand für dieses Produkt / diesen Artikel",
        )

    # Neues Pick-Item.
    #
    # Sofort  → gehört dem Zielkunden und geht direkt in die Verpackung.
    # Geplant → bleibt beim **Lager-Kunden** und trägt den Zielkunden nur in den
    #           `planned_*`-Feldern. Damit steht die Menge weiter im Lagerbestand
    #           (als eigene, sichtbar verplante Position) statt wochenlang in der
    #           Packliste. `handover_planned_lager_picks` schreibt sie
    #           PLANNED_HANDOVER_LEAD_DAYS vor dem Termin auf den Zielkunden um.
    pick_item = {"id": neue_id}
    if template_source:
        for f in ALWAYS_INHERITED:
            if template_source.get(f) is not None:
                pick_item[f] = template_source[f]

    if scheduled_dt:
        pick_item["customer_id"] = warehouse["id"]
        pick_item["customer_number"] = warehouse.get("customer_number")
        pick_item["customer_name"] = (
            warehouse.get("company")
            or f"{warehouse.get('first_name','')} {warehouse.get('last_name','')}".strip()
            or "Eigenes Lager"
        )
        pick_item["planned_customer_id"] = target_customer["id"]
        pick_item["planned_customer_number"] = target_customer.get("customer_number")
        pick_item["planned_customer_name"] = target_name
        pick_item["scheduled_send_at"] = scheduled_dt
    else:
        pick_item["customer_id"] = target_customer["id"]
        pick_item["customer_number"] = target_customer.get("customer_number")
        pick_item["customer_name"] = target_name

    schedule_label = (
        f" · geplant für {scheduled_dt.strftime('%d.%m.%Y')} "
        f"(KW {scheduled_dt.isocalendar()[1]}), Übergabe an die Pickliste "
        f"{PLANNED_HANDOVER_LEAD_DAYS} Tage vorher"
        if scheduled_dt else ""
    )
    pick_item.update({
        "quantity_production": consumed_qty,
        "quantity_packed": 0,
        "status": "offen" if scheduled_dt else "in_verpackung",
        "is_anonymous": False,
        "created_by": user_id,
        "created_at": now,
        "warehouse_notes": (
            f"[{ts_label}] Lager-Pick: {consumed_qty} Stk. aus Lagerbestand an "
            f"„{target_name}\" durch {user_label}"
            + (f" · Spediteur: {transport_provider}" if transport_provider else "")
            + schedule_label
        ),
    })
    if transport_provider:
        pick_item["transport_provider"] = transport_provider

    # Ab hier ist der Bestand aus den Losen heraus. Scheitert das Anlegen der
    # Zielposition, kommt die Menge zurück (AUDIT.md #128) - sonst wäre sie
    # weder im Lager noch beim Kunden, und eine Transaktion, die das von selbst
    # erledigte, gibt es ohne Replica-Set nicht.
    try:
        await db.packing_items.insert_one(pick_item)
    except Exception:
        await _auslagerung_gescheitert(db, scheine, now)

    if scheduled_dt:
        handover = scheduled_dt - timedelta(days=PLANNED_HANDOVER_LEAD_DAYS)
        message = (
            f"{consumed_qty} Stk. für „{target_name}\" im Lager reserviert – Versand "
            f"KW {scheduled_dt.isocalendar()[1]}/{scheduled_dt.isocalendar()[0]}, "
            f"Übergabe an die Pickliste am {handover.strftime('%d.%m.%Y')}"
        )
    else:
        message = f"{consumed_qty} Stk. aus Lager an „{target_name}\" ausgelagert"
    if remaining > 0:
        message += f" (Achtung: {remaining} Stk. fehlten im Bestand)"

    return {
        "success": True,
        "new_item_id": pick_item["id"],
        "consumed": consumed_ids,
        "consumed_qty": consumed_qty,
        "shortfall": remaining,
        "scheduled_at": scheduled_dt.isoformat() if scheduled_dt else None,
        "message": message,
    }


async def get_free_stock_quantities(db, keys: list[tuple]) -> dict:
    """Freier Bestand je ``(article_id, variant_id)`` — ein Batch-Query.

    „Frei" heißt: beim Lager-Kunden, Status ``offen``, nicht verplant. Genau die
    Menge, die ``perform_lager_pick`` entnehmen kann. Wer im UI eine andere Zahl
    als verfügbar anzeigt, verspricht Ware, die der Pick nicht liefert.
    """
    if not keys:
        return {}
    warehouse = await ensure_warehouse_customer(db)
    article_ids = list({k[0] for k in keys if k[0]})
    if not article_ids:
        return {}

    rows = await db.packing_items.aggregate([
        {"$match": {
            "customer_id": warehouse["id"],
            "article_id": {"$in": article_ids},
            "status": "offen",
            "planned_customer_id": {"$in": [None, ""]},
        }},
        {"$group": {
            "_id": {"article_id": "$article_id", "variant_id": "$variant_id"},
            "total": {"$sum": "$quantity_production"},
        }},
    ]).to_list(2000)

    result = {}
    for row in rows:
        key = (row["_id"].get("article_id"), row["_id"].get("variant_id") or None)
        result[key] = result.get(key, 0) + int(row.get("total") or 0)
    return {k: result.get((k[0], k[1] or None), 0) for k in keys}


async def book_stock_in(
    db,
    *,
    article_id: str,
    variant_id: str | None,
    quantity: int,
    note: str | None,
    user_label: str,
    user_id: str | None = None,
    article_name: str | None = None,
    variant_number: str | None = None,
    now=None,
) -> dict:
    """Bucht eine Menge ohne Bestellung direkt ins Lager (Zugang).

    Der reguläre Weg ins Lager führt über den Wareneingang oder den
    Restposten-Split. Für Lagerware braucht es zusätzlich die Handbuchung:
    eine Restmenge taucht auf, eine Inventur findet mehr als gedacht, oder die
    Ware kam ohne Beleg. Ergebnis ist eine ganz normale Lagerposition
    (Status ``offen``), damit FIFO, Korrektur und Auslagerung ohne Sonderfall
    darauf laufen.

    Bewusst **ohne** ``purchase_order_id``: der Wareneingang erkennt über
    ``purchase_order_id + position_number``, ob zu einer Bestellposition schon
    ein Packing-Item existiert. Eine Handbuchung mit fremder Bestellnummer
    würde diese Erkennung verfälschen.

    Maße und Gewicht kommen aus der Artikel-Variante, damit die Position im
    Lagerbestand dieselben Produkt-Eckdaten zeigt wie eine aus dem Wareneingang.
    """
    quantity = int(quantity or 0)
    if quantity <= 0:
        raise HTTPException(status_code=400, detail="Menge muss größer als 0 sein")
    if not article_id:
        raise HTTPException(status_code=400, detail="article_id ist ein Pflichtfeld")

    variant_id = variant_id or None
    warehouse = await ensure_warehouse_customer(db)
    now = now or datetime.now(timezone.utc)

    article = await db.articles.find_one({"id": article_id}, {"_id": 0}) or {}
    variant = None
    if variant_id:
        variant = next(
            (v for v in (article.get("variants") or []) if v.get("id") == variant_id), None
        )

    item = {
        "id": str(_uuid.uuid4()),
        "customer_id": warehouse["id"],
        "customer_number": warehouse.get("customer_number"),
        "customer_name": (
            warehouse.get("company")
            or f"{warehouse.get('first_name','')} {warehouse.get('last_name','')}".strip()
            or "Eigenes Lager"
        ),
        "article_id": article_id,
        "article_name": article_name or article.get("name"),
        "variant_id": variant_id,
        "variant_number": variant_number or (variant or {}).get("article_number_7"),
        "quantity_production": quantity,
        "quantity_packed": 0,
        "status": "offen",
        "is_anonymous": False,
        "created_by": user_id,
        "created_at": now,
    }
    if variant:
        for field in ("width", "length", "weight_per_1000"):
            if variant.get(field) is not None:
                item[field] = variant[field]

    audit = (
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] Zugang: {quantity} Stk. "
        f"manuell eingebucht durch {user_label}"
    )
    if note:
        audit += f" · Notiz: {note}"
    item["warehouse_notes"] = audit

    await db.packing_items.insert_one(item)

    return {
        "success": True,
        "packing_item_id": item["id"],
        "quantity": quantity,
        "message": f"{quantity} Stk. ins Lager eingebucht",
    }


def _bestand_veraendert(jetzt: int) -> str:
    return (f"Der Bestand der Position hat sich inzwischen geändert (jetzt "
            f"{jetzt:,} Stk.)".replace(",", ".")
            + " - bitte neu laden und die Korrektur mit der aktuellen Menge wiederholen.")


async def correct_stock_quantity(db, *, packing_item_id, quantity, note, user_label, now=None,
                                 expected_before=None, user_id=None):
    """Korrigiert die Menge einer **Lagerware**-Position (Inventur/Fehlbuchung).

    Nötig, weil Lagerware seit der Packlisten-Bereinigung nur noch im
    Lagerbestand-Tab auftaucht — ohne diesen Weg wäre eine Fehlbuchung dort
    nicht mehr zu reparieren.

    Bewusst eine **absolute** Menge (wie die Muster-Korrektur), keine Differenz:
    bei einer Inventur zählt man den Ist-Bestand, nicht die Abweichung. Die
    Menge wandert nicht zur Ursprungsposition zurück — die ist längst weiter.

    Gerade weil die Menge absolut ist, schreibt die Korrektur nur auf den
    Stand, von dem der Nutzer ausging (AUDIT.md #69). ``expected_before`` ist
    die Menge, die der Dialog angezeigt hat; weicht der Bestand davon ab, ist
    inzwischen ausgelagert oder zugebucht worden, und die eingegebene Zahl
    beruht auf einer überholten Annahme. Vorher schrieb sie trotzdem: 10.000
    im Dialog, 9.500 eingegeben, dazwischen 8.000 ausgelagert - der Bestand
    behauptete 9.500, im Regal lagen 1.500.
    """
    quantity = int(quantity or 0)
    if quantity <= 0:
        raise HTTPException(
            status_code=400,
            detail="Menge muss größer als 0 sein. Zum Ausbuchen die Position löschen.",
        )

    item = await db.packing_items.find_one({"id": packing_item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Position nicht gefunden")

    warehouse = await ensure_warehouse_customer(db)
    if not warehouse or item.get("customer_id") != warehouse["id"]:
        raise HTTPException(
            status_code=400,
            detail="Nur Lagerware-Positionen können hier korrigiert werden.",
        )
    if item.get("status") != "offen":
        raise HTTPException(
            status_code=400,
            detail="Nur eingelagerte Positionen (Status offen) können korrigiert werden.",
        )
    if item.get("planned_customer_id"):
        # Eine geplante Auslagerung ist zugesagte Ware (CLAUDE.md 5.5a): erst
        # die Planung aufheben, dann liegt die Menge frei und ist korrigierbar.
        raise HTTPException(
            status_code=400,
            detail="Die Position ist für eine geplante Auslagerung reserviert. "
                   "Erst die Planung aufheben, dann korrigieren.",
        )

    now = now or datetime.now(timezone.utc)
    before = int(item.get("quantity_production") or 0)
    if expected_before is not None and int(expected_before) != before:
        raise HTTPException(status_code=409, detail=_bestand_veraendert(before))

    audit = (
        f"[{now.strftime('%d.%m.%Y %H:%M UTC')}] Bestand korrigiert: "
        f"{before} → {quantity} Stk. durch {user_label}"
    )
    if note:
        audit += f" · Notiz: {note}"

    # Geschrieben wird nur, solange Menge, Status und Kunde so stehen wie
    # gelesen - sonst hat zwischen Lesen und Schreiben eine Entnahme (`$inc`
    # in `perform_lager_pick`) oder eine Reservierung stattgefunden, und das
    # absolute `$set` wischte sie weg.
    geschrieben = await db.packing_items.update_one(
        {"id": item["id"], "quantity_production": item.get("quantity_production"),
         "status": "offen", "customer_id": warehouse["id"],
         "planned_customer_id": {"$in": [None, ""]}},
        {
            "$set": {
                "quantity_production": quantity,
                # Verpackte Menge darf die Gesamtmenge nicht übersteigen.
                "quantity_packed": min(int(item.get("quantity_packed") or 0), quantity),
                "updated_at": now,
            },
            # Vorzeichenbehaftete Differenz, damit die Bewegungsliste zeigt, in
            # welche Richtung korrigiert wurde — und damit der zurückgerechnete
            # Zugang (siehe `stock_movement`) weiter stimmt.
            "$push": {"stock_movements": stock_movement(
                "correction", quantity - before,
                f"Bestand korrigiert: {before} → {quantity} Stk."
                + (f" · {note}" if note else ""),
                user_id, now,
            )},
        },
    )
    if geschrieben.matched_count == 0:
        aktuell = await db.packing_items.find_one(
            {"id": item["id"]}, {"_id": 0, "quantity_production": 1})
        raise HTTPException(status_code=409, detail=_bestand_veraendert(
            int((aktuell or {}).get("quantity_production") or 0)))
    await append_warehouse_note(db, item["id"], item.get("warehouse_notes"), audit, now)

    return {
        "success": True,
        "quantity_before": before,
        "quantity": quantity,
        "message": f"Bestand von {before} auf {quantity} Stk. korrigiert",
    }


# ---------------------------------------------------------------------------
# Internal warehouse stock aggregation
# ---------------------------------------------------------------------------

# Status, die echten Bestand darstellen. `versendet` ist Historie und zählt
# bewusst NICHT mit – ausgelagerte Ware ist kein Bestand mehr. Die Schlüssel der
# Antwort heißen exakt wie die Item-Status, damit die Zählweise eindeutig bleibt.
STOCK_STATUSES = ("offen", "in_verpackung", "fertig")


def leer_als_null(feld: str) -> dict:
    """Aggregations-Ausdruck: fehlendes Feld, `null` und `""` werden zu `null`.

    Für einen `$group`-Schlüssel sind das **drei verschiedene Gruppen** — ein
    fehlendes Feld fällt aus dem Schlüsseldokument ganz heraus. Genau das
    passierte im Lagerbestand: `split_off` übernimmt nur gesetzte Felder, die
    abgespaltene Position hat also gar kein `variant_id`, während eine über
    `POST /packing-items` angelegte `null` trägt. Dieselbe Ware stand in zwei
    Zeilen, und welche vorn stand, war Zufall.
    """
    return {"$cond": [{"$eq": [{"$ifNull": ["$" + feld, ""]}, ""]}, None, "$" + feld]}

# Obergrenze der mitgelieferten Historien-Einträge je Artikel/Variante.
STOCK_HISTORY_LIMIT = 50


# Warnstufen einer Lagerware. Einzige Stelle, an der entschieden wird, ob eine
# Ware kritisch ist — der Lagerbestand-Tab und die Dashboard-Kachel hängen beide
# daran, und zwei Auslegungen derselben Frage hatten wir hier schon einmal.
STOCK_LEVEL_CRITICAL = ("empty", "low")


def stock_level(available_qty: int, master: dict | None) -> str:
    """Warnstufe einer Ware aus verfügbarer Menge und Stammsatz.

    - ``unmanaged`` – kein Stammsatz **oder ein inaktiver**. Ein Restposten aus
      einem Split ist keine Lagerware, und eine stillgelegte auch nicht — beide
      als „leer" zu melden wäre Lärm. Das betrifft besonders die von
      ``migrate_stock_articles`` angelegten Sätze: die sind bewusst inaktiv und
      ohne Preis, bis jemand sie pflegt.
    - ``empty``     – Lagerware ohne verfügbare Menge.
    - ``low``       – unter dem Mindestbestand (``min_stock`` = 0 heißt „nur bei
      0 warnen", nicht „immer warnen").
    - ``ok``        – alles in Ordnung.

    Bezugsgröße ist ausschließlich ``offen``, nicht die Summe über
    ``STOCK_STATUSES``. Nur diese Menge kann ``perform_lager_pick`` überhaupt
    entnehmen; was in Kommissionierung liegt oder fertig gepackt ist, gehört
    schon einem Auftrag. Über die Gesamtsumme zu warnen käme zu spät — der
    Bestand sähe voll aus, während nichts mehr lieferbar ist. Reservierte
    (verplante) Positionen sind ohnehin ausgeschlossen, sie zählen gar nicht
    erst in ``offen``.
    """
    if not master or not master.get("is_active", True):
        return "unmanaged"
    if available_qty <= 0:
        return "empty"
    min_stock = int(master.get("min_stock") or 0)
    if min_stock > 0 and available_qty < min_stock:
        return "low"
    return "ok"


def _stock_master_info(master: dict) -> dict:
    """Die Felder des Stammsatzes, die der Lagerbestand-Tab und das
    Angebotsformular brauchen — bewusst ohne Menge (die kommt aus dem Bestand)."""
    return {
        "id": master.get("id"),
        "price_per_1000": master.get("price_per_1000"),
        "purchase_price_per_1000": master.get("purchase_price_per_1000"),
        "min_stock": int(master.get("min_stock") or 0),
        "is_active": bool(master.get("is_active", True)),
        "supplier_id": master.get("supplier_id"),
        "supplier_name": master.get("supplier_name"),
        "notes": master.get("notes"),
    }


def _warehouse_customer_info(warehouse: dict) -> dict:
    return {
        "id": warehouse["id"],
        "customer_number": warehouse.get("customer_number"),
        "company": warehouse.get("company"),
        "first_name": warehouse.get("first_name"),
        "last_name": warehouse.get("last_name"),
    }


def _iso_timestamp(value):
    """`created_at` liegt je nach Erzeuger als datetime oder als ISO-String vor
    (Wareneingang schreibt String, Split/Pick schreiben datetime)."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
    return value or None


def _origin_summary(positions: list) -> dict:
    """Herkunftskunden der **entnehmbaren** Lose einer Bestandszeile.

    Ware, die über „Zum Lager schicken" aus der Pickliste kommt, merkt sich den
    Kunden, für den sie ursprünglich produziert wurde (`origin_customer_*`,
    gesetzt in `split_off`). Echte Lagerware (Zugangsbuchung, Bestellung aufs
    Lager) hat keine Herkunft.

    Eine Bestandszeile fasst Produkt + Artikel zusammen und kann deshalb Lose
    **verschiedener** Herkunft enthalten. Der Auslager-Dialog belegt den
    Empfänger nur vor, wenn es genau eine gibt und kein Los ohne Herkunft
    dazwischenliegt — sonst wäre der Vorschlag schlicht falsch, denn die
    Entnahme läuft per FIFO über alle Lose (`perform_lager_pick`).

    Bezugsgröße ist `offen`: nur diese Menge kann `perform_lager_pick` nehmen.

    Rückgabe:
        `origin_customers` – je Herkunft eine Zeile mit Menge, `customer_id`
        ist `None` für Lose ohne Herkunft; nach Menge absteigend.
        `origin_customer`  – die eine eindeutige Herkunft, sonst `None`.
    """
    buckets: dict = {}
    for p in positions:
        if p.get("status") != "offen":
            continue
        quantity = int(p.get("quantity_production") or 0)
        if quantity <= 0:
            continue
        key = p.get("origin_customer_id") or None
        entry = buckets.setdefault(key, {
            "customer_id": key,
            "customer_number": p.get("origin_customer_number"),
            "customer_name": p.get("origin_customer_name"),
            "quantity": 0,
        })
        entry["quantity"] += quantity

    origins = sorted(buckets.values(), key=lambda e: -e["quantity"])
    eindeutig = origins[0] if len(origins) == 1 and origins[0]["customer_id"] else None
    return {"origin_customers": origins, "origin_customer": eindeutig}


def _build_stock_history(raw_entries: list) -> list:
    """Führt die `warehouse_notes` aller Items einer Gruppe zu einer flachen,
    zeitlich absteigenden Liste zusammen (eine Notiz-Zeile = ein Eintrag)."""
    entries = []
    for raw in raw_entries:
        created_at = _iso_timestamp(raw.get("created_at"))
        for line in (raw.get("notes") or "").split("\n"):
            line = line.strip()
            if line:
                entries.append({
                    "item_id": raw.get("item_id"),
                    "text": line,
                    "created_at": created_at,
                })
    entries.sort(key=lambda e: e["created_at"] or "", reverse=True)
    return entries


def _build_stock_movements(docs: list) -> list:
    """Bewegungsliste einer Lagerware: was ist dazugekommen, was ist rausgegangen.

    Je Position (= ein eingelagertes Los) entsteht **ein Zugang**, dazu kommen
    die an der Position festgehaltenen Abgänge und Korrekturen
    (`stock_movements`, siehe `stock_movement()`).

    Der Zugang wird **zurückgerechnet** — heutige Menge minus aller seither
    gebuchten Veränderungen. Dadurch erscheint jeder Weg ins Lager (Bestellung,
    Restposten-Split, manuelle Zugangsbuchung), ohne dass die erzeugende Stelle
    davon wissen muss.

    Für Lose, die **vor** Einführung der Bewegungen entnommen wurden, fehlt der
    Abgang; ihr Zugang erscheint dann in Höhe des Restbestands. Das ist die
    bewusste Untergrenze — rückwirkend lässt sich der Vorgang nicht mehr
    rekonstruieren.
    """
    entries = []
    for doc in docs:
        moves = doc.get("stock_movements") or []
        delta = sum(int(m.get("quantity") or 0) for m in moves)
        eingang = int(doc.get("quantity_production") or 0) - delta
        # Ein leeres Altlos ohne jede Bewegung hat nichts zu erzählen.
        if eingang <= 0 and not moves:
            continue
        if eingang > 0:
            beleg = doc.get("order_number")
            text = f"Zugang · {beleg}" if beleg else "Zugang ins Lager"
            # Kam das Los aus der Pickliste zurück, steht hier für wen es
            # ursprünglich produziert wurde — genau die Frage, die man sich beim
            # Auslagern stellt.
            if doc.get("origin_customer_name"):
                text += f" · Herkunft: {doc['origin_customer_name']}"
            entries.append({
                "item_id": doc.get("id"),
                "type": "in",
                "quantity": eingang,
                "text": text,
                "created_at": _iso_timestamp(doc.get("created_at")),
                "user": doc.get("created_by"),
                # Nur ein noch eingelagertes Los lässt sich korrigieren oder
                # löschen — die Knöpfe hängen deshalb an seiner Zugangszeile.
                "position_status": doc.get("status"),
                "position_quantity": int(doc.get("quantity_production") or 0),
            })
        # Los-Kennung für die aufgeklappten Anteile einer Entnahme
        # („aus BEST-…“ bzw. „aus Los vom …“), rein additiv.
        lot_created_at = _iso_timestamp(doc.get("created_at"))
        lot_order_number = doc.get("order_number")
        for m in moves:
            entries.append({
                "item_id": doc.get("id"),
                "type": m.get("type") or "out",
                "quantity": int(m.get("quantity") or 0),
                "text": m.get("text") or "",
                "created_at": _iso_timestamp(m.get("created_at")),
                "user": m.get("user"),
                "entnahme_id": m.get("entnahme_id"),
                "lot_created_at": lot_created_at,
                "lot_order_number": lot_order_number,
            })
    entries.sort(key=lambda e: e["created_at"] or "", reverse=True)
    return entries


# Bestellstatus, in denen Ware zugesagt ist und kommt. `draft`/`pending` sind
# keine Zusage an niemanden, `completed` ist erledigt, `cancelled` kommt nie,
# und eine Quelle einer Sammelbestellung (`merged`) trägt ihre Ware nicht mehr
# selbst — die Sammelbestellung tut es.
ZULAUF_BESTELLSTATUS = ("ordered", "delivered")


def _zulauf_sortierung(eintrag: dict) -> tuple:
    """Nach (Jahr, KW), ohne KW zuletzt; bei Gleichstand stabil über Nummer
    und Position, sonst wechselte die Reihenfolge von Aufruf zu Aufruf."""
    kw, jahr = eintrag.get("delivery_week"), eintrag.get("delivery_year")
    return (kw is None, jahr is None, jahr or 0, kw or 0,
            eintrag.get("order_number") or "", eintrag.get("position_number") or 0)


async def zulauf_je_artikel(db, warehouse_id: str) -> dict:
    """Bestellte, aber noch nicht eingelagerte Ware je ``(article_id, variant_id)``.

    **Warum es den Zulauf gibt:** Eine Lagerware wird über „Nachbestellen“ als
    Bestellung auf den Lager-Kunden nachgekauft (§5.5c). Bis sie eingelagert
    war, zeigte der Lagerbestand-Tab nur „leer“ oder „fast leer“ — ob schon
    nachbestellt war, sah niemand, und eine zweite Nachbestellung lag nahe.

    **Der Zulauf ist kein Bestand.** Er fließt weder in ``STOCK_STATUSES`` noch
    in ``stock_level`` noch in die Dashboard-Kachel: Was kommt, lässt sich
    nicht auslagern, und eine Warnung, die der Zulauf stumm schaltet, wäre
    falsch, sobald sich die Lieferung verschiebt.

    **Die Grenze ist ``sent_to_logistics`` an der Bestellposition.** Ab dann
    gibt es eine Verpackungsposition beim Lager-Kunden, und die Ware zählt in
    ``offen`` (§5.5). Davor ist sie Zulauf, auch wenn der Wareneingang die
    Ist-Menge schon erfasst hat — das meldet ``im_wareneingang``. So steht
    dieselbe Ware nie zugleich im Zulauf und im Bestand.

    Menge ist die bestellte ``quantity`` der Position, nicht
    ``effective_quantity``: Die Bestellung trägt die freigegebene Menge schon in
    ``quantity`` (``convert-to-purchase-order`` schreibt sie so), eine
    Nachbestellung hat gar keine Freigabe, und ein mitkopiertes, später
    überholtes ``selected_quantity`` gewönne sonst gegen eine geänderte
    Bestellmenge.

    Die KW kommt aus ``utils/kalenderwoche.liefer_kw`` — derselben Regel wie im
    Produktionsplan, aber ohne dessen Rückfall auf die laufende Woche.
    """
    # Spät importiert wie `generate_delivery_note_number`: `services/` lädt
    # `routes/` nicht beim Import, sonst zöge das die ganze App nach sich.
    from routes.helpers.listen import alle_dokumente
    from utils.kalenderwoche import liefer_kw

    bestellungen = await alle_dokumente(
        db, "purchase_orders",
        {"customer_id": warehouse_id,
         "status": {"$in": list(ZULAUF_BESTELLSTATUS)},
         "merged_into": {"$in": [None, ""]},
         # Eine ganz eingelagerte Bestellung bleibt oft auf `delivered` stehen;
         # sie trägt nichts mehr bei und muss nicht gelesen werden.
         "items": {"$elemMatch": {"sent_to_logistics": {"$ne": True}}}},
        projektion={"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1,
                    "delivery_week": 1, "delivery_year": 1, "shipping_date": 1,
                    "items": 1},
        zweck="Der Zulauf im Lagerbestand",
    )
    zulauf: dict = {}
    for order in bestellungen:
        kw, jahr = liefer_kw(order)
        for item in order.get("items") or []:
            if item.get("sent_to_logistics") or not item.get("article_id"):
                continue
            try:
                menge = int(float(item.get("quantity") or 0))
            except (TypeError, ValueError):
                menge = 0
            if menge <= 0:
                continue
            zulauf.setdefault((item["article_id"], item.get("variant_id") or None), []).append({
                "order_id": order.get("id"),
                "order_number": order.get("order_number"),
                "supplier_name": item.get("supplier_name") or order.get("supplier_name"),
                "position_number": item.get("position_number"),
                "quantity": menge,
                "delivery_week": kw,
                "delivery_year": jahr,
                "im_wareneingang": bool(item.get("received_quantity")),
                # Nur für eine Zeile ohne Bestand und Stammsatz, nie in der Antwort.
                "_article_name": item.get("article_name"),
                "_variant_number": item.get("variant_number"),
            })
    for eintraege in zulauf.values():
        eintraege.sort(key=_zulauf_sortierung)
    return zulauf


def _ohne_anzeigefelder(eintraege: list) -> list:
    return [{k: v for k, v in e.items() if not k.startswith("_")} for e in eintraege]


def _leere_zeile(*, article_id, article_name, variant_id, variant_number,
                 movements: tuple, master: dict | None) -> dict:
    """Eine Bestandszeile ohne Bestand: für eine Lagerware, deren letzte
    Position aufgebraucht ist, und für Ware, die nur im Zulauf steht. Beide
    sehen gleich aus — Mengen 0, keine Positionen, aber die Bewegungen
    (``movements`` = Ergebnis von ``_movements_for``)."""
    bewegungen, anzahl = movements
    return {
        "article_id": article_id,
        "article_name": article_name or "—",
        "variant_id": variant_id,
        "variant_number": variant_number,
        "item_count": 0,
        "reference": {
            "width": None, "length": None, "height": None,
            "material_look": None, "print_motif": None,
            "weight_per_1000": None, "pack_type": None,
        },
        "history": [],
        "history_count": 0,
        "movements": bewegungen,
        "movement_count": anzahl,
        "positions": [],
        **_origin_summary([]),
        **{s: 0 for s in STOCK_STATUSES},
        "stock_article": _stock_master_info(master) if master else None,
        "stock_level": stock_level(0, master),
    }


async def get_internal_warehouse_stock(db) -> dict:
    """Aggregierte Übersicht der Lagerware (Items, deren Kunde der systemweite
    Lager-Kunde ist). Liefert pro Artikel/Variante die Mengen je Status, die
    Produkt-Eckdaten eines Referenz-Items und die zusammengeführte Historie.

    Zählweise siehe `STOCK_STATUSES`: `versendet` ist kein Bestand.

    Je Bestandszeile stehen zusätzlich die **Herkunftskunden** der entnehmbaren
    Lose (`origin_customers`) und, falls eindeutig, die eine Herkunft in
    `origin_customer` — siehe `_origin_summary`. Der Auslager-Dialog belegt den
    Empfänger daraus vor.

    `items` enthält den **freien** Bestand, `planned` die reservierten Positionen
    (geplante Auslagerung, noch nicht an die Packliste übergeben) als eigene
    Zeilen — sie sind bewusst nicht Teil der Artikel-Summen.

    `movements` je Zeile ist die Bewegungsliste (Zugang / Abgang / Korrektur,
    vorzeichenbehaftet, neueste zuerst — siehe `_build_stock_movements`). Sie
    zieht **alle** Positionen des Lager-Kunden heran, auch leergelaufene, sonst
    fehlte genau die Entnahme, die ein Los aufgebraucht hat.

    Jede Zeile trägt zusätzlich ihren Lagerartikel-Stammsatz (`stock_article`,
    Festpreis/Mindestbestand) und die daraus abgeleitete Warnstufe
    (`stock_level`, siehe `stock_level()`). Lagerwaren **ohne** Bestand stehen
    als eigene Zeilen mit Mengen 0 in `items` — genau dafür gibt es den
    Stammsatz. `totals` meldet dazu `kritisch` (Anzahl leerer/knapper
    Lagerwaren) und `lagerartikel` (Anzahl aktiver Stammsätze).

    `zulauf`/`zulauf_menge` je Zeile und `totals.zulauf` sind die bestellte,
    noch nicht eingelagerte Ware (`zulauf_je_artikel`) — kein Bestand. Ware nur
    im Zulauf bekommt eine eigene Zeile mit Mengen 0.
    """
    warehouse = await ensure_warehouse_customer(db)
    empty_totals = {s: 0 for s in STOCK_STATUSES}
    empty_totals["geplant"] = 0
    empty_totals["zulauf"] = 0

    def _sum_for(status):
        return {"$sum": {"$cond": [{"$eq": ["$status", status]}, "$quantity_production", 0]}}

    # Verplante Positionen (`planned_customer_id`) sind reserviert und dürfen
    # NICHT in die Bestandszeile des Artikels einfließen – sonst wäre nicht
    # erkennbar, dass die Menge schon zugesagt ist. Sie kommen weiter unten als
    # eigene Zeilen zurück.
    free_match = {
        "customer_id": warehouse["id"],
        "status": {"$in": list(STOCK_STATUSES)},
        "planned_customer_id": {"$in": [None, ""]},
    }
    pipeline = [
        {"$match": free_match},
        # Ältestes Item zuerst → `$first` liefert ein stabiles Referenz-Item.
        {"$sort": {"created_at": 1}},
        {
            "$group": {
                # Eine Zeile je `(article_id, variant_id)` — derselbe Schlüssel
                # wie Stammsatz, Bewegungen und `perform_lager_pick`. Name und
                # Artikelnummer sind Anzeige und gehören nicht in den Schlüssel.
                "_id": {
                    "article_id": leer_als_null("article_id"),
                    "variant_id": leer_als_null("variant_id"),
                },
                "article_name": {"$max": "$article_name"},
                "variant_number": {"$max": "$variant_number"},
                **{s: _sum_for(s) for s in STOCK_STATUSES},
                "item_count": {"$sum": 1},
                "reference_id": {"$first": "$id"},
                # Einzelpositionen: der Tab braucht sie, um eine Fehlbuchung
                # korrigieren oder löschen zu können.
                "positions": {"$push": {
                    "id": "$id",
                    "quantity_production": "$quantity_production",
                    "status": "$status",
                    "created_at": "$created_at",
                    "order_number": "$order_number",
                    "origin_customer_id": "$origin_customer_id",
                    "origin_customer_number": "$origin_customer_number",
                    "origin_customer_name": "$origin_customer_name",
                }},
                "history": {"$push": {
                    "item_id": "$id",
                    "notes": "$warehouse_notes",
                    "created_at": "$created_at",
                }},
            }
        },
    ]
    rows = await db.packing_items.aggregate(pipeline).to_list(2000)

    # Bewegungen: **alle** Positionen des Lager-Kunden, auch die leergelaufenen
    # (`versendet`). Ohne sie fiele ausgerechnet die Entnahme aus der Liste, die
    # ein Los aufgebraucht hat. Reservierte Positionen bleiben außen vor — sie
    # sind kein eigener Zugang, ihr Abgang steht am Quell-Los.
    move_docs = await db.packing_items.find(
        {"customer_id": warehouse["id"], "planned_customer_id": {"$in": [None, ""]}},
        {"_id": 0, "id": 1, "article_id": 1, "variant_id": 1, "status": 1,
         "quantity_production": 1, "order_number": 1, "created_at": 1,
         "created_by": 1, "stock_movements": 1, "origin_customer_name": 1},
    ).to_list(5000)
    movements_map: dict = {}
    for doc in move_docs:
        movements_map.setdefault(
            (doc.get("article_id"), doc.get("variant_id") or None), []
        ).append(doc)

    def _movements_for(article_id, variant_id):
        built = _build_stock_movements(movements_map.get((article_id, variant_id or None)) or [])
        return built[:STOCK_HISTORY_LIMIT], len(built)

    # Geplante (reservierte) Positionen: je eine eigene Zeile, mit Zielkunde und
    # Versand-KW. Sie liegen noch beim Lager-Kunden, sind aber keine freie Ware.
    planned_docs = await db.packing_items.find(
        {
            "customer_id": warehouse["id"],
            "status": "offen",
            "planned_customer_id": {"$nin": [None, ""]},
        },
        {"_id": 0},
    ).sort("scheduled_send_at", 1).to_list(1000)

    planned = []
    for p in planned_docs:
        sched = p.get("scheduled_send_at")
        iso_week = iso_year = None
        handover_at = None
        if isinstance(sched, datetime):
            iso_year, iso_week = sched.isocalendar()[0], sched.isocalendar()[1]
            handover_at = _iso_timestamp(sched - timedelta(days=PLANNED_HANDOVER_LEAD_DAYS))
        planned.append({
            "id": p.get("id"),
            "article_id": p.get("article_id"),
            "article_name": p.get("article_name") or "—",
            "variant_id": p.get("variant_id"),
            "variant_number": p.get("variant_number"),
            "quantity": int(p.get("quantity_production") or 0),
            "planned_customer_id": p.get("planned_customer_id"),
            "planned_customer_name": p.get("planned_customer_name"),
            "planned_customer_number": p.get("planned_customer_number"),
            "scheduled_send_at": _iso_timestamp(sched),
            "handover_at": handover_at,
            "calendar_week": iso_week,
            "calendar_year": iso_year,
            "transport_provider": p.get("transport_provider"),
        })
    planned_total = sum(p["quantity"] for p in planned)

    # Lagerartikel-Stammsätze: sie liefern Festpreis und Mindestbestand und
    # sorgen dafür, dass eine aufgebrauchte Lagerware **sichtbar bleibt** —
    # ohne sie verschwände die Zeile mit der letzten Position und niemand
    # erführe, dass nachbestellt werden muss.
    masters = await db.stock_articles.find({}, {"_id": 0}).to_list(5000)
    masters_map = {(m.get("article_id"), m.get("variant_id") or None): m for m in masters}

    # Nachbestellte, noch nicht eingelagerte Ware (`zulauf_je_artikel`).
    zulauf = await zulauf_je_artikel(db, warehouse["id"])

    # Referenz-Items nachladen und durch dieselbe Anreicherung schicken wie die
    # Packliste – damit es keine zweite Gewichtslogik gibt.
    ref_ids = [r["reference_id"] for r in rows if r.get("reference_id")]
    refs_map = {}
    if ref_ids:
        refs = await db.packing_items.find({"id": {"$in": ref_ids}}, {"_id": 0}).to_list(len(ref_ids))
        refs = await enrich_packing_items_with_shipping_info(refs, db)
        refs_map = {r["id"]: r for r in refs}

    # material_look/print_motif stehen nicht auf dem Packing-Item, sondern auf
    # der Artikel-Variante – für die Produkt-Infos von dort auflösen.
    article_ids = list({r["_id"].get("article_id") for r in rows if r["_id"].get("article_id")})
    variants_map = {}
    if article_ids:
        arts = await db.articles.find(
            {"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "variants": 1}
        ).to_list(len(article_ids))
        for a in arts:
            for v in a.get("variants") or []:
                variants_map[(a["id"], v.get("id"))] = v

    items = []
    totals = dict(empty_totals)
    for r in rows:
        key = r["_id"]
        ref = refs_map.get(r.get("reference_id")) or {}
        variant = variants_map.get((key.get("article_id"), key.get("variant_id"))) or {}
        history = _build_stock_history(r.get("history") or [])
        movements, movement_count = _movements_for(key.get("article_id"), key.get("variant_id"))

        row = {
            "article_id": key.get("article_id"),
            "article_name": r.get("article_name") or "—",
            "variant_id": key.get("variant_id"),
            "variant_number": r.get("variant_number"),
            "item_count": int(r.get("item_count", 0)),
            "reference": {
                "width": ref.get("width"),
                "length": ref.get("length"),
                "height": ref.get("height"),
                "material_look": ref.get("material_look") or variant.get("material_look"),
                "print_motif": ref.get("print_motif") or variant.get("print_motif"),
                "weight_per_1000": ref.get("weight_per_1000"),
                "pack_type": ref.get("pack_type"),
            },
            "history": history[:STOCK_HISTORY_LIMIT],
            "history_count": len(history),
            "movements": movements,
            "movement_count": movement_count,
            "positions": [
                {
                    "id": p.get("id"),
                    "quantity_production": int(p.get("quantity_production") or 0),
                    "status": p.get("status"),
                    "order_number": p.get("order_number"),
                    "created_at": _iso_timestamp(p.get("created_at")),
                    "origin_customer_id": p.get("origin_customer_id"),
                    "origin_customer_name": p.get("origin_customer_name"),
                }
                for p in (r.get("positions") or [])
            ],
            **_origin_summary(r.get("positions") or []),
        }
        for status in STOCK_STATUSES:
            row[status] = int(r.get(status, 0))
            totals[status] += row[status]

        master = masters_map.get((key.get("article_id"), key.get("variant_id") or None))
        row["stock_article"] = _stock_master_info(master) if master else None
        # `offen` ist die auslagerbare Menge – siehe `stock_level`.
        row["stock_level"] = stock_level(row["offen"], master)
        items.append(row)

    # Lagerwaren **ohne** Bestandszeile als leere Zeilen anhängen. Das ist der
    # eigentliche Zweck des Stammsatzes: „nichts mehr da" ist die wichtigste
    # Information über eine Ware, die wir eigentlich immer vorhalten.
    seen = {(r["article_id"], r["variant_id"] or None) for r in items}
    for master_key, master in masters_map.items():
        if master_key in seen:
            continue
        # Auch eine leergelaufene Lagerware hat eine Vorgeschichte — gerade sie:
        # dort steht, wann und wohin der letzte Bestand gegangen ist.
        items.append(_leere_zeile(
            article_id=master.get("article_id"),
            article_name=master.get("article_name"),
            variant_id=master.get("variant_id"),
            variant_number=master.get("variant_number"),
            movements=_movements_for(master.get("article_id"), master.get("variant_id")),
            master=master,
        ))
        seen.add(master_key)

    # Ware, die nur im Zulauf steht — weder Bestand noch Stammsatz, etwa eine
    # Bestellung direkt aufs Lager ohne gepflegte Lagerware. Ohne eigene Zeile
    # bliebe sie bis zum Wareneingang unsichtbar.
    for zulauf_key, eintraege in zulauf.items():
        if zulauf_key in seen:
            continue
        items.append(_leere_zeile(
            article_id=zulauf_key[0],
            article_name=next((e["_article_name"] for e in eintraege if e.get("_article_name")), None),
            variant_id=zulauf_key[1],
            variant_number=next((e["_variant_number"] for e in eintraege if e.get("_variant_number")), None),
            movements=_movements_for(zulauf_key[0], zulauf_key[1]),
            master=None,
        ))

    # Zulauf je Zeile — zusätzlich, kein Bestand (siehe `zulauf_je_artikel`).
    for row in items:
        eintraege = _ohne_anzeigefelder(zulauf.get((row["article_id"], row["variant_id"] or None)) or [])
        row["zulauf"] = eintraege
        row["zulauf_menge"] = sum(e["quantity"] for e in eintraege)

    # Nach Anzeige sortiert, bei Gleichstand über den Schlüssel — sonst stünden
    # zwei gleichnamige Waren bei jedem Aufruf in anderer Reihenfolge.
    items.sort(key=lambda r: (r.get("article_name") or "", r.get("variant_number") or "",
                              r.get("article_id") or "", r.get("variant_id") or ""))

    totals["geplant"] = planned_total
    totals["zulauf"] = sum(r["zulauf_menge"] for r in items)
    # Nur gepflegte Lagerware zählt als kritisch — ein Restposten ohne
    # Stammsatz (`unmanaged`) ist kein Versorgungsproblem.
    totals["kritisch"] = sum(1 for r in items if r["stock_level"] in STOCK_LEVEL_CRITICAL)
    totals["lagerartikel"] = sum(1 for m in masters if m.get("is_active", True))

    return {
        "warehouse_customer": _warehouse_customer_info(warehouse),
        "items": items,
        "planned": planned,
        "totals": totals,
    }
