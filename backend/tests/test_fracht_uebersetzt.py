"""Frachtzeile und Transporttabelle in der Sprache des Angebots.

Ein englisches oder tuerkisches Angebots-PDF trug bis 2026-09-28 die
Positionszeile "Frachtkosten" und eine Transporttabelle mit "Kombination",
"Warenwert", "Transportkosten", "Frei Haus", "Europalette" und "ab" - alles
deutsch, die Betraege darin ebenfalls deutsch geschrieben. Die AB ist nur
deutsch und bleibt es.

Reine Unit-Tests, keine laufende API.
"""
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from services.pdf_service import PDFService  # noqa: E402

DEUTSCH = ("Frachtkosten", "Kombination", "Warenwert", "Transportkosten",
           "Frei Haus", "Europalette")


@pytest.mark.parametrize("sprache,wort", [("de", "Frachtkosten"), ("en", "Freight costs"),
                                          ("tr", "Nakliye bedeli")])
def test_frachtzeile(sprache, wort):
    zeile = PDFService._render_transport_row(2, 150.0, "Spedition", "#000", sprache=sprache)
    assert wort in zeile
    if sprache != "de":
        assert "Frachtkosten" not in zeile


def _tabelle(sprache: str) -> str:
    quote = {"transport_calculation_data": {
        "country": "de", "results": [],
        "combinations": [{"label": "Pos 1", "wert_eur": 1000},
                         {"label": "Pos 2", "wert_eur": 200}],
        "combo_selections": {"Pos 2": {"finalPrice": 105.0, "baseName": "DHL",
                                       "basePrice": 45.0, "palette": 60.0}},
    }}
    return PDFService()._build_transport_table_html(quote, {}, "#000", None, language=sprache)


def test_transporttabelle_englisch():
    html = _tabelle("en")
    for wort in ("Combination", "Goods value", "Transport costs", "0.00 € (free delivery)",
                 "1,000.00 €", "105.00 €"):
        assert wort in html, wort
    for wort in DEUTSCH:
        assert wort not in html, wort


def test_transporttabelle_tuerkisch():
    html = _tabelle("tr")
    assert "Kombinasyon" in html and "1.000,00 €" in html
    for wort in DEUTSCH:
        assert wort not in html, wort


def test_transporttabelle_deutsch_unveraendert():
    html = _tabelle("de")
    for wort in ("Kombination", "Warenwert", "Transportkosten", "0,00 € (Frei Haus)",
                 "1.000,00 €", "105,00 €"):
        assert wort in html, wort
