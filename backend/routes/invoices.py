"""
Invoice Routes für das ERP-System
Enthält: Invoices, Credit Notes, Dunning, Commissions
"""
import asyncio
import re

from fastapi import APIRouter, HTTPException, Depends, Body, Response
from typing import List
from datetime import datetime, timezone, timedelta
from urllib.parse import quote

from pydantic import TypeAdapter, ValidationError
from pymongo import ReturnDocument

from models import (
    User, UserRole,
    Invoice, InvoiceCreate, InvoiceResponse, InvoiceItem, InvoiceStatus,
    CreditNote, CreditNoteCreate, CreditNoteItem,
    DunningProcess, DunningProcessCreate, DunningLevel, DunningRun, DUNNING_LEVEL_NUMBER,
    CommissionPartner, CommissionPartnerCreate,
    Commission, CommissionCreate
)
from utils.mail_guard import clean_attachment, clean_recipient, clean_subject
from utils.uploads import (
    INCOMING_INVOICE_DIR, datei_entfernen, lese_begrenzt, pfad_im_verzeichnis, pruefe_upload,
)
from .helpers.versandschutz import Versandschutz, versandschutz
from .helpers import (
    validiere_gegen,
    assert_keine_negativen_betraege,
    as_id, as_ids, optional_id,
    rechnungsfracht,
    get_db, get_current_user,
    generate_invoice_number, generate_credit_note_number, generate_dunning_number,
    generate_storno_number,
    calculate_due_date, calculate_commission, get_skonto_config,
    load_cliche_multipliers, inline_pdf,
    laufzettel_zu_beleg, rechnungsangaben, zahlungsart_text, kundenreferenz,
    filter_update, INVOICE_GESPERRT, assert_mail_versendet,
    kunden_artikelnummern_pruefen, bestellmengen_der_rechnung,
    invoice_gross, invoice_totals,
    auskunft, kunden as kundenhilfe, loeschen, mit_namen,
    markiere_versendet, protokoll, protokolliere, absender_des_nutzers, absender_anzeige, pruefe_empfaenger,
    erlaubte_adressen,
    STANDARD_LISTE, alle_dokumente, jahr_filter, such_filter, uebersicht,
    uebersicht_filter,
    versandte_menge, ab_position_zur_verpackung, lade_bestellpositionen,
    lade_abs_zur_verpackung, ab_zur_verpackung, angebotsposition,
)
from utils.pricing import (calculate_item_cliche, document_lines, effective_quantity, getilgt,
                          invoice_position_price, positions_without_price,
                          resolve_cliche_multiplier, skonto_gilt, skontobetrag)
from utils.format import kunden_anzeige, masslegende, masszahl, masszeile
from services.template_renderer import name_zeigen
from utils.liefertermine import als_speicherdatum, deutsche_zeit

import logging

router = APIRouter()

logger = logging.getLogger(__name__)


# ============================================================================
# STATUSWAECHTER (AUDIT.md #13)
# ============================================================================
#
# Eine Rechnung ist ein Buchungsbeleg. Bis 2026-09-09 liess sie sich in jedem
# Zustand aendern und loeschen, `PUT /status` kannte keine Richtung, und Storno
# und Gutschrift wussten nichts voneinander:
#
# * bezahlte Rechnung stornieren **und** gutschreiben -> der Kunde bekommt
#   zweimal Geld zurueck,
# * `paid -> draft` und danach neue Betraege eintragen,
# * eine bereits an DATEV uebergebene Rechnung nachtraeglich aendern - der
#   Doppelbuchungsschutz (CLAUDE.md 5.7) haengt an `datev_exported_at` und
#   sieht die Aenderung nicht; Stapel und System laufen auseinander.
#
# Fuer die Buchhaltung ist die Unveraenderbarkeit gebuchter Belege eine
# Anforderung (GoBD), kein Komfortthema.

#: Aus diesen Staenden gibt es keinen Rueckweg. Korrigiert wird ueber einen
#: **neuen** Beleg - Storno oder Gutschrift -, nie durch Ueberschreiben.
FINALE_STATUS = ("paid", "storniert")

STATUS_TEXT = {
    "paid": "bezahlt",
    "storniert": "storniert",
    "sent": "versendet",
    "draft": "Entwurf",
    "overdue": "ueberfaellig",
    "cancelled": "abgebrochen",
}


def _status_text(status) -> str:
    return STATUS_TEXT.get(status, str(status))


def assert_aenderbar(invoice: dict, aktion: str) -> None:
    """Inhaltliche Aenderung an einer gebuchten Rechnung verbieten.

    Gilt fuer `PUT /invoices/{id}` und das Loeschen - **nicht** fuer den
    Zahlungsweg und nicht fuer Storno oder Gutschrift: eine exportierte
    Rechnung wird spaeter bezahlt, und der Storno ist gerade der richtige Weg,
    sie zu korrigieren.
    """
    if invoice.get("datev_exported_at"):
        raise HTTPException(
            status_code=409,
            detail=(f"{aktion} nicht moeglich: Die Rechnung wurde bereits an DATEV "
                    f"uebergeben. Korrekturen laufen ueber Storno oder Gutschrift."),
        )
    status = invoice.get("status")
    if status in FINALE_STATUS:
        raise HTTPException(
            status_code=409,
            detail=(f"{aktion} nicht moeglich: Die Rechnung ist {_status_text(status)}. "
                    f"Korrekturen laufen ueber Storno oder Gutschrift."),
        )


def assert_status_wechsel(invoice: dict, neu: str) -> None:
    """Aus `paid` und `storniert` fuehrt kein Weg zurueck."""
    alt = invoice.get("status")
    if alt == neu or alt not in FINALE_STATUS:
        return
    raise HTTPException(
        status_code=409,
        detail=(f"Die Rechnung ist {_status_text(alt)} - der Status laesst sich nicht "
                f"mehr auf '{_status_text(neu)}' setzen. Korrekturen laufen ueber "
                f"Storno oder Gutschrift."),
    )


def _kunde_des_belegs(beleg: dict) -> str:
    """Die Kundennummer eines Belegs, ohne zu stolpern (AUDIT.md #43).

    `beleg["customer_id"]` warf einen `KeyError` und damit einen **500**,
    sobald das Feld fehlte - beim Storno und bei der Schlussrechnung.

    Ein **leerer** Kunde bleibt bewusst erlaubt und wird durchgereicht: das
    Modell laesst ihn zu, es gibt ihn im Bestand, und ein 400 an dieser Stelle
    haette einen bisher funktionierenden Ablauf abgeschnitten. Der Befund war
    der Absturz, nicht die fehlende Pflichtangabe - die gehoert zum
    Loeschkonzept (#18) und nicht hierher.
    """
    return beleg.get("customer_id") or ""


async def folgebelege_der_rechnung(db, invoice: dict) -> list:
    """Belege, die auf diese Rechnung zeigen und ohne sie ins Leere liefen.

    Das Storno-Dokument selbst bleibt loeschbar - es ist der *Kindbeleg*, und
    sein Original steht ohnehin auf `storniert` und faellt schon ueber den
    Status.
    """
    treffer = []
    rid = invoice.get("id")

    gutschriften = await db.credit_notes.find(
        {"original_invoice_id": rid}, {"_id": 0, "credit_note_number": 1}).to_list(50)
    treffer += [g.get("credit_note_number") or "Gutschrift" for g in gutschriften]

    kinder = await db.invoices.find(
        {"$or": [{"storno_of_invoice_id": rid}, {"vorkasse_invoice_id": rid}]},
        {"_id": 0, "invoice_number": 1},
    ).to_list(50)
    treffer += [k.get("invoice_number") or "Rechnung" for k in kinder]

    mahnungen = await db.dunning_processes.find(
        {"invoice_id": rid}, {"_id": 0, "dunning_number": 1}).to_list(50)
    treffer += [m.get("dunning_number") or "Mahnung" for m in mahnungen]

    # Die Provision haengt am Umsatz **dieser** Rechnung (`Commission.invoice_id`
    # ist Pflichtfeld). Ohne sie behauptet die Provisionsabrechnung eine
    # Beteiligung an einem Verkauf, den es im System nicht mehr gibt - die
    # Abrechnung zeigt dort seit jeher schlicht „Unknown" statt einer
    # Belegnummer. Sie stand bis 2026-09-18 nicht in dieser Liste; das war eine
    # Luecke, kein Vorsatz.
    provisionen = await db.commissions.find(
        {"invoice_id": rid}, {"_id": 0, "id": 1, "commission_amount": 1}).to_list(50)
    treffer += [f"Provision ueber {p.get('commission_amount')} EUR" for p in provisionen]

    return treffer


# ============================================================================
# INVOICE ROUTES
# ============================================================================

@router.post("/invoices", response_model=InvoiceResponse)
async def create_invoice(invoice_data: InvoiceCreate, current_user: User = Depends(get_current_user)):
    """Create a new invoice"""
    db = get_db()
    
    # **Die Nummer kommt erst, wenn die Positionen stehen** (AUDIT.md #42):
    # `InvoiceItem(**item_dict)` unten wirft bei einer unvollstaendigen
    # Position ein 422, und dann waere eine Rechnungsnummer verbraucht.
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
    
    # Ein gesperrter Kunde bekommt keine neue Rechnung (AUDIT.md #95) - vor der
    # Nummer, sonst bliebe eine Luecke (#122).
    await loeschen.assert_kunde_aktiv(db, invoice_data.customer_id)
    invoice_number = await generate_invoice_number(invoice_data.invoice_type)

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
        # **Der Vorgangsbezug muss mit.** `InvoiceCreate` nahm diese Felder
        # schon immer an, `create_invoice` reichte sie aber nicht an `Invoice`
        # weiter - sie wurden entgegengenommen und weggeworfen. Die Folge:
        # eine ueber das Formular angelegte Rechnung kannte weder Angebot noch
        # AB noch Bestellung. Der Laufzettel wird ueber `sales_quote_id`
        # gefunden (CLAUDE.md 5.13) und erschien deshalb nie, und die Suche der
        # Uebersicht greift auf `customer_name` zu, das leer blieb.
        order_confirmation_number=invoice_data.order_confirmation_number,
        sales_quote_id=invoice_data.sales_quote_id,
        quote_number=invoice_data.quote_number,
        order_number=invoice_data.order_number,
        customer_name=invoice_data.customer_name,
        freight_id=invoice_data.freight_id,
        transport_costs=invoice_data.transport_costs,
        transport_provider=invoice_data.transport_provider,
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
async def get_invoices(antwort: Response, q: str = "", jahr: int = 0,
                       skip: int = 0, limit: int = STANDARD_LISTE,
                       current_user: User = Depends(get_current_user)):
    """Rechnungen - Kappung siehe `helpers/listen` (AUDIT.md #41).

    Von allen Uebersichten trifft es diese zuerst: Rechnungen sind die
    zahlreichsten Belege, und ausgerechnet hier braucht man den alten
    Jahrgang - fuer die Buchhaltung und im Streitfall.
    """
    from einvoice_generator import create_einvoice_generator
    from utils.tax import document_totals

    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("invoice_number", "customer_name", "project_number")),
        jahr_filter(jahr, "invoice_number"),
    )
    invoices = await uebersicht(db, "invoices", filter_, antwort=antwort,
                                skip=skip, limit=limit)

    # E-Rechnungs-Prüfung gleich mitliefern: sonst merkt niemand, dass eine
    # Rechnung nur als einfaches PDF rausginge. Kunden in einem Rutsch laden,
    # nicht je Rechnung.
    company = await db.company_settings.find_one({}, {"_id": 0}) or {}
    customer_ids = {inv.get("customer_id") for inv in invoices if inv.get("customer_id")}
    customers = {}
    if customer_ids:
        async for cust in db.customers.find({"id": {"$in": list(customer_ids)}}, {"_id": 0}):
            customers[cust["id"]] = cust
    generator = create_einvoice_generator()
    cliche_multipliers = await load_cliche_multipliers(db)

    result = []
    unlesbar = []
    for inv_data in invoices:
        try:
            customer = customers.get(inv_data.get("customer_id"))
            # Der Name aus dem Stamm, wenn der Beleg keinen traegt (seit
            # 2026-11-24, CLAUDE.md 5.10): die Liste suchte ihn vorher im
            # Browser in der Kundenliste, las dort `company_name` und zeigte
            # beim Firmenkunden die Person. Ein gespeicherter Name bleibt - so
            # ging die Rechnung hinaus. Gespeichert wird hier nichts.
            if not inv_data.get("customer_name") and kunden_anzeige(customer):
                inv_data["customer_name"] = kunden_anzeige(customer)
            invoice = Invoice(**inv_data)
            errors = generator.validate(inv_data, company=company, customer=customer)
            # Summen wie im PDF: inklusive Klischeekosten und mit dem
            # tatsächlichen Steuerfall (die Model-Properties kennen beides nicht).
            net_total, tax_total, gross_total, _ = document_totals(
                inv_data.get("items") or [], customer, cliche_multipliers,
                transport_costs=inv_data.get("transport_costs"),
            )
            result.append(InvoiceResponse(
                **invoice.dict(),
                net_total=net_total,
                tax_total=tax_total,
                gross_total=gross_total,
                einvoice_ready=not errors,
                einvoice_errors=errors,
            ))
        except Exception as e:
            # Ein Dokument mit Legacy-Wert verschwand hier **stumm** aus der Liste
            # (AUDIT.md #33) - waehrend z. B. der DATEV-Export es roh liest und
            # weiter exportiert.
            #
            # Einen Platzhalter mitzuliefern, wie der Befund vorschlaegt, geht
            # hier **nicht**: der Endpunkt haengt an einem `response_model`, und
            # ein unvollstaendiges Objekt liesse die *ganze* Liste mit 500
            # scheitern - schlimmer als der stille Ausfall eines Eintrags.
            #
            # Das Log allein genuegte aber nicht: am 2026-09-18 fehlten zwei
            # automatisch erzeugte Rechnungen in der Uebersicht, und der Befund
            # lautete „aus dem Warenausgang wird keine Rechnung erstellt" - sie
            # war angelegt, nur nicht zu sehen. Die **Zahl** der verschluckten
            # Belege steht deshalb im Kopf der Antwort; die Oberflaeche sagt es
            # weiter. Niemand liest Serverlogs, um eine fehlende Rechnung zu
            # suchen, die er gar nicht vermisst.
            logger.warning("invoice %s laesst sich nicht lesen: %s", inv_data.get("id"), e)
            unlesbar.append(inv_data.get("invoice_number") or inv_data.get("id"))
            continue

    if unlesbar:
        antwort.headers["X-Unreadable-Count"] = str(len(unlesbar))
        antwort.headers["X-Unreadable"] = ", ".join(str(n) for n in unlesbar[:10])

    return result


