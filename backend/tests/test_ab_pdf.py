"""AB-PDF nach dem Muster der Betreiberin (CLAUDE.md 5.5h).

Teil 1 prueft `PDFService.generate_order_confirmation_html` mit festen Daten
je Sprache - das HTML entsteht auch ohne Pango. Teil 2 die Helfer
(Zahlungsart, Sprache, Lieferanschrift, KW, Mengentoleranz). Teil 3 geht den
Weg durch die API: AB aus dem Angebot bzw. aus der Bestellung, PDF in
de/en/tr, KW aus Laufzettel und Bestellung, Zahlungsart aus dem Kunden,
Warennummer mit Buchstaben.
"""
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

PAYLOAD = "<b>PWNED</b>"
ESCAPED = "&lt;b&gt;PWNED&lt;/b&gt;"

FIRMA = {
    "company_name": "ENOL Folien & Verpackungen", "street": "Rapsacker 13",
    "postal_code": "23556", "city": "Lübeck", "phone": "0451 880523-0",
    "email": "info@enol.example", "iban": "DE94 2135 2240", "bic": "NOLADE21HOL",
    "managing_director": "Olcay Okuslu", "vat_id": "DE814544356",
}

SCHEMA = {"id": "TPL-AB", "name": "Beutel", "version": 1,
          "fields": [{"key": "buendelung", "label": "Bündelung", "type": "text", "order": 0}]}

KUNDE = {
    "id": "k-1", "company": "Jaacks Fashion GmbH", "customer_number": "7186",
    "vat_id": "DE214701240", "language": "de", "payment_terms": "net_30",
    "billing_address": {"street": "Gutenbergstraße 1D", "postal_code": "23611",
                        "city": "Bad Schwartau", "country": "DE"},
}
STEUERFREI = dict(KUNDE, is_vat_free=True, vat_id="ATU12345678",
                  billing_address={"street": "Kastellstr. 46", "postal_code": "7551",
                                   "city": "Stegersbach", "country": "AT"})


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data({"material_types": [{"value": "kraft", "label": "Kraftpapier braun"}]}, [])
    s.set_templates_data({"TPL-AB:latest": SCHEMA})
    s.set_cliche_multipliers({"2": 2})
    return s


def _position(**felder):
    pos = {
        "id": "p-1", "position_number": 1, "article_id": "art-1",
        "article_name": "Papierversandtaschen", "variant_number": "PVB370450LAG-FSC",
        "quantity": 10000, "selected_quantity": 3000, "width": 370, "length": 450,
        "material": "kraft", "weight_per_1000": 36.63,
        "template_id": "TPL-AB", "template_values": {"buendelung": "zu 50 Stück"},
        "price_per_1000": 133.35, "total_price": 400.05,
        "customer_article_number": "KD-4711",
    }
    pos.update(felder)
    return pos


def _ab(**felder):
    ab = {"confirmation_number": "AB-2026-00042", "created_at": datetime(2025, 11, 18),
          "items": [_position()], "delivery_terms": "unfrei + Versandkosten",
          "transport_costs": 53.0}
    ab.update(felder)
    return ab


def _kontext(**felder):
    kontext = {
        "bestellt_von": "Frau Röder", "referenz": "per Mail",
        "lieferanschrift": {"company": "Jaacks Lager", "street": "Hafenstr. 5",
                            "postal_code": "23552", "city": "Lübeck", "country": "Deutschland"},
        "lieferung": "Europalette", "liefer_kw": 47,
        "zahlungsart": "14 Tage 2,0% Skonto, 30 Tage ohne Abzug",
        "produkte": {"art-1": {"id": "art-1", "customs_tariff_number": "Kraft 4819 30 00"}},
    }
    kontext.update(felder)
    return kontext


def _html(ab=None, kunde=KUNDE, kontext=None, sprache="de", regeln=None):
    return _service().generate_order_confirmation_html(
        ab or _ab(), kunde, language=sprache, business_rules=regeln,
        kontext=_kontext() if kontext is None else kontext)


