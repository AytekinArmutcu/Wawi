"""
Article & Stock Models für das ERP-System
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from .enums import ArticleType, UnitOfMeasurement, MovementType


class ArticleVariant(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: Optional[str] = None
    article_number_7: Optional[str] = None
    
    # Property Hash für Duplikat-Erkennung
    property_hash: Optional[str] = None
    
    # Material
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None  # Material-Optik (Hauptauswahl)
    
    # Druck
    print_sides: Optional[str] = None
    color_count: Optional[str] = None
    print_motif: Optional[str] = None  # Druckmotiv (Hauptauswahl)
    
    # Maße (Standardmaße immer vorhanden)
    width: Optional[float] = None
    length: Optional[float] = None
    weight_per_1000: Optional[float] = None
    
    # Zusätzliche Maße (konfigurierbar pro Artikel)
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    
    # Preis
    unit_price: Optional[float] = None
    
    # Verbundmaterialien
    compound_materials: Optional[List[Dict[str, Any]]] = None
    
    # Dynamic Product Template (Form Builder)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Optional[Dict[str, Any]] = None
    
    additional_info: Optional[Dict[str, Any]] = {}


class Article(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    
    # Kategorisierung
    product_group: Optional[str] = None
    article_type: ArticleType = ArticleType.STOCK_ITEM
    
    # Beschreibung
    article_text: Optional[str] = None
    description: Optional[str] = None
    
    # Übersetzungen
    translations: Dict[str, Dict[str, str]] = {}
    
    variants: List[ArticleVariant] = []
    
    # Mengeneinheit
    unit_of_measurement: UnitOfMeasurement = UnitOfMeasurement.PIECE
    
    # Gewicht
    weight: Optional[float] = None
    
    # Lieferant
    supplier_id: Optional[str] = None
    
    # Preise
    purchase_price: Optional[float] = None
    sales_price: Optional[float] = None
    invoice_price: Optional[float] = None
    
    # Produkteigenschaften (ja/nein) - Material und Druck sind global immer aktiv
    has_material: bool = True
    has_printing: bool = True
    
    # Zusätzliche Maße (ja/nein) - pro Artikel konfigurierbar
    has_bottom_width: bool = False
    has_bottom_fold: bool = False
    has_header: bool = False
    has_side_pocket: bool = False
    has_folds: bool = False
    has_flap: bool = False
    
    # System-Felder
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ArticleCreate(BaseModel):
    name: str
    product_group: Optional[str] = None
    article_type: ArticleType = ArticleType.STOCK_ITEM
    article_text: Optional[str] = None
    description: Optional[str] = None
    translations: Dict[str, Dict[str, str]] = {}
    variants: List[ArticleVariant] = []
    unit_of_measurement: UnitOfMeasurement = UnitOfMeasurement.PIECE
    weight: Optional[float] = None
    supplier_id: Optional[str] = None
    purchase_price: Optional[float] = None
    sales_price: Optional[float] = None
    invoice_price: Optional[float] = None
    has_material: bool = True
    has_printing: bool = True
    has_bottom_width: bool = False
    has_bottom_fold: bool = False
    has_header: bool = False
    has_side_pocket: bool = False
    has_folds: bool = False
    has_flap: bool = False
    is_active: bool = True


class Stock(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    article_id: str
    variant_id: str = ""
    quantity: int = 0
    min_quantity: int = 0
    max_quantity: int = 0
    location: str = "default"
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StockMovement(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    article_id: str
    variant_id: str = ""
    movement_type: MovementType
    quantity: int
    reference: Optional[str] = None
    notes: Optional[str] = None
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class StockMovementCreate(BaseModel):
    article_id: str
    variant_id: str = ""
    movement_type: MovementType
    quantity: int
    reference: Optional[str] = None
    notes: Optional[str] = None
