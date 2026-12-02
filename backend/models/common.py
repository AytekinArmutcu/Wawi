"""
Gemeinsame Models für das ERP-System
"""
from pydantic import BaseModel, BeforeValidator, Field, EmailStr, StringConstraints
from typing import Annotated, List, Literal, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from .enums import ContactFunction, PalletType


# ============================================================================
# ADDRESS MODELS
# ============================================================================

class Address(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    address_type: str  # "billing", "delivery"
    name: Optional[str] = None
    company: Optional[str] = None
    street: str
    city: str
    postal_code: str
    country: str = "Deutschland"
    additional_info: Optional[str] = None
    is_default: bool = False


class AddressCreate(BaseModel):
    address_type: str
    name: Optional[str] = None
    company: Optional[str] = None
    street: str
    city: str
    postal_code: str
    country: str = "Deutschland"
    additional_info: Optional[str] = None
    is_default: bool = False


#: Pflichtfeld einer Anschrift: nicht leer, auch nicht nur aus Leerzeichen.
PflichtText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class DeliveryAddressCreate(BaseModel):
    """Eingabe fuer `POST /customers/{id}/delivery-addresses` (AUDIT.md #127).

    Vorher nahm der Endpunkt ein freies Objekt; ein `null` in der Strasse
    landete so im Kundensatz, und `Address.street: str` liess danach die
    Detailseite des Kunden mit 500 scheitern. `address_type`, `id` und
    `is_default` setzt der Server.
    """
    name: Optional[str] = None
    company: Optional[str] = None
    street: PflichtText
    city: PflichtText
    postal_code: PflichtText
    country: PflichtText = "Deutschland"
    additional_info: Optional[str] = None


# ============================================================================
# CONTACT MODELS
# ============================================================================

def _anrede_normalisieren(wert):
    """Leer heisst: keine Angabe. Gross/klein egal (``"Frau"`` -> ``"frau"``)."""
    if isinstance(wert, str):
        return wert.strip().lower() or None
    return wert


#: Anrede einer Person fuer die Angebots- und AB-Mail (CLAUDE.md 5.9c).
#: ``"keine"`` und leer fuehren zur neutralen Anrede. Gespeichert wird der
#: kleine Schluessel, das Wort steht in der Oberflaeche
#: (``shared/contactLabels.salutationLabel``).
Anrede = Annotated[Optional[Literal["frau", "herr", "keine"]],
                   BeforeValidator(_anrede_normalisieren)]


class ContactPerson(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    salutation: Anrede = None
    first_name: str
    last_name: str
    function: ContactFunction
    #: Lesemodell: ohne Pruefung (seit 2026-11-24, CLAUDE.md 5.10). Geprueft
    #: wird am Eingang, `ContactPersonCreate`; beim Lesen kostete email-validator
    #: den Grossteil der Kundenliste, und eine kaputte Altadresse muss sich
    #: anzeigen lassen, damit man sie korrigieren kann.
    email: Optional[str] = None
    phone: Optional[str] = None
    mobile: Optional[str] = None
    notes: Optional[str] = None
    is_primary: bool = False


class ContactPersonCreate(BaseModel):
    salutation: Anrede = None
    first_name: str
    last_name: str
    function: ContactFunction
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    mobile: Optional[str] = None
    notes: Optional[str] = None
    is_primary: bool = False


# ============================================================================
# DELIVERY PREFERENCES
# ============================================================================

class DeliveryPreferences(BaseModel):
    delivery_times: Optional[str] = None
    has_loading_dock: bool = False
    max_pallet_height: Optional[float] = None
    pallet_type: PalletType = PalletType.EURO_PALLET
    neutral_labels: bool = False
    special_instructions: Optional[str] = None


class DeliveryPreferencesCreate(BaseModel):
    delivery_times: Optional[str] = None
    has_loading_dock: bool = False
    max_pallet_height: Optional[float] = None
    pallet_type: PalletType = PalletType.EURO_PALLET
    neutral_labels: bool = False
    special_instructions: Optional[str] = None


# ============================================================================
# ATTACHMENT MODEL
# ============================================================================

class Attachment(BaseModel):
    """Referenz auf eine Datei in `customer_files`.

    `id` identifiziert die *Fundstelle* (eine Position eines Belegs), `file_id`
    die *Datei*. Dieselbe Datei darf über mehrere Positionen/Belege hinweg mit
    unterschiedlichen `id`s referenziert werden — bei Konvertierungen wird die
    Referenz einfach mitkopiert.

    Legacy: Vor der Umstellung auf `customer_files` lag die Datei als Base64
    direkt in `file_data`. Solche Anhänge bleiben lesbar (Reader-Fallback) und
    werden beim nächsten Speichern des Belegs automatisch adoptiert
    (`routes/helpers/attachments.py::adopt_inline_attachments`).
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    file_id: Optional[str] = None       # -> customer_files.id
    display_name: Optional[str] = None  # vom Nutzer vergebener Anzeigename
    filename: str
    file_type: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None  # Base64 — nur noch bei Legacy-Anhängen gesetzt
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    uploaded_by: Optional[str] = None


# ============================================================================
# CUSTOMER FILE MODELS (zentrale Dateiablage je Kunde)
# ============================================================================

class CustomerFile(BaseModel):
    """Eine beim Kunden hinterlegte Datei. Positionen referenzieren sie über `Attachment.file_id`."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_id: str
    display_name: str
    filename: str
    file_type: Optional[str] = None
    file_size: int = 0  # Bytes der Rohdatei, nicht der Base64-Repräsentation
    file_data: str  # Base64-kodiert
    content_hash: Optional[str] = None  # sha256(file_data) — Dedupe + Migrations-Idempotenz
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    uploaded_by: Optional[str] = None
    # Nur noch Altbestand (bis 2026-09-25); neu gespeichert wird allein die ID,
    # den Namen legt `mit_namen` beim Lesen daneben.
    uploaded_by_name: Optional[str] = None


class CustomerFileCreate(BaseModel):
    """Upload-DTO. `display_name` leer ⇒ Dateiname ohne Endung."""
    customer_id: str
    display_name: Optional[str] = None
    filename: str
    file_type: Optional[str] = None
    file_size: int = 0
    file_data: str


class CustomerFileMeta(BaseModel):
    """Response-DTO ohne `file_data`."""
    id: str
    customer_id: str
    display_name: str
    filename: str
    file_type: Optional[str] = None
    file_size: int = 0
    uploaded_at: datetime
    uploaded_by: Optional[str] = None
    uploaded_by_name: Optional[str] = None


# ============================================================================
# ORDNER
# ============================================================================

# Die fuenf Ordnerarten (Verkaufsanfragen, Angebote, Auftragsbestaetigungen,
# Einkaufsanfragen, Bestellungen) haben dieselben Felder. Die Klassen je Art
# bleiben als Namen stehen - sie sind die Schemas der API-Doku -, erben aber
# von hier. Verwaltet werden sie in `routes/helpers/folders.ordner_routen`.
# Bewusst ohne Docstring: Pydantic uebernaehme ihn sonst als Beschreibung in
# die Schemas der Unterklassen.
#
# Regel und Ausblenden (seit 2026-12-02): `regel_art` + `regel_werte` sagen,
# welche Belege der Ordner von selbst zeigt (nach Belegstatus oder nach
# Vorgangsstand), `ausblenden` nimmt seine Belege aus der Hauptliste. Beides
# wertet das Frontend beim Anzeigen aus; hier wird nur gespeichert. Geprueft
# wird in `folders.regel_normalisieren`. Altbestand ohne die Felder liest sich
# ueber die Vorgaben als "keine Regel, nicht ausgeblendet".

OrdnerRegelArt = Literal["status", "vorgang"]


class OrdnerBasis(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    is_public: bool = False
    regel_art: Optional[OrdnerRegelArt] = None
    regel_werte: List[str] = []
    ausblenden: bool = False
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class OrdnerAnlegen(BaseModel):
    name: str
    description: Optional[str] = None
    color: Optional[str] = None
    is_public: bool = False
    regel_art: Optional[OrdnerRegelArt] = None
    regel_werte: List[str] = []
    ausblenden: bool = False


class OrdnerAendern(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    color: Optional[str] = None
    is_public: Optional[bool] = None
    # Fuer diese drei zaehlt "mitgeschickt", nicht "nicht None": `null` nimmt
    # die Regel weg (`folders.ordner_routen.aendern`).
    regel_art: Optional[OrdnerRegelArt] = None
    regel_werte: Optional[List[str]] = None
    ausblenden: Optional[bool] = None


class OrdnerZuordnung(BaseModel):
    beleg_ids: List[str] = Field(..., min_length=1, max_length=500)
    # `None` nimmt die Belege aus ihrem Ordner.
    folder_id: Optional[str] = None


# ============================================================================
# ITEM VARIANT MODEL
# ============================================================================

class ItemVariant(BaseModel):
    """Eine Preiszeile einer Position: Material x Druck x Menge mit EK,
    Lieferant, Lieferzeit, Kalkulation und VK (CLAUDE.md 5.4,
    ``utils/preiszeilen``)."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None
    compound_materials: List[Dict[str, Any]] = []
    # ``None`` und ``0`` heissen „ohne Menge“ (Preis je Kombination, seit
    # 2026-11-27); bis dahin Pflicht mit Vorgabe 0.
    quantity: Optional[int] = None
    is_base: bool = False
    label: Optional[str] = None

    # Druck
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None

    # Nur ausdruecklich False: die Kombination wird nicht angeboten (keine
    # Pflichtfelder, nicht im Angebot, nicht waehlbar).
    is_offered: bool = True
    # 2 = Optik und Druck der Zeile sind verbindlich (auch leer = keine Optik /
    # unbedruckt); 1 = Altbestand, Optik und Druck sind Joker.
    key_version: int = 1

    # Einkaufsdaten pro Variante
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    purchase_price_per_1000: Optional[float] = None
    delivery_time_min: Optional[int] = None
    delivery_time_max: Optional[int] = None

    # Lieferzeit des Lieferanten (aus Stammdaten)
    supplier_delivery_time_min: Optional[int] = None
    supplier_delivery_time_max: Optional[int] = None

    # Kalkulationsergebnis pro Variante
    price_calculation: Optional[dict] = None

    # Ausgewaehlter VK (im Angebot)
    selected_vk_per_1000: Optional[float] = None