def _text(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


# ---------------------------------------------------------------------------
# Teil 1: das HTML
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("sprache,erwartet", [
    ("de", ("AUFTRAGSBESTÄTIGUNG", "AB-Nr. : AB-2026-00042", "AB-Datum : 18.11.2025",
            "Bestellt von : Frau Röder", "Bestellt am : 18.11.2025", "Referenz : per Mail",
            "Kunden-Nr. : 7186", "USt-Nr. : DE214701240", "Lieferanschrift:")),
    ("en", ("ORDER CONFIRMATION", "Confirmation No. : AB-2026-00042",
            "Confirmation date : 18/11/2025", "Ordered by : Frau Röder", "Ordered on : 18/11/2025",
            "Reference : per Mail", "Customer No. : 7186", "VAT No. : DE214701240",
            "Delivery address:")),
    ("tr", ("SİPARİŞ ONAYI", "Onay No : AB-2026-00042", "Onay tarihi : 18.11.2025",
            "Sipariş veren : Frau Röder", "Sipariş tarihi : 18.11.2025", "Referans : per Mail",
            "Müşteri No : 7186", "KDV No : DE214701240", "Teslimat adresi:")),
])
def test_titel_und_kaesten_je_sprache(sprache, erwartet):
    text = _text(_html(sprache=sprache))
    for teil in erwartet:
        assert teil in text, teil


def test_unbekannte_sprache_ist_deutsch():
    assert "AUFTRAGSBESTÄTIGUNG" in _html(sprache="fr")


def test_kopf_wie_lieferschein_und_gutschrift():
    html = _html()
    text = _text(html)
    assert 'class="firma">ENOL Folien &amp; Verpackungen /</span> Rapsacker 13 • 23556 Lübeck' in html
    assert "Jaacks Fashion GmbH Gutenbergstraße 1D 23611 Bad Schwartau" in text
    # Lieferanschrift rechts daneben, ohne "Deutschland"
    assert "Lieferanschrift: Jaacks Lager Hafenstr. 5 23552 Lübeck" in text
    assert "Deutschland" not in text
    assert html.count('class="kasten"') == 3
    assert "@top-right" in html and "position: running(fuss)" in html


@pytest.mark.parametrize("adresse,erwartet", [
    ({"name": "Tor 3", "street": "Weg 1", "zip": "12345", "city": "Ort"}, "Tor 3 Weg 1 12345 Ort"),
    ({"company": "Lager", "street": "Weg 1", "postal_code": "8010", "city": "Graz",
      "country": "Austria"}, "Lager Weg 1 8010 Graz Austria"),
    ("Altbestand\nals Text", "Altbestand als Text"),
])
def test_lieferanschrift_formen(adresse, erwartet):
    text = _text(_html(kontext=_kontext(lieferanschrift=adresse)))
    assert f"Lieferanschrift: {erwartet}" in text


def test_positionsbezeichnung_in_der_reihenfolge_des_musters():
    text = _text(_html(ab=_ab(items=[_position(is_stock_item=True)])))
    folge = ["Papierversandtaschen", "Art.-Nr. PVB370450LAG-FSC", "370 x 450 mm",
             "Kraftpapier braun",
             "Bündelung: zu 50 Stück", "Bestellmenge: 3.000 Stück", "Lagerware",
             "Nettogewicht/1.000 Stück: 36,63 kg", "Warennummer: Kraft 4819 30 00"]
    stellen = [text.index(teil) for teil in folge]
    assert stellen == sorted(stellen), list(zip(folge, stellen))
    assert "Liefermenge" not in text
    # Nur einmal das Gewicht: nicht zusaetzlich als "kg/1000" in der Spezifikation
    assert "kg/1000" not in text
    # Kunden-Artikelnummer gehoert nicht auf die AB (CLAUDE.md 5.15)
    assert "KD-4711" not in text


def test_menge_ist_die_freigegebene():
    """Menge und Bestellmenge aus `effective_quantity`, nicht die angebotene
    Basismenge."""
    text = _text(_html())
    assert "1 3.000 Papierversandtaschen Art.-Nr. PVB370450LAG-FSC" in text
    assert "10.000" not in text


@pytest.mark.parametrize("sprache,vorsatz", [
    ("de", "Art.-Nr."), ("en", "Item No."), ("tr", "Ürün No"),
])
def test_artikelnummer_unter_dem_namen(sprache, vorsatz):
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer steht als eigene Zeile direkt unter dem Produktnamen - fett,
    kleiner, dunkelgrau, mit Vorsatz in der Belegsprache
    (`templates/artikelnummer`)."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html(sprache=sprache)
    thead = html[html.index("<thead>"):html.index("</thead>")]
    assert thead.count("</th>") == 5 and 'style="width: 56%;"' in thead
    for alt in ("Art.-Nr.", "Item No.", "Ürün No"):
        assert alt not in thead
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Papierversandtaschen</div>'
            f'<div class="artikelnummer">{vorsatz} PVB370450LAG-FSC</div>'
            '<div>370 x 450 mm</div>') in html
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    zeile = html[html.index("<tbody>"):]
    assert zeile[:zeile.index("</tr>")].count("<td") == 5


def test_artikelnummer_sonst_aus_der_artikelnummer_der_position():
    """Dieselbe Quelle wie die alte Spalte: `variant_number`, sonst
    `article_number`."""
    ab = _ab(items=[_position(variant_number=None, article_number="ALT-1")])
    assert '<div class="artikelnummer">Art.-Nr. ALT-1</div>' in _html(ab=ab)


def test_ohne_artikelnummer_keine_zeile():
    """Ohne Nummer keine Zeile; Klischee- und Frachtzeile tragen nie eine."""
    ab = _ab(items=[_position(variant_number=None, cliche_costs=50, color_count="2")],
             transport_provider="Spedition Muster")
    html = _html(ab=ab)
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
    assert "Klischeekosten pro Farbe zu Papierversandtaschen" in html
    assert "Frachtkosten per Spedition" in html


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
    stellen = [text.index(t) for t in ("Papierversandtaschen", "Art.-Nr. PVB370450LAG-FSC",
                                       "370 x 450 mm")]
    assert stellen == sorted(stellen), text[:600]


@pytest.mark.parametrize("sprache,erwartet", [
    ("en", ("Item No. PVB370450LAG-FSC",
            "Order quantity: 3,000 pcs", "Stock item", "Net weight/1,000 pcs: 36,63 kg",
            "Commodity code: Kraft 4819 30 00", "133.35 €", "400.05 €")),
    ("tr", ("Ürün No PVB370450LAG-FSC",
            "Sipariş miktarı: 3.000 adet", "Stok ürünü", "Net ağırlık/1.000 adet: 36,63 kg",
            "GTİP: Kraft 4819 30 00", "133,35 €")),
])
def test_positionsbezeichnung_uebersetzt(sprache, erwartet):
    text = _text(_html(ab=_ab(items=[_position(is_stock_item=True)]), sprache=sprache))
    for teil in erwartet:
        assert teil in text, teil
    assert "Bestellmenge" not in text and "Lagerware" not in text
    assert "Art.-Nr." not in text


def test_ohne_lagerware_kein_hinweis():
    assert "Lagerware" not in _text(_html())


def test_frachtzeile_ohne_artikelnummer():
    """Das "FKD" der alten Spalte ist mit ihr entfallen (2026-10-22,
    CLAUDE.md 7); die Frachtzeile hat keine Artikelnummer."""
    text = _text(_html(ab=_ab(transport_provider="Spedition Muster")))
    assert ("2 1 Frachtkosten per Spedition auf Palette Spedition Muster 53,00 € 53,00 €"
            in text)
    assert "FKD" not in text


