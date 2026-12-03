"""
Supplier Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import List, Optional
from datetime import datetime, timezone
import uuid

from .enums import PaymentTerms, PaymentMethod, BusinessLanguage
from .common import Address, AddressCreate, ContactPerson, ContactPersonCreate


#: Hoechstlaenge der eigenen Kundennummer beim Lieferanten.
KUNDENNUMMER_BEIM_LIEFERANTEN_MAX = 40


def kundennummer_beim_lieferanten(wert) -> Optional[str]:
    """Unsere Kundennummer beim Lieferanten, bereinigt - oder ``None``.

    Der Lieferant vergibt sie ("7051"), sie steht auf dem Bestell-PDF im
    zweiten Kasten (CLAUDE.md 5.5g). Freier Text, aussen bereinigt,
    hoechstens ``KUNDENNUMMER_BEIM_LIEFERANTEN_MAX`` Zeichen; leer heisst
    "keine". Eine Zahl aus einem Formular gilt als Text.
    """
    if wert is None:
        return None
    if not isinstance(wert, (str, int)) or isinstance(wert, bool):
        raise ValueError("Die Kundennummer beim Lieferanten ist ein Text.")
    text = str(wert).strip()
    if not text:
        return None
    if len(text) > KUNDENNUMMER_BEIM_LIEFERANTEN_MAX:
        raise ValueError(
            "Die Kundennummer beim Lieferanten hat höchstens "
            f"{KUNDENNUMMER_BEIM_LIEFERANTEN_MAX} Zeichen.")
    return text


class Supplier(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    supplier_number: str
    
    # Grunddaten
    name: str
    
    # Lieferantenadresse
    supplier_address: Optional[Address] = None
    
    # E-Mail-Adressen
    #: Lesemodell: ohne Pruefung, wie beim Kunden (seit 2026-11-24,
    #: CLAUDE.md 5.10). Geprueft wird am Eingang (`SupplierCreate`).
    email_inquiries: Optional[str] = None
    email_orders: Optional[str] = None
    email_print_data: Optional[str] = None
    
    # Ansprechpartner
    contacts: List[ContactPerson] = []
    
    # Erweiterte Infos
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    payment_method: PaymentMethod = PaymentMethod.BANK_TRANSFER
    language: BusinessLanguage = BusinessLanguage.GERMAN
    
    # DATEV: Kreditorenkonto für den Buchungsstapel (siehe Kunde/Debitor)
    datev_kreditor_account: Optional[str] = None

    #: Unsere Kundennummer beim Lieferanten - steht auf dem Bestell-PDF
    #: (CLAUDE.md 5.5g). Im Lesemodell ohne Pruefung; `SupplierCreate` prueft.
    customer_number_at_supplier: Optional[str] = None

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

    #: Unsere Kundennummer beim Lieferanten (Bestell-PDF, CLAUDE.md 5.5g).
    customer_number_at_supplier: Optional[str] = None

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

    @field_validator("customer_number_at_supplier", mode="before")
    @classmethod
    def _kundennummer_beim_lieferanten(cls, v):
        return kundennummer_beim_lieferanten(v)
