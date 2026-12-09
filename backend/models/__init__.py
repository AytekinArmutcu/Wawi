"""
ERP Models Package - Re-exports all models for backward compatibility
"""

# Enums
from .enums import (
    UserRole, InvoiceStatus, InvoiceType, EInvoiceFormat,
    DunningLevel, DUNNING_LEVEL_NUMBER, CreditNoteReason, CreditNoteSettlementType, CreditNoteSettlementStatus, CommissionType, PaymentTerms, PaymentMethod,
    ArticleType, UnitOfMeasurement, MaterialType, MaterialFinish, PrintSides,
    ColorCount, PrintMotif, DieCutType, AdhesiveStrip, Bundling, BoxType,
    FillingType, RollType, ZipClosure, InlayType, PackagingType,
    BusinessLanguage, PalletType, ContactFunction, ShipmentStatus, ShipmentType,
    SampleMovementType
)

# Common Models
from .common import (
    Address, AddressCreate, DeliveryAddressCreate, ContactPerson, ContactPersonCreate,
    DeliveryPreferences, DeliveryPreferencesCreate, Attachment,
    CustomerFile, CustomerFileCreate, CustomerFileMeta
)

# User Models
from .user import (
    UserPermissions, UserCreate, UserLogin, User, UserUpdate
)

# Customer Models
from .customer import (
    Customer, CustomerCreate, CustomerHistory, CustomerHistoryCreate
)

# Supplier Models
from .supplier import (
    Supplier, SupplierCreate
)

# Article Models
from .article import (
    ArticleVariant, Article, ArticleCreate
)

# Lagerartikel (Lagerware) Models
from .stock_article import (
    StockArticle, StockArticleCreate, StockArticleUpdate, StockBookingCreate,
    normalize_variant_id
)

# Muster (Sample) Models
from .sample import (
    SampleArticle, SampleArticleRead, SampleArticleUpdate,
    SampleMovement, SampleMovementRead, SampleMovementCreate,
    SampleFromIncomingCreate, SampleFromPackingItemCreate
)

# Invoice Models
from .invoice import (
    InvoiceItem, InvoiceItemCreate, InvoiceResponse, Invoice, InvoiceCreate,
    CreditNote, CreditNoteCreate, CreditNoteItem, CreditNoteItemCreate,
    DunningProcess, DunningProcessCreate, DunningRun,
    CommissionPartner, CommissionPartnerCreate,
    Commission, CommissionCreate
)

# Logistics Models
from .logistics import (
    TransportProvider, TransportProviderCreate,
    TransportCalculation, TransportCalculationRequest,
    PackingItem, PackingItemCreate, PackingItemUpdate,
    RegisteredFreight, RegisteredFreightCreate, RegisteredFreightUpdate,
    FreightDocument,
    DeliveryNote, DeliveryNoteCreate, DeliveryNoteUpdate, DeliveryNoteItem
)

# Sales Models
from .sales import (
    MaterialAlternative,
    RptInfo, StaffedPrice, InquiryItem, SalesInquiry, SalesInquiryCreate,
    SalesFolder, SalesFolderCreate, SalesFolderUpdate,
    QuoteFolder, QuoteFolderCreate, QuoteFolderUpdate,
    ConfirmationFolder, ConfirmationFolderCreate, ConfirmationFolderUpdate,
    QuoteItem, SalesQuote, SalesQuoteCreate, SalesQuoteItemCreate,
    RunningSheetArticle, RunningSheet, RunningSheetCreate, OrderConfirmation,
    DecoratedArticle, DecoratedArticleCreate
)

# Purchase Models
from .purchase import (
    PurchaseFolder, PurchaseFolderCreate, PurchaseFolderUpdate,
    OrderFolder, OrderFolderCreate, OrderFolderUpdate,
    PurchaseInquiryItem, PurchaseInquiry, PurchaseInquiryCreate,
    PurchaseOrder, PurchaseOrderUpdate, ProductionPlanEntry, ProductionPlanEntryUpdate
)

# Settings Models
from .settings import (
    ProductPropertyOption, ProductSettings, CompanySettings, CompanySettingsCreate,
    NoteTemplate, NoteTemplateCreate, NoteTemplateUpdate,
    EmailAttachment, EmailAttachmentCreate, EmailAttachmentUpdate, DashboardStats
)

