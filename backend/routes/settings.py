"""
Settings Routes - Company Settings, Note Templates, Email Attachments, Product Settings
"""
from fastapi import APIRouter, HTTPException, Depends
from typing import List, Optional
from datetime import datetime, timezone

from models import (
    User, UserRole,
    CompanySettings, CompanySettingsCreate,
    NoteTemplate, NoteTemplateCreate, NoteTemplateUpdate,
    EmailAttachment, EmailAttachmentCreate,
    ProductSettings,
    Article, Customer, Supplier
)
from models.settings import MailServerEingabe
from models.mail_signatur import (
    MailSignaturEingabe, SignaturOptionenEingabe, SignaturVorschauEingabe,
)
import base64
import binascii
import os
import re
import uuid

from .helpers import (
    get_db, get_current_user, filter_update, require_admin, suchmuster, user_has_permission,
)

import logging

router = APIRouter()

#: Nachschlagedaten, die die Arbeitsseiten zum Anzeigen brauchen - lesbar fuer
#: jeden Angemeldeten, seit 2026-10-12. Unter dem Waechter `settings` bekam ein
#: Mitarbeiter ohne "Einstellungen ansehen" ein 403, und mehrere Seiten luden
#: dann gar nichts: die Verkaufsanfragen standen leer da, die Detailseite der
#: Anfrage sprang zurueck auf die Liste. Hier gehoeren nur GETs ohne
#: Geschaeftsdaten hin (Auswahllisten, Textbausteine, Namen der Anlagen) und
#: der zugeschnittene Auszug aus den Geschaeftsregeln. Aendern bleibt am
#: `router` mit Waechter. Eingebunden **vor** `router` (`main_router`), sonst
#: faengt `/email-attachments/{attachment_id}` den Pfad `/list` ab
#: (`tests/test_nachschlagedaten_lesen.py`).
lese_router = APIRouter()

logger = logging.getLogger(__name__)


# ============================================================================
# COMPANY SETTINGS ROUTES
# ============================================================================

@router.get("/company-settings", response_model=CompanySettings)
async def get_company_settings(current_user: User = Depends(get_current_user)):
    """Get company settings - returns first settings or creates default if none exists"""
    db = get_db()
    settings = await db.company_settings.find_one()
    
    if not settings:
        default_settings = CompanySettings(
            company_name="Mein Unternehmen",
            street="Musterstraße 1",
            postal_code="12345",
            city="Musterstadt"
        )
        await db.company_settings.insert_one(default_settings.dict())
        return default_settings
    
    return CompanySettings(**settings)


@router.put("/company-settings", response_model=CompanySettings)
async def update_company_settings(settings_data: CompanySettingsCreate, current_user: User = Depends(get_current_user)):
    """Update company settings - admin only"""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    db = get_db()
    existing = await db.company_settings.find_one()
    
    if existing:
        update_data = settings_data.dict()
        # Der Mailserver fuer das eigene Postfach (CLAUDE.md 5.9a) bleibt
        # stehen, wenn der Rumpf ``smtp_host`` gar nicht nennt - sonst loeschte
        # jeder aeltere Aufrufer ihn beim Speichern der uebrigen Firmendaten.
        if "smtp_host" not in settings_data.model_fields_set:
            update_data.pop("smtp_host", None)
            update_data.pop("smtp_port", None)
        update_data["updated_at"] = datetime.now(timezone.utc)
        
        await db.company_settings.update_one({"id": existing["id"]}, {"$set": update_data})
        updated = await db.company_settings.find_one({"id": existing["id"]})
        return CompanySettings(**updated)
    else:
        new_settings = CompanySettings(**settings_data.dict())
        await db.company_settings.insert_one(new_settings.dict())
        return new_settings