@pytest.mark.parametrize("sprache,wort", [("en", "Freight costs by forwarding agent"),
                                          ("tr", "Nakliye bedeli (nakliye firması ile)")])
def test_frachtzeile_uebersetzt(sprache, wort):
    text = _text(_html(sprache=sprache))
    assert f"2 1 {wort}" in text
    assert "Frachtkosten" not in text and "FKD" not in text


def test_frei_haus_ohne_frachtzeile():
    # Seit 2026-11-26 entscheidet der Warenwert des Auftrags
    # (`utils.pricing.auftrag_frei_haus`), nicht mehr die gewaehlte
    # Kombination: es zaehlt der Rechnerwert der Einzelkombination der
    # bestaetigten Menge (3.000 Stueck), hier 1.000 EUR.
    from utils.transport_kombinationen import einzel_label_der_menge
    label = einzel_label_der_menge(_position(), 0, 3000)
    daten = {"combinations": [{"label": label, "wert_eur": 1000}],
             "combo_selections": {label: {"finalPrice": 53.0}}}
    html = _html(ab=_ab(transport_calculation_data=daten))
    text = _text(html)
    assert "Frachtkosten per" not in text
    assert "Transportkosten 0,00 € (Frei Haus)" in text
    assert "Nettobetrag 400,05 €" in text


def test_klischeezeile():
    ab = _ab(items=[_position(cliche_costs=50, color_count="2")], transport_costs=None)
    text = _text(_html(ab=ab))
    assert "2 2 Klischeekosten pro Farbe zu Papierversandtaschen 50,00 € 100,00 €" in text
    assert "Nettobetrag 500,05 €" in text


def test_hinweise_wortgleich_aus_dem_muster():
    text = _text(_html())
    for satz in (
        "! Bitte prüfen Sie unsere Auftragsbestätigung sorgfältig! Hier übersehene Fehler "
        "können später nicht als Reklamationsgrund anerkannt werden!",
        "! Bitte nennen Sie uns stets Ihre aktuellen Anlieferbedingungen (WA-Zeiten, "
        "Lieferadresse, Hebebühne, etc.). Entstehende Mehrkosten durch fehlende Informationen "
        "oder durch Nicht-Tauschen der Europaletten werden wir an Sie weiterbelasten müssen!",
        "! Rechte des Käufers wegen Mängeln: Bei der Fertigung ist ein geringer Teil "
        "fehlerhafter Ware nicht zu vermeiden. Daher sind bis zu 3 % der gelieferten Menge "
        "generell nicht zu beanstanden!",
    ):
        assert satz in text, satz[:40]
    assert 'class="hinweise-ab"' in _html()


def test_angaben_am_seitenende():
    text = _text(_html())
    for teil in (
        # die Lieferbedingung der AB geht vor (Kontext: Laufzettel/Kundenstamm)
        "Lieferung: unfrei + Versandkosten",
        "Liefertermin: Versandstart in ca. KW 47",
        "Zahlungsart: 14 Tage 2,0% Skonto, 30 Tage ohne Abzug",
        "Mengentoleranzen: - Produktionsware unterhalb 20.000 Stück pro Abmessung: max. -10 / +20 %"
        " - Produktionsware ab 20.000 Stück pro Abmessung: max. -10 / +10 %"
        " - Sonderregelungen werden in der Artikelbeschreibung ausdrücklich von uns bestätigt",
        "Lagerung/Verarbeitung: - Unsere Artikel sollten innerhalb von zwölf Monaten verarbeitet "
        "werden. - Die Lagerung/Verarbeitung sollte bei einer Raumtemperatur von 18-20°C und "
        "einer Luftfeuchtigkeit von 40-60 % erfolgen.",
        "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
        "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
    ):
        assert teil in text, teil[:50]
    html = _html()
    assert "page-break-inside: avoid" in html.split(".ende")[1][:60]
    # Liefertermin nicht rot (Entscheidung des Betreibers)
    assert "red" not in html and "#dc2626" not in html


def test_lieferung_aus_dem_kontext_ohne_eigene():
    text = _text(_html(ab=_ab(delivery_terms=None)))
    assert "Lieferung: Europalette" in text


@pytest.mark.parametrize("sprache,erwartet", [
    ("en", ("Delivery: unfrei", "Delivery date: Shipping starts in approx. CW 47",
            "Quantity tolerances: - Production goods below 20,000 pcs per size: max. -10 / +20 %",
            "Storage/processing: - Our articles should be processed within twelve months.",
            "! Please check our order confirmation carefully!")),
    ("tr", ("Teslimat: unfrei", "Teslim tarihi: Tahmini sevkiyat başlangıcı: 47. hafta",
            "Miktar toleransları: - Ebat başına 20.000 adedin altındaki üretim malları: "
            "maks. -10 / +20 %",
            "Depolama/İşleme: - Ürünlerimiz on iki ay içinde işlenmelidir.",
            "! Lütfen sipariş onayımızı dikkatlice kontrol ediniz!")),
])
def test_angaben_uebersetzt(sprache, erwartet):
    text = _text(_html(sprache=sprache))
    for teil in erwartet:
        assert teil in text, teil
    assert "Versandstart" not in text and "Mengentoleranzen" not in text


def test_summen_inland():
    text = _text(_html())
    assert "Nettobetrag 453,05 €" in text
    assert "zzgl. MwSt (19%) 86,08 €" in text
    assert "Endbetrag 539,13 €" in text
    assert "border-bottom: 3px double" in _html()


def test_summen_steuerfrei():
    text = _text(_html(kunde=STEUERFREI))
    assert "Steuerfreie innergemeinschaftliche Lieferung (§ 4 Nr. 1b UStG) 0,00 €" in text
    assert "Endbetrag 453,05 €" in text
    assert "zzgl. MwSt" not in text


