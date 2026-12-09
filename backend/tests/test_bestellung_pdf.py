"""Bestell-PDF im Aufbau von Lieferschein, Gutschrift und Storno (CLAUDE.md 5.5g).

Teil 1 prueft `PDFService.generate_purchase_order_html` mit festen Daten - das
HTML entsteht auch ohne Pango. Teil 2 die RPT-Zeile (`utils/rpt`, geteilt mit
der Einkaufsanfrage-Mail), Teil 3 Modelle und Pruefungen, Teil 4 die Wege der
Felder durch Code und Router (Sucher), Teil 5 den Weg durch die API.

Kein `send-email` (CLAUDE.md 5.9).
"""
import asyncio
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from fastapi import HTTPException  # noqa: E402
from pydantic import ValidationError  # noqa: E402

FETT = "<b>FETT</b>"
FETT_ESC = "&lt;b&gt;FETT&lt;/b&gt;"

LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

FIRMA = {
    "company_name": "ENOL Folien", "legal_form": "GmbH", "street": "Rapsacker 13",
    "postal_code": "23556", "city": "Lübeck", "phone": "0451 8805230",
    "email": "info@enol.example", "managing_director": "Chefin Muster",
    "fax": "0451 8805231", "website": "www.enol.example",
    "commercial_register": "Amtsgericht Lübeck", "commercial_register_number": "HRB 1234",
    "iban": "DE00 1234", "bic": "NOLADE21LBK", "bank_name": "Sparkasse", "vat_id": "DE814544356",
    "logo_data": LOGO,
}

LIEFERANT = {
    "id": "l-as", "name": "AS Plastik Ambalaj", "language": "tr", "is_vat_free": True,
    "customer_number_at_supplier": "7051",
    "supplier_address": {"street": "Yassiören Mah. Mediha Sok.", "postal_code": "34277",
                         "city": "Arnavutköy - Istanbul", "country": "Türkei"},
    "contacts": [{"first_name": "Ayşe", "last_name": "Demir", "is_primary": True,
                  "email": "ayse@as.example"}],
}


def _service(multiplikatoren=None):
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data({"material_types": [
        {"value": "ldpe", "label": "LDPE", "translations": {"en": "LDPE", "tr": "AYPE"}}]}, [])
    s.set_templates_data({})
    s.set_cliche_multipliers(multiplikatoren or {})
    return s


def _position(**felder):
    pos = {
        "id": "bp-1", "position_number": 1, "article_id": "art-1",
        "article_name": "Faltenbeutel", "variant_number": "KB200250",
        "quantity": 50000, "purchase_price_per_1000": 13.7, "total_price": 685.0,
        "width": 200, "length": 250, "material": "ldpe", "material_thickness": 40,
        "notes": "Fakat baskıda\ndeğişiklik olacak",
        "rpt_infos": [
            {"order_number": "18270", "date": "2024-03-06T00:00:00", "quantity": 50000,
             "price_per_1000": 13.2, "supplier_id": "l-as"},
            {"order_number": "OHNE-LIEF", "quantity": 1000},
            {"order_number": "FREMD-99", "supplier_id": "l-anders", "price_per_1000": 9.9},
        ],
    }
    pos.update(felder)
    return pos


def _bestellung(**felder):
    best = {
        "id": "b-1", "order_number": "BEST-2026-00042", "project_number": "PRJ-2026-00017",
        "supplier_id": "l-as", "created_at": datetime(2026, 10, 21, 9, tzinfo=timezone.utc),
        "shipping_date": datetime(2026, 11, 23, tzinfo=timezone.utc),
        "delivery_date": datetime(2026, 12, 4, tzinfo=timezone.utc),
        "delivery_method": "DAP Lübeck", "payment_terms": "30 days after",
        "notes": "Bitte\nsauber verpacken", "items": [_position()], "total_amount": 685.0,
    }
    best.update(felder)
    return best


def _text(html: str) -> str:
    """Sichtbarer Text des Belegs, Leerraum zusammengefasst."""
    rumpf = html.split("<body>", 1)[-1]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", rumpf)).strip()


def _kasten(html: str, nr: int) -> str:
    return _text(html.split('<td class="kasten">')[nr].split("</td></tr></table>")[0] + "</table>")


# ---------------------------------------------------------------------------
# Teil 1: das HTML
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache,titel,kunden_nr,netto,mwst,steuerfrei", [
    ("de", "BESTELLUNG", "Unsere Kundennummer", "Nettobetrag", "MwSt. (0%)", "steuerfrei"),
    ("en", "PURCHASE ORDER", "Our customer no.", "Net amount", "VAT (0%)", "VAT exempt"),
    ("tr", "SİPARİŞ", "Müşteri No", "Net tutar", "KDV (%0)", "KDV'den muaf"),
])
def test_beschriftungen_je_sprache(sprache, titel, kunden_nr, netto, mwst, steuerfrei):
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language=sprache)
    text = _text(html)
    assert f"<h1>{titel}</h1>" in html
    assert f'lang="{sprache}"' in html
    for erwartet in (kunden_nr, netto, steuerfrei):
        assert erwartet.replace("'", "&#x27;") in html or erwartet in text, erwartet
    assert mwst in text


def test_kopf_mit_drei_kaesten():
    """Seit 2026-10-25 stehen Bestell-Nr. und Datum nur noch im Kopfblock
    neben der Anschrift (`test_kopfblock.py`); die drei Kaesten tragen
    Kunde/Projekt, Termine und Konditionen."""
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de")
    assert html.count('<td class="kasten">') == 3
    assert '<table class="kaesten">' in html
    assert _kasten(html, 1) == "Unsere Kundennummer : 7051 Projekt-Nr. : PRJ-2026-00017"
    assert _kasten(html, 2) == "Liefertermin : 04.12.2026 Versanddatum : 23.11.2026"
    assert _kasten(html, 3) == "Lieferart : DAP Lübeck Zahlungsfrist : 30 days after"


