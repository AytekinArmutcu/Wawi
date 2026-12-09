"""Gutschrift-PDF "Rechnungskorrektur" nach dem Muster der Betreiberin
(CLAUDE.md 5.6d).

Teil 1 sind Unit-Tests auf `PDFService.generate_credit_note_html` - das HTML
entsteht auch ohne Pango. Teil 2 prueft die neuen Felder an den Modellen,
Teil 3 den Weg der Kunden-Artikelnummer bis zur Rechnungsposition, Teil 4 die
ZUGFeRD-Huelle (positiv, im Container), Teil 5 den Weg durch die API.
"""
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
    "id": "TPL-GS", "name": "Beutel", "version": 1,
    "fields": [{"key": "buendelung", "label": "Bündelung", "type": "text", "order": 0}],
}

KUNDE = {
    "id": "k-1", "company": "Storopack Deutschland GmbH & Co.KG", "customer_number": "7050",
    "vat_id": "DE172155500",
    "billing_address": {"street": "Untere Rietstr. 30", "postal_code": "72555",
                        "city": "Metzingen", "country": "Deutschland"},
}


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    s.set_company_info(FIRMA)
    s.set_translation_data({"material_types": [{"value": "ldpe", "label": "LDPE"}]}, [])
    s.set_templates_data({"TPL-GS:latest": SCHEMA})
    s.set_cliche_multipliers({})
    return s


def _position(**felder):
    pos = {
        "id": "gp-1", "invoice_item_id": "rp-1", "article_id": "art-1",
        "article_name": "Headerbeutel", "article_number": "SB1003507050",
        "quantity": 200, "price_per_1000": 116.03, "total_price": 23.21, "tax_rate": 19,
        "width": 100, "length": 350, "material": "ldpe", "material_thickness": 90,
        "weight_per_1000": 9.152, "template_id": "TPL-GS",
        "template_values": {"buendelung": "100 Stück auf Konen"},
        "customer_article_number": "189580",
        "invoiced_quantity": 47600, "actual_quantity": 47400,
    }
    pos.update(felder)
    return pos


def _gutschrift(**felder):
    gs = {
        "credit_note_number": "GS-2026-00012", "credit_date": datetime(2026, 10, 13, tzinfo=timezone.utc),
        "original_invoice_id": "r-1", "original_invoice_number": "AR-2026-00007",
        "reason": "cancellation", "reason_description": "Fehlmenge laut Wareneingang.",
        "settlement_type": "verrechnung", "items": [_position()],
    }
    gs.update(felder)
    return gs


def _kontext(**felder):
    """Rechnung ueber die gelieferte Menge (47.600), bestellt waren laut AB
    50.000 (`bestellmengen`, wie `bestellmengen_der_rechnung` sie liefert)."""
    rechnung = {"invoice_number": "AR-2026-00007", "invoice_date": "2026-09-29T00:00:00",
                "delivery_terms": None,
                "items": [{"id": "rp-1", "article_name": "Headerbeutel",
                           "article_number": "SB1003507050", "quantity": 47600}]}
    rechnung.update(felder)
    return {"rechnung": rechnung, "produkte": {"art-1": {"customs_tariff_number": "3923 21 00"}},
            "bestellmengen": {"rp-1": 50000}}


def _html(gs=None, kunde=KUNDE, kontext=None):
    return _service().generate_credit_note_html(gs or _gutschrift(), kunde,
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
    assert "RECHNUNGSKORREKTUR" in text
    assert html.count('<td class="kasten') == 3
    assert "Gutschrifts-Nr. : GS-2026-00012" in text
    assert "Gutschrift-Datum : 13.10.2026" in text
    assert "zu unserer Rechnung AR-2026-00007 v. 29.09.2026" in text
    assert "Kunden-Nr. : 7050" in text
    assert "USt-Nr. : DE172155500" in text


def test_ust_nr_faellt_auf_die_steuernummer_zurueck():
    kunde = {**KUNDE, "vat_id": None, "tax_number": "22/815/0815"}
    assert "USt-Nr. : 22/815/0815" in _text(_html(kunde=kunde))


def test_kopf_wie_die_rechnung():
    html = _html()
    assert 'class="kopf"' in html and "running(kopf)" in html and LOGO in html
    assert '<span class="firma">ENOL Folien &amp; Verpackungen /</span> Rapsacker 13 • 23556 Lübeck' in html
    text = _text(html)
    assert "Storopack Deutschland GmbH &amp; Co.KG Untere Rietstr. 30 72555 Metzingen" in text
    # Tabellenkopf wie die Rechnung, im thead (wiederholt sich je Seite);
    # keine Spalte "Art.-Nr." mehr (CLAUDE.md 7, seit 2026-10-22)
    thead = html[html.index("<thead>"):html.index("</thead>")]
    for spalte in ("Pos.", "Menge", "Artikelbezeichnung", "Preis/1.000", "Gesamtpreis"):
        assert spalte in thead
    assert "Art.-Nr." not in thead and thead.count("</th>") == 5


def test_positionstext_in_der_reihenfolge_des_musters():
    text = _text(_html())
    erwartet = [
        "Gutschrift zu unserer Rechnung AR-2026-00007 v. 29.09.2026",
        "Headerbeutel", "Art.-Nr. SB1003507050", "100 x 350 mm", "LDPE 90 µ",
        "Bündelung: 100 Stück auf Konen",
        "Bestellmenge: 50.000 Stück",
        "Liefermenge laut Rechnung: 47.600 Stück", "tatsächliche Liefermenge: 47.400 Stück",
        "Ihre Art.-Nr.: 189580",
        "Nettogewicht/1.000 Stück: 9,152 kg", "Warennummer: 3923 21 00",
    ]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen), stellen
    # die Gewichtszeile der Spezifikation steht nicht zusaetzlich da
    assert "kg/1000" not in text
    assert "Ch.-Nr" not in text


