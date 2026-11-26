"""Die Frachtkosten werden berechnet (CLAUDE.md §5.6b).

Reine Unit-Tests: keine laufende API, keine Datenbank, **kein `send-email`**
(CLAUDE.md §5.9). Das Rechnungs-PDF und die ZUGFeRD-XML werden wirklich
erzeugt — beide muessen auf den Cent dieselben Zahlen zeigen.

Hintergrund: Bis 2026-09-18 konnte die Fracht die Rechnung gar nicht erreichen —
`Invoice` hatte kein Feld dafuer. Auf der Auftragsbestaetigung stand sie als
Zeile **zwischen** Steuer und Gesamtbetrag, ohne mitgerechnet zu werden.

Braucht `JWT_SECRET` im Environment, weil der Import `routes/` nachzieht
(CLAUDE.md §8).
"""
import os
import re
import sys
from pathlib import Path

import pytest

os.environ.setdefault("JWT_SECRET", "test-secret-fuer-den-import")
os.environ.setdefault("MONGO_URL", "mongodb://localhost:27017")

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from einvoice_generator import create_einvoice_generator  # noqa: E402
from models.invoice import CreditNote, CreditNoteCreate, Invoice, InvoiceCreate  # noqa: E402
from services.pdf_service import PDFService  # noqa: E402
from utils.pricing import (TRANSPORT_LABEL, document_lines, frachtbetrag,  # noqa: E402
                          ist_frei_haus, recalculate_totals, transport_lines)
from utils.tax import document_totals  # noqa: E402


KUNDE = {"id": "k1", "company": "Probe GmbH", "billing_address": {"country": "Deutschland"}}
FIRMA = {"company_name": "Enol", "street": "A 1", "zip": "12345", "city": "B",
         "country": "DE", "vat_id": "DE123456789", "tax_number": "1/2/3"}
WAREN = [
    {"article_name": "Beutel 19%", "quantity": 10000, "price_per_1000": 100.0,
     "total_price": 1000.0, "tax_rate": 19.0},
    {"article_name": "Druck 7%", "quantity": 5000, "price_per_1000": 100.0,
     "total_price": 500.0, "tax_rate": 7.0},
]


def rechnung(**extra):
    return {"id": "r1", "invoice_number": "AR-2026-00001", "invoice_type": "outgoing",
            "invoice_date": "2026-09-18T00:00:00+00:00",
            "due_date": "2026-10-18T00:00:00+00:00",
            "customer_id": "k1", "customer_name": "Probe GmbH",
            "items": WAREN, **extra}


# ---------------------------------------------------------------------------
# Die Aufteilung
# ---------------------------------------------------------------------------

def test_ein_steuersatz_gibt_eine_zeile():
    zeilen = transport_lines(80, [{"net": 1000.0, "tax_rate": 19.0}])
    assert len(zeilen) == 1
    assert zeilen[0]["net"] == 80.0 and zeilen[0]["tax_rate"] == 19.0
    assert zeilen[0]["name"] == TRANSPORT_LABEL


def test_gemischte_saetze_werden_im_verhaeltnis_aufgeteilt():
    """Fracht ist eine **Nebenleistung** und teilt das Schicksal der
    Hauptleistung. Bei zwei Saetzen im Beleg geht das nur anteilig."""
    zeilen = transport_lines(100, [{"net": 1000.0, "tax_rate": 19.0},
                                   {"net": 500.0, "tax_rate": 7.0}])
    anteile = {z["tax_rate"]: z["net"] for z in zeilen}
    assert anteile == {19.0: 66.67, 7.0: 33.33}


@pytest.mark.parametrize("betrag", [10.01, 0.03, 999.99, 7.77])
def test_die_aufteilung_geht_cent_genau_auf(betrag):
    """Sonst waere die ZUGFeRD-XML nicht mehr rechenbar: die Summe der Zeilen
    muss den Belegbetrag treffen."""
    waren = [{"net": 333.33, "tax_rate": 19.0}, {"net": 333.33, "tax_rate": 7.0},
             {"net": 333.34, "tax_rate": 0.0}]
    zeilen = transport_lines(betrag, waren)
    assert round(sum(z["net"] for z in zeilen), 2) == round(betrag, 2)


@pytest.mark.parametrize("wert", [0, None, "", -5, "abc"])
def test_ohne_fracht_keine_zeile(wert):
    assert transport_lines(wert, [{"net": 100.0, "tax_rate": 19.0}]) == []


def test_ohne_warenzeile_gilt_der_regelsatz():
    """Kommt in der Praxis nicht vor, darf aber nicht werfen. Ob der Kunde
    steuerfrei ist, entscheidet ohnehin erst `resolve_tax_case`."""
    zeilen = transport_lines(50, [])
    assert len(zeilen) == 1 and zeilen[0]["tax_rate"] == 19.0


def test_eine_nullzeile_zieht_keine_fracht_auf_sich():
    """Eine nicht freigegebene Position hat den Nettobetrag 0 — sie darf keinen
    Frachtanteil bekommen, sonst verschwaende er in einer leeren Gruppe."""
    zeilen = transport_lines(90, [{"net": 900.0, "tax_rate": 19.0},
                                  {"net": 0.0, "tax_rate": 7.0}])
    assert {z["tax_rate"]: z["net"] for z in zeilen} == {19.0: 90.0}