@router.get("/invoices/{invoice_id}", response_model=InvoiceResponse)
async def get_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific invoice"""
    from einvoice_generator import create_einvoice_generator
    from utils.tax import document_totals

    db = get_db()
    inv_data = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not inv_data:
        raise HTTPException(status_code=404, detail="Invoice not found")

    customer = None
    if inv_data.get("customer_id"):
        customer = await db.customers.find_one({"id": inv_data["customer_id"]}, {"_id": 0})
    company = await db.company_settings.find_one({}, {"_id": 0}) or {}
    errors = create_einvoice_generator().validate(inv_data, company=company, customer=customer)
    net_total, tax_total, gross_total, _ = document_totals(
        inv_data.get("items") or [], customer, await load_cliche_multipliers(db),
        transport_costs=inv_data.get("transport_costs"),
    )

    invoice = Invoice(**inv_data)
    return InvoiceResponse(
        **invoice.dict(),
        net_total=net_total,
        tax_total=tax_total,
        gross_total=gross_total,
        einvoice_ready=not errors,
        einvoice_errors=errors,
    )


#: Datumsfelder der Rechnung, die `PUT /invoices/{id}` als Datum speichert
#: (seit 2026-11-10, CLAUDE.md 5.10). Der Rumpf ist ein freies dict, und
#: `validiere_gegen` prueft nur: ein Datum als Text ("2026-12-01") ging bis
#: dahin als Text in die Datenbank, und das Mahnwesen vergleicht `due_date`
#: per `$lt` mit einem datetime - die Rechnung fiel dort heraus.
RECHNUNGSDATEN = ("invoice_date", "due_date", "ordered_date")
#: Nur diese darf leer sein; das Formular schickt ein leeres "Bestellt am" als "".
_RECHNUNGSDATUM_LEER_ERLAUBT = ("ordered_date",)
_DATUM = TypeAdapter(datetime)


def rechnungsdaten_leeren(daten: dict) -> dict:
    """Ein leeres "Bestellt am" (``""``, nur Leerzeichen) heisst ``None`` - vor
    `validiere_gegen`, das einen leeren Text als Datum ablehnt. Rechnungsdatum
    und Faelligkeit sind Pflicht; dort bleibt ``""`` stehen und wird ein 422."""
    for feld in _RECHNUNGSDATUM_LEER_ERLAUBT:
        wert = daten.get(feld)
        if isinstance(wert, str) and not wert.strip():
            daten[feld] = None
    return daten


def rechnungsdaten_als_datum(daten: dict) -> dict:
    """Die Datumsfelder aus `RECHNUNGSDATEN` als datetime in UTC - **nach**
    `validiere_gegen`, mit derselben Lesart wie das Modell (``TypeAdapter``):
    ein reines Datum wird 00:00 UTC, eine Zeitangabe mit Zone wird nach UTC
    umgerechnet, eine ohne Zone gilt als UTC. Was das Modell nicht lesen kann,
    hat `validiere_gegen` schon mit 422 abgelehnt."""
    for feld in RECHNUNGSDATEN:
        if feld not in daten or daten[feld] is None:
            continue
        wert = daten[feld]
        if not isinstance(wert, datetime):
            wert = _DATUM.validate_python(wert)
        daten[feld] = (wert.replace(tzinfo=timezone.utc) if wert.tzinfo is None
                       else wert.astimezone(timezone.utc))
    return daten


@router.put("/invoices/{invoice_id}")
async def update_invoice(invoice_id: str, invoice_data: dict, current_user: User = Depends(get_current_user)):
    """Rechnung aendern.

    Nur die Felder aus `Invoice` abzueglich `INVOICE_GESPERRT` (AUDIT.md #4).
    Vorher landete der Rumpf unveraendert im `$set`: damit liessen sich
    `invoice_number`, `status: "paid"`, `paid_amount` oder `datev_exported_at`
    frei setzen - also die Nummer faelschen, am Zahlungsweg vorbei auf bezahlt
    stellen oder den Beleg aus dem DATEV-Stapel verstecken.
    """
    db = get_db()
    
    existing = await db.invoices.find_one({"id": invoice_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Invoice not found")
    assert_aenderbar(existing, "Aendern")
    
    # Geld und Mengen nie negativ (AUDIT.md #77) - ausser am Storno-Beleg,
    # dessen Positionen sind es.
    if not existing.get("is_storno"):
        assert_keine_negativen_betraege(invoice_data)
    # Freier Rumpf, keine Modellpruefung: die Kunden-Artikelnummer der
    # Positionen wie beim Angebot bereinigen (CLAUDE.md 5.6d).
    kunden_artikelnummern_pruefen(invoice_data.get("items"))
    invoice_data = rechnungsdaten_leeren(filter_update(invoice_data, Invoice, INVOICE_GESPERRT))
    # Werte pruefen, nicht nur Schluessel (AUDIT.md #76): Liste und
    # Detailseite bauen `Invoice(**…)`, ein Text als Menge fiele erst dort.
    validiere_gegen(Invoice, existing, invoice_data)
    # Daten als Datum speichern, nicht als Text aus dem Rumpf (CLAUDE.md 5.10).
    rechnungsdaten_als_datum(invoice_data)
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
    
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    assert_aenderbar(invoice, "Loeschen")
    
    folgebelege = await folgebelege_der_rechnung(db, invoice)
    if folgebelege:
        raise HTTPException(
            status_code=409,
            detail=("Loeschen nicht moeglich: Es haengen Folgebelege daran ("
                    + ", ".join(folgebelege) + ")."),
        )
    
    # **Erst die Verweise, dann der Beleg.** Es gibt keine Mongo-Transaktion
    # (CLAUDE.md §5.5c), einer der beiden Schritte kann also allein scheitern.
    # Bleibt danach ein Verweis auf eine geloeschte Rechnung stehen, behauptet
    # die Karte im Warenausgang eine Rechnung, die es nicht gibt - genau der
    # Fall vom 2026-09-18. Bleibt umgekehrt die Rechnung stehen, waehrend der
    # Verweis weg ist, sieht man sie weiterhin in der Liste und kann es
    # wiederholen. Von beiden Halbzustaenden ist der zweite der harmlose.
    #
    # Geschrieben wird gezielt ueber die **ID** der Rechnung, nicht ueber ihre
    # Nummer: die Nummer bleibt als Luecke im Nummernkreis stehen (§5.3) und
    # koennte theoretisch an einem Altbeleg haengen.
    geloeste_frachten = await db.registered_freight.update_many(
        {"invoice_id": invoice_id},
        {"$set": {"invoice_id": None, "invoice_number": None}},
    )

    # Ein Storno ist selbst loeschbar (Status `sent`), und sein Original traegt
    # `storno_invoice_id` + `storno_invoice_number`. Blieb der Verweis stehen,
    # zeigte eine stornierte Rechnung dauerhaft auf ein Dokument, das es nicht
    # mehr gibt - und liess sich nicht heilen, weil sie in einem Endstand steht
    # und `assert_aenderbar` jede Aenderung ablehnt (§5.6a).
    #
    # **Der Status bleibt `storniert`.** Geloescht wurde das Storno-*Dokument*,
    # nicht die Stornierung: der Vorgang hat stattgefunden. Ein zweites Storno
    # entsteht dadurch nicht - `create_storno` filtert auf
    # `status != "storniert"`, nicht allein auf den leeren Verweis.
    geheiltes_original = 0
    if invoice.get("storno_of_invoice_id"):
        geheilt = await db.invoices.update_one(
            {"id": invoice["storno_of_invoice_id"], "storno_invoice_id": invoice_id},
            {"$set": {"storno_invoice_id": None, "storno_invoice_number": None}},
        )
        geheiltes_original = geheilt.modified_count

    await db.invoices.delete_one({"id": invoice_id})
    return {
        "message": "Invoice deleted successfully",
        "frachten_ohne_rechnung": geloeste_frachten.modified_count,
        "original_verweis_geloest": geheiltes_original,
    }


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
    
    # Gegenstueck zur Pruefung im Storno-Endpunkt (AUDIT.md #13): eine bereits
    # stornierte Rechnung ist vollstaendig rueckabgewickelt, eine Gutschrift
    # darauf erstattet ein zweites Mal.
    if original_invoice.get("status") == "storniert":
        raise HTTPException(
            status_code=409,
            detail=(f"Die Rechnung wurde bereits storniert "
                    f"({original_invoice.get('storno_invoice_number') or 'Storno'}) - "
                    f"eine Gutschrift wuerde den Betrag doppelt erstatten."),
        )
    if original_invoice.get("is_storno"):
        raise HTTPException(
            status_code=409,
            detail="Zu einer Storno-Rechnung gibt es keine Gutschrift.",
        )
    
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
        # Die Gutschriftsposition traegt dazu die beiden Liefermengen und den
        # Verweis auf ihre Rechnungsposition (CLAUDE.md 5.6d).
        item = CreditNoteItem(**item_dict)
        items.append(item)
    
    credit_note = CreditNote(
        credit_note_number=credit_note_number,
        original_invoice_id=credit_note_data.original_invoice_id,
        original_invoice_number=original_invoice.get("invoice_number"),
        reason=credit_note_data.reason,
        customer_id=_kunde_des_belegs(original_invoice),
        items=items,
        reason_description=credit_note_data.reason_description,
        notes=credit_note_data.notes,
        settlement_type=credit_note_data.settlement_type or "verrechnung",
        settlement_status="offen",
        # Die Fracht wird mit gutgeschrieben - sonst bliebe sie als
        # Restforderung stehen (CLAUDE.md 5.6b).
        transport_costs=credit_note_data.transport_costs,
        transport_provider=credit_note_data.transport_provider,
        created_by=current_user.id
    )
    
    # `customer_name` steht nur in der Antwort (`mit_kundennamen`), nie im
    # Dokument: der Name gehoert zum Kundenstamm (seit 2026-11-24).
    dokument = credit_note.dict(exclude={"customer_name"})
    await db.credit_notes.insert_one(dict(dokument))
    return CreditNote(**(await kundenhilfe.mit_kundennamen(db, dokument)))


@router.get("/credit-notes", response_model=List[CreditNote])
async def get_credit_notes(antwort: Response, q: str = "", jahr: int = 0,
                           skip: int = 0, limit: int = STANDARD_LISTE,
                           current_user: User = Depends(get_current_user)):
    """Gutschriften - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("credit_note_number", "customer_name", "invoice_number")),
        jahr_filter(jahr, "credit_note_number"),
    )
    credit_notes = await uebersicht(db, "credit_notes", filter_, antwort=antwort,
                                    skip=skip, limit=limit)
    # Der Kundenname kommt vom Server, beim Lesen (seit 2026-11-24, CLAUDE.md 5.10).
    await kundenhilfe.mit_kundennamen(db, credit_notes)
    return [CreditNote(**cn) for cn in credit_notes]


@router.get("/credit-notes/{credit_note_id}", response_model=CreditNote)
async def get_credit_note(credit_note_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific credit note"""
    db = get_db()
    credit_note = await db.credit_notes.find_one({"id": credit_note_id})
    if not credit_note:
        raise HTTPException(status_code=404, detail="Credit note not found")
    return CreditNote(**(await kundenhilfe.mit_kundennamen(db, credit_note)))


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
        invoice_id = optional_id(data.get("invoice_id"), "invoice_id")
        if not invoice_id:
            raise HTTPException(status_code=400, detail="invoice_id erforderlich für Verrechnung")
        invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
        if not invoice:
            raise HTTPException(status_code=404, detail="Verrechnungsrechnung nicht gefunden")
        # Die Verrechnung tilgt die Rechnung (AUDIT.md #89). Vorher stand sie
        # nur an der Gutschrift: die Rechnung behielt ihren vollen offenen
        # Betrag und wurde gemahnt. Jetzt derselbe Weg wie `confirm-payment`
        # mit `credit_note_ids` - Kundenvergleich, bedingte Verrechnung,
        # Zahlungseintrag mit dem Gutschriftbetrag, Rueckbau bei Fehlschlag.
        _assert_zahlbar(invoice)
        gutschriften = await _gutschriften_reservieren(db, [credit_note_id], invoice)
        ergebnis = await _zahlung_buchen(
            db, invoice, amount=0, skonto_applied=False,
            payment_date=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            notes=f"Gutschrift {cn.get('credit_note_number') or credit_note_id} verrechnet",
            gutschriften=gutschriften, is_full_payment=None, payment_method="",
            nutzer_id=current_user.id, kopffelder=False,
        )
        return {
            "message": f"Gutschrift mit Rechnung {invoice.get('invoice_number')} verrechnet",
            "settlement_status": "verrechnet",
            "credit_amount": ergebnis["credit_amount"],
            "invoice_total_paid": ergebnis["total_paid"],
            "invoice_status": ergebnis["status"],
        }
    update["settlement_status"] = "ausgezahlt"

    # Nur, solange sie noch offen ist (AUDIT.md #68): sonst ueberschriebe
    # dieser Aufruf eine Verrechnung, die `confirm-payment` gerade auf eine
    # Rechnung angerechnet hat - der Betrag zaehlte dann doppelt.
    geschrieben = await db.credit_notes.update_one(
        {"id": credit_note_id, "settlement_status": "offen"}, {"$set": update})
    if geschrieben.matched_count == 0:
        raise HTTPException(status_code=400, detail="Gutschrift ist bereits verrechnet/ausgezahlt")
    return {"message": f"Gutschrift als {settlement_type} markiert", "settlement_status": update["settlement_status"]}


@router.get("/customers/{customer_id}/credit-balance")
async def get_customer_credit_balance(customer_id: str, current_user: User = Depends(get_current_user)):
    """Kunden-Guthaben berechnen: Summe aller offenen Gutschriften für diesen Kunden."""
    db = get_db()
    
    # **Vollstaendig**, nicht `to_list(1000)` (AUDIT.md #41): ab der 1.001.
    # offenen Gutschrift war das Guthaben schlicht zu niedrig - ohne jeden
    # Hinweis. Eine gekappte Summe ist schlimmer als eine gekappte Liste.
    open_credits = await alle_dokumente(
        db, "credit_notes",
        {"customer_id": customer_id, "settlement_status": "offen"},
        zweck="Das Kundenguthaben")
    
    total_credit = 0.0
    credit_notes_list = []
    for cn in open_credits:
        cn_obj = CreditNote(**cn)
        # Auch hier aus derselben Quelle wie der Beleg selbst (AUDIT.md #17).
        amount = await invoice_gross(db, cn)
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


def _ueberfaellig_filter(jetzt: datetime) -> dict:
    """Welche Rechnung gemahnt werden kann - eine Regel fuer Zusammenfassung,
    Arbeitsliste und Mahnlauf (CLAUDE.md 5.6c).

    Nur ``sent``/``overdue``: ein Endstand (``paid``, ``storniert``, §5.6a)
    und ein Entwurf werden nie gemahnt, ein Storno-Beleg auch nicht.
    """
    return {"status": {"$in": ["sent", "overdue"]}, "due_date": {"$lt": jetzt},
            "is_storno": {"$ne": True}}


def _als_zeitpunkt(wert) -> datetime | None:
    """Gespeicherter Zeitpunkt (datetime oder ISO-Text) mit Zeitzone UTC."""
    if isinstance(wert, str):
        try:
            wert = datetime.fromisoformat(wert.replace('Z', '+00:00'))
        except (ValueError, TypeError):
            return None
    if not isinstance(wert, datetime):
        return None
    return wert if wert.tzinfo else wert.replace(tzinfo=timezone.utc)


def _naechste_stufe(bestehende: list) -> str | None:
    """Die naechste Stufe einer Rechnung: `_get_next_dunning_level`, dazu
    ``None``, wenn sie schon "Rechtliche Schritte" hat (Stufe 5, nur ueber den
    Einzel-Endpunkt erreichbar) - darueber gibt es keine Stufe mehr."""
    if any(d.get("dunning_level") == "legal_action" for d in bestehende):
        return None
    return _get_next_dunning_level(bestehende)


@router.get("/dunning-processes/summary")
async def get_dunning_summary(current_user: User = Depends(get_current_user)):
    """Zusammenfassung: Anzahl offene Mahnfälle, Gesamtbeträge, nach Stufe."""
    db = get_db()
    today = datetime.now(timezone.utc)

    # Zaehlung und Summe muessen vollstaendig sein (AUDIT.md #41) - eine
    # Kennzahl, die nur die ersten 5.000 Belege kennt, ist keine Kennzahl.
    overdue = await alle_dokumente(
        db, "invoices", _ueberfaellig_filter(today),
        zweck="Die Mahn-Zusammenfassung")

    total_overdue_count = len(overdue)
    total_overdue_amount = 0.0
    for inv in overdue:
        # Eine Wahrheit fuer alle Betraege (AUDIT.md #17): mit Klischee und
        # mit dem Steuerfall des Kunden - so wie es auf dem Beleg steht.
        total_overdue_amount += await invoice_gross(db, inv)

    # Mahnungen nach Stufe
    all_dunnings = await alle_dokumente(db, "dunning_processes", {},
                                        zweck="Die Mahn-Zusammenfassung")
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

    # Die Arbeitsliste des Mahnwesens: wer hier gekappt wird, wird nie
    # gemahnt (AUDIT.md #41).
    overdue_invoices = await alle_dokumente(
        db, "invoices", _ueberfaellig_filter(today),
        zweck="Die Liste der ueberfaelligen Rechnungen")

    # Batch: Alle Kunden und Mahnungen laden
    customer_ids = list(set(inv.get("customer_id") for inv in overdue_invoices if inv.get("customer_id")))
    invoice_ids = [inv["id"] for inv in overdue_invoices]

    # Die beiden Nachladungen haengen an der Groesse der Grundmenge, nicht an
    # einer festen Zahl (AUDIT.md #41): sonst faellt genau der Kunde weg,
    # dessen Rechnung ueberfaellig ist.
    customers_map = {}
    if customer_ids:
        customers = await db.customers.find(
            {"id": {"$in": customer_ids}}, {"_id": 0}).to_list(len(customer_ids))
        for c in customers:
            customers_map[c["id"]] = c

    all_dunnings = await alle_dokumente(
        db, "dunning_processes", {"invoice_id": {"$in": invoice_ids}},
        zweck="Die Liste der ueberfaelligen Rechnungen") if invoice_ids else []
    dunnings_by_invoice = {}
    for d in all_dunnings:
        dunnings_by_invoice.setdefault(d["invoice_id"], []).append(d)

    # Die Frist, die ein heute angelegter Mahnlauf setzen wuerde - fuer den
    # Hinweis im Dialog, ohne die Regel in der Oberflaeche nachzubauen.
    frist_heute = als_speicherdatum(
        deutsche_zeit(today).date() + timedelta(days=DUNNING_INTERVAL_DAYS)).isoformat()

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
        # "Tage offen" im Mahnbrief zaehlt ab dem Rechnungsdatum (so die
        # Muster der Betreiberin), "ueberfaellig" in der Arbeitsliste ab der
        # Faelligkeit.
        rechnungsdatum = _als_zeitpunkt(invoice.get("invoice_date")) or due_date
        days_open = (today - rechnungsdatum).days
        gross_total = await invoice_gross(db, invoice)
        paid_amount = invoice.get("paid_amount") or 0
        remaining = round(gross_total - paid_amount, 2)
        if remaining <= 0:
            continue

        customer = customers_map.get(invoice.get("customer_id"), {})
        # `company`, nicht `company_name` (AUDIT.md #130) - Firmenkunden
        # standen hier namenlos, weil Kunden das Feld gar nicht haben.
        customer_name = kunden_anzeige(customer, "Unbekannt")

        inv_dunnings = dunnings_by_invoice.get(invoice["id"], [])
        inv_dunnings.sort(key=lambda d: str(d.get("created_at", "")))

        # Dieselbe Regel wie der Mahnlauf, sonst bietet der Dialog eine
        # Rechnung an, die `POST /dunning-runs` ablehnt.
        next_level = _naechste_stufe(inv_dunnings)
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
            "days_open": days_open,
            "existing_dunnings": len(inv_dunnings),
            "last_dunning_level": last_level,
            "last_dunning_date": last_date,
            "suggested_next_level": next_level,
            "suggested_next_fee": DUNNING_FEE_MAP.get(next_level, 0) if next_level else 0,
            "next_dunning_date": next_date.isoformat() if next_date and hasattr(next_date, 'isoformat') else None,
            "can_create_dunning": can_dun_now and next_level is not None,
            "all_levels_exhausted": next_level is None,
            # Fuer den Dialog des Mahnlaufs (CLAUDE.md 5.6c).
            "invoice_date": invoice.get("invoice_date"),
            "run_payment_deadline": frist_heute,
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

    # Bruttobetrag - aus derselben Quelle wie PDF, XML und DATEV (AUDIT.md #17)
    gross_total = await invoice_gross(db, invoice)
    paid_amount = invoice.get("paid_amount") or 0
    remaining = round(gross_total - paid_amount, 2)

    # Verzugszinsen (9,12% p.a. ab 30 Tage Verzug, BGB §288)
    interest_amount = 0.0
    if days_overdue > 30:
        interest_rate = 9.12 / 365 / 100
        interest_amount = round(remaining * interest_rate * (days_overdue - 30), 2)

    # Kundenname
    customer = await db.customers.find_one({"id": invoice.get("customer_id")}, {"_id": 0})
    # Ueber `kunden_anzeige` (AUDIT.md #130): die Mahnung trug bei jedem
    # Firmenkunden einen leeren Namen - Kunden haben `company`, nicht
    # `company_name`.
    customer_name = kunden_anzeige(customer, "Unbekannt")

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
async def get_all_dunning_processes(antwort: Response, q: str = "", jahr: int = 0,
                                    skip: int = 0, limit: int = STANDARD_LISTE,
                                    current_user: User = Depends(get_current_user)):
    """Mahnungen - Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("dunning_number", "customer_name", "invoice_number")),
        jahr_filter(jahr, "dunning_number"),
    )
    processes = await uebersicht(db, "dunning_processes", filter_, antwort=antwort,
                                 skip=skip, limit=limit)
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
    """Der Mahnbrief zu einer Mahnung (CLAUDE.md 5.6c).

    Steht die Mahnung in einem Mahnlauf, kommt **dessen** Brief - mit allen
    Rechnungen des Laufs, so wie er beim Kunden ankam. Altbestand und
    Mahnungen aus dem Einzel-Endpunkt bekommen denselben Brief mit genau
    dieser einen Rechnung.
    """
    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")

    if dunning.get("dunning_run_id"):
        lauf = await db.dunning_runs.find_one({"id": dunning["dunning_run_id"]}, {"_id": 0})
        if lauf:
            return await _mahnlauf_pdf(db, lauf)

    if not await db.invoices.find_one({"id": dunning.get("invoice_id")}, {"_id": 1}):
        raise HTTPException(status_code=404, detail="Zugehörige Rechnung nicht gefunden")

    gemahnt = _als_zeitpunkt(dunning.get("dunning_date") or dunning.get("created_at"))
    tag = deutsche_zeit(gemahnt).date() if gemahnt else None
    frist = dunning.get("payment_deadline") or (
        als_speicherdatum(tag + timedelta(days=DUNNING_INTERVAL_DAYS)) if tag else None)
    kontext = await _mahnbrief_kontext(
        db, customer_id=dunning.get("customer_id"), customer_name=dunning.get("customer_name"),
        prozesse=[dunning], datum=als_speicherdatum(tag) if tag else None, frist=frist,
        angelegt_von=dunning.get("created_by"))
    nummer = re.sub(r"[^\w.-]", "", dunning.get("dunning_number") or dunning_id[:8])
    level_label = DUNNING_LEVEL_LABELS.get(dunning.get("dunning_level"), "Mahnung")
    return await _mahnbrief_antwort(db, kontext, f"{level_label}_{nummer}.pdf")


