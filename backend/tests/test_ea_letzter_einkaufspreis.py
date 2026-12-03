"""
Der an der Einkaufsanfrage geaenderte „Letzte Einkaufspreis“ bleibt und gilt
(seit 2026-11-26, CLAUDE.md 5.5g).

Die Detailseite der Einkaufsanfrage liess den Preis einer RPT-Angabe aendern
und schrieb ihn in eine parallele Liste ``rpt_purchase_prices``. Die kannte
kein Modell und las niemand: nach dem Neuladen war der Wert weg, Mail und
Bestell-PDF nannten weiter den Preis der Verkaufsanfrage. Auch die Angaben
selbst (``rpt_infos``) kannte ``PurchaseInquiryItem`` nicht - Anlegen verwarf
sie, Lesen blendete sie aus.

Heute traegt die Einkaufsposition ihre **eigene Kopie** der RPT-Angaben (im
Modell); ein geaenderter Preis steht dort. Mail, Positionsauswahl,
Einkaufsanfrage -> Angebot -> Bestellung nehmen die Kopie, die
Verkaufsanfrage nur, wo keine Kopie ist. Zurueck in die Verkaufsanfrage geht
nichts. Altbestand: ein Wert in ``rpt_purchase_prices`` wird beim Lesen in
die Angabe mit demselben Index uebernommen.

Nur Vorschau und PDF - nie `send-email` mit Empfaenger (CLAUDE.md 5.9).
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

from utils.rpt import rpt_der_einkaufsposition  # noqa: E402

ALT = 111.11      # Preis der Verkaufsanfrage
NEU = 99.99       # an der Einkaufsanfrage geaendert
ALT_TEXT, NEU_TEXT = r"111[.,]11", r"99[.,]99"
BESTELLNUMMER = "BEST-2025-00042"


# ---------------------------------------------------------------------------
# Altbestand: rpt_purchase_prices beim Lesen uebernehmen
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("item,erwartet", [
    ({"rpt_infos": [{"price_per_1000": ALT}], "rpt_purchase_prices": [NEU]}, [NEU]),
    ({"rpt_infos": [{"price_per_1000": ALT}], "rpt_purchase_prices": [None]}, [ALT]),   # nie geaendert
    ({"rpt_infos": [{"price_per_1000": ALT}], "rpt_purchase_prices": [""]}, [ALT]),
    ({"rpt_infos": [{"price_per_1000": ALT}, {"price_per_1000": 5}],
      "rpt_purchase_prices": [None, NEU]}, [ALT, NEU]),
    ({"rpt_infos": [{"price_per_1000": ALT}], "rpt_purchase_prices": [NEU, 7]}, [NEU]),   # ohne Angabe
    ({"rpt_infos": [], "rpt_purchase_prices": [NEU]}, []),                              # nicht zuordenbar
    ({"rpt_infos": [{"price_per_1000": ALT}]}, [ALT]),
    ({}, []),
])
def test_altbestand_wird_zugeordnet(item, erwartet):
    assert [r["price_per_1000"] for r in rpt_der_einkaufsposition(item)] == erwartet


def test_modell_liest_altbestand():
    from models.purchase import PurchaseInquiryItem
    pos = PurchaseInquiryItem(position_number=1, rpt_infos=[{"order_number": BESTELLNUMMER,
                                                             "price_per_1000": ALT}],
                              rpt_purchase_prices=[NEU])
    assert pos.rpt_infos[0].price_per_1000 == NEU
    assert "rpt_purchase_prices" not in pos.model_dump()


# ---------------------------------------------------------------------------
# Ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_EAletzterEK")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _einkaufsanfrage(daten):
    """Verkaufsanfrage mit RPT 111,11 -> Einkaufsanfrage."""
    from _testdaten import TIMEOUT
    lieferant = daten.lieferant()
    va = daten.verkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, price_per_1000=0, supplier_id=lieferant["id"],
        supplier_name=lieferant["name"], staffed_prices=[{"quantity": 10000}],
        rpt_infos=[{"order_number": BESTELLNUMMER, "date": "2025-03-04", "quantity": 20000,
                    "price_per_1000": ALT, "supplier_id": lieferant["id"]}])])
    ea_id = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-purchase",
                             timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    return va, ea_id, lieferant


def _speichern_wie_detailseite(daten, ea_id, preis, **felder):
    """So speichert die Detailseite: GET-Stand, Preis in der RPT-Angabe der
    Einkaufsposition, ganze Positionsliste per PUT."""
    from _testdaten import TIMEOUT
    items = daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"]
    items[0]["rpt_infos"][0]["price_per_1000"] = preis
    items[0].update(felder)
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": items},
                    timeout=TIMEOUT))


def _vorschau(daten, ea_id, lieferant_id):
    from _testdaten import TIMEOUT
    v = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                         json={"language": "de", "filter_supplier_id": lieferant_id}, timeout=TIMEOUT))
    ohne = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                            json={"language": "de"}, timeout=TIMEOUT))
    return v["html"] + v["positions_html"] + ohne["html"]


def _pdf_text(daten, pfad):
    from _testdaten import TIMEOUT
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    PyPDF2 = pytest.importorskip("PyPDF2")
    return " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)


def test_geaenderter_preis_bleibt_und_gilt_bis_zur_bestellung(daten):
    va, ea_id, lieferant = _einkaufsanfrage(daten)
    rpt = daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]["rpt_infos"]
    assert [r["price_per_1000"] for r in rpt] == [ALT], "die Umwandlung kopiert die Angabe"

    _speichern_wie_detailseite(daten, ea_id, NEU, purchase_price_per_1000=80.0,
                               delivery_time_min=2, delivery_time_max=3, sales_price_per_1000=150.0)
    rpt = daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]["rpt_infos"]
    assert rpt[0]["price_per_1000"] == NEU and rpt[0]["order_number"] == BESTELLNUMMER

    html = _vorschau(daten, ea_id, lieferant["id"])
    assert re.search(NEU_TEXT, html) and BESTELLNUMMER in html
    assert not re.search(ALT_TEXT, html), "die Mail nennt den Preis der Verkaufsanfrage"

    va_rpt = daten.lesen(f"/api/sales-inquiries/{va['id']}")["items"][0]["rpt_infos"]
    assert va_rpt[0]["price_per_1000"] == ALT, "die Verkaufsanfrage bleibt unveraendert"

    # -> Angebot -> Bestellung: das Bestell-PDF nennt den geaenderten Preis
    q = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote"))
    daten.merken(f"/api/sales-quotes/{q['quote_id']}")
    angebot = daten.lesen(f"/api/sales-quotes/{q['quote_id']}")
    assert angebot["items"][0]["rpt_infos"][0]["price_per_1000"] == NEU
    assert angebot["items"][0]["price_per_1000"] == 150.0
    kette = daten.lieferkette(angebot=angebot)
    text = _pdf_text(daten, f"/api/purchase-orders/{kette['bestellung']['id']}/pdf")
    assert re.search(NEU_TEXT, text) and BESTELLNUMMER in text
    assert not re.search(ALT_TEXT, text)


def test_geleerter_preis_zeile_ohne_preis(daten):
    _, ea_id, lieferant = _einkaufsanfrage(daten)
    _speichern_wie_detailseite(daten, ea_id, None)
    assert not daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]["rpt_infos"][0]["price_per_1000"]
    html = _vorschau(daten, ea_id, lieferant["id"])
    assert BESTELLNUMMER in html
    assert not re.search(ALT_TEXT, html) and not re.search(r"0[.,]00 €/1000", html)


def test_anlegen_behaelt_die_angaben(daten):
    lieferant = daten.lieferant()
    ea = daten.einkaufsanfrage(positionen=[daten.position(
        daten.artikel(), supplier_id=lieferant["id"], supplier_name=lieferant["name"],
        rpt_infos=[{"order_number": BESTELLNUMMER, "date": "2025-03-04", "quantity": 20000,
                    "price_per_1000": NEU, "supplier_id": lieferant["id"]}])])
    rpt = daten.lesen(f"/api/purchase-inquiries/{ea['id']}")["items"][0]["rpt_infos"]
    assert [(r["order_number"], r["price_per_1000"]) for r in rpt] == [(BESTELLNUMMER, NEU)]


def test_speichern_ohne_angaben_loescht_sie_nicht(daten):
    """Das Anlege-Formular schickt keine RPT-Angaben."""
    from _testdaten import TIMEOUT
    _, ea_id, _ = _einkaufsanfrage(daten)
    items = daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"]
    items[0].pop("rpt_infos")
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": items}, timeout=TIMEOUT))
    assert daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]["rpt_infos"][0]["price_per_1000"] == ALT


def test_altbestand_mit_rpt_purchase_prices(daten):
    """So speicherte die alte Detailseite: rohe Angaben der Verkaufsanfrage
    und daneben die geaenderten Preise je Index."""
    from _testdaten import TIMEOUT
    _, ea_id, lieferant = _einkaufsanfrage(daten)
    items = daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"]
    items[0]["rpt_purchase_prices"] = [NEU]
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": items}, timeout=TIMEOUT))
    assert daten.lesen(f"/api/purchase-inquiries/{ea_id}")["items"][0]["rpt_infos"][0]["price_per_1000"] == NEU
    html = _vorschau(daten, ea_id, lieferant["id"])
    assert re.search(NEU_TEXT, html) and not re.search(ALT_TEXT, html)


@pytest.mark.parametrize("vk", [NEU, ALT], ids=["geaendert", "verkaufsanfrage"])
def test_kein_rpt_preis_wird_vk(daten, vk):
    """Der geaenderte Preis der Einkaufsanfrage und der urspruengliche der
    Verkaufsanfrage sind beide Einkaufspreise (CLAUDE.md 5.5g)."""
    _, ea_id, _ = _einkaufsanfrage(daten)
    _speichern_wie_detailseite(daten, ea_id, NEU, purchase_price_per_1000=80.0,
                               delivery_time_min=2, delivery_time_max=3, sales_price_per_1000=vk)
    q = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote"))
    daten.merken(f"/api/sales-quotes/{q['quote_id']}")
    assert q["positions_without_price"] == [1]
    assert daten.lesen(f"/api/sales-quotes/{q['quote_id']}")["items"][0]["price_per_1000"] == 0
