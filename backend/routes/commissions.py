"""
Provisionen: Handelsvertreter (`/commission-partners…`) und ihre Provisionen
(`/commissions…`).

Bis 2026-12-10 Teil von `routes/invoices.py`, dort ueber den
`commission_resolver` auf das Modul `commissions` gelenkt. Jetzt haengt der
ganze Router am Modul-Waechter `commissions` (`main_router.py`, CLAUDE.md 5.8).
"""
from fastapi import APIRouter, HTTPException, Depends, Response
from typing import List
from datetime import datetime, timezone, timedelta

from models import (
    User, UserRole,
    Invoice,
    CommissionPartner, CommissionPartnerCreate,
    Commission, CommissionCreate
)
from .helpers import (
    get_db, get_current_user,
    calculate_commission,
    invoice_gross,
    auskunft, kunden as kundenhilfe, loeschen,
    STANDARD_LISTE, alle_dokumente, uebersicht,
)
from utils.format import kunden_anzeige

router = APIRouter()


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
async def get_commission_partners(geloescht: bool = False,
                                  current_user: User = Depends(get_current_user)):
    """Get all commission partners

    Pseudonymisierte Partner stehen nicht mehr zur Wahl (AUDIT.md #85);
    `?geloescht=true` liefert sie mit - die Provisionsliste braucht ihren
    Namen fuer die alten Abrechnungen.
    """
    db = get_db()
    filter_ = {} if geloescht else {"geloescht_am": None}
    partners = await db.commission_partners.find(filter_, {"_id": 0}).to_list(1000)
    return [CommissionPartner(**p) for p in partners]


