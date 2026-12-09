"""Laufzettel-PDF nach der Word-Vorlage des Betreibers (CLAUDE.md 5.13).

Bis 2026-10-21 war der Laufzettel ein Querformat mit vier Kaesten in der
Markenfarbe, Firmenkopf und Fusszeile. Jetzt folgt er der Vorlage
"Laufzettel Kundenauftrag": A4 hoch, schwarz-weiss, ohne Logo und ohne
Fusszeile, Raster und Reihenfolge wie dort. Was ueber den Laufzettel hinaus
darauf steht (Betreuer, NK, Bestellungen, Masse, Lieferzeit, Klischee,
Fracht), sucht `routes/helpers/laufzettel_pdf` beim Lesen zusammen.

Teil 1 prueft das erzeugte HTML (ohne WeasyPrint), Teil 2 die Helfer mit
einer Attrappe der Datenbank, Teil 3 den Weg durch die API bis zum PDF-Text.
"""
import asyncio
import io
import os
import re
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("JWT_SECRET", "nur-fuer-den-test-0123456789abcdef0123456789")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

from routes.helpers import laufzettel_pdf as lz  # noqa: E402
from routes.helpers.business import zahlungsart_text  # noqa: E402
from services.templates import running_sheet as rs_tpl  # noqa: E402
from utils.laufzettel import name_ohne_masse  # noqa: E402
from utils.liefertermine import lieferzeit_spanne  # noqa: E402

PAYLOAD = '<b>PWNED</b>'
ESCAPED = '&lt;b&gt;PWNED&lt;/b&gt;'


def _service():
    from services.pdf_service import PDFService
    s = PDFService()
    # Firmendaten gesetzt - sie duerfen trotzdem nirgends auftauchen.
    s.set_company_info({"company_name": "EigeneFirma GmbH", "street": "Firmenweg 1",
                        "city": "Firmstadt", "postal_code": "11111"})
    return s


def _sheet(**felder):
    sheet = {
        "quote_number": "ANG-2026-00123", "customer_name": "Electrostar CZ", "country": "Deutschland",
        "contact_person": "Frau Hejhalová", "date": "2026-10-19T08:00:00+00:00",
        "customer_number": "7213", "customer_reference": "502260749",
        "articles": [
            {"article_name": "Seitenfaltenbeutel (350 x 600 mm)", "info": "WH, Druck neu",
             "material": "PIR-PE 50", "quantity": 10000, "price": 147.02},
            {"article_name": "Flachbeutel", "info": "", "material": "LDPE 60µ",
             "quantity": 12500, "price": 88.5},
        ],
        "print_approval": "per Mail", "delivery_address": "Lagerstr. 5\n12345 Musterstadt",
        "delivery_country": "Tschechien", "neutral_labels": True, "labels": "Barcode",
        "shipping_conditions": "Versand mit Hebebühne", "sample_enol": "2 Stk",
        "delivery_terms": "Einwegpalette", "delivery_time": "Mo-Fr 7-14",
        "calendar_week_request": 46, "order_confirmation_email": "ab@kunde.example",
        "invoice_email": "rg@kunde.example", "payment_terms": "14t 2%, 30t net -",
        "max_pallet_height": 120.0, "miscellaneous": "Auftragsbestätigung auf DEUTSCH!!!!\nZweite Zeile",
    }
    sheet.update(felder)
    return sheet


def _kontext(**felder):
    kontext = {
        "betreuer": "NF", "neukunde": False, "kunden_nr": "7213", "angebots_nr": "ANG-2026-00123",
        "bestellungen": [{"lieferant": "AS Plastik", "nummern": ["BEST-2026-00012"]}],
        "positionen": [{"article_name": "Seitenfaltenbeutel", "width": 350, "length": 600,
                        "side_pocket": 100.0, "variant_number": "7001820"}, None],
        "lieferzeit": (5, 6), "klischee_anzahl": 2, "klischee_kosten": 200.0,
        "frei_haus": False, "fracht": 135.0, "anlieferzeiten": "Mo-Fr 7-14",
        "zahlungsbedingungen": "14t 2%, 30t net -",
    }
    kontext.update(felder)
    return kontext


def _html(sheet=None, kontext=None):
    return _service().generate_running_sheet_html(
        _sheet() if sheet is None else sheet, _kontext() if kontext is None else kontext)


# ---------------------------------------------------------------------------
# Teil 1: die Vorlage
# ---------------------------------------------------------------------------