def test_summen_steuerfrei_englisch_ohne_deutschen_grund():
    text = _text(_html(kunde=STEUERFREI, sprache="en"))
    assert "VAT 0.00 €" in text and "Total amount 453.05 €" in text
    assert "innergemeinschaftliche" not in text


def test_englisch_schreibt_betraege_englisch():
    text = _text(_html(sprache="en"))
    assert "Net amount 453.05 €" in text and "plus VAT (19%) 86.08 €" in text


def test_bemerkung_als_absatz():
    text = _text(_html(ab=_ab(notes="Bitte Lieferavis\n24 h vorher")))
    assert "Bemerkungen: Bitte Lieferavis 24 h vorher" in text
    assert "Bemerkungen" not in _text(_html())


def test_leere_angaben_bleiben_leer():
    html = _html(ab=_ab(delivery_terms=None, transport_costs=None,
                         items=[_position(weight_per_1000=None)]),
                 kunde={"company": "Ohne Daten GmbH"}, kontext={})
    text = _text(html)
    assert "None" not in text
    for teil in ("Bestellt von : Bestellt am : 18.11.2025 Referenz :",
                 "Kunden-Nr. : USt-Nr. :", "Lieferanschrift: AUFTRAGSBESTÄTIGUNG",
                 "Lieferung: Liefertermin: Zahlungsart: Mengentoleranzen:"):
        assert teil in text, teil
    assert "KW" not in text and "Nettogewicht" not in text and "Warennummer" not in text


def test_ohne_kontext_und_ohne_kunde():
    """Bestehende Aufrufer (Tests, Altwege) rufen ohne Kontext auf."""
    html = _service().generate_order_confirmation_html(_ab(), None)
    assert "AUFTRAGSBESTÄTIGUNG" in html and "None" not in _text(html)


def test_alles_escaped():
    ab = _ab(confirmation_number=f"AB{PAYLOAD}", notes=f"Notiz{PAYLOAD}",
             delivery_terms=f"Lieferung{PAYLOAD}", transport_provider=f"Spedition{PAYLOAD}",
             items=[_position(article_name=f"Beutel{PAYLOAD}", variant_number=f"A{PAYLOAD}",
                              cliche_costs=10, color_count="2")])
    kunde = dict(KUNDE, company=f"Firma{PAYLOAD}", customer_number=f"K{PAYLOAD}",
                 vat_id=f"DE{PAYLOAD}")
    kontext = _kontext(bestellt_von=f"Besteller{PAYLOAD}", referenz=f"Ref{PAYLOAD}",
                       zahlungsart=f"Zahlung{PAYLOAD}", liefer_kw=f"4{PAYLOAD}",
                       lieferanschrift={"company": f"Lager{PAYLOAD}", "street": f"Weg{PAYLOAD}",
                                        "postal_code": "1", "city": f"Ort{PAYLOAD}"},
                       produkte={"art-1": {"customs_tariff_number": f"PE{PAYLOAD}"}})
    for sprache, vorsatz in (("de", "Art.-Nr."), ("en", "Item No."), ("tr", "Ürün No")):
        html = _html(ab=ab, kunde=kunde, kontext=kontext, sprache=sprache)
        assert PAYLOAD not in html, sprache
        for teil in ("AB", "Notiz", "Lieferung", "Spedition", "Beutel", "Firma", "Besteller",
                     "Ref", "Zahlung", "Lager", "Weg", "Ort", "PE"):
            assert f"{teil}{ESCAPED}" in html, (sprache, teil)
        assert f'<div class="artikelnummer">{vorsatz} A{ESCAPED}</div>' in html, sprache


def test_fusszeile_der_rechnung():
    from services.templates import order_confirmation
    quelle = Path(order_confirmation.__file__).read_text(encoding="utf-8")
    assert "from .invoice import fusszeile" in quelle
    assert "USt-ID-Nr: DE814544356" in _html()


def test_preis_je_1000_der_freigegebenen_variante():
    pos = _position(variants=[{"quantity": 3000, "selected_vk_per_1000": 98.76}],
                    total_price=296.28)
    text = _text(_html(ab=_ab(items=[pos], transport_costs=None)))
    assert "98,76 € 296,28 €" in text


# ---------------------------------------------------------------------------
# Teil 2: die Helfer
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("bedingung,sprache,text", [
    ("net_30", "de", "14 Tage 2,0% Skonto, 30 Tage ohne Abzug"),
    ("net_60", "de", "14 Tage 2,0% Skonto, 60 Tage ohne Abzug"),
    ("net_14", "de", "14 Tage ohne Abzug"),
    ("net_7", "de", "7 Tage ohne Abzug"),
    ("immediate", "de", "sofort ohne Abzug"),
    ("net_30", "en", "14 days 2.0% cash discount, 30 days net"),
    ("net_14", "en", "14 days net"),
    ("net_30", "tr", "14 gün içinde %2,0 iskonto, 30 gün içinde iskontosuz"),
    ("net_30", "fr", "14 Tage 2,0% Skonto, 30 Tage ohne Abzug"),
    (None, "de", ""), ("", "de", ""),
    # Vorkasse ohne Skonto-Text (Schluessel am Beleg; `PaymentTerms` kennt keinen)
    ("Vorkasse", "de", "Vorkasse"), ("prepaid", "de", "Vorkasse"),
    ("PREPAYMENT", "en", "Payment in advance"), ("vorkasse", "tr", "Peşin ödeme"),
    # das Zahlungsziel `PaymentTerms.PREPAYMENT` (seit 2026-10-21)
    ("prepayment", "de", "Vorkasse"), ("prepayment", "en", "Payment in advance"),
    ("prepayment", "tr", "Peşin ödeme"),
])
def test_zahlungsart_text(bedingung, sprache, text):
    from routes.helpers.business import zahlungsart_text
    assert zahlungsart_text(bedingung, sprache) == text


