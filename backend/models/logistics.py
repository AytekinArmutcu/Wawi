"""
Logistics Models - Packliste, Angemeldete Fracht, Lieferschein
"""
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Dict, Any, Literal
from datetime import datetime, timezone
import uuid


# ============================================================================
# TRANSPORT (kept from old model)
# ============================================================================

class TransportProvider(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    code: str
    base_cost: float = 0.0
    cost_per_kg: float = 0.0
    cost_per_km: float = 0.0
    max_weight: float = 30.0
    max_dimensions: Dict[str, float] = {"length": 120, "width": 60, "height": 60}
    delivery_time_days: int = 1
    is_active: bool = True
    api_credentials: Optional[Dict[str, str]] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TransportProviderCreate(BaseModel):
    name: str
    code: str
    base_cost: float = 0.0
    cost_per_kg: float = 0.0
    cost_per_km: float = 0.0
    max_weight: float = 30.0
    max_dimensions: Dict[str, float] = {"length": 120, "width": 60, "height": 60}
    delivery_time_days: int = 1
    is_active: bool = True
    api_credentials: Optional[Dict[str, str]] = None


class TransportCalculation(BaseModel):
    from_postal_code: str
    to_postal_code: str
    weight: float
    dimensions: Dict[str, float]
    transport_provider_id: str
    estimated_cost: float
    estimated_delivery_days: int
    calculation_date: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class TransportCalculationRequest(BaseModel):
    from_postal_code: str
    to_postal_code: str
    weight: float
    dimensions: Dict[str, float]
    transport_provider_id: Optional[str] = None


# ============================================================================
# PACKLISTE (Packing List)
# ============================================================================

class PackingItem(BaseModel):
    """Einzelne Position in der Packliste"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Referenzen
    purchase_order_id: Optional[str] = None
    order_number: Optional[str] = None
    order_confirmation_id: Optional[str] = None
    confirmation_number: Optional[str] = None
    running_sheet_id: Optional[str] = None
    quote_id: Optional[str] = None
    
    # Kundendaten
    customer_id: Optional[str] = None
    customer_number: Optional[str] = None
    customer_name: Optional[str] = None
    
    # Artikeldaten
    article_id: Optional[str] = None
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    position_number: Optional[int] = None
    
    # Maße & Gewicht
    width: Optional[float] = None
    length: Optional[float] = None
    height: Optional[float] = None
    weight_per_1000: Optional[float] = None  # kg per 1000 Stk. (from order flow)
    
    # Stückzahlen
    quantity_production: int = 0  # Gelieferte Stückzahl aus Produktionsplan
    quantity_packed: int = 0      # Verpackte Stückzahl die rausgeht
    
    # Verpackung
    pack_type: Optional[str] = None  # "paket" oder "palette"
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    palette_type: Optional[str] = None  # "euro" oder "einweg"
    freight_group_id: Optional[str] = None   # Frachtgruppe: was zusammen als Fracht geht
    pallet_group_id: Optional[str] = None   # Paletten-Gruppe: was auf eine physische Palette kommt
    
    # Termine
    delivery_week_ab: Optional[int] = None      # KW aus Auftragsbestätigung
    delivery_year_ab: Optional[int] = None
    delivery_week_customer: Optional[int] = None # Kundenwunsch aus Laufzettel
    delivery_year_customer: Optional[int] = None
    arrival_date: Optional[datetime] = None       # Ankunft im Lager (Wareneingang)
    
    # Status
    status: str = "offen"  # offen, in_verpackung, fertig, versendet
    
    # Flags
    is_urgent: bool = False
    is_anonymous: bool = False
    
    # Notizen
    notes: Optional[str] = None
    warehouse_notes: Optional[str] = None  # Zusätzliche Notizen aus Lager/Verpackung

    # Offener Musterauftrag für Lager/Verpackung:
    # {quantity, note, location, requested_by, requested_at}
    # `requested_by` ist die Nutzer-ID; bis 2026-09-09 stand daneben die
    # E-Mail-Adresse (AUDIT.md #35).
    # Angelegt aus der Packliste, sichtbar und zu bestätigen in Lager →
    # Verpackung. Die Menge sinkt erst bei der Bestätigung, gleichzeitig mit der
    # Buchung ins Musterlager (siehe routes/samples.py).
    sample_request: Optional[Dict[str, Any]] = None

    # Geplantes Senden (UTC)
    scheduled_send_at: Optional[datetime] = None

    # Geplante Lager-Auslagerung: Die Position liegt bis kurz vor dem Termin beim
    # Lager-Kunden (`customer_id`) und ist dort als reservierte Menge sichtbar;
    # der eigentliche Empfänger steht so lange hier. `handover_planned_lager_picks`
    # schreibt ihn PLANNED_HANDOVER_LEAD_DAYS vor dem Termin auf `customer_*` um
    # und leert diese Felder wieder.
    planned_customer_id: Optional[str] = None
    planned_customer_number: Optional[str] = None
    planned_customer_name: Optional[str] = None

    # Herkunftskunde einer eingelagerten Position: für wen die Ware ursprünglich
    # produziert wurde. Gesetzt von `split_off(target="lager")` — dort wird
    # `customer_*` durch den Lager-Kunden ersetzt, sonst zählte die Menge nicht
    # zum Bestand, und der Kunde wäre danach nicht mehr auffindbar. Echte
    # Lagerware (Zugangsbuchung, Bestellung aufs Lager) hat keine Herkunft.
    origin_customer_id: Optional[str] = None
    origin_customer_number: Optional[str] = None
    origin_customer_name: Optional[str] = None

    # Lager-Pick: Spediteur (z.B. DPD/Raben), nur bei Lager-Pick-Items gesetzt
    transport_provider: Optional[str] = None
    
    # Lieferschein
    delivery_note_id: Optional[str] = None
    delivery_note_requested: bool = False
    
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None

    @field_validator("scheduled_send_at", mode="before")
    @classmethod
    def _ensure_utc_tz(cls, v):
        """Mongo liefert naive datetimes zurück. Wir markieren sie als UTC,
        damit die Serialisierung einen ISO-String mit Offset (+00:00) produziert
        und JS-Clients die Zeit korrekt in lokale Zeit umrechnen."""
        if isinstance(v, datetime) and v.tzinfo is None:
            return v.replace(tzinfo=timezone.utc)
        return v


class PackingItemCreate(BaseModel):
    purchase_order_id: Optional[str] = None
    order_number: Optional[str] = None
    order_confirmation_id: Optional[str] = None
    confirmation_number: Optional[str] = None
    running_sheet_id: Optional[str] = None
    quote_id: Optional[str] = None
    customer_id: Optional[str] = None
    customer_number: Optional[str] = None
    customer_name: Optional[str] = None
    article_id: Optional[str] = None
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    position_number: Optional[int] = None
    width: Optional[float] = None
    length: Optional[float] = None
    height: Optional[float] = None
    quantity_production: int = 0
    quantity_packed: int = 0
    pack_type: Optional[str] = None
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    palette_type: Optional[str] = None
    freight_group_id: Optional[str] = None
    pallet_group_id: Optional[str] = None
    delivery_week_ab: Optional[int] = None
    delivery_year_ab: Optional[int] = None
    delivery_week_customer: Optional[int] = None
    delivery_year_customer: Optional[int] = None
    arrival_date: Optional[datetime] = None
    status: str = "offen"
    is_anonymous: bool = False
    notes: Optional[str] = None


#: Die Status, die es gibt (AUDIT.md #78). An den Update-Modellen als
#: `Literal`: vorher nahm `PUT` jeden Text, auch `"verpackt"` - eine Position
#: mit unbekanntem Status faellt aus jeder Zaehlung und jedem Filter.
PackingItemStatus = Literal["offen", "in_verpackung", "fertig", "versendet"]
FreightStatus = Literal["angemeldet", "abgeholt", "zugestellt"]
DeliveryNoteStatus = Literal["entwurf", "erstellt", "gedruckt"]


class PackingItemUpdate(BaseModel):
    quantity_packed: Optional[int] = None
    pack_type: Optional[str] = None
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    palette_type: Optional[str] = None
    freight_group_id: Optional[str] = None
    pallet_group_id: Optional[str] = None
    # Lagerware wechselt ihn ueber `PUT` nicht (routes/logistics.py).
    status: Optional[PackingItemStatus] = None
    is_urgent: Optional[bool] = None
    is_anonymous: Optional[bool] = None
    notes: Optional[str] = None
    warehouse_notes: Optional[str] = None
    delivery_note_requested: Optional[bool] = None
    delivery_week_customer: Optional[int] = None
    delivery_year_customer: Optional[int] = None


# ============================================================================
# ANGEMELDETE FRACHT (Registered Freight)
# ============================================================================

class FreightDocument(BaseModel):
    """Hochgeladenes Dokument (Palettenschein, Etikett)"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    filename: str
    file_path: str
    doc_type: Optional[str] = None  # "palettenschein", "etikett", "sonstige"
    uploaded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class RegisteredFreight(BaseModel):
    """Angemeldete Fracht"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    
    # Spediteur
    carrier: Optional[str] = None
    carrier_id: Optional[str] = None
    
    # Termine
    pickup_date: Optional[datetime] = None
    
    # Lieferadresse
    delivery_address: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_zip: Optional[str] = None
    delivery_country: Optional[str] = None
    
    # Versandinhalt
    content_description: Optional[str] = None
    pack_type: Optional[str] = None  # "palette" oder "paket"
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    weight_kg: Optional[float] = None
    
    # Tracking
    freight_number: Optional[str] = None  # Frachtnummer nach Anmeldung
    price: Optional[float] = None  # Warenwert
    transport_costs: Optional[float] = None  # Transportkosten
    
    # Referenz zu Packliste-Positionen
    packing_item_ids: List[str] = []
    
    # Kunde
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    order_number: Optional[str] = None
    #: Ware mehrerer Kunden in dieser Fracht (seit 2026-11-26, CLAUDE.md
    #: 5.1c): die Klartextnamen aller Kunden der Positionen und der Fracht,
    #: sonst ``None``. Nur ein Hinweis - Lieferschein und Rechnung gehen an
    #: den Kunden der Fracht.
    mixed_customers: Optional[List[str]] = None

    # Dokumente
    documents: List[FreightDocument] = []
    
    # Lieferschein-Referenz
    delivery_note_id: Optional[str] = None
    has_customer_delivery_note: bool = False
    
    # Status
    status: str = "angemeldet"  # angemeldet, abgeholt, zugestellt
    
    # Warenausgang
    sent_to_warehouse: bool = False
    outgoing_status: str = "packed"  # packed, labeled, ready, picked_up
    outgoing_status_history: List[dict] = []
    
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class RegisteredFreightCreate(BaseModel):
    carrier: Optional[str] = None
    carrier_id: Optional[str] = None
    pickup_date: Optional[datetime] = None
    delivery_address: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_zip: Optional[str] = None
    delivery_country: Optional[str] = None
    content_description: Optional[str] = None
    pack_type: Optional[str] = None
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    weight_kg: Optional[float] = None
    freight_number: Optional[str] = None
    price: Optional[float] = None
    transport_costs: Optional[float] = None
    packing_item_ids: List[str] = []
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    order_number: Optional[str] = None
    # Anonymisierung des auto-erstellten Lieferscheins
    anonymize_delivery_note: bool = False
    anonymous_sender_name: Optional[str] = None
    anonymous_sender_address: Optional[str] = None
    anonymous_sender_zip: Optional[str] = None
    anonymous_sender_city: Optional[str] = None
    anonymous_sender_country: Optional[str] = None
    skip_auto_delivery_note: bool = False
    status: str = "angemeldet"
    carrier: Optional[str] = None
    pickup_date: Optional[datetime] = None


class RegisteredFreightUpdate(BaseModel):
    delivery_address: Optional[str] = None
    delivery_city: Optional[str] = None
    delivery_zip: Optional[str] = None
    delivery_country: Optional[str] = None
    content_description: Optional[str] = None
    pack_type: Optional[str] = None
    palette_width: Optional[float] = None
    palette_length: Optional[float] = None
    palette_height: Optional[float] = None
    weight_kg: Optional[float] = None
    freight_number: Optional[str] = None
    price: Optional[float] = None
    transport_costs: Optional[float] = None
    status: Optional[FreightStatus] = None


# ============================================================================
# LIEFERSCHEIN (Delivery Note)
# ============================================================================

class DeliveryNoteItem(BaseModel):
    """Position im Lieferschein"""
    position_number: int = 1
    article_name: Optional[str] = None
    variant_number: Optional[str] = None
    quantity: int = 0
    unit: str = "Stück"
    notes: Optional[str] = None
    # Die Verpackungsposition, aus der die Zeile stammt (seit 2026-10-20,
    # gesetzt von `auto_create_delivery_note`). Daran haengt das PDF die
    # AB-Position mit Spezifikation, Bestellmenge und Kunden-Artikelnummer
    # (CLAUDE.md 5.15). `position_number` ist dort die der **Bestellung** und
    # zwischen zwei Bestellungen nicht eindeutig; Altbestand ohne das Feld
    # ordnet `logistics_service.lieferschein_zuordnung` ueber Nummer, Name
    # und Artikel zu.
    packing_item_id: Optional[str] = None


class DeliveryNote(BaseModel):
    """Lieferschein"""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    delivery_note_number: str  # LS-2026-00001
    
    # Referenzen
    order_confirmation_id: Optional[str] = None
    confirmation_number: Optional[str] = None
    purchase_order_id: Optional[str] = None
    order_number: Optional[str] = None
    running_sheet_id: Optional[str] = None
    packing_item_ids: List[str] = []
    
    # Absender
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    sender_zip: Optional[str] = None
    sender_city: Optional[str] = None
    sender_country: Optional[str] = None
    
    # Empfänger
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_zip: Optional[str] = None
    recipient_city: Optional[str] = None
    recipient_country: Optional[str] = None
    
    # Anonymisierung
    is_anonymous: bool = False
    anonymous_sender_name: Optional[str] = None
    anonymous_sender_address: Optional[str] = None
    anonymous_sender_zip: Optional[str] = None
    anonymous_sender_city: Optional[str] = None
    anonymous_sender_country: Optional[str] = None
    
    # Kunde
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    
    # Positionen
    items: List[DeliveryNoteItem] = []
    
    # Datum
    delivery_date: Optional[datetime] = None
    
    notes: Optional[str] = None
    status: str = "entwurf"  # entwurf, erstellt, gedruckt
    
    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None


class DeliveryNoteCreate(BaseModel):
    order_confirmation_id: Optional[str] = None
    confirmation_number: Optional[str] = None
    purchase_order_id: Optional[str] = None
    order_number: Optional[str] = None
    running_sheet_id: Optional[str] = None
    packing_item_ids: List[str] = []
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    sender_zip: Optional[str] = None
    sender_city: Optional[str] = None
    sender_country: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_zip: Optional[str] = None
    recipient_city: Optional[str] = None
    recipient_country: Optional[str] = None
    is_anonymous: bool = False
    anonymous_sender_name: Optional[str] = None
    anonymous_sender_address: Optional[str] = None
    anonymous_sender_zip: Optional[str] = None
    anonymous_sender_city: Optional[str] = None
    anonymous_sender_country: Optional[str] = None
    customer_id: Optional[str] = None
    customer_name: Optional[str] = None
    items: List[DeliveryNoteItem] = []
    delivery_date: Optional[datetime] = None
    notes: Optional[str] = None


class DeliveryNoteUpdate(BaseModel):
    sender_name: Optional[str] = None
    sender_address: Optional[str] = None
    sender_zip: Optional[str] = None
    sender_city: Optional[str] = None
    sender_country: Optional[str] = None
    recipient_name: Optional[str] = None
    recipient_address: Optional[str] = None
    recipient_zip: Optional[str] = None
    recipient_city: Optional[str] = None
    recipient_country: Optional[str] = None
    is_anonymous: Optional[bool] = None
    anonymous_sender_name: Optional[str] = None
    anonymous_sender_address: Optional[str] = None
    anonymous_sender_zip: Optional[str] = None
    anonymous_sender_city: Optional[str] = None
    anonymous_sender_country: Optional[str] = None
    items: Optional[List[DeliveryNoteItem]] = None
    delivery_date: Optional[datetime] = None
    notes: Optional[str] = None
    status: Optional[DeliveryNoteStatus] = None
