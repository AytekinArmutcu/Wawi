"""
Lagerartikel-Stammsätze (Lagerware) für das ERP-System.

Eine **Lagerware** ist ein Produkt, das wir dauerhaft vorhalten: feste Preise,
regelmäßig nachbestellt, oft direkt aus dem Lager an den Kunden geschickt.

Der Stammsatz führt bewusst **keine Menge**. Der Lagerbestand sind und bleiben
die ``packing_items`` des Lager-Kunden (siehe CLAUDE.md §5.5a) — eine zweite
Zahl im Stammsatz wäre eine zweite Wahrheit für dieselbe Frage. Was hier steht,
ist alles, was sich aus dem Bestand *nicht* ableiten lässt:

  * ``price_per_1000`` – der VK-Festpreis. Im Angebot vorbelegt, dort aber frei
    überschreibbar (Preise ändern sich).
  * ``purchase_price_per_1000`` – der EK, optional, damit Marge und Provision
    stimmen und die Nachbestellung einen Ausgangswert hat.
  * ``min_stock`` – der Mindestbestand für die Warnung „fast leer".
  * die Existenz des Satzes selbst – nur dadurch bleibt eine aufgebrauchte
    Lagerware sichtbar und kann als „leer" gemeldet werden. Ohne Stammsatz
    verschwände die Zeile mit der letzten Position.

Schlüssel ist ``(article_id, variant_id)``. ``variant_id`` wird beim Schreiben
auf ``None`` normalisiert (``normalize_variant_id``), damit ``""`` und ``None``
nicht zwei Sätze für dieselbe Ware ergeben — dieselbe Falle, die
``perform_lager_pick`` mit seinem ``$or`` umschifft.
"""
from pydantic import BaseModel, Field, field_validator
from typing import Optional
from datetime import datetime, timezone
import uuid


def normalize_variant_id(value) -> Optional[str]:
    """``""`` und ``None`` sind dieselbe Aussage: „Lagerware ohne Variante".

    Einzige Stelle für diese Normalisierung — Endpunkte, Join und Migration
    müssen denselben Schlüssel bilden, sonst findet der Bestand seinen
    Stammsatz nicht.
    """
    return value or None


class StockArticle(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))

    # Schlüssel: Produkt + Artikel (Variante)
    article_id: str
    article_name: Optional[str] = None      # denormalisiert für Listen
    variant_id: Optional[str] = None        # None = Lagerware ohne Variante
    variant_number: Optional[str] = None

    # Preise (je 1.000 Stück, wie überall in der Belegkette)
    price_per_1000: Optional[float] = None            # VK-Festpreis
    purchase_price_per_1000: Optional[float] = None   # EK, optional

    # Warnschwelle. 0 = nur bei Bestand 0 warnen.
    min_stock: int = 0

    # Vorbelegung für „Nachbestellen"
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None

    is_active: bool = True
    notes: Optional[str] = None

    created_by: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: Optional[datetime] = None

    # Ein Unique-Index unterscheidet "" und None — der Bestands-Join und der
    # FIFO tun es nicht. Also gar nicht erst zwei Schreibweisen zulassen.
    @field_validator("variant_id", mode="before")
    @classmethod
    def _normalize_variant(cls, v):
        return normalize_variant_id(v)


class StockArticleCreate(BaseModel):
    article_id: str
    article_name: Optional[str] = None
    variant_id: Optional[str] = None
    variant_number: Optional[str] = None
    price_per_1000: Optional[float] = None
    purchase_price_per_1000: Optional[float] = None
    min_stock: int = 0
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    is_active: bool = True
    notes: Optional[str] = None

    # Bequemlichkeit beim Anlegen: gleich eine Anfangsmenge einbuchen. Landet
    # als ganz normale Zugangsbuchung im Lager, nicht als Feld am Stammsatz.
    initial_quantity: Optional[int] = None
    initial_note: Optional[str] = None

    @field_validator("variant_id", mode="before")
    @classmethod
    def _normalize_variant(cls, v):
        return normalize_variant_id(v)


class StockArticleUpdate(BaseModel):
    """Alle Felder optional — der Schlüssel (`article_id`/`variant_id`) lässt
    sich bewusst **nicht** ändern: sonst hinge der bereits gebuchte Bestand am
    falschen Stammsatz. Dafür löscht man den Satz und legt einen neuen an."""
    article_name: Optional[str] = None
    variant_number: Optional[str] = None
    price_per_1000: Optional[float] = None
    purchase_price_per_1000: Optional[float] = None
    min_stock: Optional[int] = None
    supplier_id: Optional[str] = None
    supplier_name: Optional[str] = None
    is_active: Optional[bool] = None
    notes: Optional[str] = None


class StockBookingCreate(BaseModel):
    """Zugangsbuchung: Menge, die ohne Bestellung ins Lager wandert."""
    quantity: int
    note: Optional[str] = None
