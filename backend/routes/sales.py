"""
Sales Routes für das ERP-System
Enthält: Sales Inquiries, Sales Quotes, Sales Folders, Quote Folders, Running Sheets, Order Confirmations
"""
from fastapi import APIRouter, HTTPException, Depends, Body, Response
from pydantic import BaseModel, Field, ValidationError
from typing import Annotated, List, Optional
from datetime import datetime, timezone
import uuid

from models import (
    User, UserRole, 
    SalesInquiry, SalesInquiryCreate,
    SalesQuote, SalesQuoteCreate, SalesQuoteItemCreate,
    SalesFolder, SalesFolderCreate, SalesFolderUpdate,
    QuoteFolder, QuoteFolderCreate, QuoteFolderUpdate,
    ConfirmationFolder, ConfirmationFolderCreate, ConfirmationFolderUpdate,
    RunningSheet, RunningSheetCreate,
    OrderConfirmation,
    DecoratedArticle, DecoratedArticleCreate
)
from models.sales import KUNDENREFERENZ_MAX, kundenreferenz
from utils.mail_guard import clean_attachment, clean_recipient, clean_subject
from .helpers.versandschutz import Versandschutz, versandschutz
from .helpers.notizen import interne_notiz, sammelnotiz
from .helpers import verkaeufer as verkaeuferhilfe
from .helpers.ab_anlage import ab_aus_angebot
from .helpers.kundenartikel import (ergaenze_kunden_artikelnummern,
                                    merke_kunden_artikelnummern,
                                    nummern_nach_artikelwechsel)
from .helpers.artikel_verknuepfung import (artikel_folgt_spezifikation,
                                           auto_link_articles, ohne_produkt,
                                           spez_geaendert)
from .helpers import (
    hat_bestellung,
    kunden_artikelnummern_pruefen,
    positionsnotizen_pruefen,
    angebotene_spezifikation_bewahren,
    loeschen,
    lesbare, validiere_gegen,
    assert_keine_negativen_betraege,
    ab_anlage_sperre,
    as_ids, optional_id,
    get_db, get_current_user,
    generate_inquiry_number, generate_quote_number,
    prepare_inquiry_for_mongo, ensure_item_ids, generate_customer_number,
    generate_project_number,
    load_cliche_multipliers,
    belegfracht, load_frei_haus_schwelle,
    adopt_inline_attachments, resolve_selected_print_files,
    filter_update, assert_status_transition,
    QUOTE_GESPERRT, QUOTE_GESCHUETZTE_STATUS, CONFIRMATION_GESPERRT,
    inline_pdf, confirmations_for_quote,
    reserviere_quellen, gib_quellen_frei, assert_mail_versendet, suchmuster,
    markiere_versendet, protokoll, protokolliere, absender_des_nutzers, absender_anzeige, protokolliere_viele,
    pruefe_empfaenger,
    laufzettel_zu_beleg,
    empfaenger_liste, erlaubte_adressen, pruefe_empfaenger_liste, vorschau_empfaenger,
    assert_ordner_zuweisbar, Ordnerart, ordner_routen,
    steuer_kunde, steuer_kunden, mit_namen, nutzer_label,
    kunden as kundenhilfe,
    STANDARD_LISTE, jahr_filter, such_filter, uebersicht, uebersicht_filter,
    bewahre_entnahmen, entnahme_bedingung,
    loese_sammelbeleg_auf, ANGEBOT_RUECKFALL,
    user_has_permission,
)
from utils.pricing import (bestellposition_betrag, bestellsumme, calculate_item_total, effective_quantity,
                          frachtbetrag, klischee_fuer_bestellung, positionen_ohne_menge,
                          positionen_ohne_verkaufspreis, recalculate_totals)
from utils.address import backfill_customer_data, get_delivery_address, PALLET_MAP
from utils.liefertermine import kopffelder_der_termine
from utils.preiszeilen import (angebotsbasis, fuer_folgebeleg, gewaehlte_zeile,
                               gewaehlte_zeile_mit_stufe, mengen_schluessel,
                               menge as zeilenmenge, STUFE_GENAU, STUFE_MATERIAL, STUFE_MENGE,
                               volle_identitaet, wie_angeboten, zeilen as preiszeilen_der)
from utils.rpt import ohne_ek_preis
# Laufzettel-PDF: HTML und Dateiname stehen dort, weil auch die Pickliste
# (`routes/logistics.py`) den Laufzettel darueber baut (CLAUDE.md 5.13).
from .helpers.laufzettel_pdf import (
    laufzettel_dateiname as _laufzettel_dateiname,
    laufzettel_pdf_html,
)

router = APIRouter()


def recalculate_quote_totals(items, quote_status=None, cliche_multipliers=None,
                             customer=None, transport_costs=0):
    """Alias kept for backwards compatibility within this module.

    ``cliche_multipliers`` einmal je Request über ``load_cliche_multipliers``
    laden und hier hineinreichen – bei Listen-Endpunkten sonst ein DB-Zugriff
    pro Beleg. Für ``customer`` gilt dasselbe: ``helpers.steuer_kunde`` für
    einen Beleg, ``helpers.steuer_kunden`` für eine Liste.

    **Ohne ``customer`` gilt der Regelsatz von 19 %** (AUDIT.md #17). Ein
    steuerfreier EU-Kunde bekam damit ein Angebot mit ausgewiesener
    Mehrwertsteuer und danach eine Rechnung ohne.

    **Die Fracht gehoert in die Summe** (seit 2026-09-18). Zu uebergeben ist der
    berechenbare Betrag aus ``helpers.belegfracht`` — bei einer
    Frei-Haus-Lieferung ist das 0, obwohl ``transport_costs`` gesetzt bleibt.
    """
    return recalculate_totals(items, quote_status=quote_status,
                              cliche_multipliers=cliche_multipliers,
                              customer=customer, transport_costs=transport_costs)


# Die Bausteine "Artikel folgt der Spezifikation" stehen seit 2026-11-12 in
# `helpers/artikel_verknuepfung.py` - Angebot, Bestellung und die Wege aus der
# Einkaufsanfrage nutzen dieselben (CLAUDE.md 5.1b, 5.5d). Die alten Namen
# bleiben hier erhalten.
_auto_link_articles = auto_link_articles
_artikel_folgt_spezifikation = artikel_folgt_spezifikation


# ============================================================================
# ANGEBOTSPOSITIONEN
# ============================================================================

# Felder, die 1:1 aus der Quellposition in die Angebotsposition wandern.
_QUOTE_ITEM_COPIED_FIELDS = [
    "variant_id", "variant_number", "description",
    "material", "material_thickness", "material_look",
    "print_sides", "color_count", "print_motif",
    "width", "length", "weight_per_1000",
    "bottom_width", "bottom_fold", "header_size", "side_pocket", "folds", "flap",
    "cliche_costs", "delivery_time_min", "delivery_time_max",
    "supplier_id", "supplier_name", "group_id",
    "template_id", "template_version",
    # Nur fuer den Lieferschein (CLAUDE.md 5.15); geprueft in
    # `SalesQuoteItemCreate` bzw. `helpers.kunden_artikelnummern_pruefen`.
    "customer_article_number",
    # Notiz fuer den Lieferanten, nur aufs Bestell-PDF (CLAUDE.md 5.5g);
    # geprueft in `InquiryItem`/`SalesQuoteItemCreate`.
    "notes",
]


async def _supplier_delivery_times(db, supplier_id, cache: dict):
    """Lieferzeit eines Lieferanten aus dem Stamm, mit Cache gegen N+1."""
    if not supplier_id:
        return None, None
    if supplier_id not in cache:
        doc = await db.suppliers.find_one(
            {"id": supplier_id},
            {"_id": 0, "delivery_time_min": 1, "delivery_time_max": 1},
        )
        cache[supplier_id] = doc or {}
    cached = cache[supplier_id]
    return cached.get("delivery_time_min"), cached.get("delivery_time_max")


async def build_quote_item(db, src: dict, position_number: int = None,
                           supplier_cache: dict = None) -> dict:
    """Eine Quellposition in eine Angebotsposition übersetzen.

    Eine Quelle für beide Wege: Konvertierung aus der Verkaufsanfrage und das
    direkte Anlegen (``POST /sales-quotes``).

    ``price_per_1000`` ist immer der **VK** – der Einkauf steht in
    ``purchase_price_per_1000``. ``utils/pricing.calculate_item_total`` rechnet
    ohne Varianten mit ``price_per_1000``; stünde dort der EK, wäre der
    Einkaufspreis der Kundenpreis.
    """
    supplier_cache = {} if supplier_cache is None else supplier_cache

    item = {
        "id": str(uuid.uuid4()),
        "position_number": position_number or src.get("position_number") or 1,
        "article_id": src.get("article_id") or "unknown",
        "article_name": src.get("article_name") or "Unbekannt",
        "quantity": int(src.get("quantity") or 0),
        "purchase_price_per_1000": src.get("purchase_price_per_1000"),
        "compound_materials": src.get("compound_materials") or [],
        "staffed_prices": src.get("staffed_prices") or [],
        "attachments": src.get("attachments") or [],
        "material_alternatives": src.get("material_alternatives") or [],
        "print_alternatives": src.get("print_alternatives") or [],
        "selected_material_alt": -1,
        "selected_print_alt": -1,
        "template_values": src.get("template_values") or {},
        "variants": [dict(v) for v in (src.get("variants") or [])],
        # Lagerware: aus dem eigenen Lager statt aus einer Bestellung. Bewusst
        # hier und nicht in `_QUOTE_ITEM_COPIED_FIELDS` — `src.get()` lieferte
        # dort bei jedem normalen Angebot `None`, und `None` in einem
        # bool-Feld ließe die Vorabvalidierung `SalesQuote(**quote)` mit 422
        # scheitern.
        "is_stock_item": bool(src.get("is_stock_item")),
        "stock_article_id": src.get("stock_article_id"),
        "advance_delivery": bool(src.get("advance_delivery")),
        # RPT-Angaben der Anfrage, nur aufs Bestell-PDF (CLAUDE.md 5.5g).
        # Hier und nicht in `_QUOTE_ITEM_COPIED_FIELDS`: ohne Angaben muss
        # eine Liste stehen, `None` liesse `SalesQuote(**quote)` scheitern.
        "rpt_infos": [dict(r) for r in (src.get("rpt_infos") or []) if isinstance(r, dict)],
    }
    for field in _QUOTE_ITEM_COPIED_FIELDS:
        item[field] = src.get(field)

    price_per_1000 = float(src.get("price_per_1000") or 0)

    # Lagerware hat weder Lieferant noch Staffelvarianten: sie liegt fertig im
    # Lager und wird zum Festpreis verkauft. Eine Variantentabelle brächte hier
    # nur einen Einkaufspreis samt Lieferant zurück und machte aus der Position
    # wieder eine bestellbare.
    if item["is_stock_item"]:
        item["variants"] = []

    # Basis-Variante auf Item-Ebene spiegeln, wo dort nichts steht:
    # convert-to-purchase-order fällt auf die Item-Felder zurück, wenn die
    # Varianten-Auflösung nicht greift, und gruppiert die Bestellungen über
    # item.supplier_id.
    #
    # Seit 2026-11-27 (Preis je Kombination) die Basiszeile **unter den
    # angebotenen** (`utils.preiszeilen.angebotsbasis`: `is_base`, sonst
    # Hauptmaterial x Hauptdruck x Basismenge, sonst die erste angebotene) -
    # eine nicht angebotene Zeile kommt mit ins Angebot, wird aber nie Basis.
    # Eine Zeile **ohne Menge** setzt keine Menge, spiegelt EK, Lieferant,
    # Lieferzeit und VK aber trotzdem.
    base_variant = angebotsbasis(item)
    if base_variant:
        if not item["quantity"]:
            item["quantity"] = mengen_schluessel(base_variant.get("quantity")) or 0
        if not item.get("purchase_price_per_1000"):
            item["purchase_price_per_1000"] = base_variant.get("purchase_price_per_1000")
        if not item.get("supplier_id"):
            item["supplier_id"] = base_variant.get("supplier_id")
            item["supplier_name"] = base_variant.get("supplier_name")
        if item.get("delivery_time_min") is None:
            item["delivery_time_min"] = base_variant.get("delivery_time_min")
        if item.get("delivery_time_max") is None:
            item["delivery_time_max"] = base_variant.get("delivery_time_max")
        if not price_per_1000:
            price_per_1000 = float(base_variant.get("selected_vk_per_1000") or 0)

    # Lieferzeiten des Lieferanten (Transport) aus dem Stamm nachziehen –
    # sowohl fürs Item als auch je Variante (Spalte „Gesamt-Lieferzeit").
    if item.get("supplier_id"):
        item["supplier_delivery_time_min"], item["supplier_delivery_time_max"] = \
            await _supplier_delivery_times(db, item["supplier_id"], supplier_cache)
    for variant in item["variants"]:
        if variant.get("supplier_id"):
            variant["supplier_delivery_time_min"], variant["supplier_delivery_time_max"] = \
                await _supplier_delivery_times(db, variant["supplier_id"], supplier_cache)

    unit_price = price_per_1000 / 1000 if price_per_1000 else 0
    item["price_per_1000"] = price_per_1000
    item["unit_price"] = unit_price
    item["total_price"] = round(item["quantity"] * unit_price, 2) if item["quantity"] and unit_price else 0

    return item


# ============================================================================
# SALES INQUIRY ROUTES
# ============================================================================

@router.post("/sales-inquiries", response_model=SalesInquiry)
async def create_sales_inquiry(inquiry_data: SalesInquiryCreate, current_user: User = Depends(get_current_user)):
    """Create a new sales inquiry"""
    db = get_db()
    
    # Get customer name
    customer = await db.customers.find_one({"id": inquiry_data.customer_id})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    await loeschen.assert_kunde_aktiv(db, kunde=customer)
    
    customer_name = customer.get('company') or f"{customer.get('first_name')} {customer.get('last_name')}"
    
    # Generate inquiry number and project number
    inquiry_number = await generate_inquiry_number()
    project_number = await generate_project_number()
    
    # Ordner sind privat (AUDIT.md #30): nur ein Ordner, den dieser Nutzer
    # auch sieht. Ein fremder ergibt 404 - fuer ihn gibt es ihn nicht.
    folder_name = None
    if inquiry_data.folder_id:
        await assert_ordner_zuweisbar(db, "sales_folders", inquiry_data.folder_id, current_user)
        folder = await db.sales_folders.find_one({"id": inquiry_data.folder_id})
        if folder:
            folder_name = folder.get('name')
    
    # Create inquiry with ID
    inquiry_dict = inquiry_data.dict()
    inquiry_dict['id'] = str(uuid.uuid4())
    inquiry_dict['inquiry_number'] = inquiry_number
    inquiry_dict['project_number'] = project_number
    inquiry_dict['customer_name'] = customer_name
    inquiry_dict['folder_name'] = folder_name
    inquiry_dict['created_by'] = current_user.id
    inquiry_dict['created_at'] = datetime.now(timezone.utc)
    
    # Auto-save articles (variants) for each position via fingerprint check
    inquiry_dict = await _auto_link_articles(db, inquiry_dict)
    
    # Prepare for MongoDB
    inquiry_dict = prepare_inquiry_for_mongo(inquiry_dict)

    # Legacy-Clients schicken Anhänge noch als Base64 inline mit — in die zentrale
    # Kundenablage umschreiben, damit im Beleg nur die Referenz landet.
    await adopt_inline_attachments(db, inquiry_dict.get('items'), inquiry_dict.get('customer_id'), current_user)

    # Save to database
    await db.sales_inquiries.insert_one(inquiry_dict)
    
    return SalesInquiry(**inquiry_dict)


@router.get("/sales-inquiries", response_model=List[SalesInquiry])
async def get_sales_inquiries(antwort: Response, q: str = "", jahr: int = 0,
                              skip: int = 0, limit: int = STANDARD_LISTE,
                              current_user: User = Depends(get_current_user)):
    """Verkaufsanfragen.

    Vorher `to_list(1000)` ohne Hinweis (AUDIT.md #41): ab der 1.001. Anfrage
    fehlten die aeltesten wortlos. `?q=` sucht ueber Nummer und Kunde,
    `?jahr=` schraenkt auf ein Jahr ein, `X-Truncated` sagt, dass etwas fehlt.
    """
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("inquiry_number", "customer_name", "project_number", "customer_reference")),
        jahr_filter(jahr, "inquiry_number"),
    )
    inquiries = await uebersicht(db, "sales_inquiries", filter_, antwort=antwort,
                                 skip=skip, limit=limit)
    # Ein unlesbarer Beleg riss vorher die ganze Uebersicht mit (AUDIT.md #76).
    return lesbare(inquiries, SalesInquiry, antwort=antwort, nummernfeld="inquiry_number")


