"""
Angebots-PDF nach dem Muster der Betreiberin (CLAUDE.md 5.5i).

Kopf mit Bearbeiter, Brief, Referenzzeile, je Position ein Block mit Druck-,
Beutel- und Materialeigenschaften, Format, Stueckzahlen, Preisen je 1.000
und Versandkosten je Stueckzahl, **keine Summen**; auf Seite 2 Liefer- und
Zahlungsbedingungen, Mengentoleranzen und Unterschrift.

Teil 1: Vorlage und Generator mit festen Daten (ohne API).
Teil 2: Modelle, Pruefungen und Helfer (Durchwahl, Funktion, AGB-Adresse,
        Preisgueltigkeit, Pseudonymisierung).
Teil 3: Sucher.
Teil 4: der Weg durch die API (CI gegen eine leere Datenbank), mit dem
        PDF-Text ueber PyPDF2.
"""
import io
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
braucht_api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")

PAYLOAD = "<b>PWNED</b>"
ESCAPED = "&lt;b&gt;PWNED&lt;/b&gt;"

PRODUKTEINSTELLUNGEN = {
    "material_types": [{"value": "hdpe", "label": "HDPE"}, {"value": "ldpe", "label": "LDPE"},
                       {"value": "pet", "label": "PET"}],
    "material_look_options": [{"value": "transparent", "label": "transparent"}],
    "print_sides_options": [{"value": "ds1", "label": "1-seitig",
                             "translations": {"en": "1-sided", "tr": "tek taraflı"}},
                            {"value": "ds2", "label": "2-seitig"}],
    "color_count_options": [{"value": "fz1", "label": "1 Farbe"}, {"value": "fz2", "label": "2 Farben"}],
}

TEMPLATE = {"t1:latest": {"id": "t1", "fields": [
    {"key": "verschluss", "label": "Verschluss", "type": "text", "order": 1},
    {"key": "stanzung", "label": "Stanzung", "type": "select", "order": 2,
     "options": [{"value": "euroloch", "label": "Euroloch"}]},
]}}

FIRMA = {"company_name": "Enol Folien", "street": "Rapsacker 13", "postal_code": "23556",
         "city": "Lübeck", "phone": "0451 880523-0", "fax": "0451 880523-11",
         "email": "info@enol.example", "iban": "DE19 4500", "bank_name": "Sparkasse",
         "terms_url": "www.enol.example/agb.html"}

KUNDE = {"company": "Muster GmbH", "first_name": "Max", "last_name": "Muster",
         "salutation": "herr", "customer_number": "K-00042",
         "billing_address": {"street": "Hauptstr. 1", "postal_code": "10115", "city": "Berlin",
                             "country": "Deutschland"}}

KONTEXT = {"bearbeiter": {"first_name": "Nur", "last_name": "Okuslu",
                          "phone": "0451 880523-14", "email": "nur@enol.example",
                          "job_title": "Verkauf / Sales"},
           "referenz": "Anfrage vom 08.01.2026", "zahlungsart": "14 Tage 2,0% Skonto, 30 Tage ohne Abzug"}


def _service(**firma):
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info({**FIRMA, **firma})
    s.set_translation_data(PRODUKTEINSTELLUNGEN, [])
    s.set_cliche_multipliers({"fz2": 2})
    s.set_templates_data(TEMPLATE)
    return s


def _pos(**felder):
    pos = {"position_number": 1, "article_id": "a1", "article_name": "Headerbeutel",
           "variant_number": "5938963", "material": "hdpe", "material_thickness": 78,
           "print_sides": "ds1", "color_count": "fz1", "width": 89, "length": 67,
           "quantity": 10000, "price_per_1000": 19.0}
    pos.update(felder)
    return pos


def _angebot(*positionen, **felder):
    angebot = {"quote_number": "ANG-2026-00042", "created_at": "2026-10-21T10:00:00",
               "items": list(positionen) or [_pos()]}
    angebot.update(felder)
    return angebot


def _html(angebot=None, kunde=KUNDE, sprache="de", regeln=None, kontext=KONTEXT, service=None):
    return (service or _service()).generate_sales_quote_html(
        angebot or _angebot(), kunde, language=sprache, business_rules=regeln, kontext=kontext)


def _text(html: str) -> str:
    """Sichtbarer Text ohne Markup, Leerraum zusammengefasst."""
    ohne_stil = re.sub(r"<style.*?</style>", "", html, flags=re.S)
    ohne_stil = re.sub(r"</?(b|strong)>", "", ohne_stil)   # Inline-Auszeichnung trennt keine Woerter
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ohne_stil)).replace("&amp;", "&")


def _zeile(html: str, beschriftung: str) -> list:
    """Die Zellen der Tabellenzeile mit dieser Beschriftung (erste Fundstelle)."""
    treffer = re.search(r'<tr[^>]*><td class="l">' + re.escape(beschriftung) + r"</td>(.*?)</tr>",
                        html, re.S)
    assert treffer, beschriftung
    return [re.sub(r"<[^>]+>", "", z).strip()
            for z in re.findall(r"<td[^>]*>(.*?)</td>", treffer.group(1), re.S)]


def _versand(html: str) -> list:
    """Die Versandzellen je Stueckzahl, mit Markup."""
    treffer = re.search(r'<td class="l">Versandkosten:</td>(.*?)</tr>', html, re.S)
    assert treffer
    return re.findall(r'<td class="v">(.*?)</td>', treffer.group(1), re.S)


# ---------------------------------------------------------------------------
# Teil 1: Vorlage und Generator
# ---------------------------------------------------------------------------

def test_aufbau_und_reihenfolge():
    text = _text(_html())
    reihenfolge = [
        "Enol Folien /", "Muster GmbH", "Bearbeiter:", "Nur Okuslu", "Angebots-Nr.:",
        "ANG-2026-00042", "Angebotsdatum:", "21.10.2026", "Tel.:", "E-Mail:",
        "Sehr geehrter Herr Muster,", "vielen Dank für Ihre Anfrage", "Ihre KD-Nr:", "K-00042",
        "Ihre Anfrage:", "Anfrage vom 08.01.2026", "Angebot für Headerbeutel", "Pos. 1",
        "Headerbeutel", "Art.-Nr. 5938963", "Druckeigenschaften:", "Beuteleigenschaften:",
        "Materialeigenschaften:", "Format:", "Stückzahl:", "Preis / 1.000:", "Versandkosten:",
        "Alle aufgeführten Preise verstehen sich zzgl. der gesetzlichen Mehrwertsteuer!",
        "Liefer- und Zahlungsbedingungen", "Lieferung:", "Lieferzeit:", "Preisgültigkeit:",
        "Zahlungsbedingung:", "Wir liefern gemäß folgender Mengentoleranzregelungen:",
        "Bei Fragen und Wünschen", "mit freundlichen Grüßen", "Enol Folien",
        "Nur Okuslu – Verkauf / Sales",
    ]
    stelle = 0
    for teil in reihenfolge:
        neu = text.find(teil, stelle)
        assert neu >= 0, f"{teil!r} fehlt oder steht vor dem Vorgaenger"
        stelle = neu + len(teil)


def test_keine_summen_und_umbrueche():
    html = _html()
    for wort in ("Nettobetrag", "Gesamtbetrag", "MwSt. (19", "Endbetrag", "Gesamt"):
        assert wort not in html, wort
    assert "page-break-before: always" in html          # Seite 2
    assert ".block { page-break-inside: avoid; }" in html
    assert 'class="block"' in html


