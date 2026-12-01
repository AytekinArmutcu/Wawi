"""Versand ueber das eigene Postfach des Mitarbeiters (SMTP, seit 2026-12-01,
CLAUDE.md 5.9a).

Gegenstueck zu Resend in `email_service.send_email`: hat der Absender einen
SMTP-Zugang (`services.absender.SmtpZugang`), geht die Mail hierueber - und
**nur** hierueber. Scheitert SMTP, gibt es keinen stillen Rueckfall auf
Resend: der Mitarbeiter hat sich bewusst fuer sein Postfach entschieden, und
eine Mail aus einem anderen Absender waere eine andere Mail.

Ohne Datenbank, damit testbar. Die Rueckgabe hat dieselbe Form wie die von
Resend (``success``, ``message``, ``recipients`` bzw. ``reason``,
``error``), damit `helpers/mail_result.assert_mail_versendet` unveraendert
greift - ein Fehler kommt dort als 502 mit dieser Meldung an.

* **Verbindung:** Port 465 -> ``SMTP_SSL``, Port 587 -> ``SMTP`` und
  ``STARTTLS`` (Pflicht: bietet der Server es nicht an, wird nicht gesendet).
  Das Zertifikat wird geprueft (``ssl.create_default_context``). 30 s
  Zeitlimit. Der blockierende Teil laeuft in ``asyncio.to_thread``.
* **Passwort:** erst unmittelbar vor ``login`` entschluesselt, nie geloggt.
* **Empfaenger:** To und Cc stehen im Kopf, Bcc und die Kopie an sich selbst
  (``bcc_self``) nur im Umschlag. **Lehnt der Server auch nur einen
  Empfaenger ab, geht die Mail an niemanden**: der Umschlag wird einzeln
  aufgebaut (``MAIL FROM``/``RCPT TO``), bei einer Ablehnung folgt ``RSET``
  statt ``DATA``. ``sendmail`` wuerde an die uebrigen still teilversenden.
* **Log:** nie Passwort, nie volle Adressen (`utils.mail_guard.nur_domain`),
  kein Traceback.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import html as _html
import logging
import mimetypes
import re
import smtplib
import socket
import ssl
import unicodedata
from email import policy
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

from utils import geheimnis
from utils.mail_guard import nur_domain

logger = logging.getLogger(__name__)

#: Die beiden erlaubten Ports und ihre Verschluesselung.
PORT_SSL = 465
PORT_STARTTLS = 587
PORTS = {PORT_SSL: "SSL/TLS", PORT_STARTTLS: "STARTTLS"}
#: Zeitlimit je Netzwerkschritt in Sekunden.
ZEITLIMIT = 30

#: Kopfzeilen nur 7-Bit: Umlaute im Namen werden kodiert (RFC 2047), Text- und
#: HTML-Teil als quoted-printable/Base64 - dann braucht es kein 8BITMIME.
_POLICY = policy.SMTP.clone(cte_type="7bit")

ANMELDUNG_ABGELEHNT = (
    "Das Postfach hat die Anmeldung abgelehnt. Bitte Benutzername und Passwort im "
    "Profil pruefen (bei Microsoft 365 und Gmail ist oft ein App-Passwort bzw. die "
    "Freischaltung von SMTP noetig).")


class SmtpFehler(Exception):
    """Ein Versandfehler mit einer Meldung fuer den Nutzer (deutsch)."""


# ---------------------------------------------------------------------------
# Nachricht bauen
# ---------------------------------------------------------------------------

def _liste(wert) -> list:
    if not wert:
        return []
    if isinstance(wert, str):
        return [wert]
    return [str(a) for a in wert if a]


def _ohne_steuerzeichen(text) -> str:
    return "".join(z for z in str(text or "")
                   if unicodedata.category(z) not in ("Cc", "Cf", "Zl", "Zp")).strip()


def text_aus_html(inhalt: str) -> str:
    """Ein einfacher Textteil aus dem HTML: Absaetze und Umbrueche als Zeilen,
    Tags weg, Entitaeten aufgeloest. Grob genuegt - er ist die Alternative
    fuer Programme ohne HTML."""
    text = re.sub(r"(?is)<(script|style|head)\b.*?</\1\s*>", "", inhalt or "")
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|tr|h[1-6]|li|table)\s*>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", "", text)
    text = _html.unescape(text).replace("\xa0", " ")
    zeilen = [re.sub(r"[ \t]+", " ", z).strip() for z in text.splitlines()]
    text = "\n".join(zeilen)
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


def inhalt_als_bytes(inhalt) -> bytes:
    """Den Inhalt eines Anhangs in Bytes - in allen Formen, die die Versender
    an Resend geben: Bytes, Liste von Ints oder Base64-Text (auch mit
    ``data:…;base64,``-Vorsatz aus Altbestand)."""
    if isinstance(inhalt, (bytes, bytearray, memoryview)):
        return bytes(inhalt)
    if isinstance(inhalt, list):
        return bytes(inhalt)
    if isinstance(inhalt, str):
        text = inhalt.strip()
        if text.startswith("data:") and "," in text:
            text = text.split(",", 1)[1]
        try:
            return base64.b64decode(re.sub(r"\s+", "", text), validate=True)
        except (binascii.Error, ValueError) as fehler:
            raise SmtpFehler("Ein Anhang ist nicht lesbar (ungueltige Base64-Daten).") from fehler
    raise SmtpFehler("Ein Anhang hat ein unbekanntes Format.")


def _typ(anhang: dict, dateiname: str) -> tuple:
    typ = anhang.get("content_type") or mimetypes.guess_type(dateiname)[0] \
        or "application/octet-stream"
    haupt, _, unter = str(typ).partition("/")
    return (haupt or "application"), (unter or "octet-stream")


def baue_nachricht(*, absender, to, subject: str, html_content: str, cc=None,
                   attachments=None, inline_attachments=None) -> EmailMessage:
    """Die Mail als `EmailMessage`.

    ``absender``: `services.absender.Absender` (``anzeigename``, ``adresse``,
    ``reply_to``). Kein Bcc im Kopf - der steht nur im Umschlag. Ein CR/LF in
    einem Kopf (Betreff, Absender) ist ein :class:`SmtpFehler`, kein zweiter
    Kopf.
    """
    try:
        nachricht = EmailMessage(policy=_POLICY)
        nachricht["From"] = Address(display_name=absender.anzeigename or "",
                                    addr_spec=absender.adresse)
        nachricht["To"] = [Address(addr_spec=a) for a in _liste(to)]
        if _liste(cc):
            nachricht["Cc"] = [Address(addr_spec=a) for a in _liste(cc)]
        if absender.reply_to:
            nachricht["Reply-To"] = Address(addr_spec=absender.reply_to)
        nachricht["Subject"] = subject or ""
        nachricht["Date"] = formatdate(localtime=True)
        domain = absender.adresse.rpartition("@")[2] or None
        nachricht["Message-ID"] = make_msgid(domain=domain)

        nachricht.set_content(text_aus_html(html_content), charset="utf-8")
        nachricht.add_alternative(html_content or "", subtype="html", charset="utf-8")
        html_teil = nachricht.get_payload()[1]
        for bild in inline_attachments or []:
            name = _ohne_steuerzeichen(bild.get("filename")) or "bild"
            haupt, unter = _typ(bild, name)
            cid = _ohne_steuerzeichen(bild.get("content_id")) or name
            html_teil.add_related(inhalt_als_bytes(bild.get("content")), haupt, unter,
                                  cid=f"<{cid}>", disposition="inline", filename=name)
        for anhang in attachments or []:
            name = _ohne_steuerzeichen(anhang.get("filename")) or "Anhang"
            haupt, unter = _typ(anhang, name)
            nachricht.add_attachment(inhalt_als_bytes(anhang.get("content")), haupt, unter,
                                     filename=name)
        # Einmal serialisieren, damit ein Kopf-Fehler hier faellt und nicht
        # erst nach der Anmeldung am Server.
        nachricht.as_bytes()
        return nachricht
    except SmtpFehler:
        raise
    except (ValueError, TypeError, UnicodeError, MessageError) as fehler:
        raise SmtpFehler(
            "Die Mail laesst sich nicht aufbauen: Betreff, Absender- oder Empfaengerangaben "
            "enthalten unzulaessige Zeichen (etwa einen Zeilenumbruch).") from fehler


def umschlag_empfaenger(to, cc=None, bcc=None, kopie_an=None) -> list:
    """Alle Empfaenger des Umschlags, ohne Dubletten (ohne Gross-/Kleinschreibung)."""
    alle, gesehen = [], set()
    for adresse in _liste(to) + _liste(cc) + _liste(bcc) + _liste(kopie_an):
        adresse = adresse.strip()
        if adresse and adresse.lower() not in gesehen:
            gesehen.add(adresse.lower())
            alle.append(adresse)
    return alle


# ---------------------------------------------------------------------------
# Senden
# ---------------------------------------------------------------------------

def _verbinden(zugang, kontext):
    if zugang.port == PORT_SSL:
        return smtplib.SMTP_SSL(zugang.host, zugang.port, timeout=ZEITLIMIT, context=kontext)
    if zugang.port == PORT_STARTTLS:
        verbindung = smtplib.SMTP(zugang.host, zugang.port, timeout=ZEITLIMIT)
        try:
            verbindung.ehlo()
            if not verbindung.has_extn("starttls"):
                raise SmtpFehler(
                    "Der Mailserver bietet keine verschluesselte Verbindung (STARTTLS) an - "
                    "ohne Verschluesselung wird nicht gesendet. Bitte den Administrator, den "
                    "Mailserver in den Firmendaten zu pruefen (Port 465 statt 587?).")
            verbindung.starttls(context=kontext)
            verbindung.ehlo()
        except BaseException:
            _schliessen(verbindung)
            raise
        return verbindung
    raise SmtpFehler(f"Port {zugang.port} ist nicht erlaubt (nur 465 oder 587).")


def _schliessen(verbindung) -> None:
    try:
        verbindung.quit()
    except (smtplib.SMTPException, OSError) as fehler:
        logger.debug("SMTP-Verbindung nicht sauber beendet: %s", type(fehler).__name__)
        verbindung.close()


def _senden_sync(zugang, nachricht: EmailMessage, absenderadresse: str, empfaenger: list) -> None:
    kontext = ssl.create_default_context()
    verbindung = _verbinden(zugang, kontext)
    try:
        # Erst jetzt, unmittelbar vor der Anmeldung (CLAUDE.md 5.9a).
        passwort = geheimnis.entschluesseln(zugang.password_enc)
        verbindung.login(zugang.username, passwort)
        del passwort

        code, antwort = verbindung.mail(absenderadresse)
        if code != 250:
            verbindung.rset()
            raise smtplib.SMTPSenderRefused(code, antwort, absenderadresse)
        abgelehnt = {}
        for adresse in empfaenger:
            code, antwort = verbindung.rcpt(adresse)
            if code not in (250, 251):
                abgelehnt[adresse] = (code, antwort)
        if abgelehnt:
            # Nichts senden - auch nicht an die angenommenen.
            verbindung.rset()
            raise _TeilweiseAbgelehnt(abgelehnt, len(empfaenger))
        code, antwort = verbindung.data(nachricht.as_bytes())
        if code != 250:
            raise smtplib.SMTPDataError(code, antwort)
    finally:
        _schliessen(verbindung)


class _TeilweiseAbgelehnt(Exception):
    def __init__(self, abgelehnt: dict, gesamt: int):
        super().__init__(f"{len(abgelehnt)} von {gesamt} Empfaengern abgelehnt")
        self.abgelehnt = abgelehnt
        self.gesamt = gesamt


def meldung_fuer(fehler: BaseException, zugang=None) -> str:
    """Eine deutsche, handlungsleitende Meldung fuer den Nutzer."""
    server = f"{zugang.host}:{zugang.port}" if zugang is not None else "Der Mailserver"
    if isinstance(fehler, (SmtpFehler, geheimnis.GeheimnisFehler)):
        return str(fehler)
    if isinstance(fehler, smtplib.SMTPAuthenticationError):
        return ANMELDUNG_ABGELEHNT
    if isinstance(fehler, smtplib.SMTPSenderRefused):
        return ("Das Postfach hat die Absenderadresse abgelehnt. Bitte im Profil eine "
                "Absenderadresse eintragen, mit der dieses Postfach senden darf.")
    if isinstance(fehler, _TeilweiseAbgelehnt):
        anzahl = len(fehler.abgelehnt)
        return (f"Der Mailserver hat {anzahl} von {fehler.gesamt} Empfaenger"
                f"{'n' if fehler.gesamt != 1 else ''} abgelehnt "
                f"({', '.join(sorted(fehler.abgelehnt))}). Die Mail wurde an niemanden "
                "verschickt.")
    if isinstance(fehler, smtplib.SMTPRecipientsRefused):
        return "Der Mailserver hat die Empfaenger abgelehnt. Die Mail wurde nicht verschickt."
    if isinstance(fehler, smtplib.SMTPNotSupportedError):
        return ("Der Mailserver unterstuetzt einen noetigen Schritt nicht (Anmeldung oder "
                "STARTTLS). Bitte den Administrator, den Mailserver in den Firmendaten zu pruefen.")
    if isinstance(fehler, ssl.SSLCertVerificationError):
        return (f"Das Zertifikat von {server} ist nicht gueltig. Bitte den Administrator, den "
                "Servernamen in den Firmendaten zu pruefen.")
    if isinstance(fehler, ssl.SSLError):
        return (f"Die verschluesselte Verbindung zu {server} ist gescheitert. Passt der Port "
                "(465 = SSL/TLS, 587 = STARTTLS)?")
    if isinstance(fehler, (socket.timeout, TimeoutError)):
        return (f"{server} antwortet nicht (Zeitueberschreitung). Ist der ausgehende Port "
                "vom Server aus offen?")
    if isinstance(fehler, socket.gaierror):
        return (f"Den Mailserver {zugang.host if zugang else ''} gibt es nicht (Name unbekannt). "
                "Bitte den Servernamen in den Firmendaten pruefen.")
    if isinstance(fehler, smtplib.SMTPServerDisconnected):
        return f"{server} hat die Verbindung unerwartet beendet."
    if isinstance(fehler, smtplib.SMTPResponseException):
        return f"Der Mailserver hat die Mail abgelehnt (Code {fehler.smtp_code})."
    if isinstance(fehler, smtplib.SMTPException):
        return "Der Versand ueber das Postfach ist gescheitert."
    if isinstance(fehler, OSError):
        return f"{server} ist nicht erreichbar."
    return "Der Versand ueber das Postfach ist gescheitert."


async def senden(*, absender, to, subject: str, html_content: str, attachments=None,
                 cc=None, bcc=None, inline_attachments=None) -> dict:
    """Eine Mail ueber das Postfach in ``absender.smtp`` verschicken.

    Rueckgabe wie `EmailService.send_email`: ``{"success": True, "message",
    "recipients", "email_id"}`` oder ``{"success": False, "reason":
    "send_failed", "error": <Meldung fuer den Nutzer>}``.
    """
    zugang = absender.smtp
    empfaenger = _liste(to)
    if not empfaenger:
        return {"success": False, "reason": "send_failed", "error": "Kein Empfaenger angegeben"}
    anzeige = ", ".join(empfaenger)
    try:
        nachricht = baue_nachricht(absender=absender, to=empfaenger, subject=subject,
                                   html_content=html_content, cc=cc, attachments=attachments,
                                   inline_attachments=inline_attachments)
        umschlag = umschlag_empfaenger(
            empfaenger, cc, bcc, absender.adresse if zugang.bcc_self else None)
        await asyncio.to_thread(_senden_sync, zugang, nachricht, absender.adresse, umschlag)
    except (SmtpFehler, geheimnis.GeheimnisFehler, smtplib.SMTPException,
            _TeilweiseAbgelehnt, OSError) as fehler:
        meldung = meldung_fuer(fehler, zugang)
        # Ins Log nur Domains und die Art des Fehlers - nie Passwort, nie
        # volle Adressen, kein Traceback (AUDIT.md #113).
        logger.error("SMTP-Versand an %s ueber %s fehlgeschlagen: %s: %s",
                     nur_domain(anzeige), zugang.host, type(fehler).__name__,
                     nur_domain(meldung)[:300])
        return {"success": False, "reason": "send_failed", "error": meldung}
    return {
        "success": True,
        "message": f"E-Mail an {anzeige} gesendet",
        "recipients": empfaenger,
        "email_id": nachricht["Message-ID"],
        "weg": "smtp",
    }