def test_abschnitte_in_der_reihenfolge_der_vorlage():
    html = _html()
    folge = ["Laufzettel Kundenauftrag", "Betreuer: NF", "Kunde:", "Ansprechpartner:", "Datum:",
             "Kunden-Nr:", "Referenz Kunde:", "Angebots-Nr /", "SIP/Charge", "- Artikel -",
             "PRODUKTIONS-", "VERKAUFS-", ">Artikel<", ">Info<", ">Material<", ">Menge<",
             ">Preis<", "Lieferzeit", "KW-Wunsch", "- Klischeekosten -", "DRUCK-",
             "Klischee-AB:", "Druckfreigabe:", "Klischee-RG:", "Anzahl Klischees",
             "- Versand &amp; Lager -", "Lieferadresse:", "Etiketten:", "Versandbedingungen:",
             "Lieferbedingungen:", "- Faktura -", "BEZAHLT!", "AB per Mail an:",
             "RG per Mail an:", "Zahlungsbedingungen:", "- Sonstiges -"]
    stellen = [html.index(t) for t in folge]
    assert stellen == sorted(stellen), [t for t, a, b in zip(folge, stellen, stellen[1:]) if a > b]


def test_a4_hoch_schwarz_weiss_ohne_logo_und_fusszeile():
    html = _html()
    assert "size: A4 portrait" in html
    assert "86154b" not in html.lower()
    assert "<img" not in html
    for firma in ("EigeneFirma", "Firmenweg", "Firmstadt"):
        assert firma not in html


def test_kopf():
    html = _html()
    assert "Electrostar CZ" in html and "Frau Hejhalová" in html
    assert "19.10.26" in html
    assert "502260749" in html and "ANG-2026-00123" in html
    assert ">7213<" in html


def test_datum_in_deutscher_zeit():
    """23:30 UTC am 19.10. ist in Deutschland schon der 20.10."""
    assert "20.10.26" in _html(_sheet(date="2026-10-19T23:30:00+00:00"))


def test_neukunde_nk():
    assert "<div>NK</div>" in _html(kontext=_kontext(neukunde=True))
    assert "<div>NK</div>" not in _html(kontext=_kontext(neukunde=False))


def test_kundennummer_bricht_am_bindestrich_um():
    html = _html(kontext=_kontext(kunden_nr="K-2026-07213"))
    assert "K-<wbr>2026-<wbr>07213" in html


def test_betreuer_leer_ohne_namen():
    assert "Betreuer: </div>" in _html(kontext=_kontext(betreuer=""))


def test_sip_mit_bestellungen():
    html = _html(kontext=_kontext(bestellungen=[
        {"lieferant": "AS Plastik", "nummern": ["BEST-2026-00012", "BEST-2026-00012-2"]},
        {"lieferant": "Ayfleks", "nummern": ["BEST-2026-00013"]}]))
    assert "( ) AS Plastik BEST-2026-00012, BEST-2026-00012-2" in html
    assert "( ) Ayfleks BEST-2026-00013" in html
    assert rs_tpl.LEERE_SIP_ZEILE not in html


def test_sip_ohne_bestellung_drei_leere_ankreuzzeilen():
    html = _html(kontext=_kontext(bestellungen=[]))
    assert html.count(rs_tpl.LEERE_SIP_ZEILE) == 3


def test_immer_sechs_artikelzeilen():
    assert _html().count("T Stk") == 6
    assert _html(_sheet(articles=[]), _kontext(positionen=[])).count("T Stk") == 6
    sieben = [{"article_name": f"P{i}", "quantity": 1000, "price": 1} for i in range(7)]
    assert _html(_sheet(articles=sieben), _kontext(positionen=[])).count("T Stk") == 7


def test_menge_in_tausend_stueck_und_preis_mit_euro_vorn():
    html = _html()
    assert "10 T Stk" in html and "12,5 T Stk" in html
    assert "€ 147,02" in html and "€ 88,50" in html


def test_masse_und_artikelnummer_aus_der_angebotsposition():
    html = _html()
    # Alle Masse in einer Zeile (`utils/format.masszeile`, seit 2026-12-09).
    assert "350 x 600 + 100 mm" in html
    assert "Art.nr. 7001820" in html
    # Die angehaengten Masse der Vorbelegung stehen nicht doppelt im Namen.
    assert "Seitenfaltenbeutel (350 x 600 mm)" not in html
    assert '<div class="name">Seitenfaltenbeutel</div>' in html
    assert "WH, Druck neu" in html


def test_ohne_zuordnung_name_unveraendert_ohne_masse():
    html = _html(kontext=_kontext(positionen=[None, None]))
    assert "Seitenfaltenbeutel (350 x 600 mm)" in html
    assert "Art.nr." not in html and "Seitentasche" not in html


def test_lieferzeit_und_kw_wunsch():
    html = _html()
    assert "5-6 Wochen" in html and "KW 46" in html


@pytest.mark.parametrize("spanne,text", [
    ((5, 6), "5-6 Wochen"), ((6, 6), "6 Wochen"), ((5, None), "ab 5 Wochen"),
    ((None, 6), "bis 6 Wochen"), ((None, None), ""), (None, ""), ((2.5, 3), "2,5-3 Wochen"),
])
def test_lieferzeit_text(spanne, text):
    from services.pdf_service import PDFService
    assert PDFService._laufzettel_lieferzeit(spanne) == text