def test_artikelnummer_unter_dem_namen():
    """Entscheidung vom 2026-10-22 (CLAUDE.md 7): keine Spalte "Art.-Nr." mehr,
    die Nummer steht als eigene Zeile direkt unter dem Produktnamen - fett,
    kleiner, dunkelgrau (`templates/artikelnummer`). Daneben bleibt die
    Kunden-Artikelnummer ("Ihre Art.-Nr.: 189580") weiter unten stehen."""
    from services.templates.artikelnummer import ARTIKELNUMMER_CSS
    html = _html()
    # der Name fett, die Nummer darunter, die Spezifikation normal
    assert ('<div class="produktname">Headerbeutel</div>'
            '<div class="artikelnummer">Art.-Nr. SB1003507050</div><div>100 x 350 mm</div>'
            in html)
    assert ".produktname { font-weight: 700; }" in html
    assert ARTIKELNUMMER_CSS in html and 'class="artnr"' not in html
    # Pos., Menge, Bezeichnung, Preis, Gesamtpreis - fuenf Zellen je Zeile
    zeile = html[html.index("<tbody>"):]
    zeile = zeile[:zeile.index("</tr>")]
    assert zeile.count("<td") == 5


def test_ohne_artikelnummer_keine_zeile():
    """Auch nicht aus der Rechnungsposition: hat keine der beiden eine Nummer,
    gibt es keine Zeile. Klischee- und Frachtzeile tragen nie eine."""
    kontext = _kontext()
    kontext["rechnung"]["items"][0]["article_number"] = ""
    html = _html(_gutschrift(items=[_position(article_number=None, cliche_costs=40.0,
                                              color_count="2", customer_article_number=None)],
                             transport_costs=20), kontext=kontext)
    assert 'class="artikelnummer"' not in html and "Art.-Nr." not in html
    assert "Klischeekosten pro Farbe zu Headerbeutel" in html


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
    stellen = [text.index(t) for t in ("Headerbeutel", "Art.-Nr. SB1003507050", "100 x 350 mm")]
    assert stellen == sorted(stellen), text[:600]


def test_bestellmenge_aus_der_ab_nicht_aus_der_rechnungsmenge():
    """Die Gutschriftsposition traegt die gutgeschriebene Menge, ihre
    Rechnungsposition (`invoice_item_id`) die gelieferte; bestellt ist, was
    `bestellmengen` aus der AB sagt."""
    text = _text(_html())
    assert "Bestellmenge: 50.000 Stück" in text
    assert "Bestellmenge: 47.600" not in text
    ohne_treffer = _gutschrift(items=[_position(invoice_item_id="gibt-es-nicht")])
    assert "Bestellmenge" not in _text(_html(ohne_treffer))


def test_ohne_zuordnung_in_der_ab_keine_bestellmenge():
    """Kein Rueckfall auf die Menge der Rechnungsposition."""
    kontext = _kontext()
    kontext["bestellmengen"] = {}
    assert "Bestellmenge" not in _text(_html(kontext=kontext))


def test_altbestand_ohne_verweis_nur_eindeutig():
    alt = _gutschrift(items=[_position(invoice_item_id=None)])
    assert "Bestellmenge: 50.000 Stück" in _text(_html(alt))
    zweimal = _kontext()
    zweimal["rechnung"]["items"].append(dict(zweimal["rechnung"]["items"][0], id="rp-2"))
    assert "Bestellmenge" not in _text(_html(alt, kontext=zweimal))


def test_altbestand_ohne_spezifikation_nimmt_sie_aus_der_rechnungsposition():
    """Der alte Dialog kopierte nur Name, Menge und Preis."""
    kontext = _kontext()
    kontext["rechnung"]["items"][0].update(width=120, length=300, material="ldpe")
    alt = {"article_name": "Headerbeutel", "article_number": "SB1003507050",
           "quantity": 200, "price_per_1000": 116.03, "total_price": 23.21, "tax_rate": 19}
    text = _text(_html(_gutschrift(items=[alt]), kontext=kontext))
    assert "120 x 300 mm" in text and "LDPE" in text
    assert "-23,21 EUR" in text


