"""Die gemeinsame Fusszeile `services/templates/invoice.fusszeile`.

Rechnung, Gutschrift, Storno, AB und Angebot setzen sie ohne Sprache ein, die
Bestellung (CLAUDE.md 5.5g) mit der Sprache des Lieferanten. Ohne Sprache muss
die Ausgabe zeichengleich bleiben wie vor dem Parameter (2026-10-26).
"""
import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from services.templates.invoice import FUSS_TEXTE, fusszeile  # noqa: E402

WERTE = dict(
    company_name="F", company_street="S", company_plz_city="P O", company_phone="1",
    company_fax="2", company_email="e@x",
    company_info={"managing_director": "A", "commercial_register": "HRB",
                  "commercial_register_number": "1", "tax_number": "DE1",
                  "bank_name": "Bank", "iban": "DE00", "bic": "X", "website": "w.de"},
    primary="#86154B",
)

#: Die Ausgabe vor dem Parameter ``sprache``, Zeichen fuer Zeichen.
VORHER = (
    '\n            <table style="width: 100%; border-collapse: collapse;">\n'
    '                <tr>\n'
    '                    <td style="vertical-align: top; width: 33%; padding-right: 12px;">\n'
    '                        <div style="font-weight: 700; color: #86154B; margin-bottom: 3px;">F</div>\n'
    '                        <div>S</div>\n'
    '                        <div>P O</div>\n'
    '                        <div>Tel.: 1</div>\n'
    '                        <div>Fax: 2</div>\n'
    '                        <div>Web: w.de</div>\n'
    '                        <div>Email: e@x</div>\n'
    '                    </td>\n'
    '                    <td style="vertical-align: top; width: 33%; padding-right: 12px;">\n'
    '                        <div><strong>Bank</strong></div>\n'
    '                        <div>IBAN: DE00</div>\n'
    '                        <div>BIC/Swift: X</div>\n'
    '                    </td>\n'
    '                    <td style="vertical-align: top; width: 33%;">\n'
    '                        <div>Geschäftsführer: A</div>\n'
    '                        <div>Handelsregister: HRB 1</div>\n'
    '                        <div>USt-ID-Nr: DE1</div>\n'
    '                    </td>\n'
    '                </tr>\n'
    '            </table>'
)


def test_ohne_sprache_zeichengleich():
    assert fusszeile(**WERTE) == VORHER


@pytest.mark.parametrize("sprache", ["de", "xx", "", None])
def test_deutsch_und_rueckfall_wie_ohne_sprache(sprache):
    assert fusszeile(**WERTE, sprache=sprache) == VORHER


@pytest.mark.parametrize("sprache, erwartet", [
    ("en", ["Phone: 1", "Fax: 2", "Web: w.de", "Email: e@x", "Managing Director: A",
            "Commercial register: HRB 1", "VAT ID: DE1"]),
    ("tr", ["Tel.: 1", "Faks: 2", "Web: w.de", "E-posta: e@x", "Genel Müdür: A",
            "Ticaret sicili: HRB 1", "KDV No: DE1"]),
])
def test_beschriftungen_je_sprache(sprache, erwartet):
    html = fusszeile(**WERTE, sprache=sprache)
    for zeile in erwartet:
        assert f"<div>{zeile}</div>" in html, zeile
    # nur die Beschriftungen wechseln, der Aufbau bleibt
    assert html.count("<td ") == 3 and "BIC/Swift: X" in html


def test_alle_sprachen_haben_dieselben_schluessel():
    assert set(FUSS_TEXTE) == {"de", "en", "tr"}
    schluessel = set(FUSS_TEXTE["de"])
    assert all(set(t) == schluessel for t in FUSS_TEXTE.values())


def test_leere_werte_ohne_zeilen():
    html = fusszeile(company_name="F", company_street="", company_plz_city="",
                     company_phone="", company_fax="", company_email="",
                     company_info=None, primary="#000", sprache="tr")
    assert "Faks" not in html and "E-posta" not in html and "Genel" not in html
