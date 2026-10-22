"""Die Artikelnummer unter dem Produktnamen (CLAUDE.md 7, Entscheidung des
Betreibers vom 2026-10-22).

Auf Rechnung, Gutschrift, Storno, Lieferschein, AB, Bestellung und Angebot
gibt es keine Spalte "Art.-Nr." mehr; der Produktname steht fett, die Nummer
als eigene Zeile direkt darunter - fett, etwa 85 % der Schrift, dunkelgrau,
mit Vorsatz je Sprache. Die gemeinsame Stelle ist
`services/templates/artikelnummer.py`.

Hier: der Baustein selbst und Sucher ueber Vorlagen und `pdf_service`. Die
Belege im Einzelnen (Kopf ohne Spalte, Zeile unter dem Namen, ohne Nummer
keine Zeile, Escaping, Sprachen, PDF-Text in der Reihenfolge Name -> Nummer ->
Spezifikation) pruefen ihre eigenen Suiten: `test_rechnung_pdf`,
`test_gutschrift_pdf`, `test_storno_pdf`, `test_lieferschein_pdf`,
`test_ab_pdf`, `test_bestellung_pdf`, `test_angebot_pdf`.
"""
import ast
import os
import re
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

VORLAGEN = BACKEND / "services" / "templates"
PDF_SERVICE = BACKEND / "services" / "pdf_service.py"

#: Die sieben Belege mit Positionstabelle und ihre Vorlage.
BELEGE = ("invoice.py", "credit_note.py", "storno_invoice.py", "delivery_note.py",
          "order_confirmation.py", "purchase_order.py", "sales_quote.py")


# ---------------------------------------------------------------------------
# Der Baustein
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache,vorsatz", [
    ("de", "Art.-Nr."), ("en", "Item No."), ("tr", "Ürün No"), ("fr", "Art.-Nr."),
    (None, "Art.-Nr."),
])
def test_vorsatz_je_sprache(sprache, vorsatz):
    from services.templates.artikelnummer import vorsatz as v
    assert v(sprache) == vorsatz


@pytest.mark.parametrize("sprache,erwartet", [
    ("de", '<div class="artikelnummer">Art.-Nr. 4329663</div>'),
    ("en", '<div class="artikelnummer">Item No. 4329663</div>'),
    ("tr", '<div class="artikelnummer">Ürün No 4329663</div>'),
])
def test_zeile(sprache, erwartet):
    from services.templates.artikelnummer import zeile
    assert zeile("4329663", sprache) == erwartet


@pytest.mark.parametrize("nummer", [None, "", "   ", "\t"])
def test_ohne_nummer_keine_zeile(nummer):
    from services.templates.artikelnummer import zeile
    assert zeile(nummer) == ""


def test_zeile_bereinigt_und_nimmt_zahlen():
    from services.templates.artikelnummer import zeile
    assert zeile("  AB 100  ") == '<div class="artikelnummer">Art.-Nr. AB 100</div>'
    assert zeile(4329663) == '<div class="artikelnummer">Art.-Nr. 4329663</div>'


def test_zeile_escaped():
    from services.templates.artikelnummer import zeile
    html = zeile('<b>X</b>"&\'')
    assert "<b>" not in html
    assert html == ('<div class="artikelnummer">Art.-Nr. '
                    "&lt;b&gt;X&lt;/b&gt;&quot;&amp;&#x27;</div>")


def test_name_mit_nummer():
    """Der Anfang jeder Positionsbezeichnung: Name fett, Nummer darunter. Der
    Name kommt schon escaped, die Nummer roh."""
    from services.templates.artikelnummer import name_mit_nummer
    assert name_mit_nummer("Beutel &amp; Co", "<1>", "en") == [
        '<div class="produktname">Beutel &amp; Co</div>',
        '<div class="artikelnummer">Item No. &lt;1&gt;</div>']
    assert name_mit_nummer("Beutel", None) == ['<div class="produktname">Beutel</div>']
    assert name_mit_nummer("", "4329663") == ['<div class="artikelnummer">Art.-Nr. 4329663</div>']
    assert name_mit_nummer("", "  ") == []


def test_stil_name_fett():
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    regel = re.search(r"\.produktname \{([^}]*)\}", ARTIKELNUMMER_CSS).group(1)
    assert "font-weight: 700" in regel and "font-size" not in regel