def test_leere_angaben_lassen_die_zeile_stehen():
    lieferant = {**LIEFERANT, "customer_number_at_supplier": None}
    html = _service().generate_purchase_order_html(
        _bestellung(project_number=None, shipping_date=None), lieferant, language="de")
    assert _kasten(html, 1) == "Unsere Kundennummer : Projekt-Nr. :"
    assert _kasten(html, 2) == "Liefertermin : 04.12.2026 Versanddatum :"
    assert html.split('<td class="kasten">')[1].count('<td class="kw"></td>') == 2
    assert html.split('<td class="kasten">')[2].count('<td class="kw"></td>') == 1


def test_vorgaben_wie_bisher_in_der_sprache():
    html = _service().generate_purchase_order_html(
        _bestellung(delivery_date=None, delivery_method=None, payment_terms=None),
        LIEFERANT, language="tr")
    assert "Anlaşmaya bağlı" in _kasten(html, 2)
    kasten = _kasten(html, 3)
    assert "Standart" in kasten and "30 gün net" in kasten


def test_zahlungsfrist_als_zahl_in_der_sprache():
    html = _service().generate_purchase_order_html(_bestellung(payment_terms=45), LIEFERANT, language="en")
    assert "45 days net" in _kasten(html, 3)


def test_lieferant_mit_land_und_ansprechpartner():
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="tr")
    # Die Anschrift steht im Fenster des Briefumschlags (`templates/brief`).
    empfaenger = html.split('<td class="empfaenger"><div class="fenster">')[1].split("</div>")[0]
    assert empfaenger == ("AS Plastik Ambalaj<br>Yassiören Mah. Mediha Sok.<br>"
                          "34277 Arnavutköy - Istanbul<br>Türkei<br>İlgili kişi: Ayşe Demir")
    # Absenderzeile wie Lieferschein und Gutschrift
    assert '<span class="firma">ENOL Folien /</span> Rapsacker 13 • 23556 Lübeck' in html


@pytest.mark.parametrize("kontakte,email_orders,erwartet", [
    ([{"first_name": "A", "last_name": "Eins"}, {"first_name": "B", "last_name": "Zwei", "is_primary": True}],
     None, "B Zwei"),
    ([{"first_name": "A", "last_name": "Eins", "email": "x@l.de"},
      {"first_name": "B", "last_name": "Zwei", "email": "bestellung@l.de"}], "Bestellung@l.de", "B Zwei"),
    ([{"first_name": "A", "last_name": "Eins"}], None, "A Eins"),
    ([{"first_name": "A", "last_name": "Eins"}, {"first_name": "B", "last_name": "Zwei"}], None, None),
    ([], None, None),
])
def test_ansprechpartner_wird_nicht_geraten(kontakte, email_orders, erwartet):
    from services.pdf_service import PDFService
    kontakt = PDFService._ansprechpartner({"contacts": kontakte, "email_orders": email_orders})
    name = f"{kontakt['first_name']} {kontakt['last_name']}" if kontakt else None
    assert name == erwartet


def test_position_mit_spezifikation_rpt_und_notiz_in_dieser_reihenfolge():
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de")
    zeile = html.split("<tbody>")[1].split("</tr>")[0]
    text = _text("<body>" + zeile)
    assert text.startswith("1 50.000 Faltenbeutel Art.-Nr. KB200250 200 x 250 mm LDPE 40 µ")
    assert text.index("200 x 250 mm") < text.index("RPT:") < text.index("Fakat baskıda")
    assert "RPT: 18270 – 06.03.2024 – 50.000 – 13,20 €/1000" in text
    assert "13,70 €" in text and "685,00 €" in text
    # Umbruch der Notiz als <br>
    assert "Fakat baskıda<br>değişiklik olacak" in zeile


@pytest.mark.parametrize("sprache,vorsatz", [
    ("de", "Art.-Nr."), ("en", "Item No."), ("tr", "Ürün No"),
])
def test_artikelnummer_unter_dem_namen(sprache, vorsatz):
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer (`variant_number`) steht als eigene Zeile direkt unter dem
    Produktnamen - fett, kleiner, dunkelgrau, mit Vorsatz in der Sprache des
    Lieferanten (`templates/artikelnummer`). Vorher hiess die Spalte auf
    Englisch "Art. No." und auf Tuerkisch "Art.-No."."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language=sprache)
    thead = html[html.index("<thead>"):html.index("</thead>")]
    assert thead.count("</th>") == 5 and 'style="width: 55%;"' in thead
    for alt in ("Art.-Nr.", "Art. No.", "Art.-No.", "Item No.", "Ürün No"):
        assert alt not in thead
    assert '<tfoot><tr><td colspan="5"></td></tr></tfoot>' in html
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Faltenbeutel</div>'
            f'<div class="artikelnummer">{vorsatz} KB200250</div><div>200 x 250 mm</div>') in html
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    zeile = html.split("<tbody>")[1].split("</tr>")[0]
    assert zeile.count("<td") == 5


def test_ohne_artikelnummer_keine_zeile():
    """Ohne `variant_number` keine Zeile; die Klischeezeile traegt nie eine."""
    bestellung = _bestellung(items=[_position(variant_number=None, cliche_costs=15.0,
                                              color_count="2")])
    html = _service({"2": 2}).generate_purchase_order_html(bestellung, LIEFERANT, language="de")
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
    assert "Faltenbeutel" in html.split("<tbody>")[1].split("</tr>")[1]


