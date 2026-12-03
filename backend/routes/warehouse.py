"""
Warehouse Routes - Wareneingang, Verpackung, Warenausgang
"""
from fastapi import APIRouter, HTTPException, Depends, Body
from typing import List, Optional
from datetime import datetime, timedelta, timezone
import html as _html
import re
import uuid

import logging
from pymongo import ReturnDocument

from models import User
from utils.format import masse_text
from utils.laufzettel import etiketten_text
from utils.liefertermine import termine_bei_kw_verschiebung
from utils.mengentoleranz import toleranz as mengentoleranz
from models.invoice import Invoice, InvoiceItem
from utils.mail_guard import clean_recipient, clean_subject, clean_text_block
from .helpers.versandschutz import Versandschutz, versandschutz
from .helpers.sammelbestellung import quelle_der_bestellposition
from .helpers import (
    as_ids, laufzettel_zu_angebot, rechnungsangaben, kundenreferenz,
    get_db, get_current_user, generate_invoice_number,
    ab_zur_bestellposition, assert_mail_versendet, as_id, optional_id,
    fracht_sperre, rechnungsfracht, load_cliche_multipliers, mit_namen, alle_dokumente,
    protokolliere, absender_des_nutzers, absender_anzeige, pruefe_empfaenger,
    quote_id_of, angebotsposition, versandte_menge, ab_position_zur_verpackung,
    lade_bestellpositionen, lade_abs_zur_verpackung, ab_zur_verpackung,
    projektnummer_der_anfrage, zahlungsziel_tage, ohne_wareneingang,
)
from utils.tax import document_totals
from utils.pricing import (bestellposition_betrag, bestellsumme, effective_quantity,
                          invoice_position_price, positions_without_price)

router = APIRouter()

logger = logging.getLogger(__name__)


# ============================================================================
# POSITIONSWEISES SCHREIBEN (AUDIT.md #14)
# ============================================================================
#
# Wareneingang und "an die Logistik geben" lasen die Bestellung, aenderten
# *eine* Position in der gelesenen Kopie und schrieben mit
# ``{"$set": {"items": items_list}}`` das **ganze Array** zurueck. Erfassen
# zwei Mitarbeiter gleichzeitig die Ist-Mengen zweier Positionen derselben
# Bestellung, gewinnt der letzte Schreibvorgang und die Menge des ersten ist
# weg - ohne Fehlermeldung.
#
# Geschrieben wird deshalb nur noch das eine Feld ueber seinen Positionspfad
# (``items.3.received_quantity``). Weil dieser Pfad aus dem Rumpf der Anfrage
# stammt, muss der Index vorher wirklich ein ``int`` sein - sonst liesse sich
# ein beliebiges Feld beschreiben.


def _positionsindex(wert, anzahl: int):
    """Der Index als echter ``int`` im gueltigen Bereich, sonst ``None``."""
    if isinstance(wert, bool) or not isinstance(wert, int):
        return None
    if wert < 0 or wert >= anzahl:
        return None
    return wert


