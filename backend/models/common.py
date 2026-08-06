"""
Gemeinsame Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict, Any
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


# ============================================================================
# CONTACT MODELS
# ============================================================================

class ContactPerson(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    first_name: str
    last_name: str
    function: ContactFunction
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    mobile: Optional[str] = None
    notes: Optional[str] = None
    is_primary: bool = False


class ContactPersonCreate(BaseModel):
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
    """Anhang für Anfragen und Dokumente"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    file_type: str
    file_size: int
    file_data: str  # Base64-kodiert
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    uploaded_by: Optional[str] = None


# ============================================================================
# ITEM VARIANT MODEL
# ============================================================================

class ItemVariant(BaseModel):
    """Eine kalkulierbare Variante einer Position (Material x Staffelmenge x Verarbeitung x Druck x Verpackung)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    compound_materials: List[Dict[str, Any]] = []
    quantity: int = 0
    is_base: bool = False
    label: Optional[str] = None

    # Druck
    print_sides: Optional[str] = None
    color_count: Optional[str] = None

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