def test_artikelnummer_im_pdf_text_unter_dem_namen():
    """Im gerenderten PDF (PyPDF2): Name, Nummer, Spezifikation."""
    pytest.importorskip("weasyprint")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    s = _service()
    try:
        pdf = s.generate_pdf_bytes(s.generate_purchase_order_html(_bestellung(), LIEFERANT,
                                                                  language="tr"))
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    text = " ".join(t.extract_text() or "" for t in PyPDF2.PdfReader(io.BytesIO(pdf)).pages)
    text = re.sub(r"\s+", " ", text)
    stellen = [text.index(t) for t in ("Faltenbeutel", "Ürün No KB200250", "200 x 250 mm")]
    assert stellen == sorted(stellen), text[:600]


def test_rpt_nur_des_bestellten_lieferanten_und_ohne_lieferant():
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de")
    assert "RPT: OHNE-LIEF – 1.000" in _text(html)
    assert "FREMD-99" not in html
    assert html.count("RPT:") == 2


def test_rpt_beschriftung_bleibt_in_allen_sprachen():
    for sprache in ("en", "tr"):
        html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language=sprache)
        assert "RPT: 18270" in _text(html)
    en = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="en")
    assert "13.20 €/1000" in _text(en)   # Betrag in der Belegsprache


def test_rpt_aus_dem_kontext_fuer_altbestand():
    bestellung = _bestellung(items=[_position(rpt_infos=[])])
    kontext = {"rpt": {0: [{"order_number": "ALT-7", "supplier_id": "l-as"},
                           {"order_number": "ALT-FREMD", "supplier_id": "x"}]}}
    html = _service().generate_purchase_order_html(bestellung, LIEFERANT, language="de",
                                                   kontext=kontext)
    assert "RPT: ALT-7" in _text(html) and "ALT-FREMD" not in html
    # Eigene Angaben gehen vor - der Kontext ergaenzt nur.
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de",
                                                   kontext=kontext)
    assert "ALT-7" not in html


def test_ohne_rpt_und_ohne_notiz_keine_leerzeilen():
    bestellung = _bestellung(items=[_position(rpt_infos=[], notes="  ")])
    html = _service().generate_purchase_order_html(bestellung, LIEFERANT, language="de")
    assert "RPT" not in _text(html)
    assert 'class="abstand"' not in html


def test_klischeezeile_mit_faktor():
    bestellung = _bestellung(items=[_position(cliche_costs=15.0, color_count="2")], total_amount=715.0)
    html = _service({"2": 2}).generate_purchase_order_html(bestellung, LIEFERANT, language="tr")
    zeilen = html.split("<tbody>")[1].split("</tbody>")[0].split("</tr>")
    klischee = _text("<body>" + zeilen[1])
    assert klischee == "2 2 Klişe maliyeti Faltenbeutel 15,00 € 30,00 €"


def test_summen_wie_total_amount_und_19_prozent():
    from utils.pricing import bestellsumme
    lieferant = {**LIEFERANT, "is_vat_free": False}
    items = [_position(cliche_costs=15.0, color_count="2"), _position(id="bp-2", total_price=100.0)]
    html = _service({"2": 2}).generate_purchase_order_html(
        _bestellung(items=items), lieferant, language="de")
    text = _text(html)
    assert bestellsumme(items, {"2": 2}) == 815.0   # wie total_amount der Erzeuger
    assert "Nettobetrag 815,00 €" in text
    assert "MwSt. (19%) 154,85 €" in text
    assert "Gesamtbetrag 969,85 €" in text
    assert "steuerfrei" not in text


def test_steuerfrei_null_prozent():
    text = _text(_service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de"))
    assert "MwSt. (0%) 0,00 € steuerfrei Gesamtbetrag 685,00 €" in text


def test_bemerkungen_mit_laufzettel_hinweisen_davor():
    html = _service().generate_purchase_order_html(
        _bestellung(), LIEFERANT, language="tr", laufzettel_hinweise=["Nötr etiket kullanın."])
    block = html.split('<div class="bemerkungen">')[1].split("</div></div>")[0]
    assert "Notlar:" in block
    assert block.index("Nötr etiket kullanın.") < block.index("Bitte<br>sauber verpacken")


def test_mehrseitig_wie_die_gutschrift():
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de")
    assert "position: running(kopf)" in html and "element(kopf)" in html
    assert "position: running(fuss)" in html and "element(fuss)" in html
    assert "<thead>" in html
    assert LOGO in html


def _fuss(html: str) -> str:
    """Der Inhalt des Running Elements ``fuss`` (bis zum Ende seiner Tabelle)."""
    return html.split('<div class="fuss">')[1].split("</table>")[0] + "</table>"


@pytest.mark.parametrize("sprache, zeilen", [
    ("de", ["Tel.: 0451 8805230", "Fax: 0451 8805231", "Web: www.enol.example",
            "Email: info@enol.example", "Geschäftsführer: Chefin Muster",
            "Handelsregister: Amtsgericht Lübeck HRB 1234", "USt-ID-Nr: DE814544356"]),
    ("en", ["Phone: 0451 8805230", "Fax: 0451 8805231", "Web: www.enol.example",
            "Email: info@enol.example", "Managing Director: Chefin Muster",
            "Commercial register: Amtsgericht Lübeck HRB 1234", "VAT ID: DE814544356"]),
    ("tr", ["Tel.: 0451 8805230", "Faks: 0451 8805231", "Web: www.enol.example",
            "E-posta: info@enol.example", "Genel Müdür: Chefin Muster",
            "Ticaret sicili: Amtsgericht Lübeck HRB 1234", "KDV No: DE814544356"]),
])
def test_fusszeile_dreispaltig_wie_die_rechnung_in_der_sprache(sprache, zeilen):
    """Die Fusszeile der Rechnung (`invoice.fusszeile`), Beschriftungen in der
    Sprache des Lieferanten (CLAUDE.md 5.5g)."""
    from services.templates.invoice import fusszeile
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language=sprache)
    fuss = _fuss(html)
    assert fuss.count("<td ") == 3
    for zeile in zeilen:
        assert f"<div>{zeile}</div>" in fuss, (sprache, zeile)
    assert "<div><strong>Sparkasse</strong></div>" in fuss
    assert "<div>IBAN: DE00 1234</div>" in fuss and "<div>BIC/Swift: NOLADE21LBK</div>" in fuss
    # Spalte 1 Firma/Kontakt, 2 Bank, 3 Geschaeftsfuehrer/Register/USt-ID
    spalten = fuss.split("<td ")[1:]
    assert "ENOL Folien" in spalten[0] and zeilen[0] in spalten[0]
    assert "IBAN" in spalten[1] and zeilen[4] in spalten[2]
    # genau dieselbe Fusszeile wie die Rechnung, nur in der Sprache
    cd = _service()._extract_company_display("#86154B")
    erwartet = fusszeile(
        company_name=cd["company_name"], company_street=cd["company_street"],
        company_plz_city=cd["company_plz_city"], company_phone=cd["company_phone"],
        company_fax=cd["company_fax"], company_email=cd["company_email"],
        company_info=_service().company_info, primary="#86154B", sprache=sprache)
    assert erwartet.strip() in html


