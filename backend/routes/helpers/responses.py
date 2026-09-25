"""Antwort-Helfer für Beleg-PDFs.

Beleg-PDFs werden im Browser **angezeigt**, nicht heruntergeladen: das Frontend
öffnet sie über `utils/downloadFile.openPdfInNewTab` in einem neuen Tab. Dafür
muss `Content-Disposition` auf `inline` stehen — `FileResponse(filename=...)`
setzt von sich aus `attachment`, und dann landete die Datei trotz neuem Tab im
Download-Ordner, während der Tab leer blieb.

Der Dateiname bleibt im Header: er ist der Vorschlag, wenn jemand das PDF aus
dem Viewer heraus speichert.

**Aus dem Speicher, nicht aus einer Datei** (seit 2026-09-25, AUDIT.md #103).
Vorher schrieb jeder Abruf nach `/tmp/<art>/<belegnummer>.pdf` und lieferte
diese Datei aus. Zwei gleichzeitige Abrufe desselben Belegs schrieben dieselbe
Datei: der erste Leser bekam Bruchstücke ("Too little data for declared
Content-Length"), und das Aufräumen des einen löschte dem anderen die Datei
unter den Füßen weg. Brach der Client ab, lief das Aufräumen nicht, und das
PDF mit Namen und Anschrift des Kunden blieb liegen (AUDIT.md #34). Ohne Datei
gibt es beides nicht.

Gilt bewusst nur für Belege. Echte Dateidownloads (DATEV-Stapel,
Eingangsrechnungs-Dateien, Frachtdokumente, Kundendateien) bleiben `attachment`.
"""
from urllib.parse import quote

from fastapi.responses import Response


def inline_pdf(inhalt: bytes, filename: str) -> Response:
    """PDF-Inhalt als `inline`-Antwort — zum Anzeigen im Browser-Tab.

    `filename` darf Umlaute enthalten; Header tragen nur ASCII, deshalb
    zusätzlich `filename*` nach RFC 5987 (gleiche Konvention wie in
    `routes/customer_files.py`).
    """
    ascii_name = filename.encode("ascii", "replace").decode("ascii")
    disposition = (
        f'inline; filename="{ascii_name}"; '
        f"filename*=UTF-8''{quote(filename)}"
    )
    return Response(
        content=inhalt,
        media_type="application/pdf",
        headers={"Content-Disposition": disposition},
    )
