"""
Invoice Routes für das ERP-System
Enthält: Invoices, Credit Notes, Dunning, Commissions
"""
from fastapi import APIRouter, HTTPException, Depends, Body
from typing import List
from datetime import datetime, timezone, timedelta

from models import (
    User, UserRole,
    Invoice, InvoiceCreate, InvoiceResponse, InvoiceItem, InvoiceStatus,
    CreditNote, CreditNoteCreate,
    DunningProcess, DunningProcessCreate, DunningLevel,
    CommissionPartner, CommissionPartnerCreate,
    Commission, CommissionCreate
)
from .helpers import (
    get_db, get_current_user,
    generate_invoice_number, generate_credit_note_number, generate_dunning_number,
    generate_storno_number,
    calculate_due_date, calculate_commission, get_skonto_config,
    load_cliche_multipliers
)

router = APIRouter()


# ============================================================================
# INVOICE ROUTES
# ============================================================================

@router.post("/invoices", response_model=InvoiceResponse)
async def create_invoice(invoice_data: InvoiceCreate, current_user: User = Depends(get_current_user)):
    """Create a new invoice"""
    db = get_db()
    
    invoice_number = await generate_invoice_number(invoice_data.invoice_type)
    invoice_date = datetime.now(timezone.utc)
    due_date = invoice_data.due_date or calculate_due_date(invoice_data.payment_terms, invoice_date)
    
    # Create invoice items with IDs
    items = []
    for item_data in invoice_data.items:
        item_dict = item_data.dict()
        # Auto-calculate total_price if not provided
        if not item_dict.get('total_price') and item_dict.get('price_per_1000') and item_dict.get('quantity'):
            item_dict['total_price'] = (item_dict['quantity'] / 1000) * item_dict['price_per_1000']
        item = InvoiceItem(**item_dict)
        items.append(item)
    
    # Skonto-Konfiguration basierend auf Zahlungsbedingungen
    skonto_cfg = get_skonto_config(invoice_data.payment_terms)
    skonto_days = skonto_cfg["skonto_days"]
    skonto_percentage = skonto_cfg["skonto_percentage"]
    skonto_deadline = None
    if skonto_days:
        skonto_deadline = (invoice_date + timedelta(days=skonto_days)).isoformat()
    
    invoice = Invoice(
        invoice_number=invoice_number,
        invoice_type=invoice_data.invoice_type,
        customer_id=invoice_data.customer_id,
        supplier_id=invoice_data.supplier_id,
        due_date=due_date,
        payment_terms=invoice_data.payment_terms,
        items=items,
        notes=invoice_data.notes,
        internal_reference=invoice_data.internal_reference,
        delivery_note_number=invoice_data.delivery_note_number,
        ordered_by=invoice_data.ordered_by,
        ordered_date=invoice_data.ordered_date,
        customer_vat_id=invoice_data.customer_vat_id,
        delivery_terms=invoice_data.delivery_terms,
        payment_method_text=invoice_data.payment_method_text,
        delivery_address_name=invoice_data.delivery_address_name,
        delivery_address_street=invoice_data.delivery_address_street,
        delivery_address_city=invoice_data.delivery_address_city,
        delivery_address_country=invoice_data.delivery_address_country,
        foil_weight=invoice_data.foil_weight,
        order_confirmation_id=invoice_data.order_confirmation_id,
        skonto_days=skonto_days,
        skonto_percentage=skonto_percentage,
        skonto_deadline=skonto_deadline,
        created_by=current_user.id
    )
    
    await db.invoices.insert_one(invoice.dict())
    
    return InvoiceResponse(
        **invoice.dict(),
        net_total=invoice.net_total,
        tax_total=invoice.tax_total,
        gross_total=invoice.gross_total
    )


@router.get("/invoices", response_model=List[InvoiceResponse])
async def get_invoices(current_user: User = Depends(get_current_user)):
    """Get all invoices"""
    db = get_db()
    invoices = await db.invoices.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    
    result = []
    for inv_data in invoices:
        try:
            invoice = Invoice(**inv_data)
            result.append(InvoiceResponse(
                **invoice.dict(),
                net_total=invoice.net_total,
                tax_total=invoice.tax_total,
                gross_total=invoice.gross_total
            ))
        except Exception as e:
            print(f"Error parsing invoice {inv_data.get('id')}: {e}")
            continue
    
    return result


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific invoice"""
    db = get_db()
    inv_data = await db.invoices.find_one({"id": invoice_id})
    if not inv_data:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    invoice = Invoice(**inv_data)
    return InvoiceResponse(
        **invoice.dict(),
        net_total=invoice.net_total,
        tax_total=invoice.tax_total,
        gross_total=invoice.gross_total
    )


@router.put("/invoices/{invoice_id}")
async def update_invoice(invoice_id: str, invoice_data: dict, current_user: User = Depends(get_current_user)):
    """Update an invoice"""
    db = get_db()
    
    existing = await db.invoices.find_one({"id": invoice_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    invoice_data["updated_at"] = datetime.now(timezone.utc)
    await db.invoices.update_one({"id": invoice_id}, {"$set": invoice_data})
    
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    return invoice


@router.delete("/invoices/{invoice_id}")
async def delete_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Delete an invoice (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.invoices.delete_one({"id": invoice_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return {"message": "Invoice deleted successfully"}


# ============================================================================
# CREDIT NOTE ROUTES
# ============================================================================

@router.post("/credit-notes", response_model=CreditNote)
async def create_credit_note(credit_note_data: CreditNoteCreate, current_user: User = Depends(get_current_user)):
    """Create a new credit note (Rechnungskorrektur)"""
    db = get_db()
    
    # Verify original invoice exists
    original_invoice = await db.invoices.find_one({"id": credit_note_data.original_invoice_id})
    if not original_invoice:
        raise HTTPException(status_code=404, detail="Original invoice not found")
    
    credit_note_number = await generate_credit_note_number()
    
    # Create credit note items with IDs
    items = []
    for item_data in credit_note_data.items:
        item_dict = item_data.dict()
        # Ensure total_price is not None (InvoiceItem expects float)
        if item_dict.get('total_price') is None:
            qty = item_dict.get('quantity') or 0
            p1000 = item_dict.get('price_per_1000') or 0
            item_dict['total_price'] = (qty / 1000) * p1000 if qty and p1000 else 0
        item = InvoiceItem(**item_dict)
        items.append(item)
    
    credit_note = CreditNote(
        credit_note_number=credit_note_number,
        original_invoice_id=credit_note_data.original_invoice_id,
        original_invoice_number=original_invoice.get("invoice_number"),
        reason=credit_note_data.reason,
        customer_id=original_invoice["customer_id"],
        items=items,
        reason_description=credit_note_data.reason_description,
        notes=credit_note_data.notes,
        settlement_type=credit_note_data.settlement_type or "verrechnung",
        settlement_status="offen",
        created_by=current_user.id
    )
    
    await db.credit_notes.insert_one(credit_note.dict())
    return credit_note


@router.get("/credit-notes", response_model=List[CreditNote])
async def get_credit_notes(current_user: User = Depends(get_current_user)):
    """Get all credit notes"""
    db = get_db()
    credit_notes = await db.credit_notes.find({}, {"_id": 0}).sort("created_at", -1).to_list(1000)
    return [CreditNote(**cn) for cn in credit_notes]


@router.get("/credit-notes/{credit_note_id}", response_model=CreditNote)
async def get_credit_note(credit_note_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific credit note"""
    db = get_db()
    credit_note = await db.credit_notes.find_one({"id": credit_note_id})
    if not credit_note:
        raise HTTPException(status_code=404, detail="Credit note not found")
    return CreditNote(**credit_note)


