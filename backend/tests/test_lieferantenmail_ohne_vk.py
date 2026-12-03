"""
Der Lieferant sieht nie den Verkaufspreis (seit 2026-11-25).

Die Mail der Einkaufsanfrage baute fuer eine Position **ohne** ``rpt_infos``
eine Zeile „zur letzten Bestellung“ aus ``order_number``, ``date``,
``quantity`` und ``sales_price_per_1000`` - Tagesdatum, Anfragemenge und
**Verkaufspreis**. Das Formular der Einkaufsanfrage („Nachbestellen“ mit dem
Festpreis der Lagerware) und jede Anfrage aus einer Verkaufsanfrage ohne
RPT-Angabe zeigten dem Lieferanten so „25.11.2026 – 10.000 – 100.00 €/1000“.
Heute liest der Rueckfall nur die ``rpt_``-Einzelfelder
(`email_service._rpt_altfelder`).

Dazu das Bestell-PDF: ohne Einkaufspreis fiel der Positionsbetrag beim
Bestellen auf den VK bzw. den Angebotsbetrag zurueck
(`sales.convert-to-purchase-order`) und stand als „Betrag“ beim Lieferanten.

Alles, was Kundenseite ist, traegt hier eine auffaellige Preis-Marke; keine
davon darf in einer Ausgabe an den Lieferanten stehen. Gegenproben: eine echte
RPT-Angabe erscheint weiter mit ihrem Preis, Menge und Staffeln erscheinen
weiter, der Einkaufspreis steht weiter auf dem Bestell-PDF.

Nur HTML-Erzeuger und Vorschau - nie `send-email` (CLAUDE.md 5.9).
"""
import io
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from services.email_service import EmailService  # noqa: E402

VK = 987.65            # Verkaufspreis je 1.000
VK_STAFFEL = 765.43    # VK einer Staffel
VK_VARIANTE = 876.54   # gewaehlter VK einer Variante
EK = 123.45            # Einkaufspreis je 1.000
KUNDE = "KundeGeheimGmbH"
RPT_PREIS = 111.11     # echte Vorbestellung - darf erscheinen

#: Jede Schreibweise der Kundenseite: Punkt oder Komma, mit Tausenderpunkt.
VERBOTEN = [r"987[.,]65", r"765[.,]43", r"876[.,]54", r"0[.,]98765",
            r"4\.?938[.,]25",  # 5.000 x VK / 1.000
            KUNDE]


def _ohne_kundenseite(text: str, wo: str):
    funde = [m for m in VERBOTEN if re.search(m, text)]
    assert not funde, f"{wo}: Kundenseite beim Lieferanten: {funde}"


def _position(**felder):
    """Eine Position, wie Formular und Umwandlung sie schreiben: Tagesdatum,
    Menge, VK - und keine RPT-Angabe."""
    pos = {"id": "p1", "position_number": 1, "article_name": "Flachbeutel",
           "width": 100, "length": 200, "material": "ldpe", "material_thickness": 50,
           "date": "2026-11-25", "order_number": None, "quantity": 5000,
           "sales_price_per_1000": VK, "price_per_1000": VK, "unit_price": VK / 1000,
           "total_price": 4938.25, "customer_name": KUNDE,
           "staffed_prices": [{"quantity": 5000, "price_per_1000": VK_STAFFEL},
                              {"quantity": 10000}],
           "variants": [{"quantity": 5000, "selected_vk_per_1000": VK_VARIANTE,
                         "purchase_price_per_1000": EK, "material": "ldpe"}],
           "supplier_id": "lief-1"}
    pos.update(felder)
    return pos


def _anfrage(positionen):
    return {"inquiry_number": "EA-2026-00097", "customer_name": KUNDE,
            "customer_id": "k-1", "items": positionen}


ERZEUGER = {
    "mail": lambda a, sprache, filt: EmailService().generate_purchase_inquiry_email_html(
        a, None, sprache, filter_supplier_id=filt),
    "auswahl": lambda a, sprache, filt: EmailService().generate_purchase_inquiry_positions_html(
        a, sprache, filter_supplier_id=filt),
}


