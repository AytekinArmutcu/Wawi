"""
Muster (Sample) Models für das ERP-System

Musterartikel sind Exemplare, die aus dem Wareneingang zurückbehalten werden,
um sie Kunden als Musterbeispiel zu zeigen oder zuzuschicken. Der Versand an den
Kunden passiert offline – im System wird nur die Menge abgebucht.

Gruppierung: ein Eintrag je Artikel/Variante (``property_hash``), Mengen addieren
sich. Jede Zu-/Abbuchung wird als ``SampleMovement`` protokolliert.
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from .enums import SampleMovementType


class SampleArticle(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Gruppierungsschlüssel (generate_variant_property_hash über die Spezifikation)
    property_hash: str

    # Artikel-Referenz
    article_id: Optional[str] = None
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None

    # Musterbestand
    quantity: int = 0

    # Maße
    width: Optional[float] = None
    length: Optional[float] = None
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    dimensions: Optional[str] = None  # vorgerenderter Anzeigestring

    # Material
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    # Optik (transparent, weiss ...). Zaehlt wie das Druckmotiv zum
    # `property_hash`: zwei Muster koennen sich allein darin unterscheiden.
    # Seit 2026-12-09 gespeichert; aeltere Muster haben den Wert nicht.
    material_look: Optional[str] = None
    compound_materials: Optional[List[Dict[str, Any]]] = []

    # Druck
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None  # seit 2026-12-09, wie `material_look`
    weight_per_1000: Optional[float] = None

    # Dynamic Product Template (Form Builder)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Optional[Dict[str, Any]] = {}
    template_name: Optional[str] = None  # Produktart (für Filter, beim Buchen aufgelöst)

    # Herkunft
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    # Alle Kunden und Lieferanten, aus deren Ware zugebucht wurde (seit
    # 2026-12-09). `customer_id`/`supplier_id` oben bleiben die der ersten
    # Buchung. Hier stehen nur IDs - die Namen loest
    # `sample_service.fuer_anzeige` beim Lesen auf, kopiert werden sie nicht.
    # Aeltere Muster haben die Listen nicht; dort gilt allein die erste Buchung.
    customer_ids: List[str] = []
    supplier_ids: List[str] = []
    # Bestellungen, aus denen zugebucht wurde. Ein Muster kann über mehrere
    # Wareneingänge zusammenwachsen, deshalb eine Liste. Wahrheit bleiben die
    # Bewegungen (`sample_movements.source_order_number`) — hier steht die
    # denormalisierte Fassung für Filter und Suche.
    source_order_numbers: List[str] = []

    # Musterlager
    location: Optional[str] = None  # Lagerplatz, z.B. "Regal B / Fach 3"
    notes: Optional[str] = None

    # System-Felder
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SampleArticleRead(SampleArticle):
    """Ein Muster, wie die Oberflaeche es liest (seit 2026-12-09).

    Alles hier ist **abgeleitet** und wird nie gespeichert - deshalb ein
    eigenes Modell: `SampleArticle` geht als `dict()` in die Datenbank.
    `dimensions` wird beim Lesen ebenfalls neu aus den Zahlen gebildet
    (`sample_service.fuer_anzeige`).
    """
    #: Was die Zahlen der Masszeile bedeuten (`utils/format.masslegende`),
    #: leer, wenn sie fuer sich spricht.
    dimensions_legend: Optional[str] = None
    #: ``[{id, name}]`` - der Kunde der ersten Buchung zuerst.
    customers: List[Dict[str, Any]] = []
    suppliers: List[Dict[str, Any]] = []


class SampleArticleUpdate(BaseModel):
    """Nur die im Musterlager frei pflegbaren Felder."""
    location: Optional[str] = None
    notes: Optional[str] = None


class SampleMovement(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    sample_id: str
    movement_type: SampleMovementType
    quantity: int  # immer positiv, die Richtung steckt im movement_type
    quantity_after: Optional[int] = None  # Bestand nach der Buchung

    # Herkunft bei IN aus dem Wareneingang
    source_order_id: Optional[str] = None
    source_order_number: Optional[str] = None
    source_item_index: Optional[int] = None
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None

    # Ziel bei OUT
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    #: Bei IN: der Kunde, aus dessen Ware zugebucht wurde (seit 2026-12-09).
    #: Nur die ID - darueber findet die Auskunft nach Art. 15 die Zubuchung
    #: (`auskunft.KUNDE`). Ein eigenes Feld, damit `customer_id` das Ziel
    #: einer Entnahme bleibt. Aeltere Zubuchungen haben es nicht.
    origin_customer_id: Optional[str] = None

    note: Optional[str] = None
    created_by: Optional[str] = None
    #: Altbestand: bis 2026-09-09 stand hier die E-Mail-Adresse des
    #: Mitarbeiters (AUDIT.md #35). Neue Bewegungen fuellen das Feld nicht
    #: mehr - `created_by` traegt die ID. Das Feld bleibt im Modell, damit
    #: alte Bewegungen nicht beim Lesen wegvalidiert werden.
    created_by_email: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SampleMovementRead(SampleMovement):
    """Eine Bewegung mit dem Namen dessen, der gebucht hat.

    Der Name kommt beim Lesen aus `helpers.nutzer.mit_namen`; gespeichert wird
    nur die ID (CLAUDE.md 5.11).
    """
    created_by_name: Optional[str] = None


class SampleMovementCreate(BaseModel):
    movement_type: SampleMovementType
    quantity: int
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    note: Optional[str] = None


class SampleFromIncomingCreate(BaseModel):
    """Muster aus einer Wareneingangs-Position buchen."""
    order_id: str
    item_index: int
    quantity: int
    location: Optional[str] = None
    note: Optional[str] = None


class SampleFromPackingItemCreate(BaseModel):
    """Muster aus einer Packlisten-Position buchen.

    Anders als beim Wareneingang ist die Ware hier schon in der Logistik – die
    Mustermenge wird deshalb direkt von `quantity_production` abgezogen, statt
    als `sample_quantity` auf der Bestellposition mitzulaufen.
    """
    packing_item_id: str
    quantity: int
    location: Optional[str] = None
    note: Optional[str] = None