@pytest.mark.parametrize("laut,tatsaechlich", [(47600, None), (None, 47400), (None, None)])
def test_liefermengen_nur_wenn_beide_gesetzt(laut, tatsaechlich):
    gs = _gutschrift(items=[_position(invoiced_quantity=laut, actual_quantity=tatsaechlich)])
    text = _text(_html(gs))
    assert "Liefermenge laut Rechnung" not in text
    assert "tatsächliche Liefermenge" not in text


def test_liefermenge_null_ist_gesetzt():
    gs = _gutschrift(items=[_position(invoiced_quantity=5000, actual_quantity=0)])
    assert "tatsächliche Liefermenge: 0 Stück" in _text(_html(gs))


def test_ohne_kunden_artikelnummer_gewicht_und_warennummer_keine_zeilen():
    gs = _gutschrift(items=[_position(customer_article_number=None, weight_per_1000=None,
                                      article_id="art-ohne")])
    text = _text(_html(gs))
    assert "Art.Nr." not in text and "Nettogewicht" not in text and "Warennummer" not in text


def test_negativ_nur_in_der_anzeige():
    gs = _gutschrift()
    text = _text(_html(gs))
    assert " -200 " in f" {text} "
    assert "116,03 EUR" in text and "-116,03" not in text   # Preis bleibt positiv
    assert "-23,21 EUR" in text
    assert "Nettobetrag -23,21 EUR" in text
    assert "zzgl. MwSt (19%) -4,41 EUR" in text
    assert "Endbetrag -27,62 EUR" in text
    # gespeichert bleibt alles positiv
    assert gs["items"][0]["quantity"] == 200 and gs["items"][0]["total_price"] == 23.21


def test_summen_kommen_aus_utils_tax():
    from services.templates.credit_note import minus_betrag
    from utils.tax import document_totals
    gs = _gutschrift(items=[_position(), _position(id="gp-2", quantity=1000, total_price=116.03,
                                                    tax_rate=7)],
                     transport_costs=50)
    netto, steuer, brutto, _ = document_totals(gs["items"], KUNDE, {}, transport_costs=50)
    text = _text(_html(gs))
    assert f"Nettobetrag {minus_betrag(netto)}" in text
    assert f"Endbetrag {minus_betrag(brutto)}" in text
    assert "zzgl. MwSt (19%)" in text and "zzgl. MwSt (7%)" in text


def test_steuerfreier_kunde_mit_hinweis():
    kunde = {**KUNDE, "is_vat_free": True,
             "billing_address": {**KUNDE["billing_address"], "country": "Niederlande"}}
    text = _text(_html(kunde=kunde))
    assert "Steuerfreie innergemeinschaftliche Lieferung" in text
    assert "Endbetrag -23,21 EUR" in text


def test_klischee_und_fracht_negativ():
    gs = _gutschrift(items=[_position(cliche_costs=60.0, color_count="2")],
                     transport_costs=35.5, transport_provider="Spedition Nord")
    text = _text(_html(gs))
    assert "Klischeekosten pro Farbe zu Headerbeutel" in text
    assert "60,00 EUR -60,00 EUR" in text
    assert "Frachtkosten" in text and "Spedition Nord" in text
    assert "35,50 EUR -35,50 EUR" in text
    # Menge der Zusatzzeilen ebenfalls mit Minus
    assert text.count(" -1 ") == 2


def test_kein_minus_null():
    from services.templates.credit_note import minus_betrag, minus_menge
    assert minus_betrag(0) == "0,00 EUR" and minus_betrag(None) == "0,00 EUR"
    assert minus_menge(0) == "0" and minus_menge(47600) == "-47.600"
    assert minus_betrag(1234.5) == "-1.234,50 EUR"
    # nie doppelt negiert: der Storno fuehrt die Menge seit 2026-10-21 negativ
    assert minus_menge(-47600) == "-47.600"


@pytest.mark.parametrize("art,wort", [("verrechnung", "Zur Verrechnung"), ("auszahlung", "Auszahlung")])
def test_zahlungsart_je_verrechnungsart(art, wort):
    assert f"Zahlungsart: {wort}" in _text(_html(_gutschrift(settlement_type=art)))


def test_lieferung_aus_der_rechnung_sonst_strich():
    assert "Lieferung: ------------" in _text(_html())
    mit = _text(_html(kontext=_kontext(delivery_terms="frei Haus Metzingen")))
    assert "Lieferung: frei Haus Metzingen" in mit


def test_seitenende_wie_die_rechnung():
    text = _text(_html())
    erwartet = ["Das Leistungsdatum entspricht dem Rechnungsdatum.", "Lieferung:", "Zahlungsart:",
                "Es gelten unsere allgemeinen Verkaufs-, Lieferungs- und Zahlungsbedingungen.",
                "Sämtliche Ware bleibt bis zur vollständigen Bezahlung unser Eigentum.",
                "Nettobetrag", "Endbetrag"]
    stellen = [text.index(e) for e in erwartet]
    assert stellen == sorted(stellen)