def test_kopf_logo_und_fusszeile_laufen_mit():
    html = _html()
    assert "position: running(kopf)" in html and "position: running(fuss)" in html
    assert "IBAN: DE19 4500" in html and "Sparkasse" in html


@pytest.mark.parametrize("sprache,woerter,fremd", [
    ("de", ["Bearbeiter:", "Angebots-Nr.:", "Druckeigenschaften:", "Stückzahl:",
            "Preis / 1.000:", "Versandkosten:", "Liefer- und Zahlungsbedingungen",
            "1-seitig", "Breite x Länge"], ["Quotation", "Teklif"]),
    ("en", ["Handled by:", "Quotation No.:", "Print properties:", "Quantity:",
            "Price / 1,000:", "Shipping costs:", "Terms of delivery and payment",
            "1-sided", "Width x Length", "Dear Mr Muster", "10,000", "19.00 €",
            "Kind regards"], ["Druckeigenschaften", "Stückzahl", "Angebots-Nr", "Bearbeiter"]),
    ("tr", ["İlgili:", "Teklif No:", "Baskı özellikleri:", "Adet:", "Fiyat / 1.000:",
            "Nakliye bedeli:", "Teslimat ve ödeme koşulları", "tek taraflı", "En x Boy",
            "Sayın Muster Bey", "10.000", "19,00 €", "Saygılarımızla"],
     ["Druckeigenschaften", "Stückzahl", "Angebots-Nr", "Bearbeiter"]),
])
def test_beschriftungen_je_sprache(sprache, woerter, fremd):
    html = _html(sprache=sprache)
    for wort in woerter:
        assert wort in html, wort
    for wort in fremd:
        assert wort not in html, wort


def test_unbekannte_sprache_ist_deutsch():
    assert "Druckeigenschaften:" in _html(sprache="fr")


