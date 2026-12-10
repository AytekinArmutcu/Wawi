"""
Produktionsplan (`/production-plan…`): Zeilen je Bestellung, Lieferant und KW
aus `purchase_orders`, Suche, Teillieferungen je Position.

Bis 2026-12-10 Teil von `routes/purchase.py`. Der Router haengt am
Modul-Waechter `purchase` (`main_router.py`, CLAUDE.md 5.8).
"""
import uuid

from fastapi import APIRouter, HTTPException, Depends
from typing import List, Dict, Any
from datetime import date, datetime, timezone

from models import (
    User,
    ProductionPlanEntry, ProductionPlanEntryUpdate
)
from .helpers import (
    get_db, get_current_user,
    suchmuster,
    alle_dokumente,
)
from utils.format import masse_text
from utils.boxen import BoxenFehler, boxen_pruefen, boxen_summe, stueck_text
from utils.kalenderwoche import liefer_kw
from utils.liefertermine import termine_bei_kw_verschiebung

router = APIRouter()


# ============================================================================
# PRODUCTION PLAN ROUTES
# ============================================================================

def _split_entry_id(entry_id: str):
    """Parse a production-plan entry_id.

    Returns (real_po_id, supplier_id_or_None). Erwartetes Format:
        `{po_id}::{supplier_id_or_none}::{suffix}`  (KW-Suffix ist optional)

    Robustness: Wird eine 2-Segment-ID übergeben und das zweite Segment sieht
    aus wie ein KW-Suffix ("rest" oder "{kw}-{year}"), wird supplier_id als None
    interpretiert (kein Split nach Lieferant). So bleibt der Item-Filter korrekt,
    selbst wenn ein Client noch das alte 2-Segment-Format sendet.
    """
    if "::" not in entry_id:
        return entry_id, None
    parts = entry_id.split("::")
    po_id = parts[0]
    sid_raw = parts[1] if len(parts) > 1 else None
    if sid_raw is None:
        return po_id, None
    # KW-Suffix am mittleren Segment (nur bei alten 2-Segment-IDs möglich)
    if sid_raw == "rest" or ("-" in sid_raw and sid_raw.replace("-", "").isdigit()):
        return po_id, None
    return po_id, (None if sid_raw == "none" else sid_raw)


