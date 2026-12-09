"""Storno-Rechnung nach dem Muster der Betreiberin (CLAUDE.md 5.6e).

Teil 1 sind Unit-Tests auf `PDFService.generate_invoice_html` mit
``is_storno`` - das HTML entsteht auch ohne Pango. Teil 2 haelt fest, dass
Rechnung und Storno-Rechnung getrennte Vorlagen bleiben (die Rechnung selbst
prueft seit 2026-10-22 `test_rechnung_pdf.py`). Teil 3 prueft die Angebots-
Positionsnummer an der Rechnungsposition (Modelle, die drei Rechnungswege,
`create_storno`, das Formular), Teil 4 die ZUGFeRD-Huelle, Teil 5 den Weg
durch die API.
"""
import ast
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from pydantic import ValidationError  # noqa: E402

FETT = "<b>FETT</b>"
FETT_ESC = "&lt;b&gt;FETT&lt;/b&gt;"

LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

FIRMA = {
    "company_name": "ENOL Folien & Verpackungen", "street": "Rapsacker 13",
    "postal_code": "23556", "city": "Lübeck", "country": "Deutschland",
    "phone": "0451 123", "email": "info@enol.example", "iban": "DE00 1234",
    "bank_name": "Sparkasse Holstein", "managing_director": "Chefin Muster",
    "vat_id": "DE814544356", "logo_data": LOGO,
}

SCHEMA = {
    "id": "TPL-ST", "name": "Beutel", "version": 1,
    "fields": [{"key": "buendelung", "label": "Bündelung", "type": "text", "order": 0}],
}

KUNDE = {
    "id": "k-1", "company": "JACK WOLFSKIN Ausrüstung für Draussen GmbH & Co. KGaA",
    "customer_number": "5555", "vat_id": "DE 811203633",
    "billing_address": {"street": "Jack Wolfskin Kreisel 1", "postal_code": "65510",
                        "city": "Idstein", "country": "Germany"},
}


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data({"material_types": [{"value": "ldpe", "label": "LDPE"}]}, [])
    s.set_templates_data({"TPL-ST:latest": SCHEMA})
    s.set_cliche_multipliers({})
    return s


def _position(**felder):
    """Eine Storno-Position, wie `create_storno` sie seit 2026-10-21 ablegt:
    Menge und Betrag negativ, Preis positiv (EN 16931 BR-27). Altbestand
    (Menge positiv, Preis negativ) baut `_alt`."""
    pos = {
        "id": "sp-1", "article_id": "art-1", "article_name": "Klappenbeutel",
        "article_number": "KB3855805555", "quote_position_number": 1,
        "quantity": -30000, "price_per_1000": 74.79, "total_price": -2243.70, "tax_rate": 19,
        "width": 385, "length": 580, "flap": 40, "material": "ldpe", "material_thickness": 40,
        "weight_per_1000": 17.057, "template_id": "TPL-ST",
        "template_values": {"buendelung": "100 Stück"},
        "customer_article_number": "KD-189580",
    }
    pos.update(felder)
    return pos


def _alt(position: dict) -> dict:
    """Dieselbe Storno-Position, wie `create_storno` sie bis 2026-10-20
    ablegte: Menge positiv, Preis negativ."""
    return dict(position, quantity=abs(position.get("quantity") or 0),
                price_per_1000=-abs(position.get("price_per_1000") or 0))


def _storno(**felder):
    st = {
        "invoice_number": "SR-2026-00003", "invoice_date": "2026-09-21T00:00:00",
        "is_storno": True, "storno_of_invoice_id": "r-1",
        "storno_of_invoice_number": "AR-2026-00017",
        "customer_id": "k-1", "notes": "Storno zu Rechnung AR-2026-00017",
        "items": [_position()],
    }
    st.update(felder)
    return st


def _kontext(**felder):
    """Originalrechnung vom 21.09.2026; bestellt waren laut AB 25.000
    (`bestellmengen`, wie `bestellmengen_der_rechnung` sie liefert)."""
    original = {"invoice_number": "AR-2026-00017", "invoice_date": "2026-09-21T00:00:00",
                "items": []}
    original.update(felder)
    return {"original": original, "produkte": {"art-1": {"customs_tariff_number": "PE 3923 21 00"}},
            "bestellmengen": {"sp-1": 25000}}


def _html(st=None, kunde=KUNDE, kontext=None):
    return _service().generate_invoice_html(st or _storno(), kunde,
                                            _kontext() if kontext is None else kontext)


def _text(html: str) -> str:
    """Sichtbarer Text, Leerraum zusammengezogen."""
    body = html[html.index("<body>"):]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()


# ---------------------------------------------------------------------------
# Teil 1: die Vorlage
# ---------------------------------------------------------------------------

def test_titel_und_drei_kaesten():
    html = _html()
    text = _text(html)
    assert "STORNO-RECHNUNG" in text
    assert "STORNORECHNUNG" not in text and "Storno zu Rechnung:" not in text
    assert html.count('<td class="kasten') == 3
    assert "Storno-Nr. : SR-2026-00003" in text
    assert "Datum : 21.09.2026" in text
    assert "zu unserer Rechnung AR-2026-00017 v. 21.09.2026" in text
    assert "Kunden-Nr. : 5555" in text
    assert "USt-Nr. : DE 811203633" in text


def test_datum_der_originalrechnung_nicht_das_des_stornos():
    text = _text(_html(kontext=_kontext(invoice_date="2026-09-01T00:00:00")))
    assert "zu unserer Rechnung AR-2026-00017 v. 01.09.2026" in text
    assert "Datum : 21.09.2026" in text
    # ohne Rechnungsdatum das Anlagedatum der Originalrechnung
    text = _text(_html(kontext=_kontext(invoice_date=None, created_at="2026-08-30T08:00:00")))
    assert "AR-2026-00017 v. 30.08.2026" in text


def test_ust_nr_faellt_auf_die_steuernummer_zurueck():
    kunde = {**KUNDE, "vat_id": None, "tax_number": "22/815/0815"}
    assert "USt-Nr. : 22/815/0815" in _text(_html(kunde=kunde))


def test_kopf_wie_die_gutschrift():
    html = _html()
    assert 'class="kopf"' in html and "running(kopf)" in html and LOGO in html
    assert '<span class="firma">ENOL Folien &amp; Verpackungen /</span> Rapsacker 13 • 23556 Lübeck' in html
    text = _text(html)
    assert ("JACK WOLFSKIN Ausrüstung für Draussen GmbH &amp; Co. KGaA "
            "Jack Wolfskin Kreisel 1 65510 Idstein Germany") in text
    # Tabellenkopf wie die Rechnung, im thead (wiederholt sich je Seite);
    # keine Spalte "Art.-Nr." mehr (CLAUDE.md 7, seit 2026-10-22)
    thead = html[html.index("<thead>"):html.index("</thead>")]
    for spalte in ("Pos.", "Menge", "Artikelbezeichnung", "Preis/1.000", "Gesamtpreis"):
        assert spalte in thead
    assert "Art.-Nr." not in thead and thead.count("</th>") == 5


