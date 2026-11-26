"""
Einkaufsanfrage -> Angebot: der Positionspreis ist der Verkaufspreis, nie der
Einkaufspreis (seit 2026-11-25, CLAUDE.md 5.1b).

Bis dahin baute `convert_purchase_inquiry_to_sales_quote` eine eigene Fassung
der Angebotsposition und schrieb den **EK** nach ``price_per_1000``, den VK
daneben in ``sales_price_per_1000`` - ein Feld, das ``QuoteItem`` nicht kennt
und das die Freigabe (``ApprovalModal`` speichert die Positionen per PUT)
abstreift. Eine Position ohne Varianten (eine Menge, ein Material - der
Normalfall) stand damit auf Detailseite, in den Summen, auf AB und Rechnung
zum Einkaufspreis. Mit Varianten rechnete das AB-PDF den Zeilenbetrag aus dem
gespeicherten ``total_price`` = Menge x EK: Preis 120 €/1000, Betrag zum EK,
Gesamtbetrag zu klein.

Heute:
- die Umwandlung nutzt `build_quote_item` (VK, sonst VK der Basis-Variante,
  sonst 0) und meldet ``positions_without_price``;
- Freigabe, Versand und AB eines Angebots aus der Einkaufsanfrage mit einer
  Position ohne VK: 409;
- das AB-PDF rechnet den Betrag aus derselben Quelle wie den Preis.

Auffaellige Preise: EK 80, VK 120 (Varianten EK 80/70, VK 120/110).
Nur Vorschau und Pruefungen - `send-email` nie mit Empfaenger (CLAUDE.md 5.9).
"""
import asyncio
import inspect
import io
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("JWT_SECRET", "test-secret")

from utils.pricing import ohne_verkaufspreis, positionen_ohne_verkaufspreis  # noqa: E402

EK, VK = 80.0, 120.0
EK_TEXT = r"(?<![\d.])80,00"   # "80,00", nicht "1.280,00"


# ---------------------------------------------------------------------------
# Die Regel "ohne Verkaufspreis"
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("position,erwartet", [
    ({"quantity": 1000, "price_per_1000": 0}, True),
    ({"quantity": 1000, "price_per_1000": VK}, False),
    ({"quantity": 1000, "price_per_1000": 0, "sales_price_per_1000": VK}, False),   # Altbestand
    ({"quantity": 1000, "price_per_1000": 0, "is_stock_item": True}, True),         # Lagerware (seit 2026-11-26)
    ({"quantity": 1000, "price_per_1000": 0, "approved": False}, False),            # abgewaehlt
    ({"quantity": 1000, "price_per_1000": 0,                                        # VK nur an
      "variants": [{"quantity": 1000, "is_base": True},                              # einer Staffel:
                   {"quantity": 2000, "selected_vk_per_1000": 110}]}, False),       # keine Sperre
    ({"quantity": 1000, "price_per_1000": 0,
      "variants": [{"quantity": 1000, "is_base": True, "purchase_price_per_1000": EK}]}, True),
])
def test_ohne_verkaufspreis(position, erwartet):
    assert ohne_verkaufspreis(position) is erwartet


def test_positionsnummern():
    items = [{"position_number": 1, "price_per_1000": VK}, {"position_number": 2, "price_per_1000": 0},
             {"price_per_1000": 0}]
    assert positionen_ohne_verkaufspreis(items) == [2, 3]


def test_angebote_aus_der_einkaufsanfrage_sind_gesperrt():
    """Seit 2026-11-26 gilt das fuer jedes Angebot
    (`test_angebot_ohne_vk_gesperrt.py`); bis dahin nur fuer diese."""
    from fastapi import HTTPException
    from routes.sales import assert_verkaufspreise
    items = [{"position_number": 1, "price_per_1000": 0}]
    for angebot in ({"purchase_inquiry_id": "ea", "items": items}, {"items": items}):
        with pytest.raises(HTTPException) as fehler:
            assert_verkaufspreise(angebot, "Die Freigabe")
        assert fehler.value.status_code == 409 and "Position 1" in fehler.value.detail


