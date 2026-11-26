"""
Purchase Models für das ERP-System (Einkaufsanfragen, Bestellungen)
"""
from pydantic import BaseModel, Field, model_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime, timezone
import uuid

from .common import Attachment, ItemVariant, OrdnerAendern, OrdnerAnlegen, OrdnerBasis
from .sales import MaterialAlternative, PrintAlternative, RptInfo, StaffedPrice, QuoteItem


# ============================================================================
# PURCHASE FOLDER MODELS
# ============================================================================

class PurchaseFolder(OrdnerBasis):
    """Ordner für Einkaufsanfragen"""


class PurchaseFolderCreate(OrdnerAnlegen):
    pass


class PurchaseFolderUpdate(OrdnerAendern):
    pass


class OrderFolder(OrdnerBasis):
    """Ordner für Einkaufsbestellungen"""


class OrderFolderCreate(OrdnerAnlegen):
    pass


class OrderFolderUpdate(OrdnerAendern):
    pass


# ============================================================================
# PURCHASE INQUIRY MODELS
# ============================================================================

class PurchaseInquiryItem(BaseModel):
    """Position in Einkaufsanfrage"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    position_number: int
    
    # Ursprungsdaten von Verkaufsanfrage
    order_number: Optional[str] = None
    date: Optional[datetime] = None
    quantity: int = 0
    sales_price_per_1000: float = 0
    
    # Einkaufsdaten
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    purchase_price_per_1000: Optional[float] = None
    calculated_price: Optional[float] = None
    cliche_costs: Optional[float] = None
    delivery_time_min: Optional[int] = None  # Lieferzeit von (Wochen)
    delivery_time_max: Optional[int] = None  # Lieferzeit bis (Wochen)
    
    # Produkt
    article_id: str = "unknown"
    article_name: str = "Unbekannt"
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    
    # Produkteigenschaften (Kern)
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None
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
    
    # Alternativen (Material- und Druck-Gruppe)
    material_alternatives: List[MaterialAlternative] = []
    print_alternatives: List[PrintAlternative] = []
    
    # Staffelmengen
    staffed_prices: List[StaffedPrice] = []
    
    # Group ID for mail grouping (weitere Maße)
    group_id: Optional[str] = None
    
    # Dimension Variants (weitere Maße mit eigenen Staffelmengen)
    dimension_variants: List[Dict[str, Any]] = []
    
    # Notizen
    notes: Optional[str] = None
    
    # Anhänge
    attachments: List[Attachment] = []

    # RPT-Angaben (frühere Bestellungen) - die **eigene Kopie** der
    # Einkaufsanfrage (seit 2026-11-26 im Modell, CLAUDE.md 5.5g). Die
    # Umwandlung aus der Verkaufsanfrage kopiert sie; ein auf der Detailseite
    # geänderter „Letzter Einkaufspreis“ steht in `price_per_1000` der Angabe
    # und gilt für Mail und Bestellung. Vorher kannte das Modell das Feld
    # nicht: Anlegen verwarf es, Lesen blendete es aus.
    rpt_infos: List[RptInfo] = []

    @model_validator(mode="before")
    @classmethod
    def _rpt_aus_altbestand(cls, daten):
        """Altbestand: ``rpt_purchase_prices`` (paralleler Index) in die
        Angaben uebernehmen (`utils.rpt.rpt_der_einkaufsposition`)."""
        if isinstance(daten, dict) and daten.get("rpt_purchase_prices"):
            from utils.rpt import rpt_der_einkaufsposition
            daten = {**daten, "rpt_infos": rpt_der_einkaufsposition(daten)}
            daten.pop("rpt_purchase_prices", None)
        return daten
    
    # Preiskalkulation (gespeicherte Daten vom Kalkulations-Modal)
    price_calculation: Optional[dict] = None
    
    # Automatisch generierte Varianten (Material × Staffelmenge)
    variants: List[ItemVariant] = []
    
    # Dynamic Product Template (Form Builder)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}


class PurchaseInquiry(BaseModel):
    """Einkaufsanfrage"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    inquiry_number: str
    project_number: Optional[str] = None
    
    sales_inquiry_id: Optional[str] = None
    sales_inquiry_number: Optional[str] = None
    
    customer_id: str
    customer_name: str
    
    folder_id: Optional[str] = None
    folder_name: Optional[str] = None
    
    items: List[PurchaseInquiryItem] = []
    
    # `notes` geht in die Mail an jeden angeschriebenen Lieferanten und ins
    # Angebot; `internal_notes` bleibt intern (`helpers/notizen`, CLAUDE.md 5.1d).
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    
    status: str = "pending"
    
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class PurchaseInquiryCreate(BaseModel):
    sales_inquiry_id: Optional[str] = None
    # Projektnummer des Vorgangs (CLAUDE.md 5.3, 5.14). Kommt eine mit, bleibt
    # sie; sonst uebernimmt der Endpunkt die der Verkaufsanfrage oder zieht
    # eine neue (seit 2026-10-13).
    project_number: Optional[str] = None
    customer_id: str
    folder_id: Optional[str] = None
    items: List[PurchaseInquiryItem] = []
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    status: str = "pending"


