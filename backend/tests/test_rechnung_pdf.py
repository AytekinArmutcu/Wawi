"""Rechnungs-PDF nach dem Muster der Betreiberin (CLAUDE.md 5.6f).

Teil 1 sind Unit-Tests auf `PDFService.generate_invoice_html` - das HTML
entsteht auch ohne Pango. Teil 2 prueft Kontext und Weg (`rechnungs_html`,
`_rechnungs_kontext`, Abruf und Mailanhang), Teil 3 die Referenz- und
Foliengewicht-Vorbelegung, Teil 4 die ZUGFeRD-Huelle und die Mehrseitigkeit
(nur mit WeasyPrint), Teil 5 den Weg durch die API bis zum PDF-Text.
"""
import ast
import asyncio
import os
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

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
    "id": "TPL-R", "name": "Beutel", "version": 1,
    "fields": [{"key": "buendelung", "label": "Bündelung", "type": "text", "order": 0}],
}

KUNDE = {
    "id": "abcdef1234567890", "company": "Muster Handel GmbH",
    "customer_number": "5844", "vat_id": "DE 811203633", "tax_number": "12/345/67890",
    "billing_address": {"street": "Hauptstr. 1", "postal_code": "65510",
                        "city": "Idstein", "country": "Deutschland"},
    "delivery_addresses": [{"company": "Muster Lager", "street": "Lagerweg 2",
                            "postal_code": "20457", "city": "Hamburg", "country": "Deutschland"}],
}

ZAHLUNGSART = "14 Tage 2,0% Skonto, 30 Tage ohne Abzug"


def _service(produkteinstellungen=None):
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data(produkteinstellungen or {}, [])
    s.set_templates_data({"TPL-R:latest": SCHEMA})
    s.set_cliche_multipliers({})
    return s


def _position(**felder):
    """Eine Rechnungsposition, wie die Vorbelegung aus der AB sie anlegt -
    samt der gespeicherten Beschreibung mit Rohschluesseln, die das alte PDF
    druckte."""
    pos = {
        "id": "p-1", "article_id": "art-1", "article_name": "Seitenfaltenbeutel",
        "article_number": "3147378", "quote_position_number": 1,
        "quantity": 20000, "price_per_1000": 50.0, "total_price": 1000.0, "tax_rate": 19,
        "width": 300, "length": 450, "material": "ldpe", "material_thickness": 50,
        "print_sides": "two_sided", "color_count": "2",
        "weight_per_1000": 20.18, "template_id": "TPL-R",
        "template_values": {"buendelung": "100 Stück"},
        "description": "300 x 450 mm\n20,18 kg/1.000\nldpe 50 µ\ntwo_sided / 2",
        "customer_article_number": "KD-4711", "notes": "GEHEIM-NOTIZ",
    }
    pos.update(felder)
    return pos


def _rechnung(**felder):
    rechnung = {
        "invoice_number": "AR-2026-00042", "invoice_date": "2026-10-22T00:00:00",
        "due_date": "2026-11-21T00:00:00", "customer_id": "abcdef1234567890",
        "delivery_note_number": "LS-2026-00007", "ordered_by": "Frau Muster",
        "ordered_date": datetime(2026, 10, 13), "internal_reference": "Bestellung 4711",
        "customer_vat_id": "DE811203633", "delivery_terms": "frei Haus",
        "payment_terms": "net_30", "notes": "Vielen Dank fuer Ihren Auftrag.",
        "items": [_position()],
    }
    rechnung.update(felder)
    return rechnung


def _kontext(**felder):
    """Wie `_rechnungs_kontext` ihn liefert: bestellt waren laut AB 25.000."""
    kontext = {"produkte": {"art-1": {"customs_tariff_number": "3923 21 00"}},
               "bestellmengen": {"p-1": 25000}, "neutrale_etiketten": True,
               "zahlungsart": ZAHLUNGSART}
    kontext.update(felder)
    return kontext


def _html(rechnung=None, kunde=KUNDE, kontext=None, service=None):
    return (service or _service()).generate_invoice_html(
        rechnung or _rechnung(), kunde, _kontext() if kontext is None else kontext)


def _text(html: str) -> str:
    """Sichtbarer Text, Leerraum zusammengezogen."""
    body = html[html.index("<body>"):]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()


def _summen(rechnung, kunde=KUNDE):
    from utils.tax import document_totals
    return document_totals(rechnung["items"], kunde, {},
                           transport_costs=rechnung.get("transport_costs"))


# ---------------------------------------------------------------------------
# Teil 1: die Vorlage
# ---------------------------------------------------------------------------

def test_kopf_wie_gutschrift_und_storno():
    html = _html()
    text = _text(html)
    assert "RECHNUNG" in text and "STORNO" not in text
    # Logo rechts oben auf jeder Seite, Fusszeile im Seitenrand
    assert "position: running(kopf)" in html and "element(kopf)" in html
    assert "position: running(fuss)" in html and "@bottom-left" in html
    assert LOGO in html
    # unterstrichene Absenderzeile, Firmenname in der Markenfarbe
    assert ('<div class="absender"><span class="firma">ENOL Folien &amp; Verpackungen /</span> '
            "Rapsacker 13 • 23556 Lübeck</div>") in html
    # der grosse Firmenname links oben ist weg
    assert "font-size: 14px; font-weight: 700" not in html
    assert text.index("Muster Handel GmbH") < text.index("RECHNUNG")


def test_drei_kaesten():
    """Nummer und Datum stehen seit 2026-10-25 nur im Kopfblock neben der
    Anschrift (`test_kopfblock.py`); Kasten 1 traegt Lieferschein-Nr. und
    Referenz, Kasten 2 Bestellt von und am."""
    html = _html()
    text = _text(html)
    assert html.count('<td class="kasten') == 3
    kaesten = [_text("<body>" + teil.split("</table>")[0])
               for teil in html.split('<td class="kasten">')[1:]]
    assert kaesten == ["Lieferschein-Nr. : LS-2026-00007 Referenz : Bestellung 4711",
                       "Bestellt von : Frau Muster Bestellt am : 13.10.2026",
                       "Kunden-Nr. : 5844 USt-Nr. : DE811203633"]
    assert "Rechnungs-Nr.: AR-2026-00042" in text and "Rechnungsdatum: 22.10.2026" in text
    assert "Rechnungs-Nr. :" not in text and "Rechnungs-Datum" not in text
    for zeile in ("Lieferschein-Nr. : LS-2026-00007",
                  "Bestellt von : Frau Muster", "Bestellt am : 13.10.2026",
                  "Referenz : Bestellung 4711",
                  "Kunden-Nr. : 5844", "USt-Nr. : DE811203633"):
        assert zeile in text, zeile