def test_begruendung_unter_den_positionen_ohne_grund():
    html = _html()
    text = _text(html)
    assert html.index("Fehlmenge laut Wareneingang.") > html.index("</tbody>")
    assert text.index("Fehlmenge laut Wareneingang.") < text.index("Das Leistungsdatum")
    assert "cancellation" not in html and "Grund" not in text
    ohne = _text(_html(_gutschrift(reason_description=None)))
    assert "Fehlmenge" not in ohne


def test_fusszeile_ist_die_der_rechnung():
    from services.templates import credit_note, invoice
    assert "fusszeile(" in Path(invoice.__file__).read_text(encoding="utf-8")
    assert "from .invoice import fusszeile" in Path(credit_note.__file__).read_text(encoding="utf-8")
    html = _html()
    assert "running(fuss)" in html
    for teil in ("Sparkasse Holstein", "IBAN: DE00 1234", "Geschäftsführer: Chefin Muster",
                 "USt-ID-Nr: DE814544356"):
        assert teil in html


def test_escaping():
    gs = _gutschrift(reason_description=f"Begruendung{FETT}", credit_note_number=f"GS{FETT}",
                     items=[_position(article_name=f"Beutel{FETT}", article_number=f"A{FETT}",
                                      customer_article_number=f"K{FETT}")],
                     transport_costs=10, transport_provider=f"Spedi{FETT}")
    kunde = {**KUNDE, "company": f"Kunde{FETT}", "customer_number": f"7{FETT}", "vat_id": f"DE{FETT}"}
    kontext = _kontext(invoice_number=f"AR{FETT}", delivery_terms=f"frei{FETT}")
    kontext["produkte"]["art-1"]["customs_tariff_number"] = f"39{FETT}"
    html = _service().generate_credit_note_html(gs, kunde, kontext)
    assert FETT not in html
    assert html.count(FETT_ESC) >= 10
    assert f'<div class="artikelnummer">Art.-Nr. A{FETT_ESC}</div>' in html


def test_ohne_kontext_entsteht_der_beleg():
    text = _text(_service().generate_credit_note_html(_gutschrift(), KUNDE))
    assert "zu unserer Rechnung AR-2026-00007" in text
    assert "Endbetrag -27,62 EUR" in text
    assert "Bestellmenge" not in text


def test_kunden_artikelnummer_nicht_auf_der_rechnung():
    """Sie laeuft mit der Rechnungsposition, gedruckt wird sie dort nicht."""
    rechnung = {"invoice_number": "AR-1", "invoice_date": "2026-01-01", "due_date": "2026-01-31",
                "items": [_position(customer_article_number="KD-4711")]}
    assert "KD-4711" not in _service().generate_invoice_html(rechnung, KUNDE)


# ---------------------------------------------------------------------------
# Teil 2: Modelle
# ---------------------------------------------------------------------------

def _gs_position(**felder):
    from models.invoice import CreditNoteItemCreate
    return CreditNoteItemCreate(article_name="P", quantity=200, price_per_1000=1, **felder)


@pytest.mark.parametrize("wert,ergebnis", [
    (47600, 47600), (0, 0), ("47400", 47400), (" 12 ", 12), (100.0, 100),
    (None, None), ("", None), ("  ", None),
])
def test_liefermengen_gueltig(wert, ergebnis):
    pos = _gs_position(invoiced_quantity=wert, actual_quantity=wert)
    assert pos.invoiced_quantity == ergebnis and pos.actual_quantity == ergebnis


@pytest.mark.parametrize("wert", [-1, "-5", "viele", "12a", 1.5, True, [1], {"a": 1}])
@pytest.mark.parametrize("feld", ["invoiced_quantity", "actual_quantity"])
def test_liefermengen_ungueltig(feld, wert):
    with pytest.raises(ValidationError):
        _gs_position(**{feld: wert})


def test_gutschriftsposition_traegt_jedes_angenommene_feld():
    """Was `CreditNoteItemCreate` annimmt, muss `CreditNoteItem` speichern
    koennen - `create_credit_note` reicht `item.dict()` durch."""
    from models.invoice import CreditNoteItem, CreditNoteItemCreate, InvoiceItem, InvoiceItemCreate
    assert set(CreditNoteItemCreate.model_fields) <= set(CreditNoteItem.model_fields)
    assert set(InvoiceItemCreate.model_fields) <= set(InvoiceItem.model_fields)
    pos = _gs_position(invoiced_quantity=5, actual_quantity=3, invoice_item_id="rp-1",
                       customer_article_number="K-1", total_price=0.2)
    gespeichert = CreditNoteItem(**pos.model_dump())
    assert (gespeichert.invoiced_quantity, gespeichert.actual_quantity,
            gespeichert.invoice_item_id, gespeichert.customer_article_number) == (5, 3, "rp-1", "K-1")


def test_die_rechnung_bekommt_die_liefermengen_nicht():
    from models.invoice import CreditNote, CreditNoteCreate, InvoiceItem, InvoiceItemCreate
    for modell in (InvoiceItem, InvoiceItemCreate):
        assert "invoiced_quantity" not in modell.model_fields
        assert "actual_quantity" not in modell.model_fields
    assert CreditNote.model_fields["items"].annotation.__args__[0].__name__ == "CreditNoteItem"
    assert CreditNoteCreate.model_fields["items"].annotation.__args__[0].__name__ == "CreditNoteItemCreate"