@router.get("/dunning-processes/{dunning_id}")
async def get_single_dunning(dunning_id: str, current_user: User = Depends(get_current_user)):
    """Einzelne Mahnung abrufen."""
    db = get_db()
    dunning = await db.dunning_processes.find_one({"id": dunning_id}, {"_id": 0})
    if not dunning:
        raise HTTPException(status_code=404, detail="Mahnung nicht gefunden")
    return DunningProcess(**dunning)


# ============================================================================
# MAHNLAUF JE KUNDE (CLAUDE.md 5.6c)
# ============================================================================
#
# Ein Brief je Kunde mit allen Rechnungen, die gemahnt werden. Der Lauf
# (`dunning_runs`) buendelt; je Rechnung entsteht weiter eine Mahnung
# (`dunning_processes`) mit eigener MH-Nummer und eigener Stufe. Mahngebuehr
# und Verzugszinsen gibt es im Mahnlauf nicht mehr (Entscheidung der
# Betreiberin) - der Einzel-Endpunkt oben rechnet sie fuer Altaufrufer weiter.

#: Wie lange nach einer Mahnung dieselbe Rechnung nicht erneut in einen Lauf
#: kommt: ein Doppelklick legte sonst sofort die naechste Stufe an. Derselbe
#: Gedanke wie der Wiederholungsschutz beim Versand (CLAUDE.md 5.9a).
MAHNLAUF_WIEDERHOLSCHUTZ = timedelta(seconds=60)

#: Ein Lauf je Kunde zur Zeit: Pruefen (welche Stufe ist dran?) und Anlegen
#: liegen sonst zwischen mehreren `await`, und zwei gleichzeitige Laeufe
#: legten dieselbe Stufe zweimal an. Im Prozess, wie Login- und Versandbremse
#: (`--workers 1`, CLAUDE.md 5.8).
_MAHNLAUF_SPERREN: dict = {}


async def _unterzeichner(db, angelegt_von) -> dict | None:
    """Der Zugang, der den Lauf angelegt hat - fuer die Unterschrift.

    Ueber die ID; Altbestand traegt mitunter noch die E-Mail-Adresse
    (CLAUDE.md 5.11). Beim Lesen aufgeloest, nicht am Beleg gespeichert.
    """
    if not angelegt_von or not isinstance(angelegt_von, str):
        return None
    felder = {"_id": 0, "salutation": 1, "first_name": 1, "last_name": 1}
    return (await db.users.find_one({"id": angelegt_von}, felder)
            or await db.users.find_one({"email": angelegt_von}, felder))


