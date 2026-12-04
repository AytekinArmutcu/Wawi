"""
Product Template Models für den dynamischen Formular-Builder
Ermöglicht admin-definierte Produkt-Templates mit dynamischen Feldern,
die bei Verkaufs- und Einkaufsanfragen genutzt werden können.
"""
from pydantic import BaseModel, Field, field_validator
from typing import List, Optional, Any, Literal
from datetime import datetime, timezone
import uuid
import re


FIELD_TYPES = Literal[
    "text",
    "number",
    "select",
    "multiselect",
    "toggle",
    "textarea",
    "date",
]


# ---------------------------------------------------------------------------
# FIELD CONDITION (für bedingte Anzeige)
# ---------------------------------------------------------------------------

class FieldCondition(BaseModel):
    """Anzeige-Bedingung für ein Template-Feld.

    Nur unterstützt für Eltern-Felder vom Typ ``select`` / ``multiselect`` /
    ``toggle``. Das Feld wird nur angezeigt, wenn der aktuelle Wert des
    Eltern-Feldes (``field_key``) einen der ``values`` matcht.

    Beispiel: Stanzung == "luftloch" blendet ein Feld "Durchmesser" ein.
    """
    field_key: str
    values: List[str] = []

    @field_validator("values")
    @classmethod
    def _coerce_values(cls, v):
        # Toggle-Eltern speichern bool – wir vergleichen string-normalisiert.
        return [str(x).lower() if isinstance(x, bool) else str(x) for x in (v or [])]


def _slugify(value: str) -> str:
    """Erzeuge einen validen field-key aus einem beliebigen String."""
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    return value or f"field_{uuid.uuid4().hex[:6]}"


# ---------------------------------------------------------------------------
# FIELD OPTIONS (für select / multiselect)
# ---------------------------------------------------------------------------

