"""
Supplier Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional
from datetime import datetime, timezone
import uuid

from .enums import PaymentTerms, PaymentMethod, BusinessLanguage
from .common import Address, AddressCreate, ContactPerson, ContactPersonCreate


class Supplier(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    supplier_number: str
    
    # Grunddaten
    name: str
    
    # Lieferantenadresse
    supplier_address: Optional[Address] = None
    
    # E-Mail-Adressen
    email_inquiries: Optional[EmailStr] = None
    email_orders: Optional[EmailStr] = None
    email_print_data: Optional[EmailStr] = None
    
    # Ansprechpartner
    contacts: List[ContactPerson] = []
    
    # Erweiterte Infos
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    language: BusinessLanguage = BusinessLanguage.GERMAN
    
    # DATEV: Kreditorenkonto für den Buchungsstapel (siehe Kunde/Debitor)
    datev_kreditor_account: Optional[str] = None

    # MwSt.
    #: USt-IdNr. des Lieferanten — Pflichtangabe bei innergemeinschaftlichem
    #: Erwerb und Grundlage für einen späteren Kreditoren-Stammdatenexport.
    vat_id: Optional[str] = None
    is_vat_free: bool = False
    
    # Lieferzeit (Wochen)
    delivery_time_min: Optional[int] = None
    delivery_time_max: Optional[int] = None
    
    # FOB zu DAP
    fob_to_dap: Optional[bool] = False
    
    # Notizen
    notes: Optional[str] = None
    
    # System-Felder
    is_active: bool = True
    #: Gesetzt, wenn der Satz pseudonymisiert wurde (AUDIT.md #18). Er muss
    #: **im Modell stehen**: die Endpunkte haengen an einem `response_model`
    #: und stripten das Feld sonst wieder weg - dieselbe Falle wie bei
    #: `merged_into` (CLAUDE.md 5.1c).
    geloescht_am: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class SupplierCreate(BaseModel):
    supplier_number: Optional[str] = None
    
    # Grunddaten
    name: str
    
    # Lieferantenadresse
    supplier_address: Optional[AddressCreate] = None
    
    # E-Mail-Adressen
    email_inquiries: Optional[EmailStr] = None
    email_orders: Optional[EmailStr] = None
    email_print_data: Optional[EmailStr] = None
    
    # Ansprechpartner
    contacts: List[ContactPersonCreate] = []
    
    # Erweiterte Infos
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    language: BusinessLanguage = BusinessLanguage.GERMAN
    
    # DATEV: Kreditorenkonto für den Buchungsstapel (siehe Kunde/Debitor)
    datev_kreditor_account: Optional[str] = None

    # MwSt.
    #: USt-IdNr. des Lieferanten — Pflichtangabe bei innergemeinschaftlichem
    #: Erwerb und Grundlage für einen späteren Kreditoren-Stammdatenexport.
    vat_id: Optional[str] = None
    is_vat_free: bool = False
    
    # Lieferzeit (Wochen)
    delivery_time_min: Optional[int] = None
    delivery_time_max: Optional[int] = None
    
    # FOB zu DAP
    fob_to_dap: Optional[bool] = False
    
    # Notizen
    notes: Optional[str] = None
    
    is_active: bool = True