async def _mahnbrief_kontext(db, *, customer_id, customer_name, prozesse: list,
                             datum, frist, angelegt_von) -> dict:
    """Was `pdf_service.generate_dunning_html` braucht, aus Mahnungen und
    Rechnungen.

    Netto, MwSt und Brutto je Rechnung aus `invoice_totals` - nie selbst
    gerechnet (CLAUDE.md 7). "Tage offen" und "bereits gezahlt" stehen an der
    Mahnung, so wie sie beim Anlegen waren: der Brief aendert sich beim
    erneuten Oeffnen nicht. Altbestand ohne Zahlungsstand nimmt den der
    Rechnung.
    """
    ids = [p.get("invoice_id") for p in prozesse if p.get("invoice_id")]
    rechnungen = {}
    if ids:
        for r in await db.invoices.find({"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)):
            rechnungen[r["id"]] = r

    zeilen = []
    for prozess in prozesse:
        rechnung = rechnungen.get(prozess.get("invoice_id"))
        bezahlt = prozess.get("paid_amount")
        if rechnung:
            netto, steuer, brutto, _gruppen = await invoice_totals(db, rechnung)
            if bezahlt is None:
                bezahlt = rechnung.get("paid_amount") or 0
            datum_rechnung = rechnung.get("invoice_date")
        else:
            # Die Rechnung fehlt (nur direkt in der Datenbank moeglich, das
            # Loeschen sperren die Mahnungen): die Zeile bleibt mit dem, was
            # die Mahnung selbst weiss.
            bezahlt = bezahlt or 0
            netto, steuer = 0.0, 0.0
            brutto = (prozess.get("due_amount") or 0) + bezahlt
            datum_rechnung = None
        zeilen.append({
            "datum": datum_rechnung,
            "beleg_nr": prozess.get("invoice_number") or (rechnung or {}).get("invoice_number"),
            "netto": netto, "steuer": steuer, "brutto": brutto, "bezahlt": bezahlt,
            "tage_offen": prozess.get("days_overdue"),
            "stufe": DUNNING_LEVEL_NUMBER.get(prozess.get("dunning_level"), 1),
        })
    zeilen.sort(key=lambda z: (str(z["datum"] or ""), str(z["beleg_nr"] or "")))

    kunde = None
    if customer_id:
        kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        kunde = {"company": customer_name}

    return {"kunde": kunde, "zeilen": zeilen, "datum": datum, "frist": frist,
            "unterzeichner": await _unterzeichner(db, angelegt_von)}


async def _mahnbrief_antwort(db, kontext: dict, dateiname: str) -> Response:
    from services import pdf_service

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)
    pdf = pdf_service.generate_pdf_bytes(pdf_service.generate_dunning_html(kontext))
    # `inline_pdf`: der Browser zeigt den Brief im neuen Tab an, statt ihn in
    # den Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    return inline_pdf(pdf, dateiname)


async def _mahnlauf_pdf(db, lauf: dict) -> Response:
    ids = lauf.get("dunning_ids") or []
    prozesse = await db.dunning_processes.find(
        {"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)) if ids else []
    if not prozesse:
        raise HTTPException(status_code=404, detail="Zum Mahnlauf gibt es keine Mahnungen mehr")
    kontext = await _mahnbrief_kontext(
        db, customer_id=lauf.get("customer_id"), customer_name=lauf.get("customer_name"),
        prozesse=prozesse, datum=lauf.get("run_date"), frist=lauf.get("payment_deadline"),
        angelegt_von=lauf.get("created_by"))
    kundennummer = re.sub(r"[^\w.-]", "", str((kontext["kunde"] or {}).get("customer_number") or ""))
    tag = _als_zeitpunkt(lauf.get("run_date"))
    teile = ["Mahnlauf", kundennummer, tag.strftime("%Y-%m-%d") if tag else ""]
    return await _mahnbrief_antwort(db, kontext, "_".join(t for t in teile if t) + ".pdf")


@router.post("/dunning-runs")
async def create_dunning_run(data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Mahnlauf fuer einen Kunden: ein Brief, je Rechnung eine Mahnung.

    Rumpf ``{customer_id, invoice_ids?}``. Ohne ``invoice_ids`` alle
    ueberfaelligen, nicht bezahlten Rechnungen des Kunden, die noch eine
    Stufe vor sich haben (dieselbe Regel wie die Arbeitsliste). Mit
    ``invoice_ids`` genau diese - ist eine davon nicht mahnbar, 400 mit ihrer
    Nummer, statt sie still wegzulassen.

    Je Rechnung die naechste Stufe (`_naechste_stufe`), Mahngebuehr und Zinsen
    0, Frist = Datum des Laufs + `DUNNING_INTERVAL_DAYS`. Die MH-Nummern werden
    erst nach allen Pruefungen gezogen (CLAUDE.md 5.3).
    """
    db = get_db()
    customer_id = as_id(data.get("customer_id"), "customer_id")
    auswahl = None
    if data.get("invoice_ids") is not None:
        auswahl = list(dict.fromkeys(as_ids(data.get("invoice_ids"), "invoice_ids")))
        if not auswahl:
            raise HTTPException(status_code=400, detail="Keine Rechnung für den Mahnlauf ausgewählt")

    kunde = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not kunde:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")

    sperre = _MAHNLAUF_SPERREN.setdefault(customer_id, asyncio.Lock())
    async with sperre:
        jetzt = datetime.now(timezone.utc)
        lauftag = deutsche_zeit(jetzt).date()
        filter_ = {**_ueberfaellig_filter(jetzt), "customer_id": customer_id}
        if auswahl is not None:
            filter_["id"] = {"$in": auswahl}
        rechnungen = await alle_dokumente(db, "invoices", filter_, zweck="Der Mahnlauf")

        bestehende = {}
        if rechnungen:
            for d in await alle_dokumente(
                    db, "dunning_processes",
                    {"invoice_id": {"$in": [r["id"] for r in rechnungen]}},
                    zweck="Der Mahnlauf"):
                bestehende.setdefault(d["invoice_id"], []).append(d)

        kandidaten = []
        for rechnung in rechnungen:
            faellig = _als_zeitpunkt(rechnung.get("due_date"))
            frueher = sorted(bestehende.get(rechnung["id"], []),
                             key=lambda d: str(d.get("created_at", "")))
            stufe = _naechste_stufe(frueher)
            if not faellig or stufe is None:
                continue
            brutto = await invoice_gross(db, rechnung)
            bezahlt = rechnung.get("paid_amount") or 0
            offen = round(brutto - bezahlt, 2)
            if offen <= 0:
                continue
            kandidaten.append({"rechnung": rechnung, "faellig": faellig, "stufe": stufe,
                               "offen": offen, "bezahlt": bezahlt, "frueher": frueher,
                               "rechnungsdatum": _als_zeitpunkt(rechnung.get("invoice_date")) or faellig})

        if auswahl is not None:
            gefunden = {k["rechnung"]["id"] for k in kandidaten}
            fehlt = [i for i in auswahl if i not in gefunden]
            if fehlt:
                nummern = {r["id"]: r.get("invoice_number") for r in await db.invoices.find(
                    {"id": {"$in": fehlt}}, {"_id": 0, "id": 1, "invoice_number": 1}
                ).to_list(len(fehlt))}
                raise HTTPException(status_code=400, detail=(
                    "Nicht mahnbar (nicht überfällig, bezahlt, storniert, alle Stufen "
                    "durchlaufen oder anderer Kunde): "
                    + ", ".join(nummern.get(i) or "unbekannte Rechnung" for i in fehlt)))
        if not kandidaten:
            raise HTTPException(status_code=400,
                                detail="Der Kunde hat keine überfällige Rechnung, die gemahnt werden kann")

        grenze = jetzt - MAHNLAUF_WIEDERHOLSCHUTZ
        eben_erst = [k["rechnung"].get("invoice_number") or k["rechnung"]["id"] for k in kandidaten
                     if any((_als_zeitpunkt(d.get("created_at")) or grenze) > grenze
                            for d in k["frueher"])]
        if eben_erst:
            raise HTTPException(status_code=409, detail=(
                "Zu " + ", ".join(eben_erst) + " wurde vor weniger als einer Minute gemahnt. "
                "Bitte die Liste neu laden, bevor ein weiterer Mahnlauf angelegt wird."))

        customer_name = kunden_anzeige(kunde, "Unbekannt")
        run_id = str(uuid.uuid4())
        run_date = als_speicherdatum(lauftag)
        frist = als_speicherdatum(lauftag + timedelta(days=DUNNING_INTERVAL_DAYS))

        prozesse = []
        for k in kandidaten:
            rechnung = k["rechnung"]
            prozess = DunningProcess(
                dunning_number=await generate_dunning_number(),
                invoice_id=rechnung["id"],
                invoice_number=rechnung.get("invoice_number"),
                customer_id=customer_id,
                customer_name=customer_name,
                dunning_level=k["stufe"],
                dunning_date=jetzt,
                due_amount=k["offen"],
                dunning_fee=0.0,
                interest_amount=0.0,
                # "Tage offen" ab dem Rechnungsdatum, wie in den Mustern der
                # Betreiberin (36 bzw. 58 Tage) - nicht ab der Faelligkeit.
                days_overdue=(lauftag - deutsche_zeit(k["rechnungsdatum"]).date()).days,
                created_by=current_user.id,
                dunning_run_id=run_id,
                payment_deadline=frist,
                paid_amount=k["bezahlt"],
            )
            await db.dunning_processes.insert_one(prozess.dict())
            prozesse.append(prozess)
            # Bedingt: eine Zahlung, die zwischen Lesen und Schreiben gebucht
            # wurde (`paid`), darf der Lauf nicht wieder auf "ueberfaellig"
            # setzen. (`$in` statt des blanken Werts: `tests/test_versandstatus`
            # sucht jedes geschriebene "sent".)
            await db.invoices.update_one(
                {"id": rechnung["id"], "status": {"$in": ["sent"]}},
                {"$set": {"status": "overdue", "updated_at": jetzt}})

        lauf = DunningRun(
            id=run_id,
            customer_id=customer_id,
            customer_name=customer_name,
            dunning_ids=[p.id for p in prozesse],
            invoice_ids=[p.invoice_id for p in prozesse],
            run_date=run_date,
            payment_deadline=frist,
            level=max((k["stufe"] for k in kandidaten),
                      key=lambda stufe: DUNNING_LEVEL_NUMBER.get(stufe, 0)),
            created_by=current_user.id,
            created_at=jetzt,
        )
        # Erst die Mahnungen, dann der Lauf: scheitert dieser Schritt, zeigen
        # die Mahnungen auf einen fehlenden Lauf und ihr PDF faellt auf den
        # Brief zu genau dieser Rechnung zurueck - nichts geht verloren.
        await db.dunning_runs.insert_one(lauf.dict())

    antwort = lauf.dict()
    antwort["invoice_numbers"] = [p.invoice_number for p in prozesse]
    return antwort


async def _rechnungsnummern_der_laeufe(db, laeufe: list) -> dict:
    """``{run_id: [Rechnungsnummer, ...]}`` - ein Zugriff fuer alle Laeufe."""
    ids = [i for lauf in laeufe for i in (lauf.get("dunning_ids") or [])]
    if not ids:
        return {}
    nummern = {}
    for d in await db.dunning_processes.find(
            {"id": {"$in": ids}}, {"_id": 0, "id": 1, "invoice_number": 1}).to_list(len(ids)):
        nummern[d["id"]] = d.get("invoice_number")
    return {lauf["id"]: [nummern[i] for i in (lauf.get("dunning_ids") or []) if nummern.get(i)]
            for lauf in laeufe}


@router.get("/dunning-runs")
async def get_dunning_runs(antwort: Response, customer_id: str = "",
                           skip: int = 0, limit: int = STANDARD_LISTE,
                           current_user: User = Depends(get_current_user)):
    """Mahnlaeufe, neueste zuerst; ``?customer_id=`` fuer einen Kunden.
    Kappung siehe `helpers/listen` (AUDIT.md #41)."""
    db = get_db()
    filter_ = {"customer_id": customer_id} if customer_id else {}
    laeufe = await uebersicht(db, "dunning_runs", filter_, antwort=antwort,
                              skip=skip, limit=limit)
    nummern = await _rechnungsnummern_der_laeufe(db, laeufe)
    ergebnis = []
    for lauf in laeufe:
        eintrag = DunningRun(**lauf).dict()
        eintrag["invoice_numbers"] = nummern.get(lauf["id"], [])
        ergebnis.append(eintrag)
    return ergebnis


@router.get("/dunning-runs/{run_id}/pdf")
async def get_dunning_run_pdf(run_id: str, current_user: User = Depends(get_current_user)):
    """Der Mahnbrief des Laufs (CLAUDE.md 5.6c), `inline`."""
    db = get_db()
    lauf = await db.dunning_runs.find_one({"id": run_id}, {"_id": 0})
    if not lauf:
        raise HTTPException(status_code=404, detail="Mahnlauf nicht gefunden")
    return await _mahnlauf_pdf(db, lauf)


@router.get("/dunning-runs/{run_id}")
async def get_dunning_run(run_id: str, current_user: User = Depends(get_current_user)):
    """Ein Mahnlauf samt seinen Mahnungen."""
    db = get_db()
    lauf = await db.dunning_runs.find_one({"id": run_id}, {"_id": 0})
    if not lauf:
        raise HTTPException(status_code=404, detail="Mahnlauf nicht gefunden")
    ids = lauf.get("dunning_ids") or []
    prozesse = await db.dunning_processes.find(
        {"id": {"$in": ids}}, {"_id": 0}).to_list(len(ids)) if ids else []
    eintrag = DunningRun(**lauf).dict()
    eintrag["dunnings"] = [DunningProcess(**p).dict() for p in prozesse]
    eintrag["invoice_numbers"] = [p.get("invoice_number") for p in prozesse if p.get("invoice_number")]
    return eintrag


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


# ============================================================================
# INVOICE PDF & E-INVOICE ROUTES
# ============================================================================

async def _prepare_pdf_service(db, items: list) -> tuple:
    """``pdf_service`` mit Firmendaten, Übersetzungen, Templates und Klischee-Faktoren bestücken.

    Vier Endpunkte brauchten dieselben fünf Aufrufe in derselben Reihenfolge —
    wer einen vergaß, bekam ein PDF mit rohen Slugs oder ohne Klischee-Faktor.
    Rückgabe: ``(company_settings, cliche_multipliers)``.
    """
    from services import pdf_service
    from .helpers import load_templates_for_items

    company_settings = await db.company_settings.find_one({}, {"_id": 0}) or {}
    if company_settings:
        pdf_service.set_company_info(company_settings)

    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    # Fuer die Uebersetzung des Produktnamens nur die Produkte des Belegs und
    # nur `id` und `translations` (seit 2026-11-24, wie `sales.py`). Vorher
    # bis zu 1.000 volle Produkte samt allen Artikeln je PDF.
    article_ids = sorted({item.get('article_id') for item in (items or [])
                          if isinstance(item, dict) and isinstance(item.get('article_id'), str)
                          and item.get('article_id')})
    articles = []
    if article_ids:
        articles = await db.articles.find(
            {"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "translations": 1}
        ).to_list(len(article_ids))
    pdf_service.set_translation_data(product_settings, articles)

    pdf_service.set_templates_data(await load_templates_for_items(items or []))
    cliche_multipliers = await load_cliche_multipliers(db)
    pdf_service.set_cliche_multipliers(cliche_multipliers)
    return company_settings, cliche_multipliers


async def render_zugferd_pdf(db, document: dict, customer: dict | None,
                             html_content: str, company: dict, cliche_multipliers: dict,
                             strict: bool = False, type_code: str = None) -> tuple:
    """Beleg-PDF erzeugen — als ZUGFeRD, wenn die Daten es hergeben.

    Rückgabe ``(pdf_bytes, errors)``. Ist ``errors`` leer, steckt die
    ``factur-x.xml`` im PDF.

    Mit ``strict=True`` (E-Mail-Versand) gibt es statt eines einfachen PDFs
    einen 422 mit der Mängelliste: eine Rechnung, die beim Kunden landet, soll
    nicht unbemerkt ohne E-Rechnung rausgehen. Ohne ``strict`` (Download) wird
    zurückgefallen, damit fehlende Firmenstammdaten nicht den Druck blockieren.
    """
    from services import pdf_service
    from einvoice_generator import create_einvoice_generator

    generator = create_einvoice_generator()
    errors = generator.validate(document, company=company, customer=customer)
    if errors:
        if strict:
            raise HTTPException(
                status_code=422,
                detail={"message": "E-Rechnung kann nicht erzeugt werden", "errors": errors},
            )
        return pdf_service.generate_pdf_bytes(html_content), errors

    pdf_bytes = generator.build_zugferd_pdf_bytes(
        document, html_content, company=company, customer=customer,
        cliche_multipliers=cliche_multipliers, type_code=type_code,
    )
    return pdf_bytes, []


async def _storno_kontext(db, storno: dict) -> dict:
    """Was das Storno-PDF ausser der Storno-Rechnung braucht (CLAUDE.md 5.6e).

    * ``original``: die stornierte Rechnung (`storno_of_invoice_id`) - Nummer
      und Datum fuer den mittleren Kasten, die Positionen als Rueckfall fuer
      die Spezifikation von Altbestand.
    * ``produkte``: die Produkte der Positionen nach ID (Warennummer), in
      einem Zugriff.
    * ``bestellmengen``: ``{Storno-Positions-ID: Menge}`` aus der AB bzw. dem
      Angebot (`helpers.bestellmengen_der_rechnung`), je Position ueber ihre
      `quote_position_number`. Den Vorgangsbezug traegt der Storno nur zum
      Teil (`create_storno` kopiert die AB, nicht das Angebot); was fehlt,
      kommt von der Originalrechnung.
    """
    original = None
    if storno.get("storno_of_invoice_id"):
        original = await db.invoices.find_one(
            {"id": str(storno["storno_of_invoice_id"])},
            {"_id": 0, "invoice_number": 1, "invoice_date": 1, "created_at": 1,
             "items": 1, "order_confirmation_id": 1, "sales_quote_id": 1})
    original = original or {}
    positionen = [i for i in storno.get("items") or [] if isinstance(i, dict)]
    article_ids = sorted({str(i.get("article_id"))
                          for i in positionen + [p for p in original.get("items") or []
                                                 if isinstance(p, dict)]
                          if i.get("article_id")})
    produkte = {}
    if article_ids:
        async for produkt in db.articles.find(
                {"id": {"$in": article_ids}},
                {"_id": 0, "id": 1, "customs_tariff_number": 1}):
            produkte[produkt["id"]] = produkt
    vorgang = {
        "order_confirmation_id": (storno.get("order_confirmation_id")
                                  or original.get("order_confirmation_id")),
        "sales_quote_id": storno.get("sales_quote_id") or original.get("sales_quote_id"),
        "items": positionen,
    }
    return {"original": original, "produkte": produkte,
            "bestellmengen": await bestellmengen_der_rechnung(db, vorgang)}


async def _rechnungs_kontext(db, invoice: dict) -> dict:
    """Was das Rechnungs-PDF ausser der Rechnung braucht (CLAUDE.md 5.6f).

    * ``produkte``: die Produkte der Positionen nach ID (Warennummer), in
      einem Zugriff.
    * ``bestellmengen``: ``{Positions-ID: Menge}`` aus der AB bzw. dem Angebot
      (`helpers.bestellmengen_der_rechnung`), je Position ueber ihre
      `quote_position_number`.
    * ``neutrale_etiketten``: das Kennzeichen des Laufzettels zur Rechnung
      (`laufzettel_zu_beleg` ueber `sales_quote_id`, CLAUDE.md 5.13).
    * ``zahlungsart``: `zahlungsart_text` aus dem Zahlungsziel der Rechnung -
      der Rueckfall, wenn ``payment_method_text`` leer ist.
    * ``notiz_ist_intern``: die Notiz beginnt mit
      `warehouse.AUTO_RECHNUNGS_NOTIZ` ("Automatisch erstellt bei
      Warenausgang (Fracht: …)") - ein interner Hinweis der automatischen
      Rechnung, der nicht als Bemerkung aufs PDF gehoert (wie
      `logistics_service.AUTO_NOTIZ` am Lieferschein). Jede andere Notiz
      bleibt.
    * ``bearbeiter``: der Anleger (``created_by``) ueber
      `helpers/bearbeiter.bearbeiter_des_belegs`, fuer den Kopfblock wie im
      Angebot - bei der automatischen Rechnung, wer "Abgeholt" gesetzt hat.

    Den Kunden laden die Aufrufer ohnehin (Steuerfall, Anschrift). Den
    Skontobetrag rechnet der Renderer aus den Summen, die er druckt
    (`utils/pricing.skontobetrag`, wie `payment-info`).
    """
    from .helpers.bearbeiter import bearbeiter_des_belegs
    from .warehouse import AUTO_RECHNUNGS_NOTIZ

    positionen = [i for i in invoice.get("items") or [] if isinstance(i, dict)]
    article_ids = sorted({str(i.get("article_id")) for i in positionen if i.get("article_id")})
    produkte = {}
    if article_ids:
        async for produkt in db.articles.find(
                {"id": {"$in": article_ids}},
                {"_id": 0, "id": 1, "customs_tariff_number": 1}):
            produkte[produkt["id"]] = produkt
    laufzettel = await laufzettel_zu_beleg(db, invoice)
    return {
        "produkte": produkte,
        "bestellmengen": await bestellmengen_der_rechnung(db, invoice),
        "neutrale_etiketten": bool((laufzettel or {}).get("neutral_labels")),
        "zahlungsart": zahlungsart_text(invoice.get("payment_terms")),
        "notiz_ist_intern": str(invoice.get("notes") or "").startswith(AUTO_RECHNUNGS_NOTIZ),
        "bearbeiter": await bearbeiter_des_belegs(db, invoice.get("created_by")),
    }


async def rechnungs_html(db, invoice: dict, customer_data: dict | None) -> str:
    """HTML des Rechnungs-PDFs - fuer den Abruf und den Mailanhang dasselbe.

    Rechnung (`_rechnungs_kontext`, CLAUDE.md 5.6f) und Storno-Rechnung
    (`_storno_kontext`, 5.6e) bekommen je ihren Kontext. Firmendaten,
    Produkteinstellungen (Beschriftungen), Templates und Klischee-Faktoren
    setzt vorher `_prepare_pdf_service` - beide Aufrufer tun das.
    """
    from services import pdf_service
    if invoice.get("is_storno"):
        kontext = await _storno_kontext(db, invoice)
    else:
        kontext = await _rechnungs_kontext(db, invoice)
    return pdf_service.generate_invoice_html(invoice, customer_data, kontext)


@router.get("/invoices/{invoice_id}/pdf")
async def get_invoice_pdf(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Rechnungs-PDF — ZUGFeRD 2.0 BASIC mit eingebetteter factur-x.xml.

    Fehlen Pflichtangaben für die E-Rechnung, kommt das gewohnte PDF ohne XML;
    die Gründe stehen im Header ``X-EInvoice-Errors`` und in der Rechnungsliste
    (``einvoice_errors``).
    """
    from fastapi.responses import Response

    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")

    customer_data = None
    if invoice.get("customer_id"):
        customer_data = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})

    company_settings, cliche_multipliers = await _prepare_pdf_service(db, invoice.get('items'))
    html_content = await rechnungs_html(db, invoice, customer_data)
    pdf_bytes, errors = await render_zugferd_pdf(
        db, invoice, customer_data, html_content, company_settings, cliche_multipliers,
    )

    await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {
            "pdf_generated": True,
            "zugferd_generated": not errors,
            "zugferd_generated_at": datetime.now(timezone.utc).isoformat() if not errors else None,
        }},
    )

    prefix = "Stornorechnung" if invoice.get('is_storno') else "Rechnung"
    # `inline`, damit der Browser das PDF im neuen Tab **anzeigt** statt es in den
    # Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    # Der Dateiname bleibt im Header — er ist der Vorschlag beim Speichern aus
    # dem PDF-Viewer heraus.
    headers = {
        "Content-Disposition": f'inline; filename="{prefix}_{invoice["invoice_number"]}.pdf"',
        "X-EInvoice-Status": "zugferd" if not errors else "plain",
    }
    if errors:
        # Header dürfen nur ASCII tragen; Umlaute würden den Response killen.
        headers["X-EInvoice-Errors"] = quote("; ".join(errors))
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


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
    
    # Erst lesen, dann pruefen: aus `paid` und `storniert` gibt es keinen
    # Rueckweg (AUDIT.md #13). Vorher lief der Wechsel in jede Richtung -
    # `paid -> draft`, danach neue Betraege, und der Zahlungseingang war
    # spurlos weg.
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    assert_status_wechsel(invoice, invoice_status.value)
    
    await db.invoices.update_one(
        {"id": invoice_id},
        {"$set": {"status": invoice_status.value, "updated_at": datetime.now(timezone.utc)}}
    )
    
    return {"message": "Invoice status updated successfully"}


#: Belegkopf, den Storno und Schlussrechnung von ihrer Ausgangsrechnung
#: uebernehmen (seit 2026-11-10, CLAUDE.md 5.6a/5.6e): Kundenname (die Suche
#: der Uebersicht laeuft darueber), Vorgangsbezug und alles, was das
#: Rechnungs-PDF druckt. **Nicht** `freight_id`/`delivery_note_id`:
#: `warehouse._rechnung_zur_fracht` sucht ueber `freight_id` die Rechnung zur
#: Fracht, und weder Storno noch Schlussrechnung ist sie.
BELEGKOPF = (
    "customer_name",
    "order_confirmation_id", "order_confirmation_number",
    "sales_quote_id", "quote_number", "order_number",
    "internal_reference", "delivery_note_number", "ordered_by", "ordered_date",
    "customer_vat_id", "delivery_terms", "payment_method_text",
    "delivery_address_name", "delivery_address_street", "delivery_address_city",
    "delivery_address_country", "foil_weight",
)


async def belegkopf_der_rechnung(db, rechnung: Invoice) -> dict:
    """Die Felder aus `BELEGKOPF` der Rechnung, fuer ``Invoice(**…)``.

    Fehlt der Kundenname (Altbestand, Rechnungen aus dem Formular vor
    2026-09-18), kommt er aus dem Kundenstamm (`kunden_anzeige`) - wie in den
    Vorbelegungen.
    """
    kopf = {feld: getattr(rechnung, feld) for feld in BELEGKOPF}
    if not kopf["customer_name"] and rechnung.customer_id:
        kunde = await db.customers.find_one(
            {"id": rechnung.customer_id},
            {"_id": 0, "company": 1, "first_name": 1, "last_name": 1})
        kopf["customer_name"] = kunden_anzeige(kunde) or None
    return kopf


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
    
    # Storno **und** Gutschrift zur selben Rechnung heisst: der Kunde bekommt
    # zweimal Geld zurueck (AUDIT.md #13).
    gutschrift = await db.credit_notes.find_one(
        {"original_invoice_id": invoice_id}, {"_id": 0, "credit_note_number": 1})
    if gutschrift:
        raise HTTPException(
            status_code=409,
            detail=(f"Zur Rechnung gibt es bereits die Gutschrift "
                    f"{gutschrift.get('credit_note_number')} - ein zusaetzlicher Storno "
                    f"wuerde den Betrag doppelt erstatten."),
        )
    
    original_obj = Invoice(**original)
    kopf = await belegkopf_der_rechnung(db, original_obj)
    storno_number = await generate_storno_number()

    # Der Storno hebt die Rechnung **vollstaendig** auf (CLAUDE.md 5.6e):
    # Klischee und Fracht mit Minus wie die Warenwerte. Uebernommen wird nur,
    # was auf der Rechnung zaehlt (positive Betraege); dann ist der Endbetrag
    # des Stornos genau das Negativ des Rechnungsbetrags (`document_totals`).
    # Bis 2026-10-20 fehlten beide, und der Storno hob die Rechnung nur zum
    # Teil auf.
    fracht = round(float(original_obj.transport_costs or 0), 2)

    # Storno-Items: gleiche Positionen, **Menge negativ, Preis positiv**
    # (seit 2026-10-21). EN 16931 verbietet einen negativen Einzelpreis
    # (BR-27); negative Menge, Zeilen- und Endbetrag sind erlaubt. Bis dahin
    # stand das Minus am Preis, und der Mustang-Validator wies jede
    # Storno-E-Rechnung zurueck (CLAUDE.md 5.6, 5.6e). Der Betrag bleibt
    # derselbe: (-Menge) x Preis = Menge x (-Preis).
    storno_items = []
    for item in original_obj.items:
        storno_item = InvoiceItem(
            article_id=item.article_id,
            article_name=item.article_name,
            article_number=item.article_number,
            description=item.description,
            quantity=-abs(item.quantity),
            price_per_1000=abs(item.price_per_1000),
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
            # Die Spezifikation ganz, damit das Storno-PDF sie wie die Rechnung
            # zeigt (CLAUDE.md 5.6e) - Template-Werte, Optik, Motiv, weitere
            # Masse, Schmueckungen.
            material_look=item.material_look,
            print_motif=item.print_motif,
            template_id=item.template_id,
            template_version=item.template_version,
            template_values=item.template_values,
            bottom_width=item.bottom_width,
            bottom_fold=item.bottom_fold,
            header_size=item.header_size,
            side_pocket=item.side_pocket,
            folds=item.folds,
            flap=item.flap,
            decorations=item.decorations,
            # Darueber findet das Storno-PDF die Bestellmenge in der AB.
            quote_position_number=item.quote_position_number,
            # Klischee mit Minus; `color_count` (oben) traegt den Faktor.
            cliche_costs=(-item.cliche_costs
                          if item.cliche_costs and item.cliche_costs > 0 else None),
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
        # Belegkopf samt Kundenname und Vorgangsbezug (seit 2026-11-10): ohne
        # `customer_name` fand die Uebersicht den Storno nicht (CLAUDE.md 5.6e).
        **kopf,
        transport_costs=-fracht if fracht > 0 else None,
        transport_provider=original_obj.transport_provider if fracht > 0 else None,
        storno_of_invoice_id=original_obj.id,
        storno_of_invoice_number=original_obj.invoice_number,
        is_storno=True,
        created_by=current_user.id,
    )
    
    # **Erst das Original markieren, dann einfuegen** (AUDIT.md #32). Vorher
    # lief es andersherum und ohne Bedingung: scheiterte das Update, stand der
    # Storno in der Datenbank, waehrend die Rechnung offen blieb - und der
    # zweite Klick erzeugte einen zweiten Storno mit eigener SR-Nummer.
    #
    # Der Filter traegt den erwarteten Ausgangszustand: wer als Zweiter kommt,
    # aendert nichts mehr und bekommt einen 409 statt eines Duplikats.
    markiert = await db.invoices.update_one(
        {"id": invoice_id, "status": {"$ne": "storniert"}, "storno_invoice_id": None},
        {"$set": {
            "status": "storniert",
            "storno_invoice_id": storno_invoice.id,
            "storno_invoice_number": storno_number,
            "updated_at": datetime.now(timezone.utc)
        }}
    )
    if markiert.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Die Rechnung wurde inzwischen storniert. Bitte die Liste neu laden.",
        )

    try:
        await db.invoices.insert_one(storno_invoice.dict())
    except Exception:
        # Sonst waere die Rechnung storniert, ohne dass es den Storno gibt.
        await db.invoices.update_one(
            {"id": invoice_id, "storno_invoice_id": storno_invoice.id},
            {"$set": {"status": original.get("status"),
                      "storno_invoice_id": None, "storno_invoice_number": None,
                      "updated_at": original.get("updated_at")}},
        )
        raise
    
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
    
    gross_total = await invoice_gross(db, invoice)
    now = datetime.now(timezone.utc)
    
    # Skonto-Berechnung
    skonto_days = invoice.get("skonto_days")
    skonto_pct = invoice.get("skonto_percentage") or 0
    skonto_deadline_str = invoice.get("skonto_deadline")
    
    within_skonto = False
    skonto_amount = 0.0
    # Bedingung und Betrag aus `utils/pricing` - dieselben Helfer wie der
    # Skonto-Block des Rechnungs-PDFs (CLAUDE.md 5.6f).
    if skonto_gilt(invoice):
        try:
            skonto_deadline = datetime.fromisoformat(skonto_deadline_str.replace("Z", "+00:00"))
            within_skonto = now <= skonto_deadline
        except (ValueError, TypeError, AttributeError):
            pass
        skonto_amount = skontobetrag(gross_total, skonto_pct)
    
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
        # Gutschriftsbetrag aus derselben Quelle wie der Beleg (AUDIT.md #17).
        cn_gross = await invoice_gross(db, cn)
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
            # Gutschriftsbetrag aus derselben Quelle wie der Beleg (AUDIT.md #17).
            cn_gross = await invoice_gross(db, cn)
            open_credits.append({
                "id": cn["id"],
                "credit_note_number": cn.get("credit_note_number"),
                "amount": round(cn_gross, 2),
            })
            total_credit += cn_gross
    
    # Offen ist, was nicht getilgt ist - Zahlung, verrechnete Gutschrift und
    # gewaehrter Skonto, dieselbe Rechnung wie `paid_amount` (AUDIT.md #89).
    # Vorher zaehlte hier nur der Barbetrag: nach einer Verrechnung stand der
    # Gutschriftbetrag im Dialog abgezogen darueber, der Restbetrag darunter
    # aber unveraendert - und genau der wird als Zahlbetrag vorgeschlagen.
    remaining = gross_total - _getilgt(payments)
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


#: Auf diese Rechnungen geht keine Zahlung mehr (AUDIT.md #68). `storniert`
#: ist ein Endstand, aus dem `assert_status_wechsel` keinen Weg heraus laesst -
#: `confirm-payment` setzte ihn trotzdem auf `paid`. `cancelled` ist ueber die
#: Oberflaeche nicht erreichbar, eine Zahlung darauf aber genauso sinnlos.
KEINE_ZAHLUNG = ("storniert", "cancelled")

#: Wie oft `confirm-payment` bei einer gleichzeitigen Zahlung neu liest, bevor
#: es mit 409 aufgibt.
ZAHLUNG_VERSUCHE = 5

_GUTSCHRIFT_VERRECHNUNG = ("settlement_status", "settlement_type", "settled_invoice_id",
                           "settled_invoice_number", "settled_date")


#: Seit 2026-10-07 in `utils/pricing.getilgt`, damit die Kundenauswertung
#: (`services/customer_analytics`) dieselbe Regel nimmt.
_getilgt = getilgt


def _assert_zahlbar(invoice: dict) -> None:
    """Die Oberflaeche bietet die Zahlung bei beidem schon nicht an
    (`OutgoingInvoicesTab`); der Server sagt es jetzt auch."""
    if invoice.get("is_storno"):
        raise HTTPException(status_code=409,
                            detail="Ein Storno-Beleg nimmt keine Zahlung an.")
    status = invoice.get("status")
    if status in KEINE_ZAHLUNG:
        raise HTTPException(
            status_code=409,
            detail=f"Die Rechnung ist {_status_text(status)} und nimmt keine Zahlung mehr an.",
        )


def _gleicher_kunde(gutschrift: dict, invoice: dict) -> bool:
    """`None` und `""` sind dieselbe Aussage: kein Kunde."""
    return (gutschrift.get("customer_id") or "") == (invoice.get("customer_id") or "")


async def _gutschriften_reservieren(db, ids, invoice: dict) -> list:
    """Gutschriften **zuerst** verrechnen, dann anrechnen (AUDIT.md #68).

    Vorher wurde der Betrag aus der gelesenen Gutschrift angerechnet und die
    Verrechnung danach ohne Blick aufs Ergebnis geschrieben. War sie
    inzwischen anderweitig verrechnet oder ausgezahlt, zaehlte sie doppelt.
    Dieselbe ID zweimal im Aufruf zaehlte ebenfalls doppelt.

    Gibt die Gutschriften im Stand **vor** der Verrechnung zurueck - daraus
    stellt `_gutschriften_freigeben` ihn wieder her.
    """
    jetzt = datetime.now(timezone.utc).isoformat()
    reserviert = []
    for cn_id in dict.fromkeys(ids or []):
        # Nur ein Guthaben **dieses** Kunden tilgt seine Rechnung (AUDIT.md #89).
        # Vorher konnte ein Guthaben von Kunde B eine Rechnung von Kunde A
        # begleichen; danach stimmten Kundenguthaben und DATEV-Debitor nicht.
        gutschrift = await db.credit_notes.find_one(
            {"id": cn_id}, {"_id": 0, "credit_note_number": 1, "customer_id": 1})
        if gutschrift is None:
            await _gutschriften_freigeben(db, reserviert, invoice["id"])
            raise HTTPException(status_code=404, detail=f"Gutschrift {cn_id} nicht gefunden")
        if not _gleicher_kunde(gutschrift, invoice):
            await _gutschriften_freigeben(db, reserviert, invoice["id"])
            raise HTTPException(
                status_code=409,
                detail=(f"Gutschrift {gutschrift.get('credit_note_number') or cn_id} gehoert zu "
                        f"einem anderen Kunden als Rechnung {invoice.get('invoice_number')}."),
            )
        vorher = await db.credit_notes.find_one_and_update(
            {"id": cn_id, "settlement_status": "offen",
             "customer_id": gutschrift.get("customer_id")},
            {"$set": {
                "settlement_status": "verrechnet",
                "settlement_type": "verrechnung",
                "settled_invoice_id": invoice["id"],
                "settled_invoice_number": invoice.get("invoice_number"),
                "settled_date": jetzt,
                "updated_at": jetzt,
            }},
            projection={"_id": 0},
            return_document=ReturnDocument.BEFORE,
        )
        if vorher is None:
            await _gutschriften_freigeben(db, reserviert, invoice["id"])
            raise HTTPException(
                status_code=409,
                detail=(f"Gutschrift {gutschrift.get('credit_note_number') or cn_id} ist nicht mehr "
                        f"offen - sie wurde inzwischen verrechnet oder ausgezahlt. "
                        f"Bitte den Dialog neu oeffnen."),
            )
        reserviert.append(vorher)
    return reserviert


async def _gutschriften_freigeben(db, reserviert: list, invoice_id: str) -> None:
    """Die Verrechnung zuruecknehmen, wenn die Zahlung nicht zustande kommt."""
    for vorher in reserviert:
        await db.credit_notes.update_one(
            {"id": vorher["id"], "settlement_status": "verrechnet",
             "settled_invoice_id": invoice_id},
            {"$set": {feld: vorher.get(feld) for feld in _GUTSCHRIFT_VERRECHNUNG}},
        )


async def _zahlung_buchen(db, invoice: dict, *, amount, skonto_applied, payment_date, notes,
                         gutschriften: list, is_full_payment, payment_method, nutzer_id,
                         kopffelder: bool = True) -> dict:
    """Eine Zahlung an die Rechnung schreiben - der einzige Weg dorthin.

    `confirm-payment` und die Verrechnung einer Gutschrift (`settle`) gehen
    beide hier durch (AUDIT.md #89). Vorher setzte die Verrechnung nur die
    Gutschrift auf `verrechnet`; die Rechnung bekam weder Zahlung noch
    `paid_amount`, blieb offen und wurde gemahnt.

    `gutschriften` sind bereits reserviert (`_gutschriften_reservieren`);
    scheitert die Buchung, gehen sie zurueck. ``is_full_payment=None`` heisst
    "bezahlt, wenn gedeckt". ``kopffelder=False`` laesst Skonto und
    Zahlungsnotiz am Rechnungskopf stehen - eine Verrechnung ist keine
    Zahlung des Kunden und soll dessen letzte Angaben nicht ueberschreiben.
    """
    invoice_id = invoice["id"]
    credit_note_ids = [cn["id"] for cn in gutschriften]
    credit_total = 0.0
    for cn in gutschriften:
        # Gutschriftsbetrag aus derselben Quelle wie der Beleg (AUDIT.md #17).
        credit_total += await invoice_gross(db, cn)

    skonto_pct = invoice.get("skonto_percentage") or 0

    # Die Zahlungsliste wird nur geschrieben, solange sie so lang ist wie
    # gelesen (AUDIT.md #68). Vorher: lesen, in Python anhaengen, absolut
    # zurueckschreiben - von zwei gleichzeitigen Teilzahlungen verschwand eine,
    # und `paid_amount` stimmte nicht mehr. Bei einem Konflikt wird neu gelesen
    # und neu gerechnet; Skonto-Deckel und offener Betrag haengen am Bestand.
    for _ in range(ZAHLUNG_VERSUCHE):
        if invoice is None:
            await _gutschriften_freigeben(db, gutschriften, invoice_id)
            raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
        try:
            _assert_zahlbar(invoice)
        except HTTPException:
            await _gutschriften_freigeben(db, gutschriften, invoice_id)
            raise

        # Skonto gehoert zu **dieser** Zahlung, nicht zur ganzen Rechnung
        # (AUDIT.md #31). Vorher stand hier `gross * pct`, also der Skonto auf den
        # vollen Rechnungsbetrag - und das je Zahlung. Zwei Teilzahlungen mit
        # Skonto zaehlten ihn damit doppelt in `paid_amount`, und die Rechnung galt
        # als ueberzahlt, obwohl Geld fehlte.
        #
        # Wer 2 % Skonto zieht, ueberweist 98 % der Forderung: die Zahlung tilgt
        # `betrag / (1 - satz)`, und die Differenz ist der gewaehrte Skonto.
        payments = list(invoice.get("payments") or [])
        gross = await invoice_gross(db, invoice)
        bereits_getilgt = _getilgt(payments)
        offen = max(0.0, gross - bereits_getilgt)

        skonto_amount = 0.0
        if skonto_applied and 0 < skonto_pct < 100:
            satz = skonto_pct / 100
            skonto_amount = round((amount / (1 - satz)) - amount, 2)
            # Nie mehr, als noch offen ist: sonst waere die Rechnung durch Rundung
            # ueberzahlt.
            skonto_amount = max(0.0, min(skonto_amount, round(offen - amount - credit_total, 2)))

        payment_entry = {
            "date": payment_date,
            "amount": amount,
            "credit_amount": round(credit_total, 2),
            "skonto_applied": skonto_applied,
            "skonto_amount": skonto_amount,
            "payment_method": payment_method,
            "notes": notes,
            "credit_note_ids": credit_note_ids,
            "created_by": nutzer_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        payments.append(payment_entry)
        total_paid = _getilgt(payments)

        update = {
            "payments": payments,
            "paid_amount": total_paid,
            "paid_date": payment_date,
            "skonto_applied": skonto_applied,
            "skonto_amount": skonto_amount,
            "payment_notes": notes,
            "updated_at": datetime.now(timezone.utc),
        }
        if not kopffelder:
            for feld in ("skonto_applied", "skonto_amount", "payment_notes"):
                update.pop(feld)
        if is_full_payment or (is_full_payment is None and total_paid + 0.01 >= gross):
            update["status"] = "paid"
        if credit_note_ids:
            bisher = invoice.get("applied_credit_note_ids") or []
            update["applied_credit_note_ids"] = list(dict.fromkeys(bisher + credit_note_ids))

        geschrieben = await db.invoices.update_one(
            {"id": invoice_id,
             "status": {"$nin": list(KEINE_ZAHLUNG)},
             "$expr": {"$eq": [{"$size": {"$ifNull": ["$payments", []]}},
                               len(payments) - 1]}},
            {"$set": update},
        )
        if geschrieben.matched_count:
            break
        invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    else:
        await _gutschriften_freigeben(db, gutschriften, invoice_id)
        raise HTTPException(
            status_code=409,
            detail="Zur Rechnung wurden gerade weitere Zahlungen erfasst. Bitte erneut versuchen.",
        )

    return {
        "message": "Zahlung bestätigt",
        "credit_amount": round(credit_total, 2),
        "total_paid": total_paid,
        "skonto_amount": skonto_amount,
        "status": update.get("status", invoice.get("status")),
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
        "is_full_payment": bool    # true = Rechnung komplett bezahlt setzen (default: false)
    }
    """
    db = get_db()

    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    _assert_zahlbar(invoice)

    amount = data.get("amount", 0)
    if isinstance(amount, bool) or not isinstance(amount, (int, float)):
        raise HTTPException(status_code=422, detail="amount muss eine Zahl sein")
    if amount < 0:
        raise HTTPException(status_code=422, detail="amount darf nicht negativ sein")
    skonto_applied = data.get("skonto_applied", False)
    payment_date = data.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    notes = data.get("notes", "")
    # Voll bezahlt nur auf ausdruecklichen Wunsch (AUDIT.md #68). Der Default
    # `True` machte jede Zahlung ohne das Feld zur Vollzahlung; die Oberflaeche
    # schickt es immer mit.
    is_full_payment = bool(data.get("is_full_payment", False))
    payment_method = data.get("payment_method", "")

    # Gutschriften zuerst verbindlich verrechnen, dann den Betrag anrechnen.
    gutschriften = await _gutschriften_reservieren(db, data.get("credit_note_ids"), invoice)
    return await _zahlung_buchen(
        db, invoice, amount=amount, skonto_applied=skonto_applied,
        payment_date=payment_date, notes=notes, gutschriften=gutschriften,
        is_full_payment=is_full_payment, payment_method=payment_method,
        nutzer_id=current_user.id,
    )



@router.post("/invoices/{invoice_id}/mark-vorkasse")
async def mark_invoice_as_vorkasse(invoice_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Rechnung als Vorkasse markieren und Vorauszahlung vermerken.
    
    Body: { "vorkasse_amount": float, "vorkasse_paid_date": "2026-04-05" }
    """
    db = get_db()
    
    invoice = await db.invoices.find_one({"id": invoice_id})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")
    
    # Der Vermerk ueberschreibt `paid_amount` und den Status. Auf einer
    # Rechnung, an der schon Zahlungen haengen, ist das Datenverlust; auf einer
    # bereits vermerkten macht er die erste Vorkasse unsichtbar (AUDIT.md #13).
    if invoice.get("is_vorkasse"):
        raise HTTPException(
            status_code=409,
            detail=(f"Die Rechnung ist bereits als Vorkasse vermerkt "
                    f"({invoice.get('vorkasse_amount')} EUR)."),
        )
    if invoice.get("payments"):
        raise HTTPException(
            status_code=409,
            detail="Zur Rechnung sind bereits Zahlungen erfasst - Vorkasse waere ein Rueckschritt.",
        )
    assert_aenderbar(invoice, "Vorkasse vermerken")
    
    vorkasse_amount = data.get("vorkasse_amount", 0)
    if isinstance(vorkasse_amount, bool) or not isinstance(vorkasse_amount, (int, float)):
        raise HTTPException(status_code=422, detail="vorkasse_amount muss eine Zahl sein")
    if vorkasse_amount < 0:
        raise HTTPException(status_code=422, detail="vorkasse_amount darf nicht negativ sein")
    paid_date = data.get("vorkasse_paid_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # `paid` nur, wenn die Vorauszahlung den Beleg auch deckt. Vorher stand
    # **jede** Rechnung danach auf bezahlt, auch bei einer Anzahlung von 100 EUR
    # auf 595 EUR - im Mahnwesen tauchte sie damit nie wieder auf.
    gedeckt = vorkasse_amount + 0.01 >= await invoice_gross(db, invoice)
    
    update = {
        "is_vorkasse": True,
        "vorkasse_amount": vorkasse_amount,
        "paid_amount": vorkasse_amount,
        "paid_date": paid_date,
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
        "updated_at": datetime.now(timezone.utc),
    }
    if gedeckt:
        update["status"] = "paid"
    
    await db.invoices.update_one({"id": invoice_id}, {"$set": update})
    return {"message": "Vorkasse vermerkt", "vorkasse_amount": vorkasse_amount,
            "status": update.get("status", invoice.get("status"))}


async def _vorkasse_fuer_schlussrechnung(db, invoice_id: str) -> dict:
    """Die Vorkasse-Rechnung, zu der eine Schlussrechnung entstehen darf -
    sonst 404/400/409. Dieselben Absagen fuer Anlegen und Vorschau."""
    vorkasse_invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not vorkasse_invoice:
        raise HTTPException(status_code=404, detail="Vorkasse-Rechnung nicht gefunden")
    if not vorkasse_invoice.get("is_vorkasse"):
        raise HTTPException(status_code=400, detail="Rechnung ist keine Vorkasse-Rechnung")

    # Die Verlinkung beim Anlegen ueberschreibt `vorkasse_invoice_id`. Ohne
    # diese Pruefung liessen sich beliebig viele Schlussrechnungen zur selben
    # Vorkasse anlegen - jede mit eigener Nummer, jede beim Kunden faellig,
    # und nur die letzte noch auffindbar (AUDIT.md #13).
    if vorkasse_invoice.get("vorkasse_invoice_id"):
        raise HTTPException(
            status_code=409,
            detail=(f"Zur Vorkasse gibt es bereits die Schlussrechnung "
                    f"{vorkasse_invoice.get('vorkasse_invoice_number')}."),
        )
    return vorkasse_invoice


#: Was der Schlussrechnungs-Dialog an einer Position aendern darf. Alles
#: andere (Spezifikation, Klischee, Positionsnummer ...) kommt von der
#: Ursprungsposition der Vorkasse-Rechnung.
SCHLUSS_AENDERBAR = ("quantity", "price_per_1000", "total_price", "tax_rate",
                     "article_name", "article_number", "description")


def _schlussrechnung_positionen(vorkasse_invoice: dict, final_items) -> list:
    """Die Positionen der Schlussrechnung als `InvoiceItem`, mit **neuen** IDs.

    * Ohne ``final_items``: alle Positionen der Vorkasse-Rechnung.
    * Eine Position mit der ``id`` einer Ursprungsposition: die
      Ursprungsposition, nur `SCHLUSS_AENDERBAR` aus dem Rumpf. So schickt es
      der Dialog seit 2026-11-10; vorher baute der Server die Position allein
      aus Name, Menge und Preis neu, und Klischee, Spezifikation,
      Positionsnummer und Kunden-Artikelnummer gingen verloren.
    * Ohne oder mit unbekannter ``id`` (aeltere Aufrufer): so, wie sie kommt.

    Neue IDs, weil zwei Belege nie dieselben Positions-IDs tragen
    (CLAUDE.md 5.1b); vorher uebernahm die Schlussrechnung ohne
    ``final_items`` die der Vorkasse.
    """
    ursprung = {it["id"]: it for it in vorkasse_invoice.get("items") or []
                if isinstance(it, dict) and isinstance(it.get("id"), str)}
    if final_items is not None and not isinstance(final_items, list):
        raise HTTPException(status_code=422, detail="final_items muss eine Liste sein")
    if not final_items:
        roh = [dict(it) for it in vorkasse_invoice.get("items") or [] if isinstance(it, dict)]
    else:
        # Geld und Mengen nie negativ (AUDIT.md #77, CLAUDE.md 7).
        assert_keine_negativen_betraege({"final_items": final_items})
        roh = []
        for i, it in enumerate(final_items):
            if not isinstance(it, dict):
                raise HTTPException(status_code=422,
                                    detail=f"final_items[{i}] ist keine Position")
            basis = ursprung.get(it.get("id")) if isinstance(it.get("id"), str) else None
            if basis is None:
                roh.append(dict(it))
                continue
            pos = {**basis, **{k: it[k] for k in SCHLUSS_AENDERBAR if k in it}}
            # Menge oder Preis geaendert, Betrag nicht mitgeschickt: neu
            # rechnen wie `create_invoice`, sonst stuende der alte Betrag da.
            if "total_price" not in it and ("quantity" in it or "price_per_1000" in it):
                try:
                    pos["total_price"] = (float(pos.get("quantity") or 0) / 1000
                                          * float(pos.get("price_per_1000") or 0))
                except (TypeError, ValueError):
                    pass  # dann meldet `InvoiceItem` unten den Wert mit 422
            roh.append(pos)
    positionen = []
    for i, pos in enumerate(roh):
        pos.pop("id", None)
        try:
            positionen.append(InvoiceItem(**pos))
        except ValidationError as fehler:
            raise HTTPException(status_code=422, detail=[
                {"loc": ["final_items", i, *f["loc"]], "msg": f["msg"]}
                for f in fehler.errors()[:5]])
    return positionen


async def _schlussrechnung_entwurf(db, vorkasse_invoice: dict, final_items) -> dict:
    """Positionen und Summen der Schlussrechnung - **eine** Rechnung fuer
    Anlegen und Vorschau (`final-invoice-preview`), damit der Dialog zeigt,
    was entsteht.

    Fracht und Spediteur kommen unveraendert von der Vorkasse-Rechnung (seit
    2026-11-10; vorher fehlten sie, und die Differenz wies dem Kunden eine
    Gutschrift in Hoehe der Fracht aus). Summen ueber `invoice_totals` (mit
    Klischee-Faktor und Steuerfall des Kunden, AUDIT.md #17), die
    Klischeesumme aus denselben Belegzeilen (`document_lines`).
    """
    positionen = _schlussrechnung_positionen(vorkasse_invoice, final_items)
    try:
        fracht = round(float(vorkasse_invoice.get("transport_costs") or 0), 2)
    except (TypeError, ValueError):
        fracht = 0.0
    fracht = fracht if fracht > 0 else None
    zeilen = [it.dict() for it in positionen]
    netto, steuer, brutto, _gruppen = await invoice_totals(
        db, {"customer_id": vorkasse_invoice.get("customer_id"), "items": zeilen,
             "transport_costs": fracht})
    klischee = sum(z["net"] for z in document_lines(
        zeilen, await load_cliche_multipliers(db), fracht) if z["is_cliche"])
    vorkasse_amount = (vorkasse_invoice.get("vorkasse_amount")
                       or vorkasse_invoice.get("paid_amount") or 0)
    differenz = round(brutto - vorkasse_amount, 2)
    return {
        "items": positionen,
        "transport_costs": fracht,
        "transport_provider": vorkasse_invoice.get("transport_provider") if fracht else None,
        "net_total": netto,
        "tax_total": steuer,
        "gross_total": brutto,
        # Warenwert netto ohne Klischee und Fracht - fuer den Dialog, der beide
        # getrennt ausweist (die Fracht verteilt `transport_lines` centgenau).
        "goods_total": round(netto - klischee - (fracht or 0), 2),
        "cliche_total": round(klischee, 2),
        "vorkasse_amount": vorkasse_amount,
        "difference": differenz,
        "difference_label": ("Nachzahlung" if differenz > 0
                             else "Gutschrift" if differenz < 0 else "Ausgeglichen"),
    }


@router.post("/invoices/{invoice_id}/final-invoice-preview")
async def preview_final_invoice(invoice_id: str, data: dict = Body(default={}),
                                current_user: User = Depends(get_current_user)):
    """Summen der Schlussrechnung, ohne sie anzulegen (seit 2026-11-10).

    Rumpf ``{final_items?}`` wie `create-final-invoice`. Schreibt nichts und
    zieht keine Nummer. Der Dialog zeigt damit dieselben Zahlen, die das
    Anlegen ergibt; vorher rechnete er selbst (ohne Klischee, Fracht und
    Steuerbefreiung, ein Satz 0 wurde 19).
    """
    db = get_db()
    vorkasse_invoice = await _vorkasse_fuer_schlussrechnung(db, invoice_id)
    entwurf = await _schlussrechnung_entwurf(db, vorkasse_invoice, data.get("final_items"))
    return {k: v for k, v in entwurf.items() if k not in ("items", "transport_provider")}


@router.post("/invoices/{invoice_id}/create-final-invoice")
async def create_final_invoice(invoice_id: str, data: dict = Body(...), current_user: User = Depends(get_current_user)):
    """Schlussrechnung erstellen nach Wareneingang (bei Vorkasse).

    Berechnet die Differenz zwischen tatsächlichem Warenwert und Vorkasse-Betrag.
    Body: { "final_items": [...], "notes": "..." }

    Falls final_items nicht angegeben, werden die Originalpositionen übernommen.
    Positionen und Summen: `_schlussrechnung_entwurf`, dieselbe Rechnung wie
    die Vorschau. Belegkopf, Fracht und Klischee kommen von der Vorkasse
    (CLAUDE.md 5.6a).
    """
    db = get_db()

    vorkasse_invoice = await _vorkasse_fuer_schlussrechnung(db, invoice_id)
    entwurf = await _schlussrechnung_entwurf(db, vorkasse_invoice, data.get("final_items"))
    vorkasse_amount = entwurf["vorkasse_amount"]
    items = entwurf["items"]
    final_gross = entwurf["gross_total"]
    difference = entwurf["difference"]
    kopf = await belegkopf_der_rechnung(db, Invoice(**vorkasse_invoice))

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
        customer_id=_kunde_des_belegs(vorkasse_invoice),
        due_date=due_date,
        payment_terms=pt_enum,
        items=items,
        notes=data.get("notes") or f"Schlussrechnung zu Vorkasse {vorkasse_invoice.get('invoice_number')}",
        # Belegkopf, Fracht und Spediteur der Vorkasse (seit 2026-11-10; vorher
        # nur `order_confirmation_id` - die Schlussrechnung druckte keine
        # Kopfangaben und war ueber den Kundennamen nicht auffindbar).
        **kopf,
        transport_costs=entwurf["transport_costs"],
        transport_provider=entwurf["transport_provider"],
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
    
    # Erst die Vorkasse verknuepfen, dann einfuegen (AUDIT.md #32) - mit dem
    # erwarteten Ausgangszustand im Filter. `vorkasse_invoice_id: None` ist
    # zugleich die Sperre gegen die zweite Schlussrechnung (AUDIT.md #13).
    verknuepft = await db.invoices.update_one(
        {"id": invoice_id, "vorkasse_invoice_id": None},
        {"$set": {
            "vorkasse_invoice_id": final_invoice.id,
            "vorkasse_invoice_number": final_invoice.invoice_number,
            "is_final_invoice": False,
            "updated_at": datetime.now(timezone.utc),
        }}
    )
    if verknuepft.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Zur Vorkasse wurde inzwischen eine Schlussrechnung angelegt.",
        )

    try:
        await db.invoices.insert_one(final_invoice.dict())
    except Exception:
        await db.invoices.update_one(
            {"id": invoice_id, "vorkasse_invoice_id": final_invoice.id},
            {"$set": {
                "vorkasse_invoice_id": vorkasse_invoice.get("vorkasse_invoice_id"),
                "vorkasse_invoice_number": vorkasse_invoice.get("vorkasse_invoice_number"),
                "is_final_invoice": vorkasse_invoice.get("is_final_invoice", False),
                "updated_at": vorkasse_invoice.get("updated_at"),
            }},
        )
        raise
    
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
    # masse_text (mit masszahl): roh stand hier "89.0 x 67.0 mm" auf der
    # Rechnung (bis 2026-09-28), ohne Laenge "400 x - mm" (bis 2026-11-26).
    # Alle Masse in einer Zeile wie auf den Belegen ("160 x 250 + 50 mm",
    # `utils/format.masszeile`, seit 2026-12-09), die Legende in Klammern.
    format_text = masszeile(item)
    if format_text:
        legende = masslegende(item)
        lines.append(f"{format_text} ({legende})" if legende else format_text)

    # 2. Weight
    weight = item.get('weight_per_1000')
    if weight:
        lines.append(f"{masszahl(weight)} kg/1.000")

    # 3. Material + thickness
    mat = item.get('material')
    if mat:
        mat_display = label('material_types', mat) or mat.upper()
        thickness = item.get('material_thickness')
        mat_str = mat_display
        if thickness:
            mat_str += f" {masszahl(thickness)} µ"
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
            lines.append(f"+ {cm_display} {masszahl(cm_thick)} µ")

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
                # Wie auf den Belegen (`template_renderer.build_template_specs`,
                # seit 2026-12-09): ein ausgeschalteter Schalter faellt weg,
                # ein Feld ohne Bezeichnung zeigt nur den Wert.
                if f.get('type') == 'toggle' and not raw:
                    continue
                lines.append(f"{f.get('label') or key}: {rendered}" if name_zeigen(f) else rendered)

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

    # Load AB
    ab = None
    if ab_id:
        ab = await db.order_confirmations.find_one({"id": ab_id}, {"_id": 0})

    # Der Laufzettel wird ueber das Angebot abgeleitet (CLAUDE.md 5.13), wie in
    # der Vorbelegung aus der AB. Die beim Schritt "an die Logistik geben"
    # kopierte `running_sheet_id` ist nur noch Rueckfall fuer Altbestand ohne
    # Angebotsbezug: ein spaeter angelegter Laufzettel fehlte ihr, und mit ihm
    # Lieferbedingung, Zahlungstext und "Bestellt von" auf der Rechnung.
    running_sheet = (await laufzettel_zu_beleg(db, ab)
                     or await laufzettel_zu_beleg(db, packing_items[0] if packing_items else None))
    if running_sheet is None and rs_id:
        running_sheet = await db.running_sheets.find_one({"id": rs_id}, {"_id": 0})

    # Build invoice items from packing items (quantity from pack list)
    invoice_items = []
    # Je Position ihre AB-Position - dieselbe Zuordnung wie die Auto-Rechnung
    # im Warenausgang (`helpers/confirmations.ab_position_zur_verpackung`,
    # AUDIT.md #67). Vorher: zuerst `variant_id`, sonst die **letzte**
    # Position mit derselben `article_id` - zwei Positionen desselben Produkts
    # bekamen damit denselben Preis.
    abs_ = await lade_abs_zur_verpackung(db, packing_items, ab)
    bestellpositionen = await lade_bestellpositionen(db, packing_items)
    for pi in packing_items:
        ab_item = ab_position_zur_verpackung(
            pi, ab_zur_verpackung(pi, abs_, ab), bestellpositionen)

        qty = versandte_menge(pi)
        # Berechnet wird die **versandte** Menge, der Preis kommt aus der AB.
        # `invoice_position_price` rechnet ihn notfalls aus dem hinterlegten
        # Gesamtbetrag zurueck und kennt die freigegebene Staffel — hier stand
        # vorher `price_per_1000 or unit_price`, und beides fiel bei einer
        # Position ohne Preis je 1.000 lautlos auf 0 EUR.
        p1000, total = invoice_position_price(ab_item, qty) if ab_item else (0, 0)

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
            # Nicht auf dem Rechnungs-PDF; die Gutschrift liest sie von der
            # Rechnungsposition (CLAUDE.md 5.6d). Nur aus der AB-Position.
            "customer_article_number": (ab_item or {}).get("customer_article_number"),
            # Darueber findet das Storno- und Gutschrift-PDF die Bestellmenge
            # (`bestellmengen_der_rechnung`, CLAUDE.md 5.6e).
            "quote_position_number": angebotsposition(ab_item) if ab_item else None,
        }
        invoice_items.append(item)

    # If no packing items, fallback to AB items
    if not invoice_items and ab and ab.get("items"):
        for abi in ab["items"]:
            p1000, total = invoice_position_price(abi)
            qty = effective_quantity(abi)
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
                # fuer die Gutschrift, nicht fuers Rechnungs-PDF (CLAUDE.md 5.6d)
                "customer_article_number": abi.get("customer_article_number"),
                "quote_position_number": angebotsposition(abi),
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

    # Payment terms from running sheet or customer. Referenz: Laufzettel,
    # sonst Angebot (seit 2026-11-26, CLAUDE.md 5.13).
    angaben = rechnungsangaben(running_sheet, customer, referenz=await kundenreferenz(
        db, running_sheet, ab, packing_items[0] if packing_items else None))
    payment_text = angaben["payment_method_text"]
    delivery_terms = angaben["delivery_terms"]
    ordered_by = angaben["ordered_by"]
    customer_vat = angaben["customer_vat_id"]

    # Generate article descriptions and resolve article numbers for all items
    for item in invoice_items:
        item["description"] = await build_article_description(item, db)
        item["article_number"] = await resolve_article_number(item, db)

    # Positionen ohne Preis kenntlich machen. Die Vorbelegung bricht bewusst
    # nicht ab — wer geliefert hat, soll nicht vor einer Fehlermeldung stehen,
    # und der Preis laesst sich im Formular nachtragen. Sie darf nur nicht
    # **unbemerkt** ueber 0 EUR lauten: gebucht ist eine Rechnung nicht mehr
    # aenderbar (CLAUDE.md 5.6a).
    ohne_preis = positions_without_price(invoice_items)
    for item in invoice_items:
        item["price_missing"] = not (item.get("total_price") or item.get("price_per_1000"))

    kunden_name = kunden_anzeige(customer)

    # Fracht nur auf der ersten Rechnung des Auftrags (CLAUDE.md 5.6b); ein
    # Vorschlag - das Formular nennt die Rechnung, die sie schon traegt.
    fracht, fracht_schon = await rechnungsfracht(db, ab)

    return {
        "positions_without_price": ohne_preis,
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
        # Kein vorbelegtes Foliengewicht: das PDF rechnet es aus den Positionen
        # (Entscheidung des Betreibers, CLAUDE.md 5.6f).
        "foil_weight": "",
        "items": invoice_items,
        # Referenz = Kundenreferenz des Laufzettels (`rechnungsangaben`, CLAUDE.md
        # 5.6f), nicht mehr die Projektnummer; ohne Laufzettel leer.
        "internal_reference": angaben["internal_reference"],
        # Der Vorgangsbezug. Ohne ihn ist die Rechnung ein Beleg ohne
        # Vorgeschichte: der Laufzettel wird ueber `sales_quote_id` gefunden
        # (CLAUDE.md 5.13) und erscheint sonst nicht, und die Suche der
        # Uebersicht greift auf `customer_name` zu.
        "order_confirmation_number": (ab or {}).get("confirmation_number", ""),
        "sales_quote_id": (ab or {}).get("sales_quote_id") or (ab or {}).get("quote_id") or "",
        "quote_number": (ab or {}).get("quote_number", ""),
        "order_number": (ab or {}).get("order_number", ""),
        "customer_name": kunden_name,
        # **Nicht `ab["transport_costs"]`**: erreicht der Warenwert die
        # Freigrenze, liefert das Haus frei, und das Feld traegt trotzdem den
        # Preis des Spediteurs (CLAUDE.md §5.6b). Und nur auf der ersten
        # Rechnung des Auftrags (`rechnungsfracht`, seit 2026-11-26).
        "transport_costs": fracht,
        "fracht_bereits_berechnet": fracht_schon,
        "transport_provider": (ab or {}).get("transport_provider"),
        # Das Zahlungsziel entscheidet ueber Faelligkeit **und** Skontofrist.
        # Ohne es galt im Formular immer `net_30` - bei einem Kunden mit 14
        # oder 60 Tagen stand das falsche Datum auf der Rechnung.
        "payment_terms": (customer or {}).get("payment_terms") or "net_30",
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
        p1000, total = invoice_position_price(abi)
        qty = effective_quantity(abi)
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
            # fuer die Gutschrift, nicht fuers Rechnungs-PDF (CLAUDE.md 5.6d)
            "customer_article_number": abi.get("customer_article_number"),
            # Angebots-Positionsnummer der AB-Position: darueber findet das
            # Storno-PDF die Bestellmenge (CLAUDE.md 5.6e).
            "quote_position_number": angebotsposition(abi),
        }
        invoice_items.append(item)

    # Delivery address from customer (first delivery address or billing).
    # Die PLZ heisst im Adressmodell `postal_code` (`models/common.Address`);
    # bis 2026-10-21 stand hier `zip`, und die Lieferadresse der Rechnung kam
    # ohne Postleitzahl - derselbe Fehler wie beim Lieferschein (CLAUDE.md
    # 5.8). `zip` bleibt nur als Rueckfall fuer Altbestand.
    def plz_ort(adresse: dict) -> str:
        plz = adresse.get("postal_code") or adresse.get("zip") or ""
        return f'{plz} {adresse.get("city") or ""}'.strip()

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
            da_city = plz_ort(addr)
            da_country = addr.get("country", "")
        else:
            billing = customer.get("billing_address") or {}
            da_name = customer.get("company") or f'{customer.get("first_name", "")} {customer.get("last_name", "")}'.strip()
            da_street = billing.get("street", "")
            da_city = plz_ort(billing)
            da_country = billing.get("country", "")

    # Load running sheet for additional info
    running_sheet = None
    quote_id = ab.get("sales_quote_id")
    if quote_id:
        running_sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})
    # Referenz: Laufzettel, sonst Angebot (seit 2026-11-26, CLAUDE.md 5.13).
    angaben = rechnungsangaben(running_sheet, customer,
                               referenz=await kundenreferenz(db, running_sheet, ab))
    payment_text = angaben["payment_method_text"]
    delivery_terms = angaben["delivery_terms"]
    ordered_by = angaben["ordered_by"]
    customer_vat = angaben["customer_vat_id"]


    # Generate article descriptions and resolve article numbers for all items
    for item in invoice_items:
        item["description"] = await build_article_description(item, db)
        item["article_number"] = await resolve_article_number(item, db)

    # Positionen ohne Preis kenntlich machen. Die Vorbelegung bricht bewusst
    # nicht ab — wer geliefert hat, soll nicht vor einer Fehlermeldung stehen,
    # und der Preis laesst sich im Formular nachtragen. Sie darf nur nicht
    # **unbemerkt** ueber 0 EUR lauten: gebucht ist eine Rechnung nicht mehr
    # aenderbar (CLAUDE.md 5.6a).
    ohne_preis = positions_without_price(invoice_items)
    for item in invoice_items:
        item["price_missing"] = not (item.get("total_price") or item.get("price_per_1000"))

    kunden_name = kunden_anzeige(customer) or ab.get("customer_name", "")

    fracht, fracht_schon = await rechnungsfracht(db, ab)

    return {
        "positions_without_price": ohne_preis,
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
        # Das Foliengewicht wird nicht vorbelegt (Entscheidung des Betreibers,
        # CLAUDE.md 5.6f): das PDF rechnet es aus den Positionen der Rechnung,
        # ein von Hand eingetragener Wert geht vor. Bis 2026-10-22 rechnete die
        # Vorbelegung es selbst - mit `weight_per_1000` als Gramm ("0,025 kg"
        # statt 25 kg), und nach einer Mengenaenderung im Formular veraltet.
        "foil_weight": "",
        "items": invoice_items,
        # Referenz = Kundenreferenz des Laufzettels (`rechnungsangaben`, CLAUDE.md
        # 5.6f), nicht mehr Projekt- oder AB-Nummer; ohne Laufzettel leer.
        "internal_reference": angaben["internal_reference"],
        # Frei Haus heisst: keine Fracht auf der Rechnung (CLAUDE.md §5.6b) -
        # und nur auf der ersten des Auftrags (`rechnungsfracht`, seit
        # 2026-11-26). Ein Vorschlag; das Formular nennt die Rechnung, die
        # sie schon traegt.
        "transport_costs": fracht,
        "fracht_bereits_berechnet": fracht_schon,
        "transport_provider": ab.get("transport_provider"),
        # Der Vorgangsbezug. Ohne ihn ist die Rechnung ein Beleg ohne
        # Vorgeschichte: der Laufzettel wird ueber `sales_quote_id` gefunden
        # (CLAUDE.md 5.13) und erscheint sonst nicht, und die Suche der
        # Uebersicht greift auf `customer_name` zu.
        "order_confirmation_number": ab.get("confirmation_number", ""),
        "sales_quote_id": ab.get("sales_quote_id") or ab.get("quote_id") or "",
        "quote_number": ab.get("quote_number", ""),
        "order_number": ab.get("order_number", ""),
        "customer_name": kunden_name,
        # Das Zahlungsziel entscheidet ueber Faelligkeit **und** Skontofrist.
        # Ohne es galt im Formular immer `net_30` - bei einem Kunden mit 14
        # oder 60 Tagen stand das falsche Datum auf der Rechnung.
        "payment_terms": (customer or {}).get("payment_terms") or "net_30",
    }


# ============================================================================
# INVOICE EMAIL SEND
# ============================================================================

async def render_invoice_email(db, invoice: dict, language: str, message, empfaenger=(), *,
                               current_user):
    """E-Mail-HTML der Rechnung, fuer **Versand und Vorschau** (CLAUDE.md 5.9c).

    Ein reines Anschreiben wie bei Angebot und AB: Anrede (``anrede``, mit
    ``interne`` bei mehr als einem Empfaenger), Dank fuer die Bestellung beim
    Markennamen, Rechnungsnummer und -datum, Freitext, Rueckfrage-Satz mit
    Rechnungsmail und Telefon, Grussformel und die Signatur „Buchhaltung“
    (CLAUDE.md 5.9c, „Mail-Signaturen“; ``current_user`` nur, wenn sie den
    persoenlichen Teil zeigt oder abgeschaltet ist). Jeder eingesetzte Wert
    ist escaped (AUDIT.md #65), das baut
    `email_service.generate_customer_email_html`.

    Die Sprache wirkt nur auf den Mailtext: das Rechnungs-PDF kennt keine
    (`pdf_service.generate_invoice_html`) und bleibt deutsch.

    Liefert ``(html, customer_data, inline_anhaenge)``; ``inline_anhaenge``
    ist das Logo der Signatur (Versand: an ``send_email``, Vorschau: als
    ``data:`` eingesetzt).
    """
    from services import email_service
    from services.email_service import rechnungsfelder
    from .helpers.signaturen import signatur_fuer_mail

    customer_data = None
    if invoice.get("customer_id"):
        customer_data = await db.customers.find_one({"id": invoice["customer_id"]}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0}) or {}

    interne = ()
    if len(empfaenger) > 1:
        _, _, interne = await erlaubte_adressen(db)

    signatur_html, inline_anhaenge = await signatur_fuer_mail(
        db, "invoice", current_user, language, company_settings=company_settings)
    html = email_service.generate_customer_email_html(
        "invoice", customer_data, language=language, custom_message=message,
        empfaenger=empfaenger, interne=interne,
        felder=rechnungsfelder(invoice, company_settings, language),
        signatur_html=signatur_html,
    )
    return html, customer_data, inline_anhaenge


@router.post("/invoices/{invoice_id}/email-preview")
async def preview_invoice_email(invoice_id: str, preview_data: dict = Body(default={}), current_user: User = Depends(get_current_user)):
    """Rechnungs-Mail rendern, ohne zu versenden (CLAUDE.md 5.9c).

    Body: ``{"language", "message", "recipient_emails"}`` - die Empfaenger
    bestimmen die Anrede wie beim Versand, sind aber keine Pflicht und werden
    nicht geprueft: die Vorschau verschickt nichts.
    """
    from services.email_service import vorschau_mit_logo

    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")

    roh = preview_data.get("recipient_emails")
    if roh is None:
        roh = [preview_data.get("recipient_email")]
    elif not isinstance(roh, list):
        raise HTTPException(status_code=422, detail="recipient_emails muss eine Liste sein")
    empfaenger = [a.strip() for a in roh if isinstance(a, str) and a.strip()]

    language = preview_data.get("language") or "de"
    html, _, inline_anhaenge = await render_invoice_email(
        db, invoice, language, preview_data.get("message", ""), empfaenger,
        current_user=current_user)
    number = invoice.get("invoice_number", "")
    return {
        "subject": preview_data.get("subject") or f"Rechnung {number}",
        # Das Logo der Signatur als data:-URI (CLAUDE.md 5.9c). Nur in der Vorschau.
        "html": vorschau_mit_logo(html, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "language": language,
        "attachment_name": f"Rechnung_{number}.pdf",
    }


@router.post("/invoices/{invoice_id}/send-email")
async def send_invoice_email(invoice_id: str, email_data: dict, current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send invoice via email with PDF attachment"""
    import base64
    from services import email_service

    db = get_db()
    invoice = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Rechnung nicht gefunden")

    # Empfaenger pruefen (AUDIT.md #7): Adressformat, und danach die Frage,
    # ob die Adresse ueberhaupt zu diesem Beleg gehoert.
    recipient_email = clean_recipient(email_data.get("recipient_email"))
    herkunft = await pruefe_empfaenger(
        db, recipient_email, current_user, kunden_ids=(invoice.get("customer_id"),))

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94).
    await schutz.pruefen(db, current_user, belegart="invoice", beleg_id=invoice_id,
                         empfaenger=recipient_email, beleg="Die Rechnung")

    subject = clean_subject(email_data.get("subject"), f"Rechnung {invoice['invoice_number']}")
    # Nur der Mailtext wechselt die Sprache, das PDF bleibt deutsch (CLAUDE.md 5.9c).
    language = email_data.get("language") or "de"

    # E-Mail-HTML ueber denselben Renderer wie die Vorschau.
    email_html, customer_data, inline_anhaenge = await render_invoice_email(
        db, invoice, language, email_data.get("message", ""), [recipient_email],
        current_user=current_user)

    company_settings, cliche_multipliers = await _prepare_pdf_service(db, invoice.get('items'))

    # Anhang ist immer die E-Rechnung: strict=True lässt den Versand mit 422
    # scheitern, statt dem Kunden ein PDF ohne factur-x.xml zu schicken.
    pdf_html = await rechnungs_html(db, invoice, customer_data)
    pdf_bytes, _ = await render_zugferd_pdf(
        db, invoice, customer_data, pdf_html, company_settings, cliche_multipliers,
        strict=True,
    )

    attachments = [{
        "filename": f"Rechnung_{invoice['invoice_number']}.pdf",
        "content": base64.b64encode(pdf_bytes).decode('utf-8')
    }]

    # Add saved attachments
    for att_id in as_ids(email_data.get("attachment_ids"), "attachment_ids"):
        att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
        if att and att.get("file_data"):
            attachments.append({
                "filename": att.get("filename", "attachment.pdf"),
                "content": att["file_data"]
            })

    # Custom attachment
    # Typ und Groesse pruefen (AUDIT.md #7): vorher ging jeder Base64-Inhalt
    # unter jedem Dateinamen raus, auch eine .exe.
    geprueft = clean_attachment(email_data.get("custom_attachment"))
    if geprueft:
        attachments.append(geprueft)

    # Absender: der versendende Mitarbeiter (CLAUDE.md 5.9a). Das Logo der
    # Signatur inline (cid:), nicht in `attachments` (CLAUDE.md 5.9c).
    absender = await absender_des_nutzers(db, current_user)
    result = await email_service.send_email(
        absender=absender,
        to=recipient_email,
        subject=subject,
        html_content=email_html,
        attachments=attachments,
        inline_attachments=inline_anhaenge,
    )

    # Der teuerste Fall des Befunds: die Rechnung galt als versendet, obwohl
    # sie nie ankam - Zahlungs- und Mahnfristen liefen von einem Datum, an dem
    # nichts passiert ist (AUDIT.md #16).
    assert_mail_versendet(result, "Die Rechnung")
    await protokolliere(
        db, absender=absender, belegart="invoice", beleg_id=invoice_id,
        belegnummer=invoice.get("invoice_number"), empfaenger=recipient_email,
        herkunft=herkunft, betreff=subject, anhaenge=attachments,
        nutzer_id=current_user.id, kunde_id=invoice.get("customer_id"))
    # Nur ein Entwurf wird "versendet" (AUDIT.md #142). Eine bezahlte
    # Rechnung als Kopie zu schicken, stellte sie sonst wieder offen ins
    # Mahnwesen und hob die Sperre aus §5.6a auf.
    await markiere_versendet(db, "invoice", invoice_id)

    return result


@router.get("/invoices/{invoice_id}/mails")
async def get_invoice_mails(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Versandprotokoll: an wen ist dieser Beleg gegangen (AUDIT.md #7).

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router, damit sieht das Protokoll nur, wer den Beleg selbst
    sehen darf. Ein eigener Sammel-Endpunkt haette dafuer ein eigenes Modul
    gebraucht, das es nicht gibt.
    """
    return await protokoll(get_db(), "invoice", invoice_id)

@router.get("/invoices/{invoice_id}/running-sheet")
async def get_invoice_running_sheet(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Der Laufzettel des zugehoerigen Angebots, oder ``null``.

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router. Der Endpunkt unter `/running-sheets/` gehoert zu `sales`;
    wer nur Buchhaltung darf, saehe dort ein 403 statt des Laufzettels.

    ``null`` ist ein gueltiges Ergebnis — ein Beleg darf ohne Laufzettel
    entstehen, und der Laufzettel darf danach noch kommen (CLAUDE.md 5.13).
    """
    db = get_db()
    beleg = await db.invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not beleg:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return await laufzettel_zu_beleg(db, beleg)



# ============================================================================
# CREDIT NOTE PDF ROUTE
# ============================================================================

async def _gutschrift_kontext(db, credit_note: dict) -> dict:
    """Was das Gutschrift-PDF ausser der Gutschrift braucht (CLAUDE.md 5.6d).

    * ``rechnung``: die Rechnung, zu der sie gehoert - Nummer und Datum fuer
      den Kasten und die erste Positionszeile, die Lieferbedingung fuer das
      Seitenende und die Positionen fuer die Bestellmenge.
    * ``produkte``: die Produkte der Positionen nach ID (Warennummer), in
      einem Zugriff.
    * ``bestellmengen``: ``{invoice_item_id: Menge}`` aus der AB bzw. dem
      Angebot der Rechnung (`helpers.bestellmengen_der_rechnung`) - die
      Menge an der Rechnungsposition ist oft die gelieferte.
    """
    rechnung = None
    if credit_note.get("original_invoice_id"):
        rechnung = await db.invoices.find_one(
            {"id": credit_note["original_invoice_id"]},
            {"_id": 0, "invoice_number": 1, "invoice_date": 1, "created_at": 1,
             "delivery_terms": 1, "items": 1, "order_confirmation_id": 1,
             "sales_quote_id": 1})
    article_ids = sorted({str(i.get("article_id")) for i in credit_note.get("items") or []
                          if isinstance(i, dict) and i.get("article_id")})
    produkte = {}
    if article_ids:
        async for produkt in db.articles.find(
                {"id": {"$in": article_ids}},
                {"_id": 0, "id": 1, "customs_tariff_number": 1}):
            produkte[produkt["id"]] = produkt
    return {"rechnung": rechnung, "produkte": produkte,
            "bestellmengen": await bestellmengen_der_rechnung(db, rechnung) if rechnung else {}}


@router.get("/credit-notes/{credit_note_id}/pdf")
async def get_credit_note_pdf(credit_note_id: str, current_user: User = Depends(get_current_user)):
    """Gutschrift-PDF — ebenfalls ZUGFeRD (TypeCode 381), sofern die Daten reichen."""
    from fastapi.responses import Response
    from services import pdf_service
    from einvoice_generator import TYPE_CODE_CREDIT_NOTE

    db = get_db()
    credit_note = await db.credit_notes.find_one({"id": credit_note_id}, {"_id": 0})
    if not credit_note:
        raise HTTPException(status_code=404, detail="Credit note not found")

    customer_data = None
    if credit_note.get("customer_id"):
        customer_data = await db.customers.find_one({"id": credit_note["customer_id"]}, {"_id": 0})

    company_settings, cliche_multipliers = await _prepare_pdf_service(db, credit_note.get('items'))
    html_content = pdf_service.generate_credit_note_html(
        credit_note, customer_data, await _gutschrift_kontext(db, credit_note))
    pdf_bytes, errors = await render_zugferd_pdf(
        db, credit_note, customer_data, html_content, company_settings, cliche_multipliers,
        type_code=TYPE_CODE_CREDIT_NOTE,
    )

    headers = {
        # `inline` – siehe Rechnungs-PDF.
        "Content-Disposition": f'inline; filename="Gutschrift_{credit_note["credit_note_number"]}.pdf"',
        "X-EInvoice-Status": "zugferd" if not errors else "plain",
    }
    if errors:
        headers["X-EInvoice-Errors"] = quote("; ".join(errors))
    return Response(content=pdf_bytes, media_type="application/pdf", headers=headers)


# ============================================================================
# EINGANGSRECHNUNGEN (Incoming Invoices) - Simple file upload + metadata
# ============================================================================

import uuid
import os
from fastapi import UploadFile, File, Form, Body
from fastapi.responses import FileResponse

os.makedirs(INCOMING_INVOICE_DIR, exist_ok=True)

#: Kopffelder der Eingangsrechnung, die für die Kreditorenbuchung im
#: DATEV-Export gebraucht werden. Ohne sie taucht die Rechnung dort mit
#: Warnung auf, statt falsch gebucht zu werden.
INCOMING_BOOKING_FIELDS = (
    "invoice_date",              # Belegdatum (Rechnungsdatum des Lieferanten)
    "due_date",
    "supplier_invoice_number",   # Belegfeld 1
    "supplier_id",
    "tax_rate",
    "net_amount",
    "gross_amount",
)


def _clean_booking_fields(source: dict) -> dict:
    """Kopffelder normalisieren: leere Eingaben werden zu ``None``, Zahlen zu Zahlen."""
    result = {}
    for key in INCOMING_BOOKING_FIELDS:
        if key not in source:
            continue
        value = source.get(key)
        if value in ("", None):
            result[key] = None
            continue
        if key in ("tax_rate", "net_amount", "gross_amount"):
            try:
                result[key] = round(float(value), 2)
            except (TypeError, ValueError):
                result[key] = None
        else:
            result[key] = str(value)
    return result


async def _resolve_incoming_supplier(db, doc: dict, order_ids: list) -> None:
    """Lieferant setzen (in-place): explizit gewählt oder aus der Bestellung.

    Der Name wird mitgeschrieben, damit die Anzeige ohne zweite Abfrage
    auskommt; gebucht wird über die ID.
    """
    supplier_id = doc.get("supplier_id")
    if not supplier_id and order_ids:
        order = await db.purchase_orders.find_one(
            {"id": {"$in": order_ids}, "supplier_id": {"$ne": None}},
            {"_id": 0, "supplier_id": 1},
        )
        supplier_id = (order or {}).get("supplier_id")
        doc["supplier_id"] = supplier_id
    if supplier_id:
        supplier = await db.suppliers.find_one({"id": supplier_id}, {"_id": 0, "name": 1})
        doc["supplier_name"] = (supplier or {}).get("name")
    else:
        doc["supplier_name"] = None


@router.post("/incoming-invoices")
async def create_incoming_invoice(
    file: UploadFile = File(...),
    purchase_order_ids: str = Form(""),
    notes: str = Form(""),
    invoice_date: str = Form(""),
    due_date: str = Form(""),
    supplier_invoice_number: str = Form(""),
    supplier_id: str = Form(""),
    tax_rate: str = Form(""),
    net_amount: str = Form(""),
    gross_amount: str = Form(""),
    current_user: User = Depends(get_current_user),
):
    """Upload an incoming invoice file with optional metadata."""
    db = get_db()

    invoice_id = str(uuid.uuid4())
    # Blockweise und mit Abbruch (AUDIT.md #91) - nicht erst alles lesen.
    content = await lese_begrenzt(file, file.filename or "Datei")
    # Endung, Groesse und Inhaltstyp pruefen (AUDIT.md #8). Vorher landete
    # jede Datei unter jeder Endung auf der Platte, und `file.content_type`
    # aus dem Request wurde als Typ gespeichert - das Frontend machte daraus
    # einen Blob im eigenen Origin.
    ext, content_type = pruefe_upload(file.filename, content, vorgabe_endung=".pdf")
    safe_name = f"{invoice_id}{ext}"
    file_path = os.path.join(INCOMING_INVOICE_DIR, safe_name)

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
        # Aus der Endung abgeleitet, nicht aus dem Request (AUDIT.md #8).
        "file_type": content_type,
        "purchase_order_ids": order_ids,
        "purchase_order_refs": order_refs,
        "positions": [],
        "notes": notes or None,
        "is_paid": False,
        # Die ID, nicht die Adresse (AUDIT.md #35).
        "uploaded_by": current_user.id,
        "created_at": datetime.now(timezone.utc),
        "updated_at": None,
        **_clean_booking_fields({
            "invoice_date": invoice_date, "due_date": due_date,
            "supplier_invoice_number": supplier_invoice_number, "supplier_id": supplier_id,
            "tax_rate": tax_rate, "net_amount": net_amount, "gross_amount": gross_amount,
        }),
    }
    await _resolve_incoming_supplier(db, doc, order_ids)
    await db.incoming_invoices.insert_one(doc)
    doc.pop("_id", None)
    return doc


@router.get("/incoming-invoices")
async def get_incoming_invoices(antwort: Response, q: str = "",
                                skip: int = 0, limit: int = STANDARD_LISTE,
                                current_user: User = Depends(get_current_user)):
    """Eingangsrechnungen - Kappung siehe `helpers/listen` (AUDIT.md #41).

    **Kein `?jahr=`**: die Nummer ist die des *Lieferanten* und folgt keinem
    eigenen Nummernkreis - ein `-2026-` steht dort nicht zuverlaessig.
    """
    db = get_db()
    items = await uebersicht(db, "incoming_invoices", uebersicht_filter(
        such_filter(q, ("invoice_number", "supplier_name")),
    ), antwort=antwort, skip=skip, limit=limit)
    # `uploaded_by` ist seit AUDIT.md #35 die Nutzer-ID; den Namen legt
    # `mit_namen` als `uploaded_by_name` daneben - ein Zugriff fuer alle
    # Zeilen, nicht einer je Rechnung.
    return await mit_namen(db, items)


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
        order_ids = as_ids(data["purchase_order_ids"], "purchase_order_ids")
        update["purchase_order_ids"] = order_ids
        # Refresh order refs
        if order_ids:
            orders = await db.purchase_orders.find(
                {"id": {"$in": order_ids}}, {"_id": 0, "id": 1, "order_number": 1, "supplier_name": 1}
            ).to_list(100)
            update["purchase_order_refs"] = [{"id": o["id"], "order_number": o.get("order_number", ""), "supplier_name": o.get("supplier_name", "")} for o in orders]
        else:
            update["purchase_order_refs"] = []

    booking_fields = _clean_booking_fields(data)
    if booking_fields:
        update.update(booking_fields)
        merged = {**invoice, **update}
        await _resolve_incoming_supplier(
            db, merged, update.get("purchase_order_ids", invoice.get("purchase_order_ids") or []),
        )
        update["supplier_id"] = merged.get("supplier_id")
        update["supplier_name"] = merged.get("supplier_name")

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
    datei_entfernen(invoice.get("file_path"), INCOMING_INVOICE_DIR)

    await db.incoming_invoices.delete_one({"id": invoice_id})
    return {"success": True}


@router.get("/incoming-invoices/{invoice_id}/download")
async def download_incoming_invoice(invoice_id: str, current_user: User = Depends(get_current_user)):
    """Download the invoice file."""
    db = get_db()
    invoice = await db.incoming_invoices.find_one({"id": invoice_id}, {"_id": 0})
    if not invoice:
        raise HTTPException(status_code=404, detail="Eingangsrechnung nicht gefunden")

    # Nur aus der Ablage (AUDIT.md #110) - der Pfad kommt aus der Datenbank.
    file_path = pfad_im_verzeichnis(invoice.get("file_path"), INCOMING_INVOICE_DIR)
    if not file_path or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Datei nicht gefunden")

    return FileResponse(
        path=file_path,
        filename=invoice.get("filename", "invoice"),
        media_type=invoice.get("file_type", "application/octet-stream"),
    )


# ============================================================================
# EINGANGSRECHNUNGEN - Positionen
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
    multipliers = await load_cliche_multipliers(db)
    positions = []
    for order in orders:
        for idx, item in enumerate(order.get("items", [])):
            qty = item.get("received_quantity") or item.get("quantity", 0)
            p1000 = item.get("purchase_price_per_1000") or item.get("price_per_1000") or 0
            total = round((qty / 1000) * p1000, 2) if qty and p1000 else 0
            positions.append({
                "id": str(uuid.uuid4()),
                "article_name": item.get("article_name", ""),
                "variant_number": item.get("variant_number") or "",
                "quantity": qty,
                "price_per_1000": p1000,
                "total_price": total,
                # Effektive Klischeekosten der Bestellposition (Grundbetrag ×
                # Faktor der Farbanzahl) — auf der Rechnungsposition steht damit
                # der Betrag, nicht mehr der Grundbetrag je Klischee.
                "cliche_costs": calculate_item_cliche(item, multipliers),
                "cliche_factor": resolve_cliche_multiplier(item.get("color_count"), multipliers),
                "matched_order_id": order["id"],
                "matched_item_index": idx,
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
            # Artikelnummer (Variante) und Bestellnummer stehen sichtbar in der
            # Positionstabelle. `prefill-from-orders` liefert beide mit; ohne sie
            # hier fielen sie beim ersten Speichern wieder heraus.
            "variant_number": pos.get("variant_number") or "",
            "order_number": pos.get("order_number") or "",
            "quantity": pos.get("quantity", 0),
            "price_per_unit": pos.get("price_per_unit", 0),
            "price_per_1000": pos.get("price_per_1000", 0),
            "total_price": pos.get("total_price", 0),
            # Klischeekosten der Position (bereits mit dem Farb-Faktor multipliziert,
            # siehe prefill-from-orders); sie zählen zusätzlich zum Warenwert und
            # stecken deshalb NICHT in `total_price`.
            "cliche_costs": pos.get("cliche_costs") or 0,
            "cliche_factor": pos.get("cliche_factor"),
            "matched_order_id": pos.get("matched_order_id"),
            "matched_item_index": pos.get("matched_item_index"),
            "notes": pos.get("notes"),
        })

    await db.incoming_invoices.update_one(
        {"id": invoice_id},
        {"$set": {"positions": validated, "updated_at": datetime.now(timezone.utc).isoformat()}}
    )

    return {"success": True, "positions": validated}