def test_positionstext_in_der_reihenfolge_des_musters():
    text = _text(_html())
    erwartet = [
        "Klappenbeutel", "Art.-Nr. KB3855805555", "385 x 580 + 40 mm", "LDPE 40 µ",
        "Bündelung: 100 Stück",
        "Bestellmenge: 25.000 Stück", "Liefermenge: 30.000 Stück",
        "Nettogewicht/1.000 Stk.: 17,057 kg", "Warennummer: PE 3923 21 00",
    ]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen), stellen
    # die Gewichtszeile der Spezifikation steht nicht zusaetzlich da
    assert "kg/1000" not in text
    # keine Kunden-Artikelnummer (steht nicht im Muster), keine Positionszeile
    # "Storno zu unserer Rechnung"
    assert "KD-189580" not in text and "Art.Nr." not in text
    assert text.count("zu unserer Rechnung") == 1


def test_artikelnummer_unter_dem_namen():
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer steht als eigene Zeile direkt unter dem Produktnamen - fett,
    kleiner, dunkelgrau (`templates/artikelnummer`)."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html()
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Klappenbeutel</div>'
            '<div class="artikelnummer">Art.-Nr. KB3855805555</div><div>385 x 580 + 40 mm</div>'
            in html)
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    zeile = html[html.index("<tbody>"):]
    assert zeile[:zeile.index("</tr>")].count("<td") == 5


def test_ohne_artikelnummer_keine_zeile():
    """Ohne Nummer an Storno- und Originalposition keine Zeile; Klischee- und
    Frachtzeile tragen nie eine."""
    html = _html(_storno(items=[_position(article_number="", cliche_costs=-10,
                                          color_count="1")],
                         transport_costs=-10))
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
    assert "Klischeekosten pro Farbe zu Klappenbeutel" in html


def test_artikelnummer_im_pdf_text_unter_dem_namen():
    """Im gerenderten PDF (PyPDF2): Name, Nummer, Spezifikation."""
    pytest.importorskip("weasyprint")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    try:
        pdf = _service().generate_pdf_bytes(_html())
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    text = " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(pdf)).pages)
    text = re.sub(r"\s+", " ", text)
    stellen = [text.index(t) for t in ("Klappenbeutel", "Art.-Nr. KB3855805555", "385 x 580 + 40 mm")]
    assert stellen == sorted(stellen), text[:600]


def test_bestellmenge_je_position_ueber_die_id():
    """Zwei Positionen desselben Produkts: jede bekommt ihre Bestellmenge -
    der Kontext liefert sie je Storno-Positions-ID."""
    st = _storno(items=[_position(),
                        _position(id="sp-2", quote_position_number=2, quantity=-62000,
                                  price_per_1000=47.75, total_price=-2960.50, width=300,
                                  length=500)])
    kontext = _kontext()
    kontext["bestellmengen"] = {"sp-1": 25000, "sp-2": 50000}
    text = _text(_html(st, kontext=kontext))
    erwartet = ["Bestellmenge: 25.000 Stück", "Liefermenge: 30.000 Stück",
                "Bestellmenge: 50.000 Stück", "Liefermenge: 62.000 Stück"]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen), stellen


def test_ohne_zuordnung_keine_bestellmenge():
    """Kein Rueckfall auf die Menge der Rechnungsposition."""
    kontext = _kontext()
    kontext["bestellmengen"] = {}
    text = _text(_html(kontext=kontext))
    assert "Bestellmenge" not in text
    assert "Liefermenge: 30.000 Stück" in text


def test_ohne_gewicht_und_warennummer_keine_zeilen():
    st = _storno(items=[_position(weight_per_1000=None, article_id="art-ohne")])
    text = _text(_html(st))
    assert "Nettogewicht" not in text and "Warennummer" not in text


def test_betraege_negativ_wie_gespeichert():
    st = _storno()
    text = _text(_html(st))
    assert " -30.000 " in f" {text} "                       # Menge mit Minus, in Stueck
    assert "74,79 EUR" in text and "-74,79" not in text    # Preis/1.000 positiv
    assert "-2.243,70 EUR" in text
    assert "Nettobetrag -2.243,70 EUR" in text
    assert "zzgl. MwSt (19%) -426,30 EUR" in text
    assert "Endbetrag -2.670,00 EUR" in text
    # gespeichert bleibt, wie es war
    assert st["items"][0]["quantity"] == -30000 and st["items"][0]["total_price"] == -2243.70


def test_summen_kommen_aus_utils_tax():
    from services.templates.storno_invoice import betrag
    from utils.tax import document_totals
    st = _storno(items=[_position(), _position(id="sp-2", quantity=-1000, price_per_1000=116.03,
                                               total_price=-116.03, tax_rate=7)])
    netto, steuer, brutto, _ = document_totals(st["items"], KUNDE, {})
    text = _text(_html(st))
    assert f"Nettobetrag {betrag(netto)}" in text
    assert f"Endbetrag {betrag(brutto)}" in text
    assert netto < 0 and brutto < 0
    assert "zzgl. MwSt (19%)" in text and "zzgl. MwSt (7%)" in text


def test_steuerfreier_kunde_ohne_minus_null():
    kunde = {**KUNDE, "is_vat_free": True,
             "billing_address": {**KUNDE["billing_address"], "country": "Niederlande"}}
    text = _text(_html(kunde=kunde))
    assert "Steuerfreie innergemeinschaftliche Lieferung" in text
    assert "Endbetrag -2.243,70 EUR" in text
    assert "-0,00" not in text and "0,00 EUR" in text


def test_kein_minus_null_und_preis_positiv():
    from services.templates.storno_invoice import betrag, menge, preis
    assert betrag(-0.0) == "0,00 EUR" and betrag(None) == "0,00 EUR"
    assert betrag(-1234.5) == "-1.234,50 EUR"
    assert preis(-74.79) == "74,79 EUR" and preis(None) == "0,00 EUR"
    assert menge(30000) == "-30.000" and menge(-62000) == "-62.000" and menge(0) == "0"


def test_klischee_und_fracht_negativ():
    """`create_storno` uebernimmt beide mit Minus. Sie stehen wie die Ware da
    (Menge -1, Preis positiv, Betrag negativ) und zaehlen in die Summe -
    dieselben Zeilen wie in der ZUGFeRD-XML (`document_lines`)."""
    from services.templates.storno_invoice import betrag
    from utils.tax import document_totals
    st = _storno(items=[_position(cliche_costs=-60.0, color_count="2")],
                 transport_costs=-35.5, transport_provider="Spedition Nord")
    text = _text(_html(st))
    assert "Klischeekosten pro Farbe zu Klappenbeutel" in text
    assert "-1 Klischeekosten pro Farbe zu Klappenbeutel 60,00 EUR -60,00 EUR" in text
    assert "Frachtkosten" in text and "Spedition Nord" in text
    assert "-1 Frachtkosten Spedition Nord 35,50 EUR -35,50 EUR" in text
    _n, _s, brutto, _ = document_totals(st["items"], KUNDE, {}, transport_costs=-35.5)
    assert brutto == round(-(2243.70 + 60 + 35.5) * 1.19, 2)
    assert f"Endbetrag {betrag(brutto)}" in text


def test_klischee_mit_faktor_negativ():
    """Der Faktor der Farbanzahl gilt wie auf der Rechnung: `color_count`
    kommt mit, `cliche_costs` ist der Grundbetrag mit Minus."""
    s = _service()
    s.set_cliche_multipliers({"fz3": 3})
    text = _text(s.generate_invoice_html(
        _storno(items=[_position(cliche_costs=-40.0, color_count="fz3")]), KUNDE, _kontext()))
    assert "120,00 EUR -120,00 EUR" in text
    assert "Nettobetrag -2.363,70 EUR" in text