def test_fusszeile_als_running_element_mit_platz_wie_die_rechnung():
    html = _service().generate_purchase_order_html(_bestellung(), LIEFERANT, language="de")
    assert "@bottom-left { content: element(fuss); vertical-align: top; width: 100%; }" in html
    # Linker Rand 25 mm seit dem Briefaufbau nach DIN 5008 (2026-12-09).
    assert "margin: 36mm 15mm 36mm 25mm;" in html
    assert ".fuss { position: running(fuss); width: 100%; padding-top: 8px;" in html
    assert "text-align: center" not in html.split(".fuss {")[1].split("}")[0]


def test_fusszeile_ohne_alte_schluessel():
    """Die Bestellung hat keine eigene Fusszeile mehr: weder Funktion noch
    Beschriftungen in ``LANG``."""
    from services.templates import purchase_order
    assert purchase_order.fusszeile.__module__ == "services.templates.invoice"
    for t in purchase_order.LANG.values():
        assert not {"director", "tel", "vat_id"} & set(t)


@pytest.mark.parametrize("sprache, bezeichnung", [
    ("de", "Geschäftsführer"), ("en", "Managing Director"), ("tr", "Genel Müdür")])
def test_mehrseitig_fuss_und_logo_auf_jeder_seite(sprache, bezeichnung):
    pytest.importorskip("weasyprint")
    import io
    import PyPDF2
    items = [_position(id=f"bp-{i}", position_number=i, article_name=f"Beutel Nr. {i}")
             for i in range(1, 31)]
    html = _service().generate_purchase_order_html(
        _bestellung(items=items, total_amount=685.0 * 30), LIEFERANT, language=sprache)
    try:
        pdf = _service().generate_pdf_bytes(html)
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    seiten = [re.sub(r"\s+", " ", s.extract_text() or "")
              for s in PyPDF2.PdfReader(io.BytesIO(pdf)).pages]
    assert len(seiten) >= 3, len(seiten)
    for nr, seite in enumerate(seiten, 1):
        assert f"{bezeichnung}: Chefin Muster" in seite, f"Fusszeile fehlt auf Seite {nr}"
        assert "IBAN: DE00 1234" in seite, f"Bank fehlt auf Seite {nr}"
    assert "Beutel Nr. 30" in " ".join(seiten)


def test_escaping():
    lieferant = {**LIEFERANT, "name": f"Lief{FETT}", "customer_number_at_supplier": f"K{FETT}",
                 "contacts": [{"first_name": f"Vor{FETT}", "last_name": "N", "is_primary": True}]}
    pos = _position(article_name=f"Beutel{FETT}", variant_number=f"A{FETT}",
                    notes=f"Notiz{FETT}\nZeile",
                    rpt_infos=[{"order_number": f"R{FETT}", "supplier_id": "l-as"}])
    html = _service().generate_purchase_order_html(
        _bestellung(items=[pos], order_number=f"BEST{FETT}", project_number=f"P{FETT}",
                    notes=f"Bem{FETT}"),
        lieferant, language="de", laufzettel_hinweise=[f"Hinweis{FETT}"])
    assert FETT not in html
    for roh in ("Lief", "K", "Vor", "Beutel", "A", "Notiz", "R", "BEST", "P", "Bem", "Hinweis"):
        assert f"{roh}{FETT_ESC}" in html, roh
    assert f'<div class="artikelnummer">Art.-Nr. A{FETT_ESC}</div>' in html


def test_kein_hinweis_auf_kopie_oder_endkunden():
    """Interne Herkunft und der Endkunde gehoeren nicht zum Lieferanten."""
    html = _service().generate_purchase_order_html(
        _bestellung(customer_name="Geheim GmbH", copied_from_quote_number="ANG-ALT-1",
                    internal_notes="nur intern"), LIEFERANT, language="de")
    for intern in ("Geheim GmbH", "ANG-ALT-1", "nur intern"):
        assert intern not in html