def test_klischee_anzahl_und_kosten():
    html = _html()
    assert "Anzahl Klischees: 2" in html
    assert "Klischeekosten: € 200,00" in html
    leer = _html(kontext=_kontext(klischee_anzahl=None, klischee_kosten=None))
    assert "Anzahl Klischees:</div>" in leer and "Klischeekosten:</div>" in leer


def test_druckfreigabe():
    assert '<span class="lbl">Druckfreigabe:</span> per Mail' in _html()


def test_unfrei_mit_frachtdifferenz():
    html = _html()
    assert "Einwegpalette //" in html
    assert "Unfrei/ Frachtdifferenz:" in html
    assert '135,00 <span class="euro-zeichen">€</span>' in html


def test_frei_haus_ohne_betrag():
    html = _html(kontext=_kontext(frei_haus=True))
    assert "Frei Haus" in html and "Unfrei" not in html
    assert "135,00" not in html


def test_versand_und_lager():
    html = _html()
    assert "Lagerstr. 5<br>12345 Musterstadt" in html and "Tschechien" in html
    assert "neutrale Etiketten, Barcode" in html
    for zeile in ("Versand mit Hebebühne", "WA: Mo-Fr 7-14", "Muster ENOL: 2 Stk",
                  "Max. Pal.-Höhe: 120 cm"):
        assert f"<div>{zeile}</div>" in html, zeile


def test_ohne_palettenhoehe_keine_zeile():
    assert "Max. Pal." not in _html(_sheet(max_pallet_height=None))


def test_faktura_und_sonstiges():
    html = _html()
    assert "AB per Mail an: ab@kunde.example" in html
    assert "RG per Mail an: rg@kunde.example" in html
    assert "14t 2%, 30t net -" in html
    assert "<td>Auftragsbestätigung auf DEUTSCH!!!!</td>" in html
    assert "<td>Zweite Zeile</td>" in html


def test_leere_felder_bleiben_linien():
    """Ein leerer Laufzettel ohne Kontext: alle Beschriftungen, sechs leere
    Zeilen, kein "None"."""
    html = _service().generate_running_sheet_html({"customer_name": "", "articles": []})
    assert "None" not in html
    assert html.count("T Stk") == 6
    assert html.count(rs_tpl.LEERE_SIP_ZEILE) == 3
    for text in ("Kunde:", "Lieferzeit", "Anzahl Klischees:", "WA:", "Muster ENOL:",
                 "Zahlungsbedingungen:", "Unfrei/ Frachtdifferenz:"):
        assert text in html
    assert " //" not in html  # ohne Lieferbedingung kein verwaister Trenner


def test_escaping_der_nutzertexte():
    sheet = _sheet(customer_name=f"Kunde{PAYLOAD}", customer_reference=f"Ref{PAYLOAD}",
                   miscellaneous=f"Sonstiges{PAYLOAD}\nZeile{PAYLOAD}", print_approval=f"F{PAYLOAD}",
                   delivery_address=f"Adr{PAYLOAD}", labels=f"Et{PAYLOAD}",
                   articles=[{"article_name": f"A{PAYLOAD}", "info": f"I{PAYLOAD}",
                              "material": f"M{PAYLOAD}", "quantity": 1000, "price": 1}])
    kontext = _kontext(betreuer=f"B{PAYLOAD}", bestellungen=[{"lieferant": f"L{PAYLOAD}",
                                                               "nummern": [f"N{PAYLOAD}"]}],
                       positionen=[{"variant_number": f"V{PAYLOAD}", "width": 1, "length": 2}],
                       anlieferzeiten=f"WA{PAYLOAD}", zahlungsbedingungen=f"Z{PAYLOAD}",
                       kunden_nr=f"K{PAYLOAD}")
    html = _html(sheet, kontext)
    assert PAYLOAD not in html
    assert html.count(ESCAPED) >= 15


# ---------------------------------------------------------------------------
# Teil 2: die Helfer
# ---------------------------------------------------------------------------

def test_lieferzeit_spanne():
    assert lieferzeit_spanne([]) == (None, None)
    assert lieferzeit_spanne([{"delivery_time_min": 3, "delivery_time_max": 4,
                               "supplier_delivery_time_min": 2, "supplier_delivery_time_max": 2}]) == (5, 6)
    # Ueber mehrere Positionen die laengste, ein fehlender Teil zaehlt 0.
    assert lieferzeit_spanne([{"delivery_time_min": 3, "delivery_time_max": 4},
                              {"delivery_time_min": 2, "delivery_time_max": 7}]) == (3, 7)
    assert lieferzeit_spanne([{"supplier_delivery_time_max": "2,5"}]) == (None, 2.5)
    # Nur ein Mindestwert ueber dem Hoechstwert der anderen: bis = von.
    assert lieferzeit_spanne([{"delivery_time_max": 4}, {"delivery_time_min": 6}]) == (6, 6)
    assert lieferzeit_spanne([{"delivery_time_min": 0, "delivery_time_max": ""}]) == (None, None)