def test_create_credit_note_baut_die_gutschriftsposition():
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    start = quelle.index("async def create_credit_note(")
    rumpf = quelle[start:quelle.index("\n@router", start)]
    assert "CreditNoteItem(**item_dict)" in rumpf


@pytest.mark.parametrize("wert,ergebnis", [(" 189580 ", "189580"), ("", None), (None, None)])
def test_kunden_artikelnummer_an_der_rechnungsposition(wert, ergebnis):
    from models.invoice import InvoiceItemCreate
    assert InvoiceItemCreate(customer_article_number=wert).customer_article_number == ergebnis


def test_kunden_artikelnummer_zu_lang():
    from models.invoice import InvoiceItemCreate
    with pytest.raises(ValidationError):
        InvoiceItemCreate(customer_article_number="x" * 61)


# ---------------------------------------------------------------------------
# Teil 3: die Kunden-Artikelnummer laeuft bis zur Rechnungsposition
# ---------------------------------------------------------------------------

class _Sammlung:
    """Eine Collection fuer `find_one` - nur so viel MongoDB, wie der Helfer
    braucht."""

    def __init__(self, dokumente):
        self.dokumente = dokumente
        self.anfragen = []

    async def find_one(self, filter_, projektion=None):
        self.anfragen.append(filter_)
        return next((dict(d) for d in self.dokumente if d.get("id") == filter_.get("id")), None)


class _Db:
    def __init__(self, abs_=(), angebote=()):
        self.order_confirmations = _Sammlung(list(abs_))
        self.sales_quotes = _Sammlung(list(angebote))


def _bestellmengen(db, rechnung):
    import asyncio
    from routes.helpers import bestellmengen_der_rechnung
    return asyncio.run(bestellmengen_der_rechnung(db, rechnung))


AB = {"id": "ab-1", "items": [
    {"position_number": 1, "quote_position_number": 1, "article_id": "art-1",
     "quantity": 50000, "selected_quantity": 25000},
    {"position_number": 2, "quote_position_number": 2, "article_id": "art-2", "quantity": 8000},
    {"position_number": 3, "quote_position_number": 3, "article_id": "art-2", "quantity": 9000},
]}


def test_bestellmenge_ueber_die_angebotsposition_mit_freigegebener_staffel():
    rechnung = {"order_confirmation_id": "ab-1", "items": [
        {"id": "r1", "quote_position_number": 1, "article_id": "art-1", "quantity": 24100},
        {"id": "r2", "quote_position_number": 3, "article_id": "art-2", "quantity": 9000},
    ]}
    assert _bestellmengen(_Db([AB]), rechnung) == {"r1": 25000, "r2": 9000}


def test_bestellmenge_rueckfaelle_positionsnummer_und_eindeutige_artikel_id():
    rechnung = {"order_confirmation_id": "ab-1", "items": [
        {"id": "r1", "position_number": 2, "article_id": "art-2"},   # ueber die Positionsnummer
        {"id": "r2", "article_id": "art-1"},                        # eindeutige Artikel-ID
        {"id": "r3", "article_id": "art-2"},                        # zweimal da: keine
        {"id": "r4", "article_id": "art-9"},                        # gar nicht da: keine
        {"article_id": "art-1"},                                     # ohne ID: kein Schluessel
    ]}
    assert _bestellmengen(_Db([AB]), rechnung) == {"r1": 8000, "r2": 25000}


def test_bestellmenge_ohne_ab_aus_dem_angebot():
    angebot = {"id": "q-1", "items": [{"position_number": 1, "article_id": "art-1", "quantity": 12000}]}
    db = _Db([], [angebot])
    rechnung = {"sales_quote_id": "q-1", "items": [{"id": "r1", "article_id": "art-1"}]}
    assert _bestellmengen(db, rechnung) == {"r1": 12000}
    # AB-ID gesetzt, aber die AB gibt es nicht mehr: dann das Angebot
    rechnung["order_confirmation_id"] = "weg"
    assert _bestellmengen(db, rechnung) == {"r1": 12000}


def test_bestellmenge_ohne_vorgang_leer():
    assert _bestellmengen(_Db([AB]), {"items": [{"id": "r1", "article_id": "art-1"}]}) == {}
    assert _bestellmengen(_Db(), {"order_confirmation_id": "ab-1",
                                  "items": [{"id": "r1", "article_id": "art-1"}]}) == {}
    assert _bestellmengen(_Db([AB]), None) == {}


def test_kunden_artikelnummern_pruefen():
    from fastapi import HTTPException
    from routes.helpers import kunden_artikelnummern_pruefen
    items = [{"customer_article_number": " K-1 "}, {"customer_article_number": ""}, {"x": 1}, "kaputt"]
    kunden_artikelnummern_pruefen(items)
    assert items[0]["customer_article_number"] == "K-1"
    assert items[1]["customer_article_number"] is None
    assert "customer_article_number" not in items[2]
    for wert in ("x" * 61, {"a": 1}):
        with pytest.raises(HTTPException) as fehler:
            kunden_artikelnummern_pruefen([{}, {"customer_article_number": wert}])
        assert fehler.value.status_code == 422
        assert fehler.value.detail[0]["loc"] == ["items", 1, "customer_article_number"]