@pytest.mark.parametrize("sprache,vorsatz,alt", [
    ("de", "Art.-Nr.", "Artikel 5938963"), ("en", "Item No.", "Item 5938963"),
    ("tr", "Ürün No", "Ürün 5938963"),
])
def test_artikelnummer_unter_dem_namen(sprache, vorsatz, alt):
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): die Nummer steht nicht mehr
    in der Kopfzeile ("Headerbeutel · Artikel 5938963"), sondern wie auf allen
    Belegen als eigene Zeile direkt unter dem Produktnamen - fett, kleiner,
    dunkelgrau, mit Vorsatz in der Belegsprache (`templates/artikelnummer`)."""
    from services.templates import sales_quote
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html(sprache=sprache)
    assert ('<td colspan="1" class="t"><div class="produktname">Headerbeutel</div>'
            f'<div class="artikelnummer">{vorsatz} 5938963</div></td>') in html
    assert ".produktname { font-weight: 700; }" in html
    assert alt not in html and " · Art" not in html
    assert ARTIKELNUMMER_CSS in html
    assert "artikel" not in sales_quote.texte(sprache)


def test_ohne_artikelnummer_keine_zeile():
    html = _html(_angebot(_pos(variant_number=None)))
    assert '<td colspan="1" class="t"><div class="produktname">Headerbeutel</div></td>' in html
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html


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
    start = text.index("Pos. 1")
    stellen = [text.index(t, start) for t in ("Headerbeutel", "Art.-Nr. 5938963",
                                              "Druckeigenschaften:", "1-seitig")]
    assert stellen == sorted(stellen), text[:900]


# --- Druck, Template-Werte, Format ------------------------------------------

def test_druck_mit_schmueckung_und_einer_alternative_inline():
    pos = _pos(print_motif="Logo", decorations={"print_sides": "nach Vorlage"},
               print_alternatives=[{"print_sides": "ds2", "color_count": "fz2"}])
    druck = _zeile(_html(_angebot(pos)), "Druckeigenschaften:")[0]
    assert druck == "1-seitig / 1 Farbe / Motiv: Logo nach Vorlage alternativ 2-seitig / 2 Farben"


def test_mehrere_druckalternativen_je_eine_zeile_und_ohne_druck_unbedruckt():
    pos = _pos(print_sides=None, color_count=None,
               print_alternatives=[{"print_sides": "ds1"}, {"print_sides": "ds2"}])
    html = _html(_angebot(pos))
    assert ('unbedruckt<br><span class="alt">alternativ 1-seitig</span>'
            '<br><span class="alt">alternativ 2-seitig</span>') in html


def test_klischee_mit_faktor():
    html = _html(_angebot(_pos(cliche_costs=9, color_count="fz2")))
    assert ('Klischeekosten pro Farbe: <span class="geld">9,00 €</span> × 2 Klischees = '
            '<b><span class="geld">18,00 €</span></b> (einmalig)') in html
    einzeln = _html(_angebot(_pos(cliche_costs=9, color_count="fz1")))
    assert "× 1 Klischee =" in einzeln


def test_template_werte_mit_alternativen_als_text():
    pos = _pos(template_id="t1", template_values={
        "verschluss": {"primary": "Druckknopf", "alternatives": ["Zipper", "Klebe"]},
        "stanzung": "euroloch"})
    html = _html(_angebot(pos))
    assert ('<b>Verschluss:</b> Druckknopf <span class="alt">alternativ Zipper, Klebe</span>'
            ' · <b>Stanzung:</b> Euroloch') in html
    assert _zeile(_html(_angebot(_pos())), "Beuteleigenschaften:") == ["–"]


def test_template_renderer_bleibt_fuer_andere_aufrufer_wie_bisher():
    """Der neue Parameter aendert nur das Angebot; AB, Rechnung und Mails
    schreiben weiter "(Alt: …)"."""
    from services import template_renderer
    item = {"template_id": "t1", "template_values": {
        "verschluss": {"primary": "A", "alternatives": ["B"]}}}
    assert template_renderer.build_template_specs_html(item, TEMPLATE, "de") == [
        "<b>Verschluss:</b> A <i>(Alt: B)</i>"]
    assert template_renderer.build_template_specs_html(
        item, TEMPLATE, "de", alternativen="alternativ") == [
        '<b>Verschluss:</b> A <span class="alt">alternativ B</span>']


def test_format_mit_weiteren_massen():
    html = _html(_angebot(_pos(width=89.0, length=67.5, header_size=34)))
    # Seit 2026-12-09 alle Masse in einer Zeile, die Legende nennt auch das
    # weitere Mass (vorher „89 x 67,5 mm · Header: 34 mm“).
    assert "<b>89 x 67,5 + 34 mm</b>" in html
    assert '<span class="k">Breite x Länge + Header</span>' in html


def test_kunden_artikelnummer_nur_wenn_gesetzt():
    assert "Ihre Art.-Nr.: H-30310" in _html(_angebot(_pos(customer_article_number="H-30310")))
    assert "Ihre Art.-Nr." not in _html()


# --- Materialalternativen und Preiszeilen -----------------------------------

def test_alternativen_ohne_vk_stehen_als_text():
    """Keine Variante traegt einen VK: eine Preiszeile ohne Material, die
    Alternativen als Text - eine inline, mehrere je Zeile."""
    eine = _pos(material_alternatives=[{"material": "hdpe", "material_thickness": 90}],
                decorations={"material": "lebensmittelecht"})
    html = _html(_angebot(eine))
    assert _zeile(html, "Materialeigenschaften:") == [
        "HDPE 78 µ lebensmittelecht alternativ HDPE 90 µ"]
    assert "Preis / 1.000 HDPE" not in html and _zeile(html, "Preis / 1.000:")

    zwei = _pos(material_alternatives=[
        {"material": "hdpe", "material_thickness": 90},
        {"material": "pet", "material_thickness": 12, "material_look": "transparent",
         "compound_materials": [{"material": "ldpe", "thickness": 50}]}])
    html = _html(_angebot(zwei))
    assert ('HDPE 78 µ<br><span class="alt">alternativ HDPE 90 µ</span>'
            '<br><span class="alt">alternativ PET 12 µ, transparent + LDPE 50 µ</span>') in html


def test_varianten_mit_vk_bekommen_eigene_zeilen_und_preiszeilen():
    pos = _pos(material_alternatives=[{"material": "ldpe", "material_thickness": 80}], variants=[
        {"material": "hdpe", "material_thickness": 78, "quantity": 10000, "selected_vk_per_1000": 24},
        {"material": "hdpe", "material_thickness": 78, "quantity": 20000, "selected_vk_per_1000": 22.5},
        {"material": "ldpe", "material_thickness": 80, "quantity": 10000, "selected_vk_per_1000": 25},
        {"material": "ldpe", "material_thickness": 80, "quantity": 20000},
    ])
    html = _html(_angebot(pos))
    assert "HDPE 78 µ<br>LDPE 80 µ" in html
    assert "alternativ" not in _zeile(html, "Materialeigenschaften:")[0]
    assert _zeile(html, "Stückzahl:") == ["10.000", "20.000"]
    assert _zeile(html, "Preis / 1.000 HDPE 78 µ:") == ["24,00 €", "22,50 €"]
    assert _zeile(html, "Preis / 1.000 LDPE 80 µ:") == ["25,00 €", "–"]
    assert '<td class="l">Preis / 1.000:</td>' not in html


def test_gemischt_bepreiste_als_zeile_unbepreiste_als_text():
    pos = _pos(material_alternatives=[
        {"material": "ldpe", "material_thickness": 80},
        {"material": "pet", "material_thickness": 12}], variants=[
        {"material": "hdpe", "material_thickness": 78, "quantity": 10000, "selected_vk_per_1000": 24},
        {"material": "ldpe", "material_thickness": 80, "quantity": 10000, "selected_vk_per_1000": 25},
        {"material": "pet", "material_thickness": 12, "quantity": 10000},
    ])
    html = _html(_angebot(pos))
    assert 'HDPE 78 µ<br>LDPE 80 µ <span class="alt">alternativ PET 12 µ</span>' in html
    assert "Preis / 1.000 PET" not in html
    assert _zeile(html, "Preis / 1.000 LDPE 80 µ:") == ["25,00 €"]


def test_hauptmaterial_ohne_vk_nimmt_staffel_und_basispreis():
    """Nur die Alternative traegt VK: das Hauptmaterial steht trotzdem zuerst
    mit Preiszeile - aus Staffeln und dem Preis der Position."""
    pos = _pos(staffed_prices=[{"quantity": 10000}, {"quantity": 20000, "price_per_1000": 17}],
               material_alternatives=[{"material": "ldpe", "material_thickness": 80}], variants=[
                   {"material": "ldpe", "material_thickness": 80, "quantity": 10000,
                    "selected_vk_per_1000": 25}])
    html = _html(_angebot(pos))
    assert _zeile(html, "Preis / 1.000 HDPE 78 µ:") == ["19,00 €", "17,00 €"]
    assert _zeile(html, "Preis / 1.000 LDPE 80 µ:") == ["25,00 €", "–"]


def test_optik_alternative_ist_immer_text():
    pos = _pos(material_alternatives=[{"material": "hdpe", "material_thickness": 78,
                                       "material_look": "transparent"}], variants=[
        {"material": "hdpe", "material_thickness": 78, "quantity": 10000, "selected_vk_per_1000": 24}])
    html = _html(_angebot(pos))
    assert 'HDPE 78 µ <span class="alt">alternativ HDPE 78 µ, transparent</span>' in html
    assert html.count("Preis / 1.000 HDPE 78 µ:") == 1


def test_varianten_ohne_material_eine_preiszeile_ohne_materialname():
    """Neue Position mit Staffeln aus dem Dialog: Varianten je Menge, auch
    ohne Material (CLAUDE.md 5.1b)."""
    pos = _pos(material=None, material_thickness=None, variants=[
        {"quantity": 10000, "selected_vk_per_1000": 30}, {"quantity": 20000, "selected_vk_per_1000": 28}])
    html = _html(_angebot(pos))
    assert _zeile(html, "Preis / 1.000:") == ["30,00 €", "28,00 €"]
    assert _zeile(html, "Materialeigenschaften:") == ["–"]


def test_preiszeilen_striche_und_verkaufspreis_vor_einkaufspreis():
    """Einkaufsanfrage -> Angebot schreibt den EK nach `price_per_1000` und den
    VK nach `sales_price_per_1000` (CLAUDE.md 5.1b) - gedruckt wird der VK."""
    pos = _pos(price_per_1000=12.0, sales_price_per_1000=19.5,
               staffed_prices=[{"quantity": 10000}, {"quantity": 20000}, {"quantity": 50000,
                                                                            "price_per_1000": 16.4}])
    html = _html(_angebot(pos))
    assert _zeile(html, "Stückzahl:") == ["10.000", "20.000", "50.000"]
    assert _zeile(html, "Preis / 1.000:") == ["19,50 €", "–", "16,40 €"]
    assert "12,00 €" not in html


def test_mehr_als_vier_stueckzahlen_in_einem_weiteren_spaltenblock():
    pos = _pos(staffed_prices=[{"quantity": m} for m in (10000, 20000, 30000, 40000, 50000, 60000)])
    html = _html(_angebot(pos))
    block = html.split('class="block"')[1]
    assert block.count('<td class="l">Stückzahl:</td>') == 2
    assert block.count('<td class="l">Versandkosten:</td>') == 2
    assert 'colspan="4"' in block
    zweite = block.split('<tr class="weiter">')[1].split("</tr>")[0]
    assert "50.000" in zweite and "60.000" in zweite and zweite.count('<td class="m"></td>') == 2


def test_ohne_stueckzahl_ein_strich():
    html = _html(_angebot(_pos(quantity=None, price_per_1000=None)))
    assert _zeile(html, "Stückzahl:") == ["–"]
    assert _zeile(html, "Preis / 1.000:") == ["–"]


# --- Versandkosten -----------------------------------------------------------

def _mit_rechner(pos, **daten):
    return _angebot(pos, transport_calculation_data=daten)


EINS = "Pos. 1 – Headerbeutel (10.000 Stk)"
ZWEI = "Pos. 1 – Headerbeutel (20.000 Stk)"
STAFFELN = {"staffed_prices": [{"quantity": 10000}, {"quantity": 20000}]}


def test_versand_fehlt_oder_nicht_angeboten():
    angebot = _mit_rechner(_pos(**STAFFELN), combinations=[
        {"label": EINS, "wert_eur": 100}, {"label": ZWEI, "wert_eur": 200}],
        selected_for_quote=[1], combo_selections={EINS: {"finalPrice": 50, "baseName": "X"}})
    assert _versand(_html(angebot))[0] == "–"
    assert _versand(_html())[0] == "–"            # gar keine Rechnerdaten


def test_versand_frei_haus_ab_der_grenze_der_geschaeftsregeln():
    angebot = _mit_rechner(_pos(**STAFFELN), combinations=[
        {"label": EINS, "wert_eur": 499.99}, {"label": ZWEI, "wert_eur": 500}])
    regeln = {"parcel_shipping": {"free_shipping_threshold": 500}}
    zellen = _versand(_html(angebot, regeln=regeln))
    assert "frei Haus" not in zellen[0]
    assert zellen[1] == '<span class="frei">frei Haus</span>'
    assert "Frei Haus Deutschland ab" in _text(_html(angebot, regeln=regeln))
    assert '<span class="geld">500,00 €</span> netto Warenwert' in _html(angebot, regeln=regeln)


def test_versand_gewaehlter_spediteur_mit_und_ohne_palette():
    angebot = _mit_rechner(_pos(**STAFFELN), combinations=[
        {"label": EINS, "wert_eur": 100}, {"label": ZWEI, "wert_eur": 200}], combo_selections={
        EINS: {"baseName": "Paul Weidlich DE", "finalPrice": 83.89, "palette": 0},
        ZWEI: {"baseName": "Paul Weidlich DE", "finalPrice": 107.06, "palette": 107.06,
               "paletteKey": "paul_weidlich-2xeuropalette"}})
    eins, zwei = _versand(_html(angebot))
    assert eins == 'Paul Weidlich DE: <span class="geld">83,89 €</span>'
    assert zwei == '2 Paletten<br>Paul Weidlich DE: <span class="geld">107,06 €</span>'
    ohne_schluessel = _mit_rechner(_pos(), combinations=[{"label": EINS, "wert_eur": 1}],
                                   combo_selections={EINS: {"finalPrice": 60, "palette": 60}})
    assert _versand(_html(ohne_schluessel))[0] == '1 Palette<br><span class="geld">60,00 €</span>'


def test_versand_paketdienste_mit_paketanzahl():
    angebot = _mit_rechner(_pos(**STAFFELN), combinations=[
        {"label": EINS, "wert_eur": 100, "gewicht_kg": 12},
        {"label": ZWEI, "wert_eur": 200, "gewicht_kg": 60}], results=[
        {"titel": EINS, "daten": [{"dpd_1paket": "7,00", "ups_1paket": 11.25}]},
        {"titel": ZWEI, "daten": [{"dpd_1paket": "7,00 €", "ups_1paket": "11,25"}]}])
    # Ohne gepflegte Regeln die Vorgabe des Dialogs (DPD/UPS, 25 kg, 100 kg).
    eins, zwei = _versand(_html(angebot))
    assert eins == ('1 Paket<br>DPD: <span class="geld">7,00 €</span>'
                    '<br>UPS: <span class="geld">11,25 €</span>')
    assert zwei == ('3 Pakete<br>DPD: <span class="geld">21,00 €</span>'
                    '<br>UPS: <span class="geld">33,75 €</span>')
    # Verschiedene Paketgroessen: die Anzahl je Anbieter.
    regeln = {"parcel_shipping": {"providers": [
        {"name": "DPD", "key": "dpd_1paket", "max_per_parcel": 25},
        {"name": "UPS", "key": "ups_1paket", "max_per_parcel": 30}]}}
    zwei = _versand(_html(angebot, regeln=regeln))[1]
    assert zwei == ('DPD: <span class="geld">21,00 €</span> (3 Pakete)'
                    '<br>UPS: <span class="geld">22,50 €</span> (2 Pakete)')
    # Ausgeschaltet oder zu schwer: kein Paketversand.
    aus = {"parcel_shipping": {"enabled": False, "providers": regeln["parcel_shipping"]["providers"]}}
    assert _versand(_html(angebot, regeln=aus))[0] == "auf Anfrage"
    schwer = {"parcel_shipping": {"max_total_weight": 50,
                                  "providers": regeln["parcel_shipping"]["providers"]}}
    assert _versand(_html(angebot, regeln=schwer))[1] == "auf Anfrage"


def test_versand_guenstigster_spediteur_fuers_land():
    daten = {"raben": {"de": "120,50", "au": "80,00"}, "hellmann": {"de": 99, "au": "95"},
             "pm_logitics": {"de": "40,00"}}
    angebot = _mit_rechner(_pos(), combinations=[{"label": EINS, "wert_eur": 100, "gewicht_kg": 500}],
                           results=[{"titel": EINS, "daten": [daten]}])
    regeln = {"parcel_shipping": {"transport_min_threshold": 50}}
    assert _versand(_html(angebot, regeln=regeln))[0] == 'ab <span class="geld">99,00 €</span>'
    oesterreich = {**KUNDE, "billing_address": {**KUNDE["billing_address"], "country": "AT"}}
    assert _versand(_html(angebot, kunde=oesterreich, regeln=regeln))[0] == \
        'ab <span class="geld">80,00 €</span>'


def test_versand_auf_anfrage():
    angebot = _mit_rechner(_pos(), combinations=[{"label": EINS, "wert_eur": 100}], results=[])
    assert _versand(_html(angebot))[0] == "auf Anfrage"


def test_versand_findet_die_kombination_wie_der_rechner():
    """Die Beschriftung der Einzelkombination kommt aus
    `transport_kombinationen` - dieselbe, unter der der Dialog die Ergebnisse
    speichert."""
    from utils.transport_kombinationen import einzel_label_der_menge, kombinationen
    items = [{"position_number": 1, "article_name": "Beutel", "weight_per_1000": 5,
              "quantity": 10000, "price_per_1000": 18, "staffed_prices": [{"quantity": 25000}]},
             {"article_name": None, "weight_per_1000": 2, "quantity": 1500.5, "price_per_1000": 3}]
    einzeln = {k["label"] for k in kombinationen(items) if k.get("isSingle")}
    assert einzeln == {einzel_label_der_menge(items[0], 0, 10000),
                       einzel_label_der_menge(items[0], 0, 25000),
                       einzel_label_der_menge(items[1], 1, 1500.5)}
    assert "Pos. 2 – Pos. 2 (1.500,5 Stk)" in einzeln


# --- Liefertext: frei oder unfrei (seit 2026-11-26) ---------------------------

FREI_DE = "Lieferung: Frei Haus Deutschland ab 900,00 € netto Warenwert."
UNFREI_DE = "Lieferung: Unfrei – Frei Haus Deutschland ab 900,00 € netto Warenwert."


def _lieferung(html: str) -> str:
    treffer = re.search(r"(Lieferung:|Delivery:|Teslimat:)(.*?)</tr>", html, re.S)
    assert treffer
    inhalt = re.sub(r"</?(b|strong)>", "", treffer.group(2))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inhalt)).strip()


def _kombis(*werte):
    labels = (EINS, ZWEI)
    return {"combinations": [{"label": l, "wert_eur": w} for l, w in zip(labels, werte)]}


@pytest.mark.parametrize("werte,frei", [
    ((900, 1000), True),        # auch die kleinste Menge erreicht die Grenze
    ((899.99, 899.99), False),  # keine
    ((500, 1000), False),       # die kleinste nicht: unfrei (unguenstigster Fall)
])
def test_liefertext_nach_den_angebotenen_mengen(werte, frei):
    text = _text(_html(_angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(*werte))))
    assert (FREI_DE if frei else UNFREI_DE) in text
    assert (UNFREI_DE if frei else FREI_DE) not in text


def test_zelle_und_satz_entscheiden_gleich():
    """Dieselbe Funktion (`pdf_service.frei_haus`): wo der Satz frei sagt,
    steht in jeder Versandzelle „frei Haus“."""
    html = _html(_angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(900, 1000)))
    assert _versand(html) == ['<span class="frei">frei Haus</span>'] * 2
    assert FREI_DE in _text(html)
    gemischt = _html(_angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(899.99, 900)))
    assert "frei Haus" not in _versand(gemischt)[0] and "frei Haus" in _versand(gemischt)[1]
    assert UNFREI_DE in _text(gemischt)


def test_liefertext_ohne_transportkalkulation_aus_den_positionen():
    """Ohne Rechnerdaten der Warenwert, den `transport_kombinationen` je Menge
    bildet (VK x Menge)."""
    frei = _pos(quantity=10000, price_per_1000=95.0)          # 950 €
    assert FREI_DE in _text(_html(_angebot(frei)))
    staffel = _pos(quantity=10000, price_per_1000=95.0, staffed_prices=[{"quantity": 5000}])
    assert UNFREI_DE in _text(_html(_angebot(staffel)))       # 5.000 Stk: 475 €
    ohne_vk = _pos(quantity=100000, price_per_1000=0)
    assert UNFREI_DE in _text(_html(_angebot(ohne_vk)))
    assert UNFREI_DE in _text(_html(_angebot(items=[])))      # nichts bestimmbar


def test_liefertext_mehrere_positionen_abgewaehlt_freigegeben():
    """Es zaehlt die Summe des Angebots (seit 2026-11-26 nachgeschaerft)."""
    gross = _pos(quantity=10000, price_per_1000=85.0)                                  # 850 €
    klein = _pos(position_number=2, article_name="Klein", quantity=1000, price_per_1000=60.0)  # 60 €
    assert FREI_DE in _text(_html(_angebot(gross, klein)))                    # 910 €
    assert UNFREI_DE in _text(_html(_angebot(gross, {**klein, "approved": False})))  # 850 €
    # Nach der Freigabe zaehlt die freigegebene Menge: 10.000 frei, 5.000 nicht
    staffel = _pos(quantity=10000, price_per_1000=95.0, staffed_prices=[{"quantity": 5000}])
    assert FREI_DE in _text(_html(_angebot({**staffel, "selected_quantity": 10000})))
    assert UNFREI_DE in _text(_html(_angebot({**staffel, "selected_quantity": 5000})))
    # Lagerware zaehlt wie jede Position
    assert FREI_DE in _text(_html(_angebot(gross, {**klein, "is_stock_item": True})))
    # Ohne VK an einer Position ist die Summe nicht bestimmbar: unfrei
    assert UNFREI_DE in _text(_html(_angebot(gross, {**klein, "price_per_1000": 0})))


def _vierhundert(nummer, **felder):
    """Eine Position zu 400 € (10.000 Stk zu 40 €/1.000)."""
    return _pos(position_number=nummer, article_name=f"Pos {nummer}", quantity=10000,
                price_per_1000=40.0, **felder)


def test_liefertext_summe_des_angebots():
    assert FREI_DE in _text(_html(_angebot(_vierhundert(1), _vierhundert(2), _vierhundert(3))))
    assert UNFREI_DE in _text(_html(_angebot(_vierhundert(1))))


def test_liefertext_staffeln_kleinste_vor_der_freigabe():
    """Kleinste Mengen zusammen unter der Grenze, groesste darueber: unfrei.
    Nach der Freigabe der grossen Mengen: frei."""
    def staffel(nummer):
        # 5.000 Stk = 200 €, 20.000 Stk = 800 €
        return _pos(position_number=nummer, article_name=f"Pos {nummer}", quantity=5000,
                    price_per_1000=40.0,
                    staffed_prices=[{"quantity": 5000}, {"quantity": 20000, "price_per_1000": 40.0}])
    a, b = staffel(1), staffel(2)
    assert UNFREI_DE in _text(_html(_angebot(a, b)))                         # 400 € < 900 €
    freigegeben = _angebot({**a, "selected_quantity": 20000}, {**b, "selected_quantity": 20000})
    assert FREI_DE in _text(_html(freigegeben))                               # 1.600 €


@pytest.mark.parametrize("sprache,frei,unfrei", [
    ("en", "Delivery: Free delivery to Germany from 900.00 € net goods value.",
     "Delivery: Carriage forward – free delivery to Germany from 900.00 € net goods value."),
    ("tr", "Teslimat: 900,00 € net mal bedelinden itibaren Almanya adresine ücretsiz teslimat.",
     "Teslimat: Navlun alıcıya ait – 900,00 € net mal bedelinden itibaren Almanya adresine "
     "ücretsiz teslimat."),
])
def test_liefertext_englisch_und_tuerkisch(sprache, frei, unfrei):
    a_frei = _angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(900, 1000))
    a_unfrei = _angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(10, 1000))
    assert _lieferung(_html(a_frei, sprache=sprache)) == frei.split(": ", 1)[1]
    assert frei in _text(_html(a_frei, sprache=sprache))
    assert unfrei in _text(_html(a_unfrei, sprache=sprache))


def test_liefertext_auszeichnung():
    """Fett ist je das Wort, das den Fall sagt - im Unfrei-Satz nur „Unfrei“."""
    frei = _angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(900, 1000))
    unfrei = _angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(10, 1000))
    erwartet = {
        "de": ("<b>Frei</b> Haus Deutschland ab", "<b>Unfrei</b> – Frei Haus Deutschland ab"),
        "en": ("<b>Free</b> delivery to Germany from", "<b>Carriage forward</b> – free delivery"),
        "tr": ("Almanya adresine <b>ücretsiz teslimat</b>.", "<b>Navlun alıcıya ait</b> – "),
    }
    for sprache, (f, u) in erwartet.items():
        assert f in _html(frei, sprache=sprache), sprache
        assert u in _html(unfrei, sprache=sprache), sprache
        assert u not in _html(frei, sprache=sprache) and f not in _html(unfrei, sprache=sprache)


def test_liefertext_anderes_land_und_andere_grenze():
    tuerkei = {**KUNDE, "billing_address": {**KUNDE["billing_address"], "country": "Türkei"}}
    regeln = {"parcel_shipping": {"free_shipping_threshold": 500}}
    angebot = _angebot(_pos(**STAFFELN), transport_calculation_data=_kombis(500, 600))
    assert "Lieferung: Frei Haus Türkei ab 500,00 € netto Warenwert." in _text(
        _html(angebot, kunde=tuerkei, regeln=regeln))
    assert "Lieferung: Unfrei – Frei Haus Türkei ab 900,00 € netto Warenwert." in _text(
        _html(angebot, kunde=tuerkei))


# --- Steuer, Bedingungen, Kopf, Unterschrift ---------------------------------

def test_steuerfreier_kunde():
    eu = {**KUNDE, "is_vat_free": True,
          "billing_address": {"street": "Ring 1", "postal_code": "1010", "city": "Wien", "country": "AT"}}
    de = _text(_html(kunde=eu))
    assert ("Alle aufgeführten Preise sind Nettopreise. Steuerfreie innergemeinschaftliche "
            "Lieferung (§ 4 Nr. 1b UStG).") in de
    assert "zzgl. der gesetzlichen Mehrwertsteuer" not in de
    assert "Frei Haus AT ab" in de
    en = _text(_html(kunde=eu, sprache="en"))
    assert "All prices listed are net prices, exempt from VAT." in en
    assert "innergemeinschaftliche" not in en


def test_bedingungen_aus_geschaeftsregeln_kunde_und_positionen():
    from utils.mengentoleranz import AB_GRENZE, GRENZE, UNTER_GRENZE
    pos = _pos(delivery_time_min=2, delivery_time_max=3, supplier_delivery_time_min=2,
               supplier_delivery_time_max=3)
    tuerkei = {**KUNDE, "billing_address": {**KUNDE["billing_address"], "country": "Türkei"}}
    text = _text(_html(_angebot(pos), kunde=tuerkei,
                       regeln={"parcel_shipping": {"free_shipping_threshold": 750}}))
    assert "Lieferung: Unfrei – Frei Haus Türkei ab 750,00 € netto Warenwert" in text
    assert "Lieferzeit: ca. 4–6 Wochen nach Auftragserhalt" in text
    assert "Preisgültigkeit: aktuell 10 Tage (bis 31.10.2026)" in text
    assert "Zahlungsbedingung: 14 Tage 2,0% Skonto, 30 Tage ohne Abzug" in text
    grenze = f"{GRENZE:,}".replace(",", ".")
    assert (f"bei einer Menge unterhalb {grenze} Stück pro Abmessung: "
            f"max. {UNTER_GRENZE[0]:+d} / {UNTER_GRENZE[1]:+d} %") in text
    assert f"ab einer Menge von {grenze} Stück pro Abmessung: max. {AB_GRENZE[0]:+d} / {AB_GRENZE[1]:+d} %" in text
    assert "Falls nicht unterliefert werden darf, bitten wir um eine entsprechende Ankündigung" in text


def test_bedingungen_ohne_angaben():
    text = _text(_html(kontext={}, kunde={"company": "Ohne Land"}))
    assert "Lieferzeit: nach Vereinbarung" in text
    assert "Frei Haus Deutschland ab 900,00 €" in text      # Vorgabe FREI_HAUS_SCHWELLE
    assert "Zahlungsbedingung: –" in text
    assert "Ihre KD-Nr: –" in text and "Ihre Anfrage: –" in text
    nur_bis = _text(_html(_angebot(_pos(delivery_time_max=5))))
    assert "Lieferzeit: ca. 5 Wochen nach Auftragserhalt" in nur_bis


def test_preisgueltigkeit_eigenes_datum_und_englisch():
    angebot = _angebot(valid_until=datetime(2026, 11, 20))
    assert "aktuell 30 Tage (bis 20.11.2026)" in _text(_html(angebot))
    assert "currently 10 days (until 31/10/2026)" in _text(_html(sprache="en"))
    eins = _angebot(valid_until="2026-10-22T00:00:00")
    assert "aktuell 1 Tag (bis 22.10.2026)" in _text(_html(eins))


def test_bearbeiter_mit_durchwahl_und_funktion():
    text = _text(_html())
    assert "Tel.: 0451 880523-14" in text and "E-Mail: nur@enol.example" in text
    assert "Fax: 0451 880523-11" in text
    assert "Nur Okuslu – Verkauf / Sales" in text


def test_bearbeiter_ohne_durchwahl_und_funktion():
    kontext = {"bearbeiter": {"first_name": "Nur", "last_name": "Okuslu"}}
    text = _text(_html(kontext=kontext))
    assert "Tel.: 0451 880523-0" in text            # Firmentelefon
    assert "E-Mail: info@enol.example" in text      # Firmenadresse
    assert "Nur Okuslu –" not in text
    assert text.strip().endswith("Enol Folien Nur Okuslu")


def test_ohne_bearbeiter_nur_die_firma_in_der_unterschrift():
    html = _html(kontext={})
    assert "<p><b>Enol Folien</b></p>" in html
    assert "Bearbeiter:</td><td></td>" in html


def test_agb_adresse_mit_und_ohne():
    mit = _html()
    assert ("gemäß unserer AGB’s (siehe <b><u>www.enol.example/agb.html</u></b>) "
            "folgendes freibleibendes Angebot:") in mit
    ohne = _html(service=_service(terms_url=None))
    assert "gemäß unserer AGB’s folgendes freibleibendes Angebot:" in ohne
    assert "siehe" not in ohne


def test_anrede():
    assert "Sehr geehrter Herr Muster," in _html()
    neutral = {**KUNDE, "salutation": None}
    assert "Sehr geehrte Damen und Herren," in _html(kunde=neutral, kontext={})
    kontakt = {"id": "c1", "salutation": "frau", "first_name": "Erika", "last_name": "Kontakt"}
    assert "Sehr geehrte Frau Kontakt," in _html(kontext={"angesprochen": kontakt})


def test_angesprochene_person_am_angebot():
    from routes.helpers.angebot_pdf import angesprochene_person
    kunde = {**KUNDE, "contacts": [
        {"id": "c1", "salutation": "frau", "first_name": "Erika", "last_name": "Kontakt"},
        {"id": "c2", "first_name": "Ohne", "last_name": "Anrede"},
        {"id": "c3", "first_name": "Max", "last_name": "Doppelt"},
        {"id": "c4", "first_name": "Max", "last_name": "Doppelt"}]}
    assert angesprochene_person({"contact_person_id": "c1"}, kunde)["id"] == "c1"
    assert angesprochene_person({"contact_person": " erika kontakt "}, kunde)["id"] == "c1"
    assert angesprochene_person({"contact_person": "Max Doppelt"}, kunde) is kunde
    assert angesprochene_person({"contact_person_id": "gibtsnicht"}, kunde) is kunde
    assert angesprochene_person({}, kunde) is kunde
    from services.email_service import anrede_fuer
    assert anrede_fuer(angesprochene_person({"contact_person_id": "c2"}, kunde)) == \
        "Sehr geehrte Damen und Herren"
    assert anrede_fuer(None, "tr") == "Sayın Yetkili"


def test_escaping_aller_nutzerwerte():
    s = _service(company_name=f"Firma{PAYLOAD}", terms_url=f"agb{PAYLOAD}")
    pos = _pos(article_name=f"Beutel{PAYLOAD}", variant_number=f"V{PAYLOAD}",
               material=f"Mat{PAYLOAD}", material_look=f"Look{PAYLOAD}",
               print_sides=f"Seite{PAYLOAD}", color_count=f"Farbe{PAYLOAD}",
               print_motif=f"Motiv{PAYLOAD}", customer_article_number=f"KA{PAYLOAD}",
               decorations={"material": f"Deko{PAYLOAD}", "print_sides": f"DD{PAYLOAD}"},
               material_alternatives=[{"material": f"Alt{PAYLOAD}"}],
               print_alternatives=[{"print_motif": f"AM{PAYLOAD}"}],
               template_id="t1", template_values={"verschluss": {
                   "primary": f"T{PAYLOAD}", "alternatives": [f"TA{PAYLOAD}"]}},
               staffed_prices=[{"quantity": 10000}, {"quantity": 20000}])
    eins = f"Pos. 1 – Beutel{PAYLOAD} (10.000 Stk)"
    zwei = f"Pos. 1 – Beutel{PAYLOAD} (20.000 Stk)"
    angebot = _angebot(pos, quote_number=f"ANG{PAYLOAD}", notes=f"Notiz{PAYLOAD}\nZeile",
                       transport_calculation_data={
                           "combinations": [{"label": eins, "wert_eur": 1},
                                            {"label": zwei, "wert_eur": 1, "gewicht_kg": 5}],
                           "combo_selections": {eins: {"finalPrice": 5, "baseName": f"Sped{PAYLOAD}"}},
                           "results": [{"titel": zwei, "daten": [{"dpd_1paket": 4}]}]})
    kunde = {**KUNDE, "company": f"Kunde{PAYLOAD}", "customer_number": f"K{PAYLOAD}",
             "last_name": f"Muster{PAYLOAD}",
             "billing_address": {**KUNDE["billing_address"], "country": f"Land{PAYLOAD}"}}
    kontext = {"bearbeiter": {"first_name": f"Nur{PAYLOAD}", "last_name": "O",
                              "phone": f"Tel{PAYLOAD}", "email": f"m{PAYLOAD}",
                              "job_title": f"Funktion{PAYLOAD}"},
               "referenz": f"Ref{PAYLOAD}", "zahlungsart": f"Zahlung{PAYLOAD}"}
    regeln = {"parcel_shipping": {"providers": [{"name": f"Paket{PAYLOAD}", "key": "dpd_1paket"}]}}
    html = _html(angebot, kunde=kunde, kontext=kontext, regeln=regeln, service=s)
    assert PAYLOAD not in html and PAYLOAD.lower() not in html
    for teil in ("Beutel", "V", "Look", "Seite", "Farbe", "Motiv", "KA", "Deko", "DD",
                 "AM", "T", "TA", "ANG", "Notiz", "Sped", "Paket", "Kunde", "K", "Muster",
                 "Land", "Nur", "Tel", "m", "Funktion", "Ref", "Zahlung", "Firma", "agb"):
        assert f"{teil}{ESCAPED}" in html, teil
    # Ein Material ohne Eintrag in den Produkteinstellungen steht klein da
    # (wie in `_build_item_specs`), escaped auch dann.
    for teil in ("mat", "alt"):
        assert f"{teil}{ESCAPED.lower()}" in html, teil
    assert f"Notiz{ESCAPED}<br>Zeile" in html
    assert f'<div class="artikelnummer">Art.-Nr. V{ESCAPED}</div>' in html


def test_ungepruefte_rechnerdaten_reissen_das_pdf_nicht_ab():
    """AUDIT.md #74: Text an Zahlenstellen, kaputte Listen."""
    angebot = _mit_rechner(_pos(**STAFFELN), combinations=[
        "kaputt", {"label": EINS, "wert_eur": "viel", "gewicht_kg": "schwer"},
        {"label": ZWEI, "wert_eur": None}], selected_for_quote="alle",
        combo_selections={EINS: {"finalPrice": "55", "palette": "x"}, ZWEI: "nein"},
        results=[None, {"titel": ZWEI, "daten": "nein"}])
    eins, zwei = _versand(_html(angebot))
    assert eins == '<span class="geld">55,00 €</span>'     # "x" ist kein Aufschlag
    assert zwei == "auf Anfrage"
    kaputt = _angebot(_pos(), transport_calculation_data="kein dict",
                      items=[_pos(variants=["x", {"quantity": "viel"}], staffed_prices=[None])])
    assert "Stückzahl:" in _html(kaputt)


