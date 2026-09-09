"""Antwort-Helfer für Beleg-PDFs.

Beleg-PDFs werden im Browser **angezeigt**, nicht heruntergeladen: das Frontend
öffnet sie über `utils/downloadFile.openPdfInNewTab` in einem neuen Tab. Dafür
muss `Content-Disposition` auf `inline` stehen — `FileResponse(filename=...)`
setzt von sich aus `attachment`, und dann landete die Datei trotz neuem Tab im
Download-Ordner, während der Tab leer blieb.

Der Dateiname bleibt im Header: er ist der Vorschlag, wenn jemand das PDF aus
dem Viewer heraus speichert.

Gilt bewusst nur für Belege. Echte Dateidownloads (DATEV-Stapel,
Eingangsrechnungs-Dateien, Frachtdokumente, Kundendateien) bleiben `attachment`.
"""
import logging
import os
from urllib.parse import quote

from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

logger = logging.getLogger(__name__)


def _wegraeumen(path: str) -> None:
    """Die abgelegte Datei nach dem Ausliefern entfernen (AUDIT.md #34).

    Jede PDF-Erzeugung schrieb nach `/tmp/...` und liess die Datei dort liegen.
    Ein Rechnungs-PDF traegt Namen und Anschrift des Kunden; die Dateien
    sammelten sich unbegrenzt an, tauchten in keiner Loeschkaskade auf und
    standen in keinem Backup-Konzept.
    """
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError as exc:      # pragma: no cover - Aufraeumen darf nie stoeren
        logger.warning("PDF %s liess sich nicht entfernen: %s", path, exc)


def inline_pdf(path: str, filename: str) -> FileResponse:
    """PDF-Datei als `inline`-Antwort — zum Anzeigen im Browser-Tab.

    `filename` darf Umlaute enthalten; Header tragen nur ASCII, deshalb
    zusätzlich `filename*` nach RFC 5987 (gleiche Konvention wie in
    `routes/customer_files.py`).
    """
    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    disposition = (
        f'inline; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )
    return FileResponse(
        path=path,
        media_type="application/pdf",
        headers={"Content-Disposition": disposition},
        # Nach dem Ausliefern loeschen: die Datei ist eine Momentaufnahme, sie
        # wird bei jedem Aufruf neu erzeugt (AUDIT.md #34).
        background=BackgroundTask(_wegraeumen, path),
    )
