"""
Alle Enums für das ERP-System
"""
from enum import Enum


# ============================================================================
# USER ENUMS
# ============================================================================

class UserRole(str, Enum):
    ADMIN = "admin"
    EMPLOYEE = "employee"


# ============================================================================
# MUSTER (SAMPLE) ENUMS
# ============================================================================

class SampleMovementType(str, Enum):
    IN = "in"                  # Zubuchung (i.d.R. aus dem Wareneingang)
    OUT = "out"                # Entnahme (an Kunde geschickt / verbraucht)
    CORRECTION = "correction"  # Bestandskorrektur (Inventur, Fehlbuchung)


# ============================================================================
# INVOICE ENUMS
# ============================================================================

class InvoiceStatus(str, Enum):
    DRAFT = "draft"
    SENT = "sent"
    PAID = "paid"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"
    STORNIERT = "storniert"


class InvoiceType(str, Enum):
    OUTGOING = "outgoing"
    INCOMING = "incoming"


class EInvoiceFormat(str, Enum):
    XRECHNUNG = "xrechnung"
    ZUGFERD = "zugferd"


class DunningLevel(str, Enum):
    ZAHLUNGSERINNERUNG = "zahlungserinnerung"
    FIRST_REMINDER = "first_reminder"
    SECOND_REMINDER = "second_reminder"
    FINAL_NOTICE = "final_notice"
    LEGAL_ACTION = "legal_action"


#: Die Mahnstufe als Zahl (CLAUDE.md 5.6c): so steht sie im Mahnbrief in der
#: Spalte "Mahnstufe", und nach ihr richtet sich, welche Stufe in einem
#: Mahnlauf die hoechste ist. Einmal hier, damit Router und Vorlage dieselbe
#: Reihenfolge benutzen; die Oberflaeche zeigt weiter die Beschriftungen.
DUNNING_LEVEL_NUMBER = {
    "zahlungserinnerung": 1,
    "first_reminder": 2,
    "second_reminder": 3,
    "final_notice": 4,
    "legal_action": 5,
}


class CreditNoteReason(str, Enum):
    CANCELLATION = "cancellation"
    DISCOUNT = "discount"
    RETURN = "return"
    COMPLAINT = "complaint"
    CORRECTION = "correction"


class CreditNoteSettlementType(str, Enum):
    VERRECHNUNG = "verrechnung"      # Verrechnung mit Rechnung
    AUSZAHLUNG = "auszahlung"        # Auszahlung an Kunden


class CreditNoteSettlementStatus(str, Enum):
    OFFEN = "offen"                  # Noch nicht verrechnet/ausgezahlt
    VERRECHNET = "verrechnet"        # Mit einer Rechnung verrechnet
    AUSGEZAHLT = "ausgezahlt"        # An Kunden ausgezahlt


# ============================================================================
# COMMISSION ENUMS
# ============================================================================

class CommissionType(str, Enum):
    PERCENTAGE = "percentage"
    FIXED_AMOUNT = "fixed_amount"
    TIERED = "tiered"


# ============================================================================
# PAYMENT ENUMS
# ============================================================================

class PaymentTerms(str, Enum):
    IMMEDIATE = "immediate"
    NET_7 = "net_7"
    NET_14 = "net_14"
    NET_30 = "net_30"
    NET_60 = "net_60"
    #: Vorkasse (seit 2026-10-21): faellig mit dem Rechnungsdatum, kein Skonto
    #: (`routes/helpers/business.ZAHLUNGSZIEL_TAGE`, `get_skonto_config`).
    PREPAYMENT = "prepayment"


class PaymentMethod(str, Enum):
    BANK_TRANSFER = "bank_transfer"
    DIRECT_DEBIT = "direct_debit"
    CREDIT_CARD = "credit_card"
    CASH = "cash"
    PAYPAL = "paypal"
    CHECK = "check"


# ============================================================================
# ARTICLE ENUMS
# ============================================================================

class ArticleType(str, Enum):
    PACKAGING = "packaging"
    FREIGHT_COSTS = "freight_costs"
    STOCK_ITEM = "stock_item"
    SERVICE = "service"
    RAW_MATERIAL = "raw_material"
    FINISHED_GOODS = "finished_goods"
    OTHER = "other"


