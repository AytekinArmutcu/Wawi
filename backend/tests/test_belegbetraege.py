"""Betraege auf Belegen in der Schreibweise der Belegsprache.

Angebot, AB, Bestellung, Gutschrift und Laufzettel schrieben bis 2026-09-28
`{wert:.2f} €` - "1234.50 €" auf einem deutschen Beleg, ohne Tausenderpunkt.
Nur die Rechnung formatierte deutsch, und im Angebots-PDF stand die
Transporttabelle mit Komma direkt ueber Positionen mit Punkt. Jetzt laufen
alle Betraege durch `utils.format.betrag(wert, sprache)`: Deutsch und
Tuerkisch "1.234,50 €", Englisch "1,234.50 €" (die PDFs zum Mailversand
entstehen in der Mailsprache).

Reine Unit-Tests, keine laufende API.
"""
import os
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from utils.format import betrag  # noqa: E402

VORLAGEN = [BACKEND / "services" / "pdf_service.py", *sorted((BACKEND / "services" / "templates").glob("*.py"))]


@pytest.mark.parametrize("wert,sprache,text", [
    (1234.5, "de", "1.234,50 €"), (1234.5, "tr", "1.234,50 €"), (1234.5, "en", "1,234.50 €"),
    (0.088, "de", "0,09 €"), (None, "de", "0,00 €"), ("150.49", "de", "150,49 €"),
    (1234567.891, "de", "1.234.567,89 €"),
])
def test_betrag(wert, sprache, text):
    assert betrag(wert, sprache) == text


def test_frachtzeile_in_beiden_sprachen():
    from services.pdf_service import PDFService
    de = PDFService._render_transport_row(2, 1234.5, "Spedition", "#000")
    en = PDFService._render_transport_row(2, 1234.5, "Spedition", "#000", sprache="en")
    assert "1.234,50 €" in de and "1234.50" not in de
    assert "1,234.50 €" in en


def test_klischeezeile_deutsch():
    from services.pdf_service import PDFService
    zeile = PDFService._render_cliche_row(3, "Klischeekosten pro Farbe zu", "Beutel", 300.0, "#000", 2)
    assert "150,00 €" in zeile and "300,00 €" in zeile


def test_kein_punktformat_in_den_belegvorlagen():
    """Sucher: `:.2f} €` (auch mit Tausender-Komma) und die alte Handumrechnung
    `.replace('.', ',')` stehen in keiner Belegvorlage mehr."""
    funde = []
    for datei in VORLAGEN:
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r":,?\.\d+f\}\s*€", zeile) or ".replace('.', ',')" in zeile:
                funde.append(f"{datei.name}:{nr}")
    assert not funde, "Betrag nicht ueber utils.format.betrag: " + ", ".join(funde)
