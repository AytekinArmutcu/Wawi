"""
User Models für das ERP-System
"""
from pydantic import BaseModel, Field, EmailStr
from typing import List, Literal, Optional
from datetime import datetime, timezone
import uuid

from .common import Anrede
from .enums import UserRole


class UserPermissions(BaseModel):
    """Berechtigungen für einzelne Module"""
    # Verkauf
    can_view_sales: bool = False
    can_create_sales: bool = False
    can_edit_sales: bool = False
    can_delete_sales: bool = False
    
    # Einkauf
    can_view_purchase: bool = False
    can_create_purchase: bool = False
    can_edit_purchase: bool = False
    can_delete_purchase: bool = False
    
    # Stammdaten
    can_view_master_data: bool = False
    can_create_master_data: bool = False
    can_edit_master_data: bool = False
    can_delete_master_data: bool = False
    
    # Lagerbestand
    can_view_stock: bool = False
    can_edit_stock: bool = False
    
    # Logistik
    can_view_logistics: bool = False
    can_create_logistics: bool = False
    can_edit_logistics: bool = False
    can_delete_logistics: bool = False
    
    # Buchhaltung
    can_view_accounting: bool = False
    can_create_accounting: bool = False
    can_edit_accounting: bool = False
    can_delete_accounting: bool = False
    
    # Provisionen
    can_view_commissions: bool = False
    can_create_commissions: bool = False
    can_edit_commissions: bool = False
    can_delete_commissions: bool = False
    
    # Einstellungen
    can_view_settings: bool = False
    can_edit_settings: bool = False


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    role: UserRole = UserRole.EMPLOYEE
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    permissions: Optional[UserPermissions] = None


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class User(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    email: EmailStr
    role: UserRole
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    permissions: Optional[UserPermissions] = None
    is_active: bool = True
    #: Signatur unter Angebots- und AB-Mails (CLAUDE.md 5.9c). Leer: Name
    #: plus Firmendaten. Setzt nur der Nutzer selbst (`PATCH /users/me`).
    email_signature: Optional[str] = None
    #: Eigene HTML-Signatur (CLAUDE.md 5.9c „Eigenes HTML“), bereinigt
    #: gespeichert. Gilt nur mit ``email_signature_modus == "html"`` **und**
    #: dem Schalter des Admins (`mail_signaturen`, ``key: "optionen"``).
    #: Setzt nur der Nutzer selbst (`PATCH /users/me`), nicht `UserUpdate`.
    email_signature_html: Optional[str] = None
    email_signature_modus: Optional[Literal["text", "html"]] = "text"
    #: Anrede fuer die Unterschrift im Mahnbrief ("Frau N. Okuslu",
    #: CLAUDE.md 5.6c). Setzt nur der Nutzer selbst (`PATCH /users/me`).
    salutation: Anrede = None
    #: Durchwahl und Funktion ("Verkauf / Sales") - stehen im Kopf und in der
    #: Unterschrift des Angebots-PDFs (CLAUDE.md 5.5i). Setzt nur der Nutzer
    #: selbst (`PATCH /users/me`), nicht das Mitarbeiterformular.
    phone: Optional[str] = None
    job_title: Optional[str] = None
    #: Gesetzt, wenn der Satz pseudonymisiert wurde (AUDIT.md #18). Er muss
    #: **im Modell stehen**: die Endpunkte haengen an einem `response_model`
    #: und stripten das Feld sonst wieder weg - dieselbe Falle wie bei
    #: `merged_into` (CLAUDE.md 5.1c).
    geloescht_am: Optional[str] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def full_name(self) -> str:
        """Anzeigename - Vor- und Nachname, sonst die E-Mail-Adresse.

        Es gab diese Property **nicht** (AUDIT.md #35), waehrend zwei Stellen
        `getattr(current_user, "full_name", None) or current_user.email`
        schrieben. Das `getattr` lieferte immer `None`, also landete ueberall
        die E-Mail-Adresse - genau das, was der Ausdruck vermeiden wollte.

        Der Rueckfall auf die Adresse bleibt, aber nur fuer den Fall, dass
        ueberhaupt kein Name gepflegt ist: ein leeres Feld waere in einer
        Historie schlimmer als eine Adresse.
        """
        name = " ".join(filter(None, [self.first_name, self.last_name])).strip()
        return name or self.email


class ProfilAntwort(User):
    """`GET /users/{id}` und `PATCH /users/me`: der Zugang, dazu fuer den
    eigenen Zugang ``signatur_html_erlaubt`` (der Schalter des Admins) und
    nach einem ``PATCH`` mit ``email_signature_html`` die Liste dessen, was
    die Bereinigung entfernt hat (``email_signature_html_entfernt``)."""
    signatur_html_erlaubt: Optional[bool] = None
    email_signature_html_entfernt: Optional[List[str]] = None


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    role: Optional[UserRole] = None
    permissions: Optional[UserPermissions] = None
    is_active: Optional[bool] = None