def test_put_der_rechnung_prueft_die_kunden_artikelnummer():
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    start = quelle.index("async def update_invoice(")
    rumpf = quelle[start:quelle.index("\n@router", start)]
    assert 'kunden_artikelnummern_pruefen(invoice_data.get("items"))' in rumpf
    assert rumpf.index("kunden_artikelnummern_pruefen") < rumpf.index("filter_update(")
    sales = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    assert sales.count("kunden_artikelnummern_pruefen(") == 2   # Angebot und AB
    assert "def _kunden_artikelnummern" not in sales             # eine Stelle


@pytest.mark.parametrize("funktion", ["prefill_invoice_from_delivery_note",
                                      "prefill_invoice_from_order_confirmation"])
def test_vorbelegungen_uebernehmen_die_kunden_artikelnummer(funktion):
    """Beide bauen ihre Positionen ueber `helpers/rechnungsentwurf` (seit
    2026-12-09), und die Bausteine tragen die Nummer aus der AB-Position."""
    from routes.helpers.rechnungsentwurf import position_aus_ab, position_aus_versand
    quelle = (BACKEND / "routes" / "invoices.py").read_text(encoding="utf-8")
    start = quelle.index(f"async def {funktion}(")
    rumpf = quelle[start:quelle.index("\n@router", start)]
    bausteine = {"prefill_invoice_from_delivery_note": ("position_aus_versand(", "position_aus_ab("),
                 "prefill_invoice_from_order_confirmation": ("position_aus_ab(",)}[funktion]
    for aufruf in bausteine:
        assert aufruf in rumpf, f"{funktion} baut die Position an {aufruf} vorbei"
    assert '"customer_article_number"' not in rumpf, "eine eigene Feldliste neben dem Baustein"
    ab_position = {"customer_article_number": "KA-1", "quantity": 1000, "price_per_1000": 10}
    assert position_aus_ab(ab_position)["customer_article_number"] == "KA-1"
    assert position_aus_versand({"quantity_production": 500}, ab_position)["customer_article_number"] == "KA-1"
    # Ohne AB-Position keine Nummer - die Verpackungsposition traegt sie nicht.
    assert position_aus_versand({"customer_article_number": "X"}, None)["customer_article_number"] is None


def test_automatische_rechnung_nimmt_die_ab_vor_dem_angebot():
    from routes.warehouse import _kunden_artikelnummer
    assert _kunden_artikelnummer({"customer_article_number": "AB-1"},
                                 {"customer_article_number": "ANG-1"}) == {"customer_article_number": "AB-1"}
    assert _kunden_artikelnummer({}, {"customer_article_number": "ANG-1"}) == {"customer_article_number": "ANG-1"}
    assert _kunden_artikelnummer({}, {}) == {}
    # Beide Zweige der automatischen Rechnung (versandte Ware, Rueckfall auf
    # die AB) bauen ihre Position ueber den Baustein, und der wendet die Regel an.
    from routes.helpers.rechnungsentwurf import position_automatisch
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    start = quelle.index("async def _auto_create_outgoing_invoice(")
    ende = quelle.find("\nasync def ", start + 10)
    rumpf = quelle[start:ende if ende > 0 else None]
    assert rumpf.count("position_automatisch(") == 2
    assert position_automatisch(
        ab_position={"customer_article_number": "AB-1"},
        angebot_position={"customer_article_number": "ANG-1"})["customer_article_number"] == "AB-1"
    assert position_automatisch(
        ab_position={}, verpackung={"quantity_production": 10},
        angebot_position={"customer_article_number": "ANG-1"})["customer_article_number"] == "ANG-1"
    assert "customer_article_number" not in position_automatisch(ab_position={}, angebot_position={})


def test_das_formular_fuehrt_sie_und_die_gutschrift_uebernimmt_sie():
    tab = (BACKEND.parent / "frontend" / "src" / "components" / "accounting" /
           "OutgoingInvoicesTab.js").read_text(encoding="utf-8")
    liste = tab[tab.index("const POSITIONSFELDER = ["):]
    liste = liste[:liste.index("];")]
    assert "'customer_article_number'" in liste
    assert "gutschriftPosition(item, POSITIONSFELDER)" in tab
    assert "customer_article_number: item.customer_article_number" in tab   # Bearbeiten


# ---------------------------------------------------------------------------
# Teil 4: ZUGFeRD bleibt positiv
# ---------------------------------------------------------------------------

ZUGFERD_FIRMA = {**FIRMA, "tax_number": "133/8150/1234", "iban": "DE02120300000000202051",
                 "bic": "BYLADEM1001"}