def test_reihenfolge_in_den_endpunkten():
    """Freigabe, AB und Versand pruefen - der Versand vor Empfaenger, Bremse
    und Rendern."""
    from routes import sales
    for funktion in (sales.approve_sales_quote, sales.convert_quote_to_confirmation,
                     sales.send_sales_quote_email):
        assert "assert_verkaufspreise(quote" in inspect.getsource(funktion), funktion.__name__
    quelle = inspect.getsource(sales.send_sales_quote_email)
    pruefung = quelle.index("assert_verkaufspreise(")
    for danach in ("pruefe_empfaenger_liste(", "schutz.pruefen(", "angebots_pdf_html(",
                   "render_quote_email("):
        assert pruefung < quelle.index(danach), danach


# ---------------------------------------------------------------------------
# AB-PDF: Betrag aus derselben Quelle wie der Preis (auch fuer Altbelege)
# ---------------------------------------------------------------------------

def _ab_html(position: dict) -> str:
    from services.pdf_service import PDFService
    ab = {"confirmation_number": "AB-TEST-1", "items": [position],
          "tax_rate": 19, "created_at": "2026-11-25T10:00:00"}
    return PDFService().generate_order_confirmation_html(ab, {"company": "TEST Kunde"})


def test_ab_pdf_altbeleg_mit_varianten():
    """So steht eine alte AB aus dem EA-Weg in der Datenbank: Variante mit VK
    gewaehlt, ``total_price`` = Menge x EK."""
    html = _ab_html({
        "article_name": "TEST Beutel", "quantity": 20000, "selected_quantity": 20000,
        "price_per_1000": EK, "purchase_price_per_1000": EK, "total_price": 1600.0,
        "variants": [{"quantity": 10000, "is_base": True, "selected_vk_per_1000": 120.0},
                     {"quantity": 20000, "selected_vk_per_1000": 110.0}]})
    assert "110,00" in html
    assert "2.200,00" in html and "2.618,00" in html
    assert "1.600,00" not in html and "1.904,00" not in html


def test_ab_pdf_abgewaehlte_position_zaehlt_nicht():
    html = _ab_html({"article_name": "TEST Beutel", "quantity": 1000, "price_per_1000": VK,
                     "total_price": 120.0, "approved": False})
    assert "142,80" not in html


# ---------------------------------------------------------------------------
# Ueber die API
# ---------------------------------------------------------------------------

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")


@pytest.fixture(scope="module")
def daten():
    if not BASE_URL:
        pytest.skip("REACT_APP_BACKEND_URL fehlt")
    from _testdaten import Testdaten, sitzung
    d = Testdaten(sitzung(), "TEST_EAangebotVK")
    yield d
    d.aufraeumen()


def _ok(r):
    assert r.status_code in (200, 201), f"{r.request.method} {r.url}: {r.status_code} {r.text[:300]}"
    return r.json()


def _pdf(daten, pfad):
    from _testdaten import TIMEOUT
    r = daten.s.get(f"{BASE_URL}{pfad}", timeout=TIMEOUT)
    assert r.status_code == 200, r.text[:300]
    PyPDF2 = pytest.importorskip("PyPDF2")
    return " ".join(s.extract_text() or "" for s in PyPDF2.PdfReader(io.BytesIO(r.content)).pages)