@router.put("/company-settings/mail-server")
async def update_mail_server(daten: MailServerEingabe, current_user: User = Depends(get_current_user)):
    """Nur den Mailserver fuer das eigene Postfach speichern (CLAUDE.md 5.9a).

    Gepflegt unter Einstellungen → E-Mail → Mailserver, getrennt von den
    Firmendaten: so ueberschreibt das Speichern des einen Formulars nie den
    inzwischen geaenderten Stand des anderen. Admin wie die Firmendaten.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")

    db = get_db()
    existing = await db.company_settings.find_one({}, {"id": 1})
    if not existing:
        raise HTTPException(
            status_code=409,
            detail="Bitte zuerst die Firmendaten unter Einstellungen → Unternehmen anlegen.")
    await db.company_settings.update_one(
        {"id": existing["id"]},
        {"$set": {"smtp_host": daten.smtp_host, "smtp_port": daten.smtp_port,
                  "updated_at": datetime.now(timezone.utc)}})
    return {"smtp_host": daten.smtp_host, "smtp_port": daten.smtp_port}


# ============================================================================
# MAIL-SIGNATUREN (CLAUDE.md 5.9c, „Mail-Signaturen“)
# ============================================================================
#
# Drei Firmensignaturen (Einkauf, Verkauf, Buchhaltung), je ein Dokument in
# `mail_signaturen`. Lesen und Vorschau mit dem Modul-Waechter `settings`,
# Speichern wie die Firmendaten nur fuer Admins. Gerendert wird in
# `services/mail_signatur.py`.

def _signatur_art(key: str) -> str:
    """Der Schluessel aus dem Pfad, nur einer der drei - sonst 404."""
    from services.mail_signatur import ARTEN

    if key not in ARTEN:
        raise HTTPException(status_code=404, detail="Unbekannte Mail-Signatur")
    return key


@router.get("/mail-signatures")
async def list_mail_signatures(current_user: User = Depends(get_current_user)):
    """Die drei Signaturen samt Vorgaben (``vorgaben``: was bei leerem Feld
    aus den Firmendaten gilt) und Herkunft des Logos (``logo_quelle``)."""
    from services import mail_signatur
    from .helpers.signaturen import firmendaten

    db = get_db()
    firma = await firmendaten(db)
    dokumente = {d.get("key"): d async for d in db.mail_signaturen.find(
        {"key": {"$in": list(mail_signatur.ARTEN)}}, {"_id": 0})}
    return [mail_signatur.antwort(art, mail_signatur.eintrag(art, dokumente.get(art)), firma)
            for art in mail_signatur.ARTEN]


@router.put("/mail-signatures/{key}")
async def update_mail_signature(key: str, daten: MailSignaturEingabe,
                                current_user: User = Depends(get_current_user)):
    """Eine Signatur speichern - wie die Firmendaten nur fuer Admins. Ein
    weggelassenes Feld bleibt, ``logo_data: null``/``""`` entfernt das eigene
    Logo. Das erste Speichern legt das Dokument an.

    ``html`` wird bereinigt gespeichert; was dabei wegfiel, steht nur in
    dieser Antwort als ``html_entfernt`` (gespeichert wird es nicht)."""
    from services import mail_signatur
    from .helpers.signaturen import firmendaten, signatur_eintrag

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    art = _signatur_art(key)

    db = get_db()
    entfernt: list = []
    neu = mail_signatur.mit_aenderungen(await signatur_eintrag(db, art), daten, bericht=entfernt)
    neu["updated_at"] = datetime.now(timezone.utc)
    await db.mail_signaturen.update_one(
        {"key": art},
        {"$set": {schluessel: neu[schluessel]
                  for schluessel in (*mail_signatur.SCHLUESSEL, "updated_at")},
         "$setOnInsert": {"id": str(uuid.uuid4())}},
        upsert=True)
    antwort = mail_signatur.antwort(art, await signatur_eintrag(db, art), await firmendaten(db))
    antwort["html_entfernt"] = entfernt
    return antwort


@router.post("/mail-signatures/{key}/preview")
async def preview_mail_signature(key: str, daten: SignaturVorschauEingabe,
                                 current_user: User = Depends(get_current_user)):
    """Vorschau des **ungespeicherten** Stands: eine Grusszeile und die
    Signatur als kleines HTML-Dokument, das Logo schon als ``data:``-URI, der
    persoenliche Teil mit dem aufrufenden Nutzer (samt seinem eigenen HTML,
    wenn freigegeben). Schreibt nichts. ``entfernt``: was die Bereinigung
    eines mitgeschickten ``html`` entfernt hat."""
    from services import mail_signatur
    from .helpers.signaturen import firmendaten, render_kontext, signatur_eintrag

    art = _signatur_art(key)
    db = get_db()
    entfernt: list = []
    eintrag = mail_signatur.mit_aenderungen(await signatur_eintrag(db, art), daten,
                                            bericht=entfernt)
    html = mail_signatur.vorschau_dokument(
        art, eintrag=eintrag, firma=await firmendaten(db), nutzer=current_user,
        sprache=daten.language or "de",
        **await render_kontext(db, art, eintrag, current_user))
    return {"html": html, "entfernt": entfernt}


# Eigener Pfad, nicht `/mail-signatures/{key}`: dort finge die Platzhalterroute
# ihn ab. Der Schalter gilt fuer das eigene HTML der Mitarbeiter (Profil);
# die Profilseite erfaehrt ihn ueber `GET /users/{id}` (`signatur_html_erlaubt`).

@router.get("/mail-signature-options")
async def get_mail_signature_options(current_user: User = Depends(get_current_user)):
    """``{mitarbeiter_html}``: duerfen Mitarbeiter im Profil eine eigene
    HTML-Signatur verwenden? Vorgabe nein."""
    from .helpers.signaturen import signatur_optionen

    return await signatur_optionen(get_db())


@router.put("/mail-signature-options")
async def update_mail_signature_options(daten: SignaturOptionenEingabe,
                                        current_user: User = Depends(get_current_user)):
    """Den Schalter setzen - nur Admins. Ein gespeichertes HTML der
    Mitarbeiter bleibt beim Ausschalten liegen, wird aber nicht verwendet."""
    from .helpers.signaturen import OPTIONEN, signatur_optionen

    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    db = get_db()
    await db.mail_signaturen.update_one(
        {"key": OPTIONEN},
        {"$set": {"mitarbeiter_html": daten.mitarbeiter_html,
                  "updated_at": datetime.now(timezone.utc)},
         "$setOnInsert": {"id": str(uuid.uuid4())}},
        upsert=True)
    return await signatur_optionen(db)


# ============================================================================
# NOTE TEMPLATE ROUTES
# ============================================================================

@lese_router.get("/note-templates", response_model=List[NoteTemplate])
async def get_note_templates(current_user: User = Depends(get_current_user)):
    """Get all active note templates"""
    db = get_db()
    templates = await db.note_templates.find({"is_active": True}).sort("sort_order", 1).to_list(100)
    return [NoteTemplate(**t) for t in templates]


@lese_router.get("/note-templates/all", response_model=List[NoteTemplate])
async def get_all_note_templates(current_user: User = Depends(get_current_user)):
    """Get all note templates including inactive ones (for admin)"""
    db = get_db()
    templates = await db.note_templates.find().sort("sort_order", 1).to_list(100)
    return [NoteTemplate(**t) for t in templates]


@router.post("/note-templates", response_model=NoteTemplate)
async def create_note_template(template: NoteTemplateCreate, current_user: User = Depends(get_current_user)):
    """Create a new note template"""
    db = get_db()
    new_template = NoteTemplate(
        name=template.name,
        text=template.text,
        category=template.category,
        sort_order=template.sort_order,
        created_by=current_user.id
    )
    await db.note_templates.insert_one(new_template.dict())
    return new_template


@router.put("/note-templates/{template_id}", response_model=NoteTemplate)
async def update_note_template(template_id: str, update_data: NoteTemplateUpdate, current_user: User = Depends(get_current_user)):
    """Update a note template"""
    db = get_db()
    template = await db.note_templates.find_one({"id": template_id})
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    
    update_dict = {k: v for k, v in update_data.dict().items() if v is not None}
    update_dict["updated_at"] = datetime.now(timezone.utc)
    
    await db.note_templates.update_one({"id": template_id}, {"$set": update_dict})
    updated = await db.note_templates.find_one({"id": template_id})
    return NoteTemplate(**updated)


@router.delete("/note-templates/{template_id}")
async def delete_note_template(template_id: str, current_user: User = Depends(get_current_user)):
    """Delete a note template"""
    db = get_db()
    result = await db.note_templates.delete_one({"id": template_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Template not found")
    return {"message": "Template deleted"}


# ============================================================================
# EMAIL ATTACHMENT ROUTES
# ============================================================================

@router.get("/email-attachments", response_model=List[EmailAttachment])
async def get_email_attachments(current_user: User = Depends(get_current_user)):
    """Get all email attachments (without file data for listing)"""
    db = get_db()
    attachments = await db.email_attachments.find().sort("name", 1).to_list(100)
    return [EmailAttachment(**att) for att in attachments]


@lese_router.get("/email-attachments/list")
async def get_email_attachments_list(current_user: User = Depends(get_current_user)):
    """Get email attachments list without file data (for selection in modals)"""
    db = get_db()
    attachments = await db.email_attachments.find(
        {}, 
        {"id": 1, "name": 1, "filename": 1, "file_size": 1, "description": 1}
    ).sort("name", 1).to_list(100)
    return [{
        "id": att["id"],
        "name": att["name"],
        "filename": att["filename"],
        "file_size": att.get("file_size", 0),
        "description": att.get("description", "")
    } for att in attachments]


@router.get("/email-attachments/{attachment_id}", response_model=EmailAttachment)
async def get_email_attachment(attachment_id: str, current_user: User = Depends(get_current_user)):
    """Get a single email attachment with file data"""
    db = get_db()
    attachment = await db.email_attachments.find_one({"id": attachment_id})
    if not attachment:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return EmailAttachment(**attachment)


#: Hoechstgroesse einer E-Mail-Anlage (AUDIT.md #112). Sie liegt als Base64
#: **im Dokument** (`email_attachments.file_data`), und ein MongoDB-Dokument
#: fasst 16 MB. Vorher galten die 25 MB der Datei-Uploads: zwischen rund 12
#: und 25 MB endete das Speichern in einem 500 statt in einer Absage. 10 MB
#: sind als Base64 gut 13 MB - dieselbe Grenze nennt das Formular.
MAX_ANLAGE_BYTES = 10 * 1024 * 1024


def _zu_gross():
    return HTTPException(status_code=413, detail=(
        f"Anlage ist groesser als {MAX_ANLAGE_BYTES // (1024 * 1024)} MB"))


def _pruefe_pdf_anlage(attachment) -> Optional[int]:
    """Endung, Groesse und **Inhalt** einer E-Mail-Anlage pruefen.

    Der Magic-Byte-Test ist der eigentliche Punkt: eine Datei namens `AGB.pdf`
    mit ganz anderem Inhalt haette sonst unter diesem Namen an jeden Kunden
    gehen koennen.

    Liefert die echte Groesse in Byte (ohne Daten `None`) - `file_size` aus
    dem Request ist nur eine Behauptung des Browsers.
    """
    if not (attachment.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")

    daten = attachment.file_data
    if not daten:
        return None
    # Erst die Laenge des Base64-Textes, dann dekodieren: 4 Zeichen je 3 Byte.
    # Sonst wuerde eine viel zu grosse Anlage erst komplett in den Speicher
    # dekodiert, um danach abgelehnt zu werden.
    if len(daten) > (MAX_ANLAGE_BYTES + 2) // 3 * 4 + 4:
        raise _zu_gross()
    try:
        roh = base64.b64decode(daten, validate=True)
    except (binascii.Error, ValueError, TypeError):
        raise HTTPException(status_code=422, detail="Anlage: ungueltige Base64-Daten")
    if len(roh) > MAX_ANLAGE_BYTES:
        raise _zu_gross()
    if not roh.startswith(b"%PDF"):
        raise HTTPException(status_code=422, detail="Anlage ist keine PDF-Datei")
    return len(roh)


@router.post("/email-attachments", response_model=EmailAttachment)
async def create_email_attachment(attachment: EmailAttachmentCreate, current_user: User = Depends(get_current_user)):
    """Neue E-Mail-Anlage anlegen - nur PDF.

    Diese Dateien gehen mit **jedem** Angebot und jeder Rechnung an Kunden
    (z. B. die AGB). Bis 2026-09-09 wurde nur die Dateiendung geprueft; der
    Inhalt konnte beliebig sein und beliebig gross (AUDIT.md #11).
    """
    groesse = _pruefe_pdf_anlage(attachment)

    db = get_db()
    attachment_doc = EmailAttachment(
        name=attachment.name,
        filename=attachment.filename,
        file_size=attachment.file_size if groesse is None else groesse,
        file_data=attachment.file_data,
        description=attachment.description,
        created_by=current_user.id
    )
    
    await db.email_attachments.insert_one(attachment_doc.dict())
    return attachment_doc


@router.put("/email-attachments/{attachment_id}", response_model=EmailAttachment)
async def update_email_attachment(attachment_id: str, attachment: EmailAttachmentCreate, current_user: User = Depends(get_current_user)):
    """Update an email attachment"""
    db = get_db()
    existing = await db.email_attachments.find_one({"id": attachment_id})
    if not existing:
        raise HTTPException(status_code=404, detail="Attachment not found")
    
    groesse = _pruefe_pdf_anlage(attachment) if attachment.file_data else None
    
    update_data = {
        "name": attachment.name,
        "filename": attachment.filename,
        "file_size": attachment.file_size if groesse is None else groesse,
        "file_data": attachment.file_data,
        "description": attachment.description,
        "updated_at": datetime.now(timezone.utc)
    }
    
    await db.email_attachments.update_one({"id": attachment_id}, {"$set": update_data})
    updated = await db.email_attachments.find_one({"id": attachment_id})
    return EmailAttachment(**updated)


@router.delete("/email-attachments/{attachment_id}")
async def delete_email_attachment(attachment_id: str, current_user: User = Depends(get_current_user)):
    """Delete an email attachment"""
    db = get_db()
    result = await db.email_attachments.delete_one({"id": attachment_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Attachment not found")
    return {"message": "Attachment deleted"}


# ============================================================================
# PRODUCT SETTINGS ROUTES
# ============================================================================

@lese_router.get("/product-settings", response_model=ProductSettings)
async def get_product_settings(current_user: User = Depends(get_current_user)):
    db = get_db()
    settings = await db.product_settings.find_one()
    if not settings:
        default = ProductSettings()
        await db.product_settings.insert_one(default.dict())
        return default
    return ProductSettings(**settings)


@router.put("/product-settings", response_model=ProductSettings)
async def update_product_settings(settings_data: dict, current_user: User = Depends(get_current_user)):
    db = get_db()
    # Nur Modellfelder (AUDIT.md #4). `id` bleibt draussen: der Endpunkt sucht
    # den Datensatz ueber `existing["id"]` - ein ueberschriebener Wert machte
    # die Einstellungen unauffindbar.
    settings_data = filter_update(settings_data, ProductSettings, {"id", "updated_at"})
    settings_data["updated_at"] = datetime.now(timezone.utc)
    existing = await db.product_settings.find_one()
    if existing:
        await db.product_settings.update_one({"id": existing["id"]}, {"$set": settings_data})
        settings = await db.product_settings.find_one({"id": existing["id"]})
    else:
        settings = ProductSettings(**settings_data)
        await db.product_settings.insert_one(settings.dict())
        settings = settings.dict()
    return ProductSettings(**settings)


@router.get("/product-settings/print-options")
async def get_print_options(current_user: User = Depends(get_current_user)):
    """Get print-related options (print sides, color counts)"""
    db = get_db()
    settings = await db.product_settings.find_one()
    if not settings:
        return {"print_sides_options": [], "color_count_options": []}
    return {
        "print_sides_options": settings.get("print_sides_options", []),
        "color_count_options": settings.get("color_count_options", []),
    }


# ============================================================================
# BUSINESS RULES ROUTES
# ============================================================================

async def _geschaeftsregeln(db) -> dict:
    """Die Geschaeftsregeln, ohne gespeichertes Dokument die Vorgabe."""
    rules = await db.business_rules.find_one()

    if not rules:
        # Default rules
        return {
            "cliche_cost_rounding": {
                "enabled": True,
                "apply_on_conversion": True,
                "ranges": [
                    {"from": 0, "to": 99, "round_to": 100},
                    {"from": 100, "to": 149, "round_to": 150},
                    {"from": 150, "to": 199, "round_to": 200},
                    {"from": 200, "to": 249, "round_to": 250},
                    {"from": 250, "to": 299, "round_to": 300}
                ]
            }
        }
    
    # Remove MongoDB _id
    rules.pop('_id', None)
    return rules


@router.get("/settings/business-rules")
async def get_business_rules(current_user: User = Depends(get_current_user)):
    """Alle Geschaeftsregeln - fuer die Einstellungsseite, Waechter `settings`."""
    return await _geschaeftsregeln(get_db())


#: Welche Bloecke der Geschaeftsregeln die Arbeitsseiten lesen, und mit
#: welchem Leserecht (`None`: jeder Angemeldete). Seit 2026-10-12. Die ganzen
#: Regeln bleiben hinter `settings`: darin stehen auch DATEV-Berater- und
#: Mandantennummer, die Nummernkreise und die Druckkosten. Ein Block, den eine
#: Seite ausserhalb der Einstellungen liest, muss hier stehen
#: (`tests/test_nachschlagedaten_lesen.py` sucht danach).
FORMULAR_REGELN = {
    # Gewicht in Anfrage, Angebot und AB, Gewichtszuordnung am Produkt
    "weight_calculation": None,
    # Folientyp am Produkt (nur lesend) und in der Preiskalkulation
    "folientyp_mapping": None,
    # Paketversand und Frei-Haus-Grenze in Angebot, AB und Transportrechner
    "parcel_shipping": "can_view_sales",
    # Preiskalkulation der Einkaufsanfrage
    "print_cost_defaults": "can_view_purchase",
    "extra_beutel_rules": "can_view_purchase",
    "material_mapping": "can_view_purchase",
    "druck_mapping": "can_view_purchase",
}


@lese_router.get("/business-rules/forms")
async def get_business_rules_for_forms(current_user: User = Depends(get_current_user)):
    """Der Auszug aus den Geschaeftsregeln, den die Formulare brauchen.

    Nur die Bloecke aus `FORMULAR_REGELN`, fuer die der Nutzer das Leserecht
    hat; die anderen fehlen in der Antwort, die Seiten fallen dann auf ihre
    Vorgaben zurueck.
    """
    regeln = await _geschaeftsregeln(get_db())
    return {
        block: regeln[block]
        for block, recht in FORMULAR_REGELN.items()
        if block in regeln and (recht is None or user_has_permission(current_user, recht))
    }


#: Die Bloecke, aus denen die Geschaeftsregeln bestehen. Alles andere faellt
#: raus (AUDIT.md #11) - vorher landete jeder mitgeschickte Schluessel per
#: rohem `$set` im Dokument.
#: Sammlungen, in denen Belege mit einer laufenden Nummer stehen. Nur wenn
#: **alle** davon geleert werden, duerfen auch die Zaehler zurueck - sonst
#: bekaemen verbliebene und neue Belege dieselben Nummern (AUDIT.md #47).
_BELEGSAMMLUNGEN = (
    "sales_inquiries", "sales_quotes", "order_confirmations",
    "purchase_inquiries", "purchase_orders",
    "invoices", "credit_notes", "incoming_invoices",
    "dunning_processes", "delivery_notes",
)


#: Die zwei Bestaetigungen des Resets (AUDIT.md #18).
#:
#: `RESET` reicht fuer eine Datenbank ohne gebuchte Belege - der Normalfall auf
#: einem Demo- oder Entwicklungsstand. Liegen dagegen Rechnungen, Gutschriften
#: oder Eingangsrechnungen darin, verlangt der Endpunkt das laengere Wort.
BESTAETIGUNG = "RESET"
BESTAETIGUNG_MIT_BELEGEN = "RESET-INCLUDING-INVOICES"

#: Was nach dem Leeren entsteht (`seed_mode`, seit 2026-11-10):
#: ``none`` nichts, ``basic`` die fuenf Kunden/Lieferanten/Produkte von hier,
#: ``demo`` der volle Demobestand (`services/demo_seed`, CLAUDE.md 5.16).
#: Ohne `seed_mode` gilt wie bisher `seed_data` (wahr -> basic).
SEED_MODI = ("none", "basic", "demo")


def seed_modus(confirmation: dict) -> str:
    """`seed_mode` aus dem Rumpf, sonst aus `seed_data`; unbekannt -> 422."""
    if "seed_mode" in confirmation and confirmation["seed_mode"] is not None:
        modus = confirmation["seed_mode"]
        if modus not in SEED_MODI:
            raise HTTPException(
                status_code=422,
                detail=f"seed_mode muss einer von {', '.join(SEED_MODI)} sein.")
        return modus
    return "basic" if confirmation.get("seed_data", True) else "none"


async def _demo_anlegen(db, current_user, geloescht: int) -> dict:
    """Nach dem Leeren den Demobestand anlegen (`seed_demo`) - mit den
    Fehlerwegen des Resets. Kein Passwort in Antwort oder Log."""
    from services.demo_seed import DemoAbbruch, SeedFehler, seed_demo
    from utils.mail_guard import nur_domain

    zeilen: list[str] = []
    try:
        ergebnis = await seed_demo(db, admin_id=current_user.id,
                                   passwort=os.environ.get("DEMO_PASSWORD") or None,
                                   ausgabe=zeilen.append)
    except DemoAbbruch as abbruch:
        raise HTTPException(
            status_code=409,
            detail=(f"Die Geschäftsdaten wurden gelöscht ({geloescht} Datensätze), der "
                    "Demobestand wurde nicht angelegt: " + "; ".join(abbruch.gruende)),
        ) from abbruch
    except Exception as exc:  # SeedFehler und alles Unerwartete: Datenbank halb gefuellt
        art = "Schritt gescheitert" if isinstance(exc, SeedFehler) else type(exc).__name__
        logger.error("Demobestand unvollstaendig (%s): %s", art, nur_domain(str(exc))[:500])
        raise HTTPException(
            status_code=500,
            detail=(f"Die Geschäftsdaten wurden gelöscht ({geloescht} Datensätze), aber der "
                    "Demobestand ließ sich nicht vollständig anlegen. Die Datenbank ist jetzt "
                    "teilweise gefüllt. Bitte den Reset wiederholen; Einzelheiten stehen im "
                    "Log des Backends."),
        ) from exc

    mengen = dict(ergebnis["mengen"])
    vorgaenge = len(ergebnis.get("vorgaenge") or {})
    zugaenge = ergebnis.get("zugaenge") or {}
    zugaenge_aktiv = bool(zugaenge) and all(zugaenge.values())
    message = (f"{geloescht} Datensätze gelöscht, Demobestand angelegt: "
               f"{mengen.get('kunden', 0)} Kunden, {mengen.get('lieferanten', 0)} Lieferanten, "
               f"{mengen.get('produkte', 0)} Produkte, {len(zugaenge)} Demo-Mitarbeiter, "
               f"{vorgaenge} Vorgänge")
    return {
        "message": message,
        "demo": {"mengen": {**mengen, "vorgaenge": vorgaenge},
                 "schritte": ergebnis.get("schritte"),
                 "zugaenge_aktiv": zugaenge_aktiv},
    }

#: Sammlungen mit Buchungsbelegen, mit dem Namen fuer die Meldung. Genau diese
#: drei markiert der DATEV-Export als exportiert (`routes/datev.py`).
GEBUCHTE_BELEGE = (
    ("invoices", "Ausgangsrechnungen"),
    ("credit_notes", "Gutschriften"),
    ("incoming_invoices", "Eingangsrechnungen"),
)

#: Der einzige Stand, in dem ein Beleg das Haus nie verlassen hat.
#:
#: ``None`` gehoert in die Liste: `$nin` trifft sonst auch Dokumente, in denen
#: das Feld gar nicht vorkommt - dann waere jeder Beleg ohne Status "gebucht".
ENTWURF = ("draft", "", None)

#: Dasselbe fuer die Verrechnung einer Gutschrift.
UNVERRECHNET = ("offen", "", None)


def _gebucht_filter(sammlung: str) -> dict:
    """Woran ein Beleg als gebucht gilt - je Sammlung verschieden.

    Die **Eingangsrechnung** kennt gar keinen Status: sie ist ein Dokument, das
    von aussen hereinkam, samt hochgeladener Datei. Einen Entwurf davon gibt es
    nicht, deshalb zaehlt dort jede.

    Die **Gutschrift** hat zwar ein `status`-Feld, aber es bleibt in der Praxis
    auf `draft` stehen - nachgesehen am 2026-09-10: 234 von 234 im Testbestand,
    40 von 40 im echten. Gelebt wird sie ueber `settlement_status`
    (offen / verrechnet / ausgezahlt). Wer nur den Status prueft, gibt jede
    bereits ausgezahlte Gutschrift zum Loeschen frei.
    """
    if sammlung == "incoming_invoices":
        return {}
    bedingungen = [
        {"datev_exported_at": {"$nin": [None, ""]}},
        {"status": {"$nin": list(ENTWURF)}},
    ]
    if sammlung == "credit_notes":
        bedingungen.append({"settlement_status": {"$nin": list(UNVERRECHNET)}})
    return {"$or": bedingungen}


async def gebuchte_belege(db) -> dict:
    """``{"Ausgangsrechnungen": 12, ...}`` - leer, wenn nichts gebucht ist."""
    gefunden = {}
    for sammlung, bezeichnung in GEBUCHTE_BELEGE:
        anzahl = await db[sammlung].count_documents(_gebucht_filter(sammlung))
        if anzahl:
            gefunden[bezeichnung] = anzahl
    return gefunden


BUSINESS_RULE_BLOCKS = {
    "cliche_cost_rounding", "die_cut_mapping", "druck_mapping",
    "extra_beutel_rules", "folientyp_mapping", "material_mapping",
    "number_sequences", "parcel_shipping", "print_cost_defaults",
    "unit_settings", "weight_calculation", "datev",
}

#: Belegnummern-Praefix: Grossbuchstaben und Ziffern, hoechstens sechs.
#: Bewusst eng, denn das Praefix wandert in den Dateinamen des erzeugten PDFs
#: (`pdf_service.generate_pdf`) - mit `../` liesse sich sonst ausserhalb des
#: Zielordners schreiben (AUDIT.md #28).
_PREFIX = re.compile(r"^[A-Z][A-Z0-9]{0,5}$")


def _pruefe_nummernkreise(sequenzen) -> None:
    if sequenzen is None:
        return
    if not isinstance(sequenzen, dict):
        raise HTTPException(status_code=422, detail="number_sequences muss ein Objekt sein")
    for beleg, eintrag in sequenzen.items():
        if not isinstance(eintrag, dict):
            raise HTTPException(status_code=422, detail=f"number_sequences.{beleg} muss ein Objekt sein")
        praefix = eintrag.get("prefix")
        if praefix is None:
            continue
        if not isinstance(praefix, str) or not _PREFIX.match(praefix):
            raise HTTPException(
                status_code=422,
                detail=(f"Ungueltiges Praefix '{praefix}' fuer {beleg}: erlaubt sind "
                        "ein bis sechs Grossbuchstaben oder Ziffern."),
            )


def _pruefe_gewichtsformeln(block) -> None:
    """Die Gewichtsformel ist Eingabe, kein Code (AUDIT.md #29).

    Sie wird spaeter bei **jeder** Angebots- und Anfrageposition ausgewertet.
    Eine kaputte Formel faellt dort nur als „kein Gewicht" auf; eine
    boesartige (`breite**9**9**9`) beschaeftigt den einzigen uvicorn-Worker.
    Deshalb wird sie hier einmal mit Dummy-Werten probegerechnet - was hier
    durchkommt, kann dort nichts mehr anrichten.
    """
    if block is None:
        return
    if not isinstance(block, dict):
        raise HTTPException(status_code=422, detail="weight_calculation muss ein Objekt sein")

    from utils.weight import MAX_FORMEL_LAENGE, pruefe_formel

    #: Werte, mit denen sich jede uebliche Flaechenformel rechnen laesst.
    probe = {"width": 100.0, "length": 200.0, "bottom_fold": 40.0,
             "bottom_width": 40.0, "side_pocket": 20.0, "header_size": 30.0,
             "folds": 2.0, "flap": 10.0, "material_thickness": 80.0}

    for nr, eintrag in enumerate(block.get("formulas") or [], 1):
        if not isinstance(eintrag, dict):
            raise HTTPException(status_code=422,
                                detail=f"weight_calculation.formulas[{nr}] muss ein Objekt sein")
        formel = eintrag.get("formula")
        if formel is None or formel == "":
            continue
        if not isinstance(formel, str):
            raise HTTPException(status_code=422,
                                detail=f"Formel {nr}: muss Text sein")
        if len(formel) > MAX_FORMEL_LAENGE:
            raise HTTPException(
                status_code=422,
                detail=f"Formel {nr}: hoechstens {MAX_FORMEL_LAENGE} Zeichen")
        try:
            pruefe_formel(formel, probe)
        except Exception as fehler:      # pragma: no cover - _parse_formula faengt selbst
            raise HTTPException(
                status_code=422,
                detail=f"Formel {nr} laesst sich nicht auswerten: {fehler}") from fehler


@router.put("/settings/business-rules")
async def update_business_rules(rules: dict, current_user: User = Depends(require_admin)):
    """Geschaeftsregeln aendern - **nur Admins** (AUDIT.md #11).

    Hier haengen Nummernkreise, DATEV-Konten samt Berater- und
    Mandantennummer, Materialdichten und die Gewichtsformel. Bis 2026-09-09
    durfte das jeder angemeldete Mitarbeiter aendern, und der Rumpf ging als
    rohes `dict` per `$set` in die Datenbank.
    """
    from .helpers import invalidate_number_sequence_cache
    db = get_db()

    unbekannt = set(rules) - BUSINESS_RULE_BLOCKS - {"_id"}
    if unbekannt:
        raise HTTPException(
            status_code=422,
            detail=f"Unbekannte Bloecke in den Geschaeftsregeln: {sorted(unbekannt)}",
        )
    _pruefe_nummernkreise(rules.get("number_sequences"))
    _pruefe_gewichtsformeln(rules.get("weight_calculation"))
    rules = {k: v for k, v in rules.items() if k in BUSINESS_RULE_BLOCKS}

    existing = await db.business_rules.find_one()
    if existing:
        await db.business_rules.update_one({"_id": existing["_id"]}, {"$set": rules})
    else:
        await db.business_rules.insert_one(rules)

    invalidate_number_sequence_cache()
    return {"success": True, "message": "Business rules updated"}


@router.get("/settings/number-sequences/defaults")
async def get_number_sequence_defaults(current_user: User = Depends(get_current_user)):
    """Get default number sequence configuration with labels"""
    from .helpers import _DEFAULT_NUMBER_SEQUENCES
    return _DEFAULT_NUMBER_SEQUENCES



def apply_cliche_cost_rounding(amount, rules: dict) -> float:
    """Apply cliche cost rounding rules to an amount"""
    if not rules or not rules.get("enabled", False):
        return amount
    
    try:
        amount = float(amount)
    except (ValueError, TypeError):
        return amount
    
    ranges = rules.get("ranges", [])
    for r in ranges:
        try:
            range_from = float(r["from"])
            range_to = float(r["to"])
            if range_from <= amount <= range_to:
                return float(r["round_to"])
        except (ValueError, TypeError, KeyError):
            continue
    
    # If no range matches, return original
    return amount


# ============================================================================
# DATABASE RESET
# ============================================================================

# Collections, deren Unique-Indizes gegen das aktuelle Datenmodell geprüft werden.
# Hintergrund: Liegt ein Unique-Index auf einem Feld, das es im Modell nicht (mehr)
# gibt, steht in jedem Dokument dort `null` – und `null` ist unter einem
# Unique-Index nur EINMAL erlaubt. In der Collection kann dann nur ein einziger
# Datensatz existieren. Genau das ist historisch mit `articles.sku` passiert
# (siehe mongodb/init/init-business-central.js).
INDEX_CHECKED_COLLECTIONS = {
    "articles": Article,
    "customers": Customer,
    "suppliers": Supplier,
}


async def find_broken_unique_indexes(db) -> List[str]:
    """Findet Unique-Indizes auf Feldern, die im Pydantic-Modell nicht existieren."""
    problems = []

    for collection_name, model in INDEX_CHECKED_COLLECTIONS.items():
        try:
            index_info = await db[collection_name].index_information()
        except Exception:
            continue

        known_fields = set(getattr(model, "model_fields", None) or model.__fields__)

        for index_name, info in index_info.items():
            # sparse- und partial-Indizes lassen mehrere Dokumente ohne das Feld zu
            if not info.get("unique") or info.get("sparse") or "partialFilterExpression" in info:
                continue

            unknown = [
                key for key, _direction in info.get("key", [])
                if key != "_id" and key not in known_fields
            ]
            if unknown:
                problems.append(
                    f"{collection_name}: Index '{index_name}' ist unique auf "
                    f"'{', '.join(unknown)}' – dieses Feld gibt es im Datenmodell nicht"
                )

    return problems


@router.post("/settings/reset-database")
async def reset_database(confirmation: dict, current_user: User = Depends(get_current_user)):
    """Reset all business data. Keeps settings, users, templates. Optional seed data."""
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Admin access required")
    
    bestaetigung = confirmation.get("confirm")
    if bestaetigung not in (BESTAETIGUNG, BESTAETIGUNG_MIT_BELEGEN):
        raise HTTPException(status_code=400, detail="Confirmation required: send {\"confirm\": \"RESET\"}")
    
    modus = seed_modus(confirmation)
    seed_data = modus != "none"

    db = get_db()

    # Gebuchte Belege schuetzen (AUDIT.md #18). **Vor** allem anderen, damit
    # nichts geloescht ist, wenn hier abgebrochen wird.
    #
    # Der Reset ist als Aufraeumknopf fuer einen Demo- oder Entwicklungsstand
    # gedacht. Auf einem System mit echter Buchhaltung loeschte er bisher
    # kommentarlos auch Rechnungen, die beim Kunden liegen, bezahlt sind oder
    # bereits im DATEV-Stapel des Steuerberaters stehen - Belege mit
    # Aufbewahrungspflicht (GoBD, Paragraf 147 AO). Ein Wort mehr zu tippen ist
    # dafuer eine sehr billige Bremse.
    gebucht = await gebuchte_belege(db)
    if gebucht and bestaetigung != BESTAETIGUNG_MIT_BELEGEN:
        aufzaehlung = ", ".join(f"{anzahl} {name}" for name, anzahl in gebucht.items())
        raise HTTPException(
            status_code=409,
            detail=(
                f"Zuruecksetzen abgebrochen - es wurde nichts geloescht. In der "
                f"Datenbank stehen gebuchte Belege: {aufzaehlung}. Sie sind "
                f"aufbewahrungspflichtig und teilweise an DATEV uebergeben. Wer "
                f"sie trotzdem loeschen will, sendet "
                f'{{"confirm": "{BESTAETIGUNG_MIT_BELEGEN}"}}.'
            ),
        )

    # Vorab-Prüfung: Der Reset löscht zuerst und sät danach. Scheitert das Säen an
    # einem kaputten Index, steht die Datenbank halb geleert da und der Benutzer sieht
    # nur einen Fehler. Darum vorher prüfen und abbrechen, BEVOR etwas gelöscht wurde.
    broken_indexes = await find_broken_unique_indexes(db)
    if broken_indexes and seed_data:
        raise HTTPException(
            status_code=409,
            detail=(
                "Reset abgebrochen – es wurde nichts gelöscht. Die Datenbank enthält "
                "Unique-Indizes, die nicht zum Datenmodell passen, deshalb ließen sich "
                "die Beispieldaten nicht anlegen: " + "; ".join(broken_indexes)
            )
        )

    # Demobestand: was `seed_demo` nach dem Leeren ablehnen wuerde und sich
    # schon jetzt pruefen laesst (Passwort, ausfuehrender Admin), lehnt der
    # Reset vorher ab - sonst stuende die Datenbank leer da statt gefuellt.
    if modus == "demo":
        from services.demo_seed import ausfuehrender_admin
        from .auth import passwort_fehler

        gruende = []
        if not await ausfuehrender_admin(db, current_user.id):
            gruende.append("Der ausfuehrende Admin ist unbekannt oder inaktiv")
        demo_passwort = os.environ.get("DEMO_PASSWORD") or None
        if demo_passwort is not None and passwort_fehler(demo_passwort):
            gruende.append("DEMO_PASSWORD taugt nicht: " + passwort_fehler(demo_passwort))
        if gruende:
            raise HTTPException(
                status_code=409,
                detail="Reset abgebrochen – es wurde nichts gelöscht. " + "; ".join(gruende))

    # Collections to clear (business data)
    collections_to_clear = [
        "customers", "suppliers", "articles",
        "sales_inquiries", "sales_quotes", "sales_folders",
        "purchase_inquiries", "purchase_orders", "purchase_quotes",
        "running_sheets", "decorated_articles",
        "invoices", "credit_notes", "incoming_invoices",
        "dunning_processes", "dunning_runs", "commissions", "commission_partners",
        "shipments", "packing_lists", "goods_receipts",
        "transport_providers", "transport_calculations",
        "order_confirmations", "production_plan",
        "quote_folders", "order_folders", "purchase_folders", "confirmation_folders",
        "packing_items", "registered_freight", "delivery_notes",
        # `inquiry_translations`: seit 2026-09-25 ohne Endpunkt (die
        # halbfertige Uebersetzung der Verkaufsanfrage ist entfernt). Ein
        # Reset raeumt den Altbestand trotzdem ab.
        "customer_history", "inquiry_translations",
        "sample_articles", "sample_movements",
        # Bis 2026-09-10 blieben diese drei stehen und zeigten danach auf
        # Datensaetze, die es nicht mehr gab (AUDIT.md #18):
        #   `customer_files` - Druckdaten geloeschter Kunden, Base64 im
        #     Dokument, also mit der Sammlung wirklich weg;
        #   `stock_articles` - Lagerware-Stammsaetze zu geloeschten Produkten;
        #   `sent_emails`    - das Versandprotokoll samt Kundenadressen zu
        #     Belegen, die es nicht mehr gibt (AUDIT.md #7).
        "customer_files", "stock_articles", "sent_emails",
        # Gemerkte Kunden-Artikelnummern (seit 2026-11-11) - ohne Kunden und
        # Produkte zeigten sie ins Leere.
        "customer_article_numbers",
        # Die Marke der Demodaten (`services/demo_seed`) gehoert zu den
        # Geschaeftsdaten, die sie beschreibt - nach dem Reset ist die
        # Datenbank wieder leer und darf neu geseedet werden.
        "demo_seed",
    ]
    
    # Collections to KEEP: users, company_settings, product_settings, 
    # business_rules, note_templates, email_attachments, mail_signaturen
    # (die Mail-Signaturen sind Firmenangaben wie die Firmendaten)
    
    deleted = {}
    nicht_geleert = {}
    for collection_name in collections_to_clear:
        try:
            result = await db[collection_name].delete_many({})
            if result.deleted_count > 0:
                deleted[collection_name] = result.deleted_count
        except Exception as exc:
            # Vorher: `pass`. Der Reset meldete Erfolg, obwohl eine Sammlung
            # stehen blieb (AUDIT.md #33) - und darauf haengt seit #47 die
            # Entscheidung, ob die Belegzaehler zurueckgesetzt werden duerfen.
            logger.warning("Sammlung %s liess sich nicht leeren: %s", collection_name, exc)
            nicht_geleert[collection_name] = str(exc)[:200]
    
    # Belegzaehler zuruecksetzen (AUDIT.md #47).
    #
    # Hier stand `db.counters` - eine Sammlung, die es gar nicht gibt. Die
    # Nummernvergabe benutzt `number_counters` (CLAUDE.md 5.3), und die blieb
    # stehen: nach einem Reset lief die Zaehlung dort weiter, wo sie aufgehoert
    # hatte, waehrend der Kommentar "start fresh" das Gegenteil behauptete.
    #
    # Zurueckgesetzt wird nur, wenn die Belege wirklich weg sind - sonst
    # bekaemen die verbliebenen und die neuen Belege dieselben Nummern. Die
    # Erstbefuellung (`_max_suffix`) richtet den Zaehler ohnehin am hoechsten
    # vorhandenen Beleg aus.
    zaehler_zurueckgesetzt = False
    if (all(collection_name in collections_to_clear for collection_name in _BELEGSAMMLUNGEN)
            and not any(name in nicht_geleert for name in _BELEGSAMMLUNGEN)):
        await db.number_counters.delete_many({})
        zaehler_zurueckgesetzt = True
    
    if not seed_data:
        message = f"{sum(deleted.values())} Datensätze gelöscht (ohne Beispieldaten)"
        message += (", Belegnummern beginnen wieder bei 1"
                    if zaehler_zurueckgesetzt else ", Belegnummern laufen weiter")
        if broken_indexes:
            # Ohne Beispieldaten blockiert der kaputte Index den Reset nicht, für die
            # weitere Arbeit ist er trotzdem ein Problem – also zumindest melden.
            message += (
                ". Achtung: " + "; ".join(broken_indexes)
                + ". Solange diese Indizes bestehen, kann pro Collection nur ein "
                  "einziger Datensatz angelegt werden."
            )
        return {
            "success": not nicht_geleert,
            "message": message,
            "details": deleted,
            "not_cleared": nicht_geleert,
        }

    if modus == "demo":
        demo = await _demo_anlegen(db, current_user, sum(deleted.values()))
        return {
            "success": not nicht_geleert,
            "message": demo["message"],
            "details": deleted,
            "not_cleared": nicht_geleert,
            "demo": demo["demo"],
        }

    # Seed data
    import uuid as uuid_module
    now = datetime.now(timezone.utc).isoformat()
    # Kunden und Lieferanten mit einem Datum, nicht als Text (seit 2026-11-24,
    # CLAUDE.md 5.10): die Listen sortieren in MongoDB nach `created_at`.
    jetzt = datetime.now(timezone.utc)
    
    def mkcontact(fn, ln, func, email, phone):
        return {"id": str(uuid_module.uuid4()), "first_name": fn, "last_name": ln, "function": func, "email": email, "phone": phone, "is_primary": True}
    
    def mkaddr(street, city, plz, country):
        return {"id": str(uuid_module.uuid4()), "address_type": "billing", "street": street, "city": city, "postal_code": plz, "country": country}
    
    customers = [
        {"id": str(uuid_module.uuid4()), "customer_number": "K-00001", "company": "Müller Verpackungen GmbH", "first_name": "Thomas", "last_name": "Müller",
         "billing_address": mkaddr("Industriestr. 42", "München", "80331", "Deutschland"),
         "delivery_addresses": [{"id": str(uuid_module.uuid4()), "address_type": "delivery", "street": "Lagerweg 5", "city": "München", "postal_code": "80333", "country": "Deutschland"}],
         "email_order_confirmation": "t.mueller@mueller-verpackungen.de", "email_invoices": "buchhaltung@mueller-verpackungen.de",
         "contacts": [mkcontact("Thomas", "Müller", "managing_director", "t.mueller@mueller-verpackungen.de", "+49 89 123456")],
         "payment_terms": "net_30", "payment_method": "bank_transfer", "vat_id": "DE123456789", "language": "de",
         "has_loading_dock": True, "pallet_type": "euro_pallet", "neutral_labels": False, "is_vat_free": False,
         "notes": "Stammkunde seit 2020", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "customer_number": "K-00002", "company": "Van den Berg Packaging BV", "first_name": "Jan", "last_name": "van den Berg",
         "billing_address": mkaddr("Keizersgracht 112", "Amsterdam", "1015 AA", "Niederlande"),
         "delivery_addresses": [], "email_order_confirmation": "j.vandenberg@vdb-packaging.nl", "email_invoices": "invoices@vdb-packaging.nl",
         "contacts": [mkcontact("Jan", "van den Berg", "buyer", "j.vandenberg@vdb-packaging.nl", "+31 20 555 1234")],
         "payment_terms": "net_14", "payment_method": "bank_transfer", "vat_id": "NL987654321B01", "language": "de",
         "has_loading_dock": True, "pallet_type": "euro_pallet", "neutral_labels": True, "is_vat_free": False,
         "notes": "Internationaler Kunde", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "customer_number": "K-00003", "company": "Oezdemir Plastik A.S.", "first_name": "Ahmet", "last_name": "Özdemir",
         "billing_address": mkaddr("Sanayi Cad. 45", "Istanbul", "34100", "Türkei"),
         "delivery_addresses": [], "email_order_confirmation": "ahmet@oezdemir-plastik.com.tr", "email_invoices": "muhasebe@oezdemir-plastik.com.tr",
         "contacts": [mkcontact("Ahmet", "Özdemir", "managing_director", "ahmet@oezdemir-plastik.com.tr", "+90 212 555 6789")],
         "payment_terms": "immediate", "payment_method": "bank_transfer", "vat_id": "TR1234567890", "language": "tr",
         "has_loading_dock": False, "pallet_type": "euro_pallet", "neutral_labels": False, "is_vat_free": True,
         "notes": "Export-Kunde Türkei", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "customer_number": "K-00004", "company": "Schmidt und Soehne KG", "first_name": "Klaus", "last_name": "Schmidt",
         "billing_address": mkaddr("Hauptstr. 78", "Hamburg", "20095", "Deutschland"),
         "delivery_addresses": [{"id": str(uuid_module.uuid4()), "address_type": "delivery", "street": "Hafenstr. 3", "city": "Hamburg", "postal_code": "20457", "country": "Deutschland"}],
         "email_order_confirmation": "k.schmidt@schmidt-soehne.de", "email_invoices": "rechnung@schmidt-soehne.de",
         "contacts": [mkcontact("Klaus", "Schmidt", "buyer", "k.schmidt@schmidt-soehne.de", "+49 40 987654"), mkcontact("Lisa", "Weber", "accounting", "l.weber@schmidt-soehne.de", "+49 40 987655")],
         "payment_terms": "net_60", "payment_method": "bank_transfer", "vat_id": "DE987654321", "language": "de",
         "has_loading_dock": True, "pallet_type": "disposable_pallet", "neutral_labels": False, "is_vat_free": False,
         "notes": "Großkunde", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "customer_number": "K-00005", "company": "Weber Lebensmittel AG", "first_name": "Anna", "last_name": "Weber",
         "billing_address": mkaddr("Rue de la Paix 25", "Paris", "75002", "Frankreich"),
         "delivery_addresses": [], "email_order_confirmation": "a.weber@weber-food.fr", "email_invoices": "comptabilite@weber-food.fr",
         "contacts": [mkcontact("Anna", "Weber", "buyer", "a.weber@weber-food.fr", "+33 1 42 68 5300")],
         "payment_terms": "net_30", "payment_method": "bank_transfer", "vat_id": "FR12345678901", "language": "de",
         "has_loading_dock": False, "pallet_type": "euro_pallet", "neutral_labels": True, "is_vat_free": False,
         "notes": "Lebensmittelbranche", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
    ]
    
    suppliers_seed = [
        {"id": str(uuid_module.uuid4()), "supplier_number": "L-00001", "name": "Folienfabrik Rhein GmbH",
         "supplier_address": mkaddr("Rheinuferstr. 12", "Düsseldorf", "40213", "Deutschland"),
         "email_inquiries": "anfrage@folien-rhein.de", "email_orders": "bestellung@folien-rhein.de", "email_print_data": "druck@folien-rhein.de",
         "contacts": [], "payment_terms": "net_30", "payment_method": "bank_transfer", "language": "de", "is_vat_free": False,
         "delivery_time_min": 2, "delivery_time_max": 3, "fob_to_dap": False, "notes": "LDPE/HDPE Spezialist", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "supplier_number": "L-00002", "name": "EuroPack Solutions",
         "supplier_address": mkaddr("Europastr. 88", "Wien", "1010", "Österreich"),
         "email_inquiries": "sales@europack-solutions.at", "email_orders": "orders@europack-solutions.at", "email_print_data": "print@europack-solutions.at",
         "contacts": [], "payment_terms": "net_30", "payment_method": "bank_transfer", "language": "de", "is_vat_free": False,
         "delivery_time_min": 2, "delivery_time_max": 4, "fob_to_dap": False, "notes": "Headerbeutel Spezialist", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "supplier_number": "L-00003", "name": "Nordic Packaging AB",
         "supplier_address": mkaddr("Storgatan 15", "Stockholm", "111 29", "Schweden"),
         "email_inquiries": "info@nordic-packaging.se", "email_orders": "order@nordic-packaging.se", "email_print_data": None,
         "contacts": [], "payment_terms": "net_14", "payment_method": "bank_transfer", "language": "en", "is_vat_free": True,
         "delivery_time_min": 1, "delivery_time_max": 2, "fob_to_dap": True, "notes": "FOB-Preise", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "supplier_number": "L-00004", "name": "Plastik Teknik Ltd.",
         "supplier_address": mkaddr("Organize Sanayi 3. Cadde", "Istanbul", "34956", "Türkei"),
         "email_inquiries": "satis@plastik-teknik.com.tr", "email_orders": "siparis@plastik-teknik.com.tr", "email_print_data": "baski@plastik-teknik.com.tr",
         "contacts": [], "payment_terms": "immediate", "payment_method": "bank_transfer", "language": "tr", "is_vat_free": True,
         "delivery_time_min": 3, "delivery_time_max": 5, "fob_to_dap": True, "notes": "Günstig, FOB Istanbul", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
        {"id": str(uuid_module.uuid4()), "supplier_number": "L-00005", "name": "PackPro Italia S.r.l.",
         "supplier_address": mkaddr("Via Industria 22", "Milano", "20100", "Italien"),
         "email_inquiries": "vendite@packpro-italia.it", "email_orders": "ordini@packpro-italia.it", "email_print_data": None,
         "contacts": [], "payment_terms": "net_30", "payment_method": "bank_transfer", "language": "de", "is_vat_free": False,
         "delivery_time_min": 2, "delivery_time_max": 3, "fob_to_dap": False, "notes": "OPP/CPP Folien", "is_active": True, "created_at": jetzt, "updated_at": jetzt},
    ]
    
    # 5 diverse Folien-Artikel
    articles_seed = [
        {"id": str(uuid_module.uuid4()), "name": "Headerbeutel",
         "translations": {"en": {"name": "Header Bag"}, "tr": {"name": "Baslik Poset"}, "fr": {"name": "Sachet à en-tête"}, "es": {"name": "Bolsa con cabecera"}},
         "has_material": True, "has_printing": True, "has_header": True,
         "variants": [{"id": str(uuid_module.uuid4()), "name": "1234501", "article_number_7": "1234501",
            "material": "hdpe", "material_thickness": 78,
            "print_sides": "two_sided", "color_count": "2",
            "width": 89, "length": 67, "header_size": 34, "weight_per_1000": 100}],
         "is_active": True, "created_at": now, "updated_at": now},
        {"id": str(uuid_module.uuid4()), "name": "Flachbeutel",
         "translations": {"en": {"name": "Flat Bag"}, "tr": {"name": "Duz Poset"}, "fr": {"name": "Sachet plat"}, "es": {"name": "Bolsa plana"}},
         "has_material": True, "has_printing": True,
         "variants": [{"id": str(uuid_module.uuid4()), "name": "2345602", "article_number_7": "2345602",
            "material": "ldpe", "material_thickness": 50,
            "print_sides": "one_sided", "color_count": "4",
            "width": 200, "length": 300, "weight_per_1000": 500}],
         "is_active": True, "created_at": now, "updated_at": now},
        {"id": str(uuid_module.uuid4()), "name": "Druckverschlussbeutel",
         "translations": {"en": {"name": "Zipper Bag"}, "tr": {"name": "Fermuar Poset"}, "fr": {"name": "Sachet zip"}, "es": {"name": "Bolsa con cierre"}},
         "has_material": True, "has_printing": True,
         "variants": [{"id": str(uuid_module.uuid4()), "name": "3456703", "article_number_7": "3456703",
            "material": "ldpe", "material_thickness": 60,
            "print_sides": "one_sided", "color_count": "1",
            "width": 120, "length": 170, "weight_per_1000": 200}],
         "is_active": True, "created_at": now, "updated_at": now},
        {"id": str(uuid_module.uuid4()), "name": "Seitenfaltenbeutel",
         "translations": {"en": {"name": "Side Gusset Bag"}, "tr": {"name": "Yan Kivrimli Poset"}, "fr": {"name": "Sachet à soufflets"}, "es": {"name": "Bolsa con fuelle lateral"}},
         "has_material": True, "has_printing": True,
         "has_bottom_fold": True, "has_side_pocket": True,
         "variants": [{"id": str(uuid_module.uuid4()), "name": "4567804", "article_number_7": "4567804",
            "material": "paper", "material_thickness": 90,
            "print_sides": "two_sided", "color_count": "6",
            "width": 250, "length": 400, "bottom_fold": 80, "side_pocket": 50, "weight_per_1000": 1500}],
         "is_active": True, "created_at": now, "updated_at": now},
        {"id": str(uuid_module.uuid4()), "name": "Banderole",
         "translations": {"en": {"name": "Banderole"}, "tr": {"name": "Banderol"}, "fr": {"name": "Banderole"}, "es": {"name": "Faja"}},
         "has_material": True, "has_printing": True,
         "variants": [{"id": str(uuid_module.uuid4()), "name": "5678905", "article_number_7": "5678905",
            "material": "pp", "material_thickness": 30,
            "print_sides": "two_sided", "color_count": "4",
            "width": 50, "length": 250, "weight_per_1000": 80}],
         "is_active": True, "created_at": now, "updated_at": now},
    ]
    
    # Seed product_settings with material types (density + translations)
    material_types_seed = [
        {"value": "ldpe", "label": "LDPE", "translations": {"en": "LDPE", "tr": "LDPE"}, "density": 0.92, "is_active": True, "created_at": now},
        {"value": "hdpe", "label": "HDPE", "translations": {"en": "HDPE", "tr": "HDPE"}, "density": 0.95, "is_active": True, "created_at": now},
        {"value": "pp", "label": "PP", "translations": {"en": "PP", "tr": "PP"}, "density": 0.91, "is_active": True, "created_at": now},
        {"value": "opp", "label": "OPP", "translations": {"en": "OPP", "tr": "OPP"}, "density": 0.91, "is_active": True, "created_at": now},
        {"value": "cpp", "label": "CPP", "translations": {"en": "CPP", "tr": "CPP"}, "density": 0.91, "is_active": True, "created_at": now},
        {"value": "pet", "label": "PET", "translations": {"en": "PET", "tr": "PET"}, "density": 1.38, "is_active": True, "created_at": now},
        {"value": "paper", "label": "Papier", "translations": {"en": "Paper", "tr": "Kagit"}, "density": 1.0, "is_active": True, "created_at": now},
        {"value": "cardboard", "label": "Karton", "translations": {"en": "Cardboard", "tr": "Karton"}, "density": 0.7, "is_active": True, "created_at": now},
        {"value": "biodegradable", "label": "Biokunststoff (PLA)", "translations": {"en": "Biodegradable (PLA)", "tr": "Biyoplastik (PLA)"}, "density": 1.25, "is_active": True, "created_at": now},
        {"value": "recycled", "label": "Recycling-PE", "translations": {"en": "Recycled PE", "tr": "Geri Donusum PE"}, "density": 0.94, "is_active": True, "created_at": now},
    ]
    
    # Ab hier wird geschrieben. Das Löschen ist bereits passiert und lässt sich nicht
    # zurückdrehen (ein echter atomarer Reset bräuchte Transaktionen und damit ein
    # Replica Set). Deshalb wenigstens den echten Fehler durchreichen, statt eine
    # unbehandelte Exception als nacktes "Internal Server Error" enden zu lassen.
    try:
        # Seed or update product_settings with material types
        existing_ps = await db.product_settings.find_one()
        if existing_ps:
            await db.product_settings.update_one(
                {"id": existing_ps["id"]},
                {"$set": {"material_types": material_types_seed, "updated_at": now}}
            )
        else:
            ps_id = str(uuid_module.uuid4())
            await db.product_settings.insert_one({
                "id": ps_id,
                "material_types": material_types_seed,
                "print_sides_options": [],
                "color_count_options": [],
                "updated_at": now
            })

        if customers:
            await db.customers.insert_many(customers)
        if suppliers_seed:
            await db.suppliers.insert_many(suppliers_seed)
        if articles_seed:
            await db.articles.insert_many(articles_seed)
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=(
                f"Die Geschäftsdaten wurden gelöscht ({sum(deleted.values())} Datensätze), "
                f"aber das Anlegen der Beispieldaten ist fehlgeschlagen: {exc}. "
                "Die Datenbank ist jetzt in einem unvollständigen Zustand."
            )
        ) from exc


    return {
        "success": True,
        "message": f"{sum(deleted.values())} Datensätze gelöscht, 5 Kunden, 5 Lieferanten, 5 Artikel und {len(material_types_seed)} Material-Typen als Beispieldaten erstellt",
        "details": deleted
    }