def test_kunden_nr_aus_dem_kundenstamm():
    """Bis 2026-10-22 standen dort die ersten acht Zeichen der Kunden-ID."""
    text = _text(_html())
    assert "Kunden-Nr. : 5844" in text and "abcdef12" not in text
    ohne = _text(_service().generate_invoice_html(_rechnung(), None, _kontext()))
    assert "Kunden-Nr. : USt-Nr" in ohne and "abcdef12" not in ohne


def test_leere_werte_bleiben_leer():
    """Die Zeile bleibt stehen, der Wert leer - wie auf Gutschrift und Storno."""
    text = _text(_html(_rechnung(delivery_note_number=None, ordered_by="", ordered_date=None,
                                 internal_reference=None)))
    assert ("Lieferschein-Nr. : Referenz : Bestellt von : Bestellt am : "
            "Kunden-Nr. : 5844") in text
    assert "None" not in text


@pytest.mark.parametrize("wert,anzeige", [
    (datetime(2026, 10, 13), "13.10.2026"),
    (datetime(2026, 10, 13, 15, 30), "13.10.2026"),
    ("2026-10-13T00:00:00", "13.10.2026"),
    ("2026-10-13 00:00:00", "13.10.2026"),
    ("2026-10-13T00:00:00Z", "13.10.2026"),
    ("2026-10-13T00:00:00+00:00", "13.10.2026"),
    ("2026-10-13", "13.10.2026"),
    ("", ""), (None, ""),
    ("telefonisch", "telefonisch"),
])
def test_bestellt_am_als_datum(wert, anzeige):
    """Vorher escapte die Vorlage den Wert zuerst und erkannte ihn dann nicht
    mehr als Datum: "2026-10-13 00:00:00" stand roh im Kasten."""
    text = _text(_html(_rechnung(ordered_date=wert)))
    erwartet = (f"Bestellt am : {anzeige} Kunden-Nr." if anzeige
                else "Bestellt am : Kunden-Nr.")
    assert erwartet in text
    assert "00:00:00" not in text


@pytest.mark.parametrize("rechnung_ust,kunde,erwartet", [
    ("DE1", KUNDE, "DE1"),
    ("", KUNDE, "DE 811203633"),
    (None, {**KUNDE, "vat_id": ""}, "12/345/67890"),
    (None, {}, ""),
])
def test_ust_nr_wie_gutschrift_und_storno(rechnung_ust, kunde, erwartet):
    text = _text(_html(_rechnung(customer_vat_id=rechnung_ust), kunde=kunde))
    assert (f"USt-Nr. : {erwartet} Pos." if erwartet else "USt-Nr. : Pos.") in text


def test_bezeichnung_in_der_reihenfolge_des_musters():
    text = _text(_html())
    reihe = ["Seitenfaltenbeutel", "Art.-Nr. 3147378", "300 x 450 mm", "50 µ",
             "2-seitig / 2 Farben",
             "Bündelung", "100 Stück", "neutrale Etiketten",
             "Bestellmenge: 25.000 Stück", "Liefermenge: 20.000 Stück",
             "Nettogewicht/1.000 Stk.: 20,18 kg", "Warennummer: 3923 21 00"]
    stellen = [text.index(teil) for teil in reihe]
    assert stellen == sorted(stellen), list(zip(reihe, stellen))
    # Pos. und Menge vor der Bezeichnung, Preis und Gesamtpreis danach; die
    # Artikelnummer steht unter dem Namen statt in einer eigenen Spalte
    zeile = text[text.index("Gesamtpreis") + len("Gesamtpreis"):]
    assert zeile.startswith(" 1 20.000 Seitenfaltenbeutel Art.-Nr. 3147378 300 x 450 mm")
    assert "Warennummer: 3923 21 00 50,00 EUR 1.000,00 EUR" in text


def test_artikelnummer_unter_dem_namen():
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer steht als eigene Zeile direkt unter dem Produktnamen - fett,
    kleiner, dunkelgrau (`templates/artikelnummer`). Die Bezeichnung bekommt
    die frei werdende Breite."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html()
    thead = html[html.index("<thead>"):html.index("</thead>")]
    assert "Art.-Nr." not in thead and thead.count("</th>") == 5
    assert 'style="width: 56%;">Artikelbezeichnung' in thead
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Seitenfaltenbeutel</div>'
            '<div class="artikelnummer">Art.-Nr. 3147378</div><div>300 x 450 mm</div>' in html)
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    zeile = html[html.index("<tbody>"):]
    assert zeile[:zeile.index("</tr>")].count("<td") == 5


def test_ohne_artikelnummer_keine_zeile():
    """Ohne Nummer (Altbestand, Freitextposition) keine Zeile; Klischee- und
    Frachtzeile tragen nie eine."""
    rechnung = _rechnung(items=[_position(article_number=None, cliche_costs=40.0),
                                {"id": "p-9", "article_name": "Freitext", "article_number": "  ",
                                 "quantity": 1, "total_price": 1, "tax_rate": 19}],
                         transport_costs=60.0)
    html = _html(rechnung)
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
    assert "Klischeekosten pro Farbe zu Seitenfaltenbeutel" in html


def test_artikelnummer_im_pdf_text_unter_dem_namen():
    """Im gerenderten PDF (PyPDF2): Name, Nummer, Spezifikation."""
    pytest.importorskip("weasyprint")
    try:
        from services.pdf_service import PDFService
        pdf = PDFService().generate_pdf_bytes(_html())
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    text = re.sub(r"\s+", " ", " ".join(_pdf_text(pdf)))
    stellen = [text.index(t) for t in ("Seitenfaltenbeutel", "Art.-Nr. 3147378", "300 x 450 mm")]
    assert stellen == sorted(stellen), text[:600]


def test_gewicht_nicht_doppelt():
    """`include_weight=False`: das Gewicht steht nur als "Nettogewicht" unten."""
    text = _text(_html())
    assert "kg/1000" not in text and "kg/1.000" not in text
    assert text.count("20,18") == 1


def test_beschriftungen_aus_den_produkteinstellungen():
    """Heute zeigte die Rechnung Rohschluessel ("two_sided / 2") - aus der
    gespeicherten Beschreibung. Gedruckt wird jetzt aus den Feldern, mit den
    Beschriftungen aus Einstellungen -> Produkt."""
    einstellungen = {
        "print_sides_options": [{"value": "two_sided", "label": "beidseitig bedruckt"}],
        "color_count_options": [{"value": "2", "label": "2-farbig"}],
        "material_types": [{"value": "ldpe", "label": "LDPE-Folie"}],
    }
    text = _text(_html(service=_service(einstellungen)))
    assert "beidseitig bedruckt / 2-farbig" in text
    assert "LDPE-Folie 50 µ" in text
    assert "two_sided" not in text


def test_ohne_einstellungen_die_vorgaben_nicht_die_schluessel():
    text = _text(_html())
    assert "2-seitig / 2 Farben" in text and "two_sided" not in text