def test_lieferung_und_zahlungsart_sonst_strich():
    text = _text(_html())
    assert "Lieferung: ------------" in text
    assert "Zahlungsart: ------------" in text
    mit = _text(_html(_storno(delivery_terms="frei Haus Idstein",
                              payment_method_text="30 Tage netto")))
    assert "Lieferung: frei Haus Idstein" in mit
    assert "Zahlungsart: 30 Tage netto" in mit


def test_seitenende_wie_die_rechnung():
    text = _text(_html())
    erwartet = ["Das Leistungsdatum entspricht dem Rechnungsdatum.", "Lieferung:", "Zahlungsart:",
                "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
                "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
                "Nettobetrag", "Endbetrag"]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen)
    html = _html()
    assert "border-bottom: 3px double" in html     # Doppellinie unter dem Endbetrag


def test_fusszeile_ist_die_der_rechnung():
    from services.templates import storno_invoice
    assert "from .invoice import fusszeile" in Path(storno_invoice.__file__).read_text(encoding="utf-8")
    html = _html()
    assert "running(fuss)" in html
    for teil in ("Sparkasse Holstein", "IBAN: DE00 1234", "Geschäftsführer: Chefin Muster",
                 "USt-ID-Nr: DE814544356"):
        assert teil in html


def test_altbestand_ohne_spezifikation_nimmt_sie_aus_der_originalrechnung():
    """`create_storno` kopierte bis 2026-10-20 weder Template-Werte noch
    Optik. Die Beschreibung greift auf die eindeutig passende Position der
    Originalrechnung zurueck, die Betraege nie."""
    alt = {"id": "sp-9", "article_id": "art-1", "article_name": "Klappenbeutel",
           "article_number": "KB3855805555", "quantity": 30000, "price_per_1000": -74.79,
           "total_price": -2243.70, "tax_rate": 19, "width": 385, "length": 580}
    kontext = _kontext(items=[{"id": "rp-1", "article_name": "Klappenbeutel",
                               "article_number": "KB3855805555", "template_id": "TPL-ST",
                               "template_values": {"buendelung": "100 Stück"},
                               "quantity": 99999, "price_per_1000": 1, "total_price": 1}])
    text = _text(_html(_storno(items=[alt]), kontext=kontext))
    assert "Bündelung: 100 Stück" in text
    assert "-2.243,70 EUR" in text and "99.999" not in text
    # zweimal dieselbe Position in der Originalrechnung: geraten wird nicht
    kontext["original"]["items"].append(dict(kontext["original"]["items"][0], id="rp-2"))
    assert "Bündelung" not in _text(_html(_storno(items=[alt]), kontext=kontext))


def test_ohne_kontext_entsteht_der_beleg():
    text = _text(_service().generate_invoice_html(_storno(), KUNDE))
    assert "zu unserer Rechnung AR-2026-00017" in text
    assert "Endbetrag -2.670,00 EUR" in text
    assert "Bestellmenge" not in text and "Warennummer" not in text


def test_escaping():
    st = _storno(invoice_number=f"SR{FETT}", delivery_terms=f"frei{FETT}",
                 payment_method_text=f"Zahlung{FETT}",
                 items=[_position(article_name=f"Beutel{FETT}", article_number=f"A{FETT}",
                                  cliche_costs=-10, color_count="1")],
                 transport_costs=-10, transport_provider=f"Spedi{FETT}")
    kunde = {**KUNDE, "company": f"Kunde{FETT}", "customer_number": f"7{FETT}", "vat_id": f"DE{FETT}"}
    kontext = _kontext(invoice_number=f"AR{FETT}")
    kontext["produkte"]["art-1"]["customs_tariff_number"] = f"39{FETT}"
    html = _service().generate_invoice_html(st, kunde, kontext)
    assert FETT not in html
    assert html.count(FETT_ESC) >= 10
    assert f'<div class="artikelnummer">Art.-Nr. A{FETT_ESC}</div>' in html


# ---------------------------------------------------------------------------
# Teil 2: Rechnung und Storno-Rechnung bleiben getrennte Vorlagen
#
# Bis 2026-10-21 hielt dieser Teil fest, dass die normale Rechnung sich nicht
# aendert. Seit 2026-10-22 hat sie den Aufbau nach dem Muster der Betreiberin
# (CLAUDE.md 5.6f, `tests/test_rechnung_pdf.py`); hier bleibt die Zusicherung,
# dass die Storno-Vorlage davon unberuehrt ist und die Rechnung nicht als
# Storno erscheint.
# ---------------------------------------------------------------------------

def _rechnung(**felder):
    rechnung = {"invoice_number": "AR-2026-00017", "invoice_date": "2026-09-21T00:00:00",
                "due_date": "2026-10-21T00:00:00", "customer_id": "abcdef1234567890",
                "delivery_note_number": "LS-1", "ordered_by": "Frau Muster",
                "internal_reference": "PRJ-1", "customer_vat_id": "DE1",
                "delivery_terms": "frei Haus", "payment_method_text": "30 Tage",
                "notes": "Danke",
                "items": [_position(quantity=30000, price_per_1000=74.79, total_price=2243.70)]}
    rechnung.update(felder)
    return rechnung


def test_die_rechnung_ist_keine_storno_rechnung():
    html = _service().generate_invoice_html(_rechnung(), KUNDE)
    text = _text(html)
    assert "RECHNUNG" in text and "STORNO" not in text and "Storno" not in text
    assert "zu unserer Rechnung" not in text
    # Nummer und Datum im Kopfblock neben der Anschrift (CLAUDE.md 5.6f)
    for zeile in ("Rechnungs-Nr.: AR-2026-00017", "Rechnungsdatum: 21.09.2026",
                  "Lieferschein-Nr. : LS-1", "Bestellt von : Frau Muster",
                  "Referenz : PRJ-1", "Kunden-Nr. : 5555", "USt-Nr. : DE1",
                  "Das Rechnungsdatum entspricht dem Leistungsdatum.",
                  "Lieferung: frei Haus", "Zahlungsart: 30 Tage", "Danke"):
        assert zeile in text, zeile
    # Betraege der Rechnung positiv, Menge ohne Minus
    assert "2.243,70 EUR" in text and "-2.243,70" not in text and "-30.000" not in text


def test_der_storno_kontext_macht_die_rechnung_nicht_zum_storno():
    """Der Kontext der Storno-Rechnung (`original`) gilt nur fuer sie: an der
    Rechnung bleibt der Kopf ohne Bezug auf eine andere Rechnung."""
    text = _text(_service().generate_invoice_html(_rechnung(), KUNDE, _kontext()))
    assert "zu unserer Rechnung" not in text and "STORNO" not in text


def test_die_storno_vorlage_bleibt_unberuehrt():
    """Fuer ``is_storno`` gibt `generate_invoice_html` an die eigene Vorlage
    ab - zeichengleich mit `generate_storno_invoice_html`."""
    s = _service()
    assert s.generate_invoice_html(_storno(), KUNDE, _kontext()) == \
        s.generate_storno_invoice_html(_storno(), KUNDE, _kontext())


