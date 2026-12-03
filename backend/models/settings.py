"""
Settings Models für das ERP-System
"""
import base64
import binascii
import re

from pydantic import BaseModel, Field, EmailStr, field_validator, model_validator
from typing import List, Optional, Dict
from datetime import datetime, timezone
import uuid


class ProductPropertyOption(BaseModel):
    """Einzelne Option für eine Produkteigenschaft"""
    value: str
    label: str
    translations: Dict[str, str] = {}
    density: Optional[float] = None  # Materialdichte (g/cm³) - nur für material_types
    # Klischee-Faktor - nur für color_count_options: Klischees fallen je Farbe an,
    # der Betrag am Beleg wird damit multipliziert. Fehlt der Wert, gilt 1.
    cliche_multiplier: Optional[int] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProductSettings(BaseModel):
    """Einstellungen für Produkteigenschaften.

    Nur noch drei globale Listen werden hier zentral verwaltet. Alle weiteren
    Produkt-Attribute (Bündelung, Verpackung, Inlay, Druckmotive, Stanzung, …)
    werden dynamisch über Product-Templates (Formular-Builder) gepflegt.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    material_types: List[ProductPropertyOption] = []
    material_look_options: List[ProductPropertyOption] = []
    print_sides_options: List[ProductPropertyOption] = []
    color_count_options: List[ProductPropertyOption] = []
    print_motif_options: List[ProductPropertyOption] = []

    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CompanySettings(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Grunddaten
    company_name: str
    legal_form: Optional[str] = None
    #: Markenname fuer die Rechnungs-Mail ("Bestellung bei ..."), leer: der
    #: Firmenname (CLAUDE.md 5.9c). Nicht im Impressum.
    brand_name: Optional[str] = None
    
    # Adresse
    street: str
    postal_code: str
    city: str
    country: str = "Deutschland"
    
    # Kontaktdaten
    phone: Optional[str] = None
    fax: Optional[str] = None
    email: Optional[EmailStr] = None
    #: Adresse fuer Rechnungsrueckfragen in der Rechnungs-Mail, leer: `email`
    #: (CLAUDE.md 5.9c). Nicht im Impressum.
    invoice_email: Optional[EmailStr] = None
    website: Optional[str] = None
    #: Adresse der AGB fuer den Brieftext des Angebots-PDFs ("gemaess unserer
    #: AGB's (siehe ...)", CLAUDE.md 5.5i). Nicht im Impressum.
    terms_url: Optional[str] = None
    
    # Geschäftsführung
    managing_director: Optional[str] = None
    
    # Steuerdaten
    tax_number: Optional[str] = None
    vat_id: Optional[str] = None
    tax_office: Optional[str] = None
    
    # Bankverbindung
    bank_name: Optional[str] = None
    iban: Optional[str] = None
    bic: Optional[str] = None
    
    # Handelsregister
    commercial_register: Optional[str] = None
    commercial_register_number: Optional[str] = None
    
    # Logo
    logo_url: Optional[str] = None
    logo_data: Optional[str] = None  # Base64 encoded logo image

    #: Mailserver fuer den Versand ueber das eigene Postfach der Mitarbeiter
    #: (CLAUDE.md 5.9a): Hostname und Port (465 = SSL/TLS, 587 = STARTTLS).
    #: Legt der Admin einmal fest; leer = Funktion aus. Nicht im Impressum.
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    
    # System-Felder
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


#: Erlaubte SMTP-Ports: 465 (SSL/TLS direkt) und 587 (STARTTLS). Port 25
#: (unverschluesselt) und alles andere nicht - das Passwort ginge sonst im
#: Klartext durchs Netz oder an einen unbekannten Dienst.
SMTP_PORTS = (465, 587)
SMTP_PORT_VORGABE = 587

#: Ein Hostname: Labels aus Buchstaben, Ziffern und Bindestrich, durch Punkte
#: getrennt. Kein Schema, kein Pfad, kein Port, kein Leerzeichen.
_SMTP_HOST = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
                        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*\.?$")


def pruefe_smtp_host(wert) -> Optional[str]:
    """Den Mailserver als Hostnamen pruefen; leer heisst keiner."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError("Mailserver muss ein Hostname sein")
    wert = wert.strip()
    if not wert:
        return None
    if not _SMTP_HOST.match(wert):
        raise ValueError("Mailserver: nur ein Hostname wie smtp.firma.de - ohne "
                         "Schema (smtp://), Pfad, Port oder Leerzeichen")
    return wert.rstrip(".").lower()