# ---------------------------------------------------------------------------
# Die Summen
# ---------------------------------------------------------------------------

def test_die_fracht_steckt_im_nettobetrag():
    ohne = document_totals(WAREN, KUNDE, {})
    mit = document_totals(WAREN, KUNDE, {}, transport_costs=100.0)
    assert ohne[0] == 1500.0 and mit[0] == 1600.0
    assert mit[1] == 240.0            # 19 % auf 1066,67 + 7 % auf 533,33
    assert mit[2] == 1840.0


def test_die_gruppen_tragen_die_fracht_anteilig():
    _netto, _steuer, _brutto, gruppen = document_totals(
        WAREN, KUNDE, {}, transport_costs=100.0)
    basen = {g.case.rate: g.basis for g in gruppen}
    assert basen == {19.0: 1066.67, 7.0: 533.33}


def test_die_fracht_steht_als_eigene_zeile():
    zeilen = document_lines(WAREN, {}, 100.0)
    fracht = [z for z in zeilen if z.get("is_transport")]
    assert len(fracht) == 2
    assert all(z["quantity"] == 1.0 and z["price_basis"] == 1 for z in fracht)


# ---------------------------------------------------------------------------
# PDF und ZUGFeRD-XML duerfen nicht auseinanderlaufen (CLAUDE.md §5.6)
# ---------------------------------------------------------------------------

def test_pdf_und_xml_zeigen_dieselben_betraege():
    beleg = rechnung(transport_costs=100.0, transport_provider="Spedition Meier")

    dienst = PDFService()
    dienst._cliche_multipliers = {}
    html = dienst.generate_invoice_html(beleg, KUNDE)
    assert html.count(TRANSPORT_LABEL) == 2, "je Steuersatz eine Frachtzeile"
    assert "Spedition Meier" in html

    roh = create_einvoice_generator().build_xml(beleg, company=FIRMA, customer=KUNDE)
    roh = roh.decode("utf-8") if isinstance(roh, bytes) else roh

    def betrag(tag):
        return re.findall(rf"<ram:{tag}[^>]*>([^<]+)<", roh)

    assert betrag("TaxBasisTotalAmount") == ["1600.00"]
    assert betrag("TaxTotalAmount") == ["240.00"]
    assert betrag("GrandTotalAmount") == ["1840.00"]
    # Und die Zeilen summieren sich auf genau diesen Nettobetrag.
    zeilen = [float(x) for x in betrag("LineTotalAmount")]
    assert round(sum(zeilen[:-1]), 2) == 1600.00


def test_ohne_fracht_bleibt_alles_wie_zuvor():
    """Der Normalfall darf sich durch die Erweiterung nicht aendern."""
    dienst = PDFService()
    dienst._cliche_multipliers = {}
    html = dienst.generate_invoice_html(rechnung(), KUNDE)
    assert TRANSPORT_LABEL not in html
    assert document_totals(WAREN, KUNDE, {})[:3] == (1500.0, 225.0, 1725.0)


# ---------------------------------------------------------------------------
# Die Fracht muss durch die ganze Kette
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("modell", [Invoice, InvoiceCreate, CreditNote, CreditNoteCreate])
def test_jedes_belegmodell_fuehrt_die_fracht(modell):
    """Auch die Gutschrift: sonst schriebe eine Vollgutschrift weniger gut, als
    die Rechnung gefordert hat — die Differenz bliebe als Restforderung."""
    assert "transport_costs" in modell.model_fields
    assert "transport_provider" in modell.model_fields


def _argumente(quelle: str, ab: int) -> str:
    """Die Argumentliste eines Aufrufs, ab der oeffnenden Klammer."""
    tiefe = 1
    for i in range(ab, len(quelle)):
        if quelle[i] == "(":
            tiefe += 1
        elif quelle[i] == ")":
            tiefe -= 1
            if tiefe == 0:
                return quelle[ab:i]
    return quelle[ab:]


def test_jede_summenstelle_reicht_die_fracht_durch():
    """Der Sucher. Eine vergessene Stelle zeigte einen anderen Betrag als das
    PDF — genau die Klasse Fehler, wegen der `document_totals` ueberhaupt
    existiert (AUDIT.md #17)."""
    for datei in ("routes/helpers/betraege.py", "routes/invoices.py",
                  "routes/datev.py", "routes/warehouse.py", "einvoice_generator.py"):
        quelle = (BACKEND / datei).read_text(encoding="utf-8")
        # Je Aufruf die Argumentliste ansehen, nicht bloss Woerter zaehlen: die
        # Definition steht in utils/tax.py, hier sind es ausschliesslich Aufrufe.
        for treffer in re.finditer(r"document_totals\(", quelle):
            assert "transport_costs=" in _argumente(quelle, treffer.end()), (
                f"{datei}: ein document_totals-Aufruf reicht die Fracht nicht durch")