def test_beschreibung_nur_noch_fuer_altbestand():
    """Ohne Spezifikationsfelder (alte, von Hand angelegte Rechnung) steht die
    gespeicherte Beschreibung da."""
    alt = {"id": "p-9", "article_name": "Sonderposten", "quantity": 1000, "price_per_1000": 10,
           "total_price": 10, "tax_rate": 19, "description": "Restposten\nohne Masse"}
    text = _text(_html(_rechnung(items=[alt])))
    assert "Sonderposten Restposten ohne Masse" in text
    assert "Restposten" not in _text(_html())


def test_keine_kunden_artikelnummer_und_keine_positionsnotiz():
    """Kunden-Artikelnummer: Entscheidung des Betreibers (CLAUDE.md 5.15).
    Die Positionsnotiz ist fuer den Lieferanten (5.5g)."""
    html = _html()
    assert "KD-4711" not in html and "GEHEIM-NOTIZ" not in html
    assert "Außenmaß" not in html


def test_neutrale_etiketten_nur_mit_kennzeichen():
    assert "neutrale Etiketten" in _text(_html())
    assert "neutrale Etiketten" not in _text(_html(kontext=_kontext(neutrale_etiketten=False)))
    assert "neutrale Etiketten" not in _text(_service().generate_invoice_html(_rechnung(), KUNDE))


def test_wortlaut_der_neutralen_etiketten_aus_dem_laufzettel_modul():
    from utils.laufzettel import NEUTRALE_ETIKETTEN
    assert NEUTRALE_ETIKETTEN == "neutrale Etiketten"
    quelle = (BACKEND / "services" / "pdf_service.py").read_text(encoding="utf-8")
    rumpf = quelle[quelle.index("def generate_invoice_html("):quelle.index("def generate_storno_invoice_html(")]
    assert "NEUTRALE_ETIKETTEN" in rumpf and '"neutrale Etiketten"' not in rumpf


def test_bestellmenge_je_position():
    zwei = _rechnung(items=[_position(), _position(id="p-2", quote_position_number=2,
                                                   quantity=62000, total_price=3100.0)])
    text = _text(_html(zwei, kontext=_kontext(bestellmengen={"p-1": 25000, "p-2": 50000})))
    erwartet = ["Bestellmenge: 25.000 Stück", "Liefermenge: 20.000 Stück",
                "Bestellmenge: 50.000 Stück", "Liefermenge: 62.000 Stück"]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen)


def test_ohne_zuordnung_keine_bestellmenge():
    text = _text(_html(kontext=_kontext(bestellmengen={})))
    assert "Bestellmenge" not in text and "Liefermenge: 20.000 Stück" in text


def test_ohne_gewicht_und_warennummer_keine_zeilen():
    text = _text(_html(_rechnung(items=[_position(weight_per_1000=None)]),
                       kontext=_kontext(produkte={})))
    assert "Nettogewicht" not in text and "Warennummer" not in text
    assert "Foliengewicht" not in text


def test_zahlungsart_aus_der_rechnung_sonst_aus_dem_zahlungsziel():
    text = _text(_html(_rechnung(payment_method_text="per Lastschrift")))
    assert "Zahlungsart: per Lastschrift" in text
    assert f"Zahlungsart: {ZAHLUNGSART}" in _text(_html())
    leer = _text(_html(_rechnung(delivery_terms=""), kontext=_kontext(zahlungsart="")))
    assert "Lieferung: ------------" in leer and "Zahlungsart: ------------" in leer


def test_skonto_block():
    from utils.format import money_de
    from utils.pricing import skontobetrag
    rechnung = _rechnung(skonto_days=14, skonto_percentage=2.0,
                         skonto_deadline="2026-11-05T00:00:00+00:00")
    _netto, _steuer, brutto, _g = _summen(rechnung)
    betrag = money_de(skontobetrag(brutto, 2.0))
    assert betrag == "23,80 EUR"
    text = _text(_html(rechnung))
    assert (f"Zahlungsart: {ZAHLUNGSART} mit Skonto zahlbar bis zum 05.11.2026 // "
            f"Skontobetrag: {betrag} netto zahlbar bis zum 21.11.2026") in text
    assert f"<strong>Skontobetrag: {betrag}</strong>" in _html(rechnung)


@pytest.mark.parametrize("felder", [
    {},
    {"skonto_days": 14, "skonto_percentage": 0, "skonto_deadline": "2026-11-05"},
    {"skonto_days": None, "skonto_percentage": 2.0, "skonto_deadline": "2026-11-05"},
    {"skonto_days": 14, "skonto_percentage": 2.0, "skonto_deadline": None},
])
def test_ohne_skonto_nur_die_faelligkeit(felder):
    text = _text(_html(_rechnung(**felder)))
    assert "zahlbar bis zum 21.11.2026" in text
    assert "Skonto zahlbar" not in text and "Skontobetrag" not in text and "netto zahlbar" not in text


def test_ohne_faelligkeit_keine_frist():
    text = _text(_html(_rechnung(due_date=None)))
    assert "zahlbar bis" not in text


@pytest.mark.parametrize("brutto,prozent,erwartet", [
    (1190.0, 2.0, 23.8), (1285.2, 2, 25.7), (0.5, 2, 0.01), (100, 0, 0.0),
    (None, 2, 0.0), ("kaputt", 2, 0.0),
])
def test_skontobetrag(brutto, prozent, erwartet):
    from utils.pricing import skontobetrag
    assert skontobetrag(brutto, prozent) == erwartet


def test_skonto_gilt():
    from utils.pricing import skonto_gilt
    assert skonto_gilt({"skonto_days": 14, "skonto_percentage": 2, "skonto_deadline": "x"})
    assert not skonto_gilt({"skonto_days": 14, "skonto_percentage": 2})
    assert not skonto_gilt(None)


def _rumpf(datei: str, funktion: str) -> str:
    quelle = (BACKEND / datei).read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    knoten = next(k for k in ast.walk(baum)
                  if isinstance(k, (ast.FunctionDef, ast.AsyncFunctionDef)) and k.name == funktion)
    return ast.get_source_segment(quelle, knoten)


def test_skontobetrag_eine_quelle_mit_payment_info():
    """payment-info und PDF rechnen den Skonto ueber denselben Helfer."""
    info = _rumpf("routes/invoices.py", "get_payment_info")
    assert "skonto_gilt(invoice)" in info and "skontobetrag(gross_total, skonto_pct)" in info
    assert "/ 100" not in info
    pdf = _rumpf("services/pdf_service.py", "generate_invoice_html")
    assert "skontobetrag(gross_total," in pdf and "skonto_gilt(invoice)" in pdf


def test_foliengewicht_von_hand_vor_dem_gerechneten():
    text = _text(_html(_rechnung(foil_weight="123 kg brutto")))
    assert "Foliengewicht: 123 kg brutto" in text and "kg netto" not in text