def _menge(wert):
    """Eine nicht-negative Zahl, sonst ``None``."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)):
        return None
    return wert if wert >= 0 else None


def _kalenderwoche(wert, jahr_wert, pflicht: bool = True):
    """``(woche, jahr)`` als echte Zahlen im gueltigen Bereich (AUDIT.md #77).

    Vorher gingen beide in beliebigem Typ in die Bestellung; ein Text in der
    Lieferwoche riss den Produktionsplan als Ganzes in einen Fehler. Ohne
    ``pflicht`` duerfen beide fehlen (``None, None``).
    """
    if not pflicht and wert is None and jahr_wert is None:
        return None, None
    ganz = lambda v: isinstance(v, int) and not isinstance(v, bool)  # noqa: E731
    if not (ganz(wert) and 1 <= wert <= 53 and ganz(jahr_wert) and 2000 <= jahr_wert <= 2100):
        raise HTTPException(status_code=422,
                            detail="Kalenderwoche 1-53 und Jahr 2000-2100 als ganze Zahlen angeben")
    return wert, jahr_wert


# Automatisch gesetzter Notiztext des "Rest in KW eintragen"-Buttons im
# Produktionsplan (frontend/src/components/purchase/production/DeliveriesSection.js).
# Er beschreibt die Herkunft der Lieferung und ist keine Anweisung ans Lager –
# im Wareneingang wird er deshalb ausgeblendet.
AUTO_DELIVERY_NOTE = "Rest in KW eintragen"


def build_delivery_notes(item: dict) -> List[dict]:
    """Sammelt die im Produktionsplan erfassten Lieferungs-Notizen einer Position.

    Liefert je Lieferung mit nicht-leerer Notiz ein Dict mit KW/Jahr, Menge und
    Text – aufsteigend nach Lieferdatum. Automatisch erzeugte Notizen entfallen.
    """
    from datetime import date as date_cls

    notes = []
    for delivery in item.get("deliveries") or []:
        text = (delivery.get("notes") or "").strip()
        if not text or text == AUTO_DELIVERY_NOTE:
            continue

        week = year = None
        raw_date = delivery.get("delivered_date")
        if raw_date:
            try:
                iso = date_cls.fromisoformat(str(raw_date)[:10]).isocalendar()
                year, week = iso[0], iso[1]
            except (ValueError, TypeError):
                pass

        notes.append({
            "delivery_id": delivery.get("id"),
            "week": week,
            "year": year,
            "quantity": int(delivery.get("quantity") or 0),
            "note": text,
            "delivered_date": str(raw_date)[:10] if raw_date else None,
        })

    notes.sort(key=lambda n: n.get("delivered_date") or "")
    return notes


# ============================================================================
# WARENEINGANG (GOODS RECEIPT)
# ============================================================================

def check_tolerance(expected: int, actual: int) -> dict:
    """Check quantity tolerance rules.
    < 20.000 Stk: -10% / +20%
    >= 20.000 Stk: -10% / +10%

    Grenze und Prozente stehen in `utils/mengentoleranz` - dieselben Zahlen
    sagt die Auftragsbestaetigung dem Kunden zu (CLAUDE.md 5.5h).
    """
    if expected <= 0:
        return {"status": "ok", "deviation_pct": 0, "min_allowed": 0, "max_allowed": 0}

    deviation_pct = ((actual - expected) / expected) * 100

    min_pct, max_pct = mengentoleranz(expected)

    min_allowed = int(expected * (1 + min_pct / 100))
    max_allowed = int(expected * (1 + max_pct / 100))
    
    if deviation_pct < min_pct:
        status = "under"
    elif deviation_pct > max_pct:
        status = "over"
    else:
        status = "ok"
    
    return {
        "status": status,
        "deviation_pct": round(deviation_pct, 1),
        "min_allowed": min_allowed,
        "max_allowed": max_allowed,
        "min_pct": min_pct,
        "max_pct": max_pct
    }


@router.get("/warehouse/incoming/suppliers")
async def get_incoming_suppliers(current_user: User = Depends(get_current_user)):
    """Get suppliers with items ready for incoming (from Produktionsplan)"""
    db = get_db()
    
    orders = await db.purchase_orders.find(
        {"status": {"$in": ["ordered", "delivered"]}, "supplier_id": {"$ne": None}},
        {"_id": 0, "supplier_id": 1, "supplier_name": 1, "items": 1}
    ).to_list(5000)
    
    suppliers = {}
    for o in orders:
        # Only include if at least one item has ready_for_incoming
        has_ready = any(item.get("ready_for_incoming") for item in o.get("items", []))
        if not has_ready:
            continue
        sid = o.get("supplier_id")
        if sid and sid not in suppliers:
            suppliers[sid] = {"id": sid, "name": o.get("supplier_name", "Unbekannt")}
    
    return sorted(suppliers.values(), key=lambda s: s["name"])


@router.get("/warehouse/incoming/weeks")
async def get_incoming_weeks(
    supplier_id: Optional[str] = None,
    current_user: User = Depends(get_current_user)
):
    """Get KW weeks with items ready for incoming, optionally filtered by supplier"""
    db = get_db()
    
    query = {"status": {"$in": ["ordered", "delivered"]}}
    if supplier_id:
        query["supplier_id"] = supplier_id
    
    orders = await db.purchase_orders.find(
        query,
        {"_id": 0, "delivery_week": 1, "delivery_year": 1, "shipping_date": 1, "order_number": 1, "items": 1}
    ).to_list(5000)
    
    weeks = {}
    for o in orders:
        # Only include if at least one item has ready_for_incoming
        has_ready = any(item.get("ready_for_incoming") for item in o.get("items", []))
        if not has_ready:
            continue
        
        week = o.get("delivery_week")
        year = o.get("delivery_year")
        
        # Try to compute from shipping_date if not set
        if not week or not year:
            sd = o.get("shipping_date")
            if sd:
                try:
                    from datetime import date as date_cls
                    d = date_cls.fromisoformat(str(sd)[:10])
                    year, week, _ = d.isocalendar()
                except (ValueError, TypeError):
                    pass
        
        if week and year:
            key = f"{year}-{week}"
            if key not in weeks:
                weeks[key] = {"week": week, "year": year, "order_count": 0}
            weeks[key]["order_count"] += 1
        else:
            key = "unassigned"
            if key not in weeks:
                weeks[key] = {"week": None, "year": None, "order_count": 0, "label": "Ohne KW"}
            weeks[key]["order_count"] += 1
    
    result = sorted(weeks.values(), key=lambda w: (w.get("year") or 9999, w.get("week") or 99))
    return result


async def _kw_wunsch(db, quote_id, cache: dict):
    """Der KW-Wunsch aus dem Laufzettel eines Angebots (``None`` ohne)."""
    if not quote_id:
        return None
    if ("kw", quote_id) not in cache:
        sheet = await db.running_sheets.find_one(
            {"quote_id": quote_id}, {"_id": 0, "calendar_week_request": 1})
        cache[("kw", quote_id)] = (sheet or {}).get("calendar_week_request")
    return cache[("kw", quote_id)]


async def _kunden_kontakt(db, customer_id, cache: dict) -> tuple:
    """``(E-Mail, Kontakt)`` fuer die Abweichungs-Mail an einen Kunden: der
    Hauptansprechpartner mit Adresse, sonst die AB-Adresse und der
    Ansprechpartner des Stamms."""
    if not customer_id:
        return None, None
    if ("kunde", customer_id) not in cache:
        customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
        customer_email = customer_contact = None
        if customer:
            for c in customer.get("contacts", []):
                if c.get("is_primary") and c.get("email"):
                    customer_email = c["email"]
                    customer_contact = f"{c.get('first_name', '')} {c.get('last_name', '')}".strip()
                    break
            if not customer_email:
                customer_email = customer.get("email_order_confirmation")
            if not customer_contact:
                customer_contact = customer.get("contact_person")
        cache[("kunde", customer_id)] = (customer_email, customer_contact)
    return cache[("kunde", customer_id)]


@router.get("/warehouse/incoming/items")
async def get_incoming_items(
    supplier_id: Optional[str] = None,
    week: Optional[int] = None,
    year: Optional[int] = None,
    show_all: Optional[bool] = False,
    current_user: User = Depends(get_current_user)
):
    """Get expected items for Wareneingang.
    
    Only shows items that were marked as ready_for_incoming in the Produktionsplan
    (i.e., a delivered quantity was entered there).
    The Soll-Menge is the delivered_quantity from Produktionsplan.
    The Ist-Menge is the received_quantity (entered in Wareneingang).
    """
    db = get_db()
    
    query = {"status": {"$in": ["ordered", "delivered"]}}
    if supplier_id:
        query["supplier_id"] = supplier_id
    
    # **Vollstaendig** (AUDIT.md #41): eine fehlende Bestellung heisst, dass
    # angelieferte Ware nicht eingebucht werden kann - ohne Hinweis.
    orders = await alle_dokumente(db, "purchase_orders", query,
                                  zweck="Der Wareneingang")

    items = []
    quellen_cache: dict = {}
    kunden_cache: dict = {}
    for order in orders:
        o_week = order.get("delivery_week")
        o_year = order.get("delivery_year")
        
        # Compute from shipping_date if not set
        if not o_week or not o_year:
            sd = order.get("shipping_date")
            if sd:
                try:
                    from datetime import date as date_cls
                    d = date_cls.fromisoformat(str(sd)[:10])
                    o_year, o_week, _ = d.isocalendar()
                except (ValueError, TypeError):
                    pass
        
        # Filter by week/year (skip when show_all is True)
        if not show_all:
            if week is not None and year is not None:
                if o_week != week or o_year != year:
                    continue
            elif week is None and year is None:
                # Show unassigned
                if o_week is not None and o_year is not None:
                    continue
        
        for idx, item in enumerate(order.get("items", [])):
            # Only show items that were sent from Produktionsplan
            if not item.get("ready_for_incoming"):
                continue

            # Kunde, Kontakt fuer die Abweichungs-Mail und KW-Wunsch **der
            # Position**: in einer Sammelbestellung die ihrer Quelle, nicht
            # der des Kopfes (seit 2026-11-26, CLAUDE.md 5.1c).
            herkunft = await quelle_der_bestellposition(db, order, item, quellen_cache)
            kw_wish = await _kw_wunsch(db, herkunft["quote_id"], kunden_cache)
            customer_email, customer_contact = await _kunden_kontakt(
                db, herkunft["customer_id"], kunden_cache)
            
            # Soll-Menge = delivered_quantity from Produktionsplan
            # (Fallback auf Bestellmenge, falls im Produktionsplan noch nichts eingetragen wurde)
            expected_qty = item.get("delivered_quantity") or item.get("quantity", 0) or 0
            # Ist-Menge = received_quantity (entered in Wareneingang, starts empty)
            received_qty = item.get("received_quantity") or 0
            
            tolerance = check_tolerance(expected_qty, received_qty) if received_qty > 0 else None
            
            # Build dimension string
            # Wie `sample_service.build_dimensions`: ohne Laenge "Breite 400 mm",
            # kein Strich als Ersatz (seit 2026-11-26), Zahlen roh wie bisher.
            dims = masse_text(item.get("width"), item.get("length"), zahl=str)
            if dims:
                extras = []
                if item.get("header_size"): extras.append(f"H {item['header_size']}")
                if item.get("bottom_fold"): extras.append(f"BF {item['bottom_fold']}")
                if item.get("bottom_width"): extras.append(f"BU {item['bottom_width']}")
                if item.get("side_pocket"): extras.append(f"ST {item['side_pocket']}")
                if extras:
                    dims += " + " + " + ".join(extras)
            
            items.append({
                "order_id": order.get("id"),
                "order_number": order.get("order_number"),
                "item_index": idx,
                "item_id": item.get("id", str(idx)),
                "article_id": item.get("article_id"),
                "article_name": item.get("article_name", ""),
                "variant_id": item.get("variant_id"),
                "variant_number": item.get("variant_number", ""),
                "dimensions": dims,
                "expected_quantity": expected_qty,
                "delivered_quantity": received_qty,
                # Bereits als Muster zurückbehaltene Menge (Stammdaten → Muster)
                "sample_quantity": item.get("sample_quantity", 0) or 0,
                "original_order_quantity": item.get("quantity", 0),
                "tolerance": tolerance,
                "customer_id": herkunft["customer_id"],
                "customer_name": herkunft["customer_name"],
                "customer_email": customer_email,
                "customer_contact": customer_contact,
                "delivery_week": o_week,
                "delivery_year": o_year,
                "kw_wish": kw_wish,
                "deviation_email_sent": item.get("deviation_email_sent", False),
                "sent_to_logistics": item.get("sent_to_logistics", False),
                "order_status": order.get("status"),
                # Detail fields for expanded view
                "position_number": item.get("position_number", idx + 1),
                "width": item.get("width"),
                "length": item.get("length"),
                "bottom_fold": item.get("bottom_fold"),
                "bottom_width": item.get("bottom_width"),
                "side_pocket": item.get("side_pocket"),
                "header_size": item.get("header_size"),
                "folds": item.get("folds"),
                "flap": item.get("flap"),
                "material": item.get("material"),
                "material_thickness": item.get("material_thickness"),
                "compound_materials": item.get("compound_materials", []),
                "print_sides": item.get("print_sides"),
                "color_count": item.get("color_count"),
                "weight_per_1000": item.get("weight_per_1000"),
                # Produkt-Template Daten (dynamische Felder)
                "template_id": item.get("template_id"),
                "template_version": item.get("template_version"),
                "template_values": item.get("template_values") or {},
                "supplier_name": item.get("supplier_name") or order.get("supplier_name"),
                "supplier_id": item.get("supplier_id") or order.get("supplier_id"),
                "attachments": item.get("attachments", []),
                # Notizen, die im Produktionsplan an den Lieferungen hinterlegt wurden
                "delivery_notes": build_delivery_notes(item),
            })
    
    return items


@router.put("/warehouse/incoming/receive")
async def receive_items(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Record actual received quantities for items in Wareneingang.
    
    Body: { "items": [{ "order_id": str, "item_index": int, "delivered_quantity": int }] }
    The delivered_quantity from the frontend is saved as received_quantity on the item.
    Also auto-creates packing items in the logistics packing list.
    """
    db = get_db()
    
    results = []
    for entry in data.get("items", []):
        # Aus dem Anfragerumpf - ein Mongo-Operator darf hier nicht landen
        # (AUDIT.md #26).
        order_id = as_id(entry.get("order_id"), "order_id")
        item_index = entry["item_index"]
        received_qty = entry["delivered_quantity"]
        
        order = await db.purchase_orders.find_one({"id": order_id})
        if not order:
            results.append({"order_id": order_id, "error": "Order not found"})
            continue
        
        items = order.get("items", [])
        idx = _positionsindex(item_index, len(items))
        if idx is None:
            results.append({"order_id": order_id, "error": "Invalid item index"})
            continue
        received_qty = _menge(received_qty)
        if received_qty is None:
            results.append({"order_id": order_id, "item_index": idx,
                            "error": "Ungueltige Menge"})
            continue
        
        # Nur dieses eine Feld schreiben, nicht das ganze `items`-Array
        # (AUDIT.md #14) - sonst loescht die zweite gleichzeitige Erfassung die
        # Menge der ersten.
        aktuell = await db.purchase_orders.find_one_and_update(
            {"id": order_id},
            {"$set": {
                f"items.{idx}.received_quantity": received_qty,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }},
            return_document=ReturnDocument.AFTER,
        )
        if not aktuell:
            results.append({"order_id": order_id, "error": "Order not found"})
            continue

        # Wann die Ware ankam (seit 2026-12-03, fuer Liefertreue, Lieferzeit
        # und Wareneingaenge im Dashboard): nur bei der ersten Erfassung, eine
        # spaetere Korrektur der Menge verschiebt das Datum nicht. Die
        # Bedingung laeuft ueber `$expr`, nicht ueber
        # `items.<i>.received_at: None` (CLAUDE.md 5.5b).
        if received_qty > 0:
            await db.purchase_orders.update_one(
                {"id": order_id,
                 "$expr": {"$eq": [_positionsfeld(idx, "received_at", None), None]}},
                {"$set": {f"items.{idx}.received_at": datetime.now(timezone.utc)}},
            )

        # `total_received` ist eine reine Summe ueber die Positionen. Sie wird
        # aus dem frisch zurueckgegebenen Dokument neu gebildet, damit sie zu
        # einem Stand passt, den es wirklich gab.
        positionen = aktuell.get("items", [])
        await db.purchase_orders.update_one(
            {"id": order_id},
            {"$set": {"total_received": sum(
                it.get("received_quantity", 0) or 0 for it in positionen)}},
        )
        
        # Tolerance check: Soll = delivered_quantity (from Produktionsplan), Ist = received_quantity
        position = positionen[idx]
        expected = position.get("delivered_quantity", 0) or position.get("quantity", 0)
        tolerance = check_tolerance(expected, received_qty)
        results.append({
            "order_id": order_id,
            "item_index": idx,
            "delivered_quantity": received_qty,
            "tolerance": tolerance
        })
    
    return {"results": results}


def _positionsfeld(index: int, feld: str, vorgabe):
    """`items[index].feld` als Aggregationsausdruck, fehlend = `vorgabe`."""
    return {"$ifNull": [
        {"$getField": {"field": feld, "input": {"$arrayElemAt": ["$items", index]}}},
        vorgabe,
    ]}


async def _logistik_zuruecknehmen(db, order_id: str, idx: int, vorher) -> None:
    """Die Reservierung aus `send_to_logistics` aufheben - nur dieses Feld."""
    if vorher is None:
        aenderung = {"$unset": {f"items.{idx}.sent_to_logistics": ""}}
    else:
        aenderung = {"$set": {f"items.{idx}.sent_to_logistics": vorher}}
    await db.purchase_orders.update_one({"id": order_id}, aenderung)


@router.post("/warehouse/incoming/send-to-logistics")
async def send_to_logistics(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Manually send received items to logistics (creates packing items).

    Body: { "items": [{ "order_id": str, "item_index": int }] }
    """
    db = get_db()
    results = []

    for entry in data.get("items", []):
        # Aus dem Anfragerumpf - ein Mongo-Operator darf hier nicht landen
        # (AUDIT.md #26).
        order_id = as_id(entry.get("order_id"), "order_id")
        item_index = entry["item_index"]

        order = await db.purchase_orders.find_one({"id": order_id})
        if not order:
            results.append({"order_id": order_id, "error": "Order not found"})
            continue

        items_list = order.get("items", [])
        idx = _positionsindex(item_index, len(items_list))
        if idx is None:
            results.append({"order_id": order_id, "error": "Invalid item index"})
            continue

        item = items_list[idx]
        # Zweimal senden legte bisher entweder ein zweites Packing-Item an oder
        # setzte die Menge des vorhandenen wieder auf die volle Ist-Menge -
        # eine bereits abgespaltene Teilmenge war damit doppelt im Umlauf
        # (AUDIT.md #14, CLAUDE.md 5.5a). Die Oberflaeche blendet den Knopf
        # danach aus; hier faellt der Fall zwischen zwei Nutzern.
        if item.get("sent_to_logistics"):
            results.append({"order_id": order_id, "item_index": idx,
                            "error": "Position wurde bereits an die Logistik gegeben"})
            continue

        received_qty = item.get("received_quantity") or 0
        if received_qty <= 0:
            results.append({"order_id": order_id, "error": "No received quantity"})
            continue

        # Als Muster zurückbehaltene Menge geht nicht an den Kunden raus
        sample_qty = item.get("sample_quantity") or 0
        net_qty = max(0, received_qty - sample_qty)
        if net_qty <= 0:
            results.append({"order_id": order_id, "error": "Gesamte Menge als Muster gebucht"})
            continue

        # **Erst reservieren, dann anlegen** (AUDIT.md #87). Vorher lag
        # zwischen der Pruefung von `sent_to_logistics` oben und dem Setzen
        # des Kennzeichens der komplette Insert: zwei gleichzeitige Klicks
        # legten zwei Positionen ueber dieselbe Ist-Menge an. Die Bedingung
        # haelt auch Ist- und Mustermenge fest, damit die Position zur
        # gelesenen Menge passt. Ueber `$expr`, nicht `items.<i>.feld` - siehe
        # `samples._positionsfeld`.
        vorher_gesendet = item.get("sent_to_logistics")
        reserviert = await db.purchase_orders.update_one(
            {"id": order_id,
             "$expr": {"$and": [
                 {"$ne": [_positionsfeld(idx, "sent_to_logistics", False), True]},
                 {"$eq": [_positionsfeld(idx, "received_quantity", 0), received_qty]},
                 {"$eq": [_positionsfeld(idx, "sample_quantity", 0), sample_qty]},
             ]}},
            {"$set": {f"items.{idx}.sent_to_logistics": True,
                      "updated_at": datetime.now(timezone.utc).isoformat()}},
        )
        if reserviert.matched_count == 0:
            results.append({"order_id": order_id, "item_index": idx,
                            "error": ("Position wurde gerade an die Logistik gegeben oder "
                                      "ihre Menge geaendert - bitte neu laden")})
            continue

        # Create packing item if not already existing
        existing_packing = await db.packing_items.find_one({
            "purchase_order_id": order_id,
            "position_number": item.get("position_number", idx + 1)
        })

        if not existing_packing:
            # Kunde, Angebot und Laufzettel **der Position** - in einer
            # Sammelbestellung die ihrer Quelle (seit 2026-11-26, CLAUDE.md
            # 5.1c). Vorher lief die Ware aller Kunden unter dem ersten, mit
            # dessen Etiketten und Palette; eine Lager-Nachbestellung kam nie
            # im Lagerbestand an.
            herkunft = await quelle_der_bestellposition(db, order, item)
            quote_id = herkunft["quote_id"]
            running_sheet = None
            if quote_id:
                running_sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})

            customer = await db.customers.find_one({"id": herkunft["customer_id"]}, {"_id": 0})
            # Über die Bestellung, sonst über das Angebot: eine direkt aus dem
            # Angebot erzeugte AB trägt keine `purchase_order_id` und bliebe
            # sonst unsichtbar (`helpers/confirmations.py`). Je Position: in
            # einer Sammelbestellung hat jedes Angebot seine eigene AB
            # (seit 2026-11-26, `ab_zur_bestellposition`).
            confirmation = await ab_zur_bestellposition(db, order, item)

            # Determine anonymous flag from customer or running sheet
            is_anonymous = False
            if running_sheet and running_sheet.get("neutral_labels"):
                is_anonymous = True
            elif customer and customer.get("neutral_labels"):
                is_anonymous = True

            # Map customer pallet_type to packing format
            customer_pallet_type = None
            if customer and customer.get("pallet_type"):
                pt = customer["pallet_type"]
                if pt == "euro_pallet":
                    customer_pallet_type = "euro"
                elif pt == "disposable_pallet":
                    customer_pallet_type = "einweg"

            packing_item = {
                "id": str(uuid.uuid4()),
                "purchase_order_id": order_id,
                "order_number": order.get("order_number"),
                "order_confirmation_id": confirmation.get("id") if confirmation else None,
                "confirmation_number": confirmation.get("confirmation_number") if confirmation else None,
                "running_sheet_id": running_sheet.get("id") if running_sheet else None,
                "quote_id": quote_id,
                "customer_id": herkunft["customer_id"],
                "customer_number": customer.get("customer_number") if customer else None,
                "customer_name": herkunft["customer_name"],
                "article_id": item.get("article_id"),
                "article_name": item.get("article_name"),
                "variant_id": item.get("variant_id"),
                "variant_number": item.get("variant_number"),
                "position_number": item.get("position_number", idx + 1),
                "width": item.get("width"),
                "length": item.get("length"),
                "height": item.get("height"),
                "quantity_production": net_qty,
                "quantity_packed": net_qty,
                "delivery_week_ab": order.get("delivery_week"),
                "delivery_year_ab": order.get("delivery_year"),
                "delivery_week_customer": running_sheet.get("calendar_week_request") if running_sheet else None,
                "delivery_year_customer": running_sheet.get("delivery_year") if running_sheet else (datetime.now(timezone.utc).year if running_sheet else None),
                "arrival_date": datetime.now(timezone.utc).isoformat(),
                "status": "offen",
                "is_urgent": False,
                "is_anonymous": is_anonymous,
                "notes": None,
                "warehouse_notes": None,
                "pack_type": "palette" if customer_pallet_type else None,
                "palette_type": customer_pallet_type,
                "palette_width": 80 if customer_pallet_type == "euro" else None,
                "palette_length": 120 if customer_pallet_type == "euro" else None,
                "freight_group_id": None,
                "delivery_note_id": None,
                "delivery_note_requested": False,
                "created_by": current_user.id,
                # Als **datetime**, nicht als ISO-String: der FIFO im Lager
                # (`perform_lager_pick`) und die Referenzzeile im Lagerbestand
                # sortieren über dieses Feld, und MongoDB sortiert erst nach
                # BSON-Typ. Ein String-Datum stünde damit vor jedem echten Datum,
                # unabhängig vom Alter. Altbestand: `migrate_packing_item_dates`.
                "created_at": datetime.now(timezone.utc),
                "updated_at": None
            }
            try:
                await db.packing_items.insert_one(packing_item)
            except Exception:
                await _logistik_zuruecknehmen(db, order_id, idx, vorher_gesendet)
                raise
        else:
            # Altbestand ohne `sent_to_logistics`: die vorhandene Position
            # bleibt **unangetastet**. Sie kann laengst geteilt, eingelagert
            # oder verpackt sein; `quantity_production` absolut auf die
            # Ist-Menge zu setzen machte aus 6.000 Rest wieder 10.000.
            # Das eben gesetzte Kennzeichen geht zurueck - wie bisher bleibt
            # ein solcher Altfall unmarkiert.
            await _logistik_zuruecknehmen(db, order_id, idx, vorher_gesendet)
            results.append({
                "order_id": order_id, "item_index": idx,
                "error": (f"Zur Position existiert bereits eine Logistik-Position "
                          f"ueber {existing_packing.get('quantity_production')} Stk."),
            })
            continue

        results.append({"order_id": order_id, "item_index": idx, "sent": True})

    # Auto-group packing items by order: items from the same order share a freight_group_id
    processed_orders = set()
    for entry in data.get("items", []):
        oid = as_id(entry["order_id"], "order_id")
        if oid in processed_orders:
            continue
        processed_orders.add(oid)

        # Find all packing items for this order that are still 'offen'
        siblings = await db.packing_items.find(
            {"purchase_order_id": oid, "status": "offen"}, {"_id": 0}
        ).to_list(500)

        if len(siblings) < 2:
            continue  # No grouping needed for single items

        # Check if they already share a group
        existing_group = None
        for s in siblings:
            if s.get("freight_group_id"):
                existing_group = s["freight_group_id"]
                break

        group_id = existing_group or str(uuid.uuid4())
        await db.packing_items.update_many(
            {"purchase_order_id": oid, "status": "offen"},
            {"$set": {"freight_group_id": group_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
        )

    return {"results": results}


DEVIATION_EMAIL_TEXTS = {
    "de": {
        "greeting": "Sehr geehrte Damen und Herren,",
        "intro_over": "bei der Produktion Ihrer Bestellung **{order_number}** wurde folgende Abweichung festgestellt:",
        "intro_under": "bei der Produktion Ihrer Bestellung **{order_number}** wurde folgende Abweichung festgestellt:",
        "closing_over": "Wir bieten Ihnen die Mehrproduktion gerne zu einem vergünstigten Preis an. Bitte teilen Sie uns mit, ob Sie die zusätzliche Ware abnehmen möchten.",
        "closing_under": "Bitte teilen Sie uns mit, ob eine Nachproduktion gewünscht ist.",
        "sign_off": "Mit freundlichen Grüßen",
        "subject_over": "Mehrproduktion - {article_name} ({order_number})",
        "subject_under": "Minderproduktion - {article_name} ({order_number})",
        "labels": {
            "article": "Artikel",
            "dimensions": "Abmessung",
            "order_qty": "Bestellmenge",
            "produced_qty": "Produzierte Menge",
            "diff_over": "Mehrproduktion",
            "diff_under": "Fehlmenge",
        },
        "unit": "Stk",
    },
    "en": {
        "greeting": "Dear Sir or Madam,",
        "intro_over": "the following deviation was found during the production of your order **{order_number}**:",
        "intro_under": "the following deviation was found during the production of your order **{order_number}**:",
        "closing_over": "We would be happy to offer you the overproduction at a discounted price. Please let us know if you would like to accept the additional goods.",
        "closing_under": "Please let us know if a reorder is required.",
        "sign_off": "Kind regards",
        "subject_over": "Overproduction - {article_name} ({order_number})",
        "subject_under": "Underproduction - {article_name} ({order_number})",
        "labels": {
            "article": "Article",
            "dimensions": "Dimensions",
            "order_qty": "Order Quantity",
            "produced_qty": "Produced Quantity",
            "diff_over": "Overproduction",
            "diff_under": "Shortage",
        },
        "unit": "pcs",
    },
    "tr": {
        "greeting": "Sayın Yetkili,",
        "intro_over": "**{order_number}** numaralı siparişinizin üretiminde aşağıdaki sapma tespit edilmiştir:",
        "intro_under": "**{order_number}** numaralı siparişinizin üretiminde aşağıdaki sapma tespit edilmiştir:",
        "closing_over": "Fazla üretimi size indirimli fiyatla sunmaktan memnuniyet duyarız. Lütfen ek malzemeyi kabul edip etmeyeceğinizi bize bildirin.",
        "closing_under": "Lütfen yeniden üretim gerekip gerekmediğini bize bildirin.",
        "sign_off": "Saygılarımızla",
        "subject_over": "Fazla Üretim - {article_name} ({order_number})",
        "subject_under": "Eksik Üretim - {article_name} ({order_number})",
        "labels": {
            "article": "Ürün",
            "dimensions": "Boyutlar",
            "order_qty": "Sipariş Miktarı",
            "produced_qty": "Üretilen Miktar",
            "diff_over": "Fazla Üretim",
            "diff_under": "Eksik Miktar",
        },
        "unit": "adet",
    },
}


@router.post("/warehouse/incoming/deviation-email-preview")
async def preview_deviation_email(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Generate structured email data for the deviation email editor.
    
    Returns structured fields (not raw HTML) so frontend can show editable form fields.
    """
    db = get_db()
    company = await db.company_settings.find_one({}, {"_id": 0})
    company_name = company.get("company_name", "") if company else ""
    
    language = data.get("language", "de")
    texts = DEVIATION_EMAIL_TEXTS.get(language, DEVIATION_EMAIL_TEXTS["de"])
    
    order_number = data.get("order_number", "")
    article_name = data.get("article_name", "")
    dimensions = data.get("dimensions", "")
    expected = data.get("expected_quantity", 0)
    delivered = data.get("delivered_quantity", 0)
    deviation_type = data.get("deviation_type", "over")

    # Translate article name if non-German language and article_id is provided
    if language != "de" and data.get("article_id"):
        article = await db.articles.find_one(
            {"id": as_id(data.get("article_id"), "article_id")},
            {"_id": 0, "translations": 1})
        if article and article.get("translations", {}).get(language, {}).get("name"):
            article_name = article["translations"][language]["name"]
    
    diff = delivered - expected
    diff_pct = round(((delivered - expected) / expected) * 100, 1) if expected > 0 else 0
    unit = texts["unit"]
    
    fmt_vars = {"order_number": order_number, "article_name": article_name}
    
    if deviation_type == "over":
        subject = texts["subject_over"].format(**fmt_vars)
        intro = texts["greeting"] + "\n" + texts["intro_over"].format(**fmt_vars)
        closing = texts["closing_over"]
        diff_label = texts["labels"]["diff_over"]
    else:
        subject = texts["subject_under"].format(**fmt_vars)
        intro = texts["greeting"] + "\n" + texts["intro_under"].format(**fmt_vars)
        closing = texts["closing_under"]
        diff_label = texts["labels"]["diff_under"]
    
    table_rows = [
        {"label": texts["labels"]["article"], "value": article_name},
        {"label": texts["labels"]["dimensions"], "value": dimensions},
        {"label": texts["labels"]["order_qty"], "value": f"{expected:,} {unit}".replace(",", ".")},
        {"label": texts["labels"]["produced_qty"], "value": f"{delivered:,} {unit} ({'+' if diff > 0 else ''}{diff_pct}%)".replace(",", ".")},
        {"label": diff_label, "value": f"{abs(diff):,} {unit}".replace(",", ".")},
    ]
    
    return {
        "subject": subject,
        "intro_text": intro,
        "table_rows": table_rows,
        "closing_text": closing,
        "sign_off": texts["sign_off"],
        "company_name": company_name,
        "language": language,
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
    }


#: Wie viele Tabellenzeilen die Abweichungs-Mail hoechstens traegt - die
#: Vorschau liefert fuenf, der Dialog laesst sie nur bearbeiten.
MAX_ABWEICHUNG_ZEILEN = 20

_FETT = re.compile(r"\*\*(.+?)\*\*")


def _absatz(text) -> str:
    """Freitext als HTML: escaped, Umbrueche als <br>, `**fett**` als <strong>.

    Das Fettmarkup wird **nach** dem Escapen eingesetzt und ist das einzige
    Tag, das so entstehen kann - der Text selbst bleibt Text.
    """
    return _FETT.sub(r"<strong>\1</strong>", clean_text_block(text))


def abweichungs_mail_html(intro, rows, closing, sign_off, company) -> str:
    """Der Rumpf der Abweichungs-Mail, gebaut aus den Textteilen des Dialogs.

    Bis 2026-09-24 baute die Oberflaeche das HTML selbst und schickte es als
    `body`; der Server escaped es seit AUDIT.md #7 vollstaendig. Beim Kunden
    kam damit sichtbarer Quelltext an (`&lt;p&gt;Sehr geehrte...`), waehrend
    die Vorschau im Dialog das gerenderte HTML zeigte (AUDIT.md #73). Jetzt
    kommen nur noch Texte, und das HTML entsteht an genau einer Stelle - hier.
    Die Vorschau holt es ueber `deviation-email-render` von derselben
    Funktion, damit sie nicht wieder etwas anderes zeigt als die Mail.
    """
    if rows is not None and not isinstance(rows, list):
        raise HTTPException(status_code=422, detail="table_rows muss eine Liste sein")
    zeilen = []
    for row in (rows or [])[:MAX_ABWEICHUNG_ZEILEN]:
        if not isinstance(row, dict):
            raise HTTPException(status_code=422, detail="table_rows: jede Zeile braucht label und value")
        label = _html.escape(str(row.get("label") or ""))
        wert = _html.escape(str(row.get("value") or ""))
        zeilen.append(
            '<tr><td style="padding:4px 12px;border:1px solid #ddd;">'
            f"<strong>{label}</strong></td>"
            f'<td style="padding:4px 12px;border:1px solid #ddd;">{wert}</td></tr>'
        )
    teile = [f"<p>{_absatz(intro)}</p>"]
    if zeilen:
        teile.append('<table style="border-collapse:collapse;margin:16px 0;">'
                     + "".join(zeilen) + "</table>")
    for text in (closing, sign_off, company):
        if text:
            teile.append(f"<p>{_absatz(text)}</p>")
    return "".join(teile)


def _abweichung_aus_rumpf(data: dict) -> str:
    """Rumpf aus den Textteilen; ohne sie der alte Freitext (`body`), escaped."""
    if any(k in data for k in ("intro_text", "table_rows", "closing_text")):
        return abweichungs_mail_html(
            data.get("intro_text"), data.get("table_rows"), data.get("closing_text"),
            data.get("sign_off"), data.get("company_name"))
    return clean_text_block(data.get("body"))


@router.post("/warehouse/incoming/deviation-email-render")
async def render_deviation_email(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Die Vorschau der Abweichungs-Mail - dasselbe HTML, das verschickt wird."""
    return {"html": _abweichung_aus_rumpf(data)}


@router.post("/warehouse/incoming/send-deviation-email")
async def send_deviation_email(data: dict = Body(...), current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send the deviation email. Accepts pre-edited subject and body.
    
    Body: {
        "to_email": str,
        "subject": str,
        "intro_text": str, "table_rows": [{label, value}], "closing_text": str,
        "sign_off": str, "company_name": str,
        "order_id": str,
        "item_index": int
    }

    Der Rumpf entsteht aus den Textteilen (`abweichungs_mail_html`,
    AUDIT.md #73). `body` als reiner Text bleibt fuer aeltere Aufrufer.
    """
    from services.email_service import email_service

    # Belegbezug ist Pflicht (AUDIT.md #7). Vorher war er optional, und mit
    # frei wählbarem Empfänger, Betreff und **rohem HTML-Rumpf** war der
    # Endpunkt ein allgemeiner Mailversand über das Resend-Konto der Firma -
    # inklusive Firmenabsender. Jetzt kann er nur noch das, wofür er da ist:
    # eine Abweichung zu einer existierenden Bestellposition melden.
    order_id = data.get("order_id")
    item_index = data.get("item_index")
    if not order_id or item_index is None:
        raise HTTPException(
            status_code=400,
            detail="Abweichungs-Mail braucht einen Bezug auf die Bestellposition",
        )
    order_id = as_id(order_id, "order_id")

    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id})
    if not order:
        raise HTTPException(status_code=404, detail="Bestellung nicht gefunden")
    # Derselbe Prüfer wie im Wareneingang: aus dem Index wird unten ein Feldpfad
    # (`items.{i}.deviation_email_sent`), er muss ein echter `int` sein.
    idx = _positionsindex(item_index, len(order.get("items") or []))
    if idx is None:
        raise HTTPException(status_code=404, detail="Position nicht gefunden")

    to_email = clean_recipient(data.get("to_email"), "to_email")
    # Die Abweichungs-Mail geht an den **Kunden** des Auftrags - der Dialog
    # belegt das Feld mit `customer_email` vor (CLAUDE.md 5.5). Der Lieferant
    # steht deshalb bewusst nicht in der Positivliste: was er von einer
    # Unterlieferung erfaehrt, entscheidet der Einkauf ueber die Bestellung,
    # nicht der Wareneingang ueber diesen Endpunkt. Der Kunde ist der **der
    # Position** - in einer Sammelbestellung der ihrer Quelle (seit
    # 2026-11-26, CLAUDE.md 5.5): jeder betroffene Kunde bekommt seine Mail.
    kunde_der_position = (await quelle_der_bestellposition(
        db, order, (order.get("items") or [])[idx]))["customer_id"]
    herkunft = await pruefe_empfaenger(
        db, to_email, current_user, kunden_ids=(kunde_der_position,))

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94). Der
    # Schluessel traegt die Position: zwei Abweichungen derselben Bestellung
    # gehen legitim kurz nacheinander an denselben Kunden - deshalb auch kein
    # Abgleich mit dem Protokoll, das die Position nicht kennt.
    await schutz.pruefen(db, current_user, belegart="deviation",
                         beleg_id="#".join((order_id, str(idx))),
                         empfaenger=to_email, beleg="Die Abweichungs-Mail",
                         protokoll_belegart="")
    subject = clean_subject(data.get("subject"), "Produktionsabweichung")
    # Jeder Textteil wird escaped (AUDIT.md #7): vorher landete der Rumpf
    # unverändert im HTML, und es ließen sich fremde Links und fremdes Layout
    # in eine Mail setzen, die mit dem Briefkopf der Firma rausgeht. Das HTML
    # baut der Server selbst (AUDIT.md #73).
    body = _abweichung_aus_rumpf(data)

    html = f"""<!DOCTYPE html><html><head><meta charset="UTF-8"></head>
    <body style="font-family:Arial,sans-serif;font-size:14px;color:#333;">{body}</body></html>"""

    # Absender: der versendende Mitarbeiter (CLAUDE.md 5.9a).
    absender = await absender_des_nutzers(db, current_user)
    result = await email_service.send_email(
        absender=absender,
        to=to_email,
        subject=subject,
        html_content=html
    )

    # Derselbe Weg wie in den fünf Beleg-Versendern (AUDIT.md #16); vorher stand
    # hier ein 500, was einen Ausfall bei Resend als eigenen Fehler auswies.
    assert_mail_versendet(result, "Die Abweichungs-Mail")
    # Steht im Versandprotokoll der **Bestellung**: dort sucht sie, wer
    # nachvollziehen will, was zu diesem Auftrag hinausgegangen ist.
    await protokolliere(
        db, absender=absender, belegart="purchase_order", beleg_id=order_id,
        belegnummer=order.get("order_number"), empfaenger=to_email,
        herkunft=herkunft, betreff=subject, anhaenge=None,
        nutzer_id=current_user.id, kunde_id=kunde_der_position)
    await db.purchase_orders.update_one(
        {"id": order_id},
        {"$set": {
            f"items.{idx}.deviation_email_sent": True,
            f"items.{idx}.deviation_email_sent_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    return {"success": True, "message": f"E-Mail an {to_email} gesendet"}


@router.post("/warehouse/incoming/reorder")
async def create_reorder(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Create a reorder entry in production plan for under-delivered items.
    
    Body: {
        "order_id": str,
        "item_index": int,
        "reorder_quantity": int,
        "target_week": int,
        "target_year": int
    }
    """
    db = get_db()
    
    order = await db.purchase_orders.find_one({"id": as_id(data.get("order_id"), "order_id")})
    if not order:
        raise HTTPException(status_code=404, detail="Bestellung nicht gefunden")
    
    items = order.get("items", [])
    item_index = _positionsindex(data.get("item_index"), len(items))
    if item_index is None:
        raise HTTPException(status_code=400, detail="Ungültiger Positionsindex")
    
    original_item = items[item_index]
    # Eine Menge, keine beliebige Eingabe (AUDIT.md #77): vorher gingen auch
    # negative Werte, NaN und Text in die Nachbestellung.
    reorder_qty = _menge(data.get("reorder_quantity"))
    if not reorder_qty:
        raise HTTPException(status_code=422, detail="reorder_quantity muss eine positive Zahl sein")
    ziel_woche, ziel_jahr = _kalenderwoche(
        data.get("target_week"), data.get("target_year"), pflicht=False)
    
    # Generate sub-order number: BEST-XXXX-1, BEST-XXXX-2, etc.
    original_order_number = order.get("order_number")
    existing_subs = await db.purchase_orders.count_documents({
        "parent_order_number": original_order_number
    })
    sub_number = existing_subs + 1
    new_order_number = f"{original_order_number}-{sub_number}"
    
    # Derselbe Vorgang wie die Ursprungsbestellung (CLAUDE.md 5.3, 5.14):
    # ohne Projektnummer stuende die Nachproduktion ohne Vorgangsstand da.
    # Altbestand ohne Nummer zieht hier eine - nach allen Pruefungen, damit
    # eine Absage keine Luecke hinterlaesst - und traegt sie bedingt an der
    # Ursprungsbestellung nach.
    # **Kunde und Auftrag der Position** (seit 2026-11-26, Entscheidung des
    # Betreibers): in einer Sammelbestellung die ihrer Quelle. Vorher wurde
    # die Nachproduktion einer B-Position eine Bestellung von A mit A's
    # Angebot - und haengte sich beim "Bestellt" an A's AB.
    herkunft = await quelle_der_bestellposition(db, order, original_item)
    project_number = await projektnummer_der_anfrage(db, herkunft["bestellung"],
                                                     sammlung="purchase_orders")

    # Die Ursprungsposition ohne ihren Wareneingang (Teillieferungen,
    # Ist-Menge, Muster, an die Logistik, Abweichungsmail): bis 2026-10-21
    # kopierte die Nachproduktion ihn mit, stand damit schon als erfasst und
    # weitergegeben da, und `send-to-logistics` lehnte sie ab.
    # **Ohne Klischee** (Entscheidung des Betreibers, 2026-10-21): die
    # Druckplatten gibt es schon, eine Nachproduktion berechnet sie nicht
    # erneut - keine Klischeezeile auf Bestellung und PDF. Deshalb auch kein
    # Hinweis "Klischee EK pruefen" der Ursprungsposition (CLAUDE.md 5.4).
    reorder_item = {**ohne_wareneingang(original_item), "id": str(uuid.uuid4()),
                    "quantity": reorder_qty, "cliche_costs": None,
                    "cliche_ek_pruefen": None}
    # Keine Sammelposition mehr: die Nachproduktion ist eine Bestellung ihres
    # Kunden, ohne Quellverweis.
    for feld in ("source_order_number", "source_customer_id", "source_customer_name"):
        reorder_item.pop(feld, None)
    # Betrag aus dem **Einkaufspreis** je 1.000 wie bei jedem Erzeuger einer
    # Bestellung (CLAUDE.md 5.5, 5.5g). Bis 2026-10-21 stand hier
    # `unit_price` - der VK je Stueck.
    reorder_item["total_price"] = bestellposition_betrag(
        reorder_qty, original_item.get("purchase_price_per_1000"))
    
    new_order = {
        "id": str(uuid.uuid4()),
        "order_number": new_order_number,
        "parent_order_number": original_order_number,
        "project_number": project_number,
        "sales_quote_id": herkunft["quote_id"],
        "quote_number": (herkunft["bestellung"].get("quote_number")
                         if herkunft["quote_id"] else None),
        "customer_id": herkunft["customer_id"],
        "customer_name": herkunft["customer_name"],
        "supplier_id": order.get("supplier_id"),
        "supplier_name": order.get("supplier_name"),
        "folder_id": order.get("folder_id"),
        "items": [reorder_item],
        "total_amount": bestellsumme([reorder_item], await load_cliche_multipliers(db)),
        "notes": f"Nachproduktion zu {order['order_number']} - Fehlmenge {reorder_qty} Stk",
        # Herkunft wie bei Schnellanlage und Einkaufsanfrage - die Reparatur
        # (`scripts/repair_bestellsummen`) erkennt die Nachproduktion daran.
        "source": "reorder_from_incoming",
        "status": "draft",
        "delivery_week": ziel_woche,
        "delivery_year": ziel_jahr,
        # user.id (nicht .email) – konsistent zu allen anderen purchase_orders-
        # Erzeugern, sonst greifen Ersteller-Filter und Vertreter-Anzeige nicht.
        "created_by": current_user.id,
        "created_at": datetime.now(timezone.utc),
    }
    
    await db.purchase_orders.insert_one(new_order)
    del new_order["_id"]
    
    return {"success": True, "order": new_order}


@router.put("/warehouse/incoming/shift-item")
async def shift_item_week(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Shift a purchase order to a different KW.
    
    Body: {
        "order_id": str,
        "new_week": int,
        "new_year": int,
        "reason": str (optional)
    }
    """
    db = get_db()
    
    order_id = as_id(data.get("order_id"), "order_id")
    order = await db.purchase_orders.find_one({"id": order_id})
    if not order:
        raise HTTPException(status_code=404, detail="Bestellung nicht gefunden")
    
    old_week = order.get("delivery_week")
    old_year = order.get("delivery_year")
    new_week, new_year = _kalenderwoche(data.get("new_week"), data.get("new_year"))
    # Das Versanddatum geht mit (CLAUDE.md 5.5f): Produktionsplan und Zulauf
    # lesen zuerst `shipping_date`, eine Verschiebung nur der KW saehe man
    # dort nicht.
    try:
        termine = termine_bei_kw_verschiebung(order, new_week, new_year)
    except ValueError:
        raise HTTPException(status_code=422,
                            detail=f"KW {new_week} gibt es im Jahr {new_year} nicht")
    reason = data.get("reason", "")
    
    note = f"Verschoben von KW {old_week}/{old_year} nach KW {new_week}/{new_year}"
    if reason:
        note += f" - {reason}"
    
    # Der Vermerk geht in die **internen** Notizen der Bestellung (seit
    # 2026-11-25). Vorher stand er in `notes` - und damit auf dem Bestell-PDF
    # und in der Mail an den Lieferanten, samt Grund. Das Format bleibt,
    # `scripts/migrate_kw_verschiebung_notizen` erkennt Altbestand daran.
    zeile = f"[{datetime.now(timezone.utc).strftime('%d.%m.%Y')}] {note}"
    existing_notes = order.get("internal_notes") or ""
    updated_notes = f"{existing_notes}\n{zeile}" if existing_notes else zeile

    await db.purchase_orders.update_one(
        {"id": order_id},
        {"$set": {
            **termine,
            "internal_notes": updated_notes,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return {"success": True, "message": note}



# ============================================================================
# VERPACKUNG (PACKING LIST) - reads from packing_items collection
# ============================================================================

@router.get("/warehouse/packing/items")
async def get_packing_items(current_user: User = Depends(get_current_user)):
    """Get items that are in Verpackung stage (sent from Packliste).
    
    Reads from packing_items with status 'in_verpackung'.
    Includes freight grouping, notes, and urgent flags from Packliste.
    Enriched with shipping_info from running sheets / customer data.
    """
    db = get_db()
    
    items = await db.packing_items.find(
        {"status": "in_verpackung"},
        {"_id": 0}
    ).sort("created_at", -1).to_list(5000)
    
    # Enrich with shipping info from running sheets and customer data
    customer_ids = list(set(i.get("customer_id") for i in items if i.get("customer_id")))
    quote_ids = list(set(i.get("quote_id") for i in items if i.get("quote_id")))
    
    # Batch fetch customers and running sheets
    customers_map = {}
    if customer_ids:
        customers = await db.customers.find(
            {"id": {"$in": customer_ids}},
            {"_id": 0, "id": 1, "max_pallet_height": 1, "pallet_type": 1,
             "billing_address": 1, "neutral_labels": 1, "frei_haus": 1}
        ).to_list(len(customer_ids))
        customers_map = {c["id"]: c for c in customers}
    
    sheets_map = {}
    if quote_ids:
        sheets = await db.running_sheets.find(
            {"quote_id": {"$in": quote_ids}},
            {"_id": 0, "quote_id": 1, "delivery_address": 1, "delivery_country": 1,
             "labels": 1, "neutral_labels": 1, "shipping_conditions": 1,
             "delivery_terms": 1,
             "delivery_time": 1, "calendar_week_request": 1, "sample_enol": 1,
             "max_pallet_height": 1}
        ).to_list(len(quote_ids))
        sheets_map = {s["quote_id"]: s for s in sheets}
    
    for item in items:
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
                # Kennzeichen **und** Freitext. Seit das Kennzeichen die
                # neutralen Etiketten traegt (CLAUDE.md 5.13), stuende hier
                # sonst nur noch der Rest - die Angabe waere auf dem Weg ins
                # Lager verschwunden.
                "labels": etiketten_text(sheet.get("neutral_labels"), sheet.get("labels")),
                "shipping_conditions": sheet.get("shipping_conditions"),
                "delivery_terms": sheet.get("delivery_terms"),
                "delivery_time": sheet.get("delivery_time"),
                "calendar_week_request": sheet.get("calendar_week_request"),
                "sample_enol": sheet.get("sample_enol"),
                "max_pallet_height": max_ph,
                "has_loading_dock": cust.get("has_loading_dock", False) if cust else False,
            }
        elif cust:
            # Fallback: build shipping_info from customer master data
            ba = cust.get("billing_address") or {}
            addr = f"{ba.get('street', '')}, {ba.get('postal_code', '')} {ba.get('city', '')}".strip(", ")
            label_parts = []
            if cust.get("frei_haus"):
                label_parts.append("Frei Haus")
            pallet_map = {"euro_pallet": "Europalette", "disposable_pallet": "Einwegpalette"}
            delivery_terms = pallet_map.get(cust.get("pallet_type"), "")
            item["shipping_info"] = {
                "delivery_address": addr if addr else None,
                "delivery_country": ba.get("country"),
                "labels": etiketten_text(cust.get("neutral_labels"),
                                        ", ".join(label_parts)),
                "delivery_terms": delivery_terms or None,
                "max_pallet_height": max_ph,
                "has_loading_dock": cust.get("has_loading_dock", False),
            }
        elif max_ph:
            item["shipping_info"] = {"max_pallet_height": max_ph}
        
        # Prefill palette_type from customer if not already set on the item
        if not item.get("palette_type") and cust and cust.get("pallet_type"):
            pt = cust["pallet_type"]
            if pt == "euro_pallet":
                item["palette_type"] = "euro"
                item["pack_type"] = item.get("pack_type") or "palette"
                if not item.get("palette_width"):
                    item["palette_width"] = 80
                if not item.get("palette_length"):
                    item["palette_length"] = 120
            elif pt == "disposable_pallet":
                item["palette_type"] = "einweg"
                item["pack_type"] = item.get("pack_type") or "palette"
    
    return items


@router.put("/warehouse/packing/update")
async def update_packed_quantities(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Update packed quantities and warehouse notes for packing items.
    
    Body: { "items": [{ "packing_item_id": str, "quantity_packed": int, "warehouse_notes": str (optional) }] }
    """
    db = get_db()
    
    results = []
    for entry in data.get("items", []):
        item_id = optional_id(entry.get("packing_item_id"), "packing_item_id")
        if not item_id:
            continue
        
        update_fields = {"updated_at": datetime.now(timezone.utc).isoformat()}
        
        if "quantity_packed" in entry:
            update_fields["quantity_packed"] = int(entry["quantity_packed"])
        if "warehouse_notes" in entry:
            update_fields["warehouse_notes"] = entry["warehouse_notes"]
        # Pack/Palette fields (edited in Verpackung)
        for field in ["pack_type", "palette_type", "palette_width", "palette_length", "palette_height"]:
            if field in entry:
                val = entry[field]
                if field in ("palette_width", "palette_length", "palette_height") and val is not None:
                    val = float(val) if val else None
                update_fields[field] = val
        
        result = await db.packing_items.update_one(
            {"id": item_id, "status": "in_verpackung"},
            {"$set": update_fields}
        )
        
        results.append({
            "packing_item_id": item_id,
            "updated": result.modified_count > 0
        })
    
    return {"results": results}


@router.put("/warehouse/packing/mark-done")
async def mark_packing_done(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Mark packing items as 'fertig' (done) - ready for freight registration.
    
    Body: { "packing_item_ids": [str] }
    Can handle single items or grouped palette items.
    """
    db = get_db()
    
    item_ids = as_ids(data.get("packing_item_ids"), "packing_item_ids")
    if not item_ids:
        raise HTTPException(status_code=400, detail="Keine Positionen angegeben")
    
    now = datetime.now(timezone.utc).isoformat()
    
    result = await db.packing_items.update_many(
        {"id": {"$in": item_ids}, "status": "in_verpackung"},
        {"$set": {"status": "fertig", "updated_at": now}}
    )
    
    return {
        "success": True,
        "updated_count": result.modified_count,
        "message": f"{result.modified_count} Position(en) als fertig markiert"
    }



@router.post("/warehouse/packing/group-pallet")
async def group_pallet(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Group packing items into a pallet group (items on the same physical pallet).
    
    Body: { "item_ids": [str] }
    Condition: All items must be from the same customer.
    """
    db = get_db()
    item_ids = as_ids(data.get("item_ids"), "item_ids")
    if len(item_ids) < 2:
        raise HTTPException(status_code=400, detail="Mindestens 2 Positionen auswählen")
    
    items = await db.packing_items.find(
        {"id": {"$in": item_ids}, "status": "in_verpackung"},
        {"_id": 0, "id": 1, "customer_id": 1, "customer_name": 1}
    ).to_list(100)
    
    if len(items) < 2:
        raise HTTPException(status_code=400, detail="Mindestens 2 gültige Positionen benötigt")
    
    # Check same customer
    customer_ids = {i.get("customer_id") or i.get("customer_name") for i in items}
    if len(customer_ids) > 1:
        raise HTTPException(status_code=400, detail="Paletten-Gruppe nur für Positionen vom gleichen Kunden erlaubt")
    
    group_id = str(uuid.uuid4())
    result = await db.packing_items.update_many(
        {"id": {"$in": item_ids}},
        {"$set": {"pallet_group_id": group_id, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"message": f"{result.modified_count} Positionen auf eine Palette gruppiert", "pallet_group_id": group_id}


@router.post("/warehouse/packing/ungroup-pallet")
async def ungroup_pallet(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Remove pallet_group_id from all items in a pallet group."""
    db = get_db()
    group_id = optional_id(data.get("pallet_group_id"), "pallet_group_id")
    if not group_id:
        raise HTTPException(status_code=400, detail="pallet_group_id required")
    result = await db.packing_items.update_many(
        {"pallet_group_id": group_id},
        {"$set": {"pallet_group_id": None, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"message": f"{result.modified_count} Positionen von Palette entfernt"}



# ============================================================================
# WARENAUSGANG (GOODS OUT)
# ============================================================================

OUTGOING_STATUS_FLOW = ["packed", "labeled", "ready", "picked_up"]
OUTGOING_STATUS_LABELS = {
    "packed": "Kommissioniert",
    "labeled": "Palettenschein beklebt",
    "ready": "Bereit zur Abholung",
    "picked_up": "Abgeholt",
}


@router.get("/warehouse/outgoing/items")
async def get_outgoing_items(
    show_picked_up: bool = False,
    current_user: User = Depends(get_current_user),
):
    """Get freight items sent to warehouse outgoing.
    
    Reads from registered_freight where sent_to_warehouse=True.
    Includes documents and delivery_note_id for viewing/downloading.
    By default, picked-up items are hidden unless show_picked_up=True.
    """
    db = get_db()
    
    query = {"sent_to_warehouse": True}
    if not show_picked_up:
        query["outgoing_status"] = {"$ne": "picked_up"}
    
    # **Vollstaendig** (AUDIT.md #41): eine fehlende Sendung wird nicht
    # abgeholt. Die Menge ist ueber `sent_to_warehouse` und den Status
    # begrenzt und schrumpft mit der Abarbeitung.
    items = await alle_dokumente(db, "registered_freight", query,
                                 zweck="Der Warenausgang")

    # Enrich with delivery note number
    for item in items:
        if item.get("delivery_note_id"):
            note = await db.delivery_notes.find_one(
                {"id": item["delivery_note_id"]},
                {"_id": 0, "delivery_note_number": 1}
            )
            item["delivery_note_number"] = note.get("delivery_note_number") if note else None
        else:
            item["delivery_note_number"] = None
        
        # Ensure defaults for new fields
        item.setdefault("outgoing_status", "packed")
        item.setdefault("outgoing_status_history", [])
        item.setdefault("documents", [])
    
    # Sort by status order
    status_order = {s: i for i, s in enumerate(OUTGOING_STATUS_FLOW)}
    items.sort(key=lambda x: status_order.get(x.get("outgoing_status", "packed"), 99))

    # `changed_by` im Statusverlauf ist seit AUDIT.md #35 die Nutzer-ID; den
    # Namen legt `mit_namen` als `changed_by_name` daneben.
    return await mit_namen(db, items)


@router.put("/warehouse/outgoing/update-status")
async def update_outgoing_status(
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Advance a freight item through the outgoing status flow.
    
    Body: { "freight_id": str, "new_status": str }
    Valid statuses: packed, labeled, ready, picked_up
    """
    db = get_db()
    
    # Ein Operator ist 422 (AUDIT.md #75), eine fehlende ID bleibt wie
    # bisher "Fracht nicht gefunden".
    freight_id = optional_id(data.get("freight_id"), "freight_id")
    new_status = data.get("new_status")
    
    if new_status not in OUTGOING_STATUS_FLOW:
        raise HTTPException(
            status_code=400,
            detail=f"Ungültiger Status. Erlaubt: {', '.join(OUTGOING_STATUS_FLOW)}",
        )
    
    freight = (await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
               if freight_id else None)
    if not freight:
        raise HTTPException(status_code=404, detail="Fracht nicht gefunden")
    
    if not freight.get("sent_to_warehouse"):
        raise HTTPException(status_code=400, detail="Fracht ist nicht im Warenausgang")
    
    current_status = freight.get("outgoing_status", "packed")
    now = datetime.now(timezone.utc).isoformat()
    
    history = freight.get("outgoing_status_history", [])
    history.append({
        "from_status": current_status,
        "from_label": OUTGOING_STATUS_LABELS.get(current_status, current_status),
        "to_status": new_status,
        "to_label": OUTGOING_STATUS_LABELS.get(new_status, new_status),
        # Die ID; den Namen legt der Lese-Endpunkt als `changed_by_name`
        # daneben (AUDIT.md #35).
        "changed_by": current_user.id,
        "changed_at": now,
    })
    
    await db.registered_freight.update_one(
        {"id": freight_id},
        {"$set": {
            "outgoing_status": new_status,
            "outgoing_status_history": history,
            "updated_at": now,
        }}
    )
    
    # Auto-create outgoing invoice when status changes to "picked_up".
    # **Genau eine je Fracht** (AUDIT.md #63) - der Zurueck-Knopf im
    # Warenausgang und ein Doppelklick fuehren sonst beide erneut hierher.
    invoice_id = None
    invoice_number = None
    invoice_error = None
    invoice_ohne_preis = []
    invoice_vorhanden = None
    invoice_in_arbeit = False
    if new_status == "picked_up":
        try:
            auto = await _rechnung_zur_fracht(db, freight, current_user)
            invoice_id = auto["invoice_id"]
            invoice_number = auto["invoice_number"]
            invoice_ohne_preis = auto["ohne_preis"]
            invoice_vorhanden = auto["vorhanden"]
            invoice_in_arbeit = auto["in_arbeit"]
        except Exception as e:
            # Der Statuswechsel selbst bleibt bestehen - die Ware **ist** abgeholt,
            # das laesst sich nicht zurueckdrehen, nur weil die Rechnung nicht
            # entstand. Aber es muss **sichtbar** sein (AUDIT.md #33): vorher
            # meldete die Antwort `success: true` ohne Rechnungsnummer, und
            # niemand erfuhr, dass zu dieser Fracht keine Rechnung existiert.
            logger.exception("Auto-Rechnung zu Fracht %s fehlgeschlagen", freight_id)
            invoice_error = str(e)[:300]
    
    result = {
        "success": True,
        "new_status": new_status,
        "label": OUTGOING_STATUS_LABELS[new_status],
    }
    if invoice_id:
        result["invoice_id"] = invoice_id
        result["invoice_number"] = invoice_number
    # `invoice_number` steht nur, wenn **jetzt** eine Rechnung entstand - die
    # Oberflaeche meldet daraufhin "Rechnung erstellt". Eine bereits
    # vorhandene steht getrennt, sonst behauptete die Meldung eine neue.
    if invoice_vorhanden:
        result["invoice_existing"] = invoice_vorhanden
    if invoice_in_arbeit:
        result["invoice_in_progress"] = True
    if invoice_error:
        result["invoice_error"] = invoice_error
    if invoice_ohne_preis:
        result["invoice_positions_without_price"] = invoice_ohne_preis
    return result


#: So lange haelt eine angefangene Auto-Rechnung die Fracht fest. Bricht der
#: Prozess mitten in der Anlage ab, gibt die Sperre die Fracht danach von
#: selbst wieder frei - sonst entstuende zu ihr nie mehr eine Rechnung.
AUTO_RECHNUNG_SPERRE = timedelta(minutes=5)


async def _rechnung_zur_fracht(db, freight, current_user) -> dict:
    """Die Ausgangsrechnung zu einer abgeholten Fracht - **hoechstens eine**.

    Bis 2026-09-24 legte jeder Wechsel auf ``picked_up`` eine neue Rechnung an
    (AUDIT.md #63). Der Weg dorthin ist alltaeglich: der Warenausgang hat einen
    Zurueck-Knopf, und "Abgeholt" -> "Bereit" -> "Abgeholt" ergab zwei
    Rechnungen mit eigener Nummer ueber dieselbe Ware, beide im Mahnwesen und
    im DATEV-Export. Ein Doppelklick genuegte ebenso: die Oberflaeche sperrt
    den Knopf erst nach dem Absenden.

    **Die Rueckwaertsschritte bleiben erlaubt.** Sie sind eine gewollte
    Funktion der Oberflaeche; falsch war nur, dass jeder Vorwaertsschritt
    erneut rechnete.

    Drei Sperren, in dieser Reihenfolge:

    1. Traegt die Fracht schon eine Rechnung, bleibt es dabei.
    2. Die Fracht wird **bedingt** reserviert (``invoice_pending_since``). Von
       zwei gleichzeitigen Aufrufen kommt nur einer durch; der andere meldet
       die Rechnung als in Arbeit.
    3. Gibt es eine Rechnung mit dieser ``freight_id``, aber ohne Verweis an
       der Fracht - der Prozess brach zwischen Anlegen und Verknuepfen ab -,
       wird sie verknuepft statt verdoppelt.

    Das Loeschen einer Rechnung leert den Verweis an der Fracht
    (``invoices.delete_invoice``). Danach entsteht beim naechsten "Abgeholt"
    wieder eine - das ist der Weg, eine falsche Auto-Rechnung zu ersetzen.

    Gibt ``invoice_id``/``invoice_number``/``ohne_preis`` nur fuer eine **neu**
    angelegte Rechnung zurueck, ``vorhanden`` fuer eine bestehende und
    ``in_arbeit``, wenn ein paralleler Aufruf sie gerade anlegt.
    """
    fid = freight["id"]
    ergebnis = {"invoice_id": None, "invoice_number": None, "ohne_preis": [],
                "vorhanden": None, "in_arbeit": False}

    if freight.get("invoice_id"):
        ergebnis["vorhanden"] = freight.get("invoice_number") or freight["invoice_id"]
        return ergebnis

    jetzt = datetime.now(timezone.utc)
    reserviert = await db.registered_freight.update_one(
        {"id": fid,
         "invoice_id": {"$in": [None, ""]},
         "$or": [{"invoice_pending_since": None},
                 {"invoice_pending_since": {"$lt": jetzt - AUTO_RECHNUNG_SPERRE}}]},
        {"$set": {"invoice_pending_since": jetzt}},
    )
    if reserviert.modified_count == 0:
        aktuell = await db.registered_freight.find_one(
            {"id": fid}, {"_id": 0, "invoice_id": 1, "invoice_number": 1})
        if aktuell and aktuell.get("invoice_id"):
            ergebnis["vorhanden"] = aktuell.get("invoice_number") or aktuell["invoice_id"]
        else:
            ergebnis["in_arbeit"] = True
        return ergebnis

    try:
        verwaist = await db.invoices.find_one(
            {"freight_id": fid, "invoice_type": "outgoing", "is_storno": {"$ne": True}},
            {"_id": 0, "id": 1, "invoice_number": 1})
        if verwaist:
            invoice_id, invoice_number = verwaist["id"], verwaist.get("invoice_number")
            ergebnis["vorhanden"] = invoice_number or invoice_id
        else:
            invoice_id, invoice_number, ohne_preis = (
                await _auto_create_outgoing_invoice(db, freight, current_user))
            ergebnis.update(invoice_id=invoice_id, invoice_number=invoice_number,
                            ohne_preis=ohne_preis)
        setzen = {"invoice_pending_since": None}
        if invoice_id:
            setzen.update(invoice_id=invoice_id, invoice_number=invoice_number)
        await db.registered_freight.update_one({"id": fid}, {"$set": setzen})
    except Exception:
        # Die Reservierung zuruecknehmen, sonst sperrte ein einzelner Fehler
        # die Fracht fuer die naechsten Minuten.
        await db.registered_freight.update_one(
            {"id": fid}, {"$set": {"invoice_pending_since": None}})
        raise
    return ergebnis


def _kunden_artikelnummer(ab_position: dict, angebotsposition: dict) -> dict:
    """Die Kunden-Artikelnummer fuer die Rechnungsposition - ``{}`` ohne.

    **Die AB vor dem Angebot**, anders als die Spezifikation: die Nummer
    laesst sich auf der AB nachtragen (CLAUDE.md 5.15), die spaetere Angabe
    gilt. Nicht auf dem Rechnungs-PDF; die Gutschrift liest sie von der
    Rechnungsposition (CLAUDE.md 5.6d).
    """
    nummer = ((ab_position or {}).get("customer_article_number")
              or (angebotsposition or {}).get("customer_article_number"))
    return {"customer_article_number": nummer} if nummer else {}


#: Anfang der Notiz, die die automatische Rechnung beim Warenausgang traegt.
#: Ein interner Hinweis wie `logistics_service.AUTO_NOTIZ` am Lieferschein:
#: das Rechnungs-PDF druckt eine Notiz, die so beginnt, nicht als Bemerkung
#: (`invoices._rechnungs_kontext`, CLAUDE.md 5.6f).
AUTO_RECHNUNGS_NOTIZ = "Automatisch erstellt bei Warenausgang"


async def _auto_create_outgoing_invoice(db, freight, current_user):
    """Create an outgoing invoice from freight data when goods are picked up."""
    from models.invoice import InvoiceType
    from .invoices import build_article_description
    
    customer_id = freight.get("customer_id")
    if not customer_id:
        # Drei Werte wie jeder andere Ausgang (AUDIT.md #139). Hier standen
        # zwei, seit `ohne_preis` dazukam - der Aufrufer scheiterte mit
        # "not enough values to unpack" und meldete das als Rechnungsfehler.
        return None, None, []
    
    # Fetch customer for payment terms and name
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    customer_name = ""
    if customer:
        customer_name = customer.get("company") or f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip()
    
    # Fetch order confirmation for articles/prices
    oc_id = freight.get("order_confirmation_id")
    oc = None
    
    # Also try to get OC from packing items if freight doesn't have it
    packing_ids = freight.get("packing_item_ids", [])
    if not oc_id and packing_ids:
        pi_sample = await db.packing_items.find_one(
            {"id": {"$in": packing_ids}, "order_confirmation_id": {"$ne": None}},
            {"_id": 0, "order_confirmation_id": 1}
        )
        if pi_sample:
            oc_id = pi_sample.get("order_confirmation_id")
    
    if oc_id:
        oc = await db.order_confirmations.find_one({"id": oc_id}, {"_id": 0})
    
    # Fetch linked sales quote for rich article descriptions
    quote = None
    quote_id = None
    if oc:
        quote_id = oc.get("sales_quote_id") or oc.get("quote_id")
        if quote_id:
            quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    
    # Positionen der Fracht, und je Position **ihre** AB-Position (AUDIT.md #67).
    # Bis 2026-09-24 lief die Zuordnung ueber `article_id` - das Produkt, nicht
    # der Artikel. Zwei Positionen desselben Produkts bekamen den Preis und die
    # Masse der zuletzt eingetragenen. Die Regeln stehen in
    # `helpers/confirmations.ab_position_zur_verpackung`.
    packing_ids = freight.get("packing_item_ids", [])
    packing_items = []
    if packing_ids:
        packing_items = await db.packing_items.find(
            {"id": {"$in": packing_ids}}, {"_id": 0}
        ).to_list(100)
    abs_ = await lade_abs_zur_verpackung(db, packing_items, oc)
    bestellpositionen = await lade_bestellpositionen(db, packing_items)

    # Angebote je AB, fuer die Beschreibung (Masse, Material, Druck).
    angebote = {quote_id: quote} if quote_id and quote else {}

    async def angebotsposition_zur_ab(ab, ab_item) -> dict:
        """Die Angebotsposition, aus der diese AB-Position stammt - ueber die
        Angebots-Positionsnummer, nicht ueber das Produkt."""
        qid = quote_id_of(ab or {})
        if not qid or not ab_item:
            return {}
        if qid not in angebote:
            angebote[qid] = await db.sales_quotes.find_one({"id": qid}, {"_id": 0})
        nummer = angebotsposition(ab_item)
        return next((q for q in (angebote[qid] or {}).get("items") or []
                     if q.get("position_number") == nummer), {})

    article_ids = {pi.get("article_id") for pi in packing_items if pi.get("article_id")}
    for ab in abs_.values():
        article_ids |= {it.get("article_id") for it in ab.get("items") or [] if it.get("article_id")}
    articles_map = {}
    if article_ids:
        arts = await db.articles.find({"id": {"$in": list(article_ids)}}, {"_id": 0}).to_list(200)
        articles_map = {a["id"]: a for a in arts}

    # Spec fields to copy from OC/quote items
    SPEC_FIELDS = [
        'width', 'length', 'weight_per_1000', 'material', 'material_thickness',
        'material_look',
        'compound_materials', 'print_sides', 'color_count', 'print_motif',
        'bottom_width', 'bottom_fold', 'header_size',
        'side_pocket', 'folds', 'flap', 'cliche_costs', 'decorations',
    ]

    # Build invoice items from packing items or order confirmation
    invoice_items = []

    if packing_items:
        for pi in packing_items:
            article_id = pi.get("article_id")
            ab = ab_zur_verpackung(pi, abs_, oc)
            oc_item = ab_position_zur_verpackung(pi, ab, bestellpositionen) or {}
            quote_item = await angebotsposition_zur_ab(ab, oc_item)
            article = articles_map.get(article_id, {})
            
            article_name = pi.get("article_name") or oc_item.get("article_name") or article.get("name", "Artikel")
            article_number = oc_item.get("variant_number") or article.get("article_number") or oc_item.get("article_number")
            # Kommissionierte Menge, sonst die Menge der Position - nie ein
            # Feld `quantity`, das es an der Verpackungsposition nicht gibt.
            quantity = versandte_menge(pi)

            # Berechnet wird die versandte Menge zum Preis der AB
            # (utils/pricing.invoice_position_price, CLAUDE.md §5.4). Ohne
            # eindeutige AB-Position bleibt der Preis leer und
            # `positions_without_price` meldet die Zeile - geraten wird nicht.
            price_per_1000, total_price = invoice_position_price(oc_item, quantity)
            unit_price = price_per_1000 / 1000 if price_per_1000 else 0
            
            # Build item with full spec data
            inv_item = {
                "article_id": article_id,
                "article_name": article_name,
                "article_number": article_number,
                "quantity": quantity,
                "unit": "Stk.",
                "unit_price": unit_price,
                "price_per_1000": price_per_1000,
                "total_price": total_price,
                "tax_rate": 19.0,
                # Angebots-Positionsnummer der AB-Position: darueber findet das
                # Storno-PDF die Bestellmenge (CLAUDE.md 5.6e).
                "quote_position_number": angebotsposition(oc_item),
            }
            
            # Copy spec fields from quote item (richest source), then OC item as fallback
            for field in SPEC_FIELDS:
                val = quote_item.get(field) or oc_item.get(field)
                if val is not None:
                    inv_item[field] = val
            inv_item.update(_kunden_artikelnummer(oc_item, quote_item))
            
            # Build article description from specs
            inv_item["description"] = await build_article_description(inv_item, db)
            
            invoice_items.append(inv_item)
    elif oc and oc.get("items"):
        # Fallback: use all items from order confirmation
        for oc_item in oc["items"]:
            article_id = oc_item.get("article_id")
            quote_item = await angebotsposition_zur_ab(oc, oc_item)
            article = articles_map.get(article_id, {})
            
            article_name = oc_item.get("article_name") or article.get("name", "Artikel")
            article_number = oc_item.get("variant_number") or article.get("article_number") or oc_item.get("article_number")
            quantity = effective_quantity(oc_item)
            price_per_1000, total_price = invoice_position_price(oc_item, quantity)
            unit_price = price_per_1000 / 1000 if price_per_1000 else 0
            
            inv_item = {
                "article_id": article_id,
                "article_name": article_name,
                "article_number": article_number,
                "quantity": quantity,
                "unit": "Stk.",
                "unit_price": unit_price,
                "price_per_1000": price_per_1000,
                "total_price": total_price,
                "tax_rate": 19.0,
                # Angebots-Positionsnummer der AB-Position: darueber findet das
                # Storno-PDF die Bestellmenge (CLAUDE.md 5.6e).
                "quote_position_number": angebotsposition(oc_item),
            }
            
            for field in SPEC_FIELDS:
                val = quote_item.get(field) or oc_item.get(field)
                if val is not None:
                    inv_item[field] = val
            inv_item.update(_kunden_artikelnummer(oc_item, quote_item))
            
            inv_item["description"] = await build_article_description(inv_item, db)
            
            invoice_items.append(inv_item)
    
    if not invoice_items:
        return None, None, []

    # Positionen ohne Preis melden. Die Rechnung entsteht trotzdem — die Ware
    # **ist** abgeholt, und ein Abbruch liesse den Warenausgang ohne Beleg
    # zurueck. Sie darf nur nicht unbemerkt ueber 0 EUR lauten.
    ohne_preis = positions_without_price(invoice_items)

    # **Die Fracht kommt aus der Auftragsbestaetigung, nicht aus dem
    # Frachtsatz.** Am Frachtsatz steht, was der Spediteur kostet; berechnet
    # wird dem Kunden, was mit ihm vereinbart wurde (CLAUDE.md 5.6b). Die
    # beiden auseinanderzuhalten ist der Unterschied zwischen Marge und
    # Selbstkostenpreis. Und **nur auf der ersten Rechnung des Auftrags**
    # (`rechnungsfracht`, seit 2026-11-26): pruefen und anlegen geschehen
    # unter der Sperre je AB, sonst berechneten zwei gleichzeitig abgeholte
    # Lieferungen beide die Fracht. Wer die Sperre nicht bekommt, schreibt 0.
    async with fracht_sperre(db, oc_id if oc else None) as gesperrt:
        fracht_kosten, _schon = await rechnungsfracht(db, oc)
        if not gesperrt:
            fracht_kosten = 0.0
    
        # Calculate totals
        # Steuerfall aus dem Kunden, nicht pauschal 19 % (AUDIT.md #17) - sonst
        # traegt die automatisch erzeugte Rechnung andere Summen als ihr eigenes
        # PDF, das ueber `document_totals` rechnet.
        subtotal, tax_amount, total, _gruppen = document_totals(
            invoice_items, customer, await load_cliche_multipliers(db),
            transport_costs=fracht_kosten)
    
        # Payment terms from customer. Die Tage aus derselben Tabelle wie
        # `calculate_due_date` (`helpers.zahlungsziel_tage`, seit 2026-10-21 samt
        # Vorkasse = 0 Tage); vorher stand hier eine eigene Liste.
        zahlungsziel = (customer or {}).get("payment_terms") or "net_30"
        payment_days = zahlungsziel_tage(zahlungsziel)
    
        invoice_number = await generate_invoice_number(InvoiceType.OUTGOING)
        invoice_id = str(uuid.uuid4())
        # **Echte Daten, kein ISO-Text** (seit 2026-11-10, CLAUDE.md 5.10): das
        # Mahnwesen und die Dashboard-Kachel filtern `due_date` per `$lt` gegen ein
        # datetime, und MongoDB vergleicht Text nie mit einem Datum. Bis dahin
        # tauchte keine automatische Rechnung je in Ueberfaelligenliste, Mahnlauf
        # oder Kachel auf - alle anderen Erzeuger schreiben ueber `Invoice(...)`
        # schon immer ein datetime. Altbestand: `scripts/migrate_rechnungsdaten`.
        jetzt = datetime.now(timezone.utc)

        # Due date
        from datetime import timedelta
        due = jetzt + timedelta(days=payment_days)

        laufzettel = await laufzettel_zu_angebot(db, quote_id)
        invoice_doc = {
            "id": invoice_id,
            "invoice_number": invoice_number,
            "invoice_type": "outgoing",
            "customer_id": customer_id,
            "customer_name": customer_name,
            "order_confirmation_id": oc_id,
            "order_confirmation_number": oc.get("confirmation_number") if oc else None,
            "sales_quote_id": quote_id,
            "quote_number": oc.get("quote_number") if oc else None,
            "order_number": oc.get("order_number") if oc else None,
            "freight_id": freight.get("id"),
            "delivery_note_id": freight.get("delivery_note_id"),
            "items": invoice_items,
            "status": "draft",
            # Beides: `payment_terms_days` ist die gerechnete Frist, `payment_terms`
            # der Wert, den `Invoice` fuehrt. Stand nur der erste im Dokument, gab
            # das Modell beim Lesen die Vorgabe `net_30` zurueck - und die Rechnung
            # behauptete ein anderes Zahlungsziel, als ihr Faelligkeitsdatum zeigt.
            "payment_terms": zahlungsziel,
            "payment_terms_days": payment_days,
            "transport_costs": fracht_kosten,
            "transport_provider": (oc or {}).get("transport_provider"),
            # Lieferbedingung, Zahlungstext, "Bestellt von" - aus dem Laufzettel
            # des Angebots, wie in beiden Vorbelegungen (seit 2026-09-28; vorher
            # fehlten sie auf jeder automatischen Rechnung). Seit 2026-10-22 auch
            # die Referenz (`internal_reference` = Kundenreferenz des Laufzettels,
            # CLAUDE.md 5.6f).
            # Referenz: Laufzettel, sonst Angebot (seit 2026-11-26).
            **rechnungsangaben(laufzettel, customer, referenz=await kundenreferenz(
                db, laufzettel, {"sales_quote_id": quote_id})),
            "invoice_date": jetzt,
            "due_date": due,
            "notes": f"{AUTO_RECHNUNGS_NOTIZ} (Fracht: {freight.get('freight_number', '-')})",
            "created_by": current_user.id,
            "created_at": jetzt,
            "updated_at": jetzt,
        }
    
        await db.invoices.insert_one(invoice_doc)

    return invoice_id, invoice_number, ohne_preis