def test_die_vorlage_der_rechnung_ist_eine_eigene():
    """Die Storno-Variante steht in einer eigenen Vorlage; `invoice.py` wird
    nur fuer `is_storno` = False aufgerufen."""
    quelle = (BACKEND / "services" / "pdf_service.py").read_text(encoding="utf-8")
    start = quelle.index("def generate_invoice_html(")
    rumpf = quelle[start:quelle.index("from .templates import invoice", start)]
    assert "if invoice.get('is_storno'):" in rumpf
    assert "generate_storno_invoice_html(" in rumpf


# ---------------------------------------------------------------------------
# Teil 3: die Angebots-Positionsnummer an der Rechnungsposition
# ---------------------------------------------------------------------------

def test_modelle_fuehren_die_positionsnummer():
    from models.invoice import InvoiceItem, InvoiceItemCreate
    assert InvoiceItemCreate(quote_position_number=2).quote_position_number == 2
    assert InvoiceItemCreate().quote_position_number is None
    gespeichert = InvoiceItem(**InvoiceItemCreate(quote_position_number=3, total_price=1).model_dump())
    assert gespeichert.quote_position_number == 3
    with pytest.raises(ValidationError):
        InvoiceItemCreate(quote_position_number="viele")


@pytest.mark.parametrize("wert,ergebnis", [
    (2, 2), ("2", 2), (2.0, 2), (None, None), ("", None), ("kaputt", None), (1.5, None),
    (0, None), (-1, None), (True, None),
])
def test_lesemodell_scheitert_nie_an_der_positionsnummer(wert, ergebnis):
    """Die automatische Rechnung schreibt rohe dicts; ein unlesbarer Wert
    liesse die Rechnung sonst stumm aus der Liste fallen (AUDIT.md #33)."""
    from models.invoice import InvoiceItem
    assert InvoiceItem(quote_position_number=wert).quote_position_number == ergebnis


def _rumpf(datei: str, funktion: str) -> str:
    quelle = (BACKEND / "routes" / datei).read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    knoten = next(k for k in ast.walk(baum)
                  if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name == funktion)
    return ast.get_source_segment(quelle, knoten)


@pytest.mark.parametrize("funktion", ["position_aus_ab", "position_aus_versand"])
def test_vorbelegungen_setzen_die_positionsnummer(funktion):
    """Die Positionen beider Vorbelegungen entstehen seit 2026-12-09 in
    `helpers/rechnungsentwurf`; jeder Baustein setzt die Nummer."""
    rumpf = _rumpf("helpers/rechnungsentwurf.py", funktion)
    assert rumpf.count('"quote_position_number": angebotsposition(') == 1
    from routes.helpers.rechnungsentwurf import position_aus_ab, position_aus_versand
    ab_position = {"quote_position_number": 3, "position_number": 1, "quantity": 1000}
    assert position_aus_ab(ab_position)["quote_position_number"] == 3
    assert position_aus_versand({"quantity_production": 500}, ab_position)["quote_position_number"] == 3
    assert position_aus_versand({"quantity_production": 500}, None)["quote_position_number"] is None
    for aufrufer, bausteine in (
            ("prefill_invoice_from_order_confirmation", ("position_aus_ab(",)),
            ("prefill_invoice_from_delivery_note", ("position_aus_versand(", "position_aus_ab("))):
        for aufruf in bausteine:
            assert aufruf in _rumpf("invoices.py", aufrufer)


def test_automatische_rechnung_setzt_die_positionsnummer():
    # Versandte Ware und der Rueckfall auf die AB: beide ueber den Baustein.
    rumpf = _rumpf("warehouse.py", "_auto_create_outgoing_invoice")
    assert rumpf.count("position_automatisch(") == 2
    baustein = _rumpf("helpers/rechnungsentwurf.py", "position_automatisch")
    assert baustein.count('"quote_position_number": angebotsposition(ab)') == 1
    from routes.helpers.rechnungsentwurf import position_automatisch
    assert position_automatisch(
        ab_position={"quote_position_number": 4, "quantity": 100})["quote_position_number"] == 4


def test_storno_kopiert_positionsnummer_und_spezifikation():
    rumpf = _rumpf("invoices.py", "create_storno_invoice")
    for feld in ("quote_position_number", "template_values", "template_id", "material_look",
                 "print_motif", "flap", "decorations", "color_count"):
        assert f"{feld}=item.{feld}" in rumpf, feld
    # Klischee und Fracht mit Minus (CLAUDE.md 5.6e)
    assert "cliche_costs=(-item.cliche_costs" in rumpf
    assert "transport_costs=-fracht if fracht > 0 else None" in rumpf
    assert "transport_provider=original_obj.transport_provider" in rumpf


def test_abruf_und_mail_bauen_dasselbe_html():
    for funktion in ("get_invoice_pdf", "send_invoice_email"):
        rumpf = _rumpf("invoices.py", funktion)
        assert "await rechnungs_html(db, invoice, customer_data)" in rumpf, funktion
        assert "generate_invoice_html(" not in rumpf, funktion


def test_das_formular_verliert_die_positionsnummer_nicht():
    tab = (BACKEND.parent / "frontend" / "src" / "components" / "accounting" /
           "OutgoingInvoicesTab.js").read_text(encoding="utf-8")
    liste = tab[tab.index("const POSITIONSFELDER = ["):]
    liste = liste[:liste.index("];")]
    assert "'quote_position_number'" in liste
    assert "quote_position_number: item.quote_position_number ?? null" in tab   # Bearbeiten


class _Sammlung:
    def __init__(self, dokumente):
        self.dokumente = dokumente

    async def find_one(self, filter_, projektion=None):
        return next((dict(d) for d in self.dokumente if d.get("id") == filter_.get("id")), None)


class _Db:
    def __init__(self, abs_=(), angebote=()):
        self.order_confirmations = _Sammlung(list(abs_))
        self.sales_quotes = _Sammlung(list(angebote))


def test_zwei_positionen_desselben_produkts_ueber_die_positionsnummer():
    """Ohne `quote_position_number` blieben beide ohne Bestellmenge - die
    `article_id` ist zweimal da (CLAUDE.md 5.6d, offener Punkt)."""
    import asyncio
    from routes.helpers import bestellmengen_der_rechnung
    ab = {"id": "ab-1", "items": [
        {"position_number": 1, "article_id": "art-1", "quantity": 25000},
        {"position_number": 2, "article_id": "art-1", "quantity": 50000},
    ]}
    mit = {"order_confirmation_id": "ab-1", "items": [
        {"id": "s1", "article_id": "art-1", "quote_position_number": 1, "quantity": 30000},
        {"id": "s2", "article_id": "art-1", "quote_position_number": 2, "quantity": 62000},
    ]}
    assert asyncio.run(bestellmengen_der_rechnung(_Db([ab]), mit)) == {"s1": 25000, "s2": 50000}
    ohne = {"order_confirmation_id": "ab-1",
            "items": [{k: v for k, v in i.items() if k != "quote_position_number"}
                      for i in mit["items"]]}
    assert asyncio.run(bestellmengen_der_rechnung(_Db([ab]), ohne)) == {}


# ---------------------------------------------------------------------------
# Teil 4: ZUGFeRD unveraendert
# ---------------------------------------------------------------------------

ZUGFERD_FIRMA = {**FIRMA, "tax_number": "133/8150/1234", "iban": "DE02120300000000202051",
                 "bic": "BYLADEM1001"}


