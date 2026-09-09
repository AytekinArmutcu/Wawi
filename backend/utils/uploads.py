"""
Pruefung hochgeladener Dateien (AUDIT.md #8).

Drei Endpunkte nehmen Dateien per Multipart entgegen und legten sie ohne jede
Pruefung auf der Platte ab: Eingangsrechnungen (`routes/invoices.py`) sowie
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


def check_size(inhalt: bytes, name: str = "Datei") -> None:
    if len(inhalt) > MAX_UPLOAD_BYTES:
        grenze = MAX_UPLOAD_BYTES // (1024 * 1024)
        raise HTTPException(status_code=413, detail=f"{name} ist groesser als {grenze} MB")


def pruefe_upload(filename: str | None, inhalt: bytes,
                  vorgabe_endung: str = "") -> Tuple[str, str]:
    """Endung und Inhaltstyp einer hochgeladenen Datei.

    Gibt ``(endung, content_type)`` zurueck oder wirft 422/413.
    """
    endung = safe_extension(filename, vorgabe_endung)
    check_size(inhalt, Path(str(filename or "Datei")).name or "Datei")
    return endung, content_type_for(endung)
