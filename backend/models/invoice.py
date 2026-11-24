"""
Invoice, CreditNote & Dunning Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr, field_validator
from typing import Annotated, List, Optional, Dict, Any
from datetime import datetime, timezone
import uuid

from .enums import (
    InvoiceStatus, InvoiceType, PaymentTerms, 
    CreditNoteReason, DunningLevel, CommissionType
)
from .sales import kunden_artikelnummer


def positionsnummer_lesen(wert) -> Optional[int]:
    """Die Angebots-Positionsnummer einer gespeicherten Rechnungsposition -
    oder ``None``, nie ein Fehler.

    Die automatische Rechnung schreibt ihre Positionen als rohes dict
    (`warehouse._auto_create_outgoing_invoice`). Ein unlesbarer Wert liesse
    sonst `Invoice(**…)` scheitern, und die Rechnungsliste haengt an einem
    `response_model`: die Rechnung fiele stumm heraus (AUDIT.md #33).
    `InvoiceItemCreate` prueft streng.
    """
    if wert is None or isinstance(wert, bool):
        return None
    try:
        zahl = float(wert)
    except (TypeError, ValueError):
        return None
    return int(zahl) if zahl.is_integer() and zahl > 0 else None


class InvoiceItem(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Article reference
    article_id: Optional[str] = None
    article_name: str = ""
    article_number: Optional[str] = None
    description: Optional[str] = None

    # Quantity & Pricing
    quantity: float = 0
    price_per_1000: float = 0
    total_price: float = 0
    tax_rate: float = 19.0

    # Dimensions
    width: Optional[float] = None
    length: Optional[float] = None

    # Weight
    weight_per_1000: Optional[float] = None

    # Material
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None  # Material-Optik
    compound_materials: Optional[list] = None

    # Print
    print_sides: Optional[str] = None
    # **Kein `int`.** `color_count` ist der Wert einer Farbanzahl-Option aus
    # Einstellungen -> Produkt, und die darf ein Kuerzel sein ("fz", "fz2") —
    # genau darauf loest `resolve_cliche_multiplier` den Klischee-Faktor auf.
    # Alle uebrigen Modelle fuehren das Feld als `str`; hier stand ein `int`,
    # und damit scheiterte `Invoice(**dokument)` an jedem Beleg mit einem
    # solchen Kuerzel. Die Rechnungsliste haengt an einem `response_model` und
    # liess den Eintrag **stumm** verschwinden (AUDIT.md #33): die Rechnung war
    # angelegt, im System aber nicht mehr zu sehen.
    color_count: Optional[str] = None
    print_motif: Optional[str] = None  # Druckmotiv

    # Produkt-Template (dynamic properties)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}

    # Extra dimensions
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None

    # Cliche
    cliche_costs: Optional[float] = None

    # Decorations
    decorations: Optional[dict] = None

    # Artikelnummer des Kunden, aus der AB-Position uebernommen. Steht nicht auf
    # dem Rechnungs-PDF; die Gutschrift liest sie von hier (CLAUDE.md 5.6d).
    # Im Lesemodell ohne Pruefung, `InvoiceItemCreate` prueft.
    customer_article_number: Optional[str] = None

    # Angebots-Positionsnummer der AB-Position, aus der die Rechnungsposition
    # entstand (`helpers.angebotsposition`). Darueber findet
    # `helpers.bestellmengen_der_rechnung` die Bestellmenge auch bei zwei
    # Positionen desselben Produkts (CLAUDE.md 5.6d/5.6e); die Storno-Rechnung
    # kopiert sie mit.
    quote_position_number: Optional[int] = None

    @field_validator("quote_position_number", mode="before")
    @classmethod
    def _positionsnummer_lesen(cls, v):
        return positionsnummer_lesen(v)

    @property
    def net_amount(self) -> float:
        if self.total_price:
            return self.total_price
        if self.price_per_1000 and self.quantity:
            return (self.quantity / 1000) * self.price_per_1000
        return 0

    @property
    def tax_amount(self) -> float:
        return self.net_amount * (self.tax_rate / 100)

    @property
    def gross_amount(self) -> float:
        return self.net_amount + self.tax_amount


#: Geld und Mengen in **Eingabemodellen** (AUDIT.md #77): nie negativ.
#: Nicht an den Lesemodellen - ein Altbeleg mit negativem Wert risse sonst
#: die Uebersicht mit, und die Storno-Positionen sind negativ.
#: `NaN`/`Infinity` lehnt schon `utils/strenges_json.py` ab.
Betrag = Annotated[float, Field(ge=0)]
Steuersatz = Annotated[float, Field(ge=0, le=100)]


class InvoiceItemCreate(BaseModel):
    article_id: Optional[str] = None
    article_name: str = ""
    article_number: Optional[str] = None
    description: Optional[str] = None
    quantity: Betrag = 0
    price_per_1000: Betrag = 0
    total_price: Optional[Betrag] = None
    tax_rate: Steuersatz = 19.0
    width: Optional[float] = None
    length: Optional[float] = None
    weight_per_1000: Optional[float] = None
    material: Optional[str] = None
    material_thickness: Optional[float] = None
    material_look: Optional[str] = None
    compound_materials: Optional[list] = None
    print_sides: Optional[str] = None
    color_count: Optional[str] = None   # Optionswert, kein Zahlenwert (s. InvoiceItem)
    print_motif: Optional[str] = None
    bottom_width: Optional[float] = None
    bottom_fold: Optional[float] = None
    header_size: Optional[float] = None
    side_pocket: Optional[float] = None
    folds: Optional[float] = None
    flap: Optional[float] = None
    cliche_costs: Optional[Betrag] = None
    decorations: Optional[dict] = None
    # Produkt-Template (dynamic properties)
    template_id: Optional[str] = None
    template_version: Optional[int] = None
    template_values: Dict[str, Any] = {}
    # Artikelnummer des Kunden (s. InvoiceItem)
    customer_article_number: Optional[str] = None
    # Angebots-Positionsnummer (s. InvoiceItem)
    quote_position_number: Optional[int] = None

    @field_validator("customer_article_number", mode="before")
    @classmethod
    def _kunden_artikelnummer(cls, v):
        return kunden_artikelnummer(v)


def liefermenge(wert) -> Optional[int]:
    """Eine Liefermenge an der Gutschriftsposition in Stueck - oder ``None``.

    Ganze Zahl ab 0. Leer (``None``, ``""``) heisst "nicht angegeben"; eine
    Kommazahl mit Nachkommastellen, eine negative Zahl, ein Wahrheitswert oder
    ein Text, der keine Zahl ist, gibt 422. Ziffern als Text ("47600") kommen
    aus Formularfeldern und gelten als Zahl.
    """
    if wert is None:
        return None
    if isinstance(wert, bool):
        raise ValueError("Die Liefermenge ist eine ganze Zahl in Stück.")
    if isinstance(wert, str):
        text = wert.strip()
        if not text:
            return None
        if not (text.isascii() and text.isdigit()):
            raise ValueError("Die Liefermenge ist eine ganze Zahl in Stück.")
        return int(text)
    if isinstance(wert, float):
        if not wert.is_integer():
            raise ValueError("Die Liefermenge ist eine ganze Zahl in Stück.")
        wert = int(wert)
    if not isinstance(wert, int):
        raise ValueError("Die Liefermenge ist eine ganze Zahl in Stück.")
    if wert < 0:
        raise ValueError("Die Liefermenge ist nicht negativ.")
    return wert


class CreditNoteItem(InvoiceItem):
    """Position einer Gutschrift (CLAUDE.md 5.6d).

    Die Rechnungsposition plus die beiden Liefermengen, die nur auf dem
    Gutschrift-PDF stehen ("Liefermenge laut Rechnung", "tatsaechliche
    Liefermenge"), und der Verweis auf die Rechnungsposition, aus der sie
    entstand - ueber sie findet das PDF die Bestellmenge in der AB
    (`helpers.bestellmengen_der_rechnung`). Die Rechnung bekommt diese
    Felder bewusst nicht.
    """
    invoiced_quantity: Optional[int] = None
    actual_quantity: Optional[int] = None
    invoice_item_id: Optional[str] = None


class CreditNoteItemCreate(InvoiceItemCreate):
    invoiced_quantity: Optional[int] = None
    actual_quantity: Optional[int] = None
    invoice_item_id: Optional[str] = None

    @field_validator("invoiced_quantity", "actual_quantity", mode="before")
    @classmethod
    def _liefermenge(cls, v):
        return liefermenge(v)


class InvoiceResponse(BaseModel):
    id: str
    invoice_number: str
    invoice_type: InvoiceType
    status: InvoiceStatus = InvoiceStatus.DRAFT

    customer_id: Optional[str] = None
    supplier_id: Optional[str] = None

    invoice_date: datetime
    due_date: datetime
    payment_terms: PaymentTerms = PaymentTerms.NET_30

    items: List[InvoiceItem] = []

    net_total: float
    tax_total: float
    gross_total: float

    notes: Optional[str] = None
    internal_reference: Optional[str] = None

    # New fields
    delivery_note_number: Optional[str] = None
    ordered_by: Optional[str] = None
    ordered_date: Optional[datetime] = None
    customer_vat_id: Optional[str] = None
    delivery_terms: Optional[str] = None
    payment_method_text: Optional[str] = None
    delivery_address_name: Optional[str] = None
    delivery_address_street: Optional[str] = None
    delivery_address_city: Optional[str] = None
    delivery_address_country: Optional[str] = None
    foil_weight: Optional[str] = None
    order_confirmation_id: Optional[str] = None
    order_confirmation_number: Optional[str] = None
    sales_quote_id: Optional[str] = None
    quote_number: Optional[str] = None
    order_number: Optional[str] = None
    customer_name: Optional[str] = None
    freight_id: Optional[str] = None
    # Fracht. Ein **Belegfeld**, keine Position: sie gehoert zur Lieferung, nicht
    # zu einer einzelnen Ware. Umsatzsteuerlich ist sie eine Nebenleistung und
    # teilt das Schicksal der Hauptleistung — bei gemischten Steuersaetzen teilt
    # `pricing.transport_lines` den Betrag im Verhaeltnis der Nettobetraege auf.
    transport_costs: Optional[float] = None
    transport_provider: Optional[str] = None

    pdf_generated: bool = False
    zugferd_generated: bool = False

    # E-Rechnung: wird beim Lesen geprüft, nicht gespeichert. Fehlt etwas,
    # kommt das PDF ohne factur-x.xml und der Versand wird abgelehnt.
    einvoice_ready: bool = True
    einvoice_errors: List[str] = []

    # Storno-Referenz
    storno_of_invoice_id: Optional[str] = None
    storno_of_invoice_number: Optional[str] = None
    storno_invoice_id: Optional[str] = None
    storno_invoice_number: Optional[str] = None
    is_storno: bool = False

    # Skonto & Zahlungsdetails
    skonto_days: Optional[int] = None              # z.B. 14 Tage
    skonto_percentage: Optional[float] = None      # z.B. 2.0 (%)
    skonto_deadline: Optional[str] = None          # Berechnetes Skonto-Fälligkeitsdatum (ISO)

    # Zahlungsdokumentation
    paid_date: Optional[str] = None                # Datum der Zahlung
    paid_amount: Optional[float] = None            # Tatsächlich gezahlter Betrag
    skonto_applied: bool = False                   # Wurde Skonto abgezogen?
    skonto_amount: Optional[float] = None          # Skonto-Betrag
    payment_deviation_reason: Optional[str] = None # Grund für Abweichung (skonto, gutschrift, sonstige)
    payment_notes: Optional[str] = None            # Freitext-Notiz zur Zahlung
    applied_credit_note_ids: List[str] = []        # Angewandte Gutschrift-IDs
    payments: List[dict] = []                      # Teilzahlungen: [{date, amount, skonto_applied, notes}]

    # Vorkasse-Felder
    is_vorkasse: bool = False                         # Ist dies eine Vorkasse-Rechnung?
    vorkasse_amount: Optional[float] = None           # Gezahlter Vorauszahlungsbetrag
    vorkasse_invoice_id: Optional[str] = None         # ID der Vorkasse-Rechnung (bei Schlussrechnung)
    vorkasse_invoice_number: Optional[str] = None     # Nummer der Vorkasse-Rechnung
    is_final_invoice: bool = False                    # Schlussrechnung nach Wareneingang?
    final_amount: Optional[float] = None              # Tatsächlicher Warenwert (nach Lieferung)
    vorkasse_difference: Optional[float] = None       # Differenz: final_amount - vorkasse_amount

    created_by: str
    created_at: datetime
    updated_at: datetime


class Invoice(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    invoice_number: str
    invoice_type: InvoiceType
    status: InvoiceStatus = InvoiceStatus.DRAFT

    customer_id: Optional[str] = None
    supplier_id: Optional[str] = None

    invoice_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    due_date: datetime
    payment_terms: PaymentTerms = PaymentTerms.NET_30

    items: List[InvoiceItem] = []

    notes: Optional[str] = None
    internal_reference: Optional[str] = None

    # New fields
    delivery_note_number: Optional[str] = None
    ordered_by: Optional[str] = None
    ordered_date: Optional[datetime] = None
    customer_vat_id: Optional[str] = None
    delivery_terms: Optional[str] = None
    payment_method_text: Optional[str] = None
    delivery_address_name: Optional[str] = None
    delivery_address_street: Optional[str] = None
    delivery_address_city: Optional[str] = None
    delivery_address_country: Optional[str] = None
    foil_weight: Optional[str] = None
    order_confirmation_id: Optional[str] = None
    order_confirmation_number: Optional[str] = None
    sales_quote_id: Optional[str] = None
    quote_number: Optional[str] = None
    order_number: Optional[str] = None
    customer_name: Optional[str] = None
    freight_id: Optional[str] = None
    # Fracht. Ein **Belegfeld**, keine Position: sie gehoert zur Lieferung, nicht
    # zu einer einzelnen Ware. Umsatzsteuerlich ist sie eine Nebenleistung und
    # teilt das Schicksal der Hauptleistung — bei gemischten Steuersaetzen teilt
    # `pricing.transport_lines` den Betrag im Verhaeltnis der Nettobetraege auf.
    transport_costs: Optional[float] = None
    transport_provider: Optional[str] = None

    pdf_generated: bool = False
    zugferd_generated: bool = False

    # Storno-Referenz: Verknüpfung zwischen Original und Storno-Rechnung
    storno_of_invoice_id: Optional[str] = None       # Bei Storno-Rechnung: ID der Original-Rechnung
    storno_of_invoice_number: Optional[str] = None    # Bei Storno-Rechnung: Nummer der Original-Rechnung
    storno_invoice_id: Optional[str] = None           # Bei Original: ID der zugehörigen Storno-Rechnung
    storno_invoice_number: Optional[str] = None       # Bei Original: Nummer der zugehörigen Storno-Rechnung
    is_storno: bool = False                           # True wenn dies eine Storno-Rechnung ist

    # Skonto & Zahlungsdetails (InvoiceResponse)
    skonto_days: Optional[int] = None
    skonto_percentage: Optional[float] = None
    skonto_deadline: Optional[str] = None
    paid_date: Optional[str] = None
    paid_amount: Optional[float] = None
    skonto_applied: bool = False
    skonto_amount: Optional[float] = None
    payment_deviation_reason: Optional[str] = None
    payment_notes: Optional[str] = None
    applied_credit_note_ids: List[str] = []
    payments: List[dict] = []

    # Vorkasse-Felder (InvoiceResponse)
    is_vorkasse: bool = False
    vorkasse_amount: Optional[float] = None
    vorkasse_invoice_id: Optional[str] = None
    vorkasse_invoice_number: Optional[str] = None
    is_final_invoice: bool = False
    final_amount: Optional[float] = None
    vorkasse_difference: Optional[float] = None

    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def net_total(self) -> float:
        return sum(item.net_amount for item in self.items)

    @property
    def tax_total(self) -> float:
        return sum(item.tax_amount for item in self.items)

    @property
    def gross_total(self) -> float:
        return sum(item.gross_amount for item in self.items)


class InvoiceCreate(BaseModel):
    invoice_type: InvoiceType
    customer_id: Optional[str] = None
    supplier_id: Optional[str] = None
    due_date: Optional[datetime] = None
    payment_terms: PaymentTerms = PaymentTerms.NET_30
    items: List[InvoiceItemCreate]
    notes: Optional[str] = None
    internal_reference: Optional[str] = None
    delivery_note_number: Optional[str] = None
    ordered_by: Optional[str] = None
    ordered_date: Optional[datetime] = None
    customer_vat_id: Optional[str] = None
    delivery_terms: Optional[str] = None
    payment_method_text: Optional[str] = None
    delivery_address_name: Optional[str] = None
    delivery_address_street: Optional[str] = None
    delivery_address_city: Optional[str] = None
    delivery_address_country: Optional[str] = None
    foil_weight: Optional[str] = None
    order_confirmation_id: Optional[str] = None
    order_confirmation_number: Optional[str] = None
    sales_quote_id: Optional[str] = None
    quote_number: Optional[str] = None
    order_number: Optional[str] = None
    customer_name: Optional[str] = None
    freight_id: Optional[str] = None
    # Fracht. Ein **Belegfeld**, keine Position: sie gehoert zur Lieferung, nicht
    # zu einer einzelnen Ware. Umsatzsteuerlich ist sie eine Nebenleistung und
    # teilt das Schicksal der Hauptleistung — bei gemischten Steuersaetzen teilt
    # `pricing.transport_lines` den Betrag im Verhaeltnis der Nettobetraege auf.
    transport_costs: Optional[Betrag] = None
    transport_provider: Optional[str] = None

    # Das Formular schickt ein leeres "Bestellt am" als "" - das heisst "keins".
    # Ohne das scheiterte jede neue Rechnung ohne dieses Datum mit 422
    # (seit 2026-11-10, wie `rechnungsdaten_leeren` am PUT).
    @field_validator("ordered_date", "due_date", mode="before")
    @classmethod
    def _leeres_datum(cls, v):
        return None if isinstance(v, str) and not v.strip() else v


class CreditNote(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    credit_note_number: str
    original_invoice_id: str
    original_invoice_number: Optional[str] = None
    reason: CreditNoteReason
    status: InvoiceStatus = InvoiceStatus.DRAFT

    customer_id: str
    #: Nur in der Antwort: `helpers/kunden.mit_kundennamen` legt den Namen aus
    #: dem Stamm daneben (seit 2026-11-24). Gespeichert wird er nie
    #: (`create_credit_note` schreibt ohne das Feld); ein Altbeleg, der ihn
    #: traegt, behaelt ihn.
    customer_name: Optional[str] = None

    credit_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    items: List[CreditNoteItem] = []
    transport_costs: Optional[float] = None
    transport_provider: Optional[str] = None

    reason_description: Optional[str] = None
    notes: Optional[str] = None

    # Verrechnungsart & Status
    settlement_type: Optional[str] = None          # verrechnung / auszahlung
    settlement_status: str = "offen"               # offen / verrechnet / ausgezahlt
    settled_invoice_id: Optional[str] = None       # ID der verrechneten Rechnung
    settled_invoice_number: Optional[str] = None   # Nummer der verrechneten Rechnung
    settled_date: Optional[str] = None             # Datum der Verrechnung/Auszahlung

    pdf_generated: bool = False

    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def net_total(self) -> float:
        return sum(item.net_amount for item in self.items)

    @property
    def tax_total(self) -> float:
        return sum(item.tax_amount for item in self.items)

    @property
    def gross_total(self) -> float:
        return sum(item.gross_amount for item in self.items)


class CreditNoteCreate(BaseModel):
    original_invoice_id: str
    reason: CreditNoteReason
    items: List[CreditNoteItemCreate]
    reason_description: Optional[str] = None
    notes: Optional[str] = None
    settlement_type: Optional[str] = None   # verrechnung / auszahlung
    # Die Fracht wird mit gutgeschrieben - sonst schriebe eine Vollgutschrift
    # weniger gut, als die Rechnung gefordert hat (CLAUDE.md 5.6b).
    transport_costs: Optional[Betrag] = None
    transport_provider: Optional[str] = None



class DunningProcess(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    dunning_number: Optional[str] = None
    invoice_id: str
    invoice_number: Optional[str] = None
    customer_id: str
    customer_name: Optional[str] = None
    dunning_level: DunningLevel
    dunning_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    due_amount: float = 0.0
    dunning_fee: float = 0.0
    interest_amount: float = 0.0
    days_overdue: int = 0
    status: str = "sent"
    notes: Optional[str] = None
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Mahnlauf je Kunde (CLAUDE.md 5.6c). Altbestand und der Einzel-Endpunkt
    # `POST /dunning-processes` lassen alle drei leer.
    #: Der Lauf, in dem diese Mahnung steht - sein Brief ist auch ihr PDF.
    dunning_run_id: Optional[str] = None
    #: Zahlungsfrist des Briefs, beim Anlegen gespeichert: das PDF zeigt
    #: spaeter dasselbe Datum.
    payment_deadline: Optional[datetime] = None
    #: Was beim Anlegen schon bezahlt war (`invoice.paid_amount`). Der Brief
    #: ist ein Kontoauszug zum Datum des Laufs; eine spaetere Zahlung aendert
    #: ihn nicht.
    paid_amount: Optional[float] = None


class DunningProcessCreate(BaseModel):
    invoice_id: str
    dunning_level: DunningLevel
    dunning_fee: Betrag = 0.0
    notes: Optional[str] = None


class DunningRun(BaseModel):
    """Ein Mahnlauf: **ein** Brief an einen Kunden ueber alle Rechnungen, die
    darin gemahnt werden (CLAUDE.md 5.6c).

    Der Lauf traegt keine eigene Belegnummer - die Mahnungen darin
    (`dunning_processes`, je Rechnung eine) behalten ihre MH-Nummer. Kein
    Betrag am Lauf: die Zahlen kommen beim Drucken aus den Rechnungen
    (`helpers/betraege.invoice_totals`) und aus den Mahnungen.
    """
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    customer_id: str
    customer_name: Optional[str] = None
    dunning_ids: List[str] = Field(default_factory=list)
    invoice_ids: List[str] = Field(default_factory=list)
    #: Datum des Briefs (deutscher Kalendertag, 00:00 UTC gespeichert).
    run_date: datetime
    #: `run_date` + `DUNNING_INTERVAL_DAYS`.
    payment_deadline: datetime
    #: Die hoechste Stufe im Lauf - nach ihr richten sich Titel, Text und
    #: Tabellenform des Briefs.
    level: DunningLevel
    created_by: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CommissionPartner(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    company: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None
    vat_id: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    commission_type: CommissionType = CommissionType.PERCENTAGE
    commission_rate_new: float = 3.0
    commission_rate_existing: float = 1.0
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    # Gesetzt, wenn der Satz pseudonymisiert ist (AUDIT.md #85). Muss im
    # Modell stehen, sonst strippt das `response_model` es weg.
    geloescht_am: Optional[str] = None


class CommissionPartnerCreate(BaseModel):
    name: str
    company: Optional[str] = None
    street: Optional[str] = None
    house_number: Optional[str] = None
    postal_code: Optional[str] = None
    city: Optional[str] = None
    vat_id: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    commission_type: CommissionType = CommissionType.PERCENTAGE
    commission_rate_new: float = 3.0
    commission_rate_existing: float = 1.0
    is_active: bool = True


class Commission(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    partner_id: str
    invoice_id: str
    customer_id: str
    #: Nur in der Antwort (`helpers/kunden.mit_kundennamen`, seit 2026-11-24),
    #: nie im Dokument.
    customer_name: Optional[str] = None
    commission_amount: float
    commission_rate: float
    invoice_amount: float
    commission_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    period_start: datetime
    period_end: datetime
    status: str = "calculated"
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class CommissionCreate(BaseModel):
    partner_id: str
    invoice_id: str
    commission_rate: Optional[float] = None