def test_stil_fett_kleiner_dunkelgrau():
    """Fett, 85 % der Schrift ihrer Zelle (relativ, `em`), dunkelgrau und
    nicht die Markenfarbe."""
    from services.pdf_service import PRIMARY_COLOR
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    regel = re.search(r"\.artikelnummer \{([^}]*)\}", ARTIKELNUMMER_CSS).group(1)
    assert "font-weight: 700" in regel
    assert "font-size: 0.85em" in regel
    farbe = re.search(r"color: (#[0-9a-fA-F]{3,6})", regel).group(1)
    assert farbe.lower() != PRIMARY_COLOR.lower()
    # dunkelgrau: alle drei Kanaele gleich und dunkel
    hexa = farbe[1:]
    if len(hexa) == 3:
        hexa = "".join(c * 2 for c in hexa)
    kanaele = {int(hexa[i:i + 2], 16) for i in (0, 2, 4)}
    assert len(kanaele) == 1 and kanaele.pop() < 0x80


# ---------------------------------------------------------------------------
# Sucher: eine Stelle, keine Spalte mehr
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("datei", BELEGE)
def test_jede_vorlage_setzt_den_stil_der_zeile(datei):
    quelle = (VORLAGEN / datei).read_text(encoding="utf-8")
    assert "from .artikelnummer import ARTIKELNUMMER_CSS" in quelle
    assert "{ARTIKELNUMMER_CSS}" in quelle


@pytest.mark.parametrize("datei", BELEGE)
def test_keine_spalte_art_nr_mehr(datei):
    """Kein Spaltenkopf, keine Zelle, kein eigener Vorsatz in der Vorlage: der
    Vorsatz steht je Sprache einmal, in `artikelnummer.VORSATZ`."""
    quelle = (VORLAGEN / datei).read_text(encoding="utf-8")
    assert not re.search(r"""['"]artnr['"]""", quelle)
    assert "artnr" not in quelle.replace("kunden_artnr", "")
    # Die Kunden-Artikelnummer ("Ihre Art.-Nr.: …", Angebot und Gutschrift)
    # ist ein anderes Feld und bleibt in der Vorlage.
    quelle = quelle.replace("Ihre Art.-Nr.", "")
    for vorsatz in ("Art.-Nr.", "Item No.", "Ürün No", "Art. No.", "Art.-No."):
        assert vorsatz not in quelle, vorsatz


def test_angebot_ohne_den_alten_kopfzeilen_vorsatz():
    """Das Angebot trug die Nummer in der Kopfzeile ("{Name} · Artikel
    {Nummer}", `t["artikel"]`); der Schluessel ist entfallen."""
    from services.templates import sales_quote
    for sprache in sales_quote.LANG:
        assert "artikel" not in sales_quote.LANG[sprache]
    assert 't["artikel"]' not in PDF_SERVICE.read_text(encoding="utf-8")


def _funktionen(quelle: str) -> dict:
    baum = ast.parse(quelle)
    return {k.name: ast.get_source_segment(quelle, k) for k in ast.walk(baum)
            if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef))}


def test_pdf_service_ohne_spalte_und_ohne_fkd():
    """Die Zeile der Belege hat fuenf Zellen, die Frachtzeile kein "FKD"
    mehr. Eine `class="artnr"` gibt es nur noch in der Pickliste, die
    unveraendert bleibt."""
    import importlib
    pdf_service = importlib.import_module("services.pdf_service")
    quelle = PDF_SERVICE.read_text(encoding="utf-8")
    assert not hasattr(pdf_service, "FRACHT_ARTNR")
    assert '"FKD"' not in quelle
    import inspect
    assert list(inspect.signature(pdf_service._gutschrift_zeile).parameters) == [
        "pos", "menge", "bezeichnung", "preis", "gesamt"]
    zeile = pdf_service._gutschrift_zeile(1, "2", "<div>X</div>", "3", "4")
    assert zeile.count("<td") == 5
    for name, rumpf in _funktionen(quelle).items():
        if 'class="artnr"' in rumpf:
            assert name == "generate_picklist_html", name


@pytest.mark.parametrize("funktion", [
    "generate_invoice_html", "generate_storno_invoice_html", "generate_credit_note_html",
    "generate_purchase_order_html", "generate_order_confirmation_html", "_angebotsblock",
    "generate_delivery_note_html",
])
def test_jeder_beleg_baut_die_zeile_ueber_den_baustein(funktion):
    rumpf = _funktionen(PDF_SERVICE.read_text(encoding="utf-8"))[funktion]
    assert "name_mit_nummer(" in rumpf, funktion


def test_pickliste_und_laufzettel_bleiben_wie_sie_sind():
    """Beide haben keine eigene Spalte "Art.-Nr." und bleiben unveraendert."""
    for datei in ("packing_list.py", "running_sheet.py"):
        assert "artikelnummer" not in (VORLAGEN / datei).read_text(encoding="utf-8"), datei