def test_lebt_auch_ohne_kontext_und_kunde():
    from services.pdf_service import PDFService
    html = PDFService().generate_sales_quote_html({"quote_number": "ANG-1", "items": [_pos()]})
    assert "Sehr geehrte Damen und Herren," in html and "Angebots-Nr.:" in html


# ---------------------------------------------------------------------------
# Teil 2: Modelle, Pruefungen, Helfer
# ---------------------------------------------------------------------------

def test_preisgueltigkeit():
    from utils.preisgueltigkeit import TAGE, gueltig_bis, gueltigkeit_tage
    datum = datetime(2026, 10, 21, 10, 0)
    assert TAGE == 10
    assert gueltig_bis(None, datum) == datetime(2026, 10, 31, 10, 0)
    assert gueltig_bis("unlesbar", datum) == datetime(2026, 10, 31, 10, 0)
    assert gueltig_bis(datetime(2026, 12, 1), datum) == datetime(2026, 12, 1)
    assert gueltig_bis("2026-11-01T00:00:00Z", datum).day == 1
    assert gueltigkeit_tage(datetime(2026, 10, 31), datum) == 10
    assert gueltigkeit_tage(datetime(2026, 10, 1), datum) == 0


def test_zugang_fuehrt_durchwahl_und_funktion():
    from models.user import User, UserUpdate
    for feld in ("phone", "job_title"):
        assert feld in User.model_fields
        assert feld not in UserUpdate.model_fields


