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


def _angebot(sprache="de", **position):
    """Angebots-HTML (CLAUDE.md 5.5i) mit einer Position."""
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_cliche_multipliers({"2": 2})
    pos = {"position_number": 1, "article_name": "Beutel", "quantity": 10000, **position}
    label = "Pos. 1 – Beutel (10.000 Stk)"
    quote = {"quote_number": "ANG-1", "items": [pos], "transport_calculation_data": {
        "combinations": [{"label": label, "wert_eur": 100}],
        "combo_selections": {label: {"baseName": "Spedition", "finalPrice": 1234.5}}}}
    return s.generate_sales_quote_html(quote, {"company": "K"}, language=sprache)


def test_versandkosten_in_beiden_sprachen():
    """Die Versandkosten je Stueckzahl (vorher die Frachtzeile des Angebots)."""
    de, en = _angebot(), _angebot("en")
    assert "1.234,50 €" in de and "1234.50" not in de
    assert "1,234.50 €" in en


def test_klischeekosten_deutsch():
    """Klischee je Platte mal Faktor (vorher eine eigene Zeile)."""
    html = _angebot(cliche_costs=150.0, color_count="2")
    assert "150,00 €" in html and "300,00 €" in html


def test_kein_punktformat_in_den_belegvorlagen():
    """Sucher: `:.2f} €` (auch mit Tausender-Komma, als `\u20ac` oder `EUR`)
    und die alte Handumrechnung `.replace('.', ',')` stehen in keiner
    Belegvorlage mehr. Die erste Fassung suchte nur das Zeichen € und
    uebersah so Varianten-VK im Angebot, Gutschrift-Summen und Mahnung."""
    funde = []
    for datei in VORLAGEN:
        for nr, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r":,?\.\d+f\}\s*(€|.u20ac|EUR)", zeile) or ".replace('.', ',')" in zeile:
                funde.append(f"{datei.name}:{nr}")
    assert not funde, "Betrag nicht ueber utils.format.betrag: " + ", ".join(funde)


def test_varianten_vk_im_angebot():
    """Die Variantentabelle des Angebots-PDFs zeigte "VK/1.000" als "85.00 €";
    seit 2026-10-21 steht der VK der Variante in der Preiszeile (5.5i)."""
    variante = {"quantity": 20000, "selected_vk_per_1000": 1234.5}
    de, en = _angebot(variants=[variante]), _angebot("en", variants=[variante])
    assert "1.234,50 €" in de and "1234.50" not in de
    assert "1,234.50 €" in en


def test_gutschrift_und_mahnung_deutsch():
    """Gutschrift-Summen standen als "1234.50 €", die Mahnung als
    "1,234.50 EUR" - englische Schreibweise auf einem deutschen Brief.

    Der Mahnbrief (CLAUDE.md 5.6c) schreibt seine Betraege wie das Muster der
    Betreiberin ohne Waehrungszeichen ("10.361,37") - deutsch ueber
    `number_de`, die Zahl hinter `betrag`. Die Gutschrift (5.6d) schreibt wie
    die Rechnung "1.234,50 EUR" (`money_de`), mit Minus nur in der Anzeige."""
    from services.templates import credit_note, dunning
    from services.templates.credit_note import minus_betrag
    assert "money_de(" in Path(credit_note.__file__).read_text(encoding="utf-8")
    assert minus_betrag(1234.5) == "-1.234,50 EUR"
    quelle = Path(dunning.__file__).read_text(encoding="utf-8")
    assert "number_de(" in quelle
    assert "€" not in quelle and "EUR" not in quelle