__all__ = [
    # Enums
    'UserRole', 'InvoiceStatus', 'InvoiceType', 'EInvoiceFormat',
    'DunningLevel', 'DUNNING_LEVEL_NUMBER', 'CreditNoteReason', 'CreditNoteSettlementType', 'CreditNoteSettlementStatus', 'CommissionType', 'PaymentTerms', 'PaymentMethod',
    'ArticleType', 'UnitOfMeasurement', 'MaterialType', 'MaterialFinish', 'PrintSides',
    'ColorCount', 'PrintMotif', 'DieCutType', 'AdhesiveStrip', 'Bundling', 'BoxType',
    'FillingType', 'RollType', 'ZipClosure', 'InlayType', 'PackagingType',
    'BusinessLanguage', 'PalletType', 'ContactFunction', 'ShipmentStatus', 'ShipmentType',
    'SampleMovementType',

    # Common
    'Address', 'AddressCreate', 'DeliveryAddressCreate', 'ContactPerson', 'ContactPersonCreate',
    'DeliveryPreferences', 'DeliveryPreferencesCreate', 'Attachment',
    'CustomerFile', 'CustomerFileCreate', 'CustomerFileMeta',
    
    # User
    'UserPermissions', 'UserCreate', 'UserLogin', 'User', 'UserUpdate',
    
    # Customer
    'Customer', 'CustomerCreate', 'CustomerHistory', 'CustomerHistoryCreate',
    
    # Supplier
    'Supplier', 'SupplierCreate',
    
    # Article
    'ArticleVariant', 'Article', 'ArticleCreate',

    # Lagerartikel (Lagerware)
    'StockArticle', 'StockArticleCreate', 'StockArticleUpdate', 'StockBookingCreate',
    'normalize_variant_id',

    # Muster (Sample)
    'SampleArticle', 'SampleArticleRead', 'SampleArticleUpdate',
    'SampleMovement', 'SampleMovementRead', 'SampleMovementCreate',
    'SampleFromIncomingCreate', 'SampleFromPackingItemCreate',

    # Invoice
    'InvoiceItem', 'InvoiceItemCreate', 'InvoiceResponse', 'Invoice', 'InvoiceCreate',
    'CreditNote', 'CreditNoteCreate', 'CreditNoteItem', 'CreditNoteItemCreate',
    'DunningProcess', 'DunningProcessCreate', 'DunningRun',
    'CommissionPartner', 'CommissionPartnerCreate',
    'Commission', 'CommissionCreate',
    
    # Logistics
    'TransportProvider', 'TransportProviderCreate',
    'TransportCalculation', 'TransportCalculationRequest',
    'PackingItem', 'PackingItemCreate', 'PackingItemUpdate',
    'RegisteredFreight', 'RegisteredFreightCreate', 'RegisteredFreightUpdate',
    'FreightDocument',
    'DeliveryNote', 'DeliveryNoteCreate', 'DeliveryNoteUpdate', 'DeliveryNoteItem',
    
    # Sales
    'MaterialAlternative',
    'RptInfo', 'StaffedPrice', 'InquiryItem', 'SalesInquiry', 'SalesInquiryCreate',
    'SalesFolder', 'SalesFolderCreate', 'SalesFolderUpdate',
    'QuoteFolder', 'QuoteFolderCreate', 'QuoteFolderUpdate',
    'ConfirmationFolder', 'ConfirmationFolderCreate', 'ConfirmationFolderUpdate',
    'QuoteItem', 'SalesQuote', 'SalesQuoteCreate', 'SalesQuoteItemCreate',
    'RunningSheetArticle', 'RunningSheet', 'RunningSheetCreate', 'OrderConfirmation',
    
    # Purchase
    'PurchaseFolder', 'PurchaseFolderCreate', 'PurchaseFolderUpdate',
    'OrderFolder', 'OrderFolderCreate', 'OrderFolderUpdate',
    'PurchaseInquiryItem', 'PurchaseInquiry', 'PurchaseInquiryCreate',
    'PurchaseOrder', 'PurchaseOrderUpdate', 'ProductionPlanEntry', 'ProductionPlanEntryUpdate',
    
    # Settings
    'ProductPropertyOption', 'ProductSettings', 'CompanySettings', 'CompanySettingsCreate',
    'NoteTemplate', 'NoteTemplateCreate', 'NoteTemplateUpdate',
    'EmailAttachment', 'EmailAttachmentCreate', 'EmailAttachmentUpdate', 'DashboardStats',
]