def test_name_ohne_masse():
    assert name_ohne_masse("Beutel (350 x 600 mm)") == "Beutel"
    assert name_ohne_masse("Beutel (350.5 x 600 mm | Header: 30)") == "Beutel"
    assert name_ohne_masse("Beutel (rot)") == "Beutel (rot)"
    assert name_ohne_masse(None) == ""


def test_zuordnen():
    a, b = {"article_name": "Beutel"}, {"article_name": "Tasche"}
    artikel = [{"article_name": "Beutel (100 x 200 mm)"}, {"article_name": "Tasche"}]
    assert lz.zuordnen(artikel, [a, b]) == [a, b]
    # Umgestellte Reihenfolge: eindeutiger Name gilt.
    assert lz.zuordnen(list(reversed(artikel)), [a, b]) == [b, a]
    # Umbenannt oder mehrdeutig: keine Zuordnung, geraten wird nicht.
    assert lz.zuordnen([{"article_name": "Sonderanfertigung"}], [a]) == [None]
    zwei = [{"article_name": "Beutel"}, {"article_name": "Beutel"}]
    assert lz.zuordnen([{"article_name": "X"}, {"article_name": "Beutel"}], zwei) == [None, zwei[1]]
    assert lz.zuordnen([{"article_name": "Beutel"}] * 3, zwei)[2] is None


def test_freigegebene_positionen_wie_das_formular():
    angebot = {"items": [{"id": 1}, {"id": 2, "approved": False}, {"id": 3, "approved": True}]}
    assert [p["id"] for p in lz.freigegebene_positionen(angebot)] == [1, 3]


def test_lieferzeit_der_freigegebenen_variante():
    position = {"delivery_time_min": 1, "delivery_time_max": 2, "selected_quantity": 25000,
                "variants": [{"quantity": 10000, "is_base": True, "delivery_time_max": 3},
                             {"quantity": 25000, "delivery_time_min": 5, "delivery_time_max": 6}]}
    ergebnis = lz.mit_freigegebener_variante(position)
    assert (ergebnis["delivery_time_min"], ergebnis["delivery_time_max"]) == (5, 6)


def test_betreuer_kuerzel():
    # Dieselbe Regel wie in den Beleguebersichten (`vertreterKuerzel.js`,
    # seit 2026-11-25; vorher „NF" aus je einem Buchstaben).
    assert lz.betreuer_kuerzel({"first_name": "nora", "last_name": "Fischer"}) == "NOF"
    assert lz.betreuer_kuerzel({"first_name": "Nora"}) == "NOR"
    assert lz.betreuer_kuerzel({"email": "n.fischer@firma.de"}) == "N.F"
    assert lz.betreuer_kuerzel({}) == ""
    assert lz.betreuer_kuerzel(None) == ""


class _Sammlung:
    """Attrappe einer Motor-Collection: Gleichheit und `$in` reichen hier."""

    def __init__(self, dokumente):
        self.dokumente = list(dokumente)

    @staticmethod
    def _passt(doc, filter_):
        for feld, wert in filter_.items():
            if isinstance(wert, dict) and "$in" in wert:
                if doc.get(feld) not in wert["$in"]:
                    return False
            elif doc.get(feld) != wert:
                return False
        return True

    async def find_one(self, filter_, projektion=None):
        return next((dict(d) for d in self.dokumente if self._passt(d, filter_)), None)

    def find(self, filter_, projektion=None):
        treffer = [dict(d) for d in self.dokumente if self._passt(d, filter_)]

        async def gen():
            for d in treffer:
                yield d
        return gen()


class _DB:
    def __init__(self, **sammlungen):
        for name in ("sales_quotes", "customers", "users", "order_confirmations",
                     "purchase_orders", "suppliers", "product_settings", "business_rules",
                     "sales_inquiries", "purchase_inquiries"):
            setattr(self, name, _Sammlung(sammlungen.get(name, [])))