class FieldOption(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    value: str
    label: str
    # Optionale Übersetzungen, Key = ISO-Code ("en", "tr", ...)
    translations: dict = Field(default_factory=dict)
    # Zuordnung zu einem konkreten Preiskalkulations-Wert.
    # Beispiel: "FLACHBEUTEL" (Folientyp), "COEX" (Material),
    # "mit Euroloch" (Stanzung). Wenn gesetzt, schreibt die Kalkulation
    # diesen Wert automatisch in das zugehörige Eingangsfeld.
    calc_mapping: Optional[str] = None


class FieldOptionCreate(BaseModel):
    # Interner Wert ist optional – wird aus dem Label per slugify abgeleitet,
    # wenn er nicht mitgegeben wird.
    value: Optional[str] = None
    label: str
    translations: dict = Field(default_factory=dict)
    calc_mapping: Optional[str] = None


# ---------------------------------------------------------------------------
# TEMPLATE FIELD
# ---------------------------------------------------------------------------

def _texte_je_sprache(wert) -> dict:
    """Uebersetzungen als ``{sprache: text}``: nur Text, aussen bereinigt,
    leere Eintraege fallen weg. ``None`` (Altbestand, fehlendes Feld) ist ``{}``."""
    if not isinstance(wert, dict):
        return {}
    return {
        str(sprache): text.strip()
        for sprache, text in wert.items()
        if isinstance(text, str) and text.strip()
    }


def _einheit(wert) -> Optional[str]:
    """Die Einheit eines Zahlenfelds, aussen bereinigt; leer ist ``None``."""
    if not isinstance(wert, str):
        return None
    return wert.strip() or None


class _FeldTexte(BaseModel):
    """Uebersetzter Feldname und Einheit - fuer Template- und Bibliotheksfeld.

    ``translations`` ist der **Feldname** je Sprache (``{"en": "Carton"}``),
    wie bei den Optionen; fehlt eine Sprache, gilt ``label``. ``unit`` ist die
    Einheit eines Zahlenfelds ("Stück"), ``unit_translations`` ihre
    Uebersetzung. Gelesen wird beides in ``services/template_renderer``
    (``field_label``, ``field_unit``).

    ``show_label_in_mail``: steht der Feldname in der Mail der Einkaufsanfrage
    vor dem Wert ("Karton: 500 Stück") oder nur der Wert? Vorgabe an; auf den
    PDFs steht der Name immer. Ein Schalter-Feld zeigt ihn immer - "Ja" allein
    sagt nichts (``template_renderer.name_in_der_mail``).
    """
    translations: dict = Field(default_factory=dict)
    unit: Optional[str] = None
    unit_translations: dict = Field(default_factory=dict)
    show_label_in_mail: bool = True

    @field_validator("show_label_in_mail", mode="before")
    @classmethod
    def _name_zeigen(cls, v):
        # Altbestand ohne das Feld oder mit null: der Name steht da.
        return True if v is None else v

    @field_validator("translations", "unit_translations", mode="before")
    @classmethod
    def _texte(cls, v):
        return _texte_je_sprache(v)

    @field_validator("unit", mode="before")
    @classmethod
    def _unit(cls, v):
        return _einheit(v)


class _FeldTexteAendern(BaseModel):
    """Dieselben drei Angaben beim Aendern, ohne Vorgabe: was der Aufruf nicht
    nennt, bleibt, wie es ist (``exclude_unset``)."""
    translations: Optional[dict] = None
    unit: Optional[str] = None
    unit_translations: Optional[dict] = None
    show_label_in_mail: Optional[bool] = None

    @field_validator("translations", "unit_translations", mode="before")
    @classmethod
    def _texte(cls, v):
        return None if v is None else _texte_je_sprache(v)

    @field_validator("unit", mode="before")
    @classmethod
    def _unit(cls, v):
        return _einheit(v)


class ProductTemplateField(_FeldTexte):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    key: str
    label: str
    type: FIELD_TYPES = "text"
    required: bool = False
    # Alternativen-Support (nur sinnvoll für text/number/select)
    allow_alternatives: bool = False
    # Mehrere unabhängige Einträge zulassen (nur sinnvoll für text/number/select).
    # Werte werden dann als Array von Instanz-Objekten gespeichert:
    #   [{ <field_key>: value, children: {<child_key>: value, ...} }, ...]
    # Ist mit allow_alternatives wechselseitig ausgeschlossen.
    allow_multiple: bool = False
    options: List[FieldOption] = []
    default_value: Optional[Any] = None
    order: int = 0
    # Verweis auf Feld-Bibliothek (optional) – wenn von dort übernommen
    library_field_id: Optional[str] = None
    # Bedingte Anzeige (optional). Wenn gesetzt, wird das Feld nur sichtbar,
    # wenn der referenzierte Eltern-Feld-Wert einen der trigger-values matcht.
    condition: Optional[FieldCondition] = None

    @field_validator("key")
    @classmethod
    def _validate_key(cls, v: str) -> str:
        slug = _slugify(v)
        if not slug:
            raise ValueError("field key ist ungültig")
        return slug


class ProductTemplateFieldCreate(_FeldTexte):
    key: Optional[str] = None  # auto-generiert aus label falls leer
    label: str
    type: FIELD_TYPES = "text"
    required: bool = False
    allow_alternatives: bool = False
    allow_multiple: bool = False
    options: List[FieldOptionCreate] = []
    default_value: Optional[Any] = None
    order: int = 0
    library_field_id: Optional[str] = None
    condition: Optional[FieldCondition] = None


class ProductTemplateFieldUpdate(_FeldTexteAendern):
    key: Optional[str] = None
    label: Optional[str] = None
    type: Optional[FIELD_TYPES] = None
    required: Optional[bool] = None
    allow_alternatives: Optional[bool] = None
    allow_multiple: Optional[bool] = None
    options: Optional[List[FieldOptionCreate]] = None
    default_value: Optional[Any] = None
    order: Optional[int] = None
    condition: Optional[FieldCondition] = None


# ---------------------------------------------------------------------------
# PRODUCT TEMPLATE
# ---------------------------------------------------------------------------

class ProductTemplate(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    description: Optional[str] = None
    # 1:1-Bindung an Artikel (null = generisches Template, wird aber nicht mehr
    # verwendet – nur für Legacy/Admin-Tests)
    article_id: Optional[str] = None
    is_active: bool = True
    version: int = 1
    fields: List[ProductTemplateField] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    created_by: Optional[str] = None


class ProductTemplateCreate(BaseModel):
    name: str
    description: Optional[str] = None
    article_id: Optional[str] = None
    is_active: bool = True
    fields: List[ProductTemplateFieldCreate] = []


class ProductTemplateUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    article_id: Optional[str] = None
    is_active: Optional[bool] = None


class FieldOrderUpdate(BaseModel):
    field_ids: List[str]


# ---------------------------------------------------------------------------
# TEMPLATE VERSION SNAPSHOT (für historische Anfragen)
# ---------------------------------------------------------------------------

class ProductTemplateVersion(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    template_id: str
    version: int
    name: str
    description: Optional[str] = None
    fields: List[ProductTemplateField] = []
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


# ---------------------------------------------------------------------------
# FIELD LIBRARY (wiederverwendbare Felder)
# ---------------------------------------------------------------------------

class FieldLibraryItem(_FeldTexte):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    label: str
    key: str
    type: FIELD_TYPES = "text"
    options: List[FieldOption] = []
    default_value: Optional[Any] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("key")
    @classmethod
    def _validate_key(cls, v: str) -> str:
        return _slugify(v)


class FieldLibraryItemCreate(_FeldTexte):
    label: str
    key: Optional[str] = None
    type: FIELD_TYPES = "text"
    options: List[FieldOptionCreate] = []
    default_value: Optional[Any] = None


class FieldLibraryItemUpdate(_FeldTexteAendern):
    label: Optional[str] = None
    key: Optional[str] = None
    type: Optional[FIELD_TYPES] = None
    options: Optional[List[FieldOptionCreate]] = None
    default_value: Optional[Any] = None


# ---------------------------------------------------------------------------
# HELPER
# ---------------------------------------------------------------------------

def slugify(value: str) -> str:
    return _slugify(value)
