"""
Mail-Signaturen der Abteilungen (CLAUDE.md 5.9c, „Mail-Signaturen“).

Eingabe fuer ``PUT /mail-signatures/{key}`` und die Vorschau
``POST /mail-signatures/{key}/preview``. Gespeichert wird in der Sammlung
``mail_signaturen``, ein Dokument je Schluessel; was dort fehlt, gilt aus den
Vorgaben (`services/mail_signatur.VORGABEN`).
"""
import unicodedata
from typing import Literal, Optional

from pydantic import BaseModel, StrictBool, field_validator

from .settings import pruefe_signatur_logo

#: Hoechstlaengen der Textfelder (Zeichen).
MAX_BEZEICHNUNG = 120
MAX_LAENGEN = {
    "firma": 200,
    "telefon": 60,
    "email": 320,
    "website": 200,
    "anschrift": 300,
    "zusatz": 1000,
}

#: Feldnamen fuer die Meldungen.
FELDNAMEN = {
    "firma": "Firma",
    "telefon": "Telefon",
    "email": "E-Mail",
    "website": "Website",
    "anschrift": "Anschrift",
    "zusatz": "Zusatz",
}


def _text(wert, name: str, hoechstens: int, *, mehrzeilig: bool = False) -> str:
    """Ein Textfeld: ``None`` wird ``""``, außen bereinigt, hoechstens
    ``hoechstens`` Zeichen, keine Steuer- oder unsichtbaren Zeichen - im
    mehrzeiligen Feld ausser dem Zeilenumbruch."""
    if wert is None:
        return ""
    if not isinstance(wert, str):
        raise ValueError(f"{name} muss Text sein")
    if mehrzeilig:
        wert = wert.replace("\r\n", "\n").replace("\r", "\n")
    wert = wert.strip()
    if len(wert) > hoechstens:
        raise ValueError(f"{name} darf höchstens {hoechstens} Zeichen haben")
    for zeichen in wert:
        if mehrzeilig and zeichen == "\n":
            continue
        if unicodedata.category(zeichen) in ("Cc", "Cf"):
            raise ValueError(f"{name} enthält Steuer- oder unsichtbare Zeichen")
    return wert


class SignaturBezeichnung(BaseModel):
    """Die Abteilungszeile je Mailsprache; leer = keine in dieser Sprache."""
    de: str = ""
    en: str = ""
    tr: str = ""

    @field_validator("de", "en", "tr", mode="before")
    @classmethod
    def _pruefen(cls, v, info):
        return _text(v, f"Bezeichnung ({info.field_name})", MAX_BEZEICHNUNG)


class MailSignaturEingabe(BaseModel):
    """Alle Felder optional. Beim Speichern bleibt ein **weggelassenes** Feld,
    wie es war (``model_fields_set``); ``logo_data: null`` oder ``""``
    entfernt das eigene Logo. Unbekannte Schluessel werden ignoriert - die
    Oberflaeche darf einen gelesenen Eintrag zurueckschicken."""
    aktiv: Optional[bool] = None
    mit_person: Optional[bool] = None
    bezeichnung: Optional[SignaturBezeichnung] = None
    firma: Optional[str] = None
    telefon: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    anschrift: Optional[str] = None
    zusatz: Optional[str] = None
    logo_data: Optional[str] = None
    #: ``felder`` (Firmenblock aus den Feldern) oder ``html`` (eigenes HTML).
    modus: Optional[Literal["felder", "html"]] = None
    #: Eigenes HTML, hoechstens 20.000 Zeichen; gespeichert wird es bereinigt
    #: (`services/signatur_html.bereinigen`, CLAUDE.md 5.9c „Eigenes HTML“).
    html: Optional[str] = None

    @field_validator("html", mode="before")
    @classmethod
    def _html(cls, v):
        # Spaet importiert: `services/__init__` laedt den PDF-Dienst.
        from services.signatur_html import pruefe_laenge

        return pruefe_laenge(v)

    @field_validator("firma", "telefon", "website", "anschrift", mode="before")
    @classmethod
    def _einzeilig(cls, v, info):
        return _text(v, FELDNAMEN[info.field_name], MAX_LAENGEN[info.field_name])

    @field_validator("zusatz", mode="before")
    @classmethod
    def _zusatz(cls, v):
        return _text(v, FELDNAMEN["zusatz"], MAX_LAENGEN["zusatz"], mehrzeilig=True)

    @field_validator("email", mode="before")
    @classmethod
    def _email(cls, v):
        # Spaet importiert: `services/__init__` laedt den PDF-Dienst.
        from services.absender import gueltige_adresse

        wert = _text(v, FELDNAMEN["email"], MAX_LAENGEN["email"])
        if wert and not gueltige_adresse(wert):
            raise ValueError("E-Mail ist keine gültige Adresse")
        return wert

    @field_validator("logo_data", mode="before")
    @classmethod
    def _logo(cls, v):
        return pruefe_signatur_logo(v)


class SignaturOptionenEingabe(BaseModel):
    """``PUT /mail-signature-options``: duerfen Mitarbeiter eigenes HTML als
    Signatur verwenden?"""
    mitarbeiter_html: StrictBool


class SignaturVorschauEingabe(MailSignaturEingabe):
    """Die Vorschau: der ungespeicherte Stand plus die Mailsprache."""
    language: Optional[str] = "de"

    @field_validator("language", mode="before")
    @classmethod
    def _sprache(cls, v):
        if v is None or v == "":
            return "de"
        if v not in ("de", "en", "tr"):
            raise ValueError("Sprache: de, en oder tr")
        return v