# ---------------------------------------------------------------------------
# Teil 2: die RPT-Zeile, gemeinsam mit der Einkaufsanfrage-Mail
# ---------------------------------------------------------------------------

def test_rpt_teile_und_filter():
    from utils.rpt import rpt_fuer_lieferant, rpt_teile
    rpt = {"order_number": "R-1", "date": datetime(2026, 3, 6), "quantity": 20000,
           "price_per_1000": 30}
    assert rpt_teile(rpt, lambda p: f"[{p}]") == ["R-1", "06.03.2026", "20.000", "[30]"]
    assert rpt_teile({"sales_price_per_1000": 5}, str) == ["5"]
    assert rpt_teile({"date": "kein Datum"}, str) == ["kein Datum"]
    assert rpt_teile({}, str) == []
    angaben = [{"supplier_id": "a"}, {"supplier_id": "b"}, {}, {"supplier_id": ""}, "kaputt"]
    assert rpt_fuer_lieferant(angaben, "a") == [{"supplier_id": "a"}, {}, {"supplier_id": ""}]
    assert rpt_fuer_lieferant(None, "a") == []


def test_mailzeile_unveraendert():
    """Die Einkaufsanfrage-Mail schreibt wie bisher - der Helfer liefert nur
    die Teile (test_purchase_inquiry_email prueft dasselbe ueber die API)."""
    from services.email_service import EmailService, _rpt_zeile_mail
    rpt = {"order_number": "RPT-A-0001", "date": "2026-03-06T00:00:00", "quantity": 20000,
           "price_per_1000": 30, "supplier_id": "s1"}
    assert _rpt_zeile_mail(rpt) == "RPT-A-0001 – 06.03.2026 – 20.000 – 30.00 €/1000"
    zeile = EmailService()._build_rpt_line(
        {"rpt_infos": [rpt, {"order_number": f"X{FETT}", "supplier_id": "s2"}]},
        filter_supplier_id="s2")
    assert zeile == f"X{FETT_ESC}"


# ---------------------------------------------------------------------------
# Teil 3: Modelle und Pruefungen
# ---------------------------------------------------------------------------

def test_kundennummer_beim_lieferanten_im_modell():
    from models.supplier import Supplier, SupplierCreate
    assert SupplierCreate(name="L", customer_number_at_supplier="  7051 ").customer_number_at_supplier == "7051"
    assert SupplierCreate(name="L", customer_number_at_supplier="").customer_number_at_supplier is None
    assert SupplierCreate(name="L", customer_number_at_supplier=7051).customer_number_at_supplier == "7051"
    assert SupplierCreate(name="L", customer_number_at_supplier="x" * 40).customer_number_at_supplier == "x" * 40
    for falsch in ("x" * 41, True, ["7051"]):
        with pytest.raises(ValidationError):
            SupplierCreate(name="L", customer_number_at_supplier=falsch)
    # Das Lesemodell prueft nicht (Altbestand bleibt lesbar).
    assert Supplier(supplier_number="L-1", name="L",
                    customer_number_at_supplier="x" * 50).customer_number_at_supplier == "x" * 50


def test_positionsnotiz_im_modell():
    from models.sales import InquiryItem, QuoteItem, SalesQuoteItemCreate, positionsnotiz
    assert positionsnotiz("  Text\nzwei  ") == "Text\nzwei"
    assert positionsnotiz("   ") is None and positionsnotiz(None) is None
    for falsch in ("x" * 2001, 5):
        with pytest.raises(ValueError):
            positionsnotiz(falsch)
    basis = {"position_number": 1, "article_id": "a", "article_name": "B"}
    assert SalesQuoteItemCreate(**basis, notes=" n ").notes == "n"
    assert InquiryItem(**basis, notes=" n ").notes == "n"
    with pytest.raises(ValidationError):
        SalesQuoteItemCreate(**basis, notes="x" * 2001)
    # Lesemodell: ohne Pruefung, mit RPT-Angaben
    item = QuoteItem(**basis, quantity=1, unit_price=0, total_price=0, notes="x" * 3000,
                     rpt_infos=[{"order_number": "R", "date": "2026-03-06T00:00:00"}])
    assert len(item.notes) == 3000 and item.rpt_infos[0].order_number == "R"
    assert QuoteItem(**basis, quantity=1, unit_price=0, total_price=0).rpt_infos == []


def test_positionsnotizen_pruefen():
    from routes.helpers import positionsnotizen_pruefen
    lang = "x" * 2500
    bestand = [{"id": "p1", "notes": lang}]
    items = [{"id": "p1", "notes": lang}, {"id": "p2", "notes": "  neu  "}, {"id": "p3"}]
    positionsnotizen_pruefen(items, bestand)
    assert items[0]["notes"] == lang       # unveraendert mitgeschickt: bleibt
    assert items[1]["notes"] == "neu" and "notes" not in items[2]
    with pytest.raises(HTTPException) as fehler:
        positionsnotizen_pruefen([{"id": "p1", "notes": lang + "y"}], bestand)
    assert fehler.value.status_code == 422
    assert fehler.value.detail[0]["loc"] == ["items", 0, "notes"]


def test_build_quote_item_uebernimmt_notiz_und_rpt():
    from routes.sales import build_quote_item
    src = {"position_number": 3, "article_id": "a", "article_name": "B", "quantity": 1000,
           "price_per_1000": 10, "notes": "Notiz", "rpt_infos": [{"order_number": "R-1"}]}
    item = asyncio.run(build_quote_item(None, src))
    assert item["notes"] == "Notiz" and item["rpt_infos"] == [{"order_number": "R-1"}]
    leer = asyncio.run(build_quote_item(None, {"article_id": "a", "article_name": "B"}))
    assert leer["rpt_infos"] == [] and leer["notes"] is None


