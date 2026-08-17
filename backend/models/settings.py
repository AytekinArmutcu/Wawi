"""
Settings Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import List, Optional, Dict
from datetime import datetime, timezone
import uuid


class ProductPropertyOption(BaseModel):
    """Einzelne Option für eine Produkteigenschaft"""
    value: str
    label: str
    translations: Dict[str, str] = {}
    density: Optional[float] = None  # Materialdichte (g/cm³) - nur für material_types
    # Klischee-Faktor - nur für color_count_options: Klischees fallen je Farbe an,
    # der Betrag am Beleg wird damit multipliziert. Fehlt der Wert, gilt 1.
    cliche_multiplier: Optional[int] = None
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProductSettings(BaseModel):
    """Einstellungen für Produkteigenschaften.

    Nur noch drei globale Listen werden hier zentral verwaltet. Alle weiteren
    Produkt-Attribute (Bündelung, Verpackung, Inlay, Druckmotive, Stanzung, …)
    werden dynamisch über Product-Templates (Formular-Builder) gepflegt.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    material_types: List[ProductPropertyOption] = []
    material_look_options: List[ProductPropertyOption] = []
    print_sides_options: List[ProductPropertyOption] = []
    color_count_options: List[ProductPropertyOption] = []
    print_motif_options: List[ProductPropertyOption] = []

    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CompanySettings(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Grunddaten
    company_name: str
    legal_form: Optional[str] = None
    
    # Adresse
    street: str
    postal_code: str
    city: str
    country: str = "Deutschland"
    
    # Kontaktdaten
    phone: Optional[str] = None
    fax: Optional[str] = None
    email: Optional[EmailStr] = None
    website: Optional[str] = None
    
    # Geschäftsführung
    managing_director: Optional[str] = None
    
    # Steuerdaten
    tax_number: Optional[str] = None
    vat_id: Optional[str] = None
    tax_office: Optional[str] = None
    
    # Bankverbindung
    bank_name: Optional[str] = None
    iban: Optional[str] = None
    bic: Optional[str] = None
    
    # Handelsregister
    commercial_register: Optional[str] = None
    commercial_register_number: Optional[str] = None
    
    # Logo
    logo_url: Optional[str] = None
    logo_data: Optional[str] = None  # Base64 encoded logo image
    
    # System-Felder
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CompanySettingsCreate(BaseModel):
    company_name: str
    legal_form: Optional[str] = None
    street: str
    postal_code: str
    city: str
    country: str = "Deutschland"
    phone: Optional[str] = None
    fax: Optional[str] = None
    email: Optional[EmailStr] = None
    website: Optional[str] = None
    managing_director: Optional[str] = None
    tax_number: Optional[str] = None
    vat_id: Optional[str] = None
    tax_office: Optional[str] = None
    bank_name: Optional[str] = None
    iban: Optional[str] = None
    bic: Optional[str] = None
    commercial_register: Optional[str] = None
    commercial_register_number: Optional[str] = None
    logo_url: Optional[str] = None
    logo_data: Optional[str] = None  # Base64 encoded logo image


# ============================================================================
# NOTE TEMPLATES
# ============================================================================

class NoteTemplate(BaseModel):
    """Vordefinierte Notizen-Vorlagen für Einkaufsbestellungen"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    text: str
    category: str = "general"
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[str] = None
    updated_at: Optional[datetime] = None


class NoteTemplateCreate(BaseModel):
    name: str
    text: str
    category: str = "general"
    sort_order: int = 0


class NoteTemplateUpdate(BaseModel):
    name: Optional[str] = None
    text: Optional[str] = None
    category: Optional[str] = None
    is_active: Optional[bool] = None
    sort_order: Optional[int] = None


# ============================================================================
# EMAIL ATTACHMENTS
# ============================================================================

class EmailAttachment(BaseModel):
    """Feste E-Mail-Anhänge (AGB, DSGVO, etc.)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None  # Base64 encoded file content
    file_path: Optional[str] = None
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class EmailAttachmentCreate(BaseModel):
    name: str
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None  # Base64 encoded file content


class EmailAttachmentUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    filename: Optional[str] = None
    file_size: Optional[int] = None
    file_data: Optional[str] = None


# ============================================================================
# DASHBOARD
# ============================================================================

class DashboardStats(BaseModel):
    total_customers: int = 0
    total_suppliers: int = 0
    total_articles: int = 0
    total_invoices: int = 0
    pending_invoices: int = 0
    overdue_invoices: int = 0
    total_credit_notes: int = 0
    total_commissions: float = 0.0
    # Eingelagerte Stückzahl (Lagerware im Status `offen`) – siehe routes/dashboard.py
    warehouse_stock_quantity: int = 0
    # Lagerwaren, die leer oder unter ihrem Mindestbestand sind
    # (`logistics_service.stock_level`) – siehe routes/dashboard.py
    critical_stock_articles: int = 0
    revenue_this_month: float = 0.0
    outstanding_payments: float = 0.0
    recent_invoices: List[dict] = []
    top_customers: List[dict] = []