class UnitOfMeasurement(str, Enum):
    PIECE = "piece"
    THOUSAND_PIECES = "thousand_pieces"
    METER = "meter"
    SQUARE_METER = "square_meter"
    KILOGRAM = "kilogram"
    LITER = "liter"
    BOX = "box"
    PALLET = "pallet"
    PACKAGE = "package"


# ============================================================================
# PRODUCT PROPERTY ENUMS
# ============================================================================

class MaterialType(str, Enum):
    LDPE = "ldpe"
    HDPE = "hdpe"
    PP = "pp"
    PET = "pet"
    PAPER = "paper"
    CARDBOARD = "cardboard"
    BIODEGRADABLE = "biodegradable"
    RECYCLED = "recycled"
    OTHER = "other"


class MaterialFinish(str, Enum):
    TRANSPARENT = "transparent"
    OPAQUE = "opaque"
    MATTE = "matte"
    GLOSSY = "glossy"
    FROSTED = "frosted"


class PrintSides(str, Enum):
    NONE = "none"
    ONE_SIDED = "one_sided"
    TWO_SIDED = "two_sided"


class ColorCount(str, Enum):
    ZERO = "0"
    ONE = "1"
    TWO = "2"
    THREE = "3"
    FOUR = "4"
    FIVE_PLUS = "5+"


class PrintMotif(str, Enum):
    NONE = "none"
    LOGO = "logo"
    FULL_DESIGN = "full_design"
    TEXT_ONLY = "text_only"
    CUSTOM = "custom"


class DieCutType(str, Enum):
    NONE = "none"
    EURO_HOLE = "euro_hole"
    HANDLE = "handle"
    CUSTOM_SHAPE = "custom_shape"
    PERFORATION = "perforation"


class AdhesiveStrip(str, Enum):
    NONE = "none"
    PERMANENT = "permanent"
    RESEALABLE = "resealable"
    EASY_PEEL = "easy_peel"


class Bundling(str, Enum):
    NONE = "none"
    RUBBER_BAND = "rubber_band"
    SHRINK_WRAP = "shrink_wrap"
    PAPER_WRAP = "paper_wrap"
    BOX = "box"


class BoxType(str, Enum):
    NONE = "none"
    STANDARD = "standard"
    HEAVY_DUTY = "heavy_duty"
    CUSTOM = "custom"


class FillingType(str, Enum):
    NONE = "none"
    AUTOMATIC = "automatic"
    MANUAL = "manual"
    PRE_FILLED = "pre_filled"


class RollType(str, Enum):
    NONE = "none"
    CARDBOARD_CORE = "cardboard_core"
    PLASTIC_CORE = "plastic_core"
    CORELESS = "coreless"


class ZipClosure(str, Enum):
    NONE = "none"
    STANDARD = "standard"
    CHILD_RESISTANT = "child_resistant"
    EASY_OPEN = "easy_open"


class InlayType(str, Enum):
    NONE = "none"
    CARDBOARD = "cardboard"
    FOAM = "foam"
    PLASTIC = "plastic"
    CUSTOM = "custom"


class PackagingType(str, Enum):
    BAG = "bag"
    BOX = "box"
    SACK = "sack"
    WRAP = "wrap"
    POUCH = "pouch"
    ROLL = "roll"
    SHEET = "sheet"
    OTHER = "other"


# ============================================================================
# CUSTOMER/SUPPLIER ENUMS
# ============================================================================

class BusinessLanguage(str, Enum):
    GERMAN = "de"
    ENGLISH = "en"
    TURKISH = "tr"


class PalletType(str, Enum):
    EURO_PALLET = "euro_pallet"
    DISPOSABLE_PALLET = "disposable_pallet"
    BOTH = "both"


class ContactFunction(str, Enum):
    BUYER = "buyer"
    MANAGING_DIRECTOR = "managing_director"
    DEPARTMENT_HEAD = "department_head"
    ASSISTANT = "assistant"
    SALES_REP = "sales_rep"
    TECHNICAL = "technical"
    ACCOUNTING = "accounting"
    OTHER = "other"


# ============================================================================
# LOGISTICS ENUMS
# ============================================================================

class ShipmentStatus(str, Enum):
    PLANNED = "planned"
    CONFIRMED = "confirmed"
    IN_TRANSIT = "in_transit"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    DELAYED = "delayed"


class ShipmentType(str, Enum):
    OUTGOING = "outgoing"
    INCOMING = "incoming"
    RETURN = "return"
    TRANSFER = "transfer"
