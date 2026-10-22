"""Lieferschein-PDF nach dem Muster der Betreiberin (CLAUDE.md 5.15).

Teil 1 und 2 sind reine Unit-Tests auf `PDFService.generate_delivery_note_html`
und die Helfer in `services/logistics_service.py` - sie laufen auch ohne
Pango (unter Windows rendert WeasyPrint nicht, das HTML entsteht trotzdem).
Teil 3 prueft die beiden neuen Felder an den Modellen. Teil 4 geht den Weg
durch die API: Lieferkette mit Kunden-Artikelnummer und Warennummer, PDF
abrufen, Inhalt pruefen.
"""
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")

from pydantic import ValidationError  # noqa: E402

FETT = "<b>FETT</b>"
FETT_ESC = "&lt;b&gt;FETT&lt;/b&gt;"

LOGO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

FIRMA = {
    "company_name": "ENOL Folien & Verpackungen", "street": "Rapsacker 13",
    "postal_code": "23556", "city": "Lübeck", "country": "Deutschland",
    "phone": "0451 123", "email": "info@enol.example", "iban": "DE00 1234",
    "managing_director": "Chefin Muster", "logo_data": LOGO,
}

SCHEMA = {
    "id": "TPL-LS", "name": "Beutel", "version": 2,
    "fields": [{"key": "buendelung", "label": "Bündelung", "type": "text", "order": 0}],
}


PRODUKTEINSTELLUNGEN = {"material_types": [{"value": "opp", "label": "OPP"}]}


def _service(firma=FIRMA):
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(firma)
    s.set_translation_data(PRODUKTEINSTELLUNGEN, [])
    s.set_templates_data({"TPL-LS:latest": SCHEMA})
    return s


def _ab_position(**felder):
    pos = {
        "id": "abp-1", "position_number": 1, "article_id": "art-1", "article_name": "Flachbeutel",
        "variant_id": "var-1", "variant_number": "FB2705005943",
        "quantity": 10000, "width": 270, "length": 500, "weight_per_1000": 8.6,
        "material": "opp", "material_thickness": 35,
        "template_id": "TPL-LS", "template_version": 2,
        "template_values": {"buendelung": "200 Stück"},
        "customer_article_number": "6025HS/00",
        "price_per_1000": 98.76, "total_price": 987.6,
    }
    pos.update(felder)
    return pos


def _note(**felder):
    note = {
        "id": "ls-1", "delivery_note_number": "LS-2026-00042",
        "delivery_date": datetime(2025, 1, 6, tzinfo=timezone.utc),
        "is_anonymous": False, "notes": None,
        "items": [{"position_number": 1, "article_name": "Flachbeutel",
                   "variant_number": "FB2705005943", "quantity": 8100, "unit": "Stück",
                   "packing_item_id": "pi-1"}],
    }
    note.update(felder)
    return note


def _kontext(**felder):
    pi = {"id": "pi-1", "article_id": "art-1", "variant_id": "var-1", "quantity_packed": 8100,
          "pack_type": "palette", "palette_type": "euro", "pallet_group_id": "pg-1"}
    kontext = {
        "absender": {"name": "ENOL Folien & Verpackungen", "strasse": "Rapsacker 13",
                     "plz": "23556", "ort": "Lübeck", "land": "Deutschland"},
        "empfaenger": {"name": "Gloriette Fashion GmbH", "strasse": "Kastellstr. 46",
                       "plz": "7551", "ort": "Stegersbach", "land": "Austria"},
        "kopf": {"kunden_nr": "5943", "ust_nr": "ATU69382704", "bestellt_von": "Nora Tamandl",
                 "bestellt_am": datetime(2024, 7, 23), "referenz": "029207"},
        "positionen": [{"zeile": _note()["items"][0], "verpackung": pi,
                        "ab_position": _ab_position(),
                        "produkt": {"id": "art-1", "customs_tariff_number": "39232990"}}],
        "verpackung": [pi],
        "fracht": 0,
    }
    kontext.update(felder)
    return kontext


