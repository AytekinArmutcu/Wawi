"""
Sales Models für das ERP-System (Verkaufsanfragen, Angebote)
"""
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, field_validator
from typing import Annotated, List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from .common import Attachment, ItemVariant, OrdnerAendern, OrdnerAnlegen, OrdnerBasis


#: Hoechstlaenge der Kunden-Artikelnummer an einer Angebotsposition.
KUNDEN_ARTIKELNUMMER_MAX = 60

#: Hoechstlaenge der Kundenreferenz an Anfrage und Angebot.
KUNDENREFERENZ_MAX = 200


def kundenreferenz(wert) -> Optional[str]:
    """Die Referenz des Kunden („Ihre Anfrage“ auf dem Angebot, seit
    2026-11-26, CLAUDE.md 5.5i) - bereinigt oder ``None``.

    Freier Text (die Anfragenummer des Kunden, „Mail vom 08.01.“), aussen
    bereinigt, hoechstens ``KUNDENREFERENZ_MAX`` Zeichen; leer heisst
    „keine“."""
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError("Die Kundenreferenz ist ein Text.")
    text = wert.strip()
    if not text:
        return None
    if len(text) > KUNDENREFERENZ_MAX:
        raise ValueError(f"Die Kundenreferenz ist höchstens {KUNDENREFERENZ_MAX} Zeichen lang.")
    return text


#: Feldtyp der Kundenreferenz (`kundenreferenz`).
Kundenreferenz = Annotated[Optional[str], BeforeValidator(kundenreferenz)]


def kunden_artikelnummer(wert) -> Optional[str]:
    """Die Artikelnummer des Kunden an einer Position, bereinigt - oder ``None``.

    Freier Text (der Kunde vergibt sie, "6025HS/00"), aussen bereinigt,
    hoechstens ``KUNDEN_ARTIKELNUMMER_MAX`` Zeichen; leer heisst "keine".
    Gedruckt auf Lieferschein und Gutschrift, nicht auf AB und Rechnung
    (CLAUDE.md 5.15, 5.6d); an der Rechnungsposition laeuft sie nur mit.
    """
    if wert is None:
        return None
    if not isinstance(wert, (str, int)) or isinstance(wert, bool):
        raise ValueError("Die Kunden-Artikelnummer ist ein Text.")
    text = str(wert).strip()
    if not text:
        return None
    if len(text) > KUNDEN_ARTIKELNUMMER_MAX:
        raise ValueError(
            f"Die Kunden-Artikelnummer hat höchstens {KUNDEN_ARTIKELNUMMER_MAX} Zeichen.")
    return text


#: Hoechstlaenge der Notiz fuer den Lieferanten an einer Position.
POSITIONSNOTIZ_MAX = 2000


def positionsnotiz(wert) -> Optional[str]:
    """Die Notiz fuer den Lieferanten an einer Position, bereinigt - oder ``None``.

    Freier Text, mehrzeilig, aussen bereinigt, hoechstens
    ``POSITIONSNOTIZ_MAX`` Zeichen; leer heisst "keine". Gedruckt nur auf dem
    Bestell-PDF unter der Spezifikation (CLAUDE.md 5.5g), escaped und mit
    ``<br>`` fuer Umbrueche - nicht auf AB, Rechnung und Lieferschein.
    """
    if wert is None:
        return None
    if not isinstance(wert, str):
        raise ValueError("Die Notiz für den Lieferanten ist ein Text.")
    text = wert.strip()
    if not text:
        return None
    if len(text) > POSITIONSNOTIZ_MAX:
        raise ValueError(
            f"Die Notiz für den Lieferanten hat höchstens {POSITIONSNOTIZ_MAX} Zeichen.")
    return text


# ============================================================================
# ALTERNATIVES MODELS
# ============================================================================

