"""Masse, Staerken und Gewichte auf deutschen Belegen: "89", nicht "89.0".

Das Datenmodell speichert Masse als Kommazahl (`Optional[float]`). Ein direkt
angelegtes Angebot traegt deshalb 89.0 in der Datenbank, und der Rechnungstext
(`invoices.build_article_description`) wie die Spezifikationszeilen in Angebot,
AB und Bestellung (`pdf_service._build_item_specs`) setzten den Wert roh ein:
"89.0 x 67.0 mm", "HDPE 78.0 µ". Seit 2026-09-28 laufen alle Zahlen dort
durch `utils.format.masszahl`. Nachkommastellen stehen mit Komma ("12,5").

Die Mails behalten ihren eigenen Formatierer (`email_service._fmt_dim`): sie
gehen auch englisch und tuerkisch raus, dort waere das Komma falsch.

Reine Unit-Tests, keine laufende API.
"""
import asyncio
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from utils.format import masszahl  # noqa: E402

POSITION = {
    "article_name": "TEST", "width": 89.0, "length": 67.0, "header_size": 34.0,
    "weight_per_1000": 4.2, "material": "hdpe", "material_thickness": 78.0,
    "compound_materials": [{"material": "pet", "thickness": 12.0}],
}


@pytest.mark.parametrize("wert,text", [
    (89.0, "89"), (89, "89"), ("89", "89"), (12.5, "12,5"), (4.235, "4,235"),
    (0.5, "0,5"), (None, ""), ("", ""), ("ca. 90", "ca. 90"),
])
def test_masszahl(wert, text):
    assert masszahl(wert) == text


def _nicht_roh(text):
    assert ".0 " not in text and ".0\n" not in text and not text.endswith(".0"), text


def test_rechnungstext():
    from routes.invoices import build_article_description
    text = asyncio.run(build_article_description(dict(POSITION)))
    _nicht_roh(text)
    assert "89 x 67 + 34 mm" in text    # alle Masse in einer Zeile (2026-12-09)
    assert "78 µ" in text   # Material ohne Produkteinstellungen als Rohwert
    assert "4,2 kg/1.000" in text
    assert "12 µ" in text


def test_spezifikation_im_beleg_pdf():
    from services.pdf_service import PDFService
    zeilen = PDFService()._build_item_specs(dict(POSITION), {}, "de", {}, {})
    text = "\n".join(zeilen)
    _nicht_roh(text)
    assert "89 x 67 + 34 mm" in text
    assert "78 µ" in text