@pytest.mark.parametrize("sprache,text", [
    ("de", "Vorkasse"), ("en", "Payment in advance"), ("tr", "Peşin ödeme"),
])
def test_vorkasse_schlaegt_das_zahlungsziel(sprache, text):
    """Eine Vorkasse-AB (`is_vorkasse`) nennt "Vorkasse", auch wenn der Kunde
    ein Zahlungsziel mit Skonto hat - ein Skonto auf Vorkasse gibt es nicht."""
    from routes.helpers.business import zahlungsart_text
    assert zahlungsart_text("net_30", sprache, vorkasse=True) == text
    assert zahlungsart_text(None, sprache, vorkasse=True) == text


def test_vorkasse_als_zahlungsziel():
    """`PaymentTerms.PREPAYMENT`: faellig mit dem Rechnungsdatum, kein Skonto,
    auf der AB "Vorkasse" - auch aus dem Enum-Wert selbst."""
    from models import PaymentTerms
    from routes.helpers.business import (calculate_due_date, get_skonto_config,
                                         zahlungsart_text, zahlungsziel_tage)
    datum = datetime(2026, 10, 21, 9, 30)
    assert PaymentTerms("prepayment") is PaymentTerms.PREPAYMENT
    assert calculate_due_date(PaymentTerms.PREPAYMENT, datum) == datum
    assert get_skonto_config(PaymentTerms.PREPAYMENT) == {"skonto_days": None,
                                                          "skonto_percentage": None}
    assert zahlungsart_text(PaymentTerms.PREPAYMENT, "de") == "Vorkasse"


@pytest.mark.parametrize("wert,tage", [
    ("prepayment", 0), ("net_30", 30), ("net_60", 60), ("net_14", 14), ("net_7", 7),
    ("immediate", 0), ("prepaid", 0), ("cod", 0), ("unbekannt", 30), (None, 30), ("", 30),
])
def test_zahlungsziel_tage(wert, tage):
    from routes.helpers.business import zahlungsziel_tage
    assert zahlungsziel_tage(wert) == tage