def _angebot_aus_ea(daten, *, vk=0.0, varianten=False):
    """Einkaufsanfrage mit einer Position (EK 80), daraus das Angebot.
    ``vk`` steht als ``sales_price_per_1000`` an der Position (Kalkulation)."""
    from _testdaten import TIMEOUT
    lieferant = daten.lieferant()
    pos = daten.position(daten.artikel(), quantity=10000, price_per_1000=0,
                         supplier_id=lieferant["id"], supplier_name=lieferant["name"],
                         purchase_price_per_1000=EK, sales_price_per_1000=vk,
                         delivery_time_min=2, delivery_time_max=3, weight_per_1000=5,
                         staffed_prices=[{"quantity": 10000}])
    if varianten:
        pos["staffed_prices"] = [{"quantity": 10000}, {"quantity": 20000}]
        pos["variants"] = [
            {"id": "v1", "material": "pe", "material_thickness": 50, "quantity": 10000,
             "is_base": True, "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
             "purchase_price_per_1000": EK, "selected_vk_per_1000": 120.0,
             "delivery_time_min": 2, "delivery_time_max": 3},
            {"id": "v2", "material": "pe", "material_thickness": 50, "quantity": 20000,
             "is_base": False, "supplier_id": lieferant["id"], "supplier_name": lieferant["name"],
             "purchase_price_per_1000": 70.0, "selected_vk_per_1000": 110.0,
             "delivery_time_min": 2, "delivery_time_max": 3}]
    ea = daten.einkaufsanfrage(positionen=[pos])
    antwort = _ok(daten.s.post(f"{BASE_URL}/api/purchase-inquiries/{ea['id']}/convert-to-quote",
                               timeout=TIMEOUT))
    daten.merken(f"/api/sales-quotes/{antwort['quote_id']}")
    return antwort, daten.lesen(f"/api/sales-quotes/{antwort['quote_id']}")


def _kette(daten, angebot):
    """Freigabe, Bestellung, "Bestellt" (AB), Wareneingang, Fracht,
    Lieferschein; dazu beide Rechnungsvorbelegungen."""
    kette = daten.lieferkette(angebot=angebot)
    ab = daten.lesen(f"/api/order-confirmations/{kette['ab']['id']}")
    aus_ab = daten.lesen(f"/api/invoices/prefill-from-order-confirmation/{ab['id']}")["items"][0]
    aus_ls = daten.lesen(f"/api/invoices/prefill-from-delivery-note/{kette['lieferschein_id']}")["items"][0]
    return kette, ab, aus_ab, aus_ls


def test_a1_ohne_varianten_mit_vk(daten):
    antwort, ang = _angebot_aus_ea(daten, vk=VK)
    it = ang["items"][0]
    assert (it["price_per_1000"], it["unit_price"], it["total_price"]) == (VK, 0.12, 1200.0)
    assert it["purchase_price_per_1000"] == EK
    assert ang["subtotal"] == 1200.0
    assert antwort.get("positions_without_price") == []
    vorher = _pdf(daten, f"/api/sales-quotes/{ang['id']}/pdf")
    assert "120,00" in vorher and not re.search(EK_TEXT, vorher)

    kette, ab, aus_ab, aus_ls = _kette(daten, ang)
    nachher = _pdf(daten, f"/api/sales-quotes/{ang['id']}/pdf")
    assert "120,00" in nachher and not re.search(EK_TEXT, nachher), "nach der Freigabe der EK"
    assert ab["items"][0]["price_per_1000"] == VK and ab["subtotal"] == 1200.0
    ab_pdf = _pdf(daten, f"/api/order-confirmations/{ab['id']}/pdf")
    assert "1.200,00" in ab_pdf and "1.428,00" in ab_pdf and not re.search(EK_TEXT, ab_pdf)
    assert (aus_ab["price_per_1000"], aus_ab["total_price"]) == (VK, 1200.0)
    assert (aus_ls["price_per_1000"], aus_ls["total_price"]) == (VK, 1200.0)
    bestellposition = kette["bestellung"]["items"][0]
    assert bestellposition["purchase_price_per_1000"] == EK
    assert bestellposition["total_price"] == 800.0, "die Bestellung bleibt beim EK"