def _xml(dokument):
    from einvoice_generator import create_einvoice_generator
    return create_einvoice_generator().build_xml(
        dokument, company=ZUGFERD_FIRMA, customer=KUNDE, cliche_multipliers={}).decode("utf-8")


def test_xml_des_stornos_unveraendert():
    """TypeCode 384 und dieselben Zeilen - die neu kopierten Felder
    (Positionsnummer, Template-Werte, Klappe) aendern an der XML nichts."""
    xml = _xml(_storno())
    assert "<ram:TypeCode>384</ram:TypeCode>" in xml
    assert "AR-2026-00017" in xml
    schlank = _storno(items=[{k: v for k, v in _position().items()
                              if k not in ("quote_position_number", "template_id",
                                           "template_values", "flap",
                                           "customer_article_number")}])
    assert xml == _xml(schlank)


def test_zugferd_pdf_mit_der_neuen_vorlage():
    pytest.importorskip("weasyprint")
    from einvoice_generator import create_einvoice_generator
    dokument = _storno()
    html = _service().generate_invoice_html(dokument, KUNDE, _kontext())
    try:
        pdf = create_einvoice_generator().build_zugferd_pdf_bytes(
            dokument, html, company=ZUGFERD_FIRMA, customer=KUNDE, cliche_multipliers={})
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    import io
    PyPDF2 = pytest.importorskip("PyPDF2")
    leser = PyPDF2.PdfReader(io.BytesIO(pdf))
    text = re.sub(r"\s+", "", " ".join(seite.extract_text() or "" for seite in leser.pages))
    assert "STORNO-RECHNUNG" in text and "-2.243,70EUR" in text
    namen = leser.trailer["/Root"]["/Names"]["/EmbeddedFiles"].get_object()["/Names"]
    xml = namen[1].get_object()["/EF"]["/F"].get_object().get_data().decode("utf-8")
    assert "<ram:TypeCode>384</ram:TypeCode>" in xml


# ---------------------------------------------------------------------------
# Teil 4b: der Storno hebt die Rechnung vollstaendig auf
# ---------------------------------------------------------------------------

def _gespiegelt(rechnung: dict) -> dict:
    """Der Storno, wie `create_storno` ihn seit 2026-10-21 aus der Rechnung
    baut - nur die Betraege: Menge und Gesamtpreis -abs, Preis abs (BR-27),
    Klischee und Fracht mit Minus."""
    items = []
    for item in rechnung["items"]:
        neu = dict(item, quantity=-abs(item.get("quantity") or 0),
                   price_per_1000=abs(item.get("price_per_1000") or 0),
                   total_price=-abs(item.get("total_price") or 0) if item.get("total_price") else 0)
        if (item.get("cliche_costs") or 0) > 0:
            neu["cliche_costs"] = -item["cliche_costs"]
        items.append(neu)
    fracht = round(float(rechnung.get("transport_costs") or 0), 2)
    return {**rechnung, "items": items, "is_storno": True,
            "transport_costs": -fracht if fracht > 0 else None}


def _gespiegelt_alt(rechnung: dict) -> dict:
    """Derselbe Storno in der Form bis 2026-10-20: Menge positiv, Preis
    negativ. Er muss dieselben Betraege, dasselbe PDF und dieselbe XML
    ergeben."""
    storno = _gespiegelt(rechnung)
    return {**storno, "items": [_alt(i) for i in storno["items"]]}


#: Beide Datenformen des Stornos.
SPIEGEL = pytest.mark.parametrize("spiegel", [_gespiegelt, _gespiegelt_alt],
                                  ids=["neu", "altbestand"])


def _rechnung_mit_klischee_und_fracht(**felder):
    rechnung = {"invoice_number": "AR-2026-00099", "invoice_date": "2026-09-21T00:00:00",
                "due_date": "2026-10-21T00:00:00", "customer_id": "k-1",
                "items": [
                    {"id": "r1", "article_name": "Klappenbeutel", "quantity": 30000,
                     "price_per_1000": 74.79, "total_price": 2243.70, "tax_rate": 19,
                     "cliche_costs": 45.5, "color_count": "fz3"},
                    {"id": "r2", "article_name": "Flachbeutel", "quantity": 62000,
                     "price_per_1000": 47.75, "total_price": 2960.50, "tax_rate": 7},
                ],
                "transport_costs": 35.55, "transport_provider": "Spedition Nord"}
    rechnung.update(felder)
    return rechnung


MULTIPLIKATOR = {"fz3": 3}


@SPIEGEL
@pytest.mark.parametrize("kunde", [
    KUNDE,
    {**KUNDE, "is_vat_free": True,
     "billing_address": {**KUNDE["billing_address"], "country": "Niederlande"}},
])
def test_storno_summen_sind_genau_das_negativ(kunde, spiegel):
    """Klischee mit Faktor, Fracht aufgeteilt auf 19 % und 7 % samt
    Rundungsrest: jede Gruppe und der Endbetrag des Stornos sind das Negativ
    der Rechnung (`document_totals`, dieselbe Stelle wie Liste, XML, DATEV)."""
    from utils.tax import document_totals
    rechnung = _rechnung_mit_klischee_und_fracht()
    storno = spiegel(rechnung)
    r = document_totals(rechnung["items"], kunde, MULTIPLIKATOR,
                        transport_costs=rechnung["transport_costs"])
    s = document_totals(storno["items"], kunde, MULTIPLIKATOR,
                        transport_costs=storno["transport_costs"])
    assert s[:3] == tuple(-x for x in r[:3])
    assert [(g.case.rate, g.basis, g.tax_amount) for g in s[3]] == \
        [(g.case.rate, -g.basis, -g.tax_amount) for g in r[3]]
    assert r[0] == round(2243.70 + 136.50 + 2960.50 + 35.55, 2)


@SPIEGEL
def test_storno_zeilen_sind_genau_das_negativ(spiegel):
    """Jede Belegzeile (Ware, Klischee, Fracht je Steuersatz) einzeln - so
    stehen sie in der ZUGFeRD-XML."""
    from utils.pricing import document_lines
    rechnung = _rechnung_mit_klischee_und_fracht()
    storno = spiegel(rechnung)
    r = document_lines(rechnung["items"], MULTIPLIKATOR, rechnung["transport_costs"])
    s = document_lines(storno["items"], MULTIPLIKATOR, storno["transport_costs"])
    assert [(z["name"], z["tax_rate"], -z["net"]) for z in r] == \
        [(z["name"], z["tax_rate"], z["net"]) for z in s]
    assert sum(1 for z in s if z.get("is_transport")) == 2       # aufgeteilt auf 19 und 7 %
    assert [z["net"] for z in s if z["is_cliche"]] == [-136.5]


@pytest.mark.parametrize("betrag", [0.01, 35.55, 99.99, 100.0, 1234.56])
def test_negative_fracht_wird_gespiegelt_aufgeteilt(betrag):
    from utils.pricing import transport_lines
    waren = [{"net": 333.33, "tax_rate": 19.0}, {"net": 333.33, "tax_rate": 7.0},
             {"net": 333.34, "tax_rate": 0.0}]
    negativ = [{**w, "net": -w["net"]} for w in waren]
    vorwaerts = transport_lines(betrag, waren)
    rueckwaerts = transport_lines(-betrag, negativ)
    assert [(z["tax_rate"], -z["net"]) for z in vorwaerts] == \
        [(z["tax_rate"], z["net"]) for z in rueckwaerts]
    assert round(sum(z["net"] for z in rueckwaerts), 2) == -betrag


