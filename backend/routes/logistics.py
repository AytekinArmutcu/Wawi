"""
Logistics Routes - Packliste, Angemeldete Fracht, Lieferschein, Transport

Business logic lives in `services/logistics_service.py`. This module keeps
only thin HTTP wrappers plus tightly-coupled route-level helpers.
"""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, Body, Response
from typing import List, Optional
from datetime import datetime, timezone
import logging
import uuid
import os
from pymongo import ReturnDocument

from utils.format import kunden_anzeige
from utils.uploads import (
    FREIGHT_DOC_DIR, datei_entfernen, lese_begrenzt, pfad_im_verzeichnis, pruefe_upload,
)
from .helpers import maskiere_webhook

from models import (
    User,
    TransportProvider, TransportProviderCreate,
    PackingItem, PackingItemCreate, PackingItemUpdate,
    RegisteredFreight, RegisteredFreightCreate, RegisteredFreightUpdate,
    FreightDocument,
    DeliveryNote, DeliveryNoteCreate, DeliveryNoteUpdate, DeliveryNoteItem
)
from .helpers import (
    loeschen,
    kunden as kundenhilfe,
    as_ids, optional_id,
    get_db, get_current_user, get_transport_webhook_url,
    find_confirmation_for_order, ab_zur_bestellposition, nutzer_label, mit_namen,
    quelle_der_bestellposition,
    STANDARD_LISTE, alle_dokumente, jahr_filter, such_filter, uebersicht,
    uebersicht_filter,
    ab_position_zur_verpackung, ab_zur_verpackung, belegfracht, inline_pdf,
    lade_abs_zur_verpackung, lade_bestellpositionen, laufzettel_zu_beleg,
    laufzettel_der_position, laufzettel_der_positionen,
    load_templates_for_items, rechnungsangaben, kundenreferenz,
)
from services.logistics_service import (
    ALWAYS_INHERITED,  # noqa: F401 -- kept for backwards-compat imports
    absender_aus_firmendaten,
    auto_create_delivery_note,
    boxen_der_positionen,
    lieferschein_zuordnung,
    cancel_lager_plan,
    correct_stock_quantity,
    enrich_packing_items_with_shipping_info,
    handover_planned_lager_picks,
    generate_delivery_note_number as _generate_delivery_note_number,
    get_internal_warehouse_stock as _get_internal_warehouse_stock,
    ensure_warehouse_customer as _ensure_warehouse_customer,
    perform_lager_pick,
    process_scheduled_sends,
    split_off_quantity,
)

router = APIRouter()

logger = logging.getLogger(__name__)

UPLOAD_DIR = FREIGHT_DOC_DIR
os.makedirs(UPLOAD_DIR, exist_ok=True)


# Backwards-compatible aliases (some other modules or tests still import these)
_enrich_packing_items_with_shipping_info = enrich_packing_items_with_shipping_info
_auto_create_delivery_note = auto_create_delivery_note



# ============================================================================
# TRANSPORT PROVIDERS (kept)
# ============================================================================

@router.post("/transport-providers", response_model=TransportProvider)
async def create_transport_provider(data: TransportProviderCreate, current_user: User = Depends(get_current_user)):
    db = get_db()
    provider = TransportProvider(**data.dict())
    await db.transport_providers.insert_one(provider.dict())
    return provider


@router.get("/transport-providers", response_model=List[TransportProvider])
async def get_transport_providers(current_user: User = Depends(get_current_user)):
    db = get_db()
    providers = await db.transport_providers.find({"is_active": True}, {"_id": 0}).to_list(1000)
    return [TransportProvider(**p) for p in providers]


# ============================================================================
# TRANSPORT CALCULATIONS (webhook - kept)
# ============================================================================

@router.post("/transport-calculations/webhook")
async def calculate_transport_webhook(data: dict, current_user: User = Depends(get_current_user)):
    """Transportkalkulation an den Make.com-Webhook weiterreichen.

    Fehler des externen Dienstes werden als 502 gemeldet, nicht mit dessen
    eigenem Statuscode: abgelehnt hat der Upstream, nicht diese API. Ein
    durchgereichter 401/403 von Make.com sähe sonst wie ein Auth-Problem der
    Wawi aus.
    """
    import httpx

    webhook_url = get_transport_webhook_url()
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(webhook_url, json=data)
    except httpx.TimeoutException as exc:
        logger.warning("Transport-Webhook Timeout (%s): %s", maskiere_webhook(webhook_url), exc)
        raise HTTPException(
            status_code=502,
            detail="Der Transportrechner-Dienst (Make.com) hat nicht innerhalb von 30 s geantwortet.",
        )
    except httpx.HTTPError as exc:
        logger.warning("Transport-Webhook nicht erreichbar (%s): %s", maskiere_webhook(webhook_url), exc)
        raise HTTPException(
            status_code=502,
            detail=f"Transportrechner-Dienst nicht erreichbar ({type(exc).__name__}).",
        )

    if response.status_code != 200:
        # Nicht die Antwort selbst (AUDIT.md #113): sie kann Anschriften und
        # Namen aus der Anfrage zurueckspielen, und das Log hat keine Frist.
        logger.warning(
            "Transport-Webhook antwortete mit HTTP %s (%s Zeichen)",
            response.status_code, len(response.text or ""),
        )
        raise HTTPException(
            status_code=502,
            detail=f"Der Transportrechner-Dienst antwortete mit HTTP {response.status_code}.",
        )

    try:
        return response.json()
    except ValueError:
        # Bei inaktivem Make.com-Szenario kommt HTTP 200 mit dem Text "Accepted"
        # Der Body geht an den Client - gekuerzt (AUDIT.md #46). Bei einem
        # inaktiven Make.com-Szenario steht dort "Accepted", bei einem Fehler
        # aber auch mal eine ganze Fehlerseite des Anbieters.
        logger.warning("Transport-Webhook lieferte kein JSON (%s Zeichen)", len(response.text or ""))
        return {"raw_response": response.text[:200]}


# ============================================================================
# PACKLISTE (Packing Items)
# ============================================================================

@router.get("/packing-items")
async def get_packing_items(
    antwort: Response,
    status: Optional[str] = None,
    for_packlist: bool = False,
    skip: int = 0,
    limit: int = STANDARD_LISTE,
    current_user: User = Depends(get_current_user),
):
    """Packing-Items auflisten.

    `for_packlist=true` liefert die Sicht der Packliste und blendet zwei Arten
    von Positionen aus, die dort nichts verloren haben:

    - **Lagerware** (Kunde = systemweiter Lager-Kunde). Sie wird im Tab
      Lagerbestand verwaltet und verlässt ihn über „An Kunde versenden".
    - **Erledigte Positionen ohne offene Menge** (`quantity_production <= 0`),
      wie sie entstehen, wenn die komplette Menge ins Lager, ins Musterlager
      oder als Teilbestellung abgespalten wurde. Der Datensatz bleibt bestehen:
      `send_to_logistics` erkennt an ihm, dass die Bestellposition bereits an
      die Logistik ging, und würde sie sonst erneut in voller Menge anlegen.

    Gefiltert wird in der Query, damit die Seitengrenze für die tatsächlich
    sichtbaren Positionen gilt.

    Je Position additiv `boxes` und `box_count`: die Box-Zeilen der
    Lieferungen aus dem Produktionsplan, nur an der ursprünglichen Position
    (`logistics_service.boxen_der_positionen`, CLAUDE.md 5.5).

    Dazu `has_running_sheet`: ob es zur Position einen Laufzettel gibt, beim
    Lesen abgeleitet (`helpers.laufzettel_der_positionen`, CLAUDE.md 5.13) -
    die Pickliste graut ihren Laufzettel-Knopf sonst aus.
    """
    db = get_db()
    query = {}
    if status:
        query["status"] = status
    if for_packlist:
        query["quantity_production"] = {"$gt": 0}
        warehouse = await _ensure_warehouse_customer(db)
        query["customer_id"] = {"$ne": warehouse["id"]}
    # Kappung nicht mehr stillschweigend (AUDIT.md #41): `X-Truncated` sagt,
    # dass die Pickliste laenger ist als das, was hier ankommt.
    items = await uebersicht(db, "packing_items", query, antwort=antwort,
                             skip=skip, limit=limit)
    items = await _enrich_packing_items_with_shipping_info(items, db)
    boxen = await boxen_der_positionen(db, items)
    laufzettel = await laufzettel_der_positionen(db, items)
    for item in items:
        item.update(boxen.get(item.get("id")) or {"boxes": [], "box_count": 0})
        item["has_running_sheet"] = laufzettel.get(item.get("id"), False)
    return items