def test_a2_ohne_vk_gesperrt_a3_nach_eintragen_frei(daten):
    from _testdaten import TIMEOUT
    antwort, ang = _angebot_aus_ea(daten, vk=0.0)
    it = ang["items"][0]
    assert (it["price_per_1000"], it["unit_price"], it["total_price"]) == (0, 0, 0), "der EK als Preis"
    assert it["purchase_price_per_1000"] == EK
    assert antwort.get("positions_without_price") == [1]
    text = _pdf(daten, f"/api/sales-quotes/{ang['id']}/pdf")
    assert not re.search(EK_TEXT, text), "der EK steht im Angebots-PDF"

    qid = ang["id"]
    for pfad, rumpf in ((f"/api/sales-quotes/{qid}/approve", None),
                        (f"/api/sales-quotes/{qid}/convert-to-confirmation", None),
                        # ohne Empfaenger: die Sperre kommt vor jeder anderen Pruefung
                        (f"/api/sales-quotes/{qid}/send-email", {})):
        r = daten.s.post(f"{BASE_URL}{pfad}", json=rumpf, timeout=TIMEOUT)
        assert r.status_code == 409, f"{pfad}: {r.status_code} {r.text[:200]}"
        assert "Position 1" in r.json()["detail"] and "Verkaufspreis" in r.json()["detail"]

    # A3: der Verkaufspreis wird im Angebot eingetragen (Detailseite)
    items = ang["items"]
    items[0].update(price_per_1000=VK, unit_price=VK / 1000, total_price=1200.0)
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{qid}", json={"items": items}, timeout=TIMEOUT))
    r = daten.s.post(f"{BASE_URL}/api/sales-quotes/{qid}/send-email", json={}, timeout=TIMEOUT)
    assert r.status_code == 400, "nach dem Eintragen scheitert der Versand nur am fehlenden Empfaenger"
    kette, ab, aus_ab, aus_ls = _kette(daten, daten.lesen(f"/api/sales-quotes/{qid}"))
    assert ab["items"][0]["price_per_1000"] == VK
    assert (aus_ab["price_per_1000"], aus_ab["total_price"]) == (VK, 1200.0)
    assert (aus_ls["price_per_1000"], aus_ls["total_price"]) == (VK, 1200.0)
    assert kette["bestellung"]["items"][0]["purchase_price_per_1000"] == EK


def test_b_mit_varianten(daten):
    from _testdaten import TIMEOUT
    antwort, ang = _angebot_aus_ea(daten, varianten=True)
    it = ang["items"][0]
    assert it["price_per_1000"] == 120.0, "der VK der Basis-Variante, wie auf allen Wegen"
    assert it["total_price"] == 1200.0 and it["purchase_price_per_1000"] == EK
    assert antwort.get("positions_without_price") == []
    # die Staffel 20.000 waehlen (wie ApprovalModal), dann die Kette
    items = ang["items"]
    items[0]["selected_quantity"] = 20000
    _ok(daten.s.put(f"{BASE_URL}/api/sales-quotes/{ang['id']}", json={"items": items}, timeout=TIMEOUT))
    kette, ab, aus_ab, aus_ls = _kette(daten, daten.lesen(f"/api/sales-quotes/{ang['id']}"))
    ab_pdf = _pdf(daten, f"/api/order-confirmations/{ab['id']}/pdf")
    assert "110,00" in ab_pdf and "2.200,00" in ab_pdf and "2.618,00" in ab_pdf
    assert ab["subtotal"] == 2200.0
    assert (aus_ab["price_per_1000"], aus_ab["total_price"]) == (110.0, 2200.0)
    assert (aus_ls["price_per_1000"], aus_ls["total_price"]) == (110.0, 2200.0)
    bestellposition = kette["bestellung"]["items"][0]
    assert bestellposition["purchase_price_per_1000"] == 70.0, "EK der gewaehlten Variante"


def test_transport_bekommt_den_vk(daten):
    """Die Transportkalkulation nach der Umwandlung rechnet den Warenwert aus
    dem Positionspreis - jetzt dem VK (Make als Attrappe)."""
    from test_transport_automatik import _Db, _lauf
    _, ang = _angebot_aus_ea(daten, vk=VK)
    aufrufe = _lauf(_Db(), {**ang, "customer_id": "k1"})
    werte = {k["warenwert_eur"] for k in aufrufe[0][1]["gewicht_kombinationen"]}
    assert werte == {"1200,00"}, werte