def test_automatische_rechnung_ohne_eigene_zahlungszieltabelle():
    """Sucher: der Warenausgang rechnet die Faelligkeit ueber
    `zahlungsziel_tage` - vorher stand dort eine eigene Liste ohne Vorkasse."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert "payment_terms_map" not in quelle
    assert "zahlungsziel_tage(zahlungsziel)" in quelle


class _Sammlung:
    def __init__(self, eins=None, viele=()):
        self.eins, self.viele = eins, list(viele)

    async def find_one(self, *args, **kwargs):
        return self.eins

    def find(self, *args, **kwargs):
        viele = self.viele

        class _Cursor:
            def __aiter__(self):
                self._it = iter(viele)
                return self

            async def __anext__(self):
                try:
                    return next(self._it)
                except StopIteration:
                    raise StopAsyncIteration

        return _Cursor()


class _Db:
    def __init__(self, laufzettel=None, bestellung=None, produkte=()):
        self.running_sheets = _Sammlung(laufzettel)
        self.purchase_orders = _Sammlung(bestellung)
        self.articles = _Sammlung(viele=produkte)


@pytest.mark.parametrize("ab,kunde,sprache,text", [
    ({"is_vorkasse": True, "payment_terms": "net_30"}, {"payment_terms": "net_60"}, "de", "Vorkasse"),
    ({"is_vorkasse": True}, {"payment_terms": "net_30"}, "en", "Payment in advance"),
    ({"payment_terms": "prepaid"}, {"payment_terms": "net_30"}, "tr", "Peşin ödeme"),
    ({"payment_terms": "net_14"}, {"payment_terms": "net_30"}, "de", "14 Tage ohne Abzug"),
    ({}, {"payment_terms": "net_60"}, "de", "14 Tage 2,0% Skonto, 60 Tage ohne Abzug"),
])
def test_kontext_zahlungsart(ab, kunde, sprache, text):
    import asyncio
    from routes.helpers.ab_pdf import ab_pdf_kontext
    kontext = asyncio.run(ab_pdf_kontext(_Db(), {"items": [], **ab}, kunde, sprache))
    assert kontext["zahlungsart"] == text


def test_kontext_aus_laufzettel_bestellung_und_produkten():
    import asyncio
    from routes.helpers.ab_pdf import ab_pdf_kontext
    db = _Db(laufzettel={"contact_person": "Frau Röder", "customer_reference": "per Mail"},
             bestellung={"id": "po-1", "shipping_date": "2026-11-23T00:00:00"},
             produkte=[{"id": "art-1", "customs_tariff_number": "PE 3923 21 00"}])
    ab = {"sales_quote_id": "q-1", "purchase_order_id": "po-1",
          "items": [{"article_id": "art-1"}]}
    kunde = {"delivery_addresses": [{"street": "Hafenstr. 5"}], "payment_terms": "net_30"}
    kontext = asyncio.run(ab_pdf_kontext(db, ab, kunde, "de"))
    assert kontext["bestellt_von"] == "Frau Röder" and kontext["referenz"] == "per Mail"
    assert kontext["liefer_kw"] == 48
    assert kontext["lieferanschrift"] == {"street": "Hafenstr. 5"}
    assert kontext["produkte"]["art-1"]["customs_tariff_number"] == "PE 3923 21 00"


def test_vorkasse_im_pdf_ohne_skonto():
    text = _text(_html(kontext=_kontext(zahlungsart="Vorkasse")))
    assert "Zahlungsart: Vorkasse Mengentoleranzen:" in text
    assert "Skonto" not in text


def test_zahlungsart_aus_denselben_quellen_wie_die_rechnung():
    """Skonto aus `get_skonto_config`, Ziel aus `ZAHLUNGSZIEL_TAGE` - dieselben
    Stellen, aus denen `create_invoice` Faelligkeit und Skontofrist setzt."""
    from models import PaymentTerms
    from routes.helpers.business import (ZAHLUNGSZIEL_TAGE, calculate_due_date,
                                         get_skonto_config, zahlungsart_text)
    datum = datetime(2026, 1, 1)
    for bedingung in PaymentTerms:
        tage = (calculate_due_date(bedingung, datum) - datum).days
        assert tage == ZAHLUNGSZIEL_TAGE[bedingung]
        text = zahlungsart_text(bedingung, "de")
        skonto = get_skonto_config(bedingung)
        if tage:
            assert f"{tage} Tage ohne Abzug" in text
        if skonto["skonto_days"]:
            assert text.startswith(f"{skonto['skonto_days']} Tage ")
    assert (calculate_due_date("unbekannt", datum) - datum).days == 30


@pytest.mark.parametrize("gewuenscht,kunde,sprache", [
    ("en", {"language": "tr"}, "en"), (None, {"language": "tr"}, "tr"),
    ("", {"language": "EN"}, "en"), ("fr", {"language": "fr"}, "de"),
    (None, None, "de"), ("TR", None, "tr"),
])
def test_belegsprache(gewuenscht, kunde, sprache):
    from routes.helpers.ab_pdf import belegsprache
    assert belegsprache(gewuenscht, kunde) == sprache


def test_lieferanschrift_der_ab():
    from routes.helpers.ab_pdf import lieferanschrift_der_ab
    kunde = {"delivery_addresses": [{"street": "Erste"}, {"street": "Zweite"}],
             "billing_address": {"street": "Rechnung"}}
    assert lieferanschrift_der_ab({"delivery_address": {"street": "AB"}}, kunde) == {"street": "AB"}
    assert lieferanschrift_der_ab({}, kunde) == {"street": "Erste"}
    # kein Rueckfall auf die Rechnungsanschrift
    assert lieferanschrift_der_ab({}, {"billing_address": {"street": "Rechnung"}}) is None
    assert lieferanschrift_der_ab({}, None) is None


@pytest.mark.parametrize("laufzettel,bestellung,kw", [
    ({"calendar_week_request": 45}, {"shipping_date": "2026-11-23T00:00:00"}, 45),
    ({"calendar_week_request": None}, {"shipping_date": "2026-11-23T00:00:00"}, 48),
    ({}, {"delivery_week": 12, "delivery_year": 2027}, 12),
    ({"calendar_week_request": "x"}, None, None),
    (None, {}, None),
    ({"calendar_week_request": 99}, None, None),
])
def test_versand_kw(laufzettel, bestellung, kw):
    from routes.helpers.ab_pdf import versand_kw
    assert versand_kw(laufzettel, bestellung) == kw


def test_toleranz_konstante_haelt_vorlage_und_wareneingang_aneinander():
    """Eine Regel (`utils/mengentoleranz`) fuer die Pruefung im Wareneingang
    und die Zusage auf der AB."""
    from routes.warehouse import check_tolerance
    from services.templates.order_confirmation import toleranz_zeilen
    from utils.mengentoleranz import AB_GRENZE, GRENZE, UNTER_GRENZE

    unter = check_tolerance(GRENZE - 1, GRENZE - 1)
    ab = check_tolerance(GRENZE, GRENZE)
    assert (unter["min_pct"], unter["max_pct"]) == UNTER_GRENZE
    assert (ab["min_pct"], ab["max_pct"]) == AB_GRENZE

    zeilen = toleranz_zeilen("de")
    grenze = f"{GRENZE:,}".replace(",", ".")
    assert f"unterhalb {grenze} Stück" in zeilen[0]
    assert f"max. {UNTER_GRENZE[0]:+d} / {UNTER_GRENZE[1]:+d} %" in zeilen[0]
    assert f"ab {grenze} Stück" in zeilen[1]
    assert f"max. {AB_GRENZE[0]:+d} / {AB_GRENZE[1]:+d} %" in zeilen[1]

    # Keine Zahl der Regel von Hand: weder in der Vorlage noch im Wareneingang.
    vorlage = (BACKEND / "services" / "templates" / "order_confirmation.py").read_text(encoding="utf-8")
    lager = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    for quelle, name in ((vorlage, "order_confirmation.py"), (lager, "warehouse.py")):
        code = "\n".join(z for z in quelle.splitlines() if not z.lstrip().startswith("#"))
        code = re.sub(r'"""[\s\S]*?"""', "", code)
        assert not re.search(r"20[.,_]?000", code), name


def test_toleranz_aendert_sich_mit_der_konstante(monkeypatch):
    from services.templates import order_confirmation
    monkeypatch.setattr(order_confirmation, "GRENZE", 25000)
    monkeypatch.setattr(order_confirmation, "UNTER_GRENZE", (-5, 15))
    zeilen = order_confirmation.toleranz_zeilen("en")
    assert zeilen[0] == "- Production goods below 25,000 pcs per size: max. -5 / +15 %"


def test_abruf_und_mailanhang_ueber_denselben_helfer():
    """Sucher: der Mailanhang ist dasselbe PDF wie der Knopf - beide bauen
    ueber `sales.ab_pdf_html`, sonst ruft niemand den Renderer."""
    import ast
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    baum = ast.parse(quelle)
    rufer = {}
    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.AsyncFunctionDef):
            namen = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                     for n in ast.walk(knoten) if isinstance(n, ast.Call)}
            rufer[knoten.name] = namen
    assert "ab_pdf_html" in rufer["get_order_confirmation_pdf"]
    assert "ab_pdf_html" in rufer["send_order_confirmation_email"]
    direkt = [name for name, namen in rufer.items()
              if "generate_order_confirmation_html" in namen and name != "ab_pdf_html"]
    assert not direkt, direkt
    unter_routes = [d.name for d in (BACKEND / "routes").rglob("*.py")
                    if re.search(r"generate_order_confirmation_html\(", d.read_text(encoding="utf-8"))]
    assert unter_routes == ["sales.py"], unter_routes


# ---------------------------------------------------------------------------
# Teil 3: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_AB_PDF")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def produkt(daten):
    return daten.artikel(customs_tariff_number="  PE 3923 21 00 ")


@pytest.fixture(scope="module")
def ab_direkt(daten, produkt):
    """AB direkt aus dem Angebot (ohne Bestellung), mit Laufzettel samt Wunsch-KW."""
    kunde = daten.kunde(vat_id="DE214701240", payment_terms="net_60", language="en")
    position = daten.position(produkt, weight_per_1000=36.63)
    angebot = daten.angebot(kunde=kunde, positionen=[position])
    daten._anlegen("/api/running-sheets", {
        "quote_id": angebot["id"], "customer_name": kunde["company"],
        "contact_person": "Frau Röder", "customer_reference": f"REF-{uuid.uuid4().hex[:4]}",
        "calendar_week_request": 45})
    ab = daten.auftragsbestaetigung(angebot["id"])
    return {"kunde": kunde, "angebot": angebot, "ab": ab}


def _pdf_text(daten, ab_id, **params):
    r = daten.s.get(f"{BASE_URL}/api/order-confirmations/{ab_id}/pdf", params=params, timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline;")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    # Ohne Leerraum vergleichen: die Textextraktion setzt Leerzeichen nach der
    # Laufweite, nicht nach dem Satz.
    return re.sub(r"\s+", "", text)


def _ohne(text: str) -> str:
    return re.sub(r"\s+", "", text)


@api
def test_api_warennummer_mit_buchstaben(daten, produkt):
    assert produkt["customs_tariff_number"] == "PE 3923 21 00"
    stand = daten.lesen(f"/api/articles/{produkt['id']}")
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", timeout=30,
                    json={**stand, "customs_tariff_number": "Kraft 4819 30 00"})
    assert r.status_code == 200, r.text
    assert r.json()["article"]["customs_tariff_number"] == "Kraft 4819 30 00"
    for falsch in ("x" * 41, "PE\t3923"):
        r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", timeout=30,
                        json={**stand, "customs_tariff_number": falsch})
        assert r.status_code == 422, (falsch, r.text)
    r = daten.s.post(f"{BASE_URL}/api/articles", timeout=30,
                     json={"name": f"TEST_AB_PDF zu lang {uuid.uuid4().hex[:4]}",
                           "customs_tariff_number": "1" * 41})
    assert r.status_code == 422, r.text


@api
@pytest.mark.parametrize("sprache,erwartet", [
    ("de", ("AUFTRAGSBESTÄTIGUNG", "Bestellmenge:5.000Stück", "Nettogewicht/1.000Stück:36,63kg",
            "Zahlungsart:14Tage2,0%Skonto,60TageohneAbzug", "Liefertermin:Versandstartinca.KW45",
            "Bestelltvon:FrauRöder", "USt-Nr.:DE214701240",
            "!Bittepr", "Mengentoleranzen:")),
    ("en", ("ORDERCONFIRMATION", "Orderquantity:5,000pcs",
            "Paymentterms:14days2.0%cashdiscount,60daysnet",
            "Deliverydate:Shippingstartsinapprox.CW45", "Quantitytolerances:")),
    ("tr", ("SİPARİŞONAYI", "Siparişmiktarı:5.000adet",
            "Ödemeşekli:14güniçinde%2,0iskonto,60güniçindeiskontosuz",
            "Tahminisevkiyatbaşlangıcı:45.hafta")),
])
def test_api_pdf_je_sprache(daten, produkt, ab_direkt, sprache, erwartet):
    # Die Warennummer des Produkts kann `test_api_warennummer_mit_buchstaben`
    # inzwischen geaendert haben - gelesen wird sie hier frisch.
    warennr = daten.lesen(f"/api/articles/{produkt['id']}")["customs_tariff_number"]
    text = _pdf_text(daten, ab_direkt["ab"]["id"], language=sprache)
    for teil in erwartet:
        assert _ohne(teil) in text, (sprache, teil)
    assert _ohne(warennr) in text
    assert _ohne(ab_direkt["ab"]["confirmation_number"]) in text
    assert "None" not in text
    # die Artikelnummer direkt unter dem Produktnamen, vor den Massen, mit
    # Vorsatz in der Belegsprache (CLAUDE.md 7)
    from services.templates.artikelnummer import vorsatz
    position = ab_direkt["ab"]["items"][0]
    assert position.get("variant_number")
    stellen = [text.index(_ohne(t)) for t in (
        position["article_name"], f"{vorsatz(sprache)} {position['variant_number']}",
        "100 x 200 mm")]
    assert stellen == sorted(stellen), (sprache, stellen)


@api
def test_api_sprache_aus_dem_kunden(daten, ab_direkt):
    """Ohne `?language=` gilt die Kundensprache (hier Englisch)."""
    text = _pdf_text(daten, ab_direkt["ab"]["id"])
    assert "ORDERCONFIRMATION" in text and "AUFTRAGSBEST" not in text


@api
def test_api_kw_aus_der_bestellung(daten, produkt):
    """Ohne Wunsch-KW im Laufzettel die ISO-KW des Versanddatums der Bestellung."""
    vorgang = daten.bestellt(laufzettel={"contact_person": "Herr Muster"})
    oid = vorgang["bestellung"]["id"]
    r = daten.s.put(f"{BASE_URL}/api/purchase-orders/{oid}", timeout=30,
                    json={"shipping_date": "2026-11-23T00:00:00"})
    assert r.status_code == 200, r.text
    text = _pdf_text(daten, vorgang["ab"]["id"], language="de")
    assert "Liefertermin:Versandstartinca.KW48" in text
    assert "Bestelltvon:HerrMuster" in text


@api
def test_api_ohne_laufzettel_und_bestellung_bleibt_der_termin_leer(daten):
    angebot = daten.angebot()
    ab = daten.auftragsbestaetigung(angebot["id"])
    text = _pdf_text(daten, ab["id"], language="de")
    assert "Liefertermin:Zahlungsart:" in text
    assert "Versandstart" not in text


@api
def test_api_vorkasse_ab(daten):
    """`is_vorkasse` an der AB (per `PUT` setzbar) -> "Vorkasse", kein Skonto,
    auch wenn der Kunde 30 Tage mit Skonto hat."""
    kunde = daten.kunde(payment_terms="net_30")
    ab = daten.auftragsbestaetigung(daten.angebot(kunde=kunde)["id"])
    r = daten.s.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}", timeout=30,
                    json={"is_vorkasse": True})
    assert r.status_code == 200, r.text
    for sprache, wort in (("de", "Zahlungsart:Vorkasse"), ("en", "Paymentterms:Paymentinadvance"),
                          ("tr", "Ödemeşekli:Peşinödeme")):
        text = _pdf_text(daten, ab["id"], language=sprache)
        assert wort in text, sprache
        assert "Skonto" not in text and "discount" not in text and "iskonto" not in text


@api
def test_api_kunde_mit_vorkasse(daten):
    """Zahlungsziel Vorkasse am Kunden: AB-PDF "Vorkasse" ohne Skonto, die
    Rechnung aus der AB ist mit dem Rechnungsdatum faellig und hat keine
    Skontofrist."""
    kunde = daten.kunde(payment_terms="prepayment")
    assert kunde["payment_terms"] == "prepayment"
    ab = daten.auftragsbestaetigung(daten.angebot(kunde=kunde)["id"])
    text = _pdf_text(daten, ab["id"], language="de")
    assert "Zahlungsart:Vorkasse" in text and "Skonto" not in text

    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    assert vorbelegung["payment_terms"] == "prepayment"
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"],
        "payment_terms": vorbelegung["payment_terms"],
        "order_confirmation_id": ab["id"],
        "items": [{"article_name": i["article_name"], "quantity": i["quantity"],
                   "price_per_1000": i.get("price_per_1000") or 100.0, "tax_rate": 19.0}
                  for i in vorbelegung["items"]],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    daten.merken(f"/api/invoices/{rechnung['id']}")
    assert rechnung["payment_terms"] == "prepayment"
    assert str(rechnung["due_date"])[:10] == str(rechnung["invoice_date"])[:10]
    assert rechnung.get("skonto_days") is None
    assert rechnung.get("skonto_percentage") is None
    assert rechnung.get("skonto_deadline") is None


# ---------------------------------------------------------------------------
# Angebots-PDF in der Kundensprache (Knopf), wie die AB
# ---------------------------------------------------------------------------

def _angebots_text(daten, quote_id, **params):
    r = daten.s.get(f"{BASE_URL}/api/sales-quotes/{quote_id}/pdf", params=params, timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("inline;")
    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    return re.sub(r"\s+", "", text)


@api
def test_api_angebot_in_der_kundensprache(daten):
    kunde = daten.kunde(language="tr")
    angebot = daten.angebot(kunde=kunde)
    tuerkisch = _angebots_text(daten, angebot["id"])
    assert "TeklifNo" in tuerkisch and "Angebots-Nr" not in tuerkisch
    deutsch = _angebots_text(daten, angebot["id"], language="de")
    assert "Angebots-Nr" in deutsch and "TeklifNo" not in deutsch
    englisch = _angebots_text(daten, angebot["id"], language="en")
    assert "QuotationNo" in englisch


@api
def test_api_angebot_deutscher_kunde_bleibt_deutsch(daten):
    angebot = daten.angebot(kunde=daten.kunde())
    text = _angebots_text(daten, angebot["id"])
    assert "Angebots-Nr" in text


def test_angebot_knopf_und_mailanhang_ueber_denselben_helfer():
    """Sucher: Knopf- und Mail-PDF des Angebots bauen ueber
    `sales.angebots_pdf_html` (Produkteinstellungen, Uebersetzungen,
    Templates, Klischee-Faktoren, Geschaeftsregeln) - sonst ruft niemand den
    Renderer. Vorher lud der Mailanhang auf Deutsch keine Produkteinstellungen."""
    import ast
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    rufer = {}
    for knoten in ast.walk(ast.parse(quelle)):
        if isinstance(knoten, ast.AsyncFunctionDef):
            rufer[knoten.name] = {
                n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
                for n in ast.walk(knoten) if isinstance(n, ast.Call)}
    assert "angebots_pdf_html" in rufer["get_sales_quote_pdf"]
    assert "angebots_pdf_html" in rufer["send_sales_quote_email"]
    direkt = [name for name, namen in rufer.items()
              if "generate_sales_quote_html" in namen and name != "angebots_pdf_html"]
    assert not direkt, direkt
    unter_routes = [d.name for d in (BACKEND / "routes").rglob("*.py")
                    if re.search(r"generate_sales_quote_html\(", d.read_text(encoding="utf-8"))]
    assert unter_routes == ["sales.py"], unter_routes
    helfer = ast.get_source_segment(quelle, next(
        k for k in ast.walk(ast.parse(quelle))
        if isinstance(k, ast.AsyncFunctionDef) and k.name == "angebots_pdf_html"))
    assert "set_translation_data(product_settings" in helfer
    assert "set_translation_data(None" not in quelle


def test_angebots_knopf_nimmt_die_belegsprache():
    """Sucher: der Abruf des Angebots-PDFs reicht `belegsprache` an den
    Renderer - bis 2026-10-21 war der Knopf immer deutsch."""
    import ast
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    funktion = next(k for k in ast.walk(ast.parse(quelle))
                    if isinstance(k, ast.AsyncFunctionDef) and k.name == "get_sales_quote_pdf")
    code = ast.get_source_segment(quelle, funktion)
    assert "belegsprache(language, customer_data)" in code
    assert "angebots_pdf_html(" in code
