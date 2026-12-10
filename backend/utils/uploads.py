"""
Pruefung hochgeladener Dateien (AUDIT.md #8).

Drei Endpunkte nehmen Dateien per Multipart entgegen und legten sie ohne jede
Pruefung auf der Platte ab: Eingangsrechnungen (`routes/incoming_invoices.py`) sowie
Frachtdokumente und Kunden-Lieferscheine (`routes/logistics.py`).

Was fehlte:

* **Keine Endungspruefung.** Der Dateiname bestimmt die Endung auf der Platte
  (``uuid + os.path.splitext(filename)[1]``) - eine ``.html`` wurde genauso
  gespeichert wie ein PDF.
* **Keine Groessenpruefung.** Caddy laesst 100 MB je Anfrage durch, beliebig
  oft (``deploy/Caddyfile``).
* **Der Inhaltstyp kam vom Client** (``file.content_type``) und wurde so in
  der Datenbank abgelegt. Das Frontend baute daraus einen Blob und oeffnete
  ihn - und ``blob:``-URLs laufen im Origin der Anwendung. Eine hochgeladene
  ``rechnung.html`` mit ``text/html`` und einem Skript darin las damit beim
  naechsten Kollegen, der auf "Ansehen" klickt, das Token aus dem
  ``localStorage``.

Der Typ wird deshalb **aus der Endung abgeleitet**, nie aus dem Request. Was
nicht in der Tabelle steht, gilt als ``application/octet-stream`` - der Browser
laedt es dann herunter, statt es darzustellen.
"""
from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException

from utils.attachments import ALLOWED_EXTENSIONS

#: 25 MB. Eingescannte Rechnungen und Palettenscheine liegen weit darunter;
#: der Wert soll vor allem verhindern, dass jemand die Platte vollschreibt.
MAX_UPLOAD_BYTES = 25 * 1024 * 1024

#: Erlaubte Endungen. Basis ist die Liste der Kundendateien; dazu kommt `.xml`,
#: weil eine Eingangsrechnung auch als E-Rechnung (ZUGFeRD/Factur-X) eintreffen
#: kann. Die Kundendatei-Regel selbst bleibt unveraendert - sie hat einen
#: anderen Zweck (Druckdaten).
UPLOAD_ALLOWED_EXTENSIONS = ALLOWED_EXTENSIONS | {".xml"}

#: Endung -> Inhaltstyp. Bewusst knapp: alles, was hier nicht steht, wird als
#: `application/octet-stream` ausgeliefert und damit heruntergeladen statt
#: angezeigt. `text/html` taucht hier absichtlich **nicht** auf.
UPLOAD_MIME = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".bmp": "image/bmp",
    ".xml": "application/xml",
    ".csv": "text/csv",
    ".txt": "text/plain",
}

FALLBACK_MIME = "application/octet-stream"


def safe_extension(filename: str | None, vorgabe: str = "") -> str:
    """Endung aus dem Dateinamen, geprueft gegen die Positivliste.

    Der Dateiname kommt vom Client und landet als Endung auf der Platte -
    deshalb nur der reine Name (kein Pfad) und nur bekannte Endungen.
    """
    name = Path(str(filename or "").replace("\\", "/")).name
    endung = Path(name).suffix.lower()
    if not endung and vorgabe:
        return vorgabe
    if endung not in UPLOAD_ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=422,
            detail=f"Dateityp {endung or '(ohne Endung)'} ist nicht erlaubt",
        )
    return endung


def content_type_for(endung: str) -> str:
    """Inhaltstyp **aus der Endung**, nie aus dem Request."""
    return UPLOAD_MIME.get(endung.lower(), FALLBACK_MIME)


def content_type_for_name(filename) -> str:
    """Inhaltstyp aus dem **Dateinamen** - ohne Pruefung der Endung.

    Fuer bereits gespeicherte Dateien (AUDIT.md #109): deren Endung wurde beim
    Hochladen geprueft, und was nicht in :data:`UPLOAD_MIME` steht (`.svg`,
    `.ai`, `.zip` ...), geht als `application/octet-stream` hinaus.
    """
    name = Path(str(filename or "").replace("\\", "/")).name
    return content_type_for(Path(name).suffix)


def check_size(inhalt: bytes, name: str = "Datei") -> None:
    if len(inhalt) > MAX_UPLOAD_BYTES:
        grenze = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"{name} ist groesser als {grenze} MB")


#: Blockgroesse beim Lesen eines Uploads (AUDIT.md #91).
LESEBLOCK = 1024 * 1024


async def lese_begrenzt(file, name: str = "Datei") -> bytes:
    """Den Upload blockweise lesen und **beim Ueberschreiten abbrechen**
    (AUDIT.md #91).

    Vorher las ``await file.read()`` die ganze Datei in den Speicher, und erst
    danach griff die 25-MB-Grenze. Caddy laesst 100 MB durch; der einzige
    Arbeitsprozess hielt damit je gleichzeitigem Upload bis zu 100 MB, und
    ein angemeldeter Nutzer legte den Dienst mit ein paar parallelen
    Aufrufen lahm.
    """
    teile, gesamt = [], 0
    while True:
        block = await file.read(LESEBLOCK)
        if not block:
            break
        gesamt += len(block)
        if gesamt > MAX_UPLOAD_BYTES:
            grenze = MAX_UPLOAD_BYTES // (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"{name} ist groesser als {grenze} MB")
        teile.append(block)
    return b"".join(teile)