@router.get("/production-plan", response_model=List[ProductionPlanEntry])
async def get_production_plan(
    week: int = None, 
    year: int = None,
    supplier_id: str = None,
    current_user: User = Depends(get_current_user)
):
    """Get production plan entries, optionally filtered by week, year, and supplier.

    Bei Bestellungen mit unterschiedlichen Positions-Lieferanten wird pro Lieferant
    ein separater Eintrag zurückgegeben. Die Entry-ID ist dann `{po_id}::{supplier_id}`.
    Mengen (quantity, total_delivered) werden pro Lieferant aggregiert.
    Der Filter `supplier_id` matcht Bestellungen, sobald irgendeine Position (oder der
    Header) diesen Lieferanten hat.
    """
    db = get_db()
    
    # Build query filter
    query = {}
    if week is not None and year is not None:
        query = {
            "$or": [
                {"delivery_week": week, "delivery_year": year},
                {"delivery_week": None},
                {"delivery_week": {"$exists": False}}
            ]
        }
    
    # Etappe 3.2: Wir filtern NICHT mehr auf DB-Ebene nach delivery_week/delivery_year,
    # weil eine Bestellung Lieferungen in beliebigen KWs haben kann. Der Post-Filter
    # nach Aufbau der Zeilen prüft KW/Jahr auf jeder erzeugten Zeile.
    status_filter = {"status": {"$in": ["ordered", "delivered", "completed"]}}
    filters = [status_filter]
    if supplier_id:
        # Matcht Header ODER irgendeine Position mit diesem Lieferanten
        filters.append({"$or": [
            {"supplier_id": supplier_id},
            {"items.supplier_id": supplier_id},
        ]})
    
    final_query = {"$and": filters} if len(filters) > 1 else filters[0]
    
    # **Vollstaendig** (AUDIT.md #41): der Produktionsplan ist eine
    # Arbeitsliste. Was hier fehlt, wird nicht produziert - und niemand sieht
    # es. Die Menge ist ueber den Status begrenzt und schrumpft mit der
    # Abarbeitung; sie waechst nicht wie ein Archiv.
    orders = await alle_dokumente(db, "purchase_orders", final_query,
                                  zweck="Der Produktionsplan")

    entries = []
    for order in orders:
        # Get customer number
        customer = await db.customers.find_one({"id": order.get("customer_id")})
        customer_number = customer.get("customer_number") if customer else None
        
        # Anonym: from order or customer neutral_labels
        anonymous = order.get("anonymous_labels")
        if anonymous is None and customer:
            anonymous = customer.get("neutral_labels", False)
        
        # RPT: check if any item has rpt_infos
        has_rpt = order.get("is_repeat_order")
        if has_rpt is None:
            # Check linked sales inquiry items for rpt_infos
            quote_id = order.get("sales_quote_id") or order.get("quote_id")
            if quote_id:
                quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0, "inquiry_id": 1})
                if quote and quote.get("inquiry_id"):
                    si = await db.sales_inquiries.find_one({"id": quote["inquiry_id"]}, {"_id": 0, "items": 1})
                    if si:
                        has_rpt = any(item.get("rpt_infos") for item in si.get("items", []))
            if has_rpt is None:
                has_rpt = False
        
        # KW aus Versanddatum, sonst aus dem Bestellkopf - eine Stelle mit dem
        # Zulauf im Lagerbestand (`utils/kalenderwoche.liefer_kw`).
        calc_week, calc_year = liefer_kw(order)
        # Fallback: Bestellungen ohne shipping_date UND ohne delivery_week/-year
        # (z. B. neue Bestellungen, die direkt auf "bestellt" gesetzt wurden) landen
        # in der aktuellen KW, damit sie im Produktionsplan überhaupt sichtbar sind.
        if calc_week is None or calc_year is None:
            from datetime import date as _dc
            _today = _dc.today()
            _y, _w, _ = _today.isocalendar()
            calc_week = calc_week or _w
            calc_year = calc_year or _y

        order_items = order.get("items") or []
        # Gruppierung nach Positions-Lieferant. Positionen ohne supplier_id fallen auf
        # den Header-Lieferanten zurück, damit "alt-Bestellungen" weiterhin funktionieren.
        header_sid = order.get("supplier_id")
        header_sname = order.get("supplier_name")
        groups: Dict[str, Dict[str, Any]] = {}
        for it in order_items:
            sid = it.get("supplier_id") or header_sid
            sname = it.get("supplier_name") or header_sname
            key = sid or "__none__"
            g = groups.setdefault(key, {"supplier_id": sid, "supplier_name": sname, "items": []})
            g["items"].append(it)
        if not groups:
            groups["__none__"] = {"supplier_id": header_sid, "supplier_name": header_sname, "items": []}

        split = len(groups) > 1

        for key, g in groups.items():
            if supplier_id and g["supplier_id"] != supplier_id:
                continue
            grp_items = g["items"]
            total_quantity = sum(item.get("quantity", 0) for item in grp_items)
            total_delivered_sum = sum(int(d.get("quantity") or 0) for it in grp_items for d in (it.get("deliveries") or []))
            first_item = grp_items[0] if grp_items else {}

            # -------- KW-Split (Etappe 3.2) --------
            # Aggregiere Lieferungs-Mengen pro (KW, Jahr).
            from datetime import date as _date
            kw_buckets: Dict[tuple, int] = {}
            for it in grp_items:
                for d in (it.get("deliveries") or []):
                    ddate = d.get("delivered_date")
                    if not ddate:
                        continue
                    try:
                        dt = _date.fromisoformat(str(ddate)[:10])
                        yr, wk, _wd = dt.isocalendar()
                        kw_buckets[(wk, yr)] = kw_buckets.get((wk, yr), 0) + int(d.get("quantity") or 0)
                    except (ValueError, TypeError):
                        continue

            def _base_entry_id() -> str:
                # Immer 3-Segment-Format `{poId}::{sid_or_none}::{suffix}` verwenden,
                # damit das mittlere Segment eindeutig die supplier_id ist. Sonst
                # würde `_split_entry_id` bei nicht-gesplitteten Bestellungen den
                # KW-/rest-Suffix als supplier_id missinterpretieren.
                return f"{order.get('id')}::{g['supplier_id'] or 'none'}"

            def _build_entry(row_id_suffix: str, quantity_in_kw: int, dw, dyr, is_remainder: bool):
                base = _base_entry_id()
                entry_id_final = f"{base}::{row_id_suffix}" if row_id_suffix else base
                return ProductionPlanEntry(
                    id=entry_id_final,
                    purchase_order_id=order.get("id"),
                    order_number=order.get("order_number"),
                    customer_number=customer_number,
                    customer_name=order.get("customer_name") or "Unbekannt",
                    supplier_name=g["supplier_name"],
                    supplier_id=g["supplier_id"],
                    is_printed=first_item.get("print_sides") not in [None, "none", ""],
                    anonymous_labels=anonymous or False,
                    is_repeat_order=has_rpt or False,
                    format=masse_text(first_item.get('width'), first_item.get('length')),
                    material=first_item.get("material"),
                    specifications=None,
                    quantity=total_quantity,
                    total_delivered=total_delivered_sum,
                    quantity_in_kw=quantity_in_kw,
                    is_remainder=is_remainder,
                    delivery_week=dw,
                    delivery_year=dyr,
                    notes=order.get("notes"),
                    internal_notes=order.get("internal_notes"),
                    created_at=order.get("created_at"),
                )

            # 1) Eine Zeile pro belegter KW-Lieferung
            for (wk, yr), qty in sorted(kw_buckets.items(), key=lambda x: (x[0][1], x[0][0])):
                entries.append(_build_entry(f"{wk}-{yr}", qty, wk, yr, False))

            # 2) Rest-Zeile in delivery_week (falls Bestellmenge > Summe Lieferungen
            #    ODER wenn noch keine Lieferung angelegt wurde). `quantity_in_kw` immer 0
            #    für die Rest-Zeile — es ist ja per Definition NICHT in dieser KW geliefert.
            #    Der offene Rest ergibt sich aus `quantity` (Bestellmenge) - `total_delivered`.
            #
            #    ACHTUNG: Nur anlegen, wenn in `calc_week` nicht bereits eine Lieferzeile
            #    dieser Gruppe steht. Sonst erschiene die Bestellung in derselben Woche
            #    zweimal — einmal als KW-Lieferung, einmal als Rest. Das trat bei jeder
            #    Teillieferung auf, weil `calc_week` ohne `delivery_week`/`shipping_date`
            #    auf die aktuelle KW zurückfällt und Lieferungen typischerweise genau
            #    dort eingetragen werden. Die verbleibende Zeile zeigt den offenen Rest
            #    weiterhin über `quantity` vs. `total_delivered`.
            rest = max(int(total_quantity) - int(total_delivered_sum), 0)
            if (rest > 0 or total_delivered_sum == 0) and (calc_week, calc_year) not in kw_buckets:
                entries.append(_build_entry("rest", 0, calc_week, calc_year, True))

    # Post-Filter: bei week+year nur Zeilen dieser KW behalten (KW-Split kann
    # Zeilen in eine andere KW als die des PO-delivery_week verschieben).
    if week is not None and year is not None:
        entries = [e for e in entries if e.delivery_week == week and e.delivery_year == year]
    return entries


