"""Verschluesselung gespeicherter Zugangsdaten (seit 2026-12-01, CLAUDE.md 5.9a).

Gebraucht fuer das Passwort des eigenen Postfachs (SMTP), das ein Mitarbeiter
im Profil hinterlegt. Ein Hash wie beim Login geht nicht: das Passwort muss
beim Versand wieder im Klartext vorliegen. Es steht deshalb verschluesselt am
Nutzer (``smtp.password_enc``), der Schluessel nur in der Umgebung.

* **Schluessel:** ``SMTP_SECRET_KEY``, eine beliebige Zeichenkette mit
  mindestens 32 Zeichen (``openssl rand -hex 32``). Daraus wird der
  Fernet-Schluessel abgeleitet: ``urlsafe_b64encode(sha256(secret))``. So
  passt jede Zeichenkette, und niemand muss ein Fernet-Format kennen.
* **Fehlt er oder ist er zu kurz, ist die Funktion aus** - kein Startabbruch.
  Die Anwendung versendet dann wie bisher ueber Resend; die Profil-Endpunkte
  antworten mit 503 und sagen, was fehlt. Eine Warnung steht einmal im Log.
* **Ein gewechselter Schluessel** macht gespeicherte Passwoerter unlesbar.
  Das ist ein sauberer Fehler (:class:`NichtEntschluesselbar`) mit dem
  Hinweis, das Passwort neu einzutragen - kein 500.

Fernet (AES-128-CBC mit HMAC-SHA256) aus ``cryptography``. Die Bibliothek
wird erst beim ersten Zugriff geladen: fehlt sie in einer alten lokalen
Umgebung, ist die Funktion aus, statt den Start zu verhindern.
"""
from __future__ import annotations

import base64
import hashlib
import logging
import os

logger = logging.getLogger(__name__)

#: Umgebungsvariable mit dem Schluessel.
SCHLUESSEL_VARIABLE = "SMTP_SECRET_KEY"
#: Mindestlaenge des Schluessels in Zeichen.
MIN_LAENGE = 32

_gewarnt: set = set()


class GeheimnisFehler(Exception):
    """Die Verschluesselung ist nicht eingerichtet oder nicht nutzbar."""


class NichtEntschluesselbar(GeheimnisFehler):
    """Ein gespeichertes Token passt nicht zum aktuellen Schluessel."""


def _warnen_einmal(art: str, text: str) -> None:
    if art not in _gewarnt:
        _gewarnt.add(art)
        logger.warning(text)


def grund() -> str | None:
    """``None``, wenn die Verschluesselung nutzbar ist, sonst der Grund."""
    schluessel = os.environ.get(SCHLUESSEL_VARIABLE) or ""
    if not schluessel.strip():
        return (f"{SCHLUESSEL_VARIABLE} ist auf dem Server nicht gesetzt - der Versand "
                "ueber das eigene Postfach ist deshalb abgeschaltet.")
    if len(schluessel.strip()) < MIN_LAENGE:
        return (f"{SCHLUESSEL_VARIABLE} ist kuerzer als {MIN_LAENGE} Zeichen - der Versand "
                "ueber das eigene Postfach ist deshalb abgeschaltet.")
    try:
        import cryptography.fernet  # noqa: F401
    except ImportError:
        return ("Die Bibliothek 'cryptography' fehlt auf dem Server - der Versand ueber "
                "das eigene Postfach ist deshalb abgeschaltet.")
    return None


def eingerichtet() -> bool:
    """Ist ein brauchbarer Schluessel gesetzt? Warnt einmal, wenn nicht."""
    fehler = grund()
    if fehler:
        _warnen_einmal(fehler, fehler)
        return False
    return True


def _fernet():
    fehler = grund()
    if fehler:
        _warnen_einmal(fehler, fehler)
        raise GeheimnisFehler(fehler)
    from cryptography.fernet import Fernet
    schluessel = os.environ[SCHLUESSEL_VARIABLE].strip()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(schluessel.encode("utf-8")).digest()))


def verschluesseln(text: str) -> str:
    """``text`` verschluesseln; das Ergebnis ist ASCII und kann in die Datenbank."""
    return _fernet().encrypt(str(text).encode("utf-8")).decode("ascii")


def entschluesseln(token: str) -> str:
    """Ein Token aus :func:`verschluesseln` zurueckverwandeln.

    Passt es nicht zum aktuellen Schluessel (gewechselt) oder ist es kaputt,
    kommt :class:`NichtEntschluesselbar` mit einer Meldung fuer den Nutzer.
    """
    fernet = _fernet()
    from cryptography.fernet import InvalidToken
    try:
        return fernet.decrypt(str(token or "").encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeError, ValueError, TypeError) as fehler:
        raise NichtEntschluesselbar(
            "Das gespeicherte Postfach-Passwort laesst sich nicht mehr lesen "
            "(der Schluessel auf dem Server wurde geaendert). Bitte das Passwort "
            "im Profil neu eintragen.") from fehler