@router.put("/credit-notes/{credit_note_id}/settle")
async def settle_credit_note(credit_note_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Gutschrift verrechnen oder als ausgezahlt markieren.
    
    Body for 'verrechnung': { "settlement_type": "verrechnung", "invoice_id": "..." }
    Body for 'auszahlung':  { "settlement_type": "auszahlung" }
    """
    db = get_db()
    
    cn = await db.credit_notes.find_one({"id": credit_note_id})
    if not cn:
        raise HTTPException(status_code=404, detail="Gutschrift nicht gefunden")
    
    if cn.get("settlement_status") != "offen":
        raise HTTPException(status_code=400, detail="Gutschrift ist bereits verrechnet/ausgezahlt")
    
    settlement_type = data.get("settlement_type", "auszahlung")
    now = datetime.now(timezone.utc).isoformat()
    
    update = {
        "settlement_type": settlement_type,
        "settled_date": now,
        "updated_at": now,
    }
    
    if settlement_type == "verrechnung":
        invoice_id = data.get("invoice_id")
        if not invoice_id:
            raise HTTPException(status_code=400, detail="invoice_id erforderlich für Verrechnung")
        invoice = await db.invoices.find_one({"id": invoice_id})
        if not invoice:
            raise HTTPException(status_code=404, detail="Verrechnungsrechnung nicht gefunden")
        update["settlement_status"] = "verrechnet"
        update["settled_invoice_id"] = invoice_id
        update["settled_invoice_number"] = invoice.get("invoice_number")
    else:
        update["settlement_status"] = "ausgezahlt"
    
    await db.credit_notes.update_one({"id": credit_note_id}, {"$set": update})
    return {"message": f"Gutschrift als {settlement_type} markiert", "settlement_status": update["settlement_status"]}


@router.get("/customers/{customer_id}/credit-balance")
async def get_customer_credit_balance(customer_id: str, current_user: User = Depends(get_current_user)):
    """Kunden-Guthaben berechnen: Summe aller offenen Gutschriften für diesen Kunden."""
    db = get_db()
    
    open_credits = await db.credit_notes.find(
        {"customer_id": customer_id, "settlement_status": "offen"},
        {"_id": 0}
    ).to_list(1000)
    
    total_credit = 0.0
    credit_notes_list = []
    for cn in open_credits:
        cn_obj = CreditNote(**cn)
        amount = cn_obj.gross_total
        total_credit += amount
        credit_notes_list.append({
            "id": cn_obj.id,
            "credit_note_number": cn_obj.credit_note_number,
            "original_invoice_number": cn.get("original_invoice_number", ""),
            "amount": amount,
            "reason": cn_obj.reason.value if hasattr(cn_obj.reason, 'value') else cn_obj.reason,
            "credit_date": cn_obj.credit_date.isoformat() if cn_obj.credit_date else None,
        })
    
    return {
        "customer_id": customer_id,
        "total_credit": total_credit,
        "open_credit_notes": credit_notes_list
    }


# ============================================================================
# DUNNING ROUTES (Phase 5 - Mahnwesen)
# ============================================================================

# Mahnstufen-Reihenfolge und Konfiguration
DUNNING_LEVEL_ORDER = ["zahlungserinnerung", "first_reminder", "second_reminder", "final_notice"]
DUNNING_LEVEL_LABELS = {
    "zahlungserinnerung": "Zahlungserinnerung",
    "first_reminder": "1. Mahnung",
    "second_reminder": "2. Mahnung",
    "final_notice": "Letzte Mahnung",
    "legal_action": "Rechtliche Schritte",
}
DUNNING_FEE_MAP = {
    "zahlungserinnerung": 0.0,
    "first_reminder": 5.0,
    "second_reminder": 10.0,
    "final_notice": 15.0,
    "legal_action": 25.0,
}
DUNNING_INTERVAL_DAYS = 6  # Tage zwischen Mahnstufen


def _get_next_dunning_level(existing_dunnings: list) -> str | None:
    """Berechnet die nächste Mahnstufe basierend auf bestehenden Mahnungen."""
    if not existing_dunnings:
        return "zahlungserinnerung"
    levels_sent = [d.get("dunning_level") for d in existing_dunnings]
    for level in DUNNING_LEVEL_ORDER:
        if level not in levels_sent:
            return level
    return None  # Alle Stufen durchlaufen


def _get_next_dunning_date(existing_dunnings: list) -> datetime | None:
    """Berechnet das nächste erlaubte Mahndatum (6 Tage nach letzter Mahnung)."""
    if not existing_dunnings:
        return None  # Sofort möglich
    last = max(existing_dunnings, key=lambda d: str(d.get("created_at", "")))
    last_date = last.get("dunning_date") or last.get("created_at")
    if isinstance(last_date, str):
        try:
            last_date = datetime.fromisoformat(last_date.replace('Z', '+00:00'))
        except (ValueError, TypeError):
            last_date = None
    if last_date and last_date.tzinfo is None:
        last_date = last_date.replace(tzinfo=timezone.utc)
    if last_date:
        return last_date + timedelta(days=DUNNING_INTERVAL_DAYS)
    return None


@router.get("/dunning-processes/summary")
async def get_dunning_summary(current_user: User = Depends(get_current_user)):
    """Zusammenfassung: Anzahl offene Mahnfälle, Gesamtbeträge, nach Stufe."""
    db = get_db()
    today = datetime.now(timezone.utc)

    overdue = await db.invoices.find(
        {"status": {"$in": ["sent", "overdue"]}, "due_date": {"$lt": today}, "is_storno": {"$ne": True}},
        {"_id": 0}
    ).to_list(5000)

    total_overdue_count = len(overdue)
    total_overdue_amount = 0.0
    for inv in overdue:
        inv_obj = Invoice(**inv)
        total_overdue_amount += inv_obj.gross_total

    # Mahnungen nach Stufe
    all_dunnings = await db.dunning_processes.find({}, {"_id": 0}).to_list(5000)
    level_counts = {}
    for d in all_dunnings:
        lvl = d.get("dunning_level", "unknown")
        level_counts[lvl] = level_counts.get(lvl, 0) + 1

    return {
        "total_overdue_invoices": total_overdue_count,
        "total_overdue_amount": round(total_overdue_amount, 2),
        "dunning_count_by_level": level_counts,
        "total_dunnings": len(all_dunnings),
    }


@router.get("/dunning-processes/overdue-invoices")
async def get_overdue_invoices_enhanced(current_user: User = Depends(get_current_user)):
    """Überfällige Rechnungen mit automatischer Mahnstufen-Empfehlung."""
    db = get_db()
    today = datetime.now(timezone.utc)

    overdue_invoices = await db.invoices.find({
        "status": {"$in": ["sent", "overdue"]},
        "due_date": {"$lt": today},
        "is_storno": {"$ne": True},
    }, {"_id": 0}).to_list(5000)

    # Batch: Alle Kunden und Mahnungen laden
    customer_ids = list(set(inv.get("customer_id") for inv in overdue_invoices if inv.get("customer_id")))
    invoice_ids = [inv["id"] for inv in overdue_invoices]

    customers_map = {}
    if customer_ids:
        customers = await db.customers.find({"id": {"$in": customer_ids}}, {"_id": 0}).to_list(5000)
        for c in customers:
            customers_map[c["id"]] = c

    all_dunnings = await db.dunning_processes.find(
        {"invoice_id": {"$in": invoice_ids}}, {"_id": 0}
    ).to_list(5000)
    dunnings_by_invoice = {}
    for d in all_dunnings:
        dunnings_by_invoice.setdefault(d["invoice_id"], []).append(d)

    result = []
    for invoice in overdue_invoices:
        due_date = invoice.get("due_date")
        if isinstance(due_date, str):
            due_date = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
        elif due_date and due_date.tzinfo is None:
            due_date = due_date.replace(tzinfo=timezone.utc)
        if not due_date:
            continue

        days_overdue = (today - due_date).days
        inv_obj = Invoice(**invoice)
        gross_total = inv_obj.gross_total
        paid_amount = invoice.get("paid_amount") or 0
        remaining = round(gross_total - paid_amount, 2)
        if remaining <= 0:
            continue

        customer = customers_map.get(invoice.get("customer_id"), {})
        customer_name = customer.get("company_name") or f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip() or "Unbekannt"

        inv_dunnings = dunnings_by_invoice.get(invoice["id"], [])
        inv_dunnings.sort(key=lambda d: str(d.get("created_at", "")))

        next_level = _get_next_dunning_level(inv_dunnings)
        next_date = _get_next_dunning_date(inv_dunnings)
        can_dun_now = next_date is None or today >= next_date

        last_dunning = inv_dunnings[-1] if inv_dunnings else None
        last_level = last_dunning.get("dunning_level") if last_dunning else None
        last_date = last_dunning.get("created_at") if last_dunning else None

        result.append({
            "invoice_id": invoice["id"],
            "invoice_number": invoice.get("invoice_number"),
            "customer_id": invoice.get("customer_id"),
            "customer_name": customer_name,
            "due_date": due_date.isoformat() if hasattr(due_date, 'isoformat') else str(due_date),
            "due_amount": remaining,
            "gross_total": gross_total,
            "days_overdue": days_overdue,
            "existing_dunnings": len(inv_dunnings),
            "last_dunning_level": last_level,
            "last_dunning_date": last_date,
            "suggested_next_level": next_level,
            "suggested_next_fee": DUNNING_FEE_MAP.get(next_level, 0) if next_level else 0,
            "next_dunning_date": next_date.isoformat() if next_date and hasattr(next_date, 'isoformat') else None,
            "can_create_dunning": can_dun_now and next_level is not None,
            "all_levels_exhausted": next_level is None,
        })

    result.sort(key=lambda x: x["days_overdue"], reverse=True)
    return result


@router.post("/dunning-processes")
async def create_dunning_process_v2(dunning_data: DunningProcessCreate, current_user: User = Depends(get_current_user)):
    """Mahnung erstellen mit sequentieller Validierung und Auto-Konfiguration."""
    db = get_db()

    invoice = await db.invoices.find_one({"id": dunning_data.invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    if invoice.get("status") == "paid":
        raise HTTPException(status_code=400, detail="Rechnung ist bereits bezahlt")

    due_date = invoice.get("due_date")
    if isinstance(due_date, str):
        due_date = datetime.fromisoformat(due_date.replace('Z', '+00:00'))
    elif due_date and due_date.tzinfo is None:
        due_date = due_date.replace(tzinfo=timezone.utc)
    if not due_date:
        raise HTTPException(status_code=400, detail="Rechnung hat kein Fälligkeitsdatum")

    today = datetime.now(timezone.utc)
    days_overdue = (today - due_date).days
    if days_overdue <= 0:
        raise HTTPException(status_code=400, detail="Rechnung ist noch nicht überfällig")

    # Bestehende Mahnungen laden
    existing = await db.dunning_processes.find(
        {"invoice_id": dunning_data.invoice_id}, {"_id": 0}
    ).to_list(100)
    existing.sort(key=lambda d: d.get("created_at", ""))

    # Sequentielle Validierung
    requested_level = dunning_data.dunning_level
    if hasattr(requested_level, 'value'):
        requested_level = requested_level.value

    expected_next = _get_next_dunning_level(existing)
    if expected_next is None:
        raise HTTPException(status_code=400, detail="Alle Mahnstufen bereits durchlaufen")

    # Prüfe ob Stufe übersprungen wird
    if requested_level in DUNNING_LEVEL_ORDER:
        req_idx = DUNNING_LEVEL_ORDER.index(requested_level)
        exp_idx = DUNNING_LEVEL_ORDER.index(expected_next)
        if req_idx > exp_idx:
            raise HTTPException(
                status_code=400,
                detail=f"Mahnstufe '{DUNNING_LEVEL_LABELS.get(requested_level)}' kann nicht übersprungen werden. Nächste erwartete Stufe: {DUNNING_LEVEL_LABELS.get(expected_next)}"
            )

    # 6-Tage-Intervall prüfen
    next_date = _get_next_dunning_date(existing)
    if next_date and today < next_date:
        days_remaining = (next_date - today).days
        raise HTTPException(
            status_code=400,
            detail=f"Nächste Mahnung erst ab {next_date.strftime('%d.%m.%Y')} möglich ({days_remaining} Tag(e) verbleibend)"
        )

    # Gebühr bestimmen
    dunning_fee = DUNNING_FEE_MAP.get(requested_level, 0)
    if dunning_data.dunning_fee and dunning_data.dunning_fee > 0:
        dunning_fee = dunning_data.dunning_fee

    # Bruttobetrag
    inv_obj = Invoice(**invoice)
    gross_total = inv_obj.gross_total
    paid_amount = invoice.get("paid_amount") or 0
    remaining = round(gross_total - paid_amount, 2)

    # Verzugszinsen (9,12% p.a. ab 30 Tage Verzug, BGB §288)
    interest_amount = 0.0
    if days_overdue > 30:
        interest_rate = 9.12 / 365 / 100
        interest_amount = round(remaining * interest_rate * (days_overdue - 30), 2)

    # Kundenname
    customer = await db.customers.find_one({"id": invoice.get("customer_id")}, {"_id": 0})
    customer_name = "Unbekannt"
    if customer:
        customer_name = customer.get("company_name") or f"{customer.get('first_name', '')} {customer.get('last_name', '')}".strip()

    dunning_number = await generate_dunning_number()

    dunning_process = DunningProcess(
        dunning_number=dunning_number,
        invoice_id=dunning_data.invoice_id,
        invoice_number=invoice.get("invoice_number"),
        customer_id=invoice.get("customer_id"),
        customer_name=customer_name,
        dunning_level=requested_level,
        due_amount=remaining,
        dunning_fee=dunning_fee,
        interest_amount=interest_amount,
        days_overdue=days_overdue,
        notes=dunning_data.notes,
        created_by=current_user.id,
    )

    await db.dunning_processes.insert_one(dunning_process.dict())

    # Rechnungsstatus auf overdue setzen
    if invoice.get("status") != "overdue":
        await db.invoices.update_one(
            {"id": dunning_data.invoice_id},
            {"$set": {"status": "overdue", "updated_at": datetime.now(timezone.utc)}}
        )

    return dunning_process


@router.get("/dunning-processes")
async def get_all_dunning_processes(current_user: User = Depends(get_current_user)):
    """Alle Mahnungen auflisten."""
    db = get_db()
    processes = await db.dunning_processes.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
    return [DunningProcess(**p) for p in processes]


@router.get("/dunning-processes/invoice/{invoice_id}")
async def get_dunning_history(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Mahnhistorie für eine bestimmte Rechnung."""
    db = get_db()
    dunnings = await db.dunning_processes.find(
        {"invoice_id": invoice_id}, {"_id": 0}
    ).sort("created_at", 1).to_list(100)
    return [DunningProcess(**d) for d in dunnings]


@router.get("/dunning-processes/{dunning_id}/pdf")
async def get_dunning_pdf(dunning_id: str, current_user: User = Depends(get_current_user)):
    """PDF für Mahnschreiben generieren."""
    from fastapi.responses import FileResponse
    from services import pdf_service

    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")

    invoice = await db.invoices.find_one({"id": dunning["invoice_id"]}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Zugehörige Rechnung nicht gefunden")

    customer_data = None
    if invoice.get("customer_id"):
        customer_data = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    html_content = pdf_service.generate_dunning_html(dunning, invoice, customer_data)
    dunning_nr = dunning.get("dunning_number", dunning_id[:8])
    pdf_path = pdf_service.generate_pdf(html_content, f"mahnung_{dunning_nr}.pdf", "/tmp/dunning")

    level_label = DUNNING_LEVEL_LABELS.get(dunning.get("dunning_level"), "Mahnung")
    return FileResponse(
        path=pdf_path,
        filename=f"{level_label}_{dunning_nr}.pdf",
        media_type="application/pdf"
    )


@router.get("/dunning-processes/{dunning_id}")
async def get_single_dunning(dunning_id: str, current_user: User = Depends(get_current_user)):
    """Einzelne Mahnung abrufen."""
    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")
    return DunningProcess(**dunning)


# ============================================================================
# COMMISSION PARTNER ROUTES
# ============================================================================

@router.post("/commission-partners", response_model=CommissionPartner)
async def create_commission_partner(partner_data: CommissionPartnerCreate, current_user: User = Depends(get_current_user)):
    """Create a new commission partner"""
    db = get_db()
    partner = CommissionPartner(**partner_data.dict())
    await db.commission_partners.insert_one(partner.dict())
    return partner


@router.get("/commission-partners", response_model=List[CommissionPartner])
async def get_commission_partners(current_user: User = Depends(get_current_user)):
    """Get all commission partners"""
    db = get_db()
    partners = await db.commission_partners.find({}, {"_id": 0}).to_list(1000)
    return [CommissionPartner(**p) for p in partners]


@router.put("/commission-partners/{partner_id}", response_model=CommissionPartner)
async def update_commission_partner(partner_id: str, partner_data: CommissionPartnerCreate, current_user: User = Depends(get_current_user)):
    """Update a commission partner"""
    db = get_db()
    
    existing = await db.commission_partners.find_one({"id": partner_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Commission partner not found")
    
    await db.commission_partners.update_one(
        {"id": partner_id},
        {"$set": partner_data.dict()}
    )
    
    partner = await db.commission_partners.find_one({"id": partner_id}, {"_id": 0})
    return CommissionPartner(**partner)


@router.delete("/commission-partners/{partner_id}")
async def delete_commission_partner(partner_id: str, current_user: User = Depends(get_current_user)):
    """Delete a commission partner (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.commission_partners.delete_one({"id": partner_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Commission partner not found")
    return {"message": "Commission partner deleted successfully"}


# ============================================================================
# COMMISSION ROUTES
# ============================================================================

@router.post("/commissions", response_model=Commission)
async def create_commission(commission_data: CommissionCreate, current_user: User = Depends(get_current_user)):
    """Create a new commission"""
    db = get_db()
    
    # Get partner and invoice
    partner = await db.commission_partners.find_one({"id": commission_data.partner_id})
    if not partner:
        raise HTTPException(status_code=404, detail="Commission partner not found")
    
    invoice = await db.invoices.find_one({"id": commission_data.invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    invoice_obj = Invoice(**invoice)
    
    # Calculate commission
    commission_rate = commission_data.commission_rate or partner.get("commission_rate_new") or partner.get("commission_rate", 3)
    commission_amount = calculate_commission(
        invoice_obj.gross_total,
        commission_rate,
        partner.get("commission_type", "percentage")
    )
    
    # Determine period
    invoice_date = invoice_obj.invoice_date
    period_start = invoice_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    if invoice_date.month == 12:
        period_end = invoice_date.replace(year=invoice_date.year + 1, month=1, day=1) - timedelta(seconds=1)
    else:
        period_end = invoice_date.replace(month=invoice_date.month + 1, day=1) - timedelta(seconds=1)
    
    commission = Commission(
        partner_id=commission_data.partner_id,
        invoice_id=commission_data.invoice_id,
        customer_id=invoice_obj.customer_id,
        commission_amount=commission_amount,
        commission_rate=commission_rate,
        invoice_amount=invoice_obj.gross_total,
        period_start=period_start,
        period_end=period_end
    )
    
    await db.commissions.insert_one(commission.dict())
    return commission


@router.get("/commissions", response_model=List[Commission])
async def get_commissions(current_user: User = Depends(get_current_user)):
    """Get all commissions"""
    db = get_db()
    commissions = await db.commissions.find({}, {"_id": 0}).sort("commission_date", -1).to_list(1000)
    return [Commission(**c) for c in commissions]


@router.get("/commissions/by-partner/{partner_id}", response_model=List[Commission])
async def get_commissions_by_partner(partner_id: str, current_user: User = Depends(get_current_user)):
    """Get commissions for a specific partner"""
    db = get_db()
    commissions = await db.commissions.find({"partner_id": partner_id}, {"_id": 0}).sort("commission_date", -1).to_list(1000)
    return [Commission(**c) for c in commissions]


@router.get("/commissions/report/{partner_id}")
async def get_commission_report(partner_id: str, period_start: str = None, period_end: str = None, current_user: User = Depends(get_current_user)):
    """Generate commission report for a partner"""
    from datetime import timedelta
    db = get_db()
    
    partner = await db.commission_partners.find_one({"id": partner_id})
    if not partner:
        raise HTTPException(status_code=404, detail="Commission partner not found")
    
    if not period_start or not period_end:
        now = datetime.now(timezone.utc)
        period_start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        next_month = period_start_date + timedelta(days=32)
        period_end_date = next_month.replace(day=1) - timedelta(days=1)
    else:
        period_start_date = datetime.fromisoformat(period_start)
        period_end_date = datetime.fromisoformat(period_end)
    
    commissions = await db.commissions.find({
        "partner_id": partner_id,
        "commission_date": {"$gte": period_start_date, "$lte": period_end_date}
    }, {"_id": 0}).to_list(1000)
    
    total_commission = sum(c.get("commission_amount", 0) for c in commissions)
    total_sales = sum(c.get("invoice_amount", 0) for c in commissions)
    
    detailed_commissions = []
    for commission in commissions:
        invoice = await db.invoices.find_one({"id": commission.get("invoice_id")}, {"_id": 0})
        customer = await db.customers.find_one({"id": commission.get("customer_id")}, {"_id": 0})
        
        customer_name = "Unknown"
        if customer:
            customer_name = customer.get("company_name") or f"{customer.get('first_name', '')} {customer.get('last_name', '')}"
        
        detailed_commissions.append({
            **commission,
            "invoice_number": invoice.get("invoice_number") if invoice else "Unknown",
            "customer_name": customer_name
        })
    
    return {
        "partner": {k: v for k, v in partner.items() if k != "_id"},
        "period_start": period_start_date.isoformat(),
        "period_end": period_end_date.isoformat(),
        "total_commission": total_commission,
        "total_sales": total_sales,
        "commission_count": len(commissions),
        "commissions": detailed_commissions
    }


# ============================================================================
# INVOICE PDF & E-INVOICE ROUTES
# ============================================================================

@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Generate PDF for invoice"""
    from fastapi.responses import FileResponse
    from services import pdf_service
    
    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    customer_data = None
    if invoice.get("customer_id"):
        customer_data = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})
    
    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    # Load product settings for translation of specs
    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    articles = await db.articles.find({}, {"_id": 0}).to_list(1000)
    pdf_service.set_translation_data(product_settings, articles)

    # Load dynamic Product-Templates for positions
    from .helpers import load_templates_for_items
    templates_map = await load_templates_for_items(invoice.get('items') or [])
    pdf_service.set_templates_data(templates_map)
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))
    
    html_content = pdf_service.generate_invoice_html(invoice, customer_data)
    is_storno = invoice.get('is_storno', False)
    prefix = "Stornorechnung" if is_storno else "Rechnung"
    pdf_path = pdf_service.generate_pdf(html_content, f"invoice_{invoice['invoice_number']}.pdf", "/tmp/invoices")
    
    return FileResponse(
        path=pdf_path,
        filename=f"{prefix}_{invoice['invoice_number']}.pdf",
        media_type="application/pdf"
    )


