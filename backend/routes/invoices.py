"""
Invoice Routes für das ERP-System
Enthält: Invoices, Credit Notes, Kundenguthaben.
Mahnwesen (`dunning.py`), Provisionen (`commissions.py`) und
Eingangsrechnungen (`incoming_invoices.py`) haben seit 2026-12-10 eigene Router.
"""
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
    DunningLevel,
)
from utils.mail_guard import clean_attachment, clean_recipient, clean_subject
from .helpers.versandschutz import Versandschutz, versandschutz
from .helpers import (
    validiere_gegen,
    assert_keine_negativen_betraege,
    as_ids, optional_id,
    get_db, get_current_user,
    generate_invoice_number, generate_credit_note_number,
    generate_storno_number,
    calculate_due_date, get_skonto_config,
    load_cliche_multipliers,
    laufzettel_zu_beleg, zahlungsart_text,
    filter_update, INVOICE_GESPERRT, assert_mail_versendet,
    kunden_artikelnummern_pruefen, bestellmengen_der_rechnung,
    invoice_gross, invoice_totals,
    kunden as kundenhilfe, loeschen,
    markiere_versendet, protokoll, protokolliere, absender_des_nutzers, absender_anzeige, pruefe_empfaenger,
    erlaubte_adressen,
    STANDARD_LISTE, alle_dokumente, jahr_filter, such_filter, uebersicht,
    uebersicht_filter,
    ab_position_zur_verpackung, lade_bestellpositionen,
    lade_abs_zur_verpackung, ab_zur_verpackung,
)
from .helpers.rechnungsentwurf import (kopfangaben, lieferadresse_des_kunden,
                                       lieferadresse_des_lieferscheins, position_aus_ab,
                                       position_aus_lieferschein, position_aus_versand)
from utils.pricing import (document_lines, getilgt,
                          positions_without_price,
                          skonto_gilt, skontobetrag)
from utils.format import kunden_anzeige, masslegende, masszahl, masszeile
from services.template_renderer import name_zeigen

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


async def positionen_abschliessen(db, invoice_items: list) -> list:
    """Beschreibung und Artikelnummer je Position, dazu das Kennzeichen fuer
    einen fehlenden Preis. Gibt die Positionen ohne Preis zurueck.

    Die Vorbelegung bricht bei einer Position ohne Preis bewusst nicht ab -
    wer geliefert hat, soll nicht vor einer Fehlermeldung stehen, und der Preis
    laesst sich im Formular nachtragen. Sie darf nur nicht **unbemerkt** ueber
    0 EUR lauten: gebucht ist eine Rechnung nicht mehr aenderbar (CLAUDE.md
    5.6a).
    """
    for item in invoice_items:
        item["description"] = await build_article_description(item, db)
        item["article_number"] = await resolve_article_number(item, db)
    ohne_preis = positions_without_price(invoice_items)
    for item in invoice_items:
        item["price_missing"] = not (item.get("total_price") or item.get("price_per_1000"))
    return ohne_preis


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
        # Berechnet wird die **versandte** Menge, der Preis kommt aus der AB.
        # Die Feldliste steht in `helpers/rechnungsentwurf` - eine fuer alle
        # Wege zur Rechnung.
        invoice_items.append(position_aus_versand(pi, ab_item))

    # If no packing items, fallback to AB items
    if not invoice_items and ab and ab.get("items"):
        invoice_items = [position_aus_ab(abi) for abi in ab["items"]]

    # Third fallback: use delivery note own items
    if not invoice_items and dn.get("items"):
        invoice_items = [position_aus_lieferschein(dni) for dni in dn["items"]]

    ohne_preis = await positionen_abschliessen(db, invoice_items)

    return {
        # Laufzettel-Angaben, Referenz, Vorgangsbezug, Frachtvorschlag und
        # Zahlungsziel: `rechnungsentwurf.kopfangaben`. Referenz: Laufzettel,
        # sonst Angebot (seit 2026-11-26, CLAUDE.md 5.13).
        **await kopfangaben(
            db, ab=ab, kunde=customer, laufzettel=running_sheet,
            referenzbelege=(ab, packing_items[0] if packing_items else None)),
        "positions_without_price": ohne_preis,
        "customer_id": customer_id or "",
        "delivery_note_number": dn.get("delivery_note_number", ""),
        "order_confirmation_id": ab_id or "",
        # Die Anschrift des Lieferscheins, ohne eine die des Kunden - wie auf
        # dem Lieferschein-PDF.
        **lieferadresse_des_lieferscheins(dn, customer),
        "items": invoice_items,
        "customer_name": kunden_anzeige(customer),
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

    # Die Positionen der AB, mit der freigegebenen Menge
    # (`rechnungsentwurf.position_aus_ab`).
    invoice_items = [position_aus_ab(abi) for abi in (ab.get("items") or [])]

    # Load running sheet for additional info
    running_sheet = None
    quote_id = ab.get("sales_quote_id")
    if quote_id:
        running_sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})
    ohne_preis = await positionen_abschliessen(db, invoice_items)

    return {
        # Laufzettel-Angaben, Referenz, Vorgangsbezug, Frachtvorschlag und
        # Zahlungsziel: `rechnungsentwurf.kopfangaben`.
        **await kopfangaben(db, ab=ab, kunde=customer, laufzettel=running_sheet,
                            referenzbelege=(ab,)),
        "positions_without_price": ohne_preis,
        "customer_id": customer_id or "",
        "order_confirmation_id": confirmation_id,
        "confirmation_number": ab.get("confirmation_number", ""),
        "delivery_note_number": "",
        # Erste Lieferadresse des Kunden, sonst seine Rechnungsanschrift.
        **lieferadresse_des_kunden(customer),
        "items": invoice_items,
        "customer_name": kunden_anzeige(customer) or ab.get("customer_name", ""),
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
