"""
Mail-Signaturen: Dokument, Firmendaten und Nutzer zusammenfuehren
(CLAUDE.md 5.9c, „Mail-Signaturen“).

Gerendert wird in `services/mail_signatur.py` (ohne Datenbank); hier wird
nur geladen. Jede der fuenf Belegmails (Angebot, AB, Rechnung,
Einkaufsanfrage, Bestellung) holt ihre Signatur ueber
:func:`signatur_fuer_mail` - Versand und Vorschau denselben Weg.
"""
from __future__ import annotations

from services import mail_signatur


async def signatur_dokument(db, art: str):
    """Das gespeicherte Dokument der Signatur ``art`` oder ``None``."""
    return await db.mail_signaturen.find_one({"key": art}, {"_id": 0})


async def signatur_eintrag(db, art: str) -> dict:
    """Der wirksame Eintrag: Dokument ueber den Vorgaben."""
    return mail_signatur.eintrag(art, await signatur_dokument(db, art))


async def firmendaten(db) -> dict:
    return await db.company_settings.find_one({}, {"_id": 0}) or {}


async def signatur_fuer_mail(db, belegart: str, nutzer, sprache: str, *,
                             company_settings=None) -> tuple:
    """``(html, inline_anhaenge)`` der Signatur unter der Mail ``belegart``
    (``quote``, ``confirmation``, ``invoice``, ``inquiry``, ``order``) fuer den
    versendenden ``nutzer`` in der Mailsprache. Die Inline-Anhaenge gehen an
    `send_email(inline_attachments=…)`, nie ins Versandprotokoll; eine
    Vorschau setzt sie ueber `email_service.vorschau_mit_logo` ein."""
    art = mail_signatur.ART_DER_BELEGART[belegart]
    firma = company_settings if company_settings is not None else await firmendaten(db)
    return mail_signatur.signatur_html(
        art, eintrag=await signatur_eintrag(db, art), firma=firma or {},
        nutzer=nutzer, sprache=sprache)