class MaterialAlternative(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None  # Material-Optik-Alternative
    compound_materials: List[Dict[str, Any]] = []  # Verbundmaterialien für alternative Materialien


class PrintAlternative(BaseModel):
    """Druck-Alternative (Hauptauswahl)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None


# ============================================================================
# PRICE & INFO MODELS
# ============================================================================

class RptInfo(BaseModel):
    """RPT-Info - Bestellnummer, Datum, Menge, Preis, Lieferant"""
    order_number: Optional[str] = None
    date: Optional[datetime] = None
    quantity: Optional[int] = 0
    price_per_1000: Optional[float] = 0
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None


class StaffedPrice(BaseModel):
    """Staffelmenge"""
    quantity: int
    price_per_1000: Optional[float] = None


# ============================================================================
# SALES INQUIRY MODELS
# ============================================================================

class InquiryItem(BaseModel):
    """Position in einer Verkaufsanfrage"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    position_number: int
    
    # RPT-Infos (mehrere möglich)
    rpt_infos: List[RptInfo] = []
    
    # Grunddaten (Legacy)
    order_number: Optional[str] = None
    date: Optional[datetime] = None
    quantity: Optional[int] = 0
    price_per_1000: Optional[float] = 0
    
    # Produkt
    article_id: str
    article_name: str
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    
    # Lieferant
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    
    # Einkaufs-spezifische Felder
    cliche_costs: Optional[float] = None
    delivery_time_min: Optional[int] = None  # Lieferzeit von (Wochen)
    delivery_time_max: Optional[int] = None  # Lieferzeit bis (Wochen)
    
    # Produkteigenschaften (Kern)
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None  # Material-Optik (z.B. Glanz/Matt) – Hauptauswahl
    
    # Alternativen
    material_alternatives: List[MaterialAlternative] = []
    
    # Druck (Hauptauswahl)
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None  # Druckmotiv – Hauptauswahl
    print_alternatives: List[PrintAlternative] = []
    
    # Maße
    width: Optional[float] = None
    length: Optional[float] = None
    weight_per_1000: Optional[float] = None
    
    # Zusätzliche Maße
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    
    # Verbundmaterialien (bis zu 3 Schichten)
    compound_materials: List[Dict[str, Any]] = []
    
    # Staffelmengen
    staffed_prices: List[StaffedPrice] = []
    
    # Group ID for mail grouping (weitere Maße)
    group_id: Optional[str] = None
    
    # Dimension Variants (weitere Maße mit eigenen Staffelmengen)
    dimension_variants: List[Dict[str, Any]] = []
    
    # Anhänge
    attachments: List[Attachment] = []

    # Notiz fuer den Lieferanten (CLAUDE.md 5.5g). `build_quote_item` traegt
    # sie ins Angebot, von dort laeuft sie in die Bestellung. Bis 2026-10-21
    # hatte die Anfrageposition kein solches Feld; eine Eingabe in der
    # Anfrage-Oberflaeche gibt es nicht.
    notes: Optional[str] = None

    # Dynamic Product Template (Form Builder)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}

    # Gesamt
    total_price: Optional[float] = None

    @field_validator("notes", mode="before")
    @classmethod
    def _positionsnotiz(cls, v):
        return positionsnotiz(v)


class SalesInquiry(BaseModel):
    """Verkaufsanfrage"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    inquiry_number: str
    project_number: Optional[str] = None
    
    customer_id: str
    customer_name: str
    
    folder_id: Optional[str] = None
    folder_name: Optional[str] = None
    
    items: List[InquiryItem] = []
    
    # `notes` geht weiter an Einkaufsanfrage (Mail an jeden Lieferanten) und
    # Angebot (PDF fuer den Kunden). `internal_notes` bleibt intern und laeuft
    # bei jeder Umwandlung mit (`helpers/notizen`, CLAUDE.md 5.1d).
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    # Referenz des Kunden (seit 2026-11-26): laeuft ins Angebot („Ihre
    # Anfrage“), nie zum Lieferanten.
    customer_reference: Kundenreferenz = None
    
    status: str = "draft"
    
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class SalesInquiryCreate(BaseModel):
    customer_id: str
    folder_id: Optional[str] = None
    items: List[InquiryItem] = []
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    customer_reference: Kundenreferenz = None
    status: str = "draft"


# ============================================================================
# FOLDER MODELS
# ============================================================================

class SalesFolder(OrdnerBasis):
    """Ordner für Verkaufsanfragen"""


class SalesFolderCreate(OrdnerAnlegen):
    pass


class SalesFolderUpdate(OrdnerAendern):
    pass


class QuoteFolder(OrdnerBasis):
    """Ordner für Verkaufsangebote"""


class QuoteFolderCreate(OrdnerAnlegen):
    pass


class QuoteFolderUpdate(OrdnerAendern):
    pass


class ConfirmationFolder(OrdnerBasis):
    """Ordner für Auftragsbestätigungen"""


class ConfirmationFolderCreate(OrdnerAnlegen):
    pass


class ConfirmationFolderUpdate(OrdnerAendern):
    pass


# ============================================================================
# SALES QUOTE MODELS
# ============================================================================

class AngeboteneSpezifikation(BaseModel):
    """``offered_spec`` einer Angebotsposition: die sieben Spezifikationsfelder
    der urspruenglichen Hauptauswahl (`utils.preiszeilen.SPEZ_FELDER`), mit
    denselben Typen wie die Hauptfelder von ``QuoteItem``. Nur zum Pruefen
    beim ``PUT`` (`helpers.updates.angebotene_spezifikation_bewahren`);
    gespeichert wird ein dict mit den geschickten Schluesseln."""
    model_config = ConfigDict(extra="forbid")

    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None
    compound_materials: Optional[List[Dict[str, Any]]] = None
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None


class QuoteItem(BaseModel):
    """Position in einem Angebot"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    position_number: int
    article_id: str
    article_name: str
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    quantity: int
    price_per_1000: Optional[float] = None
    unit_price: float
    total_price: float
    description: Optional[str] = None
    
    # Produktspezifikationen (Kern)
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None  # Material-Optik (z.B. Glanz/Matt) – Hauptauswahl
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None  # Druckmotiv – Hauptauswahl
    width: Optional[float] = None
    length: Optional[float] = None
    weight_per_1000: Optional[float] = None
    
    # Zusätzliche Maße
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    
    # Verbundmaterialien
    compound_materials: List[Dict[str, Any]] = []
    
    # Einkaufs-spezifische Felder
    cliche_costs: Optional[float] = None
    # Klischee des Lieferanten (Einkauf), ungerundet - `cliche_costs` ist am
    # Angebot der Kundenbetrag. Die Bestellung uebernimmt diesen Betrag
    # (`utils/pricing.klischee_fuer_bestellung`, CLAUDE.md 5.4).
    cliche_costs_original: Optional[float] = None
    delivery_time_min: Optional[int] = None  # Lieferzeit von (Wochen)
    delivery_time_max: Optional[int] = None  # Lieferzeit bis (Wochen)
    purchase_price_per_1000: Optional[float] = None
    
    # Alternativen (nur Material-Gruppe – Rest wird über Template-Alternativen gelöst)
    material_alternatives: List[MaterialAlternative] = []
    print_alternatives: List[PrintAlternative] = []
    
    # Ausgewählte Alternativen (Legacy-Feld für Material-Gruppe)
    selected_material_alt: int = -1
    selected_print_alt: int = -1
    
    # Ausgewählte Einzeleigenschaften (Material + Druck-Hauptauswahl)
    selected_material: Optional[str] = None
    selected_material_source: Optional[int] = None
    selected_material_thickness: Optional[float] = None
    selected_material_thickness_source: Optional[int] = None
    selected_material_look: Optional[str] = None
    selected_material_look_source: Optional[int] = None
    # Druck
    selected_print_sides: Optional[str] = None
    selected_print_sides_source: Optional[int] = None
    selected_color_count: Optional[str] = None
    selected_color_count_source: Optional[int] = None
    selected_print_motif: Optional[str] = None
    selected_print_motif_source: Optional[int] = None
    
    # Staffelmengen
    staffed_prices: List[StaffedPrice] = []
    
    # Anhänge
    attachments: List[Attachment] = []
    
    # Lieferant
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    supplier_delivery_time_min: Optional[int] = None
    supplier_delivery_time_max: Optional[int] = None
    
    # Geschmückter Artikel
    decorated_article_id: Optional[str] = None
    decorated_number: Optional[str] = None
    decoration_name: Optional[str] = None
    decorations: Optional[Dict[str, str]] = None

    # Artikelnummer des Kunden. Laeuft mit der Position bis in die AB und
    # steht nur auf dem Lieferschein (CLAUDE.md 5.15). Im Lesemodell ohne
    # Pruefung; die schreibenden Wege pruefen ueber `kunden_artikelnummer`.
    customer_article_number: Optional[str] = None

    # Einkaufswissen, nur auf dem Bestell-PDF (CLAUDE.md 5.5g): die
    # RPT-Angaben (Wiederholung einer frueheren Bestellung) aus der
    # Verkaufsanfrage und die Notiz fuer den Lieferanten. Beide laufen mit der
    # Position Anfrage -> Angebot -> Bestellung. Im Lesemodell ohne Pruefung;
    # die schreibenden Wege pruefen ueber `positionsnotiz`.
    rpt_infos: List[RptInfo] = []
    notes: Optional[str] = None

    # Sammelbestellung: Herkunftsdaten
    source_customer_id: Optional[str] = None
    source_customer_name: Optional[str] = None
    source_order_number: Optional[str] = None
    # Sammelangebot: Herkunftsdaten. Die Positionsnummer wird beim Kombinieren
    # neu vergeben — ohne die alte fände man die Position im Quellangebot nicht
    # wieder.
    source_quote_id: Optional[str] = None
    source_quote_number: Optional[str] = None
    source_position_number: Optional[int] = None
    
    # Position approval status
    approved: Optional[bool] = None
    selected_quantity: Optional[int] = None
    # Die urspruengliche Hauptauswahl, bevor die Freigabe die gewaehlte
    # Alternative in die Hauptfelder schreibt (Material, Staerke, Optik,
    # Verbund, Druckseiten, Farbanzahl, Motiv). Gelesen ueber
    # `utils/preiszeilen.angebotene_spezifikation` (CLAUDE.md 5.4). Steht im
    # Modell, sonst strippt das `response_model` es weg.
    offered_spec: Optional[Dict[str, Any]] = None

    # Teillieferungen (Etappe 2). Jede Teillieferung = angekündigte Menge + Datum
    # (+ optional Notiz). delivered_quantity ist die Summe aller quantity-Werte
    # und wird beim Persistieren automatisch neu berechnet.
    deliveries: Optional[List[Dict[str, Any]]] = None
    
    # Varianten (Material × Staffelmenge)
    variants: List[ItemVariant] = []

    # ── Lagerware ──────────────────────────────────────────────────
    # Die Position wird nicht bestellt, sondern aus dem eigenen Lager entnommen.
    # `is_stock_item` steuert den Ablauf (keine Bestellung, dafür Auslagern über
    # die AB), `stock_article_id` ist reine Herkunft — der Stammsatz ist
    # löschbar, und danach dürfte die Position nicht plötzlich wieder in
    # `convert-to-purchase-order` laufen.
    #
    # `Optional[bool]`, weil `build_quote_item` das Feld aus rohen dicts
    # zusammensetzt: ein fehlender Schlüssel liefert `None`, und ein striktes
    # `bool` würde daran mit 422 scheitern — also bei *jedem* Angebot.
    is_stock_item: Optional[bool] = False
    stock_article_id: Optional[str] = None
    # Vorab-Lieferung: Reicht der Lagerbestand nicht für die verkaufte Menge,
    # darf die verfügbare Teilmenge **sofort** raus; der Rest kommt über die
    # Bestellung nach. Ohne das Kennzeichen wartet die Position, bis sie
    # vollständig lieferbar ist (siehe `pick-stock`).
    advance_delivery: Optional[bool] = False
    # Nur an Bestellpositionen: diese Position deckt die **Fehlmenge** einer
    # Lagerware-Position. Die Auftragsbestätigung zeigt dafür die volle
    # Angebotsposition, nicht diesen Rest.
    is_stock_shortfall: Optional[bool] = False
    # Nur an Bestellpositionen (seit 2026-11-11, CLAUDE.md 5.4): das Angebot
    # berechnet dem Kunden Klischee, der Einkauf des Lieferanten ist nicht
    # bekannt (`utils/pricing.klischee_fuer_bestellung`). Die Bestell-
    # Detailseite zeigt "Klischee EK pruefen" und setzt das Kennzeichen auf
    # False, sobald jemand den Betrag eintraegt. Steht im Modell, damit
    # `PUT /purchase-orders` es aus dem Rumpf nimmt (`bewahre_serverfelder`).
    cliche_ek_pruefen: Optional[bool] = None
    # Aus der Auftragsbestätigung heraus bereits ausgelagerte Menge. Teilmengen
    # sind erlaubt, deshalb kumulativ.
    picked_quantity: Optional[int] = None
    stock_picks: Optional[List[Dict[str, Any]]] = None

    # Dynamic Product Template (Form Builder)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}


class SalesQuote(BaseModel):
    """Verkaufsangebot"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    quote_number: str
    project_number: Optional[str] = None
    customer_id: str
    customer_name: str
    sales_inquiry_id: Optional[str] = None
    purchase_inquiry_id: Optional[str] = None
    # Herkunft, wenn das Angebot durch Duplizieren entstanden ist
    copied_from_quote_id: Optional[str] = None
    copied_from_quote_number: Optional[str] = None
    # Kopie für eine neue Bestellung (`copy-for-new-order`): die Bestellungen,
    # die es zum Original schon gab. Nur interner Hinweis.
    vorherige_bestellungen: List[str] = []
    # Sammelangebot (analog zur Sammelbestellung): `merged_from` steht am
    # Sammelbeleg und listet die Quellnummern, `merged_into` an den Quellen und
    # zeigt auf den Sammelbeleg. Beides muss im Modell stehen — die Detailseite
    # hängt an `response_model=SalesQuote` und stripte es sonst weg.
    merged_into: Optional[str] = None
    merged_from: List[str] = []
    folder_id: Optional[str] = None
    # „Ihre Anfrage“ auf dem Angebots-PDF (seit 2026-11-26, CLAUDE.md 5.5i).
    customer_reference: Kundenreferenz = None
    items: List[QuoteItem] = []
    subtotal: float = 0.0
    tax_rate: float = 19.0
    tax_amount: float = 0.0
    total_amount: float = 0.0
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    valid_until: Optional[datetime] = None
    status: str = "draft"
    approved: bool = False
    approved_by: Optional[str] = None
    approved_at: Optional[datetime] = None
    transport_costs: Optional[float] = None
    transport_provider: Optional[str] = None
    transport_calculation_data: Optional[dict] = None
    delivery_address: Optional[dict] = None  # {id, name, company, street, postal_code, city, country, additional_info}
    payment_terms: Optional[str] = None    # Zahlungsbedingungen
    delivery_terms: Optional[str] = None   # Lieferbedingungen
    # Verkaeufer (seit 2026-11-26, CLAUDE.md 5.11): Nutzer-ID, nicht der
    # Anleger. Belegt `helpers/verkaeufer`; beim Lesen steht hier der
    # wirksame Verkaeufer, auch fuer Altbestand ohne Feld, und der Name
    # daneben (nie gespeichert, gesperrt im PUT).
    seller_id: Optional[str] = None
    seller_name: Optional[str] = None
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class SalesQuoteItemCreate(BaseModel):
    """Position beim direkten Anlegen eines Angebots (ohne Anfrage).

    Bewusst schlanker als ``QuoteItem``: ``unit_price`` und ``total_price``
    rechnet der Server aus ``price_per_1000`` × ``quantity``, sie gehören daher
    nicht ins Request-Schema. ``price_per_1000`` ist der **VK** – der Einkauf
    steht in ``purchase_price_per_1000`` (siehe utils/pricing.calculate_item_total).
    """
    position_number: int
    article_id: str
    article_name: str
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    quantity: int = 0
    price_per_1000: Optional[float] = None
    description: Optional[str] = None

    # Produktspezifikationen (Kern)
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None
    width: Optional[float] = None
    length: Optional[float] = None
    weight_per_1000: Optional[float] = None
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    compound_materials: List[Dict[str, Any]] = []

    # Einkauf / Kalkulation
    purchase_price_per_1000: Optional[float] = None
    cliche_costs: Optional[float] = None
    delivery_time_min: Optional[int] = None
    delivery_time_max: Optional[int] = None
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None

    # Alternativen & Staffelmengen
    material_alternatives: List[MaterialAlternative] = []
    print_alternatives: List[PrintAlternative] = []
    staffed_prices: List[StaffedPrice] = []
    variants: List[ItemVariant] = []

    attachments: List[Attachment] = []
    group_id: Optional[str] = None

    # Artikelnummer des Kunden (nur Lieferschein, CLAUDE.md 5.15)
    customer_article_number: Optional[str] = None

    # Nur fuers Bestell-PDF (CLAUDE.md 5.5g). Hier, damit Duplizieren und die
    # Kopie fuer eine neue Bestellung beides mitnehmen.
    rpt_infos: List[RptInfo] = []
    notes: Optional[str] = None

    # Lagerware: Position kommt aus dem eigenen Lager statt aus einer Bestellung
    is_stock_item: bool = False
    stock_article_id: Optional[str] = None
    # Verfügbare Teilmenge sofort ausliefern, Rest nachliefern
    advance_delivery: bool = False

    # Dynamic Product Template
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}

    @field_validator("customer_article_number", mode="before")
    @classmethod
    def _kunden_artikelnummer(cls, v):
        return kunden_artikelnummer(v)

    @field_validator("notes", mode="before")
    @classmethod
    def _positionsnotiz(cls, v):
        return positionsnotiz(v)


class SalesQuoteCreate(BaseModel):
    customer_id: str
    sales_inquiry_id: Optional[str] = None
    # Gesetzt, wenn das Angebot aus einem bestehenden dupliziert wurde. Reine
    # Herkunftsangabe – der Beleg ist eigenständig (eigene Nummer, eigenes
    # Projekt, Freigabe von vorn).
    copied_from_quote_id: Optional[str] = None
    folder_id: Optional[str] = None
    customer_reference: Kundenreferenz = None
    # Verkaeufer; ohne Angabe der Anlegende (`helpers/verkaeufer`).
    seller_id: Optional[str] = None
    items: List[SalesQuoteItemCreate] = []
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    valid_until: Optional[datetime] = None
    status: str = "draft"


# ============================================================================
# RUNNING SHEET MODELS
# ============================================================================

class RunningSheetArticle(BaseModel):
    article_name: str
    info: Optional[str] = None
    material: Optional[str] = None
    quantity: int
    price: float


class RunningSheet(BaseModel):
    """Laufzettel für Angebot"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    quote_id: str
    quote_number: str
    
    customer_name: str
    country: str = "Deutschland"
    contact_person: Optional[str] = None
    date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    customer_number: Optional[str] = None
    customer_reference: Optional[str] = None
    offer_number: Optional[str] = None
    
    articles: List[RunningSheetArticle] = []
    
    print_approval: Optional[str] = None
    
    delivery_address: Optional[str] = None
    delivery_country: str = "Deutschland"
    #: Neutrale Etiketten als **Kennzeichen**, nicht als Text.
    #:
    #: `labels` daneben bleibt Freitext fuer alles, was sich nicht in ein
    #: Kennzeichen fassen laesst. Nur ein Kennzeichen laesst sich uebersetzen:
    #: aus freiem Text liesse sich die Aussage nur zurueckraten, und beim
    #: ersten Tippfehler stuende auf einer Bestellung nach Ostasien keine
    #: Etikettenanweisung mehr (CLAUDE.md 5.13).
    neutral_labels: bool = False
    labels: Optional[str] = None
    shipping_conditions: Optional[str] = None
    sample_enol: Optional[str] = None
    delivery_terms: str = "Europalette"
    price: Optional[float] = None
    delivery_time: Optional[str] = None
    calendar_week_request: Optional[int] = None

    order_confirmation_email: Optional[str] = None
    invoice_email: Optional[str] = None
    
    payment_terms: Optional[str] = None
    max_pallet_height: Optional[float] = None
    
    miscellaneous: Optional[str] = None
    
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RunningSheetCreate(BaseModel):
    quote_id: str
    customer_name: str
    country: str = "Deutschland"
    contact_person: Optional[str] = None
    customer_number: Optional[str] = None
    customer_reference: Optional[str] = None
    articles: List[RunningSheetArticle] = []
    print_approval: Optional[str] = None
    delivery_address: Optional[str] = None
    delivery_country: str = "Deutschland"
    neutral_labels: bool = False
    labels: Optional[str] = None
    shipping_conditions: Optional[str] = None
    sample_enol: Optional[str] = None
    delivery_terms: str = "Europalette"
    price: Optional[float] = None
    delivery_time: Optional[str] = None
    calendar_week_request: Optional[int] = None
    order_confirmation_email: Optional[str] = None
    invoice_email: Optional[str] = None
    payment_terms: Optional[str] = None
    max_pallet_height: Optional[float] = None
    miscellaneous: Optional[str] = None


# ============================================================================
# ORDER CONFIRMATION MODEL
# ============================================================================

# ============================================================================
# DECORATED ARTICLES (Geschmückte Artikel)
# ============================================================================

class DecoratedArticle(BaseModel):
    """Geschmückter Artikel - kundenspezifische Ergänzungen zu Produkteigenschaften"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    decorated_number: str  # VA-001, VA-002, ...
    decoration_name: Optional[str] = None  # Name/Bezeichnung der Schmückung
    customer_id: str
    customer_name: Optional[str] = None
    article_id: Optional[str] = None
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None  # 7-stellige Varianten-Nr
    version: str = "angebot"  # "angebot" oder "bestellung"
    # Ergänzungen zu den Produkteigenschaften (Original bleibt, Text wird angehängt)
    decorations: Dict[str, str] = {}  # z.B. {"print_sides": "nur oben bedruckt", "material": "recycelt"}
    source_specs: Dict[str, str] = {}  # Original-Spezifikationswerte
    created_by: Optional[str] = None
    created_by_name: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None

class DecoratedArticleCreate(BaseModel):
    customer_id: str
    customer_name: Optional[str] = None
    article_id: Optional[str] = None
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    version: str = "angebot"
    decoration_name: str  # Pflichtfeld: Name/Bezeichnung der Schmückung
    decorations: Dict[str, str] = {}
    source_specs: Dict[str, str] = {}
    created_by: Optional[str] = None
    created_by_name: Optional[str] = None



class OrderConfirmation(BaseModel):
    """Auftragsbestätigung.

    Die AB entstand ursprünglich **nur** aus der Bestellung, deshalb waren
    `purchase_order_id` und `order_number` einmal Pflicht und das Angebot kam im
    Modell gar nicht vor. Seit es den Weg „Angebot → Auftragsbestätigung" gibt,
    stimmt das nicht mehr: der Bezug kann an der Bestellung hängen, am Angebot,
    oder an beidem — **mindestens einer von beiden ist gesetzt**.

    Der Inhalt kommt in jedem Fall aus dem **Angebot**: die Bestellung führt
    EK-Preise und taugt nicht als Preisquelle (siehe
    `routes/purchase.resolve_confirmation_items`). Wer eine AB zu einer
    Bestellung sucht, nimmt `helpers.find_confirmation_for_order` — nie
    `purchase_order_id` allein.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    confirmation_number: str
    project_number: Optional[str] = None
    # Bezug zur Bestellung — fehlt, wenn die AB direkt aus dem Angebot entstand.
    purchase_order_id: Optional[str] = None
    order_number: Optional[str] = None
    # Bezug zum Angebot — fehlt nur bei Bestellungen ohne Angebot
    # (Quick-Create aus dem Produktionsplan ohne Schatten-Angebot).
    sales_quote_id: Optional[str] = None
    quote_number: Optional[str] = None
    customer_id: str
    customer_name: str
    items: List[QuoteItem] = []
    subtotal: Optional[float] = None
    tax_amount: Optional[float] = None
    total_amount: float
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    status: str = "draft"
    delivery_address: Optional[dict] = None
    payment_terms: Optional[str] = None
    delivery_terms: Optional[str] = None
    # Transport — nur der Angebots-Weg bringt die Kalkulationsdaten mit.
    transport_costs: Optional[float] = None
    transport_provider: Optional[str] = None
    transport_calculation_data: Optional[Dict[str, Any]] = None
    # Ordner (nur Ansichts-Struktur pro User)
    folder_id: Optional[str] = None
    folder_name: Optional[str] = None
    # Vorkasse
    is_vorkasse: bool = False                        # Vorkasse-Bestellung?
    vorkasse_amount: Optional[float] = None          # Vorauszahlungs-Betrag
    vorkasse_paid: bool = False                      # Vorkasse bezahlt?
    vorkasse_paid_date: Optional[str] = None         # Datum der Vorkasse-Zahlung
    # Verkaeufer (seit 2026-11-26, CLAUDE.md 5.11): Nutzer-ID, nicht der
    # Anleger. Belegt `helpers/verkaeufer`; beim Lesen steht hier der
    # wirksame Verkaeufer, auch fuer Altbestand ohne Feld, und der Name
    # daneben (nie gespeichert, gesperrt im PUT).
    seller_id: Optional[str] = None
    seller_name: Optional[str] = None
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None
    # Änderungs-Historie (wer/wann/was)
    audit_log: List[Dict[str, Any]] = []
