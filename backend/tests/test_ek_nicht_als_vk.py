"""
Der Preis der letzten Bestellung wird nie zum Verkaufspreis (seit 2026-11-25).

Die Verkaufsanfrage hat kein eigenes VK-Feld. Ihr Formular spiegelte den Preis
der ersten RPT-Angabe in ``price_per_1000`` der Position (`updateRptInfo`,
Speichern, Bestellimport) - und die Umwandlungen machten daraus den
Kundenpreis:

* ``convert-to-quote`` -> ``build_quote_item``: VK, Stueckpreis und Betrag
  des Angebots, auf dem PDF beim Kunden;
* ``convert-to-purchase`` -> ``sales_price_per_1000`` der Einkaufsanfrage, von
  dort ``convert-to-quote`` der Einkaufsanfrage -> ``sales_price_per_1000`` am
  Angebot -> AB -> Rechnungsvorbelegung (`invoice_position_price` liest das
  Feld vor ``price_per_1000``).

Die Regel steht in `utils.rpt.ohne_ek_preis` (gespiegelt in
`frontend/src/utils/rptPreis.js`): ein Preis, der dem einer RPT-Angabe der
Position gleicht, ist kein VK. ``convert-to-quote`` nimmt ausserdem den Preis,
den der Vorab-Dialog ausdruecklich mitschickt.

Nur Vorschau-Endpunkte - nie `send-email` (CLAUDE.md 5.9).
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

from utils.rpt import ek_preise, ohne_ek_preis  # noqa: E402
from _node import js_aufrufen  # noqa: E402

MARKE = 123.45            # Preis der letzten Bestellung (Einkauf)
MARKE_TEXT = r"123[.,]45"
VK = 150.0                # ein echter VK
EK_EA = 80.0              # Einkaufspreis, den der Einkauf in der EA nachtraegt


# ---------------------------------------------------------------------------
# Die Regel - und ihr Spiegel im Browser
# ---------------------------------------------------------------------------

def _rpt(preis=MARKE, **felder):
    r = {"order_number": "BEST-2025-00042", "date": "2025-03-04", "quantity": 20000,
         "price_per_1000": preis}
    r.update(felder)
    return r


# (Preis, Positionen, erwartet)
FAELLE = [
    (MARKE, [{"rpt_infos": [_rpt()]}], 0),                       # alter Spiegel
    ("123.45", [{"rpt_infos": [_rpt()]}], 0),
    (123.454, [{"rpt_infos": [_rpt()]}], 0),                      # auf den Cent gleich
    (123.46, [{"rpt_infos": [_rpt()]}], 123.46),                  # ein Cent daneben: VK
    (VK, [{"rpt_infos": [_rpt()]}], VK),                          # VK neben RPT
    (VK, [{"rpt_infos": [_rpt(), _rpt(VK)]}], 0),                 # gleich der zweiten Angabe
    (VK, [{"rpt_infos": [_rpt(None, sales_price_per_1000=VK)]}], 0),  # Altfeld der Angabe
    (VK, [{"rpt_infos": [_rpt(0)]}], VK),                         # Angabe ohne Preis
    (VK, [{}], VK),                                               # keine Angabe
    (VK, [{"order_number": "BEST-1", "price_per_1000": VK}], 0),  # Altformat an der Position
    (VK, [{"order_number": "", "price_per_1000": VK}], VK),
    (VK, [{"rpt_infos": []}, {"rpt_infos": [_rpt(VK)]}], 0),      # zweite Position (EA + VA)
    (VK, [None, {"rpt_infos": [_rpt()]}], VK),
    (0, [{"rpt_infos": [_rpt()]}], 0),
    (None, [{}], 0),
    ("", [{}], 0),
    ("abc", [{}], 0),
    ("12,5", [{}], 0),                                            # wie Pythons float()
    (-5, [{}], 0),
]


@pytest.mark.parametrize("preis,positionen,erwartet", FAELLE)
def test_regel(preis, positionen, erwartet):
    assert ohne_ek_preis(preis, *positionen) == erwartet


def test_ek_preise_altformat_nur_ohne_angaben():
    pos = {"order_number": "BEST-1", "price_per_1000": 99.0, "rpt_infos": [_rpt()]}
    assert ek_preise(pos) == [MARKE], "mit Angaben zaehlt der Positionspreis nicht als RPT"


def test_browser_entscheidet_gleich():
    faelle = [[preis, *positionen] for preis, positionen, _ in FAELLE]
    js = js_aufrufen("utils/rptPreis.js", "ohneEkPreis", faelle)
    py = [ohne_ek_preis(preis, *positionen) for preis, positionen, _ in FAELLE]
    assert js == py


# ---------------------------------------------------------------------------
# Ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_EKnichtVK")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _anfrage(daten, *, alt: bool, preis=None, rpt_preis=MARKE):
    """Eine Verkaufsanfrage mit RPT-Angabe. ``alt``: so, wie das Formular bis
    2026-11-25 speicherte (Positionspreis = RPT-Preis, Bestellnummer gespiegelt),
    sonst wie heute (Positionspreis leer)."""
    lieferant = daten.lieferant()
    if preis is None:
        preis = rpt_preis if alt else 0
    felder = dict(quantity=10000, price_per_1000=preis, supplier_id=lieferant["id"],
                  supplier_name=lieferant["name"], staffed_prices=[{"quantity": 10000}],
                  rpt_infos=[_rpt(rpt_preis, supplier_id=lieferant["id"],
                                  supplier_name=lieferant["name"])])
    if alt:
        felder.update(order_number="BEST-2025-00042", date="2025-03-04")
    va = daten.verkaufsanfrage(positionen=[daten.position(daten.artikel(), **felder)])
    return va, lieferant


def _angebot(daten, va_id, rumpf=None):
    from _testdaten import TIMEOUT
    kw = {"json": rumpf} if rumpf is not None else {}
    q = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va_id}/convert-to-quote",
                         timeout=TIMEOUT, **kw))
    daten.merken(f"/api/sales-quotes/{q['quote_id']}")
    return daten.lesen(f"/api/sales-quotes/{q['quote_id']}")


def _pdf_text(daten, pfad):
    from _testdaten import TIMEOUT
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    PyPDF2 = pytest.importorskip("PyPDF2")
    return " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)


@pytest.mark.parametrize("alt", [True, False], ids=["altes-formular", "neues-formular"])
def test_angebot_ohne_ausdruecklichen_preis(daten, alt):
    va, _ = _anfrage(daten, alt=alt)
    ang = _angebot(daten, va["id"])
    it = ang["items"][0]
    assert it["price_per_1000"] == 0, "der RPT-Preis wurde zum VK"
    assert it["unit_price"] == 0
    assert it["total_price"] == 0
    assert ang["subtotal"] == 0
    assert it["rpt_infos"][0]["price_per_1000"] == MARKE, "die RPT-Angabe bleibt fuers Bestell-PDF"
    text = _pdf_text(daten, f"/api/sales-quotes/{ang['id']}/pdf")
    assert not re.search(MARKE_TEXT, text), "Angebots-PDF nennt den Einkaufspreis"
    assert not re.search(r"1\.?234[.,]50", text), "Angebots-PDF nennt den Betrag zum Einkaufspreis"


@pytest.mark.parametrize("alt", [True, False], ids=["altes-formular", "neues-formular"])
def test_angebot_mit_preis_aus_dem_dialog(daten, alt):
    va, _ = _anfrage(daten, alt=alt)
    ang = _angebot(daten, va["id"], {"items": [{"position_number": 1, "price_per_1000": VK}]})
    it = ang["items"][0]
    assert it["price_per_1000"] == VK
    assert it["unit_price"] == pytest.approx(VK / 1000)
    assert it["total_price"] == pytest.approx(1500.0)
    assert ang["subtotal"] == pytest.approx(1500.0)


def test_dialog_darf_den_rpt_preis_bewusst_waehlen(daten):
    """Gleicht der eingegebene VK zufaellig dem RPT-Preis, gilt er trotzdem:
    ausdruecklich ist ausdruecklich."""
    va, _ = _anfrage(daten, alt=True)
    ang = _angebot(daten, va["id"], {"items": [{"position_number": 1, "price_per_1000": MARKE}]})
    assert ang["items"][0]["price_per_1000"] == MARKE


def test_ein_echter_vk_der_anfrage_bleibt(daten):
    """Nichts Legitimes geht verloren: ein gespeicherter Preis, der von jedem
    RPT-Preis abweicht (der VK, den der Vorab-Dialog ablegt), gilt weiter -
    auch ohne Rumpf."""
    va, _ = _anfrage(daten, alt=False, preis=VK)
    ang = _angebot(daten, va["id"])
    assert ang["items"][0]["price_per_1000"] == VK
    assert ang["items"][0]["total_price"] == pytest.approx(1500.0)


def test_anfrage_ohne_rpt_angabe_bleibt_wie_sie_war(daten):
    va = daten.verkaufsanfrage(positionen=[daten.position(
        daten.artikel(), quantity=10000, price_per_1000=VK, staffed_prices=[{"quantity": 10000}])])
    assert _angebot(daten, va["id"])["items"][0]["price_per_1000"] == VK


def test_unbekannte_position_im_rumpf(daten):
    from _testdaten import TIMEOUT
    va, _ = _anfrage(daten, alt=False)
    for rumpf, code in (({"items": [{"position_number": 7, "price_per_1000": VK}]}, 422),
                        ({"items": [{"position_number": 1, "price_per_1000": -1}]}, 422)):
        r = daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va['id']}/convert-to-quote",
                         json=rumpf, timeout=TIMEOUT)
        assert r.status_code == code, r.text[:300]
    assert daten.lesen(f"/api/sales-inquiries/{va['id']}")["status"] != "converted"


def _einkaufsanfrage(daten, va_id):
    from _testdaten import TIMEOUT
    ea_id = _ok(daten.s.post(f"{BASE_URL}/api/sales-inquiries/{va_id}/convert-to-purchase",
                             timeout=TIMEOUT))["purchase_inquiry_id"]
    daten.merken(f"/api/purchase-inquiries/{ea_id}")
    return ea_id


@pytest.mark.parametrize("alt", [True, False], ids=["altes-formular", "neues-formular"])
def test_einkaufsanfrage_traegt_keinen_ek_als_vk(daten, alt):
    from _testdaten import TIMEOUT
    va, lieferant = _anfrage(daten, alt=alt)
    ea_id = _einkaufsanfrage(daten, va["id"])
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    assert ea["items"][0]["sales_price_per_1000"] == 0, "der RPT-Preis wurde zum VK der EA"
    # Gegenprobe: die Mail an den Lieferanten nennt die RPT-Angabe weiter.
    html = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/email-preview",
                            json={"language": "de", "filter_supplier_id": lieferant["id"]},
                            timeout=TIMEOUT))["html"]
    assert "BEST-2025-00042" in html
    assert re.search(MARKE_TEXT, html), "die Mail nennt den letzten Einkaufspreis nicht mehr"


def test_echter_vk_geht_in_die_einkaufsanfrage(daten):
    va, _ = _anfrage(daten, alt=False, preis=VK)
    ea = daten.lesen(f"/api/purchase-inquiries/{_einkaufsanfrage(daten, va['id'])}")
    assert ea["items"][0]["sales_price_per_1000"] == VK


def _kette(daten, sales_preis):
    """Einkaufsanfrage aus einer Verkaufsanfrage im alten Format; der Einkauf
    traegt EK und Lieferzeit nach, ``sales_preis`` steht als VK an der EA
    (Altbestand: dort steht der RPT-Preis). Dann das Angebot und der Versuch
    einer AB, ohne das Angebot zwischendurch zu speichern.

    Seit 2026-11-25 (``test_ea_angebot_vk.py``) traegt die Angebotsposition den
    VK in ``price_per_1000`` (vorher den EK, den VK daneben in
    ``sales_price_per_1000``); ohne VK steht dort 0, und die AB ist gesperrt."""
    from _testdaten import TIMEOUT
    va, _ = _anfrage(daten, alt=True)
    ea_id = _einkaufsanfrage(daten, va["id"])
    ea = daten.lesen(f"/api/purchase-inquiries/{ea_id}")
    for it in ea["items"]:
        it.update(purchase_price_per_1000=EK_EA, delivery_time_min=2, delivery_time_max=3,
                  sales_price_per_1000=sales_preis)
    _ok(daten.s.put(f"{BASE_URL}/api/purchase-inquiries/{ea_id}", json={"items": ea["items"]},
                    timeout=TIMEOUT))
    q = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea_id}/convert-to-quote",
                         timeout=TIMEOUT))
    daten.merken(f"/api/sales-quotes/{q['quote_id']}")
    angebot = daten.lesen(f"/api/sales-quotes/{q['quote_id']}")
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{q['quote_id']}/convert-to-confirmation",
                     timeout=TIMEOUT)
    if r.status_code != 200:
        return angebot, r, None, None
    ab_id = r.json()["confirmation_id"]
    daten.merken(f"/api/order-confirmations/{ab_id}")
    ab = daten.lesen(f"/api/order-confirmations/{ab_id}")
    vorbelegung = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab_id}")
    return angebot, r, ab, vorbelegung


def test_kette_ueber_die_einkaufsanfrage_ohne_ek_als_vk(daten):
    angebot, antwort, ab, _ = _kette(daten, MARKE)
    preis = angebot["items"][0]["price_per_1000"]
    assert abs(preis - MARKE) >= 0.005, "RPT-Preis als VK im Angebot"
    assert preis != EK_EA, "EK als VK im Angebot"
    # Ohne VK keine AB an den Kunden - also auch keine Rechnung zum RPT-Preis.
    assert antwort.status_code == 409 and ab is None, antwort.text[:200]


def test_kette_mit_echtem_vk(daten):
    angebot, _, ab, vorbelegung = _kette(daten, VK)
    assert angebot["items"][0]["price_per_1000"] == VK
    assert ab["items"][0]["price_per_1000"] == VK
    assert vorbelegung["items"][0]["price_per_1000"] == VK