@pytest.mark.parametrize("wert,ergebnis", [
    (None, None), ("", None), ("   ", None), ("  0451 880523-14  ", "0451 880523-14"),
])
def test_profiltext_eingabe(wert, ergebnis):
    from routes.auth import MAX_DURCHWAHL, _profiltext_eingabe
    assert _profiltext_eingabe(wert, "Die Durchwahl", MAX_DURCHWAHL) == ergebnis


@pytest.mark.parametrize("wert", [5, ["x"], "x" * 41])
def test_profiltext_eingabe_lehnt_ab(wert):
    from fastapi import HTTPException
    from routes.auth import MAX_DURCHWAHL, _profiltext_eingabe
    with pytest.raises(HTTPException) as fehler:
        _profiltext_eingabe(wert, "Die Durchwahl", MAX_DURCHWAHL)
    assert fehler.value.status_code == 422


def test_funktion_hoechstens_60_zeichen():
    from routes.auth import MAX_FUNKTION
    assert MAX_FUNKTION == 60


@pytest.mark.parametrize("wert,ergebnis", [
    (None, None), ("", None), ("  ", None),
    ("www.enol.example/agb.html", "www.enol.example/agb.html"),
    ("  https://firma.de/agb?x=1  ", "https://firma.de/agb?x=1"),
    ("http://firma-xy.de", "http://firma-xy.de"),
    ("enol-verpackungen.com/agb", "enol-verpackungen.com/agb"),
])
def test_agb_adresse(wert, ergebnis):
    from models.settings import CompanySettingsCreate, pruefe_agb_adresse
    assert pruefe_agb_adresse(wert) == ergebnis
    firma = CompanySettingsCreate(company_name="F", street="S", postal_code="1", city="C",
                                  terms_url=wert)
    assert firma.terms_url == ergebnis