def test_foliengewicht_gerechnet_wie_der_lieferschein():
    """20,18 kg je 1.000 x 20.000 + 5 x 62.000 = 403,6 + 310 kg."""
    zwei = _rechnung(items=[_position(), _position(id="p-2", quantity=62000, total_price=3100,
                                                   weight_per_1000=5)])
    assert "Foliengewicht: 713,6 kg netto" in _text(_html(zwei))
    assert "Foliengewicht: 403,6 kg netto" in _text(_html())


def test_foliengewicht_unbekannt_keine_zeile():
    text = _text(_html(_rechnung(items=[_position(weight_per_1000=None)])))
    assert "Foliengewicht" not in text


@pytest.mark.parametrize("zeilen,text", [
    ([(20.18, 20000)], "403,6 kg netto"),
    ([(20.18, 20000), (None, 5000), (5, 62000)], "713,6 kg netto"),
    ([(None, 100), (0, 100)], ""),
    ([], ""),
    ([("12,5", 1000)], ""),          # kein Zahlenwert wie im Modell: zaehlt nicht
    ([(12.5, "1000")], "12,5 kg netto"),
])
def test_foliengewicht_helfer(zeilen, text):
    from services.pdf_service import foliengewicht
    assert foliengewicht(zeilen) == text


def test_foliengewicht_ein_rechenweg():
    """Lieferschein und Rechnungs-PDF rufen denselben Helfer; die eigene Summe
    des Lieferscheins ist weg."""
    lieferschein = _rumpf("services/pdf_service.py", "generate_delivery_note_html")
    rechnung = _rumpf("services/pdf_service.py", "generate_invoice_html")
    for rumpf in (lieferschein, rechnung):
        assert "foliengewicht(" in rumpf
    assert "gewicht_kg" not in lieferschein


@pytest.mark.parametrize("datei,funktion", [
    ("routes/invoices.py", "prefill_invoice_from_order_confirmation"),
    ("routes/invoices.py", "prefill_invoice_from_delivery_note"),
    ("routes/warehouse.py", "_auto_create_outgoing_invoice"),
    ("routes/helpers/rechnungsentwurf.py", "kopfangaben"),
])
def test_foliengewicht_wird_nicht_vorbelegt(datei, funktion):
    """Entscheidung des Betreibers: beide Vorbelegungen und die automatische
    Rechnung lassen `foil_weight` leer, das PDF rechnet es aus den
    Positionen. Bis 2026-10-22 rechnete die AB-Vorbelegung selbst - mit dem
    Gewicht als Gramm."""
    rumpf = _rumpf(datei, funktion)
    assert "foliengewicht(" not in rumpf and "total_weight" not in rumpf
    if funktion == "kopfangaben":
        # Seit 2026-12-09 fuellt der gemeinsame Baustein den Kopf beider
        # Vorbelegungen - dort steht das leere Feld.
        assert '"foil_weight": "",' in rumpf
    elif funktion.startswith("prefill"):
        assert "await kopfangaben(" in rumpf and "foil_weight" not in rumpf
    else:
        assert "foil_weight" not in rumpf


def test_leeres_foliengewicht_wird_gerechnet():
    """Eine vorbelegte Rechnung (``foil_weight`` leer) zeigt das aus den
    Positionen gerechnete Gewicht; ein von Hand eingetragenes geht vor."""
    assert "Foliengewicht: 403,6 kg netto" in _text(_html(_rechnung(foil_weight="")))
    assert "Foliengewicht: 403,6 kg netto" in _text(_html(_rechnung(foil_weight=None)))
    assert "Foliengewicht: 400 kg Lieferung an" in _text(_html(_rechnung(foil_weight="400 kg")))


def test_lieferung_an_aus_der_rechnung():
    rechnung = _rechnung(delivery_address_name="Kunde Werk 2", delivery_address_street="Werkstr. 5",
                         delivery_address_city="12345 Musterstadt",
                         delivery_address_country="Österreich")
    html = _html(rechnung)
    assert "Kunde Werk 2<br>Werkstr. 5<br>12345 Musterstadt<br>Österreich" in html
    assert "Lagerweg 2" not in html


def test_lieferung_an_sonst_erste_lieferadresse_des_kunden():
    html = _html()
    assert "Muster Lager<br>Lagerweg 2<br>20457 Hamburg" in html
    # Deutschland steht wie bei der Rechnungsanschrift nicht da
    text = _text(html)
    assert "Lieferung an: Muster Lager Lagerweg 2 20457 Hamburg Es gelten" in text


def test_ohne_lieferadresse_keine_zeile():
    """Kein Rueckfall auf die Rechnungsanschrift - die steht oben."""
    kunde = {**KUNDE, "delivery_addresses": []}
    assert "Lieferung an" not in _text(_html(kunde=kunde))


def test_steuerbefreiung_wie_auf_der_gutschrift():
    kunde = {**KUNDE, "is_vat_free": True,
             "billing_address": {"street": "Ring 1", "postal_code": "1010", "city": "Wien",
                                 "country": "Österreich"}}
    rechnung = _rechnung()
    netto, steuer, brutto, gruppen = _summen(rechnung, kunde)
    assert steuer == 0
    text = _text(_html(rechnung, kunde=kunde))
    assert f"{gruppen[0].case.label} 0,00 EUR" in text
    assert gruppen[0].case.exemption_reason in text
    assert "Endbetrag 1.000,00 EUR" in text and "-0,00" not in text


def test_klischee_und_fracht():
    from utils.format import money_de
    from utils.pricing import transport_lines
    rechnung = _rechnung(items=[_position(cliche_costs=40.0)], transport_costs=60.0,
                         transport_provider="Spedition Nord")
    text = _text(_html(rechnung))
    assert "2 1 Klischeekosten pro Farbe zu Seitenfaltenbeutel 40,00 EUR 40,00 EUR" in text
    fracht = transport_lines(60.0, [{"net": 1000.0, "tax_rate": 19}, {"net": 40.0, "tax_rate": 19}])
    assert len(fracht) == 1
    assert f"3 1 {fracht[0]['name']} Spedition Nord 60,00 EUR 60,00 EUR" in text
    netto, steuer, brutto, _g = _summen(rechnung)
    assert f"Nettobetrag {money_de(netto)}" in text and f"Endbetrag {money_de(brutto)}" in text


def test_summen_kommen_aus_utils_tax():
    from utils.format import money_de
    rechnung = _rechnung(items=[_position(), _position(id="p-2", tax_rate=7, total_price=333.33,
                                                       quantity=1000, price_per_1000=333.33)])
    netto, steuer, brutto, gruppen = _summen(rechnung)
    text = _text(_html(rechnung))
    assert f"Nettobetrag {money_de(netto)}" in text
    for gruppe in gruppen:
        assert f"{gruppe.case.label} {money_de(gruppe.tax_amount)}" in text
    assert f"Endbetrag {money_de(brutto)}" in text
    assert 'class="endbetrag"' in _html(rechnung)


