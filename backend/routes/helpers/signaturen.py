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


#: Schluessel des Dokuments mit den Optionen in ``mail_signaturen`` - keine
#: der drei Signaturen, `GET /mail-signatures` filtert auf `ARTEN`.
OPTIONEN = "optionen"


async def signatur_optionen(db) -> dict:
    """``{mitarbeiter_html: bool}`` - duerfen Mitarbeiter eigenes HTML als
    Signatur verwenden? Ohne Dokument: nein."""
    dokument = await db.mail_signaturen.find_one({"key": OPTIONEN}, {"_id": 0}) or {}
    return {"mitarbeiter_html": dokument.get("mitarbeiter_html") is True}


async def html_erlaubt(db) -> bool:
    return (await signatur_optionen(db))["mitarbeiter_html"]


async def absender_email(db, nutzer) -> str | None:
    """Die Adresse fuer ``{{email}}``: die Antwortadresse des Absenders
    (`versand.absender_des_nutzers`) - beim eigenen Postfach dessen
    Absenderadresse, sonst die Login-Adresse des Nutzers."""
    from .versand import absender_des_nutzers

    absender = await absender_des_nutzers(db, nutzer)
    return absender.reply_to or None


async def render_kontext(db, art: str, eintrag: dict, nutzer) -> dict:
    """``html_erlaubt`` und ``absender_email`` fuer `mail_signatur.signatur_html`.
    Die Absenderadresse wird nur ermittelt, wenn ``{{email}}`` vorkommt."""
    erlaubt = await html_erlaubt(db)
    email = None
    if nutzer is not None and mail_signatur.braucht_absender_email(eintrag, nutzer, erlaubt):
        email = await absender_email(db, nutzer)
    return {"html_erlaubt": erlaubt, "absender_email": email}


async def signatur_fuer_mail(db, belegart: str, nutzer, sprache: str, *,
                             company_settings=None) -> tuple:
    """``(html, inline_anhaenge)`` der Signatur unter der Mail ``belegart``
    (``quote``, ``confirmation``, ``invoice``, ``inquiry``, ``order``) fuer den
    versendenden ``nutzer`` in der Mailsprache. Die Inline-Anhaenge gehen an
    `send_email(inline_attachments=…)`, nie ins Versandprotokoll; eine
    Vorschau setzt sie ueber `email_service.vorschau_mit_logo` ein."""
    art = mail_signatur.ART_DER_BELEGART[belegart]
    firma = company_settings if company_settings is not None else await firmendaten(db)
    eintrag = await signatur_eintrag(db, art)
    return mail_signatur.signatur_html(
        art, eintrag=eintrag, firma=firma or {}, nutzer=nutzer, sprache=sprache,
        **await render_kontext(db, art, eintrag, nutzer))
