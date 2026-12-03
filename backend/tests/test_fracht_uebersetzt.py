"""Versandkosten und Frachtzeile in der Sprache des Belegs.

Ein englisches oder tuerkisches Angebots-PDF trug bis 2026-09-28 die
Positionszeile "Frachtkosten" und eine Transporttabelle mit "Kombination",
"Warenwert", "Transportkosten", "Frei Haus", "Europalette" und "ab" - alles
deutsch, die Betraege darin ebenfalls deutsch geschrieben. Seit 2026-10-21
stehen im Angebot statt der Tabelle Versandkosten je Stueckzahl (CLAUDE.md
5.5i); ihre Woerter stehen in `templates/sales_quote.LANG`. Die AB gibt es
seit 2026-10-21 ebenfalls in de/en/tr (CLAUDE.md 5.5h); ihre Frachtzeile
benennt die Fracht wie der Lieferschein (`frachtbezeichnung`), uebersetzt.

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
           "Frei Haus", "frei Haus", "Europalette", "Palette", "Versandkosten", "auf Anfrage")


def _angebot(sprache: str) -> str:
    """Drei Staffeln: Spediteur mit Paletten-Aufschlag, frei Haus, ohne Preis.

    Die kleinste Staffel liegt unter der Frei-Haus-Grenze (seit 2026-11-26):
    sonst sagt der Liefertext „Frei“ und jede Zelle „frei Haus“."""
    pos = {"position_number": 1, "article_name": "Beutel", "quantity": 10000,
           "staffed_prices": [{"quantity": 10000}, {"quantity": 20000}, {"quantity": 30000}]}
    eins, zwei, drei = (f"Pos. 1 – Beutel ({m} Stk)" for m in ("10.000", "20.000", "30.000"))
    quote = {"quote_number": "ANG-1", "items": [pos], "transport_calculation_data": {
        "country": "de", "results": [],
        "combinations": [{"label": eins, "wert_eur": 200}, {"label": zwei, "wert_eur": 1000},
                         {"label": drei, "wert_eur": 300}],
        "combo_selections": {eins: {"finalPrice": 105.0, "baseName": "DHL", "basePrice": 45.0,
                                    "palette": 60.0, "paletteKey": "x-2xeuropalette"}},
    }}
    return PDFService().generate_sales_quote_html(quote, {"company": "K"}, language=sprache)


def test_versandkosten_englisch():
    html = _angebot("en")
    for wort in ("Shipping costs:", "free delivery", "2 pallets", "DHL: ", "105.00 €", "on request"):
        assert wort in html, wort
    for wort in DEUTSCH:
        assert wort not in html, wort


def test_versandkosten_tuerkisch():
    html = _angebot("tr")
    for wort in ("Nakliye bedeli:", "ücretsiz teslimat", "2 palet", "105,00 €", "talep üzerine"):
        assert wort in html, wort
    for wort in DEUTSCH:
        assert wort not in html, wort


def test_versandkosten_deutsch():
    html = _angebot("de")
    for wort in ("Versandkosten:", "frei Haus", "2 Paletten", "DHL: ", "105,00 €", "auf Anfrage"):
        assert wort in html, wort


@pytest.mark.parametrize("sprache,zeilen", [
    ("de", ["Frachtkosten per Spedition", "auf Palette"]),
    ("en", ["Freight costs by forwarding agent", "on pallet"]),
    ("tr", ["Nakliye bedeli (nakliye firması ile)", "palet üzerinde"]),
    ("fr", ["Frachtkosten per Spedition", "auf Palette"]),
])
def test_frachtbezeichnung_je_sprache(sprache, zeilen):
    from services.pdf_service import frachtbezeichnung
    assert frachtbezeichnung([], sprache) == zeilen


def test_frachtbezeichnung_paket_und_lieferschein_unveraendert():
    from services.pdf_service import frachtbezeichnung
    paket = [{"pack_type": "paket"}]
    assert frachtbezeichnung(paket) == ["Frachtkosten per Paketdienst"]
    assert frachtbezeichnung(paket, "en") == ["Freight costs by parcel service"]
    assert frachtbezeichnung([{"pack_type": "palette"}]) == ["Frachtkosten per Spedition", "auf Palette"]