def test_endbetrag_fett_mit_doppellinie():
    html = _html()
    assert ".summen .endbetrag td { font-weight: 700;" in html and "3px double" in html


def test_seitenende():
    """Leistungsdatum und Angaben, darunter links die AGB-Saetze und rechts
    daneben die Summen, danach die Bemerkungen."""
    text = _text(_html())
    reihe = ["Das Rechnungsdatum entspricht dem Leistungsdatum.", "Lieferung: frei Haus",
             f"Zahlungsart: {ZAHLUNGSART}", "Foliengewicht:", "Lieferung an:",
             "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
             "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
             "Nettobetrag", "Endbetrag", "Vielen Dank fuer Ihren Auftrag."]
    stellen = [text.index(teil) for teil in reihe]
    assert stellen == sorted(stellen), list(zip(reihe, stellen))


def test_umbruchregeln_in_der_vorlage():
    """Zusammen bleiben nur Summen (bis zum Endbetrag) und AGB-Saetze - eine
    Tabellenzeile `.abschluss`, unteilbar. Leistungsdatum und Angaben duerfen
    sich davon und von der Positionstabelle trennen; je Angaben-Zeile
    unteilbar, das Leistungsdatum bleibt bei der ersten. Bis 2026-10-22 war
    der ganze Schlussblock unteilbar und rutschte geschlossen auf die
    naechste Seite, auch wenn die erste noch ein Viertel frei hatte."""
    html = _html()
    css = html[html.index("<style>"):html.index("</style>")]

    def regel(klasse):
        return css.split(f"{klasse} {{")[1].split("}")[0]

    assert "page-break-inside: avoid" in regel(".abschluss")
    assert "page-break-inside: avoid" in regel(".angaben tr")
    assert "page-break-after: avoid" in regel(".leistung")
    assert "page-break-inside" not in regel(".ende")
    abschluss = html.split('<table class="abschluss">')[1].split('<table class="summen">')[0]
    summen = html.split('<table class="summen">')[1].split("</table>")[0]
    assert "Sämtliche Ware bleibt" in abschluss and "Endbetrag" in summen
    assert "Lieferung an" not in abschluss and "Zahlungsart" not in abschluss


def _seite_von(seiten, teil):
    return next(i for i, s in enumerate(seiten) if teil in re.sub(r"\s+", " ", s))


def test_umbruch_beim_rendern():
    """Gerendert mit wachsender Positionszahl: Summen und AGB stehen immer auf
    derselben Seite; mit einer Position steht alles auf Seite 1; und es gibt
    einen Fall, in dem Leistungsdatum und Angaben noch auf die Seite der
    letzten Position passen, Summen und AGB aber auf die naechste gehen -
    statt dass der ganze Block wandert."""
    pytest.importorskip("weasyprint")
    from services.pdf_service import PDFService
    getrennt = False
    for anzahl in range(1, 9):
        rechnung = _rechnung(items=[_position(id=f"p-{i}", article_name=f"Beutel Nr. {i}")
                                    for i in range(1, anzahl + 1)])
        try:
            seiten = _pdf_text(PDFService().generate_pdf_bytes(_html(rechnung)))
        except (OSError, AttributeError) as exc:
            pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
        letzte = _seite_von(seiten, f"Beutel Nr. {anzahl}")
        leistung = _seite_von(seiten, "Das Rechnungsdatum entspricht")
        netto = _seite_von(seiten, "Nettobetrag")
        endbetrag = _seite_von(seiten, "Endbetrag")
        agb = _seite_von(seiten, "Sämtliche Ware bleibt")
        assert netto == endbetrag == agb, (anzahl, netto, endbetrag, agb)
        if anzahl == 1:
            assert len(seiten) == 1
        if leistung == letzte and netto > letzte:
            getrennt = True
    assert getrennt, "kein Fall, in dem nur Summen und AGB auf die naechste Seite gingen"


def test_interne_notiz_der_automatischen_rechnung_nicht_drucken():
    """Wie `AUTO_NOTIZ` am Lieferschein: der Hinweis "Automatisch erstellt bei
    Warenausgang (Fracht: …)" ist intern; jede andere Notiz bleibt."""
    notiz = "Automatisch erstellt bei Warenausgang (Fracht: FR-2026-00009)"
    intern = _text(_html(_rechnung(notes=notiz), kontext=_kontext(notiz_ist_intern=True)))
    assert "Automatisch erstellt" not in intern and "FR-2026-00009" not in intern
    assert "Endbetrag" in intern
    assert "Vielen Dank fuer Ihren Auftrag." in _text(_html())
    assert "Vielen Dank fuer Ihren Auftrag." in _text(
        _html(kontext=_kontext(notiz_ist_intern=False)))


def test_fusszeile_ist_die_gemeinsame():
    from services.templates import credit_note, invoice, order_confirmation, sales_quote, storno_invoice
    assert callable(invoice.fusszeile)
    for vorlage in (credit_note, order_confirmation, sales_quote, storno_invoice):
        assert "from .invoice import fusszeile" in Path(vorlage.__file__).read_text(encoding="utf-8")
    html = _html()
    fuss = html.split('<div class="fuss">')[1]
    assert "Sparkasse Holstein" in fuss and "Geschäftsführer: Chefin Muster" in fuss


def test_storno_vorlage_unberuehrt():
    """Die Storno-Rechnung bleibt bei ihrer eigenen Vorlage (5.6e)."""
    s = _service()
    storno = _rechnung(is_storno=True, invoice_number="SR-1",
                       items=[_position(quantity=-20000, total_price=-1000.0)])
    assert s.generate_invoice_html(storno, KUNDE) == s.generate_storno_invoice_html(storno, KUNDE)
    assert "STORNO-RECHNUNG" in _text(s.generate_invoice_html(storno, KUNDE))


def test_ohne_kontext_entsteht_die_rechnung():
    text = _text(_service().generate_invoice_html(_rechnung(), KUNDE))
    assert "RECHNUNG" in text and "Endbetrag 1.190,00 EUR" in text
    assert "Bestellmenge" not in text and "Warennummer" not in text
    assert "Zahlungsart: ------------" in text