def test_negative_fracht_neben_positiver_ware_bleibt_ohne_zeile():
    """Nur am Storno (Ware nicht positiv) gibt es eine negative Fracht -
    auf einer normalen Rechnung bleibt sie wie bisher ohne Zeile."""
    from utils.pricing import transport_lines
    assert transport_lines(-5, [{"net": 100.0, "tax_rate": 19.0}]) == []
    zeile, = transport_lines(-5, [])
    assert (zeile["net"], zeile["tax_rate"]) == (-5.0, 19.0)


def test_negatives_klischee_nur_an_negativer_position():
    from utils.pricing import invoice_line_amounts
    normal = {"quantity": 1000, "price_per_1000": 10, "cliche_costs": -20, "color_count": "fz3"}
    assert invoice_line_amounts(normal, MULTIPLIKATOR) == (10.0, 0.0, 1)
    storno = dict(normal, quantity=-1000)
    assert invoice_line_amounts(storno, MULTIPLIKATOR) == (-10.0, -60.0, 3)
    altbestand = dict(normal, price_per_1000=-10)
    assert invoice_line_amounts(altbestand, MULTIPLIKATOR) == (-10.0, -60.0, 3)
    ohne_preis = dict(normal, price_per_1000=0, total_price=0)
    assert invoice_line_amounts(ohne_preis, MULTIPLIKATOR)[1] == -60.0


@SPIEGEL
def test_xml_des_vollen_stornos_ist_das_negativ_der_rechnung(spiegel):
    """TypeCode 384, gueltig nach `validate`, und dieselben Summen mit
    umgekehrtem Vorzeichen; Klischee und Fracht als eigene Zeilen."""
    from einvoice_generator import create_einvoice_generator
    gen = create_einvoice_generator()
    rechnung = _rechnung_mit_klischee_und_fracht()
    storno = dict(spiegel(rechnung), invoice_number="SR-2026-00099",
                  storno_of_invoice_number="AR-2026-00099")
    assert gen.validate(storno, company=ZUGFERD_FIRMA, customer=KUNDE) == []

    def werte(dokument, tag):
        xml = gen.build_xml(dokument, company=ZUGFERD_FIRMA, customer=KUNDE,
                            cliche_multipliers=MULTIPLIKATOR).decode("utf-8")
        return xml, [float(w) for w in re.findall(rf"<ram:{tag}[^>]*>([^<]+)<", xml)]

    xml, _ = werte(storno, "GrandTotalAmount")
    assert "<ram:TypeCode>384</ram:TypeCode>" in xml
    assert "Klischeekosten pro Farbe zu Klappenbeutel (Faktor 3)" in xml
    assert xml.count("<ram:Name>Frachtkosten</ram:Name>") == 2
    for tag in ("LineTotalAmount", "TaxBasisTotalAmount", "TaxTotalAmount",
                "GrandTotalAmount", "DuePayableAmount", "CalculatedAmount", "BasisAmount"):
        _, s = werte(storno, tag)
        _, r = werte(rechnung, tag)
        assert s == [-x for x in r], tag
    _, zeilen = werte(storno, "LineTotalAmount")
    _, gesamt = werte(storno, "TaxBasisTotalAmount")
    assert round(sum(zeilen[:-1]), 2) == gesamt[0]   # letzter Wert ist die Kopfsumme


@SPIEGEL
def test_datev_bucht_den_storno_spiegelbildlich(spiegel):
    """Je Steuerfall eine Buchung, Betrag positiv (DATEV kennt nur S/H) -
    beim Storno auf Haben, mit denselben Betraegen wie die Rechnung."""
    from routes.datev import _bookings_for_document
    from datetime import datetime, timezone
    rechnung = _rechnung_mit_klischee_und_fracht(id="r-99")
    storno = dict(spiegel(rechnung), id="s-99")
    konten = {"domestic_19": "8400", "domestic_7": "8300"}

    def buchungen(dokument, haben):
        return _bookings_for_document(
            doc=dokument, doc_type="invoice", number=dokument["invoice_number"],
            date=datetime(2026, 9, 21, tzinfo=timezone.utc), due=None, partner=KUNDE,
            partner_label="Kunde", accounts=konten, multipliers=MULTIPLIKATOR, warnings=[],
            credit_side=haben, order_number="")

    r = buchungen(rechnung, False)
    s = buchungen(storno, True)
    assert [(b.debit_credit, b.contra_account, b.tax_rate) for b in r] == \
        [("S", "8400", 19.0), ("S", "8300", 7.0)]
    assert [(b.debit_credit, b.contra_account) for b in s] == [("H", "8400"), ("H", "8300")]
    assert [b.amount for b in s] == [-b.amount for b in r]
    from services.datev_service import _amount
    assert [_amount(b.amount) for b in s] == [_amount(b.amount) for b in r]


@SPIEGEL
def test_storno_pdf_zeigt_das_negativ_der_rechnung(spiegel):
    from services.templates.storno_invoice import betrag
    from utils.tax import document_totals
    s = _service()
    s.set_cliche_multipliers(MULTIPLIKATOR)
    rechnung = _rechnung_mit_klischee_und_fracht()
    storno = spiegel(rechnung)
    text = _text(s.generate_invoice_html(storno, KUNDE, _kontext()))
    _n, _s, brutto, _ = document_totals(rechnung["items"], KUNDE, MULTIPLIKATOR,
                                        transport_costs=rechnung["transport_costs"])
    assert f"Endbetrag {betrag(-brutto)}" in text
    assert "Klischeekosten pro Farbe zu Klappenbeutel" in text and "-136,50 EUR" in text
    assert text.count("Frachtkosten") == 2 and "Spedition Nord" in text


# ---------------------------------------------------------------------------
# Teil 4c: kein negativer Einzelpreis (EN 16931 BR-27, seit 2026-10-21)
# ---------------------------------------------------------------------------

def test_altbestand_und_neue_form_ergeben_dasselbe_pdf():
    """Menge negativ und Preis positiv (seit 2026-10-21) oder Menge positiv
    und Preis negativ (davor): Zeichen fuer Zeichen dasselbe HTML."""
    s = _service()
    s.set_cliche_multipliers(MULTIPLIKATOR)
    rechnung = _rechnung_mit_klischee_und_fracht()
    assert (s.generate_invoice_html(_gespiegelt(rechnung), KUNDE, _kontext())
            == s.generate_invoice_html(_gespiegelt_alt(rechnung), KUNDE, _kontext()))
    assert _html(_storno()) == _html(_storno(items=[_alt(_position())]))


@SPIEGEL
def test_belegzeilen_des_stornos_ohne_negativen_preis(spiegel):
    """Ware mit negativer Menge, Klischee und Fracht mit Menge -1, jeder
    Preis positiv - und Menge x Preis ist genau der Zeilenbetrag."""
    from utils.pricing import document_lines
    rechnung = _rechnung_mit_klischee_und_fracht()
    storno = spiegel(rechnung)
    zeilen = document_lines(storno["items"], MULTIPLIKATOR, storno["transport_costs"])
    assert all(z["price"] >= 0 for z in zeilen)
    waren = [z for z in zeilen if not z["is_cliche"] and not z.get("is_transport")]
    assert [(z["quantity"], z["price"]) for z in waren] == [(-30000.0, 74.79), (-62000.0, 47.75)]
    zusatz = [z for z in zeilen if z["is_cliche"] or z.get("is_transport")]
    assert len(zusatz) == 3 and all(z["quantity"] == -1.0 for z in zusatz)
    for z in zeilen:
        assert round(z["quantity"] * z["price"] / z["price_basis"], 2) == z["net"], z
    # die Rechnung selbst: alles positiv wie bisher
    assert all(z["quantity"] > 0 and z["price"] > 0 for z in document_lines(
        rechnung["items"], MULTIPLIKATOR, rechnung["transport_costs"]))