@router.get("/production-plan/search")
async def search_production_plan(q: str, current_user: User = Depends(get_current_user)):
    """Suche im Produktionsplan ueber alle Wochen (aus `purchase_orders`).

    Stand bis 2026-09-25 in `settings.py` und hing damit am Waechter
    `settings`: wer den Produktionsplan sehen durfte, aber nicht die
    Einstellungen, bekam in der Suche 403. Hier gilt `purchase` wie fuer den
    Plan selbst.
    """
    if not q or len(q) < 2:
        return []
    
    db = get_db()
    # Fuenf Felder je Bestellung - der Suchbegriff ist Text (AUDIT.md #27).
    search_regex = suchmuster(q)
    
    # Search in purchase_orders (the real data source for production plan)
    query = {
        "$and": [
            {"status": {"$in": ["ordered", "delivered", "completed"]}},
            {"$or": [
                {"order_number": search_regex},
                {"customer_name": search_regex},
                {"notes": search_regex},
                # Dort steht seit 2026-11-25 der Vermerk einer KW-Verschiebung.
                {"internal_notes": search_regex},
                {"items.material": search_regex},
                {"items.article_name": search_regex}
            ]}
        ]
    }
    
    orders = await db.purchase_orders.find(query, {"_id": 0}).sort("created_at", -1).to_list(100)
    
    entries = []
    for order in orders:
        customer = await db.customers.find_one({"id": order.get("customer_id")})
        customer_number = customer.get("customer_number") if customer else None
        total_quantity = sum(item.get("quantity", 0) for item in order.get("items", []))
        total_delivered = sum(item.get("delivered_quantity", 0) or 0 for item in order.get("items", []))
        first_item = order.get("items", [{}])[0] if order.get("items") else {}
        
        anonymous = order.get("anonymous_labels")
        if anonymous is None and customer:
            anonymous = customer.get("neutral_labels", False)
        
        has_rpt = order.get("is_repeat_order") or False
        
        calc_week, calc_year = liefer_kw(order)
        
        entry = ProductionPlanEntry(
            id=order.get("id"),
            purchase_order_id=order.get("id"),
            order_number=order.get("order_number"),
            customer_number=customer_number,
            customer_name=order.get("customer_name") or "Unbekannt",
            supplier_name=order.get("supplier_name"),
            supplier_id=order.get("supplier_id"),
            is_printed=first_item.get("print_sides") not in [None, "none", ""],
            anonymous_labels=anonymous or False,
            is_repeat_order=has_rpt,
            format=masse_text(first_item.get('width'), first_item.get('length')),
            material=first_item.get("material"),
            specifications=None,
            quantity=total_quantity,
            total_delivered=total_delivered,
            delivery_week=calc_week,
            delivery_year=calc_year,
            notes=order.get("notes"),
            internal_notes=order.get("internal_notes"),
            created_at=order.get("created_at")
        )
        entries.append(entry)
    
    return entries


