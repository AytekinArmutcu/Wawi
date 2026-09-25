"""
Customer Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional
from datetime import datetime, timezone
import uuid

from .enums import PaymentTerms, PaymentMethod, BusinessLanguage, PalletType
from .common import Address, AddressCreate, ContactPerson, ContactPersonCreate


class Customer(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_number: str
    customer_type: str = "kunde"  # "interessent" or "kunde"
    
    # Grunddaten
    company: Optional[str] = None
    first_name: str
    last_name: str
    
    # Adressen
    billing_address: Optional[Address] = None
    delivery_addresses: List[Address] = []
    
    # E-Mail-Adressen
    email_order_confirmation: Optional[EmailStr] = None
    email_invoices: Optional[EmailStr] = None
    
    # Ansprechpartner
    contacts: List[ContactPerson] = []
    
    # Erweiterte Infos
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    vat_id: Optional[str] = None
    language: BusinessLanguage = BusinessLanguage.GERMAN
    
    # Vertreter: die **ID** des Handelsvertreters (`commission_partners.id`)
    # oder "ICH". Bis 2026-09-25 stand hier sein Name - nach einer Umbenennung
    # oder Loeschung blieb der alte stehen. Altbestand, der sich keinem
    # Partner zuordnen liess, traegt weiter den Namen
    # (`scripts/migrate_vertreter_ids.py`).
    sales_representative: Optional[str] = None
    # Nur Anzeige, beim Lesen daneben gelegt (`customers.mit_vertreternamen`),
    # nie gespeichert - wie `created_by_name` (CLAUDE.md 5.11).
    sales_representative_name: Optional[str] = None
    
    # Lieferpräferenzen
    delivery_times: Optional[str] = None
    has_loading_dock: bool = False
    max_pallet_height: Optional[float] = None
    pallet_type: PalletType = PalletType.EURO_PALLET
    neutral_labels: bool = False
    frei_haus: bool = False
    
    # DATEV
    #: Debitorenkonto für den Buchungsstapel. Wird beim Export fortlaufend
    #: vorbelegt und dann fest gespeichert, damit die Nummer stabil bleibt.
    datev_debitor_account: Optional[str] = None

    # MwSt.
    is_vat_free: bool = False
    
    # Lager-Kunde (genau einer systemweit)
    is_internal_warehouse: bool = False
    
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


class CustomerCreate(BaseModel):
    customer_number: Optional[str] = None
    customer_type: str = "kunde"  # "interessent" or "kunde"
    
    # Grunddaten
    company: Optional[str] = None
    first_name: str
    last_name: str
    
    # Adressen
    billing_address: Optional[AddressCreate] = None
    delivery_addresses: List[AddressCreate] = []
    
    # E-Mail-Adressen
    email_order_confirmation: Optional[EmailStr] = None
    email_invoices: Optional[EmailStr] = None
    
    # Ansprechpartner
    contacts: List[ContactPersonCreate] = []
    
    # Erweiterte Infos
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    vat_id: Optional[str] = None
    language: BusinessLanguage = BusinessLanguage.GERMAN
    
    # Vertreter
    sales_representative: Optional[str] = None
    
    # Lieferpräferenzen
    delivery_times: Optional[str] = None
    has_loading_dock: bool = False
    max_pallet_height: Optional[float] = None
    pallet_type: PalletType = PalletType.EURO_PALLET
    neutral_labels: bool = False
    frei_haus: bool = False
    
    # DATEV
    #: Debitorenkonto für den Buchungsstapel. Wird beim Export fortlaufend
    #: vorbelegt und dann fest gespeichert, damit die Nummer stabil bleibt.
    datev_debitor_account: Optional[str] = None

    # MwSt.
    is_vat_free: bool = False
    
    # Lager-Kunde (genau einer systemweit)
    is_internal_warehouse: bool = False
    
    # Notizen
    notes: Optional[str] = None
    
    is_active: bool = True


class CustomerHistory(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_id: str
    interaction_type: str  # "email", "phone", "meeting", "order", "complaint", "note"
    subject: str
    description: str
    user_id: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CustomerHistoryCreate(BaseModel):
    customer_id: str
    interaction_type: str
    subject: str
    description: str