@router.put("/invoices/{invoice_id}/status")
async def update_invoice_status(invoice_id: str, status_data: dict, current_user: User = Depends(get_current_user)):
    """Update invoice status"""
    from models import InvoiceStatus
    
    db = get_db()
    status = status_data.get("status")
    if not status:
        raise HTTPException(status_code=400, detail="Status is required")
    
    # Storniert-Status nur über den Storno-Endpoint setzen
    if status == "storniert":
        raise HTTPException(status_code=400, detail="Stornierung bitte über den Storno-Endpoint durchführen")
    
    try:
        invoice_status = InvoiceStatus(status)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid status")
    
    result = await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {"status": invoice_status.value, "updated_at": datetime.now(timezone.utc)}}
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    return {"message": "Invoice status updated successfully"}


@router.post("/invoices/{invoice_id}/storno")
async def create_storno_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Storniert eine Rechnung und erstellt eine zugehörige Storno-Rechnung.
    
    - Originalrechnung bekommt Status 'storniert'
    - Storno-Rechnung wird mit eigenem Nummernkreis (SR-YYYY-NNNNN) erstellt
    - Storno-Rechnung hat gleiche Positionen mit negativen Beträgen
    - Beide Rechnungen werden gegenseitig verlinkt
    """
    db = get_db()
    
    original = await db.invoices.find_one({"id": invoice_id})
    if not original:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    
    # Prüfen ob bereits storniert
    if original.get("status") == "storniert":
        raise HTTPException(status_code=400, detail="Rechnung ist bereits storniert")
    if original.get("is_storno"):
        raise HTTPException(status_code=400, detail="Eine Storno-Rechnung kann nicht erneut storniert werden")
    
    original_obj = Invoice(**original)
    storno_number = await generate_storno_number()
    
    # Storno-Items: gleiche Positionen mit negativen Beträgen
    storno_items = []
    for item in original_obj.items:
        storno_item = InvoiceItem(
            article_id=item.article_id,
            article_name=item.article_name,
            article_number=item.article_number,
            description=item.description,
            quantity=item.quantity,
            price_per_1000=-abs(item.price_per_1000),
            total_price=-abs(item.total_price) if item.total_price else 0,
            tax_rate=item.tax_rate,
            width=item.width,
            length=item.length,
            weight_per_1000=item.weight_per_1000,
            material=item.material,
            material_thickness=item.material_thickness,
            compound_materials=item.compound_materials,
            print_sides=item.print_sides,
            color_count=item.color_count,
        )
        storno_items.append(storno_item)
    
    storno_invoice = Invoice(
        invoice_number=storno_number,
        invoice_type=original_obj.invoice_type,
        status=InvoiceStatus.SENT,
        customer_id=original_obj.customer_id,
        supplier_id=original_obj.supplier_id,
        due_date=original_obj.due_date,
        payment_terms=original_obj.payment_terms,
        items=storno_items,
        notes=f"Storno zu Rechnung {original_obj.invoice_number}",
        internal_reference=original_obj.internal_reference,
        delivery_note_number=original_obj.delivery_note_number,
        ordered_by=original_obj.ordered_by,
        ordered_date=original_obj.ordered_date,
        customer_vat_id=original_obj.customer_vat_id,
        delivery_terms=original_obj.delivery_terms,
        payment_method_text=original_obj.payment_method_text,
        delivery_address_name=original_obj.delivery_address_name,
        delivery_address_street=original_obj.delivery_address_street,
        delivery_address_city=original_obj.delivery_address_city,
        delivery_address_country=original_obj.delivery_address_country,
        foil_weight=original_obj.foil_weight,
        order_confirmation_id=original_obj.order_confirmation_id,
        storno_of_invoice_id=original_obj.id,
        storno_of_invoice_number=original_obj.invoice_number,
        is_storno=True,
        created_by=current_user.id,
    )
    
    await db.invoices.insert_one(storno_invoice.dict())
    
    # Original-Rechnung auf 'storniert' setzen und Storno-Referenz verlinken
    await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {
            "status": "storniert",
            "storno_invoice_id": storno_invoice.id,
            "storno_invoice_number": storno_number,
            "updated_at": datetime.now(timezone.utc).isoformat()
        }}
    )
    
    return InvoiceResponse(
        **storno_invoice.dict(),
        net_total=storno_invoice.net_total,
        tax_total=storno_invoice.tax_total,
        gross_total=storno_invoice.gross_total
    )



@router.get("/invoices/{invoice_id}/payment-info")
async def get_payment_info(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Zahlungsinformationen für eine Rechnung abrufen.
    
    Berechnet automatisch:
    - Skonto-Fähigkeit (innerhalb der Frist?)
    - Erwarteter Zahlbetrag (mit/ohne Skonto)
    - Offene Gutschriften des Kunden
    - Bereits geleistete (Teil-)Zahlungen
    """
    db = get_db()
    
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    
    inv_obj = Invoice(**invoice)
    gross_total = inv_obj.gross_total
    now = datetime.now(timezone.utc)
    
    # Skonto-Berechnung
    skonto_days = invoice.get("skonto_days")
    skonto_pct = invoice.get("skonto_percentage") or 0
    skonto_deadline_str = invoice.get("skonto_deadline")
    
    within_skonto = False
    skonto_amount = 0.0
    if skonto_days and skonto_pct and skonto_deadline_str:
        try:
            skonto_deadline = datetime.fromisoformat(skonto_deadline_str.replace("Z", "+00:00"))
            within_skonto = now <= skonto_deadline
        except (ValueError, TypeError):
            pass
        skonto_amount = round(gross_total * (skonto_pct / 100), 2)
    
    # Bereits geleistete Zahlungen
    payments = invoice.get("payments", [])
    total_paid = sum(p.get("amount", 0) for p in payments)
    
    # Bereits verrechnete Gutschriften für diese Rechnung
    settled_credits = []
    settled_credit_total = 0.0
    settled_cns = await db.credit_notes.find(
        {"settled_invoice_id": invoice_id, "settlement_status": "verrechnet"},
        {"_id": 0}
    ).to_list(100)
    for cn in settled_cns:
        cn_items = cn.get("items", [])
        cn_gross = sum(
            ((it.get("total_price") or ((it.get("quantity", 0) / 1000) * it.get("price_per_1000", 0))) * (1 + (it.get("tax_rate", 19) / 100)))
            for it in cn_items
        )
        settled_credits.append({
            "id": cn["id"],
            "credit_note_number": cn.get("credit_note_number"),
            "amount": round(cn_gross, 2),
            "settled_date": cn.get("settled_date"),
        })
        settled_credit_total += cn_gross
    
    # Offene Gutschriften des Kunden
    customer_id = invoice.get("customer_id")
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0}) if customer_id else None
    customer_payment_method = (customer.get("payment_method") or "bank_transfer") if customer else "bank_transfer"
    open_credits = []
    total_credit = 0.0
    if customer_id:
        cns = await db.credit_notes.find(
            {"customer_id": customer_id, "settlement_status": "offen"},
            {"_id": 0}
        ).to_list(100)
        for cn in cns:
            cn_items = cn.get("items", [])
            cn_gross = sum(
                ((it.get("total_price") or ((it.get("quantity", 0) / 1000) * it.get("price_per_1000", 0))) * (1 + (it.get("tax_rate", 19) / 100)))
                for it in cn_items
            )
            open_credits.append({
                "id": cn["id"],
                "credit_note_number": cn.get("credit_note_number"),
                "amount": round(cn_gross, 2),
            })
            total_credit += cn_gross
    
    remaining = gross_total - total_paid
    expected_with_skonto = remaining - skonto_amount if within_skonto else remaining
    
    return {
        "invoice_id": invoice_id,
        "invoice_number": invoice.get("invoice_number"),
        "gross_total": gross_total,
        "skonto_days": skonto_days,
        "skonto_percentage": skonto_pct,
        "skonto_deadline": skonto_deadline_str,
        "within_skonto": within_skonto,
        "skonto_amount": skonto_amount,
        "total_paid": round(total_paid, 2),
        "remaining_amount": round(remaining, 2),
        "expected_with_skonto": round(expected_with_skonto, 2),
        "expected_without_skonto": round(remaining, 2),
        "open_credits": open_credits,
        "total_open_credit": round(total_credit, 2),
        "payments": payments,
        "settled_credits": settled_credits,
        "settled_credit_total": round(settled_credit_total, 2),
        # Vorkasse-Info
        "is_vorkasse": invoice.get("is_vorkasse", False),
        "vorkasse_amount": invoice.get("vorkasse_amount"),
        "is_final_invoice": invoice.get("is_final_invoice", False),
        "vorkasse_invoice_number": invoice.get("vorkasse_invoice_number"),
        "vorkasse_difference": invoice.get("vorkasse_difference"),
        "customer_payment_method": customer_payment_method,
    }