#: Felder der Bestellposition, die das Pickliste-PDF liest: Artikelnummer und
#: Produktname als Rueckfall, dazu die drei Beschreibungszeilen Masse,
#: Material mit Staerke, Druck mit Farben und Motiv (CLAUDE.md 7).
PICKLISTE_BESTELLFELDER = (
    "variant_number", "article_name", "width", "length",
    "material", "material_thickness", "print_sides", "color_count", "print_motif",
)


async def _pickliste_kontext(db, items: list) -> dict:
    """Was das Pickliste-PDF ueber die Picklisten-Positionen hinaus braucht.

    Je Position die Bestellposition (`lade_bestellpositionen` ueber
    `purchase_order_id` + `position_number`) und die Box-Zeilen
    (`logistics_service.boxen_der_positionen`: nur an der urspruenglichen
    Position, CLAUDE.md 7 „Pickliste-PDF“). Abgeleitet beim Drucken, an der
    Position wird nichts gespeichert. Dazu das Datum nach deutscher Zeit.
    """
    from utils.liefertermine import deutsche_zeit

    bestellungen = await lade_bestellpositionen(db, items, felder=PICKLISTE_BESTELLFELDER)
    return {
        "bestellpositionen": {
            pi["id"]: (bestellungen.get(pi.get("purchase_order_id")) or {}).get(pi.get("position_number"))
            for pi in items if pi.get("id")
        },
        "boxen": await boxen_der_positionen(db, items),
        "datum": deutsche_zeit(datetime.now(timezone.utc)),
    }


@router.get("/packing-items/pdf/export")
async def export_packing_list_pdf(current_user: User = Depends(get_current_user)):
    """Pickliste als PDF (CLAUDE.md 7 „Pickliste-PDF“): Vorlage
    `services/templates/packing_list.py`, gebaut von
    `PDFService.generate_picklist_html`; hier nur Auswahl und Kontext."""
    from services import pdf_service

    db = get_db()
    # **Vollstaendig** (AUDIT.md #41): eine gedruckte Pickliste, der die
    # letzten Positionen fehlen, schickt jemanden mit halber Ware los.
    items = await alle_dokumente(
        db, "packing_items",
        {"status": {"$in": ["offen", "in_verpackung", "fertig"]}},
        zweck="Die Pickliste")

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
    pdf_service.set_translation_data(await db.product_settings.find_one({}, {"_id": 0}), [])
    kontext = await _pickliste_kontext(db, items)

    html = pdf_service.generate_picklist_html(items, kontext)
    pdf = pdf_service.generate_pdf_bytes(html)
    # `inline` - der Browser zeigt das PDF im neuen Tab an, statt es in den
    # Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    return inline_pdf(pdf, f"Pickliste_{kontext['datum'].strftime('%Y%m%d')}.pdf")


@router.get("/packing-items/{item_id}/running-sheet/pdf")
async def get_packing_item_running_sheet_pdf(item_id: str,
                                             current_user: User = Depends(get_current_user)):
    """Der Laufzettel einer Picklisten-Position als PDF (seit 2026-11-11).

    Ein eigener Abruf im Logistik-Router, nicht `/running-sheets/…/pdf` aus
    `sales.py`: der haengt am Modul `sales`, und wer nur Logistik darf, bekam
    im neuen Tab ein 403 (CLAUDE.md 5.13, je Fachrouter ein Endpunkt).
    Gefunden wird der Laufzettel mit derselben Regel wie das Kennzeichen
    `has_running_sheet` (`helpers.laufzettel_der_position`), gebaut ueber
    denselben Weg wie dort (`laufzettel_pdf_html`), ausgeliefert `inline`.
    """
    from services import pdf_service
    from .helpers.laufzettel_pdf import laufzettel_dateiname, laufzettel_pdf_html

    db = get_db()
    position = await db.packing_items.find_one(
        {"id": item_id}, {"_id": 0, "id": 1, "quote_id": 1, "running_sheet_id": 1})
    if not position:
        raise HTTPException(status_code=404, detail="Position nicht gefunden")
    sheet = await laufzettel_der_position(db, position)
    if not sheet:
        raise HTTPException(status_code=404, detail="Zu dieser Position gibt es keinen Laufzettel.")

    pdf = pdf_service.generate_pdf_bytes(await laufzettel_pdf_html(db, sheet))
    return inline_pdf(pdf, laufzettel_dateiname(sheet))


@router.get("/packing-items/ready-for-freight")
async def get_items_ready_for_freight(current_user: User = Depends(get_current_user)):
    """Get packing items with status 'fertig' - ready for freight registration.
    Enriched with shipping_info from running sheets / customer data."""
    db = get_db()
    items = await db.packing_items.find(
        {"status": "fertig"},
        {"_id": 0}
    ).sort("updated_at", -1).to_list(1000)
    
    items = await _enrich_packing_items_with_shipping_info(items, db)
    return items


@router.get("/packing-items/transport-data/{order_confirmation_id}")
async def get_transport_data_for_confirmation(order_confirmation_id: str, current_user: User = Depends(get_current_user)):
    """Get transport calculator data from the linked order confirmation for freight pre-fill."""
    db = get_db()
    confirmation = await db.order_confirmations.find_one(
        {"id": order_confirmation_id},
        {"_id": 0, "transport_costs": 1, "transport_provider": 1, "transport_calculation_data": 1, "total_amount": 1, "subtotal": 1, "items": 1}
    )
    if not confirmation:
        return {"transport_costs": None, "transport_provider": None, "transport_calculation_data": None, "total_amount": None, "items": []}
    # Extract item weights for freight weight calculation
    item_weights = []
    for item in confirmation.get("items", []):
        item_weights.append({
            "article_id": item.get("article_id"),
            "article_name": item.get("article_name"),
            "quantity": item.get("quantity"),
            "weight_per_1000": item.get("weight_per_1000"),
        })
    return {
        "transport_costs": confirmation.get("transport_costs"),
        "transport_provider": confirmation.get("transport_provider"),
        "transport_calculation_data": confirmation.get("transport_calculation_data"),
        "total_amount": confirmation.get("total_amount"),
        "subtotal": confirmation.get("subtotal"),
        "items": item_weights,
    }