def test_escaping():
    rechnung = _rechnung(
        invoice_number=f"AR{FETT}", delivery_note_number=f"LS{FETT}", ordered_by=f"Frau{FETT}",
        ordered_date=f"am{FETT}", internal_reference=f"Ref{FETT}", customer_vat_id=f"DE{FETT}",
        delivery_terms=f"frei{FETT}", payment_method_text=f"Zahlung{FETT}",
        foil_weight=f"1 kg{FETT}", notes=f"Notiz{FETT}\nZeile 2",
        delivery_address_name=f"Lager{FETT}", delivery_address_street=f"Str{FETT}",
        delivery_address_city=f"Ort{FETT}", delivery_address_country=f"Land{FETT}",
        transport_costs=10, transport_provider=f"Spedi{FETT}",
        items=[_position(article_name=f"Beutel{FETT}", article_number=f"A{FETT}",
                         material=f"mat{FETT}", print_motif=f"Motiv{FETT}", cliche_costs=10),
               {"id": "p-9", "article_name": "Alt", "quantity": 1, "total_price": 1, "tax_rate": 19,
                "description": f"Alt{FETT}"}],
    )
    kunde = {**KUNDE, "company": f"Kunde{FETT}", "customer_number": f"7{FETT}"}
    kontext = _kontext(zahlungsart=f"Ziel{FETT}")
    kontext["produkte"]["art-1"]["customs_tariff_number"] = f"39{FETT}"
    html = _service().generate_invoice_html(rechnung, kunde, kontext)
    assert FETT not in html
    assert html.count(FETT_ESC) >= 18
    assert f'<div class="artikelnummer">Art.-Nr. A{FETT_ESC}</div>' in html
    assert "Notiz&lt;b&gt;FETT&lt;/b&gt;<br>Zeile 2" in html


# ---------------------------------------------------------------------------
# Teil 2: Kontext und Weg
# ---------------------------------------------------------------------------

def test_rechnungs_html_baut_beide_kontexte():
    rumpf = _rumpf("routes/invoices.py", "rechnungs_html")
    assert "await _rechnungs_kontext(db, invoice)" in rumpf
    assert "await _storno_kontext(db, invoice)" in rumpf
    assert "generate_invoice_html(invoice, customer_data, kontext)" in rumpf


@pytest.mark.parametrize("funktion", ["get_invoice_pdf", "send_invoice_email"])
def test_abruf_und_mail_laden_die_produkteinstellungen_vorher(funktion):
    """Die Beschriftungen (Einstellungen -> Produkt) laedt
    `_prepare_pdf_service` - vor dem HTML, in Abruf und Mailanhang."""
    rumpf = _rumpf("routes/invoices.py", funktion)
    assert rumpf.index("await _prepare_pdf_service(") < rumpf.index("await rechnungs_html(")
    vorbereitung = _rumpf("routes/invoices.py", "_prepare_pdf_service")
    assert "db.product_settings.find_one" in vorbereitung and "set_translation_data(" in vorbereitung


class _Cursor:
    def __init__(self, dokumente):
        self._dokumente = list(dokumente)

    def __aiter__(self):
        self._iter = iter(self._dokumente)
        return self

    async def __anext__(self):
        try:
            return dict(next(self._iter))
        except StopIteration:
            raise StopAsyncIteration


class _Sammlung:
    def __init__(self, dokumente=(), schluessel="id"):
        self.dokumente = list(dokumente)
        self.schluessel = schluessel

    async def find_one(self, filter_, projektion=None):
        feld, wert = next(iter(filter_.items()))
        return next((dict(d) for d in self.dokumente if d.get(feld) == wert), None)

    def find(self, filter_, projektion=None):
        ids = filter_["id"]["$in"]
        return _Cursor(d for d in self.dokumente if d.get("id") in ids)


class _Db:
    def __init__(self, laufzettel=()):
        self.articles = _Sammlung([{"id": "art-1", "customs_tariff_number": "3923 21 00"},
                                   {"id": "art-x", "customs_tariff_number": "fremd"}])
        self.running_sheets = _Sammlung(list(laufzettel))
        self.order_confirmations = _Sammlung([{"id": "ab-1", "items": [
            {"position_number": 1, "article_id": "art-1", "quantity": 25000}]}])
        self.sales_quotes = _Sammlung([])


def test_kontext_mit_attrappe():
    from routes.invoices import _rechnungs_kontext
    rechnung = _rechnung(order_confirmation_id="ab-1", sales_quote_id="ang-1")
    db = _Db([{"id": "lz-1", "quote_id": "ang-1", "neutral_labels": True}])
    kontext = asyncio.run(_rechnungs_kontext(db, rechnung))
    assert kontext["produkte"] == {"art-1": {"id": "art-1", "customs_tariff_number": "3923 21 00"}}
    assert kontext["bestellmengen"] == {"p-1": 25000}
    assert kontext["neutrale_etiketten"] is True
    assert kontext["zahlungsart"] == ZAHLUNGSART


def test_kontext_ohne_laufzettel_und_ohne_vorgang():
    from routes.invoices import _rechnungs_kontext
    kontext = asyncio.run(_rechnungs_kontext(_Db(), _rechnung(payment_terms="net_14")))
    assert kontext["neutrale_etiketten"] is False
    assert kontext["bestellmengen"] == {}
    assert kontext["zahlungsart"] == "14 Tage ohne Abzug"
    assert kontext["notiz_ist_intern"] is False


@pytest.mark.parametrize("notiz,intern", [
    ("Automatisch erstellt bei Warenausgang (Fracht: FR-2026-00009)", True),
    ("Automatisch erstellt bei Warenausgang (Fracht: -)", True),
    ("Vielen Dank fuer Ihren Auftrag.", False),
    ("Hinweis: Automatisch erstellt bei Warenausgang", False),   # nur der Anfang zaehlt
    ("Automatisch erstellt aus Fracht (Spedition)", False),       # die des Lieferscheins
    ("", False), (None, False),
])
def test_kontext_erkennt_die_interne_notiz(notiz, intern):
    from routes.invoices import _rechnungs_kontext
    kontext = asyncio.run(_rechnungs_kontext(_Db(), _rechnung(notes=notiz)))
    assert kontext["notiz_ist_intern"] is intern


def test_notiz_der_automatischen_rechnung_aus_der_konstante():
    """Der Erzeuger schreibt die Notiz mit der Konstante, an der der Kontext
    sie erkennt - zwei Texte koennten auseinanderlaufen."""
    from routes.warehouse import AUTO_RECHNUNGS_NOTIZ
    assert AUTO_RECHNUNGS_NOTIZ == "Automatisch erstellt bei Warenausgang"
    rumpf = _rumpf("routes/warehouse.py", "_auto_create_outgoing_invoice")
    assert '"notes": f"{AUTO_RECHNUNGS_NOTIZ} (Fracht: ' in rumpf
    assert "Automatisch erstellt bei Warenausgang" not in rumpf
    kontext = _rumpf("routes/invoices.py", "_rechnungs_kontext")
    assert "startswith(AUTO_RECHNUNGS_NOTIZ)" in kontext