@pytest.mark.parametrize("erzeuger", ERZEUGER)
@pytest.mark.parametrize("sprache", ["de", "en", "tr"])
@pytest.mark.parametrize("filt", [None, "lief-1"])
def test_einkaufsanfrage_ohne_rpt_zeigt_keinen_vk(erzeuger, sprache, filt):
    html = ERZEUGER[erzeuger](_anfrage([_position()]), sprache, filt)
    _ohne_kundenseite(html, f"{erzeuger}/{sprache}/{filt}")
    # Gegenprobe: Menge und Staffeln stehen weiter da.
    assert "5.000" in html and "10.000" in html
    # Das Tagesdatum ist keine Vorbestellung.
    assert "25.11.2026" not in html


@pytest.mark.parametrize("erzeuger", ERZEUGER)
def test_gruppe_weitere_masse_zeigt_keinen_vk(erzeuger):
    html = ERZEUGER[erzeuger](_anfrage([
        _position(id="a", group_id="g"),
        _position(id="b", position_number=2, group_id="g", width=300, length=400),
    ]), "de", None)
    _ohne_kundenseite(html, erzeuger)
    assert "100 x 200 mm" in html and "300 x 400 mm" in html


@pytest.mark.parametrize("erzeuger", ERZEUGER)
def test_echte_rpt_angabe_erscheint_weiter(erzeuger):
    html = ERZEUGER[erzeuger](_anfrage([_position(rpt_infos=[
        {"order_number": "BEST-2025-00042", "date": "2025-03-04", "quantity": 20000,
         "price_per_1000": RPT_PREIS}])]), "de", None)
    _ohne_kundenseite(html, erzeuger)
    assert "BEST-2025-00042 – 04.03.2025 – 20.000 – 111.11 €/1000" in html


def test_altbestand_rpt_einzelfelder_erscheinen():
    """Die ``rpt_``-Einzelfelder aus der Zeit vor ``rpt_infos`` gelten weiter."""
    html = ERZEUGER["mail"](_anfrage([_position(
        rpt_order_number="ALT-7", rpt_date="2024-01-02", rpt_quantity=3000,
        rpt_price_per_1000=RPT_PREIS)]), "de", None)
    _ohne_kundenseite(html, "altbestand")
    assert "ALT-7 – 02.01.2024 – 3.000 – 111.11 €/1000" in html


def test_bestellnummer_an_der_position_allein_ist_keine_rpt_angabe():
    """``order_number`` an der Position spiegelt nur die erste RPT-Angabe; ohne
    ``rpt_infos`` (Angabe geloescht) ist sie veraltet."""
    html = ERZEUGER["mail"](_anfrage([_position(order_number="BEST-VERALTET")]), "de", None)
    assert "BEST-VERALTET" not in html


# ---------------------------------------------------------------------------
# Ueber die API: Vorschau, Bestell-PDF, Bestell-Mail
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
api = pytest.mark.skipif(not BASE_URL, reason="REACT_APP_BACKEND_URL fehlt")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_OhneVK")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _vorschauen(daten, ea_id, lieferant_id):
    from _testdaten import TIMEOUT
    for sprache in ("de", "en", "tr"):
        for rumpf in ({"language": sprache}, {"language": sprache, "filter_supplier_id": lieferant_id}):
            html = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                                    json=rumpf, timeout=TIMEOUT))
            _ohne_kundenseite(html["html"], f"Vorschau {rumpf}")
            _ohne_kundenseite(html["positions_html"], f"Positionsauswahl {rumpf}")
            assert "5.000" in html["html"], "Gegenprobe: die Menge steht in der Mail"
        get = _ok(daten.s.get(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                              params={"language": sprache}, timeout=TIMEOUT))
        _ohne_kundenseite(get["html"], f"GET-Vorschau {sprache}")


@api
def test_direktanlage_wie_nachbestellen(daten):
    """So schickt das Formular „Nachbestellen“ die Position: Tagesdatum,
    Festpreis als VK, keine RPT-Angabe."""
    lieferant = daten.lieferant()
    kunde = daten.kunde(company=f"{KUNDE} {lieferant['id'][:4]}")
    ea = daten.einkaufsanfrage(kunde=kunde, positionen=[daten.position(
        daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        date="2026-11-25", order_number="", quantity=5000, sales_price_per_1000=VK,
        purchase_price_per_1000=EK, staffed_prices=[{"quantity": 5000}])])
    _vorschauen(daten, ea["id"], lieferant["id"])