@router.get("/packing-items/{item_id}", response_model=PackingItem)
async def get_packing_item(item_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    item = await db.packing_items.find_one({"id": item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Packing item not found")
    return PackingItem(**item)


@router.post("/packing-items", response_model=PackingItem)
async def create_packing_item(data: PackingItemCreate, current_user: User = Depends(get_current_user)):
    db = get_db()
    item = PackingItem(**data.dict(), created_by=current_user.id)
    await db.packing_items.insert_one(item.dict())
    return item


@router.put("/packing-items/{item_id}", response_model=PackingItem)
async def update_packing_item(item_id: str, data: PackingItemUpdate, current_user: User = Depends(get_current_user)):
    db = get_db()
    # **Lagerware** wechselt den Status nur ueber ihre Aktionen (AUDIT.md #78):
    # Auslagern, Korrektur, Planung aufheben. Per `PUT` verschwand sie mit
    # `"versendet"` ohne Bewegung aus dem Bestand (`STOCK_STATUSES` zaehlt
    # `versendet` nicht), und `"offen"` holte laengst versendete Ware zurueck.
    # Dasselbe gilt fuer eine fuer eine geplante Auslagerung reservierte
    # Position. Die Pickliste schickt den Status beim Speichern unveraendert
    # mit - das bleibt erlaubt. Kundenpositionen bleiben, wie sie waren.
    if data.status is not None:
        vorher = await db.packing_items.find_one(
            {"id": item_id}, {"_id": 0, "status": 1, "customer_id": 1, "planned_customer_id": 1})
        if vorher is None:
            raise HTTPException(status_code=404, detail="Packing item not found")
        if data.status != vorher.get("status"):
            lager = await _ensure_warehouse_customer(db)
            if vorher.get("planned_customer_id") or (
                    lager and vorher.get("customer_id") == lager["id"]):
                raise HTTPException(
                    status_code=409,
                    detail=("Lagerware wechselt den Status nur ueber Auslagern, Korrektur oder "
                            "Planung aufheben - nicht ueber das Bearbeiten."),
                )
    update_data = {k: v for k, v in data.dict().items() if v is not None}
    update_data["updated_at"] = datetime.now(timezone.utc)
    result = await db.packing_items.update_one({"id": item_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Packing item not found")
    item = await db.packing_items.find_one({"id": item_id}, {"_id": 0})
    return PackingItem(**item)


@router.delete("/packing-items/{item_id}")
async def delete_packing_item(item_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    result = await db.packing_items.delete_one({"id": item_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Packing item not found")
    return {"message": "Deleted"}


@router.post("/packing-items/from-order/{order_id}")
async def create_packing_items_from_order(order_id: str, current_user: User = Depends(get_current_user)):
    """Create packing items from a purchase order (AB/Bestellung)"""
    db = get_db()
    order = await db.purchase_orders.find_one({"id": order_id}, {"_id": 0})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Get order confirmation — über die Bestellung, sonst über das Angebot:
    # eine direkt aus dem Angebot erzeugte AB trägt keine `purchase_order_id`
    # und bliebe sonst unsichtbar (`helpers/confirmations.py`). Je Position
    # (unten): in einer Sammelbestellung hat jedes Angebot seine eigene AB
    # (seit 2026-11-26, `ab_zur_bestellposition`).
    ab_cache: dict = {}
    # Kunde, Angebot und Laufzettel **je Position** - in einer
    # Sammelbestellung die ihrer Quelle (seit 2026-11-26, CLAUDE.md 5.1c).
    quellen_cache: dict = {}
    laufzettel: dict = {}
    kunden: dict = {}

    created = []
    for item in order.get("items", []):
        # Check if already exists
        existing = await db.packing_items.find_one({
            "purchase_order_id": order_id,
            "position_number": item.get("position_number")
        }, {"_id": 0})
        if existing:
            continue

        confirmation = await ab_zur_bestellposition(db, order, item, ab_cache)
        herkunft = await quelle_der_bestellposition(db, order, item, quellen_cache)
        quote_id = herkunft["quote_id"]
        if quote_id not in laufzettel:
            laufzettel[quote_id] = (await db.running_sheets.find_one(
                {"quote_id": quote_id}, {"_id": 0}) if quote_id else None)
        running_sheet = laufzettel[quote_id]
        kunde_id = herkunft["customer_id"]
        if kunde_id not in kunden:
            kunden[kunde_id] = (await db.customers.find_one({"id": kunde_id}, {"_id": 0})
                                if kunde_id else None)
        customer = kunden[kunde_id]
        packing = PackingItem(
            purchase_order_id=order_id,
            order_number=order.get("order_number"),
            order_confirmation_id=confirmation.get("id") if confirmation else None,
            confirmation_number=confirmation.get("confirmation_number") if confirmation else None,
            running_sheet_id=running_sheet.get("id") if running_sheet else None,
            quote_id=quote_id,
            customer_id=kunde_id,
            customer_number=customer.get("customer_number") if customer else None,
            customer_name=herkunft["customer_name"],
            article_id=item.get("article_id"),
            article_name=item.get("article_name"),
            variant_id=item.get("variant_id"),
            variant_number=item.get("variant_number"),
            position_number=item.get("position_number"),
            width=item.get("width"),
            length=item.get("length"),
            quantity_production=item.get("quantity", 0),
            delivery_week_ab=order.get("delivery_week"),
            delivery_year_ab=order.get("delivery_year"),
            delivery_week_customer=running_sheet.get("calendar_week_request") if running_sheet else None,
            created_by=current_user.id
        )
        await db.packing_items.insert_one(packing.dict())
        created.append(packing)

    return {"message": f"{len(created)} Positionen erstellt", "count": len(created)}


@router.post("/packing-items/group-freight")
async def group_freight(item_ids: List[str], current_user: User = Depends(get_current_user)):
    """Group multiple packing items into one freight group (same customer only)"""
    db = get_db()
    items = await db.packing_items.find({"id": {"$in": item_ids}}, {"_id": 0, "customer_id": 1}).to_list(None)
    customer_ids = set(i.get("customer_id") for i in items if i.get("customer_id"))
    if len(customer_ids) > 1:
        raise HTTPException(status_code=400, detail="Frachtgruppe kann nur aus Positionen desselben Kunden erstellt werden")
    group_id = str(uuid.uuid4())
    result = await db.packing_items.update_many(
        {"id": {"$in": item_ids}},
        {"$set": {"freight_group_id": group_id, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"message": f"{result.modified_count} Positionen gruppiert", "freight_group_id": group_id}


@router.post("/packing-items/ungroup-freight")
async def ungroup_freight(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Remove freight_group_id from all items in a group."""
    db = get_db()
    group_id = optional_id(data.get("freight_group_id"), "freight_group_id")
    if not group_id:
        raise HTTPException(status_code=400, detail="freight_group_id required")
    result = await db.packing_items.update_many(
        {"freight_group_id": group_id},
        {"$set": {"freight_group_id": None, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"message": f"{result.modified_count} Positionen entgruppiert"}


@router.put("/packing-items/{item_id}/toggle-urgent")
async def toggle_packing_item_urgent(item_id: str, current_user: User = Depends(get_current_user)):
    """Toggle urgent flag on a packing item."""
    db = get_db()
    item = await db.packing_items.find_one({"id": item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Packing item not found")
    
    new_urgent = not item.get("is_urgent", False)
    await db.packing_items.update_one(
        {"id": item_id},
        {"$set": {"is_urgent": new_urgent, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"success": True, "is_urgent": new_urgent}


@router.post("/packing-items/toggle-urgent-group")
async def toggle_packing_group_urgent(data: dict, current_user: User = Depends(get_current_user)):
    """Toggle urgent flag for all items in a freight group."""
    db = get_db()
    group_id = optional_id(data.get("freight_group_id"), "freight_group_id")
    is_urgent = bool(data.get("is_urgent", True))
    if not group_id:
        raise HTTPException(status_code=400, detail="freight_group_id required")
    
    result = await db.packing_items.update_many(
        {"freight_group_id": group_id},
        {"$set": {"is_urgent": is_urgent, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"success": True, "updated_count": result.modified_count, "is_urgent": is_urgent}


@router.put("/packing-items/{item_id}/toggle-anonymous")
async def toggle_packing_item_anonymous(item_id: str, current_user: User = Depends(get_current_user)):
    """Toggle anonymous flag on a packing item."""
    db = get_db()
    item = await db.packing_items.find_one({"id": item_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Packing item not found")
    new_val = not item.get("is_anonymous", False)
    await db.packing_items.update_one(
        {"id": item_id},
        {"$set": {"is_anonymous": new_val, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"success": True, "is_anonymous": new_val}


@router.post("/packing-items/toggle-anonymous-group")
async def toggle_packing_group_anonymous(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Toggle anonymous flag for all items in a freight group."""
    db = get_db()
    group_id = optional_id(data.get("freight_group_id"), "freight_group_id")
    is_anonymous = bool(data.get("is_anonymous", True))
    if not group_id:
        raise HTTPException(status_code=400, detail="freight_group_id required")
    result = await db.packing_items.update_many(
        {"freight_group_id": group_id},
        {"$set": {"is_anonymous": is_anonymous, "updated_at": datetime.now(timezone.utc)}}
    )
    return {"success": True, "updated_count": result.modified_count, "is_anonymous": is_anonymous}



@router.post("/packing-items/send-to-warehouse")
async def send_to_warehouse(data: dict, current_user: User = Depends(get_current_user)):
    """Send packing items to Verpackung (Lager). Changes status to 'in_verpackung'.

    Body:
        { "packing_item_ids": [str] }

    Sendet die **komplette** offene Menge der Positionen. Teilmengen laufen nicht
    hierüber, sondern über die eigenen Aktionen in der Packliste:

    - `POST /api/packing-items/split-off` (`target="teilbestellung"`) – Teilmenge
      an die Verpackung, Rest bleibt beim Kunden in der Packliste
    - `POST /api/packing-items/split-off` (`target="lager"`) – Teilmenge als
      Lagerware in den Lagerbestand
    - `POST /api/samples/from-packing-item` – Teilmenge ins Musterlager

    Also sends all items in the same freight group if any grouped item is included.
    """
    db = get_db()
    item_ids = as_ids(data.get("packing_item_ids"), "packing_item_ids")
    if not item_ids:
        raise HTTPException(status_code=400, detail="Keine Positionen angegeben")

    # Also include all items from the same freight groups
    items = await db.packing_items.find(
        {"id": {"$in": item_ids}}, {"_id": 0, "freight_group_id": 1, "id": 1}
    ).to_list(1000)

    all_ids = set(item_ids)
    group_ids = {i["freight_group_id"] for i in items if i.get("freight_group_id")}

    if group_ids:
        group_items = await db.packing_items.find(
            {"freight_group_id": {"$in": list(group_ids)}, "status": "offen"},
            {"_id": 0, "id": 1}
        ).to_list(1000)
        all_ids.update(i["id"] for i in group_items)

    now = datetime.now(timezone.utc)
    update_fields = {"status": "in_verpackung", "updated_at": now}

    # Grouped items are always palettes
    if group_ids:
        await db.packing_items.update_many(
            {"freight_group_id": {"$in": list(group_ids)}, "status": "offen"},
            {"$set": {**update_fields, "pack_type": "palette"}}
        )
        # Update remaining ungrouped items (if any)
        ungrouped_ids = all_ids - {i["id"] for i in group_items}
        if ungrouped_ids:
            await db.packing_items.update_many(
                {"id": {"$in": list(ungrouped_ids)}, "status": "offen"},
                {"$set": update_fields}
            )
        updated_count = len(all_ids)
    else:
        result = await db.packing_items.update_many(
            {"id": {"$in": list(all_ids)}, "status": "offen"},
            {"$set": update_fields}
        )
        updated_count = result.modified_count

    return {
        "success": True,
        "updated_count": updated_count,
        "message": f"{updated_count} Position(en) an Kommissionierung gesendet",
    }


@router.post("/packing-items/split-off")
async def split_off_packing_item(data: dict, current_user: User = Depends(get_current_user)):
    """Spaltet eine Teilmenge von einer Packlisten-Position ab.

    Body:
        {
          "packing_item_id": str,
          "quantity": int,
          "target": "lager" | "teilbestellung",
          "note": str                              # optional
        }

    Das Original bleibt bestehen und behält den Rest; die angegebene Menge wird
    als neue Position abgespalten — bei `lager` beim Lager-Kunden im Status
    `offen` (taucht damit im Lagerbestand auf), bei `teilbestellung` beim selben
    Kunden im Status `in_verpackung`.
    """
    return await split_off_quantity(
        get_db(),
        packing_item_id=(data.get("packing_item_id") or "").strip(),
        quantity=data.get("quantity"),
        target=(data.get("target") or "").strip(),
        note=(data.get("note") or "").strip() or None,
        user_label=nutzer_label(current_user),
        user_id=current_user.id,
    )


@router.post("/packing-items/schedule-send")
async def schedule_send_to_warehouse(data: dict, current_user: User = Depends(get_current_user)):
    """Plant das Senden an die Verpackung zu einem bestimmten Zeitpunkt.

    Body: { "packing_item_ids": [str], "scheduled_at": "2026-02-18T08:00:00Z" }
    Bei gruppierten Items werden alle Items der Fracht-Gruppe gemeinsam geplant.
    """
    db = get_db()
    item_ids = as_ids(data.get("packing_item_ids"), "packing_item_ids")
    scheduled_at = data.get("scheduled_at")
    if not item_ids:
        raise HTTPException(status_code=400, detail="Keine Positionen angegeben")
    if not scheduled_at:
        raise HTTPException(status_code=400, detail="Zeitpunkt fehlt")
    try:
        if isinstance(scheduled_at, str):
            scheduled_at_dt = datetime.fromisoformat(scheduled_at.replace("Z", "+00:00"))
        else:
            scheduled_at_dt = scheduled_at
        if scheduled_at_dt.tzinfo is None:
            scheduled_at_dt = scheduled_at_dt.replace(tzinfo=timezone.utc)
    except (ValueError, TypeError) as e:
        raise HTTPException(status_code=400, detail=f"Ungültiges Datumsformat: {e}")

    now = datetime.now(timezone.utc)
    if scheduled_at_dt <= now:
        raise HTTPException(status_code=400, detail="Geplanter Zeitpunkt muss in der Zukunft liegen")

    # Determine final id set (include freight-group siblings)
    items = await db.packing_items.find(
        {"id": {"$in": item_ids}, "status": "offen"},
        {"_id": 0, "id": 1, "freight_group_id": 1},
    ).to_list(1000)
    all_ids = {i["id"] for i in items}
    group_ids = {i["freight_group_id"] for i in items if i.get("freight_group_id")}
    if group_ids:
        siblings = await db.packing_items.find(
            {"freight_group_id": {"$in": list(group_ids)}, "status": "offen"},
            {"_id": 0, "id": 1},
        ).to_list(1000)
        all_ids.update(s["id"] for s in siblings)

    result = await db.packing_items.update_many(
        {"id": {"$in": list(all_ids)}, "status": "offen"},
        {"$set": {"scheduled_send_at": scheduled_at_dt, "updated_at": now}},
    )
    return {
        "success": True,
        "updated_count": result.modified_count,
        "scheduled_at": scheduled_at_dt.isoformat(),
        "message": f"{result.modified_count} Position(en) für {scheduled_at_dt.strftime('%d.%m.%Y %H:%M')} geplant",
    }


@router.post("/packing-items/cancel-schedule")
async def cancel_schedule(data: dict, current_user: User = Depends(get_current_user)):
    """Hebt die geplante Sendung an die Verpackung wieder auf."""
    db = get_db()
    item_ids = as_ids(data.get("packing_item_ids"), "packing_item_ids")
    if not item_ids:
        raise HTTPException(status_code=400, detail="Keine Positionen angegeben")

    # Include grouped siblings
    items = await db.packing_items.find(
        {"id": {"$in": item_ids}}, {"_id": 0, "id": 1, "freight_group_id": 1},
    ).to_list(1000)
    all_ids = {i["id"] for i in items}
    group_ids = {i["freight_group_id"] for i in items if i.get("freight_group_id")}
    if group_ids:
        siblings = await db.packing_items.find(
            {"freight_group_id": {"$in": list(group_ids)}}, {"_id": 0, "id": 1},
        ).to_list(1000)
        all_ids.update(s["id"] for s in siblings)

    result = await db.packing_items.update_many(
        {"id": {"$in": list(all_ids)}},
        {"$unset": {"scheduled_send_at": ""}, "$set": {"updated_at": datetime.now(timezone.utc)}},
    )
    return {
        "success": True,
        "updated_count": result.modified_count,
        "message": f"Planung für {result.modified_count} Position(en) aufgehoben",
    }


@router.post("/packing-items/return-to-packlist")
async def return_to_packlist(data: dict, current_user: User = Depends(get_current_user)):
    """Holt versehentlich versendete/freigegebene Items zurück in die Packliste
    (Status -> 'offen'). Erlaubte Quell-Status: 'in_verpackung' und 'fertig'.
    Frachtgruppen-Zuordnung und etwaige geplante Sendungen werden mit zurückgesetzt.
    An jedes betroffene Item wird eine Audit-Notiz in `warehouse_notes` angehängt.
    """
    db = get_db()
    item_ids = as_ids(data.get("packing_item_ids"), "packing_item_ids")
    if not item_ids:
        raise HTTPException(status_code=400, detail="Keine Positionen angegeben")

    now = datetime.now(timezone.utc)
    # Lokale Zeit ist auf Backend nicht zuverlässig — wir loggen UTC mit "Z"-Marker
    ts_label = now.strftime("%d.%m.%Y %H:%M UTC")
    user_label = nutzer_label(current_user)

    # Hole die aktuellen Status-Werte, damit wir den Quell-Status in die Audit-Notiz aufnehmen können.
    existing = await db.packing_items.find(
        {"id": {"$in": item_ids}, "status": {"$in": ["in_verpackung", "fertig"]}},
        {"_id": 0, "id": 1, "status": 1, "warehouse_notes": 1},
    ).to_list(1000)

    status_label_map = {"in_verpackung": "Kommissionierung", "fertig": "Fertig"}
    updated_count = 0
    for itm in existing:
        src_label = status_label_map.get(itm["status"], itm["status"])
        audit_line = f"[{ts_label}] Zurück in Pickliste aus „{src_label}\" durch {user_label}"
        existing_notes = (itm.get("warehouse_notes") or "").rstrip()
        new_notes = f"{existing_notes}\n{audit_line}" if existing_notes else audit_line

        res = await db.packing_items.update_one(
            {"id": itm["id"], "status": {"$in": ["in_verpackung", "fertig"]}},
            {
                "$set": {
                    "status": "offen",
                    "warehouse_notes": new_notes,
                    "updated_at": now,
                },
                "$unset": {"freight_group_id": "", "scheduled_send_at": ""},
            },
        )
        updated_count += res.modified_count

    return {
        "success": True,
        "updated_count": updated_count,
        "message": f"{updated_count} Position(en) zurück in der Pickliste",
    }


@router.post("/packing-items/run-scheduled")
async def run_scheduled_sends(current_user: User = Depends(get_current_user)):
    """Verarbeitet alle fälligen geplanten Sendungen (manueller Trigger /
    optional vom Background-Worker aufrufbar)."""
    return await _process_scheduled_sends_internal()


async def _process_scheduled_sends_internal():
    """Backwards-compatible wrapper for the background worker in server.py.

    Zwei Durchgänge in fester Reihenfolge: erst die Übergabe geplanter
    Lager-Auslagerungen an die Packliste (T−`PLANNED_HANDOVER_LEAD_DAYS`),
    dann der Status-Flip fälliger Positionen auf `in_verpackung` (T).
    """
    db = get_db()
    handover = await handover_planned_lager_picks(db)
    sends = await process_scheduled_sends(db)
    return {**sends, **handover}


# ============================================================================
# ANGEMELDETE FRACHT (Registered Freight)
# ============================================================================

@router.get("/registered-freight", response_model=List[RegisteredFreight])
async def get_registered_freight(antwort: Response, status: Optional[str] = None,
                                 skip: int = 0, limit: int = STANDARD_LISTE,
                                 current_user: User = Depends(get_current_user)):
    """Angemeldete Fracht - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    query = {}
    if status:
        query["status"] = status
    items = await uebersicht(db, "registered_freight", query, antwort=antwort,
                             skip=skip, limit=limit)
    return [RegisteredFreight(**i) for i in items]


@router.get("/registered-freight/{freight_id}", response_model=RegisteredFreight)
async def get_registered_freight_by_id(freight_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    item = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not item:
        raise HTTPException(status_code=404, detail="Freight not found")
    return RegisteredFreight(**item)


#: Was eine Fracht an der Verpackungsposition aendert - und beim Rueckbau
#: wiederhergestellt wird.
_FRACHT_FELDER = ("status", "delivery_note_id", "delivery_note_requested")


async def _positionen_fuer_fracht_reservieren(db, ids) -> dict:
    """Die Positionen einer neuen Fracht auf `versendet` setzen - **nur**, wenn
    sie es noch nicht sind (AUDIT.md #64).

    Vorher setzte ein `update_many` ohne Statusfilter die Positionen, egal ob
    sie schon mit einer anderen Fracht unterwegs waren. Dieselbe Ware liess
    sich in eine zweite Fracht packen und bekam einen zweiten Lieferschein.

    Je Position einzeln und bedingt: bei einem Konflikt - auch mit einem
    gleichzeitigen Aufruf, etwa einem Doppelklick - werden die schon
    reservierten zurueckgegeben, und keine Fracht entsteht. Gibt je Position
    den Stand vorher zurueck, damit ein spaeterer Fehler zurueckbauen kann.
    """
    vorher = {}
    jetzt = datetime.now(timezone.utc)
    for pid in dict.fromkeys(ids):          # doppelte IDs nur einmal
        alt = await db.packing_items.find_one_and_update(
            {"id": pid, "status": {"$ne": "versendet"}},
            {"$set": {"status": "versendet", "updated_at": jetzt}},
            projection={"_id": 0, **{f: 1 for f in _FRACHT_FELDER}},
            return_document=ReturnDocument.BEFORE,
        )
        if alt is None:
            await _positionen_zuruecksetzen(db, vorher)
            gefunden = await db.packing_items.find_one(
                {"id": pid}, {"_id": 0, "article_name": 1, "delivery_note_id": 1})
            if not gefunden:
                raise HTTPException(status_code=409, detail=(
                    "Eine Position der Fracht gibt es nicht mehr - bitte die "
                    "Kommissionierung neu laden."))
            raise HTTPException(status_code=409, detail=(
                f"„{gefunden.get('article_name') or 'Position'}“ ist bereits "
                f"versendet und steht in einer anderen Fracht. Dieselbe Ware "
                f"wird nicht zweimal angemeldet."))
        vorher[pid] = {f: alt.get(f) for f in _FRACHT_FELDER}
    return vorher


async def _positionen_zuruecksetzen(db, vorher: dict) -> None:
    """Rueckbau: Status und Lieferschein-Verweis wie vor der Reservierung."""
    for pid, felder in vorher.items():
        await db.packing_items.update_one(
            {"id": pid, "status": "versendet"},
            {"$set": {**felder, "updated_at": datetime.now(timezone.utc)}},
        )


@router.post("/registered-freight", response_model=RegisteredFreight)
async def create_registered_freight(data: RegisteredFreightCreate, current_user: User = Depends(get_current_user)):
    db = get_db()
    freight = RegisteredFreight(**data.dict(), created_by=current_user.id)
    # Ware mehrerer Kunden: keine Sperre, ein Hinweis (Entscheidung des
    # Betreibers, 2026-11-26, CLAUDE.md 5.1c).
    freight.mixed_customers = await _gemischte_kunden(
        db, data.packing_item_ids or [], data.customer_id)

    # Erst die Positionen bedingt reservieren (AUDIT.md #64). Scheitert danach
    # Lieferschein oder Fracht, geht alles zurueck - vorher standen die
    # Positionen dann auf `versendet`, ohne dass es eine Fracht gab, und waren
    # aus der Pickliste verschwunden.
    vorher = await _positionen_fuer_fracht_reservieren(db, data.packing_item_ids or [])
    delivery_note_id = None
    try:
        # --- Auto-create delivery note from freight + packing items ---
        skip_auto = getattr(data, 'skip_auto_delivery_note', False)
        if not skip_auto:
            delivery_note_id = await _auto_create_delivery_note(db, freight, data.packing_item_ids, current_user, data)
            if delivery_note_id:
                freight.delivery_note_id = delivery_note_id

        await db.registered_freight.insert_one(freight.dict())
    except Exception:
        logger.exception("Frachtanmeldung gescheitert - Positionen werden zurueckgesetzt")
        await _positionen_zuruecksetzen(db, vorher)
        if delivery_note_id:
            # Ein Lieferschein ohne Fracht behauptete einen Versand, den es
            # nicht gibt. Die Nummer bleibt als Luecke stehen (CLAUDE.md 5.3).
            await db.delivery_notes.delete_one({"id": delivery_note_id})
        raise

    # Auto-send to warehouse
    await db.registered_freight.update_one(
        {"id": freight.id},
        {"$set": {
            "sent_to_warehouse": True,
            "outgoing_status": "packed",
            "outgoing_status_history": [],
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    freight.sent_to_warehouse = True
    freight.outgoing_status = "packed"

    return freight



async def _gemischte_kunden(db, packing_item_ids, fracht_kunde) -> list | None:
    """Die Kunden einer Fracht, wenn es mehr als einer ist: alle Kunden ihrer
    Positionen und der Kunde der Fracht, als Klartextnamen
    (`utils/format.kunden_anzeige`; der Lager-Kunde zaehlt mit). Ein Kunde -
    ``None``."""
    ids = [i for i in packing_item_ids if isinstance(i, str) and i]
    kunden = {p.get("customer_id") for p in await db.packing_items.find(
        {"id": {"$in": ids}}, {"_id": 0, "customer_id": 1}).to_list(len(ids) or 1)
        if p.get("customer_id")} if ids else set()
    if isinstance(fracht_kunde, str) and fracht_kunde:
        kunden.add(fracht_kunde)
    if len(kunden) <= 1:
        return None
    namen = {k["id"]: kunden_anzeige(k, k["id"]) for k in await db.customers.find(
        {"id": {"$in": sorted(kunden)}},
        {"_id": 0, "id": 1, "company": 1, "first_name": 1, "last_name": 1}).to_list(len(kunden))}
    return sorted(namen.get(k, k) for k in kunden)


@router.put("/registered-freight/{freight_id}", response_model=RegisteredFreight)
async def update_registered_freight(freight_id: str, data: RegisteredFreightUpdate, current_user: User = Depends(get_current_user)):
    db = get_db()
    update_data = {k: v for k, v in data.dict().items() if v is not None}
    update_data["updated_at"] = datetime.now(timezone.utc)
    result = await db.registered_freight.update_one({"id": freight_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Freight not found")
    item = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    return RegisteredFreight(**item)


@router.delete("/registered-freight/{freight_id}")
async def delete_registered_freight(freight_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    # Mit der Fracht gehen ihre Dokumente (AUDIT.md #84). Vorher verschwand nur
    # der Datensatz samt Dateiliste; Palettenscheine und Lieferscheine mit
    # Namen und Unterschriften blieben ohne Verweis im Upload-Volume liegen -
    # nicht mehr auffindbar, nicht loeschbar, nicht in der Auskunft, aber in
    # jeder Sicherung. Erst der Datensatz, dann die Dateien: scheitert eine
    # Datei, bleibt sie liegen (Aufraeumskript), aber nie ein Verweis ins Leere.
    freight = await db.registered_freight.find_one_and_delete(
        {"id": freight_id}, projection={"_id": 0, "documents": 1})
    if freight is None:
        raise HTTPException(status_code=404, detail="Freight not found")
    for d in freight.get("documents") or []:
        datei_entfernen(d.get("file_path"), UPLOAD_DIR)
    return {"message": "Deleted"}


@router.post("/registered-freight/{freight_id}/upload-document")
async def upload_freight_document(
    freight_id: str,
    file: UploadFile = File(...),
    doc_type: str = Form("sonstige"),
    current_user: User = Depends(get_current_user)
):
    """Upload a document (Palettenschein, Etikett) for a freight"""
    db = get_db()
    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not freight:
        raise HTTPException(status_code=404, detail="Freight not found")

    # Save file
    file_id = str(uuid.uuid4())
    # Blockweise und mit Abbruch (AUDIT.md #91) - nicht erst alles lesen.
    content = await lese_begrenzt(file, file.filename or "Datei")
    # Endung, Groesse und Inhaltstyp pruefen (AUDIT.md #8).
    ext, _content_type = pruefe_upload(file.filename, content, vorgabe_endung=".pdf")
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(content)

    doc = FreightDocument(
        id=file_id,
        filename=file.filename or f"document{ext}",
        file_path=file_path,
        doc_type=doc_type
    )

    await db.registered_freight.update_one(
        {"id": freight_id},
        {"$push": {"documents": doc.dict()}, "$set": {"updated_at": datetime.now(timezone.utc)}}
    )

    return {"message": "Document uploaded", "document": doc.dict()}


@router.post("/registered-freight/{freight_id}/upload-delivery-note")
async def upload_customer_delivery_note(
    freight_id: str,
    file: UploadFile = File(...),
    doc_type: str = Form("customer_delivery_note"),
    current_user: User = Depends(get_current_user)
):
    """Upload a customer delivery note PDF for a freight (replaces auto-generated one)."""
    db = get_db()
    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not freight:
        raise HTTPException(status_code=404, detail="Freight not found")

    # Erst die neue Datei lesen und pruefen (AUDIT.md #91), dann den alten
    # Lieferschein entfernen. Vorher lief es andersherum: ein abgelehnter
    # Upload hinterliess die Fracht ganz ohne Kunden-Lieferschein.
    content = await lese_begrenzt(file, file.filename or "Datei")
    ext, _content_type = pruefe_upload(file.filename, content, vorgabe_endung=".pdf")

    # Remove any existing customer_delivery_note docs
    existing_docs = freight.get("documents", [])
    for d in existing_docs:
        if d.get("doc_type") == "customer_delivery_note":
            datei_entfernen(d.get("file_path"), UPLOAD_DIR)
    await db.registered_freight.update_one(
        {"id": freight_id},
        {"$pull": {"documents": {"doc_type": "customer_delivery_note"}}}
    )

    # Save new file
    file_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(content)

    doc = FreightDocument(
        id=file_id,
        filename=file.filename or f"lieferschein{ext}",
        file_path=file_path,
        doc_type="customer_delivery_note"
    )

    await db.registered_freight.update_one(
        {"id": freight_id},
        {
            "$push": {"documents": doc.dict()},
            "$set": {"has_customer_delivery_note": True, "updated_at": datetime.now(timezone.utc)}
        }
    )

    return {"message": "Kunden-Lieferschein hochgeladen", "document": doc.dict()}


@router.delete("/registered-freight/{freight_id}/documents/{doc_id}")
async def delete_freight_document(freight_id: str, doc_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not freight:
        raise HTTPException(status_code=404, detail="Freight not found")

    docs = freight.get("documents", [])
    doc_to_delete = next((d for d in docs if d["id"] == doc_id), None)
    if doc_to_delete:
        datei_entfernen(doc_to_delete.get("file_path"), UPLOAD_DIR)

    await db.registered_freight.update_one(
        {"id": freight_id},
        {"$pull": {"documents": {"id": doc_id}}, "$set": {"updated_at": datetime.now(timezone.utc)}}
    )
    return {"message": "Document deleted"}


@router.get("/registered-freight/{freight_id}/documents/{doc_id}/download")
async def download_freight_document(freight_id: str, doc_id: str, current_user: User = Depends(get_current_user)):
    """Download a freight document"""
    from fastapi.responses import FileResponse
    db = get_db()
    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not freight:
        raise HTTPException(status_code=404, detail="Freight not found")
    doc = next((d for d in freight.get("documents", []) if d["id"] == doc_id), None)
    # Nur aus der Ablage (AUDIT.md #110) - der Pfad kommt aus der Datenbank.
    pfad = pfad_im_verzeichnis((doc or {}).get("file_path"), UPLOAD_DIR)
    if not pfad or not os.path.isfile(pfad):
        raise HTTPException(status_code=404, detail="Document not found")
    return FileResponse(
        path=pfad,
        filename=doc["filename"],
        media_type="application/octet-stream"
    )


@router.post("/registered-freight/{freight_id}/send-to-warehouse")
async def send_freight_to_warehouse(freight_id: str, current_user: User = Depends(get_current_user)):
    """Send a registered freight to Warenausgang (warehouse outgoing).
    
    Sets sent_to_warehouse=True and outgoing_status='packed'.
    """
    db = get_db()
    freight = await db.registered_freight.find_one({"id": freight_id}, {"_id": 0})
    if not freight:
        raise HTTPException(status_code=404, detail="Fracht nicht gefunden")
    
    if freight.get("sent_to_warehouse"):
        raise HTTPException(status_code=400, detail="Fracht wurde bereits an Warenausgang gesendet")
    
    now = datetime.now(timezone.utc)
    await db.registered_freight.update_one(
        {"id": freight_id},
        {"$set": {
            "sent_to_warehouse": True,
            "outgoing_status": "packed",
            "outgoing_status_history": [],
            "updated_at": now
        }}
    )
    
    return {"success": True, "message": "Fracht an Warenausgang gesendet"}


# ============================================================================
# LIEFERSCHEIN (Delivery Notes)
# ============================================================================

async def generate_delivery_note_number():
    """Backwards-compatible wrapper — delegates to the service module."""
    return await _generate_delivery_note_number(get_db())


@router.get("/delivery-notes", response_model=List[DeliveryNote])
async def get_delivery_notes(antwort: Response, status: Optional[str] = None,
                             q: str = "", jahr: int = 0,
                             skip: int = 0, limit: int = STANDARD_LISTE,
                             current_user: User = Depends(get_current_user)):
    """Lieferscheine - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    query = uebersicht_filter(
        {"status": status} if status else {},
        such_filter(q, ("delivery_note_number", "customer_name")),
        jahr_filter(jahr, "delivery_note_number"),
    )
    notes = await uebersicht(db, "delivery_notes", query, antwort=antwort,
                             skip=skip, limit=limit)
    # Die Auswahl „Aus Lieferschein“ im Rechnungsformular zeigt den Namen vom
    # Beleg; Altbelege ohne bekommen ihn beim Lesen (seit 2026-11-24, CLAUDE.md 5.10).
    await kundenhilfe.mit_kundennamen(db, notes)
    return [DeliveryNote(**n) for n in notes]


@router.get("/delivery-notes/{note_id}", response_model=DeliveryNote)
async def get_delivery_note(note_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    note = await db.delivery_notes.find_one({"id": note_id}, {"_id": 0})
    if not note:
        raise HTTPException(status_code=404, detail="Delivery note not found")
    return DeliveryNote(**note)


@router.post("/delivery-notes", response_model=DeliveryNote)
async def create_delivery_note(data: DeliveryNoteCreate, current_user: User = Depends(get_current_user)):
    db = get_db()
    number = await generate_delivery_note_number()

    # If creating from order confirmation, pull data
    if data.order_confirmation_id:
        conf = await db.order_confirmations.find_one({"id": data.order_confirmation_id}, {"_id": 0})
        if conf and not data.items:
            data.items = [
                DeliveryNoteItem(
                    position_number=item.get("position_number", i + 1),
                    article_name=item.get("article_name"),
                    variant_number=item.get("variant_number"),
                    quantity=item.get("quantity", 0)
                ) for i, item in enumerate(conf.get("items", []))
            ]
            if not data.customer_name:
                data.customer_name = conf.get("customer_name")
            if not data.customer_id:
                data.customer_id = conf.get("customer_id")

    # Pull sender/recipient from running sheet if available
    if data.running_sheet_id:
        rs = await db.running_sheets.find_one({"id": data.running_sheet_id}, {"_id": 0})
        if rs:
            if not data.recipient_name:
                data.recipient_name = rs.get("customer_name")
            if not data.recipient_address:
                data.recipient_address = rs.get("delivery_address")
            if not data.recipient_country:
                data.recipient_country = rs.get("delivery_country")

    # Absender aus den Firmendaten, wenn das Formular keinen mitbringt. Bis
    # 2026-10-20 stand hier `db.settings` - die Sammlung gibt es nicht.
    if not data.sender_name:
        company = await db.company_settings.find_one({}, {"_id": 0})
        if company:
            for feld, wert in absender_aus_firmendaten(company).items():
                setattr(data, feld, wert)

    note = DeliveryNote(**data.dict(), delivery_note_number=number, created_by=current_user.id, status="erstellt")
    await db.delivery_notes.insert_one(note.dict())

    # Update packing items with delivery note reference
    if data.packing_item_ids:
        await db.packing_items.update_many(
            {"id": {"$in": data.packing_item_ids}},
            {"$set": {"delivery_note_id": note.id, "delivery_note_requested": True, "updated_at": datetime.now(timezone.utc)}}
        )

    return note


@router.put("/delivery-notes/{note_id}", response_model=DeliveryNote)
async def update_delivery_note(note_id: str, data: DeliveryNoteUpdate, current_user: User = Depends(get_current_user)):
    db = get_db()
    update_data = {k: v for k, v in data.dict().items() if v is not None}
    update_data["updated_at"] = datetime.now(timezone.utc)
    result = await db.delivery_notes.update_one({"id": note_id}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Delivery note not found")
    note = await db.delivery_notes.find_one({"id": note_id}, {"_id": 0})
    return DeliveryNote(**note)


@router.delete("/delivery-notes/{note_id}")
async def delete_delivery_note(note_id: str, current_user: User = Depends(get_current_user)):
    db = get_db()
    result = await db.delivery_notes.delete_one({"id": note_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Delivery note not found")
    return {"message": "Deleted"}


def _lieferschein_absender(note: dict, company: dict | None) -> dict:
    """Wer auf der Absenderzeile steht (CLAUDE.md 5.15).

    Anonym: ausschliesslich der anonyme Absender des Lieferscheins - fehlt er,
    bleibt die Zeile leer. Ein Rueckfall auf unser Haus hiesse, genau das zu
    zeigen, was der anonyme Lieferschein verbergen soll.

    Sonst die Firmendaten, live gelesen (wie der Absender auf der AB nur der
    Firmenname, ohne Rechtsform); ohne Firmendaten der beim Anlegen
    gespeicherte Absender.
    """
    if note.get("is_anonymous"):
        return {"name": note.get("anonymous_sender_name"), "strasse": note.get("anonymous_sender_address"),
                "plz": note.get("anonymous_sender_zip"), "ort": note.get("anonymous_sender_city"),
                "land": note.get("anonymous_sender_country")}
    if company:
        return {"name": company.get("company_name"), "strasse": company.get("street"),
                "plz": company.get("postal_code"), "ort": company.get("city"),
                "land": company.get("country")}
    return {"name": note.get("sender_name"), "strasse": note.get("sender_address"),
            "plz": note.get("sender_zip"), "ort": note.get("sender_city"),
            "land": note.get("sender_country")}


def _lieferschein_empfaenger(note: dict, kunde: dict | None) -> dict:
    """Die Empfaengeranschrift: die des Lieferscheins.

    Steht dort gar keine Anschrift (eine Fracht ohne Lieferadresse), die erste
    Lieferadresse des Kunden, sonst seine Rechnungsanschrift - dieselbe Regel
    wie beim Anlegen aus der AB (`DeliveryNoteTab.createFromConfirmation`).
    """
    name = note.get("recipient_name") or note.get("customer_name") or kunden_anzeige(kunde)
    if any(note.get(f) for f in ("recipient_address", "recipient_zip", "recipient_city")):
        return {"name": name, "strasse": note.get("recipient_address"), "plz": note.get("recipient_zip"),
                "ort": note.get("recipient_city"), "land": note.get("recipient_country")}
    k = kunde or {}
    adresse = next(iter(k.get("delivery_addresses") or []), None) or k.get("billing_address") or {}
    return {"name": name, "strasse": adresse.get("street"), "plz": adresse.get("postal_code"),
            "ort": adresse.get("city"), "land": adresse.get("country") or note.get("recipient_country")}


async def _lieferschein_kontext(db, note: dict, company: dict | None = None) -> dict:
    """Alles, was das Lieferschein-PDF ueber den Lieferschein hinaus braucht.

    Je Zeile: Verpackungsposition (`logistics_service.lieferschein_zuordnung`),
    deren AB - die eigene der Position, sonst die des Lieferscheins, sonst die
    der Bestellung (`find_confirmation_for_order`) - und darin die
    AB-Position (`ab_position_zur_verpackung`, AUDIT.md #67). Ein Lieferschein
    ohne Verpackungspositionen, aus einer AB angelegt, findet seine
    AB-Positionen ueber die Positionsnummer. Laufzettel ueber das Angebot der
    AB (CLAUDE.md 5.13), Produkte in einem Zugriff (Warennummer, Artikelnummer).
    """
    ids = [i for i in note.get("packing_item_ids") or [] if isinstance(i, str) and i]
    verpackung = []
    if ids:
        gefunden = {pi["id"]: pi for pi in await db.packing_items.find(
            {"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids))}
        verpackung = [gefunden[i] for i in ids if i in gefunden]

    standard_ab = None
    if note.get("order_confirmation_id"):
        standard_ab = await db.order_confirmations.find_one(
            {"id": note["order_confirmation_id"]}, {"_id": 0})
    abs_ = await lade_abs_zur_verpackung(db, verpackung, standard_ab)
    bestellpositionen = await lade_bestellpositionen(db, verpackung)

    ab_je_bestellung: dict = {}
    for pi in verpackung:
        oid = pi.get("purchase_order_id")
        if ab_zur_verpackung(pi, abs_, standard_ab) is None and oid and oid not in ab_je_bestellung:
            bestellung = await db.purchase_orders.find_one(
                {"id": oid}, {"_id": 0, "id": 1, "sales_quote_id": 1, "quote_id": 1})
            ab_je_bestellung[oid] = (await find_confirmation_for_order(db, bestellung)
                                     if bestellung else None)

    items = [i for i in note.get("items") or [] if isinstance(i, dict)]
    positionen, beteiligte_abs = [], []
    for item, pi in zip(items, lieferschein_zuordnung(items, verpackung)):
        ab = ab_pos = None
        if pi:
            ab = (ab_zur_verpackung(pi, abs_, standard_ab)
                  or ab_je_bestellung.get(pi.get("purchase_order_id")))
            ab_pos = ab_position_zur_verpackung(pi, ab, bestellpositionen) if ab else None
        elif standard_ab:
            treffer = [i for i in standard_ab.get("items") or []
                       if isinstance(i, dict) and i.get("position_number") == item.get("position_number")]
            ab_pos = treffer[0] if len(treffer) == 1 else None
            ab = standard_ab if ab_pos else None
        if ab and all(ab.get("id") != b.get("id") for b in beteiligte_abs):
            beteiligte_abs.append(ab)
        positionen.append({"zeile": item, "verpackung": pi, "ab_position": ab_pos})

    produkt_ids = sorted({(e["verpackung"] or {}).get("article_id") or (e["ab_position"] or {}).get("article_id")
                          for e in positionen} - {None, ""})
    produkte = {}
    if produkt_ids:
        async for produkt in db.articles.find(
                {"id": {"$in": produkt_ids}},
                {"_id": 0, "id": 1, "customs_tariff_number": 1,
                 "variants.id": 1, "variants.article_number_7": 1}):
            produkte[produkt["id"]] = produkt
    for e in positionen:
        art = (e["verpackung"] or {}).get("article_id") or (e["ab_position"] or {}).get("article_id")
        e["produkt"] = produkte.get(art)

    kopf_ab = standard_ab or next(iter(beteiligte_abs), None)
    erste = verpackung[0] if verpackung else None
    kunde_id = (note.get("customer_id") or (erste or {}).get("customer_id")
                or (kopf_ab or {}).get("customer_id"))
    kunde = await db.customers.find_one({"id": kunde_id}, {"_id": 0}) if kunde_id else None

    laufzettel = await laufzettel_zu_beleg(db, kopf_ab) or await laufzettel_zu_beleg(db, erste)
    rs_id = note.get("running_sheet_id") or (erste or {}).get("running_sheet_id")
    if laufzettel is None and rs_id:
        laufzettel = await db.running_sheets.find_one({"id": rs_id}, {"_id": 0})
    angaben = rechnungsangaben(laufzettel, kunde)

    # Fracht wie auf Rechnung und AB: berechnet wird, was mit dem Kunden
    # vereinbart ist, Frei-Haus-Grenze eingerechnet (CLAUDE.md 5.6b).
    fracht = 0.0
    for ab in beteiligte_abs:
        fracht = await belegfracht(db, ab, bestaetigt=True)
        if fracht > 0:
            break

    return {
        "absender": _lieferschein_absender(note, company),
        "empfaenger": _lieferschein_empfaenger(note, kunde),
        "kopf": {
            "kunden_nr": (kunde or {}).get("customer_number"),
            "ust_nr": angaben["customer_vat_id"],
            "bestellt_von": angaben["ordered_by"],
            "bestellt_am": (kopf_ab or {}).get("confirmation_date") or (kopf_ab or {}).get("created_at"),
            # Laufzettel, sonst Angebot (seit 2026-11-26, CLAUDE.md 5.13).
            "referenz": await kundenreferenz(db, laufzettel, kopf_ab, erste),
        },
        "positionen": positionen,
        "verpackung": verpackung,
        "fracht": fracht,
    }


@router.get("/delivery-notes/{note_id}/pdf")
async def get_delivery_note_pdf(note_id: str, current_user: User = Depends(get_current_user)):
    """Lieferschein-PDF (CLAUDE.md 5.15): Vorlage `services/templates/delivery_note.py`,
    hier nur der Kontext. Setzt den Lieferschein auf "gedruckt"."""
    from services import pdf_service

    db = get_db()
    note = await db.delivery_notes.find_one({"id": note_id}, {"_id": 0})
    if not note:
        raise HTTPException(status_code=404, detail="Delivery note not found")
    dn = DeliveryNote(**note).model_dump()

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
    kontext = await _lieferschein_kontext(db, dn, company_settings)

    pdf_service.set_translation_data(await db.product_settings.find_one({}, {"_id": 0}), [])
    pdf_service.set_templates_data(await load_templates_for_items(
        [e["ab_position"] for e in kontext["positionen"] if e.get("ab_position")]))

    html = pdf_service.generate_delivery_note_html(dn, kontext)
    pdf = pdf_service.generate_pdf_bytes(html)

    await db.delivery_notes.update_one(
        {"id": note_id}, {"$set": {"status": "gedruckt", "updated_at": datetime.now(timezone.utc)}})
    return inline_pdf(pdf, f"Lieferschein_{dn['delivery_note_number']}.pdf")


# ============================================================================
# LAGERBESTAND (Stock) – aggregierte Übersicht für den Lager-Kunden
# ============================================================================

@router.post("/packing-items/lager-pick")
async def lager_pick(data: dict, current_user: User = Depends(get_current_user)):
    """Entnimmt eine konfigurierbare Stückzahl aus den Lager-Items eines Artikels
    (FIFO über `created_at`) und legt eine neue Packing-Position für den
    angegebenen echten Kunden an.

    Body:
        article_id (str, required)
        variant_id (str | null, optional) – falls Artikel ohne Variante
        quantity (int, required, > 0)
        customer_id (str, required) – der echte Empfänger
        transport_provider (str, optional) – z.B. "DPD", "Raben"
        scheduled_at (str, optional) – ISO-Zeitpunkt; ohne ihn geht die Position
            sofort in die Verpackung, mit ihm bleibt sie `offen` und trägt
            `scheduled_send_at`. Der Bestand wird in beiden Fällen **sofort**
            entnommen: die Menge ist damit reserviert und nicht doppelt verplanbar.

    Liefert:
        - new_item_id (str): ID des neuen Verpackungs-Items
        - consumed (list): IDs der Original-Lager-Items, von denen abgezogen wurde
        - shortfall (int): Falls weniger Bestand verfügbar als angefordert, dann > 0
        - scheduled_at (str | null): der gesetzte Termin
    """
    # Auslagern an einen gesperrten Kunden ist eine neue Lieferung an ihn
    # (AUDIT.md #95). Die Entnahme aus einer AB (`pick-stock`) fuehrt einen
    # bestehenden Vorgang weiter und bleibt erlaubt.
    await loeschen.assert_kunde_aktiv(get_db(), data.get("customer_id"))
    return await perform_lager_pick(
        get_db(),
        article_id=data.get("article_id"),
        variant_id=data.get("variant_id"),
        quantity=int(data.get("quantity") or 0),
        customer_id=data.get("customer_id"),
        transport_provider=(data.get("transport_provider") or "").strip() or None,
        user_label=nutzer_label(current_user),
        user_id=current_user.id,
        scheduled_at=data.get("scheduled_at") or None,
    )


def _ganzzahl_oder_none(wert, feld: str):
    """Optionale ganze Zahl aus dem Rumpf; ``None``, wenn sie fehlt."""
    if wert is None or wert == "":
        return None
    if isinstance(wert, bool):
        raise HTTPException(status_code=422, detail=f"{feld} muss eine ganze Zahl sein")
    try:
        return int(wert)
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail=f"{feld} muss eine ganze Zahl sein")


@router.post("/packing-items/lager-correct")
async def lager_correct(data: dict, current_user: User = Depends(get_current_user)):
    """Korrigiert die Menge einer Lagerware-Position (Inventur / Fehlbuchung).

    Body: { "packing_item_id": str, "quantity": int, "note": str (optional),
            "quantity_before": int (optional) }

    `quantity` ist die **neue absolute** Menge. `quantity_before` ist die
    Menge, die der Dialog angezeigt hat; weicht der Bestand davon ab, kommt
    409 statt einer Korrektur auf eine überholte Zahl (AUDIT.md #69). Zum
    vollständigen Ausbuchen die Position stattdessen löschen
    (`DELETE /packing-items/{id}`).
    """
    return await correct_stock_quantity(
        get_db(),
        packing_item_id=(data.get("packing_item_id") or "").strip(),
        quantity=data.get("quantity"),
        note=(data.get("note") or "").strip() or None,
        user_label=nutzer_label(current_user),
        user_id=current_user.id,
        expected_before=_ganzzahl_oder_none(data.get("quantity_before"), "quantity_before"),
    )


@router.post("/packing-items/cancel-lager-plan")
async def cancel_lager_plan_route(data: dict, current_user: User = Depends(get_current_user)):
    """Hebt die Planung einer reservierten Lager-Position auf.

    Body: { "packing_item_id": str }

    Die Menge wird wieder freier Bestand. Betrifft nur Positionen, die noch beim
    Lager-Kunden liegen — nach der Übergabe an die Packliste gilt dort
    „Planung aufheben".
    """
    return await cancel_lager_plan(
        get_db(),
        packing_item_id=(data.get("packing_item_id") or "").strip(),
        user_label=nutzer_label(current_user),
    )


@router.get("/internal-warehouse-stock")
async def get_internal_warehouse_stock(current_user: User = Depends(get_current_user)):
    """Aggregierte Übersicht der Lagerware (Items, deren Kunde der systemweite
    Lager-Kunde ist). Liefert pro Artikel/Variante die Mengen je Status
    (`offen` = eingelagert, `in_verpackung`, `fertig`), Produkt-Eckdaten und
    die Bewegungs-Historie. `versendet` ist Historie und kein Bestand.

    Die Bewegungen tragen die Nutzer-ID (AUDIT.md #141); den Namen legt
    `mit_namen` als `user_name` daneben - ein Zugriff fuer alle Zeilen.
    """
    db = get_db()
    bestand = await _get_internal_warehouse_stock(db)
    bewegungen = [bewegung
                  for zeile in (bestand.get("items") or []) + (bestand.get("planned") or [])
                  for bewegung in (zeile.get("movements") or [])]
    await mit_namen(db, bewegungen, felder=("user",), verlaeufe=())
    return bestand