# ---------------------------------------------------------------------------
# Teil 3: Vorbelegung - Referenz und Foliengewicht
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("laufzettel,erwartet", [
    ({"customer_reference": " Bestellung 4711 "}, "Bestellung 4711"),
    ({"customer_reference": None}, ""),
    ({}, ""),
    (None, ""),
])
def test_referenz_aus_dem_laufzettel(laufzettel, erwartet):
    from routes.helpers.laufzettel import rechnungsangaben
    assert rechnungsangaben(laufzettel, KUNDE)["internal_reference"] == erwartet


@pytest.mark.parametrize("funktion", [
    "prefill_invoice_from_order_confirmation", "prefill_invoice_from_delivery_note",
])
def test_vorbelegungen_nehmen_die_kundenreferenz(funktion):
    # Beide holen die Referenz ueber `rechnungsentwurf.kopfangaben` (seit
    # 2026-12-09) und setzen daneben keine eigene.
    vorbelegung = _rumpf("routes/invoices.py", funktion)
    assert "await kopfangaben(" in vorbelegung
    assert "internal_reference" not in vorbelegung and "project_number" not in vorbelegung
    rumpf = _rumpf("routes/helpers/rechnungsentwurf.py", "kopfangaben")
    assert '"internal_reference": angaben["internal_reference"]' in rumpf
    assert "project_number" not in rumpf.split('"internal_reference"')[1].split("\n")[0]
    assert rumpf.count('"internal_reference":') == 1


def test_automatische_rechnung_nimmt_die_kundenreferenz():
    rumpf = _rumpf("routes/warehouse.py", "_auto_create_outgoing_invoice")
    assert "**rechnungsangaben(" in rumpf
    assert '"internal_reference"' not in rumpf


# ---------------------------------------------------------------------------
# Teil 4: ZUGFeRD und Mehrseitigkeit (WeasyPrint)
# ---------------------------------------------------------------------------

ZUGFERD_FIRMA = {**FIRMA, "tax_number": "133/8150/1234", "iban": "DE02120300000000202051",
                 "bic": "BYLADEM1001"}


def _pdf_text(pdf: bytes) -> list:
    import io
    PyPDF2 = pytest.importorskip("PyPDF2")
    return [seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(pdf)).pages]


def test_zugferd_pdf_mit_der_neuen_vorlage():
    pytest.importorskip("weasyprint")
    from einvoice_generator import create_einvoice_generator
    import io
    PyPDF2 = pytest.importorskip("PyPDF2")
    dokument = _rechnung(skonto_days=14, skonto_percentage=2.0,
                         skonto_deadline="2026-11-05T00:00:00+00:00")
    html = _html(dokument)
    generator = create_einvoice_generator()
    assert generator.validate(dokument, company=ZUGFERD_FIRMA, customer=KUNDE) == []
    try:
        pdf = generator.build_zugferd_pdf_bytes(
            dokument, html, company=ZUGFERD_FIRMA, customer=KUNDE, cliche_multipliers={})
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    leser = PyPDF2.PdfReader(io.BytesIO(pdf))
    text = re.sub(r"\s+", "", " ".join(seite.extract_text() or "" for seite in leser.pages))
    assert "RECHNUNG" in text and "Skontobetrag:23,80EUR" in text
    assert "Kunden-Nr.:5844" in text
    namen = leser.trailer["/Root"]["/Names"]["/EmbeddedFiles"].get_object()["/Names"]
    assert namen[0] == "factur-x.xml"
    xml = namen[1].get_object()["/EF"]["/F"].get_object().get_data().decode("utf-8")
    assert "<ram:TypeCode>380</ram:TypeCode>" in xml
    # PDF/A-3: OutputIntent und genau ein /AF-Eintrag (wie test_zugferd)
    wurzel = leser.trailer["/Root"]
    assert wurzel.get("/OutputIntents") and len(wurzel["/AF"]) == 1


def test_mehrseitig_kopf_und_fuss_auf_jeder_seite():
    pytest.importorskip("weasyprint")
    html = _html(_rechnung(items=[_position(id=f"p-{i}", article_name=f"Beutel Nr. {i}")
                                  for i in range(1, 31)]))
    assert "<thead>" in html
    try:
        from services.pdf_service import PDFService
        pdf = PDFService().generate_pdf_bytes(html)
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    seiten = _pdf_text(pdf)
    assert len(seiten) >= 3, len(seiten)
    for nr, seite in enumerate(seiten, 1):
        flach = re.sub(r"\s+", " ", seite)
        assert "Sparkasse Holstein" in flach, f"Fusszeile fehlt auf Seite {nr}"
        if "Beutel Nr." in flach:
            assert "Artikelbezeichnung" in flach, f"Tabellenkopf fehlt auf Seite {nr}"
    letzte = re.sub(r"\s+", " ", seiten[-1])
    assert "Endbetrag" in letzte and "Beutel Nr. 30" in " ".join(seiten)


# ---------------------------------------------------------------------------
# Teil 5: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")

ZUSATZ = uuid.uuid4().hex[:6]
SEITE = f"seite-test-{ZUSATZ}"
SEITE_LABEL = f"TEST zweiseitig {ZUSATZ}"
REFERENZ = f"TEST Bestellung {ZUSATZ}"
LAUFZETTEL = {"delivery_terms": "TEST frei Haus", "contact_person": "TEST Frau Bestell",
              "customer_reference": REFERENZ, "neutral_labels": True}
MARKE = f"TEST_RECHNUNGSPDF_{ZUSATZ}"


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL nicht gesetzt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_RechnungPDF")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def seite(daten):
    """Druckseiten-Option mit Beschriftung in den Produkteinstellungen,
    danach zurueckgebaut (wie `test_storno_pdf.farbe_mit_faktor`)."""
    import copy
    s = daten.s
    optionen = copy.deepcopy(daten.lesen("/api/product-settings").get("print_sides_options") or [])
    neu = optionen + [{"value": SEITE, "label": SEITE_LABEL, "translations": {}, "is_active": True}]
    r = s.put(f"{BASE_URL}/api/product-settings", json={"print_sides_options": neu}, timeout=30)
    assert r.status_code == 200, r.text
    yield SEITE_LABEL
    s.put(f"{BASE_URL}/api/product-settings", json={"print_sides_options": optionen}, timeout=30)