@api
def test_aus_einer_verkaufsanfrage(daten):
    """`convert-to-purchase` schreibt `date`, `quantity` und den VK als
    `sales_price_per_1000` - ohne RPT-Angabe."""
    from _testdaten import TIMEOUT
    lieferant = daten.lieferant()
    kunde = daten.kunde(company=f"{KUNDE} {lieferant['id'][:4]}")
    va = daten.verkaufsanfrage(kunde=kunde, positionen=[daten.position(
        daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        date="2026-11-25", quantity=5000, price_per_1000=VK,
        staffed_prices=[{"quantity": 5000}])])
    ea_id = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                             timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    assert ea["items"][0]["sales_price_per_1000"] == VK, "Vorbedingung: der VK steht an der Position"
    assert not ea["items"][0].get("rpt_infos")
    _vorschauen(daten, ea_id, lieferant["id"])


def _pdf_text(daten, oid):
    from _testdaten import TIMEOUT
    r = daten.s.get(f"{BASE_URL}/api/purchase-orders/{oid}/pdf", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    PyPDF2 = pytest.importorskip("PyPDF2")
    return " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)


def _bestellung(daten, **position):
    lieferant = daten.lieferant()
    kunde = daten.kunde(company=f"{KUNDE} {lieferant['id'][:4]}")
    felder = dict(supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                  quantity=5000, price_per_1000=VK)
    felder.update(position)
    angebot = daten.angebot(kunde=kunde, positionen=[daten.position(daten.artikel(), **felder)])
    daten.freigeben(angebot["id"])
    return daten.bestellen(angebot["id"])


@api
def test_bestell_pdf_und_mail_ohne_vk(daten):
    from _testdaten import TIMEOUT
    best = _bestellung(daten, purchase_price_per_1000=EK)
    text = _pdf_text(daten, best["id"])
    _ohne_kundenseite(text, "Bestell-PDF")
    assert re.search(r"123[.,]45", text), "Gegenprobe: der EK steht auf dem Bestell-PDF"
    html = _ok(daten.s.post(f"{BASE_URL}/api/purchase-orders/{best['id']}/email-preview",
                            json={"language": "de"}, timeout=TIMEOUT))["html"]
    _ohne_kundenseite(html, "Bestell-Mail")


@api
def test_bestellung_ohne_ek_traegt_nicht_den_vk(daten):
    """Ohne Einkaufspreis ist der Positionsbetrag 0 - nicht VK x Menge."""
    best = _bestellung(daten, purchase_price_per_1000=None)
    assert best["items"][0]["total_price"] == 0
    _ohne_kundenseite(_pdf_text(daten, best["id"]), "Bestell-PDF ohne EK")


# ---------------------------------------------------------------------------
# RPT-Angabe ohne Preis (Bestellimport ohne EK, seit 2026-11-25)
# ---------------------------------------------------------------------------
#
# Der Bestellimport der Verkaufsanfrage laesst den Preis leer, wenn die alte
# Bestellung keinen Einkaufspreis hat (`rptPreisAusBestellung`); gespeichert
# steht dann 0 (`RptInfo.price_per_1000`). Die Zeile nennt Nummer, Datum und
# Menge - kein „0.00 €/1000“.

RPT_OHNE_PREIS = {"order_number": "BEST-2025-00042", "date": "2025-03-04", "quantity": 20000,
                  "price_per_1000": 0}


@pytest.mark.parametrize("erzeuger", ERZEUGER)
@pytest.mark.parametrize("preis", [0, None, ""])
def test_rpt_ohne_preis_ohne_preisteil(erzeuger, preis):
    html = ERZEUGER[erzeuger](_anfrage([_position(rpt_infos=[{**RPT_OHNE_PREIS, "price_per_1000": preis}])]),
                              "de", None)
    assert "BEST-2025-00042 – 04.03.2025 – 20.000" in html
    assert "BEST-2025-00042 – 04.03.2025 – 20.000 –" not in html
    assert "0.00 €/1000" not in html
    _ohne_kundenseite(html, erzeuger)


@api
def test_bestell_pdf_rpt_ohne_preis(daten):
    best = _bestellung(daten, purchase_price_per_1000=EK, rpt_infos=[RPT_OHNE_PREIS])
    text = _pdf_text(daten, best["id"])
    _ohne_kundenseite(text, "Bestell-PDF mit RPT ohne Preis")
    flach = re.sub(r"\s+", " ", text)
    assert "BEST-2025-00042 – 04.03.2025 – 20.000" in flach, flach[:600]
    # Kein vierter Teil: hinter der Menge folgt kein „ – Preis“ (die
    # naechste Spalte des PDFs ist der EK der Position).
    assert not re.search(r"BEST-2025-00042 – 04\.03\.2025 – 20\.000\s*–", flach)