def _zugferd_dokument():
    """Die Gutschrift, wie sie gespeichert ist - mit den neuen Feldern an der
    Position; der Generator liest `credit_note_number`/`credit_date` selbst."""
    return _gutschrift(transport_costs=20)


def test_xml_der_gutschrift_bleibt_positiv():
    from einvoice_generator import TYPE_CODE_CREDIT_NOTE, create_einvoice_generator
    xml = create_einvoice_generator().build_xml(
        _zugferd_dokument(), company=ZUGFERD_FIRMA, customer=KUNDE, cliche_multipliers={},
        type_code=TYPE_CODE_CREDIT_NOTE).decode("utf-8")
    assert "<ram:TypeCode>381</ram:TypeCode>" in xml
    betraege = re.findall(r"<ram:(?:LineTotalAmount|TaxBasisTotalAmount|GrandTotalAmount|"
                          r"DuePayableAmount|BilledQuantity)[^>]*>([^<]*)<", xml)
    assert betraege and all(not b.startswith("-") for b in betraege), betraege
    assert "23.21" in xml


def test_zugferd_pdf_mit_der_neuen_vorlage():
    pytest.importorskip("weasyprint")
    from einvoice_generator import TYPE_CODE_CREDIT_NOTE, create_einvoice_generator
    dokument = _zugferd_dokument()
    html = _service().generate_credit_note_html(dokument, KUNDE, _kontext())
    try:
        pdf = create_einvoice_generator().build_zugferd_pdf_bytes(
            dokument, html, company=ZUGFERD_FIRMA, customer=KUNDE, cliche_multipliers={},
            type_code=TYPE_CODE_CREDIT_NOTE)
    except (OSError, AttributeError) as exc:
        pytest.skip(f"WeasyPrint kann nicht rendern: {exc}")
    import io
    PyPDF2 = pytest.importorskip("PyPDF2")
    leser = PyPDF2.PdfReader(io.BytesIO(pdf))
    text = re.sub(r"\s+", "", " ".join(seite.extract_text() or "" for seite in leser.pages))
    assert "RECHNUNGSKORREKTUR" in text and "-23,21EUR" in text
    namen = leser.trailer["/Root"]["/Names"]["/EmbeddedFiles"].get_object()["/Names"]
    xml = namen[1].get_object()["/EF"]["/F"].get_object().get_data().decode("utf-8")
    assert "<ram:TypeCode>381</ram:TypeCode>" in xml
    assert "<ram:LineTotalAmount>23.21</ram:LineTotalAmount>" in xml


# ---------------------------------------------------------------------------
# Teil 5: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")

#: Woran das Aufraeumen die Rechnungen dieses Laufs erkennt.
MARKE = f"TEST_GUTSCHRIFTPDF_{uuid.uuid4().hex[:8]}"


def _aufraeumen_direkt():
    """Rechnung und Gutschrift aus der Datenbank: ueber die API geht es nicht,
    eine Rechnung mit Gutschrift ist nicht loeschbar (CLAUDE.md 5.6a).
    Gefiltert hart ueber `MARKE`."""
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
        db.credit_notes.delete_many({"original_invoice_id": {"$in": ids}})
        db.invoices.delete_many({"id": {"$in": ids}})
        client.close()
    except Exception:        # pragma: no cover - Aufraeumen darf den Lauf nicht kippen
        pass


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_GutschriftPDF")
    yield d
    _aufraeumen_direkt()
    d.aufraeumen()


@pytest.fixture(scope="module")
def vorgang(daten):
    """Angebot ueber 50.000 -> AB -> Rechnung aus der AB-Vorbelegung, aber
    ueber die gelieferten 47.600 (wie aus dem Lieferschein) -> Gutschrift."""
    s = daten.s
    produkt = daten.artikel(customs_tariff_number="3923 21 00")
    kunde = daten.kunde(vat_id="DE172155500")
    angebot = daten.angebot(kunde=kunde, positionen=[daten.position(
        produkt, quantity=50000, price_per_1000=116.03, width=100, length=350,
        material="ldpe", material_thickness=90, weight_per_1000=9.152,
        customer_article_number=" 189580 ")])
    ab = daten.auftragsbestaetigung(angebot["id"])
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    position = dict(vorbelegung["items"][0], quantity=47600, total_price=5523.03, tax_rate=19)
    r = s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "notes": f"{MARKE} Gutschrift-PDF", "delivery_terms": "frei Haus",
        "order_confirmation_id": ab["id"], "sales_quote_id": angebot["id"],
        "items": [position],
    })
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    position = rechnung["items"][0]
    assert position["customer_article_number"] == "189580"
    gutschrift_position = {k: v for k, v in position.items()
                           if k not in ("id", "net_amount", "tax_amount", "gross_amount")}
    gutschrift_position.update(quantity=200, total_price=23.21, invoice_item_id=position["id"],
                               invoiced_quantity=47600, actual_quantity="47400")
    rumpf = {"original_invoice_id": rechnung["id"], "reason": "return",
             "reason_description": "Fehlmenge laut Wareneingang", "settlement_type": "verrechnung",
             "items": [gutschrift_position]}
    r = s.post(f"{BASE_URL}/api/credit-notes", json=rumpf, timeout=30)
    assert r.status_code == 200, r.text
    return {"kunde": kunde, "produkt": produkt, "rechnung": rechnung, "gutschrift": r.json(),
            "rumpf": rumpf}