@router.get("/sales-inquiries/{inquiry_id}", response_model=SalesInquiry)
async def get_sales_inquiry(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific sales inquiry"""
    db = get_db()
    inquiry = await db.sales_inquiries.find_one({"id": inquiry_id})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Sales inquiry not found")
    
    # Enrich items: populate variant_number from article variants if missing
    items = inquiry.get("items", [])
    needs_update = False
    article_cache = {}
    for item in items:
        if item.get("variant_id") and not item.get("variant_number"):
            aid = item.get("article_id")
            if aid and aid not in article_cache:
                article_cache[aid] = await db.articles.find_one({"id": aid}, {"_id": 0})
            article = article_cache.get(aid)
            if article:
                for v in article.get("variants", []):
                    if v.get("id") == item["variant_id"]:
                        item["variant_number"] = v.get("article_number_7") or v.get("name")
                        needs_update = True
                        break
    
    # Persist the enrichment so future reads are fast
    if needs_update:
        await db.sales_inquiries.update_one({"id": inquiry_id}, {"$set": {"items": items}})
    
    return SalesInquiry(**inquiry)


@router.patch("/sales-inquiries/{inquiry_id}/folder")
async def set_sales_inquiry_folder(inquiry_id: str, data: dict = Body(...),
                                   current_user: User = Depends(get_current_user)):
    """Nur den Ordner einer Verkaufsanfrage setzen (AUDIT.md #38).

    Die Oberflaeche schickte dafuer das komplette, lokal zwischengespeicherte
    Anfrage-Objekt als PUT zurueck. Hatte ein Kollege die Anfrage inzwischen
    geaendert, ueberschrieb der **Ordner-Klick seine Positionen** mit dem alten
    Stand - lautlos, denn der Aufruf hatte einen leeren `catch`.

    Hier geht nur das eine Feld raus. Der Ordner wird wie ueberall auf
    Sichtbarkeit geprueft (AUDIT.md #30).
    """
    db = get_db()
    inquiry = await db.sales_inquiries.find_one({"id": inquiry_id}, {"_id": 0, "id": 1})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Verkaufsanfrage nicht gefunden")

    folder_id = optional_id(data.get("folder_id"), "folder_id")
    await assert_ordner_zuweisbar(db, "sales_folders", folder_id, current_user)

    folder_name = None
    if folder_id:
        folder = await db.sales_folders.find_one({"id": folder_id}, {"_id": 0, "name": 1})
        folder_name = (folder or {}).get("name")

    await db.sales_inquiries.update_one(
        {"id": inquiry_id},
        {"$set": {"folder_id": folder_id, "folder_name": folder_name,
                  "updated_at": datetime.now(timezone.utc).isoformat()}},
    )
    return {"id": inquiry_id, "folder_id": folder_id, "folder_name": folder_name}


@router.put("/sales-inquiries/{inquiry_id}", response_model=SalesInquiry)
async def update_sales_inquiry(inquiry_id: str, inquiry_data: SalesInquiryCreate, current_user: User = Depends(get_current_user)):
    """Update a sales inquiry"""
    db = get_db()
    
    existing = await db.sales_inquiries.find_one({"id": inquiry_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Sales inquiry not found")
    
    # Get customer name
    customer = await db.customers.find_one({"id": inquiry_data.customer_id})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    
    customer_name = customer.get('company') or f"{customer.get('first_name')} {customer.get('last_name')}"
    
    # Ordner sind privat (AUDIT.md #30): nur ein Ordner, den dieser Nutzer
    # auch sieht. Ein fremder ergibt 404 - fuer ihn gibt es ihn nicht.
    folder_name = None
    if inquiry_data.folder_id:
        await assert_ordner_zuweisbar(db, "sales_folders", inquiry_data.folder_id, current_user)
        folder = await db.sales_folders.find_one({"id": inquiry_data.folder_id})
        if folder:
            folder_name = folder.get('name')
    
    update_data = inquiry_data.dict()
    # Die interne Notiz (CLAUDE.md 5.1d) nur ueberschreiben, wenn der Aufrufer
    # sie mitschickt. Das Formular tut es immer; ein aelterer Aufrufer ohne
    # das Feld loeschte sie sonst mit dem Vorgabewert `None`.
    if "internal_notes" not in inquiry_data.model_fields_set:
        update_data.pop("internal_notes", None)
    # Die Kundenreferenz ebenso (seit 2026-11-26).
    if "customer_reference" not in inquiry_data.model_fields_set:
        update_data.pop("customer_reference", None)
    update_data["customer_name"] = customer_name
    update_data["folder_name"] = folder_name
    update_data["updated_at"] = datetime.now(timezone.utc)
    
    # Auto-save articles (variants) for each position via fingerprint check
    update_data = await _auto_link_articles(db, update_data)
    
    # Deduplicate items before saving
    update_data = prepare_inquiry_for_mongo(update_data)

    await adopt_inline_attachments(db, update_data.get('items'), update_data.get('customer_id'), current_user)

    await db.sales_inquiries.update_one({"id": inquiry_id}, {"$set": update_data})
    
    inquiry = await db.sales_inquiries.find_one({"id": inquiry_id})
    return SalesInquiry(**inquiry)


@router.delete("/sales-inquiries/{inquiry_id}")
async def delete_sales_inquiry(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Delete a sales inquiry (admin only)"""
    db = get_db()
    
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    result = await db.sales_inquiries.delete_one({"id": inquiry_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Sales inquiry not found")
    return {"message": "Sales inquiry deleted successfully"}


# ============================================================================
# ORDNER (Verkaufsanfragen, Angebote, Auftragsbestaetigungen)
# ============================================================================
#
# Die vier Endpunkte je Ordnerart kommen aus `helpers.ordner_routen`; bis
# 2026-09-25 standen sie hier dreimal wortgleich. Sie haengen an diesem Router,
# damit der Modul-Waechter `sales` sie schuetzt.

ordner_routen(router, Ordnerart(
    pfad="sales-folders", einzahl="sales_folder", sammlung="sales_folders",
    belege="sales_inquiries",
    modell=SalesFolder, anlegen=SalesFolderCreate, aendern=SalesFolderUpdate))
ordner_routen(router, Ordnerart(
    pfad="quote-folders", einzahl="quote_folder", sammlung="quote_folders",
    belege="sales_quotes", name_am_beleg=False,
    modell=QuoteFolder, anlegen=QuoteFolderCreate, aendern=QuoteFolderUpdate))
ordner_routen(router, Ordnerart(
    pfad="confirmation-folders", einzahl="confirmation_folder",
    sammlung="confirmation_folders", belege="order_confirmations",
    modell=ConfirmationFolder, anlegen=ConfirmationFolderCreate,
    aendern=ConfirmationFolderUpdate))


# ============================================================================
# SALES QUOTE ROUTES
# ============================================================================

@router.post("/sales-quotes")
async def create_sales_quote(quote_data: SalesQuoteCreate, current_user: User = Depends(get_current_user)):
    """Ein Angebot direkt anlegen – ohne vorherige Verkaufs- oder Einkaufsanfrage.

    Alles, was der Folgeprozess braucht, wird hier einmal erfasst: Spezifikation,
    VK/EK, Lieferant, Lieferzeit und die Varianten je Staffelmenge. Freigabe,
    Bestellung und Auftragsbestätigung laufen danach unverändert – keiner dieser
    Schritte greift auf eine Anfrage zurück.
    """
    db = get_db()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(quote_data.model_dump())

    customer = await db.customers.find_one({"id": quote_data.customer_id}, {"_id": 0})
    if not customer:
        raise HTTPException(status_code=404, detail="Customer not found")
    await loeschen.assert_kunde_aktiv(db, kunde=customer)
    if not quote_data.items:
        raise HTTPException(status_code=400, detail="Ein Angebot braucht mindestens eine Position")
    # Verkaeufer (CLAUDE.md 5.11): der genannte, sonst der Anlegende - auch
    # beim Duplizieren und bei `copy-for-new-order` (der Kopierende).
    seller_id = (await verkaeuferhilfe.pruefe_verkaeufer(db, quote_data.seller_id)
                 if quote_data.seller_id else current_user.id)

    customer_name = customer.get('company') or f"{customer.get('first_name')} {customer.get('last_name')}"

    # **Die Nummern kommen erst nach der Validierung** (AUDIT.md #42). Ein
    # unvollstaendiges Item endet in einem 422 - vorher waren dann schon eine
    # Angebots- und eine Projektnummer verbraucht. Lueckenlos ist der
    # Nummernkreis ohnehin nicht (CLAUDE.md 5.3: Loeschen reisst bewusst eine
    # Luecke), aber eine vermeidbare Luecke ist keine gute Luecke.
    PLATZHALTER = "wird-vergeben"

    # Herkunft bei einer Kopie: nur als Hinweis am Beleg. Die Kopie bekommt eine
    # eigene Angebots- und Projektnummer und startet unfreigegeben.
    copied_from_number = None
    if quote_data.copied_from_quote_id:
        source = await db.sales_quotes.find_one(
            {"id": quote_data.copied_from_quote_id}, {"_id": 0, "quote_number": 1})
        copied_from_number = (source or {}).get("quote_number")

    supplier_cache = {}
    quote_items = []
    for index, src in enumerate(quote_data.items):
        item = await build_quote_item(
            db, src.dict(), position_number=index + 1, supplier_cache=supplier_cache)
        quote_items.append(ensure_item_ids(item))

    quote = {
        "id": str(uuid.uuid4()),
        "quote_number": PLATZHALTER,
        "project_number": PLATZHALTER,
        "copied_from_quote_id": quote_data.copied_from_quote_id,
        "copied_from_quote_number": copied_from_number,
        "folder_id": quote_data.folder_id,
        "customer_id": quote_data.customer_id,
        "customer_name": customer_name,
        # Die Referenz des Kunden (CLAUDE.md 5.5i). Beim Duplizieren und bei
        # der Kopie fuer eine neue Bestellung schickt die Oberflaeche bzw.
        # `copy-for-new-order` sie bewusst nicht mit: sie gehoert zur Anfrage
        # des Kunden, die Kopie ist ein neuer Vorgang.
        "customer_reference": quote_data.customer_reference,
        "items": quote_items,
        "notes": quote_data.notes,
        "internal_notes": quote_data.internal_notes,
        "valid_until": quote_data.valid_until,
        "status": "draft",
        "approved": False,
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id,
        "seller_id": seller_id,
    }

    # Artikel-Variante je Position anlegen bzw. verknüpfen (Fingerprint). Die
    # beiden Konvertierungen brauchen das nicht – dort hat es die Anfrage schon
    # erledigt; hier gibt es keine Anfrage.
    quote = await _auto_link_articles(db, quote)
    # Erst jetzt steht die Variante fest: gemerkte Kunden-Artikelnummern in
    # Positionen ohne Nummer eintragen (CLAUDE.md 5.15).
    await ergaenze_kunden_artikelnummern(db, quote_data.customer_id, quote.get("items"))
    await adopt_inline_attachments(db, quote.get("items"), quote_data.customer_id, current_user)
    # Lieferadresse und Bedingungen aus dem Kundenstamm: convert-to-confirmation
    # liest sie direkt vom Angebot.
    backfill_customer_data(quote, customer)

    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        quote_items, "draft", await load_cliche_multipliers(db), customer=customer,
        transport_costs=await belegfracht(db, quote))
    quote["subtotal"] = subtotal
    quote["tax_amount"] = tax_amount
    quote["total_amount"] = total_amount

    # Vorab validieren: eine unvollständige Position schlüge sonst erst beim
    # Öffnen der Detailseite als 500 auf (dort hängt response_model=SalesQuote).
    try:
        SalesQuote(**quote)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Angebot unvollständig: {exc}") from exc

    # Jetzt erst die Nummern ziehen - ab hier kann nichts mehr fachlich scheitern.
    quote_number = await generate_quote_number()
    project_number = await generate_project_number()
    quote["quote_number"] = quote_number
    quote["project_number"] = project_number

    await db.sales_quotes.insert_one(quote)
    await merke_kunden_artikelnummern(db, quote_data.customer_id, quote.get("items"), current_user.id)

    return {
        "message": "Sales quote created",
        "id": quote["id"],
        "quote_id": quote["id"],
        "quote_number": quote_number,
        "project_number": project_number,
    }


#: Was eine Kopie für eine neue Bestellung nicht übernimmt - dieselbe Regel wie
#: „Duplizieren" (§5.1b): Freigabe, Teillieferungen und IDs gehören zum
#: Original. Was `SalesQuoteItemCreate` gar nicht kennt (`selected_*`,
#: Entnahmen, Herkunft aus einem Sammelangebot), fällt beim Bauen ohnehin weg.
#: Die Kopie startet vom **Angebotenen** (seit 2026-11-27,
#: `utils.preiszeilen.wie_angeboten`): eine freigegebene Position bekommt ihre
#: urspruengliche Hauptauswahl (`offered_spec`) zurueck in die Hauptfelder,
#: `offered_spec` und die `selected_*`-Auswahl gehen nicht mit.
KOPIE_OHNE = ("id", "approved", "selected_quantity", "deliveries", "unit_price", "total_price",
              "offered_spec", "selected_material_alt", "selected_print_alt")


def _kopierte_position(item: dict) -> dict:
    position = {k: v for k, v in wie_angeboten(item).items() if k not in KOPIE_OHNE}
    # Varianten-IDs neu, sonst trügen zwei Belege dieselben.
    position["variants"] = [
        {k: v for k, v in (variante or {}).items() if k != "id"}
        for variante in item.get("variants") or []
    ]
    return position


def _ungueltige_angaben(exc: ValidationError, items: list) -> str:
    """Welche Angaben der Kopie nicht durch die Prüfung kommen, als Stelle
    („Position 2: width“) - nie der rohe Pydantic-Text (AUDIT.md #46)."""
    stellen = []
    for fehler in exc.errors():
        loc = list(fehler.get("loc") or ())
        if len(loc) >= 2 and loc[0] == "items" and isinstance(loc[1], int):
            item = items[loc[1]] if loc[1] < len(items) else {}
            nr = (item or {}).get("position_number") or loc[1] + 1
            stelle = f"Position {nr}: " + ".".join(str(t) for t in loc[2:])
        else:
            stelle = ".".join(str(t) for t in loc)
        if stelle not in stellen:
            stellen.append(stelle)
    return ", ".join(stellen)


@router.post("/sales-quotes/{quote_id}/copy-for-new-order")
async def copy_quote_for_new_order(quote_id: str, current_user: User = Depends(get_current_user)):
    """Kopie eines schon bestellten Angebots, um neu zu bestellen (seit 2026-10-12).

    Zu einem Angebot gibt es nur einen Bestellsatz (`convert-to-purchase-order`
    lehnt einen zweiten mit 409 ab, AUDIT.md #12). Soll dieselbe Ware noch
    einmal bestellt werden, entsteht ein **eigener Vorgang**: eine Kopie wie
    beim Duplizieren - eigene Angebots- und Projektnummer, Entwurf, **ohne
    Freigabe**, die läuft auf der Kopie neu. Angelegt wird sie über
    `create_sales_quote`, mit denselben Prüfungen (inaktiver Kunde, Nummer erst
    nach der Validierung). Am Original und seinen Bestellungen ändert sich
    nichts. `vorherige_bestellungen` ist nur ein interner Hinweis; die
    Bestellung der Kopie übernimmt ihn (`_herkunft_der_bestellung`), PDF und
    Mail an den Lieferanten zeigen ihn nicht.
    """
    db = get_db()
    # Der Router prüft für POST auf eine Ressource nur „bearbeiten"; hier
    # entsteht ein neues Angebot.
    if not user_has_permission(current_user, "can_create_sales"):
        raise HTTPException(status_code=403, detail="Für die Kopie braucht es das Recht, Angebote anzulegen.")
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")
    if quote.get("status") in ("merged", "cancelled"):
        raise HTTPException(
            status_code=409,
            detail="Ein zusammengeführtes oder storniertes Angebot lässt sich so nicht neu bestellen.")
    bestellungen = await db.purchase_orders.find(
        {"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}},
        {"_id": 0, "order_number": 1},
    ).to_list(50)
    if not bestellungen:
        raise HTTPException(
            status_code=409,
            detail="Zu diesem Angebot gibt es noch keine Bestellung - bitte direkt bestellen.")
    nummern = sorted({b["order_number"] for b in bestellungen if b.get("order_number")})

    items = quote.get("items") or []
    try:
        daten = SalesQuoteCreate(
            customer_id=quote.get("customer_id"),
            copied_from_quote_id=quote_id,
            folder_id=quote.get("folder_id"),
            items=[_kopierte_position(i) for i in items],
            notes=quote.get("notes"),
            internal_notes=quote.get("internal_notes"),
        )
    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Angebot lässt sich nicht kopieren, ungültige Angaben: {_ungueltige_angaben(exc, items)}",
        ) from exc

    ergebnis = await create_sales_quote(daten, current_user)
    await db.sales_quotes.update_one(
        {"id": ergebnis["id"]}, {"$set": {"vorherige_bestellungen": nummern}})
    return {**ergebnis, "kopie_von": quote.get("quote_number"), "vorherige_bestellungen": nummern}


@router.get("/sales-quotes/{quote_id}/copies")
async def list_quote_copies(quote_id: str, current_user: User = Depends(get_current_user)):
    """Angebote, die aus diesem kopiert wurden - beim Lesen ermittelt, nicht
    gespeichert. Für den Hinweis „Kopien: ANG-…" auf der Detailseite."""
    db = get_db()
    kopien = await db.sales_quotes.find(
        {"copied_from_quote_id": quote_id},
        {"_id": 0, "id": 1, "quote_number": 1, "status": 1, "vorherige_bestellungen": 1},
    ).to_list(100)
    return sorted(kopien, key=lambda k: k.get("quote_number") or "")


#: Angebote in diesen Status lassen sich zu einem Sammelangebot zusammenführen.
#: Bewusst **ohne** freigegebene/angenommene: die Freigabe hält je Position die
#: gewählte Staffelmenge und Spezifikation fest (`selected_*`, §5.1). Beim
#: Kombinieren ginge sie entweder verloren oder wanderte ungeprüft mit, und der
#: Sammelbeleg müsste die Freigabe trotzdem neu durchlaufen.
COMBINABLE_QUOTE_STATUS = ("draft", "sent")


def _sammelreferenz(angebote: list):
    """Die Kundenreferenzen der Quellen eines Sammelangebots, jede einmal, mit
    „ / “ verbunden und auf ``KUNDENREFERENZ_MAX`` gekuerzt - oder ``None``."""
    gesehen = []
    for angebot in angebote:
        wert = str(angebot.get("customer_reference") or "").strip()
        if wert and wert not in gesehen:
            gesehen.append(wert)
    return " / ".join(gesehen)[:KUNDENREFERENZ_MAX].strip() or None


@router.post("/sales-quotes/combine")
async def combine_sales_quotes(data: dict, current_user: User = Depends(get_current_user)):
    """Mehrere Angebote zu einem Sammelangebot zusammenführen.

    Das Gegenstück zu `POST /purchase-orders/combine` — mit einem
    entscheidenden Unterschied: dort ist der gemeinsame Nenner der **Lieferant**
    (eine Sammelbestellung darf bewusst die Ware mehrerer Kunden bündeln), hier
    ist es der **Kunde**. Ein Angebot geht an genau eine Adresse; wären mehrere
    Kunden erlaubt, hingen die Positionsanhänge (Druckdaten) zudem an fremden
    Kundenablagen.

    Das Sammelangebot bekommt eine eigene Angebots- **und** Projektnummer: es
    ist ein eigener Vorgang, und die Herkunft steht ohnehin am Beleg
    (`merged_from`) und an jeder Position (`source_quote_number`). Die Quellen
    fallen auf `merged` und zeigen über `merged_into` auf den Sammelbeleg.

    Nicht übernommen werden **Transportkalkulation** (die gilt für die alte
    Zusammenstellung und wäre nach dem Zusammenführen schlicht falsch),
    **Freigabe** (kommt in diesen Status ohnehin nicht vor) und die Verweise auf
    die Anfragen — der Sammelbeleg stammt aus mehreren.
    """
    db = get_db()
    quote_ids = as_ids(data.get("quote_ids"), "quote_ids")

    if len(quote_ids) < 2:
        raise HTTPException(status_code=400, detail="Mindestens 2 Angebote zum Kombinieren erforderlich")

    quotes = []
    for qid in quote_ids:
        quote = await db.sales_quotes.find_one({"id": qid}, {"_id": 0})
        if not quote:
            raise HTTPException(status_code=404, detail=f"Angebot {qid} nicht gefunden")
        quotes.append(quote)

    # Reihenfolge stabil halten: der Aufrufer schickt die Auswahl in beliebiger
    # Reihenfolge, die Positionen sollen aber nach Angebotsnummer laufen.
    quotes.sort(key=lambda q: q.get("quote_number") or "")

    customer_ids = {q.get("customer_id") for q in quotes}
    if len(customer_ids) > 1:
        raise HTTPException(status_code=400, detail="Alle Angebote müssen denselben Kunden haben")
    if not customer_ids or not next(iter(customer_ids)):
        raise HTTPException(status_code=400, detail="Angebot ohne Kunde kann nicht kombiniert werden")

    falscher_status = [q["quote_number"] for q in quotes
                       if q.get("status") not in COMBINABLE_QUOTE_STATUS]
    if falscher_status:
        raise HTTPException(
            status_code=400,
            detail=("Nur Angebote im Status Entwurf oder Versendet lassen sich kombinieren. "
                    f"Nicht möglich: {', '.join(falscher_status)}"),
        )

    schon_zusammengefuehrt = [q["quote_number"] for q in quotes if q.get("merged_into")]
    if schon_zusammengefuehrt:
        raise HTTPException(
            status_code=400,
            detail=f"Folgende Angebote sind bereits zusammengeführt: {', '.join(schon_zusammengefuehrt)}",
        )

    customer_id = next(iter(customer_ids))
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not customer:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    await loeschen.assert_kunde_aktiv(db, kunde=customer)

    combined_items = []
    position = 1
    for quote in quotes:
        for item in quote.get("items") or []:
            # Kombinierbar sind nur Entwurf und Versendet; ein freigegebenes
            # und zurueck auf Entwurf gesetztes Angebot traegt aber noch seine
            # Freigabe. Dann startet die Position vom Angebotenen wie jede
            # Kopie (`wie_angeboten`, CLAUDE.md 5.1b) - sonst wanderte die
            # alte Auswahl ungeprueft mit.
            item_copy = wie_angeboten(item) if isinstance(item.get("offered_spec"), dict) else dict(item)
            # Positions- und Varianten-IDs neu vergeben: die Quellangebote
            # bleiben als Dokumente bestehen, und zwei Belege dürfen nicht
            # dieselben IDs tragen (gleiche Regel wie beim Duplizieren, §5.1b).
            item_copy.pop("id", None)
            item_copy["variants"] = [
                {k: v for k, v in (variant or {}).items() if k != "id"}
                for variant in (item.get("variants") or [])
            ]
            item_copy["source_quote_id"] = quote["id"]
            item_copy["source_quote_number"] = quote.get("quote_number")
            item_copy["source_position_number"] = item.get("position_number")
            item_copy["position_number"] = position
            combined_items.append(ensure_item_ids(item_copy))
            position += 1

    if not combined_items:
        raise HTTPException(status_code=400, detail="Die gewählten Angebote haben keine Positionen")
    # Mitgebrachte Kunden-Artikelnummern bleiben; fehlende kommen aus dem
    # Gedaechtnis (CLAUDE.md 5.15). Die Varianten stammen aus den Quellen.
    await ergaenze_kunden_artikelnummern(db, customer_id, combined_items)

    erste = quotes[0]
    combined = {
        "id": str(uuid.uuid4()),
        # Die Nummern kommen erst nach der Vorabpruefung (AUDIT.md #122).
        "quote_number": "",
        "project_number": "",
        "customer_id": customer_id,
        "customer_name": erste.get("customer_name"),
        "folder_id": erste.get("folder_id"),
        "items": combined_items,
        # Beide Notizen der Quellen als „[ANG-Nr] Text" (CLAUDE.md 5.1d). Die
        # interne wurde bis 2026-11-25 verworfen - und mit ihr die der Anfrage.
        "notes": sammelnotiz(quotes, "notes", "quote_number"),
        "internal_notes": sammelnotiz(quotes, "internal_notes", "quote_number"),
        # Die Referenzen der Quellen, jede einmal (seit 2026-11-26).
        "customer_reference": _sammelreferenz(quotes),
        "valid_until": erste.get("valid_until"),
        "status": "draft",
        "approved": False,
        "merged_into": None,
        "merged_from": [q["quote_number"] for q in quotes],
        "delivery_address": erste.get("delivery_address"),
        "payment_terms": erste.get("payment_terms"),
        "delivery_terms": erste.get("delivery_terms"),
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id,
        # Gemeinsamer Verkaeufer der Quellen, sonst der Zusammenfuehrende.
        "seller_id": await verkaeuferhilfe.sammel_verkaeufer(quotes, current_user.id, db),
    }
    backfill_customer_data(combined, customer)

    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        combined_items, "draft", await load_cliche_multipliers(db), customer=customer,
        transport_costs=await belegfracht(db, combined))
    combined["subtotal"] = subtotal
    combined["tax_amount"] = tax_amount
    combined["total_amount"] = total_amount

    # Vorab validieren — dieselbe Absicherung wie beim direkten Anlegen: eine
    # unvollständige Position schlüge sonst erst beim Öffnen der Detailseite als
    # 500 auf (dort hängt `response_model=SalesQuote`).
    try:
        SalesQuote(**combined)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Sammelangebot unvollständig: {exc}") from exc

    # Nummern erst nach allen Pruefungen ziehen (AUDIT.md #122) - sonst
    # verbrauchte jeder abgelehnte Versuch eine Angebots- und eine
    # Projektnummer, und die Luecke liesse sich nicht erklaeren.
    quote_number = await generate_quote_number()
    project_number = await generate_project_number()
    combined["quote_number"] = quote_number
    combined["project_number"] = project_number

    # **Erst reservieren, dann einfuegen** (AUDIT.md #15). Vorher lief es
    # andersherum, und der Status stand nur in einer vorgelagerten Pruefung,
    # nicht im Filter: zwei gleichzeitige Aufrufe ueber ueberlappende Angebote
    # erzeugten zwei Sammelbelege ueber dieselben Positionen.
    reserviert = await reserviere_quellen(
        db.sales_quotes, quotes, quote_number,
        {"status": {"$in": list(COMBINABLE_QUOTE_STATUS)}},
        "quote_number", "Angebot",
    )

    try:
        await db.sales_quotes.insert_one(combined)
    except Exception:
        # Sonst waeren die Quellen aus dem Ablauf, ohne dass es einen
        # Sammelbeleg gibt, auf den sie zeigen.
        await gib_quellen_frei(db.sales_quotes, reserviert, quote_number)
        raise
    await merke_kunden_artikelnummern(db, customer_id, combined_items, current_user.id)

    return {
        "message": "Sammelangebot erstellt",
        "id": combined["id"],
        "quote_id": combined["id"],
        "quote_number": quote_number,
        "project_number": project_number,
        "merged_from": combined["merged_from"],
        "items": combined_items,
    }


@router.get("/sales-quotes")
async def get_sales_quotes(antwort: Response, q: str = "", jahr: int = 0,
                           skip: int = 0, limit: int = STANDARD_LISTE,
                           current_user: User = Depends(get_current_user)):
    """Angebote - siehe `get_sales_inquiries` zur Kappung (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("quote_number", "customer_name", "project_number", "customer_reference")),
        jahr_filter(jahr, "quote_number"),
    )
    quotes = await uebersicht(db, "sales_quotes", filter_, antwort=antwort,
                              skip=skip, limit=limit)
    
    # Get all quote IDs that have running sheets
    running_sheet_quote_ids = set()
    rs_cursor = db.running_sheets.find({}, {"_id": 0, "quote_id": 1}).limit(5000)
    async for rs in rs_cursor:
        if rs.get("quote_id"):
            running_sheet_quote_ids.add(rs["quote_id"])
    
    # Recalculate totals dynamically for display
    cliche_multipliers = await load_cliche_multipliers(db)
    # Ein Kundenzugriff je Angebot waere N+1 — deshalb alle auf einmal.
    kunden = await steuer_kunden(db, [q.get("customer_id") for q in quotes])
    frei_haus_schwelle = await load_frei_haus_schwelle(db)
    for q in quotes:
        items = q.get("items", [])
        quote_status = q.get("status")
        subtotal, tax_amount, total_amount = recalculate_quote_totals(
            items, quote_status, cliche_multipliers,
            customer=kunden.get(q.get("customer_id")),
            transport_costs=frachtbetrag(q, frei_haus_schwelle))
        q["subtotal"] = subtotal
        q["tax_amount"] = tax_amount
        q["total_amount"] = total_amount
        q["has_running_sheet"] = q.get("id") in running_sheet_quote_ids
    # Der wirksame Verkaeufer samt Namen, auch fuer Altbestand ohne Feld -
    # in festen Zugriffen fuer die ganze Seite (CLAUDE.md 5.11).
    return await verkaeuferhilfe.mit_verkaeufer(db, quotes)


@router.get("/sales-quotes/{quote_id}", response_model=SalesQuote)
async def get_sales_quote(quote_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific sales quote"""
    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")
    
    # Ensure price_per_1000 is set on items (backfill for older quotes)
    items = quote.get("items", [])
    needs_update = False
    for item in items:
        if item.get("price_per_1000") is None and item.get("unit_price"):
            item["price_per_1000"] = round(float(item["unit_price"]) * 1000, 2)
            needs_update = True
    
    # Recalculate totals dynamically
    quote_status = quote.get("status")
    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        items, quote_status, await load_cliche_multipliers(db),
        customer=await steuer_kunde(db, quote.get("customer_id")),
        transport_costs=await belegfracht(db, quote))
    quote["subtotal"] = subtotal
    quote["tax_amount"] = tax_amount
    quote["total_amount"] = total_amount
    
    # Persist backfill if needed
    if needs_update or not quote.get("subtotal"):
        await db.sales_quotes.update_one(
            {"id": quote_id},
            {"$set": {"items": items, "subtotal": subtotal, "tax_amount": tax_amount, "total_amount": total_amount}}
        )
    
    # Backfill customer data if missing on the quote
    if not quote.get("delivery_address") or not quote.get("payment_terms"):
        customer_id = quote.get("customer_id")
        if customer_id:
            customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
            backfill_customer_data(quote, customer)

    await verkaeuferhilfe.mit_verkaeufer(db, quote)
    return SalesQuote(**quote)


@router.put("/sales-quotes/{quote_id}")
async def update_sales_quote(quote_id: str, quote_data: dict, current_user: User = Depends(get_current_user)):
    """Update a sales quote"""
    db = get_db()
    
    existing = await db.sales_quotes.find_one({"id": quote_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Nur bearbeitbare Felder (AUDIT.md #4). Vorher war jedes Feld
    # beschreibbar - auch `approved`, `quote_number` oder `merged_into`.
    quote_data = filter_update(quote_data, SalesQuote, QUOTE_GESPERRT)
    # Nur ein geaenderter Verkaeufer wird geprueft und geschrieben (CLAUDE.md 5.11).
    quote_data = await verkaeuferhilfe.verkaeufer_im_update(db, quote_data, existing)
    if "customer_reference" in quote_data:
        # Bereinigt wie beim Anlegen; ein ungueltiger Wert ist ein 422.
        try:
            quote_data["customer_reference"] = kundenreferenz(quote_data["customer_reference"])
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    kunden_artikelnummern_pruefen(quote_data.get("items"))
    positionsnotizen_pruefen(quote_data.get("items"), existing.get("items"))
    # Die angebotene Hauptauswahl schreibt die Freigabe einmal; danach bleibt
    # die gespeicherte (Preis je Kombination, CLAUDE.md 5.1).
    angebotene_spezifikation_bewahren(quote_data.get("items"), existing.get("items"))
    # Werte pruefen, nicht nur Schluessel (AUDIT.md #76): sonst faellt der
    # Beleg erst auf der Detailseite mit 500 (`response_model=SalesQuote`).
    validiere_gegen(SalesQuote, existing, quote_data)
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(quote_data)
    assert_status_transition(quote_data, existing, QUOTE_GESCHUETZTE_STATUS, "Angebot")
    # Und auch nicht heraus (2026-10-12, wie die Bestellung seit AUDIT.md
    # #78): ein zusammengefuehrtes Angebot kommt nur zurueck, wenn das
    # Sammelangebot geloescht wird. Vorher holte "Ablehnen" oder ein
    # beliebiger Status die Quelle zurueck, `merged_into` blieb stehen - das
    # Angebot war nirgends mehr weiterzufuehren, und dieselben Positionen
    # standen zugleich im Sammelangebot.
    neuer_status = quote_data.get("status")
    if existing.get("status") == "merged" and neuer_status not in (None, "merged"):
        raise HTTPException(
            status_code=409,
            detail=(f"Das Angebot ist im Sammelangebot {existing.get('merged_into') or '?'} "
                    "aufgegangen und wechselt seinen Status nicht über das Formular. "
                    "Zurück kommt es, wenn das Sammelangebot gelöscht wird."),
        )
    # Ordner sind privat (AUDIT.md #30): ein Beleg darf nur in einen Ordner,
    # den dieser Nutzer auch sieht - sonst verschwindet er fuer ihn aus der
    # Uebersicht und taucht beim Besitzer unerwartet auf.
    if "folder_id" in quote_data:
        await assert_ordner_zuweisbar(db, "quote_folders", quote_data["folder_id"], current_user)

    quote_data["updated_at"] = datetime.now(timezone.utc)
    await adopt_inline_attachments(
        db, quote_data.get("items"),
        quote_data.get("customer_id") or existing.get("customer_id"), current_user,
    )
    kunde_id = quote_data.get("customer_id") or existing.get("customer_id")
    if isinstance(quote_data.get("items"), list):
        # Der Artikel folgt der geaenderten Spezifikation (seit 2026-11-12,
        # CLAUDE.md 5.1b). Erst hier, nach allen Pruefungen: der Schritt legt
        # Artikel im Produktstamm an, ein abgelehntes Speichern soll keinen
        # hinterlassen. Und vor dem Merken - sonst merkte es die Nummer fuer
        # den alten Artikel.
        wechsel = await _artikel_folgt_spezifikation(
            db, quote_data["items"], existing.get("items"))
        # Die einzige Stelle im PUT, die eine Nummer setzt: sie folgt dem
        # Artikel, wenn der Nutzer sie nicht selbst geaendert hat (CLAUDE.md 5.15).
        await nummern_nach_artikelwechsel(db, kunde_id, wechsel)
    await db.sales_quotes.update_one({"id": quote_id}, {"$set": quote_data})
    # Nur merken, nie ergaenzen: wer die Nummer hier leert, will sie an
    # diesem Beleg nicht (CLAUDE.md 5.15).
    if quote_data.get("items"):
        await merke_kunden_artikelnummern(
            db, kunde_id, quote_data["items"], current_user.id)
    
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    return quote


#: In diesen Status nimmt ein Angebot keine neue Position mehr an. Bestellt
#: ist bestellt - eine nachgeschobene Position kaeme in keine Bestellung;
#: ein zusammengefuehrtes Angebot ist aus dem Ablauf raus (CLAUDE.md 5.1c).
POSITION_NICHT_MEHR = ("ordered", "converted", "merged", "cancelled")


@router.post("/sales-quotes/{quote_id}/items")
async def add_sales_quote_item(quote_id: str, item_data: SalesQuoteItemCreate,
                               current_user: User = Depends(get_current_user)):
    """Eine Position an ein bestehendes Angebot haengen ("Position hinzufuegen").

    Laeuft wie die Direktanlage (``POST /sales-quotes``): ``build_quote_item``
    baut die Position, ``_auto_link_articles`` verknuepft sie per Fingerprint
    mit einem bestehenden Artikel oder legt einen neuen an. Bis 2026-10-07
    schickte der Dialog das ganze Angebot per ``PUT`` zurueck - dort entstand
    kein Artikel, und eine zwischenzeitliche Aenderung eines anderen Nutzers
    wurde ueberschrieben.

    Die Positionsnummer vergibt der Server. Geschrieben wird nur, solange das
    Angebot so viele Positionen hat wie gelesen; sonst wird neu gelesen.
    """
    db = get_db()
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(item_data.model_dump())
    if not await db.articles.find_one({"id": item_data.article_id}, {"_id": 0, "id": 1}):
        raise HTTPException(status_code=404, detail="Produkt nicht gefunden")

    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")
    # Eine nachgeschobene Position kaeme in keine Bestellung - auch nicht in
    # einen Bestellentwurf. Das Angebot steht dann noch auf "Freigegeben"
    # (es wird erst beim Bestellen "Bestellt"), deshalb fragt die Sperre die
    # Bestellungen selbst.
    if await hat_bestellung(db, quote_id):
        raise HTTPException(
            status_code=409,
            detail="Zu diesem Angebot gibt es schon eine Bestellung - neue Positionen bitte als eigenes Angebot.",
        )

    item = ensure_item_ids(await build_quote_item(db, item_data.model_dump()))
    # Artikel je Position verknuepfen oder anlegen - einmal, nicht je Versuch:
    # ein zweiter Lauf faende den eben angelegten Artikel ohnehin wieder.
    item = (await _auto_link_articles(db, {"items": [item]}))["items"][0]
    await ergaenze_kunden_artikelnummern(db, quote.get("customer_id"), [item])
    await adopt_inline_attachments(db, [item], quote.get("customer_id"), current_user)

    multiplikatoren = await load_cliche_multipliers(db)
    kunde = await steuer_kunde(db, quote.get("customer_id"))
    for _ in range(5):
        if quote.get("merged_into") or quote.get("status") in POSITION_NICHT_MEHR:
            raise HTTPException(
                status_code=409,
                detail=f"Angebot im Status '{quote.get('status')}' nimmt keine Position mehr an.",
            )
        vorher = quote.get("items") or []
        item["position_number"] = max(
            [int(p.get("position_number") or 0) for p in vorher] + [0]) + 1
        items = [*vorher, item]
        # 422 vor dem Schreiben statt 500 auf der Detailseite (AUDIT.md #76).
        validiere_gegen(SalesQuote, quote, {"items": items})
        # Frei Haus haengt am Warenwert aller Positionen (CLAUDE.md 5.6b) -
        # also mit der neuen.
        subtotal, tax_amount, total_amount = recalculate_quote_totals(
            items, quote.get("status"), multiplikatoren, customer=kunde,
            transport_costs=await belegfracht(db, {**quote, "items": items}))
        ergebnis = await db.sales_quotes.update_one(
            {"id": quote_id, "items": {"$size": len(vorher)}},
            {"$push": {"items": item},
             "$set": {"subtotal": subtotal, "tax_amount": tax_amount,
                      "total_amount": total_amount,
                      "updated_at": datetime.now(timezone.utc)}},
        )
        if ergebnis.matched_count:
            await merke_kunden_artikelnummern(db, quote.get("customer_id"), [item], current_user.id)
            return {"item": item,
                    "quote": await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})}
        quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
        if not quote:
            raise HTTPException(status_code=404, detail="Sales quote not found")
    raise HTTPException(status_code=409,
                        detail="Das Angebot wird gerade geaendert. Bitte neu laden und erneut versuchen.")


#: Aus diesen Status heraus wird nicht mehr freigegeben. Eine erneute Freigabe
#: setzte den Status zurueck auf `approved` - und damit waere
#: `convert-to-purchase-order` wieder erreichbar, obwohl schon bestellt ist
#: (AUDIT.md #12).
NICHT_MEHR_FREIGEBBAR = ("ordered", "converted", "cancelled")

#: Aus diesen Status heraus wird nicht mehr geloescht.
NICHT_MEHR_LOESCHBAR = ("ordered", "converted")


async def _folgebelege(db, quote_id: str) -> list[str]:
    """Belege, die auf dieses Angebot zeigen - kurz benannt fuer die Meldung."""
    treffer = []
    for beleg in await db.purchase_orders.find(
        {"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}},
        {"_id": 0, "order_number": 1},
    ).to_list(50):
        treffer.append(f"Bestellung {beleg.get('order_number') or '?'}")
    for beleg in await confirmations_for_quote(
        db, quote_id, {"_id": 0, "confirmation_number": 1}
    ):
        treffer.append(f"AB {beleg.get('confirmation_number') or '?'}")
    return treffer


@router.delete("/sales-quotes/{quote_id}")
async def delete_sales_quote(quote_id: str, current_user: User = Depends(get_current_user)):
    """Angebot loeschen - nur solange nichts daran haengt (AUDIT.md #12).

    Vorher pruefte der Endpunkt gar nichts. Ein geloeschtes Angebot mit
    Bestellung oder AB liess `resolve_confirmation_items`,
    `find_confirmation_for_order` und die Druckdaten-Kette (CLAUDE.md 5.9) ins
    Leere laufen - die Folgebelege ziehen ihren Inhalt aus dem Angebot.

    Ein **Sammelangebot** gibt beim Loeschen seine Quellen frei (seit
    2026-10-12, `loese_sammelbeleg_auf`): jede kehrt in ihren Status von vor
    dem Zusammenfuehren zurueck. Vorher blieben sie fuer immer `merged` mit
    einem `merged_into` ins Leere - weder freigeb- noch kombinier- noch
    loeschbar, und ihre Positionen waren verloren. Eine **Quelle** selbst ist
    nicht loeschbar, solange sie in einem Sammelangebot steckt.
    """
    db = get_db()
    quote = await db.sales_quotes.find_one(
        {"id": quote_id},
        {"_id": 0, "status": 1, "quote_number": 1, "merged_into": 1, "merged_from": 1})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")
    nummer = quote.get("quote_number") or quote_id

    # Die Positionen der Quelle stehen im Sammelangebot weiter. Geloescht,
    # fehlte sie, wenn das Sammelangebot spaeter aufgeloest wird, und
    # `merged_from` wie `source_quote_id` zeigten ins Leere.
    if quote.get("merged_into"):
        raise HTTPException(
            status_code=409,
            detail=(f"Angebot {nummer} ist im Sammelangebot {quote['merged_into']} "
                    "aufgegangen. Löschen lässt sich nur das Sammelangebot - das gibt "
                    "dieses Angebot wieder frei."),
        )
    if quote.get("status") in NICHT_MEHR_LOESCHBAR:
        raise HTTPException(
            status_code=409,
            detail=f"Angebot im Status '{quote['status']}' kann nicht geloescht werden.",
        )
    haengt_dran = await _folgebelege(db, quote_id)
    if haengt_dran:
        raise HTTPException(
            status_code=409,
            detail="Am Angebot haengen Folgebelege: " + ", ".join(haengt_dran),
        )

    # Bedingt: ein gleichzeitiges Zusammenfuehren oder Bestellen zwischen
    # Pruefung und Loeschen haette sonst eine Quelle bzw. ein bestelltes
    # Angebot entfernt.
    result = await db.sales_quotes.delete_one({
        "id": quote_id,
        "merged_into": None,
        "status": {"$nin": list(NICHT_MEHR_LOESCHBAR)},
    })
    if result.deleted_count == 0:
        if await db.sales_quotes.find_one({"id": quote_id}, {"_id": 1}) is None:
            raise HTTPException(status_code=404, detail="Sales quote not found")
        raise HTTPException(
            status_code=409,
            detail=f"Angebot {nummer} wurde inzwischen geändert. Bitte neu laden.",
        )

    # Erst loeschen, dann freigeben (wie die Sammelbestellung, CLAUDE.md
    # 5.1c): scheitert die Freigabe, sind die Quellen nur blockiert und das
    # Reparaturskript holt sie zurueck. Andersherum stuenden dieselben
    # Positionen zugleich im Sammelangebot und in der Quelle im Ablauf.
    freigegeben = (await loese_sammelbeleg_auf(
        db.sales_quotes, quote.get("quote_number"), "quote_number", ANGEBOT_RUECKFALL)
        if quote.get("merged_from") else [])
    return {"message": "Sales quote deleted successfully", "freigegeben": freigegeben}




def assert_verkaufspreise(quote: dict, schritt: str) -> None:
    """409, wenn eine Position des Angebots keinen Verkaufspreis hat
    (`utils.pricing.ohne_verkaufspreis`; nach der Freigabe zaehlt die
    freigegebene Staffel).

    Fuer **jedes** Angebot, gleich auf welchem Weg es entstand (seit
    2026-11-26, vorher nur aus der Einkaufsanfrage): Gratis-Positionen gibt es
    nicht, eine Position zu 0 ist ein vergessener Preis. Freigabe, Versand und
    AB pruefen hier; Bestellung, Kopie und Sammelangebot laufen ueber die
    Freigabe. Ausgenommen sind nur abgewaehlte Positionen - seit 2026-11-26
    auch nicht mehr Lagerware (Stammsatz ohne Festpreis).
    """
    fehlend = positionen_ohne_verkaufspreis(quote.get("items") or [])
    if fehlend:
        raise HTTPException(
            status_code=409,
            detail=(f"{schritt} geht nicht: Position {', '.join(str(n) for n in fehlend)} "
                    "hat keinen Verkaufspreis. Bitte im Angebot den Verkaufspreis/1000 "
                    "eintragen."),
        )


def assert_mengen(quote: dict, schritt: str) -> None:
    """409, wenn eine Position des Angebots keine Menge hat
    (`utils.pricing.ohne_menge`: wirksame Menge nicht ueber 0; abgewaehlte
    Positionen zaehlen nicht).

    Seit 2026-11-27 (Preis je Kombination, CLAUDE.md 5.4): Preiszeilen gibt es
    auch ohne Menge, und aus einer Einkaufsanfrage ohne Menge entsteht ein
    Angebot ohne Menge - die Menge wird erst im Angebot eingetragen. Ohne sie
    gaebe die Freigabe die Position zu 0 Stueck frei, das PDF zeigte keine
    Spalte, die AB bestaetigte nichts. Dieselben drei Stellen wie
    :func:`assert_verkaufspreise`, jeweils direkt dahinter.
    """
    fehlend = positionen_ohne_menge(quote.get("items") or [])
    if fehlend:
        raise HTTPException(
            status_code=409,
            detail=(f"{schritt} geht nicht: Position {', '.join(str(n) for n in fehlend)} "
                    "hat keine Menge. Bitte im Angebot die Menge eintragen."),
        )


def _kombi_text(item: dict) -> str:
    """„HDPE 30 µ, transparent · Druck: two_sided / 4 · 20.000 Stk“ - die
    gewaehlte Kombination einer Position fuer Meldungen (Rohwerte, ohne
    Uebersetzung der Optionen)."""
    from utils.format import masszahl

    material = str(item.get("material") or "").strip().upper() or "ohne Material"
    if item.get("material_thickness"):
        material += f" {masszahl(item.get('material_thickness'))} µ"
    if item.get("material_look"):
        material += f", {item.get('material_look')}"
    seiten = str(item.get("print_sides") or "").strip()
    farben = str(item.get("color_count") or "").strip()
    teile = [t for t in (seiten if seiten.lower() != "none" else "",
                         farben if farben != "0" else "",
                         str(item.get("print_motif") or "").strip()) if t]
    druck = f"Druck: {' / '.join(teile)}" if teile else "unbedruckt"
    menge = zeilenmenge(item.get("selected_quantity"))
    stueck = f"{menge:,} Stk".replace(",", ".") if menge else "ohne Menge"
    return f"{material} · {druck} · {stueck}"


def assert_kombination_angeboten(quote: dict) -> None:
    """409, wenn eine freigegebene Position mit Preiszeilen **voller
    Identitaet** (``key_version`` 2) eine Kombination freigibt, fuer die es
    keine angebotene Zeile gibt (Preis je Kombination, CLAUDE.md 5.4).

    Die Freigabe schreibt die gewaehlte Material-/Druck-Alternative in die
    Hauptfelder und die Menge nach ``selected_quantity``. Die geltende Zeile
    muss dann nach `utils.preiszeilen.zeile_passt` genau dazu passen
    (`gewaehlte_zeile_mit_stufe` -> ``"genau"``). Ein Rueckfall auf eine
    Zeile mit gleichem Materialnamen oder irgendeine der Menge hiesse:
    gewaehlt wurde etwas, das nie angeboten (oder ausgeschaltet) war -
    Summe, AB und Bestellung rechneten mit dem Preis einer anderen Zeile.

    Laeuft **nach** `assert_verkaufspreise`/`assert_mengen`: eine genau
    passende Zeile ohne VK meldet schon die VK-Sperre. Positionen, deren
    Zeilen alle Altbestand sind (``key_version`` 1, Optik und Druck als
    Joker), prueft sie nicht - dort genuegt wie bisher eine Zeile der Menge
    mit VK (das prueft `assert_verkaufspreise`). Abgewaehlte Positionen und
    Lagerware zaehlen nicht.
    """
    meldungen = []
    for nr, item in enumerate(quote.get("items") or [], start=1):
        if not isinstance(item, dict) or item.get("approved") is False or item.get("is_stock_item"):
            continue
        zeilen_ = preiszeilen_der(item)
        if not any(volle_identitaet(z) for z in zeilen_):
            continue
        stufe, zeile = gewaehlte_zeile_mit_stufe(item)
        vk = float((zeile or {}).get("selected_vk_per_1000") or 0)
        if stufe in (STUFE_MATERIAL, STUFE_MENGE) or (stufe == STUFE_GENAU and vk <= 0):
            meldungen.append(
                f"Position {item.get('position_number') or nr}: Für die gewählte Kombination "
                f"({_kombi_text(item)}) gibt es keine angebotene Preiszeile mit Verkaufspreis.")
    if meldungen:
        raise HTTPException(status_code=409, detail=" ".join(meldungen))


@router.post("/sales-quotes/{quote_id}/approve")
async def approve_sales_quote(quote_id: str, current_user: User = Depends(get_current_user)):
    """Approve a sales quote"""
    db = get_db()
    
    quote = await db.sales_quotes.find_one({"id": quote_id})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Ein zusammengeführtes Angebot ist aus dem Ablauf raus — freigegeben wird
    # der Sammelbeleg. Ohne diese Sperre liefen beide weiter und erzeugten
    # dieselben Positionen ein zweites Mal in Bestellung und AB.
    if quote.get("merged_into"):
        raise HTTPException(
            status_code=400,
            detail=(f"Dieses Angebot wurde in {quote['merged_into']} zusammengeführt. "
                    "Freigegeben wird das Sammelangebot."),
        )

    # Aus `ordered` heraus nicht noch einmal freigeben (AUDIT.md #12): der
    # Status fiele zurueck auf `approved`, und `convert-to-purchase-order`
    # waere wieder erreichbar - eine zweite Bestellung mit neuer BEST-Nummer
    # ueber dieselben Positionen. Ein erneutes Freigeben eines bereits
    # freigegebenen Angebots bleibt erlaubt: die Freigabe-Maske darf eine
    # geaenderte Auswahl nachtragen.
    if quote.get("status") in NICHT_MEHR_FREIGEBBAR:
        raise HTTPException(
            status_code=409,
            detail=(f"Angebot im Status '{quote['status']}' kann nicht erneut "
                    "freigegeben werden."),
        )
    # Bis 2026-10-12 hielt das der Status: schon der Bestellentwurf setzte das
    # Angebot auf `ordered`. Jetzt bleibt es bis zum echten Bestellen
    # `approved` - eine geaenderte Auswahl erreichte die angelegte Bestellung
    # aber trotzdem nicht mehr.
    if await hat_bestellung(db, quote_id):
        raise HTTPException(
            status_code=409,
            detail="Zu diesem Angebot gibt es schon eine Bestellung - es kann nicht erneut freigegeben werden.",
        )
    assert_verkaufspreise(quote, "Die Freigabe")
    assert_mengen(quote, "Die Freigabe")
    assert_kombination_angeboten(quote)

    # Recalculate totals based on approved items
    items = quote.get("items", [])
    # When approving, the status will become "approved"
    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        items, "approved", await load_cliche_multipliers(db),
        customer=await steuer_kunde(db, quote.get("customer_id")),
        transport_costs=await belegfracht(db, quote))

    await db.sales_quotes.update_one(
        {"id": quote_id},
        {"$set": {
            "approved": True,
            "approved_by": current_user.id,
            "approved_at": datetime.now(timezone.utc),
            "status": "approved",
            "subtotal": subtotal,
            "tax_amount": tax_amount,
            "total_amount": total_amount
        }}
    )
    
    return {"message": "Quote approved successfully"}


# ============================================================================
# RUNNING SHEET ROUTES
# ============================================================================

@router.post("/running-sheets", response_model=RunningSheet)
async def create_running_sheet(sheet_data: RunningSheetCreate, current_user: User = Depends(get_current_user)):
    """Create a new running sheet"""
    db = get_db()
    
    # Check if running sheet already exists for this quote
    existing = await db.running_sheets.find_one({"quote_id": sheet_data.quote_id}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=409, detail="Laufzettel existiert bereits für dieses Angebot")
    
    # Get quote to get quote_number
    quote = await db.sales_quotes.find_one({"id": sheet_data.quote_id})
    if not quote:
        raise HTTPException(status_code=404, detail="Quote not found")
    
    daten = sheet_data.dict()
    # Die Kundenreferenz kommt aus dem Angebot, wenn der Laufzettel keine
    # mitbringt - nur in ein leeres Feld (CLAUDE.md 5.13).
    if not str(daten.get("customer_reference") or "").strip():
        daten["customer_reference"] = quote.get("customer_reference")
    sheet = RunningSheet(
        **daten,
        quote_number=quote.get("quote_number", ""),
        created_by=current_user.id
    )
    
    await db.running_sheets.insert_one(sheet.dict())
    return sheet


@router.put("/running-sheets/{sheet_id}", response_model=RunningSheet)
async def update_running_sheet(sheet_id: str, sheet_data: RunningSheetCreate, current_user: User = Depends(get_current_user)):
    """Update an existing running sheet"""
    db = get_db()
    
    existing = await db.running_sheets.find_one({"id": sheet_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=404, detail="Laufzettel nicht gefunden")
    
    update_data = sheet_data.dict()
    update_data["updated_at"] = datetime.now(timezone.utc)
    
    await db.running_sheets.update_one({"id": sheet_id}, {"$set": update_data})
    
    updated = await db.running_sheets.find_one({"id": sheet_id}, {"_id": 0})
    return RunningSheet(**updated)


@router.get("/running-sheets/by-quote/{quote_id}", response_model=RunningSheet)
async def get_running_sheet_by_quote(quote_id: str, current_user: User = Depends(get_current_user)):
    """Get running sheet for a quote"""
    db = get_db()
    
    sheet = await db.running_sheets.find_one({"quote_id": quote_id})
    if not sheet:
        raise HTTPException(status_code=404, detail="Running sheet not found")
    
    return RunningSheet(**sheet)


# ============================================================================
# ORDER CONFIRMATION ROUTES
# ============================================================================

@router.get("/order-confirmations")
async def get_order_confirmations(antwort: Response, q: str = "", jahr: int = 0,
                                  skip: int = 0, limit: int = STANDARD_LISTE,
                                  current_user: User = Depends(get_current_user)):
    """Auftragsbestaetigungen - siehe `get_sales_inquiries` (AUDIT.md #41)."""
    db = get_db()
    filter_ = uebersicht_filter(
        such_filter(q, ("confirmation_number", "customer_name", "project_number")),
        jahr_filter(jahr, "confirmation_number"),
    )
    confirmations = await uebersicht(db, "order_confirmations", filter_,
                                     antwort=antwort, skip=skip, limit=limit)
    
    # Handle legacy data that may be missing required fields
    result = []
    for conf in confirmations:
        if not conf.get('confirmation_number'):
            conf['confirmation_number'] = conf.get('order_number', f"AB-{conf.get('id', 'unknown')[:8]}")
        result.append(conf)

    # Die Auswahl „Aus AB“ im Rechnungsformular zeigt den Namen vom Beleg;
    # Altbelege ohne bekommen ihn beim Lesen (seit 2026-11-24, CLAUDE.md 5.10).
    result = await verkaeuferhilfe.mit_verkaeufer(db, result, art="ab")
    return await kundenhilfe.mit_kundennamen(db, result)


@router.get("/order-confirmations/{confirmation_id}")
async def get_order_confirmation(confirmation_id: str, current_user: User = Depends(get_current_user)):
    """Get a specific order confirmation"""
    db = get_db()
    
    confirmation = await db.order_confirmations.find_one({"id": confirmation_id})
    if not confirmation:
        raise HTTPException(status_code=404, detail="Order confirmation not found")
    
    if '_id' in confirmation:
        del confirmation['_id']
    
    # Backfill customer data if missing on the confirmation
    if not confirmation.get("delivery_address") or not confirmation.get("payment_terms"):
        customer_id = confirmation.get("customer_id")
        if customer_id:
            customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
            backfill_customer_data(confirmation, customer)

    # Der wirksame Verkaeufer (CLAUDE.md 5.11).
    await verkaeuferhilfe.mit_verkaeufer(db, confirmation, art="ab")
    # Namen zu `created_by` und zu jedem Audit-Log-Eintrag (AUDIT.md #35).
    return await mit_namen(db, confirmation)


#: Status einer Auftragsbestaetigung (AUDIT.md #78): die Auswahl der
#: Detailseite, `confirmed` aus "Bestellt", `draft` aus "Angebot -> AB" und
#: `pending` aus der Schnellanlage einer Bestellung.
AB_STATUS = ("draft", "pending", "confirmed", "sent", "cancelled")


@router.put("/order-confirmations/{confirmation_id}")
async def update_order_confirmation(confirmation_id: str, confirmation_data: dict, current_user: User = Depends(get_current_user)):
    """Update an order confirmation"""
    db = get_db()
    
    existing = await db.order_confirmations.find_one({"id": confirmation_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Order confirmation not found")

    # Erst filtern (AUDIT.md #4), dann die serverseitigen Felder ergaenzen -
    # `audit_log` und `folder_name` setzt der Endpunkt selbst und stehen
    # deshalb auf der Sperrliste.
    confirmation_data = filter_update(confirmation_data, OrderConfirmation, CONFIRMATION_GESPERRT)
    kunden_artikelnummern_pruefen(confirmation_data.get("items"))
    # Geld und Mengen nie negativ (AUDIT.md #77).
    assert_keine_negativen_betraege(confirmation_data)
    # Nur die Status, die es gibt (AUDIT.md #78) - vorher nahm das Feld jeden
    # Text, und eine AB mit unbekanntem Status fiel aus jedem Filter.
    # Geprueft wird nur ein **Wechsel** - ein Altbeleg mit exotischem Status
    # laesst sich weiter speichern, ohne ihn anzufassen.
    if ("status" in confirmation_data
            and confirmation_data["status"] != existing.get("status")
            and confirmation_data["status"] not in AB_STATUS):
        raise HTTPException(
            status_code=422,
            detail=f"status: erlaubt sind {', '.join(AB_STATUS)}",
        )
    # Die Entnahmefelder gehoeren `pick-stock` (AUDIT.md #62): aus ihnen
    # rechnet die naechste Auslagerung die offene Menge. Und eine bereits
    # ausgelagerte Position darf nicht verschwinden - neu angelegt gaelte sie
    # als nicht entnommen.
    items_geaendert = "items" in confirmation_data and confirmation_data["items"] is not None
    if items_geaendert:
        confirmation_data["items"] = bewahre_entnahmen(
            confirmation_data["items"], existing.get("items") or [])
    # Ordner sind privat (AUDIT.md #30): ein Beleg darf nur in einen Ordner,
    # den dieser Nutzer auch sieht - sonst verschwindet er fuer ihn aus der
    # Uebersicht und taucht beim Besitzer unerwartet auf.
    if "folder_id" in confirmation_data:
        await assert_ordner_zuweisbar(
            db, "confirmation_folders", confirmation_data["folder_id"], current_user)

    # Audit-Log: Änderungen an Positionen protokollieren
    if "items" in confirmation_data and confirmation_data["items"] is not None:
        from .helpers import build_item_audit_entries
        new_entries = build_item_audit_entries(
            existing.get("items") or [],
            confirmation_data["items"] or [],
            user_id=current_user.id,
            context="order_confirmation_update",
        )
        if new_entries:
            existing_log = existing.get("audit_log") or []
            confirmation_data["audit_log"] = existing_log + new_entries

    # Auto-populate folder_name when folder_id is being changed (or cleared)
    if "folder_id" in confirmation_data:
        fid = confirmation_data.get("folder_id")
        if fid:
            fldr = await db.confirmation_folders.find_one({"id": fid}, {"_id": 0, "name": 1})
            confirmation_data["folder_name"] = fldr.get("name") if fldr else None
        else:
            confirmation_data["folder_name"] = None

    confirmation_data["updated_at"] = datetime.now(timezone.utc)
    await adopt_inline_attachments(
        db, confirmation_data.get("items"),
        confirmation_data.get("customer_id") or existing.get("customer_id"), current_user,
    )
    # Wird das Positions-Array ersetzt, nur solange die Entnahmen noch so
    # stehen wie gelesen. Sonst ginge eine zwischenzeitliche Auslagerung
    # (`$inc` in `pick-stock`) verloren, und dieselbe Ware liesse sich ein
    # zweites Mal entnehmen.
    filter_ = {"id": confirmation_id}
    if items_geaendert:
        bedingung = entnahme_bedingung(existing.get("items") or [])
        if bedingung:
            filter_["$and"] = bedingung
    geschrieben = await db.order_confirmations.update_one(filter_, {"$set": confirmation_data})
    if geschrieben.matched_count == 0:
        raise HTTPException(status_code=409, detail=(
            "Waehrend des Bearbeitens wurde Ware aus dem Lager ausgelagert. "
            "Bitte die Auftragsbestaetigung neu laden und die Aenderung wiederholen."))
    # Auf der AB wird die Kunden-Artikelnummer oft nachgetragen - gemerkt
    # wird sie fuer den Kunden der AB, ohne `customer_id` (Altbestand) fuer
    # den ihres Angebots. Nie ergaenzen (CLAUDE.md 5.15).
    if items_geaendert:
        ab_kunde = confirmation_data.get("customer_id") or existing.get("customer_id")
        if not ab_kunde and existing.get("sales_quote_id"):
            ab_angebot = await db.sales_quotes.find_one(
                {"id": existing["sales_quote_id"]}, {"_id": 0, "customer_id": 1})
            ab_kunde = (ab_angebot or {}).get("customer_id")
        await merke_kunden_artikelnummern(
            db, ab_kunde, confirmation_data["items"], current_user.id)

    confirmation = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    return confirmation


#: Eine AB-Position, aus der schon Lagerware ausgelagert wurde (`pick-stock`,
#: CLAUDE.md 5.5c). Als Bedingung fuer das bedingte Loeschen; die Meldung baut
#: `_entnahmen_der_ab` aus denselben Feldern.
_AB_POSITION_MIT_ENTNAHME = {"$or": [
    {"picked_quantity": {"$gt": 0}},
    {"stock_picks.0": {"$exists": True}},
]}

#: Wie viele Belegnummern je Art die Meldung nennt, danach "und N weitere".
_NUMMERN_IN_DER_MELDUNG = 3


def _belege_benannt(einzahl: str, mehrzahl: str, nummern: list) -> str:
    """"Rechnung AR-1" bzw. "Rechnungen AR-1, AR-2, AR-3 und 2 weitere"."""
    nummern = [n or "?" for n in nummern]
    genannt = ", ".join(nummern[:_NUMMERN_IN_DER_MELDUNG])
    rest = len(nummern) - _NUMMERN_IN_DER_MELDUNG
    if rest > 0:
        genannt += f" und {rest} weitere"
    return f"{einzahl if len(nummern) == 1 else mehrzahl} {genannt}"


def _entnahmen_der_ab(ab: dict) -> list[str]:
    """Positionen, aus denen schon Lagerware ausgelagert wurde - aus denselben
    Feldern wie `_AB_POSITION_MIT_ENTNAHME`."""
    positionen = []
    for nr, item in enumerate(ab.get("items") or [], start=1):
        if not isinstance(item, dict):
            continue
        try:
            entnommen = float(item.get("picked_quantity") or 0) > 0
        except (TypeError, ValueError):
            entnommen = False
        if entnommen or item.get("stock_picks"):
            positionen.append(str(item.get("position_number") or nr))
    if not positionen:
        return []
    return [f"Lagerware ausgelagert (Position {', '.join(positionen)})"]


async def _bestellung_der_ab_bestellt(db, ab: dict) -> str | None:
    """Liegt eine Bestellung der AB beim Lieferanten? Dann ihre Benennung.

    Seit 2026-11-26 haengt eine AB an allen Bestellungen ihres Angebots
    (``purchase_order_id`` und ``purchase_order_ids``); gesperrt ist, sobald
    **eine** davon bestellt ist - wie vorher fuer die eine.

    Bestellt heisst wie beim Angebot (`vorgang.BESTELLT`): `ordered`,
    `delivered`, `completed`; eine in eine Sammelbestellung aufgegangene
    zaehlt mit dem Status der Sammelbestellung (`vorgang.angebot_ist_bestellt`).
    Ein Entwurf, eine stornierte oder eine geloeschte Bestellung sperrt nicht.
    """
    from .helpers.vorgang import BESTELLT

    ids = list(dict.fromkeys(i for i in [ab.get("purchase_order_id"),
                                          *(ab.get("purchase_order_ids") or [])]
                             if isinstance(i, str) and i))
    if not ids:
        return None
    for order in await db.purchase_orders.find(
            {"id": {"$in": ids}}, {"_id": 0, "order_number": 1, "status": 1,
                                   "merged_into": 1}).to_list(len(ids)):
        nummer = order.get("order_number") or "?"
        if order.get("status") in BESTELLT:
            return f"Bestellung {nummer} (bestellt)"
        if order.get("merged_into"):
            sammel = await db.purchase_orders.find_one(
                {"order_number": order["merged_into"], "status": {"$in": list(BESTELLT)}},
                {"_id": 0, "order_number": 1})
            if sammel:
                return (f"Bestellung {nummer} (bestellt in der Sammelbestellung "
                        f"{sammel.get('order_number') or '?'})")
    return None


async def _folgebelege_der_ab(db, ab: dict) -> list[str]:
    """Was an dieser AB haengt - kurz benannt fuer die Meldung (CLAUDE.md 5.5e).

    Gesucht wird ueber `order_confirmation_id`: Verpackungspositionen (aus
    Wareneingang und `pick-stock`), Lieferscheine, Rechnungen (eine Gutschrift
    haengt an ihrer Rechnung) und - vorsorglich, nur Altbestand - Frachten.
    Dazu die Entnahmen aus dem Lager und eine bestellte Bestellung.
    """
    abid = ab["id"]
    treffer = []
    bestellt = await _bestellung_der_ab_bestellt(db, ab)
    if bestellt:
        treffer.append(bestellt)
    verpackung = [p["id"] for p in await db.packing_items.find(
        {"order_confirmation_id": abid}, {"_id": 0, "id": 1}).to_list(None) if p.get("id")]
    if verpackung:
        anzahl = len(verpackung)
        treffer.append(f"{anzahl} Verpackungsposition{'en' if anzahl != 1 else ''}")
    # Der Lieferschein aus der Fracht (`auto_create_delivery_note`) traegt
    # keine AB, nur ihre Verpackungspositionen - er gehoert trotzdem in die
    # Meldung.
    lieferschein_filter = {"order_confirmation_id": abid}
    if verpackung:
        lieferschein_filter = {"$or": [lieferschein_filter,
                                       {"packing_item_ids": {"$in": verpackung}}]}
    for sammlung, feld, einzahl, mehrzahl, filter_ in (
        ("delivery_notes", "delivery_note_number", "Lieferschein", "Lieferscheine",
         lieferschein_filter),
        ("invoices", "invoice_number", "Rechnung", "Rechnungen",
         {"order_confirmation_id": abid}),
    ):
        nummern = [d.get(feld) for d in await db[sammlung].find(
            filter_, {"_id": 0, feld: 1}).to_list(None)]
        if nummern:
            treffer.append(_belege_benannt(einzahl, mehrzahl, nummern))
    frachten = await db.registered_freight.count_documents({"order_confirmation_id": abid})
    if frachten:
        treffer.append(f"{frachten} Fracht{'en' if frachten != 1 else ''}")
    return treffer + _entnahmen_der_ab(ab)


def _ab_loeschfilter(ab: dict) -> dict:
    """Geloescht wird nur, solange der Bestellbezug steht wie gelesen und
    keine Position eine Entnahme traegt - sonst kaeme eine gleichzeitige
    Uebernahme durch "Bestellt" oder ein `pick-stock` durch."""
    return {
        "id": ab["id"],
        "purchase_order_id": ab.get("purchase_order_id"),
        # Seit 2026-11-26 auch die angehaengten Bestellungen (eine AB je
        # Angebot): ein gleichzeitiges "Bestellt" haengt sich sonst an eine AB,
        # die gerade geht. Fehlt das Feld (Bestand), passt `None`.
        "purchase_order_ids": ab.get("purchase_order_ids"),
        "items": {"$not": {"$elemMatch": _AB_POSITION_MIT_ENTNAHME}},
    }


@router.delete("/order-confirmations/{confirmation_id}")
async def delete_order_confirmation(confirmation_id: str, current_user: User = Depends(get_current_user)):
    """AB loeschen - nur Admin, und nur solange nichts an ihr haengt.

    Bis 2026-11-12 loeschte der Endpunkt ohne jede Pruefung, mit dem Recht
    "Verkauf loeschen". Verpackungspositionen, Lieferscheine und Rechnungen
    zeigten danach ins Leere, die Entnahmen aus dem Lager (`picked_quantity`,
    `stock_picks`) waren weg - dieselbe Ware liess sich nach einer neuen AB
    erneut entnehmen -, und eine bestellte Bestellung hatte keine AB mehr.
    Vorbild ist `delete_purchase_order` (CLAUDE.md 5.5d, 5.5e).

    Pruefen und Loeschen laufen unter der AB-Anlage-Sperre des Angebots
    (`ab_anlage_sperre`): "Bestellt" uebernimmt sonst womoeglich genau diese
    AB, waehrend sie geht. Geloescht wird bedingt - nur solange Bestellbezug
    und Entnahmen stehen wie geprueft. Am Angebot aendert die Umwandlung
    nichts (kein Status, kein Verweis), es gibt also nichts zurueckzustellen;
    der Doppelschutz von `convert-to-confirmation` laesst danach eine neue
    AB zu.
    """
    db = get_db()

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    ab = await db.order_confirmations.find_one(
        {"id": confirmation_id}, {"_id": 0, "sales_quote_id": 1})
    if not ab:
        raise HTTPException(status_code=404, detail="Order confirmation not found")

    async with ab_anlage_sperre(db, ab.get("sales_quote_id")):
        ab = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
        if not ab:
            raise HTTPException(status_code=404, detail="Order confirmation not found")
        nummer = ab.get("confirmation_number") or confirmation_id
        haengt_dran = await _folgebelege_der_ab(db, ab)
        if haengt_dran:
            raise HTTPException(
                status_code=409,
                detail=(f"Die Auftragsbestätigung {nummer} lässt sich nicht löschen – an ihr "
                        "hängen Folgebelege: " + ", ".join(haengt_dran) + "."),
            )
        result = await db.order_confirmations.delete_one(_ab_loeschfilter(ab))
    if result.deleted_count == 0:
        raise HTTPException(
            status_code=409,
            detail=f"Die Auftragsbestätigung {nummer} wurde inzwischen geändert. Bitte neu laden.",
        )
    return {"message": "Order confirmation deleted successfully"}


# ============================================================================
# LAGERWARE AUSLAGERN (Auftragsbestätigung → Pickliste)
# ============================================================================
#
# Lagerware wird nicht bestellt (`convert-to-purchase-order` überspringt sie),
# sondern hier aus dem eigenen Lager entnommen. Ausgelöst wird das bewusst per
# Button auf der AB und nicht automatisch bei ihrer Erstellung: der Bestand soll
# nicht unbemerkt sinken, und Teilmengen müssen möglich bleiben.


def _stock_items_of(confirmation: dict) -> list:
    return [i for i in (confirmation.get("items") or []) if i.get("is_stock_item")]


async def _load_confirmation(db, confirmation_id: str) -> dict:
    confirmation = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not confirmation:
        raise HTTPException(status_code=404, detail="Auftragsbestätigung nicht gefunden")
    return confirmation


@router.get("/order-confirmations/{confirmation_id}/stock-items")
async def get_confirmation_stock_items(
    confirmation_id: str, current_user: User = Depends(get_current_user)
):
    """Lagerware-Positionen der AB mit offener Menge und freiem Bestand.

    Vorschau für den Auslager-Dialog. `available` kommt aus derselben Quelle
    wie der Pick selbst — eine eigene Zählung würde Bestand versprechen, den
    `perform_lager_pick` nicht liefern kann.
    """
    from services.logistics_service import get_free_stock_quantities

    db = get_db()
    confirmation = await _load_confirmation(db, confirmation_id)
    items = _stock_items_of(confirmation)

    keys = [(i.get("article_id"), i.get("variant_id") or None) for i in items]
    free = await get_free_stock_quantities(db, keys)

    result = []
    for item in items:
        quantity = int(item.get("quantity") or 0)
        picked = int(item.get("picked_quantity") or 0)
        result.append({
            "item_id": item.get("id"),
            "position_number": item.get("position_number"),
            "article_id": item.get("article_id"),
            "article_name": item.get("article_name"),
            "variant_id": item.get("variant_id"),
            "variant_number": item.get("variant_number"),
            "quantity": quantity,
            "picked_quantity": picked,
            "open_quantity": max(0, quantity - picked),
            "available": free.get((item.get("article_id"), item.get("variant_id") or None), 0),
            # Steuert, ob eine Teilmenge raus darf (siehe `pick-stock`).
            "advance_delivery": bool(item.get("advance_delivery")),
        })

    return {
        "customer_id": confirmation.get("customer_id"),
        "customer_name": confirmation.get("customer_name"),
        "items": result,
    }


@router.post("/order-confirmations/{confirmation_id}/pick-stock")
async def pick_confirmation_stock(
    confirmation_id: str,
    data: dict = Body(...),
    current_user: User = Depends(get_current_user),
):
    """Lagerware der AB aus dem Bestand entnehmen.

    Body: ``{"picks": [{"item_id": str, "quantity": int}], "transport_provider": str?}``

    Jede Position läuft über den bestehenden FIFO ``perform_lager_pick`` und
    landet ohne Termin sofort als Position beim Kunden im Status
    ``in_verpackung`` — also direkt in der Pickliste.

    Zwei Eigenheiten, die der Endpunkt selbst leistet:

    * **Wiederholbar.** Die entnommene Menge wächst kumulativ in
      ``item.picked_quantity``; ein zweiter Aufruf zieht nur den Rest. Es gibt
      keine Mongo-Transaktion, deshalb wird **nur die tatsächlich entnommene**
      Menge (``consumed_qty``) fortgeschrieben, nie die angeforderte.
    * **Unterdeckung ist kein Fehler.** War weniger da, wird entnommen was da
      ist und der Rest gemeldet — passend zur Regel „warnen, nicht blockieren".
    """
    from services.logistics_service import perform_lager_pick

    db = get_db()
    confirmation = await _load_confirmation(db, confirmation_id)

    customer_id = confirmation.get("customer_id")
    if not customer_id:
        raise HTTPException(status_code=400, detail="Die Auftragsbestätigung hat keinen Kunden")
    customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
    if not customer:
        raise HTTPException(status_code=400, detail="Kunde der Auftragsbestätigung nicht gefunden")
    # `perform_lager_pick` lehnt den Lager-Kunden als Ziel ab; hier verständlich
    # abfangen statt den generischen 400 durchzureichen.
    if customer.get("is_internal_warehouse"):
        raise HTTPException(status_code=400, detail=(
            "Diese Auftragsbestätigung läuft auf das eigene Lager – "
            "eine Auslagerung an das Lager selbst ergibt keinen Sinn."
        ))

    # Freier Bestand einmal für alle Positionen — gebraucht für die Regel
    # „ohne Vorab-Lieferung erst bei vollständiger Lieferbarkeit".
    from services.logistics_service import get_free_stock_quantities
    stock_items_all = _stock_items_of(confirmation)
    free_stock = await get_free_stock_quantities(
        db, [(i.get("article_id"), i.get("variant_id") or None) for i in stock_items_all])

    picks = data.get("picks") or []
    if not picks:
        raise HTTPException(status_code=400, detail="Keine Positionen zum Auslagern angegeben")

    items = confirmation.get("items") or []
    by_id = {i.get("id"): i for i in items}
    transport_provider = (data.get("transport_provider") or "").strip() or None
    user_label = nutzer_label(current_user)
    now = datetime.now(timezone.utc)

    results = []
    for pick in picks:
        item = by_id.get(pick.get("item_id"))
        if not item or not item.get("is_stock_item"):
            results.append({
                "item_id": pick.get("item_id"), "ok": False,
                "message": "Position nicht gefunden oder keine Lagerware",
            })
            continue

        quantity = int(pick.get("quantity") or 0)
        open_qty = max(0, int(item.get("quantity") or 0) - int(item.get("picked_quantity") or 0))
        if quantity <= 0:
            results.append({"item_id": item["id"], "ok": False, "message": "Menge muss größer als 0 sein"})
            continue
        if quantity > open_qty:
            results.append({
                "item_id": item["id"], "ok": False,
                "message": f"Nur noch {open_qty} Stk. offen in dieser Position",
            })
            continue

        # Ohne „Vorab-Lieferung" wartet die Position, bis sie **vollständig
        # lieferbar** ist: eine erzwungene Teillieferung hat der Kunde so nicht
        # bestellt. Bewusst an der Verfügbarkeit festgemacht, nicht an der
        # eingegebenen Menge — deckt der Bestand die offene Menge, ist ein
        # Aufteilen in mehrere Fuhren eine reine Logistikfrage und erlaubt.
        if not item.get("advance_delivery"):
            verfuegbar = free_stock.get(
                (item.get("article_id"), item.get("variant_id") or None), 0)
            if verfuegbar < open_qty:
                results.append({
                    "item_id": item["id"], "ok": False,
                    "message": (f"Ohne Vorab-Lieferung erst auslagern, wenn alle "
                                f"{open_qty} Stk. im Lager liegen (verfügbar: {verfuegbar})"),
                })
                continue

        try:
            outcome = await perform_lager_pick(
                db,
                article_id=item.get("article_id"),
                variant_id=item.get("variant_id") or None,
                quantity=quantity,
                customer_id=customer_id,
                transport_provider=transport_provider,
                user_label=user_label,
                user_id=current_user.id,
            )
        except HTTPException as exc:
            # Teilerfolge sind erlaubt – eine Position ohne Bestand darf die
            # anderen nicht mitreißen.
            results.append({"item_id": item["id"], "ok": False, "message": exc.detail})
            continue

        consumed = int(outcome.get("consumed_qty") or 0)

        # ── Reihenfolge ist hier Absicht ──────────────────────────────
        # Ab `perform_lager_pick` ist der Bestand entnommen und die Position
        # existiert. Was jetzt noch schiefgeht, darf sie nicht unauffindbar
        # machen — deshalb **zuerst** der Beleg-Bezug und erst danach die
        # Buchführung. Umgekehrt hinterließ ein Fehler dazwischen eine Position
        # ohne AB in der Pickliste, während die AB weiter „nichts ausgelagert"
        # anzeigte; wer daraufhin erneut klickte, entnahm die Menge nochmal.
        await db.packing_items.update_one(
            {"id": outcome.get("new_item_id")},
            {"$set": {
                "order_confirmation_id": confirmation_id,
                "confirmation_number": confirmation.get("confirmation_number"),
                "quote_id": confirmation.get("sales_quote_id"),
                "position_number": item.get("position_number"),
            }},
        )

        # Bewusst `or []` statt `setdefault`: `stock_picks` ist im Modell
        # `Optional[...] = None`, und sobald der Beleg einmal durch ein
        # `response_model` gelaufen ist (z. B. Laden und Zurückspeichern bei der
        # Freigabe), steht der Schlüssel **mit dem Wert None** im Dokument.
        # `setdefault` liefert dann None zurück — und das war ein 500 **nach**
        # der bereits erfolgten Entnahme.
        pick_eintrag = {
            "quantity": consumed,
            "packing_item_id": outcome.get("new_item_id"),
            "picked_at": now.isoformat(),
            # Die ID, wie ueberall am Beleg (AUDIT.md #141).
            "picked_by": current_user.id,
        }
        item["picked_quantity"] = int(item.get("picked_quantity") or 0) + consumed
        item["stock_picks"] = (item.get("stock_picks") or []) + [pick_eintrag]

        # Je Entnahme sofort festschreiben statt gesammelt am Ende: scheitert
        # eine spätere Position, bleibt die Buchführung der bereits erledigten
        # erhalten. Der positional operator trifft genau diese Position.
        # `picked_quantity` und `stock_picks` sind im Modell `Optional[...] = None`.
        # Sobald der Beleg einmal durch ein `response_model` gelaufen ist, stehen
        # sie **mit dem Wert null** im Dokument - und daran scheitern `$inc`
        # ("Cannot apply $inc to a value of non-numeric type") und `$push`.
        # Deshalb erst normalisieren; der Filter trifft null und fehlend
        # gleichermaßen, und bei bereits gesetzten Werten passiert nichts.
        await db.order_confirmations.update_one(
            {"id": confirmation_id,
             "items": {"$elemMatch": {"id": item["id"], "picked_quantity": None}}},
            {"$set": {"items.$.picked_quantity": 0}},
        )
        await db.order_confirmations.update_one(
            {"id": confirmation_id,
             "items": {"$elemMatch": {"id": item["id"], "stock_picks": None}}},
            {"$set": {"items.$.stock_picks": []}},
        )

        # `$inc`/`$push` statt absolutem `$set` (AUDIT.md #6): zwei gleichzeitige
        # Auslagerungen auf derselben AB lasen sonst denselben Stand und
        # schrieben beide ihr Ergebnis - eine der Entnahmen fiel aus der
        # Buchführung, und die Position galt weiter als offen, obwohl der
        # Bestand längst raus war.
        await db.order_confirmations.update_one(
            {"id": confirmation_id, "items.id": item["id"]},
            {"$inc": {"items.$.picked_quantity": consumed},
             "$push": {"items.$.stock_picks": pick_eintrag},
             "$set": {"updated_at": now}},
        )

        results.append({
            "item_id": item["id"], "ok": True,
            "consumed_qty": consumed,
            "shortfall": int(outcome.get("shortfall") or 0),
            "message": outcome.get("message"),
        })

    picked_total = sum(r.get("consumed_qty", 0) for r in results if r.get("ok"))
    failed = [r for r in results if not r.get("ok")]
    shortfall_total = sum(r.get("shortfall", 0) for r in results if r.get("ok"))

    message = f"{picked_total} Stk. aus dem Lager entnommen"
    if shortfall_total:
        message += f" – {shortfall_total} Stk. fehlten im Bestand"
    if failed:
        message += f" · {len(failed)} Position(en) nicht ausgelagert"

    return {"success": picked_total > 0, "results": results, "message": message}


@router.post("/sales-quotes/{quote_id}/convert-to-confirmation")
async def convert_quote_to_confirmation(quote_id: str, current_user: User = Depends(get_current_user)):
    """Convert a sales quote to an order confirmation"""
    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Ein zusammengeführtes Angebot ist aus dem Ablauf raus — der Sammelbeleg
    # führt es weiter. `convert-to-purchase-order` fällt schon über den Status,
    # dieser Weg prüft ihn nicht und käme sonst durch.
    if quote.get("merged_into"):
        raise HTTPException(
            status_code=400,
            detail=(f"Dieses Angebot wurde in {quote['merged_into']} zusammengeführt. "
                    "Die Auftragsbestätigung entsteht aus dem Sammelangebot."),
        )
    # Die AB geht an den Kunden - nie mit einer Position ohne Verkaufspreis.
    assert_verkaufspreise(quote, "Die Auftragsbestätigung")
    assert_mengen(quote, "Die Auftragsbestätigung")

    # Echter Doppelschutz statt einer Rückfrage im UI: dieser Weg legt die AB
    # über das **ganze** Angebot an. Eine zweite trüge dieselben Positionen mit
    # eigener Nummer — der Kunde bekäme denselben Auftrag zweimal bestätigt, und
    # `pick-stock` könnte die Lagerware doppelt entnehmen.
    #
    # Die Gegenrichtung (Bestellung auf „bestellt") legt deshalb auch keine
    # zweite an, sondern hängt die Bestellung an die AB dieses Angebots
    # (`helpers/ab_anlage.ab_anhaengen`, eine AB je Angebot).
    # Pruefen und Anlegen je Angebot nacheinander (AUDIT.md #87): zwei
    # gleichzeitige Klicks bestanden sonst beide die Pruefung.
    async with ab_anlage_sperre(db, quote_id):
        vorhandene = await confirmations_for_quote(db, quote_id)
        if vorhandene:
            nummern = ", ".join(c.get("confirmation_number") or "?" for c in vorhandene)
            raise HTTPException(
                status_code=400,
                detail=(f"Zu diesem Angebot gibt es bereits die Auftragsbestätigung {nummern}. "
                        "Eine zweite würde dieselben Positionen ein weiteres Mal bestätigen."),
            )

        # Dieselbe Fassung wie "Bestellt" (`helpers/ab_anlage.ab_aus_angebot`,
        # eine AB je Angebot, seit 2026-11-26): alle freigegebenen Positionen
        # mit der freigegebenen Menge, Fracht nach dem Warenwert, Kundendaten,
        # Notizen, Verkaeufer. Die Nummer zieht sie - nach den Pruefungen oben.
        confirmation = await ab_aus_angebot(db, quote, current_user.id, status="draft")
        confirmation_number = confirmation["confirmation_number"]
    
    # Auto-upgrade: Interessent → Kunde bei Auftragsbestätigung
    customer_id = quote.get("customer_id")
    if customer_id:
        customer = await db.customers.find_one({"id": customer_id}, {"_id": 0})
        if customer and customer.get("customer_type") == "interessent":
            new_number = await generate_customer_number()
            await db.customers.update_one(
                {"id": customer_id},
                {"$set": {"customer_type": "kunde", "customer_number": new_number, "updated_at": datetime.now(timezone.utc)}}
            )
    
    return {"message": "Auftragsbestätigung erstellt", "confirmation_id": confirmation["id"], "confirmation_number": confirmation_number}


# ============================================================================
# SALES INQUIRY CONVERSION ROUTES
# ============================================================================

class AngebotsPreis(BaseModel):
    """Der Verkaufspreis je 1.000, den der Vorab-Dialog fuer eine Position
    der Anfrage ausdruecklich mitschickt."""
    position_number: int
    price_per_1000: Annotated[float, Field(ge=0)]


class AngebotAusAnfrage(BaseModel):
    """Rumpf von ``convert-to-quote`` - optional, aeltere Aufrufer schicken
    keinen."""
    items: List[AngebotsPreis] = []


def _ausdrueckliche_preise(anfragepositionen: list, rumpf) -> dict:
    """``{Positionsnummer: VK}`` aus dem Rumpf. Eine Nummer, die es in der
    Anfrage nicht oder mehrfach gibt, ist ein 422 - der Preis gehoerte sonst
    zu keiner oder zur falschen Position."""
    if rumpf is None or not rumpf.items:
        return {}
    nummern = [p.get("position_number") for p in anfragepositionen]
    preise = {}
    for eintrag in rumpf.items:
        anzahl = nummern.count(eintrag.position_number)
        if anzahl != 1:
            raise HTTPException(status_code=422, detail=(
                f"Position {eintrag.position_number} gibt es in der Anfrage "
                + ("nicht." if anzahl == 0 else "mehrfach - der Preis laesst sich nicht zuordnen.")))
        preise[eintrag.position_number] = float(eintrag.price_per_1000)
    return preise


@router.post("/sales-inquiries/{inquiry_id}/convert-to-quote")
async def convert_inquiry_to_quote(inquiry_id: str, rumpf: Optional[AngebotAusAnfrage] = Body(None),
                                   current_user: User = Depends(get_current_user)):
    """Convert a sales inquiry to a sales quote.

    **Aus der Verkaufsanfrage kommt kein Einkaufspreis als VK** (seit
    2026-11-25, CLAUDE.md 5.1b): Der Preis einer Position ist der, den der
    Aufrufer im Rumpf ausdruecklich mitschickt (Vorab-Dialog). Ohne ihn gilt
    der gespeicherte Positionspreis nur, wenn er keinem RPT-Preis der Position
    gleicht (`utils.rpt.ohne_ek_preis`) - sonst bleibt der Angebotspreis 0.
    """
    import uuid as uuid_module

    db = get_db()
    inquiry = await db.sales_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Sales inquiry not found")
    ausdruecklich = _ausdrueckliche_preise(inquiry.get("items") or [], rumpf)

    quote_number = await generate_quote_number()

    # Transform inquiry items to quote items (each position = 1 quote position)
    quote_items = []
    supplier_cache = {}
    for item in inquiry.get("items", []):
        nummer = item.get("position_number")
        preis = (ausdruecklich[nummer] if nummer in ausdruecklich
                 else ohne_ek_preis(item.get("price_per_1000"), item))
        quote_items.append(await build_quote_item(
            db, {**item, "price_per_1000": preis},
            position_number=item.get("position_number", len(quote_items) + 1),
            supplier_cache=supplier_cache,
        ))

    # Die Varianten hat die Anfrage schon verknuepft (`_auto_link_articles`
    # beim Anlegen und Speichern der Verkaufsanfrage).
    await ergaenze_kunden_artikelnummern(db, inquiry.get("customer_id"), quote_items)

    # New quote is draft status
    subtotal, tax_amount, total_amount = recalculate_quote_totals(
        quote_items, "draft", await load_cliche_multipliers(db),
        customer=await steuer_kunde(db, inquiry.get("customer_id")),
        transport_costs=0)
    
    quote = {
        "id": str(uuid_module.uuid4()),
        "quote_number": quote_number,
        "project_number": inquiry.get("project_number"),
        "inquiry_id": inquiry_id,
        "customer_id": inquiry.get("customer_id"),
        "customer_name": inquiry.get("customer_name"),
        "items": quote_items,
        "subtotal": subtotal,
        "tax_amount": tax_amount,
        "total_amount": total_amount,
        "notes": inquiry.get("notes"),
        # Die Referenz des Kunden aus seiner Anfrage (CLAUDE.md 5.5i).
        "customer_reference": inquiry.get("customer_reference"),
        # Intern bleibt intern und geht nicht verloren (CLAUDE.md 5.1d).
        "internal_notes": interne_notiz(
            inquiry.get("internal_notes"),
            f"Aus Verkaufsanfrage {inquiry.get('inquiry_number') or ''}"),
        "status": "draft",
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id,
        # Verkaeufer ist, wer die Anfrage angelegt hat (CLAUDE.md 5.11).
        "seller_id": inquiry.get("created_by") or current_user.id,
    }

    await db.sales_quotes.insert_one(quote)
    await merke_kunden_artikelnummern(db, quote.get("customer_id"), quote_items, current_user.id)
    await db.sales_inquiries.update_one({"id": inquiry_id}, {"$set": {"status": "converted", "updated_at": datetime.now(timezone.utc)}})
    
    return {"message": "Inquiry converted to quote", "quote_id": quote["id"], "quote_number": quote_number}


@router.post("/sales-inquiries/{inquiry_id}/convert-to-purchase")
async def convert_inquiry_to_purchase(inquiry_id: str, current_user: User = Depends(get_current_user)):
    """Convert a sales inquiry to a purchase inquiry"""
    from .helpers import generate_purchase_inquiry_number
    import uuid as uuid_module
    
    db = get_db()
    inquiry = await db.sales_inquiries.find_one({"id": inquiry_id}, {"_id": 0})
    if not inquiry:
        raise HTTPException(status_code=404, detail="Sales inquiry not found")
    
    purchase_inquiry_number = await generate_purchase_inquiry_number()
    
    # Transform sales inquiry items to purchase inquiry items
    purchase_items = []
    for item in inquiry.get("items", []):
        purchase_item = {
            "id": str(uuid_module.uuid4()),
            "position_number": item.get("position_number", 1),
            "order_number": item.get("order_number"),
            "date": item.get("date"),
            "quantity": item.get("quantity", 0),
            # Der VK der Anfrage - aber nie der Preis einer RPT-Angabe: der
            # ist ein Einkaufspreis und bleibt in `rpt_infos` (CLAUDE.md
            # 5.5g, seit 2026-11-25).
            "sales_price_per_1000": ohne_ek_preis(item.get("price_per_1000"), item),
            "supplier_id": item.get("supplier_id"),
            "supplier_name": item.get("supplier_name"),
            "purchase_price_per_1000": None,
            "calculated_price": None,
            # Fehlte bisher: eine in der Verkaufsanfrage erfasste Klischeesumme
            # ging beim Verschieben verloren.
            "cliche_costs": item.get("cliche_costs"),
            "article_id": item.get("article_id") or "unknown",
            "article_name": item.get("article_name") or "Unbekannt",
            "variant_id": item.get("variant_id"),
            "variant_number": item.get("variant_number"),
            "material": item.get("material"),
            "material_thickness": item.get("material_thickness"),
            "material_look": item.get("material_look"),
            "print_sides": item.get("print_sides"),
            "color_count": item.get("color_count"),
            "print_motif": item.get("print_motif"),
            "width": item.get("width"),
            "length": item.get("length"),
            "weight_per_1000": item.get("weight_per_1000"),
            "bottom_width": item.get("bottom_width"),
            "bottom_fold": item.get("bottom_fold"),
            "header_size": item.get("header_size"),
            "side_pocket": item.get("side_pocket"),
            "folds": item.get("folds"),
            "flap": item.get("flap"),
            "compound_materials": item.get("compound_materials", []),
            "material_alternatives": item.get("material_alternatives", []),
            "print_alternatives": item.get("print_alternatives", []),
            "staffed_prices": item.get("staffed_prices", []),
            "dimension_variants": item.get("dimension_variants", []),
            "group_id": item.get("group_id"),
            # Die Notiz fuer den Lieferanten geht mit (CLAUDE.md 5.5g); bis
            # 2026-10-21 hatte die Anfrageposition keine.
            "notes": item.get("notes"),
            "attachments": item.get("attachments", []),
            # Die eigene Kopie der Einkaufsanfrage (CLAUDE.md 5.5g): ein dort
            # geaenderter Preis gilt fuer Mail und Bestellung; zurueck in die
            # Verkaufsanfrage geht nichts. Die parallele Liste
            # `rpt_purchase_prices` gibt es seit 2026-11-26 nicht mehr.
            "rpt_infos": item.get("rpt_infos", []),
            # Propagate dynamic product template values
            "template_id": item.get("template_id"),
            "template_version": item.get("template_version"),
            "template_values": item.get("template_values") or {},
        }
        purchase_items.append(purchase_item)
    
    purchase_inquiry = {
        "id": str(uuid_module.uuid4()),
        "inquiry_number": purchase_inquiry_number,
        "project_number": inquiry.get("project_number"),
        "sales_inquiry_id": inquiry_id,
        "sales_inquiry_number": inquiry.get("inquiry_number"),
        "customer_id": inquiry.get("customer_id") or "unknown",
        "customer_name": inquiry.get("customer_name") or "Unbekannt",
        "folder_id": None,
        "folder_name": None,
        "items": purchase_items,
        # `notes` geht in die Mail an jeden angeschriebenen Lieferanten,
        # `internal_notes` bleibt intern (CLAUDE.md 5.1d).
        "notes": inquiry.get("notes"),
        "internal_notes": interne_notiz(
            inquiry.get("internal_notes"),
            f"Aus Verkaufsanfrage {inquiry.get('inquiry_number') or ''}"),
        "status": "pending",
        "created_at": datetime.now(timezone.utc),
        "created_by": current_user.id
    }
    
    await db.purchase_inquiries.insert_one(purchase_inquiry)
    
    # Update sales inquiry status to 'in_purchase'
    await db.sales_inquiries.update_one(
        {"id": inquiry_id},
        {"$set": {"status": "in_purchase", "updated_at": datetime.now(timezone.utc).isoformat()}}
    )
    
    return {
        "message": "Sales inquiry converted to purchase inquiry", 
        "id": purchase_inquiry["id"],
        "purchase_inquiry_id": purchase_inquiry["id"], 
        "purchase_inquiry_number": purchase_inquiry_number,
        "inquiry_number": purchase_inquiry_number
    }


# ============================================================================
# SALES QUOTE PDF & EMAIL ROUTES
# ============================================================================

async def angebots_pdf_html(db, quote: dict, customer_data: dict | None, sprache: str,
                            templates_map: dict | None = None) -> str:
    """HTML des Angebots-PDFs (CLAUDE.md 5.5i) - fuer Abruf **und** Mailanhang
    dasselbe (wie `ab_pdf_html` und `purchase.bestell_pdf_html`).

    Bis 2026-10-21 lud der Mailanhang auf Deutsch keine Produkteinstellungen
    (Optionen standen dort als Schluessel, im Knopf-PDF mit Namen) und keine
    Geschaeftsregeln (Frei-Haus-Grenze fest 900 EUR statt der gepflegten).
    Bearbeiter, Anrede, Referenz und Zahlungsbedingung kommen aus
    `helpers/angebot_pdf.angebot_pdf_kontext`.
    """
    from services import pdf_service
    from .helpers import load_templates_for_items
    from .helpers.angebot_pdf import angebot_pdf_kontext

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    # Produkteinstellungen fuer die Beschriftungen; ausserhalb von Deutsch
    # dazu die Produkte fuer die Uebersetzung des Namens.
    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    articles = []
    article_ids = sorted({item.get('article_id') for item in (quote.get('items') or [])
                          if isinstance(item, dict) and item.get('article_id')})
    if sprache != "de" and article_ids:
        articles = await db.articles.find(
            {"id": {"$in": article_ids}}, {"_id": 0, "id": 1, "translations": 1}
        ).to_list(len(article_ids))
    pdf_service.set_translation_data(product_settings, articles)

    if templates_map is None:
        templates_map = await load_templates_for_items(quote.get('items') or [])
    pdf_service.set_templates_data(templates_map)
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))

    # Geschaeftsregeln fuer Frei-Haus-Grenze und Paketversand der Versandkosten.
    business_rules = await db.business_rules.find_one({}, {"_id": 0})
    kontext = await angebot_pdf_kontext(db, quote, customer_data, sprache)
    return pdf_service.generate_sales_quote_html(
        quote, customer_data, language=sprache, business_rules=business_rules,
        kontext=kontext)


@router.get("/sales-quotes/{quote_id}/pdf")
async def get_sales_quote_pdf(quote_id: str, language: str | None = None,
                              current_user: User = Depends(get_current_user)):
    """Angebots-PDF. Sprache wie beim AB-PDF (CLAUDE.md 5.5h): ``?language=``
    (de/en/tr), sonst die Kundensprache, sonst Deutsch - bis 2026-10-21
    beim Knopf immer Deutsch. Der Mailanhang nimmt die Sprache der Mail;
    beide bauen ueber `angebots_pdf_html`."""
    from services import pdf_service
    from .helpers.ab_pdf import belegsprache

    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    customer_data = None
    if quote.get("customer_id"):
        customer_data = await db.customers.find_one({"id": quote["customer_id"]}, {"_id": 0})

    html_content = await angebots_pdf_html(
        db, quote, customer_data, belegsprache(language, customer_data))
    pdf = pdf_service.generate_pdf_bytes(html_content)

    # `inline_pdf`: der Browser zeigt den Beleg im neuen Tab an, statt ihn in den
    # Download-Ordner zu legen (Frontend: `utils/downloadFile.openPdfInNewTab`).
    return inline_pdf(pdf, f"Angebot_{quote['quote_number']}.pdf")


async def render_quote_email(db, doc: dict, language: str, message: str, *,
                             belegart: str, current_user: User, empfaenger=()):
    """E-Mail-HTML für Angebot bzw. Auftragsbestätigung aufbauen (CLAUDE.md 5.9c).

    Wird von **Versand und Vorschau** genutzt – sonst zeigt die Vorschau
    irgendwann etwas anderes, als tatsächlich rausgeht. Beide geben deshalb
    auch die Empfänger (für die Anrede) und den Absender (für die Signatur)
    mit.

    ``belegart`` ist ``"quote"`` oder ``"confirmation"``.

    Liefert ``(html, templates_map, customer_data, inline_anhaenge)``; die
    Aufrufer im Versandweg nutzen ``templates_map`` gleich für das PDF
    weiter. Die Mail selbst braucht die Templates nicht mehr – sie führt
    keine Positionen. ``inline_anhaenge`` ist das Logo der Signatur
    „Verkauf“ (CLAUDE.md 5.9c, „Mail-Signaturen“): der Versand gibt es an
    ``send_email``, die Vorschau setzt es als ``data:`` ein.
    """
    from services import email_service
    from .helpers import load_templates_for_items
    from .helpers.signaturen import signatur_fuer_mail

    customer_data = None
    if doc.get("customer_id"):
        customer_data = await db.customers.find_one({"id": doc["customer_id"]}, {"_id": 0})

    company_settings = await db.company_settings.find_one({}, {"_id": 0})

    templates_map = await load_templates_for_items(doc.get("items") or [])

    # Eine Kollegin in Kopie macht aus "Sehr geehrte Frau ..." keine
    # Sammelanrede: interne Adressen zählen für die Anrede nicht mit. Nur
    # nötig, wenn es überhaupt mehr als einen Empfänger gibt.
    interne = ()
    if len(empfaenger) > 1:
        _, _, interne = await erlaubte_adressen(db)

    signatur_html, inline_anhaenge = await signatur_fuer_mail(
        db, belegart, current_user, language, company_settings=company_settings or {})
    html = email_service.generate_customer_email_html(
        belegart, customer_data, language=language, custom_message=message,
        empfaenger=empfaenger, interne=interne, signatur_html=signatur_html,
    )
    return html, templates_map, customer_data, inline_anhaenge


@router.post("/sales-quotes/{quote_id}/email-preview")
async def preview_sales_quote_email(quote_id: str, preview_data: dict = Body(default={}), current_user: User = Depends(get_current_user)):
    """Angebots-E-Mail rendern, ohne zu versenden.

    Body: ``{"language": "de", "message": "...", "recipient_emails": [...]}`` –
    die Empfänger bestimmen die Anrede wie beim Versand (CLAUDE.md 5.9c).
    """
    from services.email_service import vorschau_mit_logo

    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    language = preview_data.get("language", "de")
    message = preview_data.get("message", "")
    html, _, _, inline_anhaenge = await render_quote_email(
        db, quote, language, message, belegart="quote", current_user=current_user,
        empfaenger=vorschau_empfaenger(preview_data))
    return {
        "subject": preview_data.get("subject") or f"Angebot {quote.get('quote_number', '')}",
        # Das Logo der Signatur als data:-URI - ein cid: kann der Browser
        # nicht aufloesen (CLAUDE.md 5.9c). Nur in der Vorschau.
        "html": vorschau_mit_logo(html, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "language": language,
        "attachment_name": f"Angebot_{quote.get('quote_number', '')}.pdf",
    }


@router.post("/sales-quotes/{quote_id}/send-email")
async def send_sales_quote_email(quote_id: str, email_data: dict, current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send sales quote via email"""
    from services import email_service, pdf_service

    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Kein Angebot ohne Verkaufspreis zum Kunden (seit 2026-11-25) - als
    # erste Pruefung, vor Empfaenger, Bremse und Rendern.
    assert_verkaufspreise(quote, "Der Versand")
    assert_mengen(quote, "Der Versand")

    # Empfaenger pruefen (AUDIT.md #7): Adressformat, und danach die Frage,
    # ob die Adresse ueberhaupt zu diesem Beleg gehoert.
    # Mehrere Adressen desselben Kunden gehen in **eine** Mail und sehen
    # einander (CLAUDE.md 5.9b). Gruppiert wird in der Oberflaeche; hier kommt
    # an, was zusammen rausgehen soll.
    recipient_emails = empfaenger_liste(email_data)
    herkuenfte = await pruefe_empfaenger_liste(
        db, recipient_emails, current_user, kunden_ids=(quote.get("customer_id"),))

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94).
    await schutz.pruefen(db, current_user, belegart="sales_quote", beleg_id=quote_id,
                         empfaenger=recipient_emails, beleg="Das Angebot")

    language = email_data.get("language", "de")
    subject = clean_subject(email_data.get("subject"), f"Angebot {quote['quote_number']}")
    message = email_data.get("message", "")

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    # E-Mail-HTML über denselben Helper wie die Vorschau
    html_content, templates_map, customer_data, inline_anhaenge = await render_quote_email(
        db, quote, language, message, belegart="quote", current_user=current_user,
        empfaenger=recipient_emails)

    # Derselbe Helfer wie der Knopf: der Anhang ist dasselbe PDF, in der
    # Sprache der Mail.
    pdf_html = await angebots_pdf_html(db, quote, customer_data, language,
                                       templates_map=templates_map)
    pdf_bytes = pdf_service.generate_pdf_bytes(pdf_html)
    
    attachments = [{
        "filename": f"Angebot_{quote['quote_number']}.pdf",
        "content": __import__('base64').b64encode(pdf_bytes).decode('utf-8')
    }]

    # Druckdaten der Positionen — nur die im Versand-Dialog ausgewählten.
    attachments.extend(await resolve_selected_print_files(
        db, "sales_quote", quote_id, email_data.get("selected_file_ids")))

    # Add saved attachments
    attachment_ids = as_ids(email_data.get("attachment_ids"), "attachment_ids")
    for att_id in attachment_ids:
        att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
        if att and att.get("file_data"):
            attachments.append({
                "filename": att.get("filename", "attachment.pdf"),
                "content": att["file_data"]
            })
    
    # Add custom (one-time) attachment
    # Typ und Groesse pruefen (AUDIT.md #7): vorher ging jeder Base64-Inhalt
    # unter jedem Dateinamen raus, auch eine .exe.
    geprueft = clean_attachment(email_data.get("custom_attachment"))
    if geprueft:
        attachments.append(geprueft)
    
    # Absender: der versendende Mitarbeiter (CLAUDE.md 5.9a). Das Logo der
    # Signatur geht inline mit (cid:), nicht in `attachments` - es gehoert
    # nicht ins Versandprotokoll (CLAUDE.md 5.9c).
    absender = await absender_des_nutzers(db, current_user)
    result = await email_service.send_email(
        absender=absender,
        to=recipient_emails,
        subject=subject,
        html_content=html_content,
        attachments=attachments,
        inline_attachments=inline_anhaenge,
    )

    # Erst pruefen, dann den Status setzen (AUDIT.md #16): sonst meldet die
    # Oberflaeche "Versendet", waehrend nichts beim Kunden angekommen ist.
    assert_mail_versendet(result, "Das Angebot")
    # Erst jetzt ins Protokoll: ein Eintrag heisst "ist rausgegangen".
    await protokolliere_viele(
        db, absender=absender, herkuenfte=herkuenfte, belegart="sales_quote", beleg_id=quote_id,
        belegnummer=quote.get("quote_number"),
        betreff=subject, anhaenge=attachments,
        nutzer_id=current_user.id, kunde_id=quote.get("customer_id"))
    # Nur ein Entwurf wird "versendet" (AUDIT.md #142): ein zweiter Versand
    # nimmt Freigabe, Bestellung oder Zahlung nicht zurueck.
    await markiere_versendet(db, "sales_quote", quote_id)
    
    return result


@router.get("/sales-quotes/{quote_id}/mails")
async def get_sales_quote_mails(quote_id: str, current_user: User = Depends(get_current_user)):
    """Versandprotokoll: an wen ist dieser Beleg gegangen (AUDIT.md #7).

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router, damit sieht das Protokoll nur, wer den Beleg selbst
    sehen darf. Ein eigener Sammel-Endpunkt haette dafuer ein eigenes Modul
    gebraucht, das es nicht gibt.
    """
    return await protokoll(get_db(), "sales_quote", quote_id)

def _herkunft_der_bestellung(quote: dict) -> dict:
    """Interner Hinweis an der Bestellung einer Kopie: von welchem Angebot sie
    stammt und welche Bestellung es dort schon gab (`copy-for-new-order`).
    Steht nur in der Wawi, nicht auf PDF und Mail an den Lieferanten."""
    if not quote.get("copied_from_quote_id"):
        return {}
    return {
        "copied_from_quote_id": quote.get("copied_from_quote_id"),
        "copied_from_quote_number": quote.get("copied_from_quote_number"),
        "vorherige_bestellungen": list(quote.get("vorherige_bestellungen") or []),
    }


@router.post("/sales-quotes/{quote_id}/convert-to-purchase-order")
async def convert_quote_to_purchase_order(quote_id: str, current_user: User = Depends(get_current_user)):
    """Convert a sales quote to a purchase order, applying selected individual properties"""
    from .helpers import generate_purchase_order_number
    import uuid as uuid_module
    
    db = get_db()
    quote = await db.sales_quotes.find_one({"id": quote_id}, {"_id": 0})
    if not quote:
        raise HTTPException(status_code=404, detail="Sales quote not found")

    # Check: Angebot muss freigegeben oder bereits bestellt sein
    if quote.get("status") not in ("approved", "ordered"):
        raise HTTPException(status_code=400, detail="Angebot muss zuerst freigegeben werden, bevor eine Bestellung erstellt werden kann")

    # Nicht zweimal bestellen (AUDIT.md #12). Der Status `ordered` ist hier
    # ausdruecklich erlaubt - gedacht als Wiederholung nach einem Abbruch.
    # Ohne diese Pruefung erzeugte ein zweiter Klick aber einen kompletten
    # zweiten Bestellsatz mit neuer BEST-Nummer ueber dieselben Positionen,
    # und der Wareneingang legte dazu doppelte Packing-Items an.
    schon_bestellt = await db.purchase_orders.find(
        {"sales_quote_id": quote_id, "status": {"$ne": "cancelled"}},
        {"_id": 0, "order_number": 1},
    ).to_list(50)
    if schon_bestellt:
        nummern = ", ".join(b.get("order_number") or "?" for b in schon_bestellt)
        raise HTTPException(
            status_code=409,
            detail=f"Zu diesem Angebot gibt es bereits Bestellungen: {nummern}",
        )
    
    # Get items from quote - only approved items
    source_items = quote.get("items", []) or quote.get("positions", [])
    source_items = [item for item in source_items if item.get("approved") is not False]

    # Lagerware wird nicht bestellt, **soweit sie im Lager liegt** — sie wird
    # über die Auftragsbestätigung entnommen. Was der Bestand nicht deckt, muss
    # aber sehr wohl bestellt werden, sonst fiele die Fehlmenge still unter den
    # Tisch und der Kunde bekäme weniger, als er gekauft hat.
    from services.logistics_service import get_free_stock_quantities

    stock_items = [item for item in source_items if item.get("is_stock_item")]
    source_items = [item for item in source_items if not item.get("is_stock_item")]

    free_stock = await get_free_stock_quantities(
        db, [(i.get("article_id"), i.get("variant_id") or None) for i in stock_items])
    # Ein Bestand bedient mehrere Positionen derselben Ware nur einmal.
    rest_stock = dict(free_stock)

    covered_stock_items, shortfall_items = [], []
    for item in stock_items:
        key = (item.get("article_id"), item.get("variant_id") or None)
        quantity = effective_quantity(item)
        available = int(rest_stock.get(key, 0))
        deckung = min(quantity, max(0, available))
        rest_stock[key] = available - deckung
        fehlmenge = quantity - deckung

        covered_stock_items.append({
            "position_number": item.get("position_number"),
            "article_name": item.get("article_name"),
            "quantity": quantity,
            "from_stock": deckung,
            "shortfall": fehlmenge,
        })
        if fehlmenge <= 0:
            continue

        # Die Fehlmenge geht als eigene Bestellposition raus — mit **derselben
        # Positionsnummer** wie im Angebot. `resolve_confirmation_items` löst die
        # Auftragsbestätigung darüber wieder auf die volle Angebotsposition auf,
        # der Kunde sieht also seine gekaufte Menge und nicht diesen Rest.
        shortfall = dict(item)
        shortfall["quantity"] = fehlmenge
        shortfall["is_stock_shortfall"] = True
        if not shortfall.get("supplier_id") and item.get("stock_article_id"):
            master = await db.stock_articles.find_one(
                {"id": item["stock_article_id"]}, {"_id": 0, "supplier_id": 1, "supplier_name": 1})
            if master:
                shortfall["supplier_id"] = master.get("supplier_id")
                shortfall["supplier_name"] = master.get("supplier_name")
        shortfall_items.append(shortfall)

    source_items = source_items + shortfall_items

    if not source_items:
        if stock_items:
            # Status bleibt bewusst unverändert – `ordered` behauptete, es gäbe
            # eine Bestellung.
            raise HTTPException(status_code=400, detail=(
                "Dieses Angebot besteht nur aus Lagerware und der Bestand deckt sie "
                "vollständig – hier ist nichts zu bestellen. Die Ware wird über die "
                "Auftragsbestätigung ausgelagert (Schaltfläche „Lagerware auslagern“)."
            ))
        raise HTTPException(status_code=400, detail="Keine freigegebenen Positionen vorhanden")

    skipped_stock_items = covered_stock_items

    # Process items and apply selected individual properties
    processed_items = []
    # Positionen, deren Spezifikation die Uebernahmen unten geaendert haben
    # (seit 2026-11-12, CLAUDE.md 5.1b) - sie bekommen den passenden Artikel.
    umverknuepfen = []
    for item in source_items:
        processed_item = dict(item)
        processed_item["id"] = str(uuid_module.uuid4())
        
        # List of all properties that can be individually selected
        individual_properties = [
            'material', 'material_thickness', 'material_look',
            'print_sides', 'color_count', 'print_motif',
        ]
        
        # Apply individually selected properties (new system)
        for prop in individual_properties:
            selected_key = f"selected_{prop}"
            if selected_key in item and item[selected_key] is not None:
                processed_item[prop] = item[selected_key]
        
        # Fallback: Apply selected alternatives (old system) if no individual selections
        # Material alternatives
        if not any(f"selected_{p}" in item for p in ['material', 'material_thickness', 'material_look']):
            selected_mat_alt = item.get("selected_material_alt")
            if selected_mat_alt is not None and selected_mat_alt >= 0:
                mat_alts = item.get("material_alternatives", [])
                if selected_mat_alt < len(mat_alts):
                    alt = mat_alts[selected_mat_alt]
                    processed_item["material"] = alt.get("material", processed_item.get("material"))
                    processed_item["material_thickness"] = alt.get("material_thickness", processed_item.get("material_thickness"))
                    if alt.get("material_look") is not None:
                        processed_item["material_look"] = alt.get("material_look", processed_item.get("material_look"))

        # Print alternatives
        if not any(f"selected_{p}" in item for p in ['print_sides', 'color_count', 'print_motif']):
            selected_print_alt = item.get("selected_print_alt")
            if selected_print_alt is not None and selected_print_alt >= 0:
                print_alts = item.get("print_alternatives", [])
                if selected_print_alt < len(print_alts):
                    alt = print_alts[selected_print_alt]
                    if alt.get("print_sides") is not None:
                        processed_item["print_sides"] = alt.get("print_sides", processed_item.get("print_sides"))
                    if alt.get("color_count") is not None:
                        processed_item["color_count"] = alt.get("color_count", processed_item.get("color_count"))
                    if alt.get("print_motif") is not None:
                        processed_item["print_motif"] = alt.get("print_motif", processed_item.get("print_motif"))

        # Die Uebernahmen aus `selected_*` und den Alternativen koennen die
        # Spezifikation aendern (die Oberflaeche schreibt diese Felder seit der
        # Freigabe per PUT nicht mehr, per API geht es noch). Dann gehoert
        # die Bestellposition zu einem anderen Artikel als die Angebots-
        # position - sonst bleibt die `variant_id` des Angebots. Lagerware nie.
        if (not item.get("is_stock_item") and not ohne_produkt(processed_item)
                and spez_geaendert(item, processed_item)):
            umverknuepfen.append(processed_item)

        # Remove alternatives and selection metadata from the order item
        keys_to_remove = [
            'material_alternatives', 'processing_alternatives', 'print_alternatives', 'packaging_alternatives',
            'selected_material_alt', 'selected_processing_alt', 'selected_print_alt', 'selected_packaging_alt',
            'approved',
            # Die angebotene Hauptauswahl gehoert nur ans Angebot; die
            # Bestellung traegt die gewaehlte (`utils.preiszeilen.NUR_IM_ANGEBOT`).
            'offered_spec',
        ]
        keys_to_remove.extend([f"selected_{p}" for p in individual_properties])
        keys_to_remove.extend([f"selected_{p}_source" for p in individual_properties])
        
        for key in keys_to_remove:
            processed_item.pop(key, None)
        
        # Safety: remove any remaining selected_ or _alternatives keys
        extra_keys = [k for k in list(processed_item.keys()) if k.startswith('selected_') or k.endswith('_alternatives')]
        for k in extra_keys:
            del processed_item[k]
        processed_item.pop('approved', None)
        
        # ── Freigegebene Menge → Position ─────────────────────────
        # Die Freigabe wählt eine Staffelmenge; sie steht in
        # `selected_quantity`, `quantity` bleibt die angebotene Basismenge.
        # Ohne diese Übernahme bestellte und produzierte man die **falsche**
        # Menge — und zwar immer dann, wenn die Position keine Varianten hat
        # (der Zweig unten greift nur mit Varianten).
        processed_item["quantity"] = effective_quantity(item)

        # ── Varianten-Auflösung: freigegebene Variante → Position ──
        variants = processed_item.get("variants", [])
        selected_qty = item.get("selected_quantity")
        if variants and selected_qty:
            # Die Zeile waehlt dieselbe Regel wie Summe, AB und Rechnung
            # (`utils.preiszeilen.gewaehlte_zeile`, seit 2026-11-27): die
            # Position mit den wirksamen Werten nach den `selected_*`-
            # Uebernahmen oben (dort sind die `selected_*`-Felder schon
            # entfernt, deshalb die Menge ausdruecklich). Bis dahin zaehlte hier
            # nur der Materialname - bei gleichem Material mit anderer Staerke
            # ging die Bestellung an Lieferant und EK der Hauptzeile.
            # Eine unlesbare Menge ist keine Freigabe (dann gaelte die Basiszeile).
            best_variant = (gewaehlte_zeile({**processed_item, "selected_quantity": selected_qty})
                            if zeilenmenge(selected_qty) is not None else None)

            if best_variant:
                # Varianten-Daten in die Position übernehmen
                processed_item["quantity"] = selected_qty
                if best_variant.get("supplier_id"):
                    processed_item["supplier_id"] = best_variant["supplier_id"]
                    processed_item["supplier_name"] = best_variant.get("supplier_name")
                if best_variant.get("delivery_time_min") is not None:
                    processed_item["delivery_time_min"] = best_variant["delivery_time_min"]
                if best_variant.get("delivery_time_max") is not None:
                    processed_item["delivery_time_max"] = best_variant["delivery_time_max"]
                if best_variant.get("supplier_delivery_time_min") is not None:
                    processed_item["supplier_delivery_time_min"] = best_variant["supplier_delivery_time_min"]
                if best_variant.get("supplier_delivery_time_max") is not None:
                    processed_item["supplier_delivery_time_max"] = best_variant["supplier_delivery_time_max"]
                if best_variant.get("selected_vk_per_1000") is not None:
                    processed_item["price_per_1000"] = best_variant["selected_vk_per_1000"]
                if best_variant.get("purchase_price_per_1000") is not None:
                    processed_item["purchase_price_per_1000"] = best_variant["purchase_price_per_1000"]
                if best_variant.get("price_calculation"):
                    processed_item["price_calculation"] = best_variant["price_calculation"]

        # Der Positionsbetrag ist immer EK x Menge, ohne EK 0 - nie der VK
        # (`bestellposition_betrag`). Bis 2026-11-25 fiel er ohne EK auf
        # `price_per_1000` (den VK) bzw. den mitgebrachten `total_price` des
        # Angebots zurueck, und das Bestell-PDF zeigte dem Lieferanten den
        # Kundenbetrag als „Betrag“.
        processed_item["total_price"] = bestellposition_betrag(
            processed_item.get("quantity"), processed_item.get("purchase_price_per_1000"))
        
        # Varianten und Staffelmengen nicht in die Bestellung übernehmen
        processed_item.pop("variants", None)
        processed_item.pop("staffed_prices", None)

        # Klischee: die Bestellung rechnet mit dem **Einkauf**, nicht mit dem
        # Kundenbetrag des Angebots (seit 2026-11-11, CLAUDE.md 5.4). Ist er
        # unbekannt, bleibt der Betrag leer und die Position traegt den
        # Hinweis "Klischee EK pruefen".
        klischee, pruefen = klischee_fuer_bestellung(item)
        processed_item["cliche_costs"] = klischee
        if pruefen:
            processed_item["cliche_ek_pruefen"] = True
        else:
            processed_item.pop("cliche_ek_pruefen", None)

        processed_items.append(processed_item)

    # Erst nach allen Pruefungen: der Schritt legt Artikel im Produktstamm an.
    if umverknuepfen:
        await auto_link_articles(db, {"items": umverknuepfen})

    # In der Reihenfolge des Angebots sortieren (Fehlmengen-Positionen wurden
    # hinten angehängt) und dann fortlaufend durchnummerieren. Wird Lagerware
    # aus dem Bestand gedeckt, fehlt ihre Position in der Bestellung — vorher
    # begann der Beleg dann sichtbar bei „Position 2". Die Nummer des Angebots
    # bleibt als `quote_position_number` erhalten: darüber findet die
    # Auftragsbestätigung ihre Angebotsposition zurück.
    processed_items.sort(key=lambda i: i.get("position_number") or 0)
    for neue_nummer, processed_item in enumerate(processed_items, start=1):
        processed_item["quote_position_number"] = processed_item.get("position_number")
        processed_item["position_number"] = neue_nummer
    
    # Nettobetrag der Bestellung, wie bei jedem Erzeuger (CLAUDE.md 5.5g).
    cliche_multipliers = await load_cliche_multipliers(db)
    total_amount = bestellsumme(processed_items, cliche_multipliers)
    
    # Wunsch-KW aus dem Laufzettel - sie gilt nur noch, wenn keine Position
    # der Bestellung eine Lieferzeit traegt (CLAUDE.md 5.5f).
    running_sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})
    delivery_week = None
    delivery_year = None
    if running_sheet and running_sheet.get("calendar_week_request"):
        delivery_week = running_sheet["calendar_week_request"]
        delivery_year = datetime.now(timezone.utc).year

    # Versanddatum, Liefertermin und KW je Bestellung aus der laengsten
    # Lieferzeit ihrer Positionen, sonst leer mit der Wunsch-KW
    # (`utils/liefertermine.kopffelder_der_termine`).
    jetzt = datetime.now(timezone.utc)

    def _termine(positionen: list) -> dict:
        return kopffelder_der_termine(positionen, jetzt, (delivery_week, delivery_year))

    # Group items by supplier_id
    # Die Nummer erst **nach** allen Pruefungen ziehen (AUDIT.md #122). Vorher
    # stand sie ganz oben: jeder abgelehnte Versuch - nicht freigegeben,
    # schon bestellt, nichts zu bestellen - verbrauchte eine BEST-Nummer, und
    # die Luecke im Nummernkreis liess sich anders als nach einer Loeschung
    # nicht erklaeren (CLAUDE.md 5.3).
    order_number = await generate_purchase_order_number()

    from collections import defaultdict
    supplier_groups = defaultdict(list)
    for item in processed_items:
        sid = item.get("supplier_id") or "_no_supplier"
        supplier_groups[sid].append(item)
    
    created_orders = []
    
    if len(supplier_groups) <= 1:
        # Single supplier or no supplier info → one order
        order = {
            "id": str(uuid_module.uuid4()),
            "order_number": order_number,
            "project_number": quote.get("project_number"),
            "parent_order_number": None,
            "sales_quote_id": quote_id,
            "quote_id": quote_id,
            "quote_number": quote.get("quote_number", ""),
            "customer_id": quote.get("customer_id"),
            "customer_name": quote.get("customer_name"),
            "supplier_id": processed_items[0].get("supplier_id") if processed_items else None,
            "supplier_name": processed_items[0].get("supplier_name") if processed_items else None,
            "items": processed_items,
            "total_amount": total_amount,
            "notes": quote.get("notes"),
            "internal_notes": interne_notiz(quote.get("internal_notes"), "Aus Angebot"),
            "status": "draft",
            **_termine(processed_items),
            "created_at": datetime.now(timezone.utc),
            "created_by": current_user.id,
            **_herkunft_der_bestellung(quote),
        }
        await db.purchase_orders.insert_one(order)
        created_orders.append({"order_id": order["id"], "order_number": order_number,
                               "_items": processed_items})
    else:
        # Multiple suppliers → split into multiple orders
        sub_index = 0
        for sid, items_for_supplier in supplier_groups.items():
            sub_index += 1
            sub_order_number = f"{order_number}-{sub_index}"
            sub_total = bestellsumme(items_for_supplier, cliche_multipliers)
            supplier_name = items_for_supplier[0].get("supplier_name") if items_for_supplier else None
            supplier_id = sid if sid != "_no_supplier" else None
            
            order = {
                "id": str(uuid_module.uuid4()),
                "order_number": sub_order_number,
                "project_number": quote.get("project_number"),
                "parent_order_number": order_number,
                "sales_quote_id": quote_id,
                "quote_id": quote_id,
                "quote_number": quote.get("quote_number", ""),
                "customer_id": quote.get("customer_id"),
                "customer_name": quote.get("customer_name"),
                "supplier_id": supplier_id,
                "supplier_name": supplier_name,
                "items": items_for_supplier,
                "total_amount": sub_total,
                "notes": quote.get("notes"),
                "internal_notes": interne_notiz(quote.get("internal_notes"), "Aus Angebot"),
                "status": "draft",
                **_termine(items_for_supplier),
                "created_at": datetime.now(timezone.utc),
                "created_by": current_user.id,
                **_herkunft_der_bestellung(quote),
            }
            await db.purchase_orders.insert_one(order)
            created_orders.append({"order_id": order["id"], "order_number": sub_order_number, "supplier_name": supplier_name or "Ohne Lieferant", "_items": items_for_supplier})
    
    # Das Angebot bleibt hier "Freigegeben": angelegt ist erst ein
    # Bestellentwurf. "Bestellt" wird es, wenn eine der Bestellungen wirklich
    # bestellt ist (`purchase.py`, Statuswechsel auf `ordered`). Vorher stand
    # das Angebot auf "Bestellt", waehrend beim Lieferanten noch nichts lag.

    # Positionen, deren Klischee-Einkauf nicht bekannt ist - die Detailseite
    # des Angebots meldet sie (wie `skipped_stock_items`).
    cliche_ek_offen = [
        {"order_number": eintrag["order_number"],
         "position_number": pos.get("position_number"),
         "article_name": pos.get("article_name")}
        for eintrag in created_orders
        for pos in eintrag.pop("_items")
        if pos.get("cliche_ek_pruefen")
    ]

    if len(created_orders) == 1:
        result = {"message": "Quote converted to purchase order", "order_id": created_orders[0]["order_id"], "order_number": created_orders[0]["order_number"]}
    else:
        result = {"message": f"{len(created_orders)} Bestellungen erstellt", "orders": created_orders, "order_number": order_number}

    # Nur bei gemischten Angeboten anhängen: bei einem Angebot ohne Lagerware
    # darf sich die Antwortform nicht ändern.
    if skipped_stock_items:
        result["skipped_stock_items"] = skipped_stock_items
        aus_lager = sum(i["from_stock"] for i in skipped_stock_items)
        fehlt = sum(i["shortfall"] for i in skipped_stock_items)
        hinweis = (f" · Lagerware: {aus_lager} Stk. aus dem Bestand "
                   "(über die Auftragsbestätigung auslagern)")
        if fehlt:
            hinweis += f", {fehlt} Stk. fehlten und wurden mitbestellt"
        result["message"] += hinweis
    # Ebenso nur, wenn es etwas zu melden gibt.
    if cliche_ek_offen:
        result["cliche_ek_offen"] = cliche_ek_offen
    return result




# ============================================================================
# CONVERSION CHECK
# ============================================================================

@router.get("/check-conversions/{source_type}/{source_id}")
async def check_existing_conversions(source_type: str, source_id: str, current_user: User = Depends(get_current_user)):
    """Check if a document has already been converted to other documents"""
    db = get_db()
    results = []
    
    if source_type == "sales_inquiry":
        # VA → EA
        async for doc in db.purchase_inquiries.find({"sales_inquiry_id": source_id}, {"_id": 0, "items": 0}):
            results.append({"type": "purchase_inquiry", "label": "Einkaufsanfrage", "number": doc.get("inquiry_number"), "id": doc["id"]})
        # VA → Angebot
        async for doc in db.sales_quotes.find({"inquiry_id": source_id}, {"_id": 0, "items": 0}):
            results.append({"type": "sales_quote", "label": "Angebot", "number": doc.get("quote_number"), "id": doc["id"]})
    
    elif source_type == "purchase_inquiry":
        # EA → Angebot
        inquiry = await db.purchase_inquiries.find_one({"id": source_id}, {"_id": 0})
        if inquiry:
            si_id = inquiry.get("sales_inquiry_id")
            if si_id:
                async for doc in db.sales_quotes.find({"inquiry_id": si_id}, {"_id": 0, "items": 0}):
                    results.append({"type": "sales_quote", "label": "Angebot", "number": doc.get("quote_number"), "id": doc["id"]})
            # Also check quotes created directly from this purchase inquiry
            async for doc in db.sales_quotes.find({"purchase_inquiry_id": source_id}, {"_id": 0, "items": 0}):
                if not any(r["id"] == doc["id"] for r in results):
                    results.append({"type": "sales_quote", "label": "Angebot", "number": doc.get("quote_number"), "id": doc["id"]})
    
    elif source_type == "sales_quote":
        # Angebot → Bestellung
        async for doc in db.purchase_orders.find({"sales_quote_id": source_id}, {"_id": 0, "items": 0}).limit(100):
            results.append({"type": "purchase_order", "label": "Bestellung", "number": doc.get("order_number"),
                            "id": doc["id"], "status": doc.get("status")})
        # Angebot → AB
        async for doc in db.order_confirmations.find({"sales_quote_id": source_id}, {"_id": 0, "items": 0}).limit(100):
            results.append({"type": "order_confirmation", "label": "Auftragsbestätigung", "number": doc.get("confirmation_number"), "id": doc["id"]})
    
    return {"existing": results, "has_conversions": len(results) > 0}


# ============================================================================
# PROJECT NUMBER SEARCH
# ============================================================================

@router.get("/project/search")
async def search_by_project_number(q: str, current_user: User = Depends(get_current_user)):
    """Search all documents by project number or document number"""
    db = get_db()
    term = q.strip()
    if not term:
        return {"results": []}
    
    # Der Suchbegriff geht ueber fuenf Felder in drei Sammlungen - er ist Text,
    # kein Regex (AUDIT.md #27).
    regex = suchmuster(term)
    results = []
    
    # Search sales inquiries
    async for doc in db.sales_inquiries.find(
        {"$or": [{"project_number": regex}, {"inquiry_number": regex}]}, {"_id": 0, "items": 0}
    ).limit(100):
        results.append({"type": "sales_inquiry", "label": "Verkaufsanfrage", "id": doc["id"],
                         "number": doc.get("inquiry_number"), "project_number": doc.get("project_number"),
                         "customer_name": doc.get("customer_name"), "status": doc.get("status"),
                         "link": f"/sales/inquiries/{doc['id']}"})
    
    # Search purchase inquiries
    async for doc in db.purchase_inquiries.find(
        {"$or": [{"project_number": regex}, {"inquiry_number": regex}]}, {"_id": 0, "items": 0}
    ).limit(100):
        results.append({"type": "purchase_inquiry", "label": "Einkaufsanfrage", "id": doc["id"],
                         "number": doc.get("inquiry_number"), "project_number": doc.get("project_number"),
                         "customer_name": doc.get("customer_name"), "status": doc.get("status"),
                         "link": f"/purchase/inquiries/{doc['id']}"})
    
    # Search sales quotes
    async for doc in db.sales_quotes.find(
        {"$or": [{"project_number": regex}, {"quote_number": regex}]}, {"_id": 0, "items": 0}
    ).limit(100):
        results.append({"type": "sales_quote", "label": "Angebot", "id": doc["id"],
                         "number": doc.get("quote_number"), "project_number": doc.get("project_number"),
                         "customer_name": doc.get("customer_name"), "status": doc.get("status"),
                         "link": f"/sales/quotes/{doc['id']}"})
    
    # Search purchase orders
    async for doc in db.purchase_orders.find(
        {"$or": [{"project_number": regex}, {"order_number": regex}]}, {"_id": 0, "items": 0}
    ).limit(100):
        results.append({"type": "purchase_order", "label": "Bestellung", "id": doc["id"],
                         "number": doc.get("order_number"), "project_number": doc.get("project_number"),
                         "customer_name": doc.get("customer_name"), "status": doc.get("status"),
                         "link": f"/purchase/orders/{doc['id']}"})
    
    # Search order confirmations
    async for doc in db.order_confirmations.find(
        {"$or": [{"project_number": regex}, {"confirmation_number": regex}]}, {"_id": 0, "items": 0}
    ).limit(100):
        results.append({"type": "order_confirmation", "label": "Auftragsbestätigung", "id": doc["id"],
                         "number": doc.get("confirmation_number"), "project_number": doc.get("project_number"),
                         "customer_name": doc.get("customer_name"), "status": doc.get("status"),
                         "link": f"/sales/order-confirmations/{doc['id']}"})
    
    return {"results": results}


@router.get("/project/{project_number}/documents")
async def get_project_documents(project_number: str, current_user: User = Depends(get_current_user)):
    """Get all documents linked to a project number"""
    db = get_db()
    documents = []
    
    async for doc in db.sales_inquiries.find({"project_number": project_number}, {"_id": 0, "items": 0}):
        documents.append({"type": "sales_inquiry", "label": "Verkaufsanfrage", "id": doc["id"],
                           "number": doc.get("inquiry_number"), "status": doc.get("status"),
                           "customer_name": doc.get("customer_name"),
                           "created_at": doc.get("created_at"),
                           "link": f"/sales/inquiries/{doc['id']}"})
    
    async for doc in db.purchase_inquiries.find({"project_number": project_number}, {"_id": 0, "items": 0}):
        documents.append({"type": "purchase_inquiry", "label": "Einkaufsanfrage", "id": doc["id"],
                           "number": doc.get("inquiry_number"), "status": doc.get("status"),
                           "customer_name": doc.get("customer_name"),
                           "created_at": doc.get("created_at"),
                           "link": f"/purchase/inquiries/{doc['id']}"})
    
    async for doc in db.sales_quotes.find({"project_number": project_number}, {"_id": 0, "items": 0}):
        documents.append({"type": "sales_quote", "label": "Angebot", "id": doc["id"],
                           "number": doc.get("quote_number"), "status": doc.get("status"),
                           "customer_name": doc.get("customer_name"),
                           "created_at": doc.get("created_at"),
                           "link": f"/sales/quotes/{doc['id']}"})
    
    async for doc in db.purchase_orders.find({"project_number": project_number}, {"_id": 0, "items": 0}):
        documents.append({"type": "purchase_order", "label": "Bestellung", "id": doc["id"],
                           "number": doc.get("order_number"), "status": doc.get("status"),
                           "customer_name": doc.get("customer_name"),
                           "created_at": doc.get("created_at"),
                           "link": f"/purchase/orders/{doc['id']}"})
    
    async for doc in db.order_confirmations.find({"project_number": project_number}, {"_id": 0, "items": 0}):
        documents.append({"type": "order_confirmation", "label": "Auftragsbestätigung", "id": doc["id"],
                           "number": doc.get("confirmation_number"), "status": doc.get("status"),
                           "customer_name": doc.get("customer_name"),
                           "created_at": doc.get("created_at"),
                           "link": f"/sales/order-confirmations/{doc['id']}"})
    
    return {"project_number": project_number, "documents": documents}


# ============================================================================
# RUNNING SHEET PDF ROUTES
# ============================================================================

# HTML und Dateiname: `helpers/laufzettel_pdf` (oben importiert), denselben
# Weg nimmt die Pickliste (`routes/logistics.py`).


@router.get("/running-sheets/{sheet_id}/pdf")
async def get_running_sheet_pdf(sheet_id: str, current_user: User = Depends(get_current_user)):
    """Generate PDF for running sheet"""
    from services import pdf_service

    db = get_db()
    sheet = await db.running_sheets.find_one({"id": sheet_id}, {"_id": 0})
    if not sheet:
        raise HTTPException(status_code=404, detail="Running sheet not found")

    pdf = pdf_service.generate_pdf_bytes(await laufzettel_pdf_html(db, sheet))
    return inline_pdf(pdf, _laufzettel_dateiname(sheet))


@router.get("/running-sheets/by-quote/{quote_id}/pdf")
async def get_running_sheet_by_quote_pdf(quote_id: str, current_user: User = Depends(get_current_user)):
    """Generate PDF for running sheet by quote ID"""
    from services import pdf_service

    db = get_db()
    sheet = await db.running_sheets.find_one({"quote_id": quote_id}, {"_id": 0})
    if not sheet:
        raise HTTPException(status_code=404, detail="Running sheet not found for this quote")

    pdf = pdf_service.generate_pdf_bytes(await laufzettel_pdf_html(db, sheet))
    return inline_pdf(pdf, _laufzettel_dateiname(sheet))


# ============================================================================
# ORDER CONFIRMATION PDF ROUTE
# ============================================================================

async def ab_pdf_html(db, confirmation: dict, customer_data: dict | None, language: str,
                      templates_map: dict | None = None) -> str:
    """HTML des AB-PDFs (CLAUDE.md 5.5h) - fuer Abruf **und** Mailanhang.

    Beide bauen ueber diesen Helfer, damit der Anhang dasselbe PDF ist wie
    der Knopf "PDF". Kontext (Laufzettel, Lieferanschrift, Lieferung, KW,
    Zahlungsart, Produkte) aus `helpers/ab_pdf.ab_pdf_kontext`.
    """
    from services import pdf_service
    from .helpers import load_templates_for_items
    from .helpers.ab_pdf import ab_pdf_kontext

    # Fracht aus dem Angebot nachtragen, wenn die AB keine fuehrt (Altbestand,
    # der Angebots-Weg brachte sie lange nicht mit) - bis 2026-10-21 nur im
    # Abruf, der Mailanhang zeigte sie dann nicht.
    if not confirmation.get("transport_costs") and confirmation.get("sales_quote_id"):
        source_quote = await db.sales_quotes.find_one(
            {"id": confirmation["sales_quote_id"]},
            {"_id": 0, "transport_costs": 1, "transport_provider": 1, "transport_calculation_data": 1}
        )
        if source_quote:
            confirmation = dict(confirmation)
            for feld in ("transport_costs", "transport_provider", "transport_calculation_data"):
                if source_quote.get(feld):
                    confirmation[feld] = source_quote[feld]

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    kontext = await ab_pdf_kontext(db, confirmation, customer_data, language)
    # Produkteinstellungen fuer die Beschriftungen, die Produkte fuer die
    # Uebersetzung des Namens (nur ausserhalb von Deutsch).
    product_settings = await db.product_settings.find_one({}, {"_id": 0})
    pdf_service.set_translation_data(
        product_settings, list(kontext["produkte"].values()) if language != "de" else [])
    if templates_map is None:
        templates_map = await load_templates_for_items(confirmation.get('items') or [])
    pdf_service.set_templates_data(templates_map)
    pdf_service.set_cliche_multipliers(await load_cliche_multipliers(db))

    business_rules = await db.business_rules.find_one({}, {"_id": 0}) or {}
    return pdf_service.generate_order_confirmation_html(
        confirmation, customer_data, language=language, business_rules=business_rules,
        kontext=kontext)


@router.get("/order-confirmations/{confirmation_id}/pdf")
async def get_order_confirmation_pdf(confirmation_id: str, language: str | None = None,
                                     current_user: User = Depends(get_current_user)):
    """AB-PDF (CLAUDE.md 5.5h). Sprache aus ``?language=`` (de/en/tr), sonst
    aus der Kundensprache, sonst Deutsch."""
    from services import pdf_service
    from .helpers.ab_pdf import belegsprache

    db = get_db()
    confirmation = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not confirmation:
        raise HTTPException(status_code=404, detail="Order confirmation not found")

    customer_data = None
    if confirmation.get("customer_id"):
        customer_data = await db.customers.find_one({"id": confirmation["customer_id"]}, {"_id": 0})

    sprache = belegsprache(language, customer_data)
    html_content = await ab_pdf_html(db, confirmation, customer_data, sprache)
    pdf = pdf_service.generate_pdf_bytes(html_content)

    return inline_pdf(pdf, f"Auftragsbestaetigung_{confirmation['confirmation_number']}.pdf")


@router.post("/order-confirmations/{confirmation_id}/email-preview")
async def preview_order_confirmation_email(confirmation_id: str, preview_data: dict = Body(default={}), current_user: User = Depends(get_current_user)):
    """AB-E-Mail rendern, ohne zu versenden.

    Body: ``{"language", "message", "recipient_emails"}`` – die Empfänger
    bestimmen die Anrede wie beim Versand (CLAUDE.md 5.9c).
    """
    from services.email_service import vorschau_mit_logo

    db = get_db()
    confirmation = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not confirmation:
        raise HTTPException(status_code=404, detail="Order confirmation not found")

    language = preview_data.get("language", "de")
    message = preview_data.get("message", "")
    html, _, _, inline_anhaenge = await render_quote_email(
        db, confirmation, language, message, belegart="confirmation",
        current_user=current_user, empfaenger=vorschau_empfaenger(preview_data))
    number = confirmation.get("confirmation_number", "")
    return {
        "subject": preview_data.get("subject") or f"Auftragsbestätigung {number}",
        "html": vorschau_mit_logo(html, inline_anhaenge),
        # Von wem die Mail kommt, wohin Antworten gehen (CLAUDE.md 5.9a).
        "absender": absender_anzeige(await absender_des_nutzers(get_db(), current_user)),
        "language": language,
        "attachment_name": f"Auftragsbestaetigung_{number}.pdf",
    }


@router.post("/order-confirmations/{confirmation_id}/send-email")
async def send_order_confirmation_email(confirmation_id: str, email_data: dict, current_user: User = Depends(get_current_user), schutz: Versandschutz = Depends(versandschutz)):
    """Send order confirmation via email"""
    from services import email_service, pdf_service

    db = get_db()
    confirmation = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not confirmation:
        raise HTTPException(status_code=404, detail="Order confirmation not found")

    # Empfaenger pruefen (AUDIT.md #7): Adressformat, und danach die Frage,
    # ob die Adresse ueberhaupt zu diesem Beleg gehoert.
    recipient_emails = empfaenger_liste(email_data)
    herkuenfte = await pruefe_empfaenger_liste(
        db, recipient_emails, current_user,
        kunden_ids=(confirmation.get("customer_id"),))

    # Bremse und Wiederholungsschutz, vor dem Rendern (AUDIT.md #94).
    await schutz.pruefen(db, current_user, belegart="order_confirmation", beleg_id=confirmation_id,
                         empfaenger=recipient_emails, beleg="Die Auftragsbestaetigung")

    language = email_data.get("language", "de")
    subject = clean_subject(email_data.get("subject"), f"Auftragsbestätigung {confirmation['confirmation_number']}")
    message = email_data.get("message", "")

    company_settings = await db.company_settings.find_one({}, {"_id": 0})
    if company_settings:
        pdf_service.set_company_info(company_settings)

    # E-Mail-HTML über denselben Helper wie die Vorschau
    html_content, templates_map, customer_data, inline_anhaenge = await render_quote_email(
        db, confirmation, language, message, belegart="confirmation",
        current_user=current_user, empfaenger=recipient_emails)

    # Derselbe Helfer wie der Abruf (CLAUDE.md 5.5h): der Anhang ist das
    # PDF, das auch der Knopf zeigt - in der Sprache der Mail.
    from .helpers.ab_pdf import belegsprache
    html_pdf = await ab_pdf_html(db, confirmation, customer_data,
                                 belegsprache(language, customer_data), templates_map=templates_map)
    pdf_bytes = pdf_service.generate_pdf_bytes(html_pdf)
    
    attachments = [{
        "filename": f"Auftragsbestaetigung_{confirmation['confirmation_number']}.pdf",
        "content": __import__('base64').b64encode(pdf_bytes).decode('utf-8')
    }]

    # Druckdaten der Positionen — nur die im Versand-Dialog ausgewählten.
    attachments.extend(await resolve_selected_print_files(
        db, "order_confirmation", confirmation_id, email_data.get("selected_file_ids")))

    attachment_ids = as_ids(email_data.get("attachment_ids"), "attachment_ids")
    for att_id in attachment_ids:
        att = await db.email_attachments.find_one({"id": att_id}, {"_id": 0})
        if att and att.get("file_data"):
            attachments.append({
                "filename": att.get("filename", "attachment.pdf"),
                "content": att["file_data"]
            })
    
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
        to=recipient_emails,
        subject=subject,
        html_content=html_content,
        attachments=attachments,
        inline_attachments=inline_anhaenge,
    )

    assert_mail_versendet(result, "Die Auftragsbestaetigung")
    await protokolliere_viele(
        db, absender=absender, herkuenfte=herkuenfte,
        belegart="order_confirmation", beleg_id=confirmation_id,
        belegnummer=confirmation.get("confirmation_number"),
        betreff=subject,
        anhaenge=attachments, nutzer_id=current_user.id,
        kunde_id=confirmation.get("customer_id"))
    # Nur ein Entwurf wird "versendet" (AUDIT.md #142): ein zweiter Versand
    # nimmt Freigabe, Bestellung oder Zahlung nicht zurueck.
    await markiere_versendet(db, "order_confirmation", confirmation_id)
    
    return result


@router.get("/order-confirmations/{confirmation_id}/mails")
async def get_order_confirmation_mails(confirmation_id: str, current_user: User = Depends(get_current_user)):
    """Versandprotokoll: an wen ist dieser Beleg gegangen (AUDIT.md #7).

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router, damit sieht das Protokoll nur, wer den Beleg selbst
    sehen darf. Ein eigener Sammel-Endpunkt haette dafuer ein eigenes Modul
    gebraucht, das es nicht gibt.
    """
    return await protokoll(get_db(), "order_confirmation", confirmation_id)

@router.get("/order-confirmations/{confirmation_id}/running-sheet")
async def get_order_confirmation_running_sheet(confirmation_id: str, current_user: User = Depends(get_current_user)):
    """Der Laufzettel des zugehoerigen Angebots, oder ``null``.

    Liegt bewusst in **diesem** Router: der Modul-Waechter (CLAUDE.md 5.8)
    haengt am Router. Der Endpunkt unter `/running-sheets/` gehoert zu `sales`;
    wer nur Verkauf darf, saehe dort ein 403 statt des Laufzettels.

    ``null`` ist ein gueltiges Ergebnis — ein Beleg darf ohne Laufzettel
    entstehen, und der Laufzettel darf danach noch kommen (CLAUDE.md 5.13).
    """
    db = get_db()
    beleg = await db.order_confirmations.find_one({"id": confirmation_id}, {"_id": 0})
    if not beleg:
        raise HTTPException(status_code=404, detail="Order confirmation not found")
    return await laufzettel_zu_beleg(db, beleg)


# ============================================================================
# DECORATED ARTICLES (Geschmückte Artikel)
# ============================================================================

async def generate_decorated_number(variant_id: str = None):
    db = get_db()
    # Get variant article_number_7 for prefix
    variant_number = None
    if variant_id:
        async for art in db.articles.find({"variants.id": variant_id}, {"_id": 0, "variants": 1}):
            for v in art.get("variants", []):
                if v.get("id") == variant_id:
                    variant_number = v.get("article_number_7")
                    break
            if variant_number:
                break
    
    # Global counter
    last = await db.decorated_articles.find_one(sort=[("_decorated_seq", -1)])
    seq = (last.get("_decorated_seq", 0) if last else 0) + 1
    
    prefix = variant_number or "VA"
    return f"{prefix}-{seq}", seq


@router.get("/decorated-articles", response_model=List[DecoratedArticle])
async def get_decorated_articles(customer_id: str = None, version: str = None, current_user: User = Depends(get_current_user)):
    """Get decorated articles, optionally filtered by customer and version"""
    db = get_db()
    query = {}
    if customer_id:
        query["customer_id"] = customer_id
    if version:
        query["version"] = version
    items = await db.decorated_articles.find(query, {"_id": 0}).sort("created_at", -1).to_list(500)
    
    # Enrich with variant_number if missing
    article_cache = {}
    for item in items:
        if not item.get("variant_number") and item.get("variant_id") and item.get("article_id"):
            aid = item["article_id"]
            if aid not in article_cache:
                art = await db.articles.find_one({"id": aid}, {"_id": 0, "variants": 1})
                article_cache[aid] = art
            art = article_cache.get(aid)
            if art:
                for v in art.get("variants", []):
                    if v.get("id") == item["variant_id"]:
                        item["variant_number"] = v.get("name", "")
                        break
    
    return [DecoratedArticle(**item) for item in items]


@router.post("/decorated-articles", response_model=DecoratedArticle)
async def create_decorated_article(data: DecoratedArticleCreate, current_user: User = Depends(get_current_user)):
    """Create a new decorated article - returns existing if identical decorations exist"""
    db = get_db()
    
    # Check for duplicate name: same customer + version + name (case-insensitive)
    name_duplicate = await db.decorated_articles.find_one({
        "customer_id": data.customer_id,
        "version": data.version,
        "decoration_name": suchmuster(data.decoration_name, "decoration_name", verankert=True)
    }, {"_id": 0})
    if name_duplicate:
        raise HTTPException(
            status_code=400,
            detail=f"Eine Schmückung mit dem Namen \"{data.decoration_name}\" existiert bereits für diesen Kunden."
        )
    
    # Check for duplicate: same customer + variant + version + identical decorations
    query = {
        "customer_id": data.customer_id,
        "version": data.version,
        "decorations": data.decorations
    }
    if data.variant_id:
        query["variant_id"] = data.variant_id
    else:
        query["article_id"] = data.article_id
    
    existing = await db.decorated_articles.find_one(query, {"_id": 0})
    if existing:
        existing_name = existing.get("decoration_name") or existing.get("decorated_number")
        raise HTTPException(
            status_code=400,
            detail=f"Diese Schmückungs-Werte existieren bereits unter dem Namen \"{existing_name}\"."
        )
    
    decorated_number, seq = await generate_decorated_number(data.variant_id)
    data_dict = data.dict()
    # Nur die ID, nie der Klarname (CLAUDE.md 5.11, AUDIT.md #117): ein
    # gespeicherter Name ueberlebte die Pseudonymisierung des Mitarbeiters.
    # Angezeigt wird der Name nirgends; wer ihn braucht, loest ihn mit
    # `helpers.nutzer.mit_namen` beim Lesen auf.
    data_dict["created_by"] = current_user.id
    data_dict["created_by_name"] = None
    article = DecoratedArticle(
        **data_dict,
        decorated_number=decorated_number,
    )
    doc = article.dict()
    doc["_decorated_seq"] = seq
    await db.decorated_articles.insert_one(doc)
    return article


@router.put("/decorated-articles/{article_id}", response_model=DecoratedArticle)
async def update_decorated_article(article_id: str, data: DecoratedArticleCreate, current_user: User = Depends(get_current_user)):
    """Update a decorated article"""
    db = get_db()
    existing = await db.decorated_articles.find_one({"id": article_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Decorated article not found")
    # Wer sie angelegt hat, aendert ein Bearbeiten nicht.
    update_data = data.dict(exclude={"created_by", "created_by_name"})
    update_data["updated_at"] = datetime.now(timezone.utc)
    await db.decorated_articles.update_one({"id": article_id}, {"$set": update_data})
    updated = await db.decorated_articles.find_one({"id": article_id}, {"_id": 0})
    return DecoratedArticle(**updated)


@router.delete("/decorated-articles/{article_id}")
async def delete_decorated_article(article_id: str, current_user: User = Depends(get_current_user)):
    """Delete a decorated article"""
    db = get_db()
    result = await db.decorated_articles.delete_one({"id": article_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Decorated article not found")
    return {"message": "Decorated article deleted"}