@router.get("/production-plan/{po_id}/items")
async def get_production_plan_items(po_id: str, current_user: User = Depends(get_current_user)):
    """Get items for a specific purchase order in production plan.

    Bei composite entry_id (`{po_id}::{supplier_id}`) werden nur die Positionen
    des jeweiligen Lieferanten zurückgegeben. Jede Position bekommt zusätzlich
    `_real_index` (der echte Index in der raw PO items[]-Liste), damit
    nachgelagerte Endpoints (Reorder, Deviation-Mail, Wareneingang-CRUD) den
    korrekten Positions-Index adressieren können.
    """
    db = get_db()

    real_po_id, sid_filter = _split_entry_id(po_id)
    order = await db.purchase_orders.find_one({"id": real_po_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        return [{**it, "_real_index": i} for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
    return [{**it, "_real_index": i} for i, it in enumerate(items)]


@router.get("/production-plan/{po_id}/order-items")
async def get_production_plan_order_items(po_id: str, current_user: User = Depends(get_current_user)):
    """Get items for a specific purchase order in production plan (alternative endpoint).

    Wie /items, aber Response als `{items: [...], customer: {...}}`. Enthält
    ebenfalls `_real_index` pro Position. Der Customer-Block liefert Name +
    (Order-Bestätigungs-)E-Mail für Downstream-Aktionen (Deviation-Mail).
    """
    db = get_db()

    real_po_id, sid_filter = _split_entry_id(po_id)
    order = await db.purchase_orders.find_one({"id": real_po_id})
    if not order:
        raise HTTPException(status_code=404, detail="Production plan entry not found")

    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        filtered = [{**it, "_real_index": i} for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
    else:
        filtered = [{**it, "_real_index": i} for i, it in enumerate(items)]

    # Kundendaten für Deviation-Mail auflösen
    customer = None
    if order.get("customer_id"):
        customer = await db.customers.find_one({"id": order["customer_id"]}, {"_id": 0}) or None
    customer_email = None
    if customer:
        emails = customer.get("emails") or []
        for kind in ("order_confirmation", "invoice"):
            for c in emails:
                if c.get("type") == kind and c.get("email"):
                    customer_email = c["email"]
                    break
            if customer_email:
                break
        customer_email = customer_email or customer.get("email_order_confirmation") or customer.get("email")

    return {
        "items": filtered,
        "customer": {
            "id": order.get("customer_id"),
            "name": order.get("customer_name"),
            "email": customer_email,
        },
    }


def _kw_der_zeile(order: dict, entry_id: str) -> tuple:
    """Die KW, die der Produktionsplan fuer diese Zeile anzeigt.

    Eine Lieferzeile traegt ihre KW im Suffix der ID (`{po}::{sid}::47-2026`),
    die Restzeile die KW der Bestellung (`liefer_kw`), ohne jede Angabe die
    laufende Woche - derselbe Rueckfall wie in `get_production_plan`. Die
    Seite schickt beim Speichern das ganze Formular samt dieser KW mit; nur
    eine **andere** KW ist eine Verschiebung.
    """
    teile = entry_id.split("::")
    suffix = teile[-1] if len(teile) > 1 else ""
    if "-" in suffix and suffix.replace("-", "").isdigit():
        woche, jahr = suffix.split("-", 1)
        return int(woche), int(jahr)
    kw, jahr = liefer_kw(order)
    if kw is None or jahr is None:
        heute_jahr, heute_kw, _ = date.today().isocalendar()
        kw, jahr = kw or heute_kw, jahr or heute_jahr
    return kw, jahr


def _als_jahr(wert):
    try:
        return int(wert) if wert not in (None, "") else None
    except (TypeError, ValueError):
        return None


@router.put("/production-plan/{entry_id}")
async def update_production_plan_entry(entry_id: str, entry_update: ProductionPlanEntryUpdate, current_user: User = Depends(get_current_user)):
    """Update a production plan entry.

    Bei composite entry_id (`{po_id}::{supplier_id}`) wird die zugrundeliegende
    Purchase-Order über die reine PO-ID aktualisiert – Metadaten (Notizen, KW,
    Wiederholung, Anonym) gelten immer für die gesamte Bestellung.
    """
    db = get_db()

    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")

    update_data = {}
    if entry_update.notes is not None:
        update_data["notes"] = entry_update.notes
    if entry_update.delivery_week is not None or entry_update.delivery_year is not None:
        # KW-Verschiebung: das Versanddatum geht mit (CLAUDE.md 5.5f) -
        # Produktionsplan und Zulauf lesen zuerst `shipping_date`.
        bisher_kw, bisher_jahr = liefer_kw(order)
        kw = entry_update.delivery_week if entry_update.delivery_week is not None else bisher_kw
        jahr = (entry_update.delivery_year if entry_update.delivery_year is not None
                else _als_jahr(order.get("delivery_year")) or bisher_jahr
                or date.today().isocalendar()[0])
        if kw is None:
            # Nur ein Jahr, keine Woche - wie bisher
            update_data["delivery_year"] = jahr
        elif (kw, jahr) == _kw_der_zeile(order, entry_id):
            # Unveraendert mitgeschickt. Eine Bestellung ganz ohne KW haelt die
            # angezeigte Woche fest wie bisher, ohne Versanddatum.
            if bisher_kw is None or bisher_jahr is None:
                update_data["delivery_week"] = kw
                update_data["delivery_year"] = jahr
        else:
            try:
                update_data.update(termine_bei_kw_verschiebung(order, kw, jahr))
            except ValueError:
                raise HTTPException(status_code=422,
                                    detail=f"KW {kw} gibt es im Jahr {jahr} nicht")
    if entry_update.is_repeat_order is not None:
        update_data["is_repeat_order"] = entry_update.is_repeat_order
    if entry_update.anonymous_labels is not None:
        update_data["anonymous_labels"] = entry_update.anonymous_labels
    if entry_update.total_delivered is not None:
        update_data["total_delivered"] = entry_update.total_delivered

    update_data["updated_at"] = datetime.now(timezone.utc).isoformat()

    await db.purchase_orders.update_one({"id": real_entry_id}, {"$set": update_data})

    return {"message": "Production plan entry updated successfully"}


def _resolve_item_index(order: dict, entry_id: str, item_index: int):
    """Löst composite-entry-ID + Item-Index auf den realen Item-Index in der PO auf."""
    _, sid_filter = _split_entry_id(entry_id)
    items = order.get("items", [])
    if sid_filter is not None:
        header_sid = order.get("supplier_id")
        filtered_indices = [i for i, it in enumerate(items) if (it.get("supplier_id") or header_sid) == sid_filter]
        if item_index < 0 or item_index >= len(filtered_indices):
            raise HTTPException(status_code=400, detail="Invalid item index")
        return filtered_indices[item_index]
    if item_index < 0 or item_index >= len(items):
        raise HTTPException(status_code=400, detail="Invalid item index")
    return item_index


def _sync_item_delivered(item: dict) -> int:
    """Rechnet delivered_quantity und ready_for_incoming aus deliveries neu.

    Muss nach jedem CRUD auf deliveries aufgerufen werden, bevor gespeichert wird.
    """
    deliveries = item.get("deliveries") or []
    total = sum(int(d.get("quantity") or 0) for d in deliveries)
    item["delivered_quantity"] = total if total > 0 else None
    item["ready_for_incoming"] = total > 0
    return total


async def _persist_items(db, real_entry_id: str, order: dict, items: list):
    """Speichert die Items zurück und aktualisiert order.total_delivered und ggf. Status."""
    total_delivered = sum(int(it.get("delivered_quantity") or 0) for it in items)
    update_fields = {
        "items": items,
        "total_delivered": total_delivered,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if total_delivered > 0 and order.get("status") == "ordered":
        update_fields["status"] = "delivered"
    await db.purchase_orders.update_one({"id": real_entry_id}, {"$set": update_fields})


@router.put("/production-plan/{entry_id}/items/{item_index}/delivered-quantity")
async def update_delivered_quantity(entry_id: str, item_index: int, data: dict, current_user: User = Depends(get_current_user)):
    """LEGACY: Setzt die gesamte gelieferte Menge auf einen einzelnen Wert.

    Intern wird das im neuen `deliveries`-Array abgebildet: bestehende
    Teillieferungen werden durch EINE Teillieferung mit dem übergebenen Wert
    ersetzt. Datum = heute. Für granulare Steuerung neue Endpoints unter
    `/deliveries` nutzen.
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    delivered_qty = data.get("delivered_quantity")
    if delivered_qty and int(delivered_qty) > 0:
        items[real_index]["deliveries"] = [{
            "id": str(uuid.uuid4()),
            "quantity": int(delivered_qty),
            "delivered_date": datetime.now(timezone.utc).date().isoformat(),
            "notes": None,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "created_by": current_user.id,
        }]
    else:
        items[real_index]["deliveries"] = []
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {
        "message": "Delivered quantity updated",
        "ready_for_incoming": bool(items[real_index].get("ready_for_incoming")),
    }


def _boxen_aus_rumpf(data: dict) -> list:
    """Die Box-Zeilen einer Lieferung aus dem Rumpf (CLAUDE.md 5.5, „Boxen je
    Lieferung“), geprueft ueber `utils/boxen.boxen_pruefen`. Ungueltig gibt
    422 mit dem Feldpfad (``["boxes", 0, "count"]``)."""
    try:
        return boxen_pruefen(data.get("boxes"))
    except BoxenFehler as fehler:
        raise HTTPException(status_code=422,
                            detail=[{"loc": list(fehler.loc), "msg": fehler.msg}])


def _menge_aus_boxen(boxes: list, quantity) -> int:
    """Mit Box-Zeilen ist die Menge der Lieferung **ihre Summe**.

    Eine mitgeschickte Menge muss dazu passen, sonst 422 - der Server rechnet
    die Summe selbst, verwirft aber keine abweichende Angabe stillschweigend.
    Der Dialog zeigt die Summe im schreibgeschuetzten Mengenfeld und schickt
    genau sie mit; eine fehlende Menge (``None``/``""``) ist ebenso richtig.
    """
    summe = boxen_summe(boxes)
    if quantity is None or (isinstance(quantity, str) and not quantity.strip()):
        return summe
    try:
        passt = (not isinstance(quantity, bool)) and float(quantity) == summe
    except (TypeError, ValueError):
        passt = False
    if not passt:
        raise HTTPException(status_code=422, detail=[{
            "loc": ["quantity"],
            "msg": (f"Mit Box-Zeilen ist die Menge ihre Summe ({stueck_text(summe)} Stück); "
                    "die Menge bitte weglassen oder die Summe schicken."),
        }])
    return summe


@router.get("/production-plan/{entry_id}/items/{item_index}/deliveries")
async def list_deliveries(entry_id: str, item_index: int, current_user: User = Depends(get_current_user)):
    """Alle Teillieferungen einer Position auflisten."""
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    real_index = _resolve_item_index(order, entry_id, item_index)
    return {"deliveries": order["items"][real_index].get("deliveries") or []}


@router.post("/production-plan/{entry_id}/items/{item_index}/deliveries")
async def add_delivery(entry_id: str, item_index: int, data: dict, current_user: User = Depends(get_current_user)):
    """Fügt eine neue Teillieferung zu einer Position hinzu.

    Body: {quantity: int, delivered_date: 'YYYY-MM-DD', notes?: str,
    boxes?: [{count: int, per_box: int}]}

    Mit Box-Zeilen (CLAUDE.md 5.5, „Boxen je Lieferung“) ist ``quantity``
    deren Summe; der Server rechnet sie selbst, eine abweichende Menge gibt 422.
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    boxes = _boxen_aus_rumpf(data)
    quantity = _menge_aus_boxen(boxes, data.get("quantity")) if boxes else data.get("quantity")
    delivered_date = data.get("delivered_date")
    if not quantity or int(quantity) <= 0:
        raise HTTPException(status_code=400, detail="quantity muss > 0 sein")
    if not delivered_date:
        raise HTTPException(status_code=400, detail="delivered_date ist erforderlich (YYYY-MM-DD)")

    entry = {
        "id": str(uuid.uuid4()),
        "quantity": int(quantity),
        "delivered_date": str(delivered_date)[:10],
        "notes": data.get("notes"),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "created_by": current_user.id,
    }
    if boxes:
        entry["boxes"] = boxes
    deliveries = items[real_index].get("deliveries") or []
    deliveries.append(entry)
    items[real_index]["deliveries"] = deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung hinzugefügt", "delivery": entry, "deliveries": deliveries}


@router.put("/production-plan/{entry_id}/items/{item_index}/deliveries/{delivery_id}")
async def update_delivery(entry_id: str, item_index: int, delivery_id: str, data: dict, current_user: User = Depends(get_current_user)):
    """Aktualisiert eine bestehende Teillieferung.

    ``boxes`` im Rumpf ersetzt die Box-Zeilen der Lieferung, ``[]`` (oder
    ``null``) loescht sie; ohne den Schluessel bleiben sie stehen. Hat die
    Lieferung danach Box-Zeilen, ist ``quantity`` deren Summe - eine
    abweichende mitgeschickte Menge gibt 422 (CLAUDE.md 5.5).
    """
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    neue_boxen = _boxen_aus_rumpf(data) if "boxes" in data else None
    deliveries = items[real_index].get("deliveries") or []
    for d in deliveries:
        if d.get("id") == delivery_id:
            if neue_boxen is not None:
                if neue_boxen:
                    d["boxes"] = neue_boxen
                else:
                    d.pop("boxes", None)
            if d.get("boxes"):
                d["quantity"] = _menge_aus_boxen(d["boxes"], data.get("quantity"))
            elif "quantity" in data and data["quantity"] is not None:
                q = int(data["quantity"])
                if q <= 0:
                    raise HTTPException(status_code=400, detail="quantity muss > 0 sein")
                d["quantity"] = q
            if "delivered_date" in data and data["delivered_date"]:
                d["delivered_date"] = str(data["delivered_date"])[:10]
            if "notes" in data:
                d["notes"] = data["notes"]
            d["updated_at"] = datetime.now(timezone.utc).isoformat()
            d["updated_by"] = current_user.id
            break
    else:
        raise HTTPException(status_code=404, detail="Teillieferung nicht gefunden")

    items[real_index]["deliveries"] = deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung aktualisiert", "deliveries": deliveries}


@router.delete("/production-plan/{entry_id}/items/{item_index}/deliveries/{delivery_id}")
async def delete_delivery(entry_id: str, item_index: int, delivery_id: str, current_user: User = Depends(get_current_user)):
    """Löscht eine Teillieferung."""
    db = get_db()
    real_entry_id, _ = _split_entry_id(entry_id)
    order = await db.purchase_orders.find_one({"id": real_entry_id})
    if not order:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    items = order.get("items", [])
    real_index = _resolve_item_index(order, entry_id, item_index)

    deliveries = items[real_index].get("deliveries") or []
    new_deliveries = [d for d in deliveries if d.get("id") != delivery_id]
    if len(new_deliveries) == len(deliveries):
        raise HTTPException(status_code=404, detail="Teillieferung nicht gefunden")
    items[real_index]["deliveries"] = new_deliveries
    _sync_item_delivered(items[real_index])
    await _persist_items(db, real_entry_id, order, items)
    return {"message": "Teillieferung gelöscht", "deliveries": new_deliveries}