@router.post("/invoices/{invoice_id}/confirm-payment")
async def confirm_payment(invoice_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Zahlung bestätigen (Voll- oder Teilzahlung).
    
    Body: {
        "amount": float,           # Gezahlter Betrag
        "skonto_applied": bool,    # Skonto abgezogen?
        "date": "2026-04-05",      # Zahlungsdatum (optional, default: heute)
        "notes": "...",            # Freitext
        "credit_note_ids": ["..."] # Verrechnung mit Gutschriften (optional)
        "is_full_payment": bool    # true = Rechnung komplett bezahlt setzen
    }
    """
    db = get_db()
    
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    
    amount = data.get("amount", 0)
    skonto_applied = data.get("skonto_applied", False)
    payment_date = data.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    notes = data.get("notes", "")
    credit_note_ids = data.get("credit_note_ids", [])
    is_full_payment = data.get("is_full_payment", True)
    payment_method = data.get("payment_method", "")
    
    # Skonto-Betrag berechnen
    inv_obj = Invoice(**invoice)
    gross = inv_obj.gross_total
    skonto_pct = invoice.get("skonto_percentage") or 0
    skonto_amount = round(gross * (skonto_pct / 100), 2) if skonto_applied else 0
    
    # Gutschrift-Beträge berechnen
    credit_total = 0.0
    if credit_note_ids:
        for cn_id in credit_note_ids:
            cn = await db.credit_notes.find_one({"id": cn_id, "settlement_status": "offen"}, {"_id": 0})
            if cn:
                cn_items = cn.get("items", [])
                cn_gross = sum(
                    ((it.get("total_price") or ((it.get("quantity", 0) / 1000) * it.get("price_per_1000", 0))) * (1 + (it.get("tax_rate", 19) / 100)))
                    for it in cn_items
                )
                credit_total += cn_gross
    
    # Neue Zahlung zur Zahlungsliste hinzufügen
    payment_entry = {
        "date": payment_date,
        "amount": amount,
        "credit_amount": round(credit_total, 2),
        "skonto_applied": skonto_applied,
        "skonto_amount": skonto_amount,
        "payment_method": payment_method,
        "notes": notes,
        "credit_note_ids": credit_note_ids,
        "created_by": current_user.id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    
    payments = invoice.get("payments", [])
    payments.append(payment_entry)
    total_paid = sum(p.get("amount", 0) + p.get("credit_amount", 0) for p in payments)
    total_paid += sum(p.get("skonto_amount", 0) for p in payments if p.get("skonto_applied"))
    
    update = {
        "payments": payments,
        "paid_amount": total_paid,
        "paid_date": payment_date,
        "skonto_applied": skonto_applied,
        "skonto_amount": skonto_amount,
        "payment_notes": notes,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    
    if credit_note_ids:
        existing_ids = invoice.get("applied_credit_note_ids", [])
        update["applied_credit_note_ids"] = list(set(existing_ids + credit_note_ids))
        # Gutschriften als verrechnet markieren
        for cn_id in credit_note_ids:
            await db.credit_notes.update_one(
                {"id": cn_id, "settlement_status": "offen"},
                {"$set": {
                    "settlement_status": "verrechnet",
                    "settlement_type": "verrechnung",
                    "settled_invoice_id": invoice_id,
                    "settled_invoice_number": invoice.get("invoice_number"),
                    "settled_date": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat(),
                }}
            )
    
    if is_full_payment:
        update["status"] = "paid"
    
    await db.invoices.update_one({"id": invoice_id}, {"$set": update})
    
    return {
        "message": "Zahlung bestätigt",
        "total_paid": total_paid,
        "skonto_amount": skonto_amount,
        "status": update.get("status", invoice.get("status")),
    }



@router.post("/invoices/{invoice_id}/mark-vorkasse")
async def mark_invoice_as_vorkasse(invoice_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Rechnung als Vorkasse markieren und Vorauszahlung vermerken.
    
    Body: { "vorkasse_amount": float, "vorkasse_paid_date": "2026-04-05" }
    """
    db = get_db()
    
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    
    vorkasse_amount = data.get("vorkasse_amount", 0)
    paid_date = data.get("vorkasse_paid_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    update = {
        "is_vorkasse": True,
        "vorkasse_amount": vorkasse_amount,
        "paid_amount": vorkasse_amount,
        "paid_date": paid_date,
        "status": "paid",
        "payments": invoice.get("payments", []) + [{
            "date": paid_date,
            "amount": vorkasse_amount,
            "skonto_applied": False,
            "skonto_amount": 0,
            "notes": "Vorkasse",
            "credit_note_ids": [],
            "created_by": current_user.id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    
    await db.invoices.update_one({"id": invoice_id}, {"$set": update})
    return {"message": "Vorkasse vermerkt", "vorkasse_amount": vorkasse_amount}


@router.post("/invoices/{invoice_id}/create-final-invoice")
async def create_final_invoice(invoice_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Schlussrechnung erstellen nach Wareneingang (bei Vorkasse).
    
    Berechnet die Differenz zwischen tatsächlichem Warenwert und Vorkasse-Betrag.
    Body: { "final_items": [...], "notes": "..." }
    
    Falls final_items nicht angegeben, werden die Originalpositionen übernommen.
    """
    db = get_db()
    
    vorkasse_invoice = await db.invoices.find_one({"id": invoice_id})
    if not vorkasse_invoice:
        raise HTTPException(status_code=404, detail="Vorkasse-Rechnung nicht gefunden")
    if not vorkasse_invoice.get("is_vorkasse"):
        raise HTTPException(status_code=400, detail="Rechnung ist keine Vorkasse-Rechnung")
    
    vorkasse_amount = vorkasse_invoice.get("vorkasse_amount") or vorkasse_invoice.get("paid_amount") or 0
    
    # Items für Schlussrechnung
    final_items_data = data.get("final_items")
    if final_items_data:
        items = [InvoiceItem(**it) for it in final_items_data]
    else:
        items = [InvoiceItem(**it) for it in vorkasse_invoice.get("items", [])]
    
    # Warenwert berechnen
    final_gross = sum(
        ((it.total_price or ((it.quantity / 1000) * it.price_per_1000)) * (1 + (it.tax_rate or 19) / 100))
        for it in items
    )
    final_gross = round(final_gross, 2)
    
    difference = round(final_gross - vorkasse_amount, 2)
    
    from models import InvoiceType
    inv_type = vorkasse_invoice.get("invoice_type", "outgoing")
    try:
        inv_type_enum = InvoiceType(inv_type)
    except (ValueError, KeyError):
        inv_type_enum = InvoiceType.OUTGOING
    
    invoice_number = await generate_invoice_number(inv_type_enum)
    pt = vorkasse_invoice.get("payment_terms", "net_30")
    try:
        from models import PaymentTerms
        pt_enum = PaymentTerms(pt)
    except (ValueError, KeyError):
        from models import PaymentTerms
        pt_enum = PaymentTerms.NET_30
    due_date = calculate_due_date(
        pt_enum,
        datetime.now(timezone.utc)
    )
    
    final_invoice = Invoice(
        invoice_number=invoice_number,
        invoice_type=vorkasse_invoice.get("invoice_type", "outgoing"),
        customer_id=vorkasse_invoice["customer_id"],
        due_date=due_date,
        payment_terms=pt_enum,
        items=items,
        notes=data.get("notes") or f"Schlussrechnung zu Vorkasse {vorkasse_invoice.get('invoice_number')}",
        order_confirmation_id=vorkasse_invoice.get("order_confirmation_id"),
        is_final_invoice=True,
        vorkasse_invoice_id=invoice_id,
        vorkasse_invoice_number=vorkasse_invoice.get("invoice_number"),
        vorkasse_amount=vorkasse_amount,
        final_amount=final_gross,
        vorkasse_difference=difference,
        created_by=current_user.id,
    )
    
    # Skonto für Schlussrechnung
    skonto_cfg = get_skonto_config(final_invoice.payment_terms)
    if skonto_cfg["skonto_days"]:
        final_invoice.skonto_days = skonto_cfg["skonto_days"]
        final_invoice.skonto_percentage = skonto_cfg["skonto_percentage"]
        final_invoice.skonto_deadline = (datetime.now(timezone.utc) + timedelta(days=skonto_cfg["skonto_days"])).isoformat()
    
    # Vorkasse als already paid vermerken
    if vorkasse_amount > 0:
        final_invoice.payments = [{
            "date": vorkasse_invoice.get("paid_date", datetime.now(timezone.utc).strftime("%Y-%m-%d")),
            "amount": vorkasse_amount,
            "skonto_applied": False,
            "skonto_amount": 0,
            "notes": f"Verrechnung Vorkasse {vorkasse_invoice.get('invoice_number')}",
            "credit_note_ids": [],
            "created_by": current_user.id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }]
        final_invoice.paid_amount = vorkasse_amount
    
    await db.invoices.insert_one(final_invoice.dict())
    
    # Vorkasse-Rechnung mit Schlussrechnung verlinken
    await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {
            "vorkasse_invoice_id": final_invoice.id,
            "vorkasse_invoice_number": final_invoice.invoice_number,
            "is_final_invoice": False,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }}
    )
    
    return {
        "message": "Schlussrechnung erstellt",
        "invoice_id": final_invoice.id,
        "invoice_number": final_invoice.invoice_number,
        "final_amount": final_gross,
        "vorkasse_amount": vorkasse_amount,
        "difference": difference,
        "difference_label": "Nachzahlung" if difference > 0 else "Gutschrift" if difference < 0 else "Ausgeglichen",
    }


# ============================================================================
# ARTICLE DESCRIPTION BUILDER (like AB-PDF format)
# ============================================================================

FINISH_MAP = {"matte": "MATT", "glossy": "GLÄNZEND", "semi_gloss": "HALBGLÄNZEND"}
SIDES_MAP = {"one_sided": "1-seitig", "two_sided": "2-seitig"}
EXTRA_DIM_FIELDS = [
    ('bottom_width', 'Breite unten'), ('bottom_fold', 'Bodenfalte'),
    ('header_size', 'Header'), ('side_pocket', 'Seitentasche'),
    ('folds', 'Falten'), ('flap', 'Klappe'),
]

async def resolve_article_number(item: dict, db) -> str:
    """Resolve article_number from item fields or articles collection."""
    # 1. Direct field
    art_nr = item.get("article_number") or item.get("variant_article_number") or ""
    if art_nr:
        return art_nr
    # 2. variant_number often IS the article number (e.g. "3147378")
    variant_number = item.get("variant_number") or ""
    if variant_number:
        return variant_number
    # 3. Look up from articles collection by variant_id
    variant_id = item.get("variant_id")
    art_id = item.get("article_id")
    if art_id and db is not None:
        article = await db.articles.find_one({"id": art_id}, {"_id": 0, "article_number": 1, "variants": 1})
        if article:
            if article.get("article_number"):
                return article["article_number"]
            # Find variant by id
            if variant_id:
                for v in (article.get("variants") or []):
                    if v.get("id") == variant_id:
                        return v.get("article_number_7") or v.get("name", "")
            # Fallback: first variant
            variants = article.get("variants") or []
            if variants:
                return variants[0].get("article_number_7") or variants[0].get("name", "")
    return ""


async def build_article_description(item: dict, db=None) -> str:
    """Build a human-readable article description text from item properties,
    matching the format used in AB-PDF positions."""
    # Load product settings for label translations
    ps = {}
    if db is not None:
        ps = (await db.product_settings.find_one({}, {"_id": 0})) or {}

    def label(prop_key, val):
        """Look up display label from product settings, fallback to raw value"""
        if not val:
            return None
        for entry in ps.get(prop_key, []):
            if entry.get('value') == val or entry.get('value', '').lower() == str(val).lower():
                return entry.get('label', val)
        return val

    lines = []

    # 1. Dimensions
    w, ln = item.get('width'), item.get('length')
    if w or ln:
        lines.append(f"{w or '-'} x {ln or '-'} mm")

    # Extra dimensions
    extras = []
    for field, lbl in EXTRA_DIM_FIELDS:
        v = item.get(field)
        if v:
            extras.append(f"{lbl}: {v} mm")
    if extras:
        lines.append(" | ".join(extras))

    # 2. Weight
    weight = item.get('weight_per_1000')
    if weight:
        lines.append(f"{weight} kg/1.000")

    # 3. Material + thickness
    mat = item.get('material')
    if mat:
        mat_display = label('material_types', mat) or mat.upper()
        thickness = item.get('material_thickness')
        mat_str = mat_display
        if thickness:
            mat_str += f" {thickness} µ"
        # Material-Optik anhängen, falls vorhanden
        mat_look = item.get('material_look')
        if mat_look:
            mat_look_label = label('material_look_options', mat_look) or mat_look
            mat_str += f", {mat_look_label}"
        lines.append(mat_str)
    elif item.get('material_look'):
        # Falls kein Material, aber Optik gesetzt
        ml = item.get('material_look')
        lines.append(label('material_look_options', ml) or ml)

    # Compound materials
    for cm in (item.get('compound_materials') or []):
        cm_mat = cm.get('material', '')
        cm_display = label('material_types', cm_mat) or cm_mat.upper()
        cm_thick = cm.get('thickness')
        if cm_mat and cm_thick:
            lines.append(f"+ {cm_display} {cm_thick} µ")

    # 4. Print
    print_parts = []
    ps_val = item.get('print_sides')
    if ps_val and ps_val not in ('', 'none', 'null'):
        # Zuerst das Label aus Einstellungen → Produkt (Slugs wie `ds1`),
        # `SIDES_MAP` nur noch als Fallback für Altdaten mit `one_sided`.
        print_parts.append(label('print_sides_options', ps_val) or SIDES_MAP.get(ps_val, ps_val))
    cc = item.get('color_count')
    if cc and str(cc) != '0':
        # Konfiguriertes Label steht für sich, nur reine Zahlen bekommen „Farben"
        # – sonst entstünde „fz2 Farben". Spiegel von pdf_service.
        cc_label = label('color_count_options', cc)
        print_parts.append(cc_label or f"{cc} Farben")
    pm = item.get('print_motif')
    if pm:
        pm_label = label('print_motif_options', pm) or pm
        print_parts.append(f"Motiv: {pm_label}")
    if print_parts:
        lines.append(' / '.join(print_parts))

    # 5. Dynamische Produkt-Template-Werte (ersetzt obsolete statische Eigenschaften)
    template_id = item.get('template_id')
    template_version = item.get('template_version')
    template_values = item.get('template_values') or {}
    if template_id and template_values and db is not None:
        tpl = None
        try:
            if template_version is not None:
                tpl = await db.product_template_versions.find_one(
                    {"template_id": template_id, "version": int(template_version)},
                    {"_id": 0},
                )
            if not tpl:
                tpl = await db.product_templates.find_one({"id": template_id}, {"_id": 0})
        except Exception:
            tpl = None

        def resolve_single(field, val):
            """Resolve a single plain value (no alternatives-handling). Returns string."""
            if val is None or val == '' or (isinstance(val, list) and not val):
                return None
            ftype = (field or {}).get('type')
            if ftype == 'toggle':
                return 'Ja' if val else 'Nein'
            if ftype == 'select':
                for opt in (field.get('options') or []):
                    if str(opt.get('value')) == str(val):
                        return str(opt.get('label') or val)
                return str(val)
            if ftype == 'multiselect' and isinstance(val, list):
                labels = []
                opts = (field or {}).get('options') or []
                for v in val:
                    match = next((o.get('label') for o in opts if str(o.get('value')) == str(v)), None)
                    labels.append(str(match or v))
                return ', '.join(labels)
            return str(val)

        fields_schema = sorted((tpl or {}).get('fields') or [], key=lambda f: f.get('order') or 0) if tpl else []
        # Fallback: unknown schema -> render raw key-values
        if not fields_schema:
            for k, v in template_values.items():
                # Resolve alternatives-struct -> only primary (invoices always post-approval)
                raw = v.get('primary') if isinstance(v, dict) and 'primary' in v else v
                rendered = resolve_single(None, raw)
                if rendered:
                    lines.append(f"{k}: {rendered}")
        else:
            for f in fields_schema:
                key = f.get('key')
                if key not in template_values:
                    continue
                raw = template_values[key]
                if isinstance(raw, dict) and 'primary' in raw:
                    raw = raw.get('primary')
                rendered = resolve_single(f, raw)
                if rendered is None or rendered == '':
                    continue
                lines.append(f"{f.get('label') or key}: {rendered}")

    return '\n'.join(lines)


# ============================================================================
# PREFILL INVOICE FROM DELIVERY NOTE
# ============================================================================

@router.get("/invoices/prefill-from-delivery-note/{note_id}")
async def prefill_invoice_from_delivery_note(note_id: str, current_user: User = Depends(get_current_user)):
    """Collect data from Delivery Note -> Packing Items -> Running Sheet -> AB -> Customer
    to prefill an invoice creation form."""
    db = get_db()

    dn = await db.delivery_notes.find_one({"id": note_id}, {"_id": 0})
    if not dn:
        raise HTTPException(status_code=404, detail="Lieferschein nicht gefunden")

    # Load packing items
    packing_items = []
    for pi_id in (dn.get("packing_item_ids") or []):
        pi = await db.packing_items.find_one({"id": pi_id}, {"_id": 0})
        if pi:
            packing_items.append(pi)

    # Resolve IDs from packing items if not on delivery note
    customer_id = dn.get("customer_id")
    ab_id = dn.get("order_confirmation_id")
    rs_id = dn.get("running_sheet_id")
    if packing_items:
        if not customer_id:
            customer_id = packing_items[0].get("customer_id")
        if not ab_id:
            ab_id = packing_items[0].get("order_confirmation_id")
        if not rs_id:
            rs_id = packing_items[0].get("running_sheet_id")

    customer = None
    if customer_id:
        customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})

    # Load running sheet
    running_sheet = None
    if rs_id:
        running_sheet = await db.running_sheets.find_one({"id": rs_id}, {"_id": 0})

    # Load AB
    ab = None
    if ab_id:
        ab = await db.order_confirmations.find_one({"id": ab_id}, {"_id": 0})

    # Build invoice items from packing items (quantity from pack list)
    invoice_items = []
    for pi in packing_items:
        # Try to match with AB position for pricing + details
        ab_item = None
        if ab and ab.get("items"):
            art_id = pi.get("article_id")
            var_id = pi.get("variant_id")
            for abi in ab["items"]:
                # Match by variant_id first (most specific), then article_id
                if var_id and abi.get("variant_id") == var_id:
                    ab_item = abi
                    break
                if abi.get("article_id") == art_id:
                    ab_item = abi
                    # Don't break - keep looking for variant match

        qty = pi.get("quantity_packed") or pi.get("quantity") or 0
        p1000 = 0
        total = 0
        if ab_item:
            p1000 = ab_item.get("price_per_1000") or ab_item.get("unit_price") or 0
            if p1000 and qty:
                total = round((qty / 1000) * p1000, 2)

        src = ab_item or pi
        item = {
            "article_id": pi.get("article_id", ""),
            "article_name": pi.get("article_name", ""),
            "article_number": pi.get("article_number") or (ab_item or {}).get("article_number", ""),
            "variant_id": pi.get("variant_id") or (ab_item or {}).get("variant_id", ""),
            "variant_number": pi.get("variant_number") or (ab_item or {}).get("variant_number", ""),
            "quantity": qty,
            "price_per_1000": p1000,
            "total_price": total,
            "tax_rate": 19.0,
            "width": src.get("width"),
            "length": src.get("length"),
            "weight_per_1000": src.get("weight_per_1000"),
            "material": src.get("material"),
            "material_thickness": src.get("material_thickness"),
            "material_look": src.get("material_look"),
            "compound_materials": src.get("compound_materials"),
            "print_sides": src.get("print_sides"),
            "color_count": src.get("color_count"),
            "print_motif": src.get("print_motif"),
            "bottom_width": src.get("bottom_width"),
            "bottom_fold": src.get("bottom_fold"),
            "header_size": src.get("header_size"),
            "side_pocket": src.get("side_pocket"),
            "folds": src.get("folds"),
            "flap": src.get("flap"),
            "cliche_costs": src.get("cliche_costs"),
            # Produkt-Template (dynamic)
            "template_id": src.get("template_id"),
            "template_version": src.get("template_version"),
            "template_values": src.get("template_values") or {},
        }
        invoice_items.append(item)

    # If no packing items, fallback to AB items
    if not invoice_items and ab and ab.get("items"):
        for abi in ab["items"]:
            qty = abi.get("quantity", 0)
            p1000 = abi.get("price_per_1000") or abi.get("unit_price") or 0
            total = round((qty / 1000) * p1000, 2) if p1000 and qty else 0
            item = {
                "article_id": abi.get("article_id", ""),
                "article_name": abi.get("article_name", ""),
                "article_number": abi.get("article_number", ""),
                "variant_id": abi.get("variant_id", ""),
                "variant_number": abi.get("variant_number", ""),
                "quantity": qty,
                "price_per_1000": p1000,
                "total_price": total,
                "tax_rate": 19.0,
                "width": abi.get("width"),
                "length": abi.get("length"),
                "weight_per_1000": abi.get("weight_per_1000"),
                "material": abi.get("material"),
                "material_thickness": abi.get("material_thickness"),
                "material_look": abi.get("material_look"),
                "compound_materials": abi.get("compound_materials"),
                "print_sides": abi.get("print_sides"),
                "color_count": abi.get("color_count"),
                "print_motif": abi.get("print_motif"),
                "bottom_width": abi.get("bottom_width"),
                "bottom_fold": abi.get("bottom_fold"),
                "header_size": abi.get("header_size"),
                "side_pocket": abi.get("side_pocket"),
                "folds": abi.get("folds"),
                "flap": abi.get("flap"),
                "cliche_costs": abi.get("cliche_costs"),
                # Produkt-Template (dynamic)
                "template_id": abi.get("template_id"),
                "template_version": abi.get("template_version"),
                "template_values": abi.get("template_values") or {},
            }
            invoice_items.append(item)

    # Third fallback: use delivery note own items
    if not invoice_items and dn.get("items"):
        for dni in dn["items"]:
            invoice_items.append({
                "article_id": dni.get("article_id", ""),
                "article_name": dni.get("article_name", ""),
                "article_number": dni.get("article_number", ""),
                "quantity": dni.get("quantity", 0),
                "price_per_1000": 0,
                "total_price": 0,
                "tax_rate": 19.0,
            })

    # Delivery address from recipient
    da_name = dn.get("recipient_name", "")
    da_street = dn.get("recipient_address", "")
    da_city = f'{dn.get("recipient_zip", "")} {dn.get("recipient_city", "")}'.strip()
    da_country = dn.get("recipient_country", "")

    # Payment terms from running sheet or customer
    payment_text = ""
    delivery_terms = ""
    ordered_by = ""
    if running_sheet:
        payment_text = running_sheet.get("payment_terms") or running_sheet.get("payment_method_text", "")
        delivery_terms = running_sheet.get("delivery_terms", "")
        ordered_by = running_sheet.get("ordered_by") or running_sheet.get("contact_person", "")

    customer_vat = ""
    if customer:
        customer_vat = customer.get("vat_id") or customer.get("tax_number", "")
        if not delivery_terms:
            delivery_terms = customer.get("delivery_terms", "")
        if not payment_text:
            payment_text = customer.get("payment_terms_text", "")

    # Generate article descriptions and resolve article numbers for all items
    for item in invoice_items:
        item["description"] = await build_article_description(item, db)
        item["article_number"] = await resolve_article_number(item, db)

    return {
        "customer_id": customer_id or "",
        "delivery_note_number": dn.get("delivery_note_number", ""),
        "order_confirmation_id": ab_id or "",
        "ordered_by": ordered_by,
        "ordered_date": (ab or {}).get("confirmation_date") or (ab or {}).get("created_at"),
        "customer_vat_id": customer_vat,
        "delivery_terms": delivery_terms,
        "payment_method_text": payment_text,
        "delivery_address_name": da_name,
        "delivery_address_street": da_street,
        "delivery_address_city": da_city,
        "delivery_address_country": da_country,
        "items": invoice_items,
        "internal_reference": (ab or {}).get("project_number") or (ab or {}).get("reference", ""),
    }


# ============================================================================
# PREFILL INVOICE FROM ORDER CONFIRMATION (AB)
# ============================================================================

@router.get("/invoices/prefill-from-order-confirmation/{confirmation_id}")
async def prefill_invoice_from_order_confirmation(confirmation_id: str, current_user: User = Depends(get_current_user)):
    """Collect data from Order Confirmation (AB) -> Customer to prefill an invoice creation form."""
    db = get_db()

    ab = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not ab:
        raise HTTPException(status_code=404, detail="Auftragsbestätigung nicht gefunden")

    customer_id = ab.get("customer_id")
    customer = None
    if customer_id:
        customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})

    # Build invoice items from AB items
    invoice_items = []
    for abi in (ab.get("items") or []):
        qty = abi.get("quantity", 0)
        p1000 = abi.get("price_per_1000") or abi.get("unit_price") or 0
        total = round((qty / 1000) * p1000, 2) if p1000 and qty else 0
        item = {
            "article_id": abi.get("article_id", ""),
            "article_name": abi.get("article_name", ""),
            "article_number": abi.get("article_number", ""),
            "variant_id": abi.get("variant_id", ""),
            "variant_number": abi.get("variant_number", ""),
            "description": abi.get("description", ""),
            "quantity": qty,
            "price_per_1000": p1000,
            "total_price": total,
            "tax_rate": 19.0,
            "width": abi.get("width"),
            "length": abi.get("length"),
            "weight_per_1000": abi.get("weight_per_1000"),
            "material": abi.get("material"),
            "material_thickness": abi.get("material_thickness"),
            "material_look": abi.get("material_look"),
            "compound_materials": abi.get("compound_materials"),
            "print_sides": abi.get("print_sides"),
            "color_count": abi.get("color_count"),
            "print_motif": abi.get("print_motif"),
            "bottom_width": abi.get("bottom_width"),
            "bottom_fold": abi.get("bottom_fold"),
            "header_size": abi.get("header_size"),
            "side_pocket": abi.get("side_pocket"),
            "folds": abi.get("folds"),
            "flap": abi.get("flap"),
            "cliche_costs": abi.get("cliche_costs"),
            # Produkt-Template (dynamic)
            "template_id": abi.get("template_id"),
            "template_version": abi.get("template_version"),
            "template_values": abi.get("template_values") or {},
        }
        invoice_items.append(item)

    # Delivery address from customer (first delivery address or billing)
    da_name = ""
    da_street = ""
    da_city = ""
    da_country = ""
    if customer:
        delivery_addrs = customer.get("delivery_addresses") or []
        if delivery_addrs:
            addr = delivery_addrs[0]
            da_name = addr.get("company") or addr.get("name") or customer.get("company") or ""
            da_street = addr.get("street", "")
            da_city = f'{addr.get("zip", "")} {addr.get("city", "")}'.strip()
            da_country = addr.get("country", "")
        else:
            billing = customer.get("billing_address") or {}
            da_name = customer.get("company") or f'{customer.get("first_name", "")} {customer.get("last_name", "")}'.strip()
            da_street = billing.get("street", "")
            da_city = f'{billing.get("zip", "")} {billing.get("city", "")}'.strip()
            da_country = billing.get("country", "")

    # Payment info from customer
    payment_text = ""
    delivery_terms = ""
    ordered_by = ""
    customer_vat = ""
    if customer:
        customer_vat = customer.get("vat_id") or customer.get("tax_number", "")
        delivery_terms = customer.get("delivery_terms", "")
        payment_text = customer.get("payment_terms_text", "")

    # Load running sheet for additional info
    running_sheet = None
    quote_id = ab.get("sales_quote_id")
    if quote_id:
        running_sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})
    if running_sheet:
        if not payment_text:
            payment_text = running_sheet.get("payment_terms") or running_sheet.get("payment_method_text", "")
        if not delivery_terms:
            delivery_terms = running_sheet.get("delivery_terms", "")
        if not ordered_by:
            ordered_by = running_sheet.get("ordered_by") or running_sheet.get("contact_person", "")

    # Foil weight from items
    total_weight = 0
    for abi in (ab.get("items") or []):
        w1000 = abi.get("weight_per_1000") or 0
        qty = abi.get("quantity") or 0
        if w1000 and qty:
            total_weight += (qty / 1000) * float(w1000) / 1000  # w1000 is in grams → /1000 for kg
    foil_weight = f"{total_weight:,.3f} kg".replace(",", "X").replace(".", ",").replace("X", ".") if total_weight else ""

    # Generate article descriptions and resolve article numbers for all items
    for item in invoice_items:
        item["description"] = await build_article_description(item, db)
        item["article_number"] = await resolve_article_number(item, db)

    return {
        "customer_id": customer_id or "",
        "order_confirmation_id": confirmation_id,
        "confirmation_number": ab.get("confirmation_number", ""),
        "delivery_note_number": "",
        "ordered_by": ordered_by,
        "ordered_date": ab.get("confirmation_date") or ab.get("created_at"),
        "customer_vat_id": customer_vat,
        "delivery_terms": delivery_terms,
        "payment_method_text": payment_text,
        "delivery_address_name": da_name,
        "delivery_address_street": da_street,
        "delivery_address_city": da_city,
        "delivery_address_country": da_country,
        "foil_weight": foil_weight,
        "items": invoice_items,
        "internal_reference": ab.get("project_number") or ab.get("confirmation_number", ""),
        "transport_costs": ab.get("transport_costs"),
        "transport_provider": ab.get("transport_provider"),
    }


# ============================================================================
# INVOICE EMAIL SEND
# ============================================================================

@router.post("/invoices/{invoice_id}/send-email")
async def send_invoice_email(invoice_id: str, email_data: dict, current_user: User = Depends(get_current_user)):
    """Send invoice via email with PDF attachment"""
    import base64
    from services import email_service, pdf_service

    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")

    recipient_email = email_data.get("recipient_email")
    if not recipient_email:
        raise HTTPException(status_code=400, detail="Empfänger-E-Mail erforderlich")

    subject = email_data.get("subject") or f"Rechnung {invoice['invoice_number']}"
    message = email_data.get("message", "")

    customer_data = None
    if invoice.get("customer_id"):
        customer_data = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
        email_service.set_company_name(company_settings.get("company_name", "Business Central"))

    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    articles = await db.articles.find({}, {"_id": 0}).to_list(1000)
    pdf_service.set_translation_data(product_settings, articles)

    # Load dynamic Product-Templates for positions
    from .helpers import load_templates_for_items
    templates_map = await load_templates_for_items(invoice.get('items') or [])
    pdf_service.set_templates_data(templates_map)
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))

    # Build email HTML
    company_name = (company_settings or {}).get("company_name", "Business Central")
    customer_name = ""
    if customer_data:
        customer_name = customer_data.get("company_name") or customer_data.get("company") or f"{customer_data.get('first_name', '')} {customer_data.get('last_name', '')}".strip()

    email_html = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <div style="padding: 20px; background: #f8f9fa; border-bottom: 3px solid #86154B;">
            <h2 style="color: #86154B; margin: 0;">{company_name}</h2>
        </div>
        <div style="padding: 20px;">
            <p>Sehr geehrte Damen und Herren{f', {customer_name}' if customer_name else ''},</p>
            {f'<p>{message}</p>' if message else '<p>anbei erhalten Sie unsere Rechnung.</p>'}
            <p>Rechnung: <strong>{invoice['invoice_number']}</strong></p>
            <p>Mit freundlichen Grüßen<br>{company_name}</p>
        </div>
    </div>
    """

    # Generate PDF
    pdf_html = pdf_service.generate_invoice_html(invoice, customer_data)
    pdf_bytes = pdf_service.generate_pdf_bytes(pdf_html)

    attachments = [{
        "filename": f"Rechnung_{invoice['invoice_number']}.pdf",
        "content": base64.b64encode(pdf_bytes).decode('utf-8')
    }]

    # Add saved attachments
    for att_id in email_data.get("attachment_ids", []):
        att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
        if att and att.get("file_data"):
            attachments.append({
                "filename": att.get("filename", "attachment.pdf"),
                "content": att["file_data"]
            })

    # Custom attachment
    custom_attachment = email_data.get("custom_attachment")
    if custom_attachment and custom_attachment.get("content"):
        attachments.append({
            "filename": custom_attachment.get("filename", "Anhang.pdf"),
            "content": custom_attachment["content"]
        })

    result = await email_service.send_email(
        to=recipient_email,
        subject=subject,
        html_content=email_html,
        attachments=attachments
    )

    if result.get("success"):
        await db.invoices.update_one(
            {"id": invoice_id},
            {"$set": {"status": "sent", "updated_at": datetime.now(timezone.utc)}}
        )

    return result


@router.get("/einvoice-formats")
async def get_einvoice_formats(current_user: User = Depends(get_current_user)):
    """Get available E-Invoice formats"""
    return {
        "formats": [
            {"value": "xrechnung", "label": "XRechnung (XML)", "description": "Europäischer Standard für öffentliche Auftraggeber"},
            {"value": "zugferd", "label": "ZUGFeRD 2.0 (PDF+XML)", "description": "Deutscher Standard mit PDF und eingebetteter XML"}
        ]
    }


@router.post("/einvoice-upload")
async def upload_einvoice(current_user: User = Depends(get_current_user)):
    """Upload and parse incoming E-Invoice"""
    return {"message": "E-Invoice upload feature will be implemented in next phase"}


@router.get("/invoices/{invoice_id}/einvoice/{format}")
async def get_invoice_einvoice(invoice_id: str, format: str, current_user: User = Depends(get_current_user)):
    """Generate E-Invoice in the requested format (XRechnung XML or ZUGFeRD PDF)."""
    from fastapi.responses import FileResponse, Response
    from services import pdf_service
    from einvoice_generator import create_einvoice_generator
    from .helpers import load_templates_for_items

    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    if format not in ("xrechnung", "zugferd"):
        raise HTTPException(status_code=400, detail="Invalid format. Use 'xrechnung' or 'zugferd'")

    # Load related data
    customer = None
    if invoice.get("customer_id"):
        customer = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})
    company = await db.company_settings.find_one({}, {"_id": 0}) or {}

    generator = create_einvoice_generator()

    # Validate minimal data
    errors = generator.validate(invoice)
    if errors:
        raise HTTPException(status_code=422, detail={"message": "E-Rechnung-Validierung fehlgeschlagen", "errors": errors})

    invoice_number = str(invoice.get("invoice_number") or invoice_id).replace("/", "_")

    if format == "xrechnung":
        xml_bytes = generator.build_xml(invoice, company=company, customer=customer, profile="xrechnung")
        await db.invoices.update_one(
            {"id": invoice_id},
            {"$set": {"e_invoice_generated": True, "e_invoice_generated_at": datetime.now(timezone.utc).isoformat()}}
        )
        return Response(
            content=xml_bytes,
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="XRechnung_{invoice_number}.xml"'},
        )

    # ZUGFeRD (PDF with embedded XML)
    if company:
        pdf_service.set_company_info(company)
    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    articles = await db.articles.find({}, {"_id": 0}).to_list(1000)
    pdf_service.set_translation_data(product_settings, articles)
    templates_map = await load_templates_for_items(invoice.get("items") or [])
    pdf_service.set_templates_data(templates_map)
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))

    html_content = pdf_service.generate_invoice_html(invoice, customer)
    pdf_path = generator.build_zugferd_pdf(invoice, html_content, company=company, customer=customer)

    await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {"zugferd_generated": True, "zugferd_generated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return FileResponse(
        path=pdf_path,
        filename=f"ZUGFeRD_{invoice_number}.pdf",
        media_type="application/pdf",
    )


# ============================================================================
# CREDIT NOTE PDF ROUTE
# ============================================================================

@router.get("/credit-notes/{credit_note_id}/pdf")
async def get_credit_note_pdf(credit_note_id: str, current_user: User = Depends(get_current_user)):
    """Generate PDF for credit note"""
    from fastapi.responses import FileResponse
    from services import pdf_service
    
    db = get_db()
    credit_note = await db.credit_notes.find_one({"id": credit_note_id}, {"_id": 0})
    if not credit_note:
        raise HTTPException(status_code=404, detail="Credit note not found")
    
    customer_data = None
    if credit_note.get("customer_id"):
        customer_data = await db.customers.find_one({"id": credit_note["customer_id"]}, {"_id": 0})
    
    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
    
    html_content = pdf_service.generate_credit_note_html(credit_note, customer_data)
    pdf_path = pdf_service.generate_pdf(html_content, f"credit_note_{credit_note['credit_note_number']}.pdf", "/tmp/credit_notes")
    
    return FileResponse(
        path=pdf_path,
        filename=f"Gutschrift_{credit_note['credit_note_number']}.pdf",
        media_type="application/pdf"
    )


# ============================================================================
# EINGANGSRECHNUNGEN (Incoming Invoices) - Simple file upload + metadata
# ============================================================================

import uuid
import os
from fastapi import UploadFile, File, Form, Body
from fastapi.responses import FileResponse

INCOMING_INVOICE_DIR = "/app/uploads/incoming_invoices"
os.makedirs(INCOMING_INVOICE_DIR, exist_ok=True)


@router.post("/incoming-invoices")
async def create_incoming_invoice(
    file: UploadFile = File(...),
    purchase_order_ids: str = Form(""),
    notes: str = Form(""),
    current_user: User = Depends(get_current_user),
):
    """Upload an incoming invoice file with optional metadata."""
    db = get_db()

    invoice_id = str(uuid.uuid4())
    ext = os.path.splitext(file.filename)[1]
    safe_name = f"{invoice_id}{ext}"
    file_path = os.path.join(INCOMING_INVOICE_DIR, safe_name)

    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    # Parse comma-separated order ids
    order_ids = [oid.strip() for oid in purchase_order_ids.split(",") if oid.strip()] if purchase_order_ids else []

    # Look up order numbers for display
    order_refs = []
    if order_ids:
        orders = await db.purchase_orders.find(
            {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1}
        ).to_list(100)
        order_refs = [{"id": o["id"], "order_number": o.get("order_number", ""), "supplier_name": o.get("supplier_name", "")} for o in orders]

    doc = {
        "id": invoice_id,
        "filename": file.filename,
        "file_path": file_path,
        "file_type": file.content_type or "application/octet-stream",
        "purchase_order_ids": order_ids,
        "purchase_order_refs": order_refs,
        "positions": [],
        "matching_status": None,
        "notes": notes or None,
        "is_paid": False,
        "uploaded_by": current_user.email,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": None,
    }
    await db.incoming_invoices.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("/incoming-invoices")
async def get_incoming_invoices(current_user: User = Depends(get_current_user)):
    """List all incoming invoices."""
    db = get_db()
    items = await db.incoming_invoices.find({}, {"_id": 0}).sort("created_at", -1).to_list(5000)
    return items


@router.put("/incoming-invoices/{invoice_id}")
async def update_incoming_invoice(
    invoice_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Update metadata (notes, purchase_order_ids, is_paid)."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    update = {"updated_at": datetime.now(timezone.utc).isoformat()}

    if "notes" in data:
        update["notes"] = data["notes"] or None
    if "is_paid" in data:
        update["is_paid"] = bool(data["is_paid"])
    if "purchase_order_ids" in data:
        order_ids = data["purchase_order_ids"] or []
        update["purchase_order_ids"] = order_ids
        # Refresh order refs
        if order_ids:
            orders = await db.purchase_orders.find(
                {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1}
            ).to_list(100)
            update["purchase_order_refs"] = [{"id": o["id"], "order_number": o.get("order_number", ""), "supplier_name": o.get("supplier_name", "")} for o in orders]
        else:
            update["purchase_order_refs"] = []

    await db.incoming_invoices.update_one({"id": invoice_id}, {"$set": update})
    updated = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    return updated


@router.put("/incoming-invoices/{invoice_id}/toggle-paid")
async def toggle_incoming_invoice_paid(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Toggle paid status."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    new_paid = not invoice.get("is_paid", False)
    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"is_paid": new_paid, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    return {"success": True, "is_paid": new_paid}


@router.delete("/incoming-invoices/{invoice_id}")
async def delete_incoming_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Delete an incoming invoice and its file."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    # Remove file
    file_path = invoice.get("file_path")
    if file_path and os.path.exists(file_path):
        os.remove(file_path)

    await db.incoming_invoices.delete_one({"id": invoice_id})
    return {"success": True}


@router.get("/incoming-invoices/{invoice_id}/download")
async def download_incoming_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Download the invoice file."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    file_path = invoice.get("file_path")
    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Datei nicht gefunden")

    return FileResponse(
        path=file_path,
        filename=invoice.get("filename", "invoice"),
        media_type=invoice.get("file_type", "application/octet-stream"),
    )


# ============================================================================
# EINGANGSRECHNUNGEN - Positionen & Abgleich (Phase 6)
# ============================================================================

@router.get("/incoming-invoices/prefill-from-orders")
async def prefill_positions_from_orders(
    order_ids: str,
    current_user: User = Depends(get_current_user),
):
    """Positionen aus Bestellungen laden, um Rechnungspositionen vorzubefüllen."""
    db = get_db()
    ids = [oid.strip() for oid in order_ids.split(",") if oid.strip()]
    if not ids:
        return []

    orders = await db.purchase_orders.find({"id": {"$in": ids}}, {"_id": 0}).to_list(100)
    positions = []
    for order in orders:
        for item in order.get("items", []):
            qty = item.get("received_quantity") or item.get("quantity", 0)
            p1000 = item.get("purchase_price_per_1000") or item.get("price_per_1000") or 0
            total = round((qty / 1000) * p1000, 2) if qty and p1000 else 0
            positions.append({
                "id": str(uuid.uuid4()),
                "article_name": item.get("article_name", ""),
                "quantity": qty,
                "price_per_1000": p1000,
                "total_price": total,
                "matched_order_id": order["id"],
                "matched_item_index": order.get("items", []).index(item),
                "order_number": order.get("order_number", ""),
            })
    return positions


@router.put("/incoming-invoices/{invoice_id}/positions")
async def save_incoming_invoice_positions(
    invoice_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Rechnungspositionen für Eingangsrechnung speichern."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    positions = data.get("positions", [])
    # Validate and enrich positions
    validated = []
    for idx, pos in enumerate(positions):
        validated.append({
            "id": pos.get("id") or str(uuid.uuid4()),
            "position_number": idx + 1,
            "article_name": pos.get("article_name", ""),
            "quantity": pos.get("quantity", 0),
            "price_per_unit": pos.get("price_per_unit", 0),
            "price_per_1000": pos.get("price_per_1000", 0),
            "total_price": pos.get("total_price", 0),
            "matched_order_id": pos.get("matched_order_id"),
            "matched_item_index": pos.get("matched_item_index"),
            "notes": pos.get("notes"),
        })

    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"positions": validated, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )

    return {"success": True, "positions": validated}


@router.get("/incoming-invoices/{invoice_id}/matching")
async def get_incoming_invoice_matching(
    invoice_id: str,
    current_user: User = Depends(get_current_user),
):
    """Positionsabgleich: Vergleicht Rechnungspositionen mit Bestellpositionen und Wareneingang."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    order_ids = invoice.get("purchase_order_ids", [])
    if not order_ids:
        return {
            "invoice_id": invoice_id,
            "order_positions": [],
            "invoice_positions": invoice.get("positions", []),
            "matching_results": [],
            "summary": {"total_order_positions": 0, "matched": 0, "deviations": 0, "status": "keine_bestellungen"},
        }

    # Load purchase orders with their items
    orders = await db.purchase_orders.find({"id": {"$in": order_ids}}, {"_id": 0}).to_list(100)

    # Build order positions list
    order_positions = []
    for order in orders:
        for idx, item in enumerate(order.get("items", [])):
            order_qty = item.get("quantity", 0) or 0
            received_qty = item.get("received_quantity") or 0
            delivered_qty = item.get("delivered_quantity") or 0
            purchase_price = item.get("purchase_price_per_1000") or item.get("price_per_1000") or 0
            unit_price = item.get("unit_price", 0) or 0

            order_positions.append({
                "order_id": order["id"],
                "order_number": order.get("order_number", ""),
                "item_index": idx,
                "article_id": item.get("article_id", ""),
                "article_name": item.get("article_name", ""),
                "variant_number": item.get("variant_number", ""),
                "order_quantity": order_qty,
                "delivered_quantity": delivered_qty,
                "received_quantity": received_qty,
                "purchase_price_per_1000": purchase_price,
                "unit_price": unit_price,
                "total_price": item.get("total_price", 0) or 0,
            })

    # Invoice positions
    inv_positions = invoice.get("positions", [])

    # Auto-matching
    matching_results = []
    matched_order_indices = set()
    deviations_count = 0

    for inv_pos in inv_positions:
        best_match = None
        best_score = -1

        # Try explicit match first
        explicit_order_id = inv_pos.get("matched_order_id")
        explicit_item_idx = inv_pos.get("matched_item_index")

        if explicit_order_id is not None and explicit_item_idx is not None:
            for op_idx, op in enumerate(order_positions):
                if op["order_id"] == explicit_order_id and op["item_index"] == explicit_item_idx and op_idx not in matched_order_indices:
                    best_match = op_idx
                    break

        # Fuzzy match by article name
        if best_match is None:
            inv_name = (inv_pos.get("article_name") or "").lower().strip()
            for op_idx, op in enumerate(order_positions):
                if op_idx in matched_order_indices:
                    continue
                op_name = (op.get("article_name") or "").lower().strip()
                if inv_name and op_name and (inv_name in op_name or op_name in inv_name):
                    score = 2
                elif inv_name and op_name and inv_name[:10] == op_name[:10]:
                    score = 1
                else:
                    score = 0
                if score > best_score:
                    best_score = score
                    best_match = op_idx

        if best_match is not None:
            matched_order_indices.add(best_match)
            op = order_positions[best_match]

            # Quantity comparison
            inv_qty = inv_pos.get("quantity", 0) or 0
            order_qty = op["order_quantity"]
            received_qty = op["received_quantity"]
            compare_qty = received_qty if received_qty > 0 else order_qty
            qty_diff = inv_qty - compare_qty
            qty_diff_pct = round((qty_diff / compare_qty * 100), 1) if compare_qty else 0

            # Price comparison
            inv_price = inv_pos.get("price_per_1000", 0) or 0
            order_price = op["purchase_price_per_1000"]
            price_diff = round(inv_price - order_price, 2)
            price_diff_pct = round((price_diff / order_price * 100), 1) if order_price else 0

            # Determine status
            qty_ok = abs(qty_diff_pct) <= 5
            price_ok = abs(price_diff_pct) <= 2
            if qty_ok and price_ok:
                status = "ok"
            elif abs(qty_diff_pct) > 20 or abs(price_diff_pct) > 10:
                status = "critical"
                deviations_count += 1
            else:
                status = "warning"
                deviations_count += 1

            matching_results.append({
                "invoice_position": inv_pos,
                "order_position": op,
                "quantity_comparison": {
                    "invoice_qty": inv_qty,
                    "order_qty": order_qty,
                    "received_qty": received_qty,
                    "compare_qty": compare_qty,
                    "difference": qty_diff,
                    "difference_pct": qty_diff_pct,
                    "status": "ok" if qty_ok else ("critical" if abs(qty_diff_pct) > 20 else "warning"),
                },
                "price_comparison": {
                    "invoice_price_per_1000": inv_price,
                    "order_price_per_1000": order_price,
                    "difference": price_diff,
                    "difference_pct": price_diff_pct,
                    "status": "ok" if price_ok else ("critical" if abs(price_diff_pct) > 10 else "warning"),
                },
                "status": status,
            })
        else:
            # No match found
            deviations_count += 1
            matching_results.append({
                "invoice_position": inv_pos,
                "order_position": None,
                "quantity_comparison": None,
                "price_comparison": None,
                "status": "unmatched",
            })

    # Unmatched order positions
    for op_idx, op in enumerate(order_positions):
        if op_idx not in matched_order_indices:
            deviations_count += 1
            matching_results.append({
                "invoice_position": None,
                "order_position": op,
                "quantity_comparison": None,
                "price_comparison": None,
                "status": "missing_in_invoice",
            })

    matched_count = sum(1 for r in matching_results if r["status"] in ("ok", "warning", "critical"))
    overall_status = "ok" if deviations_count == 0 and matched_count > 0 else (
        "abweichungen" if deviations_count > 0 else "keine_positionen"
    )

    # Save matching status
    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"matching_status": overall_status}}
    )

    return {
        "invoice_id": invoice_id,
        "order_positions": order_positions,
        "invoice_positions": inv_positions,
        "matching_results": matching_results,
        "summary": {
            "total_order_positions": len(order_positions),
            "total_invoice_positions": len(inv_positions),
            "matched": matched_count,
            "deviations": deviations_count,
            "status": overall_status,
        },
    }