def _xml(inhalt: bytes) -> bool:
    return inhalt.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"<")


#: Woran der Inhalt einer Endung zu erkennen ist (AUDIT.md #91). Geprueft
#: wurde vorher nur die Endung: jede Datei namens `x.pdf` wurde als PDF
#: gespeichert und spaeter als PDF geoeffnet. Endungen ohne Eintrag (Text,
#: CSV, Grafikformate der Druckvorstufe) bleiben ungeprueft - sie gehen ohnehin
#: als `application/octet-stream` hinaus.
SIGNATUREN = {
    ".pdf": lambda d: b"%PDF-" in d[:1024],
    ".png": lambda d: d.startswith(b"\x89PNG\r\n\x1a\n"),
    ".jpg": lambda d: d.startswith(b"\xff\xd8\xff"),
    ".jpeg": lambda d: d.startswith(b"\xff\xd8\xff"),
    ".gif": lambda d: d.startswith((b"GIF87a", b"GIF89a")),
    ".webp": lambda d: d[:4] == b"RIFF" and d[8:12] == b"WEBP",
    ".tif": lambda d: d.startswith((b"II*\x00", b"MM\x00*")),
    ".tiff": lambda d: d.startswith((b"II*\x00", b"MM\x00*")),
    ".bmp": lambda d: d.startswith(b"BM"),
    ".xml": _xml,
    ".zip": lambda d: d.startswith((b"PK\x03\x04", b"PK\x05\x06")),
    ".docx": lambda d: d.startswith(b"PK\x03\x04"),
    ".xlsx": lambda d: d.startswith(b"PK\x03\x04"),
    ".doc": lambda d: d.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
    ".xls": lambda d: d.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
}


def check_content(endung: str, inhalt: bytes) -> None:
    """422, wenn der Inhalt nicht zur Endung passt."""
    pruefer = SIGNATUREN.get(endung.lower())
    if pruefer and not pruefer(inhalt):
        raise HTTPException(
            status_code=422,
            detail=f"Der Inhalt ist keine {endung.lstrip('.').upper()}-Datei",
        )


def pruefe_upload(filename: str | None, inhalt: bytes,
                  vorgabe_endung: str = "") -> Tuple[str, str]:
    """Endung und Inhaltstyp einer hochgeladenen Datei.

    Gibt ``(endung, content_type)`` zurueck oder wirft 422/413.
    """
    endung = safe_extension(filename, vorgabe_endung)
    check_size(inhalt, Path(str(filename or "Datei")).name or "Datei")
    check_content(endung, inhalt)
    return endung, content_type_for(endung)


# ---------------------------------------------------------------------------
# Gespeicherte Dateien wiederfinden (AUDIT.md #84, #110)
# ---------------------------------------------------------------------------

#: Ablage der Frachtdokumente und Kunden-Lieferscheine (`routes/logistics.py`).
FREIGHT_DOC_DIR = "/app/backend/uploads/freight_docs"
#: Ablage der Eingangsrechnungen (`routes/incoming_invoices.py`).
INCOMING_INVOICE_DIR = "/app/uploads/incoming_invoices"

_log = logging.getLogger(__name__)


def pfad_im_verzeichnis(pfad, basis: str) -> str | None:
    """Den gespeicherten Dateipfad nur liefern, wenn er **im** Ablageordner liegt.

    Ausgeliefert und geloescht wird ueber `file_path` aus der Datenbank. Heute
    setzt ihn nur der Upload selbst; sobald aber ein Import oder ein
    Schreibweg dazukommt, waere ein `/etc/passwd` darin ein Leseweg auf
    beliebige Dateien - und ein Loeschweg (AUDIT.md #110). Aufgeloest wird ueber
    `realpath`, damit weder `..` noch ein symbolischer Link hinausfuehrt.
    """
    if not pfad or not isinstance(pfad, str):
        return None
    basis_echt = os.path.realpath(basis)
    echt = os.path.realpath(pfad)
    try:
        if os.path.commonpath([basis_echt, echt]) != basis_echt or echt == basis_echt:
            return None
    except ValueError:  # anderes Laufwerk (Windows)
        return None
    return echt


def datei_entfernen(pfad, basis: str) -> bool:
    """Datei loeschen, sofern sie im Ablageordner liegt. Ein Fehler wird
    geloggt und nicht weitergereicht: der Datensatz ist dann schon weg, und
    eine liegengebliebene Datei raeumt `scripts/cleanup_freight_docs` ab."""
    echt = pfad_im_verzeichnis(pfad, basis)
    if not echt or not os.path.isfile(echt):
        return False
    try:
        os.remove(echt)
        return True
    except OSError as exc:
        _log.warning("Datei nicht entfernt (%s): %s", os.path.basename(echt), exc)
        return False
