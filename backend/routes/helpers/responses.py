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
from urllib.parse import quote

from fastapi.responses import FileResponse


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
    )