@pytest.fixture(scope="module")
def vorgang(daten, seite):
    """Angebot -> Bestellung -> AB -> Wareneingang -> Fracht -> Lieferschein,
    mit Laufzettel (neutrale Etiketten, Kundenreferenz), dann eine Rechnung
    aus der Vorbelegung des Lieferscheins (Zahlungsziel net_30, also Skonto)
    und die automatische Rechnung beim Warenausgang."""
    s = daten.s
    lieferant = daten.lieferant()
    produkt = daten.artikel(customs_tariff_number="3923 21 00")
    kunde = daten.kunde(vat_id="DE811203633", payment_terms="net_30")
    positionen = [daten.position(
        produkt, quantity=20000, price_per_1000=50.0, width=300, length=450,
        material="ldpe", material_thickness=50, print_sides=SEITE, color_count="2",
        weight_per_1000=20.18, cliche_costs=40.0, purchase_price_per_1000=30.0,
        supplier_id=lieferant["id"], supplier_name=lieferant["name"])]
    k = daten.lieferkette(kunde=kunde, positionen=positionen, laufzettel=LAUFZETTEL)

    vor_ls = daten.lesen(f"/api/invoices/prefill-from-delivery-note/{k['lieferschein_id']}")
    vor_ab = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{k['ab']['id']}")

    felder = {f: vor_ls.get(f) for f in (
        "customer_id", "delivery_note_number", "order_confirmation_id", "ordered_by",
        "ordered_date", "customer_vat_id", "delivery_terms", "payment_method_text",
        "internal_reference", "order_confirmation_number", "sales_quote_id", "quote_number",
        "order_number", "customer_name", "transport_costs", "transport_provider",
        "payment_terms")}
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", **felder, "notes": f"{MARKE} Rechnungs-PDF",
        "delivery_address_name": "TEST Lager Nord", "delivery_address_street": "Lagerweg 2",
        "delivery_address_city": "20457 Hamburg", "delivery_address_country": "Deutschland",
        "items": [{f: v for f, v in i.items() if f != "price_missing"} for i in vor_ls["items"]],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")

    for status in ("packed", "labeled", "ready", "picked_up"):
        r = s.put(f"{BASE_URL}/api/warehouse/outgoing/update-status", timeout=30,
                  json={"freight_id": k["fracht"]["id"], "new_status": status})
        assert r.status_code == 200, f"{status}: {r.text}"
    r = s.get(f"{BASE_URL}/api/invoices", params={"q": kunde["company"]}, timeout=30)
    auto = next(i for i in r.json() if i.get("freight_id") == k["fracht"]["id"])
    daten.merken(f"/api/invoices/{auto['id']}")
    return {**k, "vor_ls": vor_ls, "vor_ab": vor_ab, "rechnung": rechnung, "auto": auto}


@api
def test_api_vorbelegungen_tragen_die_kundenreferenz(vorgang):
    assert vorgang["vor_ls"]["internal_reference"] == REFERENZ
    assert vorgang["vor_ab"]["internal_reference"] == REFERENZ
    assert vorgang["vor_ab"]["internal_reference"] != vorgang["ab"].get("project_number")


@api
def test_api_automatische_rechnung_traegt_die_kundenreferenz(daten, vorgang):
    auto = daten.lesen(f"/api/invoices/{vorgang['auto']['id']}")
    assert auto["internal_reference"] == REFERENZ


@api
def test_api_automatische_rechnung_ohne_interne_notiz_auf_dem_pdf(daten, vorgang):
    """Die Notiz "Automatisch erstellt bei Warenausgang (Fracht: …)" steht an
    der Rechnung, aber nicht auf ihrem PDF."""
    auto = daten.lesen(f"/api/invoices/{vorgang['auto']['id']}")
    assert auto["notes"].startswith("Automatisch erstellt bei Warenausgang (Fracht: ")
    r = daten.s.get(f"{BASE_URL}/api/invoices/{auto['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    flach = re.sub(r"\s+", "", " ".join(_pdf_text(r.content)))
    assert "RECHNUNG" in flach and re.sub(r"\s+", "", f"Referenz:{REFERENZ}") in flach
    assert "Automatischerstellt" not in flach and "Warenausgang" not in flach
    # ohne vorbelegtes Foliengewicht, gerechnet aus den Positionen
    assert not auto.get("foil_weight")
    assert "Foliengewicht:403,6kgnetto" in flach


@api
def test_api_vorbelegungen_ohne_foliengewicht(daten, vorgang):
    """Beide Vorbelegungen lassen das Foliengewicht leer; die daraus angelegte
    Rechnung traegt keins, ihr PDF zeigt das gerechnete (20,18 kg je 1.000 x
    20.000 Stueck = 403,6 kg, `test_api_rechnungs_pdf`)."""
    assert vorgang["vor_ab"]["foil_weight"] == ""
    assert vorgang["vor_ls"]["foil_weight"] == ""
    assert not daten.lesen(f"/api/invoices/{vorgang['rechnung']['id']}").get("foil_weight")


@api
def test_api_rechnungs_pdf(daten, vorgang):
    from utils.format import money_de
    rechnung = vorgang["rechnung"]
    r = daten.s.get(f"{BASE_URL}/api/invoices/{rechnung['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("inline;")
    text = re.sub(r"\s+", "", " ".join(_pdf_text(r.content)))

    info = daten.lesen(f"/api/invoices/{rechnung['id']}/payment-info")
    assert info["skonto_amount"] > 0
    gelesen = daten.lesen(f"/api/invoices/{rechnung['id']}")
    bestellt_am = datetime.fromisoformat(vorgang["vor_ls"]["ordered_date"][:10]).strftime("%d.%m.%Y")
    kunde = vorgang["kunde"]
    for erwartet in (
            "RECHNUNG", f"Rechnungs-Nr.:{rechnung['invoice_number']}",
            f"Lieferschein-Nr.:{vorgang['vor_ls']['delivery_note_number']}",
            f"Bestelltvon:{LAUFZETTEL['contact_person']}", f"Bestelltam:{bestellt_am}",
            f"Referenz:{REFERENZ}", f"Kunden-Nr.:{kunde['customer_number']}",
            "USt-Nr.:DE811203633",
            SEITE_LABEL, "2 Farben", "neutrale Etiketten",
            "Bestellmenge:20.000Stück", "Liefermenge:20.000Stück",
            "Nettogewicht/1.000 Stk.: 20,18 kg", "Warennummer: 3923 21 00",
            "Klischeekosten pro Farbe zu", "40,00EUR",
            "Lieferung:TEST frei Haus",
            "Zahlungsart:14 Tage 2,0% Skonto, 30 Tage ohne Abzug",
            f"Skontobetrag:{money_de(info['skonto_amount'])}", "nettozahlbarbiszum",
            "Foliengewicht:403,6 kg netto",
            "Lieferung an:TEST Lager Nord Lagerweg 2 20457 Hamburg",
            f"Endbetrag{money_de(gelesen['gross_total'])}"):
        assert re.sub(r"\s+", "", erwartet) in text, erwartet
    assert SEITE not in text and kunde["id"][:8] not in text
    assert "None" not in text and "00:00:00" not in text
    # die Artikelnummer direkt unter dem Produktnamen, vor den Massen
    # (CLAUDE.md 7)
    position = rechnung["items"][0]
    assert position.get("article_number")
    stellen = [text.index(re.sub(r"\s+", "", t)) for t in (
        position["article_name"], f"Art.-Nr. {position['article_number']}", "300 x 450 mm")]
    assert stellen == sorted(stellen), stellen