def test_die_fracht_kommt_aus_der_auftragsbestaetigung():
    """**Nicht** aus dem Frachtsatz. Dort steht, was der Spediteur kostet;
    berechnet wird, was mit dem Kunden vereinbart wurde — und auch das nur,
    wenn die Freigrenze nicht greift (`belegfracht`), gemessen an der
    bestaetigten Menge der AB und nur auf der ersten Rechnung des Auftrags
    (`rechnungsfracht`, beides seit 2026-11-26)."""
    quelle = (BACKEND / "routes" / "warehouse.py").read_text(encoding="utf-8")
    assert "fracht_kosten, _schon = await rechnungsfracht(db, oc)" in quelle


# ---------------------------------------------------------------------------
# Frei Haus
# ---------------------------------------------------------------------------

def beleg_mit_warenwert(wert):
    """Ein Beleg mit einer Position, deren Einzelkombination ``wert`` traegt.
    Seit 2026-11-26 entscheidet der Warenwert des Auftrags ueber die
    Positionen (`auftrag_frei_haus`, CLAUDE.md 5.6b), nicht mehr die
    gewaehlte Kombination allein - ohne Positionen gilt unfrei."""
    pos = {"position_number": 1, "article_name": "Beutel", "quantity": 10000,
           "price_per_1000": 10}
    return {"transport_costs": 80.0, "items": [pos], "transport_calculation_data": {
        "combinations": [{"label": "Pos. 1 – Beutel (10.000 Stk)", "wert_eur": wert}],
        "combo_selections": {"Pos. 1 – Beutel (10.000 Stk)": {}}}}


@pytest.mark.parametrize("wert,frei", [(1200, True), (900, True), (899.99, False), (0, False)])
def test_die_freigrenze_entscheidet(wert, frei):
    """Erreicht der Warenwert die Grenze, liefert das Haus frei."""
    beleg = beleg_mit_warenwert(wert)
    assert ist_frei_haus(beleg, 900) is frei
    assert frachtbetrag(beleg, 900) == (0.0 if frei else 80.0)


def test_ohne_positionen_wird_berechnet():
    """Ohne Positionen laesst sich kein Warenwert bestimmen: der von Hand
    eingetragene Betrag wird berechnet. (Bis 2026-11-26 hiess der Test
    „ohne Kalkulation wird berechnet“; heute entscheidet auch ohne
    Rechnerdaten der Warenwert VK x Menge, siehe test_fracht_nach_summe.)"""
    assert frachtbetrag({"transport_costs": 80.0}, 900) == 80.0


@pytest.mark.parametrize("beleg", [None, {}, {"transport_costs": None},
                                   {"transport_costs": "abc"}])
def test_kein_betrag_gibt_null(beleg):
    assert frachtbetrag(beleg, 900) == 0.0


def test_das_kundenkennzeichen_zaehlt_nicht():
    """`customer.frei_haus` ist ein Hinweis fuers Lager und war noch nie eine
    Preisregel. Es hier einzurechnen waere eine kaufmaennische Entscheidung —
    am 2026-09-18 ausdruecklich gegen sie entschieden."""
    beleg = {"transport_costs": 80.0, "frei_haus": True}
    assert frachtbetrag(beleg, 900) == 80.0


def test_die_regel_steht_nur_noch_an_einer_stelle():
    """Sie stand als einzige Fassung im AB-Template und wirkte damit nur auf die
    Anzeige eines einzigen Dokuments. Wer sie dort wieder ausschreibt, laesst
    Angebot und Rechnung eine andere Antwort geben."""
    template = (BACKEND / "services" / "templates" /
                "order_confirmation.py").read_text(encoding="utf-8")
    assert "ist_frei_haus" in template
    assert "wert_eur" not in template, "die Regel ist wieder ins Template gewandert"


def test_die_fracht_steckt_in_der_angebotssumme():
    """Angebot und Auftragsbestaetigung rechnen sie seit 2026-09-18 mit.

    Vorher stand sie auf dem AB-PDF als Zeile **zwischen** Steuer und
    Gesamtbetrag, ohne addiert zu werden — der gedruckte Beleg ging sichtbar
    nicht auf.
    """
    positionen = [{"total_price": 1000.0}]
    ohne = recalculate_totals(positionen, customer=None)
    mit = recalculate_totals(positionen, customer=None, transport_costs=100.0)
    assert ohne[0] == 1000.0 and mit[0] == 1100.0
    assert mit[2] == round(1100.0 * 1.19, 2)


def test_jede_angebotssumme_reicht_die_fracht_durch():
    """Der Sucher ueber die zehn Rechenstellen in Verkauf und Einkauf."""
    for datei in ("routes/sales.py", "routes/purchase.py"):
        quelle = (BACKEND / datei).read_text(encoding="utf-8")
        for name in ("recalculate_quote_totals", "recalculate_totals"):
            for treffer in re.finditer(rf"(?<!def ){name}\(", quelle):
                argumente = _argumente(quelle, treffer.end())
                if "items" not in argumente and "quote_items" not in argumente:
                    continue   # die Weiterreichung im Alias selbst
                assert "transport_costs" in argumente, (
                    f"{datei}: ein {name}-Aufruf reicht die Fracht nicht durch")