# ============================================================================
# PURCHASE ORDER MODELS
# ============================================================================

class PurchaseOrder(BaseModel):
    """Einkaufsbestellung aus Angebot"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    order_number: str
    project_number: Optional[str] = None
    parent_order_number: Optional[str] = None
    sales_quote_id: str
    quote_number: str
    customer_id: str
    customer_name: str
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    folder_id: Optional[str] = None
    items: List[QuoteItem] = []
    total_amount: float
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    status: str = "pending"
    merged_into: Optional[str] = None
    merged_from: Optional[List[str]] = None
    # Bestellung zu einer Angebotskopie (`copy-for-new-order`): nur interner
    # Hinweis, nicht auf PDF und Mail an den Lieferanten.
    copied_from_quote_id: Optional[str] = None
    copied_from_quote_number: Optional[str] = None
    vorherige_bestellungen: List[str] = []
    delivery_method: Optional[str] = None
    delivery_date: Optional[datetime] = None
    payment_terms: Optional[str] = None
    shipping_date: Optional[datetime] = None
    delivery_week: Optional[int] = None
    delivery_year: Optional[int] = None
    # Versanddatum/Liefertermin aus der Lieferzeit berechnet (CLAUDE.md 5.5f).
    # Nur der Server setzt sie - deshalb nicht in `PurchaseOrderUpdate`.
    # Altbestand ohne Feld gilt als "von Hand".
    shipping_date_auto: bool = False
    delivery_date_auto: bool = False
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None
    # Änderungs-Historie (wer/wann/was)
    audit_log: List[Dict[str, Any]] = []


#: Status einer Bestellung (AUDIT.md #78). `merged` entsteht nur beim
#: Zusammenfuehren, `cancelled` setzt kein Endpunkt - beide sperrt
#: `PUT /purchase-orders/{id}` in beide Richtungen.
PurchaseOrderStatus = Literal["draft", "pending", "ordered", "delivered", "completed",
                              "merged", "cancelled"]


class PurchaseOrderUpdate(BaseModel):
    """Update DTO für Einkaufsbestellung"""
    status: Optional[PurchaseOrderStatus] = None
    notes: Optional[str] = None
    internal_notes: Optional[str] = None
    items: Optional[List[QuoteItem]] = None
    total_amount: Optional[float] = None
    folder_id: Optional[str] = None
    delivery_method: Optional[str] = None
    delivery_date: Optional[datetime] = None
    payment_terms: Optional[str] = None
    shipping_date: Optional[datetime] = None
    # Lieferantenwechsel auf Bestell-Ebene: setzt Header + überschreibt Lieferant aller Positionen.
    # Nur zulässig, solange Status ∈ {pending, confirmed}.
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None


# ============================================================================
# PRODUCTION PLAN MODELS
# ============================================================================

class ProductionPlanEntry(BaseModel):
    """Eintrag im Produktionsplan"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    purchase_order_id: str
    order_number: str
    customer_number: Optional[str] = None
    customer_name: str
    supplier_name: Optional[str] = None
    supplier_id: Optional[str] = None
    
    is_printed: bool = False
    anonymous_labels: bool = False
    is_repeat_order: bool = False
    
    format: Optional[str] = None
    material: Optional[str] = None
    specifications: Optional[str] = None
    
    quantity: int = 0
    total_delivered: int = 0
    # Etappe 3.2: KW-Split. Menge der Lieferungen, die in DIESER Wochen-Zeile fallen.
    # Bei Rest-Zeile: die noch offene Menge (Bestellmenge - Summe aller Lieferungen).
    quantity_in_kw: int = 0
    # Flag: True, wenn diese Zeile die "Offener Rest"-Zeile in der delivery_week ist.
    is_remainder: bool = False
    
    delivery_week: Optional[int] = None
    delivery_year: Optional[int] = None
    
    notes: Optional[str] = None
    # Interne Notizen der Bestellung - dort steht seit 2026-11-25 auch der
    # Vermerk einer KW-Verschiebung aus dem Wareneingang (vorher in `notes`,
    # also auf Bestell-PDF und -Mail).
    internal_notes: Optional[str] = None
    
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class ProductionPlanEntryUpdate(BaseModel):
    """Update DTO für Produktionsplan-Eintrag"""
    is_repeat_order: Optional[bool] = None
    anonymous_labels: Optional[bool] = None
    delivery_week: Optional[int] = None
    delivery_year: Optional[int] = None
    total_delivered: Optional[int] = None
    notes: Optional[str] = None