@pytest.mark.parametrize("wert", [
    "javascript:alert(1)", "keine adresse", "firma", 'www.x.de/"onload=1',
    "www.x.de/<b>", "ftp://firma.de/agb", "x" * 190 + ".de/" + "y" * 10, 7,
])
def test_agb_adresse_lehnt_ab(wert):
    from pydantic import ValidationError
    from models.settings import CompanySettingsCreate
    with pytest.raises(ValidationError):
        CompanySettingsCreate(company_name="F", street="S", postal_code="1", city="C",
                              terms_url=wert)


def test_agb_adresse_im_modell_aber_nicht_im_impressum():
    from models.settings import CompanySettings
    from routes.oeffentlich import OEFFENTLICHE_FELDER
    assert "terms_url" in CompanySettings.model_fields
    assert "terms_url" not in OEFFENTLICHE_FELDER


def test_pseudonym_leert_durchwahl_und_funktion():
    from routes.helpers.loeschen import mitarbeiter_pseudonym
    ersatz = mitarbeiter_pseudonym({"id": "u1", "phone": "0451", "job_title": "Verkauf"})
    assert ersatz["phone"] is None and ersatz["job_title"] is None


def test_frei_haus_schwelle():
    from utils.pricing import FREI_HAUS_SCHWELLE, frei_haus_schwelle
    assert frei_haus_schwelle(None) == FREI_HAUS_SCHWELLE
    assert frei_haus_schwelle({"parcel_shipping": "kaputt"}) == FREI_HAUS_SCHWELLE
    assert frei_haus_schwelle({"parcel_shipping": {"free_shipping_threshold": "750"}}) == 750.0


