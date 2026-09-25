"""
Absicherung des E-Mail-Versands (AUDIT.md #7).

Fuenf Endpunkte verschicken Post ueber das Resend-Konto der Firma. Sie nahmen
Empfaenger, Betreff, Text **und** Anhang unveraendert aus dem Request:

* der Text landete **roh** im HTML der Mail (`custom_message`,
  `services/email_service.py`) - ein Mitarbeiter konnte damit beliebiges Markup
  und beliebige Links unterbringen, abgeschickt mit der Absenderadresse und
  dem Briefkopf der Firma;
* der Anhang hatte weder Endungs- noch Groessenpruefung - eine `.exe` als
  Base64 ging genauso raus wie ein PDF;
* die Abweichungs-Mail im Wareneingang war vollends frei: Empfaenger, Betreff
  und HTML-Rumpf kamen aus dem Request, ein Belegbezug war **optional**.

Was hier passiert und was bewusst **nicht**:

* **Empfaenger** wird auf eine syntaktisch gueltige Adresse geprueft. Eine
  Beschraenkung auf hinterlegte Adressen waere der naechste Schritt - sie
  wuerde aber ein dokumentiertes Verhalten brechen: beide Mail-Dialoge haben
  ein freies Adressfeld, und CLAUDE.md 5.9 beschreibt genau diesen Fall
  ("bei einer frei eingetippten Adresse"). Das ist eine kaufmaennische
  Entscheidung, keine technische.
* **Freitext** wird escaped. Damit kann die Mail keine fremden Links, keine
  fremden Bilder und kein fremdes Layout mehr enthalten - der Teil, der eine
  Phishing-Mail ueberhaupt erst ueberzeugend macht.
* **Anhaenge** duerfen nur noch die Typen aus `ALLOWED_EXTENSIONS` und sind
  auf `MAX_CUSTOMER_FILE_BYTES` begrenzt - dieselben Regeln wie bei den
  Kundendateien.
"""
from __future__ import annotations

import base64
import binascii
import html as _html
import re
from pathlib import Path
from typing import Optional

from fastapi import HTTPException

from utils.attachments import ALLOWED_EXTENSIONS, MAX_CUSTOMER_FILE_BYTES

#: Bewusst pragmatisch: keine vollstaendige RFC-5322-Grammatik, sondern die
#: Form, die Resend akzeptiert. Wichtig ist vor allem, dass weder Leerzeichen
#: noch Zeilenumbrueche durchkommen.
_EMAIL = re.compile(r"^[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}$")


#: Eine Adresse irgendwo in einem Text (Fehlermeldung, Traceback).
_ADRESSE_IM_TEXT = re.compile(r"[^\s<>()\[\]\"'`,;:]+@([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)")


def nur_domain(text) -> str:
    """Jede E-Mail-Adresse in `text` auf ihre Domain kuerzen: `…@firma.de`.

    Fuers **Log** (AUDIT.md #113). Bei einem gescheiterten Versand stand die
    volle Empfaengeradresse im Container-Log - dazu noch einmal in der
    Fehlermeldung von Resend. Wer die Adresse braucht, findet den Versuch im
    Beleg; das Log soll sagen, *dass* und *wohin ungefaehr* es schiefging.
    """
    return _ADRESSE_IM_TEXT.sub(lambda m: "…@" + m.group(1), str(text))


def clean_recipient(value, feld: str = "recipient_email") -> str:
    """Empfaengeradresse pruefen und normalisiert zurueckgeben."""
    adresse = (value or "").strip()
    if not adresse:
        raise HTTPException(status_code=400, detail=f"{feld} fehlt")
    if not _EMAIL.match(adresse):
        raise HTTPException(status_code=422, detail=f"Keine gueltige E-Mail-Adresse: {adresse[:80]}")
    return adresse


def clean_subject(value, vorgabe: str = "") -> str:
    """Betreff ohne Zeilenumbrueche.

    Resend nimmt den Betreff als JSON-Feld, ein Umbruch waere dort kein
    klassisches Header-Splitting - er hat in einem Betreff trotzdem nichts
    verloren.
    """
    betreff = (value if value not in (None, "") else vorgabe) or ""
    betreff = str(betreff).replace("\r", " ").replace("\n", " ").strip()
    return betreff[:200]


def clean_text_block(value) -> str:
    """Freitext fuer die Einbettung in HTML: escaped, Umbrueche bleiben.

    Vorher landete der Text unveraendert im Mail-HTML.
    """
    if not value:
        return ""
    escaped = _html.escape(str(value), quote=False)
    return escaped.replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<br>")


def clean_attachment(daten: Optional[dict], vorgabe_name: str = "Anhang.pdf") -> Optional[dict]:
    """Einen mitgeschickten Anhang pruefen.

    ``None``, wenn keiner dabei ist. Sonst ein Dict mit ``filename`` und
    ``content`` (Base64) - oder ein 4xx, wenn Typ oder Groesse nicht passen.
    """
    if not daten or not daten.get("content"):
        return None

    name = str(daten.get("filename") or vorgabe_name).strip() or vorgabe_name
    # Nur der reine Dateiname: ein Pfad im Namen hat in einer Mail nichts zu
    # suchen und verwirrt je nach Mailprogramm.
    name = Path(name.replace("\\", "/")).name
    endung = Path(name).suffix.lower()
    if endung not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Anhang '{name}': Dateityp {endung or '(ohne)'} ist nicht erlaubt",
        )

    inhalt = daten["content"]
    try:
        roh = base64.b64decode(inhalt, validate=True) if isinstance(inhalt, str) else bytes(inhalt)
    except (binascii.Error, ValueError, TypeError):
        raise HTTPException(status_code=422, detail=f"Anhang '{name}': ungueltige Base64-Daten")
    if len(roh) > MAX_CUSTOMER_FILE_BYTES:
        grenze = MAX_CUSTOMER_FILE_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"Anhang '{name}' ist groesser als {grenze} MB")

    return {"filename": name, "content": inhalt}