JETZT = datetime(2026, 10, 21, 10, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize("abs_,erwartet", [
    ([], True),
    ([{"customer_id": "k1", "sales_quote_id": "q0", "created_at": JETZT - timedelta(days=30)}], False),
    # dieselbe AB als Text-Datum (Altbestand)
    ([{"customer_id": "k1", "sales_quote_id": "q0", "created_at": "2026-09-01T10:00:00"}], False),
    ([{"customer_id": "k1", "sales_quote_id": "q1", "created_at": JETZT - timedelta(days=1)}], True),
    ([{"customer_id": "k1", "sales_quote_id": "q0", "created_at": JETZT + timedelta(days=1)}], True),
    ([{"customer_id": "k1", "sales_quote_id": "q0", "status": "cancelled",
       "created_at": JETZT - timedelta(days=30)}], True),
    ([{"customer_id": "k1", "sales_quote_id": "q0"}], False),
    ([{"customer_id": "anderer", "created_at": JETZT - timedelta(days=30)}], True),
])
def test_ist_neukunde(abs_, erwartet):
    db = _DB(order_confirmations=abs_)
    assert asyncio.run(lz.ist_neukunde(db, {"id": "k1"}, "q1", JETZT)) is erwartet


def test_interessent_ist_immer_neukunde_und_ohne_kunde_kein_nk():
    db = _DB(order_confirmations=[{"customer_id": "k1", "created_at": JETZT - timedelta(days=30)}])
    assert asyncio.run(lz.ist_neukunde(db, {"id": "k1", "customer_type": "Interessent"}, "q1", JETZT))
    assert asyncio.run(lz.ist_neukunde(db, None, "q1", JETZT)) is False


def test_bestellungen_zum_angebot():
    db = _DB(purchase_orders=[
        {"id": "o1", "sales_quote_id": "q1", "order_number": "BEST-2026-00012",
         "supplier_id": "s1", "supplier_name": "AS Plastik", "status": "ordered"},
        {"id": "o2", "sales_quote_id": "q1", "order_number": "BEST-2026-00012-2",
         "supplier_id": "s1", "supplier_name": "AS Plastik", "status": "draft"},
        {"id": "o3", "sales_quote_id": "q1", "order_number": "BEST-2026-00010",
         "supplier_id": "s2", "supplier_name": "", "status": "ordered"},
        {"id": "o4", "sales_quote_id": "q1", "order_number": "BEST-2026-00011",
         "supplier_id": "s3", "supplier_name": "Storniert GmbH", "status": "cancelled"},
        {"id": "o5", "sales_quote_id": "q1", "order_number": "BEST-2026-00014",
         "supplier_id": "s4", "supplier_name": "Kursun", "status": "merged", "merged_into": "o9"},
        {"id": "o9", "sales_quote_id": "q-anderes", "order_number": "BEST-2026-00020",
         "supplier_id": "s4", "supplier_name": "Kursun", "status": "ordered"},
        {"id": "o6", "sales_quote_id": "q-anderes", "order_number": "BEST-2026-00099",
         "supplier_id": "s5", "supplier_name": "Fremd", "status": "ordered"},
    ], suppliers=[{"id": "s2", "name": "Ayfleks"}])
    assert asyncio.run(lz.bestellungen_zum_angebot(db, "q1")) == [
        {"lieferant": "Ayfleks", "nummern": ["BEST-2026-00010"]},
        {"lieferant": "AS Plastik", "nummern": ["BEST-2026-00012", "BEST-2026-00012-2"]},
        {"lieferant": "Kursun", "nummern": ["BEST-2026-00020"]},
    ]
    assert asyncio.run(lz.bestellungen_zum_angebot(db, None)) == []


def test_kontext():
    angebot = {"id": "q1", "quote_number": "ANG-2026-00007", "customer_id": "k1",
               "transport_costs": 135.0,
               "items": [
                   {"article_name": "Beutel", "cliche_costs": 50, "color_count": "fz2",
                    "delivery_time_min": 3, "delivery_time_max": 4, "variant_number": "7000001"},
                   {"article_name": "Tasche", "cliche_costs": 30, "color_count": "1",
                    "supplier_delivery_time_max": 6},
                   {"article_name": "Abgewaehlt", "approved": False, "cliche_costs": 999},
                   {"article_name": "Ohne Klischee", "color_count": "4"},
               ]}
    db = _DB(
        sales_quotes=[angebot],
        customers=[{"id": "k1", "customer_number": "K-2026-00001", "customer_type": "kunde",
                    "delivery_times": "Mo-Fr 8-16", "payment_terms": "net_30", "frei_haus": False}],
        users=[{"id": "u1", "first_name": "Nora", "last_name": "Fischer"}],
        product_settings=[{"color_count_options": [{"value": "fz2", "cliche_multiplier": 2}]}],
    )
    sheet = {"quote_id": "q1", "created_by": "u1", "created_at": JETZT,
             "articles": [{"article_name": "Beutel (100 x 200 mm)"}, {"article_name": "Tasche"}]}
    k = asyncio.run(lz.laufzettel_pdf_kontext(db, sheet))
    assert k["betreuer"] == "NOF"
    assert k["neukunde"] is True
    assert k["kunden_nr"] == "K-2026-00001" and k["angebots_nr"] == "ANG-2026-00007"
    assert [p["article_name"] for p in k["positionen"]] == ["Beutel", "Tasche"]
    assert k["lieferzeit"] == (3, 6)
    # 50 x 2 (fz2) + 30 x 1, die abgewaehlte Position zaehlt nicht.
    assert (k["klischee_anzahl"], k["klischee_kosten"]) == (3, 130.0)
    assert k["fracht"] == 135.0 and k["frei_haus"] is False
    # Ohne Laufzettel-Wert der Kundenstamm.
    assert k["anlieferzeiten"] == "Mo-Fr 8-16"
    assert k["zahlungsbedingungen"] == zahlungsart_text("net_30")  # mit dem Skonto der Bedingung

    # Laufzettel vor Kundenstamm.
    k = asyncio.run(lz.laufzettel_pdf_kontext(db, {**sheet, "delivery_time": "Mo-Do 7-12",
                                                   "payment_terms": "14t 2%, 30t net -",
                                                   "customer_number": "7213"}))
    assert k["anlieferzeiten"] == "Mo-Do 7-12"
    assert k["zahlungsbedingungen"] == "14t 2%, 30t net -"
    assert k["kunden_nr"] == "7213"


def test_kontext_ohne_angebot_und_altbestand_mit_email():
    db = _DB(users=[{"id": "u1", "email": "nora@firma.example", "first_name": "Nora",
                     "last_name": "Fischer"}])
    k = asyncio.run(lz.laufzettel_pdf_kontext(db, {"quote_id": "weg", "created_by": "nora@firma.example",
                                                   "articles": [{"article_name": "X"}]}))
    assert k["betreuer"] == "NOF"
    assert k["neukunde"] is False
    assert k["positionen"] == [None]
    assert k["klischee_anzahl"] is None and k["fracht"] is None
    assert k["lieferzeit"] == (None, None) and k["bestellungen"] == []


# Betreuer ist der Verkaeufer des Angebots (seit 2026-11-26) -------------------

_V = {"id": "u-v", "first_name": "Vera", "last_name": "Verkauf"}      # VEV
_E = {"id": "u-e", "first_name": "Emil", "last_name": "Einkauf"}      # EME
_SHEET_E = {"quote_id": "q1", "created_by": "u-e", "articles": []}


def _betreuer(angebot, users, **weitere):
    db = _DB(sales_quotes=[angebot] if angebot else [], users=users, **weitere)
    return asyncio.run(lz.laufzettel_pdf_kontext(db, _SHEET_E))["betreuer"]


def test_betreuer_ist_der_verkaeufer_des_angebots():
    """Laufzettel von E angelegt, Verkaeufer des Angebots ist V: Kuerzel von V.
    Bis 2026-11-26 stand dort der Anleger des Laufzettels (EME)."""
    assert _betreuer({"id": "q1", "seller_id": "u-v", "created_by": "u-e", "items": []},
                     [_V, _E]) == "VEV"


def test_betreuer_altbestand_ohne_seller_id_ueber_die_verkaufsanfrage():
    """Dieselbe Leseregel wie Liste und Angebots-PDF: ohne Feld der Anleger
    der Verkaufsanfrage, sonst der des Angebots."""
    angebot = {"id": "q1", "inquiry_id": "va1", "created_by": "u-e", "items": []}
    assert _betreuer(angebot, [_V, _E], sales_inquiries=[{"id": "va1", "created_by": "u-v"}]) == "VEV"
    assert _betreuer({"id": "q1", "created_by": "u-v", "items": []}, [_V, _E]) == "VEV"


@pytest.mark.parametrize("angebot,users", [
    (None, [_V, _E]),                                                     # Angebot fehlt
    ({"id": "q1", "seller_id": "u-weg", "items": []}, [_V, _E]),           # Zugang fehlt
    ({"id": "q1", "seller_id": "u-v", "items": []},                       # pseudonymisiert
     [{**_V, "first_name": "Geloeschter", "last_name": "Nutzer", "geloescht_am": JETZT}, _E]),
    ({"id": "q1", "seller_id": {"$ne": None}, "items": []}, [_V, _E]),    # kein Text
])
def test_ohne_aufloesbaren_verkaeufer_der_anleger(angebot, users):
    assert _betreuer(angebot, users) == "EME"


def test_beide_druckwege_ueber_denselben_kontext():
    """Verkauf und Pickliste drucken ueber `laufzettel_pdf_html` - also
    denselben Betreuer."""
    for datei in ("sales.py", "logistics.py"):
        quelle = (BACKEND / "routes" / datei).read_text(encoding="utf-8")
        assert "await laufzettel_pdf_html(db, sheet)" in quelle, datei
    quelle = (BACKEND / "routes" / "helpers" / "laufzettel_pdf.py").read_text(encoding="utf-8")
    assert "laufzettel_pdf_kontext(db, sheet)" in quelle.split("async def laufzettel_pdf_html")[1]


def test_beide_routen_ueber_einen_helfer():
    """Sucher: beide Abrufwege bauen ueber `laufzettel_pdf_html` und liefern
    `inline` aus; die Vorlage liest keine Firmendaten mehr."""
    quelle = (BACKEND / "routes" / "sales.py").read_text(encoding="utf-8")
    for route in ('"/running-sheets/{sheet_id}/pdf"', '"/running-sheets/by-quote/{quote_id}/pdf"'):
        start = quelle.index(route)
        rumpf = quelle[start:quelle.index("\n\n\n", start)]
        assert "await laufzettel_pdf_html(db, sheet)" in rumpf, route
        assert "inline_pdf(" in rumpf and "set_company_info" not in rumpf, route
    vorlage = Path(rs_tpl.__file__).read_text(encoding="utf-8")
    assert "company_info" not in vorlage and "logo_" not in vorlage and "<img" not in vorlage


# ---------------------------------------------------------------------------
# Teil 3: durch die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL nicht gesetzt")


@pytest.fixture(scope="module")
def daten():
    from tests._testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_Laufzettel_PDF")
    yield d
    d.aufraeumen()


def _pdf_text(antwort) -> str:
    """Der PDF-Text ohne Leerraum: die Textextraktion setzt Leerzeichen nach
    der Laufweite, nicht nach dem Satz. Ohne die Umbruchstellen (`<wbr>`)."""
    PyPDF2 = pytest.importorskip("PyPDF2")
    seiten = PyPDF2.PdfReader(io.BytesIO(antwort.content)).pages
    text = " ".join(s.extract_text() or "" for s in seiten).replace("​", "")
    return re.sub(r"\s+", "", text)


def _ohne_leer(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _kuerzel(daten, sheet) -> str:
    """Das Kuerzel des Testzugangs, der den Laufzettel angelegt hat - leer,
    wenn der Zugang keinen Namen traegt (create_admin ohne Namen)."""
    return lz.betreuer_kuerzel(daten.lesen(f"/api/users/{sheet['created_by']}"))


@pytest.fixture(scope="module")
def vorgang(daten):
    lieferant = daten.lieferant(name=f"TEST_LZ Folien {uuid.uuid4().hex[:4]}")
    produkt = daten.artikel()
    position = daten.position(produkt, purchase_price_per_1000=80.0, supplier_id=lieferant["id"],
                              supplier_name=lieferant["name"], quantity=10000, width=350,
                              length=600, side_pocket=100, cliche_costs=50, color_count="2",
                              delivery_time_min=3, delivery_time_max=4)
    referenz = f"REF-{uuid.uuid4().hex[:6]}"
    ergebnis = daten.bestellt(positionen=[position], laufzettel={
        "customer_reference": referenz, "contact_person": "Frau Hejhalová",
        "articles": [{"article_name": f"{produkt['name']} (350 x 600 mm)", "info": "WH, Druck neu",
                      "material": "PIR-PE 50", "quantity": 10000, "price": 147.02}],
        "delivery_time": "Mo-Fr 7-14", "miscellaneous": "Auftragsbestätigung auf DEUTSCH!!!!",
        "calendar_week_request": 46, "payment_terms": "14t 2%, 30t net -",
    })
    ergebnis.update(lieferant=lieferant, produkt=produkt, referenz=referenz)
    return ergebnis


@api
def test_api_pdf_beide_wege(daten, vorgang):
    angebot = vorgang["angebot"]
    sheet = daten.lesen(f"/api/running-sheets/by-quote/{angebot['id']}")
    for pfad in (f"/api/running-sheets/by-quote/{angebot['id']}/pdf",
                 f"/api/running-sheets/{sheet['id']}/pdf"):
        r = daten.s.get(f"{BASE_URL}{pfad}", timeout=60)
        assert r.status_code == 200, r.text[:300]
        assert r.content.startswith(b"%PDF")
        assert r.headers["content-type"] == "application/pdf"
        assert r.headers["content-disposition"].startswith("inline;")


@api
def test_api_pdf_inhalt(daten, vorgang):
    angebot, bestellung = vorgang["angebot"], vorgang["bestellung"]
    sheet = daten.lesen(f"/api/running-sheets/by-quote/{angebot['id']}")
    r = daten.s.get(f"{BASE_URL}/api/running-sheets/by-quote/{angebot['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    text = _pdf_text(r)
    kunde = vorgang["kunde"]
    erwartet = [
        "LaufzettelKundenauftrag", f"Betreuer:{_kuerzel(daten, sheet)}",
        _ohne_leer(kunde.get("company") or ""), vorgang["referenz"], angebot["quote_number"],
        "10TStk", "€147,02", "350x600+100mm", "3-4Wochen", "KW46",
        "AnzahlKlischees:1", "Klischeekosten:€50,00", "WA:Mo-Fr7-14", "14t2%,30tnet-",
        "AuftragsbestätigungaufDEUTSCH!!!!",
        # Der Lieferant der Bestellung mit ihrer Nummer im Feld "SIP/Charge".
        _ohne_leer(f"( ) {vorgang['lieferant']['name']} {bestellung['order_number']}"),
    ]
    for teil in erwartet:
        assert teil in text, teil
    variante = (angebot["items"][0] or {}).get("variant_number")
    if variante:
        assert f"Art.nr.{variante}" in text
    # Ein frischer Kunde, dessen einzige AB zu diesem Angebot gehoert: Neukunde.
    assert "NK" in text
    assert "None" not in text and "____" not in text


@api
def test_api_kein_nk_mit_frueherem_auftrag(daten):
    kunde = daten.kunde()
    frueher = daten.angebot(kunde=kunde)
    daten.auftragsbestaetigung(frueher["id"])
    angebot = daten.angebot(kunde=kunde)
    daten._anlegen("/api/running-sheets", {"quote_id": angebot["id"],
                                           "customer_name": kunde["company"]})
    r = daten.s.get(f"{BASE_URL}/api/running-sheets/by-quote/{angebot['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    text = _pdf_text(r)
    assert _ohne_leer(kunde["company"]) in text
    assert "NK" not in text.replace(_ohne_leer(kunde["company"]), "")
    # Ohne Bestellung drei leere Ankreuzzeilen.
    assert text.count("()____") == 3


@api
def test_api_nk_beim_interessenten(daten):
    interessent = daten.interessent()
    angebot = daten.angebot(kunde=interessent)
    daten._anlegen("/api/running-sheets", {"quote_id": angebot["id"],
                                           "customer_name": interessent["company"]})
    r = daten.s.get(f"{BASE_URL}/api/running-sheets/by-quote/{angebot['id']}/pdf", timeout=60)
    assert r.status_code == 200, r.text[:300]
    text = _pdf_text(r)
    assert "NK" in text.replace(_ohne_leer(interessent["company"]), "")


# Betreuer = Verkaeufer des Angebots, ueber alle drei Druckwege (seit 2026-11-26)

@pytest.fixture(scope="module")
def verkaeuferin(daten):
    """Eine Verkaeuferin mit eigenem Namen - der Laufzettel legt der
    Testzugang an, ein anderer Mensch."""
    email = f"lz-verkauf-{uuid.uuid4().hex[:8]}@example.com"
    r = daten.s.post(f"{BASE_URL}/api/auth/register", timeout=30, json={
        "email": email, "password": "Laufzettel-" + uuid.uuid4().hex[:10], "role": "employee",
        "first_name": "Vera", "last_name": f"Verkauf{uuid.uuid4().hex[:4]}",
        "permissions": {"can_view_sales": True, "can_edit_sales": True}})
    assert r.status_code in (200, 201), r.text
    nutzer = r.json()
    yield nutzer
    daten.s.delete(f"{BASE_URL}/api/users/{nutzer['id']}", timeout=30)


@api
def test_api_betreuer_ist_der_verkaeufer_auf_allen_druckwegen(daten, verkaeuferin):
    lieferant = daten.lieferant()
    position = daten.position(daten.artikel(), purchase_price_per_1000=80.0,
                              supplier_id=lieferant["id"], supplier_name=lieferant["name"])
    angebot = daten.angebot(positionen=[position], seller_id=verkaeuferin["id"])
    angebot = daten.lesen(f"/api/sales-quotes/{angebot.get('id') or angebot.get('quote_id')}")
    assert angebot["seller_id"] == verkaeuferin["id"]
    kette = daten.lieferkette(angebot=angebot, laufzettel={"customer_reference": "REF-Betreuer"})
    sheet = daten.lesen(f"/api/running-sheets/by-quote/{angebot['id']}")
    anleger = _kuerzel(daten, sheet)
    assert anleger != "VEV", "der Testzugang darf nicht selbst VEV heissen"
    wege = (f"/api/running-sheets/by-quote/{angebot['id']}/pdf",
            f"/api/running-sheets/{sheet['id']}/pdf",
            f"/api/packing-items/{kette['verpackung'][0]['id']}/running-sheet/pdf")
    for pfad in wege:
        r = daten.s.get(f"{BASE_URL}{pfad}", timeout=60)
        assert r.status_code == 200, f"{pfad}: {r.text[:300]}"
        text = _pdf_text(r)
        assert "Betreuer:VEV" in text, (pfad, text[:200])
    # Nichts am Laufzettel gespeichert (abgeleitet, CLAUDE.md 5.13).
    nachher = daten.lesen(f"/api/running-sheets/by-quote/{angebot['id']}")
    assert nachher == sheet