# ---------------------------------------------------------------------------
# Teil 3: Sucher
# ---------------------------------------------------------------------------

def test_abruf_und_mailanhang_bauen_mit_dem_kontext():
    import ast
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    helfer = next(k for k in ast.walk(ast.parse(quelle))
                  if isinstance(k, ast.AsyncFunctionDef) and k.name == "angebots_pdf_html")
    code = ast.get_source_segment(quelle, helfer)
    assert "angebot_pdf_kontext(db, quote, customer_data, sprache)" in code
    assert "kontext=kontext" in code


def test_die_alten_angebotsteile_sind_weg():
    """Positionstabelle, Variantentabelle, Klischee-/Frachtzeile und die
    Kombinationstabelle des alten Angebots gibt es nicht mehr."""
    from services.pdf_service import PDFService
    for name in ("_render_position_row", "_render_cliche_row", "_render_transport_row",
                 "_render_variants_table", "_build_transport_table_html",
                 "_build_staffed_qty_html", "_append_delivery_time_spec"):
        assert not hasattr(PDFService, name), name
    vorlage = (BACKEND / "services" / "templates" / "sales_quote.py").read_text(encoding="utf-8")
    for wort in ("net_total", "gross_total", "items_html", "Nettobetrag"):
        assert wort not in vorlage, wort