def test_anfrageposition_wird_nicht_geraten():
    from routes.purchase import _anfrageposition
    anfrage = [{"position_number": 1, "article_id": "a"}, {"position_number": 2, "article_id": "b"},
               {"position_number": 3, "article_id": "b"}]
    assert _anfrageposition({"quote_position_number": 2, "position_number": 1, "article_id": "b"},
                            anfrage) is anfrage[1]
    assert _anfrageposition({"position_number": 1, "article_id": "a"}, anfrage) is anfrage[0]
    # Nummer passt, Produkt nicht -> ueber das Produkt, eindeutig
    assert _anfrageposition({"position_number": 2, "article_id": "a"}, anfrage) is anfrage[0]
    # Nummer passt nicht, Produkt mehrdeutig -> keine
    assert _anfrageposition({"position_number": 9, "article_id": "b"}, anfrage) is None


class _Sammlung:
    def __init__(self, docs):
        self.docs = docs

    async def find_one(self, filter_, projektion=None):
        return next((d for d in self.docs if all(d.get(k) == v for k, v in filter_.items())), None)


class _Db:
    def __init__(self, **sammlungen):
        for name, docs in sammlungen.items():
            setattr(self, name, _Sammlung(docs))


def test_rpt_aus_der_anfrage_ueber_angebot_und_einkaufsanfrage():
    from routes.purchase import _rpt_aus_der_anfrage
    rpt = [{"order_number": "ALT-1"}]
    db = _Db(
        sales_quotes=[{"id": "q1", "inquiry_id": "si1"}, {"id": "q2", "purchase_inquiry_id": "ea1"}],
        purchase_inquiries=[{"id": "ea1", "sales_inquiry_id": "si1"}],
        sales_inquiries=[{"id": "si1", "items": [{"position_number": 1, "article_id": "a",
                                                   "rpt_infos": rpt}]}],
    )
    bestellung = {"sales_quote_id": "q1", "items": [
        {"position_number": 1, "article_id": "a"},
        {"position_number": 1, "article_id": "a", "rpt_infos": [{"order_number": "EIGEN"}]},
        {"position_number": 1, "article_id": "a", "source_order_number": "BEST-X"},
    ]}
    assert asyncio.run(_rpt_aus_der_anfrage(db, bestellung)) == {0: rpt}
    ueber_ea = {"sales_quote_id": "q2", "items": [{"position_number": 1, "article_id": "a"}]}
    assert asyncio.run(_rpt_aus_der_anfrage(db, ueber_ea)) == {0: rpt}
    lager = {"purchase_inquiry_id": "ea1", "items": [{"position_number": 1, "article_id": "a"}]}
    assert asyncio.run(_rpt_aus_der_anfrage(db, lager)) == {0: rpt}
    assert asyncio.run(_rpt_aus_der_anfrage(db, {"items": [{"article_id": "a"}]})) == {}


# ---------------------------------------------------------------------------
# Teil 4: Sucher
# ---------------------------------------------------------------------------

def _funktion(quelle: str, name: str) -> str:
    start = quelle.index(f"def {name}(")
    ende = quelle.find("\n@router", start)
    ende2 = quelle.find("\nasync def ", start + 10)
    ende = min(e for e in (ende, ende2, len(quelle)) if e > 0)
    return quelle[start:ende]


def test_abruf_und_mailanhang_bauen_dasselbe_pdf():
    quelle = (BACKEND / "routes" / "purchase.py").read_text(encoding="utf-8")
    assert quelle.count("generate_purchase_order_html(") == 1
    assert "generate_purchase_order_html(" in _funktion(quelle, "bestell_pdf_html")
    assert "language=sprache" in _funktion(quelle, "bestell_pdf_html")
    for name in ("get_purchase_order_pdf", "send_purchase_order_email"):
        assert "await bestell_pdf_html(db, order)" in _funktion(quelle, name), name
    # Die Mailsprache gilt nur fuer den Mailtext.
    mail = _funktion(quelle, "send_purchase_order_email")
    assert "language=language" not in mail.split("render_purchase_order_email")[1]


def test_rpt_und_notiz_nur_auf_dem_bestell_pdf():
    """RPT ist Einkaufswissen: weder AB noch Rechnung, Lieferschein oder
    Angebot drucken die Felder der Position."""
    from services.pdf_service import PDFService
    s = _service()
    pos = _position(notes="GEHEIM-NOTIZ", rpt_infos=[{"order_number": "RPT-GEHEIM"}],
                    price_per_1000=20.0, unit_price=0.02, total_price=1000.0)
    kunde = {"company": "Kunde", "billing_address": {"street": "S", "postal_code": "1", "city": "C",
                                                     "country": "DE"}}
    for html in (
        s.generate_order_confirmation_html({"confirmation_number": "AB-1", "items": [pos]}, kunde),
        s.generate_sales_quote_html({"quote_number": "ANG-1", "items": [pos]}, kunde),
        s.generate_invoice_html({"invoice_number": "AR-1", "items": [pos]}, kunde),
    ):
        assert "GEHEIM-NOTIZ" not in html and "RPT-GEHEIM" not in html
    assert PDFService is not None


def test_auskunft_des_lieferanten_ohne_rpt():
    """Die RPT-Angaben nennen auch fruehere Bestellungen bei anderen
    Lieferanten - samt deren Namen (CLAUDE.md 5.12)."""
    from routes.helpers.auskunft import INTERN_IM_LIEFERANTENEXPORT, LIEFERANT as TABELLE
    assert "rpt_infos" in INTERN_IM_LIEFERANTENEXPORT
    stamm = next(f for f in TABELLE if f.sammlung == "suppliers")
    assert not stamm.nur   # der ganze Stammsatz, also auch die Kundennummer