def test_xml_des_stornos_ohne_negativen_preis():
    """`BilledQuantity` negativ, `ChargeAmount` (BT-146) positiv,
    `LineTotalAmount` negativ; beide Datenformen ergeben dieselbe XML."""
    from einvoice_generator import create_einvoice_generator
    gen = create_einvoice_generator()
    rechnung = _rechnung_mit_klischee_und_fracht()

    def xml(spiegel):
        storno = dict(spiegel(rechnung), invoice_number="SR-2026-00099",
                      storno_of_invoice_number="AR-2026-00099")
        return gen.build_xml(storno, company=ZUGFERD_FIRMA, customer=KUNDE,
                             cliche_multipliers=MULTIPLIKATOR).decode("utf-8")

    neu = xml(_gespiegelt)
    assert neu == xml(_gespiegelt_alt)
    preise = [float(w) for w in re.findall(r"<ram:ChargeAmount>([^<]+)<", neu)]
    mengen = [float(w) for w in re.findall(r"<ram:BilledQuantity[^>]*>([^<]+)<", neu)]
    assert len(preise) == 5 and all(p > 0 for p in preise)
    assert mengen == [-30000, -1, -62000, -1, -1]      # Klischee folgt seiner Position
    zeilen = re.findall(r"<ram:SpecifiedTradeSettlementLineMonetarySummation>\s*"
                        r"<ram:LineTotalAmount>([^<]+)<", neu)
    assert len(zeilen) == 5 and all(float(w) < 0 for w in zeilen)


def test_validate_nimmt_die_negative_menge_nur_am_storno():
    from einvoice_generator import create_einvoice_generator
    gen = create_einvoice_generator()
    assert gen.validate(_storno(), company=ZUGFERD_FIRMA, customer=KUNDE) == []
    assert "Position 1: Ungültige Menge" in gen.validate(
        dict(_storno(), is_storno=False), company=ZUGFERD_FIRMA, customer=KUNDE)
    assert "Position 1: Ungültige Menge" in gen.validate(
        _storno(items=[_position(quantity=0)]), company=ZUGFERD_FIRMA, customer=KUNDE)


# ---------------------------------------------------------------------------
# Teil 5: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")

#: Woran das Aufraeumen die Rechnungen dieses Laufs erkennt.
MARKE = f"TEST_STORNOPDF_{uuid.uuid4().hex[:8]}"


def _aufraeumen_direkt():
    """Rechnung und Storno aus der Datenbank: ueber die API geht es nicht,
    eine stornierte Rechnung ist nicht loeschbar (CLAUDE.md 5.6a). Gefiltert
    hart ueber `MARKE`; der Storno traegt sie nicht, er haengt an der
    Rechnung (`storno_of_invoice_id`)."""
    try:
        from pymongo import MongoClient
    except ImportError:      # pragma: no cover
        return
    url = os.environ.get("MONGO_URL")
    if not url:
        return
    try:
        client = MongoClient(url, serverSelectionTimeoutMS=3000)
        db = client[os.environ.get("DB_NAME", "business_central")]
        ids = [r["id"] for r in db.invoices.find({"notes": {"$regex": MARKE}}, {"id": 1})]
        ids += [r["id"] for r in db.invoices.find({"storno_of_invoice_id": {"$in": ids}}, {"id": 1})]
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf den Lauf nicht kippen
        pass


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_StornoPDF")
    yield d
    _aufraeumen_direkt()
    d.aufraeumen()


@pytest.fixture(scope="module")
def vorgang(daten):
    """Angebot mit zwei Positionen desselben Produkts (25.000 und 50.000) ->
    AB -> Rechnung aus der AB-Vorbelegung, aber ueber die gelieferten Mengen
    (30.000 und 62.000) -> Storno."""
    s = daten.s
    produkt = daten.artikel(customs_tariff_number="3923 21 00")
    kunde = daten.kunde(vat_id="DE811203633")
    angebot = daten.angebot(kunde=kunde, positionen=[
        daten.position(produkt, position_number=1, quantity=25000, price_per_1000=74.79,
                       width=385, length=580, material="ldpe", material_thickness=40,
                       weight_per_1000=17.057),
        daten.position(produkt, position_number=2, quantity=50000, price_per_1000=47.75,
                       width=300, length=500, material="ldpe", material_thickness=40,
                       weight_per_1000=11.74),
    ])
    ab = daten.auftragsbestaetigung(angebot["id"])
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    geliefert = {1: (30000, 2243.70), 2: (62000, 2960.50)}
    positionen = []
    for item in vorbelegung["items"]:
        menge, betrag = geliefert[item["quote_position_number"]]
        positionen.append({k: v for k, v in item.items() if k != "price_missing"}
                          | {"quantity": menge, "total_price": betrag})
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "notes": f"{MARKE} Storno-PDF", "delivery_terms": "frei Haus",
        "order_confirmation_id": ab["id"], "sales_quote_id": angebot["id"],
        "items": positionen,
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    r = s.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=30)
    assert r.status_code == 200, r.text
    return {"kunde": kunde, "vorbelegung": vorbelegung, "rechnung": rechnung, "storno": r.json()}


@api
def test_api_vorbelegung_traegt_die_positionsnummer(vorgang):
    assert sorted(i["quote_position_number"] for i in vorgang["vorbelegung"]["items"]) == [1, 2]
    assert sorted(i["quote_position_number"] for i in vorgang["rechnung"]["items"]) == [1, 2]


@api
def test_api_storno_kopiert_positionsnummer_und_spezifikation(daten, vorgang):
    storno = daten.lesen(f"/api/invoices/{vorgang['storno']['id']}")
    assert storno["is_storno"] is True
    paare = sorted((i["quote_position_number"], i["quantity"], i["price_per_1000"],
                    i["total_price"], i["width"]) for i in storno["items"])
    # Menge negativ, Preis positiv (BR-27, seit 2026-10-21)
    assert paare == [(1, -30000, 74.79, -2243.70, 385), (2, -62000, 47.75, -2960.50, 300)]