# ---------------------------------------------------------------------------
# Teil 4: API
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_AngebotPDF")
    yield d
    d.aufraeumen()


def _anmeldung():
    import requests
    r = requests.post(f"{BASE_URL}/api/auth/login", timeout=30, json={
        "email": os.environ.get("TEST_ADMIN_EMAIL", "admin@test.de"),
        "password": os.environ.get("TEST_ADMIN_PASSWORD", "admin123")})
    assert r.status_code == 200, r.text
    return r.json()["user"]


def _pdf_text(daten, quote_id, **params) -> str:
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", params=params, timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    PyPDF2 = pytest.importorskip("PyPDF2")
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


@braucht_api
def test_api_eigene_durchwahl_und_funktion(daten):
    vorher = _anmeldung()
    try:
        r = daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30,
                          json={"phone": "  0451 880523-14 ", "job_title": "Verkauf / Sales"})
        assert r.status_code == 200, r.text
        assert r.json()["phone"] == "0451 880523-14"
        assert r.json()["job_title"] == "Verkauf / Sales"
        for rumpf in ({"phone": "x" * 41}, {"job_title": "x" * 61}, {"phone": 5}):
            r = daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30, json=rumpf)
            assert r.status_code == 422, (rumpf, r.text)
        r = daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30, json={"phone": "", "job_title": None})
        assert r.status_code == 200 and r.json()["phone"] is None and r.json()["job_title"] is None
        # Die Verwaltung setzt beides nicht (UserUpdate kennt die Felder nicht).
        r = daten.s.put(f"{BASE_URL}/api/users/{vorher['id']}", timeout=30,
                        json={"phone": "123", "job_title": "Chef"})
        assert r.status_code == 200, r.text
        assert r.json().get("phone") is None and r.json().get("job_title") is None
    finally:
        daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30,
                      json={"phone": vorher.get("phone"), "job_title": vorher.get("job_title")})


@braucht_api
def test_api_agb_adresse_in_den_firmendaten(daten):
    vorher = daten.lesen("/api/company-settings")
    try:
        r = daten.s.put(f"{BASE_URL}/api/company-settings", timeout=30,
                        json={**vorher, "terms_url": "javascript:alert(1)"})
        assert r.status_code == 422, r.text
        r = daten.s.put(f"{BASE_URL}/api/company-settings", timeout=30,
                        json={**vorher, "terms_url": " www.test-agb.example/agb.html "})
        assert r.status_code == 200, r.text
        assert r.json()["terms_url"] == "www.test-agb.example/agb.html"
        oeffentlich = daten.s.get(f"{BASE_URL}/api/public/imprint", timeout=30).json()
        assert "terms_url" not in str(oeffentlich)
    finally:
        daten.s.put(f"{BASE_URL}/api/company-settings", timeout=30, json=vorher)


@braucht_api
def test_api_angebots_pdf(daten):
    vorher = _anmeldung()
    firma = daten.lesen("/api/company-settings")
    try:
        r = daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30, json={
            "first_name": "Petra", "last_name": "Prüfer", "phone": "0451 99-77",
            "job_title": "Verkauf / Sales"})
        assert r.status_code == 200, r.text
        r = daten.s.put(f"{BASE_URL}/api/company-settings", timeout=30,
                        json={**firma, "terms_url": "www.test-agb.example/agb.html"})
        assert r.status_code == 200, r.text

        kunde = daten.kunde(salutation="frau", last_name="Kundin")
        produkt = daten.artikel()
        position = daten.position(produkt, quantity=10000, price_per_1000=19.5,
                                  staffed_prices=[{"quantity": 10000}, {"quantity": 20000}],
                                  customer_article_number="KD-4711")
        angebot = daten.angebot(kunde=kunde, positionen=[position], notes="Bitte beachten")
        label = f"Pos. 1 – {produkt['name']} (10.000 Stk)"
        r = daten.s.put(f"{BASE_URL}/api/sales-quotes/{angebot['id']}", timeout=30, json={
            "transport_calculation_data": {
                "combinations": [{"label": label, "wert_eur": 195.0, "gewicht_kg": 300}],
                "results": [],
                "combo_selections": {label: {"baseName": "Spedition Test", "finalPrice": 150.49}}}})
        assert r.status_code == 200, r.text

        text = _pdf_text(daten, angebot["id"])
        # die Artikelnummer direkt unter dem Produktnamen, vor den
        # Druckeigenschaften (CLAUDE.md 7)
        nummer = daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"][0].get("variant_number")
        assert nummer
        start = text.index("Pos.1")
        stellen = [text.index(t, start) for t in (
            produkt["name"].replace(" ", ""), f"Art.-Nr.{nummer}", "Druckeigenschaften:")]
        assert stellen == sorted(stellen), stellen
        for teil in ("Bearbeiter:PetraPrüfer", f"Angebots-Nr.:{angebot['quote_number']}",
                     "Tel.:045199-77", "SehrgeehrteFrauKundin,",
                     "(siehewww.test-agb.example/agb.html)", f"IhreKD-Nr:{kunde['customer_number']}",
                     f"Angebotfür{produkt['name'].replace(' ', '')}", "Stückzahl:10.00020.000",
                     "Preis/1.000:19,50€–", "Versandkosten:SpeditionTest:150,49€",
                     "IhreArt.-Nr.:KD-4711",
                     "AlleaufgeführtenPreiseverstehensichzzgl.dergesetzlichenMehrwertsteuer!",
                     "Bemerkungen:Bittebeachten", "Liefer-undZahlungsbedingungen",
                     "aktuell10Tage", "PetraPrüfer–Verkauf/Sales"):
            assert teil in text, teil
        for wort in ("Nettobetrag", "Gesamtbetrag", "Frachtkosten"):
            assert wort not in text, wort

        englisch = _pdf_text(daten, angebot["id"], language="en")
        for teil in ("QuotationNo.:", "DearMsKundin,", "Price/1,000:19.50€", "Shippingcosts:",
                     "Termsofdeliveryandpayment", f"ItemNo.{nummer}"):
            assert teil in englisch, teil
    finally:
        daten.s.patch(f"{BASE_URL}/api/users/me", timeout=30, json={
            "first_name": vorher.get("first_name") or "", "last_name": vorher.get("last_name") or "",
            "phone": vorher.get("phone"), "job_title": vorher.get("job_title")})
        daten.s.put(f"{BASE_URL}/api/company-settings", timeout=30, json=firma)