#: Hoechstgroesse des Firmenlogos - dieselbe wie im Formular
#: (`company-settings/useCompanySettings.MAX_LOGO_SIZE`), bisher nur dort.
MAX_LOGO_BYTES = 2 * 1024 * 1024

#: Bildtyp -> Pruefung der ersten Bytes. Das Formular nimmt `image/*`; im
#: Bestand liegen auch AVIF-Logos. Der Inhalt muss zum Typ passen - das Logo
#: wird bei **jedem** PDF von Pillow bzw. WeasyPrint gelesen (AUDIT.md #52).
_LOGO_SIGNATUREN = {
    "png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    "jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "jpg": lambda b: b.startswith(b"\xff\xd8\xff"),
    "gif": lambda b: b[:6] in (b"GIF87a", b"GIF89a"),
    "webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
    "bmp": lambda b: b.startswith(b"BM"),
    "tiff": lambda b: b[:4] in (b"II*\x00", b"MM\x00*"),
    "avif": lambda b: b[4:8] == b"ftyp" and b[8:12] in (b"avif", b"avis"),
    "svg+xml": lambda b: b"<svg" in b[:4096].lower(),
}
_LOGO_DATA_URL = re.compile(r"data:image/([a-z+]+);base64,([A-Za-z0-9+/=\s]*)", re.S)
_LOGO_URL = re.compile(r"https?://[^\s\"'<>`]+")