def test_pseudonym_laesst_die_kundennummer_stehen():
    from routes.helpers.loeschen import lieferant_pseudonym
    assert "customer_number_at_supplier" not in lieferant_pseudonym({})


def test_oberflaeche():
    frontend = BACKEND.parent / "frontend" / "src" / "components"
    lieferant = (frontend / "SupplierDetailPage.js").read_text(encoding="utf-8")
    assert "customer_number_at_supplier" in lieferant and "maxLength={40}" in lieferant
    karte = (frontend / "purchase" / "purchase-order-detail" / "OrderItemCard.js").read_text(encoding="utf-8")
    assert "updateItem(index, 'notes'" in karte and "Notiz für den Lieferanten" in karte
    angebot = (frontend / "sales" / "SalesQuoteDetailPage.js").read_text(encoding="utf-8")
    assert "lieferantenNotiz" in angebot
    ab = (frontend / "sales" / "OrderConfirmationDetailPage.js").read_text(encoding="utf-8")
    assert "lieferantenNotiz" not in ab


# ---------------------------------------------------------------------------
# Teil 5: Weg durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")
TIMEOUT = 60


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_BestellPDF")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def vorgang(daten):
    s = daten.s
    lieferant = daten.lieferant(
        language="tr", is_vat_free=True, customer_number_at_supplier=" 7051 ",
        supplier_address={"address_type": "supplier", "street": "Yassiören Mah.",
                          "postal_code": "34277", "city": "Istanbul", "country": "Türkei"},
        contacts=[{"first_name": "Ayse", "last_name": "Demir", "function": "sales_rep",
                   "is_primary": True}])
    fremd = daten.lieferant()
    kunde = daten.kunde()
    produkt = daten.artikel()
    marke = uuid.uuid4().hex[:6].upper()
    position = daten.position(
        produkt, supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        notes=f"Notiz-{marke}\nZweite Zeile",
        rpt_infos=[
            {"order_number": f"RPTEIGEN{marke}", "date": "2024-03-06T00:00:00", "quantity": 50000,
             "price_per_1000": 13.2, "supplier_id": lieferant["id"]},
            {"order_number": f"RPTOHNE{marke}", "quantity": 1000},
            {"order_number": f"RPTFREMD{marke}", "supplier_id": fremd["id"], "price_per_1000": 9},
        ])
    anfrage = daten.verkaufsanfrage(kunde=kunde, positionen=[position])
    r = s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-quote", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    angebot_id = r.json()["quote_id"]
    daten.merken(f"/api/sales-quotes/{angebot_id}")
    angebot = daten.lesen(f"/api/sales-quotes/{angebot_id}")
    angebot["items"][0]["purchase_price_per_1000"] = 80.0
    r = s.put(f"{BASE_URL}/api/sales-quotes/{angebot_id}", json=angebot, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.freigeben(angebot_id)
    bestellung = daten.bestellen(angebot_id)
    return {"lieferant": lieferant, "fremd": fremd, "kunde": kunde, "anfrage": anfrage,
            "angebot": daten.lesen(f"/api/sales-quotes/{angebot_id}"), "bestellung": bestellung,
            "marke": marke}


def _pdf_text(daten, bestellung_id) -> str:
    r = daten.s.get(f"{BASE_URL}/api/purchase-orders/{bestellung_id}/pdf", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline;")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


@api
def test_api_lieferantenfeld(daten, vorgang):
    assert vorgang["lieferant"]["customer_number_at_supplier"] == "7051"
    lid = vorgang["lieferant"]["id"]
    stamm = daten.lesen(f"/api/suppliers/{lid}")
    r = daten.s.put(f"{BASE_URL}/api/suppliers/{lid}", timeout=TIMEOUT,
                    json={**stamm, "customer_number_at_supplier": "x" * 41})
    assert r.status_code == 422, r.text
    r = daten.s.put(f"{BASE_URL}/api/suppliers/{lid}", timeout=TIMEOUT,
                    json={**stamm, "customer_number_at_supplier": "  "})
    assert r.status_code == 200 and r.json()["customer_number_at_supplier"] is None
    r = daten.s.put(f"{BASE_URL}/api/suppliers/{lid}", timeout=TIMEOUT,
                    json={**stamm, "customer_number_at_supplier": "7051"})
    assert r.status_code == 200 and r.json()["customer_number_at_supplier"] == "7051"


@api
def test_api_notiz_und_rpt_laufen_bis_zur_bestellung(vorgang):
    m = vorgang["marke"]
    for beleg in (vorgang["angebot"], vorgang["bestellung"]):
        pos = beleg["items"][0]
        assert pos["notes"] == f"Notiz-{m}\nZweite Zeile"
        assert [r["order_number"] for r in pos["rpt_infos"]] == [
            f"RPTEIGEN{m}", f"RPTOHNE{m}", f"RPTFREMD{m}"]


@api
def test_api_pdf_in_der_sprache_des_lieferanten(daten, vorgang):
    m = vorgang["marke"]
    text = _pdf_text(daten, vorgang["bestellung"]["id"])
    assert vorgang["bestellung"]["order_number"] in text
    for erwartet in ("7051", f"RPT:RPTEIGEN{m}", f"RPT:RPTOHNE{m}", f"Notiz-{m}", "ZweiteZeile",
                     "KDV(%0)", "Miktar", "Fiyat/1.000"):
        assert erwartet in text, erwartet
    assert f"RPTFREMD{m}" not in text
    # die Artikelnummer direkt unter dem Produktnamen, vor den Massen, mit
    # tuerkischem Vorsatz (CLAUDE.md 7)
    position = vorgang["bestellung"]["items"][0]
    assert position.get("variant_number")
    stellen = [text.index(re.sub(r"\s+", "", t)) for t in (
        position["article_name"], f"Ürün No {position['variant_number']}", "100 x 200 mm")]
    assert stellen == sorted(stellen), stellen


@api
def test_api_positionsnotiz_aendern(daten, vorgang):
    oid = vorgang["bestellung"]["id"]
    bestellung = daten.lesen(f"/api/purchase-orders/{oid}")
    bestellung["items"][0]["notes"] = "  Kartons mit Trennwänden  "
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", json={"items": bestellung["items"]},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    assert r.json()["items"][0]["notes"] == "Kartons mit Trennwänden"
    # Der Wareneingang und die RPT-Angaben bleiben dabei stehen.
    assert len(r.json()["items"][0]["rpt_infos"]) == 3
    bestellung["items"][0]["notes"] = "x" * 2001
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", json={"items": bestellung["items"]},
                    timeout=TIMEOUT)
    assert r.status_code == 422, r.text


@api
def test_api_altbestand_holt_rpt_aus_der_anfrage(daten, vorgang):
    m = vorgang["marke"]
    oid = vorgang["bestellung"]["id"]
    bestellung = daten.lesen(f"/api/purchase-orders/{oid}")
    bestellung["items"][0]["rpt_infos"] = []
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", json={"items": bestellung["items"]},
                    timeout=TIMEOUT)
    assert r.status_code == 200 and r.json()["items"][0]["rpt_infos"] == []
    text = _pdf_text(daten, oid)
    assert f"RPT:RPTEIGEN{m}" in text and f"RPTFREMD{m}" not in text


