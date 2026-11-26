"""
Article Models für das ERP-System
"""
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any
from datetime import datetime, timezone
import unicodedata
import uuid

from .enums import ArticleType, UnitOfMeasurement


#: Hoechstlaenge der Warennummer (Zolltarifnummer). Die KN-Nummer hat acht,
#: der TARIC zehn Stellen; dazu Gliederung und ein Kuerzel davor ("PE 3923 21
#: 00", "Kraft 4819 30 00") - 40 Zeichen wie bei der Artikelnummer.
WARENNUMMER_MAX = 40


def _steuerzeichen(zeichen: str) -> bool:
    """Steuer- und unsichtbare Zeichen (Unicode-Kategorie C, Zeilentrenner):
    ein Tab oder ein Leerzeichen der Breite null saehe im Beleg aus wie eine
    andere Nummer. Dieselbe Regel wie bei der Artikelnummer
    (`routes/helpers/artikelnummer.py`)."""
    kategorie = unicodedata.category(zeichen)
    return kategorie.startswith("C") or kategorie in ("Zl", "Zp")


def warennummer(wert) -> Optional[str]:
    """Die Warennummer (Zolltarif) eines Produkts, bereinigt - oder ``None``.

    Freier Text seit 2026-10-21 ("PE 3923 21 00"; vorher nur Ziffern und
    Leerzeichen bis 20 Zeichen): aussen bereinigt, hoechstens
    ``WARENNUMMER_MAX`` Zeichen, keine Steuer- oder unsichtbaren Zeichen;
    leer heisst "keine". Alles andere ist ein ``ValueError`` (in den Modellen
    ein 422). Steht auf Lieferschein, AB, Gutschrift und Storno (CLAUDE.md
    5.15, 5.5h).
    """
    if wert is None:
        return None
    if isinstance(wert, bool) or not isinstance(wert, (str, int)):
        raise ValueError("Die Warennummer ist ein Text.")
    text = str(wert).strip()
    if not text:
        return None
    if len(text) > WARENNUMMER_MAX:
        raise ValueError(f"Die Warennummer hat höchstens {WARENNUMMER_MAX} Zeichen.")
    if any(_steuerzeichen(z) for z in text):
        raise ValueError("Die Warennummer darf keine Steuer- oder unsichtbaren Zeichen "
                         "(Tab, Zeilenumbruch …) enthalten.")
    return text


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

    # Warennummer (Zolltarif), steht auf dem Lieferschein. Im Lesemodell ohne
    # Pruefung - geprueft wird beim Schreiben (`ArticleCreate`).
    customs_tariff_number: Optional[str] = None
    
    # Lieferant
    supplier_id: Optional[str] = None
    
    # Preise
    purchase_price: Optional[float] = None
    sales_price: Optional[float] = None
    invoice_price: Optional[float] = None
    
    # Produkteigenschaften (ja/nein) - Material und Druck sind global immer aktiv
    has_material: bool = True
    has_printing: bool = True
    # Hat das Produkt eine Laenge? Meterware (Folie auf Rolle) hat nur eine
    # Breite. Steuert nur, ob die Formulare das Feld zeigen; Altbestand ohne
    # Feld hat eine (seit 2026-11-26).
    has_length: bool = True
    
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
    customs_tariff_number: Optional[str] = None
    supplier_id: Optional[str] = None
    purchase_price: Optional[float] = None
    sales_price: Optional[float] = None
    invoice_price: Optional[float] = None
    has_material: bool = True
    has_printing: bool = True
    has_length: bool = True
    has_bottom_width: bool = False
    has_bottom_fold: bool = False
    has_header: bool = False
    has_side_pocket: bool = False
    has_folds: bool = False
    has_flap: bool = False
    is_active: bool = True

    @field_validator("customs_tariff_number", mode="before")
    @classmethod
    def _warennummer(cls, v):
        return warennummer(v)