@api
def test_api_gutschrift_speichert_positiv_mit_liefermengen(daten, vorgang):
    gs = daten.lesen(f"/api/credit-notes/{vorgang['gutschrift']['id']}")
    pos = gs["items"][0]
    assert (pos["quantity"], pos["total_price"]) == (200, 23.21)
    assert (pos["invoiced_quantity"], pos["actual_quantity"]) == (47600, 47400)
    assert pos["invoice_item_id"] == vorgang["rechnung"]["items"][0]["id"]
    assert pos["customer_article_number"] == "189580"


@api
@pytest.mark.parametrize("wert", [-1, "viele", 1.5])
def test_api_liefermenge_wird_geprueft(daten, vorgang, wert):
    rumpf = {**vorgang["rumpf"],
             "items": [dict(vorgang["rumpf"]["items"][0], actual_quantity=wert)]}
    r = daten.s.post(f"{BASE_URL}/api/credit-notes", json=rumpf, timeout=30)
    assert r.status_code == 422, r.text


@api
def test_api_pdf(daten, vorgang):
    r = daten.s.get(f"{BASE_URL}/api/credit-notes/{vorgang['gutschrift']['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    assert r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"].startswith("inline;")

    PyPDF2 = pytest.importorskip("PyPDF2")
    import io
    text = " ".join(seite.extract_text() or "" for seite in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)
    text = re.sub(r"\s+", "", text)
    rechnung = vorgang["rechnung"]
    # Die Artikelnummer der Rechnungsposition direkt unter dem Produktnamen,
    # vor der Spezifikation (CLAUDE.md 7).
    nummer = rechnung["items"][0]["article_number"]
    assert nummer
    stellen = [text.index(re.sub(r"\s+", "", t))
               for t in (vorgang["produkt"]["name"], f"Art.-Nr. {nummer}", "100 x 350 mm")]
    assert stellen == sorted(stellen), stellen
    for erwartet in ("RECHNUNGSKORREKTUR", "zu unserer Rechnung", rechnung["invoice_number"],
                     f"Gutschrifts-Nr.:{vorgang['gutschrift']['credit_note_number']}",
                     f"Kunden-Nr.:{vorgang['kunde']['customer_number']}", "USt-Nr.:DE172155500",
                     "Bestellmenge: 50.000 Stück", "Liefermenge laut Rechnung: 47.600 Stück",
                     "tatsächliche Liefermenge: 47.400 Stück", "Ihre Art.-Nr.: 189580",
                     "Nettogewicht/1.000 Stück: 9,152 kg", "Warennummer: 3923 21 00",
                     "-200", "116,03EUR", "-23,21EUR", "Endbetrag-27,62EUR",
                     "Lieferung:frei Haus", "Zahlungsart:Zur Verrechnung",
                     "Fehlmenge laut Wareneingang"):
        assert re.sub(r"\s+", "", erwartet) in text, erwartet
    assert "return" not in text and "None" not in text and "€" not in text


@api
def test_api_kunden_artikelnummer_in_der_vorbelegung_aus_der_ab(daten):
    produkt = daten.artikel()
    angebot = daten.angebot(positionen=[daten.position(produkt, customer_article_number="KD-77")])
    ab = daten.auftragsbestaetigung(angebot["id"])
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")
    assert vorbelegung["items"][0]["customer_article_number"] == "KD-77"


@api
def test_api_put_der_rechnung_prueft_die_kunden_artikelnummer(daten):
    kunde = daten.kunde()
    r = daten.s.post(f"{BASE_URL}/api/invoices", timeout=30, json={
        "invoice_type": "outgoing", "customer_id": kunde["id"], "payment_terms": "net_30",
        "notes": f"{MARKE} PUT", "items": [{"article_name": "Beutel", "quantity": 1000,
                                            "price_per_1000": 10, "total_price": 10}]})
    assert r.status_code in (200, 201), r.text
    rechnung = r.json()
    pfad = f"{BASE_URL}/api/invoices/{rechnung['id']}"
    item = rechnung["items"][0]
    r = daten.s.put(pfad, json={"items": [dict(item, customer_article_number="x" * 61)]}, timeout=30)
    assert r.status_code == 422, r.text
    assert r.json()["detail"][0]["loc"] == ["items", 0, "customer_article_number"]
    r = daten.s.put(pfad, json={"items": [dict(item, customer_article_number="  K-2 ")]}, timeout=30)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/invoices/{rechnung['id']}")["items"][0]["customer_article_number"] == "K-2"
    r = daten.s.put(pfad, json={"items": [dict(item, customer_article_number=" ")]}, timeout=30)
    assert r.status_code == 200, r.text
    assert daten.lesen(f"/api/invoices/{rechnung['id']}")["items"][0]["customer_article_number"] is None
