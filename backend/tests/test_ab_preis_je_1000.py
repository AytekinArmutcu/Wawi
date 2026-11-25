"""Auftragsbestaetigung zeigt den Preis je 1.000 Stueck, wie Angebot und Rechnung.

Bis 2026-09-28 stand in der AB-PDF die Spalte "Stueckpreis" - der Preis je
Stueck, auf Cent gerundet: 98,76 EUR je 1.000 wurden zu "0,10 €", und die Zeile
"10.000 x 0,10 € = 987,60 €" ging fuer jeden, der nachrechnet, nicht auf.
Jetzt "Preis/1.000" ueber `utils.pricing.approved_price_per_1000` - dieselbe
Quelle wie die Rechnung (CLAUDE.md 5.6b): freigegebene Variante, dann der VK,
nie der Einkaufspreis und nie der Stueckpreis.

Reine Unit-Tests, keine laufende API.
"""
import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from services.pdf_service import PDFService  # noqa: E402


def _ab_html(position: dict) -> str:
    ab = {"confirmation_number": "AB-TEST-1", "items": [position],
          "tax_rate": 19, "created_at": "2026-09-28T10:00:00"}
    return PDFService().generate_order_confirmation_html(ab, {"company": "TEST Kunde"})


def test_freigegebene_variante_je_1000():
    html = _ab_html({
        "article_name": "TEST Beutel", "quantity": 10000, "selected_quantity": 10000,
        "unit_price": 0.09876, "total_price": 987.60, "price_per_1000": 110.0,
        "variants": [{"quantity": 10000, "selected_vk_per_1000": 98.76},
                     {"quantity": 25000, "selected_vk_per_1000": 90.0}],
    })
    assert "Preis/1.000" in html and "Stückpreis" not in html
    assert "98,76 €" in html
    assert "0,10 €" not in html


def test_verkaufspreis_statt_einkaufspreis():
    """Altbestand aus dem EA-Pfad (bis 2026-11-25): `price_per_1000` ist dort
    der EK, der VK steht daneben in `sales_price_per_1000`."""
    html = _ab_html({
        "article_name": "TEST Folie", "quantity": 5000, "unit_price": 0.12,
        "total_price": 600.0, "price_per_1000": 80.0, "sales_price_per_1000": 120.0,
    })
    assert "120,00 €" in html
    assert "80,00 €" not in html