def _html(note=None, kontext=None, service=None):
    return (service or _service()).generate_delivery_note_html(note or _note(), kontext or _kontext())


def _text(html: str) -> str:
    """Sichtbarer Text, ohne Tags - fuer Reihenfolge-Pruefungen."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


# ---------------------------------------------------------------------------
# Teil 1: Aufbau
# ---------------------------------------------------------------------------

def test_kopf_mit_drei_kaesten():
    text = _text(_html())
    assert "LIEFERSCHEIN" in text
    for erwartet in ("Lieferschein-Nr. : LS-2026-00042", "Lieferschein-Datum : 06.01.2025",
                     "Bestellt von : Nora Tamandl", "Bestellt am : 23.07.2024",
                     "Referenz : 029207", "Kunden-Nr : 5943", "Ust-Nr : ATU69382704"):
        assert erwartet in text, erwartet


def test_leere_felder_bleiben_stehen():
    kontext = _kontext(kopf={"kunden_nr": "5943"})
    text = _text(_html(kontext=kontext))
    for label in ("Bestellt von :", "Bestellt am :", "Referenz :", "Ust-Nr :"):
        assert label in text, label


def test_absender_und_empfaenger():
    html = _html()
    assert "ENOL Folien &amp; Verpackungen /" in html
    assert "Rapsacker 13 • 23556 Lübeck" in html
    text = _text(html)
    assert "Gloriette Fashion GmbH Kastellstr. 46 7551 Stegersbach Austria" in text


def test_position_in_der_reihenfolge_des_musters():
    text = _text(_html())
    reihenfolge = [
        "Pos. Menge Artikelbezeichnung",
        "1 8.100 Flachbeutel Art.-Nr. FB2705005943",
        "270 x 500 mm",
        "OPP 35 µ",
        "Bündelung: 200 Stück",
        "Bestellmenge: 10.000 Stück",
        "Liefermenge: 8.100 Stück",
        "art. 6025HS/00",
        "Nettogewicht/1.000 Stück: 8,6 kg",
        "Warennummer: 39232990",
        "OK",
        "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
        "Foliengewicht: 69,66 kg netto",
        "Versandeinheiten: 1 Europalette",
    ]
    stelle = -1
    for teil in reihenfolge:
        neu = text.find(teil, stelle + 1)
        assert neu > stelle, f"{teil!r} fehlt oder steht an der falschen Stelle"
        stelle = neu


def test_gewicht_steht_nur_einmal():
    """Die Spezifikation der AB traegt "8,6 kg/1000" - auf dem Lieferschein
    steht das Gewicht nur als Nettogewicht-Zeile."""
    html = _html()
    assert "kg/1000" not in html
    assert html.count("8,6 kg") == 1


def test_ok_kaestchen_je_position():
    html = _html(kontext=_kontext(fracht=55.0))
    assert html.count('class="kaestchen"') == 2


def test_keine_preise():
    html = _html(kontext=_kontext(fracht=123.45))
    assert "€" not in html and "123,45" not in html and "98,76" not in html


def test_ohne_kunden_artikelnummer_und_warennummer():
    pos = _kontext()["positionen"][0]
    pos["ab_position"] = _ab_position(customer_article_number=None, weight_per_1000=None)
    pos["produkt"] = {"id": "art-1"}
    text = _text(_html(kontext=_kontext(positionen=[pos])))
    assert "art. " not in text
    assert "Warennummer" not in text and "Nettogewicht" not in text
    assert "Liefermenge: 8.100 Stück" in text
    # Ohne bekanntes Gewicht bleibt das Foliengewicht leer statt "0 kg".
    assert "Foliengewicht: Versandeinheiten:" in text


def test_artikelnummer_aus_dem_produkt():
    """Ohne Nummer an Zeile, Verpackung und AB: die des Artikels im Produkt."""
    pos = _kontext()["positionen"][0]
    pos["zeile"] = dict(pos["zeile"], variant_number=None)
    pos["ab_position"] = _ab_position(variant_number=None)
    pos["produkt"] = {"id": "art-1", "variants": [{"id": "var-1", "article_number_7": "7654321"}]}
    assert "1 8.100 Flachbeutel Art.-Nr. 7654321" in _text(_html(kontext=_kontext(positionen=[pos])))


def test_artikelnummer_unter_dem_namen():
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer steht als eigene Zeile direkt unter dem Produktnamen - fett,
    kleiner, dunkelgrau (`templates/artikelnummer`). Die Bezeichnung bekommt
    die frei werdende Breite."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html()
    thead = html[html.index("<thead>"):html.index("</thead>")]
    assert "Art.-Nr." not in thead and thead.count("</th>") == 4
    assert 'style="width: 72%;">Artikelbezeichnung' in thead
    assert '<tfoot><tr><td colspan="4"></td></tr></tfoot>' in html
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Flachbeutel</div>'
            '<div class="artikelnummer">Art.-Nr. FB2705005943</div><div>270 x 500 mm</div>'
            in html)
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    zeile = html[html.index("<tbody>"):]
    assert zeile[:zeile.index("</tr>")].count("<td") == 4


def test_ohne_artikelnummer_keine_zeile():
    """Ohne Nummer an Zeile, Verpackung, AB und Produkt keine Zeile; die
    Frachtposition traegt keine (vorher "FKD")."""
    pos = _kontext()["positionen"][0]
    pos["zeile"] = dict(pos["zeile"], variant_number=None)
    pos["ab_position"] = _ab_position(variant_number=None)
    pos["produkt"] = {"id": "art-1", "variants": [{"id": "var-1", "article_number_7": ""}]}
    html = _html(kontext=_kontext(positionen=[pos], fracht=80.0))
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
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
    stellen = [text.index(t) for t in ("Flachbeutel", "Art.-Nr. FB2705005943", "270 x 500 mm")]
    assert stellen == sorted(stellen), text[:600]


def test_schmueckung_wie_auf_der_ab():
    pos = _kontext()["positionen"][0]
    pos["ab_position"] = _ab_position(decorations={"material": "100% recycelbar"})
    assert "OPP 35 µ 100% recycelbar" in _text(_html(kontext=_kontext(positionen=[pos])))


def test_einfache_position_ohne_verpackung_und_ab():
    """Ein Lieferschein aus einer Fracht ohne Verpackungspositionen
    (`content_description`) - eine Zeile mit Text und Menge wie bisher."""
    zeile = {"position_number": 1, "article_name": "Palette Muster", "quantity": 1}
    kontext = _kontext(positionen=[{"zeile": zeile}], verpackung=[])
    text = _text(_html(note=_note(items=[zeile]), kontext=kontext))
    assert "1 1 Palette Muster" in text
    assert "Liefermenge" not in text and "Bestellmenge" not in text


# ---------------------------------------------------------------------------
# Fracht, Versandeinheiten, Notiz
# ---------------------------------------------------------------------------

def test_frachtposition_per_spedition():
    """Ohne Artikelnummer: das "FKD" der alten Spalte ist mit ihr entfallen
    (2026-10-22, CLAUDE.md 7)."""
    text = _text(_html(kontext=_kontext(fracht=80.0)))
    assert "2 1 Frachtkosten per Spedition auf Palette" in text
    assert "FKD" not in text


def test_frachtposition_nur_pakete():
    pi = {"id": "pi-1", "pack_type": "paket"}
    text = _text(_html(kontext=_kontext(fracht=12.0, verpackung=[pi])))
    assert "2 1 Frachtkosten per Paketdienst" in text
    assert "auf Palette" not in text


def test_ohne_fracht_keine_frachtposition():
    assert "Frachtkosten" not in _html(kontext=_kontext(fracht=0))


@pytest.mark.parametrize("verpackung,text", [
    ([], ""),
    ([{"id": "a", "pallet_group_id": "g1", "palette_type": "euro"},
      {"id": "b", "pallet_group_id": "g1", "palette_type": "euro"}], "1 Europalette"),
    ([{"id": "a", "pallet_group_id": "g1", "palette_type": "euro"},
      {"id": "b", "pallet_group_id": "g2", "palette_type": "euro"},
      {"id": "c", "pack_type": "paket"}, {"id": "d", "pack_type": "paket"},
      {"id": "e", "pack_type": "paket"}], "2 Europaletten, 3 Pakete"),
    ([{"id": "a", "pack_type": "palette", "palette_type": "einweg"}], "1 Einwegpalette"),
    ([{"id": "a"}, {"id": "b"}], "2 Paletten"),
])
def test_versandeinheiten(verpackung, text):
    from services.pdf_service import versandeinheiten
    assert versandeinheiten(verpackung) == text


def test_notiz_steht_unten_der_automatische_hinweis_nicht():
    from services.logistics_service import AUTO_NOTIZ
    assert "Bemerkung" not in _html(note=_note(notes=f"{AUTO_NOTIZ} (Raben)"))
    text = _text(_html(note=_note(notes="Bitte Rampe 3")))
    assert "Bemerkung: Bitte Rampe 3" in text


# ---------------------------------------------------------------------------
# Logo, Fusszeile, anonymer Lieferschein
# ---------------------------------------------------------------------------

def test_logo_und_fusszeile():
    html = _html()
    assert f'src="{LOGO}"' in html
    assert "Chefin Muster" in html and "IBAN: DE00 1234" in html


def test_anonym_ohne_logo_ohne_fusszeile_ohne_hinweis():
    note = _note(is_anonymous=True)
    kontext = _kontext(absender={"name": "Handel Neutral GmbH", "strasse": "Postfach 1",
                                 "plz": "12345", "ort": "Irgendwo"})
    html = _html(note=note, kontext=kontext)
    assert "data:image/png" not in html
    assert "Chefin Muster" not in html and "IBAN" not in html and "ENOL" not in html
    assert "ANONYM" not in html.upper()
    assert "Handel Neutral GmbH /</span> Postfach 1 • 12345 Irgendwo" in html
    assert 'class="firma"' not in html


# ---------------------------------------------------------------------------
# Escaping
# ---------------------------------------------------------------------------

def test_nutzertexte_werden_escaped():
    zeile = {"position_number": 1, "article_name": f"Beutel{FETT}", "variant_number": f"V{FETT}",
             "quantity": 100, "notes": f"Notiz{FETT}", "packing_item_id": "pi-1"}
    pos = {"zeile": zeile, "verpackung": {"id": "pi-1"},
           "ab_position": _ab_position(customer_article_number=f"K{FETT}",
                                       template_values={"buendelung": f"B{FETT}"}),
           "produkt": {"id": "art-1", "customs_tariff_number": f"1{FETT}"}}
    kontext = _kontext(
        positionen=[pos],
        absender={"name": f"Firma{FETT}", "strasse": f"S{FETT}"},
        empfaenger={"name": f"Kunde{FETT}", "strasse": f"Str{FETT}", "land": f"L{FETT}"},
        kopf={"kunden_nr": f"K{FETT}", "ust_nr": f"U{FETT}", "bestellt_von": f"Von{FETT}",
              "referenz": f"Ref{FETT}"},
    )
    html = _html(note=_note(delivery_note_number=f"LS{FETT}", notes=f"Bemerkung{FETT}",
                            items=[zeile]), kontext=kontext)
    assert FETT not in html
    for wert in ("Beutel", "V", "Notiz", "K", "B", "1", "Firma", "S", "Kunde", "Str", "L",
                 "U", "Von", "Ref", "LS", "Bemerkung"):
        assert f"{wert}{FETT_ESC}" in html, wert
    assert f'<div class="artikelnummer">Art.-Nr. V{FETT_ESC}</div>' in html


# ---------------------------------------------------------------------------
# Teil 2: Zuordnung und Absender (logistics_service)
# ---------------------------------------------------------------------------

def test_zuordnung_ueber_die_packing_item_id():
    from services.logistics_service import lieferschein_zuordnung
    pis = [{"id": "a", "position_number": 1, "article_name": "X"},
           {"id": "b", "position_number": 1, "article_name": "X"}]
    items = [{"position_number": 1, "article_name": "X", "packing_item_id": "b"},
             {"position_number": 1, "article_name": "X", "packing_item_id": "a"}]
    assert [pi["id"] for pi in lieferschein_zuordnung(items, pis)] == ["b", "a"]


def test_zuordnung_altbestand_eindeutig():
    from services.logistics_service import lieferschein_zuordnung
    pis = [{"id": "a", "position_number": 1, "article_name": "X", "variant_number": "111"},
           {"id": "b", "position_number": 1, "article_name": "Y", "variant_number": "222"}]
    items = [{"position_number": 1, "article_name": "Y", "variant_number": "222"},
             {"position_number": 1, "article_name": "X", "variant_number": "111"}]
    assert [pi["id"] for pi in lieferschein_zuordnung(items, pis)] == ["b", "a"]


def test_zuordnung_altbestand_mehrdeutig_bleibt_leer():
    """Zwei Bestellungen, beide Position 1, gleiches Produkt und gleiche
    Nummer: geraten wird nicht."""
    from services.logistics_service import lieferschein_zuordnung
    pis = [{"id": "a", "position_number": 1, "article_name": "X"},
           {"id": "b", "position_number": 1, "article_name": "X"}]
    assert lieferschein_zuordnung([{"position_number": 1, "article_name": "X"}], pis) == [None]


def test_absender_aus_den_firmendaten():
    from services.logistics_service import absender_aus_firmendaten
    assert absender_aus_firmendaten({"company_name": "ENOL", "legal_form": "GmbH", "street": "Rapsacker 13",
                                     "postal_code": "23556", "city": "Lübeck", "country": "Deutschland"}) == {
        "sender_name": "ENOL GmbH", "sender_address": "Rapsacker 13", "sender_zip": "23556",
        "sender_city": "Lübeck", "sender_country": "Deutschland"}
    assert set(absender_aus_firmendaten(None).values()) == {None}


def test_kein_db_settings_mehr():
    """Die Sammlung `settings` gab es nie - beide Erzeuger lasen daraus."""
    backend = Path(__file__).resolve().parents[1]
    for datei in (backend / "routes" / "logistics.py", backend / "services" / "logistics_service.py"):
        assert "db.settings." not in datei.read_text(encoding="utf-8"), datei.name


# ---------------------------------------------------------------------------
# Teil 3: die neuen Felder an den Modellen
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("wert,ergebnis", [
    ("39232990", "39232990"), ("  3923 29 90 ", "3923 29 90"), ("", None), ("   ", None),
    (None, None), (39232990, "39232990"),
    # Freitext seit 2026-10-21 (CLAUDE.md 5.15): Kuerzel und Zeichen erlaubt.
    ("PE 3923 21 00", "PE 3923 21 00"), (" Kraft 4819 30 00 ", "Kraft 4819 30 00"),
    ("3923-29-90", "3923-29-90"), ("x" * 40, "x" * 40),
])
def test_warennummer_gueltig(wert, ergebnis):
    from models import ArticleCreate
    assert ArticleCreate(name="P", customs_tariff_number=wert).customs_tariff_number == ergebnis


@pytest.mark.parametrize("wert", ["x" * 41, "3923\t29", "3923\n29", "3923​29",
                                  True, 3.5, ["3923"]])
def test_warennummer_ungueltig(wert):
    from models import ArticleCreate
    with pytest.raises(ValidationError):
        ArticleCreate(name="P", customs_tariff_number=wert)


def test_warennummer_im_lesemodell_ungeprueft():
    """Das Lesemodell prueft nicht - ein Altwert darf die Liste nicht reissen."""
    from models import Article
    assert Article(name="P", customs_tariff_number="alt-1").customs_tariff_number == "alt-1"


def _pos(**felder):
    return dict({"position_number": 1, "article_id": "a", "article_name": "P"}, **felder)


@pytest.mark.parametrize("wert,ergebnis", [
    ("6025HS/00", "6025HS/00"), ("  KD 4711 ", "KD 4711"), ("", None), (None, None),
    ("x" * 60, "x" * 60),
])
def test_kunden_artikelnummer_gueltig(wert, ergebnis):
    from models import SalesQuoteItemCreate
    assert SalesQuoteItemCreate(**_pos(customer_article_number=wert)).customer_article_number == ergebnis


@pytest.mark.parametrize("wert", ["x" * 61, {"a": 1}, ["x"]])
def test_kunden_artikelnummer_ungueltig(wert):
    from models import SalesQuoteItemCreate
    with pytest.raises(ValidationError):
        SalesQuoteItemCreate(**_pos(customer_article_number=wert))


def test_kunden_artikelnummer_im_lesemodell():
    from models.sales import QuoteItem
    item = QuoteItem(position_number=1, article_id="a", article_name="P", quantity=1,
                     unit_price=0, total_price=0, customer_article_number="K-1")
    assert item.customer_article_number == "K-1"


def test_kunden_artikelnummer_wandert_ins_angebot():
    """`build_quote_item` uebernimmt sie - Direktanlage und Positionen-Endpunkt."""
    from routes.sales import _QUOTE_ITEM_COPIED_FIELDS
    assert "customer_article_number" in _QUOTE_ITEM_COPIED_FIELDS


def test_kunden_artikelnummer_nicht_auf_ab_und_rechnung():
    """Nur der Lieferschein zeigt sie (eigene Entscheidung, CLAUDE.md 5.15)."""
    s = _service()
    ab = {"confirmation_number": "AB-1", "items": [_ab_position()],
          "subtotal": 1, "tax_amount": 0, "total_amount": 1}
    assert "6025HS/00" not in s.generate_order_confirmation_html(ab, {"company": "K"})
    rechnung = {"invoice_number": "AR-1", "invoice_date": "2026-01-01", "due_date": "2026-01-31",
                "items": [_ab_position()]}
    assert "6025HS/00" not in s.generate_invoice_html(rechnung, {"company": "K"})


# ---------------------------------------------------------------------------
# Teil 4: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Lieferschein")
    yield d
    d.aufraeumen()


@pytest.fixture(scope="module")
def kette(daten):
    s = daten.s
    firma = s.get(f"{BASE_URL}/api/company-settings", timeout=30)
    assert firma.status_code == 200, firma.text
    produkt = daten.artikel(customs_tariff_number=" 3923 2990 ")
    assert produkt["customs_tariff_number"] == "3923 2990"
    lieferant = daten.lieferant()
    kunde = daten.kunde(vat_id="ATU69382704")
    position = daten.position(produkt, purchase_price_per_1000=80.0, supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], weight_per_1000=8.6,
                              customer_article_number="  KD-4711/00 ")
    vorgang = daten.lieferkette(kunde=kunde, positionen=[position], laufzettel={
        "contact_person": "Nora Tamandl", "customer_reference": f"REF-{uuid.uuid4().hex[:4]}"})
    vorgang["firma"] = firma.json()
    vorgang["produkt"] = produkt
    return vorgang


@api
def test_api_kunden_artikelnummer_bis_in_die_ab(kette):
    assert kette["angebot"]["items"][0]["customer_article_number"] == "KD-4711/00"
    assert kette["ab"]["items"][0]["customer_article_number"] == "KD-4711/00"


@api
def test_api_lieferschein_traegt_packing_item_id_und_absender(daten, kette):
    ls = daten.lesen(f"/api/delivery-notes/{kette['lieferschein_id']}")
    ids = {p["id"] for p in kette["verpackung"]}
    assert {i["packing_item_id"] for i in ls["items"]} == ids
    firma = kette["firma"]
    erwartet = f"{firma.get('company_name') or ''} {firma.get('legal_form') or ''}".strip() or None
    assert ls["sender_name"] == erwartet
    assert ls["sender_address"] == (firma.get("street") or None)


@api
def test_api_pdf(daten, kette):
    r = daten.s.get(f"{BASE_URL}/api/delivery-notes/{kette['lieferschein_id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline;")
    assert daten.lesen(f"/api/delivery-notes/{kette['lieferschein_id']}")["status"] == "gedruckt"

    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    # Ohne Leerraum vergleichen: die Textextraktion setzt Leerzeichen nach
    # der Laufweite ("Nora T amandl"), nicht nach dem Satz.
    text = re.sub(r"\s+", "", text)
    for erwartet in ("LIEFERSCHEIN", "art. KD-4711/00", "Warennummer: 3923 2990",
                     "Bestellmenge: 5.000 Stück", "Liefermenge: 5.000 Stück",
                     "Nettogewicht/1.000 Stück: 8,6 kg", "Bestellt von :Nora Tamandl",
                     "Ust-Nr :ATU69382704", f"Kunden-Nr :{kette['kunde']['customer_number']}",
                     "Foliengewicht: 43 kg netto", "Versandeinheiten: 1 Europalette"):
        assert re.sub(r"\s+", "", erwartet) in text, erwartet
    assert "€" not in text and "None" not in text
    # die Artikelnummer der AB-Position direkt unter dem Produktnamen, vor den
    # Massen (CLAUDE.md 7)
    nummer = kette["ab"]["items"][0].get("variant_number")
    assert nummer
    stellen = [text.index(re.sub(r"\s+", "", t))
               for t in (kette["produkt"]["name"], f"Art.-Nr. {nummer}", "100 x 200 mm")]
    assert stellen == sorted(stellen), stellen


@api
def test_api_warennummer_wird_geprueft(daten, kette):
    produkt = daten.lesen(f"/api/articles/{kette['produkt']['id']}")
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", timeout=30,
                    json={**produkt, "customs_tariff_number": "3923 29" * 6})
    assert r.status_code == 422, r.text
    r = daten.s.put(f"{BASE_URL}/api/articles/{produkt['id']}", timeout=30,
                    json={**produkt, "customs_tariff_number": ""})
    assert r.status_code == 200, r.text
    assert r.json()["article"]["customs_tariff_number"] is None


@api
def test_api_kunden_artikelnummer_im_put(daten):
    angebot = daten.lesen(f"/api/sales-quotes/{daten.angebot()['id']}")
    pfad = f"{BASE_URL}/api/sales-quotes/{angebot['id']}"
    items = angebot["items"]
    r = daten.s.put(pfad, json={"items": [dict(items[0], customer_article_number="x" * 61)]}, timeout=30)
    assert r.status_code == 422, r.text
    r = daten.s.put(pfad, json={"items": [dict(items[0], customer_article_number="  K-1 ")]}, timeout=30)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/sales-quotes/{angebot['id']}")["items"][0]["customer_article_number"] == "K-1"

    ab = daten.auftragsbestaetigung(angebot["id"])
    assert ab["items"][0]["customer_article_number"] == "K-1"
    r = daten.s.put(f"{BASE_URL}/api/order-confirmations/{ab['id']}", timeout=30,
                    json={"items": [dict(ab["items"][0], customer_article_number=" ")]})
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/order-confirmations/{ab['id']}")["items"][0]["customer_article_number"] is None