def pruefe_logo_data(wert: Optional[str]) -> Optional[str]:
    """Das Firmenlogo als Data-URL pruefen (AUDIT.md #111).

    Vorher nahm der Server jeden Text: kein Groessen-, kein Formatlimit, das
    2-MB-Limit gab es nur im Browser. Der Wert steht unescaped im `src="…"`
    des PDF-Kopfs (`pdf_service`), und das Bild liest Pillow bei jedem Beleg.
    """
    if not wert:
        return wert
    treffer = _LOGO_DATA_URL.fullmatch(wert.strip())
    if not treffer or treffer.group(1) not in _LOGO_SIGNATUREN:
        raise ValueError("Logo muss ein Bild als data:image/…;base64 sein")
    daten = re.sub(r"\s", "", treffer.group(2))
    if len(daten) > (MAX_LOGO_BYTES + 2) // 3 * 4 + 4:
        raise ValueError("Logo ist groesser als 2 MB")
    try:
        roh = base64.b64decode(daten, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Logo: ungueltige Base64-Daten")
    if len(roh) > MAX_LOGO_BYTES:
        raise ValueError("Logo ist groesser als 2 MB")
    if not _LOGO_SIGNATUREN[treffer.group(1)](roh):
        raise ValueError(f"Logo ist kein {treffer.group(1).upper()}-Bild")
    return f"data:image/{treffer.group(1)};base64,{daten}"


def pruefe_logo_url(wert: Optional[str]) -> Optional[str]:
    """Nur eine http(s)-Adresse ohne Anfuehrungszeichen - der Wert steht
    ebenso unescaped im `src="…"` des PDF-Kopfs. Geladen wird sie dort ohnehin
    nicht (`pdf_security.restricted_url_fetcher` laesst nur `data:` zu)."""
    if not wert or not wert.strip():
        return wert
    if not _LOGO_URL.fullmatch(wert.strip()):
        raise ValueError("Logo-Adresse muss mit http:// oder https:// beginnen")
    return wert.strip()


#: Hoechstgroesse eines Logos in einer Mail-Signatur (CLAUDE.md 5.9c,
#: „Mail-Signaturen“) - es geht mit **jeder** Mail als Inline-Anhang hinaus.
MAX_SIGNATUR_LOGO_BYTES = 500 * 1024

#: Nur, was Mailprogramme zuverlaessig anzeigen: kein SVG, kein WebP.
SIGNATUR_LOGO_TYPEN = {"png": "png", "jpeg": "jpeg", "jpg": "jpeg", "gif": "gif"}


def pruefe_signatur_logo(wert: Optional[str]) -> Optional[str]:
    """Das Logo einer Mail-Signatur als Data-URL pruefen.

    Strenger als :func:`pruefe_logo_data`: nur PNG, JPEG oder GIF, hoechstens
    `MAX_SIGNATUR_LOGO_BYTES`, und die ersten Bytes muessen zum Typ passen.
    Leer -> ``None``. Liefert die bereinigte Data-URL (``jpg`` als ``jpeg``).
    """
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError("Logo muss ein Bild als data:image/…;base64 sein")
    if not wert.strip():
        return None
    treffer = _LOGO_DATA_URL.fullmatch(wert.strip())
    if not treffer:
        raise ValueError("Logo muss ein Bild als data:image/…;base64 sein")
    typ = SIGNATUR_LOGO_TYPEN.get(treffer.group(1))
    if not typ:
        raise ValueError("Logo: nur PNG, JPEG oder GIF – andere Formate zeigen "
                         "viele Mailprogramme nicht an")
    daten = re.sub(r"\s", "", treffer.group(2))
    if len(daten) > (MAX_SIGNATUR_LOGO_BYTES + 2) // 3 * 4 + 4:
        raise ValueError("Logo ist größer als 500 KB")
    try:
        roh = base64.b64decode(daten, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("Logo: ungültige Base64-Daten")
    if len(roh) > MAX_SIGNATUR_LOGO_BYTES:
        raise ValueError("Logo ist größer als 500 KB")
    if not roh or not _LOGO_SIGNATUREN[typ](roh):
        raise ValueError(f"Logo ist kein {typ.upper()}-Bild")
    return f"data:image/{typ};base64,{daten}"


#: Hoechstlaenge der AGB-Adresse.
MAX_AGB_ADRESSE = 200

#: http(s)-Adresse oder nackte Domain, jeweils mit optionalem Pfad: ein Host
#: mit Punkt und Endung, danach nichts, was aus Text oder Attribut ausbricht.
_AGB_ADRESSE = re.compile(
    r"(?:https?://)?[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}(?::\d{1,5})?(?:[/?#][^\s\"'<>`]*)?")


def pruefe_agb_adresse(wert):
    """Die AGB-Adresse (``terms_url``): Text, hoechstens `MAX_AGB_ADRESSE`
    Zeichen, außen bereinigt, leer -> ``None``; ``https://firma.de/agb`` oder
    ``www.firma.de/agb.html``. Sie steht im Brieftext des Angebots-PDFs
    (CLAUDE.md 5.5i), dort escaped."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError("AGB-Adresse muss Text sein")
    wert = wert.strip()
    if not wert:
        return None
    if len(wert) > MAX_AGB_ADRESSE:
        raise ValueError(f"AGB-Adresse darf hoechstens {MAX_AGB_ADRESSE} Zeichen haben")
    if not _AGB_ADRESSE.fullmatch(wert):
        raise ValueError("AGB-Adresse: eine Web-Adresse wie www.firma.de/agb.html "
                         "oder https://firma.de/agb")
    return wert


class MailServerEingabe(BaseModel):
    """Mailserver fuer das eigene Postfach (CLAUDE.md 5.9a).

    Eigener Rumpf von ``PUT /company-settings/mail-server`` (Einstellungen →
    E-Mail → Mailserver) und Basis von :class:`CompanySettingsCreate`, damit
    beide Wege dieselben Regeln haben: Host ueber :func:`pruefe_smtp_host`,
    ohne Host kein Port, mit Host nur 465 oder 587, Vorgabe 587.
    """
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None

    @field_validator("smtp_host", mode="before")
    @classmethod
    def _smtp_host_pruefen(cls, v):
        return pruefe_smtp_host(v)

    @model_validator(mode="after")
    def _smtp_port_pruefen(self):
        """Ohne Host kein Port; mit Host nur 465 oder 587, Vorgabe 587."""
        if not self.smtp_host:
            self.smtp_port = None
            return self
        if self.smtp_port is None:
            self.smtp_port = SMTP_PORT_VORGABE
        if self.smtp_port not in SMTP_PORTS:
            raise ValueError("Mailserver-Port: nur 465 (SSL/TLS) oder 587 (STARTTLS)")
        return self


class CompanySettingsCreate(MailServerEingabe):
    company_name: str
    legal_form: Optional[str] = None
    brand_name: Optional[str] = None
    street: str
    postal_code: str
    city: str
    country: str = "Deutschland"
    phone: Optional[str] = None
    fax: Optional[str] = None
    email: Optional[EmailStr] = None
    invoice_email: Optional[EmailStr] = None
    website: Optional[str] = None
    terms_url: Optional[str] = None
    managing_director: Optional[str] = None
    tax_number: Optional[str] = None
    vat_id: Optional[str] = None
    tax_office: Optional[str] = None
    bank_name: Optional[str] = None
    iban: Optional[str] = None
    bic: Optional[str] = None
    commercial_register: Optional[str] = None
    commercial_register_number: Optional[str] = None
    logo_url: Optional[str] = None
    logo_data: Optional[str] = None  # Base64 encoded logo image
    # smtp_host/smtp_port erbt das Modell von `MailServerEingabe`. Fehlen
    # beide im Rumpf, bleibt der gespeicherte Wert (`update_company_settings`).

    @field_validator("brand_name", "invoice_email", mode="before")
    @classmethod
    def _leer_heisst_keine_angabe(cls, v):
        """Das Formular schickt ein leeres Feld als ``""`` - fuer die
        Rechnungs-Mail heisst das: Rueckfall auf Firmenname bzw. E-Mail."""
        if isinstance(v, str):
            return v.strip() or None
        return v

    @field_validator("terms_url", mode="before")
    @classmethod
    def _agb_adresse_pruefen(cls, v):
        return pruefe_agb_adresse(v)

    @field_validator("logo_data")
    @classmethod
    def _logo_data_pruefen(cls, v):
        return pruefe_logo_data(v)

    @field_validator("logo_url")
    @classmethod
    def _logo_url_pruefen(cls, v):
        return pruefe_logo_url(v)


# ============================================================================
# NOTE TEMPLATES
# ============================================================================

class NoteTemplate(BaseModel):
    """Vordefinierte Notizen-Vorlagen für Einkaufsbestellungen"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    text: str
    category: str = "general"
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None


class NoteTemplateCreate(BaseModel):
    name: str
    text: str
    category: str = "general"
    sort_order: int = 0


class NoteTemplateUpdate(BaseModel):
    name: Optional[str] = None
    text: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


# ============================================================================
# EMAIL ATTACHMENTS
# ============================================================================

class EmailAttachment(BaseModel):
    """Feste E-Mail-Anhänge (AGB, DSGVO, etc.)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None  # Base64 encoded file content
    file_path: Optional[str] = None
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EmailAttachmentCreate(BaseModel):
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None  # Base64 encoded file content


class EmailAttachmentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None


# ============================================================================
# DASHBOARD
# ============================================================================

class DashboardStats(BaseModel):
    # Alle Felder optional: jede Kennzahl kommt nur mit ihrem Leserecht
    # (`routes/dashboard.KENNZAHLEN`, AUDIT.md #131); ohne fehlt sie in der
    # Antwort, statt als 0 eine falsche Aussage zu machen.
    total_customers: Optional[int] = None
    total_suppliers: Optional[int] = None
    total_articles: Optional[int] = None
    total_invoices: Optional[int] = None
    pending_invoices: Optional[int] = None
    overdue_invoices: Optional[int] = None
    total_credit_notes: Optional[int] = None
    total_commissions: Optional[float] = None
    # Eingelagerte Stückzahl (Lagerware im Status `offen`) – siehe routes/dashboard.py
    warehouse_stock_quantity: Optional[int] = None
    # Lagerwaren, die leer oder unter ihrem Mindestbestand sind
    # (`logistics_service.stock_level`) – siehe routes/dashboard.py
    critical_stock_articles: Optional[int] = None
    # Jedes Feld hier fuellt `routes/dashboard.py`. `revenue_this_month`,
    # `outstanding_payments`, `recent_invoices` und `top_customers` standen im
    # Modell, wurden nie befuellt und nirgends gelesen (AUDIT.md #132) - die
    # Antwort behauptete damit dauerhaft 0 EUR offene Posten.
