"""Wer eine Mail verschickt: der From-Kopf und die Antwortadresse
(seit 2026-11-26, CLAUDE.md 5.9a).

Vorher stand im From-Kopf jeder Mail "{Firmenname} <SENDER_EMAIL>", ohne
Reply-To, und der Firmenname war ein Zustand am Modul-Singleton
(`EmailService.set_company_name`) - bei zwei gleichzeitigen Anfragen nicht
sicher, und die Abweichungs-Mail setzte ihn nie ("Business Central" nach
einem Neustart). Der Wunsch des Kunden: die angezeigte Absenderadresse ist
die des Versenders.

**Weg A (Vorgabe):** ``"Vorname Nachname – Firma" <SENDER_EMAIL>`` und
``reply_to`` = die Adresse des Mitarbeiters. Die technische Adresse bleibt
auf der bei Resend bestaetigten Versand-Domain; Antworten gehen an ihn.

**Weg B (Schalter ``MAIL_FROM_DOMAINS``):** ``"Vorname Nachname – Firma"
<adresse.des.mitarbeiters>`` - nur, wenn die Domain seiner Adresse in der
kommagetrennten Liste steht (ohne Gross-/Kleinschreibung, exakte Domain).
Resend nimmt als Absender nur bestaetigte Domains an; eine nicht bestaetigte
in der Liste liesse jede Mail scheitern. Leer = aus. ``reply_to`` bleibt.

**Rueckfaelle:** ohne Namen nur der Firmenname; ohne (gueltige) Adresse kein
``reply_to`` und nie Weg B.

**Kopf-Sicherheit:** Name und Firmenname sind Eingaben und landen in einem
Mail-Kopf. Steuerzeichen (auch Zeilenumbrueche) fallen weg, ebenso ``"``,
``\\``, ``<`` und ``>`` - so entsteht weder ein zweiter Kopf noch eine zweite
Adresse; der Rest steht in Anfuehrungszeichen (RFC 5322, ein Komma ist dort
erlaubt). Laenge begrenzt. Der Kopf ist **kein HTML** (5.9a): ``&`` bleibt.

**Weg SMTP (seit 2026-12-01):** hat der Mitarbeiter im Profil sein eigenes
Postfach hinterlegt (und der Admin den Mailserver in den Firmendaten), geht
die Mail per SMTP ueber dieses Postfach: ``"Vorname Nachname – Firma"
<absenderadresse>``, ``reply_to`` = dieselbe Adresse, ``smtp`` traegt den
Zugang (`SmtpZugang`). Welcher Weg gilt, entscheidet allein
`helpers/versand.absender_des_nutzers`; dieses Modul kennt keine Datenbank.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field

#: Hoechstlaenge des Anzeigenamens im From-Kopf.
MAX_NAME = 120
TRENNER = " – "
VORGABE_FIRMA = "Business Central"

#: Eine einfache Adresse: genau ein @, keine Leer-/Steuerzeichen und keine
#: Zeichen, die im Kopf eine zweite Adresse oeffnen. Die echte Pruefung macht
#: `EmailStr` am Nutzer; das hier ist der Riegel fuer den Kopf.
_ADRESSE = re.compile(r"^[^\s@<>\",;\\()\[\]:]+@[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$")


@dataclass(frozen=True)
class SmtpZugang:
    """Das eigene Postfach eines Mitarbeiters (CLAUDE.md 5.9a, Weg SMTP).

    ``password_enc`` ist das **verschluesselte** Passwort (`utils/geheimnis`);
    entschluesselt wird erst unmittelbar vor der Anmeldung am Server
    (`services/smtp_versand`). Es steht nie in einer ``repr``, also auch in
    keinem Log und keinem Traceback.
    """
    host: str
    port: int                # 465 (SSL/TLS) oder 587 (STARTTLS)
    username: str
    password_enc: str = field(repr=False)
    bcc_self: bool = False


@dataclass(frozen=True)
class Absender:
    """Was `EmailService.send_email` in den Kopf schreibt."""
    from_kopf: str           # '"Name – Firma" <adresse>'
    adresse: str             # die technische Absenderadresse
    reply_to: str | None     # Antwortadresse (der Mitarbeiter) oder None
    weg: str                 # "A" (Versand-Domain), "B" (eigene Adresse) oder "SMTP"
    #: Der Anzeigename ohne Anfuehrungszeichen ("Name – Firma").
    anzeigename: str = ""
    #: Gesetzt nur bei Weg SMTP: der Zugang zum eigenen Postfach.
    smtp: SmtpZugang | None = None


def kopf_text(wert) -> str:
    """Ein Wert fuer den Anzeigenamen: ohne Steuerzeichen, ohne die Zeichen,
    die den Namen verlassen koennten, Leerraum zusammengefasst."""
    text = "".join(" " if unicodedata.category(z) in ("Cc", "Cf", "Zl", "Zp") else z
                   for z in str(wert or ""))
    text = re.sub(r'["\\<>]', "", text)
    return re.sub(r"\s+", " ", text).strip()


def gueltige_adresse(adresse) -> str | None:
    """Die Adresse, wenn sie als einzelne Adresse in einen Kopf darf."""
    if not isinstance(adresse, str):
        adresse = str(adresse or "")
    adresse = adresse.strip()
    return adresse if adresse and _ADRESSE.match(adresse) else None


def freigegebene_domains(wert: str | None = None) -> set:
    """``MAIL_FROM_DOMAINS`` als Menge kleingeschriebener Domains."""
    roh = os.environ.get("MAIL_FROM_DOMAINS", "") if wert is None else wert
    return {d.strip().lower().lstrip("@") for d in str(roh or "").split(",") if d.strip()}


def _name(nutzer) -> str:
    vorname = getattr(nutzer, "first_name", None) if not isinstance(nutzer, dict) else nutzer.get("first_name")
    nachname = getattr(nutzer, "last_name", None) if not isinstance(nutzer, dict) else nutzer.get("last_name")
    return kopf_text(" ".join(filter(None, (kopf_text(vorname), kopf_text(nachname)))))


def _email(nutzer):
    return nutzer.get("email") if isinstance(nutzer, dict) else getattr(nutzer, "email", None)


def absender_fuer(nutzer, firmenname, sender_email: str, *, domains: set | None = None) -> Absender:
    """Der Absender einer Mail, die ``nutzer`` verschickt.

    ``nutzer``: `User` oder dict (Vor-/Nachname, E-Mail). ``firmenname``: aus
    den Firmendaten, je Aufruf. ``sender_email``: die technische Adresse
    (``SENDER_EMAIL``). ``domains``: freigegebene Domains fuer Weg B, ohne
    Angabe aus ``MAIL_FROM_DOMAINS``.
    """
    anzeige = anzeigename(nutzer, firmenname)
    eigene = gueltige_adresse(_email(nutzer)) if nutzer is not None else None
    erlaubt = freigegebene_domains() if domains is None else {d.lower() for d in domains}
    weg_b = bool(eigene and eigene.rsplit("@", 1)[1].lower() in erlaubt)
    adresse = eigene if weg_b else (gueltige_adresse(sender_email) or str(sender_email or "").strip())
    return Absender(from_kopf=f'"{anzeige}" <{adresse}>', adresse=adresse,
                    reply_to=eigene, weg="B" if weg_b else "A", anzeigename=anzeige)


def anzeigename(nutzer, firmenname) -> str:
    """„Vorname Nachname – Firma“, ohne Namen nur die Firma; kopfsicher, gekuerzt."""
    firma = kopf_text(firmenname) or VORGABE_FIRMA
    name = _name(nutzer) if nutzer is not None else ""
    anzeige = f"{name}{TRENNER}{firma}" if name else firma
    if len(anzeige) > MAX_NAME:
        anzeige = anzeige[:MAX_NAME].rstrip()
    return anzeige


def absender_smtp(nutzer, firmenname, zugang: SmtpZugang, absenderadresse: str) -> Absender | None:
    """Der Absender bei Weg SMTP: die Absenderadresse des eigenen Postfachs als
    ``from`` **und** ``reply_to``, Anzeigename wie bei Weg A/B.

    ``None``, wenn die Adresse nicht als einzelne Adresse in einen Kopf darf -
    dann gilt der Aufrufer den bisherigen Weg.
    """
    adresse = gueltige_adresse(absenderadresse)
    if not adresse or zugang is None:
        return None
    anzeige = anzeigename(nutzer, firmenname)
    return Absender(from_kopf=f'"{anzeige}" <{adresse}>', adresse=adresse, reply_to=adresse,
                    weg="SMTP", anzeigename=anzeige, smtp=zugang)