@api
def test_api_storno_pdf(daten, vorgang):
    r = daten.s.get(f"{BASE_URL}/api/invoices/{vorgang['storno']['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline;")
    assert "Stornorechnung_" in r.headers["content-disposition"]

    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    text = re.sub(r"\s+", "", text)
    rechnung, storno = vorgang["rechnung"], vorgang["storno"]
    for erwartet in ("STORNO-RECHNUNG", "zu unserer Rechnung", rechnung["invoice_number"],
                     f"Storno-Nr.:{storno['invoice_number']}",
                     f"Kunden-Nr.:{vorgang['kunde']['customer_number']}", "USt-Nr.:DE811203633",
                     "Nettogewicht/1.000 Stk.: 17,057 kg", "Warennummer: 3923 21 00",
                     "-30.000", "74,79EUR", "-2.243,70EUR", "-62.000", "-2.960,50EUR",
                     "Nettobetrag-5.204,20EUR", "Endbetrag-6.193,00EUR",
                     "Lieferung:frei Haus", "Zahlungsart:------------"):
        assert re.sub(r"\s+", "", erwartet) in text, erwartet
    # je Position ihre Bestellmenge, in der Reihenfolge der Positionen
    erwartet = ["Bestellmenge:25.000Stück", "Liefermenge:30.000Stück",
                "Bestellmenge:50.000Stück", "Liefermenge:62.000Stück"]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen), stellen
    assert "None" not in text and "€" not in text
    # je Position die Artikelnummer direkt unter dem Namen, vor den Massen
    # (CLAUDE.md 7); zwei Positionen desselben Produkts, je eigene Nummer
    erwartet = []
    for item, masse in zip(storno["items"], ("385x580mm", "300x500mm")):
        assert item.get("article_number")
        erwartet += [re.sub(r"\s+", "", item["article_name"]),
                     f"Art.-Nr.{item['article_number']}", masse]
    stellen, ab = [], 0
    for teil in erwartet:
        ab = text.index(teil, ab)
        stellen.append(ab)
    assert stellen == sorted(stellen), list(zip(erwartet, stellen))


FARBE = f"fz-storno-{uuid.uuid4().hex[:6]}"


@pytest.fixture(scope="module")
def farbe_mit_faktor(daten):
    """Farbanzahl-Option mit Klischee-Faktor 3 anlegen und danach
    zurueckbauen (wie `test_cliche_multiplier_api`)."""
    import copy
    s = daten.s
    original = daten.lesen("/api/product-settings")
    optionen = copy.deepcopy(original.get("color_count_options") or [])
    neu = optionen + [{"value": FARBE, "label": "3 Klischees (Test)", "translations": {},
                       "cliche_multiplier": 3, "is_active": True}]
    r = s.put(f"{BASE_URL}/api/product-settings", json={"color_count_options": neu}, timeout=30)
    assert r.status_code == 200, r.text
    yield 3
    s.put(f"{BASE_URL}/api/product-settings", json={"color_count_options": optionen}, timeout=30)


@pytest.fixture(scope="module")
def voller_storno(daten, farbe_mit_faktor):
    """Rechnung mit Klischee (Faktor 3), zwei Steuersaetzen und Fracht ->
    Storno."""
    s = daten.s
    kunde = daten.kunde()
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "notes": f"{MARKE} voller Storno", "transport_costs": 35.55,
        "transport_provider": "Spedition Nord",
        "items": [
            {"article_name": "Klappenbeutel", "quantity": 30000, "price_per_1000": 74.79,
             "total_price": 2243.70, "tax_rate": 19, "cliche_costs": 45.5,
             "color_count": FARBE},
            {"article_name": "Flachbeutel", "quantity": 62000, "price_per_1000": 47.75,
             "total_price": 2960.50, "tax_rate": 7},
        ],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    r = s.post(f"{BASE_URL}/api/invoices/{rechnung['id']}/storno", timeout=30)
    assert r.status_code == 200, r.text
    return {"rechnung": rechnung, "storno": r.json(), "kunde": kunde}


def _invoice_gross_direkt(*ids):
    """`helpers.invoice_gross` selbst, gegen die Datenbank des Backends."""
    url = os.environ.get("MONGO_URL")
    if not url:
        pytest.skip("MONGO_URL nicht gesetzt")
    import asyncio
    from motor.motor_asyncio import AsyncIOMotorClient
    from routes.helpers.betraege import invoice_gross

    async def lauf():
        client = AsyncIOMotorClient(url, serverSelectionTimeoutMS=3000)
        try:
            db = client[os.environ.get("DB_NAME", "business_central")]
            ergebnis = []
            for beleg_id in ids:
                beleg = await db.invoices.find_one({"id": beleg_id}, {"_id": 0})
                ergebnis.append(await invoice_gross(db, beleg))
            return ergebnis
        finally:
            client.close()
    return asyncio.run(lauf())


@api
def test_api_storno_uebernimmt_klischee_und_fracht(daten, voller_storno):
    storno = daten.lesen(f"/api/invoices/{voller_storno['storno']['id']}")
    klischee = [(i["cliche_costs"], i["color_count"]) for i in storno["items"] if i.get("cliche_costs")]
    assert klischee == [(-45.5, FARBE)]
    assert (storno["transport_costs"], storno["transport_provider"]) == (-35.55, "Spedition Nord")


@api
def test_api_storno_ist_genau_das_negativ(daten, voller_storno):
    rechnung = daten.lesen(f"/api/invoices/{voller_storno['rechnung']['id']}")
    storno = daten.lesen(f"/api/invoices/{voller_storno['storno']['id']}")
    netto = round(2243.70 + 3 * 45.5 + 2960.50 + 35.55, 2)
    assert rechnung["net_total"] == netto
    assert (storno["net_total"], storno["tax_total"], storno["gross_total"]) == \
        (-rechnung["net_total"], -rechnung["tax_total"], -rechnung["gross_total"])
    # dieselbe Zahl in der Rechnungsliste
    brutto = {}
    for beleg in (rechnung, storno):
        liste = daten.s.get(f"{BASE_URL}/api/invoices", params={"q": beleg["invoice_number"]},
                            timeout=30).json()
        brutto.update({i["id"]: i["gross_total"] for i in liste})
    assert brutto[storno["id"]] == -brutto[rechnung["id"]] == -rechnung["gross_total"]
    r, s = _invoice_gross_direkt(rechnung["id"], storno["id"])
    assert s == -r == storno["gross_total"]


@api
def test_api_storno_pdf_mit_klischee_und_fracht(daten, voller_storno):
    r = daten.s.get(f"{BASE_URL}/api/invoices/{voller_storno['storno']['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = re.sub(r"\s+", "", " ".join(
        seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages))
    rechnung = daten.lesen(f"/api/invoices/{voller_storno['rechnung']['id']}")
    from utils.format import money_de
    for erwartet in ("Klischeekosten pro Farbe zu Klappenbeutel", "136,50EUR-136,50EUR",
                     "Frachtkosten", "Spedition Nord", "15,84EUR-15,84EUR", "19,71EUR-19,71EUR",
                     "Endbetrag" + money_de(-rechnung["gross_total"]).replace(" ", "")):
        assert re.sub(r"\s+", "", erwartet) in text, erwartet


@api
def test_api_rechnungs_pdf_bleibt_rechnung(daten, vorgang):
    r = daten.s.get(f"{BASE_URL}/api/invoices/{vorgang['rechnung']['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    # die Notiz mit der Marke steht auf der Rechnung, deshalb nicht nur "STORNO"
    assert "RECHNUNG" in text and "STORNO-RECHNUNG" not in text
    # die Rechnung zeigt ihre Mengen und Betraege ohne Minus, und seit
    # 2026-10-22 (CLAUDE.md 5.6f) wie der Storno die Bestellmenge je Position
    flach = re.sub(r"\s+", "", text)
    assert "-30.000" not in flach and "-2.243,70" not in flach and "2.243,70EUR" in flach
    assert "Bestellmenge:25.000Stück" in flach and "Bestellmenge:50.000Stück" in flach