@api
def test_api_angebot_notiz_aendern_und_pruefen(daten, vorgang):
    angebot = daten.lesen(f"/api/sales-quotes/{vorgang['angebot']['id']}")
    angebot["items"][0]["notes"] = "y" * 2001
    r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", json=angebot, timeout=TIMEOUT)
    assert r.status_code == 422, r.text


@api
def test_api_einkaufsanfrage_traegt_notiz_und_rpt_ins_angebot(daten):
    s = daten.s
    lieferant = daten.lieferant()
    produkt = daten.artikel()
    position = daten.position(produkt, supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                              notes="EA-Notiz", rpt_infos=[{"order_number": "EA-RPT-1"}])
    anfrage = daten.verkaufsanfrage(positionen=[position])
    r = s.post(f"{BASE_URL}/api/sales-inquiries/{anfrage['id']}/convert-to-purchase", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    ea_id = r.json()["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    assert ea["items"][0]["notes"] == "EA-Notiz"
    ea["items"][0].update(purchase_price_per_1000=70.0, delivery_time_min=3, delivery_time_max=4)
    r = s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]}, timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    r = s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote", timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    daten.merken(f"/api/sales-quotes/{r.json()['quote_id']}")
    pos = daten.lesen(f"/api/sales-quotes/{r.json()['quote_id']}")["items"][0]
    assert pos["notes"] == "EA-Notiz"
    assert [x["order_number"] for x in pos["rpt_infos"]] == ["EA-RPT-1"]


@api
def test_api_summen_beim_lesen_steuerfrei(daten, vorgang):
    """`total_amount` ist der Nettobetrag; MwSt und Brutto rechnet der Server
    beim Lesen wie auf dem PDF (CLAUDE.md 5.5g) - steuerfreier Lieferant: 0."""
    best = daten.lesen(f"/api/purchase-orders/{vorgang['bestellung']['id']}")
    assert best["tax_exempt"] is True and best["tax_rate"] == 0
    assert best["tax_total"] == 0
    assert best["net_total"] == best["gross_total"] == round(best["total_amount"], 2) == 400.0


@api
def test_api_summen_beim_lesen_19_prozent_und_nach_put(daten):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), purchase_price_per_1000=80.0, quantity=5000,
                              cliche_costs=20.0, color_count=None,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    angebot = daten.angebot(positionen=[position])
    daten.freigeben(angebot["id"])
    best = daten.bestellen(angebot["id"])
    # Das Klischee des Angebots ist der Kundenbetrag; den Einkauf kennt die
    # Bestellung erst, wenn ihn jemand eintraegt (seit 2026-11-11, 5.4).
    assert best["items"][0]["cliche_costs"] is None
    assert (best["net_total"], best["tax_rate"], best["tax_total"], best["gross_total"]) == \
        (400.0, 19.0, 76.0, 476.0)
    best["items"][0].update(cliche_costs=20.0, cliche_ek_pruefen=False)
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{best['id']}", json={"items": best["items"]},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    best = r.json()
    assert (best["net_total"], best["tax_rate"], best["tax_total"], best["gross_total"]) == \
        (420.0, 19.0, 79.8, 499.8)
    assert best["tax_exempt"] is False and best["total_amount"] == 420.0
    # Gespeichert wird nichts davon ...
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{best['id']}", json={"notes": "neu"},
                    timeout=TIMEOUT)
    assert r.status_code == 200, r.text
    # ... aber die Antwort des PUT traegt die Summen wie das Lesen.
    assert r.json()["gross_total"] == 499.8
    liste = daten.s.get(f"{BASE_URL}/api/purchase-orders", params={"q": best["order_number"]},
                        timeout=TIMEOUT).json()
    eintrag = next(o for o in liste if o["id"] == best["id"])
    assert eintrag["total_amount"] == 420.0 and "gross_total" not in eintrag