@router.put("/commission-partners/{partner_id}", response_model=CommissionPartner)
async def update_commission_partner(partner_id: str, partner_data: CommissionPartnerCreate, current_user: User = Depends(get_current_user)):
    """Update a commission partner"""
    db = get_db()
    
    existing = await db.commission_partners.find_one({"id": partner_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Commission partner not found")
    loeschen.assert_nicht_pseudonymisiert(existing, "Dieser Handelsvertreter")
    
    await db.commission_partners.update_one(
        {"id": partner_id},
        {"$set": partner_data.dict()}
    )
    
    partner = await db.commission_partners.find_one({"id": partner_id}, {"_id": 0})
    return CommissionPartner(**partner)


@router.get("/commission-partners/{partner_id}/export")
async def export_commission_partner(partner_id: str, current_user: User = Depends(get_current_user)):
    """Auskunft nach Art. 15 DSGVO zu einem Handelsvertreter (AUDIT.md #39).

    Ein Provisionspartner ist mit Name, Anschrift, USt-ID, E-Mail und Telefon
    erfasst - eine natuerliche Person mit denselben Rechten wie ein Kunde.
    Nur Administratoren.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    db = get_db()
    partner = await db.commission_partners.find_one({"id": partner_id}, {"_id": 0})
    if not partner:
        raise HTTPException(status_code=404, detail="Commission partner not found")

    merkmale = [partner_id]
    daten, unvollstaendig = await auskunft.sammle(db, auskunft.PARTNER, merkmale)

    inhalt = auskunft.auskunft(
        art="handelsvertreter",
        betroffener={"id": partner_id,
                     "bezeichnung": partner.get("name") or partner.get("company") or ""},
        daten=daten, unvollstaendig=unvollstaendig, gesucht_nach=merkmale,
    )
    return auskunft.als_download(inhalt, auskunft.dateiname("handelsvertreter", partner_id))


@router.delete("/commission-partners/{partner_id}")
async def delete_commission_partner(partner_id: str, current_user: User = Depends(get_current_user)):
    """Delete a commission partner (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    partner = await db.commission_partners.find_one({"id": partner_id}, {"_id": 0})
    if not partner:
        raise HTTPException(status_code=404, detail="Commission partner not found")

    # Zuerst aus den Kunden nehmen, die er betreut: ein geloeschter Vertreter
    # betreut niemanden mehr, und nach einer harten Loeschung zeigte die ID
    # ins Leere. Vorher, nicht danach - ohne Transaktion ist "Verweis weg,
    # Partner noch da" der harmlose Halbzustand (CLAUDE.md 5.6a).
    betreut = await db.customers.update_many(
        {"sales_representative": partner_id}, {"$set": {"sales_representative": None}})

    # Wie bei Kunde und Lieferant (AUDIT.md #85): haengt eine Provision daran,
    # bleibt der Satz gesperrt stehen. Name und Anschrift sind der Empfaenger
    # der Provisionsabrechnung; ohne sie zeigte `commissions.partner_id` ins
    # Leere.
    ergebnis = await loeschen.loesche_geschaeftspartner(
        db, sammlung="commission_partners", satz=partner,
        fundstellen=auskunft.PARTNER,
        werte=[partner_id],
        pseudonym=loeschen.partner_pseudonym,
    )
    ergebnis["kunden_ohne_vertreter"] = betreut.modified_count
    return ergebnis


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
    loeschen.assert_nicht_pseudonymisiert(partner, "Dieser Handelsvertreter")
    
    invoice = await db.invoices.find_one({"id": commission_data.invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    
    invoice_obj = Invoice(**invoice)
    
    # Calculate commission
    commission_rate = commission_data.commission_rate or partner.get("commission_rate_new") or partner.get("commission_rate", 3)
    # Die Provision haengt am Rechnungsbetrag - und zwar an dem, der auf dem
    # Beleg steht (AUDIT.md #17). Ohne Klischee und ohne Steuerfall waere sie
    # bei jeder steuerfreien Rechnung und bei jedem Klischee daneben.
    rechnungsbetrag = await invoice_gross(db, invoice)
    commission_amount = calculate_commission(
        rechnungsbetrag,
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
        invoice_amount=rechnungsbetrag,
        period_start=period_start,
        period_end=period_end
    )
    
    # `customer_name` nur in der Antwort, nie im Dokument (seit 2026-11-24).
    dokument = commission.dict(exclude={"customer_name"})
    await db.commissions.insert_one(dict(dokument))
    return Commission(**(await kundenhilfe.mit_kundennamen(db, dokument)))


@router.get("/commissions", response_model=List[Commission])
async def get_commissions(antwort: Response, skip: int = 0,
                          limit: int = STANDARD_LISTE,
                          current_user: User = Depends(get_current_user)):
    """Provisionen - Kappung siehe `helpers/listen` (AUDIT.md #41).

    Kein `?q=`: eine Provision traegt keine eigene Nummer, nur Verweise auf
    Partner und Rechnung. Gesucht wird ueber `/commissions/by-partner/{id}`.
    """
    db = get_db()
    commissions = await uebersicht(db, "commissions", {}, antwort=antwort,
                                   skip=skip, limit=limit,
                                   sortierung="commission_date")
    # Der Kundenname kommt vom Server (seit 2026-11-24, CLAUDE.md 5.10).
    await kundenhilfe.mit_kundennamen(db, commissions)
    return [Commission(**c) for c in commissions]


@router.get("/commissions/by-partner/{partner_id}", response_model=List[Commission])
async def get_commissions_by_partner(partner_id: str, antwort: Response,
                                     skip: int = 0, limit: int = STANDARD_LISTE,
                                     current_user: User = Depends(get_current_user)):
    """Provisionen eines Partners - Kappung siehe `helpers/listen` (#41)."""
    db = get_db()
    commissions = await uebersicht(db, "commissions", {"partner_id": partner_id},
                                   antwort=antwort, skip=skip, limit=limit,
                                   sortierung="commission_date")
    # Der Kundenname kommt vom Server (seit 2026-11-24, CLAUDE.md 5.10).
    await kundenhilfe.mit_kundennamen(db, commissions)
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
    
    # Eine Abrechnung wird ausgezahlt - sie muss vollstaendig sein
    # (AUDIT.md #41).
    commissions = await alle_dokumente(db, "commissions", {
        "partner_id": partner_id,
        "commission_date": {"$gte": period_start_date, "$lte": period_end_date},
    }, zweck="Die Provisionsabrechnung")

    total_commission = sum(c.get("commission_amount", 0) for c in commissions)
    total_sales = sum(c.get("invoice_amount", 0) for c in commissions)
    
    detailed_commissions = []
    for commission in commissions:
        invoice = await db.invoices.find_one({"id": commission.get("invoice_id")}, {"_id": 0})
        customer = await db.customers.find_one({"id": commission.get("customer_id")}, {"_id": 0})
        
        # Ueber `kunden_anzeige` (AUDIT.md #130), wie ueberall.
        customer_name = kunden_anzeige(customer, "Unknown")
        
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
